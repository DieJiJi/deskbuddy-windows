"""纯标准库 HTTP / SSE 服务（ThreadingHTTPServer）。"""

from __future__ import annotations

from collections import deque
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import queue
import threading
import time
from typing import Any
from urllib.parse import urlparse

from .bus import EventBus
from .config import Config
from .events import TYPE_NOTIFICATION, TYPE_STATE_SNAPSHOT, Event, now_ms, redact
from .sources import WebhookSource
from .webpage import render_html

logger = logging.getLogger("deskbuddy_windows.server")

LOOPBACK_ADDRS = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})
MAX_REQUEST_BODY_BYTES = 16 * 1024


class _RateLimiter:
    """基于滑动时间窗口的简单内存限流器。"""

    def __init__(self, max_requests: int = 60, window_seconds: float = 60.0) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                return False
            bucket.append(now)
            return True


def _format_sse(event: Event) -> bytes:
    payload = json.dumps(event.to_dict(), ensure_ascii=False)
    frame = f"event: {event.type}\ndata: {payload}\n\n"
    return frame.encode("utf-8")


class DeskBuddyHTTPServer(ThreadingHTTPServer):
    """挂载了 Config、EventBus 与 WebhookSource 的 ThreadingHTTPServer。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        *,
        config: Config,
        bus: EventBus,
        webhook_source: WebhookSource,
        rate_limiter: _RateLimiter,
    ) -> None:
        self.config = config
        self.bus = bus
        self.webhook_source = webhook_source
        self.rate_limiter = rate_limiter
        super().__init__(server_address, handler_class)


def _is_loopback(addr: str) -> bool:
    return addr in LOOPBACK_ADDRS


def _extract_bearer_token(header_val: str | None) -> str | None:
    if not header_val:
        return None
    parts = header_val.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token if token else None


def _build_handler() -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server: DeskBuddyHTTPServer  # type: ignore[assignment]

        def log_message(self, format: str, *args: Any) -> None:
            # 默认静默标准访问日志，避免敏感信息意外输出。
            logger.debug("%s - %s", self.client_address[0], format % args)

        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _check_notify_auth(self) -> tuple[bool, int, str]:
            configured = self.server.config.webhook_token
            client_ip = self.client_address[0]

            if configured is not None:
                provided = _extract_bearer_token(self.headers.get("Authorization"))
                if provided is None or not hmac.compare_digest(provided, configured):
                    return (False, HTTPStatus.UNAUTHORIZED, "缺少或无效的 Bearer token")
                return (True, HTTPStatus.OK, "")

            # 未配置 token 时，仅允许本机来源
            if not _is_loopback(client_ip):
                return (False, HTTPStatus.FORBIDDEN, "未配置 webhook_token，仅允许本机来源")
            return (True, HTTPStatus.OK, "")

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/":
                html = render_html().encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html)
                return

            if path == "/api/v1/state":
                self._send_json(HTTPStatus.OK, self.server.bus.snapshot())
                return

            if path == "/api/v1/events":
                self._handle_sse()
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path not in ("/api/v1/notify", "/api/v1/event"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return

            ok, status, err = self._check_notify_auth()
            if not ok:
                self._send_json(status, {"error": err})
                return

            client_ip = self.client_address[0]
            if not self.server.rate_limiter.allow(client_ip):
                self._send_json(HTTPStatus.TOO_MANY_REQUESTS, {"error": "rate_limited"})
                return

            length_raw = self.headers.get("Content-Length")
            try:
                content_length = int(length_raw) if length_raw is not None else 0
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid Content-Length"})
                return

            if content_length <= 0 or content_length > MAX_REQUEST_BODY_BYTES:
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": f"请求体长度必须在 1..{MAX_REQUEST_BODY_BYTES} 字节之间"},
                )
                return

            try:
                raw_body = self.rfile.read(content_length)
                data = json.loads(raw_body.decode("utf-8"))
                if parsed.path == "/api/v1/event":
                    # 通用事件推入（AI 派活 alert / mouse / media 等），与 notify 同鉴权。
                    # state.snapshot 是服务端生成的，禁止外部伪造。
                    if not isinstance(data, dict) or data.get("type") in (None, TYPE_STATE_SNAPSHOT, TYPE_NOTIFICATION):
                        raise ValueError("event type 必须是 alert/mouse/hardware/media 之一")
                    data.setdefault("ts", now_ms())
                    data.setdefault("payload", {})
                    ev = Event.from_dict(data)
                else:
                    ev = self.server.webhook_source.convert(data)
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            accepted = self.server.bus.publish(ev)
            # 安全红线：绝不将通知正文写入日志，只记录脱敏后的结构。
            logger.info("notify received accepted=%s event=%s", accepted, redact(ev))

            self._send_json(
                HTTPStatus.ACCEPTED,
                {
                    "accepted": accepted,
                    "deduplicated": not accepted,
                    "type": ev.type,
                    "ts": ev.ts,
                    "dedup_key": ev.dedup_key,
                },
            )

        def _handle_sse(self) -> None:
            q: queue.Queue[Event] = queue.Queue(maxsize=256)

            def on_event(ev: Event) -> None:
                try:
                    q.put_nowait(ev)
                except queue.Full:
                    # 慢客户端丢弃旧事件，避免阻塞总线
                    try:
                        q.get_nowait()
                        q.put_nowait(ev)
                    except queue.Empty:
                        pass

            unsubscribe = self.server.bus.subscribe(on_event)
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()

                # 首帧固定发送 state.snapshot
                snapshot_ev = Event(
                    type=TYPE_STATE_SNAPSHOT,
                    ts=now_ms(),
                    source="bus",
                    payload=self.server.bus.snapshot(),
                )
                self.wfile.write(_format_sse(snapshot_ev))
                self.wfile.flush()

                while True:
                    try:
                        ev = q.get(timeout=15.0)
                        self.wfile.write(_format_sse(ev))
                    except queue.Empty:
                        # SSE 注释心跳保活
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return
            finally:
                unsubscribe()

    return Handler


def make_server(
    config: Config | None = None,
    bus: EventBus | None = None,
    *,
    rate_limit_per_minute: int = 60,
) -> DeskBuddyHTTPServer:
    """创建 HTTP/SSE 服务实例（支持 port=0 绑定随机端口，便于测试）。"""
    cfg = config if config is not None else Config()
    event_bus = bus if bus is not None else EventBus()
    webhook_source = WebhookSource()
    limiter = _RateLimiter(max_requests=rate_limit_per_minute, window_seconds=60.0)
    return DeskBuddyHTTPServer(
        (cfg.host, cfg.port),
        _build_handler(),
        config=cfg,
        bus=event_bus,
        webhook_source=webhook_source,
        rate_limiter=limiter,
    )

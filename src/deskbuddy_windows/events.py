"""统一事件信封、类型常量、校验逻辑与日志脱敏工具。"""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any

TYPE_NOTIFICATION = "notification"
TYPE_MOUSE = "mouse"
TYPE_HARDWARE = "hardware"
TYPE_MEDIA = "media"
TYPE_ALERT = "alert"
TYPE_STATE_SNAPSHOT = "state.snapshot"

VALID_EVENT_TYPES = frozenset(
    {
        TYPE_NOTIFICATION,
        TYPE_MOUSE,
        TYPE_HARDWARE,
        TYPE_MEDIA,
        TYPE_ALERT,
        TYPE_STATE_SNAPSHOT,
    }
)

RELIABLE_TYPES = frozenset({TYPE_NOTIFICATION, TYPE_ALERT})
LATEST_TYPES = frozenset({TYPE_MOUSE, TYPE_HARDWARE, TYPE_MEDIA})

MAX_APP_LEN = 64
MAX_TITLE_LEN = 120
MAX_BODY_LEN = 500
MAX_DEDUP_KEY_LEN = 128

DEFAULT_NOTIFICATION_TTL_MS = 15_000
DEFAULT_ALERT_TTL_MS = 30_000


def now_ms() -> int:
    """返回当前 Unix 毫秒时间戳。"""
    return int(time.time() * 1000)


def validate_notification_payload(payload: dict[str, Any]) -> dict[str, str]:
    """校验并规范化通知 payload（app / title / body 长度上限）。"""
    if not isinstance(payload, dict):
        raise ValueError("notification payload 必须是 dict")

    app = payload.get("app", "")
    title = payload.get("title", "")
    body = payload.get("body", "")

    if not isinstance(app, str) or not isinstance(title, str) or not isinstance(body, str):
        raise ValueError("notification payload 的 app/title/body 必须是字符串")

    app = app.strip()
    title = title.strip()
    body = body.strip()

    if not app:
        raise ValueError("notification app 不能为空")
    if not title and not body:
        raise ValueError("notification title 与 body 不能同时为空")
    if len(app) > MAX_APP_LEN:
        raise ValueError(f"notification app 超过最大长度 {MAX_APP_LEN}")
    if len(title) > MAX_TITLE_LEN:
        raise ValueError(f"notification title 超过最大长度 {MAX_TITLE_LEN}")
    if len(body) > MAX_BODY_LEN:
        raise ValueError(f"notification body 超过最大长度 {MAX_BODY_LEN}")

    return {"app": app, "title": title, "body": body}


@dataclass(slots=True)
class Event:
    """统一事件信封。"""

    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    source: str = "unknown"
    ts: int = field(default_factory=now_ms)
    ttl_ms: int = 0
    dedup_key: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.type, str) or self.type not in VALID_EVENT_TYPES:
            raise ValueError(f"不支持的事件类型: {self.type!r}")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("source 必须是非空字符串")
        if isinstance(self.ts, bool) or not isinstance(self.ts, int) or self.ts < 0:
            raise ValueError("ts 必须是非负整数毫秒时间戳")
        if not isinstance(self.payload, dict):
            raise ValueError("payload 必须是 dict")
        if isinstance(self.ttl_ms, bool) or not isinstance(self.ttl_ms, int) or self.ttl_ms < 0:
            raise ValueError("ttl_ms 必须是非负整数")
        if self.dedup_key is not None:
            if not isinstance(self.dedup_key, str) or not self.dedup_key.strip():
                raise ValueError("dedup_key 必须是非空字符串或 None")
            if len(self.dedup_key) > MAX_DEDUP_KEY_LEN:
                raise ValueError(f"dedup_key 超过最大长度 {MAX_DEDUP_KEY_LEN}")
            self.dedup_key = self.dedup_key.strip()

        self.source = self.source.strip()
        if self.type == TYPE_NOTIFICATION:
            self.payload = validate_notification_payload(self.payload)

    def is_expired(self, current_ts: int | None = None) -> bool:
        """判断事件是否超过 ttl_ms（ttl_ms == 0 表示永不过期）。"""
        if self.ttl_ms <= 0:
            return False
        ref = now_ms() if current_ts is None else current_ts
        return (self.ts + self.ttl_ms) <= ref

    def to_dict(self) -> dict[str, Any]:
        """序列化为可 JSON 编码的字典。"""
        return {
            "type": self.type,
            "ts": self.ts,
            "source": self.source,
            "payload": dict(self.payload),
            "ttl_ms": self.ttl_ms,
            "dedup_key": self.dedup_key,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Event":
        """从字典反序列化并执行完整校验。"""
        if not isinstance(data, dict):
            raise ValueError("Event 数据必须是 dict")

        for required in ("type", "ts", "source", "payload"):
            if required not in data:
                raise ValueError(f"Event 缺少必填字段: {required}")

        return cls(
            type=data["type"],
            ts=data["ts"],
            source=data["source"],
            payload=data["payload"],
            ttl_ms=data.get("ttl_ms", 0),
            dedup_key=data.get("dedup_key"),
        )


def redact(event: Event | dict[str, Any]) -> dict[str, Any]:
    """生成可安全写入日志的脱敏事件字典（绝不输出通知正文）。"""
    data = event.to_dict() if isinstance(event, Event) else dict(event)
    ev_type = data.get("type")
    payload = data.get("payload")

    if ev_type == TYPE_NOTIFICATION and isinstance(payload, dict):
        body = payload.get("body", "")
        title = payload.get("title", "")
        data["payload"] = {
            "app": payload.get("app", ""),
            "title_len": len(title) if isinstance(title, str) else 0,
            "body": "[REDACTED]",
            "body_len": len(body) if isinstance(body, str) else 0,
        }
    return data

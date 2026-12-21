"""命令行入口：serve / simulate 子命令。"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from typing import Sequence
from urllib import request

from .bus import EventBus
from .config import Config
from .events import TYPE_ALERT, TYPE_HARDWARE, TYPE_MOUSE, Event
from .hardware import collect as collect_hardware
from .mouse import MouseSampler
from .server import make_server


def _run_serve(args: argparse.Namespace) -> int:
    if args.config:
        cfg = Config.from_json(args.config)
    else:
        cfg = Config.from_env()

    if args.host is not None:
        cfg = Config(
            host=args.host,
            port=cfg.port,
            webhook_token=cfg.webhook_token,
            gpu_probe_mode=cfg.gpu_probe_mode,
            mouse_hz=cfg.mouse_hz,
        )
    if args.port is not None:
        cfg = Config(
            host=cfg.host,
            port=args.port,
            webhook_token=cfg.webhook_token,
            gpu_probe_mode=cfg.gpu_probe_mode,
            mouse_hz=cfg.mouse_hz,
        )
    if args.token is not None:
        cfg = Config(
            host=cfg.host,
            port=cfg.port,
            webhook_token=args.token,
            gpu_probe_mode=cfg.gpu_probe_mode,
            mouse_hz=cfg.mouse_hz,
        )

    bus = EventBus()
    server = make_server(cfg, bus)
    stop_event = threading.Event()

    def sampler_loop() -> None:
        sampler = MouseSampler()
        interval = 1.0 / max(1, cfg.mouse_hz)
        last_hw = 0.0
        while not stop_event.is_set():
            sample = sampler.sample()
            if sample is not None:
                bus.publish(Event(type=TYPE_MOUSE, source="mouse", payload=sample))

            now = time.monotonic()
            if now - last_hw >= 5.0:
                last_hw = now
                hw = collect_hardware(gpu_probe_mode=cfg.gpu_probe_mode)
                bus.publish(Event(type=TYPE_HARDWARE, source="hardware", payload=hw))

            stop_event.wait(interval)

    worker = threading.Thread(target=sampler_loop, name="deskbuddy-sampler", daemon=True)
    worker.start()

    actual_host, actual_port = server.server_address[:2]
    print(f"deskbuddy-windows serving at http://{actual_host}:{actual_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        server.server_close()
    return 0


def _post_notify(url: str, payload: dict[str, object], token: str | None = None) -> dict[str, object]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = request.Request(f"{url.rstrip('/')}/api/v1/notify", data=body, headers=headers, method="POST")
    with request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _run_simulate(args: argparse.Namespace) -> int:
    url = args.url.rstrip("/")
    token = args.token

    # 1. 推送一条通知到运行中的服务
    notify_resp = _post_notify(
        url,
        {
            "app": "DeskBuddySim",
            "title": "模拟通知",
            "body": "这是一条通过 simulate 子命令发送的演示通知",
            "dedup_key": f"sim:notify:{int(time.time())}",
        },
        token=token,
    )
    print(f"[simulate] notify response: {notify_resp}")

    # 2. 真实推送鼠标与 alert 事件到 /api/v1/event
    mouse_ev = Event(type=TYPE_MOUSE, source="simulate", payload={"x": 0.72, "y": 0.35})
    alert_ev = Event(
        type=TYPE_ALERT,
        source="simulate",
        payload={"code": "demo_alert", "title": "演示告警", "body": "这是一条模拟 alert 事件"},
        ttl_ms=15_000,
    )
    for ev in (mouse_ev, alert_ev):
        body = json.dumps(ev.to_dict(), ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = request.Request(f"{url}/api/v1/event", data=body, headers=headers, method="POST")
        with request.urlopen(req, timeout=5) as resp:
            print(f"[simulate] {ev.type} response: {json.loads(resp.read().decode('utf-8'))}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deskbuddy-windows", description="Windows 侧桌宠 companion 服务")
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="启动 HTTP / SSE 服务")
    serve.add_argument("--config", help="JSON 配置文件路径")
    serve.add_argument("--host", help="监听地址（覆盖配置）")
    serve.add_argument("--port", type=int, help="监听端口（覆盖配置）")
    serve.add_argument("--token", help="Webhook Bearer Token（覆盖配置）")

    sim = sub.add_parser("simulate", help="向本机服务推送演示通知并打印鼠标/告警示例")
    sim.add_argument("--url", default="http://127.0.0.1:8765", help="目标服务地址")
    sim.add_argument("--token", default=None, help="Webhook Bearer Token（如服务已配置）")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "serve":
        return _run_serve(args)
    if args.command == "simulate":
        return _run_simulate(args)
    parser.error(f"未知命令: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())

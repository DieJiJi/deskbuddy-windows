"""运行配置管理：代码与配置分离，支持环境变量与 JSON 文件。"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Mapping

VALID_GPU_PROBE_MODES = frozenset({"ac_only", "always", "never"})


@dataclass(slots=True)
class Config:
    """服务配置。"""

    host: str = "127.0.0.1"
    port: int = 8765
    webhook_token: str | None = None
    gpu_probe_mode: str = "ac_only"
    mouse_hz: int = 15

    def __post_init__(self) -> None:
        if not isinstance(self.host, str) or not self.host.strip():
            raise ValueError("host 必须是非空字符串")
        self.host = self.host.strip()

        if isinstance(self.port, bool) or not isinstance(self.port, int) or not (0 <= self.port <= 65535):
            raise ValueError("port 必须是 0..65535 之间的整数")

        if self.webhook_token is not None:
            if not isinstance(self.webhook_token, str):
                raise ValueError("webhook_token 必须是字符串或 None")
            token = self.webhook_token.strip()
            self.webhook_token = token if token else None

        if self.gpu_probe_mode not in VALID_GPU_PROBE_MODES:
            raise ValueError(
                f"gpu_probe_mode 必须是 {sorted(VALID_GPU_PROBE_MODES)} 之一，收到 {self.gpu_probe_mode!r}"
            )

        if isinstance(self.mouse_hz, bool) or not isinstance(self.mouse_hz, int) or not (1 <= self.mouse_hz <= 120):
            raise ValueError("mouse_hz 必须是 1..120 之间的整数")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        """从环境变量加载配置（未设置的项使用默认值）。"""
        source = os.environ if env is None else env
        port_raw = source.get("DESKBUDDY_PORT", "8765")
        mouse_hz_raw = source.get("DESKBUDDY_MOUSE_HZ", "15")
        return cls(
            host=source.get("DESKBUDDY_HOST", "127.0.0.1"),
            port=int(port_raw),
            webhook_token=source.get("DESKBUDDY_WEBHOOK_TOKEN") or None,
            gpu_probe_mode=source.get("DESKBUDDY_GPU_PROBE_MODE", "ac_only"),
            mouse_hz=int(mouse_hz_raw),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "Config":
        """从 JSON 文件加载配置（缺失字段使用默认值）。"""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("配置文件顶层必须是 JSON 对象")
        return cls(
            host=raw.get("host", "127.0.0.1"),
            port=raw.get("port", 8765),
            webhook_token=raw.get("webhook_token"),
            gpu_probe_mode=raw.get("gpu_probe_mode", "ac_only"),
            mouse_hz=raw.get("mouse_hz", 15),
        )

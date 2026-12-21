"""deskbuddy-windows: Windows 侧通用桌宠 companion 服务（纯标准库）。"""

from .bus import EventBus
from .config import Config
from .events import (
    TYPE_ALERT,
    TYPE_HARDWARE,
    TYPE_MEDIA,
    TYPE_MOUSE,
    TYPE_NOTIFICATION,
    TYPE_STATE_SNAPSHOT,
    Event,
    redact,
    validate_notification_payload,
)

__all__ = [
    "Config",
    "Event",
    "EventBus",
    "TYPE_ALERT",
    "TYPE_HARDWARE",
    "TYPE_MEDIA",
    "TYPE_MOUSE",
    "TYPE_NOTIFICATION",
    "TYPE_STATE_SNAPSHOT",
    "redact",
    "validate_notification_payload",
]

__version__ = "0.1.0"

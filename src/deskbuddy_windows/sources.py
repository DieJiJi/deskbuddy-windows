"""通知源抽象与实现（Webhook、Mock、WinRT 接口位）。"""

from __future__ import annotations

from abc import ABC, abstractmethod
import hashlib
from typing import Any, Callable

from .events import (
    DEFAULT_NOTIFICATION_TTL_MS,
    TYPE_NOTIFICATION,
    Event,
    now_ms,
    validate_notification_payload,
)


class NotificationSource(ABC):
    """通知源抽象基类。"""

    @abstractmethod
    def pull(self) -> list[Event]:
        """主动拉取一批通知事件。"""


class WebhookSource(NotificationSource):
    """将 HTTP Webhook 推入的字典校验并转换为 Event。"""

    def __init__(
        self,
        source_name: str = "webhook",
        default_ttl_ms: int = DEFAULT_NOTIFICATION_TTL_MS,
        clock_ms: Callable[[], int] = now_ms,
    ) -> None:
        self._source_name = source_name
        self._default_ttl_ms = default_ttl_ms
        self._clock_ms = clock_ms
        self._pending: list[Event] = []

    def convert(self, raw: dict[str, Any]) -> Event:
        """校验 Webhook 字典并转换为标准 notification Event。"""
        if not isinstance(raw, dict):
            raise ValueError("Webhook 负载必须是 JSON 对象")

        payload = validate_notification_payload(raw)
        ttl_raw = raw.get("ttl_ms", self._default_ttl_ms)
        if isinstance(ttl_raw, bool) or not isinstance(ttl_raw, int) or ttl_raw < 0:
            raise ValueError("ttl_ms 必须是非负整数")

        ts_raw = raw.get("ts", self._clock_ms())
        if isinstance(ts_raw, bool) or not isinstance(ts_raw, int) or ts_raw < 0:
            raise ValueError("ts 必须是非负整数")

        dedup_key = raw.get("dedup_key")
        if dedup_key is None:
            # 未显式传 dedup_key 时，基于内容哈希生成默认去重键，
            # 防止短时间重复投递同一条通知。
            digest_src = f"{payload['app']}\0{payload['title']}\0{payload['body']}".encode("utf-8")
            dedup_key = f"{self._source_name}:{hashlib.sha256(digest_src).hexdigest()[:16]}"

        return Event(
            type=TYPE_NOTIFICATION,
            ts=ts_raw,
            source=self._source_name,
            payload=payload,
            ttl_ms=ttl_raw,
            dedup_key=dedup_key,
        )

    def ingest(self, raw: dict[str, Any]) -> Event:
        """转换并暂存事件供 pull() 获取。"""
        ev = self.convert(raw)
        self._pending.append(ev)
        return ev

    def pull(self) -> list[Event]:
        """取出并清空待处理事件队列。"""
        items = self._pending
        self._pending = []
        return items


class MockSource(NotificationSource):
    """生成假通知数据，用于演示与本地验收。"""

    def __init__(
        self,
        messages: list[dict[str, Any]] | None = None,
        clock_ms: Callable[[], int] = now_ms,
    ) -> None:
        self._clock_ms = clock_ms
        self._messages = messages or [
            {
                "app": "MockApp",
                "title": "你好，桌宠",
                "body": "这是一条来自 MockSource 的演示通知",
                "dedup_key": "mock:welcome-1",
            }
        ]
        self._emitted = False

    def pull(self) -> list[Event]:
        if self._emitted:
            return []
        self._emitted = True
        ts = self._clock_ms()
        events: list[Event] = []
        for idx, item in enumerate(self._messages):
            payload = validate_notification_payload(item)
            events.append(
                Event(
                    type=TYPE_NOTIFICATION,
                    ts=ts + idx,
                    source="mock",
                    payload=payload,
                    ttl_ms=DEFAULT_NOTIFICATION_TTL_MS,
                    dedup_key=item.get("dedup_key"),
                )
            )
        return events


class WinRTNotificationSource(NotificationSource):
    """Windows WinRT UserNotificationListener 占位接口位。

    包身份（Package Identity）避坑说明：
    1. Windows `UserNotificationListener` API 要求调用进程具备 MSIX 包身份
       （Package Identity）或通过稀疏包（Sparse Package）+ 外部位置清单注册，
       且需声明 `userNotificationListener` 能力并在首次调用时获得用户授权。
    2. 普通未打包的 Python 脚本（直接运行 `python.exe`）调用该 API 会直接报错
       或返回空授权状态（AccessStatus.Denied / Unspecified）。
    3. 一期不盲写依赖 winrt 第三方绑定或脆弱 PowerShell 胶水的代码；
       如需正式接入，建议打包独立的轻量化签名宿主进程（例如 C#/.NET），
       再通过本机 Webhook (`POST /api/v1/notify`) 推送给本服务。
    """

    def pull(self) -> list[Event]:
        raise NotImplementedError(
            "WinRTNotificationSource 一期仅保留接口位；请通过本机 Webhook 或稀疏包宿主接入。"
        )

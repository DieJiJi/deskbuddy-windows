"""线程安全的事件总线：可靠通道（去重 + TTL）+ 最新通道 + 订阅与快照。"""

from __future__ import annotations

from collections import deque
import threading
from typing import Any, Callable

from .events import (
    LATEST_TYPES,
    RELIABLE_TYPES,
    TYPE_ALERT,
    TYPE_NOTIFICATION,
    Event,
    now_ms,
)

Subscriber = Callable[[Event], None]


class EventBus:
    """内存事件总线。

    - 可靠通道（notification / alert）：不主动丢弃，受 max_reliable 上限保护，
      支持 dedup_key 去重与 ttl_ms 过期清理。
    - 最新通道（mouse / hardware / media）：只保留每个类型的最新一帧。
    """

    def __init__(
        self,
        max_reliable: int = 100,
        clock_ms: Callable[[], int] = now_ms,
    ) -> None:
        if max_reliable <= 0:
            raise ValueError("max_reliable 必须大于 0")
        self._max_reliable = max_reliable
        self._clock_ms = clock_ms
        self._lock = threading.RLock()

        self._notifications: deque[Event] = deque()
        self._alerts: deque[Event] = deque()
        self._latest: dict[str, Event] = {}
        self._dedup_seen: dict[str, int] = {}  # dedup_key -> 过期时间戳（0 表示不过期）
        self._subscribers: list[Subscriber] = []

    def _prune_locked(self, current_ts: int) -> None:
        # 清理过期可靠事件
        self._notifications = deque(
            ev for ev in self._notifications if not ev.is_expired(current_ts)
        )
        self._alerts = deque(
            ev for ev in self._alerts if not ev.is_expired(current_ts)
        )

        # 清理过期的去重键（保留不过期键，除非超过上限时按 FIFO 淘汰）
        expired_keys = [
            key for key, exp in self._dedup_seen.items() if exp > 0 and exp <= current_ts
        ]
        for key in expired_keys:
            self._dedup_seen.pop(key, None)

        max_dedup_cache = self._max_reliable * 4
        while len(self._dedup_seen) > max_dedup_cache:
            oldest_key = next(iter(self._dedup_seen))
            self._dedup_seen.pop(oldest_key, None)

        # 清理过期的最新通道事件
        expired_latest = [
            ev_type for ev_type, ev in self._latest.items() if ev.is_expired(current_ts)
        ]
        for ev_type in expired_latest:
            self._latest.pop(ev_type, None)

    def publish(self, event: Event) -> bool:
        """发布事件。

        返回 True 表示事件已接受并派发给订阅者；
        返回 False 表示事件在可靠通道被 dedup_key 去重丢弃或已过期。
        """
        if not isinstance(event, Event):
            raise TypeError("publish 仅接受 Event 实例")

        with self._lock:
            current_ts = self._clock_ms()
            self._prune_locked(current_ts)

            if event.is_expired(current_ts):
                return False

            if event.type in RELIABLE_TYPES:
                if event.dedup_key is not None and event.dedup_key in self._dedup_seen:
                    return False

                queue = self._notifications if event.type == TYPE_NOTIFICATION else self._alerts
                queue.append(event)
                while len(queue) > self._max_reliable:
                    queue.popleft()

                if event.dedup_key is not None:
                    expire_at = (event.ts + event.ttl_ms) if event.ttl_ms > 0 else 0
                    self._dedup_seen[event.dedup_key] = expire_at

            elif event.type in LATEST_TYPES:
                self._latest[event.type] = event

            subscribers = list(self._subscribers)

        for cb in subscribers:
            try:
                cb(event)
            except Exception:
                # 单个订阅者异常不应阻断其他订阅者或主发布流程
                continue
        return True

    def subscribe(self, callback: Subscriber) -> Callable[[], None]:
        """注册订阅回调，返回取消订阅函数。"""
        with self._lock:
            self._subscribers.append(callback)

        def unsubscribe() -> None:
            with self._lock:
                try:
                    self._subscribers.remove(callback)
                except ValueError:
                    pass

        return unsubscribe

    def prune_expired(self) -> None:
        """主动触发过期清理（便于定时任务与测试调用）。"""
        with self._lock:
            self._prune_locked(self._clock_ms())

    def snapshot(self) -> dict[str, Any]:
        """返回当前总线状态快照（已清理过期事件）。"""
        with self._lock:
            self._prune_locked(self._clock_ms())
            return {
                "latest": {k: v.to_dict() for k, v in self._latest.items()},
                "notifications": [ev.to_dict() for ev in self._notifications],
                "alerts": [ev.to_dict() for ev in self._alerts],
            }

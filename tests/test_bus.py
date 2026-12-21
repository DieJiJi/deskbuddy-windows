import unittest

from deskbuddy_windows.bus import EventBus
from deskbuddy_windows.events import TYPE_ALERT, TYPE_MOUSE, TYPE_NOTIFICATION, Event


class TestEventBus(unittest.TestCase):
    def test_reliable_dedup_and_ttl_expiry(self) -> None:
        now = [1000]
        bus = EventBus(max_reliable=10, clock_ms=lambda: now[0])

        ev1 = Event(
            type=TYPE_NOTIFICATION,
            ts=1000,
            source="webhook",
            payload={"app": "App", "title": "Hi", "body": "one"},
            ttl_ms=500,
            dedup_key="k1",
        )
        self.assertTrue(bus.publish(ev1))
        # 相同 dedup_key 在未过期前应被去重
        self.assertFalse(bus.publish(ev1))
        self.assertEqual(len(bus.snapshot()["notifications"]), 1)

        # 推进时钟超过 ttl_ms，事件应被清理且 dedup_key 可再次接收
        now[0] = 1600
        self.assertEqual(len(bus.snapshot()["notifications"]), 0)

        ev2 = Event(
            type=TYPE_NOTIFICATION,
            ts=1600,
            source="webhook",
            payload={"app": "App", "title": "Hi", "body": "two"},
            ttl_ms=500,
            dedup_key="k1",
        )
        self.assertTrue(bus.publish(ev2))
        self.assertEqual(len(bus.snapshot()["notifications"]), 1)

    def test_latest_channel_overwrites_previous(self) -> None:
        bus = EventBus(clock_ms=lambda: 1000)
        bus.publish(Event(type=TYPE_MOUSE, ts=1000, source="mouse", payload={"x": 0.1, "y": 0.2}))
        bus.publish(Event(type=TYPE_MOUSE, ts=1001, source="mouse", payload={"x": 0.8, "y": 0.9}))

        latest_mouse = bus.snapshot()["latest"][TYPE_MOUSE]
        self.assertEqual(latest_mouse["payload"], {"x": 0.8, "y": 0.9})

    def test_subscribe_and_unsubscribe(self) -> None:
        bus = EventBus(clock_ms=lambda: 1000)
        received: list[Event] = []
        unsub = bus.subscribe(received.append)

        ev = Event(type=TYPE_ALERT, ts=1000, source="sys", payload={"code": "disk"})
        bus.publish(ev)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0].type, TYPE_ALERT)

        unsub()
        bus.publish(Event(type=TYPE_ALERT, ts=1001, source="sys", payload={"code": "cpu"}))
        self.assertEqual(len(received), 1)


if __name__ == "__main__":
    unittest.main()

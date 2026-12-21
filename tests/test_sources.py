import unittest

from deskbuddy_windows.sources import MockSource, WebhookSource, WinRTNotificationSource


class TestSources(unittest.TestCase):
    def test_webhook_source_converts_and_generates_dedup_key(self) -> None:
        src = WebhookSource(clock_ms=lambda: 5000)
        ev1 = src.convert({"app": "Chat", "title": "Ping", "body": "Hello"})
        ev2 = src.convert({"app": "Chat", "title": "Ping", "body": "Hello"})
        self.assertEqual(ev1.type, "notification")
        self.assertEqual(ev1.ts, 5000)
        self.assertIsNotNone(ev1.dedup_key)
        self.assertEqual(ev1.dedup_key, ev2.dedup_key)

    def test_webhook_source_rejects_invalid_payload(self) -> None:
        src = WebhookSource()
        with self.assertRaises(ValueError):
            src.convert({"app": "", "title": "Hi", "body": "World"})

    def test_mock_source_emits_once(self) -> None:
        src = MockSource(clock_ms=lambda: 1234)
        first = src.pull()
        second = src.pull()
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])

    def test_winrt_source_placeholder_raises_not_implemented(self) -> None:
        src = WinRTNotificationSource()
        with self.assertRaises(NotImplementedError):
            src.pull()


if __name__ == "__main__":
    unittest.main()

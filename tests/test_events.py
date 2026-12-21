import unittest

from deskbuddy_windows.events import (
    MAX_APP_LEN,
    MAX_BODY_LEN,
    MAX_TITLE_LEN,
    TYPE_MOUSE,
    TYPE_NOTIFICATION,
    Event,
    redact,
    validate_notification_payload,
)


class TestEvents(unittest.TestCase):
    def test_roundtrip_to_from_dict(self) -> None:
        ev = Event(
            type=TYPE_MOUSE,
            ts=1000,
            source="mouse",
            payload={"x": 0.25, "y": 0.75},
            ttl_ms=5000,
            dedup_key="m-1",
        )
        restored = Event.from_dict(ev.to_dict())
        self.assertEqual(restored.to_dict(), ev.to_dict())

    def test_invalid_event_type_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Event(type="unknown.type", ts=1000, source="test", payload={})

    def test_from_dict_missing_required_field(self) -> None:
        with self.assertRaises(ValueError):
            Event.from_dict({"type": TYPE_MOUSE, "source": "test", "payload": {}})

    def test_notification_length_limits(self) -> None:
        with self.assertRaises(ValueError):
            validate_notification_payload({"app": "a" * (MAX_APP_LEN + 1), "title": "t", "body": ""})
        with self.assertRaises(ValueError):
            validate_notification_payload({"app": "App", "title": "t" * (MAX_TITLE_LEN + 1), "body": ""})
        with self.assertRaises(ValueError):
            validate_notification_payload({"app": "App", "title": "", "body": "b" * (MAX_BODY_LEN + 1)})

    def test_notification_requires_title_or_body(self) -> None:
        with self.assertRaises(ValueError):
            validate_notification_payload({"app": "App", "title": "   ", "body": "   "})

    def test_redact_hides_notification_body(self) -> None:
        ev = Event(
            type=TYPE_NOTIFICATION,
            ts=2000,
            source="webhook",
            payload={"app": "Mail", "title": "Secret Title", "body": "top-secret-otp-123456"},
        )
        redacted = redact(ev)
        self.assertNotIn("top-secret-otp-123456", str(redacted))
        self.assertEqual(redacted["payload"]["body"], "[REDACTED]")
        self.assertEqual(redacted["payload"]["app"], "Mail")


if __name__ == "__main__":
    unittest.main()

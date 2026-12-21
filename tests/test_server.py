import json
import threading
import unittest
from urllib import error, request

from deskbuddy_windows.bus import EventBus
from deskbuddy_windows.config import Config
from deskbuddy_windows.server import make_server


class TestServer(unittest.TestCase):
    def _start_server(self, config: Config) -> tuple[object, str]:
        bus = EventBus()
        srv = make_server(config, bus)
        host, port = srv.server_address[:2]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv, f"http://{host}:{port}"

    def test_index_html_has_no_external_urls(self) -> None:
        _, base = self._start_server(Config(host="127.0.0.1", port=0))
        with request.urlopen(f"{base}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            self.assertEqual(resp.status, 200)
            self.assertIn("<svg", html)
            self.assertIn("EventSource", html)
            self.assertNotIn("http://", html)
            self.assertNotIn("https://", html)

    def test_post_notify_then_get_state_and_sse_first_frame(self) -> None:
        _, base = self._start_server(Config(host="127.0.0.1", port=0))
        payload = json.dumps(
            {
                "app": "TestApp",
                "title": "Hello",
                "body": "World",
                "dedup_key": "srv-test-1",
            }
        ).encode("utf-8")
        req = request.Request(
            f"{base}/api/v1/notify",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=5) as resp:
            self.assertEqual(resp.status, 202)
            res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(res["accepted"])

        # 重复提交应去重
        req_dup = request.Request(
            f"{base}/api/v1/notify",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req_dup, timeout=5) as resp:
            res_dup = json.loads(resp.read().decode("utf-8"))
            self.assertFalse(res_dup["accepted"])
            self.assertTrue(res_dup["deduplicated"])

        with request.urlopen(f"{base}/api/v1/state", timeout=5) as resp:
            state = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(state["notifications"]), 1)
            self.assertEqual(state["notifications"][0]["dedup_key"], "srv-test-1")

        # SSE 首帧必须是 state.snapshot
        with request.urlopen(f"{base}/api/v1/events", timeout=5) as resp:
            event_line = resp.readline().decode("utf-8").strip()
            data_line = resp.readline().decode("utf-8").strip()
            self.assertEqual(event_line, "event: state.snapshot")
            self.assertTrue(data_line.startswith("data: "))
            frame = json.loads(data_line[len("data: ") :])
            self.assertEqual(frame["type"], "state.snapshot")
            self.assertEqual(len(frame["payload"]["notifications"]), 1)

    def test_token_required_when_configured(self) -> None:
        _, base = self._start_server(Config(host="127.0.0.1", port=0, webhook_token="secret-xyz"))
        payload = json.dumps({"app": "A", "title": "T", "body": "B"}).encode("utf-8")

        req_no_tok = request.Request(
            f"{base}/api/v1/notify",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(error.HTTPError) as ctx:
            request.urlopen(req_no_tok, timeout=5)
        self.assertEqual(ctx.exception.code, 401)

        req_ok = request.Request(
            f"{base}/api/v1/notify",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer secret-xyz",
            },
            method="POST",
        )
        with request.urlopen(req_ok, timeout=5) as resp:
            self.assertEqual(resp.status, 202)

    def test_remote_client_rejected_without_token(self) -> None:
        from deskbuddy_windows.server import _is_loopback

        srv, base = self._start_server(Config(host="127.0.0.1", port=0, webhook_token=None))
        # 直接验证 handler 的鉴权逻辑：模拟非本机 IP 来源
        self.assertFalse(_is_loopback("192.168.1.50"))
        handler_cls = srv.RequestHandlerClass  # type: ignore[attr-defined]
        dummy = object.__new__(handler_cls)
        dummy.server = srv
        dummy.client_address = ("192.168.1.50", 54321)
        dummy.headers = {}
        ok, status, _ = dummy._check_notify_auth()
        self.assertFalse(ok)
        self.assertEqual(status, 403)
        self.assertTrue(base.startswith("http://"))

    def test_generic_event_ingest_alert_and_mouse(self) -> None:
        srv, base = self._start_server(Config(host="127.0.0.1", port=0))
        for payload in (
            {"type": "alert", "source": "test", "payload": {"title": "AI done"}, "ttl_ms": 15000},
            {"type": "mouse", "source": "test", "payload": {"x": 0.5, "y": 0.5}},
        ):
            req = request.Request(f"{base}/api/v1/event", data=json.dumps(payload).encode(),
                                  headers={"Content-Type": "application/json"}, method="POST")
            with request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 202)
        with request.urlopen(f"{base}/api/v1/state", timeout=5) as resp:
            state = json.loads(resp.read().decode())
        self.assertEqual(len(state["alerts"]), 1)
        self.assertEqual(state["latest"]["mouse"]["payload"]["x"], 0.5)
        # state.snapshot 禁止外部伪造
        bad = request.Request(f"{base}/api/v1/event",
                              data=json.dumps({"type": "state.snapshot", "source": "x", "payload": {}}).encode(),
                              headers={"Content-Type": "application/json"}, method="POST")
        with self.assertRaises(error.HTTPError) as ctx:
            request.urlopen(bad, timeout=5)
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()

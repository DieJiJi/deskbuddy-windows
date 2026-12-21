import unittest

from deskbuddy_windows.hardware import collect


class TestHardware(unittest.TestCase):
    def test_ac_only_skips_gpu_probe_when_on_battery(self) -> None:
        called = False

        def fake_gpu() -> dict[str, object]:
            nonlocal called
            called = True
            return {"name": "FakeGPU"}

        info = collect(
            gpu_probe_mode="ac_only",
            is_windows=True,
            ac_probe=lambda: False,
            gpu_probe=fake_gpu,
            temp_probe=lambda: None,
        )
        self.assertFalse(called)
        self.assertIsNone(info["gpu"])
        self.assertTrue(info["battery_saver"])
        self.assertIsNone(info["temperature_c"])

    def test_ac_only_skips_gpu_probe_when_non_windows(self) -> None:
        called = False

        def fake_gpu() -> dict[str, object]:
            nonlocal called
            called = True
            return {"name": "FakeGPU"}

        info = collect(
            gpu_probe_mode="ac_only",
            is_windows=False,
            ac_probe=lambda: True,
            gpu_probe=fake_gpu,
            temp_probe=lambda: None,
        )
        self.assertFalse(called)
        self.assertIsNone(info["gpu"])
        self.assertTrue(info["battery_saver"])

    def test_ac_only_calls_gpu_probe_when_windows_and_ac_online(self) -> None:
        info = collect(
            gpu_probe_mode="ac_only",
            is_windows=True,
            ac_probe=lambda: True,
            gpu_probe=lambda: {"name": "RTX Mock", "util_percent": 10},
            temp_probe=lambda: None,
        )
        self.assertEqual(info["gpu"], {"name": "RTX Mock", "util_percent": 10})
        self.assertFalse(info["battery_saver"])
        self.assertIsNone(info["temperature_c"])


if __name__ == "__main__":
    unittest.main()

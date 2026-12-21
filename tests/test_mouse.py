import unittest

from deskbuddy_windows.mouse import MouseSampler, normalize


class TestMouse(unittest.TestCase):
    def test_normalize_multi_monitor_with_negative_coords(self) -> None:
        # 左副屏 (-1920, 0, 0, 1080) + 主屏 (0, 0, 1920, 1080)
        monitors = [(-1920, 0, 0, 1080), (0, 0, 1920, 1080)]
        self.assertEqual(normalize(-1920, 0, monitors), (0.0, 0.0))
        self.assertEqual(normalize(0, 540, monitors), (0.5, 0.5))
        self.assertEqual(normalize(1920, 1080, monitors), (1.0, 1.0))

    def test_normalize_clamps_out_of_bounds(self) -> None:
        monitors = [(0, 0, 100, 100)]
        self.assertEqual(normalize(-50, 250, monitors), (0.0, 1.0))

    def test_sampler_deadzone_filters_small_moves(self) -> None:
        coords = iter([(100, 100), (105, 102), (300, 100)])
        sampler = MouseSampler(
            monitors=[(0, 0, 1000, 1000)],
            get_pos=lambda: next(coords),
            deadzone=0.02,
        )
        first = sampler.sample()
        tiny = sampler.sample()
        big = sampler.sample()

        self.assertIsNotNone(first)
        self.assertIsNone(tiny)
        self.assertIsNotNone(big)
        assert big is not None
        self.assertAlmostEqual(big["x"], 0.3, places=2)

    def test_sampler_handles_none_position(self) -> None:
        sampler = MouseSampler(get_pos=lambda: None)
        self.assertIsNone(sampler.sample())


if __name__ == "__main__":
    unittest.main()

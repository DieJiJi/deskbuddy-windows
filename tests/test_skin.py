from pathlib import Path
import tempfile
import unittest

from deskbuddy_windows.skin import validate_skin_dir, validate_skin_manifest


class TestSkin(unittest.TestCase):
    def test_placeholder_skin_is_valid(self) -> None:
        root = Path(__file__).resolve().parent.parent
        errors = validate_skin_dir(root / "skins" / "xiaofeiyu-placeholder")
        self.assertEqual(errors, [])

    def test_missing_fields_reported(self) -> None:
        errors = validate_skin_manifest({"name": "broken"})
        self.assertTrue(any("version" in e for e in errors))
        self.assertTrue(any("frames" in e for e in errors))
        self.assertTrue(any("eye_anchor" in e for e in errors))

    def test_missing_skin_json_in_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            errors = validate_skin_dir(tmp)
            self.assertEqual(len(errors), 1)
            self.assertIn("skin.json", errors[0])


if __name__ == "__main__":
    unittest.main()

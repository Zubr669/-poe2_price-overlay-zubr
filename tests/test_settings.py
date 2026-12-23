import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from poe2price import hover


class SettingsTests(unittest.TestCase):
    def test_close_action_defaults_to_hide(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            with patch.object(hover, "settings_path", return_value=path):
                self.assertEqual(hover.load_close_action(), "hide")

    def test_close_action_persists_and_keeps_shortcut(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"hover_shortcut": "F10"}), encoding="utf-8")
            with patch.object(hover, "settings_path", return_value=path):
                self.assertEqual(hover.save_close_action("prompt"), "prompt")
                self.assertEqual(hover.load_close_action(), "prompt")
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["hover_shortcut"], "F10")
                self.assertEqual(saved["close_action"], "prompt")

    def test_window_size_defaults_smaller_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"close_action": "hide"}), encoding="utf-8")
            with patch.object(hover, "settings_path", return_value=path):
                self.assertEqual(
                    hover.load_window_geometry(),
                    (
                        hover.DEFAULT_WINDOW_WIDTH,
                        hover.DEFAULT_WINDOW_HEIGHT,
                        40,
                        40,
                    ),
                )
                self.assertLess(hover.DEFAULT_WINDOW_WIDTH, 560)
                self.assertLess(hover.DEFAULT_WINDOW_HEIGHT, 946)
                hover.save_window_geometry(500, 480, 60, 70)
                self.assertEqual(hover.load_window_geometry(), (500, 480, 60, 70))
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["close_action"], "hide")
                self.assertEqual(saved["window_width"], 500)

    def test_opacity_defaults_to_opaque_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"close_action": "hide"}), encoding="utf-8")
            with patch.object(hover, "settings_path", return_value=path):
                self.assertEqual(hover.load_opacity(), 1.0)
                self.assertEqual(hover.save_opacity(0.55), 0.55)
                self.assertEqual(hover.load_opacity(), 0.55)
                self.assertEqual(hover.save_opacity(0.1), hover.MIN_OPACITY)
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["close_action"], "hide")
                self.assertEqual(saved["opacity"], hover.MIN_OPACITY)

    def test_just_meter_defaults_off_and_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"opacity": 1.0}), encoding="utf-8")
            with patch.object(hover, "settings_path", return_value=path):
                self.assertFalse(hover.load_just_meter())
                self.assertTrue(hover.save_just_meter(True))
                self.assertTrue(hover.load_just_meter())
                saved = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(saved["opacity"], 1.0)
                self.assertTrue(saved["just_meter"])


if __name__ == "__main__":
    unittest.main()

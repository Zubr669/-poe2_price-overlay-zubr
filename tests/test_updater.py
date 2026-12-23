import tempfile
import unittest
from pathlib import Path

from poe2price.updater import check_and_install, latest_stable_release


class UpdaterTests(unittest.TestCase):
    def test_skips_draft_and_prerelease(self) -> None:
        releases = [
            {"tag_name": "v2.0.0-rc1", "draft": False, "prerelease": True},
            {"tag_name": "v1.9.0", "draft": True, "prerelease": False},
            {"tag_name": "v1.8.0", "draft": False, "prerelease": False},
        ]
        chosen = latest_stable_release(releases)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen["tag_name"], "v1.8.0")

    def test_no_stable_release_leaves_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "overlay.py"
            marker.write_text("keep\n", encoding="utf-8")
            (root / "VERSION").write_text("1.0.0\n", encoding="utf-8")
            result = check_and_install(
                root=root,
                fetch_json=lambda _url: [
                    {"tag_name": "v9.0.0", "draft": False, "prerelease": True},
                    {"tag_name": "v8.0.0", "draft": True, "prerelease": False},
                ],
            )
            self.assertEqual(result.status, "no_stable_release")
            self.assertIn("No stable GitHub release exists", result.message)
            self.assertFalse(result.installed)
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep\n")
            self.assertEqual((root / "VERSION").read_text(encoding="utf-8"), "1.0.0\n")

    def test_unreachable_leaves_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "overlay.py"
            marker.write_text("keep\n", encoding="utf-8")

            def fail(_url: str):
                raise RuntimeError("network down")

            result = check_and_install(root=root, fetch_json=fail)
            self.assertEqual(result.status, "unreachable")
            self.assertIn("GitHub is unreachable", result.message)
            self.assertEqual(marker.read_text(encoding="utf-8"), "keep\n")

    def test_already_up_to_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("1.2.0\n", encoding="utf-8")
            result = check_and_install(
                root=root,
                fetch_json=lambda _url: [
                    {"tag_name": "v1.2.0", "draft": False, "prerelease": False},
                ],
            )
            self.assertEqual(result.status, "up_to_date")
            self.assertIn("Already up to date", result.message)
            self.assertFalse(result.installed)


if __name__ == "__main__":
    unittest.main()

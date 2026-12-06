#!/usr/bin/env python3
"""OTA updates must not create partial installations of absent apps."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock


spec = importlib.util.spec_from_file_location(
    "mintkit_updater", Path(__file__).parent / "rootfs/launcher/updater.py"
)
updater = importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class AppUpdateTests(unittest.TestCase):
    def test_only_updates_installed_apps(self):
        with tempfile.TemporaryDirectory() as temp:
            games = Path(temp)
            installed = games / "installed"
            installed.mkdir()
            (installed / "game.json").write_text("{}")
            (installed / "main.py").write_text("old")
            partial = games / "partial"
            partial.mkdir()
            (partial / "main.py").write_text("partial")

            def download(url, dest):
                dest.write_text("updated")
                return True

            with mock.patch.object(updater, "APPS_DIR", games), \
                 mock.patch.object(updater, "download_file", side_effect=download) as fetch:
                self.assertEqual(updater.apply_app_update([
                    "installed/main.py", "partial/main.py", "absent/main.py"
                ]), [])
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual((installed / "main.py").read_text(), "updated")
            self.assertEqual((partial / "main.py").read_text(), "partial")
            self.assertFalse((games / "absent").exists())


if __name__ == "__main__":
    unittest.main()

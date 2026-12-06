#!/usr/bin/env python3
"""Focused tests for the user-configurable idle screen-sleep setting."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import test_screensaver as fakes


class SleepSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = {
            name: module for name, module in sys.modules.items()
            if name == "pygame" or name.startswith("pygame.")
            or name == "launcher" or name.startswith("launcher.")
        }
        fakes.install_fake_pygame()
        fakes.install_fake_launcher()
        cls.settings = fakes.load("launcher.settings", "settings.py")
        cls.screensaver = fakes.load("launcher.screensaver", "screensaver.py")
        cls.sleep_timer = fakes.load("launcher.sleep_timer", "sleep_timer.py")

    @classmethod
    def tearDownClass(cls):
        for name in list(sys.modules):
            if name == "pygame" or name.startswith("pygame.") or name == "launcher" or name.startswith("launcher."):
                del sys.modules[name]
        sys.modules.update(cls.modules)

    def setUp(self):
        settings, screensaver, sleep_timer = self.settings, self.screensaver, self.sleep_timer
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / "config.json"
        self.original_paths = settings.DATA_DIR, settings.CONFIG_FILE, sleep_timer.CONFIG_FILE, screensaver.CONFIG_FILE
        settings.DATA_DIR, settings.CONFIG_FILE = path.parent, path
        sleep_timer.CONFIG_FILE = screensaver.CONFIG_FILE = path
        screensaver._CFG.update(at=-1e9, data={})
        path.write_text(json.dumps({"theme": "dusk", "screensaver_secs": 90}))
        self.addCleanup(self.restore_paths)

    def restore_paths(self):
        settings, screensaver, sleep_timer = self.settings, self.screensaver, self.sleep_timer
        settings.DATA_DIR, settings.CONFIG_FILE, sleep_timer.CONFIG_FILE, screensaver.CONFIG_FILE = self.original_paths
        screensaver._CFG.update(at=-1e9, data={})

    def test_timeout_cycle_and_labels(self):
        settings = self.settings
        self.assertEqual(settings.next_sleep_timeout(0), 60)
        self.assertEqual(settings.next_sleep_timeout(125), 300)
        self.assertEqual(settings.next_sleep_timeout(3600), 0)
        self.assertEqual(settings.sleep_timeout_label(0), "Never")
        self.assertEqual(settings.sleep_timeout_label(300), "5 min")
        self.assertEqual(settings.sleep_timeout_label(125), "125 sec")

    def test_choice_preserves_settings_and_applies_on_charging(self):
        settings, screensaver = self.settings, self.screensaver
        settings.set_sleep_timeout(60)
        cfg = json.loads(settings.CONFIG_FILE.read_text())
        self.assertEqual(cfg["theme"], "dusk")
        self.assertEqual(cfg["sleep_timeout_secs"], 60)
        self.assertFalse(cfg["power_aware_sleep"])
        self.assertEqual(screensaver.sleep_timeout(60), 60)
        settings.set_sleep_timeout(0)
        screensaver._CFG["at"] = -1e9
        self.assertEqual(screensaver.sleep_timeout(0), 0)

    def test_timeout_reload_and_idle_deadline(self):
        settings, sleep_timer = self.settings, self.sleep_timer
        timer = sleep_timer.SleepTimer()
        self.assertEqual(timer.timeout(), 300)
        settings.set_sleep_timeout(60)
        timer.invalidate_config()
        self.assertEqual(timer.timeout(), 60)
        timer._last_activity = time.monotonic() - 61
        self.assertTrue(timer.tick(fakes.FakeSurface(), fakes.FakeClock()))
        timer.poke()
        self.assertFalse(timer.tick(fakes.FakeSurface(), fakes.FakeClock()))

    def test_screensaver_respects_selected_sleep_deadline(self):
        settings, screensaver, sleep_timer = self.settings, self.screensaver, self.sleep_timer
        settings.set_sleep_timeout(120)
        timer = sleep_timer.SleepTimer()
        timer._last_activity = time.monotonic() - 95
        with mock.patch.object(screensaver, "run", return_value="timeout") as run:
            self.assertTrue(screensaver.hook(timer, fakes.FakeSurface(), fakes.FakeClock()))
            self.assertTrue(24 < run.call_args.kwargs["max_secs"] <= 25)
        timer._last_activity = time.monotonic() - 95
        with mock.patch.object(screensaver, "run", return_value="wake"):
            self.assertFalse(screensaver.hook(timer, fakes.FakeSurface(), fakes.FakeClock()))
            self.assertLess(timer.idle_secs(), 1)

    def test_button_wakes_screen_sleep(self):
        pg = sys.modules["pygame"]
        power_states = []
        def wait(_delay):
            pg.event.post(fakes.FakeEvent(pg.KEYDOWN))
        with mock.patch.object(self.sleep_timer, "display_power",
                               side_effect=lambda state: power_states.append(state) or True):
            with mock.patch.object(pg.time, "wait", side_effect=wait):
                self.sleep_timer.sleep_now(fakes.FakeSurface())
        self.assertEqual(power_states, [0, 1])
        self.assertEqual(pg.event.get(), [])

    def test_saver_stops_music_only_when_it_starts(self):
        pg = sys.modules["pygame"]
        callback = mock.Mock()
        self.assertEqual(
            self.screensaver.run(fakes.FakeSurface(), fakes.FakeClock(),
                                 mode="off", before_start=callback),
            "skip",
        )
        callback.assert_not_called()
        pg.event.post(fakes.FakeEvent(pg.KEYDOWN))
        self.assertEqual(
            self.screensaver.run(fakes.FakeSurface(), fakes.FakeClock(),
                                 mode="bounce", before_start=callback),
            "wake",
        )
        callback.assert_called_once()


if __name__ == "__main__":
    unittest.main()

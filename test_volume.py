#!/usr/bin/env python3
"""Volume control discovery and failure handling."""
import subprocess
import sys
import unittest
from unittest import mock

import test_screensaver as fakes


class VolumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = {name: value for name, value in sys.modules.items()
                       if name == "pygame" or name.startswith("pygame.")
                       or name == "launcher" or name.startswith("launcher.")}
        fakes.install_fake_pygame()
        fakes.install_fake_launcher()
        cls.settings = fakes.load("launcher.settings", "settings.py")

    @classmethod
    def tearDownClass(cls):
        for name in list(sys.modules):
            if name == "pygame" or name.startswith("pygame.") or name == "launcher" or name.startswith("launcher."):
                del sys.modules[name]
        sys.modules.update(cls.modules)

    def setUp(self):
        self.settings._volume_control = None

    def test_uses_pcm_when_master_is_absent(self):
        settings = self.settings
        missing = subprocess.CalledProcessError(1, ["amixer"])
        with mock.patch.object(settings.subprocess, "check_output",
                               side_effect=[missing, "Front Left: Playback 255 [100%]"]):
            self.assertEqual(settings.get_volume(), 100)
        with mock.patch.object(settings.subprocess, "run") as run:
            self.assertTrue(settings.set_volume(95))
            self.assertEqual(run.call_args.args[0], ["amixer", "set", "PCM", "95%"])

    def test_reports_unavailable_and_set_failure(self):
        settings = self.settings
        with mock.patch.object(settings.subprocess, "check_output", side_effect=OSError("missing")):
            with self.assertLogs(settings.__name__, level="WARNING"):
                self.assertIsNone(settings.get_volume())
        settings._volume_control = "PCM"
        with mock.patch.object(settings.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "amixer")):
            with self.assertLogs(settings.__name__, level="WARNING"):
                self.assertFalse(settings.set_volume(30))


if __name__ == "__main__":
    unittest.main()

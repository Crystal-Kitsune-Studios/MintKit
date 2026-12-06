#!/usr/bin/env python3
"""Focused splash rendering and input checks without a display."""
import unittest
from unittest.mock import patch

import test_screensaver as fake


class SplashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        cls.modules = {name: value for name, value in sys.modules.items()
                       if name == "pygame" or name.startswith("pygame.")
                       or name == "launcher" or name.startswith("launcher.")}
        cls.pg = fake.install_fake_pygame()
        themes, _ = fake.install_fake_launcher()
        themes.get = lambda: {
            "bg": (16, 13, 28), "accent": (197, 163, 255),
            "white": (247, 241, 255), "dim": (182, 161, 203),
            "border": (73, 54, 104),
        }
        cls.splash = fake.load("launcher.splash", "splash.py")

    @classmethod
    def tearDownClass(cls):
        import sys
        for name in list(sys.modules):
            if name == "pygame" or name.startswith("pygame.") or name == "launcher" or name.startswith("launcher."):
                del sys.modules[name]
        sys.modules.update(cls.modules)

    def test_animation_reuses_surfaces_and_text(self):
        screen = fake.FakeSurface((800, 480))
        scene = self.splash.SplashScene(screen.get_size(), self.splash.th.get(), "MintKit 2.0")
        before = (fake.STATS["surfaces"], fake.STATS["renders"])
        for elapsed in range(0, 2500, 33):
            scene.draw(screen, 255, elapsed, 2500)
        self.assertEqual(before, (fake.STATS["surfaces"], fake.STATS["renders"]))

    def test_key_and_joystick_skip(self):
        for event_type in (self.pg.KEYDOWN, self.pg.JOYBUTTONDOWN):
            with self.subTest(event_type=event_type):
                self.pg.event.post(fake.FakeEvent(event_type))
                before = fake.STATS["flips"]
                self.splash.show(fake.FakeSurface(), fake.FakeClock())
                self.assertEqual(before, fake.STATS["flips"])

    def test_custom_image_bypasses_default_scene(self):
        image = fake.FakeSurface()
        times = iter((0, 100, 2600))
        with patch.object(type(self.splash.CUSTOM_IMG), "exists", return_value=True), \
             patch.object(self.pg, "image", create=True) as loader, \
             patch.object(self.pg.transform, "smoothscale", return_value=image, create=True), \
             patch.object(self.pg.time, "get_ticks", side_effect=lambda: next(times)), \
             patch.object(self.splash, "SplashScene") as scene:
            loader.load.return_value = image
            self.splash.show(fake.FakeSurface(), fake.FakeClock())
            loader.load.assert_called_once()
            scene.assert_not_called()


if __name__ == "__main__":
    unittest.main()

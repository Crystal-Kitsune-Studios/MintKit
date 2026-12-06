#!/usr/bin/env python3
"""Tests for menu music process ownership."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


path = Path(__file__).parent / "rootfs/launcher/menu_music.py"
spec = importlib.util.spec_from_file_location("menu_music_test", path)
menu_music = importlib.util.module_from_spec(spec)
spec.loader.exec_module(menu_music)


class MenuMusicTests(unittest.TestCase):
    def test_only_one_player_and_release_when_leaving_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            track = Path(tmp) / "menu.mp3"
            track.touch()
            process = mock.Mock()
            process.poll.return_value = None
            with mock.patch.object(menu_music.subprocess, "Popen", return_value=process) as popen:
                with mock.patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy", "MINTKIT_AUDIO": "alsa"}):
                    music = menu_music.MenuMusic(track)
                    music.sync(True)
                    music.sync(True)
                    self.assertEqual(popen.call_count, 1)
                    self.assertEqual(popen.call_args.kwargs["env"]["SDL_AUDIODRIVER"], "alsa")
                    music.sync(False)
                    process.terminate.assert_called_once()
                    process.wait.assert_called_once_with(timeout=3)
                    music.sync(True)
                    self.assertEqual(popen.call_count, 2)

    def test_force_stops_player_that_does_not_exit(self):
        music = menu_music.MenuMusic()
        music.process = mock.Mock()
        music.process.poll.return_value = None
        music.process.wait.side_effect = [subprocess.TimeoutExpired("player", 3), 0]
        process = music.process
        music.stop()
        process.kill.assert_called_once()
        self.assertIsNone(music.process)

    def test_player_failure_is_reported_once_per_activation(self):
        process = mock.Mock()
        process.poll.return_value = 1
        process.returncode = 1
        music = menu_music.MenuMusic()
        with mock.patch.object(menu_music.subprocess, "Popen", return_value=process):
            music.sync(True)
            with self.assertLogs(menu_music.LOG, level="WARNING") as logs:
                music.sync(True)
                music.sync(True)
        self.assertEqual(len(logs.output), 1)

    def test_missing_track_downloaded_for_ota_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            track = Path(tmp) / "menu.mp3"
            updater = mock.Mock()
            updater.fetch_missing_assets.side_effect = lambda names: track.touch()
            pygame = mock.Mock()
            pygame.error = RuntimeError
            pygame.mixer.music.get_busy.return_value = False
            with mock.patch.dict(sys.modules, {"updater": updater, "pygame": pygame}):
                self.assertEqual(menu_music.play(track), 0)
            updater.fetch_missing_assets.assert_called_once_with(("menu.mp3",))
            pygame.mixer.music.play.assert_called_once_with(-1)
            pygame.mixer.quit.assert_called_once()

    def test_missing_track_reports_download_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            track = Path(tmp) / "menu.mp3"
            with mock.patch.dict(sys.modules, {"updater": mock.Mock()}):
                with self.assertLogs(menu_music.LOG, level="ERROR"):
                    self.assertEqual(menu_music.play(track), 1)


if __name__ == "__main__":
    unittest.main()

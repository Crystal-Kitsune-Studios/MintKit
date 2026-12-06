#!/usr/bin/env python3
"""Play menu music in a separate process so games can own the audio device."""
import logging
import os
import subprocess
import sys
from pathlib import Path

TRACK = Path(__file__).resolve().parent / "assets" / "menu.mp3"
LOG = logging.getLogger(__name__)


class MenuMusic:
    def __init__(self, track=TRACK):
        self.track = Path(track)
        self.process = None
        self.active = False

    def sync(self, active):
        if active == self.active:
            if self.process is not None and self.process.poll() is not None:
                LOG.warning("Menu music player exited with status %s", self.process.returncode)
                self.process = None
            return
        self.active = active
        if not active:
            self.stop()
            return
        env = os.environ.copy()
        default_audio = "alsa" if sys.platform.startswith("linux") else env.get("SDL_AUDIODRIVER", "directsound")
        env["SDL_AUDIODRIVER"] = env.get("MINTKIT_AUDIO", default_audio)
        try:
            self.process = subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), str(self.track)],
                env=env,
            )
        except OSError:
            LOG.exception("Could not start the menu music player")

    def stop(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            self.process = None
        self.active = False


def play(track):
    if not track.is_file():
        from updater import fetch_missing_assets
        fetch_missing_assets((track.name,))
        if not track.is_file():
            LOG.error("Menu music track not found: %s", track)
            return 1
    import pygame
    try:
        pygame.mixer.init(frequency=48000, buffer=16384)
        pygame.mixer.music.load(str(track))
        pygame.mixer.music.set_volume(0.4)
        pygame.mixer.music.play(-1)
        while pygame.mixer.music.get_busy():
            pygame.time.wait(250)
    except pygame.error:
        LOG.exception("Menu music playback failed")
        return 1
    finally:
        pygame.mixer.quit()
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.exit(play(Path(sys.argv[1])))

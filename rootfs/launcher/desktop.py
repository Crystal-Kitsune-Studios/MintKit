#!/usr/bin/env python3
# rootfs/launcher/desktop.py -- Desktop Mode (OS built-in)
import json, os, time
from pathlib import Path
from . import themes as th
from . import app_style as style
import pygame

SCREEN_W, SCREEN_H = 640, 480
FPS      = 60
PAD      = 14
HEADER   = 36
FOOTER   = 34
TILE_W   = 100
TILE_H   = 90
TILE_COLS = 5

DATA_DIR  = Path(os.environ.get("MINTKIT_DATA", Path.home() / ".mintkit"))
PINS_FILE = DATA_DIR / "desktop_pins.json"

DEFAULT_PINS = [
    {"id": "crypt-raid",  "name": "Crypt Raid",  "icon": "⚔️"},
    {"id": "pixelcraft",  "name": "PixelCraft",   "icon": "🟩"},
    {"id": "retrocore",   "name": "RetroCore",    "icon": "🎮"},
    {"id": "pocketcast",  "name": "PocketCast",   "icon": "🎙️"},
    {"id": "mintdocs",    "name": "MintDocs",     "icon": "📖"},
    {"id": "mintcalc",    "name": "Calculator",   "icon": "🧮"},
]

def load_pins():
    if PINS_FILE.exists():
        try: return json.loads(PINS_FILE.read_text())
        except Exception: pass
    return DEFAULT_PINS


def run(screen, clock, launch_cb=None):
    """Desktop overlay. launch_cb(app_id) called when user selects an app."""
    global SCREEN_W, SCREEN_H
    SCREEN_W, SCREEN_H = screen.get_size()
    tile_w = (SCREEN_W - PAD * 2 - (TILE_COLS - 1) * 8) // TILE_COLS
    font_lg = pygame.font.SysFont("monospace", 18, bold=True)
    font_sm = pygame.font.SysFont("monospace", 13)
    font_ic = pygame.font.SysFont("monospace", 26)
    pygame.key.set_repeat(400, 60)

    pins = load_pins()
    cur  = 0

    running = True
    while running:
        clock.tick(FPS)
        p = th.get()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_RIGHT, pygame.K_d) and pins:
                    cur = (cur + 1) % len(pins)
                elif event.key in (pygame.K_LEFT, pygame.K_a) and pins:
                    cur = (cur - 1) % len(pins)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    cur = min(len(pins) - 1, cur + TILE_COLS)
                elif event.key in (pygame.K_UP, pygame.K_w):
                    cur = max(0, cur - TILE_COLS)
                elif event.key in (pygame.K_RETURN, pygame.K_z):
                    if launch_cb and pins:
                        launch_cb(pins[cur]["id"])
                    running = False
                elif event.key in (pygame.K_ESCAPE, pygame.K_HOME):
                    running = False

        screen.fill(p["bg"])

        # Header
        ct = font_lg.render(time.strftime("%H:%M"), True, p["dim"])
        style.header(screen, "Desktop", font_lg, p, HEADER, ct)

        # Tiles
        for i, pin in enumerate(pins):
            x = PAD + (i % TILE_COLS) * (tile_w + 8)
            y = HEADER + PAD + (i // TILE_COLS) * (TILE_H + 8)
            sel = (i == cur)
            style.card(screen, (x, y, tile_w, TILE_H), p, sel)
            pygame.draw.circle(screen, p["border"], (x + tile_w // 2, y + 31), 19)
            initials = "".join(word[0] for word in pin["name"].split()[:2]).upper()
            ic = font_lg.render(initials, True, p["accent"])
            screen.blit(ic, (x + tile_w // 2 - ic.get_width() // 2, y + 23))
            nm = font_sm.render(pin["name"][:14], True, p["white"] if sel else p["dim"])
            screen.blit(nm, (x + tile_w // 2 - nm.get_width() // 2, y + TILE_H - 18))

        # Footer
        pygame.draw.line(screen, p["border"], (0, SCREEN_H - FOOTER), (SCREEN_W, SCREEN_H - FOOTER))
        hx = 6
        for key, act in [("↑↓←→", "MOVE"), ("Z", "LAUNCH"), ("Home", "BACK")]:
            ki = font_sm.render(key, True, p["black"]); kw = ki.get_width() + 8
            pygame.draw.rect(screen, p["accent"], (hx, SCREEN_H - 26, kw, 18))
            screen.blit(ki, (hx + 4, SCREEN_H - 24)); hx += kw + 4
            ai = font_sm.render(act, True, p["dim"])
            screen.blit(ai, (hx, SCREEN_H - 24)); hx += ai.get_width() + 12

        pygame.display.flip()

    pygame.key.set_repeat(400, 60)
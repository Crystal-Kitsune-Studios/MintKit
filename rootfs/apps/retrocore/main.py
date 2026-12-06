#!/usr/bin/env python3
# rootfs/apps/retrocore/main.py  --  RetroCore v1.0
import os, sys, platform
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "launcher"))
import achievements

IS_LINUX = platform.system() == "Linux"
if IS_LINUX:
    os.environ.setdefault("SDL_VIDEODRIVER", "kmsdrm")
    os.environ.setdefault("SDL_AUDIODRIVER", "alsa")

import pygame
import mintfb
import themes as th
import app_style as style

SCREEN_W, SCREEN_H = 640, 480
FPS = 60
P = th.get()
BG, CARD, CARD_SEL = P["bg"], P["card"], style.selected_color(P)
ACCENT, DIM, WHITE, BORDER, BAR = P["accent"], P["dim"], P["white"], P["border"], P["bar"]

if IS_LINUX:
    ROMS_DIR = Path("/home/mintkit/roms")
else:
    ROMS_DIR = Path(__file__).parent / "roms"

EXT_MAP = {
    ".nes":  "NES",
    ".gb":   "GB",
    ".gbc":  "GBC",
    ".gba":  "GBA",
}

def scan_roms():
    if not ROMS_DIR.exists(): return []
    return sorted([p for p in ROMS_DIR.iterdir() if p.suffix.lower() in EXT_MAP])

def blit_c(surf, img, y):
    surf.blit(img, (SCREEN_W // 2 - img.get_width() // 2, y))

class RetroCore:
    def __init__(self, screen, fonts):
        self.screen = screen; self.fonts = fonts
        self.roms = scan_roms(); self.cur = 0
        self.msg = ""; self.msg_t = 0

    def launch_rom(self, path):
        # RetroCore delegates to system emulator backends.
        # On a real device this would exec into a libretro core.
        # For now, display a placeholder screen.
        self.msg = f"Loading {path.name}..."
        self.msg_t = FPS * 3
        achievements.unlock("retro_first_rom")

    def handle(self, ev):
        if self.msg_t > 0: self.msg_t -= 1
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_UP, pygame.K_w):    self.cur = max(0, self.cur - 1)
            elif ev.key in (pygame.K_DOWN, pygame.K_s): self.cur = min(max(0, len(self.roms) - 1), self.cur + 1)
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                if self.roms: self.launch_rom(self.roms[self.cur])
            elif ev.key == pygame.K_ESCAPE: return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        style.header(s, "RetroCore", self.fonts["menu"], P)

        if not self.roms:
            style.card(s, (55, 150, SCREEN_W - 110, 145), P)
            blit_c(s, self.fonts["menu"].render("Your retro library", True, WHITE), SCREEN_H // 2 - 30)
            blit_c(s, self.fonts["sm"].render(f"Add .nes .gb .gbc .gba to: {ROMS_DIR.name}/", True, DIM), SCREEN_H // 2)
            blit_c(s, self.fonts["sm"].render("or load from cartridge slot", True, DIM), SCREEN_H // 2 + 20)
        else:
            item_h = 52
            capacity = (SCREEN_H - 82) // item_h
            for row, i in enumerate(style.visible_range(len(self.roms), self.cur, capacity)):
                rom = self.roms[i]; y = 42 + row * item_h
                style.card(s, (8, y, SCREEN_W - 16, item_h - 4), P, i == self.cur)
                s.blit(self.fonts["menu"].render(rom.stem[:40], True, ACCENT if i == self.cur else WHITE), (16, y + 6))
                system = EXT_MAP.get(rom.suffix.lower(), "?")
                si = self.fonts["xs"].render(system, True, DIM)
                s.blit(si, (SCREEN_W - si.get_width() - 12, y + 8))

        if self.msg_t > 0:
            mi = self.fonts["sm"].render(self.msg, True, ACCENT)
            s.blit(mi, (SCREEN_W // 2 - mi.get_width() // 2, SCREEN_H - 50))

        pygame.draw.line(s, BORDER, (0, SCREEN_H - 34), (SCREEN_W, SCREEN_H - 34), 1)
        hx = 6
        for key, act in [("Z", "LAUNCH"), ("Esc", "EXIT")]:
            ki = self.fonts["xs"].render(key, True, (5,10,8)); kw = ki.get_width()+8
            pygame.draw.rect(s, ACCENT, (hx, SCREEN_H-26, kw, 18)); s.blit(ki, (hx+4, SCREEN_H-24)); hx += kw+4
            ai = self.fonts["xs"].render(act, True, DIM); s.blit(ai, (hx, SCREEN_H-24)); hx += ai.get_width()+16

def main():
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
    pygame.display.set_caption("RetroCore")
    clock = pygame.time.Clock()
    fonts = {
        "big":   pygame.font.SysFont("Courier New", 36, bold=True),
        "title": pygame.font.SysFont("Courier New", 24, bold=True),
        "menu":  pygame.font.SysFont("Courier New", 23, bold=True),
        "sm":    pygame.font.SysFont("Courier New", 16),
        "xs":    pygame.font.SysFont("Courier New", 12),
    }
    app = RetroCore(screen, fonts)
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: pygame.quit(); sys.exit()
            act, _ = app.handle(ev)
            if act == "back": pygame.quit(); sys.exit()
        app.draw()
        pygame.display.flip()
        clock.tick(FPS)

if __name__ == "__main__": main()
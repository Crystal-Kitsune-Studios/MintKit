#!/usr/bin/env python3
# rootfs/launcher/splash.py -- Boot splash (OS built-in)
import math
import os
from pathlib import Path
from . import themes as th
import pygame

SCREEN_W, SCREEN_H = 800, 480
DATA_DIR   = Path(os.environ.get("MINTKIT_DATA", Path.home() / ".mintkit"))
CUSTOM_IMG = DATA_DIR / "splash.png"
DEFAULT_MS = 2500   # how long to show splash (ms)

def _short_version(raw: str) -> str:
    """Turn 'MintKit 2.1.0 "Spearmint"' into 'v2.1.0 "Spearmint"'."""
    text = (raw or "").strip()
    if text.lower().startswith("mintkit"):
        text = text[len("mintkit"):].strip()
    if text and not text.startswith("v"):
        text = "v" + text
    return text


def _fallback_version() -> str:
    """Last resort: whatever the OTA updater last wrote. Never raises."""
    try:
        return _short_version((DATA_DIR / "version.txt").read_text().strip())
    except Exception:
        return ""


def _blend(a, b, amount):
    return tuple(int(x + (y - x) * amount) for x, y in zip(a, b))


class SplashScene:
    """Pre-render the artwork once; animate only small details during boot."""

    def __init__(self, size, palette, version):
        self.w, self.h = size
        self.p = palette
        self.scale = min(self.w / 800.0, self.h / 480.0)
        s = self.scale
        cx, cy = self.w // 2, int(self.h * 0.38)
        self.center = (cx, cy)
        self.radius = max(20, int(91 * s))
        bg, accent = palette["bg"], palette["accent"]
        self.base = pygame.Surface(size)
        self.base.fill(bg)
        self.frame = pygame.Surface(size)

        # A few broad bands and layered hills add depth without per-frame surfaces.
        for i in range(12):
            y = int(self.h * i / 12)
            shade = _blend(bg, accent, 0.02 + i * 0.004)
            pygame.draw.rect(self.base, shade, (0, y, self.w, self.h // 12 + 1))
        pygame.draw.polygon(self.base, _blend(bg, accent, 0.08), [
            (0, int(self.h * .78)), (int(self.w * .17), int(self.h * .64)),
            (int(self.w * .33), int(self.h * .77)), (int(self.w * .52), int(self.h * .61)),
            (int(self.w * .73), int(self.h * .78)), (int(self.w * .9), int(self.h * .65)),
            (self.w, int(self.h * .72)), (self.w, self.h), (0, self.h),
        ])
        pygame.draw.polygon(self.base, _blend(bg, accent, 0.13), [
            (0, int(self.h * .88)), (int(self.w * .22), int(self.h * .79)),
            (int(self.w * .43), int(self.h * .9)), (int(self.w * .68), int(self.h * .79)),
            (self.w, int(self.h * .88)), (self.w, self.h), (0, self.h),
        ])

        pygame.draw.circle(self.base, _blend(bg, accent, .07), (cx, cy), int(self.radius * 1.42))
        pygame.draw.circle(self.base, _blend(bg, accent, .14), (cx, cy), int(self.radius * 1.14))
        pygame.draw.circle(self.base, _blend(bg, accent, .04), (cx, cy), self.radius)
        pygame.draw.circle(self.base, _blend(bg, accent, .45), (cx, cy), self.radius, max(1, int(2 * s)))
        # A faceted leaf echoes the MintKit mark without an external asset.
        leaf = [
            (cx - int(35*s), cy + int(22*s)), (cx - int(27*s), cy - int(28*s)),
            (cx + int(34*s), cy - int(46*s)), (cx + int(24*s), cy + int(12*s)),
            (cx - int(9*s), cy + int(43*s)),
        ]
        pygame.draw.polygon(self.base, accent, leaf)
        pygame.draw.line(self.base, bg, (cx - int(20*s), cy + int(25*s)),
                         (cx + int(20*s), cy - int(24*s)), max(1, int(3*s)))
        pygame.draw.line(self.base, _blend(accent, palette["white"], .5),
                         (cx + int(1*s), cy - int(16*s)),
                         (cx + int(21*s), cy - int(28*s)), max(1, int(2*s)))

        title_font = pygame.font.SysFont("monospace", max(24, int(57*s)), bold=True)
        label_font = pygame.font.SysFont("monospace", max(10, int(17*s)), bold=True)
        small_font = pygame.font.SysFont("monospace", max(9, int(14*s)))
        title = title_font.render("MintKit", True, palette["white"])
        label = label_font.render("YOUR WORLD, READY TO PLAY", True, accent)
        version_img = small_font.render(_short_version(version) or _fallback_version(), True, palette["dim"])
        skip = small_font.render("PRESS ANY BUTTON TO SKIP", True, palette["dim"])
        for img, y in ((title, .61), (label, .72), (version_img, .78), (skip, .91)):
            self.base.blit(img, (cx - img.get_width() // 2, int(self.h * y)))

        self.stars = [
            (int(self.w*x), int(self.h*y), phase)
            for x, y, phase in (
                (.13,.21,0), (.22,.12,1), (.31,.28,2), (.10,.49,3),
                (.72,.20,4), (.83,.12,5), (.89,.40,6), (.75,.50,7),
                (.19,.54,8), (.62,.09,9),
            )
        ]
        self.orbit_color = _blend(bg, accent, .55)

    def draw(self, screen, alpha, elapsed_ms, duration_ms):
        self.frame.blit(self.base, (0, 0))
        t = elapsed_ms / 1000.0
        for x, y, phase in self.stars:
            bright = math.sin(t * 3 + phase) > 0.35
            pygame.draw.circle(self.frame, self.p["accent"] if bright else self.orbit_color,
                               (x, y), max(1, int((2 if bright else 1) * self.scale)))
        cx, cy = self.center
        angle = t * 1.5
        orbit = int(self.radius * 1.27)
        for phase in (0, math.pi):
            x = cx + int(math.cos(angle + phase) * orbit)
            y = cy + int(math.sin(angle + phase) * orbit * .55)
            pygame.draw.circle(self.frame, self.p["accent"], (x, y), max(2, int(3*self.scale)))
        progress = max(0.0, min(1.0, elapsed_ms / max(1, duration_ms)))
        width = int(self.w * .28)
        x, y = (self.w - width) // 2, int(self.h * .84)
        pygame.draw.rect(self.frame, self.p["border"], (x, y, width, max(2, int(4*self.scale))))
        pygame.draw.rect(self.frame, self.p["accent"],
                         (x, y, int(width * progress), max(2, int(4*self.scale))))
        self.frame.set_alpha(alpha if alpha < 255 else None)
        screen.blit(self.frame, (0, 0))


def show(screen, clock, duration_ms: int = DEFAULT_MS, version: str = ""):
    """
    Show the boot splash for duration_ms milliseconds.
    Pressing any key or button skips it early.
    """
    p = th.get()
    SCREEN_W, SCREEN_H = screen.get_size()

    # Try custom image first
    img = None
    if CUSTOM_IMG.exists():
        try:
            raw = pygame.image.load(str(CUSTOM_IMG)).convert()
            img = pygame.transform.smoothscale(raw, (SCREEN_W, SCREEN_H))
        except Exception:
            img = None
    scene = None if img is not None else SplashScene(screen.get_size(), p, version)

    start    = pygame.time.get_ticks()
    fade_dur = 400   # ms to fade in

    while True:
        clock.tick(30)
        now     = pygame.time.get_ticks()
        elapsed = now - start

        for event in pygame.event.get():
            if event.type in (pygame.KEYDOWN, pygame.JOYBUTTONDOWN):
                return   # skip on input

        if elapsed >= duration_ms:
            return

        # Fade in
        alpha = int(255 * elapsed / fade_dur) if elapsed < fade_dur else 255

        screen.fill(p["bg"])

        if img:
            img.set_alpha(alpha)
            screen.blit(img, (0, 0))
        else:
            scene.draw(screen, alpha, elapsed, duration_ms)

        pygame.display.flip()
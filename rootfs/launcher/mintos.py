#!/usr/bin/env python3
# rootfs/launcher/mintos.py  --  MintKit OS launcher v1.3.0 "Foxfire" (OS built-ins integrated)
import os, sys, json, subprocess, platform, datetime, shutil
from pathlib import Path

IS_LINUX = platform.system() == "Linux"
if IS_LINUX:
    os.environ.setdefault("SDL_VIDEODRIVER", "offscreen")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    # Hide TTY cursor bleeding onto fb0
    try:
        open("/sys/class/graphics/fbcon/cursor_blink", "w").write("0")
    except Exception:
        pass
else:
    os.environ.setdefault("SDL_VIDEODRIVER", "windows")
    os.environ.setdefault("SDL_AUDIODRIVER", "directsound")

import pygame
import numpy as _np

from launcher import mintfb  # noqa: F401  -- patches pygame.display.flip

# ── OS built-in imports ────────────────────────────────────────────────────
from launcher.splash  import show   as show_splash
from launcher.sleep_timer import SleepTimer
from launcher.battery import draw_bar as draw_battery
from launcher         import desktop
from launcher         import overlay
from launcher         import parental
from launcher         import themes        as th
from launcher         import achievements
from launcher         import scores
from launcher         import friends_ui
from launcher         import settings      as settings_ui
from launcher         import mintshell
from launcher         import screenshot    as sc
from launcher         import savestates
from launcher         import sideload
from launcher         import mintcalc
from launcher.menu_music import MenuMusic

# --- Paths ---
if IS_LINUX:
    DATA_DIR  = Path("/home/mintkit/.mintkit")
    GAMES_DIR = Path("/home/mintkit/games")
    MEDIA_DIR = Path("/home/mintkit/Music")
else:
    DATA_DIR  = Path(__file__).parent / "data"
    GAMES_DIR = Path(__file__).parent / "games"
    MEDIA_DIR = Path(__file__).parent / "media"

for d in (DATA_DIR, GAMES_DIR, MEDIA_DIR):
    d.mkdir(parents=True, exist_ok=True)

FRIENDS_FILE = DATA_DIR / "friends.json"
CATALOG_FILE = DATA_DIR / "catalog.json"

VERSION = 'MintKit 3.2.0 "Chocolate Mint"'

# --- First boot setup gate ---
SETUP_FLAG   = Path("/home/mintkit/.setup-complete")
SETUP_SCRIPT = Path("/home/mintkit/launcher/mintsetup.py")
if IS_LINUX and SETUP_SCRIPT.exists() and not SETUP_FLAG.exists():
    subprocess.run([sys.executable, str(SETUP_SCRIPT)])
STORE_URL = "crystal-kitsune-studios.com"

# ── Device ID (stable across reboots) ────────────────────────────────────
import hashlib as _hl
from launcher.inputbridge import start as start_input_bridge
start_input_bridge()
def _get_device_id() -> str:
    mid = Path("/etc/machine-id")
    if mid.exists(): return mid.read_text().strip()[:16]
    import uuid; return _hl.md5(uuid.getnode().to_bytes(6, "big")).hexdigest()[:16]
DEVICE_ID = _get_device_id()

SCREEN_W, SCREEN_H = 800, 480
FPS = 60

RED  = (220,  60,  60)   # fixed — not theme-able
GOLD = (240, 200,  60)   # fixed — not theme-able

# Theme-driven palette globals — updated by _refresh_palette()
BG = CARD = CARD_SEL = BORDER = ACCENT = DIM = WHITE = BLACK = (0, 0, 0)  # overwritten below

# ── Text surface cache ────────────────────────────────────────────────────
# font.render() allocates a new Surface every call. At 60 fps this creates
# thousands of short-lived objects per second and causes a runaway memory
# leak. _r() caches by (font_key, text, color) and returns the same Surface
# on repeat calls. _refresh_palette() clears it so colors update on theme
# change. This alone drops ~1.8 MB/s of allocation to near-zero.
_font_cache: dict = {}

def _r(fonts, key, text, color):
    """Cached font.render — never allocates the same surface twice."""
    k = (key, text, color)
    if k not in _font_cache:
        _font_cache[k] = fonts[key].render(text, True, color)
    return _font_cache[k]

def _refresh_palette():
    """Pull color globals from the active theme. Call at startup and after theme change."""
    global BG, CARD, CARD_SEL, BORDER, ACCENT, DIM, WHITE, BLACK
    p = th.get()
    BG       = p["bg"]
    CARD     = p["card"]
    CARD_SEL = tuple(min(255, c + 10) for c in p["card"])
    BORDER   = p["border"]
    ACCENT   = p["accent"]
    DIM      = p["dim"]
    WHITE    = p["white"]
    BLACK    = p["black"]
    _font_cache.clear()  # invalidate cached surfaces — colors have changed

_refresh_palette()  # initialise from active theme at import time

BUILTIN_CATALOG = [
    {"id": "crystal-browser", "name": "Crystal Browser",  "developer": "CKS",        "category": "app",  "price": 0,    "desc": "Lightweight web browser for PocketMint."},
    {"id": "crypt-raid",      "name": "Crypt Raid",        "developer": "CKS",        "category": "game", "price": 0,    "desc": "Roguelike dungeon crawler."},
    {"id": "pixelcraft",      "name": "PixelCraft",        "developer": "NeonByte",   "category": "game", "price": 2.99, "desc": "Pixel art building sandbox."},
    {"id": "chiptune",        "name": "ChipTune Player",   "developer": "RetroAudio", "category": "media","price": 0,    "desc": "Play .xm/.mod tracker files."},
    {"id": "retrocore",       "name": "RetroCore",         "developer": "OpenEmu CKS","category": "emu",  "price": 0,    "desc": "NES/GB/GBC/GBA emulator."},
    {"id": "pocketdraw",      "name": "PocketDraw",        "developer": "SketchWare", "category": "app",  "price": 1.99, "desc": "Pixel art drawing app."},
    {"id": "mintnotes",       "name": "MintNotes",         "developer": "CKS",        "category": "app",  "price": 0,    "desc": "Simple note-taking app."},
    {"id": "mintcalc",        "name": "MintCalc",          "developer": "CKS",        "category": "app",  "price": 0,    "desc": "Built-in calculator with basic and scientific modes."},
]


def load_catalog():
    if CATALOG_FILE.exists():
        try: return json.loads(CATALOG_FILE.read_text())
        except Exception: pass
    return BUILTIN_CATALOG

def load_friends():
    if FRIENDS_FILE.exists():
        try: return json.loads(FRIENDS_FILE.read_text())
        except Exception: pass
    return []

def save_friends(friends): FRIENDS_FILE.write_text(json.dumps(friends, indent=2))

def load_games():
    if not GAMES_DIR.exists(): return []
    games = []
    for p in sorted(GAMES_DIR.iterdir()):
        m = p / "game.json"
        if p.is_dir() and m.exists():
            try:
                info = json.loads(m.read_text()); info["path"] = p; games.append(info)
            except Exception: pass
    return games

def is_installed(app_id): return (GAMES_DIR / app_id / "game.json").is_file()

APP_SERVER = "https://pocketmint.crystal-kitsune-studios.com/apps"

def install_app(app):
    import urllib.request, zipfile, io
    dest = GAMES_DIR / app["id"]
    dest.mkdir(exist_ok=True)
    zip_url = f"{APP_SERVER}/{app['id']}.zip"
    try:
        with urllib.request.urlopen(
            urllib.request.Request(zip_url, headers={"User-Agent": "MintKit/1.0"}),
            timeout=15
        ) as r:
            data = r.read()
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            zf.extractall(dest)
    except Exception as e:
        meta = {k: v for k, v in app.items() if k != "icon"}; meta["entry"] = "main.py"
        (dest / "game.json").write_text(json.dumps(meta, indent=2))
        (dest / "main.py").write_text(f'print("Install failed: {e}")')

def uninstall_app(app_id):
    dest = GAMES_DIR / app_id
    if dest.exists(): shutil.rmtree(dest)

def app_env():
    """Environment handed to launched apps.

    Apps render through launcher/mintfb.py, which blits to /dev/fb0, because
    vc4-fkms-v3d blocks SDL kmsdrm on this board. The launcher runs with
    SDL_AUDIODRIVER=dummy, so audio is re-enabled here for apps.
    """
    env = os.environ.copy()
    env["SDL_VIDEODRIVER"] = "offscreen"
    env["SDL_AUDIODRIVER"] = os.environ.get("MINTKIT_AUDIO", "alsa")
    env["MINTKIT_LAUNCHER"] = str(Path(__file__).resolve().parent)
    env["MINTKIT_DATA"] = str(DATA_DIR)
    env["MINTKIT_CHILD_APP"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in [str(Path(__file__).resolve().parent), env.get("PYTHONPATH", "")] if p
    )
    return env


def launch(game, screen=None, clock=None):
    """Launch a game. Checks parental controls if restricted. Logs playtime."""
    if game.get("restricted") and parental.is_locked(game.get("id", "")):
        if screen and clock:
            if not parental.prompt_pin(screen, clock):
                return  # blocked
        else:
            return  # no display context — block silently
    if parental.check_time_limit():
        return  # daily limit hit
    entry = game["path"] / game.get("entry", "main.py")
    subprocess.run(
        [sys.executable, str(entry)],
        cwd=str(game["path"]),
        env=app_env(),
    )
    parental.record_session(0.0)  # placeholder; real tracking done per-game
    # ── Achievement: first app launched ────────────────────────────────────
    achievements.unlock("app_installed")
    # ── Now Playing card — fire-and-forget push ──────────────────────────────
    import threading as _thr, urllib.request as _ureq, json as _jmod
    def _push_now_playing(game_id):
        try:
            body = _jmod.dumps({"device_id": DEVICE_ID, "game_id": game_id}).encode()
            req  = _ureq.Request(
                "https://pocketmint.crystal-kitsune-studios.com/api/now-playing",
                data=body, headers={"Content-Type": "application/json"}, method="POST"
            )
            _ureq.urlopen(req, timeout=3)
        except Exception:
            pass  # offline — silently skip
    _thr.Thread(target=_push_now_playing, args=(game["id"],), daemon=True).start()

def scan_media():
    exts = {".mp3", ".ogg", ".wav", ".flac", ".xm", ".mod"}
    return sorted([p for p in MEDIA_DIR.iterdir() if p.suffix.lower() in exts]) if MEDIA_DIR.exists() else []


# --- Drawing helpers ---
def _net_label():
    """Detect active network interface and return a short label."""
    for iface, label in (("eth0", "ETH"), ("usb0", "ETH"), ("wlan0", "WiFi")):
        try:
            with open(f"/sys/class/net/{iface}/operstate") as _f:
                if _f.read().strip() == "up":
                    return label
        except Exception:
            pass
    return "Net"

def blit_c(surf, img, y):
    surf.blit(img, (SCREEN_W // 2 - img.get_width() // 2, y))

def draw_status_bar(surf, fonts):
    for i in range(3): pygame.draw.rect(surf, ACCENT, (8 + i * 13, 7, 9, 14))
    pygame.draw.rect(surf, ACCENT, (47, 10, 3, 8))
    blit_c(surf, _r(fonts, "title", "MintKit", ACCENT), 4)
    now = datetime.datetime.now().strftime("%H:%M")
    info = _r(fonts, "sm", f"{_net_label()}  {now}", ACCENT)
    surf.blit(info, (SCREEN_W - info.get_width() - 8, 8))
    # Battery indicator (right of clock, drawn over it if no battery detected)
    draw_battery(surf, fonts["xs"], SCREEN_W - info.get_width() - 56, 8)
    pygame.draw.line(surf, BORDER, (0, 28), (SCREEN_W, 28), 1)

def draw_section(surf, fonts, label):
    blit_c(surf, _r(fonts, "sm", label, ACCENT), 32)
    pygame.draw.line(surf, BORDER, (0, 50), (SCREEN_W, 50), 1)

def draw_hints(surf, fonts, hints):
    pygame.draw.line(surf, BORDER, (0, SCREEN_H - 34), (SCREEN_W, SCREEN_H - 34), 1)
    x = 6
    for key, action in hints:
        ki = _r(fonts, "xs", key, BLACK)
        kw = ki.get_width() + 8
        pygame.draw.rect(surf, ACCENT, (x, SCREEN_H - 26, kw, 18))
        surf.blit(ki, (x + 4, SCREEN_H - 24)); x += kw + 4
        ai = _r(fonts, "xs", action, DIM)
        surf.blit(ai, (x, SCREEN_H - 24)); x += ai.get_width() + 16


def _visible_range(count, selected, capacity):
    """Keep the selected row visible without shrinking the text."""
    start = max(0, min(selected - capacity + 1, count - capacity))
    return range(start, min(count, start + capacity))


def _list_card(surface, x, y, width, height, selected):
    pygame.draw.rect(surface, CARD_SEL if selected else CARD,
                     (x, y, width, height), border_radius=8)
    pygame.draw.rect(surface, ACCENT if selected else BORDER,
                     (x, y, width, height), 1, border_radius=8)
    if selected:
        pygame.draw.rect(surface, ACCENT, (x, y + 8, 3, height - 16), border_radius=2)


# ===================== SCREENS =====================

class MainMenu:
    def __init__(self, screen, fonts, games):
        self.screen = screen; self.fonts = fonts; self.games = games; self.cur = 0
        self.ota = None  # set from main() after OtaManager is created
        self.volume = settings_ui.get_volume()

    def items(self):
        n = len(self.games)
        return [
            ("LIBRARY",    f"{n} title{'s' if n != 1 else ''} installed"),
            ("POCKETMALL", "Discover new titles"),
            ("FRIENDS",    None),
            ("MEDIA",      None),
            ("SETTINGS",   VERSION),
        ]

    def handle(self, ev):
        items = self.items()
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_DOWN, pygame.K_s):   self.cur = (self.cur + 1) % len(items)
            elif ev.key in (pygame.K_UP, pygame.K_w):   self.cur = (self.cur - 1) % len(items)
            elif ev.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                current = settings_ui.get_volume()
                if current is None:
                    self.volume = None
                else:
                    delta = -5 if ev.key in (pygame.K_LEFT, pygame.K_a) else 5
                    requested = max(0, min(100, current + delta))
                    self.volume = settings_ui.get_volume() if settings_ui.set_volume(requested) else None
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                return "select", items[self.cur][0]
            elif ev.key == pygame.K_u:
                if self.ota and self.ota.update_available and not self.ota.applying:
                    self.ota.start_apply()
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts)
        s.blit(_r(self.fonts, "xs", "YOUR CONSOLE", DIM), (16, 36))
        s.blit(_r(self.fonts, "menu", "Welcome back", WHITE), (16, 50))

        items = self.items()
        descriptions = {
            "LIBRARY": ("Your collection, ready to play.", "Choose a title and jump right in."),
            "POCKETMALL": ("Find something new to play.", "Browse games, apps, and more."),
            "FRIENDS": ("Your player community.", "See friends and connect with others."),
            "MEDIA": ("Take your soundtrack with you.", "Listen to music stored on your device."),
            "SETTINGS": ("Make MintKit feel like yours.", "Tune your display, sound, and themes."),
        }

        # Keep the five destinations visible together for quick controller navigation.
        nav_x, nav_y, nav_w, nav_h, nav_gap = 16, 106, 234, 46, 7
        s.blit(_r(self.fonts, "xs", "MENU", DIM), (nav_x, 88))
        for i, (label, sub) in enumerate(items):
            y = nav_y + i * (nav_h + nav_gap)
            selected = i == self.cur
            row = pygame.Rect(nav_x, y, nav_w, nav_h)
            pygame.draw.rect(s, CARD_SEL if selected else CARD, row, border_radius=6)
            if selected:
                pygame.draw.rect(s, ACCENT, row, 1, border_radius=6)
                pygame.draw.rect(s, ACCENT, (nav_x, y + 9, 3, nav_h - 18), border_radius=2)
            s.blit(_r(self.fonts, "sm", label, ACCENT if selected else WHITE), (nav_x + 14, y + 5))
            s.blit(_r(self.fonts, "xs", sub or "OPEN", DIM), (nav_x + 14, y + 25))

        # A focused detail card makes the selected destination clear without hiding the menu.
        card = pygame.Rect(266, 88, SCREEN_W - 282, 274)
        pygame.draw.rect(s, CARD, card, border_radius=10)
        pygame.draw.rect(s, BORDER, card, 1, border_radius=10)
        pygame.draw.rect(s, ACCENT, (card.x + 18, card.y + 18, 30, 3), border_radius=2)
        label = items[self.cur][0]
        title, detail = descriptions[label]
        s.blit(_r(self.fonts, "xs", "NOW SELECTED", DIM), (card.x + 18, card.y + 31))
        s.blit(_r(self.fonts, "big", label, WHITE), (card.x + 18, card.y + 50))
        s.blit(_r(self.fonts, "sm", title, ACCENT), (card.x + 18, card.y + 106))
        s.blit(_r(self.fonts, "xs", detail, DIM), (card.x + 18, card.y + 134))

        # Simple controller artwork reinforces that the home screen is gamepad-first.
        pad = pygame.Rect(card.right - 120, card.y + 150, 82, 48)
        pygame.draw.rect(s, BORDER, pad, border_radius=14)
        pygame.draw.rect(s, BG, pad.inflate(-4, -4), border_radius=12)
        cx, cy = pad.x + 21, pad.centery
        pygame.draw.rect(s, ACCENT, (cx - 9, cy - 2, 18, 4), border_radius=2)
        pygame.draw.rect(s, ACCENT, (cx - 2, cy - 9, 4, 18), border_radius=2)
        pygame.draw.circle(s, ACCENT, (pad.right - 23, cy - 5), 4)
        pygame.draw.circle(s, DIM, (pad.right - 35, cy + 6), 4)

        action = pygame.Rect(card.x + 18, card.bottom - 55, 164, 34)
        pygame.draw.rect(s, ACCENT, action, border_radius=6)
        s.blit(_r(self.fonts, "xs", "Z   OPEN SECTION", BLACK), (action.x + 12, action.y + 10))

        stats_y = 375
        stats = [
            (16, 234, "YOUR LIBRARY", f"{len(self.games)} INSTALLED"),
            (266, SCREEN_W - 282, "VOLUME  < / >", "UNAVAILABLE" if self.volume is None else f"{self.volume}%"),
        ]
        for x, width, heading, value in stats:
            tile = pygame.Rect(x, stats_y, width, 43)
            pygame.draw.rect(s, CARD, tile, border_radius=6)
            s.blit(_r(self.fonts, "xs", heading, DIM), (x + 12, stats_y + 4))
            s.blit(_r(self.fonts, "xs", value, ACCENT), (x + 12, stats_y + 23))
        if self.volume is not None:
            bx, by, bw = SCREEN_W - 170, stats_y + 21, 130
            pygame.draw.rect(s, BORDER, (bx, by, bw, 5), border_radius=2)
            pygame.draw.rect(s, ACCENT, (bx, by, int(bw * self.volume / 100), 5), border_radius=2)

        # OTA notification bar
        if self.ota and self.ota.update_available and not self.ota.applying:
            v = self.ota.remote_info.get("version", "?")
            pygame.draw.rect(s, (13, 45, 22), (0, SCREEN_H - 58, SCREEN_W, 20))
            pygame.draw.line(s, ACCENT, (0, SCREEN_H - 58), (SCREEN_W, SCREEN_H - 58), 1)
            msg = f"UPDATE AVAILABLE  v{v}  --  Press U to install"
            blit_c(s, _r(self.fonts, "xs", msg, ACCENT), SCREEN_H - 54)
        if self.ota and (self.ota.applying or getattr(self.ota, "fail_notice", "")):
            pygame.draw.rect(s, ((60, 16, 16) if getattr(self.ota, "fail_notice", "") else (13, 45, 22)), (0, SCREEN_H - 58, SCREEN_W, 20))
            pygame.draw.line(s, ACCENT, (0, SCREEN_H - 58), (SCREEN_W, SCREEN_H - 58), 1)
            blit_c(s, _r(self.fonts, "xs", getattr(self.ota, "fail_notice", "") or "Downloading update...", DIM), SCREEN_H - 54)
        if self.ota and self.ota.apply_result:
            success, version = self.ota.apply_result
            self.ota.apply_result = None
            self.ota.restart_launcher() if success else setattr(self.ota, "fail_notice", "Update %s failed: %s" % (version, ", ".join(self.ota.failed_files[:3]) or "unknown reason"))
        draw_hints(s, self.fonts, [("Z/Enter", "SELECT"), ("←/→", "VOLUME"), ("X/Esc", "BACK")])


class Library:
    def __init__(self, screen, fonts, games):
        self.screen = screen; self.fonts = fonts; self.games = games; self.cur = 0

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_DOWN, pygame.K_s):   self.cur = (self.cur + 1) % max(1, len(self.games))
            elif ev.key in (pygame.K_UP, pygame.K_w):   self.cur = (self.cur - 1) % max(1, len(self.games))
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                if self.games: return "launch", self.games[self.cur]
            elif ev.key in (pygame.K_ESCAPE, pygame.K_x): return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts); draw_section(s, self.fonts, "LIBRARY")
        if not self.games:
            _list_card(s, 100, 145, SCREEN_W - 200, 140, False)
            blit_c(s, _r(self.fonts, "menu", "Your library is waiting", WHITE), 180)
            blit_c(s, _r(self.fonts, "sm", "Browse PocketMall to install your first title", DIM), 215)
        else:
            self.cur = min(self.cur, len(self.games) - 1)
            indices = _visible_range(len(self.games), self.cur, 5)
            for row, i in enumerate(indices):
                g = self.games[i]; y = 62 + row * 70
                _list_card(s, 16, y, SCREEN_W - 32, 62, i == self.cur)
                pygame.draw.rect(s, BORDER, (28, y + 10, 42, 42), border_radius=8)
                initial = _r(self.fonts, "menu", g.get("name", "?")[:1].upper(), ACCENT)
                s.blit(initial, (49 - initial.get_width() // 2, y + 20))
                s.blit(_r(self.fonts, "menu", g.get("name", g["path"].name)[:45], WHITE), (82, y + 8))
                s.blit(_r(self.fonts, "sm", g.get("developer", "")[:55], DIM), (82, y + 36))
                s.blit(_r(self.fonts, "sm", "PLAY  >", ACCENT if i == self.cur else DIM),
                       (SCREEN_W - 86, y + 23))
        draw_hints(s, self.fonts, [("Z/Enter", "LAUNCH"), ("X/Esc", "BACK")])


class PocketMall:
    CATS = ["ALL", "GAME", "APP", "EMU", "MEDIA"]

    def __init__(self, screen, fonts):
        self.screen   = screen; self.fonts = fonts
        self.catalog  = load_catalog()
        self.cat_idx  = 0; self.cur = 0; self.detail = None
        self.msg = ""; self.msg_t = 0
        self.purchase_url = None; self.purchase_app = None
        self.purchase_qr  = None; self.polling = False; self.poll_t = 0

    def filtered(self):
        cat = self.CATS[self.cat_idx]
        return self.catalog if cat == "ALL" else [a for a in self.catalog if a["category"].upper() == cat]

    def handle(self, ev):
        if self.msg_t > 0: self.msg_t -= 1
        if ev.type == pygame.KEYDOWN:
            if self.detail:
                app = self.detail
                if ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                    if is_installed(app["id"]):
                        uninstall_app(app["id"]); self.msg = f"Uninstalled {app['name']}"
                    elif app["price"] > 0:
                        self.msg = f"Purchase required (${app['price']:.2f})"
                    else:
                        install_app(app); self.msg = f"Installed {app['name']}"
                    self.msg_t = FPS * 3; self.detail = None
                elif ev.key in (pygame.K_ESCAPE, pygame.K_x): self.detail = None
            else:
                items = self.filtered()
                if ev.key in (pygame.K_DOWN, pygame.K_s):   self.cur = (self.cur + 1) % max(1, len(items))
                elif ev.key in (pygame.K_UP, pygame.K_w):   self.cur = (self.cur - 1) % max(1, len(items))
                elif ev.key in (pygame.K_LEFT, pygame.K_a):  self.cat_idx = (self.cat_idx - 1) % len(self.CATS); self.cur = 0
                elif ev.key in (pygame.K_RIGHT, pygame.K_d): self.cat_idx = (self.cat_idx + 1) % len(self.CATS); self.cur = 0
                elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                    if items: self.detail = items[self.cur]
                elif ev.key in (pygame.K_ESCAPE, pygame.K_x):
                    if self.purchase_url:
                        self.purchase_url = self.purchase_app = self.purchase_qr = None
                        self.polling = False
                    else: return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts); draw_section(s, self.fonts, "POCKETMALL")
        if self.detail: self._draw_detail(s)
        else: self._draw_list(s)
        if self.msg_t > 0:
            mi = self.fonts["sm"].render(self.msg, True, ACCENT)
            mx = SCREEN_W // 2 - mi.get_width() // 2
            pygame.draw.rect(s, CARD_SEL, (mx - 8, SCREEN_H - 58, mi.get_width() + 16, 20))
            s.blit(mi, (mx, SCREEN_H - 56))

    def _draw_list(self, s):
        tab_w = SCREEN_W // len(self.CATS)
        for i, cat in enumerate(self.CATS):
            x = i * tab_w
            pygame.draw.rect(s, CARD_SEL if i == self.cat_idx else CARD, (x, 54, tab_w - 1, 18))
            if i == self.cat_idx: pygame.draw.rect(s, ACCENT, (x, 54, tab_w - 1, 18), 1)
            t = _r(self.fonts, "xs", cat, ACCENT if i == self.cat_idx else DIM)
            s.blit(t, (x + tab_w // 2 - t.get_width() // 2, 57))
        items = self.filtered()
        if not items:
            blit_c(s, _r(self.fonts, "menu", "No titles in this category", DIM), SCREEN_H // 2)
        else:
            self.cur = min(self.cur, len(items) - 1)
            for row, i in enumerate(_visible_range(len(items), self.cur, 5)):
                app = items[i]; y = 82 + row * 68
                _list_card(s, 16, y, SCREEN_W - 32, 60, i == self.cur)
                s.blit(_r(self.fonts, "menu", app["name"][:42], WHITE), (32, y + 7))
                price = "FREE" if app["price"] == 0 else f"${app['price']:.2f}"
                pi = _r(self.fonts, "xs", price, ACCENT if app["price"] == 0 else GOLD)
                s.blit(pi, (SCREEN_W - pi.get_width() - 45, y + 20))
                if is_installed(app["id"]):
                    ci = _r(self.fonts, "xs", "✓", ACCENT)
                    s.blit(ci, (SCREEN_W - 30, y + 20))
                s.blit(_r(self.fonts, "sm", app["developer"][:42], DIM), (32, y + 36))
        draw_hints(s, self.fonts, [("←/→", "CATEGORY"), ("Z/Enter", "DETAILS"), ("X/Esc", "BACK")])

    def _draw_detail(self, s):
        app = self.detail; y = 60
        _list_card(s, 16, y, SCREEN_W - 32, SCREEN_H - 112, False)
        s.blit(_r(self.fonts, "menu", app["name"], WHITE), (32, y + 16))
        s.blit(_r(self.fonts, "sm", app["developer"], DIM), (32, y + 40))
        ci = _r(self.fonts, "xs", app["category"].upper(), BLACK)
        cw = ci.get_width() + 8
        pygame.draw.rect(s, ACCENT, (32, y + 66, cw, 16))
        s.blit(ci, (36, y + 68))
        price = "FREE" if app["price"] == 0 else f"${app['price']:.2f}"
        s.blit(_r(self.fonts, "sm", price, ACCENT if app["price"] == 0 else GOLD), (32 + cw + 8, y + 66))
        pygame.draw.line(s, BORDER, (32, y + 96), (SCREEN_W - 32, y + 96), 1)
        words = app.get("desc", "").split(); line = ""; lines = []
        for w in words:
            test = (line + " " + w).strip()
            if self.fonts["sm"].size(test)[0] < SCREEN_W - 32: line = test
            else: lines.append(line); line = w
        if line: lines.append(line)
        for j, ln in enumerate(lines):
            s.blit(_r(self.fonts, "sm", ln, WHITE), (32, y + 110 + j * 20))
        installed = is_installed(app["id"])
        btn_text = "Uninstall" if installed else ("Install (FREE)" if app["price"] == 0 else f"Purchase ${app['price']:.2f}")
        btn_col  = RED if installed else ACCENT
        bi = _r(self.fonts, "menu", btn_text, btn_col)
        bw = bi.get_width() + 24; bx = SCREEN_W // 2 - bw // 2; by = SCREEN_H - 80
        pygame.draw.rect(s, CARD_SEL, (bx, by, bw, 34))
        pygame.draw.rect(s, btn_col,  (bx, by, bw, 34), 1)
        s.blit(bi, (bx + 12, by + 7))
        draw_hints(s, self.fonts, [("Z/Enter", "INSTALL/REMOVE"), ("X/Esc", "BACK")])


class Friends:
    def __init__(self, screen, fonts):
        self.screen  = screen; self.fonts = fonts
        self.friends = load_friends(); self.cur = 0
        self.mode = "list"; self.input = ""
        self.msg = ""; self.msg_t = 0

    def refresh(self): self.friends = load_friends()

    def handle(self, ev):
        if self.msg_t > 0: self.msg_t -= 1
        if self.mode == "add":
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_RETURN:
                    name = self.input.strip()
                    if name and name not in self.friends:
                        self.friends.append(name); save_friends(self.friends)
                        self.msg = f"Added {name}"; self.msg_t = FPS * 2
                    self.input = ""; self.mode = "list"
                elif ev.key == pygame.K_ESCAPE: self.input = ""; self.mode = "list"
                elif ev.key == pygame.K_BACKSPACE: self.input = self.input[:-1]
                elif ev.unicode.isprintable() and len(self.input) < 24: self.input += ev.unicode
            return None, None
        if ev.type == pygame.KEYDOWN:
            items = self.friends + [None]
            if ev.key in (pygame.K_DOWN, pygame.K_s):   self.cur = (self.cur + 1) % len(items)
            elif ev.key in (pygame.K_UP, pygame.K_w):   self.cur = (self.cur - 1) % len(items)
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                if self.cur == len(self.friends): self.mode = "add"
            elif ev.key == pygame.K_DELETE:
                if self.cur < len(self.friends):
                    removed = self.friends.pop(self.cur); save_friends(self.friends)
                    self.cur = max(0, self.cur - 1)
                    self.msg = f"Removed {removed}"; self.msg_t = FPS * 2
            elif ev.key in (pygame.K_ESCAPE, pygame.K_x): return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts); draw_section(s, self.fonts, "FRIENDS")
        all_items = self.friends + [None]
        item_h = min(52, (SCREEN_H - 110) // max(len(all_items), 1))
        for i, name in enumerate(all_items):
            y = 54 + i * item_h
            bg = CARD_SEL if i == self.cur else CARD
            pygame.draw.rect(s, bg, (4, y, SCREEN_W - 8, item_h - 2))
            if i == self.cur: pygame.draw.rect(s, ACCENT, (4, y, SCREEN_W - 8, item_h - 2), 1)
            if name is None:
                t = _r(self.fonts, "menu", "[+ Add Friend]", DIM)
                s.blit(t, (32, y + item_h // 2 - t.get_height() // 2))
            else:
                online = (sum(ord(c) for c in name) % 3 != 0)
                pygame.draw.circle(s, ACCENT if online else DIM, (38, y + item_h // 2), 5)
                s.blit(_r(self.fonts, "menu", name, WHITE), (52, y + 6))
                s.blit(_r(self.fonts, "xs", "Online" if online else "Offline", ACCENT if online else DIM), (52, y + 26))
        if self.mode == "add":
            ov = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
            ov.fill((0, 0, 0, 160)); s.blit(ov, (0, 0))
            pygame.draw.rect(s, CARD,  (80, 160, SCREEN_W - 160, 120))
            pygame.draw.rect(s, ACCENT,(80, 160, SCREEN_W - 160, 120), 1)
            blit_c(s, _r(self.fonts, "menu", "Add Friend", ACCENT), 172)
            s.blit(_r(self.fonts, "sm", "Enter username:", DIM), (96, 200))
            s.blit(self.fonts["menu"].render(self.input + "_", True, WHITE), (96, 218))
        if self.msg_t > 0:
            mi = _r(self.fonts, "sm", self.msg, ACCENT); blit_c(s, mi, SCREEN_H - 56)
        draw_hints(s, self.fonts, [("Z/Enter", "SELECT"), ("Del", "REMOVE"), ("X/Esc", "BACK")])


class Media:
    def __init__(self, screen, fonts):
        self.screen  = screen; self.fonts = fonts
        self.tracks  = scan_media(); self.cur = 0
        self.playing = False; self.paused = False
        self.track_start = 0
        pygame.mixer.init()

    def play(self, idx=None):
        if idx is not None: self.cur = idx
        t = self.tracks[self.cur] if self.tracks else None
        if not t: return
        try:
            pygame.mixer.music.load(str(t)); pygame.mixer.music.play()
            self.playing = True; self.paused = False
            self.track_start = pygame.time.get_ticks()
        except Exception: self.playing = False

    def stop(self):
        pygame.mixer.music.stop(); self.playing = False; self.paused = False

    def toggle_pause(self):
        if self.playing and not self.paused: pygame.mixer.music.pause(); self.paused = True
        elif self.paused: pygame.mixer.music.unpause(); self.paused = False

    def next_track(self):
        if not self.tracks: return
        self.cur = (self.cur + 1) % len(self.tracks); self.play()

    def prev_track(self):
        if not self.tracks: return
        self.cur = (self.cur - 1) % len(self.tracks); self.play()

    def handle(self, ev):
        if self.playing and not self.paused and not pygame.mixer.music.get_busy():
            self.next_track()
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_DOWN, pygame.K_s):    self.cur = (self.cur + 1) % max(1, len(self.tracks))
            elif ev.key in (pygame.K_UP, pygame.K_w):    self.cur = (self.cur - 1) % max(1, len(self.tracks))
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                if self.playing or self.paused: self.toggle_pause()
                else: self.play(self.cur)
            elif ev.key in (pygame.K_RIGHT, pygame.K_d): self.next_track()
            elif ev.key in (pygame.K_LEFT,  pygame.K_a): self.prev_track()
            elif ev.key == pygame.K_x:       self.stop()
            elif ev.key == pygame.K_ESCAPE:  self.stop(); return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts); draw_section(s, self.fonts, "MEDIA")
        if not self.tracks:
            blit_c(s, _r(self.fonts, "menu", "No media files found", DIM), SCREEN_H // 2 - 20)
            blit_c(s, _r(self.fonts, "sm", f"Add .mp3/.ogg/.wav to: {MEDIA_DIR.name}/", DIM), SCREEN_H // 2 + 14)
            draw_hints(s, self.fonts, [("X/Esc", "BACK")]); return
        y_start = 54
        if self.playing or self.paused:
            t = self.tracks[self.cur]
            np_text = ("⏸ " if self.paused else "▶ ") + t.stem[:40]
            pygame.draw.rect(s, CARD_SEL, (0, 54, SCREEN_W, 22))
            pygame.draw.line(s, BORDER, (0, 54), (SCREEN_W, 54), 1)
            pygame.draw.line(s, BORDER, (0, 76), (SCREEN_W, 76), 1)
            blit_c(s, _r(self.fonts, "sm", np_text, ACCENT), 58)
            elapsed = (pygame.time.get_ticks() - self.track_start) / 1000
            bar_w = int((elapsed % 60) / 60 * (SCREEN_W - 40))
            pygame.draw.rect(s, BORDER, (20, 73, SCREEN_W - 40, 3))
            pygame.draw.rect(s, ACCENT,  (20, 73, bar_w, 3))
            y_start = 80
        item_h = 52
        capacity = max(1, (SCREEN_H - y_start - 40) // item_h)
        self.cur = min(self.cur, len(self.tracks) - 1)
        for row, i in enumerate(_visible_range(len(self.tracks), self.cur, capacity)):
            t = self.tracks[i]; y = y_start + row * item_h
            _list_card(s, 12, y, SCREEN_W - 24, item_h - 5, i == self.cur)
            icon = "▶" if (i == self.cur and self.playing) else "♪"
            ic = _r(self.fonts, "sm", icon, ACCENT if i == self.cur else DIM)
            s.blit(ic, (12, y + (item_h - ic.get_height()) // 2))
            ni = _r(self.fonts, "sm", t.stem[:44], WHITE)
            s.blit(ni, (32, y + (item_h - ni.get_height()) // 2))
            ei = _r(self.fonts, "xs", t.suffix[1:].upper(), DIM)
            s.blit(ei, (SCREEN_W - ei.get_width() - 8, y + (item_h - ei.get_height()) // 2))
        draw_hints(s, self.fonts, [("Z/Enter", "PLAY/PAUSE"), ("←/→", "PREV/NEXT"), ("X", "STOP"), ("Esc", "BACK")])


class Settings:
    OPTS = [("WiFi", None), ("Brightness", None), ("Volume", None),
            ("About", VERSION), ("Shutdown", None), ("Back", None)]

    def __init__(self, screen, fonts):
        self.screen = screen; self.fonts = fonts; self.cur = 0; self.volume = 80

    def handle(self, ev):
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_DOWN, pygame.K_s):   self.cur = (self.cur + 1) % len(self.OPTS)
            elif ev.key in (pygame.K_UP, pygame.K_w):   self.cur = (self.cur - 1) % len(self.OPTS)
            elif ev.key in (pygame.K_LEFT, pygame.K_a):
                if self.OPTS[self.cur][0] == "Volume":
                    self.volume = max(0, self.volume - 10); pygame.mixer.music.set_volume(self.volume / 100)
            elif ev.key in (pygame.K_RIGHT, pygame.K_d):
                if self.OPTS[self.cur][0] == "Volume":
                    self.volume = min(100, self.volume + 10); pygame.mixer.music.set_volume(self.volume / 100)
            elif ev.key in (pygame.K_RETURN, pygame.K_z, pygame.K_SPACE):
                label = self.OPTS[self.cur][0]
                if label == "Themes":  return "themes", None
                if label == "Shutdown":
                    if IS_LINUX: subprocess.run(["sudo", "poweroff"])
                if label == "Back": return "back", None
            elif ev.key in (pygame.K_ESCAPE, pygame.K_x): return "back", None
        return None, None

    def draw(self):
        s = self.screen; s.fill(BG)
        draw_status_bar(s, self.fonts); draw_section(s, self.fonts, "SETTINGS")
        item_h = min(60, (SCREEN_H - 90) // len(self.OPTS))
        for i, (label, sub) in enumerate(self.OPTS):
            y = 54 + i * item_h
            bg = CARD_SEL if i == self.cur else CARD
            pygame.draw.rect(s, bg, (4, y, SCREEN_W - 8, item_h - 3))
            if i == self.cur:
                pygame.draw.rect(s, ACCENT, (4, y, SCREEN_W - 8, item_h - 3), 1)
                s.blit(_r(self.fonts, "menu", "▶", ACCENT), (10, y + (item_h - 3) // 2 - 10))
            s.blit(_r(self.fonts, "menu", label, ACCENT), (32, y + 6))
            if label == "Volume":
                bar_filled = int(self.volume / 100 * 160)
                pygame.draw.rect(s, BORDER, (SCREEN_W - 200, y + 14, 160, 8))
                pygame.draw.rect(s, ACCENT,  (SCREEN_W - 200, y + 14, bar_filled, 8))
                s.blit(_r(self.fonts, "xs", f"{self.volume}%", DIM), (SCREEN_W - 34, y + 12))
            elif sub:
                s.blit(_r(self.fonts, "sm", str(sub), DIM), (32, y + 28))
        draw_hints(s, self.fonts, [("Z/Enter", "SELECT"), ("←/→", "ADJUST"), ("X/Esc", "BACK")])


# --- Main ---
def main():
    pygame.init(); pygame.joystick.init()
    if pygame.joystick.get_count(): pygame.joystick.Joystick(0).init()
    screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), pygame.FULLSCREEN)
    pygame.display.set_caption("MintKit")
    clock  = pygame.time.Clock()

    # ── Boot splash (shown once before any UI) ──────────────────────────────
    show_splash(screen, clock, version=VERSION)
    # ── First boot achievement ───────────────────────────────────────────────
    achievements.unlock("first_boot")  # no-op after the first time
    # ── Logging (verbose in Dev Mode) ────────────────────────────────────────
    import logging as _log
    _log.basicConfig(
        level=_log.DEBUG if settings_ui.get("dev_mode") else _log.WARNING,
        format="%(levelname)s %(name)s: %(message)s"
    )
    # ── Sideload watcher (Dev Mode only) ─────────────────────────────────────
    if settings_ui.get("dev_mode"):
        import threading as _sthr
        _sthr.Thread(target=sideload.watch, daemon=True).start()

    # ── Sleep timer ─────────────────────────────────────────────────────────
    music = MenuMusic()
    sleep_timer = SleepTimer(before_screensaver=music.stop)
    import atexit
    atexit.register(music.stop)
    music_enabled = bool(settings_ui.get("menu_music_enabled", True))
    fonts  = {
        "big":   pygame.font.SysFont("Courier New", 40, bold=True),
        "title": pygame.font.SysFont("Courier New", 24, bold=True),
        "menu":  pygame.font.SysFont("Courier New", 25, bold=True),
        "sm":    pygame.font.SysFont("Courier New", 18),
        "xs":    pygame.font.SysFont("Courier New", 15),
    }
    from updater import OtaManager
    ota     = OtaManager()
    games   = load_games()
    menu    = MainMenu(screen, fonts, games)
    lib     = Library(screen, fonts, games)
    mall    = PocketMall(screen, fonts)
    friends = Friends(screen, fonts)
    media   = Media(screen, fonts)
    setts   = Settings(screen, fonts)
    menu.ota = ota
    ota.start_check()  # non-blocking background check
    # ── OTA achievement ───────────────────────────────────────────────────────
    # (unlocked after restart post-update; ota.apply_result is checked in loop)

    # Track held keys for Select+Start overlay combo (I = K_x, II = K_z)
    keys_held: set = set()

    state   = "menu"; active = menu
    while True:
        music.sync(state == "menu" and music_enabled)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT: pygame.quit(); sys.exit()

            # ── Reset sleep timer on any input ──────────────────────────────
            if ev.type in (pygame.KEYDOWN, pygame.KEYUP,
                           pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN):
                sleep_timer.poke()

            # ── Track held keys ─────────────────────────────────────────────
            if ev.type == pygame.KEYDOWN: keys_held.add(ev.key)
            if ev.type == pygame.KEYUP:   keys_held.discard(ev.key)

            if state == "menu":
                # ── Settings — Tab key ───────────────────────────────────────
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_TAB:
                    music.stop()
                    settings_ui.run(screen, clock, sleep_timer)
                    _refresh_palette()
                    music_enabled = bool(settings_ui.get("menu_music_enabled", True))
                    menu.volume = settings_ui.get_volume()
                    continue
                # ── MintShell — Backtick key ────────────────────────────────
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_BACKQUOTE:
                    music.stop()
                    achievements.unlock("mintshell_opened")
                    mintshell.run(screen, clock)
                    continue
                # ── Desktop Mode — Home key ──────────────────────────────────
                if ev.type == pygame.KEYDOWN and ev.key == pygame.K_HOME:
                    music.stop()
                    def _launch_from_desktop(app_id):
                        g = next((g for g in load_games() if g["id"] == app_id), None)
                        if g: launch(g, screen, clock)
                    desktop.run(screen, clock, launch_cb=_launch_from_desktop)
                    continue

                act, data = menu.handle(ev)
                if act == "select":
                    if data == "LIBRARY":    lib.games = load_games();   lib.cur = 0;     state = "library"; active = lib
                    elif data == "POCKETMALL": mall.catalog = load_catalog(); mall.cur = 0; state = "mall";    active = mall
                    elif data == "FRIENDS":
                        music.stop()
                        friends_ui.run(screen, clock)
                        _refresh_palette()  # theme may have changed
                        continue  # stay on menu state
                    elif data == "MEDIA":    media.tracks = scan_media(); media.cur = 0;   state = "media";   active = media
                    elif data == "SETTINGS":
                        music.stop()
                        settings_ui.run(screen, clock, sleep_timer)
                        _refresh_palette()
                        music_enabled = bool(settings_ui.get("menu_music_enabled", True))
                        menu.volume = settings_ui.get_volume()
                        continue

            elif state in ("library", "mall", "friends", "media", "settings"):
                # ── Split-screen overlay — I+II held in Library ──────────────
                if state == "library" and ev.type == pygame.KEYDOWN:
                    if pygame.K_x in keys_held and pygame.K_z in keys_held:
                        overlay.run(screen, clock, app_id="crystal-browser")
                        continue

                act, data = active.handle(ev)
                if act == "back":
                    menu.games = load_games(); state = "menu"; active = menu
                    _refresh_palette()  # re-read theme after returning from settings
                elif act == "themes":
                    from launcher import themes_ui
                    themes_ui.run(screen, clock)
                    _refresh_palette()
                elif act == "launch" and state == "library":
                    launch(data, screen, clock)  # parental gate inside launch()

        # ── Sleep timer tick (runs every frame) ─────────────────────────────
        _sleep_state = sleep_timer.tick(screen, clock)
        if _sleep_state:
            music.stop()
            sleep_timer.sleep_and_wake(screen, clock)

        active.draw()
        # _sleep_state == "warn": overlay already drawn inside sleep_timer.tick()

        # ── Screenshot ring buffer (every frame) ─────────────────────────────
        sc.push_frame(screen)
        # ── Dev Mode FPS counter ──────────────────────────────────────────────
        if settings_ui.get("dev_mode"):
            _fps_s = _r(fonts, "xs", f"{clock.get_fps():.0f} fps", ACCENT)
            screen.blit(_fps_s, (SCREEN_W - _fps_s.get_width() - 4, 4))
        pygame.display.flip()
        clock.tick(FPS)


if __name__ == "__main__": main()
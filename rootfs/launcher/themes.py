#!/usr/bin/env python3
# rootfs/launcher/themes.py -- MintKit theme engine
import json, os
from pathlib import Path

DATA_DIR    = Path(os.environ.get("MINTKIT_DATA", Path.home() / ".mintkit"))
CONFIG_FILE = DATA_DIR / "config.json"

# ── Built-in themes ──────────────────────────────────────────────────────────
# Each theme defines the full palette used across all MintKit apps.
THEMES = {
    "mint": {
        "name":    "Mint (default)",
        "preview": (99, 230, 162),
        "bg":      ( 7,  19,  14),
        "card":    (16,  37,  28),
        "bar":     ( 4,  10,   7),
        "border":  (36,  83,  61),
        "accent":  (99, 230, 162),
        "dim":     (141, 181, 157),
        "white":   (240, 255, 246),
        "locked":  (38,  55,  46),
        "black":   ( 4,  16,  10),
    },
    "dusk": {
        "name":    "Dusk",
        "preview": (197, 163, 255),
        "bg":      (16,  13,  28),
        "card":    (30,  24,  48),
        "bar":     ( 9,   7,  20),
        "border":  (73,  54, 104),
        "accent":  (197, 163, 255),
        "dim":     (182, 161, 203),
        "white":   (247, 241, 255),
        "locked":  (56,  48,  72),
        "black":   ( 9,   6,  16),
    },
    "ember": {
        "name":    "Ember",
        "preview": (255, 173, 102),
        "bg":      (26,  13,   9),
        "card":    (42,  26,  18),
        "bar":     (13,   8,   6),
        "border":  (102, 64,  42),
        "accent":  (255, 173, 102),
        "dim":     (201, 161, 135),
        "white":   (255, 243, 232),
        "locked":  (64,  52,  42),
        "black":   (10,   5,   2),
    },
    "ice": {
        "name":    "Ice",
        "preview": (118, 213, 255),
        "bg":      ( 8,  21,  34),
        "card":    (17,  38,  56),
        "bar":     ( 4,  12,  19),
        "border":  (45,  82, 108),
        "accent":  (118, 213, 255),
        "dim":     (155, 186, 203),
        "white":   (236, 248, 255),
        "locked":  (41,  59,  72),
        "black":   ( 3,  10,  16),
    },
    "mono": {
        "name":    "Mono",
        "preview": (228, 228, 228),
        "bg":      (16,  16,  16),
        "card":    (30,  30,  30),
        "bar":     ( 8,   8,   8),
        "border":  (85,  85,  85),
        "accent":  (228, 228, 228),
        "dim":     (176, 176, 176),
        "white":   (255, 255, 255),
        "locked":  (59,  59,  59),
        "black":   (10,  10,  10),
    },
    "rose": {
        "name":    "Rose",
        "preview": (255, 143, 182),
        "bg":      (26,  11,  19),
        "card":    (44,  21,  33),
        "bar":     (13,   5,   9),
        "border":  (107, 52,  76),
        "accent":  (255, 143, 182),
        "dim":     (209, 162, 180),
        "white":   (255, 240, 245),
        "locked":  (69,  48,  58),
        "black":   (10,   3,   7),
    },
}

DEFAULT_THEME = "mint"
THEME_ORDER   = ["mint", "dusk", "ember", "ice", "mono", "rose"]

# ── Config helpers ───────────────────────────────────────────────────────────
def _load_config() -> dict:
    if CONFIG_FILE.exists():
        try: return json.loads(CONFIG_FILE.read_text())
        except Exception: pass
    return {}

def _save_config(cfg: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))

# ── Public API ───────────────────────────────────────────────────────────────
def get_active_id() -> str:
    """Return the active theme ID (falls back to default)."""
    return _load_config().get("theme", DEFAULT_THEME)

def get() -> dict:
    """Return the active theme palette dict."""
    tid = get_active_id()
    return THEMES.get(tid, THEMES[DEFAULT_THEME])

def set_theme(theme_id: str):
    """Persist the active theme ID."""
    if theme_id not in THEMES:
        raise ValueError(f"Unknown theme: {theme_id}")
    cfg = _load_config()
    cfg["theme"] = theme_id
    _save_config(cfg)

def list_themes() -> list:
    """Return ordered list of (id, theme_dict) tuples."""
    return [(tid, THEMES[tid]) for tid in THEME_ORDER]
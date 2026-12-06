#!/usr/bin/env python3
# rootfs/launcher/settings.py -- System Settings (OS built-in)
import logging, os, re, sys, time, platform, json, subprocess
from pathlib import Path
from . import themes as th   # same package
from . import themes_ui
from . import app_style as style

IS_LINUX = platform.system() == "Linux"

FPS    = 60
PAD    = 10
HEADER = 36
TAB_H  = 26
CONTENT_Y = HEADER + TAB_H + PAD
SCREEN_W, SCREEN_H = 640, 480

DATA_DIR    = Path(os.environ.get("MINTKIT_DATA", Path.home() / ".mintkit"))
CONFIG_FILE = DATA_DIR / "config.json"

import pygame

# ── Config ────────────────────────────────────────────────────────────────
def load_cfg():
    if CONFIG_FILE.exists():
        try: return json.loads(CONFIG_FILE.read_text())
        except Exception: pass
    return {}

def save_cfg(cfg):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2))

# ── Public helpers (used by other modules) ────────────────────────────────
def get(key, default=None):
    """Read a single setting value. Safe to call from any module."""
    return load_cfg().get(key, default)

def set_val(key, val):
    """Write a single setting value."""
    cfg = load_cfg()
    cfg[key] = val
    save_cfg(cfg)

# ── Tabs ────────────────────────────────────────────────────────────────
TABS = ["THEME", "WIFI", "DISPLAY", "SOUND", "SYSTEM"]
SLEEP_TIMEOUTS = (0, 60, 120, 300, 600, 900, 1800, 3600)


def next_sleep_timeout(current):
    """Cycle through supported timeouts without discarding custom values on load."""
    for timeout in SLEEP_TIMEOUTS:
        if timeout > current:
            return timeout
    return 0


def set_sleep_timeout(seconds):
    cfg = load_cfg()
    cfg["sleep_timeout_secs"] = seconds
    # An explicit choice applies on both battery and external power.
    cfg["power_aware_sleep"] = False
    save_cfg(cfg)


def sleep_timeout_label(seconds):
    if seconds <= 0:
        return "Never"
    if seconds % 60:
        return f"{seconds} sec"
    minutes = seconds // 60
    return f"{minutes} min"

# ── Wi-Fi helpers ─────────────────────────────────────────────────────────
WPA_IFACE = "wlan0"


def _err(e):
    """Last line of what the command actually said, not just its exit code."""
    out = (getattr(e, "output", "") or "").strip().splitlines()
    return out[-1] if out else str(e)


def _wpa(*args, timeout=8):
    return subprocess.check_output(
        ["sudo", "wpa_cli", "-i", WPA_IFACE, *args],
        stderr=subprocess.STDOUT, timeout=timeout, text=True)

def current_ssid():
    try:
        for line in _wpa("status").splitlines():
            if line.startswith("ssid="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return None

def scan_wifi():
    try:
        _wpa("scan")
    except Exception as e:
        return [], f"Scan failed: {_err(e)}"
    time.sleep(2.5)
    try:
        out = _wpa("scan_results")
    except Exception as e:
        return [], f"Scan failed: {_err(e)}"
    cur  = current_ssid()
    seen = {}
    for line in out.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 5:
            continue
        ssid = parts[4].strip()
        if not ssid:
            continue
        try:
            sig = int(parts[2])
        except ValueError:
            sig = -90
        if ssid not in seen or sig > seen[ssid]["signal"]:
            seen[ssid] = {"ssid": ssid, "signal": sig, "connected": ssid == cur}
    nets = sorted(seen.values(), key=lambda x: -x["signal"])
    if not nets:
        return [], "No networks found"
    return nets, f"{len(nets)} networks found"

def connect_wifi(ssid, password):
    try:
        nid = _wpa("add_network").strip().splitlines()[-1].strip()
        _wpa("set_network", nid, "ssid", f'"{ssid}"')
        if password:
            _wpa("set_network", nid, "psk", f'"{password}"')
        else:
            _wpa("set_network", nid, "key_mgmt", "NONE")
        _wpa("enable_network", nid)
        _wpa("save_config")
        return f"Connecting to {ssid}..."
    except Exception as e:
        return f"Failed: {e}"

# ── Display / Sound helpers ────────────────────────────────────────────────
BRIGHTNESS_PATH = Path("/sys/class/backlight/rpi_backlight/brightness")
MAX_BRIGHT_PATH = Path("/sys/class/backlight/rpi_backlight/max_brightness")

def get_brightness(): 
    try: return int(BRIGHTNESS_PATH.read_text().strip())
    except: return 128
def get_max_brightness():
    try: return int(MAX_BRIGHT_PATH.read_text().strip())
    except: return 255
def set_brightness(v):
    try: subprocess.run(["sudo", "tee", str(BRIGHTNESS_PATH)], input=str(v), text=True, capture_output=True)
    except: pass
_volume_control = None


def get_volume():
    global _volume_control
    for control in ("Master", "PCM"):
        try:
            out = subprocess.check_output(
                ["amixer", "get", control], text=True, stderr=subprocess.DEVNULL, timeout=3
            )
            match = re.search(r"\[(\d+)%\]", out)
            if match:
                _volume_control = control
                return int(match.group(1))
        except (OSError, subprocess.SubprocessError):
            continue
    _volume_control = None
    logging.getLogger(__name__).warning("No usable ALSA volume control found")
    return None


def set_volume(v):
    if _volume_control is None and get_volume() is None:
        return False
    try:
        subprocess.run(["amixer", "set", _volume_control, f"{max(0, min(100, v))}%"],
                       capture_output=True, check=True, timeout=3)
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        logging.getLogger(__name__).warning("Could not adjust volume: %s", exc)
        return False

# ── System info ────────────────────────────────────────────────────────────
def sys_info():
    rows = []
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("Model"): rows.append(("Board", line.split(":")[1].strip())); break
    except: rows.append(("Board", "Unknown"))
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemTotal"): rows.append(("RAM", f"{int(line.split()[1])//1024} MB")); break
    except: pass
    try:
        up = float(Path("/proc/uptime").read_text().split()[0])
        rows.append(("Uptime", f"{int(up//3600)}h {int((up%3600)//60)}m"))
    except: pass
    try:
        df = subprocess.check_output(["df", "-h", "/"], text=True).splitlines()[1].split()
        rows.append(("Disk", f"{df[2]} / {df[1]}"))
    except: pass
    try:
        for line in open("/etc/os-release"):
            if line.startswith("PRETTY_NAME"): rows.append(("OS", line.split('"')[1])); break
    except: pass
    rows.append(("Python", platform.python_version()))
    return rows

# ── Confirm dialog ───────────────────────────────────────────────────────
def confirm_dialog(screen, clock, font, message: str) -> bool:
    """Blocking yes/no dialog. Returns True if the user pressed Enter/Y."""
    p   = th.get()
    lines = message.split("\n")
    running = True; result = False
    while running:
        clock.tick(30)
        for ev in pygame.event.get():
            if ev.type == pygame.KEYDOWN:
                if ev.key in (pygame.K_RETURN, pygame.K_y): result = True; running = False
                elif ev.key in (pygame.K_ESCAPE, pygame.K_n): running = False
        screen.fill(p["bg"])
        sw, sh = screen.get_size(); card = (sw // 2 - 260, sh // 2 - 100, 520, 200); ov = pygame.Surface((sw, sh), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 180)); screen.blit(ov, (0, 0))
        pygame.draw.rect(screen, p["card"],   card, border_radius=6)
        pygame.draw.rect(screen, p["accent"], card, 1, border_radius=6)
        for i, line in enumerate(lines):
            t = font.render(line, True, p["white"])
            screen.blit(t, (sw // 2 - t.get_width() // 2, card[1] + 18 + i * 22))
        for i, (label, col) in enumerate([("Yes  (Enter)", p["accent"]), ("No   (Esc)", (220, 60, 60))]):
            bx = card[0] + 40 + i * 240
            pygame.draw.rect(screen, col, (bx, card[1] + 138, 180, 30), border_radius=4)
            bt = font.render(label, True, p["black"])
            screen.blit(bt, (bx + 90 - bt.get_width() // 2, card[1] + 145))
        pygame.display.flip()
    return result

# ── Dev Mode ──────────────────────────────────────────────────────────────
DEV_WARN = (
    "Dev Mode allows installing unofficial apps.\n"
    "These are NOT reviewed by Crystal Kitsune Studios\n"
    "and may damage your device. Continue?"
)

def toggle_dev_mode(screen, clock, font):
    """Toggle dev_mode with a confirmation dialog when enabling."""
    current = get("dev_mode", False)
    if not current:
        if not confirm_dialog(screen, clock, font, DEV_WARN):
            return
    set_val("dev_mode", not current)

# ── Main entry point ──────────────────────────────────────────────────────
def run(screen, clock, sleep_timer=None):
    """Called by the launcher. Runs settings UI on the shared screen."""
    global SCREEN_W, SCREEN_H
    SCREEN_W, SCREEN_H = screen.get_size()
    font_lg = pygame.font.SysFont("monospace", 20, bold=True)
    font_sm = pygame.font.SysFont("monospace", 15)
    font_xs = pygame.font.SysFont("monospace", 13)
    pygame.key.set_repeat(400, 60)

    tab        = 0
    all_themes = th.list_themes()
    theme_cur  = next((i for i, (tid, _) in enumerate(all_themes)
                       if tid == th.get_active_id()), 0)
    preview_pal = all_themes[theme_cur][1]

    wifi_networks  = []
    wifi_cur       = 0
    wifi_status    = "Press Z to scan"
    wifi_input_mode = False
    wifi_input_ssid = ""
    wifi_input_pass = ""
    wifi_input_field = 0

    display_brightness = get_brightness()
    display_max        = get_max_brightness()
    try:
        sleep_timeout = max(0, int(get("sleep_timeout_secs", 300)))
    except (TypeError, ValueError):
        sleep_timeout = 300
    sleep_policy_manual = not get("power_aware_sleep", True)
    sound_volume       = get_volume()
    menu_music_enabled = bool(get("menu_music_enabled", True))
    system_rows        = sys_info()

    def P(): return preview_pal if tab == 0 else th.get()

    def draw_header():
        p = P()
        h = font_sm.render("\u2190\u2192 tabs  Esc back", True, p["dim"])
        style.header(screen, "Settings", font_lg, p, HEADER, h)

    def draw_tabs():
        p = P(); tw = SCREEN_W // len(TABS)
        for i, name in enumerate(TABS):
            x = i * tw
            pygame.draw.rect(screen, p["bar"], (x, HEADER, tw, TAB_H))
            if i == tab:
                pygame.draw.rect(screen, p["accent"], (x, HEADER + TAB_H - 2, tw, 2))
            s = font_xs.render(name, True, p["accent"] if i == tab else p["dim"])
            screen.blit(s, (x + tw//2 - s.get_width()//2,
                            HEADER + (TAB_H - s.get_height())//2))
        pygame.draw.line(screen, p["border"],
                         (0, HEADER + TAB_H), (SCREEN_W, HEADER + TAB_H))

    def draw_row(label, value, y, sel=False):
        p = P()
        style.card(screen, (PAD, y, SCREEN_W-PAD*2, 36), p, sel)
        screen.blit(font_sm.render(label, True, p["dim"]), (PAD+8, y+4))
        v = font_lg.render(str(value), True, p["accent"] if sel else p["white"])
        screen.blit(v, (SCREEN_W - v.get_width() - PAD*2, y+4))

    def draw_slider(label, val, max_val, y):
        p = P()
        draw_row(label, f"{val}/{max_val}", y, True)
        bx = PAD+8; bw = SCREEN_W-PAD*2-16
        fill = int(bw * val / max(max_val, 1))
        pygame.draw.rect(screen, p["locked"], (bx, y+26, bw, 6), border_radius=3)
        pygame.draw.rect(screen, p["accent"],  (bx, y+26, fill, 6), border_radius=3)

    def draw_hint(*pairs):
        p = P()
        pygame.draw.line(screen, p["border"],
                         (0, SCREEN_H-34), (SCREEN_W, SCREEN_H-34))
        hx = 6
        for key, act in pairs:
            ki = font_sm.render(key, True, p["black"]); kw = ki.get_width()+8
            pygame.draw.rect(screen, p["accent"], (hx, SCREEN_H-26, kw, 18))
            screen.blit(ki, (hx+4, SCREEN_H-24)); hx += kw+4
            ai = font_sm.render(act, True, p["dim"])
            screen.blit(ai, (hx, SCREEN_H-24)); hx += ai.get_width()+12

    running = True
    while running:
        clock.tick(FPS)
        p = P()
        for event in pygame.event.get():
            if sleep_timer is not None and event.type in (
                pygame.KEYDOWN, pygame.KEYUP, pygame.MOUSEBUTTONDOWN, pygame.JOYBUTTONDOWN
            ):
                sleep_timer.poke()
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if not wifi_input_mode:
                    if event.key == pygame.K_RIGHT:  tab = (tab+1) % len(TABS)
                    elif event.key == pygame.K_LEFT: tab = (tab-1) % len(TABS)
                    elif event.key in (pygame.K_ESCAPE, pygame.K_b, pygame.K_x): running = False

                if tab == 0:   # Theme
                    if event.key in (pygame.K_UP, pygame.K_w):
                        theme_cur = (theme_cur-1) % len(all_themes)
                        preview_pal = all_themes[theme_cur][1]
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        theme_cur = (theme_cur+1) % len(all_themes)
                        preview_pal = all_themes[theme_cur][1]
                    elif event.key in (pygame.K_RETURN, pygame.K_z):
                        th.set_theme(all_themes[theme_cur][0])

                elif tab == 1:  # Wi-Fi
                    if wifi_input_mode:
                        if event.key == pygame.K_TAB:   wifi_input_field ^= 1
                        elif event.key == pygame.K_RETURN:
                            wifi_status = connect_wifi(wifi_input_ssid, wifi_input_pass)
                            wifi_input_mode = False
                        elif event.key == pygame.K_ESCAPE: wifi_input_mode = False
                        elif event.key == pygame.K_BACKSPACE:
                            if wifi_input_field == 0: wifi_input_ssid = wifi_input_ssid[:-1]
                            else:                      wifi_input_pass = wifi_input_pass[:-1]
                        elif event.unicode and event.unicode.isprintable():
                            if wifi_input_field == 0 and len(wifi_input_ssid) < 32:
                                wifi_input_ssid += event.unicode
                            elif wifi_input_field == 1 and len(wifi_input_pass) < 64:
                                wifi_input_pass += event.unicode
                    else:
                        if event.key in (pygame.K_UP, pygame.K_w):
                            wifi_cur = max(0, wifi_cur-1)
                        elif event.key in (pygame.K_DOWN, pygame.K_s):
                            wifi_cur = min(len(wifi_networks)-1, wifi_cur+1)
                        elif event.key == pygame.K_z:
                            wifi_status = "Scanning..."
                        elif event.key == pygame.K_RETURN and wifi_networks:
                            wifi_input_mode = True
                            wifi_input_ssid = wifi_networks[wifi_cur]["ssid"]
                            wifi_input_pass = ""
                            wifi_input_field = 1

                elif tab == 2:  # Display
                    step = max(1, display_max // 16)
                    if event.key in (pygame.K_UP, pygame.K_w):
                        display_brightness = min(display_max, display_brightness+step)
                        set_brightness(display_brightness)
                    elif event.key in (pygame.K_DOWN, pygame.K_s):
                        display_brightness = max(10, display_brightness-step)
                        set_brightness(display_brightness)
                    elif event.key in (pygame.K_RETURN, pygame.K_z):
                        sleep_timeout = next_sleep_timeout(sleep_timeout)
                        set_sleep_timeout(sleep_timeout)
                        sleep_policy_manual = True
                        if sleep_timer is not None:
                            sleep_timer.invalidate_config()

                elif tab == 3:  # Sound
                    if event.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
                        if sound_volume is not None:
                            delta = 5 if event.key in (pygame.K_UP, pygame.K_w) else -5
                            requested = max(0, min(100, sound_volume + delta))
                            sound_volume = get_volume() if set_volume(requested) else None
                    elif event.key in (pygame.K_RETURN, pygame.K_z):
                        menu_music_enabled = not menu_music_enabled
                        set_val("menu_music_enabled", menu_music_enabled)

                elif tab == 4:  # System
                    if event.key == pygame.K_r:
                        subprocess.run(["sudo", "reboot"])
                    elif event.key == pygame.K_s:
                        subprocess.run(["sudo", "shutdown", "-h", "now"])
                    elif event.key == pygame.K_d:
                        toggle_dev_mode(screen, clock, font_sm)

        screen.fill(p["bg"])
        draw_header()
        draw_tabs()

        if tab == 0:  # Theme
            list_w = (SCREEN_W - PAD * 3) // 2
            panel_x = PAD * 2 + list_w
            panel_w = SCREEN_W - panel_x - PAD
            active_id = th.get_active_id()
            for i, (tid, td) in enumerate(all_themes):
                y = CONTENT_Y + i * 52; sel = (i == theme_cur)
                row = (PAD, y, list_w, 48)
                pygame.draw.rect(screen, td["card"], row, border_radius=6)
                pygame.draw.rect(screen, td["accent"] if sel else td["border"],
                                 row, 2 if sel else 1, border_radius=6)
                for si, col in enumerate((td["accent"], td["dim"], td["border"])):
                    pygame.draw.rect(screen, col, (PAD+10+si*17, y+9, 13, 13), border_radius=3)
                ns = font_lg.render(td["name"], True, td["accent"] if sel else td["white"])
                screen.blit(ns, (PAD+68, y+5))
                screen.blit(font_xs.render(themes_ui.THEME_DESCRIPTIONS[tid], True, td["dim"]),
                            (PAD+68, y+26))
                if tid == active_id:
                    b = font_xs.render("ACTIVE", True, td["black"])
                    bw = b.get_width()+8
                    pygame.draw.rect(screen, td["accent"],
                                     (PAD+list_w-bw-8, y+6, bw, 15), border_radius=3)
                    screen.blit(b, (PAD+list_w-bw-4, y+8))
            panel = pygame.Rect(panel_x, CONTENT_Y, panel_w, 308)
            pygame.draw.rect(screen, preview_pal["card"], panel, border_radius=8)
            pygame.draw.rect(screen, preview_pal["border"], panel, 1, border_radius=8)
            screen.blit(font_xs.render("LIVE PREVIEW", True, preview_pal["dim"]),
                        (panel.x+16, panel.y+14))
            screen.blit(font_lg.render(preview_pal["name"], True, preview_pal["white"]),
                        (panel.x+16, panel.y+32))
            mock = pygame.Rect(panel.x+16, panel.y+63, panel.width-32, 132)
            pygame.draw.rect(screen, preview_pal["bg"], mock, border_radius=6)
            pygame.draw.rect(screen, preview_pal["border"], mock, 1, border_radius=6)
            screen.blit(font_sm.render("POCKETMINT", True, preview_pal["accent"]),
                        (mock.x+10, mock.y+10))
            pygame.draw.line(screen, preview_pal["border"],
                             (mock.x+10, mock.y+31), (mock.right-10, mock.y+31))
            row = pygame.Rect(mock.x+10, mock.y+42, mock.width-20, 40)
            pygame.draw.rect(screen, preview_pal["card"], row, border_radius=4)
            pygame.draw.rect(screen, preview_pal["accent"], row, 1, border_radius=4)
            screen.blit(font_sm.render("LIBRARY", True, preview_pal["accent"]),
                        (row.x+10, row.y+5))
            screen.blit(font_xs.render("Your games, one place.", True, preview_pal["dim"]),
                        (row.x+10, row.y+22))
            pygame.draw.rect(screen, preview_pal["accent"], (mock.x+10, mock.y+94, 88, 23),
                             border_radius=4)
            screen.blit(font_xs.render("Z  OPEN", True, preview_pal["black"]),
                        (mock.x+20, mock.y+100))
            screen.blit(font_sm.render(themes_ui.THEME_DESCRIPTIONS[all_themes[theme_cur][0]],
                                       True, preview_pal["white"]), (panel.x+16, panel.y+212))
            caption = "CURRENT THEME" if all_themes[theme_cur][0] == active_id else "PRESS Z TO APPLY"
            screen.blit(font_sm.render(caption, True, preview_pal["accent"]),
                        (panel.x+16, panel.bottom-27))
            draw_hint(("\u2191\u2193","SELECT"),("Z","APPLY"),("Esc","BACK"))

        elif tab == 1:  # Wi-Fi
            y = CONTENT_Y
            screen.blit(font_sm.render(wifi_status, True, p["dim"]), (PAD, y)); y += 20
            if wifi_input_mode:
                ov = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
                ov.fill((0,0,0,160)); screen.blit(ov,(0,0))
                pygame.draw.rect(screen, p["card"], (60,140,SCREEN_W-120,140), border_radius=6)
                pygame.draw.rect(screen, p["accent"], (60,140,SCREEN_W-120,140), 1, border_radius=6)
                hdr = font_lg.render(f"Connect: {wifi_input_ssid or '?'}", True, p["accent"])
                screen.blit(hdr, (SCREEN_W//2 - hdr.get_width()//2, 150))
                for fi, (lbl, val) in enumerate([("SSID",wifi_input_ssid),("Pass",wifi_input_pass)]):
                    cy = 182+fi*36; sel = (wifi_input_field==fi)
                    pygame.draw.rect(screen, p["card"] if sel else p["bar"],
                                     (76,cy,SCREEN_W-152,28), border_radius=3)
                    if sel: pygame.draw.rect(screen, p["accent"],
                                             (76,cy,SCREEN_W-152,28), 1, border_radius=3)
                    ls = font_sm.render(lbl+":", True, p["dim"])
                    screen.blit(ls, (80, cy+7))
                    disp = ("*"*len(val) if lbl=="Pass" and val else val) + ("_" if sel else "")
                    screen.blit(font_lg.render(disp[:28], True, p["white"]),
                                (80+ls.get_width()+6, cy+5))
                draw_hint(("Tab","FIELD"),("Enter","CONNECT"),("Esc","CANCEL"))
            else:
                for i, net in enumerate(wifi_networks):
                    if y+40 > SCREEN_H-40: break
                    sel = (i==wifi_cur)
                    bg = tuple(min(255,c+8) for c in p["card"]) if sel else p["card"]
                    pygame.draw.rect(screen, bg, (PAD,y,SCREEN_W-PAD*2,36), border_radius=4)
                    if sel: pygame.draw.rect(screen, p["accent"],
                                             (PAD,y,SCREEN_W-PAD*2,36), 1, border_radius=4)
                    ss = font_lg.render(net["ssid"][:32], True,
                                        p["accent"] if net["connected"] else p["white"])
                    screen.blit(ss, (PAD+8, y+4))
                    sig = font_sm.render(f"{max(0,min(100,(net['signal']+90)*2))}%",
                                         True, p["dim"])
                    screen.blit(sig, (SCREEN_W-sig.get_width()-PAD*2, y+10))
                    y += 40
                draw_hint(("Z","SCAN"),("Enter","CONNECT"),("Esc","BACK"))

        elif tab == 2:  # Display
            draw_slider("Brightness", display_brightness, display_max, CONTENT_Y)
            timeout_label = sleep_timeout_label(sleep_timeout)
            if not sleep_policy_manual:
                timeout_label += " (power policy)"
            draw_row("Idle screen sleep (Z to change)", timeout_label,
                     CONTENT_Y+46, True)
            screen.blit(font_sm.render("Screen off after inactivity. Press a button to wake.",
                                       True, p["dim"]), (PAD+8, CONTENT_Y+92))
            sleep_detail = ("Applies on battery and charging; the Pi stays on."
                            if sleep_policy_manual else
                            "Choose a time to override the battery and charging policy.")
            screen.blit(font_sm.render(sleep_detail,
                                       True, p["dim"]), (PAD+8, CONTENT_Y+112))
            try:
                info = "mode " + chr(34) + open("/sys/class/graphics/fb0/virtual_size").read().strip().replace(",", "x") + chr(34)
                for line in info.splitlines():
                    if "mode" in line.lower() and '"' in line:
                        draw_row("Resolution", line.strip().strip('mode').strip().strip('"'),
                                 CONTENT_Y+145); break
            except: draw_row("Resolution", "unknown", CONTENT_Y+145)
            draw_hint(("\u2191\u2193","BRIGHTNESS"),("Z","SLEEP TIME"),("Esc","BACK"))

        elif tab == 3:  # Sound
            if sound_volume is None:
                draw_row("Volume", "Unavailable", CONTENT_Y)
            else:
                draw_slider("Volume", sound_volume, 100, CONTENT_Y)
            draw_row("Menu music (Z to toggle)", "ON" if menu_music_enabled else "OFF",
                     CONTENT_Y+46, True)
            draw_hint(("\u2191\u2193","VOLUME"),("Z","MUSIC"),("Esc","BACK"))

        elif tab == 4:  # System
            y = CONTENT_Y
            for label, value in system_rows:
                if y+38 > SCREEN_H-80: break
                draw_row(label, value, y); y += 40
            # Dev Mode toggle row
            dev_on = get("dev_mode", False)
            draw_row("Dev Mode", "ON ⚠" if dev_on else "OFF", y, sel=True); y += 40
            y += 4
            for i, (lbl, col) in enumerate([("Reboot",p["accent"]),("Shutdown",(220,60,60))]):
                bx = PAD + i*120
                pygame.draw.rect(screen, col, (bx, y, 110, 28), border_radius=4)
                bt = font_sm.render(lbl, True, p["black"])
                screen.blit(bt, (bx+55-bt.get_width()//2, y+6))
            draw_hint(("R","REBOOT"),("S","SHUTDOWN"),("D","DEV MODE"),("Esc","BACK"))

        pygame.display.flip()

        if running and sleep_timer is not None and sleep_timer.tick(screen, clock):
            sleep_timer.sleep_and_wake(screen, clock)

        if wifi_status == "Scanning...":
            wifi_networks[:], wifi_status = scan_wifi()

    pygame.key.set_repeat(0)  # restore launcher's key repeat settings
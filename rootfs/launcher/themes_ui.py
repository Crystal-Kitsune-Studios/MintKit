#!/usr/bin/env python3
# rootfs/apps/mintthemes/main.py -- Theme Picker v1.0
import os, platform
from . import themes as th

IS_LINUX = platform.system() == "Linux"
if IS_LINUX:
    os.environ.setdefault("SDL_VIDEODRIVER", "kmsdrm")
    os.environ.setdefault("SDL_AUDIODRIVER", "alsa")

import pygame

FPS = 60
PAD = 16

THEME_DESCRIPTIONS = {
    "mint": "Fresh greens, easy on the eyes.",
    "dusk": "Soft violet for after-hours play.",
    "ember": "Warm copper and analog orange.",
    "ice": "Cool blues with clear focus.",
    "mono": "Minimal, high-contrast grayscale.",
    "rose": "Rose neon on velvet tones.",
}


def run(screen, clock):
    """Called by the launcher. Shows theme picker on the shared SDL screen."""
    font_lg = pygame.font.SysFont("monospace", 16, bold=True)
    font_md = pygame.font.SysFont("monospace", 13, bold=True)
    font_sm = pygame.font.SysFont("monospace", 10)
    pygame.key.set_repeat(400, 60)

    all_themes = th.list_themes()
    cur        = [next((i for i, (tid, _) in enumerate(all_themes)
                        if tid == th.get_active_id()), 0)]
    preview_t  = [all_themes[cur[0]][1]]

    def p(): return preview_t[0]

    screen_w, screen_h = screen.get_size()
    header_h = 56
    list_y = 70
    list_h = screen_h - list_y - 46
    list_w = int((screen_w - PAD * 2 - 14) * 0.54)
    preview_x = PAD + list_w + 14
    preview_w = screen_w - preview_x - PAD
    row_h = min(58, (list_h - (len(all_themes) - 1) * 6) // len(all_themes))

    running = True
    while running:
        clock.tick(FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_w):
                    cur[0] = (cur[0] - 1) % len(all_themes)
                    preview_t[0] = all_themes[cur[0]][1]
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    cur[0] = (cur[0] + 1) % len(all_themes)
                    preview_t[0] = all_themes[cur[0]][1]
                elif event.key in (pygame.K_RETURN, pygame.K_z):
                    th.set_theme(all_themes[cur[0]][0])
                    preview_t[0] = all_themes[cur[0]][1]
                elif event.key in (pygame.K_ESCAPE, pygame.K_b, pygame.K_x):
                    running = False

        screen.fill(p()["bg"])
        active_id = th.get_active_id()

        # Header
        pygame.draw.rect(screen, p()["bar"], (0, 0, screen_w, header_h))
        pygame.draw.line(screen, p()["border"], (0, header_h), (screen_w, header_h))
        pygame.draw.circle(screen, p()["accent"], (PAD + 13, 27), 12, 2)
        pygame.draw.circle(screen, p()["accent"], (PAD + 13, 27), 3)
        screen.blit(font_lg.render("THEME STUDIO", True, p()["white"]), (PAD + 36, 9))
        screen.blit(font_sm.render("Choose a look for your console", True, p()["dim"]),
                    (PAD + 36, 32))
        count = font_sm.render(f"{len(all_themes)} BUILT-IN PALETTES", True, p()["dim"])
        screen.blit(count, (screen_w - count.get_width() - PAD, 23))

        # Theme list
        for i, (tid, td) in enumerate(all_themes):
            y   = list_y + i * (row_h + 6)
            sel = (i == cur[0])
            active = (tid == active_id)
            row = pygame.Rect(PAD, y, list_w, row_h)
            pygame.draw.rect(screen, td["card"], row, border_radius=7)
            pygame.draw.rect(
                screen, td["accent"] if sel else td["border"], row,
                2 if sel else 1, border_radius=7,
            )
            if sel:
                pygame.draw.rect(screen, td["accent"],
                                 (row.x + 1, row.y + 9, 3, row.height - 18), border_radius=2)

            swatch_x = row.x + 13
            for swatch_i, color in enumerate((td["accent"], td["dim"], td["border"])):
                pygame.draw.rect(
                    screen, color, (swatch_x + swatch_i * 17, row.y + 11, 13, 13),
                    border_radius=3,
                )
            pygame.draw.circle(screen, td["preview"], (swatch_x + 23, row.y + 37), 4)

            name_color = td["accent"] if sel else td["white"]
            screen.blit(font_md.render(td["name"], True, name_color), (row.x + 72, row.y + 7))
            description = THEME_DESCRIPTIONS.get(tid, "")
            screen.blit(font_sm.render(description, True, td["dim"]),
                        (row.x + 72, row.y + 27))

            badge_text = "ACTIVE" if active else ("PREVIEW" if sel else "")
            if badge_text:
                badge = font_sm.render(badge_text, True, td["black"])
                badge_rect = pygame.Rect(
                    row.right - badge.get_width() - 18, row.y + 7,
                    badge.get_width() + 10, 16,
                )
                pygame.draw.rect(screen, td["accent"], badge_rect, border_radius=4)
                screen.blit(badge, (badge_rect.x + 5, badge_rect.y + 3))

        # Live device mockup for the highlighted palette.
        preview = pygame.Rect(preview_x, list_y, preview_w, list_h)
        pygame.draw.rect(screen, p()["card"], preview, border_radius=10)
        pygame.draw.rect(screen, p()["border"], preview, 1, border_radius=10)
        screen.blit(font_sm.render("LIVE PREVIEW", True, p()["dim"]),
                    (preview.x + 16, preview.y + 13))
        screen.blit(font_lg.render(p()["name"], True, p()["white"]),
                    (preview.x + 16, preview.y + 31))

        mock = pygame.Rect(preview.x + 16, preview.y + 66, preview.width - 32, 132)
        pygame.draw.rect(screen, p()["bg"], mock, border_radius=7)
        pygame.draw.rect(screen, p()["border"], mock, 1, border_radius=7)
        pygame.draw.rect(screen, p()["bar"], (mock.x, mock.y, mock.width, 23),
                         border_top_left_radius=7, border_top_right_radius=7)
        screen.blit(font_sm.render("POCKETMINT", True, p()["accent"]),
                    (mock.x + 9, mock.y + 7))
        pygame.draw.circle(screen, p()["accent"], (mock.right - 13, mock.y + 11), 3)

        mock_row = pygame.Rect(mock.x + 9, mock.y + 35, mock.width - 18, 45)
        pygame.draw.rect(screen, p()["card"], mock_row, border_radius=5)
        pygame.draw.rect(screen, p()["accent"], mock_row, 1, border_radius=5)
        pygame.draw.rect(screen, p()["accent"],
                         (mock_row.x + 7, mock_row.y + 9, 3, 27), border_radius=2)
        screen.blit(font_md.render("LIBRARY", True, p()["accent"]),
                    (mock_row.x + 17, mock_row.y + 6))
        screen.blit(font_sm.render("Your games, one place.", True, p()["dim"]),
                    (mock_row.x + 17, mock_row.y + 25))

        button = pygame.Rect(mock.x + 9, mock.y + 91, 94, 24)
        pygame.draw.rect(screen, p()["accent"], button, border_radius=5)
        screen.blit(font_sm.render("Z  OPEN", True, p()["black"]),
                    (button.x + 10, button.y + 7))

        swatches_y = preview.y + 216
        swatch_colors = (
            ("ACCENT", p()["accent"]), ("CARD", p()["card"]),
            ("BORDER", p()["border"]), ("BG", p()["bg"]),
        )
        swatch_gap = 6
        swatch_w = (preview.width - 32 - swatch_gap * 3) // 4
        for i, (label, color) in enumerate(swatch_colors):
            x = preview.x + 16 + i * (swatch_w + swatch_gap)
            pygame.draw.rect(screen, color, (x, swatches_y, swatch_w, 22), border_radius=4)
            screen.blit(font_sm.render(label, True, p()["dim"]), (x, swatches_y + 27))

        blurb = THEME_DESCRIPTIONS.get(all_themes[cur[0]][0], "")
        screen.blit(font_sm.render(blurb, True, p()["white"]),
                    (preview.x + 16, preview.y + 277))
        active = all_themes[cur[0]][0] == active_id
        instruction = "THIS THEME IS ACTIVE" if active else "PRESS Z TO APPLY THIS THEME"
        screen.blit(font_sm.render(instruction, True, p()["accent"]),
                    (preview.x + 16, preview.bottom - 25))

        # Bottom hint bar
        pygame.draw.line(screen, p()["border"], (0, screen_h - 34),
                         (screen_w, screen_h - 34))
        hx = PAD
        for key, act in [("UP/DOWN", "PREVIEW"), ("Z", "APPLY"), ("ESC", "BACK")]:
            ki = font_sm.render(key, True, p()["black"])
            kw = ki.get_width() + 10
            pygame.draw.rect(screen, p()["accent"], (hx, screen_h - 26, kw, 18),
                             border_radius=4)
            screen.blit(ki, (hx + 5, screen_h - 22)); hx += kw + 6
            ai = font_sm.render(act, True, p()["dim"])
            screen.blit(ai, (hx, screen_h - 22)); hx += ai.get_width() + 16

        pygame.display.flip()

    pygame.key.set_repeat(400, 60)  # restore launcher repeat
"""Shared, theme-aware chrome for MintKit's built-in apps."""
import pygame


def selected_color(palette):
    return tuple(min(255, c + 12) for c in palette["card"])


def header(screen, title, font, palette, height=38, right=None):
    width = screen.get_width()
    pygame.draw.rect(screen, palette["bar"], (0, 0, width, height))
    pygame.draw.line(screen, palette["border"], (0, height - 1), (width, height - 1))
    pygame.draw.rect(screen, palette["accent"], (12, 9, 4, max(8, height - 18)), border_radius=2)
    label = font.render(title, True, palette["white"])
    screen.blit(label, (24, (height - label.get_height()) // 2))
    if right is not None:
        screen.blit(right, (width - right.get_width() - 12, (height - right.get_height()) // 2))


def card(screen, rect, palette, selected=False):
    pygame.draw.rect(screen, selected_color(palette) if selected else palette["card"],
                     rect, border_radius=7)
    pygame.draw.rect(screen, palette["accent"] if selected else palette["border"],
                     rect, 1, border_radius=7)
    if selected:
        x, y, _, h = rect
        pygame.draw.rect(screen, palette["accent"], (x, y + 6, 3, max(1, h - 12)))


def visible_range(count, selected, capacity):
    start = max(0, min(selected - capacity + 1, count - capacity))
    return range(start, min(count, start + capacity))

"""Layered pixel art for elite enemies: ground sigils, auras and trait badges."""

from functools import lru_cache
from math import cos, pi, sin, tau

from .artwork import SPRITE_SIZES
from .late_waves import SHIELD_HITS, frenzied

# Outline, shade, body and highlight for each trait.
PALETTES = {
    'swift': ((74, 46, 12), (214, 138, 20), (255, 222, 62), (255, 251, 208)),
    'shield': ((14, 42, 84), (36, 118, 196), (126, 226, 255), (238, 253, 255)),
    'frenzy': ((66, 8, 48), (190, 20, 104), (255, 70, 160), (255, 216, 236)),
}
FRAMES = 16

BADGES = {
    'swift': ('.....33..', '....33...', '...33....', '..33333..', '....33...', '...32....', '..32.....'),
    'shield': ('.3333332.', '.3222221.', '.3223221.', '.3233321.', '.3223221.', '..32221..', '...321...'),
    'frenzy': ('....3....', '...32..3.', '.3.322.3.', '.3322322.', '.2323322.', '.1233221.', '..12221..'),
}


def _layer(width, height):
    import pygame as pg
    return pg, pg.Surface((width, height), pg.SRCALPHA)


@lru_cache(maxsize=256)
def sigil(trait, radius, frame):
    """A turning magic circle with six runes, seen from above."""
    reach = radius + 13
    pg, layer = _layer(reach * 2 + 1, reach * 2 + 1)
    dark, shade, body, light = PALETTES[trait]
    center = reach, reach
    pg.draw.circle(layer, (*shade, 62), center, radius + 9)
    for offset, width, color in ((11, 4, (*dark, 190)), (10, 2, (*body, 235)), (4, 1, (*shade, 220))):
        pg.draw.circle(layer, color, center, radius + offset, width)
    for i in range(6):
        angle = (i + frame / FRAMES) * tau / 6
        ux, uy = cos(angle), sin(angle)
        x, y = reach + ux * (radius + 7), reach + uy * (radius + 7)
        for size, color in ((6, dark), (4, body), (2, light)):
            pg.draw.polygon(layer, color, [
                (x + ux * size, y + uy * size), (x - uy * size * 0.6, y + ux * size * 0.6),
                (x - ux * size, y - uy * size), (x + uy * size * 0.6, y - ux * size * 0.6),
            ])
    return layer


@lru_cache(maxsize=512)
def wind(width, height, frame, front):
    """Three tapered gusts circle the body. Each half is drawn on its own side."""
    pg, layer = _layer(width + 38, height + 14)
    dark, shade, body, light = PALETTES['swift']
    middle, turn = layer.get_width() / 2, frame / FRAMES * tau
    gusts = []
    for index, level in enumerate((0.2, 0.5, 0.78)):
        for i in range(70):
            u = i / 69  # From the faint tail to the bright head.
            angle = turn + index * tau / 3 + u * 2.5
            if (sin(angle) > 0) == front:
                reach = width / 2 + 14 - 4 * index
                gusts.append((middle + cos(angle) * reach,
                              height + 7 - level * height + 7 * sin(angle) - 5 * u,
                              u * min(1, (1 - u) * 9)))
    # Finish each tone before the next so the outline never cuts the stroke into beads.
    for grow, color, strength in ((1.4, dark, 190), (0, body if front else shade, 255), (-1.6, light, 255)):
        for x, y, power in gusts:
            radius = 3.1 * power + grow
            if power > 0.08 and radius >= 0.5:
                pg.draw.circle(layer, (*color, round(strength * min(1, 0.35 + power))),
                               (round(x), round(y - (grow < 0))), round(radius))
    return layer


@lru_cache(maxsize=256)
def barrier(width, height, frame, cracked, struck):
    """A glassy hexagon dome with a bright rim, a moving sheen and late cracks."""
    pg, layer = _layer(width + 30, height + 20)
    dark, shade, body, light = PALETTES['shield']
    w, h = layer.get_size()
    layer.fill((*shade, 40))
    side = 9
    for row in range(-1, round(h / (side * 1.5)) + 2):
        for column in range(-1, round(w / (side * 1.732)) + 2):
            cx = (column + row % 2 / 2) * side * 1.732
            cy = row * side * 1.5
            sheen = max(0, 1 - abs((cx + cy) / (w + h) - (frame / FRAMES * 1.6 - 0.3)) * 7)
            points = [(cx + side * sin(i * tau / 6), cy + side * cos(i * tau / 6)) for i in range(6)]
            if sheen:
                pg.draw.polygon(layer, (*body, round(40 + 95 * sheen)), points)
            pg.draw.polygon(layer, (*body, round(85 + 120 * sheen)), points, 1)
    if cracked:
        for path in (((0.2, 0.2), (0.36, 0.31), (0.3, 0.44), (0.46, 0.53)),
                     ((0.84, 0.34), (0.68, 0.45), (0.74, 0.6), (0.6, 0.71)),
                     ((0.36, 0.31), (0.52, 0.27))):
            points = [(px * w, py * h) for px, py in path]
            pg.draw.lines(layer, (*dark, 220), False, points, 3)
            pg.draw.lines(layer, (*light, 255), False, points, 1)
    dome = pg.Surface((w, h), pg.SRCALPHA)
    pg.draw.ellipse(dome, (255, 255, 255, 255), (1, 1, w - 2, h - 2))
    layer.blit(dome, (0, 0), special_flags=pg.BLEND_RGBA_MULT)
    pg.draw.ellipse(layer, (*dark, 210), (0, 0, w, h), 4)
    pg.draw.ellipse(layer, light if struck else body, (1, 1, w - 2, h - 2), 3 if struck else 2)
    # A window glint on the upper left gives the dome its volume.
    pg.draw.arc(layer, light, (6, 6, w - 12, h - 12), pi * 0.62, pi * 0.88, 3)
    pg.draw.arc(layer, (*light, 150), (6, 6, w - 12, h - 12), pi * 0.93, pi * 0.99, 2)
    return layer


@lru_cache(maxsize=512)
def flames(width, height, frame, raging, front):
    """Tongues of fire: smoldering at the feet, then a full blaze once enraged."""
    pg, layer = _layer(width + 34, height + 34)
    dark, shade, body, light = PALETTES['frenzy']
    w, h = layer.get_size()
    turn = frame / FRAMES * tau
    count = 9 if not front else 7
    power = (0.34 if front else 1.0) if raging else (0.17 if front else 0.42)
    for outer, color in ((1.0, (*dark, 215)), (0.86, (*shade, 235)), (0.62, body), (0.34, light)):
        for i in range(count):
            u = (i + 0.5) / count * 2 - 1
            flicker = 0.78 + 0.22 * sin(turn * (1 + i % 2) + i * 2.4)
            rise = (h - 4) * power * (1 - 0.5 * u * u) * flicker * outer
            base = w / count * 0.95 * outer
            x, foot = w / 2 + u * (w / 2 - 8), h - 5 - 5 * (1 - u * u)
            sway = 5 * sin(turn + i * 1.7)
            pg.draw.polygon(layer, color, [
                (x - base, foot - 3), (x - base * 0.75, foot - rise * 0.42),
                (x + sway * 0.3, foot - rise * 0.6), (x + sway, foot - rise),
                (x + base * 0.7, foot - rise * 0.36), (x + base, foot - 3), (x, foot + 4),
            ])
    if raging and not front:
        for i in range(8):
            t = (frame / FRAMES + i * 0.31) % 1
            x = w / 2 + sin(i * 2.4 + t * 2) * (w / 2 - 6)
            size = round(4 * (1 - t)) + 1
            layer.fill(light if i % 2 else body, (round(x), round(h * 0.7 * (1 - t)), size, size))
    return layer


@lru_cache(maxsize=8)
def badge(trait):
    pg, layer = _layer(17, 17)
    dark, shade, body, light = PALETTES[trait]
    for inset, color in ((0, (18, 14, 26)), (1, body), (2, shade), (3, dark)):
        pg.draw.polygon(layer, color, [(8, inset), (16 - inset, 8), (8, 16 - inset), (inset, 8)])
    colors = {'1': shade, '2': body, '3': light}
    for y, row in enumerate(BADGES[trait]):
        for x, cell in enumerate(row):
            if cell != '.':
                layer.set_at((4 + x, 5 + y), colors[cell])
    return layer


def _place(draw, layer, x, bottom):
    width, height = layer.get_size()
    draw.pixel_effect(layer, x - width / 2, bottom - height, width, height)


def _frame(time, rate):
    return int(time * rate * FRAMES) % FRAMES


def draw_ground(draw, enemy, time):
    layer = sigil(enemy.elite, enemy.radius, _frame(time, 0.55))
    _place(draw, layer, enemy.x, enemy.y + layer.get_height() / 2)


def draw_back(draw, enemy, artwork, x, foot, time, target):
    width, height = SPRITE_SIZES[artwork]
    if enemy.elite == 'swift':
        _place(draw, wind(width, height, _frame(time, 1.3), False), x, foot + 6)
        if enemy.dash_left > 0 and not enemy.stunned:
            dx, dy = enemy.x - target[0], enemy.y - target[1]
            length = max(1, (dx * dx + dy * dy) ** 0.5)
            for step in (3, 2, 1):
                draw.effect_image(artwork, x + dx / length * step * 13,
                                  foot - height / 2 + dy / length * step * 13,
                                  width, height, opacity=0.5 - step * 0.11)
    elif enemy.elite == 'frenzy':
        _place(draw, flames(width, height, _frame(time, 1.7), frenzied(enemy), False), x, foot + 9)
    elif enemy.shield_hits:
        _gems(draw, enemy, x, foot, width, height, time, front=False)


def draw_front(draw, enemy, artwork, x, foot, time):
    width, height = SPRITE_SIZES[artwork]
    if enemy.elite == 'swift':
        _place(draw, wind(width, height, _frame(time, 1.3), True), x, foot + 6)
    elif enemy.elite == 'frenzy':
        _place(draw, flames(width, height, _frame(time, 1.7), frenzied(enemy), True), x, foot + 9)
    elif enemy.shield_hits:
        layer = barrier(width, height, _frame(time, 0.45), enemy.shield_hits <= 2, enemy.shield_wait > 0)
        _place(draw, layer, x, foot + 9)
        _gems(draw, enemy, x, foot, width, height, time, front=True)


def _gems(draw, enemy, x, foot, width, height, time, *, front):
    """One orbiting crystal for every hit the shield can still absorb."""
    dark, shade, body, light = ('#%02x%02x%02x' % color for color in PALETTES['shield'])
    for i in range(enemy.shield_hits):
        angle = i * tau / SHIELD_HITS + time * 1.6
        if (sin(angle) >= 0) != front:
            continue
        px = round(x + cos(angle) * (width / 2 + 17))
        py = round(foot - height * 0.36 + sin(angle) * 11)
        for size, color in ((8, dark), (6, body)):
            draw.polygon([(px, py - size), (px + size * 0.62, py), (px, py + size), (px - size * 0.62, py)], color)
        draw.polygon([(px, py - 6), (px, py + 6), (px + 4, py)], shade)
        draw.rect(px - 1, py - 3, 2, 3, light)


def draw_badge(draw, trait, x, y):
    layer = badge(trait)
    draw.pixel_effect(layer, x - 8, y - 8, *layer.get_size())


"""Translucent traffic-light and bark pulses at the game's logical pixel size."""

from functools import lru_cache
from math import ceil, cos, sin, tau


DURATION = 0.90
CHARGE = 0.15
TRAVEL = 0.50
BARK_TRAVEL_FRACTION = 0.55
# Paint broad, faint strokes first, then a fine lemon crest along the outside.
# Each layer gives the width, inset from the wave front and RGBA colour.
BANDS = (
    (32, 7, (125, 255, 98, 15)),
    (26, 6, (144, 255, 68, 36)),
    (20, 5, (162, 255, 51, 62)),
    (15, 4, (186, 255, 53, 91)),
    (10, 3, (208, 255, 52, 118)),
    (7, 2, (225, 255, 72, 136)),
    (4, 1, (247, 255, 116, 151)),
    (2, 0, (255, 255, 183, 178)),
)


@lru_cache(maxsize=8)
def _directions(count):
    return tuple((i * tau / count, cos(i * tau / count), sin(i * tau / count))
                 for i in range(count))


def _ripple(pg, layer, centre, radius, age, strength, echo=False):
    cx, cy = centre
    count = 144 if radius < 320 else 240
    phase = age * 7 + (0.6 if echo else 0)
    amplitude = min(12, radius * 0.094)
    thickness = min(1, radius / 42) * (0.50 if echo else 1)
    contour = []
    for angle, ux, uy in _directions(count):
        # Move overlapping swells in opposite directions so the crest keeps changing shape.
        swell = (0.55 * sin(5 * angle + phase) + 0.32 * sin(9 * angle - phase * 1.4)
                 + 0.18 * sin(16 * angle + phase * 2) + 0.09 * sin(31 * angle - phase))
        r = radius + amplitude * swell
        width = thickness * (1 + 0.22 * sin(7 * angle - phase) + 0.12 * sin(14 * angle + phase))
        contour.append((ux, uy, r, width))

    for weight, inset, (red, green, blue, alpha) in BANDS:
        points = [(cx + ux * (r - inset * w), cy + uy * (r - inset * w))
                  for ux, uy, r, w in contour]
        pg.draw.lines(layer, (red, green, blue, round(alpha * strength)), True,
                      points, max(1, round(weight * thickness)))

    if echo:
        return
    fade = 1 - strength
    for i in range(32):
        # Irregular gaps open out into streaks and tiny square motes at the limit.
        start = round((i + 0.4 * sin(i * 13)) * count / 32 + phase) % count
        ux, uy, r, _ = contour[start]
        if fade > 0:
            gap = round(fade * count / 32 * (1.6 + 0.75 * sin(i * 8)))
            if gap:
                vx, vy, _, _ = contour[(start + gap) % count]
                inner, outer = radius - 42, radius + 25
                pg.draw.polygon(layer, (0, 0, 0, 0), [
                    (cx + dx * dist, cy + dy * dist)
                    for dx, dy, dist in ((ux, uy, inner), (ux, uy, outer),
                                         (vx, vy, outer), (vx, vy, inner))
                ])
        if i % 3 and fade < 0.5:
            span = 2 + i % 5
            arc = [contour[(start + j) % count] for j in range(span)]
            inset = 1 if i % 2 else 10
            points = [(cx + x * (a - inset * w), cy + y * (a - inset * w))
                      for x, y, a, w in arc]
            pg.draw.lines(layer, (255, 255, 209, round(208 * strength)), False, points, 2)
        d = r + 5 + 12 * sin(4 * i + phase) + 20 * fade
        px, py = round(cx + ux * d), round(cy + uy * d)
        size = 1 + i % 3 + int(2 * fade)
        light = (255, 255, 185, round(210 * strength**0.5))
        pg.draw.rect(layer, light, (px, py, size, size))
        if i % 6 == 2:
            pg.draw.rect(layer, light, (px + 1, py - 2, 1, 7))
            pg.draw.rect(layer, light, (px - 2, py + 1, 7, 1))


def _bark_wave(pg, layer, centre, radius, progress):
    # A sharp circular front with a soft inward falloff and a fainter echo.
    fade = max(0, (progress - BARK_TRAVEL_FRACTION) / (1 - BARK_TRAVEL_FRACTION))
    strength = (1 - fade) ** 1.5
    r = round(radius)
    thickness = min(1, r / 38)
    for width, alpha in ((22, 14), (17, 28), (13, 46), (9, 72), (6, 109), (4, 161), (2, 236)):
        pg.draw.circle(layer, (255, 255, 255, round(alpha * strength)), centre,
                       r, max(1, round(width * thickness)))
    echo = r - round(26 * thickness)
    if echo > 12:
        pg.draw.circle(layer, (255, 255, 255, round(94 * strength)), centre, echo, 2)

    # Short radial streaks drift past the crest without distorting the circle.
    cx, cy = centre
    for i, (_, ux, uy) in enumerate(_directions(20)):
        d = r + 2 + i * 7 % 9 + 13 * fade
        length = (3 + i * 5 % 8) * strength
        pg.draw.line(layer, (255, 255, 255, round(195 * strength)),
                     (cx + ux * d, cy + uy * d),
                     (cx + ux * (d + length), cy + uy * (d + length)),
                     1 + i % 2)


def signal_frame(x, y, reach, progress, viewport, *, shockwave=False):
    """Return a clipped alpha surface and its top-left corner in logical coordinates."""
    import pygame as pg

    if progress < 0 or progress >= 1 or reach <= 0:
        return None
    if shockwave:
        travel = min(1, progress / BARK_TRAVEL_FRACTION)
        radius = 14 + (reach - 14) * (1 - (1 - travel) ** 1.5)
        extent = ceil(radius + 28)
    else:
        age = progress * DURATION
        if age == 0:
            return None
        travel = min(1, max(0, (age - CHARGE) / TRAVEL))
        radius = 18 + (reach - 18) * (1 - (1 - travel) ** 1.3)
        extent = ceil(max(60, radius + 52))
    bounds = pg.Rect(round(x) - extent, round(y) - extent, extent * 2 + 1, extent * 2 + 1)
    bounds = bounds.clip(viewport)
    if not bounds.width or not bounds.height:
        return None
    layer = pg.Surface(bounds.size, pg.SRCALPHA)
    cx, cy = round(x) - bounds.left, round(y) - bounds.top
    if shockwave:
        _bark_wave(pg, layer, (cx, cy), radius, progress)
        return layer, bounds.topleft
    if age < CHARGE * 2:
        charge = age / CHARGE
        flash = 1 - abs(charge - 1)
        for r in range(48, 0, -3):
            alpha = round(218 * flash * (1 - r / 51) ** 1.6)
            pg.draw.circle(layer, (232, 255, 94, alpha), (cx, cy - 10), r)
        if charge < 1:
            for i, (_, ux, uy) in enumerate(_directions(14)):
                d = 9 + (32 + 9 * sin(i * 5)) * (1 - charge)
                pg.draw.rect(layer, (250, 255, 163, round(240 * charge**0.5)),
                             (cx + d * ux, cy - 10 + d * uy, 3, 3))
    if age >= CHARGE:
        fade = max(0, (age - CHARGE - TRAVEL) / (DURATION - CHARGE - TRAVEL))
        _ripple(pg, layer, (cx, cy), radius, age, 1 - fade)
        echo = radius - 40 - 9 * sin(travel * 3) + 22 * fade
        if echo > 12:
            strength = 0.5 * min(1, (echo - 12) / 35) * (1 - fade) ** 2
            _ripple(pg, layer, (cx, cy), echo, age, strength, echo=True)
    return layer, bounds.topleft

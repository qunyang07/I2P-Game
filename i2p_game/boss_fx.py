"""Tung Tung Tung's pixel effects. Attack geometry stays in boss_attacks."""

from math import cos, hypot, pi, radians, sin, tau

from .boss_attacks import (
    CRACK_CLUB_SWING, CRACK_WARNING, ORBIT_RADIUS_X, ORBIT_RADIUS_Y, crack_span,
)
from .boss_club import snap_angle

INK = '#442535'
RUST = '#a34127'
EMBER = '#fb6928'
GOLD = '#ffbf45'
HOT = '#fff4bc'


def draw_orbit_egg(canvas, x, y, angle, dormant=False):
    """The head stays at the hit center. Sample the actual ellipse behind it."""
    if not dormant:
        import pygame as pg

        # Keep the entire curved wake on a two-pixel grid.
        layer = pg.Surface((80, 80), pg.SRCALPHA)
        trail = []
        for i in range(19):
            a = angle - (18 - i) * 0.058
            px = 40 + round((cos(a) - cos(angle)) * ORBIT_RADIUS_X / 2)
            py = 40 + round((sin(a) - sin(angle)) * ORBIT_RADIUS_Y / 2)
            trail.append((px, py))
            pg.draw.circle(layer, (255, 85, 20, 12 + i * 6), (px, py), 2 + i // 4)
        for i, (px, py) in enumerate(trail):
            pg.draw.circle(layer, (255, 108, 22, 55 + i * 11), (px, py), 1 + i // 6)
            if i > 5:
                pg.draw.circle(layer, GOLD, (px, py), 1 + i // 10)
            if i > 11:
                pg.draw.circle(layer, HOT, (px, py), 1)
            if i % 4 == 1:
                lift = round(4 * sin(angle * 5 + i))
                pg.draw.rect(layer, GOLD, (px + lift, py - 5, 1, 2))
        pg.draw.circle(layer, (255, 156, 38, 100), (40, 40), 8)
        canvas.pixel_effect(layer, x - 80, y - 80, 160, 160)

    x, y = round(x), round(y)
    rim = '#95adb9' if dormant else GOLD
    canvas.polygon([(x-4, y-13), (x+4, y-13), (x+10, y-6), (x+11, y+5),
                    (x+6, y+11), (x-6, y+11), (x-11, y+5), (x-10, y-6)],
                   '#253648' if dormant else INK, outline=rim, occludes_numbers=True)
    canvas.sprite('egg', x, y + 10)
    if not dormant:
        canvas.rect(x-6, y-10, 5, 2, HOT)
        canvas.rect(x-5, y-12, 2, 6, HOT)


def draw_club_trail(canvas, x, foot, right, angle, strength):
    """Trace the tip about the grip of the 104 x 140 club sprite, mirrored with it."""
    if strength <= 0:
        return
    import pygame as pg

    facing = 1 if right else -1
    cx, cy = x - facing * 4, foot - 56
    layer = pg.Surface((68, 68), pg.SRCALPHA)
    end = radians(snap_angle(angle))
    # The unrotated tip is about 30 px out and 42 px below the grip.
    span = min(radians(96), end + radians(125)) * strength
    for i in range(25):
        u = i / 24
        a = end - span * (1 - u)
        px = round(34 + facing * (15*cos(a) - 21*sin(a)))
        py = round(34 + 15*sin(a) + 21*cos(a))
        alpha = round(240 * strength * u)
        pg.draw.circle(layer, (255, 82, 17, alpha // 2), (px, py), 3 + round(4*u))
        pg.draw.circle(layer, (255, 146, 29, alpha), (px, py), 1 + round(3*u))
        if i > 6:
            pg.draw.circle(layer, (255, 250, 188, alpha), (px, py), 1 + round(u))
    canvas.pixel_effect(layer, cx-68, cy-68, 136, 136)


def draw_slam(canvas, point, radius, t):
    """A brief hit flash, then asymmetric pieces of wood and rising cinders."""
    x, y = point
    if t < 0.38:
        burst = []
        for i in range(16):
            a = i * pi / 8
            r = radius * (1 - t/0.38) * (0.26 if i % 2 else 0.82)
            burst.append((x + cos(a)*r, y + sin(a)*r*0.68))
        canvas.polygon(burst, HOT, outline=EMBER)
    for i in range(14):
        a = i * tau / 14 + 0.32
        reach = radius * (0.5 + 0.17*(i % 4)) * (1 - (1-t)**3)
        px = round(x + cos(a)*reach)
        py = round(y + 0.42*sin(a)*reach - (9 + i%5*6)*4*t*(1-t))
        size = round((3 + i%4)*(1-t))
        if not size:
            continue
        if i % 2:
            canvas.line((px, py), (px - cos(a)*size, py + size), GOLD if t < 0.6 else EMBER, 2)
            canvas.rect(px-1, py-1, 2, 2, HOT)
        else:
            canvas.polygon([(px-size, py), (px, py-size), (px+size, py-1), (px+1, py+size)],
                           '#ad5834', outline=INK)
            canvas.rect(px-1, py-size, size, 2, '#ffc270')


def draw_crack_wave(canvas, wave):
    """Paint the telegraph, moving damage front and cooling rock on separate passes."""
    import pygame as pg

    if wave.fade_progress >= 1:
        return
    points = [p for path in wave.paths for p in path]
    left, top = (round(min(axis)) - 32 for axis in zip(*points))
    width = round(max(x for x, _ in points) - left) // 2 + 16
    height = round(max(y for _, y in points) - top) // 2 + 16
    layer = pg.Surface((width, height), pg.SRCALPHA)

    def local(p):
        return round((p[0]-left)/2), round((p[1]-top)/2)

    def stroke(path, color, thickness):
        if len(path) < 2:
            return
        pts = [local(p) for p in path]
        pg.draw.lines(layer, color, False, pts, thickness)
        if thickness >= 3:
            for pt in pts:
                pg.draw.circle(layer, color, pt, thickness // 2)

    warning = wave.warning_progress
    front, fade = wave.front_progress, wave.fade_progress
    lane = round(wave.half_width)  # full diameter at half resolution
    for path in wave.paths:
        if front < 1:
            remaining = crack_span(path, front, 1)
            pulse = 0.5 - 0.5*cos((warning or 0)**2 * tau * 4)
            stroke(remaining, (255, 101, 32, 50), lane + 4)
            stroke(remaining, (255, 149, 46, round(160 + pulse*90)), lane)
            stroke(remaining, (90, 32, 34, 203), lane - 2)
            # Each arrow follows one bend of the actual damage path.
            for i, (a, b) in enumerate(zip(path, path[1:])):
                if (i + 0.5) / (len(path)-1) <= front:
                    continue
                dx, dy = b[0]-a[0], b[1]-a[1]
                scale = 1 / max(1, hypot(dx, dy))
                dx, dy = dx*scale, dy*scale
                x, y = (a[0]+b[0])/2, (a[1]+b[1])/2
                bright = warning is not None and (int(warning*14) % 6 == i or warning > 0.87)
                stroke(((x-3*dx+4*dy, y-3*dy-4*dx), (x+3*dx, y+3*dy),
                        (x-3*dx-4*dy, y-3*dy+4*dx)), HOT if bright else GOLD, 1)
        if front <= 0:
            continue
        reached = crack_span(path, 0, front)
        opacity = round(245*(1-fade))
        stroke(reached, (77, 44, 38, opacity), lane)
        stroke(reached, (30, 21, 33, opacity), lane - 3)
        # Short, charred side fractures stay behind the bright travelling ridge.
        for i, p in enumerate(path[1:-1], 1):
            if i / (len(path)-1) > front:
                break
            x, y = local(p)
            side = 1 if i % 2 else -1
            pg.draw.lines(layer, (52, 33, 39, opacity), False,
                          [(x,y), (x+side*4,y-4), (x+side*3,y-6), (x+side*7,y-8)], 1)
        for i in range(7):
            u = front - i * 0.034
            if u <= 0 or fade >= 0.55:
                continue
            x, y = local(crack_span(path, 0, u)[-1])
            x += (-1 if i % 2 else 1) * (3 + i)
            y -= round(9 * sin(i*pi/7))
            pg.draw.rect(layer, INK, (x-1, y, 3, 3))
            pg.draw.rect(layer, GOLD if i < 4 else RUST, (x-1, y, 3, 1))
        # Paint the active core last so debris cannot obscure the damage lane.
        hot = crack_span(path, wave.trail_start, front)
        stroke(hot, (255, 89, 10, opacity // 3), lane + 5)
        stroke(hot, (218, 53, 25, opacity), lane)
        stroke(hot, (255, 166, 32, opacity), lane - 2)
        stroke(hot, (255, 250, 193, opacity), 2)
    canvas.pixel_effect(layer, left, top, width*2, height*2)
    t = (wave.age - CRACK_WARNING) / 0.36
    if 0 <= t < 1:
        x, y = wave.origin
        draw_slam(canvas, (x + (21 if wave.facing_right else -21), y+4), 45, t)


def club_strength(wave):
    """Light the moving club only during the downswing and brief follow-through."""
    elapsed = wave.age - CRACK_WARNING
    return max(0, min(1, 1 + elapsed / CRACK_CLUB_SWING, 1 - elapsed / 0.12))

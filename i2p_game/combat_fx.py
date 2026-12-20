"""Pixel effects for combat. All positions and timers here are visual only."""

from functools import lru_cache
from math import cos, hypot, pi, sin, tau

from .boss_fx import draw_slam
from .config import NIULAI_PROJECTILE_COLOR


BLUE = ('#173b60', '#52ccff', '#e3faff')
GOLD = ('#754021', '#ffbc51', '#fff3c8')
VIOLET = ('#3b295f', '#b677ff', '#f2dbff')
CORAL = ('#702638', '#ff6575', '#ffe4cc')
SCARLET = ('#591a2d', NIULAI_PROJECTILE_COLOR, '#ffe0d9')
AQUA = ('#22536b', '#4bd3df', '#d9ffff')
STONE = ('#34434a', '#839395', '#fff3cd')
SIGNAL = ('#49751c', '#caff46', '#ffffb6')
MINT = ('#26584c', '#7ff1b0', '#efffe4')

BOLT_RIM = tuple((cos(i * tau / 24), sin(i * tau / 24)) for i in range(24))

DEBRIS_COLORS = {
    'bear': ('#391b18', '#995132', '#edab68'),
    'small_bear': ('#493030', '#b07b57', '#ffcf94'),
    'niulai': ('#7d1420', '#f04327', '#ffd444'),
    'nailong': GOLD,
    'naimouse': ('#79491c', '#f5bd47', '#fff29d'),
    'boss': ('#592d20', '#d3843c', '#ffd399'),
    'shark': ('#152644', '#138bd4', '#bceaff'),
}

GROUND_EFFECTS = {'sweep', 'stop_wave', 'lake_ripple', 'boss_step', 'defeat'}


@lru_cache(maxsize=48)
def dust_frame(frame, mirrored):
    """Small reusable pixel clouds. Each puff expands, drifts upward and dissolves."""
    import pygame as pg

    t = frame / 23
    layer = pg.Surface((48, 48), pg.SRCALPHA)
    # Horizontal drift, rise, peak size, start time. Offset the puffs so they billow.
    for dx, rise, radius, delay in (
        (-16, 9, 5, 0.02), (15, 13, 5, 0.08), (-8, 22, 7, 0.09),
        (6, 25, 6, 0.16), (10, 10, 6, 0.04), (-6, 11, 7, 0), (1, 17, 6, 0.20),
    ):
        u = (t - delay) / (1 - delay)
        if not 0 <= u < 1:
            continue
        x = round(24 + dx * (1 - 0.85 * (1 - u) ** 3) + 2 * sin(5 * u))
        y = round(35 - rise * u)
        r = max(1, round(radius * (0.37 + 0.63 * min(1, u * 4)) * (1 - u * u)))
        alpha = round(205 * (1 - u) ** 1.35)
        pg.draw.circle(layer, (103, 86, 77, alpha), (x, y + 1), r)
        pg.draw.circle(layer, (202, 184, 153, alpha), (x, y - 1), r)
        if r >= 3:
            pg.draw.circle(layer, (251, 234, 196, alpha), (x - 1, y - r // 2), r - 2)

    # Heavier grains fall while the finer dust is still rising.
    if t < 0.72:
        u = t / 0.72
        for i in range(11):
            x = round(24 + (i - 5) * (0.6 + 3.6 * u))
            y = round(35 - (7 + i % 4 * 4) * 4 * u * (1 - u) + 5 * u)
            size = 2 if i % 3 and u < 0.7 else 1
            color = (255, 228, 164) if i % 2 else (100, 85, 73)
            layer.fill((*color, round(245 * (1 - u * u))), (x, y, size, size))
    return pg.transform.flip(layer, True, False) if mirrored else layer


def posed_position(x, y, pose):
    if pose is None:
        return x, y
    progress = min(1.0, pose.age / pose.duration)
    return (
        x + pose.dx * (1 - progress) ** 2,
        y + pose.dy * (1 - progress) ** 2 - pose.lift * sin(pi * progress),
    )


def hit_feedback(pose):
    """Return a short recoil, a small rebound and a stepped white flash."""
    if pose is None:
        return 0, 0, 0
    t = min(1.0, pose.age / pose.duration)
    kick = (1 - t) ** 2 * cos(1.5 * pi * t)
    white = 218 if t < 0.30 else 112 if t < 0.55 else 48 if t < 0.75 else 0
    return pose.dx * kick, pose.dy * kick - pose.lift * sin(pi * t), white


def heading(origin, target):
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    length = hypot(dx, dy)
    return (dx / length, dy / length) if length else (1, 0)


def shift(point, direction, forward, side=0):
    x, y = point
    dx, dy = direction
    return x + dx * forward - dy * side, y + dy * forward + dx * side


class CombatEffects:
    def __init__(self, canvas):
        self.canvas = canvas

    def diamond(self, point, direction, length, width, color, outline=None, *, occludes_numbers=False):
        self.canvas.polygon((
            shift(point, direction, length),
            shift(point, direction, 0, width),
            shift(point, direction, -length),
            shift(point, direction, 0, -width),
        ), color, outline=outline, occludes_numbers=occludes_numbers)

    def sparks(self, point, progress, palette, reach, count=7, turn=0.0):
        dark, mid, light = palette
        color = light if progress < 0.46 else mid if progress < 0.78 else dark
        spread = reach * (0.20 + 0.80 * progress)
        for index in range(count):
            angle = index * tau / count + turn
            direction = cos(angle), sin(angle)
            distance = spread * (1.0 if index % 2 == 0 else 0.67)
            center = shift(point, direction, distance)
            self.diamond(center, direction, 2 + 4 * (1 - progress), 1.5,
                         color, outline=dark if progress < 0.55 else None)

    def impact(self, point, aim, progress, palette, size):
        # A fast, asymmetric glint across the strike, followed by flying sparks.
        dark, mid, light = palette
        spread = 1 - 0.82 * (1 - progress) ** 2
        self.sparks(point, spread, palette, size * 1.65, turn=0.36)
        if progress < 0.55:
            span = size * (1 - progress / 0.55)
            for scale, color, edge in ((span, mid, dark), (span * 0.72, light, None)):
                self.canvas.polygon([
                    shift(point, aim, dx * scale, dy * scale)
                    for dx, dy in ((1, 0), (0.2, 0.14), (0, 0.65), (-0.16, 0.16),
                                   (-0.78, 0), (-0.16, -0.16), (0, -0.65), (0.2, -0.14))
                ], color, outline=edge)

    def defeat(self, point, radius, progress, artwork=None):
        x, y = point
        dark, mid, light = DEBRIS_COLORS.get(artwork, GOLD)
        boss = artwork in ('boss', 'shark')
        count = 18 if boss else 11
        # Vary the burst by position without consuming any gameplay random numbers.
        turn = (round(x) * 17 + round(y) * 31) % 360 * pi / 180
        if progress < 0.25:
            self.glint(x, y, round(radius * 0.38 * (1 - 4 * progress)), light)
        for i in range(count):
            t = progress * (1 + (i % 4) * 0.12)
            if t >= 1:
                continue
            angle = turn + i * tau / count + 0.14 * sin(i * 5)
            travel = radius * (0.68 + 0.1 * (i % 5)) * (1 - 0.82 * (1 - t) ** 2)
            # Fan out quickly, then drop back to the ground under gravity.
            px = round(x + cos(angle) * travel)
            py = round(y + sin(angle) * travel * 0.56 + radius * (1.85 * t * t - 1.48 * t))
            size = round(((8 if boss else 6) + i % 3) * (1 - t * t))
            if size < 1:
                continue
            left, top = px - size // 2, py - size // 2
            fill = light if t < 0.16 or i % 3 == 0 else mid
            self.canvas.rect(left, top, size, size, fill, outline=dark if size >= 4 else None)
            if size >= 5:
                self.canvas.rect(left + 1, top + 1, size - 3, 1, '#fff6dc' if t < 0.3 else light)
            if i % 2 and t < 0.65:
                self.canvas.rect(round(px - 7 * cos(angle)), round(py - 5 * sin(angle)), 2, 2, light)

    def glint(self, x, y, span, color):
        if span < 1:
            return
        self.canvas.rect(x - span, y - 1, span * 2 + 1, 3, color)
        self.canvas.rect(x - 1, y - span, 3, span * 2 + 1, color)
        self.canvas.rect(x - 1, y - 1, 3, 3, '#fffefa')

    def pickup(self, x, y, energy, left):
        # Keep simultaneous energy and parts glints on opposite sides of the player.
        side, palette = (1, VIOLET) if energy else (-1, GOLD)
        for i in range(3):
            t = (1 - left) * 1.3 - i * 0.15
            if 0 <= t < 1:
                px = round(x + side * (14 + i * 7 + 4 * sin(pi * t)))
                py = round(y - 6 - 25 * t - (i % 2) * 9)
                span = round((5 - i) * sin(pi * (0.25 + 0.75 * t)))
                self.glint(px, py, span, palette[1 if i != 1 else 2])

    def ring(self, point, radius, color, *, height=0.68, turn=0.0, gap=0.10, width=2):
        if radius < 2:
            return
        x, y = point
        for index in range(12):
            angle = index * tau / 12 + turn
            points = [
                (
                    x + cos(angle + advance) * radius,
                    y + sin(angle + advance) * radius * height,
                )
                for advance in (gap, tau / 24, tau / 12 - gap)
            ]
            self.canvas.line(points[0], points[1], color, width=width)
            self.canvas.line(points[1], points[2], color, width=width)

    def sweep(self, point, reach, progress):
        x, y = point
        radius = reach * (0.54 + 0.46 * (1 - (1 - progress) ** 2))
        dark, mid, light = GOLD
        for arc in range(3):
            start = arc * tau / 3 + 2.7 * progress
            outer, inner = [], []
            for index in range(10):
                ratio = index / 9
                angle = start + ratio * 1.66
                edge = (3 + 10 * (1 - progress)) * sin(pi * ratio)
                outer.append((x + cos(angle) * radius, y + sin(angle) * radius))
                inner.append((x + cos(angle) * (radius - edge),
                              y + sin(angle) * (radius - edge)))
            self.canvas.polygon(outer + inner[::-1], mid if progress < 0.78 else dark,
                                outline=dark)
            if progress < 0.72:
                for first, second in zip(outer[2:8], outer[3:9]):
                    self.canvas.line(first, second, light, width=2)
        self.sparks(point, progress, GOLD, reach * 1.13, count=9, turn=progress)

    def enemy_slash(self, style, point, aim, progress):
        palette = CORAL if style == 'bear' else GOLD
        dark, mid, light = palette
        offsets = (-9, 0, 9) if style == 'bear' else (-6, 6)
        for offset in offsets:
            center = shift(point, aim, 10 * progress - 5, offset)
            self.canvas.polygon((
                shift(center, aim, -12, -8), shift(center, aim, 4, -4),
                shift(center, aim, 13, 8), shift(center, aim, 1, 3),
            ), mid if progress < 0.76 else dark, outline=dark)
            if progress < 0.57:
                self.canvas.line(shift(center, aim, -7, -6),
                                 shift(center, aim, 11, 7), light, width=2)
        self.sparks(point, progress, palette, 26, turn=0.35)

    def bite(self, point, aim, progress, palette=GOLD):
        dark, mid, light = palette
        spread = 5 + 11 * abs(0.5 - progress) * 2
        for side in (-1, 1):
            jaw = shift(point, aim, 5 * progress, side * spread)
            self.canvas.polygon((
                shift(jaw, aim, -11, 5 * side), shift(jaw, aim, 13, 3 * side),
                shift(jaw, aim, 9, -5 * side), shift(jaw, aim, 3, -side),
                shift(jaw, aim, -1, -6 * side), shift(jaw, aim, -6, -side),
            ), light if progress < 0.58 else mid, outline=dark)
        self.sparks(point, progress, palette, 24, count=5, turn=0.4)

    def splash(self, point, radius, progress):
        x, y = point
        dark, mid, light = AQUA
        self.ring(point, radius * (0.22 + 0.78 * progress), mid, height=0.55)
        self.ring(point, radius * (0.10 + 0.56 * progress), dark, height=0.55, turn=0.18)
        height = 31 * sin(pi * progress)
        for index in range(-2, 3):
            spread = index * (3 + 5 * progress)
            top = y - height * (1.0 - abs(index) * 0.16)
            self.canvas.polygon((
                (x + spread - 5, y), (x + spread - 3, top + 8),
                (x + spread, top), (x + spread + 3, top + 7), (x + spread + 5, y),
            ), mid, outline=dark)
            self.canvas.rect(x + spread - 1, top - 4, 2, 4, light)
        self.sparks((x, y - 6), progress, AQUA, radius, count=6)

    def muzzle(self, point, aim, progress, palette, size):
        dark, mid, light = palette
        center = shift(point, aim, 10 + 6 * progress)
        self.diamond(center, aim, size * (1 - 0.55 * progress), size * 0.40,
                     light if progress < 0.55 else mid, outline=dark)
        self.sparks(center, progress, palette, size * 2.3, count=6, turn=0.30)

    def upgrade(self, point, radius, progress):
        x, y = point
        dark, mid, light = GOLD
        color = light if progress < 0.53 else mid
        for index, side in enumerate((-1, 1, 0)):
            cx = x + side * (20 + progress * 13)
            cy = y - 20 - 40 * progress + index * 4
            span = (8 if side else 12) * (1 - 0.5 * progress)
            self.canvas.polygon((
                (cx - span, cy + 7), (cx, cy - 3), (cx + span, cy + 7),
                (cx + span, cy + 12), (cx, cy + 3), (cx - span, cy + 12),
            ), color, outline=dark)
        self.sparks((x, y - 24 - 24 * progress), progress, GOLD, radius, count=8)

    def repair(self, point, radius, progress):
        x, y = point
        dark, mid, light = MINT
        for index, offset in enumerate((-48, -25, 0, 25, 48)):
            cx = x + offset * (0.82 + 0.25 * progress)
            cy = y - 7 - 48 * progress - 7 * (index % 2)
            arm = 6 - 2 * progress
            color = light if progress < 0.65 else mid
            for width, part in ((4, dark), (2, color)):
                self.canvas.line((cx - arm, cy), (cx + arm, cy), part, width=width)
                self.canvas.line((cx, cy - arm), (cx, cy + arm), part, width=width)
        self.sparks((x, y - 15 - 27 * progress), progress, MINT, radius, count=9)

    def demolish(self, point, radius, progress):
        self.ring(point, radius * (0.28 + 0.85 * progress), STONE[1], height=0.56)
        self.sparks(point, progress, STONE, radius * 1.15, count=11, turn=0.4)
        for index in range(7):
            angle = index * tau / 7 + 0.32
            aim = cos(angle), sin(angle)
            x, y = shift(point, aim, radius * (0.21 + 0.70 * progress))
            y -= sin(pi * progress) * (9 + index % 3 * 5)
            size = max(2, 5 - 3 * progress)
            self.canvas.rect(x - size / 2, y - size / 2, size, size,
                             STONE[1], outline=STONE[0])

    def draw(self, effect):
        style, origin, point = effect.style, effect.origin, effect.target or effect.origin
        progress = effect.progress
        aim = heading(origin, point)
        if style == 'sweep':
            self.sweep(origin, effect.radius, progress)
        elif style == 'defeat':
            self.defeat(origin, effect.radius, progress, effect.artwork)
        elif style == 'giant_split':
            self.sparks(origin, progress, GOLD, effect.radius, count=10, turn=0.15)
            self.sparks(origin, progress, CORAL, effect.radius * 0.7, count=6, turn=0.5)
        elif style == 'boss_step':
            x, y = origin
            for index, side in enumerate((-1.0, -0.50, 0.45, 1.0)):
                drift = side * effect.radius * (0.2 + progress * 0.8)
                lift = (5 + index % 2 * 4) * progress
                size = max(1, round(4 * (1 - progress)))
                color = '#b4ac76' if progress < 0.45 else '#69725d'
                self.canvas.rect(x + drift, y - lift + index % 2 * 2,
                                 size + 1, size, color)
        elif style == 'upgrade':
            self.upgrade(origin, effect.radius, progress)
        elif style == 'repair':
            self.repair(origin, effect.radius, progress)
        elif style == 'demolish':
            self.demolish(origin, effect.radius, progress)
        elif style in ('bear', 'small_bear'):
            self.enemy_slash(style, point, aim, progress)
        elif style in ('nailong', 'naimouse'):
            self.bite(point, aim, progress)
        elif style == 'shell_break':
            self.sparks(origin, progress, SCARLET, 27, count=9, turn=0.35)
            self.sparks(origin, progress, GOLD, 17, count=5)
        elif style == 'shark_bite':
            self.bite(point, aim, progress, AQUA)
        elif style == 'wave_hit':
            self.sparks(point, progress, AQUA, 25, count=7, turn=0.4)
        elif style == 'boss':
            draw_slam(self.canvas, point, effect.radius, progress)
        elif style == 'stop_wave':
            self.canvas.signal_wave(*origin, effect.radius, progress)
        elif style == 'stop_hit':
            self.sparks((point[0], point[1] - 10), progress, SIGNAL, 23, count=6)
        elif style == 'lake_ripple':
            self.ring(origin, effect.radius * (0.28 + 0.72 * progress), AQUA[1])
            self.ring(origin, effect.radius * (0.16 + 0.51 * progress), AQUA[0], turn=0.24)
        elif style == 'splash':
            self.splash(point, effect.radius, progress)
        elif style == 'structure_dust':
            layer = dust_frame(round(progress * 23), aim[0] < 0)
            size = effect.radius * 2
            self.canvas.pixel_effect(layer, point[0] - size / 2, point[1] - size * 35 / 48, size, size)
        elif style == 'bark_hit':
            for side in (-5, 0, 5):
                self.canvas.line(shift(origin, aim, -4 + 6 * progress, side),
                                 shift(point, aim, -5 - 7 * progress, side),
                                 GOLD[2 if progress < 0.65 else 0], width=2)
            self.sparks(point, progress, GOLD, 19, count=5, turn=0.35)
        elif style in ('defender_cast', 'niulai_cast', 'egg_cast'):
            palette, size = {
                'defender_cast': (BLUE, 10), 'niulai_cast': (SCARLET, 13),
                'egg_cast': (VIOLET, 16),
            }[style]
            self.muzzle(origin, aim, progress, palette, size)
        elif style == 'egg_hit':
            self.sparks(point, progress, GOLD, max(24, effect.radius + 4), count=10)
            self.sparks(point, progress, STONE, 22, count=5, turn=0.32)
        elif style == 'sweep_hit':
            self.impact((point[0], point[1] - 7), aim, progress, GOLD, 21)
        elif style == 'defender_hit':
            self.impact(point, aim, progress, BLUE, 15)
        elif style == 'fissure_hit':
            draw_slam(self.canvas, point, 28, progress)
        elif style in ('niulai', 'niulai_hit'):
            self.diamond(point, aim, 12 * (1 - progress) + 2, 4 * (1 - progress),
                         SCARLET[2] if progress < 0.45 else SCARLET[1], outline=SCARLET[0])
            self.sparks(point, progress, SCARLET, 25, turn=0.36)

    def defender_bolt(self, point, aim, radius, traveled):
        dark, mid, light = BLUE
        x, y = point
        # Only the wake rotates. Grow it from the rear of the hit disc as the shot moves.
        length = min(max(0, traveled - radius), 24 + min(radius, 30))
        if length > 1:
            for width, reach, color in ((0.71, 1, dark), (0.53, 0.84, mid), (0.25, 0.65, light)):
                tail = shift(point, aim, -radius - length * reach)
                self.canvas.polygon((shift(point, aim, -radius * 0.55, radius * width),
                                     tail, shift(point, aim, -radius * 0.55, -radius * width)), color)
            for i, side in enumerate((-1, 1, -1)):
                dist = 5 + i * 7
                if length > dist:
                    px, py = shift(point, aim, -radius - dist, side * (radius * 0.48 + 2))
                    size = min(4, round(radius * 0.2) + 1)
                    self.canvas.rect(px - size/2, py - size/2, size, size, mid)
        # Register the complete silhouette for the tower-slot label occlusion pass.
        rim = [(x + radius * dx, y + radius * dy) for dx, dy in BOLT_RIM]
        self.canvas.polygon(rim, dark, occludes_numbers=True)
        self.canvas.circle(x, y, radius - max(1, round(radius * 0.1)), '#247dc8')
        self.canvas.circle(x, y - radius * 0.09, radius * 0.76, mid)
        self.canvas.circle(x, y, radius * 0.53, '#99f3ff')
        self.canvas.circle(x, y, radius * 0.36, light)
        self.canvas.circle(x - radius * 0.44, y - radius * 0.42, radius * 0.14, '#ffffff')

    def projectile(self, projectile):
        point = projectile.x, projectile.y
        aim = heading((0, 0), (projectile.vx, projectile.vy))
        style = projectile.visual_style
        if style == 'defender':
            self.defender_bolt(point, aim, projectile.radius, projectile.traveled)
            return
        dark, mid, light = SCARLET if style == 'niulai' else VIOLET
        length = min(projectile.traveled, 29)
        if length > 2:
            self.canvas.line(shift(point, aim, -length), point, dark, width=5)
            self.canvas.line(shift(point, aim, -length * 0.66), point, mid, width=3)
            self.canvas.line(shift(point, aim, -length * 0.38), point, light, width=1)
            for index, side in enumerate((-5, 4, -3)):
                dist = 9 + index * 7
                if length > dist:
                    x, y = shift(point, aim, -dist, side)
                    self.canvas.rect(x - 1, y - 1, 3, 3, mid)
        if projectile.artwork:
            self.canvas.sprite(projectile.artwork, projectile.x, projectile.y + 10)
        else:
            self.diamond(point, aim, 9, 7, mid, outline=dark, occludes_numbers=True)
            self.diamond(shift(point, aim, 2), aim, 6, 4, light)

    def dash(self, point, target, remaining):
        aim = heading(point, target)
        offset = int(remaining * 35) % 5
        for side, length in ((-8, 17), (0, 24), (8, 14)):
            tip = shift(point, aim, -13 - offset, side)
            end = shift(tip, aim, -length)
            self.canvas.line(tip, end, GOLD[0], width=3)
            self.canvas.line(tip, shift(tip, aim, -length * 0.67), GOLD[1], width=2)

    def bark(self, x, y, remaining):
        self.canvas.image('bark', x - 17, y - 55)
        offset = 6 * (1 - remaining)
        for side in (-1, 1):
            for row in range(2):
                start = (x + side * (18 + offset), y - 46 + row * 7)
                end = (start[0] + side * (9 - row * 2), start[1] - 4 + row * 7)
                self.canvas.line(start, end, GOLD[0], width=3)
                self.canvas.line(start, end, GOLD[2], width=1)

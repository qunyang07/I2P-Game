"""Timing and geometry for Tralalero Tralala's special attacks."""

from dataclasses import dataclass, field
from math import hypot


SHARK_ATTACK_NAMES = (
    ('撲咬', 'Bite'),
    ('破浪衝刺', 'Surf rush'),
    ('潮汐爆破', 'Tidal eruptions'),
)
DASH_WARNING = 0.78
DASH_TRAVEL = 0.33
DASH_RECOVERY = 0.26
DASH_HALF_WIDTH = 27
DASH_REACH = 285
DASH_TRIGGER = 235
DASH_COOLDOWN = 4.4
GEYSER_WARNING = 0.90
GEYSER_SPACING = 0.18
GEYSER_RADIUS = 39
GEYSER_VISUAL_TIME = 0.52
GEYSER_TRIGGER = 225
GEYSER_COOLDOWN = 5.0


def _direction(origin, target):
    dx, dy = target[0] - origin[0], target[1] - origin[1]
    length = hypot(dx, dy)
    return (dx / length, dy / length) if length else (1.0, 0.0)


@dataclass
class SharkDash:
    origin: tuple[float, float]
    end: tuple[float, float]
    age: float = 0.0
    hit_player: bool = False
    hit_walls: set[int] = field(default_factory=set)

    @property
    def progress(self):
        return max(0.0, min(1.0, (self.age - DASH_WARNING) / DASH_TRAVEL))

    def point(self, fraction):
        x, y = self.origin
        return x + (self.end[0] - x) * fraction, y + (self.end[1] - y) * fraction


@dataclass
class SharkGeysers:
    origin: tuple[float, float]
    centers: tuple[tuple[float, float], ...]
    age: float = 0.0

    def burst_time(self, index):
        return GEYSER_WARNING + index * GEYSER_SPACING

    def burst_age(self, index):
        return self.age - self.burst_time(index)


def make_shark_dash(origin, target, bounds, radius):
    left, top, width, height = bounds
    x, y = origin
    dx, dy = _direction(origin, target)
    # Shorten the lane at the field edge without changing its aim.
    reach = DASH_REACH
    for position, direction, low, high in (
        (x, dx, left + radius, left + width - radius),
        (y, dy, top + radius, top + height - radius),
    ):
        if abs(direction) > 1e-6:
            edge = high if direction > 0 else low
            reach = min(reach, max(0.0, (edge - position) / direction))
    return SharkDash(origin, (x + dx * reach, y + dy * reach))


def make_shark_geysers(origin, target, bounds):
    left, top, width, height = bounds
    dx, dy = _direction(origin, target)
    x, y = target
    centers = [target]
    for offset in (-92, 92):
        point = (x - dy * offset, y + dx * offset)
        if left + 12 <= point[0] <= left + width - 12 and top + 12 <= point[1] <= top + height - 12:
            centers.append(point)
    return SharkGeysers(origin, tuple(centers))

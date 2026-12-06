"""Geometry and timing shared by Boss attacks and their telegraphs."""

from dataclasses import dataclass, field
from math import atan2, ceil, cos, sin, tau

from .shark_attacks import SharkDash, SharkGeysers


ORBIT_RADIUS_X = 59.0
ORBIT_RADIUS_Y = 47.0
ORBIT_PERIOD = 2.5
ORBIT_EGG_RADIUS = 9.0
ORBIT_WALL_COOLDOWN = 0.90

CRACK_WARNING = 0.85
CRACK_TRAVEL = 0.52
CRACK_FADE = 0.30
CRACK_ACTIVE_TAIL = 0.22
CRACK_REACH = 176.0
CRACK_TRIGGER_RANGE = 207.0
CRACK_COOLDOWN = 4.60
CRACK_FIRST_DELAY = 1.30
CRACK_INTERRUPT_DELAY = 1.45
CRACK_GROUND_OFFSET = 10.0
CRACK_CLUB_LIFT = 0.52
CRACK_CLUB_SWING = 0.18
CRACK_CLUB_RECOVERY = 0.30


@dataclass
class BossCombatState:
    phase: int = 0
    entrance_index: int = 0
    orbit_age: float = 0.0
    orbit_wall_hits: dict[int, float] = field(default_factory=dict)
    crack_wave: 'BossCrackWave | None' = None
    crack_wait: float = CRACK_FIRST_DELAY
    shark_attack: SharkDash | SharkGeysers | None = None
    shark_wait: float = CRACK_FIRST_DELAY


def orbit_positions(x, y, age):
    turn = (age % ORBIT_PERIOD) * tau / ORBIT_PERIOD
    return tuple(
        (x + cos(angle) * ORBIT_RADIUS_X, y + sin(angle) * ORBIT_RADIUS_Y, angle)
        for angle in (turn, turn + tau / 2)
    )


@dataclass
class BossCrackWave:
    origin: tuple[float, float]
    paths: tuple
    facing_right: bool
    half_width: float = 7.0
    age: float = 0.0
    hit_player: bool = False
    hit_walls: set[int] = field(default_factory=set)

    @property
    def warning_progress(self):
        return self.age / CRACK_WARNING if self.age < CRACK_WARNING else None

    @property
    def club_angle(self):
        """Rotate the raised club down to the ground as the fissure releases."""
        raised_angle, impact_angle = -125.0, 10.0
        swing_start = CRACK_WARNING - CRACK_CLUB_SWING
        since_impact = self.age - CRACK_WARNING
        if self.age < CRACK_CLUB_LIFT:
            progress = self.age / CRACK_CLUB_LIFT
            return raised_angle * progress * progress * (3 - 2 * progress)
        if self.age < swing_start:
            return raised_angle
        if since_impact < 0:
            progress = (self.age - swing_start) / CRACK_CLUB_SWING
            return raised_angle + (impact_angle - raised_angle) * progress ** 2
        if since_impact < CRACK_CLUB_RECOVERY:
            progress = since_impact / CRACK_CLUB_RECOVERY
            return (impact_angle + 64 * progress) * (1 - progress) ** 2
        return None

    @property
    def front_progress(self):
        return max(0.0, min(1.0, (self.age - CRACK_WARNING) / CRACK_TRAVEL))

    @property
    def fade_progress(self):
        return max(0.0, min(1.0, (self.age - CRACK_WARNING - CRACK_TRAVEL) / CRACK_FADE))

    @property
    def trail_start(self):
        return max(0.0, self.front_progress - CRACK_ACTIVE_TAIL * (1 - self.fade_progress))


def make_crack_wave(origin, target):
    x, y = origin
    heading = atan2(target[1] - y, target[0] - x)
    paths = []
    bends = (0, 5, -5, 7, -4, 5, 0)
    for index, offset in enumerate((-0.68, 0, 0.68)):
        angle = heading + offset
        dx, dy = cos(angle), sin(angle)
        points = []
        for knot, bend in enumerate(bends):
            forward = 24 + (CRACK_REACH - 24) * knot / (len(bends) - 1)
            across = bend * (-1 if index == 1 else 1)
            points.append((x + dx * forward - dy * across, y + dy * forward + dx * across))
        paths.append(tuple(points))
    return BossCrackWave(origin, tuple(paths), facing_right=target[0] > x)


def crack_span(path, start, stop):
    """Clip a polyline to a fractional interval along its sections."""
    start = max(0.0, min(1.0, start))
    stop = max(0.0, min(1.0, stop))
    if stop <= start:
        return ()
    sections = len(path) - 1

    def point_at(value):
        position = value * sections
        index = min(int(position), sections - 1)
        t = position - index
        x, y = path[index]
        nx, ny = path[index + 1]
        return x + (nx - x) * t, y + (ny - y) * t

    middle = path[int(start * sections) + 1:ceil(stop * sections)]
    return point_at(start), *middle, point_at(stop)


def circle_touches_paths(x, y, radius, paths):
    radius_squared = radius * radius
    for path in paths:
        for (sx, sy), (ex, ey) in zip(path, path[1:]):
            dx, dy = ex - sx, ey - sy
            segment_squared = dx * dx + dy * dy
            if segment_squared:
                t = max(0.0, min(1.0, ((x - sx) * dx + (y - sy) * dy) / segment_squared))
            else:
                t = 0.0
            px, py = sx + dx * t, sy + dy * t
            if (x - px) ** 2 + (y - py) ** 2 <= radius_squared:
                return True
    return False

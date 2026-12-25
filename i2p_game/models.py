"""Small data objects used by the game and interface."""

from dataclasses import dataclass, field
from typing import Callable

from .config import DROP_BLINK_AFTER, ENEMY_KINDS, MILK_EGG_RADIUS
from .endless import GIANT_SIZE


@dataclass
class RunStats:
    damage: dict[str, int] = field(default_factory=dict)
    bosses: int = 0
    parts_collected: int = 0
    energy_collected: int = 0
    construction_parts: int = 0
    construction_energy: int = 0
    repairs: int = 0
    player_damage_taken: int = 0
    tower_damage_taken: int = 0
    auditorium_damage_taken: int = 0


@dataclass
class AttackPose:
    dx: float = 0.0
    dy: float = 0.0
    lift: float = 0.0
    duration: float = 0.2
    age: float = 0.0


@dataclass
class Enemy:
    kind: int
    x: float
    y: float
    hp: int
    max_hp: int
    base_wait: float = 0.0
    slowed: float = 0.0
    stunned: float = 0.0
    stun_duration: float = 0.0
    stun_elapsed: float = 0.0
    wall_wait: float = 0.0
    dash_wait: float = 0.0
    dash_left: float = 0.0
    knockback_effect: float = 0.0
    attack_pose: AttackPose | None = None
    walking: bool = False
    walk_distance: float = 0.0
    facing_right: bool = False
    player_egg_wait: float = 0.0
    stun_recovery: float = 0.0
    giant: bool = False
    lay_elapsed: float = 0.0
    hatch_left: float | None = None
    is_clone: bool = False
    control_count: int = 0
    hit_pose: AttackPose | None = field(default=None, compare=False)
    mark_left: float = 0.0
    elite: str | None = None
    shield_hits: int = 0
    shield_wait: float = 0.0

    @property
    def is_milk_egg(self):
        return self.hatch_left is not None

    @property
    def radius(self):
        if self.is_milk_egg:
            return MILK_EGG_RADIUS
        radius = ENEMY_KINDS[self.kind].radius
        return round(radius * GIANT_SIZE) if self.giant else radius


@dataclass
class Tower:
    kind: int
    upgrade_level: int = 1
    wait: float = 0.0
    wait_total: float = 0.0
    hp: int = 0
    max_hp: int = 0
    effect: float = 0.0
    locked: bool = False
    stun_targets: list = field(default_factory=list)
    attack_pose: AttackPose | None = None

    batches_dispensed: int = 0

    @property
    def upgraded(self):
        return self.upgrade_level > 1


@dataclass
class LakeFrog:
    x: float
    y: float
    damage: int
    max_hp: float = 20.0
    hp: float = 20.0
    age: float = 0.0


@dataclass
class Drop:
    x: float
    y: float
    energy: bool = False
    attracted: bool = False
    flight_velocity: tuple[float, float] = (0.0, 0.0)
    flight_time: float = 0.0
    flight_left: float = 0.0
    flight_peak: float = 0.0
    ground_age: float = 0.0
    snack: bool = False

    @property
    def blink_hidden(self):
        blink_time = self.ground_age - DROP_BLINK_AFTER
        return not self.attracted and blink_time >= 0 and int(blink_time * 5) % 2 == 1

    @property
    def lift(self):
        if self.flight_left <= 0:
            return 0.0
        progress = 1 - self.flight_left / self.flight_time
        return 4 * self.flight_peak * progress * (1 - progress)

    def advance_flight(self, dt):
        """Advance the scatter motion and return the time available for pickup."""
        if self.flight_left <= 0:
            return dt
        flight_dt = min(dt, self.flight_left)
        vx, vy = self.flight_velocity
        self.x += vx * flight_dt
        self.y += vy * flight_dt
        self.flight_left -= flight_dt
        return dt - flight_dt


@dataclass
class DamageNumber:
    x: float
    y: float
    amount: int
    color: str = '#fff1b3'
    age: float = 0.0
    lifetime: float = 0.8


@dataclass
class AttackEffect:
    style: str
    origin: tuple
    target: tuple | None = None
    radius: float = 0.0
    duration: float = 0.26
    age: float = 0.0
    artwork: str | None = None

    @property
    def progress(self):
        return self.age / self.duration


@dataclass
class BossDeath:
    """A boss that has lost its last health bar and is playing its final scene."""
    enemy: Enemy
    loot: tuple  # Energy flags, scattered when the body bursts.
    age: float = 0.0


@dataclass
class Projectile:
    x: float
    y: float
    vx: float
    vy: float
    damage: int
    splash_damage: int
    splash_radius: int
    radius: int = 5
    artwork: str | None = 'egg'
    target_type: str = 'enemies'
    color: str = '#78d7ff'
    traveled: float = 0.0
    owner: str = 'tower'
    pierces: int = 0
    hit_targets: list = field(default_factory=list, compare=False)

    @property
    def damage_source(self):
        if self.owner == 'tower':
            return 'egg'
        if self.owner == 'player':
            return 'ranged'
        return 'skill'

    @property
    def visual_style(self):
        if self.artwork == 'egg':
            return 'egg'
        return 'niulai' if self.target_type in ('base', 'player') else 'defender'


@dataclass
class Button:
    bounds: tuple
    action: Callable[[], None]

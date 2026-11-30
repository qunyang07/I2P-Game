"""Map layout and pacing for an unbounded survival run."""

from math import cos, isqrt, pi, sin, tau

from .config import BASE, BOSS_KIND


WORLD_WIDTH, WORLD_HEIGHT = 1640, 1140
FIELD = (BASE[0] - WORLD_WIDTH // 2, BASE[1] - WORLD_HEIGHT // 2, WORLD_WIDTH, WORLD_HEIGHT)
INNER_PAD_COUNT = 12
OUTER_PAD_COUNT = 16
BOSS_INTERVAL = 5
FIRST_MIXED_BOSS_WAVE = 15
NIGHT_CHANCE = 0.12
NIGHT_SPEED_MULTIPLIER = 1.18
NIGHT_HP_MULTIPLIER = 1.25


def ring(count, x_radius, y_radius):
    def pixel_offset(value):
        # Discard floating-point noise around exact half pixels for mirrored points.
        return round(round(value, 9))

    return tuple(
        (BASE[0] + pixel_offset(x_radius * sin(tau * index / count)),
         BASE[1] - pixel_offset(y_radius * cos(tau * index / count)))
        for index in range(count)
    )


INNER_PADS = ring(INNER_PAD_COUNT, 158, 149)
OUTER_PADS = ring(OUTER_PAD_COUNT, 333, 272)
SCATTERED_PADS = tuple(
    (BASE[0] + dx, BASE[1] + dy)
    for dx, dy in ((-476, -305), (-476, 305), (-100, 450), (346, 387),
                   (598, 128), (346, -387), (-100, -450), (598, -128),
                   (-598, 128), (-598, -128))
)
PADS = INNER_PADS + OUTER_PADS + SCATTERED_PADS
PAD_COSTS = ((10, 4),) * OUTER_PAD_COUNT + ((16, 7),) * len(SCATTERED_PADS)


def entrance(angle, margin=34):
    dx, dy = sin(angle), -cos(angle)
    reach = 1 / max(abs(dx) / (WORLD_WIDTH / 2 - margin),
                    abs(dy) / (WORLD_HEIGHT / 2 - margin))
    return BASE[0] + round(dx * reach), BASE[1] + round(dy * reach)


# Spawn along the same radials as the outer ring so upgrades can shape a route.
ENTRANCES = tuple(entrance(tau * index / OUTER_PAD_COUNT) for index in range(OUTER_PAD_COUNT))
BOSS_ENTRANCES = tuple(entrance(angle, margin=60) for angle in (-pi / 2, pi / 2, 0, pi))


def make_wave(index, rng):
    """Build just this wave. Later encounters interleave bosses and regulars."""
    number = index + 1
    size = 8 + index + isqrt(15 * index)
    weights = (55, 30, min(28, index * 5), min(26, max(0, index - 1) * 5))
    regulars = rng.choices(range(4), weights=weights, k=size)
    regulars[:2] = [0, 1]
    rng.shuffle(regulars)
    if number % BOSS_INTERVAL:
        return regulars

    bosses = min(3, 1 + number // 20)
    if number < FIRST_MIXED_BOSS_WAVE:
        return regulars + [BOSS_KIND]
    for index in range(bosses):
        position = (index + 1) * size // (bosses + 1) + index
        regulars.insert(position, BOSS_KIND)
    return regulars


def spawn_interval(index):
    interval = 0.40 + 1.03 / (1 + index / 13)
    later_progress = min(1.0, max(0, index - 11) / 38)
    return interval * (1 - 0.40 * later_progress)


def concurrent_regular_limit(index):
    later_capacity = min(18, max(0, index - 11) // 2)
    return 18 + min(38, index) + later_capacity


def enemy_hp_scale(index):
    return 1 + 0.069 * index + 0.0014 * index ** 2


def boss_hp(index, phase):
    health = 480 + 33 * index + 1.05 * index ** 2
    return round(health * (1 + 0.15 * phase))


def enemy_speed_scale(index):
    return 1 + 0.66 * index / (index + 22)


def enemy_damage_scale(index):
    return 1 + 0.65 * index / (index + 23)

"""Map layout and pacing for an unbounded survival run."""

from math import cos, isqrt, pi, sin, tau

from .config import BASE, BOSS_KIND, ENEMY_KINDS, NAIMOUSE_KIND, SHARK_BOSS_KIND


WORLD_WIDTH, WORLD_HEIGHT = 1312, 912
FIELD = (BASE[0] - WORLD_WIDTH // 2, BASE[1] - WORLD_HEIGHT // 2, WORLD_WIDTH, WORLD_HEIGHT)
INNER_PAD_COUNT = 12
MIDDLE_PAD_COUNT = 16
CORNER_PAD_INSET = 120
CORNER_PAD_DISTANCE_RATIO = 0.67
BOSS_INTERVAL = 5
FIRST_GIANT_WAVE = 11
GIANT_SIZE = 1.6
GIANT_HP_MULTIPLIER = 2.5
GIANT_SPEED_MULTIPLIER = 0.7
FIRST_MIXED_BOSS_WAVE = 15
FIRST_SHARK_BOSS_WAVE = 20
NIGHT_CHANCE = 0.12
NIGHT_SPEED_MULTIPLIER = 1.18
NIGHT_HP_MULTIPLIER = 1.25
# After wave 10, enemies compound every wave. Boss speed keeps its own curve.
GROWTH_START_WAVE = 10
HP_GROWTH = 0.05
BOSS_HP_GROWTH = 0.055  # Slightly higher, so no boss is weaker than on the old curve for long.
DAMAGE_GROWTH = 0.015
VENDING_HP_GROWTH = 0.02
SPEED_STEP = 0.08  # Per ten waves.
SPEED_MAX_STEPS = 5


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
MIDDLE_PADS = ring(MIDDLE_PAD_COUNT, 333, 272)
corner_dx = round((WORLD_WIDTH / 2 - CORNER_PAD_INSET) * CORNER_PAD_DISTANCE_RATIO)
corner_dy = round((WORLD_HEIGHT / 2 - CORNER_PAD_INSET) * CORNER_PAD_DISTANCE_RATIO)
OUTER_PADS = (
    (BASE[0] - corner_dx, BASE[1] - corner_dy),
    (BASE[0] + corner_dx, BASE[1] - corner_dy),
    (BASE[0] + corner_dx, BASE[1] + corner_dy),
    (BASE[0] - corner_dx, BASE[1] + corner_dy),
)
PADS = INNER_PADS + MIDDLE_PADS + OUTER_PADS
PAD_COSTS = ((10, 4),) * MIDDLE_PAD_COUNT + ((16, 7),) * len(OUTER_PADS)


def entrance(angle, margin=34):
    dx, dy = sin(angle), -cos(angle)
    reach = 1 / max(abs(dx) / (WORLD_WIDTH / 2 - margin),
                    abs(dy) / (WORLD_HEIGHT / 2 - margin))
    return BASE[0] + round(dx * reach), BASE[1] + round(dy * reach)


# Spawn along the same angles used to place the middle ring.
ENTRANCES = tuple(entrance(tau * index / MIDDLE_PAD_COUNT) for index in range(MIDDLE_PAD_COUNT))
BOSS_ENTRANCES = tuple(entrance(angle, margin=60) for angle in (-pi / 2, pi / 2, 0, pi))


def make_wave(index, rng):
    """Build just this wave. Later encounters interleave bosses and regulars."""
    number = index + 1
    size = 8 + index + isqrt(15 * index)
    weights = (55, 30, min(28, index * 5), min(26, max(0, index - 1) * 5),
               min(10, index * 2))
    regulars = rng.choices((0, 1, 2, 3, NAIMOUSE_KIND), weights=weights, k=size)
    regulars[:2] = [0, 1]
    if number == 2:
        regulars[2] = NAIMOUSE_KIND
    rng.shuffle(regulars)
    if number % BOSS_INTERVAL:
        return regulars

    bosses = min(3, 1 + number // 20)
    if number < FIRST_MIXED_BOSS_WAVE:
        return regulars + [BOSS_KIND]
    for index in range(bosses):
        position = (index + 1) * size // (bosses + 1) + index
        kind = SHARK_BOSS_KIND if number >= FIRST_SHARK_BOSS_WAVE and index % 2 == 0 else BOSS_KIND
        regulars.insert(position, kind)
    return regulars


def giant_slots(index, wave, rng):
    """Randomly promote one more regular every five waves, up to 10%."""
    number = index + 1
    if number < FIRST_GIANT_WAVE:
        return set()
    regulars = [slot for slot, kind in enumerate(wave) if not ENEMY_KINDS[kind].boss]
    count = min(1 + (number - FIRST_GIANT_WAVE) // 5, len(regulars) // 10)
    return set(rng.sample(regulars, count))


def spawn_interval(index):
    interval = 0.40 + 1.03 / (1 + index / 13)
    later_progress = min(1.0, max(0, index - 11) / 38)
    return interval * (1 - 0.40 * later_progress)


def concurrent_regular_limit(index):
    later_capacity = min(18, max(0, index - 11) // 2)
    return 18 + min(38, index) + later_capacity


def growth_waves(index):
    """Waves of compound growth so far. Wave 11 is the first."""
    return max(0, index + 1 - GROWTH_START_WAVE)


def enemy_hp_scale(index):
    early = min(index, GROWTH_START_WAVE - 1)
    return (1 + 0.069 * early + 0.0014 * early ** 2) * (1 + HP_GROWTH) ** growth_waves(index)


def boss_hp(index, phase):
    early = min(index, GROWTH_START_WAVE - 1)
    health = ((480 + 33 * early + 1.05 * early ** 2)
              * (1 + BOSS_HP_GROWTH) ** growth_waves(index))
    return round(health * (1 + 0.15 * phase))


def vending_hp(base, index):
    return round(base * (1 + VENDING_HP_GROWTH) ** growth_waves(index))


def boss_speed_scale(index):
    return 1 + 0.66 * index / (index + 22)


def enemy_speed_scale(index):
    """Regulars speed up once every ten waves, up to a fixed ceiling."""
    steps = min(SPEED_MAX_STEPS, (growth_waves(index) + 9) // 10)
    return boss_speed_scale(min(index, GROWTH_START_WAVE - 1)) * (1 + SPEED_STEP * steps)


def enemy_damage_scale(index):
    early = min(index, GROWTH_START_WAVE - 1)
    return (1 + 0.65 * early / (early + 23)) * (1 + DAMAGE_GROWTH) ** growth_waves(index)

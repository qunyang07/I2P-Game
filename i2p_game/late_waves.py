"""Late Endless pressure: the closing charge and elite regular enemies."""

from .config import ENEMY_KINDS

FIRST_CHARGE_WAVE = 15
CHARGE_SHARE = 0.2
CHARGE_WARNING_TIME = 3.0
CHARGE_INTERVAL = 0.24
CHARGE_SPREAD = 70

FIRST_ELITE_WAVE = 15
ELITE_SHARE, ELITE_SHARE_GROWTH, ELITE_MAX_SHARE = 0.12, 0.005, 0.25
ELITE_COLORS = {'swift': '#ffe23d', 'shield': '#8fe9ff', 'frenzy': '#ff3fa4'}
ELITE_HP_MULTIPLIER = 1.5
ELITE_LOOT_MULTIPLIER = 2
SWIFT_INTERVAL, SWIFT_DURATION = 2.8, 0.8
SHIELD_HITS = 5
# One volley costs a single shield charge, however many bolts land together.
SHIELD_GRACE = 0.15
FRENZY_HP_RATIO = 0.5
FRENZY_SPEED_MULTIPLIER = 1.5
FRENZY_DAMAGE_MULTIPLIER = 1.4


def charge_size(index, wave):
    if index + 1 < FIRST_CHARGE_WAVE:
        return 0
    return round(CHARGE_SHARE * sum(not ENEMY_KINDS[kind].boss for kind in wave))


def elite_slots(index, wave, taken, rng):
    """Give a growing share of the regulars a trait: 12% on wave 15, up to 25%."""
    if index + 1 < FIRST_ELITE_WAVE:
        return {}
    free = [slot for slot, kind in enumerate(wave)
            if not ENEMY_KINDS[kind].boss and slot not in taken]
    regulars = sum(not ENEMY_KINDS[kind].boss for kind in wave)
    share = min(ELITE_MAX_SHARE, ELITE_SHARE + ELITE_SHARE_GROWTH * (index + 1 - FIRST_ELITE_WAVE))
    count = min(round(regulars * share), len(free))
    return {slot: rng.choice(tuple(ELITE_COLORS)) for slot in rng.sample(free, count)}


def frenzied(enemy):
    return enemy.elite == 'frenzy' and enemy.hp <= enemy.max_hp * FRENZY_HP_RATIO


def draw_charge_sign(draw, x, y, time):
    """A blinking hazard triangle at the side the closing charge comes from."""
    lit = time * 2.6 % 1 < 0.55
    edge, fill, mark = (('#fff3a6', '#ff3b30', '#ffffff') if lit
                        else ('#8f3a34', '#4a1c22', '#a8635c'))
    for size, color in ((31, '#1c0f14'), (27, edge), (21, fill)):
        draw.polygon([(x, y - size), (x + size, y + size * 0.75), (x - size, y + size * 0.75)], color)
    draw.rect(x - 3, y - 9, 6, 13, mark)
    draw.rect(x - 3, y + 8, 6, 5, mark)

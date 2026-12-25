"""Bounded performance score for completed Endless runs."""

from math import expm1, sqrt


MAX_SCORE = 1_000_000
PLAYER_DAMAGE_SOURCES = ('melee', 'ranged', 'skill')


def saturation(value, scale):
    """Reward increasing totals with diminishing returns."""
    return -expm1(-value / scale)


def endless_score(waves, combat_seconds, kills, stats):
    player_damage = sum(stats.damage.get(source, 0) for source in PLAYER_DAMAGE_SOURCES)
    tower_damage = sum(stats.damage.values()) - player_damage
    pace_budget = 20 + 45 * waves + 1.2 * kills
    activity = saturation(waves + kills / 12, 16)

    progress = 760_000 * saturation(waves, 24)
    pace = 55_000 * activity * pace_budget / (pace_budget + combat_seconds)
    eliminations = 55_000 * (
        0.78 * saturation(kills, 300) + 0.22 * saturation(stats.bosses, 7)
    )
    combat = 60_000 * (
        0.45 * saturation(player_damage, 16_000)
        + 0.35 * saturation(tower_damage, 20_000)
        + 0.20 * saturation(sqrt(player_damage * tower_damage), 17_000)
    )
    # Raise the damage allowance as the player clears more waves. Tower wear is
    # weighted lightly because absorbing hits is part of a tower's role.
    exposure = 1 + 0.15 * waves
    efficiency = (
        0.45 / (1 + stats.player_damage_taken / (70 * exposure))
        + 0.40 / (1 + stats.auditorium_damage_taken / (105 * exposure))
        + 0.15 / (1 + stats.tower_damage_taken / (230 * exposure))
    )
    defense = 70_000 * saturation(waves + kills / 12, 20) * efficiency
    return max(0, min(MAX_SCORE, round(progress + pace + eliminations + combat + defense)))

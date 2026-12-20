"""Shared balance rules for upgrades beyond the regular campaign."""

from math import cos, radians, sin, tau

from .config import BLUE, DOG_KNOCKBACK_DISTANCE, GOLD, PURPLE, RED, UPGRADE_COSTS, PlayerUpgrade


PERK_LEVEL = 4
MIN_PLAYER_MELEE_COOLDOWN = 0.22
PLAYER_ORBIT_DISTANCE = 64
PLAYER_ORBIT_EGG_RADIUS = 10
PLAYER_ORBIT_HIT_INTERVAL = 0.48
PLAYER_ORBIT_SPEED = 2.5

ENDLESS_UPGRADES = (
    PlayerUpgrade('player_shot_count', 1, ('多重射擊', 'Multishot'),
                  ('每次發射子彈', 'Projectiles per shot'), BLUE),
    PlayerUpgrade('player_shot_radius', 2, ('強化彈體', 'Larger bolts'),
                  ('子彈半徑（像素）', 'Projectile radius (px)'), GOLD),
    PlayerUpgrade('player_orbit_count', 1, ('環繞奶蛋', 'Orbiting eggs'),
                  ('環繞奶蛋（傷害隨數量增加）', 'Eggs (damage scales with count)'), PURPLE),
    PlayerUpgrade('player_melee_cooldown', -0.08, ('近戰冷卻縮短', 'Quick melee'),
                  ('近戰冷卻（秒）', 'Melee cooldown (s)'), RED),
)


def extra_levels(level, endless):
    return max(0, level - 3) if endless else 0


def tower_upgrade_cost(level, endless=False):
    """Cost to advance from the given level, or None at the campaign cap."""
    if level < 3:
        return UPGRADE_COSTS[level - 1]
    if endless:
        return level + 1, 3 * level + 2
    return None


def tower_reach(definition, level, endless=False):
    if definition.mode == 'vending':
        return definition.reach
    if not definition.reach:
        return 0
    return (definition.reach + 22 * (level >= 2) + 18 * (level >= 3)
            + 9 * extra_levels(level, endless))


def tower_interval(interval, level, endless=False):
    factor = 0.8 if level == 2 else 0.65 if level >= 3 else 1.0
    return interval * factor / (1 + 0.07 * extra_levels(level, endless))


def tower_damage(damage, level, endless=False):
    if level == 1:
        return damage
    if level == 2:
        return damage * 3 // 2
    return damage * 2 + max(1, damage // 3) * extra_levels(level, endless)


def wall_taunt_range(level):
    return 0 if level < PERK_LEVEL else 110 + 8 * (level - PERK_LEVEL)


def steak_loot_range(level, attack_range):
    return 0 if level < PERK_LEVEL else attack_range + 35


def egg_volley_count(level):
    return 1 if level < PERK_LEVEL else 2 + (level - PERK_LEVEL) // 3


def steak_knockback(level, endless=False):
    extra = extra_levels(level, endless)
    return DOG_KNOCKBACK_DISTANCE + 6 * (level >= 2) + 6 * (level >= 3) + round(42 * extra / (extra + 13))


def tower_stun_duration(definition, level, endless=False, *, boss=False):
    duration = (definition.stun_duration + 0.7 * (level >= 2)
                + 0.8 * (level >= 3) + 0.12 * extra_levels(level, endless))
    return min(duration, 1.8 if boss else 4.4) if endless else duration


def egg_splash_radius(definition, level, endless=False):
    return (definition.splash_radius + 12 * (level >= 2)
            + 10 * (level >= 3) + 3 * extra_levels(level, endless))


def tower_perk_text(definition, level, endless=False):
    """Describe special effects that change when upgrading from this level."""
    next_level = level + 1
    unlocks = endless and next_level == PERK_LEVEL
    mode = definition.mode
    if mode == 'vending':
        if unlocks:
            return '每波 +1 次・解鎖零食', '+1 batch + snacks'
        return '每波 +1 次・每次 +1 份', '+1 batch, +1 drop'
    if mode == 'wall' and endless and next_level >= PERK_LEVEL:
        if unlocks:
            return '解鎖嘲諷', 'Unlocks taunt'
        return '嘲諷範圍擴大', 'Wider taunt'
    if mode == 'trap' and unlocks:
        return '解鎖召喚小奶蛙', 'Unlocks NaiFrog'
    if mode == 'stun':
        if tower_stun_duration(definition, next_level, endless) > tower_stun_duration(definition, level, endless):
            return '暈眩時間延長', 'Longer stun'
    if mode == 'dog':
        if unlocks:
            return '解鎖代收・擊退增強', 'Loot pickup + push'
        stronger = steak_knockback(next_level, endless) > steak_knockback(level, endless)
        if endless and level >= PERK_LEVEL:
            return ('代收擴大・擊退增強', 'Loot reach + push') if stronger else ('代收範圍擴大', 'Wider loot pickup')
        if stronger:
            return '擊退增強', 'Stronger knockback'
    if mode == 'egg':
        if unlocks:
            return '解鎖多重射擊・濺射擴大', 'Multishot + splash'
        if endless and egg_volley_count(next_level) > egg_volley_count(level):
            return '奶蛋 +1・濺射擴大', '+1 egg · wider splash'
        return '濺射範圍擴大', 'Wider splash'
    return None


def projectile_volley(vx, vy, count):
    """Spread one or more shots around an already normalized aim vector."""
    if count <= 1:
        return ((vx, vy),)
    separation = radians(min(8, 48 / (count - 1)))
    offsets = ((index - (count - 1) / 2) * separation for index in range(count))
    rotations = ((cos(angle), sin(angle)) for angle in offsets)
    return tuple(
        (vx * c - vy * s, vx * s + vy * c)
        for c, s in rotations
    )


def player_orbit_points(x, y, angle, count):
    return tuple(
        (x + PLAYER_ORBIT_DISTANCE * cos(phase), y + PLAYER_ORBIT_DISTANCE * sin(phase))
        for phase in (angle + index * tau / count for index in range(count))
    )

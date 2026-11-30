"""Shared balance rules for upgrades beyond the regular campaign."""

from math import cos, radians, sin, tau

from .config import BLUE, GOLD, PURPLE, RED, UPGRADE_COSTS, PlayerUpgrade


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
        return 3 * level + 2, 2 * level
    return None


def tower_reach(definition, level, endless=False):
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


def tower_perk_text(definition, level):
    if definition.mode == 'wall':
        if level < PERK_LEVEL:
            return 'Lv.4 解鎖嘲諷', 'Lv.4 unlocks taunt'
        radius = wall_taunt_range(level)
        return f'嘲諷半徑 {radius}', f'Taunt radius {radius}'
    if definition.mode == 'dog':
        if level < PERK_LEVEL:
            return 'Lv.4 解鎖代收', 'Lv.4 unlocks loot pickup'
        radius = steak_loot_range(level, tower_reach(definition, level, endless=True))
        return f'代收半徑 {radius}', f'Loot pickup radius {radius}'
    if definition.mode == 'egg':
        if level < PERK_LEVEL:
            return 'Lv.4 解鎖多重射擊', 'Lv.4 unlocks multishot'
        count = egg_volley_count(level)
        return f'射出 {count} 顆奶蛋', f'Fires {count} eggs'
    if definition.mode == 'stun':
        return '升級延長暈眩', 'Upgrades extend stun'
    if definition.mode == 'trap':
        if level < PERK_LEVEL:
            return 'Lv.4 解鎖召喚', 'Lv.4 unlocks summons'
        return '招喚小奶蛙', 'Summons NaiFrog'
    return None


def projectile_volley(vx, vy, count):
    """Spread one or more shots around an already normalized aim vector."""
    if count <= 1:
        return ((vx, vy),)
    separation = radians(min(8, 48 / (count - 1)))
    offsets = ((index - (count - 1) / 2) * separation for index in range(count))
    return tuple(
        (vx * cos(angle) - vy * sin(angle), vx * sin(angle) + vy * cos(angle))
        for angle in offsets
    )


def player_orbit_points(x, y, angle, count):
    return tuple(
        (x + PLAYER_ORBIT_DISTANCE * cos(phase), y + PLAYER_ORBIT_DISTANCE * sin(phase))
        for phase in (angle + index * tau / count for index in range(count))
    )

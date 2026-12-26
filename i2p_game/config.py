"""Shared game configuration and balance data."""

from dataclasses import dataclass

WIDTH, HEIGHT = 1152, 720
# Pygame draws internally at this multiple, then downsamples to the window.
RENDER_SCALE = 2
MIN_WINDOW_SCALE = 1.0
MAX_WINDOW_SCALE = 1.5
FIELD = (20, 108, 812, 555)
SIDE = (850, 108, 282, 555)
BASE = (425, 379)
BASE_RADIUS = 68
PLAYER_RADIUS = 15
PLAYER_PROJECTILE_HIT_RADIUS = 16

# Numbered clockwise from the north slot.
PADS = (
    (425, 235), (513, 260), (567, 374), (513, 498),
    (425, 516), (337, 498), (284, 374), (337, 260),
)
HARD_EXTRA_PADS = ((150, 385), (700, 385))
ALL_PADS = PADS + HARD_EXTRA_PADS
HARD_PAD_COSTS = ((12, 6), (18, 10))

# Each entrance extends one pad's straight route toward the field edge.
ENTRANCES = (
    (35, 365), (817, 365), (425, 648), (236, 123),
    (614, 123), (226, 648), (624, 648), (425, 123),
)
BOSS_ENTRANCE = ENTRANCES[0]

MAX_BASE_HP = 180
REPAIR_COST, REPAIR_HP = 4, 38
UPGRADE_COST = (2, 5)
UPGRADE_COSTS = (UPGRADE_COST, (3, 8))
STARTING_PLAYER_HP = 100
PLAYER_MELEE_RANGE = 78
PLAYER_MELEE_COOLDOWN = 1.05
PLAYER_MELEE_FLASH_DURATION = 0.22
PLAYER_RANGED_RANGE = 153
PLAYER_RANGED_INTERVAL = 0.49
DROP_ATTRACT_RANGE = 60
DROP_COLLECT_RANGE = 14
DROP_ATTRACT_SPEED = 420
DROP_BURST_DISTANCE = (18, 36)
DROP_BURST_HEIGHT = (12, 22)
DROP_BURST_TIME = (0.24, 0.36)
DROP_BLINK_AFTER = 16.0
DROP_DESPAWN_AFTER = 20.0
MAX_CONTROLS_PER_ENEMY = 3
DOG_KNOCKBACK_DISTANCE = 34
DOG_EFFECT_DURATION = 0.38
DOG_KNOCKBACK_EFFECT_DURATION = 0.55
EGG_PROJECTILE_SPEED = 420
NIULAI_PROJECTILE_COLOR = '#fa3750'

BG = '#0c1621'
PANEL = '#162534'
BORDER = '#2d4558'
TEXT = '#ffffff'
MUTED = '#d3e1eb'
GREEN = '#8ee5ae'
BLUE = '#78d7ff'
GOLD = '#ffd181'
PURPLE = '#c9b3ff'
RED = '#ff8580'


@dataclass(frozen=True)
class EnemyKind:
    name: tuple
    artwork: str
    hp: int
    speed: int
    base_damage: int
    player_damage: int
    radius: int
    color: str
    attack_interval: float = 0.9
    attack_range: int = 0
    ranged: bool = False
    boss: bool = False
    dash_interval: float = 0.0
    dash_duration: float = 0.0
    targets_player: bool = False
    xp_reward: int = 20


# Ordinary enemies use different health, speed, attack timing, and attack style.
ENEMY_KINDS = (
    EnemyKind(('熊', 'Bear'), 'bear', 64, 43, 10, 12, 15, RED, 1.0,
              xp_reward=20),
    EnemyKind(('小熊', 'Small bear'), 'small_bear', 32, 92, 5, 7, 11, '#ffac66', 0.68,
              dash_interval=3.8, dash_duration=0.65, xp_reward=15),
    EnemyKind(('牛來', 'Niulai'), 'niulai', 58, 46, 8, 9, 15, PURPLE, 1.2, 118, True,
              xp_reward=24),
    EnemyKind(('奶龍', 'Nailong'), 'nailong', 72, 84, 8, 20, 13, GOLD, 0.85,
              targets_player=True, xp_reward=25),
    EnemyKind(('tung tung tung sahur', 'tung tung tung sahur'), 'boss', 1250, 24, 24, 25, 31, RED, 1.15,
              boss=True, xp_reward=60),
    EnemyKind(('Tralalero Tralala', 'Tralalero Tralala'), 'shark',
              1350, 30, 25, 24, 33, '#76d6ef', 1.12, boss=True, xp_reward=75),
    EnemyKind(('奶鼠', 'Naimouse'), 'naimouse', 60, 40, 7, 9, 14, GOLD, 1.0,
              xp_reward=18),
)
BOSS_KIND = 4
SHARK_BOSS_KIND = 5
NAIMOUSE_KIND = 6
MILK_EGG_INTERVAL = 3.0
MILK_EGG_HATCH_TIME = 4.0
MILK_EGG_HP_RATIO = 0.4
MILK_EGG_RADIUS = 12
BOSS_WAVE = 4
BOSS_PHASE_COUNT = 3
BOSS_PHASE_SPEED_MULTIPLIERS = (1.0, 1.2, 1.35)
FIELD2_START_WAVE = 3


def standard_boss_hp(kind, wave, difficulty, encounter):
    hp = kind.hp + 120 * wave
    if difficulty == 'hard':
        return round(hp * (1.35 if encounter == 1 else 1.7))
    return hp

WAVES = (
    (0, 0, 1, 0, 1, 0, 0, 1),
    (0, 1, 2, 0, 1, 0, 2, 1, 0, 1, 2, NAIMOUSE_KIND, 3),
    (1, 2, 0, 1, 2, 0, 1, 0, 2, 1, 0, 2, 0, 1, 2, NAIMOUSE_KIND, 3, 3),
    (2, 1, 0, 1, 2, 0, 1, 2, 0, 1, NAIMOUSE_KIND, 2, 1, 2, 0, 1, 2, NAIMOUSE_KIND, 1, 2, 3, 3, 3),
    (1, 2, 0, 1, 2, 0, 2, 1, 0, 2, 1, NAIMOUSE_KIND, 1, 2, 0, 2, 1, 2, 0, 1, 2,
     NAIMOUSE_KIND, 1, 2, 3, 3, 3, 3),
)

# Hard mode continues for three more waves after its first boss encounter.
HARD_WAVES = WAVES + (
    (0, 1, 2, NAIMOUSE_KIND, 3, 1, 2, 0, 1, 2, 3, NAIMOUSE_KIND, 1, 2, 3, 3),
    (1, 2, 0, 3, 1, 2, NAIMOUSE_KIND, 3, 1, 2, 0, 3, 1, 2, 3, 3, 3, NAIMOUSE_KIND, 1),
    (2, 3, 1, 0, 2, 3, 1, NAIMOUSE_KIND, 2, 3, 1, 0, 2, 3, 1, 2, 3, 3, 3, 3, NAIMOUSE_KIND, 1),
)

# Longer gaps make each wave last longer and leave more time to react.
SPAWN_INTERVALS = (1.45, 1.3, 1.18, 1.08, 0.98)
HARD_SPAWN_INTERVALS = SPAWN_INTERVALS + (0.78, 0.68, 0.58)


@dataclass(frozen=True)
class DefenseKind:
    name: tuple
    description: tuple
    cost: tuple
    reach: int
    damage: int
    interval: float
    color: str
    artwork: str
    mode: str
    durability: int = 0
    stun_duration: float = 0.0
    splash_radius: int = 0


SNACK_HEAL = 8

DEFENSES = (
    DefenseKind(('紅綠燈', 'Traffic light'), ('大範圍暫停敵人', 'Stuns groups of enemies'),
                (6, 0), 220, 0, 6.0, GREEN, 'traffic_light', 'stun', stun_duration=1.7),
    DefenseKind(('施工圍牆', 'Construction wall'), ('便宜、脆弱，可阻擋路線', 'Cheap, fragile path blocker'),
                (2, 0), 0, 0, 0.0, MUTED, 'wall', 'wall', durability=88),
    DefenseKind(('成功湖', 'Cheng Kung Lake'), ('淹沒單一敵人，冷卻較久', 'Drowns one enemy; long cooldown'),
                (5, 0), 66, 0, 6.5, BLUE, 'lake', 'trap'),
    DefenseKind(('牛排', 'Steak'), ('範圍吠叫攻擊並擊退敵人', 'Area damage and knockback'),
                (6, 0), 140, 15, 2.0, GOLD, 'dog', 'dog'),
    DefenseKind(('奶蛋發射器', 'Egg launcher'), ('遠程蛋彈，可波及附近敵人', 'Long-range egg with splash damage'),
                (8, 0), 200, 34, 1.25, PURPLE, 'egg_launcher', 'egg', splash_radius=38),
    DefenseKind(('販賣機', 'Vending machine'), ('定時噴出資源，吸引附近敵人攻擊', 'Drops resources and draws nearby enemies.'),
                (20, 0), 110, 0, 8.0, RED, 'vending_machine', 'vending', durability=30),
)

@dataclass(frozen=True)
class PlayerUpgrade:
    stat: str
    amount: int | float
    title: tuple[str, str]
    label: tuple[str, str]
    color: str

    @property
    def description(self):
        if self.stat == 'player_orbit_count':
            return ('環繞奶蛋 +1，每顆傷害提升',
                    'Orbit egg +1, each egg gains damage')
        zh, en = self.label
        return f'{zh} {self.amount:+g}', f'{en} {self.amount:+g}'


UPGRADES = (
    PlayerUpgrade('damage', 8, ('攻擊強化', 'Power'),
                  ('攻擊傷害', 'Attack damage'), GOLD),
    PlayerUpgrade('max_player_hp', 25, ('生命強化', 'Vitality'),
                  ('最大與目前生命', 'Max and current HP'), GREEN),
    PlayerUpgrade('player_speed', 30, ('移動強化', 'Agility'),
                  ('移動速度', 'Movement speed'), BLUE),
    PlayerUpgrade('player_melee_range', 20, ('近戰範圍', 'Melee reach'),
                  ('近戰半徑（像素）', 'Melee radius (px)'), RED),
    PlayerUpgrade('player_ranged_rate', 0.45, ('遠程射速', 'Rapid fire'),
                  ('每秒發射次數', 'Shots per second'), BLUE),
    PlayerUpgrade('player_pickup_range', 24, ('資源吸附', 'Loot magnet'),
                  ('吸附半徑（像素）', 'Pickup radius (px)'), PURPLE),
)

"""Wave progression, combat, economy, and upgrade rules."""

import random
from math import cos, hypot, sin, sqrt, tau

from . import endless, late_waves, signal_wave, wave_events

from .boss_attacks import (
    BossCombatState, CRACK_COOLDOWN, CRACK_FIRST_DELAY, CRACK_GROUND_OFFSET, CRACK_INTERRUPT_DELAY,
    CRACK_TRIGGER_RANGE, ORBIT_EGG_RADIUS, ORBIT_WALL_COOLDOWN,
    circle_touches_paths, crack_span, make_crack_wave, orbit_positions,
)
from .boss_walk import STEP_DISTANCE
from .config import (
    ALL_PADS, BASE, BASE_RADIUS, BLUE, BOSS_ENTRANCE, BOSS_KIND, BOSS_PHASE_COUNT,
    BOSS_PHASE_SPEED_MULTIPLIERS,
    BOSS_WAVE, DEFENSES, DOG_EFFECT_DURATION,
    DOG_KNOCKBACK_EFFECT_DURATION, DROP_ATTRACT_RANGE, DROP_ATTRACT_SPEED,
    DROP_BURST_DISTANCE, DROP_BURST_HEIGHT, DROP_BURST_TIME,
    DROP_COLLECT_RANGE, DROP_DESPAWN_AFTER,
    EGG_PROJECTILE_SPEED, ENEMY_KINDS, ENTRANCES,
    FIELD, HARD_PAD_COSTS, HARD_SPAWN_INTERVALS, HARD_WAVES, MAX_BASE_HP, MAX_CONTROLS_PER_ENEMY,
    MILK_EGG_HATCH_TIME, MILK_EGG_HP_RATIO, MILK_EGG_INTERVAL, MILK_EGG_RADIUS,
    NAIMOUSE_KIND, NIULAI_PROJECTILE_COLOR,
    PADS, PLAYER_MELEE_COOLDOWN,
    PLAYER_MELEE_FLASH_DURATION, PLAYER_MELEE_RANGE, PLAYER_PROJECTILE_HIT_RADIUS, PLAYER_RADIUS, PLAYER_RANGED_INTERVAL,
    PLAYER_RANGED_RANGE, REPAIR_COST, REPAIR_HP, SPAWN_INTERVALS,
    SHARK_BOSS_KIND, SNACK_HEAL, STARTING_PLAYER_HP, UPGRADES, WAVES, standard_boss_hp,
)
from .endless_upgrades import (
    ENDLESS_UPGRADES, MIN_PLAYER_MELEE_COOLDOWN, PERK_LEVEL,
    PLAYER_ORBIT_EGG_RADIUS, PLAYER_ORBIT_HIT_INTERVAL,
    PLAYER_ORBIT_SPEED, egg_splash_radius, egg_volley_count, extra_levels, player_orbit_points,
    projectile_volley, steak_knockback, steak_loot_range, tower_damage, tower_interval, tower_reach,
    tower_stun_duration,
    tower_upgrade_cost, wall_taunt_range,
)
from .geometry import distance, slide_past_circle
from .relics import AURA_RADIUS, Relics
from .models import (
    AttackEffect, AttackPose, BossDeath, DamageNumber, Drop, Enemy, LakeFrog, Projectile, RunStats, Tower,
)
from .shark_attacks import (
    DASH_COOLDOWN, DASH_HALF_WIDTH, DASH_RECOVERY, DASH_TRAVEL, DASH_TRIGGER, DASH_WARNING,
    GEYSER_COOLDOWN, GEYSER_RADIUS, GEYSER_TRIGGER, GEYSER_VISUAL_TIME, SharkDash,
    make_shark_dash, make_shark_geysers,
)


PICKUP_PULSE_DURATION = 0.36
LAKE_FROG_SPEED = 205
LAKE_FROG_HEALTH_DECAY = 4
LAKE_FROG_RADIUS = 9
LAKE_FROG_BLAST_RADIUS = 39


BOSS_SHIFT_TIME = 0.9
BOSS_NOTICE_TIME = 1.85
# Real seconds. The body bursts and drops its loot partway through the scene.
BOSS_DEATH_TIME = 2.8
BOSS_BURST_TIME = 1.7
# Energy dropped for every part when an enemy is defeated.
ENERGY_PER_PART = 2
LEVEL_EFFECT_TIME = 1.15
READY_TIME = 1.3
START_TIME = 0.8
BUILD_HINT_TIME = 5.0


class Game:
    def __init__(self):
        self.reset()
        self.phase = 'title'

    def reset(self, difficulty='normal', *, mode='standard'):
        self.mode = mode
        survival = mode == 'endless'
        self.difficulty = difficulty = 'normal' if survival else difficulty
        self.field = endless.FIELD if survival else FIELD
        self.base = BASE
        self.pads = endless.PADS if survival else ALL_PADS
        self.entrances = endless.ENTRANCES if survival else ENTRANCES
        self.endless_ready = survival
        self.free_practice = False
        self.practice_enemy_placed = False
        self.endless_cleared = 0
        self.standard_cleared = 0
        self.event = self.next_event = None
        self.bear_side = 0
        self.endless_boss_states = {}
        self.waves = HARD_WAVES if difficulty == 'hard' else WAVES
        self.spawn_intervals = HARD_SPAWN_INTERVALS if difficulty == 'hard' else SPAWN_INTERVALS
        self.phase = 'combat'
        self.wave = 0
        self.rng = random.Random()
        self.damage_rng = random.Random()
        self.drop_rng = random.Random()
        self.upgrade_rng = random.Random()
        self.event_rng = random.Random()
        self.queue_wave()
        self.boss_spawned = False
        self.boss_is_practice = False
        self.boss_shifts = []
        self.boss_deaths = []
        self.sounds = set()  # Cues raised since the interface last played them.
        self.shift_age = 0.0
        self.level_fx_left = 0.0
        self.boss_encounters = 0
        self.boss_preparation = False
        self.boss_phase = 0
        self.reset_boss_attacks()
        self.player_x = self.base[0]
        self.player_y = self.base[1] + BASE_RADIUS + PLAYER_RADIUS + 24
        self.player_hp = self.max_player_hp = STARTING_PLAYER_HP
        self.base_hp = MAX_BASE_HP
        self.dev_invincible = False
        self.used_developer_tools = False
        self.player_speed, self.damage = 240, 24
        self.player_melee_range = PLAYER_MELEE_RANGE
        self.player_melee_cooldown = PLAYER_MELEE_COOLDOWN
        self.player_facing_right = False
        self.player_walking = False
        self.player_walk_distance = 0.0
        self.player_ranged_rate = 1 / PLAYER_RANGED_INTERVAL
        self.player_pickup_range = DROP_ATTRACT_RANGE
        self.player_shot_count = 1
        self.player_shot_radius = 7
        self.player_orbit_count = 0
        self.player_orbit_angle = 0.0
        self.attack_wait = self.hurt_wait = 0.0
        self.melee_wait = self.melee_flash = 0.0
        self.parts = self.energy = self.kills = self.xp = 0
        self.stats = RunStats()
        self.level, self.next_xp = 1, 100
        self.reroll_used = False
        self.upgrade_choices = ()
        self.relics = Relics()
        self.elapsed = 0.0
        self.selected_pad = 0
        self.enemies = []
        self.lake_frogs = []
        self.projectiles = []
        self.drops = []
        self.damage_numbers = []
        self.attack_effects = []
        self.pickup_pulses = {}  # Remaining fraction by Drop.energy, one pulse per resource.
        self.player_attack_pose = None
        self.towers = [None] * len(self.pads)
        self.unlocked_pads = [
            self.pad_unlock_cost(index) is None for index in range(len(self.pads))
        ]
        self.notice = ('', '')
        self.notice_left = 0.0
        self.notice_error = False
        self.loss_reason = ('', '')
        self.tutorial_active = False
        self.tutorial_moved = False
        self.tutorial_hit = False
        self.opening_age = 0.0
        if survival:
            self.phase = 'prepare'
            self.parts, self.energy = 18, 8

    @property
    def night_event(self):
        return self.event == 'night'

    @night_event.setter
    def night_event(self, active):
        self.event = 'night' if active else None

    @property
    def wave_total(self):
        return len(self.wave_queue)

    @property
    def enemies_remaining(self):
        return self.wave_total - self.spawned + sum(enemy.hp > 0 for enemy in self.enemies)

    @property
    def standard_boss_due(self):
        return not self.boss_spawned and (
            self.wave == BOSS_WAVE
            or (self.difficulty == 'hard' and self.wave == len(self.waves) - 1)
        )

    def pad_unlock_cost(self, index):
        if self.mode == 'endless' and endless.INNER_PAD_COUNT <= index < len(self.pads):
            return endless.PAD_COSTS[index - endless.INNER_PAD_COUNT]
        if self.difficulty == 'hard' and len(PADS) <= index < len(self.pads):
            return HARD_PAD_COSTS[index - len(PADS)]
        return None

    @property
    def charge_start(self):
        return self.wave_total - self.charge_count

    @property
    def charge_active(self):
        """True from the warning until the last charging enemy has entered."""
        return self.phase == 'combat' and self.charge_warned and self.spawned < self.wave_total

    def side_entrance(self, side):
        return self.entrances[side * len(self.entrances) // 4]

    def queue_wave(self):
        self.rush_count = self.charge_count = 0
        self.charge_side = 0
        self.charge_warned = False
        self.elite_slots = {}
        if self.mode == 'endless':
            self.wave_queue = endless.make_wave(self.wave, self.rng)
            self.giant_slots = endless.giant_slots(self.wave, self.wave_queue, self.rng)
            if self.event == 'bears':
                self.rush_count = wave_events.rush_size(self.wave + 1)
                self.wave_queue[:0] = [1] * self.rush_count
                self.giant_slots = {i + self.rush_count for i in self.giant_slots}
            elif self.event == 'mutation':
                candidates = [i for i, kind in enumerate(self.wave_queue)
                              if not ENEMY_KINDS[kind].boss and i not in self.giant_slots]
                count = min(len(candidates), len(self.giant_slots))
                self.giant_slots.update(self.rng.sample(candidates, count))
            self.charge_count = late_waves.charge_size(self.wave, self.wave_queue[self.rush_count:])
            self.charge_side = self.rng.randrange(4)
            taken = self.giant_slots.union(range(self.rush_count))
            self.elite_slots = late_waves.elite_slots(self.wave, self.wave_queue, taken, self.rng)
        else:
            self.giant_slots = set()
            self.wave_queue = list(self.waves[self.wave])
            self.rng.shuffle(self.wave_queue)
        self.route_queue = list(self.entrances)
        self.rng.shuffle(self.route_queue)
        self.spawned = 0
        self.spawn_wait = 0.75

    def begin_tutorial(self):
        """Set up a safe, hands-on practice round before the real game."""
        self.reset()
        self.tutorial_active = True
        self.opening_age = None

    def spawn_tutorial_target(self):
        """Place a stationary, low-health target within melee range."""
        if not self.enemies:
            x, y = self.player_x + 54, self.player_y
            self.enemies.append(Enemy(0, x, y, 32, 32))

    def message(self, chinese, english, *, error=False):
        self.notice = chinese, english
        self.notice_left = 2.6
        self.notice_error = error

    def dev_set_wave(self, wave):
        """Restart the selected wave for developer testing."""
        self.used_developer_tools = True
        self.free_practice = False
        self.practice_enemy_placed = False
        if self.mode == 'endless':
            self.wave = max(0, int(wave))
        else:
            self.wave = max(0, min(len(self.waves) - 1, int(wave)))
        self.event = self.next_event = None
        self.queue_wave()
        self.clear_wave_field()
        self.boss_encounters = int(self.difficulty == 'hard' and self.wave > BOSS_WAVE)
        self.endless_cleared = self.wave
        self.standard_cleared = self.wave
        self.endless_ready = False
        self.phase = 'combat'
        self.message(f'開發者模式：從第 {self.wave + 1} 波開始',
                     f'Developer mode: restarted at wave {self.wave + 1}')

    def clear_wave_field(self):
        """Remove transient combat state while keeping the selected wave and forecast."""
        self.boss_shifts.clear()
        self.boss_deaths.clear()
        self.relics.quakes.clear()
        self.relics.pending.clear()
        self.relics.dash_left = 0.0
        self.opening_age = None
        self.level_fx_left = 0.0
        self.reset_vending()
        self.enemies.clear()
        for tower in self.towers:
            if tower is not None and DEFENSES[tower.kind].mode == 'stun':
                tower.stun_targets.clear()
                tower.effect = 0.0
        self.projectiles.clear()
        self.drops.clear()
        self.lake_frogs.clear()
        self.damage_numbers.clear()
        self.attack_effects.clear()
        self.pickup_pulses.clear()
        self.endless_boss_states.clear()
        self.boss_spawned = False
        self.boss_preparation = False
        self.boss_phase = 0
        self.reset_boss_attacks()

    def toggle_free_practice(self):
        if not self.free_practice and self.phase == 'combat':
            self.dev_set_wave(self.wave)
        else:
            self.clear_wave_field()
        if not self.free_practice:
            self.free_practice = True
            self.phase = 'combat'
            self.spawned = self.wave_total
            self.message('自由對練：請放置敵人', 'Free practice: place enemies to fight')
        else:
            self.return_to_training_prep()
            self.message('已清空戰場，可以建造或開始波次', 'Field cleared. Build or start a wave')

    def return_to_training_prep(self):
        self.free_practice = self.practice_enemy_placed = False
        self.spawned = 0
        self.spawn_wait = 0.75
        self.charge_warned = False
        self.phase = 'prepare'
        self.endless_ready = self.endless_cleared <= self.wave
        self.projectiles.clear()
        self.lake_frogs.clear()
        self.clear_dog_effects()

    def dev_place_enemy(self, kind_index, x, y):
        """Place a selected enemy at a chosen world position."""
        if not 0 <= kind_index < len(ENEMY_KINDS):
            return False
        kind = ENEMY_KINDS[kind_index]
        if kind.boss:
            if any(ENEMY_KINDS[enemy.kind].boss and enemy.hp > 0 for enemy in self.enemies):
                return False
            if self.mode == 'endless':
                self.spawn_endless_boss(kind_index)
            else:
                self.spawn_boss(kind_index, scheduled=False)
                self.phase = 'combat'
            self.enemies[-1].x, self.enemies[-1].y = x, y
            self.enemies[-1].facing_right = self.base[0] > x
        else:
            self.enemies.append(self.new_regular_enemy(kind_index, x, y))
        if self.free_practice:
            self.practice_enemy_placed = True
        self.used_developer_tools = True
        return True

    def dev_toggle_invincible(self):
        self.used_developer_tools = True
        self.dev_invincible = not self.dev_invincible
        if self.dev_invincible:
            self.player_hp = self.max_player_hp
            self.base_hp = MAX_BASE_HP
        self.message('無敵模式：開' if self.dev_invincible else '無敵模式：關',
                     'Invincibility: ON' if self.dev_invincible else 'Invincibility: OFF')

    def advance_wave(self):
        if self.phase != 'prepare':
            return
        self.relics.quakes.clear()
        self.relics.dash_left = 0.0
        self.opening_age = None
        self.clear_dog_effects()
        if self.mode != 'endless':
            self.reset_boss_attacks()
        self.attack_effects = [
            effect for effect in self.attack_effects
            if effect.style in ('repair', 'upgrade', 'demolish')
        ]
        self.player_attack_pose = None
        self.melee_flash = 0.0
        for tower in self.towers:
            if tower is not None:
                tower.attack_pose = None
        self.projectiles.clear()
        if self.boss_preparation:
            self.boss_preparation = False
            self.phase = 'combat'
            self.notice_left = 0.0
            self.spawn_boss()
            return
        if self.mode == 'endless' or self.wave + 1 < len(self.waves):
            self.event, self.next_event = self.next_event, None
            if not self.endless_ready:
                self.wave += 1
                self.queue_wave()
            self.endless_ready = False
            self.reset_vending()
            if self.event == 'festival':
                self.parts += 8
                self.energy += 4
            self.boss_spawned = False
            self.boss_preparation = False
            self.boss_phase = 0
            self.phase = 'combat'
            self.notice_left = 0.0

    def build_hp(self, defense):
        """Starting durability. Endless vending machines toughen with the waves."""
        if self.mode == 'endless' and defense.mode == 'vending':
            return endless.vending_hp(defense.durability, self.wave)
        return defense.durability

    def reset_vending(self):
        """Start a fresh production cycle only when the actual wave changes."""
        for tower in self.towers:
            if tower is not None and DEFENSES[tower.kind].mode == 'vending':
                tower.batches_dispensed = 0
                tower.wait = tower.wait_total = DEFENSES[tower.kind].interval
                # Growth keeps the damage already taken in proportion.
                max_hp = self.build_hp(DEFENSES[tower.kind])
                if tower.max_hp and tower.max_hp != max_hp:
                    tower.hp = max(1, round(tower.hp * max_hp / tower.max_hp))
                    tower.max_hp = max_hp

    def clear_dog_effects(self):
        """Discard bark animation timers when leaving combat."""
        for tower in self.towers:
            if tower is not None and DEFENSES[tower.kind].mode == 'dog':
                tower.effect = 0.0

    def can_afford(self, cost):
        return self.parts >= cost[0] and self.energy >= cost[1]

    def spend(self, cost, *, construction=False):
        if not self.can_afford(cost):
            self.message('資源不足', 'Insufficient resources', error=True)
            return False
        self.parts -= cost[0]
        self.energy -= cost[1]
        if construction:
            self.stats.construction_parts += cost[0]
            self.stats.construction_energy += cost[1]
        return True

    @property
    def repair_cost(self):
        """Parts per repair. Wave 1 uses index 0, including its preparation phase."""
        return REPAIR_COST + self.wave

    def repair(self):
        if self.phase != 'prepare':
            return
        if self.base_hp == MAX_BASE_HP:
            self.message('禮堂耐久已滿', 'Auditorium durability is full', error=True)
            return
        if self.spend((self.repair_cost, 0)):
            self.stats.repairs += 1
            restored = min(REPAIR_HP, MAX_BASE_HP - self.base_hp)
            self.base_hp += restored
            self.add_attack_effect('repair', self.base, radius=BASE_RADIUS, duration=0.90)
            self.message(f'禮堂耐久 +{restored}', f'Auditorium +{restored} HP')

    def build(self, kind):
        if self.phase != 'prepare' or not 0 <= kind < len(DEFENSES):
            return
        if not self.unlocked_pads[self.selected_pad]:
            self.unlock_pad(self.selected_pad)
            return
        if self.towers[self.selected_pad] is not None:
            self.message('這個建造點已有防禦設施', 'This pad is already occupied', error=True)
            return
        defense = DEFENSES[kind]
        if self.spend(defense.cost, construction=True):
            self.towers[self.selected_pad] = Tower(
                kind, hp=self.build_hp(defense), max_hp=self.build_hp(defense),
                wait=defense.interval if defense.mode == 'vending' else 0,
                wait_total=defense.interval if defense.mode == 'vending' else 0,
            )
            self.sounds.add('build')
            self.message(f'已建造{defense.name[0]}', f'{defense.name[1]} built')

    def unlock_pad(self, index):
        cost = self.pad_unlock_cost(index)
        if self.phase != 'prepare' or cost is None:
            return
        if self.unlocked_pads[index]:
            self.message('這個建造點已解鎖', 'This pad is already unlocked', error=True)
            return
        if self.spend(cost, construction=True):
            self.unlocked_pads[index] = True
            self.selected_pad = index
            self.message('額外建造點已解鎖', 'Extra defense slot unlocked')

    def upgrade_tower(self):
        if self.phase != 'prepare':
            return
        tower = self.towers[self.selected_pad]
        if tower is None:
            self.message('請先在這裡建造防禦設施', 'Build a defense on this pad first', error=True)
            return
        endless_mode = self.mode == 'endless'
        cost = tower_upgrade_cost(tower.upgrade_level, endless_mode)
        if cost is None:
            self.message('這個設施已達最高等級', 'This defense is fully upgraded', error=True)
        elif self.spend(cost, construction=True):
            tower.upgrade_level += 1
            if DEFENSES[tower.kind].mode == 'wall':
                tower.max_hp += (44 if tower.upgrade_level == 2 else
                                 60 + 8 * extra_levels(tower.upgrade_level, endless_mode))
                tower.hp = tower.max_hp
            tower.attack_pose = AttackPose(lift=9, duration=0.38)
            self.add_attack_effect('upgrade', self.pads[self.selected_pad],
                                   radius=34, duration=0.78)
            self.sounds.add('upgrade')
            self.message('設施效果已提升', 'Defense upgraded')

    def demolition_refund(self, pad_index):
        tower = self.towers[pad_index]
        if tower is None:
            return 0, 0
        parts, energy = DEFENSES[tower.kind].cost
        endless_mode = self.mode == 'endless'
        levels = tower.upgrade_level if endless_mode else min(3, tower.upgrade_level)
        for level in range(1, levels):
            upgrade_parts, upgrade_energy = tower_upgrade_cost(level, endless_mode)
            parts += upgrade_parts
            energy += upgrade_energy
        return parts // 2, energy // 2

    def demolish_tower(self, pad_index):
        if (self.phase != 'prepare' or self.tutorial_active
                or not 0 <= pad_index < len(self.towers)):
            return False
        tower = self.towers[pad_index]
        if tower is None:
            return False
        parts, energy = self.demolition_refund(pad_index)
        self.towers[pad_index] = None
        self.parts += parts
        self.energy += energy
        self.add_attack_effect('demolish', self.pads[pad_index], radius=38, duration=0.59)
        name_zh, name_en = DEFENSES[tower.kind].name
        self.message(f'已拆除{name_zh}，返還 {parts} 零件和 {energy} 能量',
                     f'{name_en} dismantled. Refunded {parts} parts and {energy} energy.')
        return True

    @property
    def reroll_cost(self):
        return 2 + (self.level - 1) // 2

    def roll_upgrades(self, exclude=()):
        pool = UPGRADES + ENDLESS_UPGRADES if self.mode == 'endless' else UPGRADES
        if self.player_melee_cooldown <= MIN_PLAYER_MELEE_COOLDOWN:
            pool = tuple(upgrade for upgrade in pool if upgrade.stat != 'player_melee_cooldown')
        available = [upgrade for upgrade in pool if upgrade not in exclude]
        return tuple(self.upgrade_rng.sample(available, 3))

    def reroll_upgrades(self):
        if self.phase != 'upgrade' or self.reroll_used or self.energy < self.reroll_cost:
            return False
        self.upgrade_choices = self.roll_upgrades(exclude=self.upgrade_choices)
        self.energy -= self.reroll_cost
        self.reroll_used = True
        return True

    def offer_upgrades(self):
        self.reroll_used = False
        self.upgrade_choices = self.roll_upgrades()
        self.phase = 'upgrade'

    def choose_upgrade(self, choice):
        if self.phase != 'upgrade' or not 0 <= choice < len(self.upgrade_choices):
            return False
        upgrade = self.upgrade_choices[choice]
        self.xp -= self.next_xp
        self.level += 1
        self.level_fx_left = LEVEL_EFFECT_TIME
        self.next_xp = 100 + (self.level - 1) * 60
        self.apply_upgrade(upgrade)
        self.sounds.add('level_up')
        if self.xp >= self.next_xp:
            self.offer_upgrades()
        else:
            self.upgrade_choices = ()
            return_to_prep = self.boss_preparation or (
                self.mode == 'endless' and (self.endless_ready or self.endless_cleared == self.wave + 1)
            ) or (
                self.difficulty == 'hard' and self.wave == BOSS_WAVE and self.boss_spawned
                and self.spawned == self.wave_total and not self.enemies
            )
            self.phase = 'prepare' if return_to_prep else 'combat'
            self.clear_dog_effects()
        return True

    def apply_upgrade(self, upgrade):
        new_value = getattr(self, upgrade.stat) + upgrade.amount
        if upgrade.stat == 'player_melee_cooldown':
            new_value = max(MIN_PLAYER_MELEE_COOLDOWN, round(new_value, 2))
            self.melee_wait = min(self.melee_wait, new_value)
        setattr(self, upgrade.stat, new_value)
        if upgrade.stat == 'max_player_hp':
            self.player_hp += upgrade.amount
        elif upgrade.stat == 'player_ranged_rate':
            self.attack_wait = min(self.attack_wait, 1 / self.player_ranged_rate)

    def manual_attack(self):
        """Damage every enemy in the defender's circular melee radius."""
        if self.phase != 'combat' or self.cutscene or self.melee_wait > 0:
            return False
        self.melee_wait = self.player_melee_cooldown
        self.melee_flash = PLAYER_MELEE_FLASH_DURATION
        origin = (self.player_x, self.player_y)
        self.player_attack_pose = AttackPose(lift=9, duration=0.24)
        self.add_attack_effect('sweep', origin, radius=self.player_melee_range, duration=0.30)
        damage = self.damage + 16
        hit_count = 0
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            dx, dy = enemy.x - self.player_x, enemy.y - self.player_y
            gap = hypot(dx, dy)
            if gap > self.player_melee_range + enemy.radius:
                continue
            self.damage_enemy(enemy, damage, origin, melee=True)
            self.add_attack_effect('sweep_hit', origin, (enemy.x, enemy.y), duration=0.22)
            hit_count += 1
        self.relics.on_melee(self, origin, damage, hit_count)
        if hit_count:
            self.message('近戰命中敵人', 'Melee strike hit')
            if self.tutorial_active:
                self.tutorial_hit = True
        return True

    def damage_enemy(self, enemy, damage, origin, *, melee=False, tower=False, source='skill'):
        if enemy.hp <= 0 or damage <= 0:
            return
        self.sounds.add('hit')
        if enemy.shield_hits or enemy.shield_wait:
            if not enemy.shield_wait:
                enemy.shield_hits -= 1
                enemy.shield_wait = late_waves.SHIELD_GRACE
                point = enemy.x, enemy.y
                if enemy.shield_hits:
                    self.add_attack_effect('sweep_hit', origin, point, duration=0.22)
                else:
                    self.add_attack_effect('shell_break', point, duration=0.32)
                    self.sounds.add('shield_break')
            return
        if tower:
            if enemy.mark_left > 0:
                damage = round(damage * 1.35)
        elif 'mark' in self.relics.owned:
            enemy.mark_left = 3.0
        if melee:
            source = 'melee'
        dealt = min(enemy.hp, damage)
        totals = self.stats.damage
        totals[source] = totals.get(source, 0) + dealt
        self.show_damage_number(enemy.x, enemy.y, dealt)
        enemy.hp -= damage
        # Let a volley share one flash so sustained fire can't wash out the sprite.
        if enemy.hit_pose is None or melee:
            weight = 0.4 if ENEMY_KINDS[enemy.kind].boss else 0.65 if enemy.giant else 1.0
            enemy.hit_pose = self.pose_toward(
                origin, (enemy.x, enemy.y), (6 if melee else 3.5) * weight,
                lift=(2 if melee else 1) * weight, duration=0.18,
            )

    def add_attack_effect(self, style, origin, target=None, *, radius=0, duration=0.26):
        self.attack_effects.append(AttackEffect(style, origin, target, radius, duration))

    @staticmethod
    def pose_toward(origin, target, travel, lift=0.0, duration=0.2):
        dx, dy = target[0] - origin[0], target[1] - origin[1]
        length = max(1.0, hypot(dx, dy))
        return AttackPose(dx / length * travel, dy / length * travel, lift, duration)

    def update_attack_animation(self, dt):
        if self.pickup_pulses:
            decay = dt / PICKUP_PULSE_DURATION
            self.pickup_pulses = {energy: left - decay for energy, left in self.pickup_pulses.items()
                                  if left > decay}
        for enemy in self.enemies:
            if enemy.hit_pose is not None:
                enemy.hit_pose.age += dt
                if enemy.hit_pose.age >= enemy.hit_pose.duration:
                    enemy.hit_pose = None
        for effect in self.attack_effects:
            effect.age += dt
        self.attack_effects = [effect for effect in self.attack_effects
                               if effect.age < effect.duration]
        if self.player_attack_pose is not None:
            self.player_attack_pose.age += dt
            if self.player_attack_pose.age >= self.player_attack_pose.duration:
                self.player_attack_pose = None
        for actor in (*self.enemies, *self.towers):
            if actor is not None and actor.attack_pose is not None:
                actor.attack_pose.age += dt
                if actor.attack_pose.age >= actor.attack_pose.duration:
                    actor.attack_pose = None

    def show_damage_number(self, x, y, amount, color='#fff1b3'):
        if amount > 0:
            x += self.damage_rng.uniform(-10, 10)
            y += self.damage_rng.uniform(-6, 6)
            self.damage_numbers.append(DamageNumber(x, y, int(amount), color))

    def move_player(self, dx, dy, dt, *, dash=False):
        old_x, old_y = self.player_x, self.player_y
        length = hypot(dx, dy)
        if length:
            step = (900 if dash else self.player_speed) * dt / length
            if not dash and self.event == 'rain':
                step *= 0.85
            self.player_x, self.player_y = slide_past_circle(
                old_x, old_y, dx * step, dy * step, self.base, BASE_RADIUS + PLAYER_RADIUS,
            )
        left, top, width, height = self.field
        self.player_x = max(left + 18, min(left + width - 18, self.player_x))
        self.player_y = max(top + 18, min(top + height - 18, self.player_y))
        moved_x = self.player_x - old_x
        traveled = hypot(moved_x, self.player_y - old_y)
        self.player_walking = traveled > 0.001
        if self.player_walking:
            if self.tutorial_active:
                self.tutorial_moved = True
            self.player_walk_distance += traveled
            if abs(moved_x) > 0.001:
                self.player_facing_right = moved_x > 0
        else:
            self.player_walk_distance = 0.0

    def collect_drops(self, dt):
        pickup_speed = max(DROP_ATTRACT_SPEED, self.player_speed + 120)
        loot_helpers = []
        if self.mode == 'endless':
            for index, tower in enumerate(self.towers):
                if (tower is not None and not tower.locked and self.unlocked_pads[index]
                        and DEFENSES[tower.kind].mode == 'dog'):
                    reach = tower_reach(DEFENSES[tower.kind], tower.upgrade_level, endless=True)
                    radius = steak_loot_range(tower.upgrade_level, reach)
                    if radius:
                        loot_helpers.append((*self.pads[index], radius))
        remaining = []
        for drop in self.drops:
            pickup_dt = drop.advance_flight(dt)
            if drop.flight_left > 0:
                remaining.append(drop)
                continue
            if drop.snack and self.player_hp >= self.max_player_hp:
                drop.attracted = False
                drop.ground_age += pickup_dt
                if drop.ground_age < DROP_DESPAWN_AFTER:
                    remaining.append(drop)
                continue
            travel = pickup_speed * pickup_dt
            dx, dy = self.player_x - drop.x, self.player_y - drop.y
            gap = hypot(dx, dy)
            if not drop.attracted and gap > self.player_pickup_range and any(
                distance(drop.x, drop.y, x, y) <= radius for x, y, radius in loot_helpers
            ):
                drop.attracted = True
            if not drop.attracted and gap > self.player_pickup_range:
                if not self.tutorial_active:
                    drop.ground_age += pickup_dt
                    if drop.ground_age >= DROP_DESPAWN_AFTER:
                        continue
                remaining.append(drop)
                continue
            if gap <= DROP_COLLECT_RANGE + travel:
                if drop.snack:
                    heal = min(SNACK_HEAL, self.max_player_hp - self.player_hp)
                    self.player_hp += heal
                    self.show_damage_number(self.player_x, self.player_y - 42, heal, '#85ffac')
                    continue
                self.pickup_pulses[drop.energy] = 1.0
                self.sounds.add('pickup')
                if drop.energy:
                    self.energy += 1
                    self.stats.energy_collected += 1
                else:
                    self.parts += 1
                    self.stats.parts_collected += 1
            else:
                drop.attracted = True
                drop.x += dx / gap * travel
                drop.y += dy / gap * travel
                remaining.append(drop)
        self.drops = remaining

    def player_orbit_positions(self):
        normal = player_orbit_points(
            self.player_x, self.player_y, self.player_orbit_angle, self.player_orbit_count,
        )
        return normal + self.relics.egg_points(self) if self.relics.egg_left else normal

    def update_player_orbit(self, dt):
        if not self.player_orbit_count and not self.relics.egg_left:
            return
        self.player_orbit_angle = (self.player_orbit_angle + PLAYER_ORBIT_SPEED * dt) % tau
        if self.phase != 'combat' or not self.enemies:
            return
        eggs = self.player_orbit_positions()
        damage = 12 + self.damage // 3 + 6 * max(0, self.player_orbit_count - 1)
        for enemy in self.enemies:
            enemy.player_egg_wait = max(0.0, enemy.player_egg_wait - dt)
            if enemy.hp <= 0 or enemy.player_egg_wait > 0:
                continue
            reach = PLAYER_ORBIT_EGG_RADIUS + enemy.radius
            for egg_x, egg_y in eggs:
                if distance(enemy.x, enemy.y, egg_x, egg_y) <= reach:
                    self.damage_enemy(enemy, damage, (egg_x, egg_y))
                    self.add_attack_effect('defender_hit', (egg_x, egg_y),
                                           (enemy.x, enemy.y), duration=0.19)
                    enemy.player_egg_wait = PLAYER_ORBIT_HIT_INTERVAL
                    break

    def new_regular_enemy(self, kind_index, x, y, *, giant=False, elite=None):
        kind = ENEMY_KINDS[kind_index]
        if self.mode == 'endless':
            hp_scale = wave_events.hp_multiplier(self.event)
            hp = round(kind.hp * endless.enemy_hp_scale(self.wave) * hp_scale)
            if giant:
                hp = round(hp * endless.GIANT_HP_MULTIPLIER)
            if elite:
                hp = round(hp * late_waves.ELITE_HP_MULTIPLIER)
        else:
            hard_hp = 1.35 if self.difficulty == 'hard' else 1.0
            hp = round((kind.hp + 6 * self.wave) * hard_hp)
        return Enemy(kind_index, x, y, hp, hp, dash_wait=kind.dash_interval, giant=giant,
                     elite=elite, shield_hits=late_waves.SHIELD_HITS if elite == 'shield' else 0)

    def spawn_enemy(self):
        kind_index = self.wave_queue[self.spawned]
        if self.mode == 'endless' and ENEMY_KINDS[kind_index].boss:
            self.spawn_endless_boss(kind_index)
        else:
            if self.spawned < self.rush_count:
                x, y = self.side_entrance(self.bear_side)
            elif self.spawned >= self.charge_start:
                x, y = self.side_entrance(self.charge_side)
                offset = self.rng.uniform(-late_waves.CHARGE_SPREAD, late_waves.CHARGE_SPREAD)
                if self.charge_side % 2:
                    y += offset
                else:
                    x += offset
            else:
                x, y = self.route_queue[(self.spawned - self.rush_count) % len(self.route_queue)]
            self.enemies.append(self.new_regular_enemy(
                kind_index, x, y, giant=self.spawned in self.giant_slots,
                elite=self.elite_slots.get(self.spawned),
            ))
        self.spawned += 1

    def spawn_boss(self, kind_index=None, *, scheduled=True):
        if kind_index is None:
            final_hard_wave = self.difficulty == 'hard' and self.wave == len(self.waves) - 1
            kind_index = SHARK_BOSS_KIND if final_hard_wave else BOSS_KIND
        kind = ENEMY_KINDS[kind_index]
        x, _ = BOSS_ENTRANCE
        top = self.field[1] + kind.radius
        bottom = self.field[1] + self.field[3] - kind.radius
        y = self.rng.uniform(top, bottom)
        encounter = 2 if self.difficulty == 'hard' and self.wave > BOSS_WAVE else 1
        hp = standard_boss_hp(kind, self.wave, self.difficulty, encounter)
        self.boss_phase = 0
        self.reset_boss_attacks()
        self.boss_is_practice = not scheduled
        if scheduled:
            self.boss_preparation = False
            self.boss_spawned = True
        self.enemies.append(Enemy(kind_index, x, y, hp, hp, facing_right=self.base[0] > x))
        self.boss_encounters += 1
        self.sounds.add('boss_enter')
        for tower in self.towers:
            if tower:
                tower.locked = False
        if kind_index == SHARK_BOSS_KIND:
            self.message(f'{kind.name[0]} 出現！', f'{kind.name[1]} has arrived!')
        elif self.difficulty == 'hard':
            self.message(f'困難模式第 {encounter} 場 Boss 出現！',
                         f'Hard mode boss encounter {encounter} has arrived!')
        else:
            self.message('最終 Boss 出現！', 'The final boss has arrived!')

    def new_endless_boss(self, state, kind_index):
        x, y = endless.BOSS_ENTRANCES[state.entrance_index]
        hp = round(endless.boss_hp(self.wave, state.phase)
                   * ENEMY_KINDS[kind_index].hp / ENEMY_KINDS[BOSS_KIND].hp)
        hp = round(hp * wave_events.hp_multiplier(self.event))
        boss = Enemy(kind_index, x, y, hp, hp, facing_right=self.base[0] > x)
        self.endless_boss_states[id(boss)] = state
        return boss

    def spawn_endless_boss(self, kind_index=BOSS_KIND):
        entrance = self.boss_encounters % len(endless.BOSS_ENTRANCES)
        state = BossCombatState(entrance_index=entrance)
        self.enemies.append(self.new_endless_boss(state, kind_index))
        self.boss_encounters += 1
        self.sounds.add('boss_enter')
        name_zh, name_en = ENEMY_KINDS[kind_index].name
        self.message(f'{name_zh} 從外圍進場！', f'{name_en} has entered from the edge!')

    @property
    def shifting(self):
        return bool(self.boss_shifts) and self.shift_age < BOSS_SHIFT_TIME

    @property
    def cutscene(self):
        """Combat stands still while a boss changes phase or dies."""
        return bool(self.boss_deaths) or self.shifting

    def record_shift(self, old, new, phase):
        # Several bosses can lose a bar in the same simulation step.
        if self.shift_age > 0:
            self.boss_shifts.clear()
        self.shift_age = 0.0
        self.boss_shifts.append((old, new, phase))

    def advance_endless_boss_phases(self):
        for index, enemy in enumerate(self.enemies):
            if not ENEMY_KINDS[enemy.kind].boss or enemy.hp > 0:
                continue
            state = self.endless_boss_states.pop(id(enemy), None)
            if state is None:
                continue
            if state.phase + 1 >= BOSS_PHASE_COUNT:
                self.relics.pending.append(enemy.kind)
                continue
            entrance = (state.entrance_index + 1) % len(endless.BOSS_ENTRANCES)
            phase = state.phase + 1
            delay = CRACK_FIRST_DELAY + entrance * 0.35
            state = BossCombatState(phase=phase, entrance_index=entrance, crack_wait=delay,
                                    shark_wait=delay)
            self.enemies[index] = self.new_endless_boss(state, enemy.kind)
            self.enemies[index].control_count = enemy.control_count
            self.record_shift(enemy, self.enemies[index], phase + 1)
            name_zh, name_en = ENEMY_KINDS[enemy.kind].name
            self.message(f'{name_zh} 第 {phase + 1} 階段從另一側進場！',
                         f'{name_en} has returned from another edge for phase {phase + 1}!')

    def advance_boss_phase(self):
        """Respawn a defeated boss phase from alternating field edges."""
        if self.mode == 'endless':
            self.advance_endless_boss_phases()
            return
        locked_count = 0
        for index, enemy in enumerate(self.enemies):
            if not ENEMY_KINDS[enemy.kind].boss or enemy.hp > 0:
                continue
            self.reset_boss_attacks()
            if self.boss_phase + 1 >= BOSS_PHASE_COUNT:
                if self.difficulty == 'hard' and self.wave == BOSS_WAVE and not self.boss_is_practice:
                    self.relics.pending.append(enemy.kind)
                for tower in self.towers:
                    if tower:
                        tower.locked = False
                return

            if self.difficulty == 'hard':
                lock_count = 1 if self.boss_phase == 0 else 2
                eligible = [tower for tower in self.towers
                            if tower is not None and not tower.locked]
                self.rng.shuffle(eligible)
                selected = eligible[:lock_count]
                for tower in selected:
                    tower.locked = True
                locked_count = len(selected)

            self.boss_phase += 1
            entrance_index = 1 if self.boss_phase % 2 else 0
            x, _ = self.entrances[entrance_index]
            kind = ENEMY_KINDS[enemy.kind]
            top = self.field[1] + kind.radius
            bottom = self.field[1] + self.field[3] - kind.radius
            if enemy.kind == SHARK_BOSS_KIND and self.boss_phase == 2:
                x, y = self.base[0], top
            else:
                y = self.rng.uniform(top, bottom)
            hp = enemy.max_hp
            self.enemies[index] = Enemy(
                enemy.kind, x, y, hp, hp, facing_right=self.base[0] > x,
                control_count=enemy.control_count,
            )
            phase_number = self.boss_phase + 1
            self.record_shift(enemy, self.enemies[index], phase_number)
            if self.difficulty == 'hard':
                self.message(
                    f'Boss 第 {phase_number} 條血量！隨機鎖定 {locked_count} 座防禦塔！',
                    f'Boss phase {phase_number}! {locked_count} random defense tower(s) locked!',
                )
            else:
                self.message(
                    f'Boss 第 {phase_number} 條血量！從另一側出現！',
                    f'Boss phase {phase_number}! It has returned from the other side!',
                )
            return

    def reset_boss_attacks(self):
        self.standard_boss_state = BossCombatState()
        self.endless_boss_states.clear()

    def boss_state(self, enemy):
        if self.mode == 'endless':
            return self.endless_boss_states.get(id(enemy))
        return self.standard_boss_state

    def boss_phase_for(self, enemy):
        if self.mode != 'endless':
            return self.boss_phase
        state = self.boss_state(enemy)
        return state.phase if state is not None else 0

    def crack_wave_for(self, enemy):
        state = self.boss_state(enemy)
        return state.crack_wave if state is not None else None

    def shark_attack_for(self, enemy):
        if enemy.kind != SHARK_BOSS_KIND:
            return None
        state = self.boss_state(enemy)
        return state.shark_attack if state is not None else None

    def active_crack_waves(self):
        states = (self.endless_boss_states.values() if self.mode == 'endless'
                  else (self.standard_boss_state,))
        return (state.crack_wave for state in states if state.crack_wave is not None)

    def orbiting_eggs(self, enemy):
        if enemy.kind == BOSS_KIND and enemy.hp > 0 and self.boss_phase_for(enemy) == 1:
            return orbit_positions(enemy.x, enemy.y, self.boss_state(enemy).orbit_age)
        return ()

    def boss_attack_walls(self):
        for index, tower in enumerate(self.towers):
            if (tower is not None and not tower.locked and self.unlocked_pads[index]
                    and DEFENSES[tower.kind].durability):
                yield index, self.pads[index]

    def scaled_enemy_damage(self, damage, enemy=None):
        if enemy is not None and late_waves.frenzied(enemy):
            damage *= late_waves.FRENZY_DAMAGE_MULTIPLIER
        if self.mode == 'endless':
            bonus = 1.15 if self.event == 'mutation' else 1
            return round(damage * endless.enemy_damage_scale(self.wave) * bonus)
        return round(damage * (1.25 if self.difficulty == 'hard' else 1))

    def hurt_player(self, damage):
        relics = self.relics
        if (self.dev_invincible or self.hurt_wait > 0 or self.player_hp <= 0 or damage <= 0
                or relics.revive_guard or relics.dash_left):
            return False
        point = (self.player_x, self.player_y)
        self.hurt_wait = 0.62
        if relics.shielded:
            relics.shield_wait = 12.0
            self.add_attack_effect('shatter', point, duration=0.36)
            return True
        damage = min(self.player_hp, damage)
        self.show_damage_number(*point, damage, '#ff2020')
        self.player_hp -= damage
        self.stats.player_damage_taken += damage
        if self.player_hp == 0 and 'revive' in relics.owned and 'revive' not in relics.spent:
            relics.spent.add('revive')
            relics.revive_guard = 3.0
            self.player_hp = (self.max_player_hp + 1) // 2
            self.add_attack_effect('revive', point, duration=0.85)
        return True

    def hurt_player_with_boss_attack(self, damage, source, effect):
        if not self.hurt_player(self.scaled_enemy_damage(damage)):
            return False
        point = self.player_x, self.player_y
        self.add_attack_effect(effect, source, point,
                               radius=12 if effect == 'egg_hit' else 0, duration=0.24)
        return True

    def update_boss_orbit(self, boss, state, dt):
        if boss.stunned > 0:
            return
        state.orbit_age += dt
        for x, y, _angle in self.orbiting_eggs(boss):
            if distance(x, y, self.player_x, self.player_y) <= ORBIT_EGG_RADIUS + 13:
                self.hurt_player_with_boss_attack(11, (x, y), 'egg_hit')
            for index, (wall_x, wall_y) in self.boss_attack_walls():
                if state.orbit_age < state.orbit_wall_hits.get(index, 0.0):
                    continue
                if distance(x, y, wall_x, wall_y) <= ORBIT_EGG_RADIUS + 23:
                    state.orbit_wall_hits[index] = state.orbit_age + ORBIT_WALL_COOLDOWN
                    self.damage_wall(index, self.scaled_enemy_damage(9), (x, y))

    def update_boss_crack(self, boss, state, dt):
        state.crack_wait = max(0.0, state.crack_wait - dt)
        wave = state.crack_wave
        if wave is None:
            if (boss.stunned <= 0 and state.crack_wait == 0
                    and distance(boss.x, boss.y, self.player_x, self.player_y)
                    <= CRACK_TRIGGER_RANGE):
                state.crack_wave = make_crack_wave(
                    (boss.x, boss.y + CRACK_GROUND_OFFSET), (self.player_x, self.player_y)
                )
                state.crack_wait = CRACK_COOLDOWN
                boss.facing_right = state.crack_wave.facing_right
                boss.attack_pose = None
                boss.walking = False
            return

        charging = wave.warning_progress is not None
        if charging:
            moved = distance(boss.x, boss.y + CRACK_GROUND_OFFSET, *wave.origin)
            if boss.stunned > 0 or moved > 8:
                state.crack_wave = None
                state.crack_wait = CRACK_INTERRUPT_DELAY
                return
        old_trail = wave.trail_start
        wave.age += dt
        if wave.warning_progress is not None:
            return
        if wave.fade_progress >= 1:
            state.crack_wave = None
            return

        spans = tuple(crack_span(path, old_trail, wave.front_progress) for path in wave.paths)
        if not wave.hit_player and circle_touches_paths(
            self.player_x, self.player_y, wave.half_width + 12, spans
        ):
            wave.hit_player = self.hurt_player_with_boss_attack(22, wave.origin, 'fissure_hit')
        for index, (x, y) in self.boss_attack_walls():
            if index not in wave.hit_walls and circle_touches_paths(
                x, y, wave.half_width + 23, spans
            ):
                wave.hit_walls.add(index)
                self.damage_wall(index, self.scaled_enemy_damage(18), wave.origin)

    def update_shark_attack(self, boss, state, phase, dt):
        attack = state.shark_attack
        state.shark_wait = max(0.0, state.shark_wait - dt)
        origin, target = (boss.x, boss.y), (self.player_x, self.player_y)
        if attack is None:
            trigger = DASH_TRIGGER if phase == 1 else GEYSER_TRIGGER
            if boss.stunned > 0 or state.shark_wait > 0 or distance(*origin, *target) > trigger:
                return
            if phase == 1:
                state.shark_attack = make_shark_dash(
                    origin, target, self.field, ENEMY_KINDS[boss.kind].radius
                )
                state.shark_wait = DASH_COOLDOWN
            else:
                state.shark_attack = make_shark_geysers(origin, target, self.field)
                state.shark_wait = GEYSER_COOLDOWN
            if target[0] != boss.x:
                boss.facing_right = target[0] > boss.x
            boss.attack_pose = None
            boss.walking = False
            return

        dash = isinstance(attack, SharkDash)
        charging = attack.age < DASH_WARNING if dash else attack.burst_age(0) < 0
        if dash or charging:
            expected_position = attack.point(attack.progress) if dash else attack.origin
            if boss.stunned > 0 or distance(*origin, *expected_position) > 8:
                state.shark_attack = None
                state.shark_wait = CRACK_INTERRUPT_DELAY
                return
        if dash:
            previous = attack.progress
            attack.age += dt
            if attack.progress > previous:
                boss.x, boss.y = attack.point(attack.progress)
                path = ((attack.point(previous), (boss.x, boss.y)),)
                if not attack.hit_player and circle_touches_paths(*target, DASH_HALF_WIDTH + 12, path):
                    attack.hit_player = self.hurt_player_with_boss_attack(25, origin, 'wave_hit')
                for index, (x, y) in self.boss_attack_walls():
                    if index not in attack.hit_walls and circle_touches_paths(x, y, DASH_HALF_WIDTH + 23, path):
                        attack.hit_walls.add(index)
                        self.damage_wall(index, self.scaled_enemy_damage(24), origin)
            if attack.age >= DASH_WARNING + DASH_TRAVEL + DASH_RECOVERY:
                state.shark_attack = None
            return

        previous_age = attack.age
        attack.age += dt
        for number, center in enumerate(attack.centers):
            burst_age = attack.burst_age(number)
            if burst_age < 0 or previous_age >= attack.burst_time(number):
                continue
            if distance(*center, *target) <= GEYSER_RADIUS + 12:
                self.hurt_player_with_boss_attack(22, center, 'wave_hit')
            for index, (x, y) in self.boss_attack_walls():
                if distance(x, y, *center) <= GEYSER_RADIUS + 23:
                    self.damage_wall(index, self.scaled_enemy_damage(19), center)
        if attack.burst_age(len(attack.centers) - 1) >= GEYSER_VISUAL_TIME:
            state.shark_attack = None

    def update_boss_attacks(self, dt):
        for boss in self.enemies:
            if not ENEMY_KINDS[boss.kind].boss or boss.hp <= 0:
                continue
            state = self.boss_state(boss)
            if state is None:
                continue
            phase = self.boss_phase_for(boss)
            if boss.kind == SHARK_BOSS_KIND:
                if phase > 0:
                    self.update_shark_attack(boss, state, phase, dt)
            elif phase == 1:
                self.update_boss_orbit(boss, state, dt)
            elif phase == 2:
                self.update_boss_crack(boss, state, dt)

    def wall_on_route(self, enemy, dx, dy, length):
        """Return the first wall intersecting an enemy's straight route to base."""
        squared_length = dx * dx + dy * dy
        if squared_length == 0:
            return None
        nearest = None
        nearest_projection = 1.0
        blocking_radius = enemy.radius + 24
        for index, tower in enumerate(self.towers):
            if not self.unlocked_pads[index]:
                continue
            if tower is None or tower.locked or not DEFENSES[tower.kind].durability:
                continue
            wall_x, wall_y = self.pads[index]
            projection = (
                (wall_x - enemy.x) * dx + (wall_y - enemy.y) * dy
            ) / squared_length
            if not 0 < projection < 1 or projection >= nearest_projection:
                continue
            closest_x = enemy.x + projection * dx
            closest_y = enemy.y + projection * dy
            if distance(closest_x, closest_y, wall_x, wall_y) > blocking_radius:
                continue
            nearest_projection = projection
            nearest = (index, max(0.0, projection * length - blocking_radius))
        return nearest

    def taunting_wall(self, enemy):
        nearest = None
        nearest_gap = float('inf')
        for index, (x, y) in self.boss_attack_walls():
            tower = self.towers[index]
            defense = DEFENSES[tower.kind]
            if defense.mode == 'vending':
                reach = defense.reach
            elif defense.mode == 'wall' and self.mode == 'endless':
                reach = wall_taunt_range(tower.upgrade_level)
            else:
                continue
            if reach <= 0:
                continue
            dx, dy = x - enemy.x, y - enemy.y
            length = hypot(dx, dy)
            if length <= reach + enemy.radius and length < nearest_gap:
                nearest = index, dx, dy, length
                nearest_gap = length
        return nearest

    def approach_wall(self, enemy, kind, index, dx, dy, length, remaining, dt):
        if remaining > 0.01:
            travel = min(remaining, self.enemy_speed(enemy, kind) * dt)
            self.move_enemy(enemy, dx, dy, length, travel)
            return
        enemy.wall_wait -= dt
        if enemy.wall_wait <= 0 and self.towers[index] is not None:
            enemy.wall_wait = max(0.45, kind.attack_interval * (
                0.8 if self.difficulty == 'hard' else 1
            ))
            self.enemy_strike(enemy, self.pads[index], 18)
            self.damage_wall(index, self.scaled_enemy_damage(kind.base_damage, enemy), (enemy.x, enemy.y))

    def enemy_speed(self, enemy, kind):
        if self.mode == 'endless':
            scale = endless.boss_speed_scale if kind.boss else endless.enemy_speed_scale
            speed = kind.speed * scale(self.wave)
            if self.night_event:
                speed *= endless.NIGHT_SPEED_MULTIPLIER
            elif self.event == 'rain':
                speed *= 0.8
            if kind.boss:
                speed *= 1.75
            elif enemy.giant:
                speed *= endless.GIANT_SPEED_MULTIPLIER
        else:
            speed = kind.speed * (1 + 0.08 * self.wave)
            if self.difficulty == 'hard':
                speed *= 1.2
        if kind.boss:
            phase_index = self.boss_phase_for(enemy)
            speed *= BOSS_PHASE_SPEED_MULTIPLIERS[phase_index]
        if enemy.slowed:
            speed *= 0.54
        if enemy.dash_left > 0:
            speed *= 2.0
        if late_waves.frenzied(enemy):
            speed *= late_waves.FRENZY_SPEED_MULTIPLIER
        return speed

    @staticmethod
    def contact_point(origin, target, radius):
        dx, dy = target[0] - origin[0], target[1] - origin[1]
        gap = max(1.0, hypot(dx, dy))
        inset = min(radius, max(0.0, gap - 4))
        return target[0] - dx / gap * inset, target[1] - dy / gap * inset

    def enemy_strike(self, enemy, target, contact_radius=0):
        kind = ENEMY_KINDS[enemy.kind]
        origin = (enemy.x, enemy.y)
        dx = target[0] - enemy.x
        impact = self.contact_point(origin, target, contact_radius)
        if enemy.kind == SHARK_BOSS_KIND:
            if dx:
                enemy.facing_right = dx > 0
            enemy.attack_pose = self.pose_toward(origin, target, 16, 8, 0.29)
            self.add_attack_effect('shark_bite', origin, impact, duration=0.30)
        elif kind.boss:
            enemy.attack_pose = self.pose_toward(origin, target, 15, 12, 0.32)
            self.add_attack_effect('boss', origin, impact, radius=38 + 7 * self.boss_phase_for(enemy),
                                   duration=0.44)
        else:
            travel = 12 if kind.targets_player else 9
            enemy.attack_pose = self.pose_toward(origin, target, travel, 5)
            self.add_attack_effect(kind.artwork, origin, impact, duration=0.24)
        return impact

    def damage_base(self, damage, source, impact):
        if self.dev_invincible or self.base_hp <= 0 or damage <= 0 or self.relics.hall_guard:
            return
        if self.event == 'festival':
            damage = max(1, round(damage * 0.7))
        if (damage >= self.base_hp and 'oath' in self.relics.owned
                and 'oath' not in self.relics.spent):
            damage = self.base_hp - 1
            self.relics.spent.add('oath')
            self.relics.hall_guard = 5.0
            self.add_attack_effect('revive', self.base, duration=0.85)
        damage = min(self.base_hp, damage)
        self.show_damage_number(*self.base, damage, '#ff2020')
        self.base_hp -= damage
        self.stats.auditorium_damage_taken += damage
        self.add_attack_effect('structure_dust', source, impact, radius=36, duration=0.56)

    def damage_wall(self, index, damage, source):
        tower = self.towers[index]
        pad = self.pads[index]
        damage = min(tower.hp, damage)
        self.show_damage_number(*pad, damage, '#ffaaa6')
        tower.hp -= damage
        self.stats.tower_damage_taken += damage
        tower.attack_pose = self.pose_toward(pad, source, -5, 3)
        impact = self.contact_point(source, pad, 18)
        self.add_attack_effect('structure_dust', source, impact,
                               radius=30 if tower.hp else 46, duration=0.52 if tower.hp else 0.68)
        if tower.hp == 0:
            self.towers[index] = None

    def lay_milk_eggs(self, mouse, dx, dy, travel):
        # Only time actually spent walking counts, including approaches to walls.
        speed = self.enemy_speed(mouse, ENEMY_KINDS[mouse.kind])
        mouse.lay_elapsed += travel / speed
        while mouse.lay_elapsed + 1e-9 >= MILK_EGG_INTERVAL:
            mouse.lay_elapsed = max(0.0, mouse.lay_elapsed - MILK_EGG_INTERVAL)
            behind = mouse.radius + MILK_EGG_RADIUS + mouse.lay_elapsed * speed
            left, top, width, height = self.field
            margin = ENEMY_KINDS[NAIMOUSE_KIND].radius
            x = max(left + margin, min(left + width - margin, mouse.x - dx * behind))
            y = max(top + margin, min(top + height - margin, mouse.y - dy * behind))
            egg = self.new_regular_enemy(NAIMOUSE_KIND, x, y)
            egg.hp = egg.max_hp = round(egg.max_hp * MILK_EGG_HP_RATIO)
            egg.hatch_left = MILK_EGG_HATCH_TIME
            self.enemies.append(egg)

    def move_enemy(self, enemy, dx, dy, length, travel):
        if travel <= 0:
            return
        enemy.x += dx * travel / length
        enemy.y += dy * travel / length
        enemy.walking = True
        previous_distance = enemy.walk_distance
        enemy.walk_distance += travel
        if enemy.kind == NAIMOUSE_KIND:
            self.lay_milk_eggs(enemy, dx / length, dy / length, travel)
        if not ENEMY_KINDS[enemy.kind].boss:
            return
        if dx:
            enemy.facing_right = dx > 0
        previous_step = int(previous_distance / STEP_DISTANCE)
        step = int(enemy.walk_distance / STEP_DISTANCE)
        if enemy.kind == BOSS_KIND and step != previous_step:
            foot_x = enemy.x + (18 if step % 2 else 7) * (-1 if enemy.facing_right else 1)
            self.add_attack_effect('boss_step', (foot_x, enemy.y + 24),
                                   radius=14, duration=0.28)

    def move_enemies(self, dt):
        # Newly laid eggs start their countdown on the next tick.
        for enemy in self.enemies.copy():
            if enemy.hp <= 0:
                continue
            kind = ENEMY_KINDS[enemy.kind]
            enemy.walking = False
            enemy.stun_recovery = max(0.0, enemy.stun_recovery - dt)
            enemy.slowed = max(0.0, enemy.slowed - dt)
            enemy.dash_wait = max(0.0, enemy.dash_wait - dt)
            enemy.dash_left = max(0.0, enemy.dash_left - dt)
            enemy.shield_wait = max(0.0, enemy.shield_wait - dt)
            dash_interval, dash_duration = (
                (late_waves.SWIFT_INTERVAL, late_waves.SWIFT_DURATION) if enemy.elite == 'swift'
                else (kind.dash_interval, kind.dash_duration)
            )
            if dash_interval and enemy.dash_wait == 0 and enemy.dash_left == 0:
                enemy.dash_left = dash_duration
                enemy.dash_wait = dash_interval
            if enemy.stun_duration > 0:
                enemy.stun_elapsed += dt
                if enemy.stun_elapsed >= enemy.stun_duration * 1.15:
                    enemy.stun_duration = 0.0
                    enemy.stun_elapsed = 0.0
            if enemy.stunned > 0:
                enemy.stunned = max(0.0, enemy.stunned - dt)
                continue
            if enemy.is_milk_egg:
                enemy.hatch_left -= dt
                continue
            wave = self.crack_wave_for(enemy) if kind.boss else None
            if (wave is not None and wave.warning_progress is not None) or self.shark_attack_for(enemy):
                continue

            taunt = self.taunting_wall(enemy)
            if taunt is not None:
                index, dx, dy, length = taunt
                gap = length - enemy.radius - 24
                self.approach_wall(enemy, kind, index, dx, dy, length, gap, dt)
                continue

            if kind.targets_player:
                dx, dy = self.player_x - enemy.x, self.player_y - enemy.y
                length = hypot(dx, dy)
                attack_distance = enemy.radius + 15
                if length > attack_distance + 1e-9:
                    speed = self.enemy_speed(enemy, kind)
                    travel = min(length - attack_distance, speed * dt)
                    self.move_enemy(enemy, dx, dy, length, travel)
                else:
                    enemy.base_wait -= dt
                    if enemy.base_wait <= 0 and self.hurt_wait <= 0:
                        damage = self.scaled_enemy_damage(kind.player_damage, enemy)
                        self.enemy_strike(enemy, (self.player_x, self.player_y), 5)
                        self.hurt_player(damage)
                        enemy.base_wait = kind.attack_interval * (0.8 if self.difficulty == 'hard' else 1)
                continue

            dx, dy = self.base[0] - enemy.x, self.base[1] - enemy.y
            length = hypot(dx, dy)
            if length <= 0:
                continue

            wall = self.wall_on_route(enemy, dx, dy, length)
            target_distance = BASE_RADIUS + enemy.radius + (kind.attack_range if kind.ranged else 0)
            room_to_base = max(0.0, length - target_distance)
            if wall is not None and wall[1] < room_to_base:
                wall_index, distance_to_wall = wall
                self.approach_wall(enemy, kind, wall_index, dx, dy, length, distance_to_wall, dt)
            elif room_to_base > 0.01:
                speed = self.enemy_speed(enemy, kind)
                travel = min(room_to_base, speed * dt)
                self.move_enemy(enemy, dx, dy, length, travel)
            else:
                enemy.base_wait -= dt
                if enemy.base_wait <= 0:
                    enemy.base_wait = kind.attack_interval * (0.8 if self.difficulty == 'hard' else 1)
                    if kind.ranged:
                        origin = (enemy.x, enemy.y)
                        enemy.attack_pose = self.pose_toward(origin, self.base, -7, 4, 0.23)
                        self.add_attack_effect('niulai_cast', origin, self.base, duration=0.25)
                        dx, dy = self.base[0] - enemy.x, self.base[1] - enemy.y
                        length = max(1.0, hypot(dx, dy))
                        self.projectiles.append(Projectile(
                            enemy.x, enemy.y, dx / length * 350, dy / length * 350,
                            self.scaled_enemy_damage(kind.base_damage, enemy),
                            0, 0, radius=7, artwork=None, target_type='base',
                            color=NIULAI_PROJECTILE_COLOR,
                        ))
                    else:
                        damage = self.scaled_enemy_damage(kind.base_damage, enemy)
                        impact = self.enemy_strike(enemy, self.base, BASE_RADIUS - 4)
                        self.damage_base(damage, (enemy.x, enemy.y), impact)

            if (enemy.stunned <= 0 and self.hurt_wait <= 0
                    and distance(enemy.x, enemy.y, self.player_x, self.player_y) < enemy.radius + 13):
                damage = self.scaled_enemy_damage(kind.player_damage, enemy)
                self.enemy_strike(enemy, (self.player_x, self.player_y), 5)
                self.hurt_player(damage)

    def nearest_target_at(self, x, y, reach, include_enemy_radius=False):
        """Return the living in-range enemy closest to the firing point."""
        nearest = None
        nearest_gap = float('inf')
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue
            gap = distance(x, y, enemy.x, enemy.y)
            enemy_radius = enemy.radius if include_enemy_radius else 0
            target_reach = reach + enemy_radius
            if gap <= target_reach and gap < nearest_gap:
                nearest_gap, nearest = gap, enemy
        return nearest

    def fire_player(self, aim, *, ignore_cooldown=False):
        if self.phase != 'combat' or self.cutscene or (self.attack_wait > 0 and not ignore_cooldown):
            return False
        origin = self.player_x, self.player_y
        dx, dy = aim[0] - origin[0], aim[1] - origin[1]
        length = hypot(dx, dy)
        if self.mode == 'endless' and length < 0.001:
            return False
        self.sounds.add('shoot')
        if self.melee_flash <= 0:
            self.player_attack_pose = self.pose_toward(origin, aim, -5, 3, 0.17)
        self.add_attack_effect('defender_cast', origin, aim, duration=0.17)
        shots = [(origin, self.damage)]
        if 'echo' in self.relics.owned:
            clone = self.relics.clone_position(self)
            shots.append((clone, round(self.damage * 0.4)))
            self.add_attack_effect('defender_cast', clone, aim, duration=0.17)
        for point, damage in shots:
            dx, dy = aim[0] - point[0], aim[1] - point[1]
            length = max(0.001, hypot(dx, dy))
            for vx, vy in projectile_volley(
                dx / length * 600, dy / length * 600, self.player_shot_count,
            ):
                self.projectiles.append(Projectile(
                    *point, vx, vy, damage, 0, 0, owner='player',
                    radius=self.player_shot_radius, artwork=None, color=BLUE,
                    pierces=2 if 'pierce' in self.relics.owned else 0,
                ))
        self.attack_wait = 1 / self.player_ranged_rate
        return True

    def attack(self, dt):
        self.attack_wait = max(0.0, self.attack_wait - dt * (1.5 if self.relics.haste else 1))
        endless_mode = self.mode == 'endless'
        if not endless_mode and self.attack_wait == 0:
            target = self.nearest_target_at(
                self.player_x, self.player_y, PLAYER_RANGED_RANGE,
                include_enemy_radius=True,
            )
            if target is not None:
                self.fire_player((target.x, target.y))

        for index, (pad, tower) in enumerate(zip(self.pads, self.towers)):
            if tower is None or tower.locked or not self.unlocked_pads[index]:
                continue
            defense = DEFENSES[tower.kind]
            if defense.mode == 'vending' and tower.batches_dispensed >= tower.upgrade_level:
                continue
            boosted = ('command' in self.relics.owned and defense.mode not in ('wall', 'vending')
                       and distance(*pad, self.player_x, self.player_y) <= AURA_RADIUS)
            tower.wait = max(0.0, tower.wait - dt * (1.3 if boosted else 1))
            tower.effect = max(0.0, tower.effect - dt)

            if defense.mode == 'wall' or tower.wait > 0:
                continue

            level = tower.upgrade_level
            if defense.mode == 'vending':
                # Alternating parts and energy, plus one healing snack after the perk.
                resources = [i % 2 == 1 for i in range(level + 1)]
                self.scatter_drops(*pad, resources, snack=endless_mode and level >= PERK_LEVEL)
                tower.batches_dispensed += 1
                tower.wait = tower.wait_total = defense.interval
                tower.attack_pose = AttackPose(lift=5, duration=0.28)
                continue
            reach = tower_reach(defense, level, endless_mode)
            cooldown = tower_interval(defense.interval, level, endless_mode)
            if defense.mode == 'dog':
                targets = [
                    enemy for enemy in self.enemies
                    if enemy.hp > 0
                    and distance(*pad, enemy.x, enemy.y)
                    <= reach + enemy.radius
                ]
                if not targets:
                    continue

                damage = tower_damage(defense.damage, level, endless_mode)
                knockback = steak_knockback(level, endless_mode)
                tower.attack_pose = AttackPose(lift=7, duration=0.25)
                self.sounds.add('bark')
                for enemy in targets:
                    impact = (enemy.x, enemy.y)
                    self.damage_enemy(enemy, damage, pad, tower=True, source=defense.mode)
                    if enemy.hp <= 0 or enemy.is_milk_egg or enemy.control_count >= MAX_CONTROLS_PER_ENEMY:
                        self.add_attack_effect('bark_hit', impact, impact, duration=0.27)
                        continue
                    enemy_knockback = (knockback * 0.5
                                       if ENEMY_KINDS[enemy.kind].boss else knockback)
                    dx, dy = enemy.x - pad[0], enemy.y - pad[1]
                    length = hypot(dx, dy)
                    if length < 1:
                        dx, dy = enemy.x - self.base[0], enemy.y - self.base[1]
                        length = hypot(dx, dy)
                    if length < 1:
                        dx, dy, length = 0, -1, 1
                    enemy_radius = enemy.radius
                    min_x, max_x = self.field[0] + enemy_radius, self.field[0] + self.field[2] - enemy_radius
                    min_y, max_y = self.field[1] + enemy_radius, self.field[1] + self.field[3] - enemy_radius
                    enemy.x = min(max_x, max(min_x, enemy.x + dx / length * enemy_knockback))
                    enemy.y = min(max_y, max(min_y, enemy.y + dy / length * enemy_knockback))
                    if (enemy.x, enemy.y) != impact:
                        enemy.control_count += 1
                        enemy.knockback_effect = DOG_KNOCKBACK_EFFECT_DURATION
                    self.add_attack_effect('bark_hit', impact, (enemy.x, enemy.y),
                                           duration=0.27)

                tower.wait = cooldown
                tower.wait_total = tower.wait
                tower.effect = DOG_EFFECT_DURATION
                continue

            if defense.mode == 'stun':
                targets = [
                    enemy for enemy in self.enemies
                    if enemy.hp > 0 and enemy.control_count < MAX_CONTROLS_PER_ENEMY
                    and enemy.stunned == 0 and enemy.stun_recovery == 0
                    and distance(*pad, enemy.x, enemy.y) <= reach + (
                        enemy.radius if ENEMY_KINDS[enemy.kind].boss else 0
                    )
                ]
                if not targets:
                    continue
                duration = tower_stun_duration(defense, level, endless_mode)
                boss_duration = tower_stun_duration(defense, level, endless_mode, boss=True)
                tower.attack_pose = AttackPose(lift=3, duration=0.24)
                self.add_attack_effect('stop_wave', pad, radius=reach, duration=signal_wave.DURATION)
                for enemy in targets:
                    boss = ENEMY_KINDS[enemy.kind].boss
                    applied = boss_duration if boss else duration
                    enemy.control_count += 1
                    enemy.stunned = enemy.stun_duration = applied
                    enemy.stun_elapsed = 0.0
                    if endless_mode:
                        enemy.stun_recovery = applied + (1.0 if boss else 0.55)
                    self.add_attack_effect('stop_hit', pad, (enemy.x, enemy.y),
                                           duration=0.30)
                    if not any(target is enemy for target in tower.stun_targets):
                        tower.stun_targets.append(enemy)
                tower.wait = cooldown
                tower.wait_total = tower.wait
                tower.effect = max(
                    (enemy.stunned for enemy in tower.stun_targets), default=0.0
                )
                continue

            target = self.nearest_target_at(*pad, reach)
            if target is None:
                continue

            if defense.mode == 'egg':
                dx, dy = target.x - pad[0], target.y - pad[1]
                length = hypot(dx, dy)
                if length:
                    vx = dx / length * EGG_PROJECTILE_SPEED
                    vy = dy / length * EGG_PROJECTILE_SPEED
                else:
                    vx = vy = 0.0
                damage = tower_damage(defense.damage, level, endless_mode)
                splash = egg_splash_radius(defense, level, endless_mode)
                tower.attack_pose = self.pose_toward(pad, (target.x, target.y), -8, 5, 0.25)
                self.add_attack_effect('egg_cast', pad, (target.x, target.y), duration=0.23)
                count = egg_volley_count(level) if endless_mode else 1
                for shot_x, shot_y in projectile_volley(vx, vy, count):
                    self.projectiles.append(Projectile(
                        *pad, shot_x, shot_y, damage, damage // 2, splash,
                    ))
                tower.wait = cooldown
                tower.wait_total = tower.wait
                continue

            if defense.mode == 'trap':
                if ENEMY_KINDS[target.kind].boss:
                    damage = 180 if level == 1 else 240 if level == 2 else 320
                else:
                    damage = target.hp
                self.damage_enemy(target, damage, pad, tower=True, source=defense.mode)
                if endless_mode and level >= PERK_LEVEL:
                    self.lake_frogs.append(LakeFrog(*pad, damage=22 + 3 * (level - PERK_LEVEL)))
                tower.wait = cooldown
                tower.wait_total = tower.wait
                tower.effect = 0.5
                self.add_attack_effect('lake_ripple', pad, radius=34, duration=0.42)
                self.add_attack_effect('splash', pad, (target.x, target.y),
                                       radius=26, duration=0.46)
                continue

            damage = tower_damage(defense.damage, level, endless_mode)
            self.damage_enemy(target, damage, pad, tower=True, source=defense.mode)
            self.add_attack_effect('defender_hit', pad, (target.x, target.y))
            tower.wait = cooldown
            tower.wait_total = tower.wait

    def update_lake_frogs(self, dt):
        remaining = []
        for frog in self.lake_frogs:
            travel = LAKE_FROG_SPEED * min(dt, frog.hp / LAKE_FROG_HEALTH_DECAY)
            frog.age += dt
            frog.hp -= LAKE_FROG_HEALTH_DECAY * dt
            target = self.nearest_target_at(frog.x, frog.y, float('inf'))
            if target is not None:
                dx, dy = target.x - frog.x, target.y - frog.y
                gap = hypot(dx, dy)
                contact = LAKE_FROG_RADIUS + target.radius
                step = min(travel, max(0, gap - contact))
                if gap > 0:
                    frog.x += dx * step / gap
                    frog.y += dy * step / gap
                if gap <= travel + contact:
                    self.explode_lake_frog(frog)
                    continue
            if frog.hp > 0:
                remaining.append(frog)
        self.lake_frogs = remaining

    def explode_lake_frog(self, frog):
        for enemy in self.enemies:
            reach = LAKE_FROG_BLAST_RADIUS + enemy.radius
            if enemy.hp > 0 and distance(frog.x, frog.y, enemy.x, enemy.y) <= reach:
                self.damage_enemy(enemy, frog.damage, (frog.x, frog.y), tower=True, source='trap')
        self.add_attack_effect('splash', (frog.x, frog.y),
                               radius=LAKE_FROG_BLAST_RADIUS, duration=0.44)

    def projectile_impact(self, projectile, point, source):
        style = projectile.visual_style
        self.add_attack_effect(
            style + '_hit', source, point,
            radius=projectile.splash_radius if style == 'egg' else 0,
            duration=0.42 if style == 'egg' else 0.24,
        )

    def update_projectiles(self, dt):
        """Move straight shots and apply damage only when their path collides."""
        remaining = []
        orbit_eggs = self.player_orbit_positions()
        for projectile in self.projectiles:
            start_x, start_y = projectile.x, projectile.y
            end_x = start_x + projectile.vx * dt
            end_y = start_y + projectile.vy * dt
            dx, dy = end_x - start_x, end_y - start_y
            segment_length_squared = dx * dx + dy * dy
            cue_origin = (start_x - projectile.vx * 0.04, start_y - projectile.vy * 0.04)

            def point_at(t):
                return start_x + t * dx, start_y + t * dy

            def segment_hit(cx, cy, radius):
                # Compare entry times, not the closest approach to each center.
                ox, oy = cx - start_x, cy - start_y
                gap = ox * ox + oy * oy - (radius + projectile.radius) ** 2
                if gap <= 0:
                    return 0.0, True
                projection = ox * dx + oy * dy
                if projection <= 0:
                    return 0.0, False
                discriminant = projection * projection - segment_length_squared * gap
                if discriminant < 0:
                    return 0.0, False
                t = gap / (projection + sqrt(discriminant))
                return t, t <= 1.0

            intercept_t = 2.0
            if projectile.target_type in ('base', 'player'):
                for egg_x, egg_y in orbit_eggs:
                    t, hit = segment_hit(egg_x, egg_y, PLAYER_ORBIT_EGG_RADIUS)
                    if hit:
                        intercept_t = min(intercept_t, t)

            def intercepted_before(limit):
                if intercept_t > 1 or intercept_t > limit:
                    return False
                point = point_at(intercept_t)
                self.add_attack_effect('defender_hit', cue_origin, point, duration=0.21)
                return True

            if projectile.target_type == 'base':
                base_t, base_hit = segment_hit(*self.base, BASE_RADIUS)
                first_wall = None
                first_wall_t = 2.0
                for index, tower in enumerate(self.towers):
                    if (tower is None or tower.locked or not self.unlocked_pads[index]
                            or not DEFENSES[tower.kind].durability):
                        continue
                    wall_x, wall_y = self.pads[index]
                    wall_t, wall_hit = segment_hit(wall_x, wall_y, 24)
                    if wall_hit and wall_t < first_wall_t:
                        first_wall, first_wall_t = index, wall_t
                if intercepted_before(min(first_wall_t, base_t if base_hit else 2.0)):
                    continue
                if first_wall is not None and (not base_hit or first_wall_t < base_t):
                    self.projectile_impact(projectile, point_at(first_wall_t), cue_origin)
                    self.damage_wall(first_wall, projectile.damage, cue_origin)
                    continue
                if base_hit:
                    impact = point_at(base_t)
                    self.projectile_impact(projectile, impact, cue_origin)
                    self.damage_base(projectile.damage, cue_origin, impact)
                    continue
            elif projectile.target_type == 'player':
                t, hit = segment_hit(self.player_x, self.player_y, PLAYER_PROJECTILE_HIT_RADIUS)
                if intercepted_before(t if hit else 2.0):
                    continue
                if hit:
                    self.projectile_impact(projectile, point_at(t), cue_origin)
                    self.hurt_player(projectile.damage)
                    continue
            else:
                hits = []
                for enemy in self.enemies:
                    if enemy.hp <= 0 or (projectile.hit_targets and any(
                            enemy is old for old in projectile.hit_targets)):
                        continue
                    t, hit = segment_hit(enemy.x, enemy.y, enemy.radius)
                    if hit:
                        hits.append((t, enemy))
                # Multiple targets can lie on the same swept segment at high speed.
                consumed = False
                if len(hits) > 1:
                    hits.sort(key=lambda pair: pair[0])
                for t, first_hit in hits:
                    if first_hit.hp <= 0:
                        continue
                    impact_x, impact_y = point_at(t)
                    self.projectile_impact(projectile, (impact_x, impact_y), cue_origin)
                    source = projectile.damage_source
                    self.damage_enemy(first_hit, projectile.damage, cue_origin,
                                      tower=projectile.owner == 'tower', source=source)
                    if projectile.owner == 'player':
                        self.relics.chain(self, first_hit, projectile.damage)
                    if projectile.splash_radius:
                        for enemy in self.enemies:
                            if enemy is not first_hit and enemy.hp > 0 and distance(
                                enemy.x, enemy.y, impact_x, impact_y
                            ) <= projectile.splash_radius:
                                self.damage_enemy(enemy, projectile.splash_damage,
                                                  (impact_x, impact_y), tower=True, source=source)
                    if not projectile.pierces:
                        consumed = True
                        break
                    projectile.pierces -= 1
                    projectile.hit_targets.append(first_hit)
                    projectile.damage = max(1, round(projectile.damage * 0.8))
                if consumed:
                    continue

            # A point-blank volley can outlive its target in this same tick.
            if projectile.vx == 0 and projectile.vy == 0:
                continue
            projectile.x, projectile.y = end_x, end_y
            projectile.traveled += hypot(dx, dy)
            field_left, field_top, field_width, field_height = self.field
            if (field_left + projectile.radius <= end_x <= field_left + field_width - projectile.radius
                    and field_top + projectile.radius <= end_y <= field_top + field_height - projectile.radius):
                remaining.append(projectile)

        self.projectiles = remaining

    def scatter_drops(self, x, y, energy_flags, *, snack=False):
        """Scatter loot around a defeated enemy or a vending machine."""
        left, top, width, height = self.field
        margin = 12
        min_x, max_x = left + margin, left + width - margin
        min_y, max_y = top + margin, top + height - margin
        x = max(min_x, min(max_x, x))
        y = max(min_y, min(max_y, y))
        rng = self.drop_rng
        heading = rng.uniform(0, tau)
        count = len(energy_flags) + int(snack)
        spacing = tau / count
        for index in range(count):
            is_snack = index == len(energy_flags)
            energy = False if is_snack else energy_flags[index]
            angle = heading + index * spacing + rng.uniform(-0.28, 0.28)
            reach = rng.uniform(*DROP_BURST_DISTANCE)
            duration = rng.uniform(*DROP_BURST_TIME)
            landing_x = max(min_x, min(max_x, x + cos(angle) * reach))
            landing_y = max(min_y, min(max_y, y + sin(angle) * reach))
            self.drops.append(Drop(
                x, y, energy=energy, snack=is_snack,
                flight_velocity=((landing_x - x) / duration, (landing_y - y) / duration),
                flight_time=duration, flight_left=duration,
                flight_peak=rng.uniform(*DROP_BURST_HEIGHT),
            ))

    def split_giant(self, enemy):
        """Separate the pair across the lane without advancing the spawn queue."""
        kind = ENEMY_KINDS[enemy.kind]
        target = (self.player_x, self.player_y) if kind.targets_player else self.base
        dx, dy = target[0] - enemy.x, target[1] - enemy.y
        length = hypot(dx, dy)
        offset = kind.radius + 12
        ox, oy = (-dy * offset / length, dx * offset / length) if length else (offset, 0)
        left, top, width, height = self.field
        margin_x, margin_y = kind.radius + abs(ox), kind.radius + abs(oy)
        cx = max(left + margin_x, min(enemy.x, left + width - margin_x))
        cy = max(top + margin_y, min(enemy.y, top + height - margin_y))
        self.add_attack_effect('giant_split', (enemy.x, enemy.y), radius=offset * 2, duration=0.34)
        for side in (-1, 1):
            child = self.new_regular_enemy(enemy.kind, cx + side * ox, cy + side * oy)
            child.attack_pose = AttackPose(enemy.x - child.x, enemy.y - child.y, lift=10, duration=0.22)
            yield child

    def remove_defeated(self, *, ending_run=False):
        survivors = []
        for enemy in self.enemies:
            # Resolve eggs after damage so a hit on the last tick can still break one.
            if enemy.is_milk_egg and not ending_run:
                if enemy.hp > 0 and enemy.hatch_left > 1e-9:
                    survivors.append(enemy)
                else:
                    self.add_attack_effect('shell_break', (enemy.x, enemy.y), duration=0.32)
                    if enemy.hp > 0:
                        child = self.new_regular_enemy(NAIMOUSE_KIND, enemy.x, enemy.y)
                        child.is_clone = True
                        child.attack_pose = AttackPose(lift=9, duration=0.24)
                        survivors.append(child)
                continue
            if enemy.hp > 0:
                survivors.append(enemy)
                continue
            boss = ENEMY_KINDS[enemy.kind].boss
            if ending_run and (enemy.is_milk_egg
                               or (boss and self.boss_phase_for(enemy) < BOSS_PHASE_COUNT - 1)):
                continue
            self.kills += 1
            self.stats.bosses += int(boss)
            if ending_run:
                continue
            self.sounds.add('boss_death' if boss else 'defeat')
            if not enemy.giant:  # Giants and eggs already have their own break effects.
                self.attack_effects.append(AttackEffect(
                    'defeat', (enemy.x, enemy.y - enemy.radius),
                    radius=enemy.radius + 18, duration=0.38, artwork=ENEMY_KINDS[enemy.kind].artwork,
                ))
            xp_gain = ENEMY_KINDS[enemy.kind].xp_reward
            hard = self.difficulty == 'hard'
            if hard:
                xp_gain = round(xp_gain * 1.5)
            self.xp += xp_gain
            # Hatchlings count for XP and kills but never drop resources.
            if enemy.is_clone:
                continue
            if self.mode == 'endless' and boss:
                parts = 16 if self.night_event else 12
            else:
                parts = (2 if hard else 1) + int(self.night_event)
                if enemy.elite:
                    parts *= late_waves.ELITE_LOOT_MULTIPLIER
            rewards = (False,) * parts + (True,) * (parts * ENERGY_PER_PART)
            if boss:
                self.boss_deaths.append(BossDeath(enemy, rewards))
                continue
            self.scatter_drops(enemy.x, enemy.y, rewards)
            if enemy.giant:
                survivors.extend(self.split_giant(enemy))
        self.enemies = survivors
        living_stunned = {id(enemy) for enemy in survivors if enemy.stunned > 0}
        for tower in self.towers:
            if tower is None or DEFENSES[tower.kind].mode != 'stun':
                continue
            tower.stun_targets = [
                enemy for enemy in tower.stun_targets
                if id(enemy) in living_stunned
            ]
            tower.effect = max(
                (enemy.stunned for enemy in tower.stun_targets), default=0.0
            )

    def finish_endless_wave(self):
        self.endless_cleared = self.wave + 1
        self.next_event = wave_events.forecast(self.event_rng, self.endless_cleared + 1, self.event)
        if self.next_event == 'bears':
            self.bear_side = self.event_rng.randrange(4)
        self.event = None
        self.phase = 'prepare'
        self.lake_frogs.clear()
        self.parts += 3 + self.endless_cleared // 4
        self.energy += 1 + self.endless_cleared // 8
        self.player_hp = min(self.max_player_hp, self.player_hp + round(self.max_player_hp * 0.15))
        self.clear_dog_effects()
        if self.endless_cleared + 1 == endless.FIRST_GIANT_WAVE:
            self.message('下一波出現橘色血條的巨怪，擊倒後會分裂成兩隻！',
                         'Giants with orange health bars appear next wave! Each splits into two.')
        elif self.endless_cleared + 1 == late_waves.FIRST_ELITE_WAVE:
            self.message('下一波出現菁英怪：黃色疾速、藍色護盾、粉色狂暴，擊倒掉落加倍！',
                         'Elites appear next wave: yellow Swift, blue Shield, pink Frenzy. Double loot!')
        else:
            self.message('波次已清除，可拾取資源或整備',
                         'Wave cleared. Gather supplies or prepare the defenses.')

    def check_defeat(self):
        if self.dev_invincible:
            return False
        if self.player_hp == 0 or self.base_hp == 0:
            if self.phase != 'loss':
                self.remove_defeated(ending_run=True)
            self.phase = 'loss'
            self.sounds.add('loss')
            self.loss_reason = ('禮堂耐久已歸零', 'The auditorium fell') if self.base_hp == 0 else (
                '守衛的生命已歸零', 'The defender fell')
            return True
        return False

    def update(self, dt, dx, dy, time_scale=1.0):
        """Advance all movement, attacks, and cooldowns on scaled game time."""
        if self.phase not in ('combat', 'prepare'):
            return
        self._update_world(dt, dx, dy, time_scale)
        # Finish wave bookkeeping first, then interrupt even a queued XP choice.
        if (self.relics.pending and not self.boss_deaths
                and self.phase not in ('loss', 'win')):
            self.relics.offer(self)

    def age_damage_numbers(self, dt):
        for number in self.damage_numbers:
            number.age += dt
        self.damage_numbers = [
            number for number in self.damage_numbers
            if number.age < number.lifetime
        ]

    def update_boss_deaths(self, dt):
        """Play the death scene in real time while the rest of the fight waits."""
        self.age_damage_numbers(dt)
        self.melee_flash = max(0.0, self.melee_flash - dt)
        self.update_attack_animation(dt)
        for death in self.boss_deaths:
            death.age += dt
            if death.loot and death.age >= BOSS_BURST_TIME:
                self.scatter_drops(death.enemy.x, death.enemy.y, death.loot)
                death.loot = ()
        self.collect_drops(dt)
        self.boss_deaths = [death for death in self.boss_deaths if death.age < BOSS_DEATH_TIME]

    def _update_world(self, dt, dx, dy, time_scale):
        if self.boss_deaths:
            self.update_boss_deaths(dt)
            if not self.boss_deaths:
                self.resolve_wave()
            return
        if self.boss_shifts:
            self.shift_age += dt
            if self.phase != 'combat' or self.shift_age >= BOSS_NOTICE_TIME:
                self.boss_shifts.clear()
            elif self.shifting:
                return
        if self.opening_age is not None:
            self.opening_age += dt
            duration = BUILD_HINT_TIME if self.mode == 'endless' else READY_TIME + START_TIME
            if self.opening_age >= duration - 1e-9 or self.wave or self.boss_encounters:
                self.opening_age = None
        self.level_fx_left = max(0, self.level_fx_left - dt)
        dt *= time_scale
        self.age_damage_numbers(dt)
        for enemy in self.enemies:
            enemy.knockback_effect = max(0.0, enemy.knockback_effect - dt)
        self.notice_left = max(0.0, self.notice_left - dt)
        self.hurt_wait = max(0.0, self.hurt_wait - dt)
        self.melee_wait = max(0.0, self.melee_wait - dt)
        self.melee_flash = max(0.0, self.melee_flash - dt)
        self.update_attack_animation(dt)
        if self.phase == 'combat' and self.relics.owned:
            self.relics.update(self, dt)
        if self.phase == 'combat' and self.relics.dash_left:
            self.relics.move_dash(self, dt)
        else:
            self.move_player(dx, dy, dt)
        if self.tutorial_active:
            if self.phase == 'combat':
                self.remove_defeated()
            self.collect_drops(dt)
            return
        if self.phase == 'prepare':
            self.update_player_orbit(dt)
            self.collect_drops(dt)
            self.update_projectiles(dt)
            self.check_defeat()
            return

        self.elapsed += dt
        self.spawn_wait -= dt
        ready = self.opening_age is None or self.opening_age >= READY_TIME
        if ready and self.spawn_wait <= 0 and self.spawned < self.wave_total:
            charging = self.spawned >= self.charge_start
            if self.mode == 'endless':
                kind = self.wave_queue[self.spawned]
                if charging and self.charge_warned:
                    ready = True  # A warned charge ignores the usual crowd limit.
                elif ENEMY_KINDS[kind].boss:
                    ready = self.wave + 1 >= endless.FIRST_MIXED_BOSS_WAVE or not self.enemies
                else:
                    ready = sum(not ENEMY_KINDS[enemy.kind].boss for enemy in self.enemies) < (
                        endless.concurrent_regular_limit(self.wave)
                    )
                interval = (late_waves.CHARGE_INTERVAL if charging or self.spawned < self.rush_count
                            else endless.spawn_interval(self.wave))
            else:
                ready = True
                interval = self.spawn_intervals[self.wave]
            if ready and charging and not self.charge_warned:
                self.charge_warned = True
                self.sounds.add('charge')
                self.spawn_wait = late_waves.CHARGE_WARNING_TIME
            elif ready:
                self.spawn_enemy()
                self.spawn_wait = interval * self.rng.uniform(0.85, 1.15)

        self.move_enemies(dt)
        self.update_boss_attacks(dt)
        self.update_player_orbit(dt)
        if self.check_defeat():
            return

        self.attack(dt)
        if self.lake_frogs:
            self.update_lake_frogs(dt)
        self.update_projectiles(dt)
        # Keep dash immunity through collisions on the last movement frame.
        if self.relics.dash_left:
            self.relics.dash_left = max(0.0, self.relics.dash_left - dt)
        if self.check_defeat():
            return
        self.advance_boss_phase()
        self.remove_defeated()
        self.collect_drops(dt)
        # The wave result, level-ups and relics all wait for the death scene.
        if not self.boss_deaths:
            self.resolve_wave()

    def resolve_wave(self):
        """Finish the wave or open the next menu once the battlefield has settled."""
        if self.shifting:
            return

        if self.mode == 'endless':
            if self.spawned == self.wave_total and not self.enemies:
                if not self.free_practice:
                    self.finish_endless_wave()
                elif self.practice_enemy_placed:
                    self.return_to_training_prep()
                    self.message('對練完成！F3 再練一次，或 Backspace 開始波次',
                                 'Practice complete. F3 to practice again or Backspace to start a wave.')
            if self.xp >= self.next_xp:
                self.offer_upgrades()
            return

        # Pause after boss-gate waves so the player can prepare for the boss.
        wave_empty = self.spawned == len(self.waves[self.wave]) and not self.enemies
        if self.standard_boss_due and wave_empty and not self.boss_preparation:
            self.boss_preparation = True
            self.phase = 'prepare'
            self.message(f'第 {self.wave + 1} 波敵人已清除，可建塔或升級後再迎戰 Boss',
                         f'Wave {self.wave + 1} cleared. Prepare for the boss.')

        if wave_empty and not self.standard_boss_due and not self.boss_preparation:
            self.standard_cleared = self.wave + 1

        if self.xp >= self.next_xp:
            self.offer_upgrades()
        elif self.boss_preparation:
            self.phase = 'prepare'
        elif wave_empty:
            if self.wave == len(self.waves) - 1 and self.boss_spawned:
                self.phase = 'win'
                self.sounds.add('win')
            elif self.wave < len(self.waves) - 1:
                self.phase = 'prepare'
                self.message('可以拾取資源，再決定如何備戰', 'Collect resources, then prepare for the next wave')

        if self.phase == 'prepare':
            self.clear_dog_effects()

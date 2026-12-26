"""Rules for the standalone shooting and movement drills."""

from dataclasses import dataclass, field
from math import cos, hypot, sin, tau

from .config import FIELD, PLAYER_PROJECTILE_HIT_RADIUS, PLAYER_RADIUS
from .endless_view import Camera
from .models import Enemy, Projectile
from .scoring import MAX_SCORE


DIFFICULTIES = (('簡單', 'Easy'), ('普通', 'Normal'), ('困難', 'Hard'))

# Normalized positions distribute close and distant targets across the starting view.
TARGET_OFFSETS = (
    (0.16, -0.18), (-0.72, -0.68), (0.73, 0.74), (-0.80, 0.64),
    (0.80, -0.69), (-0.44, 0.19), (0.39, 0.36), (-0.13, -0.72),
)
PATROL_OFFSETS = ((82, 0), (60, -57), (0, 72), (61, 54))
PATROL_SPEED = (0, 105, 150)
SHOOTING_WAVES = (5, 6, 8)
SHOOTING_SECONDS = (22, 18, 16)
SURVIVAL_SECONDS = (20, 30, 40)
BARRAGE_INTERVAL = (3.3, 1.85, 0.78)
CHASER_INTERVAL = (2.5, 1.6, 0.85)
MAX_CHASERS = 2
CHASER_SPEED_RATIO = (0.48, 0.65, 0.80)
CHASER_LIFETIME = (4.0, 5.0, 6.0)
BULLET_SPEED = (185, 245, 310)
BULLET_WARNING = (1.275, 0.975, 0.75)
FAN_WARNING = (1.80, 2.025, 2.25)
HAZARD_DAMAGE = (20, 27, 34)
BULLET_DISTANCE = 350
WALL_BULLET_RADIUS = 8
MIN_WALL_LANE_SPACING = 2 * (PLAYER_PROJECTILE_HIT_RADIUS + WALL_BULLET_RADIUS) + 16
# Each pattern lists (angle in radians, delay after the warning) per shot.
SINGLE_SHOT = ((0.0, 0.0),)
DOUBLE_SHOT = ((-0.13, 0.0), (0.13, 0.0))
FAN_SHOT = ((-0.23, 0.0), (0.0, 0.0), (0.23, 0.0))
BURST_SHOT = ((0.0, 0.0), (0.0, 0.18), (0.0, 0.36))
DENSE_FAN = tuple((angle * 0.12, 0.0) for angle in range(-3, 4))
DENSE_BURST = tuple((0.0, shot * 0.11) for shot in range(5))
DENSE_SWEEP = tuple((angle * 0.12, (angle + 3) * 0.10) for angle in range(-3, 4))
BULLET_PATTERNS = (
    (SINGLE_SHOT, DOUBLE_SHOT),
    (SINGLE_SHOT, FAN_SHOT, BURST_SHOT),
    (SINGLE_SHOT, DENSE_FAN, DENSE_BURST, DENSE_SWEEP),
)


def movement_score(difficulty, elapsed, hits_taken):
    survival = min(1.0, max(0.0, elapsed / SURVIVAL_SECONDS[difficulty]))
    hit_penalty = min(20, 4 * hits_taken)
    return round(MAX_SCORE * survival * (100 - hit_penalty) / 100)


@dataclass
class QueuedShot:
    projectile: Projectile
    aim: tuple[float, float]
    delay: float


@dataclass
class PatrolTarget:
    enemy: Enemy
    start: tuple[float, float]
    end: tuple[float, float]
    distance: float


@dataclass
class WanderingTarget:
    enemy: Enemy
    origin: tuple[float, float]
    goal: tuple[float, float]
    bounds: tuple[int, int, int, int]
    change_in: float = 0.0
    speed: float = 0.0


@dataclass
class TrainingDrill:
    kind: str
    difficulty: int
    time_left: float = 0.0
    chaser_wait: float = 0.55
    barrage_wait: float = 1.35
    elapsed: float = 0.0
    wave: int = 0
    barrages: int = 0
    completed: bool = False
    shots_fired: int = 0
    hits_taken: int = 0
    target_paths: list[PatrolTarget] = field(default_factory=list)
    wandering_targets: list[WanderingTarget] = field(default_factory=list)
    chaser_time_left: dict[int, float] = field(default_factory=dict)
    queued_shots: list[QueuedShot] = field(default_factory=list)

    @property
    def dodge_stage(self):
        duration = SURVIVAL_SECONDS[self.difficulty]
        return min(3, 1 + int(3 * self.elapsed / duration))

    @property
    def fog_active(self):
        return self.kind == 'movement' and self.dodge_stage == 3

    def start(self, game):
        game.phase = 'combat'
        game.opening_age = None
        game.used_developer_tools = True
        game.player_x, game.player_y = game.base
        if self.kind == 'shooting':
            self.start_wave(game)
        else:
            self.time_left = SURVIVAL_SECONDS[self.difficulty]

    def start_wave(self, game):
        self.wave += 1
        self.time_left = SHOOTING_SECONDS[self.difficulty]
        game.projectiles.clear()
        self.target_paths.clear()
        self.wandering_targets.clear()
        count = self.target_count(self.wave)
        bounds = Camera.follow(FIELD, game.field, game.player_x, game.player_y).bounds
        left, top, width, height = bounds
        flip_x = -1 if self.wave % 2 == 0 else 1
        flip_y = -1 if (self.wave - 1) % 4 >= 2 else 1
        for index, (dx, dy) in enumerate(TARGET_OFFSETS[:count]):
            small_bear = index % 3 != 0 or index == count - 1
            x = left + width * (1 + flip_x * dx) / 2
            y = top + height * (1 + flip_y * dy) / 2
            target = game.new_regular_enemy(1 if small_bear else 0, x, y)
            target.hp = target.max_hp = game.damage
            game.enemies.append(target)
            if self.difficulty and small_bear:
                self.wandering_targets.append(WanderingTarget(target, (x, y), (x, y), bounds))
            elif self.difficulty:
                ox, oy = PATROL_OFFSETS[(self.wave - 1 + index) % len(PATROL_OFFSETS)]
                start = self.target_point(bounds, target, x - ox, y - oy)
                end = self.target_point(bounds, target, x + ox, y + oy)
                target.x = (start[0] + end[0]) / 2
                target.y = (start[1] + end[1]) / 2
                self.target_paths.append(PatrolTarget(target, start, end,
                                                      hypot(end[0] - start[0], end[1] - start[1]) / 2))

    @staticmethod
    def target_point(bounds, target, x, y):
        left, top, width, height = bounds
        margin = target.radius + 14
        return (min(left + width - margin, max(left + margin, x)),
                min(top + height - margin, max(top + margin, y)))

    def target_count(self, wave):
        return min(len(TARGET_OFFSETS), 3 + self.difficulty + (wave + 1) // 2)

    def fire(self, game, aim, *, ignore_cooldown=False):
        if game.fire_player(aim, ignore_cooldown=ignore_cooldown):
            self.shots_fired += 1
            return True
        return False

    def accuracy(self, targets_hit):
        return min(1.0, targets_hit / max(1, self.shots_fired))

    def result_score(self, targets_hit):
        if self.kind == 'movement':
            return movement_score(self.difficulty, self.elapsed, self.hits_taken)
        waves = SHOOTING_WAVES[self.difficulty]
        total_targets = sum(self.target_count(wave) for wave in range(1, waves + 1))
        completion = min(1.0, targets_hit / total_targets)
        time_budget = waves * (7 + 2 * self.difficulty)
        pace = time_budget / (time_budget + self.elapsed)
        return round(MAX_SCORE * completion * (0.7 * self.accuracy(targets_hit) + 0.3 * pace))

    def update(self, game, dt, dx, dy, *, zoom_out=0.6):
        if game.phase != 'combat':
            return
        self.elapsed += dt
        game.elapsed += dt
        self.time_left = max(0.0, self.time_left - dt)
        game.attack_wait = max(0.0, game.attack_wait - dt)
        game.hurt_wait = max(0.0, game.hurt_wait - dt)
        game.age_damage_numbers(dt)
        game.update_attack_animation(dt)
        if self.kind == 'shooting':
            self.update_targets(game, dt)
        else:
            self.update_hazards(game, dt, dx, dy, zoom_out)

    def update_targets(self, game, dt):
        if self.difficulty:
            for path in self.target_paths:
                target = path.enemy
                if target.hp <= 0:
                    continue
                x, y = path.start
                dx, dy = path.end[0] - x, path.end[1] - y
                length = hypot(dx, dy)
                step = PATROL_SPEED[self.difficulty] * dt
                path.distance = (path.distance + step) % (2 * length)
                outbound = path.distance < length
                fraction = min(path.distance, 2 * length - path.distance) / length
                target.x, target.y = x + dx * fraction, y + dy * fraction
                if dx:
                    target.facing_right = (dx > 0) == outbound
                target.walking = True
                target.walk_distance += step
            self.update_wandering_targets(game, dt)
        game.update_projectiles(dt)
        survivors = [target for target in game.enemies if target.hp > 0]
        game.kills += len(game.enemies) - len(survivors)
        game.enemies = survivors
        if not survivors:
            if self.wave >= SHOOTING_WAVES[self.difficulty]:
                self.finish(game, completed=True)
            else:
                self.start_wave(game)
        elif self.time_left == 0:
            self.finish(game, completed=False)

    def update_wandering_targets(self, game, dt):
        cruise_speed = 95 if self.difficulty == 1 else 150
        for path in self.wandering_targets:
            target = path.enemy
            if target.hp <= 0:
                continue
            path.change_in -= dt
            if path.change_in <= 0:
                roll = game.rng.random()
                if roll < 0.2:
                    path.speed = 0
                    path.change_in = game.rng.uniform(0.2, 0.5)
                else:
                    sprint = roll < 0.45
                    path.speed = cruise_speed * (1.6 if sprint else 1.0)
                    path.change_in = game.rng.uniform(0.25, 0.55) if sprint else game.rng.uniform(0.4, 1.15)
                    x, y = path.origin
                    path.goal = self.target_point(path.bounds, target, x + game.rng.uniform(-110, 110),
                                                  y + game.rng.uniform(-95, 95))
            dx, dy = path.goal[0] - target.x, path.goal[1] - target.y
            gap = hypot(dx, dy)
            target.walking = False
            if gap > 0 and path.speed:
                game.move_enemy(target, dx, dy, gap, min(gap, path.speed * dt))
                if dx:
                    target.facing_right = dx > 0

    def update_hazards(self, game, dt, dx, dy, zoom_out):
        hp_before = game.player_hp
        left, top, width, height = game.field
        step = game.player_speed * dt / max(1, hypot(dx, dy))
        game.player_x = min(left + width - PLAYER_RADIUS, max(left + PLAYER_RADIUS, game.player_x + dx * step))
        game.player_y = min(top + height - PLAYER_RADIUS, max(top + PLAYER_RADIUS, game.player_y + dy * step))
        game.player_walking = bool(dx or dy)
        game.player_walk_distance += hypot(dx, dy) * step
        if dx:
            game.player_facing_right = dx > 0
        remaining = []
        for shot in self.queued_shots:
            shot.delay -= dt
            if shot.delay <= 0:
                game.projectiles.append(shot.projectile)
            else:
                remaining.append(shot)
        self.queued_shots = remaining
        chase_step = game.player_speed * CHASER_SPEED_RATIO[self.difficulty] * dt
        for enemy in game.enemies:
            timer = self.chaser_time_left.get(id(enemy), CHASER_LIFETIME[self.difficulty]) - dt
            if timer <= 1e-9:
                enemy.hp = 0
                self.chaser_time_left.pop(id(enemy), None)
                continue
            self.chaser_time_left[id(enemy)] = timer
            vx, vy = game.player_x - enemy.x, game.player_y - enemy.y
            gap = hypot(vx, vy)
            reach = enemy.radius + PLAYER_RADIUS
            if gap <= reach:
                game.hurt_player(HAZARD_DAMAGE[self.difficulty])
                enemy.hp = 0
                self.chaser_time_left.pop(id(enemy), None)
            else:
                game.move_enemy(enemy, vx, vy, gap, min(gap, chase_step))
        game.enemies = [enemy for enemy in game.enemies if enemy.hp > 0]
        self.chaser_wait = max(0.0, self.chaser_wait - dt)
        if self.chaser_wait == 0 and len(game.enemies) < MAX_CHASERS:
            self.spawn_chaser(game)
            self.chaser_wait = CHASER_INTERVAL[self.difficulty] * game.rng.uniform(0.85, 1.15)
        self.barrage_wait -= dt
        if self.barrage_wait <= 0:
            self.spawn_barrage(game, zoom_out=zoom_out)
            self.barrage_wait += BARRAGE_INTERVAL[self.difficulty] * game.rng.uniform(0.9, 1.1)
        game.update_projectiles(dt)
        if game.player_hp < hp_before:
            self.hits_taken += 1
        if game.player_hp <= 0:
            self.finish(game, completed=False)
        elif self.time_left == 0:
            self.finish(game, completed=True)

    def spawn_origin(self, game, distance):
        angle = game.rng.uniform(0, tau)
        left, top, width, height = game.field
        player_x, player_y = game.player_x, game.player_y
        mx = left + width / 2 - game.player_x
        my = top + height / 2 - game.player_y
        dx, dy = cos(angle), sin(angle)
        if dx * mx + dy * my < 0:
            dx, dy = -dx, -dy
        x = min(left + width - 20, max(left + 20, player_x + distance * dx))
        y = min(top + height - 20, max(top + 20, player_y + distance * dy))
        return x, y

    def spawn_chaser(self, game):
        enemy = game.new_regular_enemy(1, *self.spawn_origin(game, 260))
        game.enemies.append(enemy)
        self.chaser_time_left[id(enemy)] = CHASER_LIFETIME[self.difficulty]

    def spawn_barrage(self, game, *, zoom_out=0.6):
        cycle, pattern = divmod(self.barrages, 6)
        if pattern in (2, 5):
            self.spawn_lane_barrage(game, zoom_out, vertical=pattern == 5, cycle=cycle)
        elif pattern == 4:
            self.spawn_radial_barrage(game, cycle)
        else:
            sequence = cycle * 3 + (2 if pattern == 3 else pattern)
            self.spawn_aimed_barrage(game, sequence)
        self.barrages += 1

    def distant_barrage_origin(self, game):
        player_x, player_y = game.player_x, game.player_y
        left, top, width, height = game.field
        mx = left + width / 2 - player_x
        my = top + height / 2 - player_y
        x, y = self.spawn_origin(game, BULLET_DISTANCE)
        vx, vy = player_x - x, player_y - y
        gap = hypot(vx, vy)
        if gap < BULLET_DISTANCE:
            # A wall cut the lane short. Launch farther down a lane into the map.
            if abs(mx) >= abs(my):
                x, y = player_x + (BULLET_DISTANCE if mx > 0 else -BULLET_DISTANCE), player_y
            else:
                x, y = player_x, player_y + (BULLET_DISTANCE if my > 0 else -BULLET_DISTANCE)
        return x, y

    def spawn_aimed_barrage(self, game, sequence):
        player_x, player_y = game.player_x, game.player_y
        x, y = self.distant_barrage_origin(game)
        vx, vy = player_x - x, player_y - y
        gap = hypot(vx, vy)
        spread = (130, 103, 78)[self.difficulty]
        offset = 0 if game.rng.random() < 0.25 else game.rng.choice((-1, 1)) * game.rng.uniform(38, spread)
        aim = player_x - vy / gap * offset, player_y + vx / gap * offset
        vx, vy = aim[0] - x, aim[1] - y
        speed = BULLET_SPEED[self.difficulty] / max(1, hypot(vx, vy))
        patterns = BULLET_PATTERNS[self.difficulty]
        pattern = patterns[sequence % len(patterns)]
        is_fan = len(pattern) > 1 and all(delay == 0 for _, delay in pattern)
        warning = (FAN_WARNING if is_fan else BULLET_WARNING)[self.difficulty]
        for angle, delay in pattern:
            shot_x = vx * cos(angle) - vy * sin(angle)
            shot_y = vx * sin(angle) + vy * cos(angle)
            projectile = Projectile(
                x, y, shot_x * speed, shot_y * speed, HAZARD_DAMAGE[self.difficulty], 0, 0,
                radius=8, artwork=None, target_type='player', color='#ff8167',
            )
            point = x + shot_x, y + shot_y
            self.queued_shots.append(QueuedShot(projectile, point, warning + delay))

    def spawn_radial_barrage(self, game, cycle):
        x, y = self.distant_barrage_origin(game)
        count = (8, 12, 18)[self.difficulty]
        speed = BULLET_SPEED[self.difficulty]
        warning = FAN_WARNING[self.difficulty]
        for index in range(count):
            angle = tau * (index + 0.5 * (cycle % 2)) / count
            dx, dy = cos(angle), sin(angle)
            shot = Projectile(
                x, y, dx * speed, dy * speed, HAZARD_DAMAGE[self.difficulty], 0, 0,
                radius=8, artwork=None, target_type='player', color='#ff8167',
            )
            aim = x + dx * BULLET_DISTANCE, y + dy * BULLET_DISTANCE
            self.queued_shots.append(QueuedShot(shot, aim, warning))

    def spawn_lane_barrage(self, game, zoom_out, *, vertical, cycle):
        left, top, width, height = game.field
        along_start, along_size = (top, height) if vertical else (left, width)
        across_start, across_size = (left, width) if vertical else (top, height)
        player_along = game.player_y if vertical else game.player_x
        start, end = along_start + 12, along_start + along_size - 12
        if cycle % 2:
            start, end = end, start
        if abs(start - player_along) < BULLET_DISTANCE:
            start, end = end, start
        velocity = BULLET_SPEED[self.difficulty] * (1 if end > start else -1)
        if self.difficulty == 2:
            camera = Camera.follow(FIELD, game.field, game.player_x, game.player_y, zoom_out)
            axis = 0 if vertical else 1
            view_start, view_size = camera.bounds[axis], camera.bounds[axis + 2]
            position = (0.42, 0.50, 0.58)[cycle % 3] if vertical else 0.5
            subdivisions = max(1, min(18, int(across_size // MIN_WALL_LANE_SPACING)))
            gap = round(subdivisions * (view_start + view_size * position - across_start) / across_size)
            lanes = tuple(index / subdivisions for index in range(1, subdivisions) if abs(index - gap) > 1)
        else:
            lanes = (0.3, 0.7) if self.difficulty == 0 else (0.22, 0.5, 0.78)
        for fraction in lanes:
            across = across_start + across_size * fraction
            origin = (across, start) if vertical else (start, across)
            aim = (across, end) if vertical else (end, across)
            vx, vy = (0, velocity) if vertical else (velocity, 0)
            shot = Projectile(
                *origin, vx, vy, HAZARD_DAMAGE[self.difficulty], 0, 0, radius=WALL_BULLET_RADIUS,
                artwork=None, target_type='player', color='#ff8167',
            )
            self.queued_shots.append(QueuedShot(shot, aim, BULLET_WARNING[self.difficulty]))

    def finish(self, game, *, completed):
        self.completed = completed
        game.phase = 'training_result'
        game.sounds.add('win' if completed else 'loss')

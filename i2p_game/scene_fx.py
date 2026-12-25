"""Visual-only scene timing. Gameplay and loot never use this random stream."""

from math import cos, hypot, pi, sin, tau
from random import Random

from .artwork import SPRITE_SIZES
from .config import ENEMY_KINDS, FIELD, FIELD2_START_WAVE, MAX_BASE_HP, SHARK_BOSS_KIND
from .game import BOSS_BURST_TIME, BOSS_DEATH_TIME, BOSS_SHIFT_TIME, LEVEL_EFFECT_TIME
from .defender_walk import CYCLE_DISTANCE


INTRO_TIME = 1.85
BOSS_TOPPLE_TIME = 0.9  # The staggering boss starts to fall over.
BOSS_PAN_TIME = 0.35
PAN_TIME = 0.56
LOSS_SPEED = 0.5
LOSS_SCENE = PAN_TIME + 1.2 / LOSS_SPEED
FALL_TIME = 0.86
BOUNCES = ((0.41, 45), (0.24, 15), (0.14, 5))
LOSS_END = LOSS_SCENE + FALL_TIME + sum(duration for duration, _ in BOUNCES)


# Jump height and stride in world pixels. Larger enemies take heavier steps.
HOPS = {
    'bear': (4.5, 28),
    'small_bear': (6, 32),
    'niulai': (4, 25),
    'nailong': (7, 35),
    'naimouse': (3, pi / 0.14),
}


def enemy_hop(enemy):
    if not enemy.walking or enemy.stunned or enemy.attack_pose is not None or enemy.is_milk_egg:
        return 0
    kind = ENEMY_KINDS[enemy.kind]
    if kind.boss:
        return 0
    height, stride = HOPS[kind.artwork]
    if enemy.giant:
        height *= 1.2
        stride *= 1.25
    return height * abs(sin(pi * enemy.walk_distance / stride))


def night_field(game):
    return game.night_event if game.mode == 'endless' else game.wave >= FIELD2_START_WAVE


def result_offset(age):
    """Fall from above the window, then trace successively smaller ballistic arcs."""
    t = max(0, age - LOSS_SCENE)
    if t < FALL_TIME:
        return round(-650 * (1 - (t / FALL_TIME) ** 2))
    t -= FALL_TIME
    for duration, height in BOUNCES:
        if t < duration:
            u = t / duration
            return round(-4 * height * u * (1 - u))
        t -= duration
    return 0


class SceneEffects:
    def __init__(self):
        self.rng = Random()
        self.boss_count = 0
        self.boss_kind = None
        self.entry_point = None
        self.intro_age = INTRO_TIME
        self.strike_in = self.rng.uniform(2.0, 4.5)
        self.strike_age = 1.0
        self.bolts = []
        self.steps = []
        self.loss_age = 0.0
        self.ambient_time = 0.0

    def update(self, game, dt, old_position):
        if game.phase == 'loss':
            self.loss_age = min(LOSS_END, self.loss_age + dt)
            self.steps.clear()
            return
        if game.phase not in ('combat', 'prepare'):
            return
        self.ambient_time += dt
        self.steps = [(x, y, dx, dy, side, age + dt)
                      for x, y, dx, dy, side, age in self.steps if age + dt < 0.32]
        x, y = game.player_x, game.player_y
        dx, dy = x - old_position[0], y - old_position[1]
        moved = hypot(dx, dy)
        stride = CYCLE_DISTANCE / 2
        # Emit at foot strikes, never just because a movement key is held.
        distance = game.player_walk_distance + stride - 6
        if moved and game.player_walking and distance % stride < moved:
            side = 1 if int(distance // stride) % 2 else -1
            self.steps.append((x, y, dx / moved, dy / moved, side, 0.0))

        if game.phase == 'prepare':
            self.intro_age = INTRO_TIME
            self.strike_age = 1.0
            return
        self.intro_age = min(INTRO_TIME, self.intro_age + dt)
        if game.boss_encounters != self.boss_count:
            self.boss_count = game.boss_encounters
            boss = next((e for e in reversed(game.enemies) if ENEMY_KINDS[e.kind].boss), None)
            if boss:
                self.boss_kind = boss.kind
                self.entry_point = boss.x, boss.y
                self.intro_age = 0.0
        if not night_field(game):
            self.strike_age = 1.0
            return
        self.strike_age += dt
        self.strike_in -= dt
        if self.strike_in <= 0 and self.intro_age >= INTRO_TIME:
            self.strike_age = 0.0
            self.strike_in = self.rng.uniform(6, 12)
            self.make_bolts()

    def make_bolts(self):
        left, top, width, _ = FIELD
        sign = self.rng.choice((-1, 1))
        x = left + width // 2 - sign * self.rng.randint(150, 280)
        path = [(x, top)]
        for i in range(1, 10):
            path.append((x + sign * (10 * i + self.rng.randint(-17, 17)), top + i * 19))
        self.bolts = [path]
        for index in (2, 5):
            bx, by = path[index]
            self.bolts.append([(bx, by), (bx - sign * 21, by + 18),
                               (bx - sign * 16, by + 24), (bx - sign * 39, by + 47)])

    def draw_lightning(self, draw):
        t = self.strike_age
        if t >= 0.55:
            return
        # A cool diffuse flash, a weaker afterglow and a short fork near the skyline.
        intensity = max(0, 1 - t / 0.21) + 0.55 * max(0, 1 - abs(t - 0.25) / 0.3)
        draw.translucent_rect(*FIELD, '#c4deff', round(65 * intensity))
        if t < 0.13 or 0.21 < t < 0.29:
            for index, path in enumerate(self.bolts):
                for start, end in zip(path, path[1:]):
                    if not index:
                        draw.line(start, end, '#91bcef', width=5)
                    draw.line(start, end, '#ebfbff', width=1 if index else 2)

    def draw_steps(self, draw):
        for x, y, dx, dy, side, age in self.steps:
            t = age / 0.32
            for i in range(5):
                back = 5 + (8 + i * 2) * t
                across = side * (6 + (i - 2) * t * 5)
                px = round(x - dx * back - dy * across)
                py = round(y - dy * back + dx * across - (3 + i * 2) * 4 * t * (1 - t))
                size = round((5 if i < 2 else 3) * (1 - t))
                if size and i < 2:
                    draw.rect(px, py, size + 2, size, '#c0ad71' if i else '#e3ce94')
                elif size:
                    draw.rect(px, py, size, size, '#619346')
                    draw.rect(px + side * size, py - 1, size, size, '#b5db62')

    @property
    def motion_time(self):
        # Only the defeat action runs in slow motion. Camera and panel use real time.
        return (self.loss_age - PAN_TIME) * LOSS_SPEED

    @property
    def focus_progress(self):
        t = min(1, self.loss_age / PAN_TIME)
        return t * t * (3 - 2 * t)

    def shake(self, draw, game):
        if game.phase == 'loss' and game.base_hp == 0:
            t, power = self.motion_time, 6
        elif game.boss_deaths:
            t, power = game.boss_deaths[0].age, 3
            if t >= BOSS_BURST_TIME:
                t, power = t - BOSS_BURST_TIME, 7
        elif game.phase == 'combat' and game.shifting:
            t, power = game.shift_age, 4
            if t >= 0.61:
                t, power = t - 0.61, 3
        elif game.phase == 'combat':
            t, power = self.intro_age, 3
        else:
            return
        if 0 <= t < 0.34:
            amplitude = power * (1 - t / 0.34)
            draw.shake_field(FIELD, round(amplitude * cos(68 * t)), round(amplitude * sin(93 * t)))

    def draw_damage(self, draw, x, y, hp):
        if not 0 < hp <= MAX_BASE_HP * 0.75:
            return
        paths = (
            ((-20, -29), (-14, -23), (-17, -18), (-9, -12), (-11, -6)),
            ((-16, -18), (-23, -16), (-26, -10)),
            ((23, -21), (18, -14), (21, -10), (13, -4), (16, 1)),
            ((-44, 8), (-38, 12), (-41, 18), (-35, 25)),
            ((0, -23), (4, -17), (0, -11), (4, -7), (1, 0)),
        )
        count = 5 if hp <= MAX_BASE_HP / 4 else 4 if hp <= MAX_BASE_HP / 2 else 2
        for path in paths[:count]:
            for (a, b), (c, d) in zip(path, path[1:]):
                draw.line((x+a+1, y+b+1), (x+c+1, y+d+1), '#ffedcf', 2)
                draw.line((x+a, y+b), (x+c, y+d), '#49393b', 2)
        if count == 2:
            return
        t = self.ambient_time
        for side in (-1, 1):
            sx, sy = x + side * 36, y + (6 if side < 0 else -4)
            for i in range(6):
                u = (t * 0.68 + i / 6 + side * 0.13) % 1
                size = round(3 + 10 * sin(pi * u))
                px = sx + round(12 * u + 4 * sin(i + t * 3)) - size // 2
                py = sy - round(46 * u) - size
                color = ('#494552', '#676570', '#939098', '#bab7b1')[int(u * 4)]
                draw.rect(px, py, size, size, color)
                draw.rect(px - 2, py + 2, size + 4, max(1, size - 4), color)
            if count < 5:
                continue
            for j in range(-2, 3):
                h = round(19 - 5 * abs(j) + 4 * sin(15 * t + j * 4 + side))
                px = sx + 4 * j
                draw.rect(px, sy - h, 5, h, '#d93921')
                draw.rect(px, sy - h + 4, 5, max(1, h - 3), '#ff9225')
                draw.rect(px, sy - h // 2, 4, h // 2 + 1, '#fff38a')
                u = (t * 1.3 + j * 0.21) % 1
                draw.rect(px + round(6 * u), sy - h - round(22 * u), 2, 3, '#ffcc52')

    def draw_level(self, draw, game):
        if game.level_fx_left <= 0 or game.phase not in ('combat', 'prepare'):
            return
        t = 1 - game.level_fx_left / LEVEL_EFFECT_TIME
        x, y = game.player_x, game.player_y
        for i in range(18):
            u = (t - i % 4 * 0.065) / 0.8
            if not 0 < u < 1:
                continue
            px = x + (-1 if i % 2 else 1) * (19 + i * 13 % 26 + round(6 * sin(pi*u)))
            py = y + 6 - round(u * (72 + i % 5 * 10))
            r = round((3 + i % 3) * sin(pi * u))
            if r:
                draw.rect(px - 1, py, 2, 3 * r, '#e99c31')
                draw.rect(px - r, py - 1, 2*r + 1, 3, '#ffe076')
                draw.rect(px - 1, py - r, 3, 2*r + 1, '#fffbd5')
        # Keep the level readable even when the defender stands at the top edge.
        rise = round(17 * (1 - (1-t)**3))
        py = y - 99 - rise if y > game.field[1] + 130 else y + 39 - rise
        label = f'LV. {game.level} UP!'
        draw.damage_text(x, py, label, 17, '#fff18c', '#693619')

    def draw_shift(self, draw, game, foot):
        t = game.shift_age / BOSS_SHIFT_TIME
        for old, new, _ in game.boss_shifts:
            shark = old.kind == SHARK_BOSS_KIND
            dark, bright = ('#146096', '#87faff') if shark else ('#953c25', '#ffbe49')
            art = ENEMY_KINDS[old.kind].artwork
            w, h = SPRITE_SIZES[art]
            for actor, entering in ((old, False), (new, True)):
                u = (t - 0.43) / 0.57 if entering else t / 0.52
                if not 0 <= u <= 1:
                    continue
                x, y = actor.x, actor.y
                scale = 1 - (1-u)**3 if entering else 1 - u*u
                lift = 36 * (1-scale)
                draw.effect_image(art, x, y + foot - h*scale/2 - lift,
                                  w*scale, h*scale, opacity=scale, flip_x=actor.facing_right)
                for i in range(24):
                    a = i * tau / 24
                    r = (18 + i % 5 * 12) * (1 - (1-u)**2)
                    px = round(x + r*cos(a))
                    py = round(y + r*sin(a)*0.42 - (25 + i % 6 * 11)*sin(pi*u))
                    size = round((3 + i % 4) * sin(pi*u))
                    if not size:
                        continue
                    if shark:
                        draw.polygon([(px, py-3*size), (px+size, py), (px, py+size),
                                      (px-size, py)], bright, outline=dark)
                    else:
                        draw.rect(px-size, py-size, 2*size, 2*size, dark)
                        draw.rect(px-size, py-size, 2*size, size, bright)
                    draw.rect(px-1, py-size, 2, 3, '#fffde2')

    def draw_boss_deaths(self, ui, foot):
        for death in ui.game.boss_deaths:
            boss = death.enemy
            shark = boss.kind == SHARK_BOSS_KIND
            art = ENEMY_KINDS[boss.kind].artwork
            width, height = SPRITE_SIZES[art]
            if death.age < BOSS_BURST_TIME:
                self.draw_dying_boss(ui.canvas, boss, art, width, height, foot, death.age)
                self.draw_death_pops(ui, boss, width, height, foot, death.age, shark)
            else:
                self.draw_boss_burst(ui, boss, height, foot, death.age - BOSS_BURST_TIME, shark)

    @staticmethod
    def draw_dying_boss(draw, boss, art, width, height, foot, age):
        ground = boss.y + foot
        if age < BOSS_TOPPLE_TIME:
            # Stagger in place, flashing faster as the last hit sinks in.
            tremble = round((2 + 3 * age / BOSS_TOPPLE_TIME) * sin(age * 55))
            flash = 200 if (age * (4 + 5 * age)) % 1 < 0.4 else 0
            if boss.kind == SHARK_BOSS_KIND:
                draw.sprite(art, boss.x + tremble, ground, facing_right=boss.facing_right, flash=flash)
            else:
                draw.boss_sprite(boss.x + tremble, ground, 0, boss.facing_right, flash=flash)
            return
        # Accelerate into the fall while keeping the rotated art on the ground.
        u = (age - BOSS_TOPPLE_TIME) / (BOSS_BURST_TIME - BOSS_TOPPLE_TIME)
        fall = min(1, u / 0.62) ** 2
        side = -1 if boss.facing_right else 1
        # The long shark rolls onto its back. The upright log drops flat.
        angle = (165 if boss.kind == SHARK_BOSS_KIND else 86) * fall
        turn = angle * pi / 180
        reach = height * abs(cos(turn)) + width * abs(sin(turn))
        bounce = 7 * sin(pi * (u - 0.62) / 0.2) if 0.62 < u < 0.82 else 0
        draw.effect_image(art, boss.x + side * 16 * fall, ground - reach / 2 - bounce,
                          width, height, angle=side * angle, flip_x=boss.facing_right)

    @staticmethod
    def draw_death_pops(ui, boss, width, height, foot, age, shark):
        """Small blasts across the body, closer together as the burst approaches."""
        colors = ('#146096', '#43c3f0', '#e3ffff') if shark else ('#853426', '#ff8b2e', '#fff3a6')
        for i in range(11):
            t = (age - 0.12 - 1.45 * (i / 11) ** 0.75) / 0.3
            if not 0 <= t < 1:
                continue
            x = round(boss.x + width * 0.38 * sin(i * 2.4))
            y = round(boss.y + foot - height * (0.18 + 0.3 * (i * 0.618 % 1)) - 12 * t)
            size = (13 + i % 3 * 4) * min(1, t * 5) * (1 - t * t)
            for j, color in enumerate(colors):
                r = round(size * (1 - j * 0.32))
                if r > 1:
                    ui.pixel_box((x - r, y - r, 2 * r, 2 * r), color, max(1, r // 3))

    @staticmethod
    def draw_boss_burst(ui, boss, height, foot, age, shark):
        draw = ui.canvas
        t = age / (BOSS_DEATH_TIME - BOSS_BURST_TIME)
        x, y = round(boss.x), round(boss.y + foot - height * 0.25)
        dark, bright = ('#146096', '#87faff') if shark else ('#953c25', '#ffbe49')
        if t < 0.45:
            u = t / 0.45
            draw.circle(x, y, 20 + 115 * (1 - (1 - u) ** 3), None, outline=bright,
                        width=max(1, round(7 * (1 - u))))
        # Layered fireballs or splashes, cooling into drifting smoke or mist.
        for i in range(10):
            u = (t - i * 0.018) / 0.72
            if not 0 <= u < 1:
                continue
            px = x + round(cos(i * 2.4) * 15 * i ** 0.5)
            py = y + round(sin(i * 2.4) * 22 - 46 * u)
            r = (25 + i % 3 * 7) * min(1, u * 9) * (1 - u * u)
            if u < 0.38:
                shades = (dark, bright, '#fffde2')
            else:
                shades = ('#4d7f9d', '#9fd2e6') if shark else ('#493c48', '#87706a')
            for j, color in enumerate(shades):
                s = round(r * (1 - j * 0.3))
                if s > 1:
                    ui.pixel_box((px - s, py - s, 2 * s, 2 * s), color, max(1, s // 3))
        for i in range(34):
            u = t * (1 + i % 4 * 0.14)
            if u >= 1:
                continue
            angle = i * tau / 34
            reach = (62 + i % 5 * 17) * (1 - (1 - u) ** 2)
            px = round(x + cos(angle) * reach)
            py = round(y + sin(angle) * reach * 0.55 + height * 0.25 * u - 190 * u * (1 - u))
            size = round((5 + i % 4) * (1 - u * u))
            if size:
                draw.rect(px, py, size, size, bright if i % 3 else '#fffde2',
                          outline=dark if size > 4 else None)

    def draw_entry(self, draw):
        if self.entry_point is None or self.intro_age >= 0.62:
            return
        x, y = self.entry_point
        t = self.intro_age / 0.62
        shark = self.boss_kind == SHARK_BOSS_KIND
        dark, bright = ('#28649a', '#adfcff') if shark else ('#8a4734', '#ffbf6f')
        for i in range(18):
            angle = i * tau / 18
            reach = 20 + (38 + i % 5 * 8) * (1 - (1 - t) ** 2)
            px = round(x + cos(angle) * reach)
            py = round(y + sin(angle) * reach * 0.46)
            lift = round(4 * t * (1 - t) * (15 + i % 4 * 13))
            size = round((1 - t) * (5 + i % 3))
            if size:
                if shark:
                    draw.polygon([(px - size, py - lift), (px, py - lift - 3 * size),
                                  (px + size, py - lift), (px, py - lift + size)],
                                 bright, outline=dark)
                else:
                    draw.rect(px, py - lift, size + 2, size, dark)
                    draw.rect(px, py - lift, size, 2, bright)

    def draw_intro(self, ui):
        if self.intro_age >= INTRO_TIME or self.boss_kind is None:
            return
        draw, t = ui.canvas, self.intro_age
        shark = self.boss_kind == SHARK_BOSS_KIND
        accent, shadow = ('#64e4ff', '#123f63') if shark else ('#ff945c', '#612336')
        center = FIELD[0] + FIELD[2] // 2
        # Slide the plate and its name together below the health bars, clear of the minimap.
        travel = max(0, 1 - t / 0.32) ** 3 - max(0, 1 - (INTRO_TIME - t) / 0.28) ** 3
        x, y = center - round(travel * 640), FIELD[1] + 86
        ui.pixel_frame((x - 188, y - 31, 376, 62), '#101e2a', accent, step=7, rim=2)
        for sign in (-1, 1):
            for i in range(3):
                edge = x + sign * (165 + i * 10)
                draw.polygon([(edge, y - 9), (edge + sign * 6, y - 9),
                              (edge + sign, y), (edge + sign * 6, y + 9),
                              (edge, y + 9), (edge - sign * 6, y)],
                             accent if int(t * 9) % 3 == i else shadow)
        ui.label(x, y - 14, '首領來襲', 'BOSS INCOMING', 13, accent, 'center')
        ui.label(x, y + 9, *ENEMY_KINDS[self.boss_kind].name, 22, '#fff6dc', 'center')

    def camera_target(self, game):
        x, y = game.player_x, game.player_y
        if game.phase in ('loss', 'score_entry') and game.base_hp == 0:
            ease = self.focus_progress
            x += (game.base[0] - x) * ease
            y += (game.base[1] - y) * ease
        elif game.boss_deaths:
            # Look at the dying boss, then return to the defender before play resumes.
            boss, age = game.boss_deaths[0].enemy, game.boss_deaths[0].age
            t = max(0, min(1, age / BOSS_PAN_TIME, (BOSS_DEATH_TIME - age) / BOSS_PAN_TIME))
            ease = t * t * (3 - 2 * t)
            x += (boss.x - x) * ease
            y += (boss.y - y) * ease
        return x, y

    def focus_loss(self, draw, game, camera):
        if game.phase not in ('loss', 'score_entry') or not hasattr(draw, 'focus_field'):
            return
        # Aim above the ground anchor, at the body or the explosion's center.
        if game.base_hp == 0:
            x, y = game.base
            zoom = 2.0
        else:
            x, y = game.player_x, game.player_y
            zoom = 2.5
        y -= 30
        if camera is not None:
            x, y = camera.to_screen(x, y)
        draw.focus_field(FIELD, (x, y), 1 + (zoom - 1) * self.focus_progress)

    def draw_ruins(self, draw, x, y):
        draw.circle(x, y, 45, '#3d3438', outline='#251f2a', width=3)
        for i in range(25):
            px = x + round(44 * cos(i * 2.4) * (i / 25) ** 0.5)
            py = y + round(33 * sin(i * 2.4) * (i / 25) ** 0.5)
            draw.rect(px - 8, py - 4, 16, 9, '#78605a' if i % 3 else '#ac5337', outline='#241e25')
            draw.rect(px - 6, py - 3, 11, 2, '#da8b56' if i % 3 else '#ffca70')

    def draw_explosion(self, ui, x, y):
        draw = ui.canvas
        t = self.motion_time
        if not 0 <= t < 1.0:
            return
        # Layer staggered, notched fireballs over drifting smoke.
        for i in range(9):
            u = t - i * 0.028
            if not 0 <= u < 0.74:
                continue
            px = x + round(cos(i * 2.4) * 12 * i ** 0.5)
            py = y + round(sin(i * 2.4) * 24 - u * 65)
            r = round((24 + i % 3 * 6) * min(1, u * 10) * (1 - (u / 0.74) ** 2))
            colors = (('#853426', '#ff7026', '#ffe35c', '#fff9c8') if u < 0.32
                      else ('#312735', '#5a4141', '#98604b') if u < 0.46 else ('#493c48', '#736572'))
            for j, color in enumerate(colors):
                s = round(r * (1 - j * 0.24))
                if s > 1:
                    ui.pixel_box((px - s, py - s + j * 2, s * 2, s * 2), color, max(1, s // 3))
        for i in range(28):
            angle = tau * i / 28
            u = t * (1 + i % 4 * 0.17)
            if u >= 1:
                continue
            reach = (60 + i % 5 * 15) * (1 - (1 - u) ** 2)
            px = x + round(cos(angle) * reach)
            py = y + round(sin(angle) * reach * 0.55 - 250 * u * (1 - u))
            size = max(1, round((4 + i % 5) * (1 - u)))
            draw.rect(px, py, size, size, '#ffd56b' if i % 2 else '#ad5439',
                      outline='#5a2c29' if size > 4 else None)

    def draw_fallen_defender(self, draw, game):
        # Recoil into a short arc, land on one side and shed blue pixels.
        x, y = game.player_x, game.player_y
        t = max(0, self.motion_time)
        left, top, field_width, _ = game.field
        right = left + field_width
        side = -1 if game.player_facing_right else 1
        if x < left + 66 or x > right - 66:
            side = 1 if x < left + 66 else -1
        # Reserve room for the rotated sprite and its arc during the camera push.
        # Move only the visual anchor, never the player's actual world position.
        x += (max(left + 36, min(right - 36, x)) - x) * self.focus_progress
        y += max(0, top + 110 - y) * self.focus_progress
        u = min(1, t / 0.58)
        angle = 88 * u * u * (3 - 2 * u)
        lift = 4 * u * (1 - u) * 21
        if 0.58 < t < 0.79:
            lift = 5 * sin(pi * (t - 0.58) / 0.21)
        width, height = SPRITE_SIZES['defender']
        cx = x + side * 20 * u
        cy = y + 7 - (height * cos(angle * pi / 180) + width * sin(angle * pi / 180)) / 2 - lift
        draw.rect(cx - 15 - 8 * u, y + 2, 30 + u * 16, 5, '#244249')
        draw.effect_image('defender', cx, cy, width, height, angle=side * angle,
                          flip_x=game.player_facing_right, opacity=1 - 0.5 * max(0, min(1, (t - 0.8) / 0.4)))
        if 0.58 <= t < 1.18:
            v = (t - 0.58) / 0.6
            for i in range(12):
                px = cx + (i - 5.5) * (6 + v * 4)
                py = y - (16 + i % 5 * 8) * v - 10 * sin(v * pi)
                size = max(1, round((5 + i % 2) * (1 - v)))
                draw.rect(round(px), round(py), size, size, '#a8efff' if i % 2 else '#55b4ff')

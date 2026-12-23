"""Per-run boss relic choices, cooldowns and defender abilities."""

from dataclasses import dataclass
from math import cos, sin, tau
from random import Random

from .boss_attacks import circle_touches_paths
from .config import BOSS_KIND, SHARK_BOSS_KIND, MAX_BASE_HP, UPGRADES
from .geometry import distance
from .models import Projectile


@dataclass(frozen=True)
class Relic:
    name: tuple
    description: tuple
    color: str
    boss: int | None = None


# Explicit line breaks keep both languages legible at the native card width.
RELICS = {
    'chain': Relic(('連鎖閃電', 'Chain Lightning'),
                   ('子彈命中有 30% 機率\n連鎖至附近最多 3 個目標\n每次造成 60% 傷害',
                    '30% chance on bullet hit\nto arc to 3 nearby foes\nfor 60% damage each.'), '#96e9ff'),
    'pierce': Relic(('穿透射擊', 'Piercing Shots'),
                    ('子彈可再穿透 2 名敵人\n每次穿透後\n傷害降低 20%',
                     'Bullets hit 2 extra foes.\nEach pass reduces\ndamage by 20%.'), '#86dfff'),
    'echo': Relic(('幻影分身', 'Mirror Image'),
                  ('分身跟隨守衛同步射擊\n造成 40% 遠程傷害',
                   'A phantom follows you\nand mirrors your shots\nat 40% damage.'), '#cbb0ff'),
    'quake': Relic(('震地重拳', 'Aftershock'),
                   ('近戰後再釋放衝擊波\n範圍為近戰的 1.5 倍\n造成 60% 近戰傷害',
                    'Melee releases a second\nwave with 1.5x reach\nand 60% damage.'), '#ffba7b'),
    'drain': Relic(('吸血之拳', 'Vampiric Fist'),
                   ('近戰每命中 1 名敵人\n回復 2 點生命\n每次最多回復 8 點',
                    'Heal 2 HP per enemy\nhit by melee, up to\n8 HP per strike.'), '#ff8494'),
    'haste': Relic(('戰鬥本能', 'Battle Instinct'),
                   ('近戰命中後 2 秒內\n遠程射速提高 50%',
                    'A melee hit grants\n50% faster shooting\nfor 2 seconds.'), '#ffa26f'),
    'shield': Relic(('守護結界', 'Aegis'),
                    ('護盾可抵擋一次傷害\n破碎後 12 秒再生',
                     'Block one hit.\nThe shield recharges\nafter 12 seconds.'), '#80e7ff'),
    'revive': Relic(('奶蛙重生', 'Second Life'),
                    ('首次倒下時原地復活\n回復 50% 最大生命\n並無敵 3 秒・每局一次',
                     'Revive at half HP with\n3 seconds of immunity.\nOnce per run.'), '#8affaf'),
    'oath': Relic(('守衛之誓', 'Guardian’s Oath'),
                  ('禮堂受到致命傷害時\n保留 1 點耐久並無敵 5 秒\n每局一次',
                   'The hall survives at 1 HP\nwith 5s of immunity.\nOnce per run.'), '#ffdf85'),
    'command': Relic(('指揮官光環', 'Command Aura'),
                     ('周圍 160 像素內\n攻擊型設施攻速提高 30%',
                      'Attack towers within\n160 px of you attack\n30% faster.'), '#ffd371'),
    'mark': Relic(('集火指令', 'Focus Fire'),
                  ('守衛命中敵人後標記 3 秒\n被標記的敵人受到的\n設施傷害提高 35%',
                   'Your hits mark foes for 3s.\nTowers deal 35% more\ndamage to marked foes.'), '#ff9a7e'),
    'engineer': Relic(('戰地工程師', 'Field Engineer'),
                      ('戰鬥時每秒修復周圍\n100 像素內的設施 3 點\n大禮堂 1 點',
                       'In combat, repair towers\nby 3 HP/s and the hall\nby 1 HP/s within 100 px.'), '#88efbb'),
    'rift': Relic(('裂地之力', 'Earthsplitter'),
                  ('每 5 秒強化下一次近戰\n向八方釋放 210 像素地裂\n造成 100% 近戰傷害',
                   'Every 5s, melee sends\n8 fissures out 210 px\nfor 100% melee damage.'), '#ffad65', BOSS_KIND),
    'eggs': Relic(('奶蛋暴走', 'Egg Barrage'),
                  ('每 8 秒召喚 6 顆奶蛋\n環繞 4 秒後向外射出',
                   'Every 8s, 6 eggs orbit\nfor 4s, then launch\nin all directions.'), '#f5bbff', BOSS_KIND),
    'dash': Relic(('深海突襲', 'Abyssal Dash'),
                  ('移動時按 Shift 無敵衝刺\n對沿途敵人造成 2 倍傷害\n冷卻 5 秒',
                   'Shift + move to dash.\nInvulnerable, deals 2x\nattack damage. 5s cooldown.'), '#69e0ff', SHARK_BOSS_KIND),
    'geyser': Relic(('逆流噴泉', 'Undertow'),
                    ('每 6 秒鎖定最多 3 名敵人\n在腳下引爆噴泉\n造成 1.5 倍範圍傷害',
                     'Every 6s, erupt geysers\nunder up to 3 enemies\nfor 1.5x area damage.'), '#72ffe1', SHARK_BOSS_KIND),
}
AURA_RADIUS = 160
REPAIR_RADIUS = 100
DASH_TIME = 0.16


class Relics:
    def __init__(self):
        self.owned = []
        self.spent = set()
        self.pending = []
        self.choices = ()
        self.resume = None
        self.rng = Random()
        self.shield_wait = self.haste = self.hall_guard = self.revive_guard = 0.0
        self.dash_wait = self.dash_left = self.rift_wait = 0.0
        self.dash_direction = (0, 0)
        self.dash_hits = set()
        self.egg_wait = 8.0
        self.egg_left = 0.0
        self.geyser_wait = 6.0
        self.repair_wait = 1.0
        self.quakes = []

    def offer(self, game):
        if game.phase != 'relic':
            self.resume = game.phase
            game.phase = 'relic'
        boss = self.pending[0]
        available = [key for key in RELICS if key not in self.owned]
        special = [key for key in available if RELICS[key].boss == boss]
        common = [key for key in available if RELICS[key].boss is None]
        cards = [self.rng.choice(special)] if special else []
        cards.extend(self.rng.sample(common, min(len(common), 3 - len(cards))))
        # Only offer stat upgrades when this boss has too few eligible relics left.
        cards.extend(self.rng.sample(UPGRADES, 3 - len(cards)))
        self.choices = tuple(cards)

    def choose(self, game, slot):
        if game.phase != 'relic' or not 0 <= slot < len(self.choices):
            return False
        card = self.choices[slot]
        if isinstance(card, str):
            self.owned.append(card)
            title = RELICS[card].name
        else:
            game.apply_upgrade(card)
            title = card.title
        game.message('獲得 ' + title[0], 'Acquired ' + title[1])
        self.pending.pop(0)
        game.sounds.add('upgrade')
        self.choices = ()
        if self.pending:
            self.offer(game)
        else:
            game.phase = self.resume
            self.resume = None
            game.add_attack_effect('acquire', (game.player_x, game.player_y), duration=0.85)
        return True

    @property
    def shielded(self):
        return 'shield' in self.owned and self.shield_wait <= 0

    def clone_position(self, game):
        left, top, width, _ = game.field
        offset = -42 if game.player_facing_right else 42
        if not left + 20 <= game.player_x + offset <= left + width - 20:
            offset = -offset
        return (game.player_x + offset, max(top + 15, game.player_y - 9))

    def on_melee(self, game, origin, damage, hits):
        if hits and 'drain' in self.owned:
            heal = min(8, hits * 2, game.max_player_hp - game.player_hp)
            game.player_hp += heal
            if heal:
                game.add_attack_effect('mend', origin, duration=0.46)
        if hits and 'haste' in self.owned:
            self.haste = 2.0
        if 'quake' in self.owned:
            radius = game.player_melee_range * 1.5
            self.quakes.append((0.15, origin, radius, round(damage * 0.6)))
        if 'rift' in self.owned and not self.rift_wait:
            self.rift_wait = 5.0
            paths = []
            for i in range(8):
                a = tau * i / 8
                end = origin[0] + 210 * cos(a), origin[1] + 210 * sin(a)
                paths.append((origin, end))
                game.add_attack_effect('rift', origin, end, duration=0.44)
            for enemy in game.enemies:
                if enemy.hp > 0 and circle_touches_paths(enemy.x, enemy.y, enemy.radius + 10, paths):
                    game.damage_enemy(enemy, damage, origin)

    def chain(self, game, first, damage):
        if 'chain' not in self.owned or self.rng.random() >= 0.30:
            return
        hit = {id(first)}
        source = first
        for _ in range(3):
            target = min((e for e in game.enemies if e.hp > 0 and id(e) not in hit),
                         key=lambda e: distance(source.x, source.y, e.x, e.y), default=None)
            if target is None or distance(source.x, source.y, target.x, target.y) > 160:
                break
            start, end = (source.x, source.y), (target.x, target.y)
            game.damage_enemy(target, round(damage * 0.6), start)
            game.add_attack_effect('lightning', start, end, duration=0.23)
            source = target
            hit.add(id(target))

    def start_dash(self, game, dx, dy):
        length = distance(0, 0, dx, dy)
        if ('dash' not in self.owned or game.phase != 'combat' or game.cutscene
                or not length or self.dash_wait):
            return False
        self.dash_left = DASH_TIME
        self.dash_wait = 5.0
        self.dash_hits.clear()
        self.dash_direction = dx / length, dy / length
        return True

    def move_dash(self, game, dt):
        start = game.player_x, game.player_y
        dx, dy = self.dash_direction
        step = min(dt, self.dash_left)
        game.move_player(dx, dy, step, dash=True)
        end = game.player_x, game.player_y
        game.add_attack_effect('dash', start, end, duration=0.22)
        for enemy in game.enemies:
            if (enemy.hp > 0 and id(enemy) not in self.dash_hits
                    and circle_touches_paths(enemy.x, enemy.y, enemy.radius + 16, [(start, end)])):
                self.dash_hits.add(id(enemy))
                game.damage_enemy(enemy, game.damage * 2, start)

    def repair(self, game, player):
        if 0 < game.base_hp < MAX_BASE_HP and distance(*player, *game.base) <= REPAIR_RADIUS:
            game.base_hp += 1
            game.add_attack_effect('mend', game.base, duration=0.48)
        for pad, tower in zip(game.pads, game.towers):
            if (tower and 0 < tower.hp < tower.max_hp
                    and distance(*player, *pad) <= REPAIR_RADIUS):
                tower.hp = min(tower.max_hp, tower.hp + 3)
                game.add_attack_effect('mend', pad, duration=0.48)

    def update(self, game, dt):
        player = game.player_x, game.player_y
        for key in ('shield_wait', 'haste', 'hall_guard', 'revive_guard', 'dash_wait', 'rift_wait'):
            setattr(self, key, max(0.0, getattr(self, key) - dt))
        for e in game.enemies:
            if e.mark_left:
                e.mark_left = max(0.0, e.mark_left - dt)
        if 'engineer' in self.owned:
            self.repair_wait -= dt
            if self.repair_wait <= 0:
                self.repair_wait += 1
                self.repair(game, player)
        pending = []
        for wait, origin, radius, damage in self.quakes:
            if wait > dt:
                pending.append((wait - dt, origin, radius, damage))
            else:
                game.add_attack_effect('quake', origin, radius=radius, duration=0.32)
                self.blast(game, origin, radius, damage)
        self.quakes = pending
        if 'geyser' in self.owned:
            self.geyser_wait = max(0, self.geyser_wait - dt)
            live = [e for e in game.enemies if e.hp > 0] if not self.geyser_wait else []
            if live:
                self.geyser_wait = 6.0
                for enemy in self.rng.sample(live, min(3, len(live))):
                    point = enemy.x, enemy.y
                    game.add_attack_effect('geyser', point, radius=52, duration=0.55)
                    self.blast(game, point, 52, round(game.damage * 1.5))
        if 'eggs' in self.owned:
            self.egg_wait -= dt
            if self.egg_wait <= 0:
                self.egg_wait += 8
                self.egg_left = 4.0
            elif self.egg_left > 0:
                self.egg_left = max(0.0, self.egg_left - dt)
                if not self.egg_left:
                    for x, y in self.egg_points(game):
                        game.projectiles.append(Projectile(
                            x, y, (x - player[0]) * 6, (y - player[1]) * 6,
                            game.damage, 0, 0, radius=10, owner='barrage'))

    @staticmethod
    def blast(game, point, radius, damage):
        for e in game.enemies:
            if e.hp > 0 and distance(*point, e.x, e.y) <= radius + e.radius:
                game.damage_enemy(e, damage, point)

    def egg_points(self, game):
        return tuple((game.player_x + 85 * cos(a), game.player_y + 85 * sin(a))
                     for a in (game.player_orbit_angle + i * tau / 6 for i in range(6)))

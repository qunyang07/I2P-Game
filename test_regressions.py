"""Regression checks for combat, repairs and developer wave resets."""

import unittest
from math import cos, radians, sin

from i2p_game import endless
from i2p_game.config import DEFENSES, ENEMY_KINDS, MAX_BASE_HP, REPAIR_HP
from i2p_game.endless_upgrades import projectile_volley
from i2p_game.game import Game
from i2p_game.models import Enemy, Projectile, Tower


class GameplayRegressionTests(unittest.TestCase):
    def test_repair_cost_tracks_the_current_wave(self):
        game = Game()
        for mode, difficulty, wave, cost in (
            ('standard', 'normal', 1, 4), ('standard', 'normal', 5, 8),
            ('standard', 'hard', 8, 11), ('endless', 'normal', 100, 103),
        ):
            with self.subTest(mode=mode, difficulty=difficulty, wave=wave):
                game.reset(difficulty, mode=mode)
                game.dev_set_wave(wave - 1)
                game.spawned = game.wave_total
                game.update(0, 0, 0)
                self.assertEqual(game.phase, 'prepare')
                self.assertEqual(game.repair_cost, cost)
                game.parts, game.energy = cost * 2, 0
                game.base_hp = MAX_BASE_HP - REPAIR_HP - 1
                game.repair()
                self.assertEqual((game.parts, game.base_hp), (cost, MAX_BASE_HP - 1))
                game.repair()
                self.assertEqual((game.parts, game.base_hp), (0, MAX_BASE_HP))
        game.reset(mode='endless')
        self.assertEqual(game.repair_cost, 4)

    def test_repair_rejects_insufficient_parts_at_higher_waves(self):
        game = Game()
        game.reset(mode='endless')
        game.wave = 1
        game.parts = 4
        game.base_hp -= REPAIR_HP
        game.repair()
        self.assertTrue(game.notice_error)
        self.assertEqual((game.parts, game.base_hp), (4, MAX_BASE_HP - REPAIR_HP))

    def test_endless_promotes_only_regular_enemies_after_wave_ten(self):
        game = Game()
        game.reset(mode='endless')
        game.rng.seed(19)
        for wave, expected in ((10, 0), (11, 1), (16, 2), (20, 2), (40, 6)):
            with self.subTest(wave=wave):
                game.dev_set_wave(wave - 1)
                while game.spawned < game.wave_total:
                    game.spawn_enemy()
                giants = [enemy for enemy in game.enemies if enemy.giant]
                self.assertEqual(len(giants), expected)
                self.assertFalse(any(ENEMY_KINDS[enemy.kind].boss for enemy in giants))
        game.reset('hard')
        game.spawn_enemy()
        self.assertFalse(game.enemies[0].giant)

    def test_giant_splits_once_and_both_children_must_be_defeated(self):
        game = Game()
        for index, kind in enumerate(ENEMY_KINDS):
            if kind.boss:
                continue
            with self.subTest(kind=kind.name):
                game.reset(mode='endless')
                game.dev_set_wave(10)
                game.night_event = True
                game.spawned = game.wave_total
                giant = game.new_regular_enemy(index, *game.entrances[0], giant=True)
                normal_hp = round(kind.hp * endless.enemy_hp_scale(10) * endless.NIGHT_HP_MULTIPLIER)
                self.assertEqual(giant.hp, round(normal_hp * 2.5))
                self.assertGreater(giant.radius, kind.radius)
                game.enemies = [giant]
                giant.hp = 0
                game.update(0, 0, 0)
                self.assertEqual((game.phase, game.enemies_remaining), ('combat', 2))
                first, second = game.enemies
                self.assertNotEqual((first.x, first.y), (second.x, second.y))
                for child in game.enemies:
                    self.assertFalse(child.giant)
                    self.assertEqual((child.kind, child.hp, child.max_hp), (index, normal_hp, normal_hp))
                    self.assertAlmostEqual(game.enemy_speed(giant, kind), game.enemy_speed(child, kind) * 0.7)
                first.hp = 0
                game.update(0, 0, 0)
                self.assertEqual((game.phase, game.enemies_remaining), ('combat', 1))
                second.hp = 0
                game.update(0, 0, 0)
                self.assertEqual((game.phase, game.enemies_remaining), ('prepare', 0))
                self.assertEqual((game.endless_cleared, game.kills), (11, 3))

    def test_giant_hitbox_extends_past_the_regular_hitbox(self):
        game = Game()
        game.reset(mode='endless')
        game.dev_set_wave(10)
        x = game.player_x + game.player_melee_range + ENEMY_KINDS[0].radius + 1
        y = game.player_y
        normal = game.new_regular_enemy(0, x, y)
        giant = game.new_regular_enemy(0, x, y, giant=True)
        game.enemies = [normal, giant]
        game.manual_attack()
        self.assertLess(giant.hp, giant.max_hp)
        hp = giant.hp
        game.projectiles.append(Projectile(x - 20, y + giant.radius, 40, 0, 7, 0, 0))
        game.update_projectiles(1)
        self.assertEqual(giant.hp, hp - 7)
        self.assertEqual(normal.hp, normal.max_hp)

    def test_targeting_skips_dead_enemies_and_preserves_ties(self):
        game = Game()
        dead = Enemy(0, 0, 0, 0, 10)
        first = Enemy(0, 3, 4, 10, 10)
        second = Enemy(0, -3, 4, 10, 10)
        game.enemies = [dead, first, second]
        self.assertIs(game.nearest_target_at(0, 0, 5), first)
        self.assertIsNone(game.nearest_target_at(0, 0, 4))
        radius = ENEMY_KINDS[0].radius
        self.assertIs(game.nearest_target_at(0, 0, 5 - radius,
                                            include_enemy_radius=True), first)

    def test_multishot_preserves_original_velocities(self):
        for vx, vy in ((600, 0), (0, -600), (360, 480), (-360, -480)):
            for count in (1, 2, 3, 8, 20):
                with self.subTest(vx=vx, vy=vy, count=count):
                    if count == 1:
                        expected = ((vx, vy),)
                    else:
                        separation = radians(min(8, 48 / (count - 1)))
                        offsets = [(i - (count - 1) / 2) * separation
                                   for i in range(count)]
                        expected = tuple(
                            (vx * cos(a) - vy * sin(a),
                             vx * sin(a) + vy * cos(a)) for a in offsets
                        )
                    self.assertEqual(projectile_volley(vx, vy, count), expected)

    def test_developer_reset_clears_stale_stun_targets(self):
        stun_kind = next(i for i, defense in enumerate(DEFENSES)
                         if defense.mode == 'stun')
        for mode in ('standard', 'endless'):
            with self.subTest(mode=mode):
                game = Game()
                game.reset(mode=mode)
                enemy = Enemy(0, 0, 0, 10, 10, stunned=2)
                tower = Tower(stun_kind, effect=2, stun_targets=[enemy])
                game.enemies.append(enemy)
                game.towers[0] = tower
                game.dev_set_wave(0)
                self.assertEqual(game.enemies, [])
                self.assertEqual(tower.stun_targets, [])
                self.assertEqual(tower.effect, 0.0)
                self.assertIs(game.towers[0], tower)
                self.assertEqual(game.phase, 'combat')


if __name__ == '__main__':
    unittest.main()

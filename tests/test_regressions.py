"""Regression checks for combat, repairs and developer wave resets."""

import unittest
from math import cos, radians, sin

from i2p_game import endless
from i2p_game.config import (
    BASE_RADIUS, DEFENSES, ENEMY_KINDS, MAX_BASE_HP, MILK_EGG_HATCH_TIME,
    MILK_EGG_HP_RATIO, MILK_EGG_INTERVAL, NAIMOUSE_KIND, REPAIR_HP,
)
from i2p_game.endless_upgrades import projectile_volley
from i2p_game.game import Game
from i2p_game.models import Enemy, Projectile, Tower


class NaimouseTests(unittest.TestCase):
    def round_with_mouse(self, mode='standard', difficulty='normal'):
        game = Game()
        game.reset(difficulty, mode=mode)
        self.assertNotIn(NAIMOUSE_KIND, game.wave_queue)
        game.dev_set_wave(1)
        self.assertIn(NAIMOUSE_KIND, game.wave_queue)
        game.spawned = game.wave_total
        game.dev_place_enemy(NAIMOUSE_KIND, 45, game.base[1])
        return game

    def test_hatching_after_parent_dies_in_every_mode(self):
        for mode, difficulty in (('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')):
            with self.subTest(mode=mode, difficulty=difficulty):
                game = self.round_with_mouse(mode, difficulty)
                game.update(MILK_EGG_INTERVAL / 2, 0, 0, time_scale=2)
                mouse, egg = game.enemies
                self.assertTrue(egg.is_milk_egg)
                self.assertLess(egg.x, mouse.x)
                self.assertEqual(egg.hp, round(mouse.max_hp * MILK_EGG_HP_RATIO))
                self.assertEqual(egg.hatch_left, MILK_EGG_HATCH_TIME)
                mouse.hp = 0
                game.update(MILK_EGG_HATCH_TIME - 0.1, 0, 0)
                self.assertEqual((game.phase, game.enemies_remaining), ('combat', 1))
                self.assertEqual(game.enemies, [egg])
                game.update(0.1, 0, 0)
                child, = game.enemies
                self.assertFalse(child.is_milk_egg)
                self.assertEqual((child.kind, child.x, child.y, child.hp),
                                 (NAIMOUSE_KIND, egg.x, egg.y, mouse.max_hp))
                self.assertEqual((game.spawned, game.kills), (game.wave_total, 1))
                child.slowed = MILK_EGG_INTERVAL + 1
                game.update(MILK_EGG_INTERVAL, 0, 0)
                self.assertTrue(game.enemies[-1].is_milk_egg)

    def test_hatched_clones_grant_xp_but_never_drop_resources(self):
        for mode, difficulty in (('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')):
            with self.subTest(mode=mode, difficulty=difficulty):
                game = self.round_with_mouse(mode, difficulty)
                game.night_event = mode == 'endless'
                game.move_enemies(MILK_EGG_INTERVAL)
                mouse, egg = game.enemies
                mouse.hp = 0
                egg.hatch_left = 0
                game.remove_defeated()
                self.assertTrue(game.drops)
                parent_xp = game.xp
                game.drops.clear()
                clone, = game.enemies
                clone.hp = 0
                game.remove_defeated()
                self.assertEqual(game.drops, [])
                self.assertEqual((game.kills, game.xp), (2, parent_xp * 2))
                if mode == 'standard' and difficulty == 'normal':
                    mouse = game.new_regular_enemy(NAIMOUSE_KIND, 45, game.base[1])
                    mouse.hp = 0
                    game.enemies.append(mouse)
                    game.remove_defeated()
                    self.assertEqual([drop.energy for drop in game.drops], [False, True, True])

    def test_only_walking_counts_and_melee_stops_laying(self):
        game = self.round_with_mouse()
        mouse, = game.enemies
        game.move_enemies(MILK_EGG_INTERVAL - 0.25)
        mouse.stunned = 1
        game.move_enemies(1)
        self.assertEqual(game.enemies, [mouse])
        game.move_enemies(0.25)
        game.move_enemies(MILK_EGG_INTERVAL)
        self.assertEqual(sum(e.is_milk_egg for e in game.enemies), 2)
        game.move_enemies(2)
        self.assertAlmostEqual(mouse.x, game.base[0] - BASE_RADIUS - mouse.radius)
        game.move_enemies(MILK_EGG_INTERVAL)
        self.assertFalse(mouse.walking)
        self.assertLess(game.base_hp, MAX_BASE_HP)
        self.assertFalse(game.projectiles)
        self.assertEqual(len(game.enemies), 3)

    def test_egg_can_be_broken_in_melee_and_does_not_attack(self):
        game = self.round_with_mouse()
        game.update(MILK_EGG_INTERVAL, 0, 0)
        mouse, egg = game.enemies
        mouse.hp = 0
        game.player_x, game.player_y = egg.x, egg.y
        game.attack_wait = 10
        game.update(0.1, 0, 0)
        self.assertEqual(game.player_hp, game.max_player_hp)
        self.assertIs(game.nearest_target_at(egg.x, egg.y, 1), egg)
        game.manual_attack()
        game.update(MILK_EGG_HATCH_TIME, 0, 0)
        self.assertEqual((game.phase, game.enemies, game.kills), ('prepare', [], 1))

    def test_tower_hit_on_last_tick_prevents_hatching(self):
        game = self.round_with_mouse()
        game.update(MILK_EGG_INTERVAL, 0, 0)
        mouse, egg = game.enemies
        mouse.hp = 0
        egg.hatch_left = 0.4
        launcher = next(i for i, kind in enumerate(DEFENSES) if kind.mode == 'egg')
        game.towers[6] = Tower(launcher)
        game.update(0.4, 0, 0)
        self.assertLessEqual(egg.hp, 0)
        self.assertEqual(game.enemies, [])
        self.assertEqual(game.phase, 'prepare')


class ControlLimitTests(unittest.TestCase):
    dog = next(i for i, kind in enumerate(DEFENSES) if kind.mode == 'dog')
    light = next(i for i, kind in enumerate(DEFENSES) if kind.mode == 'stun')

    def test_mixed_control_limit_keeps_damage_and_ignores_other_enemies(self):
        for mode in ('standard', 'endless'):
            with self.subTest(mode=mode):
                game = Game()
                game.reset(mode=mode)
                x, y = game.pads[0]
                enemy = Enemy(0, x + 5, y, 200, 200)
                game.enemies = [enemy]
                game.towers[0] = Tower(self.dog)
                game.towers[1] = Tower(self.light)
                game.attack(0)
                self.assertGreater(enemy.x, x + 5)
                self.assertGreater(enemy.stunned, 0)
                self.assertEqual(enemy.control_count, 2)
                game.move_enemies(3)
                game.attack(2)
                self.assertEqual(enemy.control_count, 3)
                position, hp = (enemy.x, enemy.y), enemy.hp
                enemy.knockback_effect = 0
                game.attack(6)
                self.assertEqual((enemy.x, enemy.y), position)
                self.assertEqual(enemy.hp, hp - DEFENSES[self.dog].damage)
                self.assertEqual((enemy.stunned, enemy.knockback_effect), (0, 0))
                self.assertEqual(game.towers[1].wait, 0)
                fresh = Enemy(0, x, y, 200, 200)
                game.enemies.append(fresh)
                game.attack(0)
                self.assertGreater(fresh.stunned, 0)
                self.assertEqual((enemy.stunned, enemy.control_count), (0, 3))

    def test_overlapping_lights_do_not_double_count_a_stun(self):
        game = Game()
        game.reset()
        enemy = Enemy(0, *game.pads[0], 200, 200)
        game.enemies = [enemy]
        game.towers[:2] = [Tower(self.light), Tower(self.light)]
        game.attack(0)
        game.attack(0.1)
        self.assertEqual(enemy.control_count, 1)
        self.assertEqual(game.towers[1].wait, 0)

    def test_boss_keeps_control_count_across_phases(self):
        for mode in ('standard', 'endless'):
            with self.subTest(mode=mode):
                game = Game()
                game.reset(mode=mode)
                if mode == 'endless':
                    game.spawn_endless_boss()
                else:
                    game.spawn_boss()
                game.enemies[0].control_count = 3
                for _ in range(2):
                    game.enemies[0].hp = 0
                    game.advance_boss_phase()
                    self.assertGreater(game.enemies[0].hp, 0)
                    self.assertEqual(game.enemies[0].control_count, 3)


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

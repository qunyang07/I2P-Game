"""The closing charge, elite traits and late scaling in Endless."""

import unittest
from unittest.mock import Mock

from i2p_game import endless, late_waves
from i2p_game.config import DEFENSES, ENEMY_KINDS, FIELD, NAIMOUSE_KIND
from i2p_game.game import Game
from i2p_game.interface import Interface


class LateWaveTests(unittest.TestCase):
    def setUp(self):
        self.game = g = Game()
        g.reset(mode='endless')
        g.rng.seed(4)
        g.dev_set_wave(15)

    def elite(self, trait, kind=0):
        g = self.game
        enemy = g.new_regular_enemy(kind, g.base[0] + 300, g.base[1], elite=trait)
        g.enemies = [enemy]
        return enemy

    def test_charge_and_elites_start_on_wave_fifteen_in_endless_only(self):
        g = self.game
        g.dev_set_wave(13)
        self.assertEqual((g.charge_count, g.elite_slots), (0, {}))
        for wave in (15, 20, 40, 60):
            g.dev_set_wave(wave - 1)
            self.assertGreater(g.charge_count, 0)
            regulars = sum(not ENEMY_KINDS[kind].boss for kind in g.wave_queue)
            share = {15: 0.12, 20: 0.145, 40: 0.245, 60: 0.25}[wave]
            self.assertEqual(len(g.elite_slots), round(regulars * share))
            self.assertFalse(g.giant_slots.intersection(g.elite_slots))
            slots = set(g.elite_slots).union(range(g.charge_start, g.wave_total))
            self.assertFalse(any(ENEMY_KINDS[g.wave_queue[slot]].boss for slot in slots))
        g.reset('hard')
        g.wave = len(g.waves) - 1
        g.queue_wave()
        self.assertEqual((g.charge_count, g.elite_slots), (0, {}))

    def test_charge_warns_for_three_seconds_then_floods_one_side(self):
        g = self.game
        g.dev_invincible = True
        g.spawned = g.charge_start
        g.charge_side = 1
        g.spawn_wait = 0
        g.update(0.01, 0, 0)
        self.assertTrue(g.charge_active)
        for _ in range(29):
            g.update(0.1, 0, 0)
        self.assertEqual(g.enemies, [])
        # The crowd limit must not turn the charge into a trickle.
        crowd = [g.new_regular_enemy(0, g.field[0] + 20, g.base[1]) for _ in range(80)]
        g.enemies = list(crowd)
        for _ in range(round((g.charge_count + 2) * 0.3 / 0.05)):
            g.update(0.05, 0, 0)
        self.assertEqual(g.spawned, g.wave_total)
        self.assertFalse(g.charge_active)
        chargers = [e for e in g.enemies if not any(e is c for c in crowd) and not e.is_milk_egg]
        self.assertGreaterEqual(len(chargers), g.charge_count)
        self.assertTrue(all(e.x > g.base[0] for e in chargers))

    def test_warning_sign_stays_inside_the_view(self):
        ui = Interface(Mock(), leaderboard=Mock())
        ui.game = self.game
        for camera_point in ((-9999, -9999), (9999, 9999)):
            ui.battle_camera = Mock()
            ui.battle_camera.to_screen.return_value = camera_point
            polygon = ui.canvas.polygon
            polygon.reset_mock()
            ui.draw_charge_warning()
            for call in polygon.call_args_list:
                for x, y in call.args[0]:
                    self.assertTrue(FIELD[0] <= x <= FIELD[0] + FIELD[2])
                    self.assertTrue(FIELD[1] <= y <= FIELD[1] + FIELD[3])
                    self.assertFalse(x < FIELD[0] + 148 and y < FIELD[1] + 117)

    def test_shield_blocks_five_separate_hits_and_a_volley_costs_one(self):
        g = self.game
        foe = self.elite('shield')
        for _ in range(late_waves.SHIELD_HITS):
            for _ in range(3):
                g.damage_enemy(foe, 9999, g.base)
            foe.shield_wait = 0
        self.assertEqual((foe.hp, foe.shield_hits), (foe.max_hp, 0))
        self.assertEqual(foe.shield_wait, 0)
        g.damage_enemy(foe, 10, g.base)
        self.assertEqual(foe.hp, foe.max_hp - 10)

    def test_swift_sprints_and_frenzy_wakes_at_half_health(self):
        g = self.game
        kind = ENEMY_KINDS[0]
        foe = self.elite('swift')
        g.move_enemies(0.01)
        plain = g.new_regular_enemy(0, 0, 0)
        speed = g.enemy_speed(plain, kind)
        self.assertAlmostEqual(g.enemy_speed(foe, kind), speed * 2)
        foe = self.elite('frenzy')
        self.assertAlmostEqual(g.enemy_speed(foe, kind), speed)
        self.assertEqual(g.scaled_enemy_damage(100, foe), g.scaled_enemy_damage(100, plain))
        foe.hp = foe.max_hp // 2
        self.assertAlmostEqual(g.enemy_speed(foe, kind), speed * 1.5)
        self.assertEqual(g.scaled_enemy_damage(100, foe), g.scaled_enemy_damage(140, plain))

    def test_elite_drops_double_loot_and_its_eggs_are_ordinary(self):
        g = self.game
        mouse = self.elite('shield', NAIMOUSE_KIND)
        g.lay_milk_eggs(mouse, 1, 0, g.enemy_speed(mouse, ENEMY_KINDS[NAIMOUSE_KIND]) * 3.01)
        egg = g.enemies[-1]
        self.assertTrue(egg.is_milk_egg)
        self.assertIsNone(egg.elite)
        g.enemies = [mouse]
        mouse.hp = 0
        g.remove_defeated()
        self.assertEqual([drop.energy for drop in g.drops], [False] * 2 + [True] * 4)

    def test_regulars_compound_every_wave_after_ten(self):
        for wave in (11, 25, 60):
            self.assertAlmostEqual(endless.enemy_hp_scale(wave - 1) / endless.enemy_hp_scale(wave - 2), 1.05)
            self.assertAlmostEqual(endless.enemy_damage_scale(wave - 1) / endless.enemy_damage_scale(wave - 2), 1.015)
        self.assertEqual(endless.enemy_hp_scale(9), 1 + 0.069 * 9 + 0.0014 * 9 ** 2)

    def test_speed_steps_every_ten_waves_up_to_a_ceiling(self):
        speed = endless.enemy_speed_scale
        base = speed(9)
        for wave, steps in ((10, 0), (11, 1), (20, 1), (21, 2), (30, 2), (51, 5), (60, 5), (500, 5)):
            self.assertAlmostEqual(speed(wave - 1), base * (1 + 0.08 * steps))

    def test_boss_health_and_damage_grow_but_speed_keeps_its_curve(self):
        g = self.game
        g.dev_set_wave(59)
        g.spawn_endless_boss()
        boss = g.enemies[-1]
        kind = ENEMY_KINDS[boss.kind]
        plain = g.new_regular_enemy(0, 0, 0)
        self.assertEqual(g.scaled_enemy_damage(100, boss), g.scaled_enemy_damage(100, plain))
        self.assertEqual(g.scaled_enemy_damage(100), g.scaled_enemy_damage(100, plain))
        self.assertAlmostEqual(endless.boss_hp(59, 0) / endless.boss_hp(58, 0), 1.055, places=3)
        self.assertEqual(endless.boss_hp(9, 0), round(480 + 33 * 9 + 1.05 * 81))
        self.assertAlmostEqual(g.enemy_speed(boss, kind), kind.speed * (1 + 0.66 * 59 / 81) * 1.75)

    def test_vending_machine_health_follows_the_waves_in_endless(self):
        g = self.game
        kind = next(i for i, defense in enumerate(DEFENSES) if defense.mode == 'vending')
        base = DEFENSES[kind].durability
        g.dev_set_wave(9)
        g.phase, g.parts = 'prepare', 99
        g.build(kind)
        tower = g.towers[g.selected_pad]
        self.assertEqual((tower.hp, tower.max_hp), (base, base))
        tower.hp = base // 2
        g.advance_wave()
        self.assertEqual(g.wave, 10)
        self.assertEqual((tower.hp, tower.max_hp), (round(base // 2 * 31 / base), 31))
        g.dev_set_wave(39)
        self.assertEqual(tower.max_hp, round(base * 1.02 ** 30))
        self.assertAlmostEqual(tower.hp / tower.max_hp, 0.5, delta=0.02)
        g.reset('hard')
        self.assertEqual(g.build_hp(DEFENSES[kind]), base)


if __name__ == '__main__':
    unittest.main()

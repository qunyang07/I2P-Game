import unittest
from unittest.mock import Mock

from i2p_game import endless, wave_events
from i2p_game.config import BOSS_KIND, ENEMY_KINDS
from i2p_game.game import Game


class WaveEventTests(unittest.TestCase):
    def setUp(self):
        self.game = Game()
        self.game.reset(mode='endless')
        self.game.advance_wave()
        self.assertIsNone(self.game.event)
        self.game.dev_set_wave(13)
        self.game.finish_endless_wave()

    def start(self, event):
        self.game.next_event = event
        self.game.advance_wave()
        self.assertEqual(self.game.event, event)
        self.assertIsNone(self.game.next_event)

    def test_forecast(self):
        rng = Mock()
        rng.random.return_value = 0.05
        self.assertEqual(wave_events.forecast(rng, 2, None), 'night')
        self.assertIsNone(wave_events.forecast(rng, 3, 'night'))
        rng.random.return_value = 0.25
        rng.choice.side_effect = lambda choices: choices
        self.assertCountEqual(wave_events.forecast(rng, 10, 'fog'), ['bears', 'rain', 'festival'])
        self.assertIn('mutation', wave_events.forecast(rng, 11, None))
        rng.random.return_value = 0.8
        self.assertIsNone(wave_events.forecast(rng, 11, None))

    def test_bear_direction_and_boss(self):
        g = self.game
        g.bear_side = 1
        self.start('bears')
        self.assertEqual(g.rush_count, 8)
        for _ in range(g.rush_count):
            g.spawn_enemy()
            bear = g.enemies[-1]
            self.assertEqual(bear.kind, 1)
            self.assertFalse(bear.giant)
            self.assertGreater(bear.x, g.base[0])
            self.assertEqual(bear.y, g.base[1])
        self.assertIn(BOSS_KIND, g.wave_queue)
        self.assertTrue(all(i >= g.rush_count for i in g.giant_slots))

    def test_mutation(self):
        self.start('mutation')
        g = self.game
        self.assertEqual(len(g.giant_slots), 2 * len(endless.giant_slots(g.wave, g.wave_queue, g.rng)))
        self.assertTrue(all(not ENEMY_KINDS[g.wave_queue[i]].boss for i in g.giant_slots))
        enemy = g.new_regular_enemy(0, 0, 0)
        self.assertEqual(enemy.hp, round(ENEMY_KINDS[0].hp * endless.enemy_hp_scale(g.wave) * 1.2))
        self.assertEqual(g.scaled_enemy_damage(100, enemy), round(100 * endless.enemy_damage_scale(g.wave) * 1.15))

    def test_fog(self):
        self.start('fog')
        g = self.game
        g.player_x, g.player_y = g.base[0] + 400, g.base[1]
        enemy = g.new_regular_enemy(0, *g.base)
        self.assertTrue(wave_events.visible(g, enemy))
        enemy.x += 160
        self.assertFalse(wave_events.visible(g, enemy))
        enemy.x += 30
        self.assertTrue(wave_events.visible(g, enemy))
        g.spawn_endless_boss()
        self.assertTrue(wave_events.visible(g, g.enemies[-1]))

    def test_rain(self):
        self.start('rain')
        g = self.game
        g.player_x, g.player_y = g.base[0] + 200, g.base[1]
        x = g.player_x
        g.move_player(1, 0, 0.1)
        self.assertAlmostEqual(g.player_x - x, g.player_speed * 0.085)
        enemy = g.new_regular_enemy(0, 0, 0)
        speed = g.enemy_speed(enemy, ENEMY_KINDS[0])
        g.finish_endless_wave()
        self.assertAlmostEqual(speed, 0.8 * g.enemy_speed(enemy, ENEMY_KINDS[0]))

    def test_festival_and_reset(self):
        g = self.game
        parts, energy, hp = g.parts, g.energy, g.base_hp
        self.start('festival')
        g.advance_wave()
        self.assertEqual((g.parts, g.energy), (parts + 8, energy + 4))
        g.damage_base(10, g.base, g.base)
        self.assertEqual(g.base_hp, hp - 7)
        g.finish_endless_wave()
        self.assertIsNone(g.event)
        g.damage_base(10, g.base, g.base)
        self.assertEqual(g.base_hp, hp - 17)
        g.reset('hard')
        self.assertIsNone(g.next_event)
        self.assertIsNone(g.event)

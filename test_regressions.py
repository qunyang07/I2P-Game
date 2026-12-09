"""Regression checks for targeting, multishot and developer wave resets."""

import unittest
from math import cos, radians, sin

from i2p_game.config import DEFENSES, ENEMY_KINDS
from i2p_game.endless_upgrades import projectile_volley
from i2p_game.game import Game
from i2p_game.models import Enemy, Tower


class GameplayRegressionTests(unittest.TestCase):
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

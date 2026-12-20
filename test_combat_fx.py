"""Projectile silhouettes and trails for the defender's larger bolts."""

import unittest
from unittest.mock import Mock

from i2p_game.combat_fx import CombatEffects
from i2p_game.models import Projectile


class ProjectileTests(unittest.TestCase):
    def test_bolt_body_matches_hit_radius_in_every_direction(self):
        for radius in (7, 17, 37, 67):
            for vx, vy in ((600, 0), (0, -600), (-360, 480)):
                canvas = Mock()
                shot = Projectile(100, 150, vx, vy, 10, 0, 0, radius, artwork=None)
                CombatEffects(canvas).projectile(shot)
                canvas.polygon.assert_called_once()
                rim = canvas.polygon.call_args.args[0]
                self.assertTrue(canvas.polygon.call_args.kwargs['occludes_numbers'])
                for x, y in rim:
                    self.assertAlmostEqual((x - 100)**2 + (y - 150)**2, radius**2)

    def test_tail_grows_with_radius_and_stays_behind_shot(self):
        last_width = 0
        for radius in (7, 17, 37, 67):
            canvas = Mock()
            shot = Projectile(100, 150, 600, 0, 10, 0, 0, radius, artwork=None, traveled=200)
            CombatEffects(canvas).projectile(shot)
            left, tip, right = canvas.polygon.call_args_list[0].args[0]
            self.assertLess(tip[0], 100 - radius)
            self.assertGreaterEqual(tip[0], 100 - shot.traveled)
            self.assertGreater(left[1] - right[1], last_width)
            last_width = left[1] - right[1]

    def test_other_projectile_styles_keep_their_art(self):
        canvas = Mock()
        fx = CombatEffects(canvas)
        fx.projectile(Projectile(10, 20, 1, 0, 5, 2, 15))
        canvas.sprite.assert_called_once_with('egg', 10, 30)
        fx.projectile(Projectile(10, 20, 1, 0, 5, 0, 0, artwork=None, target_type='base'))
        self.assertEqual(len(canvas.polygon.call_args_list[0].args[0]), 4)
        canvas.circle.assert_not_called()

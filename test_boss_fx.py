"""Headless checks for Tung Tung Tung's pixel effects."""
import unittest
from unittest.mock import Mock

from i2p_game.boss_attacks import (
    CRACK_FADE, CRACK_TRAVEL, CRACK_WARNING, crack_span, make_crack_wave,
)
from i2p_game.boss_fx import club_strength, draw_club_trail, draw_crack_wave, draw_orbit_egg


class BossEffectTests(unittest.TestCase):
    def test_orbit_trail_stops_while_stunned(self):
        canvas = Mock()
        draw_orbit_egg(canvas, 160, 120, 0, dormant=True)
        canvas.pixel_effect.assert_not_called()
        canvas.sprite.assert_called_once_with('egg', 160, 130)
        draw_orbit_egg(canvas, 160, 120, 0)
        layer = canvas.pixel_effect.call_args.args[0]
        self.assertTrue(layer.get_at((33, 25)).a)
        self.assertFalse(layer.get_at((33, 55)).a)

    def test_downstroke_follows_mirrored_grip(self):
        wave = make_crack_wave((0, 0), (160, 0))
        self.assertEqual(club_strength(wave), 0)
        wave.age = CRACK_WARNING
        for right in (True, False):
            draw = Mock()
            draw_club_trail(draw, 100, 140, right, wave.club_angle, club_strength(wave))
            layer, left, top, _, _ = draw.pixel_effect.call_args.args
            x, y = layer.get_bounding_rect().center
            self.assertEqual(left + 2*x > 100, right)
            self.assertLess(top + 2*y, 140)
        wave.age += 0.2
        self.assertEqual(club_strength(wave), 0)

    def test_fissure_hot_section_follows_collision(self):
        draw = Mock()
        wave = make_crack_wave((300, 400), (470, 400))
        for age in (0.3, CRACK_WARNING + 0.7*CRACK_TRAVEL):
            wave.age = age
            draw_crack_wave(draw, wave)
            layer, x, y, _, _ = draw.pixel_effect.call_args.args
            for path in wave.paths:
                def color(t):
                    px, py = crack_span(path, 0, t)[-1]
                    return layer.get_at((round((px-x)/2), round((py-y)/2)))
                self.assertGreater(color(0.6).a, 0)
                if age > CRACK_WARNING:
                    self.assertGreater(color(0.6).g, 150)
                    self.assertLess(color(0.2).g, 100)
                    self.assertLess(color(0.92).g, 150)
        draw.reset_mock()
        wave.age = CRACK_WARNING + CRACK_TRAVEL + CRACK_FADE + 0.01
        draw_crack_wave(draw, wave)
        draw.pixel_effect.assert_not_called()

"""Checks for the traffic light and Steak's attack pulses."""

import unittest
from unittest.mock import Mock

import pygame

from i2p_game import signal_wave
from i2p_game.config import BOSS_KIND, DEFENSES, SHARK_BOSS_KIND
from i2p_game.endless_upgrades import tower_reach
from i2p_game.endless_view import Camera, WorldCanvas
from i2p_game.game import Game
from i2p_game.interface import Interface
from i2p_game.models import Enemy, Tower


class SignalWaveTests(unittest.TestCase):
    def test_bark_pulse_is_circular_white_and_fades_at_full_reach(self):
        viewport = (0, 0, 480, 480)
        widths = []
        for t in (0.1, 0.3, 0.55):
            frame, (x, y) = signal_wave.signal_frame(240, 240, 140, t, viewport, shockwave=True)
            self.assertEqual(frame.get_at((240 - x, 240 - y)).a, 0)
            crest = frame.get_bounding_rect(min_alpha=220)
            self.assertEqual(crest.width, crest.height)
            widths.append(crest.width)
        self.assertLess(widths[0], widths[1])
        self.assertLess(widths[1], widths[2])
        self.assertEqual(widths[2], 280)
        edge = (240 - x + 139, 240 - y)
        self.assertEqual(frame.get_at(edge)[:3], (255, 255, 255))
        fading, _ = signal_wave.signal_frame(240, 240, 140, 0.8, viewport, shockwave=True)
        self.assertLess(fading.get_at(edge).a, frame.get_at(edge).a)
        self.assertIsNone(signal_wave.signal_frame(240, 240, 140, 1, viewport, shockwave=True))

    def test_one_bark_wave_per_attack_and_none_in_preparation(self):
        dog = next(i for i, d in enumerate(DEFENSES) if d.mode == 'dog')
        for mode, level in (('standard', 1), ('endless', 6)):
            with self.subTest(mode=mode):
                canvas = Mock()
                ui = Interface(canvas, leaderboard=Mock())
                game = ui.game
                game.reset(mode=mode)
                game.phase = 'combat'
                game.towers[0] = Tower(dog, upgrade_level=level)
                x, y = game.pads[0]
                game.enemies = [Enemy(0, x + dx, y, 200, 200) for dx in (-40, 40)]
                game.attack(0)
                ui.draw_field()
                reach = tower_reach(DEFENSES[dog], level, mode == 'endless')
                canvas.signal_wave.assert_called_once_with(x, y, reach, 0, shockwave=True)
                canvas.signal_wave.reset_mock()
                game.phase = 'prepare'
                ui.draw_field()
                canvas.signal_wave.assert_not_called()

    def test_lone_boss_triggers_light_at_hitbox_edge(self):
        light = next(i for i, d in enumerate(DEFENSES) if d.mode == 'stun')
        for mode in ('standard', 'endless'):
            for kind in (BOSS_KIND, SHARK_BOSS_KIND):
                with self.subTest(mode=mode, kind=kind):
                    game = Game()
                    game.reset(mode=mode)
                    game.phase = 'combat'
                    game.towers[0] = Tower(light)
                    if mode == 'endless':
                        game.spawn_endless_boss(kind)
                    else:
                        game.spawn_boss(kind)
                    boss = game.enemies[0]
                    x, y = game.pads[0]
                    boss.x, boss.y = x + DEFENSES[light].reach + boss.radius + 1, y
                    game.attack(0)
                    self.assertEqual(game.towers[0].wait, 0)
                    boss.x -= 1
                    game.attack(0)
                    self.assertGreater(boss.stunned, 0)
                    self.assertEqual(boss.control_count, 1)
                    game.move_enemies(0.05)
                    self.assertEqual((boss.x, boss.y), (x + DEFENSES[light].reach + boss.radius, y))

    def test_upgrade_changes_reach_without_delaying_or_repeating_the_stun(self):
        for mode, level in (('standard', 1), ('endless', 6)):
            with self.subTest(mode=mode):
                game = Game()
                game.reset(mode=mode)
                game.phase = 'combat'
                index = next(i for i, d in enumerate(DEFENSES) if d.mode == 'stun')
                game.towers[0] = Tower(index, upgrade_level=level)
                reach = tower_reach(DEFENSES[index], level, mode == 'endless')
                x, y = game.pads[0]
                near = Enemy(0, x + reach, y, 100, 100)
                far = Enemy(0, x + reach + 1, y, 100, 100)
                game.enemies = [near, far]
                game.attack(0)
                wave, = (fx for fx in game.attack_effects if fx.style == 'stop_wave')
                self.assertEqual((wave.origin, wave.radius), ((x, y), reach))
                self.assertGreater(near.stunned, 0)
                self.assertEqual(far.stunned, 0)
                game.update_attack_animation(signal_wave.DURATION)
                self.assertNotIn(wave, game.attack_effects)
                self.assertEqual((near.control_count, near.hp), (1, 100))

    def test_translucent_band_moves_out_and_clears_the_centre(self):
        viewport = (0, 0, 600, 600)
        widths = []
        for t in (0.35, 0.55, 0.71):
            frame, (left, top) = signal_wave.signal_frame(300, 300, 220, t, viewport)
            self.assertEqual(frame.get_at((300 - left, 300 - top)).a, 0)
            self.assertEqual(pygame.mask.from_surface(frame, 254).count(), 0)
            widths.append(frame.get_bounding_rect(min_alpha=100).width)
        self.assertLess(widths[0], widths[1])
        self.assertLess(widths[1], widths[2])
        self.assertIsNone(signal_wave.signal_frame(300, 300, 220, 1, viewport))

    def test_wave_uses_camera_coordinates_and_clips_large_upgrades(self):
        canvas = Mock()
        camera = Camera((20, 108, 812, 555), (100, 150, 812, 555))
        WorldCanvas(canvas, camera).signal_wave(200, 350, 220, 0.5)
        canvas.signal_wave.assert_called_once_with(120, 308, 220, 0.5)
        viewport = (20, 108, 812, 555)
        image, pos = signal_wave.signal_frame(0, 110, 1050, 0.5, viewport)
        self.assertTrue(pygame.Rect(viewport).contains(image.get_rect(topleft=pos)))
        self.assertIsNone(signal_wave.signal_frame(-500, 110, 220, 0.5, viewport))


if __name__ == '__main__':
    unittest.main()

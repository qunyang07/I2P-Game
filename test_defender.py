"""Regression coverage for the defender's stance and auditorium collision."""

from math import dist, hypot
import unittest
from unittest.mock import Mock

import pygame

from i2p_game.artwork import ARTWORK_FILES, SPRITE_SOURCE_BOXES
from i2p_game.config import BASE_RADIUS, PLAYER_MELEE_FLASH_DURATION, PLAYER_RADIUS
from i2p_game.game import Game
from i2p_game.interface import Interface


class DefenderTests(unittest.TestCase):
    def test_melee_asset_has_real_transparency(self):
        image = pygame.image.load(str(ARTWORK_FILES['defender_melee']))
        self.assertTrue(image.get_masks()[3])
        self.assertEqual(image.get_at((0, 0)).a, 0)
        self.assertEqual(image.get_at((image.get_width() // 2, image.get_height() * 9 // 10)).a, 0)
        left, top, right, bottom = SPRITE_SOURCE_BOXES['defender_melee']
        crop = pygame.Rect(left, top, right - left, bottom - top)
        self.assertTrue(crop.contains(image.get_bounding_rect(16)))
        self.assertGreater(image.get_at(crop.center).a, 250)

    def test_melee_pose_only_during_melee(self):
        canvas = Mock(chinese=True)
        canvas.defender_sprite.return_value = 200
        ui = Interface(canvas)
        ui.start()
        game = ui.game
        game.fire_player(game.base)
        ui.draw_defender()
        self.assertFalse(canvas.defender_sprite.call_args.kwargs['melee'])
        game.move_player(1, 0, 0.02)
        self.assertTrue(game.manual_attack())
        ui.draw_defender()
        args, style = canvas.defender_sprite.call_args
        self.assertTrue(style['melee'])
        self.assertIsNone(args[2])
        self.assertTrue(args[3])
        game.update(PLAYER_MELEE_FLASH_DURATION + 0.01, 0, 0)
        ui.draw_defender()
        self.assertFalse(canvas.defender_sprite.call_args.kwargs['melee'])

    def test_spawn_and_direct_approach_in_all_modes(self):
        game = Game()
        radius = BASE_RADIUS + PLAYER_RADIUS
        for mode, difficulty in (('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')):
            with self.subTest(mode=mode, difficulty=difficulty):
                game.reset(difficulty, mode=mode)
                x, y = game.base
                self.assertGreater(dist(game.base, (game.player_x, game.player_y)), radius)
                for _ in range(20):
                    game.update(0.05, 0, -1, time_scale=2)
                self.assertAlmostEqual(game.player_y, y + radius)
                self.assertFalse(game.player_walking)
                game.move_player(0, 1, 0.05)
                self.assertGreater(game.player_y, y + radius)

    def test_oblique_approach_slides_instead_of_sticking(self):
        game = Game()
        x, y = game.base
        radius = BASE_RADIUS + PLAYER_RADIUS
        game.player_x, game.player_y = x, y + radius
        for _ in range(20):
            game.move_player(1, -1, 0.05)
            self.assertGreaterEqual(dist(game.base, (game.player_x, game.player_y)), radius - 1e-6)
        self.assertGreater(game.player_x, x + radius)
        self.assertLess(game.player_y, y)

    def test_long_steps_cannot_tunnel_through_auditorium(self):
        game = Game()
        x, y = game.base
        for dx, dy in ((1, 0), (0, -1), (-1, -1), (1, 1)):
            game.player_x, game.player_y = x - 110 * dx, y - 110 * dy
            game.move_player(dx, dy, 2)
            factor = (BASE_RADIUS + PLAYER_RADIUS) / hypot(dx, dy)
            self.assertAlmostEqual(game.player_x, x - dx * factor)
            self.assertAlmostEqual(game.player_y, y - dy * factor)

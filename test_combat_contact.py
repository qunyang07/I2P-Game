"""Regression cases for combat at contact distance."""
import unittest

from i2p_game.game import Game
from i2p_game.models import Enemy


class CombatContactTests(unittest.TestCase):
    def setUp(self):
        self.game = Game()
        self.game.reset()

    def test_diagonal_chase_reaches_attack_range(self):
        game = self.game
        game.player_x, game.player_y = 300, 300
        game.enemies = [Enemy(3, 202, 250, 72, 72)]
        hp = game.player_hp
        for _ in range(180):
            game.move_enemies(1 / 60)
        self.assertLess(game.player_hp, hp)

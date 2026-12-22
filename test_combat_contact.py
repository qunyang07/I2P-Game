"""Regression cases for combat at contact distance."""
import unittest

from i2p_game.config import DEFENSES
from i2p_game.game import Game
from i2p_game.models import Enemy, Projectile, Tower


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

    def test_lethal_bark_does_not_move_drop_origin(self):
        game = self.game
        game.attack_wait = 1
        dog = next(i for i, defense in enumerate(DEFENSES) if defense.mode == 'dog')
        game.towers[0] = Tower(dog)
        x, y = game.pads[0]
        enemy = Enemy(0, x + 10, y, 1, 64)
        game.enemies = [enemy]
        game.attack(0.01)
        self.assertLessEqual(enemy.hp, 0)
        self.assertEqual((enemy.x, enemy.y), (x + 10, y))

    def test_stationary_volley_resolves_once(self):
        game = self.game
        enemy = Enemy(0, 300, 300, 1, 64)
        game.enemies = [enemy]
        game.projectiles = [Projectile(300, 300, 0, 0, 10, 0, 0) for _ in range(2)]
        game.update_projectiles(0.01)
        self.assertLessEqual(enemy.hp, 0)
        self.assertFalse(game.projectiles)

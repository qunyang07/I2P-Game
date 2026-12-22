"""Regression checks for enemy hit visuals and their separation from combat rules."""

import unittest

import pygame

from i2p_game.canvas import _hit_sprite
from i2p_game.combat_fx import hit_feedback
from i2p_game.config import DEFENSES, NAIMOUSE_KIND
from i2p_game.game import Game
from i2p_game.models import AttackPose, Enemy, Projectile, Tower


class HitFeedbackTests(unittest.TestCase):
    def test_melee_recoils_only_hit_sprites_and_preserves_attack_pose(self):
        for mode, difficulty in (('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')):
            with self.subTest(mode=mode, difficulty=difficulty):
                game = Game()
                game.reset(difficulty, mode=mode)
                game.phase = 'combat'
                x, y = game.player_x, game.player_y
                attack = AttackPose(dx=-5)
                near = Enemy(0, x + 50, y, 100, 100, attack_pose=attack)
                far = Enemy(0, x - 150, y, 100, 100)
                game.enemies = [near, far]
                game.manual_attack()
                self.assertEqual(near.hp, 100 - game.damage - 16)
                self.assertEqual((near.x, near.y, near.control_count), (x + 50, y, 0))
                self.assertIs(near.attack_pose, attack)
                self.assertIsNone(far.hit_pose)
                dx, _, flash = hit_feedback(near.hit_pose)
                self.assertGreater(dx, 0)
                self.assertGreater(flash, 0)
                game.update_attack_animation(0.08)
                self.assertLess(hit_feedback(near.hit_pose)[2], flash)
                game.update_attack_animation(0.12)
                self.assertIsNone(near.hit_pose)
                self.assertEqual(hit_feedback(near.hit_pose), (0, 0, 0))

    def test_projectile_and_splash_hit_independently_without_stacking_flashes(self):
        game = Game()
        game.reset()
        direct = Enemy(0, 300, 200, 80, 80, giant=True)
        # Splash is centered at first contact with the giant's right edge.
        egg = Enemy(NAIMOUSE_KIND, 329, 232, 30, 30, hatch_left=2)
        outside = Enemy(NAIMOUSE_KIND, 300, 232, 30, 30, hatch_left=2)
        game.enemies = [direct, egg, outside]
        for shot in range(2):
            game.projectiles.append(Projectile(360, 200, -600, 0, 20, 10, 38))
            game.update_projectiles(0.1)
            if shot == 0:
                self.assertLess(hit_feedback(direct.hit_pose)[0], 0)
                self.assertGreater(hit_feedback(egg.hit_pose)[1], 0)
            game.update_attack_animation(0.1)
        self.assertEqual((direct.hp, egg.hp), (40, 10))
        self.assertEqual(outside.hp, 30)
        self.assertIsNone(outside.hit_pose)
        self.assertEqual(len(game.damage_numbers), 4)
        self.assertIsNone(direct.hit_pose)
        self.assertIsNone(egg.hit_pose)

    def test_stun_alone_does_not_flash_but_orbit_damage_does(self):
        game = Game()
        game.reset(mode='endless')
        game.advance_wave()
        game.player_x, game.player_y = game.pads[0]
        game.player_orbit_count = 1
        enemy = Enemy(0, *game.player_orbit_positions()[0], 100, 100)
        game.enemies = [enemy]
        game.towers[0] = Tower(next(i for i, defense in enumerate(DEFENSES) if defense.mode == 'stun'))
        game.attack(0)
        self.assertGreater(enemy.stunned, 0)
        self.assertIsNone(enemy.hit_pose)
        game.update_player_orbit(0)
        self.assertIsNotNone(enemy.hit_pose)
        self.assertEqual(enemy.control_count, 1)

    def test_lethal_hit_leaves_one_short_burst_after_removal(self):
        game = Game()
        game.reset()
        enemy = Enemy(0, game.player_x + 30, game.player_y, 1, 64)
        game.enemies = [enemy]
        game.manual_attack()
        game.remove_defeated()
        self.assertEqual((game.enemies, game.kills), ([], 1))
        self.assertEqual([n.amount for n in game.damage_numbers], [1])
        self.assertEqual(sum(fx.style == 'defeat' for fx in game.attack_effects), 1)
        game.update_attack_animation(0.4)
        self.assertFalse(game.attack_effects)

    def test_flash_preserves_alpha_and_original_art(self):
        source = pygame.Surface((3, 1), pygame.SRCALPHA)
        for x, alpha in enumerate((0, 105, 255)):
            source.set_at((x, 0), (50, 80, 100, alpha))
        flashed = _hit_sprite(pygame, source, 218)
        for x, alpha in enumerate((0, 105, 255)):
            self.assertEqual(source.get_at((x, 0)), (50, 80, 100, alpha))
            self.assertEqual(flashed.get_at((x, 0)).a, alpha)
            self.assertGreaterEqual(flashed.get_at((x, 0)).r, 218)

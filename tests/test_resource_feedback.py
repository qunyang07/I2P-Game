"""Death particles and pickup feedback must follow actual combat events."""

import unittest
from unittest.mock import Mock

import pygame

from i2p_game.canvas import PygameCanvas
from i2p_game.combat_fx import CombatEffects
from i2p_game.config import DEFENSES, DROP_DESPAWN_AFTER, NAIMOUSE_KIND, SHARK_BOSS_KIND
from i2p_game.endless_upgrades import PERK_LEVEL
from i2p_game.game import Game, PICKUP_PULSE_DURATION
from i2p_game.models import Drop, Enemy, Tower
from i2p_game.resource_icons import draw_resource_icon


class ResourceFeedbackTests(unittest.TestCase):
    def test_cached_resource_icons_match_the_pixel_art(self):
        canvas = PygameCanvas.__new__(PygameCanvas)
        canvas.pg = pygame
        canvas.scale = 2
        fallback = Mock()
        fallback.rect.side_effect = canvas.rect
        for energy in (False, True):
            for scale in (1.0, 1.15, 1.7):
                with self.subTest(energy=energy, scale=scale):
                    original = pygame.Surface((100, 100))
                    original.fill('green')
                    canvas.screen = original.copy()
                    draw_resource_icon(fallback, 25, 25, energy=energy, scale=scale)
                    expected = canvas.screen
                    canvas.screen = original
                    draw_resource_icon(canvas, 25, 25, energy=energy, scale=scale)
                    self.assertEqual(pygame.image.tobytes(canvas.screen, 'RGB'),
                                     pygame.image.tobytes(expected, 'RGB'))

    def test_debris_varies_by_art_and_does_not_reroll_when_redrawn(self):
        game = Game()
        game.enemies = [Enemy(kind, 300, 250, 0, 100) for kind in (0, SHARK_BOSS_KIND)]
        game.remove_defeated()
        game.update_attack_animation(0.12)
        bear, shark = game.attack_effects
        canvas = Mock()
        fx = CombatEffects(canvas)

        def draw(effect):
            canvas.reset_mock()
            fx.draw(effect)
            return list(canvas.rect.call_args_list)

        chips = draw(bear)
        self.assertTrue(chips)
        self.assertEqual(chips, draw(bear))
        self.assertGreater(len(draw(shark)), len(chips))
        game.phase = 'prepare'
        game.update(0.4, 0, 0)
        self.assertFalse(game.attack_effects)

    def test_special_deaths_keep_their_own_effects(self):
        game = Game()
        game.enemies = [
            Enemy(0, 300, 250, 0, 100, giant=True),
            Enemy(NAIMOUSE_KIND, 400, 250, 0, 20, hatch_left=1),
            Enemy(NAIMOUSE_KIND, 500, 250, 0, 60, is_clone=True),
        ]
        game.remove_defeated()
        self.assertCountEqual([fx.style for fx in game.attack_effects],
                              ['giant_split', 'shell_break', 'defeat'])
        self.assertEqual([drop.energy for drop in game.drops], [False, True])
        self.assertFalse(game.pickup_pulses)

    def test_only_endless_enemies_drop_extra_energy(self):
        for mode, difficulty, parts, energy in (
            ('standard', 'normal', 1, 1), ('standard', 'hard', 2, 2), ('endless', 'normal', 1, 2),
        ):
            with self.subTest(mode=mode, difficulty=difficulty):
                game = Game()
                game.reset(difficulty, mode=mode)
                game.enemies = [Enemy(0, 300, 250, 0, 100)]
                game.remove_defeated()
                flags = [drop.energy for drop in game.drops]
                self.assertEqual((flags.count(False), flags.count(True)), (parts, energy))

    def test_multiple_pickups_share_one_pulse_per_type_and_expire_independently(self):
        game = Game()
        game.reset(mode='endless')
        start = game.parts, game.energy
        pos = game.player_x, game.player_y
        game.drops = [Drop(*pos) for _ in range(12)]
        game.update(0.01, 0, 0)
        self.assertEqual(game.pickup_pulses, {False: 1.0})
        game.drops = [Drop(*pos, energy=True) for _ in range(6)]
        game.update(PICKUP_PULSE_DURATION * 0.6, 0, 0)
        self.assertEqual((game.parts, game.energy), (start[0] + 12, start[1] + 6))
        self.assertEqual(len(game.pickup_pulses), 2)
        game.update(PICKUP_PULSE_DURATION * 0.6, 0, 0)
        self.assertEqual(set(game.pickup_pulses), {True})
        game.reset()
        self.assertFalse(game.pickup_pulses)

    def test_helper_only_pulses_on_arrival_and_expired_drops_do_not_pulse(self):
        game = Game()
        game.reset(mode='endless')
        dog = next(i for i, defense in enumerate(DEFENSES) if defense.mode == 'dog')
        game.towers[0] = Tower(dog, upgrade_level=PERK_LEVEL)
        x, y = game.pads[0]
        game.player_x, game.player_y = x + 300, y
        game.drops = [Drop(x, y, energy=True), Drop(x + 550, y, ground_age=DROP_DESPAWN_AFTER)]
        game.collect_drops(0.01)
        self.assertEqual(len(game.drops), 1)
        self.assertTrue(game.drops[0].attracted)
        self.assertFalse(game.pickup_pulses)
        game.collect_drops(1)
        self.assertEqual(game.pickup_pulses, {True: 1.0})
        game.update_attack_animation(PICKUP_PULSE_DURATION)
        self.assertFalse(game.pickup_pulses)

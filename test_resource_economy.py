import unittest

from i2p_game.config import DEFENSES
from i2p_game.game import Game


class ResourceEconomyTests(unittest.TestCase):
    def test_build_and_repair_without_energy(self):
        for kind, defense in enumerate(DEFENSES):
            game = Game()
            game.reset(mode='endless')
            game.parts, game.energy = defense.cost[0] + game.repair_cost, 0
            game.build(kind)
            self.assertEqual(game.towers[game.selected_pad].kind, kind)
            game.base_hp -= 10
            game.repair()
            self.assertEqual((game.parts, game.energy), (0, 0))

    def test_upgrade_cost_and_refund(self):
        game = Game()
        game.reset(mode='endless')
        game.parts, game.energy = 15, 4
        game.build(0)
        game.upgrade_tower()
        self.assertEqual((game.parts, game.energy), (9, 4))
        game.energy = 24
        for expected in [(7, 19), (4, 11), (0, 0)]:
            game.upgrade_tower()
            self.assertEqual((game.parts, game.energy), expected)
        self.assertEqual(game.demolition_refund(game.selected_pad), (7, 12))

    def test_reroll_once_per_level_even_with_banked_xp(self):
        for mode in ('standard', 'endless'):
            game = Game()
            game.reset(mode=mode)
            game.phase = 'combat'
            game.xp = 260
            game.offer_upgrades()
            original = game.upgrade_choices
            game.energy = 1
            self.assertFalse(game.reroll_upgrades())
            self.assertIs(game.upgrade_choices, original)
            self.assertEqual(game.energy, 1)
            game.energy = 5
            self.assertTrue(game.reroll_upgrades())
            self.assertFalse(any(card in original for card in game.upgrade_choices))
            self.assertFalse(game.reroll_upgrades())
            self.assertEqual((game.energy, game.xp, game.level), (3, 260, 1))
            game.choose_upgrade(0)
            self.assertTrue(game.reroll_upgrades())
            self.assertEqual(game.energy, 1)
            game.choose_upgrade(0)
            self.assertEqual(game.reroll_cost, 3)
            game.energy = 10
            self.assertFalse(game.reroll_upgrades())

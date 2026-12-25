import unittest

from i2p_game.config import BOSS_PHASE_COUNT, DEFENSES
from i2p_game.game import Game
from i2p_game.models import Drop, Enemy, Projectile, RunStats


class RunStatsTests(unittest.TestCase):
    def test_shields_and_overkill_do_not_inflate_damage(self):
        game = Game()
        enemy = Enemy(0, 300, 300, 50, 50, shield_hits=1)
        game.damage_enemy(enemy, 100, game.base, melee=True)
        self.assertEqual(game.stats.damage, {})
        enemy.shield_wait = 0
        game.damage_enemy(enemy, 30, game.base, melee=True)
        game.damage_enemy(enemy, 100, game.base)
        game.damage_enemy(enemy, 100, game.base)
        self.assertEqual(game.stats.damage, {'melee': 30, 'skill': 20})

    def test_projectiles_credit_direct_and_splash_damage(self):
        game = Game()
        game.enemies = [Enemy(0, x, 300, 100, 100) for x in (300, 330)]
        game.projectiles = [
            Projectile(300, 300, 50, 0, 34, 17, 40),
            Projectile(300, 300, 50, 0, 24, 0, 0, owner='player'),
            Projectile(300, 300, 50, 0, 12, 0, 0, owner='barrage'),
        ]
        game.update_projectiles(0.02)
        self.assertEqual(game.stats.damage, {'egg': 51, 'ranged': 24, 'skill': 12})

    def test_only_final_boss_health_bar_counts_as_a_kill(self):
        game = Game()
        for mode in ('standard', 'endless'):
            with self.subTest(mode=mode):
                game.reset(mode=mode)
                if mode == 'endless':
                    game.spawn_endless_boss()
                    game.spawn_endless_boss()
                else:
                    game.spawn_boss()
                count = len(game.enemies)
                for phase in range(BOSS_PHASE_COUNT):
                    for boss in game.enemies:
                        game.damage_enemy(boss, boss.hp, game.base)
                    game.advance_boss_phase()
                    game.remove_defeated()
                    expected = count if phase == BOSS_PHASE_COUNT - 1 else 0
                    self.assertEqual(game.stats.bosses, expected)
                    self.assertEqual(game.kills, expected)

    def test_pickups_building_repairs_and_reset(self):
        game = Game()
        game.reset(mode='endless')
        position = game.player_x, game.player_y
        game.drops = [Drop(*position), Drop(*position, energy=True), Drop(*position, snack=True)]
        game.collect_drops(0.1)
        game.build(0)
        game.build(0)
        game.upgrade_tower()
        game.demolish_tower(game.selected_pad)
        game.base_hp -= 1
        game.repair()
        game.repair()
        self.assertEqual(game.stats, RunStats(
            parts_collected=1, energy_collected=1, construction_parts=DEFENSES[0].cost[0] + 2,
            construction_energy=5, repairs=1,
        ))
        game.reset()
        self.assertEqual(game.stats, RunStats())

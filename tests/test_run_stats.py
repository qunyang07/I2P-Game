import unittest
from unittest.mock import Mock

from i2p_game.config import BOSS_KIND, BOSS_PHASE_COUNT, BOSS_WAVE, DEFENSES, SHARK_BOSS_KIND
from i2p_game.game import BOSS_DEATH_TIME, BOSS_NOTICE_TIME, Game
from i2p_game.interface import Interface
from i2p_game.models import Drop, Enemy, Projectile, RunStats
from i2p_game.scoring import MAX_SCORE, endless_score


class RunStatsTests(unittest.TestCase):
    def test_endless_score_rewards_progress_and_efficiency(self):
        stats = RunStats(damage={'melee': 800, 'ranged': 1200, 'egg': 900}, bosses=2)
        points = endless_score(10, 180, 70, stats)
        self.assertIs(type(points), int)
        self.assertEqual(endless_score(0, 0, 0, RunStats()), 0)
        self.assertGreater(endless_score(11, 180, 70, stats), points)
        self.assertGreater(endless_score(10, 120, 70, stats), points)
        self.assertLess(endless_score(10, 200, 70, stats), points)
        self.assertGreater(endless_score(10, 180, 71, stats), points)
        for field in ('player_damage_taken', 'tower_damage_taken', 'auditorium_damage_taken'):
            setattr(stats, field, 50)
            self.assertLess(endless_score(10, 180, 70, stats), points)
            setattr(stats, field, 0)
        for source in ('ranged', 'egg'):
            stats.damage[source] += 200
            self.assertGreater(endless_score(10, 180, 70, stats), points)
            stats.damage[source] -= 200
        self.assertGreater(endless_score(10, 10_000, 70, stats), endless_score(10, 20_000, 70, stats))
        self.assertEqual(endless_score(10_000, 0, 100_000, RunStats(
            damage={'ranged': 10_000_000, 'egg': 10_000_000}, bosses=1000,
        )), MAX_SCORE)

    def test_damage_taken_counts_hp_removed_from_each_target(self):
        game = Game()
        game.reset(mode='endless')
        game.parts = 100
        game.build(1)
        tower_hp = game.towers[0].hp
        point = game.base
        game.damage_wall(0, tower_hp + 50, point)
        game.hurt_player(10)
        game.hurt_player(10)  # Blocked by the hit cooldown.
        game.base_hp = 4
        game.damage_base(50, point, point)
        self.assertEqual(game.stats.tower_damage_taken, tower_hp)
        self.assertEqual(game.stats.player_damage_taken, 10)
        self.assertEqual(game.stats.auditorium_damage_taken, 4)

    def test_practice_boss_preserves_scheduled_bosses_and_victory(self):
        for difficulty in ('normal', 'hard'):
            with self.subTest(difficulty=difficulty):
                game = Game()
                game.reset(difficulty)
                self.assertTrue(game.dev_place_enemy(BOSS_KIND, 300, 300))
                self.finish_boss(game)
                while game.wave < BOSS_WAVE:
                    game.spawned = game.wave_total
                    game.resolve_wave()
                    game.advance_wave()
                game.spawned = game.wave_total
                game.resolve_wave()
                self.assertTrue(game.boss_preparation)
                self.assertEqual(game.standard_cleared, BOSS_WAVE)
                self.assertTrue(game.dev_place_enemy(SHARK_BOSS_KIND, 300, 300))
                self.assertEqual(game.phase, 'combat')
                self.finish_boss(game)
                self.assertEqual(game.phase, 'prepare')
                self.assertTrue(game.boss_preparation)
                game.advance_wave()
                self.assertEqual([boss.kind for boss in game.enemies], [BOSS_KIND])
                self.finish_boss(game)
                if difficulty == 'hard':
                    self.assertTrue(game.relics.choose(game, 0))
                    while game.wave < len(game.waves) - 1:
                        game.advance_wave()
                        game.spawned = game.wave_total
                        game.resolve_wave()
                    self.assertTrue(game.boss_preparation)
                    game.advance_wave()
                    self.assertEqual([boss.kind for boss in game.enemies], [SHARK_BOSS_KIND])
                    self.finish_boss(game)
                self.assertEqual(game.phase, 'win')
                self.assertEqual(game.standard_cleared, len(game.waves))

    @staticmethod
    def finish_boss(game):
        game.spawn_wait = 100
        for stage in range(BOSS_PHASE_COUNT):
            game.enemies[0].hp = 0
            game.update(BOSS_NOTICE_TIME if stage else 0.01, 0, 0)
        game.xp = 0
        game.update(BOSS_DEATH_TIME, 0, 0)
        game.xp = 0

    def test_cleared_wave_is_shown_if_a_stray_projectile_ends_preparation(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        game = ui.game
        game.reset()
        game.spawned = game.wave_total
        game.resolve_wave()
        game.advance_wave()
        game.spawned = game.wave_total
        x, y = game.base
        game.player_x, game.player_y = x - 205, y
        game.base_hp = 1
        game.enemies = [Enemy(2, x - 183, y, 1, 100)]
        game.update(0.05, 0, 0)
        self.assertEqual((game.phase, game.standard_cleared), ('prepare', 2))
        for _ in range(20):
            game.update(0.05, 0, 0)
        self.assertEqual(game.phase, 'loss')
        ui.draw_result(False)
        labels = [call.args[2] for call in ui.canvas.text.call_args_list]
        self.assertEqual(labels[labels.index('Waves cleared') + 1], '2')

    def test_loss_counts_simultaneous_kills_and_only_final_boss_phases(self):
        for mode in ('standard', 'endless'):
            for boss_phase in (0, BOSS_PHASE_COUNT - 1):
                with self.subTest(mode=mode, boss_phase=boss_phase):
                    game = Game()
                    game.reset(mode=mode)
                    if mode == 'endless':
                        game.advance_wave()
                        game.spawn_endless_boss()
                        game.boss_state(game.enemies[0]).phase = boss_phase
                    else:
                        game.spawn_boss()
                        game.boss_phase = boss_phase
                    boss = game.enemies[0]
                    boss.x, boss.y, boss.hp = 100, 300, 1
                    game.enemies.append(Enemy(0, 700, 300, 1, 1))
                    game.base_hp = 1
                    game.spawn_wait = 100
                    game.projectiles = [
                        Projectile(boss.x, boss.y, 0, 0, 1, 0, 0, owner='player'),
                        Projectile(700, 300, 0, 0, 1, 0, 0, owner='player'),
                        Projectile(*game.base, 0, 0, 1, 0, 0, target_type='base'),
                    ]
                    game.update(0.01, 0, 0)
                    self.assertEqual(game.phase, 'loss')
                    boss_kills = int(boss_phase == BOSS_PHASE_COUNT - 1)
                    self.assertEqual((game.kills, game.stats.bosses), (1 + boss_kills, boss_kills))
                    game.update(0.01, 0, 0)
                    self.assertEqual(game.kills, 1 + boss_kills)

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

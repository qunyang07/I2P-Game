"""Headless regression checks for game controls, menus and local score storage."""

from math import atan2, hypot, tau
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame

from i2p_game.artwork import TITLE_BACKGROUND
from i2p_game.config import BOSS_KIND, BOSS_PHASE_COUNT, FIELD, PLAYER_PROJECTILE_HIT_RADIUS
from i2p_game.endless_view import Camera
from i2p_game.game import BOSS_DEATH_TIME, BOSS_NOTICE_TIME
from i2p_game.interface import Interface, SCORE_NAME_BOUNDS
from i2p_game.launcher import make_sniper_reticle
from i2p_game.leaderboard import (
    LEADERBOARD_LIMIT, SCORE_NAME_LIMIT, Leaderboard, LeaderboardUnavailable,
)
from i2p_game.models import Button
from i2p_game.training import BULLET_DISTANCE, BULLET_WARNING, FAN_WARNING


class TitleBackgroundTests(unittest.TestCase):
    def test_title_keeps_sunset_background(self):
        self.assertEqual(TITLE_BACKGROUND.name, 'title_sunset.png')
        self.assertTrue(TITLE_BACKGROUND.is_file())
        ui = Interface(Mock(chinese=True))
        ui.draw()
        buttons = [(button.bounds, button.action) for button in ui.buttons]
        ui.canvas.title_background.assert_called_once_with()
        ui.canvas.title_background.reset_mock()
        ui.tick(12)
        ui.draw()
        ui.canvas.title_background.assert_called_once_with()
        self.assertEqual([(button.bounds, button.action) for button in ui.buttons], buttons)

    def test_difficulty_selection_and_return_keep_title_background(self):
        ui = Interface(Mock(chinese=False))
        ui.choose_difficulty()
        ui.draw()
        ui.canvas.title_background.assert_called_once_with()
        self.assertEqual([b.action for b in ui.buttons],
                         [ui.start, ui.start_hard, ui.back_to_mode_selection])
        ui.canvas.title_background.reset_mock()
        ui.start()
        ui.title()
        ui.draw()
        ui.canvas.title_background.assert_called_once_with()


class TrainingGroundTests(unittest.TestCase):
    def test_shooting_taps_bypass_cooldown_but_held_fire_does_not(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting')
        ui.drawn_phase = 'combat'
        aim = (425, 525)
        ui.click(*aim)
        ui.release_pointer(*aim)
        self.assertGreater(ui.game.attack_wait, 0)
        ui.click(*aim)
        self.assertEqual(len(ui.game.projectiles), 2)
        for _ in range(4):
            ui.tick(0.05)
        self.assertEqual(len(ui.game.projectiles), 2)
        for _ in range(7):
            ui.tick(0.05)
        self.assertEqual(len(ui.game.projectiles), 3)

    def test_main_menu_opens_training_and_restart_keeps_it_unranked(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.draw()
        ui.key_down('right')
        ui.key_up('right')
        ui.key_down('right')
        ui.key_up('right')
        ui.key_down('enter')
        ui.key_up('enter')
        self.assertTrue(ui.choosing_training)
        ui.draw()
        self.assertEqual([b.action for b in ui.buttons[:3]],
                         [ui.choose_shooting_difficulty, ui.choose_movement_difficulty, ui.start_training])
        for _ in range(2):
            ui.key_down('right')
            ui.key_up('right')
        ui.key_down('enter')
        self.assertTrue(ui.training)
        self.assertTrue(ui.developer_open)
        self.assertTrue(ui.game.dev_invincible)
        self.assertEqual((ui.game.parts, ui.game.energy), (100, 100))
        self.assertFalse(ui.can_record_score)

        ui.restart()
        self.assertTrue(ui.training)
        self.assertTrue(ui.developer_open)
        self.assertFalse(ui.can_record_score)
        ui.start_endless()
        self.assertFalse(ui.training)
        self.assertFalse(ui.game.dev_invincible)
        self.assertTrue(ui.can_record_score)

    def test_shooting_has_multiple_waves_fixed_player_and_results(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting')
        game = ui.game
        start = (game.player_x, game.player_y)
        targets = [(enemy.x, enemy.y) for enemy in game.enemies]
        ui.tick(0.05, {'w', 'a'})
        self.assertEqual((game.player_x, game.player_y), start)
        self.assertEqual([(enemy.x, enemy.y) for enemy in game.enemies], targets)
        for x, y in targets:
            self.assertTrue(game.fire_player((x, y)))
            for _ in range(20):
                ui.tick(0.05)
        self.assertEqual(ui.drill.wave, 2)
        while game.phase == 'combat':
            for enemy in game.enemies:
                enemy.hp = 0
            ui.tick(0.05)
        self.assertEqual(game.phase, 'score_entry')
        self.assertIsNone(ui.score_input_bounds)
        self.assertTrue(ui.drill.completed)
        self.assertFalse(ui.can_record_score)
        ui.close_score_entry()
        ui.tick(0.05)
        self.assertEqual(game.phase, 'training_result')

        ui.start_training('shooting', 2)
        target = game.enemies[0]
        x = target.x
        ui.tick(0.05)
        self.assertNotEqual(target.x, x)
        ui.drill.time_left = 0
        ui.tick(0.05)
        self.assertEqual(game.phase, 'training_result')
        self.assertFalse(ui.drill.completed)
        ui.restart()
        self.assertEqual((game.phase, ui.drill.wave, ui.drill.difficulty), ('combat', 1, 2))

    def test_movement_spawns_chargers_and_bullets_and_checks_health_and_timer(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        for level in range(3):
            ui.start_training('movement', level)
            game = ui.game
            ui.drill.chaser_wait = 0
            x = game.player_x
            ui.tick(0.05, {'d'})
            self.assertGreater(game.player_x, x)
            self.assertEqual(len(game.enemies), 1)
            ui.drill.barrage_wait = 0
            ui.tick(0.05)
            shot, = ui.drill.queued_shots
            self.assertIsNotNone(shot)
            self.assertFalse(game.projectiles)
            self.assertGreaterEqual(((shot.projectile.x - game.player_x) ** 2
                                     + (shot.projectile.y - game.player_y) ** 2) ** 0.5,
                                    BULLET_DISTANCE - 0.001)
            aim = shot.aim
            ui.drill.barrage_wait = 5
            ui.drill.chaser_wait = 5
            for _ in range(round(BULLET_WARNING[level] / 0.05) + 1):
                ui.tick(0.05, {'s'})
            self.assertEqual(len(game.projectiles), 1)
            self.assertEqual(game.projectiles[0].target_type, 'player')
            self.assertEqual(shot.aim, aim)
            self.assertFalse(ui.drill.queued_shots)
            self.assertIsNone(ui.endless_aim(550, 390))
            game.player_hp = 1
            game.hurt_wait = 0
            game.enemies.append(game.new_regular_enemy(1, game.player_x, game.player_y))
            ui.tick(0.05)
            self.assertEqual(game.phase, 'training_result')
            self.assertFalse(ui.drill.completed)
            ui.restart()
            self.assertEqual(ui.drill.difficulty, level)
            ui.drill.time_left = 0
            ui.tick(0.05)
            self.assertEqual(game.phase, 'score_entry')
            self.assertTrue(ui.drill.completed)
            ui.close_score_entry()
            ui.tick(0.05)
            self.assertEqual(game.phase, 'training_result')

    def test_movement_chaser_speed_scales_with_guard_speed(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        for player_speed in (120, 240, 360):
            for difficulty, expected in enumerate((0.48, 0.65, 0.80)):
                ui.start_training('movement', difficulty)
                game = ui.game
                game.player_speed = player_speed
                enemy = game.new_regular_enemy(1, game.player_x + 200, game.player_y)
                game.enemies.append(enemy)
                start_x = enemy.x
                ui.tick(0.05)
                self.assertAlmostEqual(start_x - enemy.x, player_speed * expected * 0.05)

    def test_shooting_target_types_spread_and_stay_in_the_visible_field(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting', 2)
        game, drill = ui.game, ui.drill
        left, top, width, height = ui.endless_camera().bounds
        self.assertEqual((width, height), FIELD[2:])
        ui.scroll_endless_zoom(-2)
        self.assertGreater(ui.endless_zoom_target, 0)
        self.assertEqual({path.enemy.kind for path in drill.target_paths}, {0})
        self.assertEqual({path.enemy.kind for path in drill.wandering_targets}, {1})
        self.assertGreater(max(enemy.x for enemy in game.enemies) - min(enemy.x for enemy in game.enemies),
                           width * 0.7)
        self.assertGreater(max(enemy.y for enemy in game.enemies) - min(enemy.y for enemy in game.enemies),
                           height * 0.68)
        initial = [(path.enemy.x, path.enemy.y) for path in drill.target_paths]
        ui.tick(0.05)
        for path, (x, y) in zip(drill.target_paths, initial):
            self.assertAlmostEqual(hypot(path.enemy.x - x, path.enemy.y - y), 150 * 0.05)
        game.rng.seed(11)
        speeds_seen = set()
        for _ in range(200):
            ui.tick(0.05)
            speeds_seen.update(path.speed for path in drill.wandering_targets)
            for enemy in game.enemies:
                self.assertTrue(left + enemy.radius <= enemy.x <= left + width - enemy.radius)
                self.assertTrue(top + enemy.radius <= enemy.y <= top + height - enemy.radius)
        self.assertEqual(speeds_seen, {0, 150, 240})

    def test_every_shooting_wave_spawns_a_small_bear_majority(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        for difficulty, waves in enumerate((5, 6, 8)):
            ui.start_training('shooting', difficulty)
            for _ in range(waves):
                enemies = ui.game.enemies
                self.assertGreater(sum(enemy.kind == 1 for enemy in enemies), len(enemies) / 2)
                for enemy in enemies:
                    enemy.hp = 0
                ui.tick(0.05)

    def test_aimed_barrage_can_miss_the_original_aim(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('movement')
        game = ui.game
        left, top, width, height = game.field
        game.rng.seed(9)
        for x, y in ((left + 16, top + 16), (left + width - 16, top + height - 16)):
            game.player_x, game.player_y = x, y
            aims = set()
            for _ in range(20):
                ui.drill.barrages = 0
                ui.drill.queued_shots.clear()
                ui.drill.spawn_barrage(game)
                shot, = ui.drill.queued_shots
                aims.add(shot.aim)
                self.assertGreaterEqual(((shot.projectile.x - x) ** 2 + (shot.projectile.y - y) ** 2) ** 0.5,
                                        BULLET_DISTANCE - 0.001)
                self.assertTrue(left <= shot.projectile.x < left + width)
                self.assertTrue(top <= shot.projectile.y < top + height)
            self.assertIn((x, y), aims)
            self.assertGreater(len(aims), 1)

    def test_movement_volley_spreads_and_burst_releases_in_sequence(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('movement', 2)
        game, drill = ui.game, ui.drill
        drill.barrage_wait = 10
        drill.chaser_wait = 10
        drill.barrages = 1
        drill.spawn_barrage(game)
        self.assertEqual(len({shot.aim for shot in drill.queued_shots}), 7)
        self.assertEqual(len({shot.delay for shot in drill.queued_shots}), 1)
        drill.queued_shots.clear()

        drill.barrages = 3
        drill.spawn_barrage(game)
        self.assertEqual(len({shot.aim for shot in drill.queued_shots}), 1)
        launched = []
        for _ in range(round((BULLET_WARNING[2] + 0.5) / 0.05)):
            before = len(game.projectiles)
            ui.tick(0.05)
            if len(game.projectiles) > before:
                launched.append(len(game.projectiles))
        self.assertEqual(launched, [1, 2, 3, 4, 5])

    def test_hard_dodge_refills_two_chasers_and_has_fog_and_fixed_lanes(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        barrage_counts = []
        for difficulty in (0, 2):
            ui.start_training('movement', difficulty)
            game, drill = ui.game, ui.drill
            game.rng.seed(20)
            game.dev_invincible = True
            peak = 0
            for _ in range(200):
                ui.tick(0.05)
                peak = max(peak, len(game.enemies))
            self.assertLessEqual(peak, 2)
            barrage_counts.append(drill.barrages)
        self.assertEqual(peak, 2)
        self.assertGreater(barrage_counts[1], barrage_counts[0])
        for chaser in game.enemies:
            drill.chaser_time_left[id(chaser)] = 0
        drill.chaser_wait = 0
        ui.tick(0.05)
        self.assertEqual(len(game.enemies), 1)

        self.assertFalse(drill.fog_active)
        drill.elapsed = 27
        self.assertTrue(drill.fog_active)
        self.assertEqual(drill.dodge_stage, 3)
        self.assertIsNone(game.event)
        drill.barrages = 2
        drill.queued_shots.clear()
        drill.spawn_barrage(game)
        self.assertTrue(all(shot.projectile.vy == 0 for shot in drill.queued_shots))
        lanes = sorted({shot.projectile.y for shot in drill.queued_shots})
        self.assertGreaterEqual(len(lanes), 2)
        radius = drill.queued_shots[0].projectile.radius
        first, second = min(zip(lanes, lanes[1:]), key=lambda pair: pair[1] - pair[0])
        self.assertGreaterEqual(second - first, 2 * (PLAYER_PROJECTILE_HIT_RADIUS + radius) + 16)
        self.assertGreater(max(b - a for a, b in zip(lanes, lanes[1:])), 150)

    def test_guard_can_fit_through_the_narrowest_horizontal_barrage_gap(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('movement', 2)
        game, drill = ui.game, ui.drill
        drill.barrages = 2
        drill.spawn_barrage(game)
        shots = sorted((shot.projectile for shot in drill.queued_shots), key=lambda shot: shot.y)
        first, second = min(zip(shots, shots[1:]), key=lambda pair: pair[1].y - pair[0].y)
        game.player_y = (first.y + second.y) / 2
        hp = game.player_hp
        travel_time = abs(game.player_x - first.x) / abs(first.vx)
        game.projectiles = [first, second]
        game.update_projectiles(travel_time + 0.05)
        self.assertEqual(game.player_hp, hp)

    def test_training_score_rewards_accuracy_speed_and_fewer_hits(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting', 2)
        drill = ui.drill
        total = sum(drill.target_count(wave) for wave in range(1, 9))
        drill.shots_fired = total
        drill.elapsed = 25
        quick = drill.result_score(total)
        self.assertEqual(drill.accuracy(total), 1.0)
        self.assertGreater(quick, 0)
        self.assertLessEqual(quick, 999_999)
        drill.elapsed = 60
        slow = drill.result_score(total)
        self.assertLess(slow, quick)
        drill.shots_fired *= 2
        self.assertLess(drill.result_score(total), slow)
        self.assertEqual(drill.result_score(0), 0)
        ui.start_training('movement', 2)
        game, drill = ui.game, ui.drill
        self.assertEqual(drill.result_score(0), 0)
        for _ in range(2):
            game.enemies.append(game.new_regular_enemy(1, game.player_x, game.player_y))
        ui.tick(0.05)
        self.assertEqual(drill.hits_taken, 1)
        drill.elapsed = 10
        drill.finish(game, completed=False)
        self.assertEqual(drill.result_score(0), 240_000)
        drill.elapsed = 40
        drill.finish(game, completed=True)
        self.assertEqual(drill.result_score(0), 959_999)
        drill.hits_taken = 6
        self.assertEqual(drill.result_score(0), 799_999)
        drill.hits_taken = 0
        self.assertEqual(drill.result_score(0), 999_999)

    def test_fan_warning_and_wall_gap_at_camera_edges(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        for difficulty in range(3):
            ui.start_training('movement', difficulty)
            drill = ui.drill
            drill.barrages = 1
            drill.spawn_barrage(ui.game)
            self.assertGreater(len(drill.queued_shots), 1)
            self.assertEqual({shot.delay for shot in drill.queued_shots}, {FAN_WARNING[difficulty]})
            self.assertGreater(FAN_WARNING[difficulty], BULLET_WARNING[difficulty])

        game = ui.game
        for axis, barrage_indices in ((1, (2, 8, 14)), (0, (5, 11, 17))):
            start, size = game.field[axis], game.field[axis + 2]
            for position in (start + 16, start + size / 2, start + size - 16):
                game.player_x, game.player_y = game.base
                if axis == 0:
                    game.player_x = position
                else:
                    game.player_y = position
                for zoom in (0, 0.6, 1):
                    camera = Camera.follow(FIELD, game.field, game.player_x, game.player_y, zoom)
                    view_start, view_size = camera.bounds[axis], camera.bounds[axis + 2]
                    for barrage in barrage_indices:
                        drill.barrages = barrage
                        drill.queued_shots.clear()
                        drill.spawn_barrage(game, zoom_out=zoom)
                        projectiles = [shot.projectile for shot in drill.queued_shots]
                        if axis == 0:
                            self.assertTrue(all(shot.vx == 0 and shot.vy for shot in projectiles))
                            lanes = sorted(shot.x for shot in projectiles)
                        else:
                            self.assertTrue(all(shot.vy == 0 and shot.vx for shot in projectiles))
                            lanes = sorted(shot.y for shot in projectiles)
                        lower, upper = max(zip(lanes, lanes[1:]), key=lambda pair: pair[1] - pair[0])
                        self.assertGreater(lower, view_start + 0.2 * view_size)
                        self.assertLess(upper, view_start + 0.8 * view_size)

    def test_radial_barrage_warns_then_fires_evenly_around_one_origin(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        for difficulty, count in enumerate((8, 12, 18)):
            ui.start_training('movement', difficulty)
            game, drill = ui.game, ui.drill
            drill.barrages = 4
            drill.spawn_barrage(game)
            shots = drill.queued_shots
            self.assertEqual(len(shots), count)
            (x, y), = {(shot.projectile.x, shot.projectile.y) for shot in shots}
            self.assertGreaterEqual(hypot(x - game.player_x, y - game.player_y), BULLET_DISTANCE - 1e-6)
            self.assertEqual({shot.delay for shot in shots}, {FAN_WARNING[difficulty]})
            angles = sorted(atan2(shot.projectile.vy, shot.projectile.vx) for shot in shots)
            for first, second in zip(angles, angles[1:] + [angles[0] + tau]):
                self.assertAlmostEqual(second - first, tau / count)
            drill.barrage_wait = drill.chaser_wait = 10
            for _ in range(int(FAN_WARNING[difficulty] / 0.05) - 1):
                ui.tick(0.05)
            self.assertFalse(game.projectiles)
            self.assertEqual(len(drill.queued_shots), count)
            for _ in range(3):
                ui.tick(0.05)
            self.assertFalse(drill.queued_shots)
            self.assertTrue(game.projectiles)

    def test_wandering_targets_change_course_and_expired_chasers_are_replaced(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting', 2)
        game = ui.game
        game.rng.seed(11)
        targets = ui.drill.wandering_targets
        self.assertGreater(len(targets), 0)
        ui.tick(0.05)
        goals = [path.goal for path in targets]
        self.assertGreater(len({path.change_in for path in targets}), 1)
        for _ in range(25):
            ui.tick(0.05)
        self.assertNotEqual(goals, [path.goal for path in targets])

        ui.start_training('movement')
        game.rng.seed(11)
        ui.drill.spawn_chaser(game)
        old, = game.enemies
        old_position = (old.x, old.y)
        ui.drill.chaser_time_left[id(old)] = 0.01
        ui.tick(0.05)
        self.assertFalse(game.enemies)
        self.assertNotIn(id(old), ui.drill.chaser_time_left)
        self.assertEqual(game.player_hp, game.max_player_hp)
        ui.drill.chaser_wait = 0
        ui.tick(0.05)
        new, = game.enemies
        self.assertNotEqual((new.x, new.y), old_position)
        self.assertGreater(ui.drill.chaser_time_left[id(new)], 3)

    def test_free_practice_uses_placed_enemies_and_preserves_defenses(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training()
        game = ui.game
        game.build(0)
        tower = game.towers[0]
        ui.toggle_training_practice()
        self.assertTrue(game.free_practice)
        ui.set_developer_open(False)
        ui.tick(0.05)
        self.assertEqual(game.phase, 'combat')
        self.assertFalse(game.enemies)
        self.assertTrue(game.dev_place_enemy(0, 350, 280))
        self.assertTrue(game.dev_place_enemy(0, 650, 280))
        game.enemies[0].hp = 0
        ui.tick(0.05)
        self.assertEqual((game.phase, game.kills, game.endless_cleared), ('combat', 1, 0))
        game.enemies[0].hp = 0
        ui.tick(0.05)
        self.assertFalse(game.enemies)
        self.assertEqual((game.phase, game.kills, game.endless_cleared), ('prepare', 2, 0))
        self.assertIn('F3', game.notice[1])
        self.assertIn('Backspace', game.notice[1])
        self.assertFalse(game.free_practice)
        self.assertIs(game.towers[0], tower)
        ui.start_next_wave()
        self.assertEqual((game.phase, game.wave, game.spawned), ('combat', 0, 0))
        ui.developer_set_wave(9)
        self.assertEqual((game.wave, game.spawned), (9, 0))
        self.assertFalse(ui.can_record_score)

    def test_boss_practice_finishes_after_relic_and_level_up(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training()
        ui.toggle_training_practice()
        ui.set_developer_open(False)
        game = ui.game
        self.assertTrue(game.dev_place_enemy(BOSS_KIND, 350, 280))
        game.xp = game.next_xp - 1
        for phase in range(BOSS_PHASE_COUNT):
            game.enemies[0].hp = 0
            game.update(BOSS_NOTICE_TIME if phase else 0.01, 0, 0)
            self.assertEqual(game.phase, 'combat')
        game.update(BOSS_DEATH_TIME, 0, 0)
        self.assertEqual(game.phase, 'relic')
        self.assertTrue(game.relics.choose(game, 0))
        self.assertEqual(game.phase, 'upgrade')
        self.assertTrue(game.choose_upgrade(0))
        self.assertEqual(game.phase, 'prepare')
        self.assertFalse(game.free_practice)
        self.assertEqual((game.stats.bosses, game.endless_cleared), (1, 0))

    def test_practice_preserves_next_wave_forecast_and_cleared_count(self):
        for finish_early in (False, True):
            with self.subTest(finish_early=finish_early):
                ui = Interface(Mock(chinese=False), leaderboard=Mock())
                ui.start_training()
                ui.set_developer_open(False)
                game = ui.game
                ui.start_next_wave()
                game.spawned = game.wave_total
                with patch('i2p_game.game.wave_events.forecast', return_value='bears'):
                    ui.tick(0.05)
                self.assertEqual((game.phase, game.endless_cleared), ('prepare', 1))
                bear_side = game.bear_side

                for _ in range(2):
                    ui.toggle_training_practice()
                    self.assertIsNone(game.event)
                    self.assertTrue(game.dev_place_enemy(0, 350, 280))
                    if finish_early:
                        ui.toggle_training_practice()
                    else:
                        game.enemies[0].hp = 0
                        game.xp = game.next_xp - 1
                        ui.tick(0.05)
                        self.assertTrue(game.choose_upgrade(0))
                    self.assertEqual((game.phase, game.wave, game.endless_cleared), ('prepare', 0, 1))
                    self.assertEqual((game.next_event, game.bear_side), ('bears', bear_side))
                    self.assertFalse(game.endless_ready)

                ui.start_next_wave()
                self.assertEqual((game.phase, game.wave, game.endless_cleared), ('combat', 1, 1))
                self.assertEqual((game.event, game.bear_side), ('bears', bear_side))
                self.assertIsNone(game.next_event)
                self.assertGreater(game.rush_count, 0)


class MouseCombatTests(unittest.TestCase):
    def test_sniper_reticle_pixels_are_symmetric_and_have_no_background(self):
        for color in ('#101010', '#e51c2c'):
            with self.subTest(color=color):
                sprite = make_sniper_reticle(pygame, color)
                # The window can display RGB pixels even when its alpha channel is zero.
                background = pygame.Color(77, 174, 45, 0)
                size = 43
                self.assertEqual(sprite.get_size(), (size, size))
                frame = pygame.Surface(sprite.get_size(), pygame.SRCALPHA)
                frame.fill(background)
                frame.blit(sprite, (0, 0))
                self.assertEqual(frame.get_at((0, 0)), background)
                self.assertEqual(frame.get_at((size // 2, size // 2)), pygame.Color(color))
                edge = pygame.Color('#939393')
                self.assertEqual(frame.get_at((0, size // 2)), edge)
                for x in range(size):
                    for y in range(size):
                        pixel = frame.get_at((x, y))
                        self.assertIn(pixel, (background, edge, pygame.Color(color)))
                        self.assertEqual(pixel, frame.get_at((size - 1 - x, y)))
                        self.assertEqual(pixel, frame.get_at((x, size - 1 - y)))
                        self.assertEqual(pixel, frame.get_at((y, x)))

    def test_sniper_reticle_color_tracks_mouse_fire(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_endless()
        ui.game.advance_wave()
        ui.drawn_phase = 'combat'
        ui.move_pointer(550, 390)
        ui.draw_crosshair()
        self.assertEqual(ui.canvas.rect.call_args[0][-1], '#101010')
        ui.click(550, 390)
        self.assertTrue(ui.game.projectiles)
        ui.draw_crosshair()
        self.assertEqual(ui.canvas.rect.call_args[0][-1], '#e51c2c')
        ui.release_pointer(550, 390)
        ui.draw_crosshair()
        self.assertEqual(ui.canvas.rect.call_args[0][-1], '#e51c2c')
        for _ in range(3):
            ui.tick(0.05)
        ui.draw_crosshair()
        self.assertEqual(ui.canvas.rect.call_args[0][-1], '#101010')
        ui.canvas.rect.reset_mock()
        ui.move_pointer(65, 150)
        ui.draw_crosshair()
        ui.canvas.rect.assert_not_called()

    def test_right_click_uses_the_same_melee_cooldown_in_all_modes(self):
        for mode, difficulty in (('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')):
            with self.subTest(mode=mode, difficulty=difficulty):
                ui = Interface(Mock(chinese=True))
                ui.start(difficulty, mode=mode)
                game = ui.game
                if mode == 'endless':
                    game.advance_wave()
                ui.drawn_phase = game.phase
                enemy = game.new_regular_enemy(0, game.player_x + 25, game.player_y)
                game.enemies.append(enemy)
                ui.click(550, 390, right=True)
                self.assertEqual(enemy.hp, enemy.max_hp - game.damage - 16)
                self.assertFalse(ui.fire_held)
                self.assertFalse(game.projectiles)
                ui.key_down('space')
                ui.click(550, 390, right=True)
                self.assertEqual(len(game.damage_numbers), 1)
                if mode == 'standard':
                    game.melee_wait = 0
                    ui.click(550, 390)
                    self.assertEqual(len(game.damage_numbers), 2)

    def test_right_click_during_endless_fire_keeps_left_button_held(self):
        ui = Interface(Mock(chinese=False))
        ui.start_endless()
        ui.game.advance_wave()
        ui.drawn_phase = 'combat'
        ui.click(550, 390)
        self.assertTrue(ui.fire_held)
        self.assertEqual(ui.game.melee_wait, 0)
        ui.click(550, 390, right=True)
        self.assertTrue(ui.fire_held)
        self.assertGreater(ui.game.melee_wait, 0)
        self.assertEqual(len(ui.game.projectiles), 1)
        ui.release_pointer()
        self.assertFalse(ui.fire_held)

    def test_right_click_ignores_menus_minimap_and_developer_controls(self):
        ui = Interface(Mock(chinese=False))
        ui.start_endless()
        action = Mock()
        ui.buttons = [Button((500, 350, 100, 80), action)]
        ui.drawn_phase = 'prepare'
        ui.click(550, 390, right=True)
        ui.game.advance_wave()
        ui.drawn_phase = 'combat'
        ui.click(550, 390, right=True)
        ui.click(65, 150, right=True)
        ui.click(970, 370, right=True)
        ui.developer_open = True
        ui.click_developer = Mock()
        ui.click(440, 390, right=True)
        action.assert_not_called()
        ui.click_developer.assert_not_called()
        self.assertEqual(ui.game.melee_wait, 0)


class PauseNavigationTests(unittest.TestCase):
    def test_missing_focus_selects_edge_before_wrapping(self):
        for current in (None, -1, 4):
            for direction, expected in (('right', 0), ('down', 0),
                                        ('left', 3), ('up', 3)):
                with self.subTest(current=current, direction=direction):
                    ui = SimpleNamespace(game=SimpleNamespace(phase='pause'),
                                         drawn_phase='pause',
                                         buttons=[None] * 4,
                                         focused_button_index=current)
                    Interface.move_dialog_focus(ui, direction)
                    self.assertEqual(ui.focused_button_index, expected)

    def test_valid_focus_wraps(self):
        ui = SimpleNamespace(game=SimpleNamespace(phase='pause'),
                             drawn_phase='pause', buttons=[None] * 4,
                             focused_button_index=3)
        Interface.move_dialog_focus(ui, 'right')
        self.assertEqual(ui.focused_button_index, 0)
        Interface.move_dialog_focus(ui, 'left')
        self.assertEqual(ui.focused_button_index, 3)


class LanguageTests(unittest.TestCase):
    def test_pause_language_switch_preserves_the_active_run(self):
        canvas = Mock(chinese=True)
        ui = Interface(canvas, leaderboard=Mock())
        ui.start_training('movement', 2)
        ui.draw_gameplay = Mock()
        game, drill = ui.game, ui.drill
        ui.tick(0.05, {'d'})
        elapsed, position = drill.elapsed, (game.player_x, game.player_y)
        ui.pause()
        ui.draw()
        ui.click(465, 198)
        self.assertFalse(canvas.chinese)
        self.assertEqual(ui.word('已暫停', 'Paused'), 'Paused')
        ui.draw()
        ui.click(465, 198)
        self.assertTrue(canvas.chinese)
        self.assertEqual(game.phase, 'pause')
        self.assertIs(ui.game, game)
        self.assertIs(ui.drill, drill)
        self.assertEqual((drill.elapsed, (game.player_x, game.player_y)), (elapsed, position))
        ui.click(350, 405)
        self.assertEqual(game.phase, 'combat')


class LeaderboardTests(unittest.TestCase):
    def test_drills_save_once_and_open_their_own_leaderboard_tabs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scores.sqlite3'
            board = Leaderboard(path)
            board.add('Endless', 12, 50, score=400_000)
            ui = Interface(Mock(chinese=False), leaderboard=board)
            for mode in ('shooting', 'movement'):
                with self.subTest(mode=mode):
                    ui.start_training(mode, 2)
                    ui.game.kills = 8 if mode == 'shooting' else 0
                    ui.drill.elapsed = 24
                    ui.drill.shots_fired = 10
                    ui.drill.hits_taken = 2 if mode == 'movement' else 0
                    ui.drill.finish(ui.game, completed=True)
                    ui.open_score_entry()
                    self.assertEqual(ui.game.phase, 'score_entry')
                    ui.close_score_entry()
                    self.assertEqual(ui.game.phase, 'training_result')
                    ui.open_score_entry()
                    ui.drawn_phase = 'score_entry'
                    ui.score_text_input('Ignored')
                    ui.score_text_editing('Ignored')
                    self.assertEqual((ui.score_name, ui.score_composition), ('', ''))
                    x, y, _, _ = SCORE_NAME_BOUNDS
                    ui.click(x + 5, y + 5)
                    self.assertEqual(ui.score_input_bounds, SCORE_NAME_BOUNDS)
                    ui.score_text_editing('候選')
                    self.assertEqual(ui.score_composition, '候選')
                    ui.score_text_input(mode)
                    self.assertEqual(ui.score_composition, '')
                    ui.click(0, 0)
                    self.assertIsNone(ui.score_input_bounds)
                    ui.score_text_input('Ignored')
                    self.assertEqual(ui.score_name, mode)
                    ui.save_score()
                    self.assertEqual((ui.game.phase, ui.leaderboard_tab), ('leaderboard', mode))
                    self.assertEqual(ui.leaderboard_difficulty, 2)
                    self.assertEqual([score.name for score in ui.leaderboard_scores], [mode])
                    saved, = Leaderboard(path).top_training(mode)
                    self.assertEqual((saved.name, saved.difficulty), (mode, 2))
                    self.assertEqual(saved.score, ui.drill.result_score(ui.game.kills))
                    self.assertEqual((saved.accuracy, saved.elapsed, saved.hits_taken),
                                     ((0.8, 24, 0) if mode == 'shooting' else (0.0, 24, 2)))
                    ui.select_leaderboard_tab('endless')
                    self.assertEqual([entry.name for entry in ui.leaderboard_scores], ['Endless'])
                    ui.close_leaderboard()
                    ui.open_score_entry()
                    self.assertEqual(ui.game.phase, 'training_result')
                    self.assertEqual(len(board.top_training(mode)), 1)

    def test_training_difficulty_buttons_filter_before_the_leaderboard_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            board = Leaderboard(Path(directory) / 'scores.sqlite3')
            for mode in ('shooting', 'movement'):
                for difficulty in range(3):
                    for index in range(LEADERBOARD_LIMIT + 1):
                        board.add_training(f'{mode}-{difficulty}-{index}', mode, difficulty, 900_000,
                                           accuracy=0.9, elapsed=20, hits_taken=0)
            ui = Interface(Mock(chinese=False), leaderboard=board)
            ui.open_leaderboard()
            for index, mode in enumerate(('shooting', 'movement'), 1):
                ui.buttons.clear()
                ui.draw_leaderboard()
                ui.click_button(index)
                for difficulty in range(3):
                    ui.buttons.clear()
                    ui.draw_leaderboard()
                    ui.click_button(3 + difficulty)
                    self.assertEqual(ui.leaderboard_difficulty, difficulty)
                    self.assertEqual([score.name for score in ui.leaderboard_scores],
                                     [f'{mode}-{difficulty}-{i}' for i in range(LEADERBOARD_LIMIT)])

    def test_training_boards_break_ties_by_difficulty_then_registration(self):
        with tempfile.TemporaryDirectory() as directory:
            board = Leaderboard(Path(directory) / 'scores.sqlite3')
            for name, drill, difficulty, elapsed in (
                ('Easy', 'movement', 0, 20), ('Hard', 'movement', 2, 40),
                ('Hard later', 'movement', 2, 40), ('Lower', 'movement', 2, 10),
                ('Other drill', 'shooting', 2, 20),
            ):
                board.add_training(name, drill, difficulty, 100,
                                   accuracy=0, elapsed=elapsed, hits_taken=0)
            self.assertEqual([entry.score for entry in board.top_training('movement')],
                             [999_999, 999_999, 999_999, 250_000])
            self.assertEqual([entry.name for entry in board.top_training('movement')],
                             ['Hard', 'Hard later', 'Easy', 'Lower'])
            self.assertEqual([entry.name for entry in board.top_training('shooting')], ['Other drill'])

    def test_legacy_training_scores_scale_once_and_accept_new_six_digit_scores(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scores.sqlite3'
            database = sqlite3.connect(path)
            with database:
                database.execute("""
                    CREATE TABLE training_scores (
                        id INTEGER PRIMARY KEY, name TEXT, drill TEXT, difficulty INTEGER,
                        score INTEGER CHECK (score BETWEEN 0 AND 100),
                        accuracy REAL, elapsed REAL, hits_taken INTEGER
                    )
                """)
                database.execute("INSERT INTO training_scores VALUES (7, 'Legacy', 'shooting', 1, 62, .545, 8.8, 0)")
            database.close()

            board = Leaderboard(path)
            old, = board.top_training('shooting')
            self.assertEqual((old.id, old.score, old.accuracy, old.elapsed), (7, 619_999, .545, 8.8))
            new_id = board.add_training('New', 'shooting', 1, 999_999,
                                        accuracy=1, elapsed=5, hits_taken=0)
            new, previous = Leaderboard(path).top_training('shooting')
            self.assertEqual((new.id, new.score, previous), (new_id, 999_999, old))
            with self.assertRaises(LeaderboardUnavailable):
                board.add_training('Invalid', 'shooting', 1, 1_000_000, accuracy=1, elapsed=5, hits_taken=0)

    def test_previous_full_scores_are_capped_and_tiebreakers_still_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scores.sqlite3'
            with sqlite3.connect(path) as database:
                database.execute("""
                    CREATE TABLE endless_scores (id INTEGER PRIMARY KEY, name, waves, auditorium_hp, score)
                """)
                database.execute("""
                    CREATE TABLE training_scores_million
                        (id INTEGER PRIMARY KEY, name, drill, difficulty, score, accuracy, elapsed, hits_taken)
                """)
                database.execute("INSERT INTO endless_scores VALUES (1, 'Old', 10, 50, 1000000)")
                database.execute("INSERT INTO training_scores_million VALUES (1, 'Old', 'movement', 0, 1000000, 0, 20, 0)")
            board = Leaderboard(path)
            board.add('New', 11, 50, 999_999)
            board.add_training('New', 'movement', 2, 999_999, accuracy=0, elapsed=40, hits_taken=0)
            for scores in (board.top(), board.top_training('movement')):
                self.assertEqual([(entry.name, entry.score) for entry in scores],
                                 [('New', 999_999), ('Old', 999_999)])
            with self.assertRaises(LeaderboardUnavailable):
                board.add('Invalid', 11, 50, 1_000_000)

    def test_legacy_database_migrates_and_ranked_scores_sort_first(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scores.sqlite3'
            database = sqlite3.connect(path)
            with database:
                database.execute("""CREATE TABLE endless_scores (
                    id INTEGER PRIMARY KEY, name TEXT, waves INTEGER, auditorium_hp INTEGER
                )""")
                database.execute("INSERT INTO endless_scores VALUES (1, 'Legacy', 99, 90)")
            database.close()
            board = Leaderboard(path)
            self.assertIsNone(board.top()[0].score)
            first = board.add('First', 10, 90, score=100)
            second = board.add('Second', 10, 90, score=100)
            higher = board.add('Higher', 8, 0, score=200)
            self.assertEqual([score.id for score in Leaderboard(path).top()],
                             [higher, first, second, 1])
            for invalid in (-1, 1_000_000, 1.5):
                with self.assertRaises(LeaderboardUnavailable):
                    board.add('Invalid', 9, 0, score=invalid)

    def test_scores_persist_and_sort_by_waves_hp_and_id(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'nested' / 'scores.sqlite3'
            board = Leaderboard(path)
            first = board.add('First', 7, 100)
            second = board.add('Second', 7, 100)
            higher_hp = board.add('Higher HP', 7, 200)
            higher_wave = board.add('Higher wave', 8, 0)
            scores = Leaderboard(path).top()
            self.assertEqual([score.id for score in scores],
                             [higher_wave, higher_hp, first, second])

    def test_name_cleanup_and_top_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            board = Leaderboard(Path(directory) / 'scores.sqlite3')
            blank = board.add(' \t\n ', 100, 0)
            long_name = board.add('x' * (SCORE_NAME_LIMIT + 5), 99, 0)
            for wave in range(LEADERBOARD_LIMIT + 2):
                board.add('Other', wave, 0)
            scores = board.top()
            self.assertEqual(len(scores), LEADERBOARD_LIMIT)
            self.assertEqual((scores[0].id, scores[0].name), (blank, 'Player'))
            self.assertEqual((scores[1].id, scores[1].name),
                             (long_name, 'x' * SCORE_NAME_LIMIT))

    def test_unavailable_home_does_not_prevent_construction(self):
        with patch.object(Path, 'home', side_effect=RuntimeError('no home')):
            board = Leaderboard()
            with self.assertRaises(LeaderboardUnavailable):
                board.top()
            with self.assertRaises(LeaderboardUnavailable):
                board.add('Player', 1, 0)

    def test_unavailable_database_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'not-a-directory'
            path.write_text('file', encoding='utf-8')
            board = Leaderboard(path / 'scores.sqlite3')
            with self.assertRaises(LeaderboardUnavailable):
                board.top()


if __name__ == '__main__':
    unittest.main()

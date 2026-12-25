"""Headless regression checks for game controls, menus and local score storage."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame

from i2p_game.artwork import TITLE_BACKGROUND
from i2p_game.config import BOSS_KIND, BOSS_PHASE_COUNT, FIELD
from i2p_game.endless_view import Camera
from i2p_game.game import BOSS_DEATH_TIME, BOSS_NOTICE_TIME
from i2p_game.interface import Interface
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
        self.assertEqual(game.phase, 'training_result')
        self.assertTrue(ui.drill.completed)
        self.assertFalse(ui.can_record_score)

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
            self.assertEqual(game.phase, 'training_result')
            self.assertTrue(ui.drill.completed)

    def test_training_patterns_vary_and_projectiles_can_miss_the_original_aim(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.start_training('shooting', 2)
        paths = [tuple(ui.drill.target_offset(pattern, t) for t in (0.2, 0.6, 1.0))
                 for pattern in range(4)]
        self.assertEqual(len(set(paths)), 4)
        self.assertEqual(len({path[1][1] for path in paths}), 3)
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
        for _ in range(20):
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
        self.assertEqual(len(drill.queued_shots), 14)
        self.assertTrue(all(shot.projectile.vy == 0 for shot in drill.queued_shots))
        lanes = sorted({shot.projectile.y for shot in drill.queued_shots})
        self.assertEqual(len(lanes), 14)
        self.assertGreater(max(b - a for a, b in zip(lanes, lanes[1:])), 150)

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
        self.assertLessEqual(quick, 100)
        drill.elapsed = 60
        slow = drill.result_score(total)
        self.assertLess(slow, quick)
        drill.shots_fired *= 2
        self.assertLess(drill.result_score(total), slow)
        self.assertEqual(drill.result_score(0), 0)
        ui.start_training('movement', 2)
        game, drill = ui.game, ui.drill
        self.assertEqual(drill.result_score(0), 100)
        for _ in range(2):
            game.enemies.append(game.new_regular_enemy(1, game.player_x, game.player_y))
        ui.tick(0.05)
        self.assertEqual(drill.hits_taken, 1)
        self.assertEqual(drill.result_score(0), 80)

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
        top, height = game.field[1], game.field[3]
        for y in (top + 16, top + height / 2, top + height - 16):
            game.player_y = y
            for zoom in (0, 0.6, 1):
                camera = Camera.follow(FIELD, game.field, game.player_x, y, zoom)
                view_top, view_height = camera.bounds[1], camera.bounds[3]
                for barrage in (2, 5, 8):
                    drill.barrages = barrage
                    drill.queued_shots.clear()
                    drill.spawn_barrage(game, zoom_out=zoom)
                    lanes = sorted(shot.projectile.y for shot in drill.queued_shots)
                    lower, upper = max(zip(lanes, lanes[1:]), key=lambda pair: pair[1] - pair[0])
                    self.assertGreater(lower, view_top + 0.2 * view_height)
                    self.assertLess(upper, view_top + 0.8 * view_height)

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


class LeaderboardTests(unittest.TestCase):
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
            for invalid in (-1, 1_000_001, 1.5):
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

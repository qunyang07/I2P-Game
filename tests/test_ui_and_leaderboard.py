"""Headless regression checks for game controls, menus and local score storage."""

import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pygame

from i2p_game.artwork import TITLE_BACKGROUND
from i2p_game.config import BOSS_KIND, BOSS_PHASE_COUNT
from i2p_game.game import BOSS_DEATH_TIME, BOSS_NOTICE_TIME
from i2p_game.interface import Interface
from i2p_game.launcher import make_sniper_reticle
from i2p_game.leaderboard import (
    LEADERBOARD_LIMIT, SCORE_NAME_LIMIT, Leaderboard, LeaderboardUnavailable,
)
from i2p_game.models import Button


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
    def test_main_menu_opens_training_and_restart_keeps_it_unranked(self):
        ui = Interface(Mock(chinese=False), leaderboard=Mock())
        ui.draw()
        ui.key_down('right')
        ui.key_up('right')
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

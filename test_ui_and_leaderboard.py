"""Headless regression checks for game controls, menus and local score storage."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from i2p_game.artwork import TITLE_BACKGROUND
from i2p_game.interface import Interface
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


class MouseCombatTests(unittest.TestCase):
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

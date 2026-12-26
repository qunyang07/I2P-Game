"""Headless regression checks for modal button isolation and preparation focus."""

import unittest
from unittest.mock import Mock

from i2p_game.interface import Interface
from i2p_game.models import Button


class ModalRegressionTests(unittest.TestCase):
    def make_ui(self, phase):
        ui = Interface(Mock(chinese=False))
        ui.game.phase = phase
        ui.drawn_phase = phase
        ui.focused_button_index = 0
        ui.label = Mock()
        ui.overlay = Mock()

        def button(x, y, width, height, title, action, *args, **kwargs):
            ui.buttons.append(Button((x, y, width, height), action))

        ui.button = button
        return ui

    def test_quit_dialog_does_not_expose_title_buttons(self):
        ui = self.make_ui('title')
        background = Button((0, 0, 20, 20), Mock())
        ui.draw_title = lambda: ui.buttons.append(background)
        ui.ask_to_quit()
        ui.draw()
        self.assertEqual([b.action for b in ui.buttons],
                         [ui.cancel_quit, ui.confirm_quit])
        ui.click(5, 5)
        background.action.assert_not_called()

    def test_demolition_dialog_does_not_expose_preparation_buttons(self):
        ui = self.make_ui('prepare')
        background = Button((0, 0, 20, 20), Mock())
        ui.draw_gameplay = lambda: ui.buttons.append(background)
        ui.demolition_request = (0, object())
        ui.draw_demolition_confirmation = lambda: ui.buttons.extend([
            Button((380, 425, 176, 43), ui.cancel_demolition),
            Button((596, 425, 176, 43), ui.confirm_demolition),
        ])
        ui.draw()
        self.assertEqual([b.action for b in ui.buttons],
                         [ui.cancel_demolition, ui.confirm_demolition])
        ui.click(5, 5)
        background.action.assert_not_called()

    def test_pause_menu_only_contains_pause_actions(self):
        ui = self.make_ui('pause')
        ui.before_pause = 'prepare'
        background = Button((0, 0, 20, 20), Mock())
        ui.draw_gameplay = lambda: ui.buttons.append(background)
        ui.draw()
        self.assertEqual([b.action for b in ui.buttons],
                         [ui.resume, ui.restart, ui.title, ui.open_leaderboard, ui.toggle_language,
                          ui.open_encyclopedia, ui.toggle_music, ui.toggle_mute, ui.ask_to_quit])
        ui.move_dialog_focus('left')
        self.assertEqual(ui.focused_button_index, 8)
        ui.move_dialog_focus('right')
        self.assertEqual(ui.focused_button_index, 0)

    def test_paused_preparation_preserves_live_button_offset(self):
        ui = self.make_ui('pause')
        ui.game.reset()
        ui.game.phase = 'pause'
        ui.before_pause = 'prepare'
        ui.prepare_defense_button_start = 2
        ui.canvas.text_width.return_value = 50
        ui.button_surface = Mock()
        ui.draw_button_keycap = Mock(return_value=10)
        ui.draw_resource_cost = Mock()
        ui.draw_priced_button = Mock()
        ui.draw_tower_upgrade_button = Mock()
        ui.draw_preparation()
        self.assertEqual(ui.prepare_defense_button_start, 2)


if __name__ == '__main__':
    unittest.main()

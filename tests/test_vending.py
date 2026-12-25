"""Vending production, damage, collection and defense list controls."""

import unittest
from math import hypot
from unittest.mock import Mock

from i2p_game.config import DEFENSES, DROP_DESPAWN_AFTER, SNACK_HEAL
from i2p_game.game import Game
from i2p_game.interface import DEFENSE_LIST, DEFENSE_SCROLL_LIMIT, DEFENSE_SCROLLBAR, Interface
from i2p_game.models import Drop


VENDING = next(i for i, item in enumerate(DEFENSES) if item.mode == 'vending')


class VendingTests(unittest.TestCase):
    def setUp(self):
        self.g = Game()
        self.g.reset(mode='endless')
        self.g.parts = self.g.energy = 100
        self.g.build(VENDING)
        self.machine = self.g.towers[0]

    def test_batches_and_perk(self):
        g = self.g
        g.update(20, 0, 0)
        self.assertFalse(g.drops)
        for level in range(1, 6):
            if level > 1:
                g.phase = 'prepare'
                g.upgrade_tower()
            g.phase = 'combat'
            g.attack(7.9)
            self.assertFalse(g.drops)
            g.attack(0.11)
            self.assertEqual(sum(not d.snack for d in g.drops), level + 1)
            self.assertEqual(sum(d.snack for d in g.drops), int(level >= 4))
            self.assertEqual(sum(d.energy for d in g.drops), (level+1)//2)
            self.assertTrue(all(d.flight_left > 0 for d in g.drops))
            g.drops.clear()

    def test_wave_limit_and_timer_reset(self):
        g = self.g
        g.advance_wave()
        g.attack(8)
        g.attack(8)
        self.assertEqual(len(g.drops), 2)
        g.finish_endless_wave()
        g.upgrade_tower()
        g.advance_wave()
        self.assertEqual(self.machine.batches_dispensed, 0)
        g.attack(7)
        self.assertEqual(self.machine.batches_dispensed, 0)
        g.attack(1)
        g.attack(8)
        g.attack(8)
        self.assertEqual(self.machine.batches_dispensed, 2)
        self.assertEqual(len(g.drops), 8)
        g.finish_endless_wave()
        g.advance_wave()
        g.attack(6)
        g.finish_endless_wave()
        g.advance_wave()
        g.attack(2)
        self.assertEqual(self.machine.batches_dispensed, 0)

    def test_boss_preparation_and_phase_share_quota(self):
        g = self.g
        g.reset()
        g.phase = 'prepare'
        g.parts = 20
        g.build(VENDING)
        g.advance_wave()
        g.attack(8)
        g.phase = 'prepare'
        g.boss_preparation = True
        g.advance_wave()
        g.enemies[-1].hp = 0
        g.advance_boss_phase()
        g.attack(8)
        self.assertEqual(len(g.drops), 2)
        self.assertEqual(g.towers[0].batches_dispensed, 1)

    def test_cost_and_no_upgrade_healing(self):
        g = self.g
        self.assertEqual((g.parts, self.machine.hp), (80, 30))
        self.machine.hp = 7
        g.upgrade_tower()
        self.assertEqual(self.machine.upgrade_level, 2)
        self.assertEqual((self.machine.hp, self.machine.max_hp), (7, 30))

    def test_machine_draws_enemies_in_all_modes(self):
        for mode, difficulty in [('standard', 'normal'), ('standard', 'hard'), ('endless', 'normal')]:
            g = Game()
            g.reset(difficulty, mode=mode)
            g.phase = 'prepare'
            g.parts = 20
            g.build(VENDING)
            x, y = g.pads[0]
            enemy = g.new_regular_enemy(0, x+160, y)
            self.assertIsNone(g.taunting_wall(enemy))
            enemy.x = x+80
            g.enemies.append(enemy)
            g.phase = 'combat'
            self.assertEqual(g.taunting_wall(enemy)[0], 0)
            g.move_enemies(0.05)
            self.assertLess(enemy.x, x+80)
            self.assertEqual(enemy.y, y)
            g.towers[0].locked = True
            self.assertIsNone(g.taunting_wall(enemy))

    def test_machine_blocks_and_breaks(self):
        g = self.g
        g.advance_wave()
        self.machine.upgrade_level = 4
        x, y = g.pads[0]
        dx, dy = x-g.base[0], y-g.base[1]
        length = hypot(dx, dy)
        enemy = g.new_regular_enemy(0, x+dx*30/length, y+dy*30/length)
        g.enemies.append(enemy)
        self.assertEqual(g.taunting_wall(enemy)[0], 0)
        self.machine.hp = 1
        g.move_enemies(0.05)
        self.assertIsNone(g.towers[0])
        g.attack(10)
        self.assertFalse(g.drops)

    def test_snack_never_counts_as_parts_or_overheals(self):
        g = self.g
        initial = g.parts, g.energy
        g.drops = [Drop(g.player_x, g.player_y, snack=True)]
        g.collect_drops(1)
        self.assertEqual(len(g.drops), 1)
        g.player_hp -= 3
        g.collect_drops(0.05)
        self.assertEqual(g.player_hp, g.max_player_hp)
        self.assertFalse(g.drops)
        g.player_hp -= 20
        g.drops = [Drop(g.player_x, g.player_y, snack=True)]
        g.collect_drops(0.05)
        self.assertEqual(g.player_hp, g.max_player_hp-20+SNACK_HEAL)
        self.assertEqual((g.parts, g.energy), initial)
        g.player_hp = g.max_player_hp
        g.drops = [Drop(g.player_x, g.player_y, snack=True)]
        g.collect_drops(DROP_DESPAWN_AFTER)
        self.assertFalse(g.drops)


class DefenseMenuTests(unittest.TestCase):
    def setUp(self):
        canvas = Mock(chinese=True)
        canvas.text_width.return_value = 16
        self.ui = Interface(canvas, leaderboard=Mock())
        self.ui.start_endless()
        self.ui.game.parts = 40

    def test_click_scrollbar_jumps_without_building(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        x, y, w, h = DEFENSE_SCROLLBAR
        for dy, offset in ((h-1, DEFENSE_SCROLL_LIMIT), (1, 0)):
            ui.click(x+w//2, y+dy)
            ui.release_pointer(x+w//2, y+dy)
            ui.buttons.clear()
            ui.draw_preparation()
            self.assertEqual(ui.defense_scroll, offset)
            self.assertFalse(any(ui.game.towers))
            self.assertEqual(ui.game.parts, 40)
            self.assertEqual(ui.endless_zoom_target, 0)
        ui.click(x+w//2, y+h-1, right=True)
        self.assertEqual(ui.defense_scroll, 0)

    def test_drag_keeps_grab_point_and_clamps_outside_track(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        x, y, w, _ = DEFENSE_SCROLLBAR
        ui.click(x+w/2, y+80)
        ui.tick(0.02)
        ui.move_pointer(x-100, y+90)
        self.assertEqual(ui.thumb_geometry()[0], y+10)
        ui.move_pointer(x-100, y+114)
        _, _, thumb_travel = ui.thumb_geometry()
        self.assertAlmostEqual(ui.defense_scroll, 34 / thumb_travel * DEFENSE_SCROLL_LIMIT)
        ui.release_pointer(x-100, y+500)
        self.assertEqual(ui.defense_scroll, DEFENSE_SCROLL_LIMIT)
        ui.move_pointer(x, y)
        self.assertEqual(ui.defense_scroll, DEFENSE_SCROLL_LIMIT)
        ui.click(x+2, y+140)
        ui.move_pointer(x+2, y-100)
        self.assertEqual(ui.defense_scroll, 0)
        ui.focus_lost()
        self.assertIsNone(ui.scroll_grab)
        self.assertFalse(any(ui.game.towers))

    def test_boss_tabs_last(self):
        self.ui.encyclopedia_category = 1
        order = [p[2] for p in self.ui.encyclopedia_profiles()]
        self.assertEqual(order[-2:], ['boss', 'shark'])

    def test_scroll_and_select(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        ui.pointer = (945, 420)
        ui.scroll_endless_zoom(-8)
        self.assertEqual(ui.endless_zoom_target, 0)
        self.assertEqual(ui.defense_scroll, 0)
        ui.tick(0.02)
        self.assertGreater(ui.defense_scroll, 0)
        self.assertLess(ui.defense_scroll, DEFENSE_SCROLL_LIMIT)
        for _ in range(12):
            ui.tick(0.05)
        ui.draw_preparation()
        ui.click(*ui.pointer)
        ui.release_pointer(*ui.pointer)
        self.assertEqual(ui.game.towers[0].kind, VENDING)
        ui.pointer = (400, 280)
        ui.scroll_endless_zoom(-1)
        self.assertGreater(ui.endless_zoom_target, 0)

    def test_hotkey_and_keyboard_scroll(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        ui.draw_preparation()
        ui.key_down('6')
        self.assertEqual(ui.game.towers[0].kind, VENDING)
        self.assertEqual(ui.defense_scroll_target, DEFENSE_SCROLL_LIMIT)
        ui.move_pad_selection()
        ui.move_defense_selection(1)
        ui.move_defense_selection(-1)
        ui.buttons.clear()
        ui.draw_preparation()
        ui.key_down('enter')
        self.assertEqual(ui.game.towers[1].kind, VENDING-1)

    def test_clicking_a_pad_keeps_the_list_offset_until_keyboard_navigation(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        ui.scroll_defenses(DEFENSE_SCROLL_LIMIT, immediate=True)
        ui.draw_preparation()
        ui.click(*ui.endless_camera().to_screen(*ui.game.pads[1]))
        self.assertEqual(ui.game.selected_pad, 1)
        ui.buttons.clear()
        ui.draw_preparation()
        ui.tick(0.05)
        self.assertEqual(ui.defense_scroll, DEFENSE_SCROLL_LIMIT)
        ui.key_down('down')
        ui.buttons.clear()
        ui.draw_preparation()
        self.assertEqual(ui.defense_scroll_target, 0)

    def test_drag_rows_without_building_and_clip_mouse_targets(self):
        ui = self.ui
        ui.drawn_phase = 'prepare'
        ui.draw_preparation()
        x, top, _, height = DEFENSE_LIST
        ui.click(x + 50, top + 55)
        ui.move_pointer(x + 50, top + 42)
        self.assertEqual(ui.defense_scroll, 13)
        ui.release_pointer(x + 50, top - 50)
        self.assertEqual(ui.defense_scroll, DEFENSE_SCROLL_LIMIT)
        self.assertFalse(any(ui.game.towers))
        ui.buttons.clear()
        ui.draw_preparation()
        ui.click(x + 50, top + height - 10)
        self.assertFalse(any(ui.game.towers))
        ui.release_pointer(x + 50, top + height + 1)
        self.assertFalse(any(ui.game.towers))

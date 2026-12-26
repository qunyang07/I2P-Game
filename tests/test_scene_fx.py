"""Headless checks for scene timing, input isolation and phase transitions."""

import unittest
from math import cos, radians, sin
from unittest.mock import Mock

import pygame

from i2p_game.canvas import PygameCanvas
from i2p_game.config import BOSS_KIND, ENEMY_KINDS, FIELD, FIELD2_START_WAVE, SHARK_BOSS_KIND
from i2p_game.endless_view import Camera, WorldCanvas
from i2p_game.models import AttackPose, Enemy
from i2p_game.interface import Interface
from i2p_game.scene_fx import (
    BOUNCES, FALL_TIME, INTRO_TIME, LOSS_END, LOSS_SCENE, PAN_TIME, enemy_hop, result_offset,
)


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.ui = Interface(Mock(chinese=True), leaderboard=Mock())
        self.ui.start()
        self.game = self.ui.game
        self.game.spawn_wait = 100

    def test_zoomed_slot_number_is_drawn_before_overlapping_entities(self):
        world_camera = Camera((0, 0, 160, 100), (0, 0, 160, 100))
        zoom_camera = Camera((0, 0, 80, 50), (0, 0, 160, 100))
        renderer = Mock(chinese=True)
        renderer.sprite.return_value = 20
        display = Mock()
        draw = WorldCanvas(renderer, world_camera, text_camera=zoom_camera, text_canvas=display)
        self.ui.canvas = draw
        self.ui.battle_camera = zoom_camera

        self.ui.draw_slot_number(40, 30, '12', 17, '#ffffff')
        draw.sprite('bear', 40, 40)
        draw.draw_screen_overlays()

        self.assertEqual([call[0] for call in renderer.method_calls], ['text', 'sprite'])
        self.assertEqual(renderer.text.call_args.args[3] * zoom_camera.scale, 12)
        display.draw_zoomed_slot_number.assert_not_called()

    def test_walking_enemies_hop_without_changing_positions_or_attack_poses(self):
        for index, kind in enumerate(ENEMY_KINDS):
            if kind.boss:
                continue
            for giant in (False, True):
                with self.subTest(artwork=kind.artwork, giant=giant):
                    enemy = Enemy(index, 200, 250, 30, 30, giant=giant)
                    self.assertEqual(enemy_hop(enemy), 0)
                    self.game.move_enemy(enemy, 1, 0, 1, 10)
                    self.assertGreater(enemy_hop(enemy), 0)
                    self.assertEqual((enemy.x, enemy.y, enemy.walk_distance), (210, 250, 10))
                    enemy.attack_pose = AttackPose()
                    self.assertEqual(enemy_hop(enemy), 0)
                    enemy.attack_pose = None
                    enemy.stunned = 1.0
                    self.game.enemies = [enemy]
                    self.game.move_enemies(0.05)
                    self.assertFalse(enemy.walking)
                    self.assertEqual(enemy_hop(enemy), 0)

    def test_loss_zoom_precedes_slow_motion_and_ignores_game_speed(self):
        for target, zoom in (('player', 2.5), ('base', 2.0)):
            with self.subTest(target=target):
                ui, game = self.ui, self.game
                ui.start()
                ui.game_speed = 2
                point = game.base if target == 'base' else (game.player_x, game.player_y)
                if target == 'base':
                    game.base_hp = 0
                else:
                    game.player_hp = 0
                ui.tick(0.05)
                ui.scene.focus_loss(ui.canvas, game, None)
                self.assertLess(ui.scene.motion_time, 0)
                self.assertTrue(1 < ui.canvas.focus_field.call_args.args[2] < zoom)
                for _ in range(20):
                    ui.tick(0.05)
                ui.scene.focus_loss(ui.canvas, game, None)
                ui.canvas.focus_field.assert_called_with(FIELD, (point[0], point[1] - 30), zoom)
                self.assertAlmostEqual(ui.scene.motion_time, (1.05 - PAN_TIME) * 0.5)
                self.assertEqual(game.phase, 'loss')

    def test_fall_fits_at_both_top_corners_without_moving_player(self):
        ui, game = self.ui, self.game
        left, top, width, _ = game.field
        for x in (left + 18, left + width - 18):
            game.player_x, game.player_y = x, top + 18
            for frame in range(61):
                ui.scene.loss_age = PAN_TIME + frame / 40
                ui.scene.draw_fallen_defender(ui.canvas, game)
                args, style = ui.canvas.effect_image.call_args
                _, cx, cy, w, h = args
                angle = radians(style['angle'])
                half_w = (w * abs(cos(angle)) + h * abs(sin(angle))) / 2
                half_h = (h * abs(cos(angle)) + w * abs(sin(angle))) / 2
                self.assertGreaterEqual(cx - half_w, left)
                self.assertLessEqual(cx + half_w, left + width)
                self.assertGreaterEqual(cy - half_h, top)
            self.assertEqual((game.player_x, game.player_y), (x, top + 18))

    def test_zoom_only_magnifies_battlefield_and_clamps_at_edges(self):
        draw = PygameCanvas.__new__(PygameCanvas)
        draw.pg, draw.scale = pygame, 2
        draw.screen = pygame.Surface((160, 100))
        bounds = (10, 10, 60, 30)
        for point in ((40, 25), (10, 10), (69, 39)):
            draw.screen.fill('red')
            draw.screen.fill('blue', (20, 20, 120, 60))
            x, y = point
            draw.screen.fill('green', (2 * x, 2 * y, 2, 2))
            draw.focus_field(bounds, point, 2)
            self.assertEqual(draw.screen.get_at((19, 20)), pygame.Color('red'))
            self.assertEqual(draw.screen.get_at((140, 79)), pygame.Color('red'))
            self.assertEqual(pygame.mask.from_threshold(draw.screen, pygame.Color('green'),
                                                       (1, 1, 1, 255)).count(), 16)

    def test_ready_then_start_for_both_difficulties(self):
        ui = self.ui
        for start in (ui.start, ui.start_hard):
            start()
            ui.game_speed = 2
            for _ in range(25):
                ui.tick(0.05)
            ui.draw_opening()
            self.assertEqual(ui.canvas.text.call_args.args[2], 'Ready...')
            self.assertEqual(ui.game.spawned, 0)
            ui.tick(0.05)
            ui.draw_opening()
            self.assertEqual(ui.canvas.text.call_args.args[2], 'Start!')
            self.assertEqual(ui.game.spawned, 1)
            for _ in range(16):
                ui.tick(0.05)
            self.assertIsNone(ui.game.opening_age)
            ui.restart()
            self.assertEqual(ui.game.opening_age, 0)

    def test_endless_hint_only_during_first_preparation(self):
        ui = self.ui
        ui.start_endless()
        ui.game_speed = 2
        for _ in range(99):
            ui.tick(0.05)
        ui.draw_opening()
        self.assertEqual(ui.canvas.text.call_args.args[2], '請先建造防禦塔再開始第一波')
        ui.tick(0.05)
        self.assertIsNone(ui.game.opening_age)
        ui.restart()
        ui.start_next_wave()
        self.assertIsNone(ui.game.opening_age)
        ui.game.finish_endless_wave()
        self.assertIsNone(ui.game.opening_age)
        ui.start_tutorial()
        self.assertIsNone(ui.game.opening_age)

    def test_hall_damage_layers_recede_after_repair(self):
        draw = Mock()
        for hp, cracks, smoke, fire in ((135, True, False, False), (90, True, True, False),
                                        (45, True, True, True), (120, True, False, False),
                                        (180, False, False, False), (0, False, False, False)):
            draw.reset_mock()
            self.ui.scene.draw_damage(draw, 0, 0, hp)
            self.assertEqual(draw.line.called, cracks)
            self.assertEqual(draw.rect.called, smoke)
            self.assertEqual(any(call.args[-1] == '#d93921' for call in draw.rect.call_args_list), fire)

    def test_upgrade_particles_follow_choice_and_pause(self):
        g = self.game
        g.xp = g.next_xp
        g.offer_upgrades()
        self.assertFalse(g.choose_upgrade(-1))
        self.assertEqual(g.level_fx_left, 0)
        self.assertTrue(g.choose_upgrade(0))
        left = g.level_fx_left
        self.assertGreater(left, 0)
        g.phase = 'pause'
        g.update(0.2, 0, 0)
        self.assertEqual(g.level_fx_left, left)
        g.phase = 'combat'
        g.update(0.05, 0, 0, time_scale=2)
        self.assertAlmostEqual(g.level_fx_left, left - 0.05)

    def test_boss_shift_freezes_battle_and_expires(self):
        for mode in ('standard', 'endless'):
            self.ui.start(mode=mode)
            g = self.game
            g.phase = 'combat'
            g.spawn_wait = 100
            if mode == 'standard':
                g.spawn_boss()
            else:
                g.spawn_endless_boss()
                g.spawn_endless_boss(SHARK_BOSS_KIND)
            for phase in (2, 3):
                for boss in g.enemies:
                    boss.hp = 0
                g.advance_boss_phase()
                self.assertTrue(g.shifting)
                self.assertEqual(len(g.boss_shifts), len(g.enemies))
                for old, new, number in g.boss_shifts:
                    self.assertEqual(number, phase)
                    self.assertNotEqual((old.x, old.y), (new.x, new.y))
                self.ui.scene.shake(self.ui.canvas, g)
                self.ui.canvas.shake_field.assert_called()
                x = g.player_x
                g.update(0.5, 1, 0, time_scale=2)
                self.assertEqual(g.player_x, x)
                self.assertFalse(g.manual_attack())
                self.assertFalse(g.fire_player(g.base))
                g.phase = 'pause'
                g.update(1, 0, 0)
                self.assertEqual(g.shift_age, 0.5)
                g.phase = 'combat'
                for _ in range(30):
                    g.update(0.05, 0, 0)
                self.assertFalse(g.boss_shifts)
            for boss in g.enemies:
                boss.hp = 0
            g.advance_boss_phase()
            self.assertFalse(g.shifting)

    def test_intro_tracks_encounters_not_boss_health_bars(self):
        ui, game = self.ui, self.game
        ui.start_endless()
        game.advance_wave()
        game.spawn_endless_boss()
        ui.tick(0.01)
        self.assertEqual(ui.scene.boss_kind, BOSS_KIND)
        game.enemies[0].hp = 0
        ui.tick(0.05)
        self.assertEqual(ui.scene.intro_age, 0.05)
        self.assertEqual(game.boss_phase_for(game.enemies[0]), 1)
        game.spawn_endless_boss(SHARK_BOSS_KIND)
        ui.tick(0.01)
        self.assertEqual(ui.scene.boss_kind, SHARK_BOSS_KIND)
        self.assertEqual(ui.scene.intro_age, 0)
        game.phase = 'prepare'
        ui.tick(0.01)
        self.assertEqual(ui.scene.intro_age, INTRO_TIME)

    def test_storm_uses_actual_map_and_freezes_on_pause(self):
        ui, game = self.ui, self.game
        for mode in ('standard', 'endless'):
            ui.start(mode=mode)
            game.phase = 'combat'
            game.wave = FIELD2_START_WAVE - 1 if mode == 'standard' else 20
            ui.scene.strike_in = 0
            ui.tick(0.02)
            self.assertFalse(ui.scene.bolts)
            if mode == 'standard':
                game.wave += 1
            else:
                game.night_event = True
            ui.tick(0.02)
            ui.scene.draw_lightning(ui.canvas)
            self.assertEqual(ui.canvas.translucent_rect.call_args.args[:4], FIELD)
            self.assertTrue(ui.scene.bolts)
            ui.pause()
            ui.tick(0.05)
            self.assertEqual(ui.scene.strike_age, 0)
            ui.resume()
            for _ in range(12):
                ui.tick(0.05)
            self.assertGreater(ui.scene.strike_age, 0.55)

    def test_steps_need_real_movement_and_fade_when_blocked(self):
        ui, game = self.ui, self.game
        ui.tick(0.05, {'d'})
        self.assertTrue(ui.scene.steps)
        game.player_x = game.field[0] + game.field[2] - 18
        for _ in range(10):
            ui.tick(0.05, {'d'})
        self.assertFalse(ui.scene.steps)

    def test_result_has_three_diminishing_bounces_and_lands_at_original_position(self):
        self.assertLess(result_offset(LOSS_SCENE), -557)
        age = LOSS_SCENE + FALL_TIME
        heights = []
        for duration, _ in BOUNCES:
            self.assertEqual(result_offset(age), 0)
            heights.append(-result_offset(age + duration / 2))
            age += duration
        self.assertEqual(len(heights), 3)
        self.assertGreater(heights[0], heights[1])
        self.assertGreater(heights[1], heights[2])
        self.assertGreater(heights[2], 0)
        self.assertEqual(result_offset(LOSS_END), 0)

    def test_result_frame_entering_from_above_is_clipped_in_place(self):
        draw = PygameCanvas.__new__(PygameCanvas)
        draw.pg = pygame
        draw.screen = pygame.Surface((400, 300))
        draw.display = draw.screen
        style = ('#172533', '#587575', '#09151c', '#46515c', 8, 4)
        for scale in (2, 2.5, 3):
            draw.scale = scale
            with self.subTest(scale=scale):
                rect = (16, 16, 104, 64)
                draw.screen.fill('black')
                draw.draw_pixel_frame(rect, *style)
                reference = draw.screen.copy()
                for offset in (-104, -72, -48, -24):
                    draw.screen.fill('black')
                    x, y, width, height = rect
                    draw.draw_pixel_frame((x, y + offset, width, height), *style)
                    expected = pygame.Surface(draw.screen.get_size())
                    expected.blit(reference, (0, round(offset * scale)))
                    self.assertEqual(pygame.image.tobytes(draw.screen, 'RGB'),
                                     pygame.image.tobytes(expected, 'RGB'), offset)

    def test_endless_loss_pans_then_allows_score_entry_and_restart_without_replay(self):
        ui, game = self.ui, self.game
        ui.start_endless()
        game.player_x, game.player_y = game.field[0] + 22, game.field[1] + 24
        game.base_hp = 0
        ui.draw_gameplay = Mock()
        ui.tick(0.03)
        ui.draw()
        self.assertEqual(game.phase, 'loss')
        self.assertFalse(ui.buttons)
        ui.key_down('r')
        self.assertEqual(game.phase, 'loss')
        ui.key_up('r')
        for _ in range(int(LOSS_END / 0.05) + 2):
            ui.tick(0.05)
            if ui.scene.loss_age >= PAN_TIME:
                self.assertEqual(ui.scene.camera_target(game), game.base)
            if LOSS_SCENE < ui.scene.loss_age < LOSS_END:
                ui.draw()
                self.assertFalse(ui.buttons)
        ui.draw()
        self.assertEqual(ui.buttons[0].action, ui.open_score_entry)
        ui.open_score_entry()
        ui.drawn_phase = 'score_entry'
        ui.click(396, 344)
        ui.score_text_input('player')
        ui.save_score()
        ui.leaderboard.add.assert_called_once_with('player', 0, 0, score=0)
        ui.close_leaderboard()
        ui.draw()
        self.assertEqual(ui.scene.loss_age, LOSS_END)
        self.assertEqual(ui.buttons[-2].action, ui.restart)
        ui.key_down('r')
        self.assertEqual(game.phase, 'prepare')
        self.assertEqual(ui.scene.loss_age, 0)

    def test_player_loss_keeps_camera_on_defender_even_during_hurt_blink(self):
        ui, game = self.ui, self.game
        game.player_hp = 0
        game.hurt_wait = 0.4
        ui.tick(0.02)
        self.assertFalse(ui.defender_visible())
        self.assertEqual(ui.scene.camera_target(game), (game.player_x, game.player_y))
        ui.scene.draw_fallen_defender(ui.canvas, game)
        self.assertEqual(ui.canvas.effect_image.call_args.args[0], 'defender')

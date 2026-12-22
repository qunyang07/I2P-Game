"""Audio follows accepted player input. Dust follows actual structure damage."""

import unittest
from unittest.mock import Mock

from i2p_game.combat_fx import dust_frame
from i2p_game.config import BASE_RADIUS, DEFENSES, ENEMY_KINDS
from i2p_game.game import Game
from i2p_game.interface import Interface
from i2p_game.models import Enemy, Projectile, Tower


class MeleeAudioTests(unittest.TestCase):
    def test_keyboard_and_mouse_share_cooldown_and_sound(self):
        sound = Mock()
        ui = Interface(Mock(chinese=True), melee_sound=sound)
        ui.start()
        ui.drawn_phase = 'combat'
        ui.key_down('space')
        ui.key_up('space')
        ui.click(450, 320, right=True)
        ui.click(450, 320)
        sound.play.assert_called_once_with()
        ui.game.melee_wait = 0
        ui.click(450, 320)
        self.assertEqual(sound.play.call_count, 2)
        ui.pause()
        ui.click(450, 320, right=True)
        self.assertEqual(sound.play.call_count, 2)

    def test_endless_ranged_attack_is_silent(self):
        sound = Mock()
        ui = Interface(Mock(chinese=True), melee_sound=sound)
        ui.start_endless()
        ui.game.advance_wave()
        ui.drawn_phase = 'combat'
        ui.click(550, 390)
        sound.play.assert_not_called()
        ui.click(550, 390, right=True)
        sound.play.assert_called_once_with()


class BuildingDustTests(unittest.TestCase):
    def setUp(self):
        self.game = Game()
        self.game.reset()
        self.wall = next(i for i, defense in enumerate(DEFENSES) if defense.mode == 'wall')

    def dust(self):
        return [fx for fx in self.game.attack_effects if fx.style == 'structure_dust']

    def test_melee_uses_strike_position_and_dust_expires(self):
        g = self.game
        x, y = g.base
        g.enemies = [Enemy(0, x - BASE_RADIUS - ENEMY_KINDS[0].radius, y, 60, 60)]
        g.move_enemies(0.01)
        dust, = self.dust()
        strike = next(fx for fx in g.attack_effects if fx.style == 'bear')
        self.assertEqual(dust.target, strike.target)
        self.assertLess(dust.target[0], x)
        g.update_attack_animation(dust.duration)
        self.assertFalse(self.dust())

    def test_projectile_hits_wall_before_base_and_break_makes_larger_cloud(self):
        g = self.game
        x, y = g.pads[0]
        g.towers[0] = Tower(self.wall, hp=20, max_hp=20)
        hp = g.base_hp
        for _ in range(3):
            g.projectiles.append(Projectile(x, y - 55, 0, 350, 10, 0, 0,
                                            artwork=None, target_type='base'))
            g.update_projectiles(0.4)
        first, broken, base = self.dust()
        self.assertIsNone(g.towers[0])
        self.assertLess(first.target[1], y)
        self.assertGreater(broken.radius, first.radius)
        self.assertGreater(base.target[1], y)
        self.assertEqual(g.base_hp, hp - 10)

    def test_orbit_interception_prevents_building_dust(self):
        g = self.game
        g.player_orbit_count = 1
        x, y = g.player_orbit_positions()[0]
        dx, dy = g.base[0] - x, g.base[1] - y
        g.projectiles.append(Projectile(x, y, dx, dy, 10, 0, 0, artwork=None, target_type='base'))
        hp = g.base_hp
        g.update_projectiles(1)
        self.assertFalse(g.projectiles)
        self.assertFalse(self.dust())
        self.assertEqual(g.base_hp, hp)

    def test_cloud_rises_and_fades_out(self):
        early = dust_frame(3, False).get_bounding_rect()
        late = dust_frame(17, False).get_bounding_rect()
        self.assertLess(late.centery, early.centery)
        self.assertFalse(dust_frame(23, True).get_bounding_rect())

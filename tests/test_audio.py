"""Sound cues follow game events, and the bank keeps crowded fights readable."""

import unittest
import wave
from unittest.mock import Mock

from i2p_game.audio import CUES, MENU_CHANNEL, MUSIC_FILE, MUSIC_VOLUME, PAUSED_MUSIC, RESERVED, SFX_DIR, SoundBank
from i2p_game.config import BOSS_WAVE, DEFENSES
from i2p_game.game import Game
from i2p_game.interface import Interface
from i2p_game.models import Drop, Enemy, Tower


class CueTests(unittest.TestCase):
    def setUp(self):
        self.game = g = Game()
        g.reset(mode='endless')
        g.parts = g.energy = 100

    def heard(self):
        cues = set(self.game.sounds)
        self.game.sounds.clear()
        return cues

    def test_building_and_upgrading_need_a_successful_purchase(self):
        g = self.game
        g.build(0)
        self.assertEqual(self.heard(), {'build'})
        g.build(0)
        self.assertEqual(self.heard(), set())
        g.upgrade_tower()
        self.assertEqual(self.heard(), {'upgrade'})
        g.parts = g.energy = 0
        g.upgrade_tower()
        self.assertEqual(self.heard(), set())

    def test_level_up_only_plays_when_a_choice_is_confirmed(self):
        g = self.game
        g.xp = 260
        g.offer_upgrades()
        self.assertTrue(g.reroll_upgrades())
        self.assertFalse(g.choose_upgrade(-1))
        self.assertEqual(self.heard(), set())
        for level in (2, 3):
            self.assertTrue(g.choose_upgrade(0))
            self.assertEqual(g.level, level)
            self.assertEqual(self.heard(), {'level_up'})

    def test_combat_cues(self):
        g = self.game
        g.advance_wave()
        foe = Enemy(0, g.player_x + 200, g.player_y, 10, 10)
        g.enemies = [foe]
        g.fire_player((foe.x, foe.y))
        self.assertEqual(self.heard(), {'shoot'})
        g.damage_enemy(foe, 10, g.base)
        self.assertEqual(self.heard(), {'hit'})
        g.remove_defeated()
        self.assertEqual(self.heard(), {'defeat'})
        g.drops = [Drop(g.player_x, g.player_y)]
        g.collect_drops(0.01)
        self.assertEqual(self.heard(), {'pickup'})

    def test_shield_charge_and_boss_cues(self):
        g = self.game
        g.dev_set_wave(15)
        foe = g.new_regular_enemy(0, 0, 0, elite='shield')
        foe.shield_hits = 1
        g.damage_enemy(foe, 5, g.base)
        self.assertEqual(self.heard(), {'hit', 'shield_break'})
        g.spawned, g.spawn_wait = g.charge_start, 0
        g.update(0.01, 0, 0)
        self.assertEqual(self.heard(), {'charge'})
        g.spawn_endless_boss()
        self.assertEqual(self.heard(), {'boss_enter'})
        g.enemies[-1].hp = 0
        g.remove_defeated()
        self.assertEqual(self.heard(), {'boss_death'})

    def test_only_a_steak_with_a_target_barks(self):
        g = self.game
        steak = next(i for i, kind in enumerate(DEFENSES) if kind.mode == 'dog')
        g.advance_wave()
        g.spawn_wait = 99
        g.towers[0] = Tower(steak)
        g.update(0.01, 0, 0)
        self.assertNotIn('bark', self.heard())
        x, y = g.pads[0]
        g.enemies = [Enemy(0, x + 60, y, 500, 500)]
        g.update(0.01, 0, 0)
        self.assertIn('bark', self.heard())

    def test_results(self):
        g = self.game
        g.base_hp = 0
        g.phase = 'combat'
        g.check_defeat()
        self.assertEqual(self.heard(), {'loss'})
        g.reset()
        g.wave, g.boss_spawned, g.boss_encounters = BOSS_WAVE, True, 1
        g.spawned = len(g.waves[g.wave])
        g.resolve_wave()
        self.assertEqual((g.phase, self.heard()), ('win', {'win'}))


class SoundBankTests(unittest.TestCase):
    def setUp(self):
        self.mixer = Mock()
        self.mixer.Channel.return_value.get_busy.return_value = False
        self.bank = SoundBank(self.mixer)
        self.play = self.mixer.find_channel.return_value.play

    def test_repeats_wait_for_their_gap(self):
        self.bank.update(0.01, {'hit'})
        self.bank.update(0.05, {'hit'})
        self.assertEqual(self.play.call_count, 1)
        self.bank.update(0.06, {'hit'})
        self.assertEqual(self.play.call_count, 2)

    def test_full_channels_drop_small_sounds_but_never_the_boss(self):
        self.mixer.find_channel.return_value = None
        self.bank.update(0.01, {'hit', 'boss_death'})
        self.mixer.Channel.return_value.play.assert_called_once()
        self.mixer.set_reserved.assert_called_once_with(RESERVED + 1)

    def test_pause_holds_and_mute_silences(self):
        self.bank.update(0.01, {'hit'}, paused=True)
        self.mixer.pause.assert_called_once()
        self.bank.update(0.01, {'hit'}, muted=True)
        self.mixer.unpause.assert_called_once()
        self.play.assert_not_called()

    def test_interface_drains_cues_and_m_mutes_effects(self):
        laugh, bank = Mock(), Mock()
        ui = Interface(Mock(chinese=True), leaderboard=Mock(), melee_sound=laugh, sounds=bank)
        ui.start_endless()
        ui.game.sounds.add('build')
        ui.tick(0.01)
        self.assertFalse(bank.update.call_args.kwargs['muted'])
        self.assertFalse(ui.game.sounds)
        bank.stop.reset_mock()
        ui.key_down('m')
        bank.stop.assert_called_once()
        ui.tick(0.01)
        self.assertTrue(bank.update.call_args.kwargs['muted'])
        ui.focus_lost()
        ui.tick(0.01)
        self.assertFalse(bank.update.call_args.kwargs['focused'])
        ui.focus_gained()
        ui.game.advance_wave()
        ui.perform_melee()
        laugh.play.assert_not_called()

    def test_title_music_and_speaker_buttons_control_audio_independently(self):
        self.bank.start_music()
        ui = Interface(Mock(chinese=True), leaderboard=Mock(), sounds=self.bank)
        ui.draw()
        ui.click(613, 206)
        self.assertTrue(ui.music_muted)
        self.assertFalse(ui.muted)
        ui.game.sounds.add('hit')
        ui.play_sounds(1)
        self.assertEqual(self.bank.music_level, 0)
        self.play.assert_called_once()

        ui.click(687, 206)
        ui.click(613, 206)
        self.assertFalse(ui.music_muted)
        self.assertTrue(ui.muted)
        ui.game.sounds.add('hit')
        ui.play_sounds(1)
        self.assertEqual(self.bank.music_level, MUSIC_VOLUME)
        self.play.assert_called_once()

    def test_button_clicks_follow_user_activation_and_skip_preparation(self):
        bank = Mock()
        ui = Interface(Mock(chinese=True, text_width=Mock(return_value=80)),
                       leaderboard=Mock(), sounds=bank)
        ui.draw_gameplay = Mock()

        def heard():
            cues = []
            bank.update.side_effect = lambda dt, sounds, **state: cues.append((set(sounds), state['paused']))
            ui.play_sounds(0.1)
            return cues[0]

        ui.draw()
        self.assertEqual(heard(), (set(), False))
        ui.focused_button_index = 3
        self.assertEqual(heard(), ({'menu_move'}, False))
        ui.click(539, 206)
        self.assertIn('menu_click', heard()[0])
        self.assertNotIn('menu_click', heard()[0])
        ui.draw()
        ui.key_down('escape')
        ui.key_up('escape')
        self.assertIn('menu_click', heard()[0])

        ui.start_endless()
        self.assertNotIn('menu_click', heard()[0])
        ui.run_button_action(ui.pause)
        self.assertEqual(heard(), (set(), True))
        ui.draw()
        ui.click(613, 198)
        self.assertTrue(ui.music_muted)
        self.assertEqual(heard(), ({'menu_click'}, True))
        ui.click(687, 198)
        self.assertTrue(ui.muted)
        self.assertEqual(heard(), ({'menu_click'}, True))
        ui.click(809, 402)
        self.assertTrue(ui.music_muted)
        self.assertTrue(ui.muted)
        self.assertIn('menu_click', heard()[0])
        ui.draw()
        ui.click(613, 206)
        self.assertFalse(ui.music_muted)
        self.assertTrue(ui.muted)

    def test_paused_audio_allows_clicks_and_holds_gameplay_effects(self):
        self.bank.update(0.1, {'menu_click', 'hit'}, paused=True)
        self.mixer.Channel.assert_called_with(MENU_CHANNEL)
        channel = self.mixer.Channel.return_value
        channel.unpause.assert_called_once()
        channel.play.assert_called_once()
        self.play.assert_not_called()
        self.bank.update(0.1, {'menu_click'}, paused=True, muted=True)
        channel.play.assert_called_once()

    def test_music_loops_fades_and_survives_stopping_effects(self):
        music = self.mixer.music
        self.bank.update(1, set())
        music.set_volume.assert_not_called()
        self.bank.start_music()
        music.play.assert_called_once_with(-1)

        def settled(**state):
            for _ in range(20):
                self.bank.update(0.1, set(), **state)
            return self.bank.music_level

        self.bank.update(0.1, set())
        self.assertTrue(0 < self.bank.music_level < MUSIC_VOLUME)
        self.assertAlmostEqual(settled(), MUSIC_VOLUME)
        self.assertAlmostEqual(settled(paused=True), MUSIC_VOLUME * PAUSED_MUSIC)
        self.assertEqual(settled(muted=True), 0)
        self.assertEqual(settled(focused=False), 0)
        self.assertAlmostEqual(settled(), MUSIC_VOLUME)
        self.bank.stop()
        music.stop.assert_not_called()

    def test_music_file_joins_its_own_start(self):
        with wave.open(str(MUSIC_FILE)) as file:
            self.assertGreaterEqual(file.getnframes() / file.getframerate(), 60)
            first = memoryview(file.readframes(1)).cast('h')
            file.setpos(file.getnframes() - 1)
            last = memoryview(file.readframes(1)).cast('h')
        for before, after in zip(last, first):
            self.assertLess(abs(after - before), 1500)

    def test_every_cue_has_a_clean_file(self):
        for cue in CUES:
            files = list(SFX_DIR.glob(f'{cue}*.wav'))
            self.assertTrue(files, cue)
            for path in files:
                with wave.open(str(path)) as file:
                    self.assertEqual((file.getnchannels(), file.getsampwidth()), (1, 2))
                    samples = memoryview(file.readframes(file.getnframes())).cast('h')
                self.assertLess(max(map(abs, samples)), 32000, path.name)
                self.assertLess(abs(samples[-1]), 400, path.name)


if __name__ == '__main__':
    unittest.main()

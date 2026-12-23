"""Boss rewards and the interaction of defender relics with combat."""

from unittest import TestCase
from unittest.mock import Mock

from i2p_game.config import BOSS_KIND, BOSS_WAVE, DEFENSES, MAX_BASE_HP, SHARK_BOSS_KIND
from i2p_game.game import BOSS_BURST_TIME, BOSS_DEATH_TIME, Game
from i2p_game.interface import Interface
from i2p_game.models import Enemy, Projectile, Tower
from i2p_game.relics import RELICS


class RelicTests(TestCase):
    def setUp(self):
        g = self.g = Game()
        g.reset(mode='endless')
        g.advance_wave()
        g.spawn_wait = 60
        self.r = g.relics
        self.r.rng.seed(2)
        self.x, self.y = g.player_x, g.player_y

    def enemy(self, dx=30, dy=0):
        e = Enemy(0, self.x+dx, self.y+dy, 300, 300)
        self.g.enemies.append(e)
        return e

    def test_standard_modes_only_first_hard_boss(self):
        g = self.g
        for difficulty, encounter in (('normal', 1), ('hard', 1), ('hard', 2)):
            with self.subTest(difficulty=difficulty, encounter=encounter):
                g.reset(difficulty)
                g.wave = BOSS_WAVE if encounter == 1 else len(g.waves)-1
                g.spawned = len(g.waves[g.wave])
                g.boss_encounters = encounter-1
                g.spawn_boss()
                for stage in range(3):
                    g.enemies[0].hp = 0
                    g.boss_shifts.clear()
                    g.update(0.01, 0, 0)
                    if stage < 2:
                        self.assertEqual(g.phase, 'combat')
                        self.assertFalse(g.relics.pending)
                self.assertEqual(g.phase, 'combat')
                g.update(BOSS_DEATH_TIME, 0, 0)
                if difficulty == 'hard' and encounter == 1:
                    self.assertEqual(g.phase, 'relic')
                    self.assertEqual(g.relics.pending, [BOSS_KIND])
                    self.assertTrue(g.relics.choose(g, 0))
                    self.assertEqual(g.phase, 'prepare')
                    g.advance_wave()
                    self.assertEqual(g.wave, BOSS_WAVE + 1)
                    self.assertEqual(len(g.relics.owned), 1)
                else:
                    self.assertNotEqual(g.phase, 'relic')
                    self.assertFalse(g.relics.pending)
        g.reset()
        self.assertFalse(g.relics.owned)

    def test_two_bosses_queue_then_restore_xp_and_end_wave_once(self):
        g, r = self.g, self.r
        g.spawned = g.wave_total
        for kind in (BOSS_KIND, SHARK_BOSS_KIND):
            g.spawn_endless_boss(kind)
        for phase in range(3):
            for enemy in g.enemies:
                enemy.hp = 0
            g.boss_shifts.clear()
            g.update(0.01, 0, 0)
            if phase < 2:
                self.assertFalse(r.pending)
        self.assertEqual(r.pending, [BOSS_KIND, SHARK_BOSS_KIND])
        self.assertEqual((g.phase, g.endless_cleared), ('combat', 0))
        g.update(BOSS_DEATH_TIME, 0, 0)
        self.assertEqual(g.phase, 'relic')
        self.assertEqual(g.endless_cleared, 1)
        xp_cards = g.upgrade_choices
        saved = g.elapsed, g.player_x, g.xp, g.parts
        g.update(1, 1, 0)
        self.assertEqual(saved, (g.elapsed, g.player_x, g.xp, g.parts))
        for kind in (BOSS_KIND, SHARK_BOSS_KIND):
            self.assertEqual(len(set(r.choices)), 3)
            self.assertEqual([RELICS[key].boss for key in r.choices], [kind, None, None])
            self.assertFalse(set(r.choices).intersection(r.owned))
            self.assertTrue(r.choose(g, 0))
        self.assertEqual(g.phase, 'upgrade')
        self.assertIs(g.upgrade_choices, xp_cards)
        self.assertTrue(g.choose_upgrade(0))
        self.assertEqual(g.phase, 'prepare')
        self.assertEqual(g.parts, saved[3])
        self.assertFalse(r.choose(g, 0))

    def test_mixed_wave_resume_and_stale_inputs(self):
        ui = Interface(Mock(), leaderboard=Mock())
        ui.draw_gameplay = Mock()
        ui.game = g = self.g
        g.spawn_endless_boss()
        g.endless_boss_states[id(g.enemies[0])].phase = 2
        g.enemies[0].hp = 0
        self.enemy()
        ui.tick(0.01)
        g.update(BOSS_DEATH_TIME, 0, 0)
        self.assertEqual(g.phase, 'relic')
        ui.select_relic(0)
        self.assertFalse(self.r.owned)
        ui.draw()
        ui.key_down('2')
        self.assertEqual(len(self.r.owned), 1)
        self.assertEqual(g.phase, 'combat')
        self.assertEqual(len(g.enemies), 1)

    def test_death_scene_freezes_the_fight_then_drops_loot_and_offers_relic(self):
        g = self.g
        foe = self.enemy(200)
        g.spawn_endless_boss()
        g.endless_boss_states[id(g.enemies[1])].phase = 2
        g.enemies[1].hp = 0
        g.update(0.01, 0, 0)
        self.assertEqual(g.enemies, [foe])
        frozen = foe.x, foe.y, g.player_x, g.player_y, g.elapsed
        g.melee_wait = g.attack_wait = 0
        g.update(BOSS_BURST_TIME - 0.05, 1, 0, time_scale=2)
        self.assertFalse(g.manual_attack())
        self.assertFalse(g.fire_player((foe.x, foe.y)))
        self.assertEqual((g.phase, g.drops), ('combat', []))
        g.update(0.1, 1, 0)
        self.assertEqual((len(g.drops), sum(drop.energy for drop in g.drops)), (36, 24))
        self.assertEqual(g.phase, 'combat')
        g.update(BOSS_DEATH_TIME, 1, 0)
        self.assertEqual((g.phase, len(g.drops)), ('relic', 36))
        self.assertEqual(frozen, (foe.x, foe.y, g.player_x, g.player_y, g.elapsed))

    def test_normal_victory_waits_for_the_death_scene(self):
        g = self.g
        g.reset()
        g.wave = BOSS_WAVE
        g.spawned = len(g.waves[g.wave])
        g.spawn_boss()
        g.boss_phase = 2
        g.enemies[0].hp = 0
        g.update(0.01, 0, 0)
        self.assertEqual(g.phase, 'combat')
        g.update(BOSS_DEATH_TIME, 0, 0)
        self.assertEqual(g.phase, 'win')

    def test_phantom_mirrors_the_defender_pose_and_facing(self):
        ui = Interface(Mock(), leaderboard=Mock())
        ui.game = g = self.g
        self.r.owned = ['echo']
        body = ui.canvas.defender_sprite
        for right, walking, melee in ((False, True, 0), (True, True, 0), (True, False, 0.1)):
            body.reset_mock()
            g.player_facing_right, g.player_walking, g.melee_flash = right, walking, melee
            g.player_walk_distance = 20
            ui.draw_defender_body(g.player_x, g.player_y)
            ui.draw_defender_body(*self.r.clone_position(g), ghost=True)
            real, phantom = body.call_args_list
            self.assertEqual(real.args[2:], phantom.args[2:])
            self.assertEqual(real.kwargs['melee'], phantom.kwargs['melee'])
            self.assertEqual((real.kwargs['ghost'], phantom.kwargs['ghost']), (False, True))
            self.assertEqual(phantom.args[2] is not None, walking)
            self.assertEqual(phantom.args[3], right)

    def test_exhaustion_only_fills_missing_slots_without_xp_cost(self):
        g, r = self.g, self.r
        self.assertEqual(len(RELICS), 16)
        r.owned = list(RELICS)
        r.pending = [BOSS_KIND]
        r.offer(g)
        self.assertEqual(len(set(r.choices)), 3)
        stat = r.choices[0].stat
        old = getattr(g, stat)
        r.choose(g, 0)
        self.assertGreater(getattr(g, stat), old)
        self.assertEqual((g.xp, g.level, len(r.owned)), (0, 1, 16))

    def test_hard_relic_and_level_up_return_to_preparation(self):
        g = self.g
        g.reset('hard')
        g.wave = BOSS_WAVE
        g.spawned = g.wave_total
        g.spawn_boss()
        g.boss_phase = 2
        g.enemies[0].hp = 0
        g.xp = 40
        g.update(0.01, 0, 0)
        g.update(BOSS_DEATH_TIME, 0, 0)
        self.assertEqual(g.phase, 'relic')
        self.assertTrue(g.relics.choose(g, 1))
        self.assertTrue(g.choose_upgrade(0))
        self.assertEqual(g.phase, 'prepare')

    def test_consecutive_drafts_require_fresh_cards(self):
        ui = Interface(Mock(), leaderboard=Mock())
        ui.game = self.g
        ui.draw_gameplay = Mock()
        self.r.pending = [BOSS_KIND, SHARK_BOSS_KIND, SHARK_BOSS_KIND]
        self.r.offer(self.g)
        ui.draw()
        ui.key_down('right')
        ui.key_down('enter')
        ui.key_down('2')
        self.assertEqual(len(self.r.owned), 1)
        ui.draw()
        ui.click(285, 310)
        ui.click(285, 310)
        self.assertEqual(len(self.r.owned), 2)
        ui.draw()
        ui.key_down('3')
        self.assertEqual(len(set(self.r.owned)), 3)
        self.assertEqual(self.g.phase, 'combat')

    def test_piercing_orders_hits_across_frames_and_skips_previous_target(self):
        g = self.g
        self.r.owned = ['pierce']
        foes = [self.enemy(dx) for dx in (160, 120, 80, 40)]
        g.fire_player((self.x+300, self.y))
        g.update_projectiles(0.06)
        g.update_projectiles(0.25)
        self.assertEqual([300-e.hp for e in foes], [0, 15, 19, 24])
        self.assertFalse(g.projectiles)

    def test_clone_and_chain(self):
        g = self.g
        self.r.owned = ['echo', 'chain']
        foes = [self.enemy(dx) for dx in range(30, 280, 50)]
        g.fire_player((self.x+300, self.y))
        self.assertEqual([p.damage for p in g.projectiles], [24, 10])
        self.r.rng.random = lambda: 0
        self.r.chain(g, foes[0], 24)
        self.assertEqual([300-e.hp for e in foes], [0, 14, 14, 14, 0])

    def test_melee_recovery_haste_and_aftershock(self):
        g, r = self.g, self.r
        r.owned = ['drain', 'haste', 'quake']
        g.player_hp = 40
        for _ in range(5):
            self.enemy()
        far = self.enemy(g.player_melee_range*1.5)
        g.manual_attack()
        self.assertEqual(g.player_hp, 48)
        self.assertEqual(far.hp, 300)
        g.attack_wait = 1
        g.attack(0.2)
        self.assertAlmostEqual(g.attack_wait, 0.7)
        r.update(g, 0.16)
        self.assertEqual(far.hp, 276)
        r.update(g, 2)
        self.assertEqual(r.haste, 0)
        self.assertEqual(far.hp, 276)

    def test_shield_revive_and_oath(self):
        g, r = self.g, self.r
        r.owned = ['shield', 'revive', 'oath']
        g.projectiles = [Projectile(self.x, self.y, 1, 0, 500, 0, 0, target_type='player')]
        g.update_projectiles(0.05)
        self.assertEqual(g.player_hp, g.max_player_hp)
        self.assertFalse(r.shielded)
        g.hurt_wait = 0
        g.hurt_player_with_boss_attack(500, (0, 0), 'egg_hit')
        self.assertEqual(g.player_hp, g.max_player_hp//2)
        g.hurt_wait = 0
        self.assertFalse(g.hurt_player(500))
        g.damage_base(999, (0, 0), g.base)
        g.damage_base(50, (0, 0), g.base)
        self.assertEqual(g.base_hp, 1)
        r.update(g, 5)
        g.hurt_player(500)
        g.damage_base(20, (0, 0), g.base)
        self.assertEqual((g.player_hp, g.base_hp), (0, 0))
        self.assertEqual(r.spent, {'oath', 'revive'})
        r.update(g, 7)
        self.assertTrue(r.shielded)

    def test_repair_aura_mark_only_affect_their_targets(self):
        g, r = self.g, self.r
        r.owned = ['command', 'engineer', 'mark']
        g.player_x, g.player_y = g.pads[0]
        dog = next(i for i,d in enumerate(DEFENSES) if d.mode == 'dog')
        wall = next(i for i,d in enumerate(DEFENSES) if d.mode == 'wall')
        g.towers[0] = Tower(dog, wait=2)
        g.towers[1] = Tower(wall, hp=5, max_hp=30, wait=2)
        g.attack(1)
        self.assertAlmostEqual(g.towers[0].wait, 0.7)
        self.assertEqual(g.towers[1].wait, 1)
        g.player_x, g.player_y = g.pads[1]
        r.update(g, 1)
        self.assertEqual(g.towers[1].hp, 8)
        g.base_hp -= 10
        g.player_x, g.player_y = self.x, self.y
        r.update(g, 1)
        self.assertEqual(g.base_hp, MAX_BASE_HP-10)
        g.player_y = g.base[1] + 100
        r.update(g, 1)
        self.assertEqual(g.base_hp, MAX_BASE_HP-9)
        enemy = self.enemy()
        g.damage_enemy(enemy, 10, g.base)
        g.damage_enemy(enemy, 20, g.base, tower=True)
        self.assertEqual(enemy.hp, 263)
        r.update(g, 3)
        g.damage_enemy(enemy, 20, g.base, tower=True)
        self.assertEqual(enemy.hp, 243)
        self.assertEqual(enemy.mark_left, 0)

    def test_special_attacks_and_cooldowns(self):
        g, r = self.g, self.r
        r.owned = ['rift', 'eggs', 'geyser']
        foe = self.enemy(180)
        g.manual_attack()
        self.assertEqual(foe.hp, 260)
        self.assertEqual(sum(fx.style == 'rift' for fx in g.attack_effects), 8)
        r.update(g, 6)
        self.assertEqual(foe.hp, 224)
        r.update(g, 2)
        self.assertEqual(len(g.player_orbit_positions()), 6)
        r.update(g, 4)
        self.assertEqual(len(g.player_orbit_positions()), 0)
        self.assertEqual([p.owner for p in g.projectiles], ['barrage']*6)

    def test_dash_sweeps_once_and_respects_solid_hall(self):
        g, r = self.g, self.r
        r.owned = ['dash']
        foe = self.enemy(70)
        self.assertTrue(r.start_dash(g, 1, 0))
        self.assertFalse(g.hurt_player(10))
        for _ in range(4):
            g.update(0.04, 1, 0)
        self.assertEqual(foe.hp, 252)
        self.assertFalse(r.start_dash(g, -1, 0))
        g.player_x, g.player_y = self.x, self.y
        r.update(g, 5)
        self.assertTrue(r.start_dash(g, 0, -1))
        r.move_dash(g, 0.16)
        self.assertGreater(g.player_y, g.base[1])

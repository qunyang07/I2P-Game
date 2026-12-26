"""Input handling and game screen drawing."""

from contextlib import nullcontext
from math import ceil, cos, exp, hypot, pi, sin
from re import split
from textwrap import wrap
from time import monotonic

from . import elite_fx, endless, late_waves, relic_fx, relic_view, wave_events
from .artwork import SPRITE_SIZES
from .boss_fx import club_strength, draw_club_trail, draw_crack_wave, draw_orbit_egg
from .boss_walk import frame_at
from .canvas import PygameCanvas
from .defender_walk import frame_at as defender_frame_at
from .combat_fx import CombatEffects, GROUND_EFFECTS, hit_feedback, posed_position
from .config import (
    BASE_RADIUS, BG, BLUE, BORDER, BOSS_PHASE_COUNT, BOSS_WAVE,
    DEFENSES, DOG_EFFECT_DURATION, ENEMY_KINDS, FIELD, GOLD, GREEN, HARD_WAVES, HEIGHT,
    MAX_BASE_HP, MAX_CONTROLS_PER_ENEMY, MILK_EGG_HATCH_TIME, MILK_EGG_HP_RATIO, MILK_EGG_INTERVAL, MUTED,
    NAIMOUSE_KIND,
    PADS, PANEL, PLAYER_MELEE_COOLDOWN, PLAYER_RADIUS,
    PLAYER_RANGED_RANGE,
    PURPLE, RED, REPAIR_HP, SHARK_BOSS_KIND, SIDE, SNACK_HEAL, TEXT, WIDTH,
    UPGRADE_COSTS, standard_boss_hp,
)
from .endless_upgrades import (
    PERK_LEVEL, steak_loot_range, tower_perk_text, tower_reach,
    tower_upgrade_cost,
)
from .endless_terrain import draw_terrain
from .endless_view import Camera, WorldCanvas, draw_minimap, minimap_bounds
from .models import Button
from .game import BOSS_NOTICE_TIME, BOSS_SHIFT_TIME, BUILD_HINT_TIME, READY_TIME, Game
from .geometry import distance, inside
from .leaderboard import SCORE_NAME_LIMIT, Leaderboard, LeaderboardUnavailable
from .resource_icons import draw_resource_icon
from .scoring import endless_score
from .scene_fx import LOSS_END, LOSS_SCENE, SceneEffects, enemy_hop, night_field, result_offset
from .shark_attacks import SHARK_ATTACK_NAMES, SharkDash
from .shark_fx import draw_shark_attack
from .training import CHASER_LIFETIME, DIFFICULTIES, SHOOTING_WAVES, TrainingDrill

# Runs of solid pixels on an odd grid, mirrored about the aim point on both axes.
CROSSHAIR_FLASH_TIME = 0.10
SNIPER_RETICLE_RADIUS = 20
SNIPER_RETICLE_EDGE = '#939393'
SNIPER_RETICLE_EDGE_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))
SNIPER_RETICLE_ROWS = []
for dy in range(-SNIPER_RETICLE_RADIUS, SNIPER_RETICLE_RADIUS + 1):
    start = None
    for dx in range(-SNIPER_RETICLE_RADIUS, SNIPER_RETICLE_RADIUS + 2):
        squared = dx * dx + dy * dy
        marked = (
            12 ** 2 <= squared <= 15 ** 2
            or (abs(dx) <= 1 and 8 <= abs(dy) <= SNIPER_RETICLE_RADIUS)
            or (abs(dy) <= 1 and 8 <= abs(dx) <= SNIPER_RETICLE_RADIUS)
            or squared <= 2
        )
        if marked and start is None:
            start = dx
        elif not marked and start is not None:
            SNIPER_RETICLE_ROWS.append((dy, start, dx - start))
            start = None

MENU_SHORTCUT_CENTERS = (391, 465, 539, 613, 687, 761)
TITLE_SHORTCUT_Y = 175
PAUSE_SHORTCUT_Y = 167
MENU_SHORTCUT_SIZE = 62

LEADERBOARD_TABS = (
    ('endless', ('無限模式', 'Endless')),
    ('shooting', ('射擊訓練', 'Shooting training')),
    ('movement', ('走位訓練', 'Movement training')),
)
TRAINING_NAMES = dict(LEADERBOARD_TABS)

FRAME_INK = '#09151c'
FRAME_EDGE = '#587575'
FRAME_INSET = '#233941'
DEFENDER_METER = ('#4dadd1', '#b4efff', '#286788')
AUDITORIUM_METER = ('#76b971', '#cdf2af', '#3b714c')
CRITICAL_METER = ('#df6868', '#ffd0ac', '#873e50')
EXPERIENCE_METER = ('#d69853', '#ffdf99', '#8d573a')
BASE_DAMAGE_FLASH_DURATION = 0.72
EVENT_ALERT_DURATION = 5.5
EVENT_ALERT_FILL = '#241f3d'
PAD_HIT_RADIUS = 30
DEFENSE_STRIDE = 40
DEFENSE_LIST = (865, 251, 255, 176)
DEFENSE_LIST_FILL = '#0b1721'
DEFENSE_ROW_FILL = '#14252f'
DEFENSE_SCROLL_LIMIT = max(0, len(DEFENSES) * DEFENSE_STRIDE - DEFENSE_LIST[3])
DEFENSE_SCROLLBAR = (DEFENSE_LIST[0] + DEFENSE_LIST[2] - 12, DEFENSE_LIST[1], 12, DEFENSE_LIST[3])
REPAIR_TOP = DEFENSE_LIST[1] + DEFENSE_LIST[3] + 6
UPGRADE_TOP = REPAIR_TOP + 50 + 6
DEVELOPER_PANEL_BOUNDS = (640, 84, 488, 560)
DEVELOPER_CANCEL_BOUNDS = (WIDTH - 188, 98, 164, 38)
DEVELOPER_SLIDE_DURATION = 0.24
ENEMY_FOOT_OFFSET = 8
BOSS_FOOT_OFFSET = 24
DEVELOPER_RESOURCE_STEPS = (1, 10, 100, 1000)
TUTORIAL_TRANSITION_DELAY = 1.6
SCORE_NAME_BOUNDS = (382, 320, 388, 48)
BOSS_PHASE_ATTACKS = (
    ('木棒重擊', 'Club slam'),
    ('繞身奶蛋', 'Orbiting eggs'),
    ('敲地裂波', 'Ground fissures'),
)
PREP_REPAIR, PREP_UPGRADE, PREP_DEMOLISH, PREP_NEXT_WAVE = range(
    len(DEFENSES), len(DEFENSES) + 4
)
(
    TUTORIAL_MOVE, TUTORIAL_MELEE, TUTORIAL_GATHER, TUTORIAL_PAD,
    TUTORIAL_BUILD, TUTORIAL_UPGRADE, TUTORIAL_REPAIR, TUTORIAL_START,
) = range(8)

# Ground tiles follow an ellipse to match the battlefield's viewing angle.
COURTYARD_STONES = tuple(
    (
        round(75 * cos(angle)), round(65 * sin(angle)),
        (8, 5) if abs(sin(angle)) >= abs(cos(angle)) else (5, 8),
    )
    for angle in (index * pi / 24 for index in range(48))
)


class Interface:
    def __init__(self, canvas, *, leaderboard=None, melee_sound=None, sounds=None):
        self.melee_sound = melee_sound
        self.sound_bank = sounds
        self.muted = False
        self.music_muted = False
        self.button_click_pending = False
        self.training = False
        self.choosing_training = False
        self.drill = None
        self.choosing_drill = None
        self.window_focused = True
        self.menu_state = None
        self.canvas = canvas
        self.combat_fx = CombatEffects(canvas)
        self.scene = SceneEffects()
        self.battle_camera = None
        self.game = Game()
        self.leaderboard = leaderboard if leaderboard is not None else Leaderboard()
        self.leaderboard_return_phase = 'title'
        self.leaderboard_tab = 'endless'
        self.leaderboard_difficulty = 0
        self.score_entry_return_phase = 'loss'
        self.leaderboard_scores = ()
        self.leaderboard_error = False
        self.recorded_score_id = None
        self.score_name = ''
        self.score_name_focused = False
        self.score_composition = ''
        self.score_ime_committed = False
        self.score_save_error = False
        self.keys = set()
        self.focus_hold_elapsed = {}
        self.focus_repeat_elapsed = {}
        self.focus_repeat_delay = 0.455
        self.focus_repeat_interval = 0.10
        self.focus_flash_elapsed = 0.0
        self.focus_flash_half_period = 0.55
        self.focus_flash_target = None
        self.prepare_pad_flash_elapsed = 0.0
        self.prepare_pad_flash_target = None
        self.prepare_button_flash_elapsed = 0.0
        self.prepare_button_flash_target = None
        self.buttons = []
        self.focused_button_index = None
        self.choosing_difficulty = False
        self.selected_defense_kind = 0
        self.prepare_selection_active = False
        self.prepare_focus_area = None
        self.prepare_focused_pad = 0
        self.prepare_focused_defense_kind = 0
        self.defense_scroll = self.defense_scroll_target = 0.0
        self.scroll_grab = None
        self.defense_drag = None
        self.defense_dragging = False
        self.prepare_defense_button_start = 2
        self.pointer = (-1, -1)
        self.fire_held = False
        self.crosshair_flash = 0.0
        self.before_pause = 'combat'
        self.drawn_phase = None
        self.focus_paused = False
        self.tutorial_step = None
        self.tutorial_shown_step = None
        self.tutorial_transition_left = 0.0
        self.shown_upgrade_choices = None
        self.shown_relic_choices = None
        self.dash_requested = False
        self.event_alert = None
        self.game_speed = 1.0
        self.game_speeds = (1.0, 1.5, 2.0)
        self.fps = None
        self.fps_sample_time = 0.0
        self.fps_sample_frames = 0
        self.endless_zoom = self.endless_zoom_target = 0.0
        self.base_damage_flash = 0.0
        self.encyclopedia_return_phase = 'title'
        self.encyclopedia_category = 0
        self.encyclopedia_index = 0
        self.encyclopedia_focus_area = 'category'
        self.encyclopedia_focus_category = 0
        self.encyclopedia_focus_profile = 0
        self.exit_confirmation = False
        self.demolition_request = None
        self.quit_requested = False
        self.developer_open = False
        self.developer_placing_enemy = False
        self.developer_slide = 0.0
        self.developer_enemy_kind = 0
        self.developer_resource_step = DEVELOPER_RESOURCE_STEPS[0]
        self.developer_buttons = ()

    def toggle_language(self):
        self.canvas.chinese = not self.canvas.chinese

    def word(self, chinese, english):
        return chinese if self.canvas.chinese else english

    def text(self, x, y, value, size=18, color=TEXT, anchor='w', latin_scale=1.0):
        if latin_scale == 1.0:
            self.canvas.text(x, y, value, size, color, anchor)
        else:
            self.canvas.text(x, y, value, size, color, anchor, latin_scale=latin_scale)

    def label(self, x, y, chinese, english, size=18, color=TEXT, anchor='w',
              english_size=None, latin_scale=1.0):
        if self.canvas.chinese:
            self.text(x, y, chinese, size, color, anchor, latin_scale)
        else:
            self.text(x, y, english, english_size or size, color, anchor)

    def focus_outline_color(self, elapsed=None):
        elapsed = self.focus_flash_elapsed if elapsed is None else elapsed
        return (GOLD if int(elapsed / self.focus_flash_half_period) % 2 == 0
                else '#92774A')

    @staticmethod
    def brighten_color(color, amount=0.14):
        channels = (int(color[index:index + 2], 16) for index in (1, 3, 5))
        return '#' + ''.join(
            f'{round(channel + (255 - channel) * amount):02x}'
            for channel in channels
        )

    def pixel_box(self, bounds, color, step, *, canvas=None):
        """Fill a rectangle with square notches at its corners."""
        draw = self.canvas if canvas is None else canvas
        x, y, width, height = bounds
        draw.rect(x + step, y, width - 2 * step, height, color)
        draw.rect(x, y + step, width, height - 2 * step, color)

    def pixel_frame(self, bounds, fill, edge=FRAME_EDGE, *, step=4, rim=2, canvas=None):
        """Draw a pixel frame with a lit top edge and a recessed bottom edge."""
        draw = self.canvas if canvas is None else canvas
        if isinstance(draw, WorldCanvas):
            x, y, width, height = bounds
            target = draw.canvas
            pixel_bounds = (*draw.screen_point(x, y), width, height)
        else:
            target = draw
            pixel_bounds = bounds
        high = self.brighten_color(fill, 0.2)
        if hasattr(target, 'draw_pixel_frame'):
            target.draw_pixel_frame(pixel_bounds, fill, edge, FRAME_INK, high, step, rim)
            return
        x, y, width, height = bounds
        inset = rim + 1
        self.pixel_box(bounds, FRAME_INK, step, canvas=draw)
        self.pixel_box((x + 1, y + 1, width - 2, height - 2), edge, step, canvas=draw)
        self.pixel_box(
            (x + inset, y + inset, width - 2 * inset, height - 2 * inset),
            fill, step, canvas=draw,
        )
        face_x = x + inset + step
        face_width = width - 2 * (inset + step)
        draw.rect(face_x, y + inset, face_width, 1, high)
        draw.rect(face_x, y + height - inset - 1, face_width, 1, FRAME_INK)

    def refresh_focus_flash(self):
        target = (
            self.game.phase,
            self.confirmation_open,
            self.focused_button_index,
            self.choosing_difficulty if self.game.phase == 'title' else None,
            (self.prepare_focus_area, self.prepare_focused_pad)
            if self.game.phase == 'prepare' else None,
            (self.encyclopedia_focus_area, self.encyclopedia_focus_category,
             self.encyclopedia_focus_profile)
            if self.game.phase == 'encyclopedia' else None,
        )
        if target != self.focus_flash_target:
            self.focus_flash_elapsed = 0.0
            self.focus_flash_target = target
        pad_target = (
            self.prepare_focused_pad
            if self.game.phase == 'prepare' and self.prepare_focus_area == 'pad'
            else None
        )
        if pad_target != self.prepare_pad_flash_target:
            self.prepare_pad_flash_elapsed = 0.0
            self.prepare_pad_flash_target = pad_target
        button_target = (
            self.focused_button_index
            if self.game.phase == 'prepare'
            and self.prepare_focus_area in ('controls', 'buttons')
            else None
        )
        if button_target != self.prepare_button_flash_target:
            self.prepare_button_flash_elapsed = 0.0
            self.prepare_button_flash_target = button_target

    def button(self, x, y, width, height, title, action, accent=BLUE, primary=False,
               size=16, selected_outline=False, hover_fill=True, *, subtitle=None,
               subtitle_size=12, english_size=None, subtitle_english_size=None,
               latin_scale=1.0, hotkey=None):
        bounds = (x, y, width, height)
        self.button_surface(bounds, accent, primary, selected_outline, hover_fill)
        text_y = y + height / 2
        color = BG if primary else TEXT
        offset = height / 6 if subtitle else 0
        label_x = x + width / 2
        if hotkey:
            key_width = self.draw_button_keycap(x + 8, y, height, hotkey)
            label_x = x + key_width + 16 + (width - key_width - 24) / 2
            title = tuple(value.removeprefix(hotkey + ' ').strip() for value in title)
        self.label(label_x, text_y - offset, *title, size, color, 'center',
                   english_size=english_size, latin_scale=latin_scale)
        if subtitle:
            self.label(label_x, text_y + offset, *subtitle,
                       subtitle_size, color, 'center',
                       english_size=subtitle_english_size, latin_scale=latin_scale)
        self.buttons.append(Button(bounds, action))

    def draw_button_keycap(self, x, y, button_height, key, *, compact=False):
        width = 12 if compact else max(26, len(key) * 8 + 12)
        height = min(12 if compact else 24, button_height - 6)
        text_size = 9 if compact else (10 if len(key) > 1 else 12)
        top = y + (button_height - height) / 2
        bounds = (x, top, width, height)
        self.pixel_frame(bounds, '#1a2930', '#000000', step=2, rim=1)
        self.label(x + width / 2, y + button_height / 2, key, key,
                   text_size, TEXT, 'center')
        return width

    def draw_key_hint(self, x, y, chinese, english, size, color, *, compact=False):
        """Draw bracketed key names as inline keycaps."""
        for index, part in enumerate(split(r'\[([^\[\]]+)\]', self.word(chinese, english))):
            if index % 2:
                x += self.draw_button_keycap(x + 2, y - 12, 24, part, compact=compact) + 4
            elif part:
                self.text(x, y, part, size, color)
                x += self.canvas.text_width(part, size)
        return x

    def button_surface(self, bounds, accent=BLUE, primary=False,
                       selected_outline=False, hover_fill=True, *, fill_color=FRAME_INSET, rim=3):
        index = len(self.buttons)
        focused = index == self.focused_button_index
        if (self.game.phase == 'prepare' and self.prepare_focus_area == 'pad'
                and self.prepare_defense_button_start <= index
                < self.prepare_defense_button_start + len(DEFENSES)):
            focused = False
        hover = inside(*self.pointer, bounds)
        fill = accent if primary else fill_color
        if hover:
            fill = (
                '#34505a' if hover_fill and not primary
                else self.brighten_color(fill)
            )
        flash_elapsed = (self.prepare_button_flash_elapsed
                         if self.game.phase == 'prepare' else None)
        outline = (
            self.focus_outline_color(flash_elapsed) if focused else
            FRAME_EDGE if primary else
            accent if hover or selected_outline else FRAME_EDGE
        )
        self.pixel_frame(bounds, fill, outline, step=3, rim=rim)
        return index, focused, fill

    def speed_button(self, x, y, width, height):
        bounds = (x, y, width, height)
        self.button_surface(bounds, BLUE)
        arrow_count = self.game_speeds.index(self.game_speed) + 1
        arrow_width, gap, pixel_size = 12, 3, 2
        total_width = arrow_count * arrow_width + (arrow_count - 1) * gap
        left = x + (width - total_width) / 2
        center_y = y + height / 2
        ascending = tuple(range(pixel_size, arrow_width + 1, pixel_size))
        row_widths = ascending + tuple(reversed(ascending[:-1]))
        arrow_cells = []
        for index in range(arrow_count):
            arrow_x = left + index * (arrow_width + gap)
            cells = set()
            for row, row_width in enumerate(row_widths):
                for column in range(row_width // pixel_size):
                    cells.add((row, column))
            arrow_cells.append((arrow_x, cells))
        for arrow_x, cells in arrow_cells:
            top = center_y - len(row_widths) * pixel_size / 2
            for row, column in cells:
                for row_offset in (-1, 0, 1):
                    for column_offset in (-1, 0, 1):
                        if (row + row_offset, column + column_offset) not in cells:
                            self.canvas.rect(
                                arrow_x + (column + column_offset) * pixel_size,
                                top + (row + row_offset) * pixel_size,
                                pixel_size, pixel_size, FRAME_INK,
                            )
        for arrow_x, cells in arrow_cells:
            top = center_y - len(row_widths) * pixel_size / 2
            for row, column in cells:
                self.canvas.rect(arrow_x + column * pixel_size,
                                 top + row * pixel_size,
                                 pixel_size, pixel_size, TEXT)
        self.draw_button_keycap(x + width - 15, y + height - 18, 18, 'Q', compact=True)
        self.buttons.append(Button(bounds, self.cycle_game_speed))

    def pause_button(self, x, y, width, height):
        """Draw a pause icon as a square with its middle third removed."""
        bounds = (x, y, width, height)
        _, focused, fill = self.button_surface(bounds, BLUE)
        icon_color = GOLD if focused else TEXT
        icon_size = 24
        icon_x = x + (width - icon_size) / 2
        icon_y = y + (height - icon_size) / 2
        self.canvas.rect(icon_x, icon_y, icon_size, icon_size, icon_color)
        self.canvas.rect(icon_x + icon_size / 3, icon_y, icon_size / 3, icon_size, fill)
        self.buttons.append(Button(bounds, self.pause))

    def draw_menu_shortcut_stems(self, y):
        size = MENU_SHORTCUT_SIZE
        stem_top = y + size - 4
        for cx in MENU_SHORTCUT_CENTERS:
            self.pixel_box((cx - size // 2 + 3, y + 3, size, size), FRAME_INK, 3)
        for cx in MENU_SHORTCUT_CENTERS:
            self.canvas.rect(cx - 18, stem_top, 36, 17, FRAME_INK)
            self.canvas.rect(cx - 17, stem_top, 34, 17, '#14232e')
            self.canvas.rect(cx - 13, stem_top, 26, 17, '#243740')
            self.canvas.rect(cx - 17, stem_top, 4, 6, '#0e1d27')
            self.canvas.rect(cx + 13, stem_top, 4, 6, '#0e1d27')
            self.canvas.rect(cx - 13, stem_top, 26, 6, '#1b2d37')

    def draw_menu_shortcuts(self, y):
        size = MENU_SHORTCUT_SIZE

        def globe(cx, cy, color, fill):
            self.canvas.circle(cx, cy, 13, None, outline=color, width=2)
            angles = [step * pi / 24 for step in range(-12, 13)]
            half_width = (12 ** 2 - 5 ** 2) ** 0.5
            self.canvas.line((cx - 12, cy), (cx + 12, cy), color, width=1.5)
            for direction in (-1, 1):
                latitude = [(cx + half_width * sin(angle), cy + direction * (5 + cos(angle)))
                            for angle in angles]
                for start, end in zip(latitude, latitude[1:]):
                    self.canvas.line(start, end, color, width=1.5)
            for bend in (-7, 0, 7):
                meridian = [(cx + bend * cos(angle), cy + 12 * sin(angle)) for angle in angles]
                for start, end in zip(meridian, meridian[1:]):
                    self.canvas.line(start, end, color, width=1.5)

        def podium(cx, cy, color, fill):
            for offset, height in ((-14, 15), (-4, 23), (6, 11)):
                self.canvas.rect(cx + offset, cy + 9 - height, 8, height, color)
            self.canvas.rect(cx - 15, cy + 11, 30, 3, color)

        def book(cx, cy, color, fill):
            pages = ((cx - 13, cy - 10), (cx - 5, cy - 10), (cx, cy - 7),
                     (cx + 5, cy - 10), (cx + 13, cy - 10), (cx + 13, cy + 8),
                     (cx + 5, cy + 8), (cx, cy + 11), (cx - 5, cy + 8), (cx - 13, cy + 8))
            for start, end in zip(pages, pages[1:] + pages[:1]):
                self.canvas.line(start, end, color, width=3)
            self.canvas.line((cx, cy - 7), (cx, cy + 10), color, width=3)

        def power(cx, cy, color, fill):
            scale = 1.2
            self.canvas.circle(cx, cy + scale, 9 * scale, None, outline=color, width=3 * scale)
            top = (cx, cy - 11 * scale)
            self.canvas.line(top, (cx, cy), fill, width=8 * scale)
            self.canvas.line(top, (cx, cy), color, width=3 * scale)

        def note(cx, cy, color, fill):
            self.canvas.circle(cx - 5, cy + 7, 5, color)
            self.canvas.line((cx - 1, cy + 7), (cx - 1, cy - 11), color, width=3)
            self.canvas.line((cx - 1, cy - 11), (cx + 8, cy - 6), color, width=3)
            if self.music_muted:
                self.canvas.line((cx - 12, cy + 12), (cx + 11, cy - 12), RED, width=3)

        def speaker(cx, cy, color, fill):
            if self.muted:
                self.canvas.line((cx + 4, cy - 4), (cx + 12, cy + 4), RED, width=3)
                self.canvas.line((cx + 4, cy + 4), (cx + 12, cy - 4), RED, width=3)
            else:
                angles = [step * pi / 24 for step in range(-8, 9)]
                for radius in (7, 12):
                    outer = [(cx + 1 + radius * cos(angle), cy + radius * sin(angle))
                             for angle in angles]
                    inner = [(cx + 1 + (radius - 2) * cos(angle), cy + (radius - 2) * sin(angle))
                             for angle in reversed(angles)]
                    self.canvas.polygon(outer + inner, color)
            self.canvas.polygon(((cx - 12, cy - 4), (cx - 7, cy - 4), (cx, cy - 10),
                                 (cx, cy + 10), (cx - 7, cy + 4), (cx - 12, cy + 4)), color)

        music_hint = (('開啟音樂', 'Enable music') if self.music_muted
                      else ('關閉音樂', 'Mute music'))
        sound_hint = (('開啟音效', 'Enable sound effects') if self.muted
                      else ('關閉音效', 'Mute sound effects'))
        shortcuts = (
            (GOLD, podium, self.open_leaderboard, ('排行榜', 'Leaderboard')),
            (BLUE, globe, self.toggle_language, ('切換成英文', 'Switch to 繁體中文')),
            (GREEN, book, self.open_encyclopedia, ('圖鑑', 'Encyclopedia')),
            (PURPLE, note, self.toggle_music, music_hint),
            (BLUE, speaker, self.toggle_mute, sound_hint),
            (RED, power, self.ask_to_quit, ('結束遊戲', 'Quit game')),
        )
        hovered_hint = focused_hint = None
        for cx, (accent, icon, action, hint) in zip(MENU_SHORTCUT_CENTERS, shortcuts):
            bounds = (cx - size // 2, y, size, size)
            _, focused, fill = self.button_surface(bounds, accent, rim=4)
            icon(cx, y + size // 2, GOLD if focused else accent, fill)
            self.buttons.append(Button(bounds, action))
            if focused:
                focused_hint = cx, accent, hint
            if inside(*self.pointer, bounds):
                hovered_hint = cx, accent, hint
        visible_hint = hovered_hint or focused_hint
        if visible_hint:
            cx, accent, hint = visible_hint
            self.pixel_frame((cx - 74, y - 33, 148, 26), FRAME_INK, accent, step=3)
            self.label(cx, y - 20, *hint, 13, TEXT, 'center')

    def cycle_game_speed(self):
        current = self.game_speeds.index(self.game_speed)
        self.game_speed = self.game_speeds[(current + 1) % len(self.game_speeds)]

    def move_button_focus(self, direction):
        if self.drawn_phase != self.game.phase or not self.buttons:
            self.focused_button_index = None
            return
        if self.focused_button_index is None:
            self.focused_button_index = 0 if direction > 0 else len(self.buttons) - 1
        else:
            self.focused_button_index = (
                self.focused_button_index + direction
            ) % len(self.buttons)
        if self.game.phase == 'encyclopedia':
            profile_count = len(self.encyclopedia_profiles())
            if self.focused_button_index < 3:
                self.encyclopedia_focus_area = 'category'
                self.encyclopedia_focus_category = self.focused_button_index
            elif self.focused_button_index < 3 + profile_count:
                self.encyclopedia_focus_area = 'profile'
                self.encyclopedia_focus_profile = self.focused_button_index - 3
            else:
                self.encyclopedia_focus_area = 'back'

    def move_title_focus(self, direction):
        if self.drawn_phase != 'title' or not self.buttons:
            return
        if self.focused_button_index is None:
            self.focused_button_index = 0
            return
        neighbors = {
            0: {'left': 2, 'right': 1, 'up': 5, 'down': 3},
            1: {'left': 0, 'right': 2, 'up': 6, 'down': 4},
            2: {'left': 1, 'right': 0, 'up': 10, 'down': 4},
            3: {'left': 4, 'right': 4, 'up': 0, 'down': 0},
            4: {'left': 3, 'right': 3, 'up': 2, 'down': 2},
            5: {'left': 10, 'right': 6, 'down': 0},
            6: {'left': 5, 'right': 7, 'down': 1},
            7: {'left': 6, 'right': 8, 'down': 1},
            8: {'left': 7, 'right': 9, 'down': 1},
            9: {'left': 8, 'right': 10, 'down': 2},
            10: {'left': 9, 'right': 5, 'down': 2},
        }
        if self.choosing_training:
            index = self.focused_button_index
            if direction in ('left', 'right') and index < 3:
                step = -1 if direction == 'left' else 1
                self.focused_button_index = (index + step) % 3
            elif direction in ('up', 'down'):
                self.focused_button_index = 0 if index == 3 else 3
            return
        if self.choosing_difficulty:
            neighbors = {
                0: {'left': 1, 'right': 1, 'up': 2, 'down': 2},
                1: {'left': 0, 'right': 0, 'up': 2, 'down': 2},
                2: {'left': 0, 'right': 1, 'up': 0, 'down': 0},
            }
        current = self.focused_button_index
        self.focused_button_index = neighbors.get(current, {}).get(direction, current)

    def move_dialog_focus(self, direction):
        if (self.game.phase != 'pause' or self.drawn_phase != 'pause'
                or not self.buttons):
            return
        step = -1 if direction in ('left', 'up') else 1
        current = self.focused_button_index
        if current is None or not 0 <= current < len(self.buttons):
            self.focused_button_index = 0 if step > 0 else len(self.buttons) - 1
            return
        self.focused_button_index = (current + step) % len(self.buttons)

    def run_button_action(self, action):
        play_click = self.game.phase != 'prepare'
        action()
        self.button_click_pending |= play_click

    def activate_focused_button(self):
        if (self.developer_open or self.drawn_phase != self.game.phase
                or self.focused_button_index is None
                or self.focused_button_index >= len(self.buttons)):
            return False
        if (self.game.phase == 'prepare'
                and self.focused_button_index == self.prepare_defense_button_start
                + PREP_NEXT_WAVE):
            return False
        if (self.game.phase == 'prepare'
                and self.prepare_defense_button_start <= self.focused_button_index
                < self.prepare_defense_button_start + PREP_NEXT_WAVE):
            self.game.selected_pad = self.prepare_focused_pad
        self.run_button_action(self.buttons[self.focused_button_index].action)
        self.advance_tutorial()
        return True

    def visible_pads(self):
        if self.game.mode == 'endless' or self.game.difficulty == 'hard':
            return self.game.pads
        return self.game.pads[:len(PADS)]

    def move_pad_selection(self, direction=1):
        count = len(self.visible_pads())
        self.prepare_focused_pad = (self.prepare_focused_pad + direction) % count
        self.game.selected_pad = self.prepare_focused_pad
        self.prepare_focus_area = 'pad'
        self.prepare_selection_active = True
        self.focused_button_index = (
            self.prepare_defense_button_start + self.prepare_focused_defense_kind
        )
        self.complete_tutorial_pad_selection()

    def move_defense_selection(self, direction):
        start = self.prepare_defense_button_start
        repair_index = start + PREP_REPAIR
        focus_order = range(start, start + PREP_NEXT_WAVE + 1)
        if self.prepare_focus_area == 'pad':
            next_focus = self.prepare_focused_defense_kind
        else:
            try:
                current = focus_order.index(self.focused_button_index)
                next_focus = (current + direction) % len(focus_order)
            except ValueError:
                next_focus = 0
        self.focused_button_index = focus_order[next_focus]
        if self.focused_button_index < repair_index:
            self.prepare_focused_defense_kind = self.focused_button_index - start
            self.prepare_focus_area = 'controls'
            self.prepare_selection_active = True
        else:
            self.prepare_focus_area = 'buttons'
            self.prepare_selection_active = False

    def build_defense(self, kind):
        if not self.developer_open and self.tutorial_allows(TUTORIAL_BUILD):
            self.game.selected_pad = self.prepare_focused_pad
            self.selected_defense_kind = kind
            self.prepare_selection_active = False
            self.prepare_focused_defense_kind = kind
            self.reveal_defense(kind)
            if self.focused_button_index is not None:
                self.focused_button_index = self.prepare_defense_button_start + kind
            self.game.build(kind)

    def repair_auditorium(self):
        if not self.developer_open and self.tutorial_allows(TUTORIAL_REPAIR):
            self.game.repair()

    def upgrade_selected_tower(self):
        if not self.developer_open and self.tutorial_allows(TUTORIAL_UPGRADE):
            self.game.upgrade_tower()

    def stop_melee_sound(self):
        if self.melee_sound is not None:
            self.melee_sound.fadeout(45)

    def perform_melee(self):
        if self.drill is not None:
            return
        if self.game.manual_attack() and self.melee_sound is not None and not self.muted:
            self.stop_melee_sound()
            self.melee_sound.play()

    def stop_sounds(self):
        self.stop_melee_sound()
        self.game.sounds.clear()
        if self.sound_bank is not None:
            self.sound_bank.stop()

    def toggle_music(self):
        self.music_muted = not self.music_muted

    def toggle_mute(self):
        self.muted = not self.muted
        if self.muted:
            self.stop_sounds()
        if self.game.phase != 'pause':
            self.game.message(*(('音效已關閉', 'Sound off') if self.muted else ('音效已開啟', 'Sound on')))

    @property
    def in_main_menu(self):
        phase = self.game.phase
        return (phase in ('title', 'help')
                or phase == 'leaderboard' and self.leaderboard_return_phase == 'title'
                or phase == 'encyclopedia' and self.encyclopedia_return_phase == 'title')

    def add_menu_sounds(self):
        """Compare the menu with the last frame, so keys and mouse sound alike."""
        page = (self.game.phase, self.choosing_difficulty, self.choosing_training,
                self.exit_confirmation, self.canvas.chinese)
        focus = (self.focused_button_index, self.encyclopedia_category,
                 self.encyclopedia_focus_area, self.encyclopedia_focus_profile)
        previous, self.menu_state = self.menu_state, (self.in_main_menu, page, focus)
        if previous is None or not previous[0]:
            return
        if page != previous[1]:
            # A new page places its own focus on the next frame, which is not a key press.
            self.menu_state = self.in_main_menu, page, None
        elif previous[2] is not None and focus != previous[2]:
            self.game.sounds.add('menu_move')

    def play_sounds(self, dt):
        """Play the cues raised by the game since the last frame."""
        self.add_menu_sounds()
        if self.button_click_pending:
            self.game.sounds.add('menu_click')
            self.button_click_pending = False
        if self.sound_bank is not None:
            held = (self.game.phase in ('pause', 'encyclopedia') and not self.in_main_menu
                    or self.game.phase == 'leaderboard' and self.leaderboard_return_phase == 'pause'
                    or self.developer_open)
            self.sound_bank.update(dt, self.game.sounds, paused=held, muted=self.muted,
                                   focused=self.window_focused, music_muted=self.music_muted)
        self.game.sounds.clear()

    def reset_session_controls(self):
        self.stop_sounds()
        self.training = False
        self.choosing_training = False
        self.drill = None
        self.choosing_drill = None
        self.shown_relic_choices = None
        self.dash_requested = False
        self.scene = SceneEffects()
        self.recorded_score_id = None
        self.keys.clear()
        self.fire_held = False
        self.crosshair_flash = 0.0
        self.developer_open = False
        self.developer_placing_enemy = False
        self.developer_slide = 0.0
        self.focus_hold_elapsed.clear()
        self.focus_repeat_elapsed.clear()
        self.focus_paused = False
        self.game_speed = 1.0
        self.endless_zoom = self.endless_zoom_target = 0.0
        self.base_damage_flash = 0.0
        self.selected_defense_kind = 0
        self.prepare_selection_active = False
        self.prepare_focus_area = None
        self.prepare_focused_defense_kind = 0
        self.demolition_request = None
        self.choosing_difficulty = False
        self.event_alert = None
        self.defense_scroll = self.defense_scroll_target = 0.0
        self.scroll_grab = None
        self.defense_drag = None
        self.defense_dragging = False
        self.tutorial_shown_step = None
        self.tutorial_transition_left = 0.0

    def start(self, difficulty='normal', *, mode='standard'):
        self.reset_session_controls()
        self.game.reset(difficulty, mode=mode)
        self.tutorial_step = None

    def start_hard(self):
        self.start('hard')

    def start_endless(self):
        self.start(mode='endless')

    def choose_training(self):
        self.game.phase = 'title'
        self.choosing_training = True
        self.choosing_drill = None
        self.buttons.clear()
        self.focused_button_index = 0

    def choose_shooting_difficulty(self):
        self.choose_training()
        self.choosing_drill = 'shooting'

    def choose_movement_difficulty(self):
        self.choose_training()
        self.choosing_drill = 'movement'

    def start_training(self, drill=None, difficulty=0):
        self.start_endless()
        self.training = True
        if drill is not None:
            self.drill = TrainingDrill(drill, difficulty)
            self.drill.start(self.game)
            if drill == 'movement':
                self.endless_zoom = self.endless_zoom_target = 0.6
            return
        self.game.parts = self.game.energy = 100
        self.game.dev_toggle_invincible()
        self.game.opening_age = None
        self.game.message('關閉控制台即可建造，或選擇自由對練',
                          'Close the controls to build, or choose Free practice')
        self.set_developer_open(True)

    def restart(self):
        if self.drill is not None:
            self.start_training(self.drill.kind, self.drill.difficulty)
        elif self.training:
            self.start_training()
        elif self.game.tutorial_active:
            self.start_tutorial()
        else:
            self.start(self.game.difficulty, mode=self.game.mode)

    def choose_difficulty(self):
        self.choosing_difficulty = True
        self.buttons.clear()
        self.focused_button_index = 0

    def back_to_mode_selection(self):
        self.choosing_training = False
        self.choosing_drill = None
        self.choosing_difficulty = False
        self.buttons.clear()
        self.focused_button_index = 0

    def select_relic(self, slot):
        if self.shown_relic_choices is not self.game.relics.choices:
            return
        if self.game.relics.choose(self.game, slot):
            self.shown_relic_choices = None
            self.focused_button_index = None
            self.buttons.clear()

    def select_player_upgrade(self, slot=None):
        # A queued input must still refer to the cards last drawn on screen.
        if self.shown_upgrade_choices is not self.game.upgrade_choices:
            return
        changed = self.game.reroll_upgrades() if slot is None else self.game.choose_upgrade(slot)
        if changed:
            self.shown_upgrade_choices = None
            self.focused_button_index = None
            self.buttons.clear()

    def start_tutorial(self):
        self.reset_session_controls()
        self.game.begin_tutorial()
        self.tutorial_step = TUTORIAL_MOVE

    def complete_tutorial_pad_selection(self):
        if (self.game.tutorial_active and self.tutorial_step == TUTORIAL_PAD
                and self.game.towers[self.prepare_focused_pad] is None):
            self.tutorial_transition_left = TUTORIAL_TRANSITION_DELAY

    @property
    def tutorial_input_locked(self):
        return (self.game.tutorial_active and self.game.phase in ('combat', 'prepare')
                and (self.tutorial_transition_left > 0
                     or self.tutorial_shown_step != self.tutorial_step))

    def tutorial_allows(self, step):
        if not self.game.tutorial_active:
            return True
        if self.tutorial_input_locked:
            return False
        if self.tutorial_step == step:
            return True
        self.game.message('請完成目前標示的練習', 'Complete the highlighted tutorial action', error=True)
        return False

    def advance_tutorial(self):
        """Start the pause after the player meets the current goal."""
        game = self.game
        if (not game.tutorial_active or game.phase not in ('combat', 'prepare')
                or self.tutorial_input_locked):
            return
        step = self.tutorial_step
        if (
            (step == TUTORIAL_MOVE and game.tutorial_moved)
            or (step == TUTORIAL_MELEE and game.tutorial_hit)
            or (step == TUTORIAL_GATHER and game.parts and game.energy)
            or (step == TUTORIAL_BUILD and any(game.towers))
            or (step == TUTORIAL_UPGRADE and any(tower and tower.upgraded for tower in game.towers))
            or (step == TUTORIAL_REPAIR and game.base_hp == MAX_BASE_HP)
        ):
            self.tutorial_transition_left = TUTORIAL_TRANSITION_DELAY

    def finish_tutorial_transition(self):
        game = self.game
        self.focus_hold_elapsed.clear()
        self.focus_repeat_elapsed.clear()
        self.tutorial_step += 1
        if self.tutorial_step == TUTORIAL_MELEE:
            game.spawn_tutorial_target()
        elif self.tutorial_step == TUTORIAL_PAD:
            # Supply enough practice resources to try any defense.
            game.parts = max(defense.cost[0] for defense in DEFENSES)
            game.energy = max(defense.cost[1] for defense in DEFENSES)
            game.phase = 'prepare'
        elif self.tutorial_step == TUTORIAL_UPGRADE:
            parts, energy = UPGRADE_COSTS[0]
            game.parts = max(game.parts, parts)
            game.energy = max(game.energy, energy)
        elif self.tutorial_step == TUTORIAL_REPAIR:
            game.base_hp = MAX_BASE_HP - REPAIR_HP
            game.parts = max(game.parts, game.repair_cost)

    def start_next_wave(self):
        self.prepare_selection_active = False
        if self.drill is not None:
            return
        if self.game.tutorial_active:
            if not self.tutorial_allows(TUTORIAL_START):
                return
            self.start()
            self.game.message('教學完成，正式第一波開始',
                              'Tutorial complete. A fresh game begins at Wave 1')
            return
        self.game.advance_wave()

    def title(self):
        self.stop_sounds()
        self.keys.clear()
        self.back_to_mode_selection()
        self.game.phase = 'title'

    def help(self):
        self.game.phase = 'help'

    def open_leaderboard(self):
        self.leaderboard_return_phase = self.game.phase
        drill = self.drill if self.game.phase == 'training_result' else None
        self.leaderboard_difficulty = drill.difficulty if drill else 0
        self.select_leaderboard_tab(drill.kind if drill else 'endless')
        self.game.phase = 'leaderboard'

    def select_leaderboard_difficulty(self, difficulty):
        self.leaderboard_difficulty = difficulty
        self.select_leaderboard_tab(self.leaderboard_tab)

    def select_leaderboard_tab(self, tab):
        self.leaderboard_tab = tab
        self.leaderboard_error = False
        try:
            self.leaderboard_scores = (self.leaderboard.top() if tab == 'endless'
                                       else self.leaderboard.top_training(tab, self.leaderboard_difficulty))
        except LeaderboardUnavailable:
            self.leaderboard_scores = ()
            self.leaderboard_error = True

    def close_leaderboard(self):
        self.game.phase = self.leaderboard_return_phase

    @property
    def score_input_bounds(self):
        return SCORE_NAME_BOUNDS if self.game.phase == 'score_entry' and self.score_name_focused else None

    @property
    def can_record_score(self):
        game = self.game
        return (game.mode == 'endless' and not game.tutorial_active
                and not game.used_developer_tools and self.recorded_score_id is None)

    @property
    def can_record_training_score(self):
        return self.drill is not None and self.recorded_score_id is None

    def open_score_entry(self):
        phase = self.game.phase
        if not ((phase == 'loss' and self.can_record_score)
                or (phase == 'training_result' and self.can_record_training_score)):
            return
        self.score_entry_return_phase = phase
        self.score_name = ''
        self.score_name_focused = False
        self.score_composition = ''
        self.score_ime_committed = False
        self.score_save_error = False
        self.game.phase = 'score_entry'

    def close_score_entry(self):
        self.score_name_focused = False
        self.score_composition = ''
        self.game.phase = self.score_entry_return_phase

    def score_text_input(self, text):
        if self.score_input_bounds is None:
            return
        # Enter can confirm an IME candidate in the same event batch.
        self.score_ime_committed |= bool(self.score_composition) or not text.isascii()
        self.score_composition = ''
        new_text = ''.join(character for character in text if character.isprintable())
        self.score_name = (self.score_name + new_text)[:SCORE_NAME_LIMIT]
        self.score_save_error = False

    def score_text_editing(self, text):
        if self.score_input_bounds is not None:
            self.score_composition = text

    def handle_score_key(self, key):
        if key == 'tab':
            self.focus_hold_elapsed[key] = 0.0
            self.focus_repeat_elapsed[key] = 0.0
            self.repeat_focus_navigation(key)
        elif not self.score_composition:
            if key == 'escape':
                self.run_button_action(self.close_score_entry)
            elif key == 'backspace' and self.score_name_focused:
                self.score_name = self.score_name[:-1]
                self.score_save_error = False
            elif key == 'enter' and not self.score_ime_committed:
                self.activate_focused_button()

    def run_score(self):
        game = self.game
        return endless_score(game.endless_cleared, game.elapsed, game.kills, game.stats)

    def save_score(self):
        training_result = self.score_entry_return_phase == 'training_result'
        eligible = self.can_record_training_score if training_result else self.can_record_score
        if self.game.phase != 'score_entry' or not eligible or self.score_composition:
            return
        game = self.game
        name = self.score_name.strip() or self.word('玩家', 'Player')
        try:
            if training_result:
                drill = self.drill
                self.recorded_score_id = self.leaderboard.add_training(
                    name, drill.kind, drill.difficulty, drill.result_score(game.kills),
                    accuracy=drill.accuracy(game.kills), elapsed=drill.elapsed, hits_taken=drill.hits_taken,
                )
            else:
                self.recorded_score_id = self.leaderboard.add(
                    name, game.endless_cleared, game.base_hp, score=self.run_score(),
                )
        except LeaderboardUnavailable:
            self.score_save_error = True
            return
        self.close_score_entry()
        self.open_leaderboard()

    def open_encyclopedia(self):
        self.encyclopedia_return_phase = self.game.phase
        self.encyclopedia_category = 0
        self.encyclopedia_index = 0
        self.encyclopedia_focus_area = 'category'
        self.encyclopedia_focus_category = 0
        self.encyclopedia_focus_profile = 0
        self.game.phase = 'encyclopedia'

    def close_encyclopedia(self):
        self.game.phase = self.encyclopedia_return_phase

    def set_encyclopedia_category(self, category):
        self.encyclopedia_category = category
        self.encyclopedia_index = 0
        self.encyclopedia_focus_area = 'category'
        self.encyclopedia_focus_category = category
        self.encyclopedia_focus_profile = 0

    def select_encyclopedia_profile(self, index):
        self.encyclopedia_index = index
        self.encyclopedia_focus_area = 'profile'
        self.encyclopedia_focus_profile = index

    def move_encyclopedia_selection(self, direction):
        count = len(self.encyclopedia_profiles())
        self.select_encyclopedia_profile(
            (self.encyclopedia_index + direction) % count
        )

    def move_encyclopedia_category(self, direction):
        self.encyclopedia_focus_area = 'category'
        self.encyclopedia_focus_category = (
            self.encyclopedia_focus_category + direction
        ) % 3
        self.focused_button_index = self.encyclopedia_focus_category

    def focus_encyclopedia_profiles(self, direction=0):
        base_index = (
            self.encyclopedia_focus_profile
            if self.encyclopedia_focus_area == 'profile'
            else self.encyclopedia_index
        )
        self.encyclopedia_focus_area = 'profile'
        count = len(self.encyclopedia_profiles())
        self.encyclopedia_focus_profile = (
            base_index + direction
        ) % count
        self.focused_button_index = 3 + self.encyclopedia_focus_profile

    def focus_encyclopedia_back_button(self):
        self.encyclopedia_focus_area = 'back'
        self.focused_button_index = 3 + len(self.encyclopedia_profiles())

    def return_focus_to_encyclopedia_category(self):
        self.encyclopedia_focus_area = 'category'
        self.encyclopedia_focus_category = self.encyclopedia_category
        self.focused_button_index = self.encyclopedia_focus_category

    def begin_confirmation(self):
        # A key held before the dialog opened must not select Confirm.
        self.focus_hold_elapsed.clear()
        self.focus_repeat_elapsed.clear()
        self.focused_button_index = 0
        self.buttons.clear()

    def ask_to_quit(self):
        self.exit_confirmation = True
        self.begin_confirmation()

    def cancel_quit(self):
        self.exit_confirmation = False
        self.focused_button_index = 0
        self.buttons.clear()

    def confirm_quit(self):
        self.quit_requested = True

    @property
    def confirmation_open(self):
        return self.exit_confirmation or self.demolition_request is not None

    def ask_demolition(self):
        game = self.game
        if game.phase != 'prepare':
            return
        if game.tutorial_active:
            game.message('拆除功能會在正式遊戲開放', 'Dismantling is available in a live game', error=True)
            return
        index = self.prepare_focused_pad
        tower = game.towers[index]
        if tower is None:
            game.message('請先選擇已建造的設施', 'Select a built defense first', error=True)
            return
        self.demolition_request = index, tower
        self.begin_confirmation()

    def cancel_demolition(self):
        self.demolition_request = None
        self.focused_button_index = self.prepare_defense_button_start + PREP_DEMOLISH
        self.buttons.clear()

    def confirm_demolition(self):
        if self.demolition_request is None:
            return
        index, tower = self.demolition_request
        self.cancel_demolition()
        if self.game.towers[index] is tower:
            self.game.demolish_tower(index)

    def pause(self):
        self.stop_melee_sound()
        self.release_pointer()
        if self.game.phase in ('combat', 'prepare'):
            self.before_pause = self.game.phase
            self.game.phase = 'pause'
            self.focus_paused = False

    def focus_lost(self):
        self.window_focused = False
        self.crosshair_flash = 0.0
        self.stop_melee_sound()
        self.release_pointer()
        if self.demolition_request is not None:
            self.cancel_demolition()
        # The developer panel already suspends play and must survive focus changes.
        if not self.developer_open and self.game.phase in ('combat', 'prepare'):
            self.before_pause = self.game.phase
            self.game.phase = 'pause'
            self.focus_paused = True
        self.keys.clear()
        self.focus_hold_elapsed.clear()
        self.focus_repeat_elapsed.clear()
        self.score_composition = ''

    def resume(self):
        self.game.phase = self.before_pause
        self.focus_paused = False

    def focus_gained(self):
        self.window_focused = True
        if self.focus_paused:
            self.resume()

    def key_down(self, key):
        if self.game.phase == 'loss' and self.scene.loss_age < LOSS_END:
            return
        score_dialog = self.game.phase == 'score_entry'
        if score_dialog and key not in ('tab', 'enter', 'escape', 'backspace',
                                       'shift', 'left shift', 'right shift'):
            return
        if key in self.keys:
            return
        self.keys.add(key)
        if score_dialog:
            self.handle_score_key(key)
            return
        if key == 'm':
            self.toggle_mute()
            return
        if (key == 'f3' and self.drill is None and not self.confirmation_open
                and self.game.phase in ('combat', 'prepare', 'upgrade')):
            self.set_developer_open(not self.developer_open)
            return
        if self.tutorial_input_locked and key != 'escape':
            return
        if self.developer_open:
            if key == 'escape':
                if self.developer_placing_enemy:
                    self.developer_placing_enemy = False
                elif self.developer_slide == 0:
                    self.set_developer_open(False)
            elif key == 'i':
                self.game.dev_toggle_invincible()
            elif (key == 'f' and self.training and not self.developer_placing_enemy
                  and self.game.phase in ('combat', 'prepare')):
                self.toggle_training_practice()
            elif key in ('+', '=', 'kp_plus'):
                self.adjust_developer_resources(self.developer_resource_step,
                                                self.developer_resource_step)
            elif key in ('-', 'kp_minus'):
                self.adjust_developer_resources(-self.developer_resource_step,
                                                -self.developer_resource_step)
            elif key in ('left bracket', '['):
                self.developer_set_wave(self.game.wave - 1)
            elif key in ('right bracket', ']'):
                self.developer_set_wave(self.game.wave + 1)
            elif key == 'left':
                self.cycle_developer_enemy(-1)
            elif key == 'right':
                self.cycle_developer_enemy(1)
            elif key == 'p':
                self.toggle_developer_placement()
            return
        if key in ('shift', 'left shift', 'right shift'):
            self.reset_focus_repeat_delay()
        phase = self.game.phase
        if self.is_focus_repeat_key(key):
            self.focus_hold_elapsed[key] = 0.0
            self.focus_repeat_elapsed[key] = 0.0
        if self.confirmation_open:
            if key == 'escape':
                if self.exit_confirmation:
                    self.cancel_quit()
                else:
                    self.cancel_demolition()
            elif key in ('enter', 'space'):
                confirm = self.focused_button_index == 1
                if self.exit_confirmation:
                    action = self.confirm_quit if confirm else self.cancel_quit
                else:
                    action = self.confirm_demolition if confirm else self.cancel_demolition
                self.run_button_action(action)
            else:
                self.repeat_focus_navigation(key)
            return
        if key == 'tab':
            if self.game.phase == 'prepare':
                self.prepare_focus_area = 'buttons'
                self.prepare_selection_active = False
            shifted = bool(self.keys & {'shift', 'left shift', 'right shift'})
            self.move_button_focus(-1 if shifted else 1)
            return
        if key == 'enter' and self.activate_focused_button():
            return
        if key == 'space' and phase != 'combat' and self.activate_focused_button():
            return
        if phase == 'title':
            if key in ('up', 'down', 'left', 'right'):
                self.move_title_focus(key)
            elif key == 'escape' and (self.choosing_difficulty or self.choosing_training):
                self.run_button_action(self.choose_training if self.choosing_drill else self.back_to_mode_selection)
            elif key == 'h' and not (self.choosing_difficulty or self.choosing_training):
                self.run_button_action(self.help)
        elif phase == 'help':
            if key == 'escape':
                self.run_button_action(self.title)
        elif phase == 'leaderboard':
            if key in ('escape', 'enter'):
                self.run_button_action(self.close_leaderboard)
        elif phase == 'encyclopedia':
            if key == 'escape':
                self.run_button_action(self.close_encyclopedia)
            elif key == 'up':
                if self.encyclopedia_focus_area == 'back':
                    self.focus_encyclopedia_profiles()
                else:
                    self.return_focus_to_encyclopedia_category()
            elif key == 'down':
                if self.encyclopedia_focus_area == 'category':
                    self.focus_encyclopedia_profiles()
                elif self.encyclopedia_focus_area == 'profile':
                    self.focus_encyclopedia_back_button()
            elif key == 'left':
                if self.encyclopedia_focus_area == 'category':
                    self.move_encyclopedia_category(-1)
                else:
                    self.focus_encyclopedia_profiles(-1)
            elif key == 'right':
                if self.encyclopedia_focus_area == 'category':
                    self.move_encyclopedia_category(1)
                else:
                    self.focus_encyclopedia_profiles(1)
            elif key in ('1', '2', '3'):
                self.focused_button_index = None
                self.run_button_action(lambda: self.set_encyclopedia_category(int(key) - 1))
        elif phase in ('combat', 'prepare'):
            if key == 'escape':
                self.run_button_action(self.pause)
            elif key == 'q' and self.drill is None:
                self.run_button_action(self.cycle_game_speed)
            elif phase == 'combat' and key == 'space':
                self.perform_melee()
            elif phase == 'combat' and key in ('shift', 'left shift', 'right shift', 'shift_l', 'shift_r'):
                self.dash_requested = True
            elif phase == 'prepare':
                if key == 'backspace':
                    self.start_next_wave()
                elif key == 'up':
                    self.move_defense_selection(-1)
                elif key == 'down':
                    self.move_defense_selection(1)
                elif key == 'left':
                    self.move_pad_selection(-1)
                elif key == 'right':
                    self.move_pad_selection(1)
                elif key == 'enter':
                    if self.prepare_focus_area not in ('buttons', None):
                        self.game.selected_pad = self.prepare_focused_pad
                        self.build_defense(self.prepare_focused_defense_kind)
                    elif self.prepare_selection_active:
                        self.game.selected_pad = self.prepare_focused_pad
                        self.build_defense(self.prepare_focused_defense_kind)
                elif key == 'space' and self.prepare_focus_area in ('controls', 'pad'):
                    self.game.selected_pad = self.prepare_focused_pad
                    self.build_defense(self.prepare_focused_defense_kind)
                elif key == 'r':
                    self.repair_auditorium()
                elif key == 'u':
                    self.upgrade_selected_tower()
                elif key == 'delete':
                    self.ask_demolition()
                elif key == 'p':
                    self.move_pad_selection()
                elif key in ('1', '2', '3', '4', '5', '6'):
                    self.build_defense(int(key) - 1)
            self.advance_tutorial()
        elif phase == 'relic':
            if key in ('1', '2', '3'):
                self.run_button_action(lambda: self.select_relic(int(key) - 1))
            elif key in ('left', 'right', 'up', 'down'):
                self.move_button_focus(-1 if key in ('left', 'up') else 1)
        elif phase == 'upgrade' and key == 'r':
            self.run_button_action(self.select_player_upgrade)
        elif phase == 'upgrade' and key in ('1', '2', '3'):
            self.run_button_action(lambda: self.select_player_upgrade(int(key) - 1))
        elif phase == 'pause':
            if key in ('up', 'down', 'left', 'right'):
                self.move_dialog_focus(key)
            elif key in ('escape', 'enter'):
                self.run_button_action(self.resume)
            elif key == 'r':
                self.run_button_action(self.restart)
        elif phase == 'training_result':
            if key in ('r', 'backspace'):
                self.run_button_action(self.restart)
            elif key == 'escape':
                self.run_button_action(self.choose_training)
        elif phase in ('win', 'loss'):
            if key in ('r', 'enter'):
                self.run_button_action(self.restart)
            elif key == 'escape':
                self.run_button_action(self.title)

    def key_up(self, key):
        self.keys.discard(key)
        self.focus_hold_elapsed.pop(key, None)
        self.focus_repeat_elapsed.pop(key, None)
        if key in ('shift', 'left shift', 'right shift'):
            self.reset_focus_repeat_delay()

    def reset_focus_repeat_delay(self):
        for key in self.keys & {'tab', 'up', 'down', 'left', 'right'}:
            if key in self.focus_hold_elapsed:
                self.focus_hold_elapsed[key] = 0.0
                self.focus_repeat_elapsed[key] = 0.0

    def is_focus_repeat_key(self, key):
        if key == 'tab':
            return True
        if key not in ('up', 'down', 'left', 'right'):
            return False
        return self.confirmation_open or self.game.phase in (
            'title', 'encyclopedia', 'prepare', 'pause'
        )

    def repeat_focus_navigation(self, key):
        if self.confirmation_open:
            if key in ('up', 'down', 'left', 'right', 'tab'):
                self.focused_button_index = 1 - (self.focused_button_index or 0)
            return
        if key == 'tab':
            if self.game.phase == 'prepare':
                self.prepare_focus_area = 'buttons'
                self.prepare_selection_active = False
            shifted = bool(self.keys & {'shift', 'left shift', 'right shift'})
            self.move_button_focus(-1 if shifted else 1)
        elif self.game.phase == 'title':
            self.move_title_focus(key)
        elif self.game.phase == 'encyclopedia':
            if key == 'up':
                if self.encyclopedia_focus_area == 'back':
                    self.focus_encyclopedia_profiles()
                else:
                    self.return_focus_to_encyclopedia_category()
            elif key == 'down':
                if self.encyclopedia_focus_area == 'category':
                    self.focus_encyclopedia_profiles()
                elif self.encyclopedia_focus_area == 'profile':
                    self.focus_encyclopedia_back_button()
            elif key in ('left', 'right'):
                direction = -1 if key == 'left' else 1
                if self.encyclopedia_focus_area == 'category':
                    self.move_encyclopedia_category(direction)
                else:
                    self.focus_encyclopedia_profiles(direction)
        elif self.game.phase == 'prepare':
            if key == 'up':
                self.move_defense_selection(-1)
            elif key == 'down':
                self.move_defense_selection(1)
            elif key == 'left':
                self.move_pad_selection(-1)
            elif key == 'right':
                self.move_pad_selection(1)
        elif self.game.phase == 'pause':
            self.move_dialog_focus(key)

    def update_focus_key_repeat(self, dt):
        dt = min(dt, 0.05)
        held_navigation_keys = self.keys & {
            'tab', 'up', 'down', 'left', 'right'
        }
        if len(held_navigation_keys) > 1:
            # Modifiers such as Shift do not count as navigation keys, so
            # Shift+Tab remains eligible while two navigation keys do not.
            for key in held_navigation_keys:
                if key in self.focus_hold_elapsed:
                    self.focus_hold_elapsed[key] = 0.0
                    self.focus_repeat_elapsed[key] = 0.0
            return
        for key in tuple(self.focus_hold_elapsed):
            if key not in self.keys or not self.is_focus_repeat_key(key):
                self.focus_hold_elapsed.pop(key, None)
                self.focus_repeat_elapsed.pop(key, None)
                continue
            held = self.focus_hold_elapsed[key]
            if held < self.focus_repeat_delay:
                held = min(self.focus_repeat_delay, held + dt)
                self.focus_hold_elapsed[key] = held
                if held >= self.focus_repeat_delay:
                    self.repeat_focus_navigation(key)
            else:
                elapsed = self.focus_repeat_elapsed[key] + dt
                if elapsed >= self.focus_repeat_interval:
                    elapsed %= self.focus_repeat_interval
                    self.repeat_focus_navigation(key)
                self.focus_repeat_elapsed[key] = elapsed

    def endless_camera(self):
        game = self.game
        zoom_out = self.endless_zoom * (1 - self.scene.focus_progress)
        return Camera.follow(FIELD, game.field, *self.scene.camera_target(game), zoom_out)

    def reveal_defense(self, index):
        if 0 <= index < len(DEFENSES):
            top = index * DEFENSE_STRIDE
            bottom = top + DEFENSE_STRIDE
            offset = min(top, max(self.defense_scroll_target, bottom - DEFENSE_LIST[3]))
            self.defense_scroll_target = max(0, min(DEFENSE_SCROLL_LIMIT, offset))

    def scroll_defenses(self, offset, *, immediate=False):
        self.defense_scroll_target = max(0, min(DEFENSE_SCROLL_LIMIT, offset))
        if immediate:
            self.defense_scroll = self.defense_scroll_target
        self.clear_prepare_focus()

    def scroll_endless_zoom(self, steps):
        if self.scroll_grab is not None or self.defense_drag is not None:
            return
        if (self.game.phase == 'prepare' and inside(*self.pointer, DEFENSE_LIST)
                and not self.confirmation_open and not self.developer_open):
            if not self.tutorial_input_locked:
                self.scroll_defenses(self.defense_scroll_target - steps * DEFENSE_STRIDE)
            return
        if (self.game.mode == 'endless' and self.game.phase in ('combat', 'prepare')
                and not self.confirmation_open and not self.developer_open):
            self.endless_zoom_target = max(0.0, min(1.0, self.endless_zoom_target - steps * 0.16))

    def endless_aim(self, x, y):
        if self.drill is not None and self.drill.kind == 'movement':
            return None
        game = self.game
        if game.mode != 'endless' or game.phase != 'combat' or self.developer_open:
            return None
        camera = self.endless_camera()
        if self.drill is not None:
            return camera.to_world(x, y) if inside(x, y, camera.screen_bounds) else None
        return self.endless_world_point(x, y, camera)

    @staticmethod
    def endless_world_point(x, y, camera):
        if not inside(x, y, camera.screen_bounds) or inside(x, y, minimap_bounds(FIELD)):
            return None
        return camera.to_world(x, y)

    def thumb_geometry(self):
        _, top, _, height = DEFENSE_SCROLLBAR
        thumb = round(height * height / (len(DEFENSES) * DEFENSE_STRIDE))
        travel = height - thumb
        offset = travel * self.defense_scroll / DEFENSE_SCROLL_LIMIT
        return top + offset, thumb, travel

    def move_pointer(self, x, y):
        if self.game.phase == 'relic' and self.pointer != (x, y):
            self.focused_button_index = None
        self.pointer = (x, y)
        if self.scroll_grab is None and self.defense_drag is None:
            return
        if self.game.phase != 'prepare' or self.confirmation_open or self.developer_open:
            self.release_pointer()
            return
        if self.scroll_grab is not None:
            _, _, travel = self.thumb_geometry()
            offset = (y - DEFENSE_SCROLLBAR[1] - self.scroll_grab) / travel
            self.scroll_defenses(offset * DEFENSE_SCROLL_LIMIT, immediate=True)
        elif self.defense_drag is not None:
            press_x, press_y, offset, _ = self.defense_drag
            if self.defense_dragging or distance(x, y, press_x, press_y) >= 5:
                self.defense_dragging = True
                self.scroll_defenses(offset + press_y - y, immediate=True)

    def release_pointer(self, x=None, y=None):
        if (self.scroll_grab is not None or self.defense_drag is not None) and x is not None and y is not None:
            self.move_pointer(x, y)
        drag, moved = self.defense_drag, self.defense_dragging
        self.scroll_grab = self.defense_drag = None
        self.defense_dragging = self.fire_held = False
        if (drag is not None and not moved and x is not None and y is not None
                and self.game.phase == self.drawn_phase == 'prepare'
                and not self.confirmation_open and not self.developer_open):
            _, _, _, kind = drag
            if kind is not None:
                index = self.prepare_defense_button_start + kind
                if index < len(self.buttons) and inside(x, y, self.buttons[index].bounds):
                    self.click_button(index)

    def clear_prepare_focus(self):
        self.focused_button_index = None
        self.prepare_focus_area = None
        self.prepare_selection_active = False

    def click(self, x, y, *, right=False):
        self.pointer = (x, y)
        if self.drawn_phase != self.game.phase or (self.tutorial_input_locked and not self.developer_open):
            return
        if right and (self.game.phase != 'combat' or self.confirmation_open or self.developer_open):
            return
        if self.confirmation_open:
            for button in self.buttons:
                if inside(x, y, button.bounds):
                    self.run_button_action(button.action)
                    break
            return
        if self.developer_open:
            self.click_developer(x, y)
            return
        if self.game.phase == 'prepare' and inside(x, y, DEFENSE_LIST):
            if right:
                return
            self.defense_scroll_target = self.defense_scroll
            if inside(x, y, DEFENSE_SCROLLBAR) and DEFENSE_SCROLL_LIMIT:
                thumb_y, thumb, _ = self.thumb_geometry()
                self.scroll_grab = y - thumb_y if thumb_y <= y < thumb_y + thumb else thumb / 2
                self.move_pointer(x, y)
            else:
                kind = next((index for index in range(len(DEFENSES))
                             if inside(x, y, self.defense_button_bounds(index))), None)
                self.defense_drag = (x, y, self.defense_scroll, kind)
            return
        for button_index in range(len(self.buttons) - 1, -1, -1):
            if inside(x, y, self.buttons[button_index].bounds):
                if not right:
                    self.click_button(button_index)
                return
        if self.game.phase == 'score_entry':
            self.score_name_focused = inside(x, y, SCORE_NAME_BOUNDS)
            if not self.score_name_focused:
                self.score_composition = ''
            return
        if not inside(x, y, FIELD):
            if self.game.phase == 'prepare':
                self.clear_prepare_focus()
            return
        camera = self.endless_camera() if self.game.mode == 'endless' else None
        if self.drill is not None:
            if not right and self.drill.kind == 'shooting':
                aim = self.endless_aim(x, y)
                if aim is not None:
                    self.fire_held = True
                    self.fire_at(aim, ignore_cooldown=True)
            return
        world_point = self.endless_world_point(x, y, camera) if camera else (x, y)
        if world_point is None:
            if self.game.phase == 'prepare':
                self.clear_prepare_focus()
            return
        if self.game.phase == 'combat':
            if self.game.mode == 'endless' and not right:
                self.fire_held = True
                self.fire_at(world_point)
            else:
                self.perform_melee()
            return
        if self.game.phase == 'prepare':
            x, y = world_point
            for index, (px, py) in enumerate(self.visible_pads()):
                if distance(x, y, px, py) <= PAD_HIT_RADIUS:
                    self.game.selected_pad = index
                    self.prepare_focused_pad = index
                    self.prepare_focused_defense_kind = self.selected_defense_kind
                    self.focused_button_index = (
                        self.prepare_defense_button_start
                        + self.prepare_focused_defense_kind
                    )
                    self.prepare_selection_active = False
                    self.prepare_focus_area = 'pad'
                    if not self.game.unlocked_pads[index]:
                        self.game.unlock_pad(index)
                    self.complete_tutorial_pad_selection()
                    self.advance_tutorial()
                    return
            self.clear_prepare_focus()

    def click_button(self, button_index):
        button = self.buttons[button_index]
        self.focused_button_index = None
        insufficient_build = False
        if self.game.phase == 'prepare':
            self.game.selected_pad = self.prepare_focused_pad
            self.prepare_focus_area = 'buttons'
            self.prepare_selection_active = False
            defense_index = button_index - self.prepare_defense_button_start
            if 0 <= defense_index < len(DEFENSES):
                cost = DEFENSES[defense_index].cost
                pad = self.game.selected_pad
                insufficient_build = (
                    self.game.unlocked_pads[pad]
                    and self.game.towers[pad] is None
                    and (self.game.parts < cost[0] or self.game.energy < cost[1])
                )
        self.run_button_action(button.action)
        if insufficient_build:
            self.focused_button_index = button_index
        self.advance_tutorial()

    def tick(self, dt, movement_keys=None):
        self.score_ime_committed = False
        self.play_sounds(dt)
        if dt > 0:
            self.fps_sample_time += dt
            self.fps_sample_frames += 1
            if self.fps_sample_time >= 0.5:
                self.fps = round(self.fps_sample_frames / self.fps_sample_time)
                self.fps_sample_time = 0.0
                self.fps_sample_frames = 0
        frame_dt = min(dt, 0.05)
        if self.game.phase == 'prepare':
            delta = self.defense_scroll_target - self.defense_scroll
            self.defense_scroll += delta if abs(delta) < 0.25 else delta * (1 - exp(-18 * frame_dt))
        zoom_delta = self.endless_zoom_target - self.endless_zoom
        if abs(zoom_delta) < 0.001:
            self.endless_zoom = self.endless_zoom_target
        else:
            self.endless_zoom += zoom_delta * (1 - exp(-16 * frame_dt))
        self.focus_flash_elapsed += frame_dt
        self.prepare_pad_flash_elapsed += frame_dt
        self.prepare_button_flash_elapsed += frame_dt
        self.base_damage_flash = max(0.0, self.base_damage_flash - dt)
        if self.developer_open:
            direction = 1 if self.developer_placing_enemy else -1
            progress = self.developer_slide + direction * frame_dt / DEVELOPER_SLIDE_DURATION
            self.developer_slide = max(0.0, min(1.0, progress))
        tutorial_locked = self.tutorial_input_locked
        if not tutorial_locked and not self.developer_open:
            self.update_focus_key_repeat(dt)
        if self.demolition_request is not None:
            return
        keys = self.keys if not self.developer_open else set()
        if movement_keys is not None and not self.developer_open:
            keys = self.keys | set(movement_keys)
        dx = int('d' in keys) - int('a' in keys)
        dy = int('s' in keys) - int('w' in keys)
        if self.dash_requested:
            self.dash_requested = False
            if not self.developer_open:
                self.game.relics.start_dash(self.game, dx, dy)
        base_hp = self.game.base_hp
        if not self.developer_open:
            old_position = self.game.player_x, self.game.player_y
            if self.drill is not None:
                was_in_combat = self.game.phase == 'combat'
                self.drill.update(self.game, frame_dt, dx, dy, zoom_out=self.endless_zoom)
                if was_in_combat and self.game.phase == 'training_result' and self.drill.completed:
                    self.open_score_entry()
            else:
                self.game.update(frame_dt, dx, dy, time_scale=self.game_speed)
            if self.game.phase == 'loss' and self.scene.loss_age == 0:
                self.stop_melee_sound()
            self.scene.update(self.game, frame_dt, old_position)
        if self.game.phase not in ('combat', 'prepare', 'upgrade'):
            self.developer_open = False
            self.developer_placing_enemy = False
            self.developer_slide = 0.0
        if self.game.phase != 'prepare' and (self.scroll_grab is not None or self.defense_drag is not None):
            self.release_pointer()
        self.crosshair_flash = max(0.0, self.crosshair_flash - frame_dt)
        if self.game.phase != 'combat':
            self.fire_held = False
            self.crosshair_flash = 0.0
        elif self.fire_held:
            aim = self.endless_aim(*self.pointer)
            if aim is not None:
                self.fire_at(aim)
        if self.game.base_hp < base_hp:
            self.base_damage_flash = BASE_DAMAGE_FLASH_DURATION
        if tutorial_locked:
            if self.tutorial_transition_left > 0 and not self.developer_open:
                self.tutorial_transition_left = max(0.0, self.tutorial_transition_left - frame_dt)
                if self.tutorial_transition_left == 0:
                    self.finish_tutorial_transition()
        else:
            self.advance_tutorial()

    def draw_courtyard(self, x, y, rainy):
        draw = self.canvas
        shadow, stone, light = (
            ('#233d42', '#476469', '#69878a') if rainy
            else ('#32583a', '#657e50', '#91a56f')
        )
        for offset_x, offset_y, (width, height) in COURTYARD_STONES:
            left = x + offset_x - width // 2
            top = y + offset_y - height // 2
            draw.rect(left, top + 1, width, height, shadow)
            draw.rect(left + 1, top, width - 2, height - 1, stone)
            draw.rect(left + 2, top, width - 4, 1, light)

    def draw_field(self, camera=None):
        draw, game = self.canvas, self.game
        endless_mode = game.mode == 'endless'
        rainy = night_field(game)
        background = 'field2' if rainy else 'field1'
        origin = FIELD[0] + 1, FIELD[1] + 1
        if camera is None:
            draw.rect(*FIELD, '#132931', outline='#38535d')
            draw.image(background, *origin)
        elif hasattr(draw.canvas, 'draw_cached_world_terrain'):
            draw.canvas.draw_cached_world_terrain(camera, game.field, background, origin)
        else:
            draw_terrain(draw, camera, game.field, background, origin)
        if self.drill is not None:
            lanes = {(shot.projectile.x, shot.projectile.y, shot.aim)
                     for shot in self.drill.queued_shots}
            warning_color = '#e13f2d'
            for x, y, aim in lanes:
                dx, dy = aim[0] - x, aim[1] - y
                length = max(1, hypot(dx, dy))
                ux, uy = dx / length, dy / length
                draw.line((x, y), aim, warning_color, width=2)
                for fraction in (0.5, 1.0):
                    tip_x, tip_y = x + dx * fraction, y + dy * fraction
                    base_x, base_y = tip_x - 18 * ux, tip_y - 18 * uy
                    draw.polygon(((tip_x, tip_y),
                                  (base_x - 7 * uy, base_y + 7 * ux),
                                  (base_x + 7 * uy, base_y - 7 * ux)), warning_color)
            for x, y in {(x, y) for x, y, _ in lanes}:
                draw.circle(x, y, 15, None, outline=warning_color, width=3)
            if self.defender_visible():
                draw.circle(game.player_x, game.player_y, PLAYER_RADIUS, '#224e68', outline=BLUE, width=2)
            return
        base_x, base_y = game.base
        self.draw_courtyard(base_x, base_y, rainy)
        for index, (x, y) in enumerate(self.visible_pads()):
            tower = game.towers[index]
            focused_pad = (
                game.phase == 'prepare' and self.prepare_focus_area == 'pad'
                and index == self.prepare_focused_pad
            )
            unlocked = game.unlocked_pads[index]
            pad_fill = '#233d45' if unlocked else '#17252b'
            pad_outline = (self.focus_outline_color(self.prepare_pad_flash_elapsed)
                           if focused_pad else
                           '#54727c' if unlocked else '#765d39')
            show_lock = tower is None and not unlocked
            style = pad_fill, pad_outline, 3 if focused_pad else 2, show_lock
            target = draw.canvas if isinstance(draw, WorldCanvas) else draw
            if hasattr(target, 'draw_cached_slot'):
                center = draw.screen_point(x, y) if isinstance(draw, WorldCanvas) else (x, y)
                target.draw_cached_slot(*center, style, self.paint_slot)
            else:
                self.paint_slot(draw, x, y, *style)
            if tower is None:
                if unlocked:
                    self.draw_slot_number(x, y, str(index + 1), 17, MUTED)
                else:
                    self.draw_slot_number(x, y - 13, str(index + 1), 12, GOLD)
        # Ground pulses travel below labels, buildings and actors.
        if game.phase == 'combat':
            for (x, y), tower in zip(self.visible_pads(), game.towers):
                if tower is None or tower.effect <= 0:
                    continue
                defense = DEFENSES[tower.kind]
                if defense.mode == 'dog':
                    reach = tower_reach(defense, tower.upgrade_level, endless_mode)
                    progress = 1 - tower.effect / DOG_EFFECT_DURATION
                    draw.signal_wave(x, y, reach, progress, shockwave=True)
        for effect in game.attack_effects:
            if effect.style == 'stop_wave':
                self.combat_fx.draw(effect)
        if self.defender_visible():
            draw.circle(game.player_x, game.player_y, PLAYER_RADIUS, '#224e68', outline=BLUE, width=2)
        if (isinstance(draw, WorldCanvas) and draw.text_camera is not None
                and game.phase not in ('loss', 'score_entry')):
            self.draw_damage_numbers(camera)
        if game.dev_invincible or game.relics.hall_guard:
            self.draw_invincibility_shield((base_x, base_y - 2), 58)
        if game.base_hp == 0 and self.scene.motion_time >= 0.12:
            self.scene.draw_ruins(draw, base_x, base_y)
        else:
            draw.sprite('auditorium_logo', base_x, base_y + 40)
            self.scene.draw_damage(draw, base_x, base_y, game.base_hp)
            self.pixel_meter(base_x - 53, base_y - BASE_RADIUS - 14,
                             106, 14, game.base_hp / MAX_BASE_HP,
                             AUDITORIUM_METER, segments=6)
        for index, (x, y) in enumerate(self.visible_pads()):
            tower = game.towers[index]
            focused = (game.phase == 'prepare' and self.prepare_focus_area == 'pad'
                       and index == self.prepare_focused_pad)
            if tower is not None and not focused:
                self.draw_tower(x, y, tower)

    def paint_slot(self, draw, x, y, fill, edge, rim, show_lock):
        self.pixel_frame((x - 24, y - 24, 48, 48), fill, edge, step=7, rim=rim, canvas=draw)
        if not show_lock:
            return
        y += 8
        draw.rect(x - 4, y - 11, 8, 2, GOLD)
        draw.rect(x - 6, y - 9, 2, 7, GOLD)
        draw.rect(x + 4, y - 9, 2, 7, GOLD)
        self.pixel_frame((x - 10, y - 4, 20, 15), '#b3813f', GOLD, step=2, rim=1, canvas=draw)
        draw.rect(x - 1, y + 1, 3, 5, FRAME_INK)

    def draw_pad_unlock_tooltip(self):
        game = self.game
        if (game.phase != 'prepare' or self.confirmation_open
                or self.developer_open or not inside(*self.pointer, FIELD)):
            return
        camera = self.battle_camera
        pointer = self.endless_world_point(*self.pointer, camera) if camera else self.pointer
        if pointer is None:
            return
        for index, (x, y) in enumerate(self.visible_pads()):
            if distance(*pointer, x, y) <= PAD_HIT_RADIUS:
                break
        else:
            return
        if game.unlocked_pads[index]:
            return
        parts, energy = game.pad_unlock_cost(index)
        x, y = camera.to_screen(x, y) if camera else (x, y)
        left, top, width, height = FIELD
        tooltip_width, tooltip_height = 156, 50
        tooltip_x = max(left + 4, min(x - tooltip_width / 2,
                                     left + width - tooltip_width - 4))
        tooltip_y = y - tooltip_height - 30
        if tooltip_y < top + 4:
            tooltip_y = min(y + 30, top + height - tooltip_height - 4)
        self.pixel_frame((tooltip_x, tooltip_y, tooltip_width, tooltip_height),
                         PANEL, GOLD, step=4)
        self.label(tooltip_x + tooltip_width / 2, tooltip_y + 14,
                   '解鎖所需耗材', 'Unlock cost', 13, TEXT, 'center')
        cost_y = tooltip_y + 34
        draw_resource_icon(self.canvas, tooltip_x + 32, cost_y, energy=False)
        self.text(tooltip_x + 44, cost_y, str(parts), 14, GOLD)
        draw_resource_icon(self.canvas, tooltip_x + 96, cost_y, energy=True)
        self.text(tooltip_x + 108, cost_y, str(energy), 14, PURPLE)

    def draw_slot_number(self, x, y, value, size, color):
        camera = self.battle_camera
        if camera is not None:
            zoomed = camera.scale < 1
            font_size = max(12, round(size * camera.scale)) if zoomed else size
            half_width = (font_size * (len(value) + 1) / 2 + 1) / camera.scale
            half_height = (font_size / 2 + 2) / camera.scale
            if not camera.intersects_box(x - half_width, y - half_height, 2 * half_width, 2 * half_height):
                return
            size = font_size / camera.scale
        draw = self.canvas
        if isinstance(draw, WorldCanvas):
            draw.canvas.text(*draw.screen_point(x, y), value, size, color, 'center')
        else:
            draw.text(x, y, value, size, color, 'center')

    @staticmethod
    def tower_artwork(tower):
        base = DEFENSES[tower.kind].artwork
        return f'{base}_lv4' if tower.upgrade_level >= PERK_LEVEL else base

    def draw_tower(self, x, y, tower):
        draw = self.canvas
        defense = DEFENSES[tower.kind]
        pose_x, pose_y = posed_position(x, y, tower.attack_pose)
        draw.sprite(self.tower_artwork(tower), pose_x, pose_y + 22)
        level = str(tower.upgrade_level)
        # Keep the level badge clear of the wall's printed banner and seal.
        label_x, label_y = (x + 28, y - 26) if defense.mode == 'wall' else (x + 17, y - 17)
        badge_width = badge_height = 16
        if self.battle_camera is not None and self.battle_camera.scale < 1:
            badge_width = max(16, (7 * len(level) + 4) / self.battle_camera.scale)
            badge_height = max(16, 14 / self.battle_camera.scale)
        self.pixel_frame((label_x - badge_width / 2, label_y - badge_height / 2,
                          badge_width, badge_height), FRAME_INSET, defense.color, step=2, rim=1)
        self.draw_slot_number(label_x, label_y, level, 10, TEXT)
        if tower.locked:
            draw.circle(x, y, 30, '#141b20', outline=RED, width=3)
            self.text(x, y, 'X', 21, RED, 'center')
        if tower.max_hp:
            self.bar(x - 24, y + 23, 48, 4, tower.hp / tower.max_hp, RED)
        if tower.effect > 0 and defense.mode == 'dog' and self.game.phase == 'combat':
            draw.image('bark', pose_x - 17, pose_y - 55)
        exhausted = defense.mode == 'vending' and tower.batches_dispensed >= tower.upgrade_level
        if not exhausted and tower.wait > 0 and tower.wait_total > 0:
            self.cooldown_ring(x, y, 27.5,
                               tower.wait / tower.wait_total, '#3a3a3a')

    def draw_entities(self, camera=None):
        draw, game = self.canvas, self.game
        if 'echo' in game.relics.owned:
            self.draw_defender_body(*game.relics.clone_position(game), ghost=True)
        if game.relics.owned:
            relic_fx.draw_aura(draw, game)
        for effect in game.attack_effects:
            if effect.style in ('rift', 'quake'):
                relic_fx.draw_effect(draw, effect)
            if effect.style in GROUND_EFFECTS and effect.style != 'stop_wave':
                if effect.style == 'defeat' and camera and not camera.contains(*effect.origin, margin=80):
                    continue
                self.combat_fx.draw(effect)
        for wave in game.active_crack_waves():
            draw_crack_wave(draw, wave)
        shark_attacks = [
            attack for boss in self.living_bosses()
            if (attack := game.shark_attack_for(boss)) is not None
        ]
        for attack in shark_attacks:
            draw_shark_attack(draw, attack)
        # Keep loot readable at full zoom-out while drawing it below actors.
        zoom = self.battle_camera.scale if self.battle_camera is not None else 1.0
        loot_scale = max(1.0, 0.9 / zoom)
        for drop in game.drops:
            if camera is not None and not camera.contains(drop.x, drop.y, margin=48):
                continue
            if drop.blink_hidden:
                continue
            x, ground_y = round(drop.x), round(drop.y)
            lift = min(drop.lift, max(0, ground_y - game.field[1] - 10))
            y = round(ground_y - lift)
            if drop.flight_left > 0:
                self.pixel_box((x - 6, ground_y - 1, 12, 3), '#273937', 1)
                if lift >= 7:
                    glint = '#efcbff' if drop.energy else '#fff0b5'
                    spark_x, spark_y = x + 10, y - 6
                    draw.rect(spark_x - 2, spark_y, 5, 1, glint)
                    draw.rect(spark_x, spark_y - 2, 1, 5, glint)
            if drop.snack:
                if loot_scale > 1:
                    width, height = SPRITE_SIZES['snack']
                    draw.effect_image('snack', x, y, width * loot_scale, height * loot_scale)
                else:
                    draw.sprite('snack', x, y + 11)
            else:
                draw_resource_icon(draw, x, y, energy=drop.energy, scale=1.15 * loot_scale)
        if game.phase == 'prepare':
            index = self.prepare_focused_pad
            tower = game.towers[index]
            if tower is not None:
                x, y = self.visible_pads()[index]
                defense = DEFENSES[tower.kind]
                endless_mode = game.mode == 'endless'
                reach = tower_reach(defense, tower.upgrade_level, endless_mode)
                if endless_mode and defense.mode == 'dog':
                    pickup_radius = steak_loot_range(tower.upgrade_level, reach)
                    if pickup_radius > 0:
                        draw.range_indicator(x, y, pickup_radius, BLUE)
                if reach > 0:
                    draw.range_indicator(x, y, reach, '#ffffff')
                self.draw_tower(x, y, tower)
        if game.shifting:
            self.scene.draw_shift(draw, game, BOSS_FOOT_OFFSET)
        elif game.phase == 'combat':
            self.scene.draw_entry(draw)
        for enemy in game.enemies:
            if game.shifting and any(enemy is new for _, new, _ in game.boss_shifts):
                continue
            if not wave_events.visible(game, enemy):
                continue
            kind = ENEMY_KINDS[enemy.kind]
            x, y, radius = enemy.x, enemy.y, enemy.radius
            if camera is not None and not camera.contains(x, y, margin=166):
                continue
            if enemy.dash_left > 0 and enemy.stunned <= 0:
                target = (game.player_x, game.player_y) if kind.targets_player else game.base
                self.combat_fx.dash((x, y), target, enemy.dash_left)
            if enemy.stunned:
                draw.circle(x, y, radius + 7, '#4e613c', outline=GOLD, width=2)
            elif enemy.slowed:
                draw.circle(x, y, radius + 4, '#427085', outline=BLUE)
            if enemy.elite:
                elite_fx.draw_ground(draw, enemy, game.elapsed)
            outline = '#ff424b' if enemy.is_milk_egg else kind.color
            draw.circle(x, y, radius, '#63323c', outline=outline, width=2)
            pose_x, pose_y = posed_position(x, y, enemy.attack_pose)
            kick_x, kick_y, flash = hit_feedback(enemy.hit_pose)
            sprite_foot = pose_y + (BOSS_FOOT_OFFSET if kind.boss else ENEMY_FOOT_OFFSET)
            if enemy.is_milk_egg:
                if enemy.hatch_left < 1 and not enemy.stunned:
                    pose_x += 2 * sin(enemy.hatch_left * 35)
                sprite_top = draw.sprite('milk_egg', pose_x + kick_x, sprite_foot + kick_y, flash=flash)
                self.bar(x - 14, y + 14, 28, 5, 1 - enemy.hatch_left / MILK_EGG_HATCH_TIME,
                         GOLD, border=1)
            elif enemy.kind == SHARK_BOSS_KIND:
                attack = game.shark_attack_for(enemy)
                if isinstance(attack, SharkDash):
                    sprite_foot -= 9 * sin(attack.progress * pi)
                elif enemy.walking and enemy.attack_pose is None:
                    sprite_foot -= 5 * abs(sin(enemy.walk_distance * 0.12))
                sprite_top = draw.sprite(kind.artwork, pose_x + kick_x, sprite_foot + kick_y,
                                         facing_right=enemy.facing_right, flash=flash)
            elif kind.boss:
                eggs = game.orbiting_eggs(enemy)
                dormant = enemy.stunned > 0
                for egg_x, egg_y, angle in eggs:
                    if egg_y < y:
                        draw_orbit_egg(draw, egg_x, egg_y, angle, dormant=dormant)
                wave = game.crack_wave_for(enemy)
                club_angle = wave.club_angle if wave is not None and enemy.hp > 0 else None
                if club_angle is not None or enemy.attack_pose is not None:
                    if club_angle is not None:
                        right, strength = wave.facing_right, club_strength(wave)
                        pose_x, sprite_foot = x, y + BOSS_FOOT_OFFSET
                    else:
                        pose = enemy.attack_pose
                        t = min(1, pose.age / pose.duration)
                        right = pose.dx > 0 if pose.dx else enemy.facing_right
                        swing = min(1, t / 0.32)
                        club_angle = (-88 + 98 * swing**2) * (1-t)
                        strength = min(1, swing * 2) * max(0, 1-t/0.65)
                    draw_club_trail(draw, pose_x + kick_x, sprite_foot + kick_y,
                                    right, club_angle, strength)
                    sprite_top = draw.boss_sprite(
                        pose_x + kick_x, sprite_foot + kick_y, None, right,
                        club_angle=club_angle, flash=flash,
                    )
                else:
                    walk_frame = (
                        frame_at(enemy.walk_distance)
                        if enemy.walking and not dormant and enemy.attack_pose is None
                        else None
                    )
                    sprite_top = draw.boss_sprite(pose_x + kick_x, sprite_foot + kick_y,
                                                  walk_frame, enemy.facing_right, flash=flash)
                for egg_x, egg_y, angle in eggs:
                    if egg_y >= y:
                        draw_orbit_egg(draw, egg_x, egg_y, angle, dormant=dormant)
            else:
                artwork = kind.artwork
                if enemy.giant:
                    artwork = f'giant_{artwork}'
                    sprite_foot = pose_y + ENEMY_FOOT_OFFSET * endless.GIANT_SIZE
                lift = enemy_hop(enemy)
                sprite_x, sprite_y = pose_x + kick_x, sprite_foot + kick_y - lift
                if enemy.elite:
                    target = (game.player_x, game.player_y) if kind.targets_player else game.base
                    elite_fx.draw_back(draw, enemy, artwork, sprite_x, sprite_y, game.elapsed, target)
                    sprite_top = draw.elite_sprite(artwork, sprite_x, sprite_y,
                                                   late_waves.ELITE_COLORS[enemy.elite], flash=flash)
                    elite_fx.draw_front(draw, enemy, artwork, sprite_x, sprite_y, game.elapsed)
                else:
                    sprite_top = draw.sprite(artwork, sprite_x, sprite_y, flash=flash)
                sprite_top += lift
            sprite_top -= kick_y  # Keep health bars and status lamps steady.
            if enemy.knockback_effect > 0:
                icon_x = (x - radius - 25 if x > game.base[0]
                          else x + radius + 3)
                draw.image('exclamation_mark', icon_x, y - radius - 11)
            if enemy.stun_duration > 0 and enemy.stun_elapsed < enemy.stun_duration * 1.15:
                progress = enemy.stun_elapsed / enemy.stun_duration
                lamp_color = ('#ff3b30' if progress < 0.5 else
                              '#ffd60a' if progress < 1.0 else '#34c759')
                lamp_height = max(9, (sprite_foot - sprite_top) * 0.3) * 1.33
                lamp_width = lamp_height * 0.46
                lamp_left = pose_x + radius * 0.55
                lamp_top = sprite_top + 1
                draw.rect(lamp_left, lamp_top, lamp_width, lamp_height,
                          '#20252a', outline='#050708', line_width=1)
                inactive = '#686d72'
                bulb_radius = lamp_width * 0.27
                for lamp_index, color in enumerate(('#ff3b30', '#ffd60a', '#34c759')):
                    center_y = lamp_top + lamp_height * (lamp_index + 0.5) / 3
                    draw.circle(lamp_left + lamp_width / 2, center_y,
                                bulb_radius, color if lamp_color == color else inactive)
            if enemy.mark_left:
                relic_fx.draw_mark(draw, pose_x, sprite_top - 14)
            if enemy.giant:
                self.bar(pose_x - 26, sprite_top - 9, 52, 6,
                         enemy.hp / enemy.max_hp, '#ffa137', border=1)
            elif not kind.boss:
                lifetime = self.drill.chaser_time_left.get(id(enemy)) if self.drill else None
                if lifetime is None:
                    fraction = enemy.hp / enemy.max_hp
                    bar_color = late_waves.ELITE_COLORS.get(enemy.elite, RED)
                else:
                    fraction = lifetime / CHASER_LIFETIME[self.drill.difficulty]
                    bar_color = RED if lifetime <= 1 else GOLD
                self.bar(pose_x - 17, sprite_top - 6, 34, 4, fraction, bar_color, border=1)
                if enemy.elite:
                    elite_fx.draw_badge(draw, enemy.elite, pose_x - 24, sprite_top - 4)
            elif camera is not None:
                phase = game.boss_phase_for(enemy)
                self.bar(pose_x - 23, sprite_top - 8, 46, 5,
                         enemy.hp / enemy.max_hp, kind.color, border=1)
                for index in range(BOSS_PHASE_COUNT):
                    color = GOLD if index == phase else '#48605d' if index > phase else FRAME_INK
                    draw.rect(pose_x - 11 + index * 8, sprite_top - 14, 6, 3, color)
        for attack in shark_attacks:
            draw_shark_attack(draw, attack, foreground=True)
        for frog in game.lake_frogs:
            if camera is not None and not camera.contains(frog.x, frog.y, margin=46):
                continue
            hop = abs(sin(frog.age * 15)) * 5
            self.pixel_box((frog.x - 7, frog.y, 14, 3), '#273937', 1)
            top = draw.sprite('small_frog', frog.x, frog.y + 2 - hop)
            self.bar(frog.x - 10, top - 5, 20, 4, frog.hp / frog.max_hp, GREEN, border=1)
        for projectile in game.projectiles:
            self.combat_fx.projectile(projectile)
        self.scene.draw_boss_deaths(self, BOSS_FOOT_OFFSET)
        self.scene.draw_steps(draw)
        fallen = game.phase in ('loss', 'score_entry') and game.base_hp > 0 and game.player_hp == 0
        if fallen:
            self.scene.draw_fallen_defender(draw, game)
        else:
            self.draw_defender()
            self.scene.draw_level(draw, game)
        if game.phase in ('loss', 'score_entry'):
            if game.base_hp == 0:
                self.scene.draw_explosion(self, *game.base)
            return
        for effect in game.attack_effects:
            if effect.style not in GROUND_EFFECTS and effect.style not in ('rift', 'quake'):
                if game.relics.owned and relic_fx.draw_effect(draw, effect):
                    continue
                self.combat_fx.draw(effect)
        if not isinstance(draw, WorldCanvas) or draw.text_camera is None:
            self.draw_damage_numbers(camera)

    def draw_defender_body(self, x, y, *, ghost=False):
        """Draw the defender's current pose. The phantom mirrors it as a ghost."""
        game = self.game
        x, y = posed_position(x, y, game.player_attack_pose)
        melee = game.melee_flash > 0 and game.phase in ('combat', 'pause', 'upgrade')
        frame = defender_frame_at(game.player_walk_distance) if game.player_walking and not melee else None
        # Align the center of the planted feet, not the extended palm.
        offset = (4 if game.player_facing_right else -4) if melee else 0
        top = self.canvas.defender_sprite(x + offset, y + 7, frame, game.player_facing_right,
                                          melee=melee, ghost=ghost)
        return y - 77 if melee else top

    def draw_defender(self):
        draw, game = self.canvas, self.game
        x, y = game.player_x, game.player_y
        pose_x, pose_y = posed_position(x, y, game.player_attack_pose)
        sprite_top = pose_y - 77  # Defender sprite is 84 px tall with a 7 px foot offset.
        if game.dev_invincible or game.relics.revive_guard or game.relics.dash_left:
            self.draw_invincibility_shield((pose_x, pose_y - 34), 43)
        eggs = game.player_orbit_positions()
        for egg_x, egg_y in eggs:
            if egg_y < y:
                self.draw_player_egg(egg_x, egg_y)
        if self.defender_visible():
            sprite_top = self.draw_defender_body(x, y)
        for egg_x, egg_y in eggs:
            if egg_y >= y:
                self.draw_player_egg(egg_x, egg_y)
        if game.phase not in ('loss', 'score_entry'):
            for energy, left in game.pickup_pulses.items():
                self.combat_fx.pickup(pose_x, pose_y, energy, left)
        if game.relics.owned:
            relic_fx.draw_power(draw, game)
        self.bar(pose_x - 21, sprite_top - 7, 42, 5,
                 game.player_hp / game.max_player_hp, BLUE, border=1)

    def draw_damage_numbers(self, camera):
        for number in self.game.damage_numbers:
            if camera is not None and not camera.contains(number.x, number.y, margin=70):
                continue
            progress = number.age / number.lifetime
            number_y = number.y - 20 - progress * 32
            transition = max(0.0, min(1.0, (progress - 0.12) / 0.88))
            transition = transition * transition * (3 - 2 * transition)
            color = self.blend_text_color(number.color, transition)
            size = (16 - 1.8 * transition) * 0.8
            self.canvas.damage_text(number.x, number_y, str(number.amount),
                                    size, color, '#05090d')

    @staticmethod
    def blend_text_color(color, amount):
        """Darken damage text continuously while preserving its original hue."""
        channels = [int(color[index:index + 2], 16) for index in (1, 3, 5)]
        return '#' + ''.join(
            f'{round(channel * (1 - 0.55 * amount)):02x}'
            for channel in channels
        )

    def fire_at(self, aim, *, ignore_cooldown=False):
        if self.drill is None:
            fired = self.game.fire_player(aim)
        else:
            fired = self.drill.fire(self.game, aim, ignore_cooldown=ignore_cooldown)
        if fired:
            self.crosshair_flash = CROSSHAIR_FLASH_TIME

    @property
    def crosshair_color(self):
        firing = (self.fire_held or self.crosshair_flash > 0) and not self.game.cutscene
        return '#e51c2c' if firing else '#101010'

    def draw_crosshair(self):
        # Pygame draws its cursor at native screen resolution after scaling the field.
        if isinstance(self.canvas, PygameCanvas) or self.endless_aim(*self.pointer) is None:
            return
        draw = self.canvas
        x, y = map(round, self.pointer)
        color = self.crosshair_color
        for ox, oy in SNIPER_RETICLE_EDGE_OFFSETS:
            for dy, start, width in SNIPER_RETICLE_ROWS:
                draw.rect(x + start + ox, y + dy + oy, width, 1, SNIPER_RETICLE_EDGE)
        for dy, start, width in SNIPER_RETICLE_ROWS:
            draw.rect(x + start, y + dy, width, 1, color)

    def defender_visible(self):
        if self.game.phase in ('loss', 'score_entry'):
            return self.game.player_hp > 0
        wait = self.game.hurt_wait
        return wait <= 0 or int(wait * 24) % 2 == 0

    def draw_player_egg(self, x, y):
        self.pixel_box((x - 8, y + 8, 16, 4), '#284c58', 1)
        self.canvas.sprite('egg', x, y + 10)
        self.canvas.rect(x + 8, y - 4, 3, 3, '#b4efff')

    def draw_battlefield(self):
        draw, game = self.canvas, self.game
        self.battle_camera = None
        if game.mode == 'endless':
            camera = self.endless_camera()
            self.battle_camera = camera
            if camera.scale < 1:
                world_x, world_y, world_width, world_height = game.field
                left, top, view_width, view_height = camera.bounds
                world_size = game.field[2:]
                view_size = camera.bounds[2:]
                # Render past the camera edge for the offset filter sample, within the map.
                render_size = (min(view_width + 1, world_x + world_width - left),
                               min(view_height + 1, world_y + world_height - top))
                render_camera = Camera((0, 0, *render_size), (left, top, *render_size))
                draw.rect(*FIELD, FRAME_INK)
                render = draw.scaled_world_view(world_size, render_size, view_size, camera.screen_bounds)
            else:
                render_camera = camera
                render = draw.world_clip(FIELD)
            text_camera = camera if camera.scale < 1 else None
            with render as renderer:
                world_draw = WorldCanvas(renderer or draw, render_camera,
                                         text_camera=text_camera, text_canvas=draw)
                self.canvas = self.combat_fx.canvas = world_draw
                try:
                    self.draw_field(render_camera)
                    self.draw_entities(render_camera)
                finally:
                    self.canvas = self.combat_fx.canvas = draw
            world_draw.draw_screen_overlays()
        else:
            self.draw_field()
            self.draw_entities()
        self.scene.focus_loss(draw, game, self.battle_camera)
        self.scene.shake(draw, game)
        if game.phase == 'combat':
            if self.drill is not None and self.drill.fog_active and self.battle_camera is not None:
                clearings = (((game.player_x, game.player_y), wave_events.FOG_PLAYER),)
                wave_events.draw_fog(draw, self.battle_camera, clearings, opacity=105)
            else:
                wave_events.draw_weather(draw, game, self.battle_camera)
            self.scene.draw_lightning(draw)
            if game.boss_shifts:
                self.draw_phase_notice()
            else:
                self.scene.draw_intro(self)
            if game.charge_active:
                self.draw_charge_warning()
        self.cover_outside_field()

    def draw_charge_warning(self):
        """Blink at the entrance, or at the nearest screen edge when it is out of view."""
        x, y = self.game.side_entrance(self.game.charge_side)
        if self.battle_camera is not None:
            x, y = self.battle_camera.to_screen(x, y)
        left, top, width, height = FIELD
        x = max(left + 46, min(left + width - 46, x))
        y = max(top + 46, min(top + height - 46, y))
        map_x, map_y, map_width, map_height = minimap_bounds(FIELD)
        clear_x, clear_y = map_x + map_width + 38, map_y + map_height + 38
        if x < clear_x and y < clear_y:
            # Slide along the threatened edge so the minimap never hides the sign.
            if self.game.charge_side % 2:
                y = clear_y
            else:
                x = clear_x
        late_waves.draw_charge_sign(self.canvas, round(x), round(y), self.game.elapsed)

    def draw_phase_notice(self):
        game = self.game
        left, top, width, height = game.field
        cx = FIELD[0] + FIELD[2] // 2
        for row, (_, boss, phase) in enumerate(game.boss_shifts):
            shark = boss.kind == SHARK_BOSS_KIND
            accent = '#78ebff' if shark else '#ffb565'
            moves = SHARK_ATTACK_NAMES if shark else BOSS_PHASE_ATTACKS
            zh, en = moves[phase - 1]
            distances = (boss.x-left, left+width-boss.x, boss.y-top, top+height-boss.y)
            edge = distances.index(min(distances))
            side, direction = (('左', 'Left'), ('右', 'Right'), ('上', 'Top'), ('下', 'Bottom'))[edge]
            slide = max(0, 1 - game.shift_age / 0.2) ** 2
            slide += max(0, 1 - (BOSS_NOTICE_TIME - game.shift_age) / 0.2) ** 2
            cy = FIELD[1] + 94 + row * 61 - round(19 * slide)
            self.pixel_frame((cx-183, cy-28, 366, 56), '#101e2a', accent, step=5, rim=2)
            self.canvas.effect_image(ENEMY_KINDS[boss.kind].artwork, cx-151, cy,
                                     46 if shark else 34, 37 if shark else 46)
            self.label(cx+10, cy-11, f'第 {phase} 階段  ·  從{side}方再度進場',
                       f'Phase {phase}  ·  Returns from the {direction.lower()}', 15, accent, 'center')
            self.label(cx+10, cy+10, zh, en, 17, TEXT, 'center')
            # The arrow stays on screen even if the next entrance is outside the camera.
            dx, dy = ((-1, 0), (1, 0), (0, -1), (0, 1))[edge]
            for i in range(2):
                r = i * 10 + round(3 * sin(game.shift_age * 12))
                px, py = cx + 145 + dx*r, cy + dy*r
                self.canvas.polygon([(px+dx*6, py+dy*6), (px-dx*2+dy*7, py-dy*2-dx*7),
                                     (px-dx*2-dy*7, py-dy*2+dx*7)], accent)

    def living_bosses(self):
        return [enemy for enemy in self.game.enemies
                if ENEMY_KINDS[enemy.kind].boss and enemy.hp > 0]

    def draw_endless_minimap(self):
        game = self.game
        if self.battle_camera is None or game.phase in ('title', 'help', 'encyclopedia'):
            return
        enemy_positions = (
            (enemy.x, enemy.y) for enemy in game.enemies
            if enemy.hp > 0 and not ENEMY_KINDS[enemy.kind].boss and wave_events.visible(game, enemy)
        )
        bosses = self.living_bosses()
        if game.shifting and game.shift_age < BOSS_SHIFT_TIME * 0.43:
            departing = {id(new): old for old, new, _ in game.boss_shifts}
            bosses = [departing.get(id(boss), boss) for boss in bosses]
        boss_positions = ((enemy.x, enemy.y) for enemy in bosses)
        draw_minimap(self.canvas, self.battle_camera, game.field,
                     (game.player_x, game.player_y), game.base,
                     enemy_positions, boss_positions, game.drops)

    def cover_outside_field(self):
        """Cover any entity artwork drawn beyond the battlefield rectangle."""
        left, top, width, height = FIELD
        right, bottom = left + width, top + height
        self.canvas.rect(0, 0, WIDTH, top, BG)
        self.canvas.rect(0, bottom, WIDTH, HEIGHT - bottom, BG)
        self.canvas.rect(0, top, left, height, BG)
        self.canvas.rect(right, top, WIDTH - right, height, BG)

    def bar(self, x, y, width, height, fraction, color, border=0):
        draw = self.canvas
        if isinstance(draw, WorldCanvas) and draw.text_camera is not None:
            draw.queue_health_bar(x, y, width, height, fraction, color, border)
            return
        if border:
            draw.rect(x - border, y - border,
                      width + border * 2, height + border * 2, FRAME_INK)
        draw.rect(x, y, width, height, '#0d1c22')
        filled = int(width * min(1.0, max(0.0, fraction)))
        if filled:
            draw.rect(x, y, filled, height, color)
            if height >= 4:
                draw.rect(x, y, filled, 1, self.brighten_color(color, 0.45))
                draw.rect(x, y + height - 1, filled, 1, '#48605d')
        if width >= 80 and height >= 6:
            for offset in range(16, int(width), 16):
                draw.rect(x + offset, y + height - 2, 1, 2, FRAME_INK)

    def pixel_meter(self, x, y, width, height, fraction, palette, *, segments):
        """Paint a beveled meter with one partially filled segment at its edge."""
        draw = self.canvas
        if isinstance(draw, WorldCanvas) and draw.text_camera is not None:
            # World meters belong under actors, even when their text and HP bars are overlays.
            draw.canvas.draw_aligned_health_bar(*draw.screen_point(x, y), width, height,
                                                1.0, fraction, palette[0],
                                                palette=palette, segments=segments)
            return
        self.pixel_frame((x, y, width, height), '#0f1d23', step=3)
        inner_x, inner_y = x + 5, y + 4
        inner_width, inner_height = width - 10, height - 8
        filled = round(inner_width * min(1.0, max(0.0, fraction)))
        face, light, shadow = palette
        for index in range(segments):
            start = round(inner_width * index / segments)
            end = round(inner_width * (index + 1) / segments)
            tile_width = end - start - (1 if index < segments - 1 else 0)
            left = inner_x + start
            draw.rect(left, inner_y, tile_width, inner_height, '#192c32')
            draw.rect(left, inner_y, tile_width, 1, '#34484a')
            amount = min(tile_width, filled - start)
            if amount > 0:
                draw.rect(left, inner_y, amount, inner_height, face)
                draw.rect(left, inner_y, amount, 2, light)
                draw.rect(left, inner_y + inner_height - 2, amount, 2, shadow)
                if amount >= 5 and inner_height >= 8:
                    draw.rect(left + 1, inner_y + 2, 3, 1, light)

    def cooldown_ring(self, x, y, radius, fraction, color):
        fraction = max(0.0, min(1.0, fraction))
        if fraction <= 0:
            return
        segments = max(1, ceil(64 * fraction))
        start_angle = -pi / 2
        for index in range(segments):
            angle_a = start_angle + 2 * pi * fraction * index / segments
            angle_b = start_angle + 2 * pi * fraction * (index + 1) / segments
            self.canvas.line(
                (x + cos(angle_a) * radius, y + sin(angle_a) * radius),
                (x + cos(angle_b) * radius, y + sin(angle_b) * radius),
                color, width=3,
            )

    def draw_resource_counter(self, x, title, amount, *, energy):
        accent, background = (PURPLE, '#2b2140') if energy else (GOLD, '#382918')
        self.pixel_frame((x, 26, 82, 54), background, accent)
        self.label(x + 9, 38, *title, 12, MUTED)
        left = (0 if self.game.phase in ('loss', 'score_entry')
                else self.game.pickup_pulses.get(energy, 0))
        # Use a few discrete scales so bursts of pickups reuse the cached pixel art.
        step = round(3 * left)
        if step:
            glow = ('#50366c', '#8752bb', '#bb79f3') if energy else ('#70471c', '#b97520', '#ffc84a')
            self.pixel_box((x + 3, 47, 27, 27), glow[step - 1], 7)
            accent = self.brighten_color(accent, step * 0.22)
        draw_resource_icon(self.canvas, x + 16, 60, energy=energy, scale=1.5 + step * 0.1)
        if step:
            self.combat_fx.glint(x + 27, 51, step + 1, accent)
        lift = round(5 * left * sin(1.5 * pi * (1 - left)))
        digits = str(amount)
        # Reserve room for the enlarged gear, including four-digit Endless totals.
        size = min(24, 68 // len(digits))
        self.text(x + 52, 60 - lift, digits, size, accent, 'center')

    def draw_hud(self):
        draw, game = self.canvas, self.game
        self.pixel_frame((20, 18, 1112, 72), PANEL, step=6, rim=3)
        if self.drill is not None:
            self.label(38, 54, '訓練場', 'Training ground', 24)
            self.label(338, 39, '守衛生命', 'Defender HP', 14, BLUE)
            self.text(510, 39, f'{game.player_hp} / {game.max_player_hp}', 15, TEXT, 'e')
            self.pixel_meter(338, 55, 172, 17, game.player_hp / game.max_player_hp,
                             DEFENDER_METER, segments=9)
            if game.phase == 'combat':
                self.pause_button(1070, 29, 42, 42)
            return
        for x in (317, 528):
            draw.rect(x, 30, 2, 48, FRAME_INK)
            draw.rect(x + 2, 33, 1, 42, FRAME_EDGE)
        self.label(37, 42, '大禮堂防衛戰', 'AUDITORIUM DEFENSE', 22, english_size=16)
        self.label(38, 68, '國立清華大學', 'NATIONAL TSING HUA UNIVERSITY', 12, MUTED)
        if game.mode == 'endless':
            self.label(278, 53, f'第 {game.wave + 1} 波', f'WAVE {game.wave + 1}',
                       14, TEXT, 'center')
        else:
            self.label(278, 39, '波次', 'WAVE', 12, MUTED, 'center')
            self.text(278, 65, f'{game.wave + 1}/{len(game.waves)}', 16, TEXT, 'center')
        self.label(338, 39, '守衛生命', 'DEFENDER HP', 14, BLUE)
        self.text(510, 39, f'{game.player_hp} / {game.max_player_hp}', 15, TEXT, 'e')
        self.pixel_meter(338, 55, 172, 17, game.player_hp / game.max_player_hp,
                         CRITICAL_METER if game.player_hp <= game.max_player_hp * 0.25
                         else DEFENDER_METER, segments=9)
        self.label(548, 39, '禮堂耐久', 'AUDITORIUM HP', 14, GREEN)
        self.text(742, 39, f'{game.base_hp} / {MAX_BASE_HP}', 15, TEXT, 'e')
        self.pixel_meter(548, 55, 194, 17, game.base_hp / MAX_BASE_HP,
                         CRITICAL_METER if game.base_hp <= MAX_BASE_HP * 0.25
                         else AUDITORIUM_METER, segments=10)
        fps = str(self.fps) if self.fps is not None else '—'
        self.text(777, 54, f'{fps} FPS', 12, MUTED, 'center')
        self.draw_resource_counter(813, ('零件', 'PARTS'), game.parts, energy=False)
        self.draw_resource_counter(900, ('能量', 'ENERGY'), game.energy, energy=True)
        if game.phase in ('combat', 'prepare'):
            self.speed_button(990, 29, 68, 42)
            self.pause_button(1070, 29, 42, 42)

    def draw_boss_bar(self):
        game = self.game
        bosses = self.living_bosses()
        if not bosses:
            return
        camera = self.battle_camera
        right = FIELD[0] + FIELD[2] - 90
        x, y, height = FIELD[0] + 90, FIELD[1] + 14, 8
        boss = bosses[0]
        encounter, encounter_en = '', ''
        if camera is not None:
            boss = min(bosses, key=lambda enemy: (
                not camera.contains(enemy.x, enemy.y),
                distance(game.player_x, game.player_y, enemy.x, enemy.y),
            ))
            x = FIELD[0] + 164
            if len(bosses) > 1:
                encounter = f'　場上 {len(bosses)} 隻'
                encounter_en = f' · {len(bosses)} active'
        elif game.difficulty == 'hard':
            if game.boss_is_practice:
                encounter, encounter_en = '  測試', '  PRACTICE'
            else:
                number = 1 if game.wave <= BOSS_WAVE else 2
                encounter, encounter_en = f'  第 {number} 場', f'  FIGHT {number}'
        width = right - x
        boss_phase = game.boss_phase_for(boss)
        shark = boss.kind == SHARK_BOSS_KIND
        attack_names = SHARK_ATTACK_NAMES if shark else BOSS_PHASE_ATTACKS
        attack_zh, attack_en = attack_names[boss_phase]
        kind = ENEMY_KINDS[boss.kind]
        name_zh, name_en = kind.name if shark else ('Boss', 'BOSS')
        if camera is not None:
            self.canvas.translucent_rect(x, FIELD[1], width, 12, FRAME_INK, 226)
        self.label(x + width / 2, FIELD[1] + 5,
                   f'{name_zh}{encounter}  {boss_phase + 1}/{BOSS_PHASE_COUNT}  {attack_zh}',
                   f'{name_en}{encounter_en}  {boss_phase + 1}/{BOSS_PHASE_COUNT}  {attack_en}',
                   11, TEXT, 'center')
        for row in range(BOSS_PHASE_COUNT):
            bar_y = y + row * 11
            edge = '#365974' if shark else '#75444a'
            self.canvas.rect(x, bar_y, width, height, FRAME_INK, outline=edge)
            phase = BOSS_PHASE_COUNT - 1 - row
            if phase < boss_phase:
                fraction = 0.0
            elif phase == boss_phase:
                fraction = max(0.0, boss.hp / boss.max_hp)
            else:
                fraction = 1.0
            self.bar(x + 2, bar_y + 2, width - 4, height - 4, fraction, kind.color)

    def draw_side(self):
        draw, game = self.canvas, self.game
        endless_mode = game.mode == 'endless'
        self.pixel_frame(SIDE, PANEL, step=6, rim=3)
        draw.rect(868, 146, 246, 2, FRAME_EDGE)
        if self.drill is not None:
            title = (('射擊訓練', 'Shooting training') if self.drill.kind == 'shooting'
                     else ('走位訓練', 'Movement training'))
            self.label(868, 135, *title, 15, BLUE)
            drill = self.drill
            self.label(868, 161, *DIFFICULTIES[drill.difficulty], 14, MUTED)
            seconds = ceil(drill.time_left)
            self.label(868, 206, f'剩餘 {seconds} 秒', f'{seconds} seconds left', 20, GOLD)
            if drill.kind == 'shooting':
                waves = f'{drill.wave}/{SHOOTING_WAVES[drill.difficulty]}'
                self.label(868, 249, f'波次 {waves}', f'Wave {waves}', 17)
                count = len(game.enemies)
                self.label(868, 280, f'剩餘靶數 {count}', f'Targets remaining {count}', 16)
                self.label(868, 334, '點擊立即射擊', 'Click to fire instantly', 15, MUTED)
                self.label(868, 360, '長按按原速連射', 'Hold for normal fire rate', 13, MUTED)
            else:
                stage = drill.dodge_stage
                self.label(868, 242, f'階段 {stage}/3', f'Stage {stage}/3', 17)
                if drill.fog_active:
                    self.label(868, 264, '起霧', 'Fog', 14, BLUE)
                self.label(868, 280, 'WASD 閃避怪物和子彈', 'WASD to dodge enemies and shots', 13, MUTED)
                self.label(868, 311, '橘紅箭頭提示彈幕方向', 'Orange arrows show barrage direction', 12, RED)
                self.label(868, 337, '追兵血條顯示剩餘時間', 'Chaser bars show time left', 13, GOLD)
            return
        elif self.training:
            self.label(868, 135, '訓練場 · F3 控制台', 'Training ground · F3 controls', 13, BLUE)
        else:
            self.label(868, 135, '戰況', 'STATUS', 15, MUTED)
        if game.phase == 'prepare' or (game.phase == 'pause' and self.before_pause == 'prepare'):
            self.draw_preparation()
            return
        mode_color = GOLD
        if endless_mode:
            left = game.enemies_remaining
            if game.event:
                (zh, en), mode_color, *_ = wave_events.EVENTS[game.event]
                mode_name = (f'無限模式・{zh}', f'ENDLESS · {en}')
            else:
                mode_name = ('無限模式', 'ENDLESS MODE')
        else:
            waiting_boss = int(game.standard_boss_due)
            left = len(game.waves[game.wave]) - game.spawned + len(game.enemies) + waiting_boss
            mode_name = ('困難模式', 'HARD MODE') if game.difficulty == 'hard' else (
                '普通模式', 'NORMAL',
            )
        if game.free_practice:
            mode_name = ('自由對練', 'FREE PRACTICE')
        self.label(868, 158, *mode_name, 12, mode_color)
        self.label(868, 184, f'第 {game.wave + 1} 波', f'Wave {game.wave + 1}', 26)
        self.label(868, 218, f'剩餘敵人   {left}', f'Enemies remaining   {left}', 17)
        self.label(868, 253, f'已擊倒   {game.kills}', f'Defeated   {game.kills}', 17)
        draw.rect(868, 285, 246, 2, FRAME_EDGE)
        self.label(868, 318, f'等級 {game.level}', f'Level {game.level}', 20, GOLD)
        percent = min(100, round(100 * game.xp / game.next_xp))
        self.label(1111, 319, f'經驗 {percent}%', f'XP {percent}%', 15, GOLD, 'e')
        self.pixel_meter(868, 340, 244, 19, game.xp / game.next_xp,
                         EXPERIENCE_METER, segments=12)
        if endless_mode:
            self.label(868, 399, '按住滑鼠左鍵朝游標射擊', 'Hold left-click to aim and fire', 14, MUTED)
            self.label(868, 430, 'Space / 右鍵  範圍近戰', 'Space / RMB  Area melee', 15, GOLD)
        else:
            self.label(868, 399, '自動遠程射擊；近戰需手動', 'Auto ranged; melee is manual', 14, MUTED)
            self.label(868, 430, 'Space / 左鍵 / 右鍵  範圍近戰', 'Space / LMB / RMB  Area melee', 15, GOLD)
        if game.relics.owned:
            relic_view.draw_collection(self)
            return
        self.label(868, 478, 'WASD 移動', 'WASD to move', 15)
        self.label(868, 511, '靠近零件或能量會自動吸取', 'Nearby drops fly to you', 14, MUTED)
        self.label(868, 544, 'Tab 切換；Enter 選取；Esc 暫停',
                   'Tab focus; Enter select; Esc pause', 11, MUTED)
        self.label(868, 575, '掉落物閃爍時快去撿取', 'Pick up flashing drops soon', 13, GOLD)

    def defense_row_bounds(self, index):
        left, top, width, _ = DEFENSE_LIST
        return left + 2, top + index * DEFENSE_STRIDE - round(self.defense_scroll), width - 16, DEFENSE_STRIDE - 4

    def defense_button_bounds(self, index):
        x, y, width, height = self.defense_row_bounds(index)
        top = DEFENSE_LIST[1]
        visible_top = max(y, top)
        visible_bottom = min(y + height, top + DEFENSE_LIST[3])
        return x, visible_top, width, max(0, visible_bottom - visible_top)

    def draw_preparation(self):
        game = self.game
        endless_mode = game.mode == 'endless'
        pending = wave_events.EVENTS.get(game.next_event) if endless_mode else None
        if endless_mode:
            heading = (('訓練場・備戰', 'Training preparation') if self.training
                       else ('無限模式・備戰', 'Endless preparation'))
        elif game.boss_preparation:
            heading = ('Boss 戰前備戰', 'Boss preparation')
        else:
            heading = ('波次間備戰', 'Preparation')
        self.label(868, 170, *heading, 23 if endless_mode else 27)
        percent = min(100, round(100 * game.xp / game.next_xp))
        self.label(868, 199, f'等級 {game.level}　經驗 {percent}%',
                   f'Level {game.level}　XP {percent}%', 13, GREEN)
        self.draw_key_hint(868, 216, '[←][→] 選建造點　[↑][↓] 選設施　拖曳或滾輪',
                           '[←][→] Pad   [↑][↓] Defense   Drag / scroll',
                           11, MUTED, compact=True)
        pad_index = self.prepare_focused_pad
        tower = game.towers[pad_index]
        pad_status = self.word('空地', 'Empty') if tower is None else self.word(*DEFENSES[tower.kind].name)
        if tower is not None:
            pad_status += f' Lv.{tower.upgrade_level}'
            if tower.locked:
                pad_status += self.word('（已鎖定）', ' (Locked)')
        elif not game.unlocked_pads[pad_index]:
            pad_status = self.word('已鎖定，點擊解鎖', 'Locked. Click to unlock')
        self.label(868, 237, f'建造點 {pad_index + 1}   {pad_status}',
                   f'Pad {pad_index + 1}   {pad_status}', 15, BLUE)
        # A paused preparation screen has no HUD buttons. Keep the live
        # offset so resuming restores focus to the selected defense.
        if game.phase == 'prepare':
            self.prepare_defense_button_start = len(self.buttons)
        hovered_defense = None
        if (game.phase == 'prepare' and self.prepare_focus_area != 'pad'
                and self.focused_button_index is not None):
            self.reveal_defense(self.focused_button_index - self.prepare_defense_button_start)
        left, top, width, height = DEFENSE_LIST
        self.canvas.rect(left, top, width, height, DEFENSE_LIST_FILL)
        if DEFENSE_SCROLL_LIMIT:
            track = DEFENSE_SCROLLBAR[0] + 1
            thumb_y, thumb, _ = self.thumb_geometry()
            color = GOLD if self.scroll_grab is not None else BLUE
            self.canvas.rect(track, top, 10, height, '#070f17')
            self.canvas.rect(track, thumb_y, 10, thumb, color)
            self.canvas.rect(track, thumb_y, 2, thumb, '#b7e9ff')
            for dy in (-4, 0, 4):
                self.canvas.rect(track + 3, thumb_y + thumb / 2 + dy, 5, 2, FRAME_INK)
        clipped_canvas = isinstance(self.canvas, PygameCanvas)
        clip = self.canvas.world_clip(DEFENSE_LIST) if clipped_canvas else nullcontext()
        with clip:
            for index, defense in enumerate(DEFENSES):
                bounds = self.defense_row_bounds(index)
                hit_bounds = self.defense_button_bounds(index)
                if hit_bounds[3]:
                    self.button_surface(bounds if clipped_canvas else hit_bounds, defense.color,
                                        fill_color=DEFENSE_ROW_FILL)
                    if clipped_canvas or hit_bounds[3] == bounds[3]:
                        x, y, _, row_height = bounds
                        key_x = x + 8
                        key_width = self.draw_button_keycap(key_x, y, row_height, str(index + 1))
                        self.label(key_x + key_width + 6, y + row_height / 2, *defense.name,
                                   15, english_size=13)
                        self.draw_resource_cost(1068, y + row_height / 2, defense.cost[0], None)
                self.buttons.append(Button(hit_bounds, lambda kind=index: self.build_defense(kind)))
                if inside(*self.pointer, hit_bounds):
                    hovered_defense = index
        if game.phase == 'prepare' and not self.confirmation_open:
            active_defense = hovered_defense
            if (active_defense is None and self.prepare_focus_area != 'pad'
                    and self.focused_button_index is not None):
                focus = self.focused_button_index - self.prepare_defense_button_start
                if 0 <= focus < len(DEFENSES):
                    active_defense = focus
            if (active_defense is not None and self.scroll_grab is None and self.defense_drag is None
                    and self.defense_button_bounds(active_defense)[3]):
                self.draw_defense_tooltip(active_defense)
        self.draw_priced_button((868, REPAIR_TOP, 246, 50), ('修理禮堂', 'Repair auditorium'),
                                self.repair_auditorium, GREEN, 'R', (game.repair_cost, None),
                                size=16, english_size=13)
        self.draw_tower_upgrade_button(tower, endless_mode)
        self.button(868, 570, 246, 30, ('Del  拆除選取設施', 'Del  Dismantle defense'),
                    self.ask_demolition, RED, size=13,
                    selected_outline=tower is not None and not game.tutorial_active)
        if endless_mode:
            wave = game.wave + (1 if game.endless_ready else 2)
            start_title = (f'Backspace  開始第 {wave} 波', f'Backspace  Start Wave {wave}')
            if pending and game.phase == 'prepare':
                self.draw_event_alert(wave, pending)
        elif game.boss_preparation:
            start_title = ('Backspace  開始 Boss 戰', 'Backspace  Start boss fight')
        else:
            start_title = ('Backspace  開始下一波', 'Backspace  Start next wave')
        self.button(868, 606, 246, 44, start_title, self.start_next_wave,
                    pending[1] if pending else RED, True, size=14,
                    subtitle=self.event_title(pending) if pending else None,
                    hotkey='Backspace')

    def draw_resource_cost(self, x, y, parts, energy, *, primary=False):
        draw_resource_icon(self.canvas, x, y, energy=False)
        if energy is None:
            self.text(x + 11, y, str(parts), 14, BG if primary else GOLD, 'w')
            return
        self.text(x + 13, y, str(parts), 14, BG if primary else GOLD, 'w')
        energy_x = x + 40 + self.canvas.text_width(str(parts), 14)
        draw_resource_icon(self.canvas, energy_x, y, energy=True)
        self.text(energy_x + 13, y, str(energy), 14, BG if primary else PURPLE, 'w')

    def draw_priced_button(self, bounds, title, action, accent, hotkey, cost,
                           *, size, english_size, subtitle=None, latin_scale=1.0):
        x, y, width, height = bounds
        self.button_surface(bounds, accent, True)
        key_width = self.draw_button_keycap(x + 8, y, height, hotkey)
        label_x = x + (width + key_width + 8) / 2
        center = y + height / 2
        if subtitle:
            title_y, cost_y = center - 22, center
        else:
            gap = min(12, height * 0.19)
            title_y, cost_y = center - gap, center + gap
        self.label(label_x, title_y, *title, size, BG, 'center',
                   english_size=english_size, latin_scale=latin_scale)
        cost_x = label_x - 5 - self.canvas.text_width(str(cost[0]), 14) / 2
        if cost[1] is not None:
            cost_x -= 21 + self.canvas.text_width(str(cost[1]), 14) / 2
        self.draw_resource_cost(cost_x, cost_y, *cost, primary=True)
        if subtitle:
            self.label(label_x, center + 22, *subtitle, 14, BG, 'center',
                       english_size=16, latin_scale=1.15)
        self.buttons.append(Button(bounds, action))

    def draw_tower_upgrade_button(self, tower, endless_mode):
        bounds = (868, UPGRADE_TOP, 246, 564 - UPGRADE_TOP)
        upgrade = self.upgrade_selected_tower
        if tower is None:
            title = ('U  升級選取設施', 'U  Upgrade defense')
            self.button(*bounds, title, upgrade, BLUE, True, size=14,
                        english_size=17, latin_scale=1.4, hotkey='U')
            return
        cost = tower_upgrade_cost(tower.upgrade_level, endless=endless_mode)
        if cost is None:
            title = (f'U  已達到最大等級 Lv.{tower.upgrade_level}',
                     f'U  Max level reached: Lv.{tower.upgrade_level}')
            self.button(*bounds, title, upgrade, BLUE, True, size=14,
                        english_size=16, latin_scale=1.4, hotkey='U')
            return

        level = tower.upgrade_level + 1
        title = (f'升級至 Lv.{level}', f'Upgrade to Lv.{level}')
        definition = DEFENSES[tower.kind]
        subtitle = tower_perk_text(definition, tower.upgrade_level, endless_mode)
        self.draw_priced_button(bounds, title, upgrade, BLUE, 'U', cost,
                                size=16, english_size=17,
                                subtitle=subtitle, latin_scale=1.2)

    def event_title(self, pending):
        zh, en = pending[0]
        if self.game.next_event == 'bears':
            side, direction = wave_events.DIRECTIONS[self.game.bear_side]
            return f'{zh}・{side}方', f'{en} · {direction}'
        return zh, en

    def draw_event_alert(self, wave, pending):
        now = monotonic()
        if self.event_alert is None or self.event_alert[0] != wave:
            self.event_alert = (wave, now)
        age = now - self.event_alert[1]
        if age >= EVENT_ALERT_DURATION:
            return

        _, accent, first, second = pending
        zh, en = self.event_title(pending)
        if self.game.next_event == 'bears':
            count = wave_events.rush_size(wave)
            first = (f'開戰時額外湧入 {count} 隻小熊', f'{count} extra bears rush in at the start')
        x, y, width, height = 188, 116, 400, 96
        self.pixel_frame((x, y, width, height), EVENT_ALERT_FILL, accent, step=6, rim=3)
        self.canvas.rect(x + 23, y + 25, 8, 26, accent)
        self.canvas.rect(x + 23, y + 58, 8, 8, accent)
        self.label(x + 49, y + 21, f'第 {wave} 波・{zh}', f'Wave {wave} · {en}', 20, TEXT)
        self.label(x + 49, y + 48, *first, 14, accent)
        self.label(x + 49, y + 70, *second, 14, GOLD)
        left = 1 - age / EVENT_ALERT_DURATION
        self.canvas.rect(x + 13, y + height - 9, round((width - 26) * left), 2, accent)

    def draw_defense_tooltip(self, index):
        defense = DEFENSES[index]
        _, row_y, _, row_height = self.buttons[self.prepare_defense_button_start + index].bounds
        x, width, height = 519, 322, 114
        row_center = row_y + row_height / 2
        min_y = 225 if self.game.tutorial_active else FIELD[1] + 8
        y = max(min_y, row_center - height / 2)
        self.pixel_frame((x, y, width, height), PANEL, defense.color, step=5)
        self.canvas.polygon(
            ((x + width - 2, row_center - 7), (860, row_center),
             (x + width - 2, row_center + 7)),
            PANEL, outline=defense.color,
        )
        self.pixel_frame((x + 12, y + 25, 65, 65), FRAME_INSET, defense.color)
        self.canvas.portrait(defense.artwork, x + 17, y + 30, 55)
        self.label(x + 88, y + 23, *defense.name, 17, defense.color)
        description = defense.description
        if defense.mode == 'trap':
            description = ('淹沒單一敵人，Boss 則受到傷害。',
                           'Defeats one enemy. Damages bosses.')
        if defense.mode in ('stun', 'dog'):
            self.label(x + 88, y + 49, *description, 13, TEXT)
            self.label(x + 88, y + 66, f'每隻敵人暈眩、擊退合計限 {MAX_CONTROLS_PER_ENEMY} 次',
                       f'{MAX_CONTROLS_PER_ENEMY} stuns + pushes total per enemy', 12, TEXT)
        else:
            for line_index, line in enumerate(wrap(self.word(*description), width=32)):
                self.text(x + 88, y + 49 + line_index * 17, line, 13, TEXT)
        if defense.mode == 'vending':
            stats = (f'耐久 {self.game.build_hp(defense)}　{defense.interval:g} 秒生產・每波 1 次',
                     f'{self.game.build_hp(defense)} HP · {defense.interval:g}s · 1 batch/wave')
        elif defense.durability:
            stats = (f'耐久 {defense.durability}', f'Durability {defense.durability}')
        else:
            reach = self.relative_range(defense.reach)
            stats = (f'範圍 {reach}　冷卻 {defense.interval:g} 秒',
                     f'Range {reach}   Cooldown {defense.interval:g}s')
        self.label(x + 88, y + 91, *stats, 12, MUTED)

    def overlay(self, x, y, width, height):
        self.buttons.clear()
        self.pixel_box((x + 6, y + 7, width, height), FRAME_INK, 8)
        self.pixel_frame((x, y, width, height), PANEL, step=8, rim=4)

    def draw_title(self):
        self.canvas.title_background()
        # Keep the lit entrance and the characters at the sides of the lawn visible.
        if not (self.choosing_difficulty or self.choosing_training or self.choosing_drill):
            self.draw_menu_shortcut_stems(TITLE_SHORTCUT_Y)
        self.overlay(350, 242, 452, 202)
        self.label(576, 264, '國立清華大學', 'NATIONAL TSING HUA UNIVERSITY', 15, BLUE, 'center')
        self.label(578, 300, '大禮堂防衛戰', 'Auditorium Defense', 42, '#31556c', 'center')
        self.label(576, 297, '大禮堂防衛戰', 'Auditorium Defense', 42, TEXT, 'center')
        if self.choosing_drill is not None:
            title = (('射擊訓練・選擇難度', 'Shooting difficulty') if self.choosing_drill == 'shooting'
                     else ('走位訓練・選擇難度', 'Movement difficulty'))
            self.label(576, 331, *title, 16, MUTED, 'center')
            for index, (name, color) in enumerate(zip(DIFFICULTIES, (GREEN, BLUE, RED))):
                self.button(364 + index * 144, 349, 136, 44, name,
                            lambda level=index: self.start_training(self.choosing_drill, level),
                            color, True, size=15)
            self.button(499, 401, 154, 32, ('返回', 'Back'), self.choose_training,
                        size=12, hotkey='Esc')
            return
        if self.choosing_training:
            self.label(576, 331, '選擇訓練項目', 'Select a training drill', 16, MUTED, 'center')
            options = (
                (('射擊訓練', 'Shooting'), self.choose_shooting_difficulty, RED),
                (('走位訓練', 'Movement'), self.choose_movement_difficulty, BLUE),
                (('自由訓練', 'Free training'), self.start_training, GREEN),
            )
            for index, (title, action, color) in enumerate(options):
                self.button(364 + 144 * index, 349, 136, 44, title, action, color, True, size=15)
            self.button(499, 401, 154, 32, ('返回', 'Back'), self.back_to_mode_selection,
                        size=12, hotkey='Esc')
            return
        if self.choosing_difficulty:
            self.label(576, 331, '普通五波，困難八波並迎戰兩次 Boss。',
                       'Normal: 5 waves. Hard: 8 waves and two boss fights.',
                       16, MUTED, 'center')
            self.button(364, 349, 206, 44, ('普通', 'Normal'), self.start, BLUE, True)
            self.button(582, 349, 206, 44, ('困難', 'Hard'), self.start_hard, RED, True)
            self.button(499, 401, 154, 32, ('Esc  返回', 'Esc  Back'),
                        self.back_to_mode_selection, size=12)
            return
        self.label(576, 331, '選擇遊戲模式', 'Select a game mode', 16, MUTED, 'center')
        self.button(364, 349, 136, 44, ('一般模式', 'Standard mode'),
                    self.choose_difficulty, BLUE, True, size=15)
        self.button(508, 349, 136, 44, ('無限模式', 'Endless mode'),
                    self.start_endless, RED, True, size=15)
        self.button(652, 349, 136, 44, ('訓練場', 'Training ground'),
                    self.choose_training, GREEN, True, size=15)
        self.button(364, 401, 206, 32, ('操作說明', 'Controls'), self.help,
                    size=13, hotkey='H')
        self.button(582, 401, 206, 32, ('手把手教學', 'Guided tutorial'),
                    self.start_tutorial, GREEN, size=13)
        self.draw_menu_shortcuts(TITLE_SHORTCUT_Y)
        self.pixel_frame((408, 461, 336, 32), FRAME_INK, step=4)
        self.label(576, 477, 'WASD 移動 · Space/右鍵 近戰 · Esc 暫停',
                   'WASD Move · Space/RMB Melee · Esc Pause', 15, MUTED, 'center')

    def draw_help(self):
        self.overlay(68, 35, 1016, 650)
        self.label(104, 84, '操作說明', 'Controls', 30)
        self.button(854, 62, 194, 44, ('返回主選單', 'Main menu'), self.title,
                    BLUE, True, hotkey='Esc')
        self.canvas.rect(575, 130, 2, 516, FRAME_EDGE)

        def section(x, y, heading, accent, rows):
            self.label(x, y, *heading, 20, accent)
            self.canvas.rect(x, y + 17, 448, 2, accent)
            for index, (zh, en, keys_zh, keys_en) in enumerate(rows):
                row_y = y + 42 + index * (28 if len(rows) > 8 else 36)
                self.label(x, row_y, zh, en, 16, TEXT)
                self.draw_key_hint(x + 181, row_y, keys_zh, keys_en, 15, MUTED)

        section(104, 144, ('移動與戰鬥', 'Movement and combat'), GOLD, (
            ('移動守衛', 'Move', '[W][A][S][D]', '[W][A][S][D]'),
            ('拾取零件與能量', 'Collect drops', '走近掉落物', 'Walk near drops'),
            ('兩種模式近戰', 'Melee (both modes)', '[Space] 或在場上按右鍵', '[Space] or right-click the field'),
            ('一般模式近戰', 'Standard melee', '也可在場上按左鍵', 'Left-click also works'),
            ('一般模式射擊', 'Standard shooting', '自動射擊，不用按鍵', 'Automatic'),
            ('無限模式射擊', 'Endless shooting', '滑鼠瞄準，點擊或按住左鍵', 'Aim, then click or hold [LMB]'),
            ('無限模式縮放', 'Endless zoom', '滾輪上滑放大，下滑縮小', 'Wheel up / down to zoom in / out'),
            ('角色升級時選技能', 'Choose an upgrade', '[1] 至 [3] 選擇，[R] 重抽一次', '[1]–[3] choose, [R] reroll once'),
            ('遺物三選一', 'Relic choice', '[1] 至 [3] 或點選卡片', '[1]–[3] or click a card'),
            ('深海突襲', 'Abyssal Dash', '取得後移動時按 [Shift]', 'Once acquired, move + [Shift]'),
        ))
        section(600, 144, ('備戰與建造', 'Preparation and building'), GOLD, (
            ('選擇塔位', 'Select a pad', '[←][→]、[P] 或點選塔位', '[←][→], [P] or click a pad'),
            ('解鎖塔位', 'Unlock a pad', '點選有鎖頭的塔位', 'Click a locked pad'),
            ('選設施並建造', 'Select and build', '[↑][↓] 選設施，再按 [Enter]', '[↑][↓] select, [Enter] builds'),
            ('直接建造', 'Quick build', '[1] 至 [6] 或滾輪捲動後點選', '[1] to [6] or scroll and click'),
            ('升級設施', 'Upgrade a defense', '選好塔位後按 [U]', 'Select its pad and press [U]'),
            ('拆除設施', 'Dismantle', '選好塔位後按 [Delete] 並確認', '[Delete] on pad, then confirm'),
            ('修復大禮堂', 'Repair auditorium', '[R]', '[R]'),
            ('開始下一波', 'Start next wave', '[Backspace]', '[Backspace]'),
        ))
        section(104, 480, ('遊戲控制', 'Game controls'), GREEN, (
            ('切換倍速', 'Change speed', '[Q]  1× / 1.5× / 2×', '[Q]  1× / 1.5× / 2×'),
            ('暫停・開關音效', 'Pause · Sound', '[Esc] 暫停或繼續，[M] 音效', '[Esc] pause, [M] sound'),
            ('重新開始', 'Restart', '在暫停或結算畫面按 [R]', '[R] on pause or results screen'),
            ('開啟操作說明', 'Open controls', '在主選單按 [H]', '[H] on the main menu'),
        ))
        section(600, 480, ('選單操作', 'Menus'), GREEN, (
            ('下一個按鈕', 'Next button', '[Tab]', '[Tab]'),
            ('上一個按鈕', 'Previous button', '[Shift] + [Tab]', '[Shift] + [Tab]'),
            ('確認選擇', 'Confirm', '[Enter] 或點選按鈕', '[Enter] or click the button'),
            ('返回或取消', 'Back or cancel', '[Esc]', '[Esc]'),
        ))

    @staticmethod
    def relative_range(pixels):
        """Convert engine distance to a relative 0–200 scale in steps of five."""
        return min(200, int((pixels / 2 + 2.5) // 5) * 5)

    def encyclopedia_profiles(self):
        if self.encyclopedia_category == 0:
            damage = self.game.damage
            melee_damage = damage + 16
            return [(
                '守衛', 'Defender', 'defender', (
                    ('生命值', 'Health', f'{self.game.max_player_hp} HP', f'{self.game.max_player_hp} HP'),
                    ('移動速度', 'Move speed', f'{self.game.player_speed} /秒', f'{self.game.player_speed} /s'),
                    ('自動遠程傷害', 'Auto ranged damage', str(damage), str(damage)),
                    ('射程', 'Range', str(self.relative_range(PLAYER_RANGED_RANGE)),
                     str(self.relative_range(PLAYER_RANGED_RANGE))),
                    ('遠程射速', 'Ranged fire rate', f'{self.game.player_ranged_rate:.2f} 發／秒',
                     f'{self.game.player_ranged_rate:.2f} shots/s'),
                    ('索敵模式', 'Targeting', '遠程鎖定最近；近戰命中範圍內全部',
                     'Ranged targets nearest; melee hits all nearby'),
                    ('手動近戰', 'Manual melee',
                     f'{melee_damage} 傷害 / 半徑 {self.game.player_melee_range} 像素',
                     f'{melee_damage} damage / Radius {self.game.player_melee_range}px'),
                    ('近戰冷卻', 'Melee cooldown', f'{PLAYER_MELEE_COOLDOWN:.2f} 秒',
                     f'{PLAYER_MELEE_COOLDOWN:.2f} s'),
                    ('資源吸附', 'Pickup radius', f'{self.game.player_pickup_range} 像素',
                     f'{self.game.player_pickup_range}px'),
                ),
            )]

        if self.encyclopedia_category == 1:
            profiles = []
            for index, kind in sorted(enumerate(ENEMY_KINDS), key=lambda item: item[1].boss):
                shark = index == SHARK_BOSS_KIND
                if kind.boss:
                    if shark:
                        phase_hp = standard_boss_hp(kind, len(HARD_WAVES) - 1, 'hard', 2)
                    else:
                        phase_hp = standard_boss_hp(kind, BOSS_WAVE, 'normal', 1)
                    health = f'{phase_hp} × {BOSS_PHASE_COUNT} 階'
                    health_en = f'{phase_hp} × {BOSS_PHASE_COUNT} phases'
                    target_zh, target_en = '朝禮堂前進', 'Advances toward the auditorium'
                    special_zh = '三階段，左右交替重現；第2/3階段速度 ×1.2/×1.35'
                    special_en = 'Three phases; alternates sides; phases 2/3 speed ×1.2/×1.35'
                    if shark:
                        special_zh = '困難第 8 波；無限第 20 波起的每場 Boss 戰'
                        special_en = 'Hard wave 8; Endless boss waves from wave 20'
                else:
                    health = f'{kind.hp} HP'
                    health_en = f'{kind.hp} HP'
                    if kind.targets_player:
                        target_zh, target_en = '主動追擊玩家', 'Chases the player'
                        special_zh, special_en = '快速近戰追兵', 'Fast melee pursuer'
                    elif kind.ranged:
                        target_zh, target_en = '朝基地前進並在射程外攻擊', 'Approaches and attacks the base from range'
                        special_zh, special_en = '遠程攻擊', 'Ranged attacker'
                    else:
                        target_zh, target_en = '朝基地前進', 'Advances toward the base'
                        if index == NAIMOUSE_KIND:
                            special_zh = (f'每行走 {MILK_EGG_INTERVAL:g} 秒產下紅色奶蛋（生命 {MILK_EGG_HP_RATIO:.0%}），'
                                          f'{MILK_EGG_HATCH_TIME:g} 秒後孵出克隆體，克隆體不掉零件或能量。')
                            special_en = (f'Lays a red egg ({MILK_EGG_HP_RATIO:.0%} HP) every {MILK_EGG_INTERVAL:g}s of walking. '
                                          f'Hatches in {MILK_EGG_HATCH_TIME:g}s. Clones drop no parts or energy.')
                        elif kind.dash_interval:
                            special_zh = f'每 {kind.dash_interval:g} 秒衝刺 {kind.dash_duration:g} 秒'
                            special_en = f'Dashes for {kind.dash_duration:g}s every {kind.dash_interval:g}s'
                        else:
                            special_zh, special_en = '近戰攻擊', 'Melee attacker'

                attack_range = self.relative_range(kind.attack_range) if kind.ranged else None
                range_zh = str(attack_range) if attack_range is not None else '接觸'
                range_en = str(attack_range) if attack_range is not None else 'Contact'
                if kind.targets_player:
                    damage_zh = f'玩家 {kind.player_damage}'
                    damage_en = f'{kind.player_damage} to player'
                else:
                    damage_zh = f'玩家 {kind.player_damage} / 禮堂 {kind.base_damage}'
                    damage_en = f'Player {kind.player_damage} / base {kind.base_damage}'
                if shark:
                    special_row = (
                        '二、三階招式', 'Phase 2–3 attacks',
                        '破浪衝刺：橫向離開預警路線。潮汐爆破：避開依序爆發的水柱。',
                        'Surf rush: sidestep the lane. Tidal eruptions: avoid the marked geysers.',
                    )
                elif kind.boss:
                    special_row = (
                        '二、三階招式', 'Phase 2–3 attacks',
                        '二階避開繞身奶蛋，三階看地面預警並移到裂線之間',
                        'Dodge orbiting eggs; then move into the gaps between fissures.',
                    )
                else:
                    special_row = (
                        '巨大化', 'Giants',
                        f'無限模式第 {endless.FIRST_GIANT_WAVE} 波起，生命 ×{endless.GIANT_HP_MULTIPLIER:g}、'
                        f'移速 ×{endless.GIANT_SPEED_MULTIPLIER:g}，擊倒後分裂成兩隻同種小怪。',
                        f'Endless wave {endless.FIRST_GIANT_WAVE}+, {endless.GIANT_HP_MULTIPLIER:g}× HP, '
                        f'{endless.GIANT_SPEED_MULTIPLIER:g}× speed. Splits into two regulars on defeat.',
                    )
                if shark:
                    scaling = ('後兩階移速 ×1.2／×1.35；無限模式依波次提升',
                               'Phases 2/3 move at ×1.2/×1.35 speed; stats scale in Endless')
                else:
                    scaling = ('速度每波 +8%；一般敵人生命每波 +6，Boss 每階 +120',
                               '+8% speed per wave; +6 regular HP or +120 boss HP per phase per wave')
                profiles.append((kind.name[0], kind.name[1], kind.artwork, (
                    ('生命值', 'Health', health, health_en),
                    ('移動速度', 'Move speed', f'{kind.speed} /秒', f'{kind.speed} /s'),
                    ('攻擊傷害', 'Attack damage', damage_zh, damage_en),
                    ('射程', 'Range', range_zh, range_en),
                    ('攻擊間隔', 'Attack interval', f'{kind.attack_interval:g} 秒',
                     f'{kind.attack_interval:g} s'),
                    ('索敵模式', 'Targeting', target_zh, target_en),
                    ('特性', 'Special', special_zh, special_en),
                    special_row,
                    ('波次成長', 'Wave scaling', *scaling),
                )))
            return profiles

        profiles = []
        for defense in DEFENSES:
            if defense.mode == 'vending':
                profiles.append((*defense.name, defense.artwork, (
                    ('耐久', 'Durability', f'{defense.durability} HP', f'{defense.durability} HP'),
                    ('建造花費', 'Build cost', f'{defense.cost[0]} 零件', f'{defense.cost[0]} parts'),
                    ('生產間隔', 'Interval', f'每 {defense.interval:g} 秒，初始每波限 1 次', f'Every {defense.interval:g}s, once per wave at Lv.1'),
                    ('產出', 'Output', '向周圍噴出 1 零件和 1 能量', 'Dispenses 1 part and 1 energy nearby'),
                    ('升級', 'Upgrade', '每波多 1 次，每次多 1 份資源，耐久不變', '+1 batch per wave, +1 drop per batch. HP unchanged.'),
                    ('防守', 'Defense', f'吸引範圍 {defense.reach} 內的敵人攻擊，耐久歸零時被摧毀',
                     f'Draws enemies within {defense.reach} units until destroyed'),
                    ('無限 Lv.4', 'Endless Lv.4', f'每次額外噴出零食，回復守衛 {SNACK_HEAL} HP',
                     f'Adds a snack that restores {SNACK_HEAL} HP per batch'),
                )))
                continue
            attack_range = self.relative_range(defense.reach) if defense.reach else None
            range_zh = str(attack_range) if attack_range is not None else '阻擋路線'
            range_en = str(attack_range) if attack_range is not None else 'Blocks a route'
            if defense.mode == 'stun':
                damage_zh, damage_en = '傷害 0；範圍暈眩', '0 damage; area stun'
                targeting_zh, targeting_en = '範圍內所有敵人', 'All enemies in range'
                special_zh = f'暈眩 {defense.stun_duration:g} 秒；Lv.2/3 射程 +10/+20、冷卻 -20%/-35%'
                special_en = f'Stun {defense.stun_duration:g}s; Lv2/3 range +10/+20, cooldown -20%/-35%'
            elif defense.mode == 'wall':
                damage_zh, damage_en = '不造成傷害', 'No damage'
                targeting_zh, targeting_en = '阻擋敵人前進路線', 'Blocks enemy paths'
                special_zh = f'耐久 {defense.durability}；Lv.2 +44，Lv.3 再 +60'
                special_en = f'{defense.durability} durability; Lv2 +44, Lv3 +60'
            elif defense.mode == 'trap':
                damage_zh, damage_en = '一般敵人秒殺；Boss 180/240/320', 'Kills regular enemies; 180/240/320 to boss'
                targeting_zh, targeting_en = '射程內最近敵人', 'Nearest enemy in range'
                special_zh = 'Lv.2/3 射程 +10/+20、冷卻 -20%/-35%'
                special_en = 'Lv2/3 range +10/+20, cooldown -20%/-35%'
            elif defense.mode == 'dog':
                damage_zh = f'{defense.damage}/{defense.damage * 3 // 2}/{defense.damage * 2}'
                damage_en = f'{defense.damage}/{defense.damage * 3 // 2}/{defense.damage * 2}'
                targeting_zh, targeting_en = '範圍內所有敵人', 'All enemies in range'
                special_zh = '擊退力 34/40/46（Boss 再減半）；Lv.2/3 射程 +10/+20、冷卻 -20%/-35%'
                special_en = 'Knockback 34/40/46; halved again vs. bosses; Lv2/3 range +10/+20, cooldown -20%/-35%'
            elif defense.mode == 'egg':
                damage_zh = f'{defense.damage}/{defense.damage * 3 // 2}/{defense.damage * 2} 單體'
                damage_en = f'{defense.damage}/{defense.damage * 3 // 2}/{defense.damage * 2} direct'
                targeting_zh, targeting_en = '射程內最近敵人；直線飛行可閃避', 'Nearest in range; projectile can miss'
                splash = self.relative_range(defense.splash_radius)
                special_zh = f'濺射半徑 {splash}；彈速 420/秒；最高等級傷害 ×2、射程 +20'
                special_en = f'Splash {splash}; shot 420/s; Lv3 ×2 damage, +20 range'
            else:
                damage_zh, damage_en = f'{defense.damage}', f'{defense.damage}'
                targeting_zh, targeting_en = '射程內最近敵人', 'Nearest enemy in range'
                special_zh = 'Lv.2 傷害 +50%；Lv.3 傷害 ×2、射程 +40'
                special_en = 'Lv2 +50% damage; Lv3 ×2 damage, +40 range'
            interval_zh = f'{defense.interval:g} 秒' if defense.interval else '—'
            interval_en = f'{defense.interval:g} s' if defense.interval else '—'
            durability_zh = f'{defense.durability} HP' if defense.durability else '—'
            durability_en = f'{defense.durability} HP' if defense.durability else '—'
            cost_zh = f'{defense.cost[0]} 零件'
            cost_en = f'{defense.cost[0]} parts'
            control_rows = ()
            if defense.mode in ('stun', 'dog'):
                control_rows = ((
                    '控制上限', 'Control limit',
                    f'每隻敵人合計最多被擊退或暈眩 {MAX_CONTROLS_PER_ENEMY} 次，達上限後牛排仍會造成傷害。',
                    f'{MAX_CONTROLS_PER_ENEMY} stuns and knockbacks combined per enemy. Steak still deals damage.',
                ),)
            profiles.append((defense.name[0], defense.name[1], defense.artwork, (
                ('耐久', 'Durability', durability_zh, durability_en),
                ('射程', 'Range', range_zh, range_en),
                ('攻擊傷害', 'Attack damage', damage_zh, damage_en),
                ('攻擊間隔', 'Attack interval', interval_zh, interval_en),
                ('索敵模式', 'Targeting', targeting_zh, targeting_en),
                ('建造花費', 'Build cost', cost_zh, cost_en),
                ('特性 / 升級', 'Special / upgrade', special_zh, special_en),
                *control_rows,
            )))
        return profiles

    def draw_encyclopedia(self):
        self.overlay(48, 44, 1056, 632)
        heading_size, body_size = 22, 14
        english_heading_size, english_body_size = 28, 18
        heading_latin_scale = english_heading_size / heading_size
        body_latin_scale = english_body_size / body_size
        self.label(576, 76, '角色與防禦圖鑑', 'Character & Defense Encyclopedia',
                   heading_size, TEXT, 'center', english_size=english_heading_size,
                   latin_scale=heading_latin_scale)
        category_names = (
            ('主角', 'Hero'), ('敵人', 'Enemies'), ('防禦塔', 'Defenses'),
        )
        for index, title in enumerate(category_names):
            self.button(185 + index * 261, 95, 235, 34, title,
                        lambda category=index: self.set_encyclopedia_category(category),
                        GREEN if index == self.encyclopedia_category else BLUE,
                        index == self.encyclopedia_category, size=body_size,
                        english_size=english_body_size, latin_scale=body_latin_scale)

        profiles = self.encyclopedia_profiles()
        self.encyclopedia_index %= len(profiles)
        tab_gap = 8
        tab_width = (984 - tab_gap * (len(profiles) - 1)) / len(profiles)
        for index, profile in enumerate(profiles):
            x = 84 + index * (tab_width + tab_gap)
            tab_names = profile[:2]
            if profile[2] == 'boss':
                tab_names = ('Tung Tung', 'Tung Tung')
            elif profile[2] == 'shark':
                tab_names = ('Tralalero', 'Tralalero')
            self.button(x, 140, tab_width, 34, tab_names,
                        lambda item=index: self.select_encyclopedia_profile(item),
                        BLUE if index == self.encyclopedia_index else BORDER,
                        index == self.encyclopedia_index, size=body_size,
                        english_size=english_body_size, latin_scale=body_latin_scale)

        name_zh, name_en, artwork, rows = profiles[self.encyclopedia_index]
        portrait_x, portrait_y, portrait_size = 133, 224, 176
        self.pixel_frame((portrait_x - 6, portrait_y - 6,
                          portrait_size + 12, portrait_size + 12), FRAME_INSET, BLUE)
        self.canvas.portrait(artwork, portrait_x, portrait_y, portrait_size)
        if artwork == 'vending_machine':
            self.pixel_frame((144, 474, 154, 58), FRAME_INSET, GOLD, step=4, rim=2)
            self.canvas.portrait('snack', 151, 482, 42)
            self.label(241, 491, '回血零食', 'Snack', 15, GOLD, 'center')
            self.text(241, 514, f'+{SNACK_HEAL} HP', 16, GREEN, 'center')
        self.label(portrait_x + portrait_size / 2, 425, name_zh, name_en,
                   heading_size, TEXT, 'center', english_size=english_heading_size,
                   latin_scale=heading_latin_scale)
        self.canvas.text(921, 187, f'{self.encyclopedia_index + 1} / {len(profiles)}',
                         english_body_size, MUTED, 'e', regular_digits=True)

        stats_x, value_x = 364, 535
        size = body_size if self.canvas.chinese else english_body_size
        latin_scale = body_latin_scale if self.canvas.chinese else 1.0
        for index, (label_zh, label_en, value_zh, value_en) in enumerate(rows):
            y = 218 + index * 43
            self.canvas.text(stats_x, y, self.word(label_zh, label_en), size, BLUE, 'w',
                             latin_scale=latin_scale, regular_digits=True)
            value = self.word(value_zh, value_en)
            lines = self.encyclopedia_value_lines(value, size, 1046 - value_x, latin_scale)
            for line_index, line in enumerate(lines):
                line_y = y + (line_index - (len(lines) - 1) / 2) * 20
                self.canvas.text(value_x, line_y, line, size, TEXT, 'w',
                                 latin_scale=latin_scale, regular_digits=True)

        self.draw_key_hint(104, 631, '[←][→] 移動　[↑] 回分類　[↓] 進項目',
                           '[←][→] Move   [↑] Category   [↓] Items',
                           size, MUTED)
        self.button(870, 608, 164, 42, ('返回', 'Back'),
                    self.close_encyclopedia, GREEN, True, size=body_size,
                    english_size=english_body_size)

    def encyclopedia_value_lines(self, value, size, max_width, latin_scale):
        if self.canvas.text_width(value, size, latin_scale) <= max_width:
            return (value,)
        for index in range(len(value) - 1, 0, -1):
            if value[index].isspace() or value[index - 1] in '；、，':
                head = value[:index].rstrip()
                if self.canvas.text_width(head, size, latin_scale) <= max_width:
                    tail = self.encyclopedia_value_lines(value[index:].lstrip(), size, max_width, latin_scale)
                    return head, *tail
        return (value,)

    def tutorial_marker(self, bounds, *, from_left=False):
        """Mark a target without covering its image or intercepting clicks."""
        x, y, width, height = bounds
        draw = self.canvas
        color = GOLD if int(self.focus_flash_elapsed * 4) % 2 == 0 else '#d8a659'
        for left, direction_x in ((x, 1), (x + width, -1)):
            for top, direction_y in ((y, 1), (y + height, -1)):
                for end in ((left + 11 * direction_x, top), (left, top + 11 * direction_y)):
                    draw.line((left, top), end, FRAME_INK, width=6)
                    draw.line((left, top), end, color, width=2)
        if from_left:
            middle = y + height / 2
            arrow = ((x - 16, middle - 6), (x - 5, middle), (x - 16, middle + 6))
        else:
            middle = x + width / 2
            arrow = ((middle - 6, y - 12), (middle + 6, y - 12), (middle, y - 3))
        draw.polygon(arrow, color, outline=FRAME_INK)

    def draw_tutorial_targets(self):
        game, step = self.game, self.tutorial_step
        if step == TUTORIAL_MOVE:
            self.tutorial_marker((game.player_x - 24, game.player_y - 82, 48, 101))
        elif step == TUTORIAL_MELEE and game.enemies:
            enemy = game.enemies[0]
            self.tutorial_marker((enemy.x - 25, enemy.y - 58, 50, 76))
        elif step == TUTORIAL_GATHER and game.drops:
            left = min(drop.x for drop in game.drops) - 14
            top = min(drop.y - drop.lift for drop in game.drops) - 14
            right = max(drop.x for drop in game.drops) + 14
            bottom = max(drop.y for drop in game.drops) + 14
            self.tutorial_marker((left, top, right - left, bottom - top))
        elif step in (TUTORIAL_PAD, TUTORIAL_BUILD, TUTORIAL_UPGRADE):
            index = self.prepare_focused_pad
            if step == TUTORIAL_UPGRADE and game.towers[index] is None:
                index = next(i for i, tower in enumerate(game.towers) if tower is not None)
            x, y = game.pads[index]
            self.tutorial_marker((x - 29, y - 32, 58, 62), from_left=y < 263)

        button_offset = {
            TUTORIAL_BUILD: 1,
            TUTORIAL_UPGRADE: PREP_UPGRADE,
            TUTORIAL_REPAIR: PREP_REPAIR,
            TUTORIAL_START: PREP_NEXT_WAVE,
        }.get(step)
        if step == TUTORIAL_BUILD and not self.defense_button_bounds(1)[3]:
            self.tutorial_marker(DEFENSE_LIST, from_left=True)
            return
        if button_offset is not None and game.phase == 'prepare':
            x, y, width, height = self.buttons[
                self.prepare_defense_button_start + button_offset
            ].bounds
            self.tutorial_marker((x - 3, y - 3, width + 6, height + 6), from_left=True)
        if step == TUTORIAL_REPAIR:
            self.tutorial_marker((541, 28, 207, 46), from_left=True)

    def draw_tutorial_hint(self):
        if (not self.game.tutorial_active or self.game.phase not in ('combat', 'prepare')
                or self.exit_confirmation):
            return
        lessons = (
            (('移動守衛', 'Move the defender'), ('W', 'A', 'S', 'D'),
             ('按 [W] 往上、[S] 往下、[A] 往左、[D] 往右。', 'Press [W] for up, [S] for down, [A] for left or [D] for right.'),
             ('按住按鍵持續移動，同時按兩個方向可斜走。', 'Hold a key to keep moving. Combine two directions to move diagonally.')),
            (('近戰攻擊', 'Melee attack'), ('SPACE', 'RMB'),
             ('走近亮框內的熊，按 [Space] 或在場上按右鍵攻擊。', 'Move close to the highlighted bear. Press [Space] or right-click the field.'),
             ('一般模式也可按左鍵近戰。無限模式則用左鍵射擊。', 'Left-click for melee in Standard or to shoot in Endless.')),
            (('拾取零件與能量', 'Collect parts and energy'), ('W', 'A', 'S', 'D'),
             ('走向亮框內的金色齒輪和紫色水晶，兩種都要撿。', 'Walk toward both highlighted drops, the gold gear and the purple crystal.'),
             ('靠近就會自動拾取，不用點擊。', 'Move close to collect them automatically. No click needed.')),
            (('選擇塔位', 'Select a pad'), ('←', '→', 'P'),
             ('點選場上有編號的空塔位。', 'Click an empty numbered pad on the field.'),
             ('也可按 [←][→] 切換塔位，或按 [P] 選下一個。', 'Use [←][→] to switch pads or press [P] for the next one.')),
            (('建造防禦設施', 'Build a defense'), ('2', 'ENTER'),
             ('按 [2] 或用滾輪找到「施工圍牆」並點選。', 'Press [2] or scroll to Construction wall and click it.'),
             ('也可按 [↑][↓] 選擇設施，再按 [Enter] 建造。', 'You can also select a defense with [↑][↓] and build it with [Enter].')),
            (('升級設施', 'Upgrade a defense'), ('U',),
             ('選取剛建好設施的塔位，再按 [U] 升級。', 'Select the pad you just built on and press [U] to upgrade.'),
             ('建造與修復只需零件，升級還要消耗能量。', 'Building and repairs use parts. Upgrades also need energy.')),
            (('修復大禮堂', 'Repair the auditorium'), ('R',),
             ('備戰時按 [R] 修復大禮堂。', 'Press [R] during preparation to repair the auditorium.'),
             ('也可點右側亮框內的「修理禮堂」。', 'You can also click the highlighted Repair auditorium button on the right.')),
            (('開始第一波', 'Start wave 1'), ('BACKSPACE',),
             ('按 [Backspace] 或點右下方亮框按鈕，結束教學並開始第一波。', 'Press [Backspace] or click the highlighted button to leave the tutorial and start wave 1.'),
             ('按 [Q] 切換倍速，按 [Esc] 暫停或繼續。', 'Use [Q] to change speed and [Esc] to pause or resume.')),
        )
        step = self.tutorial_step
        self.tutorial_shown_step = step
        title, keys, instruction, hint = lessons[step]
        completed = self.tutorial_transition_left > 0
        self.pixel_frame((42, 118, 768, 100), FRAME_INSET, GOLD, rim=3)
        self.pixel_frame((55, 126, 53, 24), FRAME_INK, GOLD, step=2, rim=1)
        self.text(81, 138, f'{step + 1}/{len(lessons)}', 13, GOLD, 'center')
        self.label(122, 138, *title, 19, TEXT)
        if not completed:
            self.draw_tutorial_targets()
        right = 792
        for key in reversed(keys):
            width = max(32, 14 + 9 * len(key))
            self.pixel_frame((right - width, 126, width, 24), FRAME_INK, GOLD, step=2, rim=1)
            self.text(right - width / 2, 138, key, 13, GOLD, 'center')
            right -= width + 6
        self.draw_key_hint(58, 163, *instruction, 15, TEXT)
        self.draw_key_hint(58, 189, *hint, 13, MUTED)
        status = ('已完成', 'Complete') if completed else ('未完成', 'Incomplete')
        self.label(792, 204, *status, 13, GREEN if completed else MUTED, 'e')

    def draw_upgrade(self):
        self.shown_upgrade_choices = self.game.upgrade_choices
        self.overlay(230, 252, 692, 293)
        self.label(576, 294, '角色升級', 'Level up', 29, GREEN, 'center')
        self.label(576, 335, '按 1–3 或點擊選擇一項強化', 'Press 1–3 or click to choose an upgrade',
                   16, MUTED, 'center')
        for index, upgrade in enumerate(self.shown_upgrade_choices):
            x = 251 + 221 * index
            title, color = upgrade.title, upgrade.color
            self.button(x, 370, 208, 40, (f'{index + 1}  {title[0]}', f'{index + 1}  {title[1]}'),
                        lambda choice=index: self.select_player_upgrade(choice), color,
                        selected_outline=True)
            self.label(x + 104, 434, *upgrade.description, 15, color, 'center')

        game = self.game
        self.canvas.rect(253, 461, 646, 2, MUTED)
        draw_resource_icon(self.canvas, 278, 499, energy=True)
        self.label(296, 499, f'持有能量 {game.energy}', f'Energy {game.energy}', 17, PURPLE)
        cost = game.reroll_cost
        if game.reroll_used:
            self.label(666, 499, '本次升級已重抽', 'Reroll used for this level', 17, MUTED, 'center')
        elif game.energy < cost:
            self.label(666, 499, f'能量不足，重抽需要 {cost} 能量',
                       f'Not enough energy. Reroll costs {cost}.', 16, RED, 'center')
        else:
            self.button(456, 479, 244, 40, (f'R  重抽・{cost} 能量', f'R  Reroll · {cost} energy'),
                        self.select_player_upgrade, PURPLE, True, size=16, hotkey='R')
            self.label(798, 499, '每次升級限一次', 'Once per level', 15, MUTED, 'center')

    def draw_damage_stats(self, top):
        damage = self.game.stats.damage
        total = sum(damage.values())
        self.pixel_frame((174, top, 510, 280), FRAME_INK)
        self.label(195, top + 29, '傷害分布', 'Damage breakdown', 19, GOLD)
        self.label(663, top + 29, f'總計 {total:,}', f'Total {total:,}', 16, TEXT, 'e')
        self.canvas.rect(195, top + 51, 468, 2, FRAME_INSET)
        if not total:
            self.label(429, top + 162, '本局未造成傷害', 'No damage dealt', 17, MUTED, 'center')
            return

        sources = {
            'ranged': (('玩家遠程', 'Ranged'), BLUE),
            'melee': (('玩家近戰', 'Melee'), GREEN),
            'skill': (('遺物與環繞蛋', 'Relics & orbit'), RED),
        }
        for defense in DEFENSES:
            sources[defense.mode] = defense.name, defense.color
        for row, (source, amount) in enumerate(sorted(damage.items(), key=lambda pair: -pair[1])):
            name, color = sources[source]
            y = top + 78 + row * 35
            share = amount / total
            self.label(195, y, *name, 15, TEXT)
            self.canvas.rect(342, y - 5, 130, 10, FRAME_INSET)
            self.canvas.rect(342, y - 5, max(1, round(130 * share)), 10, color)
            self.text(592, y, f'{amount:,}', 15 if amount < 10_000_000 else 12, TEXT, 'e')
            percent = '<0.1%' if share < 0.001 else f'{share:.1%}'
            self.text(663, y, percent, 15, color, 'e')

    def draw_resource_stats(self, top):
        stats = self.game.stats
        self.pixel_frame((700, top, 278, 280), FRAME_INK)
        self.label(721, top + 29, '資源與維修', 'Resources & repairs', 19, GOLD)
        self.canvas.rect(721, top + 51, 236, 2, FRAME_INSET)
        rows = (
            ('拾取零件', 'Parts collected', stats.parts_collected),
            ('拾取能量', 'Energy collected', stats.energy_collected),
            ('建設耗用零件', 'Build cost (parts)', stats.construction_parts),
            ('建設耗用能量', 'Build cost (energy)', stats.construction_energy),
        )
        for row, (zh, en, value) in enumerate(rows):
            y = top + 78 + row * 39
            draw_resource_icon(self.canvas, 731, y, energy=row % 2 == 1)
            self.label(751, y, zh, en, 15, TEXT, english_size=14)
            self.text(957, y, f'{value:,}', 16, TEXT, 'e')
        self.canvas.rect(721, top + 222, 236, 2, FRAME_INSET)
        self.label(721, top + 248, '禮堂維修次數', 'Auditorium repairs', 15, GREEN)
        self.text(957, top + 248, f'{stats.repairs:,}', 16, GREEN, 'e')

    def draw_training_result(self):
        drill = self.drill
        self.canvas.translucent_rect(0, 0, WIDTH, HEIGHT, BG, 145)
        self.overlay(314, 192, 524, 346)
        title = ('訓練完成', 'Training complete') if drill.completed else ('訓練失敗', 'Training failed')
        self.label(576, 248, *title, 30, GREEN if drill.completed else RED, 'center')
        hits = self.game.kills
        score = drill.result_score(hits)
        self.label(576, 300, f'分數 {score:,}', f'Score {score:,}', 26, GOLD, 'center')
        if drill.kind == 'shooting':
            accuracy = f'{drill.accuracy(hits):.1%}'
            self.label(576, 344, f'命中率 {accuracy}（{hits}/{drill.shots_fired}）',
                       f'Accuracy {accuracy} ({hits}/{drill.shots_fired})', 16, TEXT, 'center')
            self.label(576, 372, f'耗時 {drill.elapsed:.1f} 秒',
                       f'Time {drill.elapsed:.1f} seconds', 16, TEXT, 'center')
        else:
            self.label(576, 350, f'存活 {drill.elapsed:.1f} 秒',
                       f'Survived {drill.elapsed:.1f}s', 17, TEXT, 'center')
        if self.can_record_training_score:
            self.button(350, 407, 216, 40, ('登錄成績', 'Record score'), self.open_score_entry, GREEN, True)
        else:
            self.label(458, 427, '成績已登錄', 'Score recorded', 16, GREEN, 'center')
        self.button(586, 407, 216, 40, ('排行榜', 'Leaderboard'), self.open_leaderboard, GOLD)
        self.button(350, 467, 216, 44, ('再練一次', 'Retry'), self.restart,
                    BLUE, True, hotkey='R')
        self.button(586, 467, 216, 44, ('返回訓練選單', 'Training menu'), self.choose_training)

    def draw_result(self, victory, offset=0):
        game = self.game
        endless_mode = game.mode == 'endless'
        self.overlay(146, 86 + offset, 860, 548)
        if victory:
            self.label(576, 125 + offset, '防守成功', 'Auditorium secured', 32, GREEN, 'center')
            reason = ('成功擊敗最終 Boss 並守住大禮堂。', 'The final boss is defeated. The auditorium is safe.')
        else:
            self.label(576, 125 + offset, '防守失敗', 'Defense failed', 32, RED, 'center')
            reason = game.loss_reason
        self.label(576, 159 + offset, *reason, 16, MUTED, 'center')

        if endless_mode:
            score = self.run_score()
            self.label(977, 125 + offset, f'分數 {score:,}', f'Score {score:,}', 17, GOLD, 'e')

        waves = game.endless_cleared if endless_mode else game.standard_cleared
        minutes, seconds = divmod(int(game.elapsed), 60)
        metrics = (
            ('守住波數', 'Waves cleared', f'{waves:,}', GOLD),
            ('戰鬥時間', 'Combat time', f'{minutes}:{seconds:02d}', BLUE),
            ('擊殺總數', 'Total kills', f'{game.kills:,}', TEXT),
            ('擊敗首領', 'Bosses defeated', f'{game.stats.bosses:,}', GREEN),
        )
        for index, (zh, en, value, color) in enumerate(metrics):
            x = 276 + index * 200
            if index:
                self.canvas.rect(x - 100, 192 + offset, 2, 44, BORDER)
            self.label(x, 199 + offset, zh, en, 15, MUTED, 'center')
            self.text(x, 229 + offset, value, 23, color, 'center')

        self.draw_damage_stats(261 + offset)
        self.draw_resource_stats(261 + offset)
        button_y = 563 + offset
        if endless_mode:
            if self.recorded_score_id is not None:
                self.label(270, button_y + 23, '成績已登錄', 'Score recorded', 15, GREEN, 'center')
            elif self.can_record_score and not victory:
                self.button(174, button_y, 192, 46, ('登錄成績', 'Record score'),
                            self.open_score_entry, GREEN)
            elif game.used_developer_tools:
                self.label(270, button_y + 23, '練習局', 'Practice run', 15, MUTED, 'center')
            self.button(378, button_y, 192, 46, ('排行榜', 'Leaderboard'),
                        self.open_leaderboard, GOLD)
        x = 582 if endless_mode else 378
        self.button(x, button_y, 192, 46, ('R  再玩一局', 'R  Play again'),
                    self.restart, BLUE, True)
        self.button(x + 204, button_y, 192, 46, ('主畫面', 'Main screen'), self.title)

    def draw_score_entry(self):
        self.overlay(331, 218, 490, 293)
        if self.score_entry_return_phase == 'training_result':
            drill = self.drill
            zh, en = TRAINING_NAMES[drill.kind]
            self.label(576, 258, f'登錄{zh}成績', f'Record {en.lower()} score', 24, GOLD, 'center')
            zh, en = DIFFICULTIES[drill.difficulty]
            score = drill.result_score(self.game.kills)
            self.label(576, 296, f'{zh} · 分數 {score:,}', f'{en} · Score {score:,}', 16, TEXT, 'center')
        else:
            self.label(576, 258, '登錄無限模式成績', 'Record Endless score', 24, GOLD, 'center')
            waves, score = self.game.endless_cleared, self.run_score()
            self.label(576, 296, f'守住 {waves} 波 · 分數 {score:,}',
                       f'Waves cleared {waves} · Score {score:,}', 16, TEXT, 'center')
        outline = BLUE if self.score_name_focused else BORDER
        self.pixel_frame(SCORE_NAME_BOUNDS, FRAME_INSET, outline, step=4)
        ink, x, y = self.canvas, 396, 344
        ink.text(x, y, self.score_name, 18, TEXT, 'w', regular_digits=True)
        x += ink.text_width(self.score_name, 18)
        composition = self.score_composition[:SCORE_NAME_LIMIT - len(self.score_name)]
        if composition:
            ink.text(x, y, composition, 18, GOLD, 'w', regular_digits=True)
        elif not self.score_name:
            hint = (('輸入暱稱（可留空）', 'Nickname (optional)') if self.score_name_focused
                    else ('點擊輸入暱稱', 'Click to enter a nickname'))
            self.label(x, y, *hint, 17, MUTED)
        if self.score_save_error:
            self.label(576, 398, '儲存失敗，請再試一次。', 'Could not save. Please try again.',
                       14, RED, 'center')
        else:
            self.label(576, 398, '暱稱最多 16 字', 'Up to 16 characters', 14, MUTED, 'center')
        self.button(382, 430, 180, 42, ('取消', 'Cancel'), self.close_score_entry)
        self.button(590, 430, 180, 42, ('儲存成績', 'Save score'), self.save_score, GREEN, True)

    def draw_leaderboard(self):
        tab = self.leaderboard_tab
        endless_board = tab == 'endless'
        self.overlay(171, 76, 810, 568)
        self.label(576, 114, '排行榜', 'Leaderboard', 30, GOLD, 'center')
        for index, (key, title) in enumerate(LEADERBOARD_TABS):
            self.button(247 + index * 224, 143, 210, 36, title,
                        lambda key=key: self.select_leaderboard_tab(key), BLUE, primary=tab == key)
        header_top = 195
        if not endless_board:
            for level, title in enumerate(DIFFICULTIES):
                self.button(373 + level * 140, 188, 126, 30, title,
                            lambda level=level: self.select_leaderboard_difficulty(level),
                            GREEN, primary=level == self.leaderboard_difficulty, size=14)
            header_top = 232
        header_y = header_top + 19
        self.pixel_frame((207, header_top, 738, 36), FRAME_INSET, BLUE, step=4)
        self.label(245, header_y, '名次', 'Rank', 14, BLUE, 'center')
        self.label(287, header_y, '暱稱', 'Nickname', 14, BLUE)
        if endless_board:
            self.label(677, header_y, '守住波次', 'Waves cleared', 14, BLUE, 'center')
        else:
            detail = (('命中率 · 耗時', 'Accuracy · Time') if tab == 'shooting'
                      else ('存活時間', 'Survival time'))
            self.label(677, header_y, *detail, 14, BLUE, 'center')
        self.label(857, header_y, '分數', 'Score', 14, GOLD, 'center')
        same_run = (self.leaderboard_return_phase == 'loss' if endless_board
                    else self.leaderboard_return_phase == 'training_result'
                    and self.drill is not None and self.drill.kind == tab)
        for rank, score in enumerate(self.leaderboard_scores, 1):
            y = header_top + 56 + (31 if endless_board else 29) * (rank - 1)
            current = same_run and score.id == self.recorded_score_id
            if current or rank % 2:
                fill = '#314b43' if current else FRAME_INSET
                self.pixel_box((207, y - 14, 738, 28), fill, 3)
            color = GOLD if rank == 1 else GREEN if current else TEXT
            self.text(245, y, str(rank), 17, color, 'center')
            self.canvas.text(287, y, score.name, 16, color, 'w', regular_digits=True)
            if endless_board:
                self.text(677, y, str(score.waves), 17, color, 'center')
                points = '—' if score.score is None else f'{score.score:,}'
            else:
                detail = (f'{score.accuracy:.1%} · {score.elapsed:.1f}s' if tab == 'shooting'
                          else f'{score.elapsed:.1f}s')
                self.text(677, y, detail, 15, color, 'center')
                points = f'{score.score:,}'
            self.text(857, y, points, 17, color, 'center')
        if self.leaderboard_error:
            self.label(576, 357, '無法讀取本機排行。', 'Could not load the local leaderboard.',
                       17, RED, 'center')
        elif not self.leaderboard_scores:
            self.label(576, 357, '此項目尚無成績', 'No scores recorded for this mode',
                       17, MUTED, 'center')
        self.button(488, 577, 176, 39, ('返回', 'Back'), self.close_leaderboard, BLUE, True)

    def draw_exit_confirmation(self):
        self.overlay(338, 256, 476, 206)
        self.label(576, 303, '確定要結束遊戲嗎？', 'Do you want to quit the game?',
                   22, TEXT, 'center')
        self.button(375, 358, 185, 46, ('取消', 'Cancel'),
                    self.cancel_quit, GREEN, True, size=16)
        self.button(592, 358, 185, 46, ('結束遊戲', 'Quit game'),
                    self.confirm_quit, RED, True, size=16)

    def draw_demolition_confirmation(self):
        index, tower = self.demolition_request
        defense = DEFENSES[tower.kind]
        parts, energy = self.game.demolition_refund(index)
        self.overlay(348, 224, 456, 270)
        self.label(576, 261, '拆除防禦設施', 'Dismantle defense', 24, TEXT, 'center')
        self.pixel_frame((389, 292, 74, 74), FRAME_INSET, defense.color)
        self.canvas.portrait(self.tower_artwork(tower), 396, 299, 60)
        self.label(480, 313,
                   f'{defense.name[0]} Lv.{tower.upgrade_level}（建造點 {index + 1}）',
                   f'{defense.name[1]} Lv.{tower.upgrade_level} (Pad {index + 1})', 15)
        self.label(480, 347, f'返還 {parts} 零件 / {energy} 能量',
                   f'Refund {parts} parts / {energy} energy', 16, GOLD)
        self.label(576, 395, '返還建造費與升級費的一半，各自向下取整。',
                   'Half the build and upgrade costs, rounded down per resource.',
                   13, MUTED, 'center')
        self.button(380, 425, 176, 43, ('取消', 'Cancel'), self.cancel_demolition,
                    GREEN, True, size=16)
        self.button(596, 425, 176, 43, ('確認拆除', 'Dismantle'), self.confirm_demolition,
                    RED, True, size=16)

    def adjust_developer_resources(self, parts_delta, energy_delta):
        game = self.game
        parts = max(0, game.parts + parts_delta)
        energy = max(0, game.energy + energy_delta)
        if (parts, energy) != (game.parts, game.energy):
            game.used_developer_tools = True
            game.parts, game.energy = parts, energy
        game.message(f'資源：零件 {game.parts}、能量 {game.energy}',
                     f'Resources: {game.parts} parts, {game.energy} energy')

    def set_developer_open(self, opened):
        self.developer_open = opened
        self.developer_placing_enemy = False
        self.developer_slide = 1.0 if opened else 0.0
        self.developer_buttons = ()
        self.buttons.clear()
        self.release_pointer()

    def adjust_developer_resource(self, energy, direction):
        delta = self.developer_resource_step * direction
        self.adjust_developer_resources(0 if energy else delta, delta if energy else 0)

    def developer_set_wave(self, wave):
        self.game.dev_set_wave(wave)
        self.scene = SceneEffects()
        self.scene.boss_count = self.game.boss_encounters
        self.developer_placing_enemy = False

    def toggle_training_practice(self):
        self.game.toggle_free_practice()
        self.scene = SceneEffects()
        self.scene.boss_count = self.game.boss_encounters
        self.developer_placing_enemy = False

    def cycle_developer_enemy(self, direction=1):
        self.developer_enemy_kind = (
            self.developer_enemy_kind + direction
        ) % len(ENEMY_KINDS)

    def toggle_developer_placement(self):
        if self.game.phase in ('combat', 'prepare'):
            self.developer_placing_enemy = not self.developer_placing_enemy

    def developer_panel_bounds(self):
        x, y, width, height = DEVELOPER_PANEL_BOUNDS
        progress = self.developer_slide
        eased = progress * progress * (3 - 2 * progress)
        return round(x + (WIDTH - x) * eased), y, width, height

    def developer_world_point(self, x, y):
        if not inside(x, y, FIELD) or inside(x, y, self.developer_panel_bounds()):
            return None
        if self.game.mode != 'endless':
            return x, y
        return self.endless_world_point(x, y, self.endless_camera())

    def click_developer(self, x, y):
        if self.developer_placing_enemy:
            if inside(x, y, DEVELOPER_CANCEL_BOUNDS):
                self.run_button_action(self.toggle_developer_placement)
                return
            point = self.developer_world_point(x, y)
            if point is not None:
                if self.game.dev_place_enemy(self.developer_enemy_kind, *point):
                    self.game.message('已放置敵人', 'Enemy placed')
                else:
                    self.game.message('場上已有 Boss', 'A Boss is already active', error=True)
            return
        if self.developer_slide > 0:
            return
        if not inside(x, y, DEVELOPER_PANEL_BOUNDS):
            self.set_developer_open(False)
            return
        for button in reversed(self.developer_buttons):
            if inside(x, y, button.bounds):
                self.run_button_action(button.action)
                break

    def draw_developer_placement(self):
        x, y, width, height = DEVELOPER_CANCEL_BOUNDS
        dock = (x - 6, y - 6, width + 12, height + 40)
        self.pixel_frame(dock, PANEL, PURPLE, step=4)
        saved_focus = self.focused_button_index
        self.focused_button_index = None
        self.button(x, y, width, height, ('取消放置', 'Cancel placement'),
                    self.toggle_developer_placement, PURPLE, True, size=13, hotkey='Esc')
        self.focused_button_index = saved_focus
        self.label(x + width / 2, y + height + 17, '點戰場連續放置',
                   'Click to place repeatedly', 12, MUTED, 'center')

    def draw_developer_ghost(self, pointer):
        point = self.developer_world_point(*pointer)
        if point is None:
            return
        kind = ENEMY_KINDS[self.developer_enemy_kind]
        blocked = kind.boss and bool(self.living_bosses())
        center_x, center_y = pointer
        foot = point[0], point[1] + (BOSS_FOOT_OFFSET if kind.boss else ENEMY_FOOT_OFFSET)
        camera = self.battle_camera
        bounds = camera.screen_bounds if camera else FIELD
        foot_x, foot_y = camera.to_screen(*foot) if camera else foot
        with self.canvas.world_clip(bounds):
            self.canvas.circle(center_x, center_y, 7, None, outline=RED if blocked else kind.color)
            self.canvas.ghost_sprite(kind.artwork, foot_x, foot_y, camera.scale if camera else 1)

    def draw_developer_panel(self):
        game = self.game
        x, y, width, height = self.developer_panel_bounds()
        self.overlay(x, y, width, height)
        if not self.training:
            self.pixel_frame((x + 14, y + 12, 102, 24), FRAME_INSET, BLUE, step=3, rim=1)
            self.label(x + 65, y + 24, 'DEV  /  LIVE', 'DEV  /  LIVE', 11, BLUE, 'center')
        title = ('訓練控制台', 'Training controls') if self.training else ('開發者控制台', 'Developer console')
        self.label(x + 20, y + 52, *title, 23, TEXT)
        self.label(x + width - 20, y + 52, 'F3 關閉', 'F3 close', 13, MUTED, 'e')
        self.canvas.line((x + 18, y + 69), (x + width - 18, y + 69), FRAME_EDGE, 2)

        self.label(x + 20, y + 88, '即時狀態', 'LIVE STATE', 13, BLUE)
        wave_limit = '∞' if game.mode == 'endless' else str(len(game.waves))
        enemy_count = sum(enemy.hp > 0 for enemy in game.enemies)
        mode_name = '無盡' if game.mode == 'endless' else (
            '困難' if game.difficulty == 'hard' else '普通'
        )
        mode_name_en = 'Endless' if game.mode == 'endless' else (
            'Hard' if game.difficulty == 'hard' else 'Normal'
        )
        self.label(x + 20, y + 111,
                   f'{mode_name}　波次 {game.wave + 1}/{wave_limit}',
                   f'{mode_name_en}　Wave {game.wave + 1}/{wave_limit}', 14, TEXT)
        self.label(x + width - 20, y + 111,
                   f'敵人 {enemy_count}　{game.player_x:.0f},{game.player_y:.0f}',
                   f'Enemies {enemy_count}　{game.player_x:.0f},{game.player_y:.0f}',
                   12, MUTED, 'e')
        if game.dev_invincible:
            self.label(x + width - 20, y + 88, '無敵啟用', 'INVINCIBLE ON',
                       11, GREEN, 'e')

        self.label(x + 20, y + 137, '守衛生命', 'DEFENDER HP', 12, BLUE)
        self.label(x + width - 20, y + 137,
                   f'{game.player_hp}/{game.max_player_hp}',
                   f'{game.player_hp}/{game.max_player_hp}', 12, TEXT, 'e')
        self.draw_developer_meter(x + 20, y + 145, width - 40,
                                  game.player_hp, game.max_player_hp, BLUE)
        self.label(x + 20, y + 171, '禮堂耐久', 'AUDITORIUM HP', 12, GREEN)
        self.label(x + width - 20, y + 171,
                   f'{game.base_hp}/{MAX_BASE_HP}',
                   f'{game.base_hp}/{MAX_BASE_HP}', 12, TEXT, 'e')
        self.draw_developer_meter(x + 20, y + 179, width - 40,
                                  game.base_hp, MAX_BASE_HP, GREEN)

        saved_focus = self.focused_button_index
        self.focused_button_index = None
        self.label(x + 20, y + 218, '調整量', 'Step size', 13, BLUE)
        for index, amount in enumerate(DEVELOPER_RESOURCE_STEPS):
            self.button(x + 128 + index * 82, y + 202, 74, 32, (str(amount), str(amount)),
                        lambda amount=amount: setattr(self, 'developer_resource_step', amount),
                        GOLD, primary=amount == self.developer_resource_step, size=14)

        resource_y = y + 242
        resource_w = (width - 54) // 2
        for index, (title, title_en, value, accent) in enumerate((
            ('零件', 'PARTS', game.parts, GOLD),
            ('能量', 'ENERGY', game.energy, PURPLE),
        )):
            rx = x + 18 + index * (resource_w + 18)
            energy = index == 1
            self.pixel_frame((rx, resource_y, resource_w, 54), FRAME_INSET,
                             accent, step=4, rim=2)
            draw_resource_icon(self.canvas, rx + 21, resource_y + 27, energy=energy, scale=1.5)
            self.label(rx + 38, resource_y + 14, title, title_en, 11, MUTED)
            self.text(rx + 38, resource_y + 34, str(value), 17, accent)
            self.button(rx + resource_w - 82, resource_y + 10, 34, 34, ('−', '−'),
                        lambda energy=energy: self.adjust_developer_resource(energy, -1), RED)
            self.button(rx + resource_w - 42, resource_y + 10, 34, 34, ('+', '+'),
                        lambda energy=energy: self.adjust_developer_resource(energy, 1), accent)

        self.button(x + 18, y + 308, 144, 34, ('無敵切換 (I)', 'Invincible (I)'),
                    game.dev_toggle_invincible, GREEN if game.dev_invincible else BLUE,
                    size=14)

        if self.training and game.phase in ('combat', 'prepare'):
            practice = (('返回備戰', 'Back to prep') if game.free_practice
                        else ('自由對練', 'Free practice'))
            self.button(x + 174, y + 308, 154, 34, practice,
                        self.toggle_training_practice, PURPLE, size=14, hotkey='F')

        self.label(x + 20, y + 354, '設定起始波次', 'STARTING WAVE', 12, MUTED)
        self.button(x + 18, y + 361, 52, 36, ('−', '−'),
                    lambda: self.developer_set_wave(game.wave - 1), BLUE)
        self.label(x + width / 2, y + 379,
                   f'第 {game.wave + 1} 波', f'Wave {game.wave + 1}', 16, TEXT, 'center')
        self.button(x + width - 70, y + 361, 52, 36, ('+', '+'),
                    lambda: self.developer_set_wave(game.wave + 1), BLUE)

        self.canvas.line((x + 18, y + 409), (x + width - 18, y + 409), FRAME_EDGE, 1)
        self.label(x + 20, y + 429, '放置敵人', 'SPAWN ENEMY', 13, BLUE)
        kind = ENEMY_KINDS[self.developer_enemy_kind]
        card = (x + 18, y + 438, width - 36, 92)
        self.pixel_frame(card, FRAME_INSET, kind.color, step=4, rim=2)
        portrait_bounds = (x + 27, y + 448, 72, 72)
        self.pixel_frame(portrait_bounds, FRAME_INK, kind.color, step=3, rim=2)
        self.canvas.portrait(kind.artwork, portrait_bounds[0] + 7,
                             portrait_bounds[1] + 7, 58)
        self.label(x + 112, y + 455, *kind.name, 16, TEXT)
        self.label(x + 112, y + 477,
                   f'生命 {kind.hp}　速度 {kind.speed}　傷害 {kind.base_damage}',
                   f'HP {kind.hp}　Speed {kind.speed}　Damage {kind.base_damage}',
                   11, MUTED)
        self.button(x + 108, y + 490, 38, 30, ('‹', '‹'),
                    lambda: self.cycle_developer_enemy(-1), PURPLE)
        self.label(x + 208, y + 505, '敵人種類', 'Enemy type', 13, MUTED, 'center')
        self.button(x + 270, y + 490, 38, 30, ('›', '›'),
                    lambda: self.cycle_developer_enemy(1), PURPLE)
        can_place = game.phase in ('combat', 'prepare')
        if can_place:
            self.button(x + width - 90, y + 463, 70, 42, ('放置', 'Place'),
                        self.toggle_developer_placement, PURPLE)
        self.label(x + 20, y + 537,
                   'I 無敵　+/- 資源　[ ] 波次　←→ 敵種　P 放置',
                   'I invincible　+/- resources　[ ] wave　←→ enemy　P place', 11, MUTED)
        if can_place:
            self.label(x + 20, y + 548, '選擇敵人並按「放置」，再點戰場',
                       'Select enemy, press Place, then click the field', 11, MUTED)
        self.developer_buttons = tuple(self.buttons)
        self.focused_button_index = saved_focus

    def draw_developer_meter(self, x, y, width, value, maximum, color):
        ratio = max(0.0, min(1.0, value / maximum if maximum else 0.0))
        self.pixel_frame((x, y, width, 15), FRAME_INK, FRAME_EDGE, step=3, rim=1)
        inner_width = max(0, round((width - 8) * ratio))
        if inner_width:
            self.canvas.rect(x + 4, y + 4, inner_width, 7, color)

    def draw_invincibility_shield(self, point, radius):
        x, y = point
        pulse = (sin(self.focus_flash_elapsed * 4.2) + 1) / 2
        outer = radius + 2 * pulse
        self.canvas.circle(x, y, outer, None, outline='#163946', width=5)
        self.canvas.circle(x, y, outer, None, outline='#6fe7ff', width=2)
        self.canvas.circle(x, y, radius - 5 + pulse, None,
                           outline='#b8f5ff', width=1)
        for index in range(4):
            angle = self.focus_flash_elapsed * 0.8 + index * pi / 2
            start = (x + cos(angle) * (radius + 5),
                     y + sin(angle) * (radius + 5))
            end = (x + cos(angle) * (radius + 9),
                   y + sin(angle) * (radius + 9))
            color = GOLD if index % 2 == 0 else '#b8f5ff'
            self.canvas.line(start, end, color, width=2)

    def draw_opening(self):
        game = self.game
        age = game.opening_age
        if age is None or game.phase not in ('combat', 'prepare'):
            return
        left, top, width, height = FIELD
        if game.mode == 'endless':
            # Leave room above the bottom edge and keep the build panel usable.
            x, y = left + 14, top + height - 68
            w = 422 if self.canvas.chinese else 478
            self.pixel_frame((x, y, w, 54), '#122735', GOLD, step=6, rim=2)
            self.label(x + w//2, y + 25, '請先建造防禦塔再開始第一波',
                       'Build defenses before starting Wave 1', 27, '#fff2b4',
                       'center', english_size=21)
            self.canvas.rect(x + 10, y + 46, max(1, round((w-20)*(1-age/BUILD_HINT_TIME))), 2, GOLD)
            return

        start = age >= READY_TIME
        text = 'Start!' if start else 'Ready...'
        t = age - READY_TIME if start else age
        # A short pop followed by a steady, outlined pixel caption.
        size = (76 if start else 66) + round(10 * max(0, 1-t/0.16)**2)
        x, y = left + width//2, top + height//2
        color = '#96ffb8' if start else '#ffe481'
        for dx, dy in ((0, 6), (-3, 0), (3, 0), (0, -3), (0, 3)):
            self.text(x+dx, y+dy, text, size, '#102534', 'center')
        self.text(x, y, text, size, color, 'center')

    def draw_gameplay(self, placement_pointer=None):
        game = self.game
        self.draw_battlefield()
        if self.base_damage_flash and game.phase in ('combat', 'prepare', 'upgrade', 'loss'):
            remaining = self.base_damage_flash / BASE_DAMAGE_FLASH_DURATION
            strength = remaining * (0.72 + 0.28 * cos((1 - remaining) * 4 * pi))
            self.canvas.damage_vignette(FIELD, strength)
        self.draw_hud()
        if placement_pointer is not None:
            self.draw_developer_ghost(placement_pointer)
        # Keep the upper edge clear if the defender fell under the minimap or boss bars.
        if self.drill is None and game.phase not in ('loss', 'score_entry'):
            self.draw_endless_minimap()
            self.draw_boss_bar()
        self.draw_opening()
        self.draw_side()
        self.draw_crosshair()
        if self.drill is not None:
            return
        self.draw_tutorial_hint()
        self.draw_pad_unlock_tooltip()
        if game.phase in ('combat', 'prepare'):
            self.pixel_frame((20, 672, 1112, 36), PANEL)
            if game.notice_left > 0:
                if not game.notice_error or int((2.6 - game.notice_left) / 0.25) % 2 == 0:
                    text_color = GOLD
                    if game.notice_error:
                        message = self.word(*game.notice)
                        width = min(1088, 16 * len(message) + 12)
                        self.pixel_box((30, 676, width, 28), '#702f36', 3)
                        text_color = '#fff3e8'
                    self.label(36, 690, *game.notice, 16, text_color)
            else:
                self.label(36, 690, '藍圈是守衛；敵人外觀表示種類，金圈表示暈眩。',
                           'Blue ring marks the defender; sprites show enemy types, gold means stunned.', 14, MUTED)

    def draw(self):
        game = self.game
        if self.drawn_phase != game.phase:
            if game.phase == 'prepare':
                self.prepare_focus_area = 'pad'
                self.prepare_focused_pad = game.selected_pad
                self.prepare_focused_defense_kind = self.selected_defense_kind
                self.prepare_selection_active = False
                self.focused_button_index = (
                    self.prepare_defense_button_start + self.selected_defense_kind
                )
            elif game.phase == 'score_entry':
                self.focused_button_index = 1
            else:
                self.focused_button_index = 0 if game.phase in ('title', 'pause', 'leaderboard') else None
        self.refresh_focus_flash()
        self.drawn_phase = game.phase
        self.buttons.clear()
        dialog_over_field = game.phase == 'pause' or self.demolition_request is not None
        dialog_focus = self.focused_button_index if dialog_over_field else None
        if dialog_over_field:
            self.focused_button_index = None
        self.canvas.clear(BG)
        standalone_menu = game.phase in ('title', 'help', 'leaderboard') or (
            game.phase == 'encyclopedia' and self.encyclopedia_return_phase == 'title'
        )
        if standalone_menu:
            self.battle_camera = None
        elif self.developer_open:
            pointer, focus = self.pointer, self.focused_button_index
            self.pointer, self.focused_button_index = (-1, -1), None
            try:
                self.draw_gameplay(pointer if self.developer_placing_enemy else None)
            finally:
                self.pointer, self.focused_button_index = pointer, focus
        else:
            self.draw_gameplay()
        if dialog_over_field:
            self.focused_button_index = dialog_focus
        if game.phase == 'title':
            if self.exit_confirmation:
                modal_focus = self.focused_button_index
                self.focused_button_index = None
                self.draw_title()
                self.focused_button_index = modal_focus
            else:
                self.draw_title()
        elif game.phase == 'help':
            self.draw_help()
        elif game.phase == 'leaderboard':
            self.draw_leaderboard()
        elif game.phase == 'score_entry':
            self.draw_score_entry()
        elif game.phase == 'encyclopedia':
            self.draw_encyclopedia()
        elif game.phase == 'upgrade':
            self.draw_upgrade()
        elif game.phase == 'relic':
            relic_view.draw_choice(self)
        elif game.phase == 'pause':
            # Preparation controls were drawn behind the pause overlay.
            self.buttons.clear()
            self.canvas.translucent_rect(0, 0, WIDTH, HEIGHT, BG, 150)
            self.draw_menu_shortcut_stems(PAUSE_SHORTCUT_Y)
            self.overlay(266, 234, 620, 250)
            self.label(576, 280, '已暫停', 'Paused', 34, TEXT, 'center')
            self.label(576, 328, '喘口氣，準備好再繼續守護大禮堂。',
                       'Take a breath. The auditorium can wait.', 16, MUTED, 'center')
            self.button(280, 380, 190, 44, ('繼續', 'Resume'), self.resume, BLUE, True)
            restart_title = (('重新開始教學', 'Restart tutorial') if game.tutorial_active
                             else ('重新開始', 'Reset'))
            self.button(481, 380, 190, 44, restart_title, self.restart)
            self.button(682, 380, 190, 44, ('主畫面', 'Main screen'), self.title)
            self.draw_menu_shortcuts(PAUSE_SHORTCUT_Y)
            self.label(576, 454, 'Esc 繼續  ·  Tab 選擇  ·  Enter 確認  ·  M 切換音效',
                       'Esc Resume  ·  Tab Select  ·  Enter Confirm  ·  M Toggle effects',
                       13, MUTED, 'center')
        elif game.phase == 'training_result':
            self.draw_training_result()
        elif game.phase == 'win':
            self.draw_result(True)
        elif game.phase == 'loss':
            self.buttons.clear()
            age = self.scene.loss_age
            shade = min(1, max(0, (age - LOSS_SCENE + 0.35) / 0.65))
            if shade:
                self.canvas.translucent_rect(0, 0, WIDTH, HEIGHT, BG, round(145 * shade))
            if age >= LOSS_SCENE:
                self.draw_result(False, result_offset(age))
                if age < LOSS_END:
                    self.buttons.clear()
        if self.exit_confirmation:
            # Only modal buttons may receive clicks or keyboard focus.
            self.buttons.clear()
            self.draw_exit_confirmation()
        elif self.demolition_request is not None:
            self.buttons.clear()
            self.draw_demolition_confirmation()
        if (self.developer_open and game.phase in ('combat', 'prepare', 'upgrade')
                and not self.confirmation_open):
            if self.developer_slide < 1:
                self.draw_developer_panel()
            if self.developer_placing_enemy:
                self.draw_developer_placement()
            self.buttons.clear()
        if (not self.developer_open and self.focused_button_index is not None
                and self.focused_button_index >= len(self.buttons)):
            self.focused_button_index = len(self.buttons) - 1 if self.buttons else None

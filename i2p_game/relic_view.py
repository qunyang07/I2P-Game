"""Pixel badges, relic selection and the combat collection strip."""

from math import sin

from .config import ENEMY_KINDS, GOLD, TEXT, MUTED, WIDTH, HEIGHT
from .geometry import inside
from .models import Button
from .relics import RELICS


# Nine-pixel silhouettes, shaded at draw time so the small and large badges match.
GLYPHS = {
    'chain':  (14, 28, 56, 124, 254, 28, 56, 48, 96),
    'pierce': (4, 22, 27, 509, 511, 509, 27, 22, 4),
    'echo':   (112, 248, 252, 110, 371, 507, 505, 255, 119),
    'quake':  (16, 56, 124, 254, 56, 315, 186, 124, 16),
    'drain':  (16, 56, 56, 124, 254, 222, 238, 124, 56),
    'haste':  (0, 204, 102, 51, 25, 51, 102, 204, 0),
    'shield': (16, 124, 511, 443, 443, 186, 146, 108, 56),
    'revive': (198, 495, 495, 387, 495, 238, 124, 56, 16),
    'oath':   (16, 56, 254, 511, 0, 186, 186, 254, 511),
    'command':(16, 273, 443, 511, 511, 254, 124, 0, 124),
    'mark':   (16, 124, 146, 257, 341, 257, 146, 124, 16),
    'engineer':(14, 25, 17, 31, 62, 112, 224, 448, 384),
    'rift':   (16, 146, 84, 56, 471, 40, 84, 146, 16),
    'eggs':   (16, 56, 56, 56, 0, 68, 238, 238, 238),
    'dash':   (2, 6, 12, 153, 511, 511, 250, 68, 0),
    'geyser': (16, 186, 443, 84, 56, 56, 16, 124, 254),
    'stat':   (0, 56, 56, 254, 254, 254, 56, 56, 0),
}


def icon(draw, key, x, y, step, color):
    x, y = round(x - 4.5 * step), round(y - 4.5 * step)
    for row, bits in enumerate(GLYPHS[key]):
        for col in range(9):
            if bits & (256 >> col):
                left, top = x + col * step, y + row * step
                draw.rect(left, top, step, step, color)
                if step > 2 and (row == 0 or not GLYPHS[key][row - 1] & (256 >> col)):
                    draw.rect(left, top, step, 2, '#fff8d8')


def draw_choice(ui):
    draw, relics = ui.canvas, ui.game.relics
    ui.shown_relic_choices = relics.choices
    boss = ENEMY_KINDS[relics.pending[0]]
    name = boss.name[0].title()
    draw.translucent_rect(0, 0, WIDTH, HEIGHT, '#06111e', 174)
    ui.overlay(104, 112, 944, 496)
    draw.portrait(boss.artwork, 134, 130, 78)
    ui.label(576, 159, name + '的遺物', name + '’s Relic', 30, GOLD, 'center')
    ui.label(576, 201, '選擇一項能力，持續至本局結束', 'Choose one power for the rest of this run',
             16, MUTED, 'center')
    if len(relics.pending) > 1:
        ui.label(969, 166, f'待選 ×{len(relics.pending)}', f'{len(relics.pending)} left',
                 14, GOLD, 'center')
    for index, key in enumerate(relics.choices):
        stat = not isinstance(key, str)
        card = key if stat else RELICS[key]
        title = card.title if stat else card.name
        tint = card.color
        special = not stat and card.boss is not None
        group = (('角色強化', 'UPGRADE') if stat else
                 ('首領專屬', 'BOSS RELIC') if special else ('守衛能力', 'GUARDIAN'))
        x = 132 + 300 * index
        cx = x + 144
        bounds = x, 235, 288, 292
        selected = (ui.focused_button_index == index if ui.focused_button_index is not None
                    else inside(*ui.pointer, bounds))
        y = 235 - 5 * selected
        ui.buttons.append(Button((x, y, 288, 292 + 5 * selected),
                                 lambda slot=index: ui.select_relic(slot)))
        ui.pixel_box((x + 3, y + 6, 288, 292), '#08141e', 8)
        ui.pixel_frame((x, y, 288, 292), '#294351' if selected else '#152b39',
                       GOLD if selected else tint, step=8, rim=4 if selected else 2)
        ui.pixel_frame((x + 14, y + 14, 32, 30), '#11202b', tint, step=3)
        ui.text(x + 30, y + 29, str(index + 1), 16, TEXT, 'center')
        ui.label(cx, y + 30, *group, 14, GOLD if special else MUTED, 'center')
        cy = y + 98 + round(2 * sin(ui.focus_flash_elapsed * 3 + index))
        for radius, fill in ((51, '#091a27'), (48, tint), (44, '#213447'), (36, '#0f2231')):
            draw.polygon([(cx, cy-radius), (cx+radius, cy), (cx, cy+radius), (cx-radius, cy)], fill)
        icon(draw, 'stat' if stat else key, cx, cy, 5, tint)
        for side in (-1, 1):
            for n in range(3):
                px = cx + side * (62 + 20*n)
                py = cy + (n - 1) * 9
                arm = 2 + round(1.5 * sin(ui.focus_flash_elapsed * 4 + n + index))
                draw.rect(px-arm, py-1, 2*arm+2, 2, tint)
                draw.rect(px-1, py-arm, 2, 2*arm+2, tint)
        ui.label(cx, y + 169, *title, 22, tint, 'center', english_size=18)
        draw.rect(x + 34, y + 191, 220, 2, '#476276')
        lines = ui.word(*card.description).splitlines()
        for n, line in enumerate(lines):
            ui.text(cx, y + 238 + (n - (len(lines)-1)/2)*23, line,
                    16 if draw.chinese else 14, TEXT, 'center')
    ui.label(576, 568, '按 1、2、3 或點選卡片  ·  方向鍵選擇，Enter 確認',
             'Click a card or press 1–3  ·  Arrow keys to browse, Enter to take',
             16, TEXT, 'center')


def draw_collection(ui):
    draw, r = ui.canvas, ui.game.relics
    ui.label(868, 478, '持有遺物', 'RELICS', 15, GOLD)
    ui.label(1110, 478, '移入圖示查看', 'Hover for details', 12, MUTED, 'e')
    timers = {'shield': (r.shield_wait, 12), 'dash': (r.dash_wait, 5),
              'rift': (r.rift_wait, 5), 'geyser': (r.geyser_wait, 6), 'eggs': (r.egg_wait, 8)}
    hover = None
    for i, key in enumerate(r.owned):
        x, y = 868 + (i % 8) * 31, 497 + (i // 8) * 33
        bounds = x, y, 29, 30
        tint = RELICS[key].color if key not in r.spent else '#6e7f88'
        if inside(*ui.pointer, bounds):
            hover = key
        ui.pixel_frame(bounds, '#102531', TEXT if key == hover else tint, step=3, rim=1)
        icon(draw, key, x+14, y+14, 2, tint)
        if key in r.spent:
            draw.line((x+4, y+24), (x+24, y+4), '#ff8878', width=2)
        elif key in timers:
            wait, period = timers[key]
            draw.rect(x+3, y+25, 23, 2, '#35525f')
            if wait < period:
                draw.rect(x+3, y+25, round(23*(1-wait/period)), 2, tint)
    if 'dash' in r.owned:
        ui.label(868, 590, 'Shift  移動時衝刺', 'Shift  Dash while moving', 14, '#90eaff')
    if hover:
        card = RELICS[hover]
        ui.pixel_frame((528, 429, 310, 162), '#112733', card.color, step=6, rim=3)
        ui.label(683, 456, *card.name, 18, card.color, 'center')
        for row, line in enumerate(ui.word(*card.description).splitlines()):
            ui.text(683, 489+22*row, line, 15, TEXT, 'center')
        if hover in r.spent:
            ui.label(683, 567, '本局已使用', 'Used this run', 14, '#ff9988', 'center')
        elif hover in timers:
            left = timers[hover][0]
            label = (f'{left:.1f} s',)*2 if left else ('已就緒', 'Ready')
            ui.label(683, 567, *label, 14, GOLD, 'center')

"""Endless wave forecasts and battlefield weather."""

from math import hypot, sin
from . import endless
from .config import ENEMY_KINDS, FIELD

EVENTS = {
    'night': (('夜晚事件', 'Night'), '#a995e8',
              ('敵人跑速 +18%，生命 +25%', 'Enemy speed +18%, HP +25%'),
              ('敵人掉落更多零件與能量', 'Enemies drop more loot')),
    'rain': (('暴雨', 'Downpour'), '#73caff',
             ('守衛移動速度降低 15%', 'Defender speed -15%'),
             ('敵人移動速度降低 20%', 'Enemy speed -20%')),
    'fog': (('濃霧', 'Dense fog'), '#c9e3e5',
            ('靠近守衛或禮堂才能看見小怪', 'Spot enemies near you or the hall'),
            ('Boss 仍可見，防禦塔照常攻擊', 'Bosses stay visible. Towers still fire.')),
    'bears': (('熊群暴走', 'Bear rush'), '#ffae70',
              ('小熊從同一方向快速湧入', 'Extra bears rush in from one side'),
              ('請提前布防', 'Reinforce that side')),
    'mutation': (('基因突變', 'Mutation'), '#c1ed63',
                 ('敵人生命 +20%，傷害 +15%', 'Enemy HP +20%, damage +15%'),
                 ('更多巨怪，擊倒後仍會分裂', 'More giants split when defeated')),
    'festival': (('校慶', 'Campus festival'), '#ffda65',
                 ('開戰時獲得 8 零件、4 能量', 'Start with +8 parts and +4 energy'),
                 ('本波禮堂受到的傷害降低 30%', 'Auditorium damage taken -30%')),
}
DIRECTIONS = (('北', 'North'), ('東', 'East'), ('南', 'South'), ('西', 'West'))
FOG_PLAYER, FOG_BASE = 220, 145


def forecast(rng, number, previous):
    roll = rng.random()
    if roll < endless.NIGHT_CHANCE:
        return 'night' if previous != 'night' else None
    if roll >= endless.NIGHT_CHANCE + 0.33:
        return None
    choices = [key for key in EVENTS if key not in ('night', previous)
               and (key != 'mutation' or number >= endless.FIRST_GIANT_WAVE)]
    return rng.choice(choices)


def hp_multiplier(event):
    if event == 'night':
        return endless.NIGHT_HP_MULTIPLIER
    return 1.2 if event == 'mutation' else 1


def rush_size(number):
    return min(12, 5 + number // 5)


def visible(game, enemy):
    return (game.event != 'fog' or ENEMY_KINDS[enemy.kind].boss
            or hypot(enemy.x - game.player_x, enemy.y - game.player_y) <= FOG_PLAYER
            or hypot(enemy.x - game.base[0], enemy.y - game.base[1]) <= FOG_BASE)


def draw_weather(draw, game, camera):
    if not camera or game.phase != 'combat' or game.event in (None, 'night'):
        return
    x, y, w, h = FIELD
    t = game.elapsed
    if game.event == 'fog':
        draw_fog(draw, camera, ((game.base, FOG_BASE), ((game.player_x, game.player_y), FOG_PLAYER)))
    elif game.event == 'rain':
        draw.translucent_rect(*FIELD, '#274670', 64)
        for i in range(125):
            speed = 380 + i % 5 * 72
            px = x + (i * 137 - t * speed * 0.26) % w
            py = y + (i * 271 + t * speed) % h
            length = 9 + i % 9
            draw.line((px, py), (px - length * 0.26, py + length),
                      '#d6edff' if i % 4 == 0 else '#92bbd6')
    elif game.event == 'festival':
        for i in range(46):
            px = x + (i * 117 + 16 * sin(t * 2 + i)) % w
            py = y + (i * 269 + t * (40 + i % 7 * 8)) % h
            draw.rect(px, py, 2 + round(3 * abs(sin(t * 4 + i))), 3,
                      ('#ff8093', '#ffde5e', '#81dfff', '#df9cff')[i % 4])
    elif game.event == 'mutation':
        draw.translucent_rect(*FIELD, '#85bf31', 26)
        for i in range(38):
            px = x + (i * 137 + 10 * sin(t * 2 + i)) % w
            py = y + (i * 251 - t * (28 + i % 4 * 14)) % h
            draw.rect(px, py, 3, 3, '#ccff7a')


def draw_fog(draw, camera, clearings, *, opacity=162):
    import pygame as pg

    x, y, w, h = FIELD
    layer = pg.Surface((w // 3, h // 3), pg.SRCALPHA)
    layer.fill((178, 202, 212, opacity))
    openings = []
    for point, reach in clearings:
        px, py = camera.to_screen(*point)
        openings.append(((round((px - x) / 3), round((py - y) / 3)), reach))
    # Paint all openings at each opacity so their overlap stays clear.
    for index in range(16):
        alpha = round((150 - index * 10) * opacity / 162)
        for center, reach in openings:
            radius = round(reach * camera.scale * (1.2 - index * 0.035) / 3)
            pg.draw.circle(layer, (178, 202, 212, alpha), center, radius)
    draw.pixel_effect(layer, x, y, w, h)

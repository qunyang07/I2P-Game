"""Animated relic feedback, in logical battlefield coordinates."""

from math import cos, hypot, sin, tau

from .relics import AURA_RADIUS
from .tower_fx import draw_water


def draw_aura(draw, game):
    x, y = game.player_x, game.player_y
    if 'command' in game.relics.owned:
        for i in range(24):
            angle = i*tau/24 + game.elapsed*0.28
            px, py = x + AURA_RADIUS*cos(angle), y + AURA_RADIUS*sin(angle)
            draw.rect(px-2, py-2, 4, 4, '#815036')
            draw.rect(px-1, py-1, 3, 3, '#ffe899')
    if 'echo' in game.relics.owned:
        cx, cy = game.relics.clone_position(game)
        draw.ghost_sprite('defender', cx, cy + 7, 1)
        for i in range(6):
            t = (game.elapsed*1.7 + i/6) % 1
            draw.rect(cx + 16*sin(i*4+t), cy-65*t, 3, 3, '#d0acff')


def draw_mark(draw, x, y):
    for side in (-1, 1):
        draw.line((x+side*7, y-4), (x, y+1), '#702938', 5)
        draw.line((x+side*7, y-5), (x, y), '#ff915d', 3)
    draw.rect(x-2, y-7, 4, 4, '#fff7b5')


def draw_power(draw, game):
    r = game.relics
    x, y = game.player_x, game.player_y
    if r.shielded:
        for i in range(8):
            a = i*tau/8 + game.elapsed*0.6
            points = [(x+41*cos(b), y-33+45*sin(b)) for b in (a, a+0.32, a+0.65)]
            for start, end in zip(points, points[1:]):
                draw.line(start, end, '#116a92', 4)
                draw.line(start, end, '#a7ffff', 2)
            draw.rect(points[0][0]-2, points[0][1]-2, 4, 4, '#ffffff')
    if r.haste:
        for i in range(9):
            t = (game.elapsed*2.5 + i/9) % 1
            px = x + (20 + i%3*3) * (-1 if i%2 else 1)
            draw.rect(px, y-55*t, 3, 8*(1-t)+1, '#ffb453' if i%3 else '#fff4be')


def draw_arc(draw, effect):
    lightning = effect.style == 'lightning'
    x, y = effect.origin
    dx, dy = effect.target[0]-x, effect.target[1]-y
    t = effect.progress
    length = max(1, hypot(dx, dy))
    head = 1 if lightning else min(1, t*3.6)
    points = [(x, y)]
    for i in range(1, 14):
        u = i/13
        offset = 0 if i == 13 else 8*sin(i*13.8 + (int(t*6)*4 if lightning else x*0.13+dy))
        points.append((x+dx*u*head-dy/length*offset, y+dy*u*head+dx/length*offset))
    colors = ('#344195', '#58d5ff', '#f3ffff') if lightning else ('#683232', '#ff823c', '#ffe696')
    for w, color in zip((8, 5, 2), colors):
        for i, (a, b) in enumerate(zip(points, points[1:])):
            if i >= 13*max(0, t*2-1):
                draw.line(a, b, color, max(1, round(w*(1-t*0.6))))
                if i % 4 == 2:
                    draw.line(b, (b[0]-9, b[1]-10), color, max(1, w//2))


def draw_effect(draw, effect):
    style = effect.style
    x, y = effect.origin
    t = effect.progress
    if style in ('lightning', 'rift'):
        draw_arc(draw, effect)
    elif style == 'quake':
        draw.signal_wave(x, y, effect.radius, t, shockwave=True)
    elif style == 'geyser':
        draw_water(draw, (x, y), effect.radius, t, burst=True, jade=True)
        for i in range(-3, 4):
            h = (84-abs(i)*14)*sin(t*tau/2)
            px = x+i*(4+6*t)
            draw.line((x+i*3, y), (px, y-h), '#1b89cd', 5)
            draw.line((x+i*3, y), (px, y-h), '#92fffc', 2)
            draw.rect(px-2, y-h-7, 4, 4, '#eaffff')
    elif style == 'dash':
        for i in range(3):
            offset = i*12 + 10
            end = effect.target[0], effect.target[1]-offset
            draw.line((x, y-offset), end, ('#159bc5', '#afffff', '#54deff')[i],
                      max(1, round((1-t)*9)))
    elif style == 'acquire':
        for i in range(12):
            angle = i*tau/12 + t
            reach = 14 + 40*(1-(1-t)**3)
            px, py = x + reach*cos(angle), y - 22 - 40*t + reach*sin(angle)
            size = round(5*sin(t*tau/2))
            draw.rect(px-size, py-1, 2*size+1, 3, '#ffbe48')
            draw.rect(px-1, py-size, 3, 2*size+1, '#fff9bf')
    elif style == 'shatter':
        for i in range(14):
            a = i*tau/14
            d = 42+22*t
            px, py = x+d*cos(a), y-32+d*sin(a)+20*t*t
            s = 6*(1-t)
            draw.polygon([(px-s, py), (px+s, py-s), (px, py+s)], '#a3faff')
    elif style in ('revive', 'mend'):
        for i in range(10 if style == 'revive' else 3):
            px = x+sin(i*4+t)* (42 if style == 'revive' else 18)
            py = y-12-(72*t + i*23) % 80
            draw.rect(px-5, py-1, 10, 3, '#78ffb5')
            draw.rect(px-1, py-5, 3, 10, '#effff3')
    else:
        return False
    return True

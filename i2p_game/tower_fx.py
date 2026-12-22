"""Cheng Kung Lake's pixel water animation."""

from functools import lru_cache
from math import cos, pi, sin, tau


@lru_cache(maxsize=96)
def water_frame(frame, burst, jade):
    import pygame as pg

    layer = pg.Surface((64, 64), pg.SRCALPHA)
    t = frame / 23
    wave = sin(pi * t)
    deep, blue, cyan = (('#085657', '#09aa96', '#6effcf') if jade else
                        ('#103c82', '#128ee6', '#5de5ff'))
    white = '#efffff'
    # Broken spiral crests rotate inwards at the lake and expand at impact.
    radius = 6 + 16 * (1 - (1-t)**2) if burst else 22 - 17*t
    pg.draw.ellipse(layer, (7, 50, 94, round(125 * wave)),
                    (32-radius, 36-radius/2, radius*2, radius))
    for arm in range(3):
        for i in range(30):
            u = i / 29
            a = arm*tau/3 + t*4 + u*1.88
            r = radius * (0.42 + 0.58*u)
            px = round(32 + r*cos(a))
            py = round(36 + r*sin(a)*0.48)
            pg.draw.circle(layer, deep, (px, py+1), 2)
            pg.draw.circle(layer, blue, (px, py), 2)
            pg.draw.circle(layer, cyan, (px, py-1), 1)
            if i % 7 < 4:
                layer.set_at((px, py-2), white)
    if burst:
        # Water rises quickly, folds outwards and breaks up into foam.
        lift = sin(pi * min(1, t * 1.45)) ** 0.8
        for i in range(-2, 3):
            h = round((26 - abs(i)*6) * lift)
            for step in range(h):
                u = step / h
                px = round(32 + i * (3 + u*u*(2 + 5*t)) + sin(u*5+i)*u)
                py = 35-step
                w = round(4-3*u)
                pg.draw.line(layer, deep, (px-w-1, py), (px+w+1, py))
                pg.draw.line(layer, blue, (px-w, py), (px+w, py))
                pg.draw.line(layer, cyan if u < 0.8 else white, (px-w, py), (px, py))
            if h > 2:
                pg.draw.circle(layer, white, (px, py), 2)
    for i in range(16):
        a = i*tau/16
        u = min(1, max(0, (t - (i%3)*0.05)*1.15))
        reach = 4 + 23*u if burst else radius + 3
        px = round(32 + cos(a)*reach)
        py = round(36 + sin(a)*reach*0.45 - (9 + i%5*4)*4*u*(1-u))
        if 0 < u < 1:
            pg.draw.circle(layer, cyan, (px, py), 1 if i%3 else 2)
            layer.set_at((px, py-1), white)
    layer.set_alpha(round(255 * min(1, 8*t+0.25, 4*(1-t))))
    return layer


def draw_water(canvas, point, radius, progress, *, burst=False, jade=False):
    layer = water_frame(round(progress * 23), burst, jade)
    scale = radius / 22
    canvas.pixel_effect(layer, point[0]-32*scale, point[1]-36*scale, 64*scale, 64*scale)

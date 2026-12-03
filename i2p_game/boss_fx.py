"""Battlefield cues for the Boss's orbiting hazards and ground fissures."""

from math import cos, hypot, sin, tau

from .boss_attacks import CRACK_WARNING, ORBIT_RADIUS_X, ORBIT_RADIUS_Y, crack_span


def draw_orbit_egg(canvas, x, y, angle, dormant=False):
    """Draw one egg at its collision center, with the trail behind its motion."""
    x, y = round(x), round(y)
    if not dormant:
        center_x = x - cos(angle) * ORBIT_RADIUS_X
        center_y = y - sin(angle) * ORBIT_RADIUS_Y
        for index, (offset, accent) in enumerate((
            (0.22, '#ffe39c'), (0.37, '#edaa56'), (0.55, '#9a643c'),
        )):
            start = angle - offset - 0.075
            end = angle - offset
            a = center_x + cos(start) * ORBIT_RADIUS_X, center_y + sin(start) * ORBIT_RADIUS_Y
            b = center_x + cos(end) * ORBIT_RADIUS_X, center_y + sin(end) * ORBIT_RADIUS_Y
            canvas.line(a, b, '#4b2e32', width=4 - index)
            canvas.line(a, b, accent, width=max(1, 2 - index))
            canvas.rect(round(a[0]), round(a[1]) - 3, 2, 2, accent)

    # Angular edging is easier to read against both the grass and rain maps.
    darkness = '#202f39' if dormant else '#4d3021'
    rim = '#899da9' if dormant else '#ffc96e'
    canvas.rect(x - 8, y + 12, 16, 3, '#213038')
    canvas.rect(x - 5, y + 15, 10, 1, '#213038')
    canvas.polygon((
        (x - 4, y - 13), (x + 4, y - 13), (x + 8, y - 9),
        (x + 11, y - 2), (x + 11, y + 7), (x + 7, y + 11),
        (x - 7, y + 11), (x - 11, y + 7), (x - 11, y - 2),
        (x - 8, y - 9),
    ), darkness, outline=rim, occludes_numbers=True)
    canvas.sprite('egg', x, y + 10)
    if dormant:
        canvas.rect(x - 6, y - 15, 12, 2, '#b0c7cc')
    else:
        canvas.rect(x - 5, y - 12, 6, 2, '#fff5cf')
        canvas.rect(x + 9, y + 2, 2, 4, '#ffe1a0')


def _line_path(canvas, points, color, width):
    for start, end in zip(points, points[1:]):
        canvas.line(start, end, color, width=width)


def _warning_path(canvas, path, half_width, progress, branch):
    if len(path) < 2:
        return
    _line_path(canvas, path, '#62442c', round(half_width * 2))
    _line_path(canvas, path, '#97683e', 3)
    # A traveling glint moves along the pre-marked lane without moving its edge.
    for index in range(13):
        start = index / 13
        dash = crack_span(path, start, start + 0.040)
        pulse = sin(tau * (index / 6 - progress * 2.2 + branch * 0.13))
        shade = '#fff0ad' if pulse > 0.27 or progress > 0.84 else '#efad54'
        for a, b in zip(dash, dash[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = hypot(dx, dy)
            if not length:
                continue
            offset_x, offset_y = -dy * (half_width - 1) / length, dx * (half_width - 1) / length
            for side in (-1, 1):
                canvas.line(
                    (a[0] + side * offset_x, a[1] + side * offset_y),
                    (b[0] + side * offset_x, b[1] + side * offset_y),
                    shade, width=2,
                )
        if dash and pulse > 0.72:
            canvas.rect(round(dash[0][0]) - 1, round(dash[0][1]) - 1, 3, 3, '#ffd271')


def _crack_chunks(canvas, path, front, half_width, branch):
    """Send short-lived square chips off the already reached portion of the path."""
    for index in range(6):
        lag = 0.013 + index * 0.031
        center = front - lag
        if center <= 0:
            continue
        sample = crack_span(path, max(0.0, center - 0.005), center)
        if len(sample) < 2:
            continue
        (x, y), (tip_x, tip_y) = sample[-2:]
        dx, dy = tip_x - x, tip_y - y
        length = max(0.01, hypot(dx, dy))
        side = -1 if (branch + index) % 2 else 1
        drift = half_width * (0.36 + lag * 3.0)
        px = round(tip_x - dy / length * drift * side)
        py = round(tip_y + dx / length * drift * side - lag * 34)
        size = 3 if index < 3 else 2
        canvas.rect(px - 1, py, size + 1, size + 1, '#583943')
        canvas.rect(px, py, size, size, '#ffdda0' if index < 3 else '#db704a')


def _club_impact(canvas, wave):
    progress = (wave.age - CRACK_WARNING) / 0.23
    if not 0 <= progress < 1:
        return
    direction = 1 if wave.facing_right else -1
    x = wave.origin[0] + 20 * direction
    y = wave.origin[1] + 4
    if progress < 0.48:
        canvas.rect(x - 10, y - 1, 20, 3, '#bf6e42')
        canvas.rect(x - 5, y - 2, 10, 3, '#fff1b6')
    for dx, height, size in ((-16, 8, 2), (-9, 16, 3), (4, 21, 2), (13, 14, 3), (23, 7, 2)):
        px = round(x + dx * (0.34 + progress) * direction)
        py = round(y - height * 4 * progress * (1 - progress))
        color = '#ffe6a0' if progress < 0.48 else '#ce8759'
        canvas.rect(px - 1, py, size + 1, size + 1, '#714433')
        canvas.rect(px, py - 1, size, size, color)


def draw_crack_wave(canvas, wave):
    """Use the same polylines and front progress as the fissure collision."""
    warning = wave.warning_progress
    width = wave.half_width
    for branch, path in enumerate(wave.paths):
        if warning is not None:
            _warning_path(canvas, path, width, warning, branch)
            continue

        front, fade = wave.front_progress, wave.fade_progress
        if fade >= 1:
            continue
        if front < 1:
            _line_path(canvas, crack_span(path, front, 1), '#ad7950', 3)
        reached = crack_span(path, 0, front)
        edge_width = max(2, round(width * 2 * (1 - fade * 0.65)))
        _line_path(canvas, reached, '#482d35' if fade < 0.55 else '#514041', edge_width)
        _line_path(canvas, reached, '#a14c39' if fade < 0.48 else '#6a4841',
                   max(1, edge_width // 3))
        if front > 0:
            hot = crack_span(path, wave.trail_start, front)
            _line_path(canvas, hot, '#903c38', round(width * 2))
            _line_path(canvas, hot, '#ed6f46', max(2, round(width * 2) - 4))
            _line_path(canvas, hot, '#ffbf71', 4)
            rim = crack_span(path, max(wave.trail_start, front - 0.065), front)
            _line_path(canvas, rim, '#fff1b6', 2)
            if fade < 0.30:
                _crack_chunks(canvas, path, front, width, branch)
    _club_impact(canvas, wave)

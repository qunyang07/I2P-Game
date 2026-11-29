"""A mirrored walk cycle for the defender artwork."""

from math import cos, sin, tau


FRAME_COUNT = 12
CYCLE_DISTANCE = 64


def frame_at(distance):
    return int(distance * FRAME_COUNT / CYCLE_DISTANCE) % FRAME_COUNT


def bob(frame):
    return 2.6 * abs(sin(frame * tau / FRAME_COUNT))


def hip_row(bounds):
    _, top, _, height = bounds
    return top + round(height * 0.73)


def leg_strips(bounds, frame, scale):
    """Shift each foot separately while leaving the torso and hips intact."""
    left, top, width, height = bounds
    right, bottom = left + width, top + height
    split = left + round(width * 0.52)
    hip = hip_row(bounds)
    angle = frame * tau / FRAME_COUNT
    stride, sway = sin(angle), cos(angle)
    leg_height = max(1, bottom - hip - 1)
    for start, end, side in ((left, split, 1), (split, right, -1)):
        flex = (bob(frame) - max(0.0, stride * side) * 5.0) * scale
        for y in range(hip, bottom):
            depth = (y - hip) / leg_height
            next_depth = min(1, depth + 1 / leg_height)
            dx = round(2.4 * sway * depth * side * scale)
            dy = round(flex * depth)
            rows = max(1, 1 + round(flex * next_depth) - dy)
            yield start, y, end - start, start + dx, y + dy, rows

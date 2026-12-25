"""Pixel sprites shared by drops, resource totals, and build costs."""

from functools import lru_cache
from itertools import groupby


# Eight brass teeth, a recessed bore and a bright bevel on the upper left.
GEAR = (
    '.....#####.....',
    '..##.#WWL#.##..',
    '.#WH##LLG##HL#.',
    '.#HLWWHHLLLGD#.',
    '..#WHGDDDGDD#..',
    '.##LGD###DGL##.',
    '#WHLG#...#GLGG#',
    '#HLGG#...#HLGD#',
    '#LGGD#...#WLGD#',
    '.##GGD###HGD##.',
    '..#DGLHHHLGD#..',
    '.#HLGGGGGGDDD#.',
    '.#GD##GDD##DS#.',
    '..##.#DDS#.##..',
    '.....#####.....',
)
GEAR_COLORS = {
    '#': '#24182a', 'W': '#fffde2', 'H': '#ffed98', 'L': '#ffcf4a',
    'G': '#f89a21', 'D': '#b74e18', 'S': '#71321f',
}

CRYSTAL = (
    '.....###.....',
    '....#LLH#....',
    '...#LHLMP#...',
    '..#LLHMMMP#..',
    '.#LLHMMMMDD#.',
    '.#LHMMMMDDP#.',
    '.#LMMMPDDPP#.',
    '..#MPMDDDP#..',
    '...#PMDDP#...',
    '....#MDP#....',
    '.....#P#.....',
    '......#......',
)
CRYSTAL_COLORS = {
    '#': '#1e162f', 'L': '#fff0ff', 'H': '#e4aafa',
    'M': '#c08af1', 'D': '#8756c9', 'P': '#5a3b91',
}


@lru_cache(maxsize=8)
def _icon_runs(energy, scale):
    rows, colors = (CRYSTAL, CRYSTAL_COLORS) if energy else (GEAR, GEAR_COLORS)
    left = round(-len(rows[0]) * scale / 2)
    top = round(-len(rows) * scale / 2)
    runs = []
    for row, pixels in enumerate(rows):
        column = 0
        y = top + round(row * scale)
        height = top + round((row + 1) * scale) - y
        for pixel, run in groupby(pixels):
            length = sum(1 for _ in run)
            if pixel in colors:
                x = left + round(column * scale)
                width = left + round((column + length) * scale) - x
                runs.append((x, y, width, height, colors[pixel]))
            column += length
    return tuple(runs)


def draw_resource_icon(canvas, x, y, *, energy, scale=1.0):
    if hasattr(type(canvas), 'draw_resource_icon'):
        canvas.draw_resource_icon(x, y, energy=energy, scale=scale)
        return
    runs = _icon_runs(energy, scale)
    for left, top, width, height, color in runs:
        canvas.rect(x + left, y + top, width, height, color)


@lru_cache(maxsize=64)
def resource_sprite(pygame, energy, scale, render_scale):
    """Rasterize the same pixel artwork once for each icon and render size."""
    runs = _icon_runs(energy, scale)
    left = min(round(x * render_scale) for x, _, _, _, _ in runs)
    top = min(round(y * render_scale) for _, y, _, _, _ in runs)
    right = max(round((x + w) * render_scale) for x, _, w, _, _ in runs)
    bottom = max(round((y + h) * render_scale) for _, y, _, h, _ in runs)
    sprite = pygame.Surface((right - left, bottom - top), pygame.SRCALPHA)
    for x, y, width, height, color in runs:
        px, py = round(x * render_scale), round(y * render_scale)
        w = round((x + width) * render_scale) - px
        h = round((y + height) * render_scale) - py
        sprite.fill(color, (px - left, py - top, w, h))
    return sprite, left, top

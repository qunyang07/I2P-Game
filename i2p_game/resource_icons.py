"""Pixel sprites shared by drops, resource totals, and build costs."""

from functools import lru_cache
from itertools import groupby


GEAR = (
    '.....###.....',
    '..#####H###..',
    '.##HHHHHGH##.',
    '.#HHLHHGGGG#.',
    '##HHGGGGGGG##',
    '#HLGG###GGGD#',
    '#HGG#...#GGD#',
    '#HGG#...#GDD#',
    '##GGG###GDD##',
    '.#HGDDDDDDD#.',
    '.##GDDDDD###.',
    '..#####D###..',
    '.....###.....',
)
GEAR_COLORS = {
    '#': '#211923', 'H': '#fff3ba', 'L': '#ffd87c',
    'G': '#e9a94c', 'D': '#a76a35',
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


def draw_resource_icon(canvas, x, y, *, energy, scale=1.0, occludes_numbers=False):
    runs = _icon_runs(energy, scale)
    if occludes_numbers and hasattr(canvas, 'draw_occluding_rects'):
        canvas.draw_occluding_rects(x, y, runs)
        return
    for left, top, width, height, color in runs:
        canvas.rect(x + left, y + top, width, height, color)

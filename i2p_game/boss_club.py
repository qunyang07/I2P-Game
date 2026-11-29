"""Geometry for swinging the club in the supplied Boss sprite."""

from dataclasses import dataclass
from math import ceil, cos, floor, radians, sin


@dataclass(frozen=True)
class ClubCut:
    bounds: tuple[int, int, int, int]
    pivot: tuple[float, float]
    row_ends: tuple[int, ...]


def split_club(content_bounds):
    """Sample a cut through the gap between the club and the Boss's legs."""
    left, top, width, height = content_bounds
    x_scale, y_scale = width / 290, height / 646
    start_y = top + round((419 - 27) * y_scale)
    stop_y = top + round((630 - 27) * y_scale)
    row_ends = []
    for row in range(start_y, stop_y):
        master_y = 27 + (row - top) / y_scale
        cut_x = min(290, 292 - 0.65 * (master_y - 421))
        row_ends.append(left + round((cut_x - 117) * x_scale))
    bounds = (left, start_y, max(row_ends) - left, stop_y - start_y)
    pivot = (left + (281 - 117) * x_scale, top + (416 - 27) * y_scale)
    return ClubCut(bounds, pivot, tuple(row_ends))


def snap_angle(angle):
    """Keep the number of cached rotation images bounded."""
    return (round(angle / 5) * 5 + 180) % 360 - 180


def club_position(cut, angle, width, height):
    """Locate a rotated image so the sprite's grip stays fixed."""
    left, top, source_width, source_height = cut.bounds
    pivot_x, pivot_y = cut.pivot
    dx = left + source_width / 2 - pivot_x
    dy = top + source_height / 2 - pivot_y
    sine, cosine = sin(radians(angle)), cos(radians(angle))
    center_x = pivot_x + cosine * dx + sine * dy
    center_y = pivot_y - sine * dx + cosine * dy
    return round(center_x - width / 2), round(center_y - height / 2)


def rotate_pixels(pixels, angle):
    """Rotate a small transparent pixel grid for the Tk renderer."""
    source_height, source_width = len(pixels), len(pixels[0])
    sine, cosine = sin(radians(angle)), cos(radians(angle))
    width = ceil(abs(cosine) * source_width + abs(sine) * source_height)
    height = ceil(abs(sine) * source_width + abs(cosine) * source_height)
    for row in range(height):
        dy = row + 0.5 - height / 2
        colors = []
        for column in range(width):
            dx = column + 0.5 - width / 2
            sx = floor(cosine * dx - sine * dy + source_width / 2)
            sy = floor(sine * dx + cosine * dy + source_height / 2)
            colors.append(
                pixels[sy][sx] if 0 <= sx < source_width and 0 <= sy < source_height else None
            )
        yield colors

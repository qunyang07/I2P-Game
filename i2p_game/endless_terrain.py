"""Upright source artwork and sparse grassland for the endless battlefield."""

from functools import lru_cache
from math import hypot, sin, sqrt
from random import Random

from .artwork import SPRITE_SIZES


GROUND = {
    'field1': ('#53b730', '#48a633', '#4d9a37', '#318835', '#25723b'),
    'field2': ('#325654', '#284a4c', '#355752', '#274a4d', '#1c3d46'),
}
# Small silhouettes sampled from isolated blades in the original field.
SPRIG_ROWS = (
    ('..1232', '..2332', '1132..', '2121..', '31....', '21....'),
    ('....22', '..221.', '..33..', '2111..', '22....', '21....', '21....'),
    ('....21', '....32', '..11..', '..22..', '23....', '23....'),
)


# Day and rain source sheets place these rocks, grasses, and flowers at the same coordinates.
EDGE_CLUSTERS = (
    (149, 63, 33, 32),
    (645, 279, 56, 51),
    (213, 114, 75, 46),
    (628, 64, 94, 53),
    (440, 278, 31, 33),
    (576, 326, 46, 54),
    (511, 210, 25, 25),
)


# Source rectangles and their new offsets from the central terrain origin.
RELOCATED_ROCKS = (
    ((149, 63, 33, 32), (201, 43)),
    ((493, 3, 67, 63), (565, -45)),
    ((52, 486, 67, 53), (83, 506)),
    ((232, 461, 87, 92), (235, 553)),
)


@lru_cache(maxsize=2)
def central_terrain_sections(width, height):
    """Split the central artwork into strips, leaving out the relocated rocks."""
    crops = [crop for crop, _ in RELOCATED_ROCKS]
    rows = sorted({0, height, *(edge for _, y, _, h in crops for edge in (y, y + h))})
    sections = []
    for top, bottom in zip(rows, rows[1:]):
        left = 0
        for x, y, w, h in sorted(crops):
            if y <= top < y + h:
                if left < x:
                    sections.append((left, top, x - left, bottom - top))
                left = x + w
        if left < width:
            sections.append((left, top, width - left, bottom - top))
    return tuple(sections)


def foreground_mask(rgb, width, height):
    """Keep the source's objects, using the daylight grass as the key for both palettes."""
    mask = bytearray(
        0 if abs(r - 86) < 21 and abs(g - 177) < 22 and abs(b - 47) < 19 else 255
        for r, g, b in zip(rgb[0::3], rgb[1::3], rgb[2::3])
    )
    # Discard shapes cut off by the source image. Their straight edges would
    # otherwise look like a rectangle drawn over the larger field.
    bottom = (height - 1) * width
    border = [*range(width), *range(bottom, bottom + width)]
    for y in range(1, height - 1):
        border.extend((y * width, (y + 1) * width - 1))
    stack = [i for i in border if mask[i]]
    for i in stack:
        mask[i] = 0

    while stack:
        i = stack.pop()
        y, x = divmod(i, width)
        for neighbor in (
            i - width if y else i, i + width if y < height - 1 else i,
            i - 1 if x else i, i + 1 if x < width - 1 else i,
        ):
            if mask[neighbor]:
                mask[neighbor] = 0
                stack.append(neighbor)
    return mask


@lru_cache(maxsize=2)
def meadow_layout(world, origin):
    """Fade object density by distance, using full-opacity, fixed-color pixels."""
    left, top, width, height = world
    center_width, center_height = SPRITE_SIZES['field1']
    x1, y1 = origin
    x2, y2 = x1 + center_width, y1 + center_height
    rng = Random(5284)
    patches, sprigs = [], []

    for row in range(top + 30, top + height - 18, 57):
        for column in range(left + 28, left + width - 20, 67):
            x, y = column + rng.randint(-19, 19), row + rng.randint(-17, 17)
            gap = hypot(max(x1 - x, x - x2, 0), max(y1 - y, y - y2, 0))
            if x1 + 17 < x < x2 - 17 and y1 + 17 < y < y2 - 17:
                continue
            nearness = max(0, 1 - gap / 430)
            if rng.random() > 0.12 + 0.64 * nearness:
                continue
            for _ in range(1 + round(nearness * rng.random() * 4)):
                sprigs.append((x + rng.randint(-11, 11), y + rng.randint(-9, 9),
                               rng.randrange(len(SPRIG_ROWS))))
            if rng.random() > 0.12 * nearness:
                continue
            w, h = rng.randint(34, 93), rng.randint(17, 30)
            phase = rng.uniform(0, 6)
            for dy in range(-(h // 2), h // 2, 3):
                depth = 2 * dy / h
                span = w * sqrt(max(0.0, 1 - depth * depth))
                span *= 0.83 + 0.17 * sin(dy * 0.31 + phase)
                span = max(3, 3 * round(span / 3))
                offset = 3 * round((w * 0.09 * sin(depth * 2.7 + phase)) / 3)
                patches.append((x + offset - span // 2, y + dy, span, 3))
    rain = tuple((rng.randrange(left, left + width), rng.randrange(top, top + height),
                  rng.randint(8, 17)) for _ in range(180))
    return tuple(patches), tuple(sprigs), rain


@lru_cache(maxsize=2)
def edge_details(world):
    left, top, width, height = world
    if width <= SPRITE_SIZES['field1'][0] or height <= SPRITE_SIZES['field1'][1]:
        return ()
    rng = Random(9762)
    centers = []
    for x in range(left + 110, left + width - 70, 125):
        centers.append((x + rng.randint(-25, 25), top + rng.randint(40, 105)))
        centers.append((x + rng.randint(-25, 25), top + height - rng.randint(40, 105)))
    for y in range(top + 160, top + height - 125, 125):
        centers.append((left + rng.randint(43, 98), y + rng.randint(-26, 26)))
        centers.append((left + width - rng.randint(43, 98), y + rng.randint(-26, 26)))

    return tuple((x - crop[2] // 2, y - crop[3] // 2, crop)
                 for (x, y), crop in zip(centers, rng.choices(EDGE_CLUSTERS, k=len(centers))))


def draw_terrain(canvas, camera, world, name, origin):
    left, top, width, height = camera.bounds
    ground, shade, *inks = GROUND[name]
    patches, sprigs, rain = meadow_layout(world, origin)
    canvas.rect(*camera.bounds, ground)
    for x, y, w, h in patches:
        if x < left + width and x + w > left and top - h < y < top + height:
            canvas.rect(x, y, w, h, shade)

    for x, y, variant in sprigs:
        if camera.contains(x, y, margin=8):
            for dy, row in enumerate(SPRIG_ROWS[variant]):
                for dx, ink in enumerate(row):
                    if ink != '.':
                        canvas.rect(x + dx, y + dy, 1, 1, inks[int(ink) - 1])

    center_width, center_height = SPRITE_SIZES[name]
    origin_x, origin_y = origin
    details = (
        *((origin_x + crop[0], origin_y + crop[1], crop)
          for crop in central_terrain_sections(center_width, center_height)),
        *((origin_x + x, origin_y + y, crop) for crop, (x, y) in RELOCATED_ROCKS),
        *edge_details(world),
    )
    for x, y, crop in details:
        if x < left + width and x + crop[2] > left and y < top + height and y + crop[3] > top:
            canvas.terrain_details(name, x, y, crop=crop)

    if name == 'field2':
        for x, y, length in rain:
            if camera.contains(x, y, margin=20):
                gap = round(length / 2.8)
                canvas.line((x, y), (x - gap, y + length), '#4b747e')
                canvas.line((x - gap + 1, y + length - 3),
                            (x - gap, y + length), '#61868e')

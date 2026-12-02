"""Endless-mode viewport and minimap."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Camera:
    viewport: tuple
    bounds: tuple

    @classmethod
    def follow(cls, viewport, world, x, y):
        _, _, width, height = viewport
        left, top, world_width, world_height = world
        return cls(viewport, (
            round(min(max(x - width / 2, left), left + world_width - width)),
            round(min(max(y - height / 2, top), top + world_height - height)),
            width, height,
        ))

    def to_screen(self, x, y):
        return x - self.bounds[0] + self.viewport[0], y - self.bounds[1] + self.viewport[1]

    def to_world(self, x, y):
        return x - self.viewport[0] + self.bounds[0], y - self.viewport[1] + self.bounds[1]

    def contains(self, x, y, margin=0):
        left, top, width, height = self.bounds
        return (left - margin <= x < left + width + margin
                and top - margin <= y < top + height + margin)


class WorldCanvas:
    """Translate the world coordinates of draw calls while the HUD stays fixed."""

    def __init__(self, canvas, camera):
        self.canvas = canvas
        self.chinese = canvas.chinese
        self.screen_point = camera.to_screen
        self.screen_origin_y = self.screen_point(0, 0)[1]

    def rect(self, x, y, *args, **style):
        self.canvas.rect(*self.screen_point(x, y), *args, **style)

    def circle(self, x, y, *args, **style):
        self.canvas.circle(*self.screen_point(x, y), *args, **style)

    def range_indicator(self, x, y, radius, color):
        self.canvas.range_indicator(*self.screen_point(x, y), radius, color)

    def line(self, start, end, *args, **style):
        self.canvas.line(self.screen_point(*start), self.screen_point(*end), *args, **style)

    def polygon(self, points, *args, **style):
        self.canvas.polygon([self.screen_point(*point) for point in points], *args, **style)

    def text(self, x, y, *args, **style):
        self.canvas.text(*self.screen_point(x, y), *args, **style)

    def damage_text(self, x, y, value, size, color, outline):
        self.canvas.damage_text(*self.screen_point(x, y), value, size, color, outline)

    def image(self, name, x, y):
        self.canvas.image(name, *self.screen_point(x, y))

    def terrain_details(self, name, x, y):
        self.canvas.terrain_details(name, *self.screen_point(x, y))

    def sprite(self, name, x, foot_y):
        return self.canvas.sprite(name, *self.screen_point(x, foot_y)) - self.screen_origin_y

    def defender_sprite(self, x, foot_y, frame, facing_right):
        return self.canvas.defender_sprite(
            *self.screen_point(x, foot_y), frame, facing_right
        ) - self.screen_origin_y

    def boss_sprite(self, x, foot_y, *args, **pose):
        return self.canvas.boss_sprite(*self.screen_point(x, foot_y), *args, **pose) - self.screen_origin_y


def minimap_bounds(viewport):
    return viewport[0] + 8, viewport[1] + 8, 140, 109


def draw_minimap(canvas, viewport, field, player, base, enemies=(), bosses=(), drops=()):
    x, y, width, height = minimap_bounds(viewport)
    left, top, world_width, world_height = field
    inset = 5
    scale = min((width - inset * 2) / world_width,
                (height - inset * 2) / world_height)
    chart_width, chart_height = world_width * scale, world_height * scale
    chart_left = x + (width - chart_width) / 2
    chart_top = y + (height - chart_height) / 2

    def marker(point):
        return (chart_left + (point[0] - left) * scale,
                chart_top + (point[1] - top) * scale)

    def diamond(cx, cy, radius, color):
        canvas.polygon(((cx, cy - radius), (cx + radius, cy), (cx, cy + radius),
                        (cx - radius, cy)), color, outline='#09151c')

    canvas.translucent_rect(x, y, width, height, '#10262d', 239)
    # Single-pixel bevel leaves the corner markers readable over bright grass.
    canvas.line((x + 1, y), (x + width - 2, y), '#768d86')
    canvas.line((x, y + 1), (x, y + height - 2), '#768d86')
    canvas.line((x + 1, y + height - 1), (x + width - 2, y + height - 1), '#162d32')
    canvas.line((x + width - 1, y + 1), (x + width - 1, y + height - 2), '#162d32')
    canvas.rect(chart_left, chart_top, chart_width, chart_height, '#31463d')
    diamond(*marker(base), 5, '#9fe58d')
    px, py = marker(player)
    canvas.rect(px - 3, py - 3, 7, 7, '#b8efff', outline='#284d65')
    parts_color = '#ffd181'
    energy_color = '#c9b3ff'
    for drop in drops:
        dx, dy = marker((drop.x, drop.y))
        color = energy_color if drop.energy else parts_color
        canvas.rect(dx - 2, dy - 2, 4, 4, color, outline='#17232b')
    enemy_color = '#f2a65a'
    for enemy in enemies:
        ex, ey = marker(enemy)
        ex = min(max(ex, chart_left + 2), chart_left + chart_width - 2)
        ey = min(max(ey, chart_top + 2), chart_top + chart_height - 2)
        canvas.circle(ex, ey, 2, enemy_color, outline='#3a281b')
    boss_color = '#ff716b'
    boss_outline = '#431d25'
    for boss in bosses:
        bx, by = marker(boss)
        bx = min(max(bx, chart_left + 3), chart_left + chart_width - 3)
        by = min(max(by, chart_top + 3), chart_top + chart_height - 3)
        diamond(bx, by, 4, boss_color)

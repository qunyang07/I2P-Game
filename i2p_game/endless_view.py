"""Endless-mode viewport and minimap."""

from dataclasses import dataclass
from functools import cached_property


@dataclass(frozen=True)
class Camera:
    viewport: tuple
    bounds: tuple

    @classmethod
    def follow(cls, viewport, world, x, y, zoom_out=0.0):
        _, _, width, height = viewport
        left, top, world_width, world_height = world
        width = round(width + (world_width - width) * zoom_out)
        height = round(height + (world_height - height) * zoom_out)
        return cls(viewport, (
            round(min(max(x - width / 2, left), left + world_width - width)),
            round(min(max(y - height / 2, top), top + world_height - height)),
            width, height,
        ))

    def to_screen(self, x, y):
        left, top, _, _ = self.screen_bounds
        return (left + (x - self.bounds[0]) * self.scale,
                top + (y - self.bounds[1]) * self.scale)

    def to_world(self, x, y):
        left, top, _, _ = self.screen_bounds
        return (self.bounds[0] + (x - left) / self.scale,
                self.bounds[1] + (y - top) / self.scale)

    @cached_property
    def scale(self):
        return min(self.viewport[2] / self.bounds[2], self.viewport[3] / self.bounds[3])

    @cached_property
    def screen_bounds(self):
        left, top, width, height = self.viewport
        scale = self.scale
        view_width, view_height = self.bounds[2] * scale, self.bounds[3] * scale
        return (left + (width - view_width) / 2, top + (height - view_height) / 2,
                view_width, view_height)

    def contains(self, x, y, margin=0):
        left, top, width, height = self.bounds
        return (left - margin <= x < left + width + margin
                and top - margin <= y < top + height + margin)

    def intersects_box(self, x, y, width, height):
        left, top, view_width, view_height = self.bounds
        return (x < left + view_width and x + width > left
                and y < top + view_height and y + height > top)


class WorldCanvas:
    """Translate the world coordinates of draw calls while the HUD stays fixed."""

    def __init__(self, canvas, camera, *, text_camera=None, text_canvas=None):
        self.canvas = canvas
        self.chinese = canvas.chinese
        self.screen_point = camera.to_screen
        self.screen_origin_y = self.screen_point(0, 0)[1]
        self.text_camera = text_camera
        self.text_canvas = text_canvas if text_canvas is not None else canvas
        self.pending_overlays = []

    def rect(self, x, y, *args, **style):
        self.canvas.rect(*self.screen_point(x, y), *args, **style)

    def draw_occluding_rects(self, x, y, runs):
        if self.text_camera is not None:
            self.canvas.draw_occluding_rects(*self.screen_point(x, y), runs)
        else:
            for left, top, width, height, color in runs:
                self.rect(x + left, y + top, width, height, color)

    def circle(self, x, y, *args, **style):
        self.canvas.circle(*self.screen_point(x, y), *args, **style)

    def pixel_effect(self, layer, x, y, width, height):
        self.canvas.pixel_effect(layer, *self.screen_point(x, y), width, height)

    def signal_wave(self, x, y, reach, progress, **options):
        self.canvas.signal_wave(*self.screen_point(x, y), reach, progress, **options)

    def range_indicator(self, x, y, radius, color):
        self.canvas.range_indicator(*self.screen_point(x, y), radius, color)

    def line(self, start, end, *args, **style):
        self.canvas.line(self.screen_point(*start), self.screen_point(*end), *args, **style)

    def polygon(self, points, *args, **style):
        self.canvas.polygon([self.screen_point(*point) for point in points], *args, **style)

    def text(self, x, y, value, size, color, anchor, latin_scale=1.0):
        self._world_text(self.text_canvas.text, x, y, value, size, color, anchor, latin_scale)

    def damage_text(self, x, y, value, size, color, outline):
        if self.text_camera is not None:
            zoom = self.text_camera.scale
            size = max(10, round(size * zoom)) / zoom
        self.canvas.damage_text(*self.screen_point(x, y), value, size, color, outline)

    def slot_number(self, x, y, value, size, color, owner=None):
        if self.text_camera is None:
            self.canvas.text(*self.screen_point(x, y), value, size, color, 'center')
        else:
            position = self.text_camera.to_screen(x, y)
            args = (*position, value, size, color, owner)
            self.pending_overlays.append((self.text_canvas.draw_zoomed_slot_number, args))

    def _world_text(self, draw, x, y, value, size, *style):
        if self.text_camera is None:
            draw(*self.screen_point(x, y), value, size, *style)
            return
        position = self.text_camera.to_screen(x, y)
        font_size = max(10 if value.isdecimal() else 8, round(size * self.text_camera.scale))
        self.pending_overlays.append((draw, (*position, value, font_size, *style)))

    def queue_health_bar(self, x, y, width, height, fraction, color, border=0):
        camera = self.text_camera
        args = (*camera.to_screen(x, y), width, height, camera.scale, fraction, color, border)
        self.pending_overlays.append((self.text_canvas.draw_aligned_health_bar, args))

    def draw_screen_overlays(self):
        if self.pending_overlays:
            with self.text_canvas.zoom_overlay_clip(self.text_camera.screen_bounds):
                for draw, args in self.pending_overlays:
                    draw(*args)
            self.pending_overlays.clear()

    def image(self, name, x, y):
        self.canvas.image(name, *self.screen_point(x, y))

    def effect_image(self, name, x, y, width, height, **style):
        self.canvas.effect_image(name, *self.screen_point(x, y), width, height, **style)

    def terrain_details(self, name, x, y):
        self.canvas.terrain_details(name, *self.screen_point(x, y))

    def sprite(self, name, x, foot_y, **style):
        return self.canvas.sprite(name, *self.screen_point(x, foot_y), **style) - self.screen_origin_y

    def elite_sprite(self, name, x, foot_y, color, **style):
        return self.canvas.elite_sprite(name, *self.screen_point(x, foot_y), color, **style) - self.screen_origin_y

    def ghost_sprite(self, name, x, foot_y, zoom):
        self.canvas.ghost_sprite(name, *self.screen_point(x, foot_y), zoom)

    def defender_sprite(self, x, foot_y, frame, facing_right, *, melee=False, ghost=False):
        # Only the real defender is lifted above the slot numbers.
        if self.text_camera is not None and not ghost:
            art, (px, py), top = self.canvas.defender_sprite_frame(
                *self.screen_point(x, foot_y), frame, facing_right, melee=melee
            )
            left, top_edge, _, _ = self.text_camera.screen_bounds
            zoom = self.text_camera.scale / self.canvas.scale
            args = art, left + px * zoom, top_edge + py * zoom, zoom
            self.pending_overlays.append((self.text_canvas.draw_zoomed_defender, args))
            return top - self.screen_origin_y
        return self.canvas.defender_sprite(
            *self.screen_point(x, foot_y), frame, facing_right, melee=melee, ghost=ghost
        ) - self.screen_origin_y

    def boss_sprite(self, x, foot_y, *args, **pose):
        return self.canvas.boss_sprite(*self.screen_point(x, foot_y), *args, **pose) - self.screen_origin_y


def minimap_bounds(viewport):
    return viewport[0] + 8, viewport[1] + 8, 140, 109


def draw_minimap(canvas, camera, field, player, base, enemies=(), bosses=(), drops=()):
    bounds = minimap_bounds(camera.viewport)
    opacity = round(255 * 0.7)
    if hasattr(canvas, 'opacity_layer'):
        with canvas.opacity_layer(bounds, opacity, fill='#10262d'):
            local = Camera((0, 0, *bounds[2:]), bounds)
            _draw_minimap(WorldCanvas(canvas, local), bounds, camera.bounds, field,
                          player, base, enemies, bosses, drops)
    else:
        _draw_minimap(canvas, bounds, camera.bounds, field, player, base,
                      enemies, bosses, drops, opacity)


def _draw_minimap(canvas, bounds, view, field, player, base, enemies, bosses, drops, opacity=None):
    x, y, width, height = bounds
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
                        (cx - radius, cy)), color)

    if opacity is None:
        canvas.rect(x, y, width, height, '#10262d')
    else:
        canvas.translucent_rect(x, y, width, height, '#10262d', opacity)
    # Single-pixel bevel leaves the corner markers readable over bright grass.
    canvas.line((x + 1, y), (x + width - 2, y), '#768d86')
    canvas.line((x, y + 1), (x, y + height - 2), '#768d86')
    canvas.line((x + 1, y + height - 1), (x + width - 2, y + height - 1), '#162d32')
    canvas.line((x + width - 1, y + 1), (x + width - 1, y + height - 2), '#162d32')
    if opacity is None:
        canvas.rect(chart_left, chart_top, chart_width, chart_height, '#31463d')
    else:
        canvas.translucent_rect(chart_left, chart_top, chart_width, chart_height, '#31463d', opacity)
    diamond(*marker(base), 5, '#9fe58d')
    px, py = marker(player)
    canvas.rect(px - 3, py - 3, 7, 7, '#b8efff', outline='#000000')
    parts_color = '#ffd181'
    energy_color = '#c9b3ff'
    for drop in drops:
        if drop.blink_hidden:
            continue
        dx, dy = marker((drop.x, drop.y))
        color = '#ff697c' if drop.snack else energy_color if drop.energy else parts_color
        canvas.rect(dx - 2, dy - 2, 4, 4, color)
    enemy_color = '#f2a65a'
    for enemy in enemies:
        ex, ey = marker(enemy)
        ex = min(max(ex, chart_left + 2), chart_left + chart_width - 2)
        ey = min(max(ey, chart_top + 2), chart_top + chart_height - 2)
        canvas.circle(ex, ey, 2, enemy_color)
    boss_color = '#ff716b'
    for boss in bosses:
        bx, by = marker(boss)
        bx = min(max(bx, chart_left + 3), chart_left + chart_width - 3)
        by = min(max(by, chart_top + 3), chart_top + chart_height - 3)
        diamond(bx, by, 4, boss_color)
    view_left, view_top, view_width, view_height = view
    a = marker((view_left, view_top))
    b = marker((view_left + view_width, view_top))
    c = marker((view_left + view_width, view_top + view_height))
    d = marker((view_left, view_top + view_height))
    for start, end in ((a, b), (b, c), (c, d), (d, a)):
        canvas.line(start, end, '#ffffff')

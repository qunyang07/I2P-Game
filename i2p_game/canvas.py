"""Pygame and Tkinter drawing adapters."""

from pathlib import Path
from contextlib import contextmanager, nullcontext
from copy import copy
from functools import lru_cache
from io import BytesIO
from itertools import groupby
from math import cos, isqrt, pi, sin
import re
from struct import pack
from unicodedata import east_asian_width
from zlib import compress, crc32
from .artwork import (
    ARTWORK_FILES, ASSET_DIR, MILK_EGG_TINT, SPRITE_CROP_ALPHA, SPRITE_SIZES, SPRITE_SOURCE_BOXES,
    TITLE_BACKGROUND,
)
from .boss_club import club_position, rotate_pixels, snap_angle, split_club
from . import defender_walk
from .boss_walk import hip_row, leg_strips, motion
from .config import HEIGHT, RENDER_SCALE, WIDTH
from .endless_terrain import draw_terrain, foreground_mask
from .endless_view import Camera, WorldCanvas
from .signal_wave import signal_frame


RANGE_FEATHER = 9
RANGE_FILL_ALPHA = 33
RANGE_EDGE_ALPHA = 183
RANGE_CACHE_PIXELS = 6_000_000
PYGAME_RANGE_CACHE_PIXELS = 16_000_000
ZOOM_SPRITE_SCALE = 1.5


@lru_cache(maxsize=1)
def _title_source():
    import pygame
    image = pygame.image.load(str(TITLE_BACKGROUND))
    surface = pygame.Surface(image.get_size(), depth=32)
    surface.blit(image, (0, 0))
    return surface


@lru_cache(maxsize=1)
def _title_frame(size):
    import pygame
    return pygame.transform.smoothscale(_title_source(), size)


def _range_layers(radius, feather):
    feather = max(1, min(radius, feather))
    brightness = RANGE_EDGE_ALPHA - RANGE_FILL_ALPHA
    return tuple((radius - inset, round(RANGE_FILL_ALPHA + brightness * (1 - inset / feather) ** 2))
                 for inset in range(feather + 1))


def _range_spans(bounds, layers):
    left, top, width, height = bounds
    right = left + width
    for radius, opacity in layers:
        squared = radius * radius
        for y in range(max(top, -radius), min(top + height, radius + 1)):
            half_width = isqrt(squared - y * y)
            start, end = max(left, -half_width), min(right, half_width + 1)
            if end > start:
                yield start - left, y - top, end - start, opacity


def _range_png(bounds, layers, rgb):
    """Build a small indexed PNG whose palette entries encode opacity."""
    _, _, width, height = bounds
    stride = width + 1
    scanlines = bytearray(stride * height)
    for x, y, length, opacity in _range_spans(bounds, layers):
        start = stride * y + x + 1
        scanlines[start:start + length] = bytes((opacity,)) * length

    def chunk(tag, data):
        payload = tag + data
        return pack('>I', len(data)) + payload + pack('>I', crc32(payload))

    return b'\x89PNG\r\n\x1a\n' + b''.join((
        chunk(b'IHDR', pack('>IIBBBBB', width, height, 8, 3, 0, 0, 0)),
        chunk(b'PLTE', rgb * (RANGE_EDGE_ALPHA + 1)),
        chunk(b'tRNS', bytes(range(RANGE_EDGE_ALPHA + 1))),
        chunk(b'IDAT', compress(scanlines, 1)), chunk(b'IEND', b''),
    ))


def _cache_range(cache, key, image, area, max_pixels=RANGE_CACHE_PIXELS):
    cache[key] = image, area
    while len(cache) > 8 or sum(size for _, size in cache.values()) > max_pixels:
        del cache[next(iter(cache))]


def centered_pixel_glyphs(pygame, font, value, color):
    """Center each pixel-font glyph's ink inside its own advance-width cell."""
    glyphs = [font.render(character, False, color) for character in value]
    bounds = [glyph.get_bounding_rect() for glyph in glyphs]
    height = max((box.height for box in bounds), default=1)
    width = sum(glyph.get_width() for glyph in glyphs)
    result = pygame.Surface((max(1, width), max(1, height)), pygame.SRCALPHA)
    baseline = height
    cursor = 0
    for glyph, box in zip(glyphs, bounds):
        if box.height:
            centered_left = (glyph.get_width() - box.width) // 2 - box.left
            top = baseline - box.bottom
            result.blit(glyph, (cursor + centered_left, top))
        cursor += glyph.get_width()
    return result


def split_font_runs(value):
    """Use the T-source build for CJK glyphs and standard Unifont for Latin."""
    runs = []
    for character in value:
        family = 'cjk' if east_asian_width(character) in {'W', 'F'} else 'latin'
        if runs and runs[-1][0] == family:
            runs[-1] = family, runs[-1][1] + character
        else:
            runs.append((family, character))
    return runs


def _bold_pixel_font(pygame, path, size):
    font = pygame.font.Font(str(path), size)
    font.set_bold(True)
    return font


@lru_cache(maxsize=128)
def _solid_medium_glyph(pygame, font, value, color):
    """Extend the regular strokes horizontally by one opaque pixel."""
    regular = font.render(value, False, color)
    glyph = pygame.Surface((regular.get_width() + 1, regular.get_height()), pygame.SRCALPHA)
    glyph.blits(((regular, (0, 0)), (regular, (1, 0))))
    return glyph


@lru_cache(maxsize=256)
def _damage_glyph(font, value, color):
    return font.render(value, False, color)


@lru_cache(maxsize=128)
def _actor_mask(pygame, sprite):
    return pygame.mask.from_surface(sprite, 0)


@lru_cache(maxsize=64)
def _hit_sprite(pygame, art, flash):
    """Mix the current animation frame towards white, preserving its alpha."""
    result = art.copy()
    result.fill((255 - flash,) * 3, special_flags=pygame.BLEND_RGB_MULT)
    result.fill((flash,) * 3, special_flags=pygame.BLEND_RGB_ADD)
    return result


@lru_cache(maxsize=48)
def _elite_sprite(pygame, art, color, scale):
    """Tint a sprite toward its trait and wrap it in a dark and a bright pixel outline."""
    rgb = tuple(pygame.Color(color))[:3]
    body = art.copy()
    body.fill((205,) * 3, special_flags=pygame.BLEND_RGB_MULT)
    body.fill(tuple(round(channel * 0.2) for channel in rgb), special_flags=pygame.BLEND_RGB_ADD)
    mask = pygame.mask.from_surface(art, 120)
    inner, outer = max(1, round(1.6 * scale)), max(2, round(2.8 * scale))
    result = pygame.Surface([length + outer * 2 for length in art.get_size()], pygame.SRCALPHA)
    for reach, shade in ((outer, (28, 14, 34)), (inner, rgb)):
        stamp = mask.to_surface(setcolor=(*shade, 255), unsetcolor=(0, 0, 0, 0))
        for i in range(16):
            angle = i * pi / 8
            result.blit(stamp, (outer + round(reach * cos(angle)), outer + round(reach * sin(angle))))
    result.blit(body, (outer, outer))
    return result, outer


@lru_cache(maxsize=48)
def _ghost_sprite(pygame, art, size):
    ghost = pygame.transform.scale(art, size)
    # Scale the sprite's own alpha so transparent pixels never darken the scene.
    ghost.fill((255, 255, 255, 128), special_flags=pygame.BLEND_RGBA_MULT)
    return ghost


@lru_cache(maxsize=256)
def _damage_outline(pygame, font, value, edge, color):
    glyph = _damage_glyph(font, value, '#ffffff')
    mask = pygame.mask.from_surface(glyph)
    width, height = mask.get_size()
    outline = mask.to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))
    result = pygame.Surface((width + edge * 2, height + edge * 2), pygame.SRCALPHA)
    offsets = (
        (edge + dx, edge + dy)
        for dx in range(-edge, edge + 1)
        for dy in range(-edge, edge + 1)
        if dx * dx + dy * dy <= edge * edge + edge
    )
    result.blits(((outline, offset) for offset in offsets), doreturn=False)
    return result


def _effect_surface(pygame, source, size, angle, opacity):
    image = pygame.transform.scale(source, size)
    if angle:
        image = pygame.transform.rotate(image, -angle)
    if opacity < 255:
        image.set_alpha(opacity)
    return image


class PygameCanvas:
    def __init__(self, pygame, screen):
        self.pg = pygame
        self.display = screen
        self.logical_size = WIDTH, HEIGHT
        source_art = {
            path: pygame.image.load(str(path)).convert_alpha()
            for path in set(ARTWORK_FILES.values())
        }
        self.source_art = {
            name: self._visible_art(name, source_art[path])
            for name, path in ARTWORK_FILES.items()
        }
        self.scale = RENDER_SCALE * self.display_scale()
        self.screen = self._new_render_surface()
        self.world_surface = None
        self.slot_occluders = None
        self.zoom_slot_coverage = None
        self.zoom_samples = None
        self.world_renderer = None
        self.zoom_renderer = None
        self.world_terrain = {}
        self.damage_glow = None
        self.damage_glow_opacity = None
        self.terrain_mask = None
        self._rebuild_render_art()

        font_dir = Path(__file__).resolve().parent.parent / 'assets' / 'fonts'
        self.font_files = {
            'latin': str(font_dir / 'unifont-18.0.02.otf'),
            'cjk': str(font_dir / 'unifont_t-18.0.02.otf'),
        }
        for family, path in self.font_files.items():
            if not Path(path).is_file():
                raise FileNotFoundError(f'找不到 {family} Unifont 字型：{path}')
        self.damage_font_file = self.font_files['latin']
        self.chinese = True
        self.fonts = {}
        self.damage_fonts = {}
        self.number_fonts = {}
        self.number_cell_widths = {}
        self.portrait_cache = {}
        self.slot_tiles = {}

        # 測試字型能否正常渲染中文字
        test_font = pygame.font.Font(self.font_files['cjk'], round(20 * self.scale))
        test_surface = test_font.render(
            "清大大禮堂", True, (255, 255, 255)
        )
        print("Font test successful:", test_surface.get_size())

    def _visible_art(self, name, image):
        if name in SPRITE_SOURCE_BOXES:
            left, top, right, bottom = SPRITE_SOURCE_BOXES[name]
            return image.subsurface((left, top, right - left, bottom - top)).copy()
        return self._trim_transparent(image, SPRITE_CROP_ALPHA.get(name, 1))

    @staticmethod
    def _trim_transparent(image, min_alpha=1):
        """Crop to visible pixels without modifying the source image."""
        bounds = image.get_bounding_rect(min_alpha=min_alpha)
        if bounds.width == 0 or bounds.height == 0:
            return image
        if bounds.size == image.get_size() and bounds.topleft == (0, 0):
            return image
        return image.subsurface(bounds).copy()

    def clear(self, color):
        self.screen.fill(color)

    @contextmanager
    def opacity_layer(self, bounds, opacity, *, fill):
        """Composite a translucent UI layer over the existing framebuffer."""
        screen = self.screen
        panel = self.pg.Rect(*(n * RENDER_SCALE for n in self._zoom_view_pixels(bounds)))
        layer = self.pg.Surface(panel.size, self.pg.SRCALPHA)
        layer.fill(fill)
        self.screen = layer
        try:
            yield
        finally:
            self.screen = screen
        layer.fill((255, 255, 255, opacity), special_flags=self.pg.BLEND_RGBA_MULT)
        screen.blit(layer, panel.topleft)

    @contextmanager
    def world_clip(self, bounds):
        previous = self.screen.get_clip()
        left, top, width, height = bounds
        x, y = int(left * self.scale), int(top * self.scale)
        clip = self.pg.Rect(x, y, int((left + width) * self.scale) - x,
                            int((top + height) * self.scale) - y)
        self.screen.set_clip(previous.clip(clip))
        try:
            yield
        finally:
            self.screen.set_clip(previous)

    def shake_field(self, bounds, dx, dy):
        # Shift only the rendered world. HUD, menus and input coordinates stay put.
        with self.world_clip(bounds):
            self.screen.scroll(round(dx * self.scale), round(dy * self.scale))

    def focus_field(self, bounds, point, zoom):
        """Magnify only the battlefield, clamping the crop to the playable area."""
        if zoom <= 1:
            return
        x, y, w, h = bounds
        left, top = int(x * self.scale), int(y * self.scale)
        width = int((x + w) * self.scale) - left
        height = int((y + h) * self.scale) - top
        field = self.screen.subsurface((left, top, width, height))
        crop = self.pg.Rect(0, 0, max(1, round(width / zoom)), max(1, round(height / zoom)))
        crop.center = round(point[0] * self.scale) - left, round(point[1] * self.scale) - top
        crop.clamp_ip(field.get_rect())
        # Source and destination overlap, so take an independent copy before scaling.
        self.pg.transform.scale(field.subsurface(crop).copy(), field.get_size(), field)

    def present(self):
        """Downsample the frame into the display without smoothscale's memory growth."""
        self.pg.transform.scale(self.screen, self.display.get_size(), self.display)

    def title_background(self):
        frame = _title_frame(self.display.get_size())
        self.pg.transform.scale(frame, self.screen.get_size(), self.screen)

    def _offscreen_renderer(self, scale):
        renderer = copy(self)
        renderer.scale = scale
        renderer.screen = None
        renderer.display = None
        renderer._rebuild_render_art()
        return renderer

    def _map_renderer(self):
        if self.world_renderer is None:
            self.world_renderer = self._offscreen_renderer(1)
        return self.world_renderer

    @contextmanager
    def scaled_world_view(self, world_size, render_size, view_size, screen_bounds):
        """Render zoomed entities at high resolution over cached map-resolution terrain."""
        screen = self.screen
        if self.zoom_renderer is None:
            self._map_renderer()
            self.zoom_renderer = self._offscreen_renderer(ZOOM_SPRITE_SCALE)
        renderer = self.zoom_renderer
        renderer.chinese = self.chinese
        surface_size = tuple(int(length * renderer.scale) for length in world_size)
        if self.world_surface is None or self.world_surface.get_size() != surface_size:
            self.world_surface = self.pg.Surface(surface_size, depth=screen)
        source_size = tuple(int(length * renderer.scale) for length in render_size)
        source = self.world_surface.subsurface((0, 0, *source_size))
        renderer.screen = source
        renderer.slot_occluders = []
        try:
            yield renderer
        finally:
            renderer.screen = None
        visible_size = tuple(int(length * renderer.scale) for length in view_size)
        self._present_zoomed_world(source, visible_size, screen_bounds, renderer.slot_occluders)
        renderer.slot_occluders = None

    def _zoom_view_pixels(self, bounds):
        left, top, width, height = bounds
        display_scale = self.display_scale()
        x, y = round(left * display_scale), round(top * display_scale)
        right = round((left + width) * display_scale)
        bottom = round((top + height) * display_scale)
        return x, y, right - x, bottom - y

    @contextmanager
    def zoom_overlay_clip(self, bounds):
        previous = self.screen.get_clip()
        pixels = self.pg.Rect(*(n * RENDER_SCALE for n in self._zoom_view_pixels(bounds)))
        self.screen.set_clip(previous.clip(pixels))
        try:
            yield
        finally:
            self.screen.set_clip(previous)

    def _present_zoomed_world(self, source, visible_size, bounds, slot_occluders=()):
        """Blend equal-sized samples, using the extra render margin for the second sample."""
        x, y, width, height = self._zoom_view_pixels(bounds)
        size = width, height
        if self.zoom_samples is None:
            self.zoom_samples = tuple(
                self.pg.Surface(self.display.get_size(), depth=self.screen) for _ in range(2)
            )
        first, second = (sample.subsurface((0, 0, *size)) for sample in self.zoom_samples)
        dx = int(source.get_width() > visible_size[0])
        dy = int(source.get_height() > visible_size[1])
        self.zoom_slot_coverage = None
        if slot_occluders:
            source_width, source_height = visible_size
            coverage = []
            sprites = []
            for sprite, (sx, sy), owner in slot_occluders:
                left = (sx - dx) * width // source_width
                top = (sy - dy) * height // source_height
                right = -(-(sx + sprite.get_width()) * width // source_width)
                bottom = -(-(sy + sprite.get_height()) * height // source_height)
                rect = self.pg.Rect(x + left, y + top, right - left, bottom - top)
                rect = rect.clip((x, y, width, height))
                if rect:
                    coverage.append(rect)
                    sprites.append((sprite, (sx, sy), owner))
            if coverage:
                self.zoom_slot_coverage = coverage, sprites, (x, y), size, visible_size, (dx, dy)
        self.pg.transform.scale(source.subsurface((0, 0, *visible_size)), size, first)
        if dx or dy:
            self.pg.transform.scale(source.subsurface((dx, dy, *visible_size)), size, second)
            second.set_alpha(128)
            first.blit(second, (0, 0))
        target_size = tuple(length * RENDER_SCALE for length in size)
        target = self.screen.subsurface((x * RENDER_SCALE, y * RENDER_SCALE, *target_size))
        self.pg.transform.scale(first, target_size, target)

    def draw_zoomed_slot_number(self, x, y, value, size, color, owner=None):
        """Draw a screen-resolution number without painting over a world sprite."""
        if self.zoom_slot_coverage is None:
            self.text(x, y, value, size, color, 'center')
            return
        coverage, sprites, (left, top), (w, h), (sw, sh), (dx, dy) = self.zoom_slot_coverage
        scale = self.display_scale()
        digit_rect = self.pg.Rect(0, 0, round((len(value) + 1) * size * scale),
                                  round((size + 4) * scale))
        digit_rect.center = round(x * scale), round(y * scale)
        matches = digit_rect.collidelistall(coverage)
        if owner is not None:
            matches = [index for index in matches if sprites[index][2] != owner]
        if not matches:
            self.text(x, y, value, size, color, 'center')
            return
        overlap = digit_rect.clip(coverage[matches[0]].unionall([coverage[i] for i in matches[1:]]))
        source_x = (overlap.left - left) * sw // w
        source_y = (overlap.top - top) * sh // h
        source_right = (overlap.right - 1 - left) * sw // w + dx + 1
        source_bottom = (overlap.bottom - 1 - top) * sh // h + dy + 1
        mask = self.pg.Mask((source_right - source_x, source_bottom - source_y))
        for index in matches:
            sprite, (sx, sy), _ = sprites[index]
            mask.draw(_actor_mask(self.pg, sprite), (sx - source_x, sy - source_y))
        original = self.screen.subsurface(tuple(n * RENDER_SCALE for n in overlap)).copy()
        self.text(x, y, value, size, color, 'center')
        for py in range(overlap.top, overlap.bottom):
            row = (py - top) * sh // h - source_y
            for px in range(overlap.left, overlap.right):
                col = (px - left) * sw // w - source_x
                if mask.get_at((col, row)) or mask.get_at((col + dx, row + dy)):
                    dest = px * RENDER_SCALE, py * RENDER_SCALE
                    crop = ((px - overlap.left) * RENDER_SCALE, (py - overlap.top) * RENDER_SCALE,
                            RENDER_SCALE, RENDER_SCALE)
                    self.screen.blit(original, dest, crop)

    def draw_aligned_health_bar(self, x, y, width, height, zoom, fraction, color,
                                border=0, *, palette=None, segments=0):
        """Snap the frame and fill to the same pixel grid on either render target."""
        quantum = RENDER_SCALE if self.display is not None else 1
        scale = self.scale / quantum
        unit = scale * zoom
        width_px = max(1, round(width * unit))
        # Keep a row each for the highlight, fill, and shadow at full zoom-out.
        height_px = max(7 if segments else 3, round(height * unit))
        left = round((x * scale) + (width * unit - width_px) / 2)
        top = round((y * scale) + (height * unit - height_px) / 2)
        fraction = max(0, min(1, fraction))

        def fill(color, x, y, width, height):
            self.screen.fill(color, tuple(n * quantum for n in (x, y, width, height)))

        if segments:
            def notched_box(color, x, y, width, height):
                step = min(max(1, round(3 * unit)), (min(width, height) - 1) // 2)
                fill(color, x + step, y, width - 2 * step, height)
                fill(color, x, y + step, width, height - 2 * step)

            rim = max(1, round(unit))
            face_inset = max(rim + 1, round(3 * unit))
            notched_box('#09151c', left, top, width_px, height_px)
            notched_box('#587575', left + rim, top + rim,
                        width_px - 2 * rim, height_px - 2 * rim)
            notched_box('#0f1d23', left + face_inset, top + face_inset,
                        width_px - 2 * face_inset, height_px - 2 * face_inset)
            pad_x = min(round(5 * unit), (width_px - 1) // 2)
            pad_y = min(round(4 * unit), (height_px - 3) // 2)
            left, top = left + pad_x, top + pad_y
            width_px, height_px = width_px - 2 * pad_x, height_px - 2 * pad_y
            filled = round(width_px * fraction)
            face, light, shadow = palette
            for index in range(segments):
                start = round(width_px * index / segments)
                end = round(width_px * (index + 1) / segments)
                tile_width = max(1, end - start - (index < segments - 1))
                fill('#192c32', left + start, top, tile_width, height_px)
                fill('#34484a', left + start, top, tile_width, 1)
                amount = min(tile_width, filled - start)
                if amount > 0:
                    fill(face, left + start, top, amount, height_px)
                    fill(light, left + start, top, amount, 1)
                    fill(shadow, left + start, top + height_px - 1, amount, 1)
            return

        if border:
            rim = max(1, round(border * unit))
            fill('#09151c', left - rim, top - rim, width_px + 2 * rim, height_px + 2 * rim)
        fill('#0d1c22', left, top, width_px, height_px)
        amount = round(width_px * fraction)
        if amount > 0:
            fill(color, left, top, amount, height_px)
            fill(self.pg.Color(color).lerp('#ffffff', 0.45), left, top, amount, 1)
            fill('#48605d', left, top + height_px - 1, amount, 1)

    def draw_cached_world_terrain(self, camera, world, name, origin):
        key = world, name, origin
        terrain = self.world_terrain.get(key)
        if terrain is None:
            renderer = self if self.scale == 1 else self._map_renderer()
            previous = renderer.screen
            terrain = self.pg.Surface(world[2:], depth=self.screen)
            full_camera = Camera((0, 0, *world[2:]), world)
            renderer.screen = terrain
            try:
                draw_terrain(WorldCanvas(renderer, full_camera), full_camera, world, name, origin)
            finally:
                renderer.screen = previous
            if len(self.world_terrain) >= 2:
                del self.world_terrain[next(iter(self.world_terrain))]
            self.world_terrain[key] = terrain
        left, top, width, height = camera.bounds
        crop = left - world[0], top - world[1], width, height
        x, y, _, _ = camera.viewport
        if self.scale == 1:
            self.screen.blit(terrain, (x, y), crop)
        else:
            scaled_x, scaled_y = int(x * self.scale), int(y * self.scale)
            size = (int((x + width) * self.scale) - scaled_x,
                    int((y + height) * self.scale) - scaled_y)
            dest = self.screen.subsurface((scaled_x, scaled_y, *size))
            self.pg.transform.scale(terrain.subsurface(crop), size, dest)

    def set_display(self, screen):
        """Resize the render surface and artwork with the display scale."""
        self.display = screen
        width, height = screen.get_size()
        if self.screen.get_size() == (width * RENDER_SCALE, height * RENDER_SCALE):
            return
        self.scale = RENDER_SCALE * self.display_scale()
        self.screen = self._new_render_surface()
        self.world_surface = None
        self.zoom_samples = None
        self.damage_glow = None
        self.damage_glow_opacity = None
        self._rebuild_render_art()
        self.fonts.clear()
        self.damage_fonts.clear()
        self.number_fonts.clear()
        self.number_cell_widths.clear()
        self.portrait_cache.clear()
        self.slot_tiles.clear()

    def _new_render_surface(self):
        width, height = self.display.get_size()
        return self.pg.Surface((width * RENDER_SCALE, height * RENDER_SCALE))

    def damage_vignette(self, bounds, strength):
        opacity = round(215 * min(1, max(0, strength)))
        if not opacity:
            return
        left, top, width, height = bounds
        x, y = int(left * self.scale), int(top * self.scale)
        width = int((left + width) * self.scale) - x
        height = int((top + height) * self.scale) - y
        if self.damage_glow is None or self.damage_glow.get_size() != (width, height):
            self.damage_glow = self.pg.Surface((width, height), self.pg.SRCALPHA, 32)
            self.damage_glow.fill((0, 0, 0, 0))
            self.damage_glow_opacity = None
        if opacity != self.damage_glow_opacity:
            depth = min(round(62 * self.scale), min(width, height) // 2)
            # Write the final per-pixel alpha instead of mixing it with set_alpha().
            for inset in range(depth):
                falloff = 1 - inset / depth
                color = (248, round(26 + 35 * falloff), 48, round(opacity * falloff ** 2))
                ring = (inset, inset, width - 2 * inset, height - 2 * inset)
                self.pg.draw.rect(self.damage_glow, color, ring, 1)
            self.damage_glow_opacity = opacity
        depth = min(round(62 * self.scale), min(width, height) // 2)
        edges = (
            (0, 0, width, depth),
            (0, height - depth, width, depth),
            (0, depth, depth, height - 2 * depth),
            (width - depth, depth, depth, height - 2 * depth),
        )
        for left, top, edge_width, edge_height in edges:
            if edge_width and edge_height:
                self.screen.blit(self.damage_glow, (x + left, y + top),
                                 (left, top, edge_width, edge_height))

    def _rebuild_render_art(self):
        self.art = {}
        self.terrain_layers = {}
        self.range_art = {}
        self.range_scratch = None
        self.art_content_heights = {}
        self.flipped_sprite_art = {}
        self.boss_walk_art = {}
        self.defender_walk_art = {}
        self.boss_club_parts = None
        self.boss_club_art = {}
        for name, source in self.source_art.items():
            width, height = SPRITE_SIZES[name]
            target_width = round(width * self.scale)
            target_height = round(height * self.scale)
            source_width, source_height = source.get_size()
            fit_scale = min(
                target_width / source_width,
                target_height / source_height,
            )
            content_width = max(1, round(source_width * fit_scale))
            content_height = max(1, round(source_height * fit_scale))
            content = self.pg.transform.smoothscale(
                source, (content_width, content_height)
            )
            if name == 'milk_egg':
                content.fill(MILK_EGG_TINT, special_flags=self.pg.BLEND_RGB_MULT)
            frame = self.pg.Surface(
                (target_width, target_height), self.pg.SRCALPHA
            )
            frame.blit(
                content,
                ((target_width - content_width) // 2,
                 target_height - content_height),
            )
            self.art[name] = frame
            self.art_content_heights[name] = content_height / self.scale

    def display_scale(self):
        return self.display.get_width() / self.logical_size[0]

    def image(self, name, x, y):
        self.screen.blit(self.art[name], (int(x * self.scale), int(y * self.scale)))

    def effect_image(self, name, x, y, width, height, *, angle=0, opacity=1.0, flip_x=False):
        size = max(1, round(width * self.scale)), max(1, round(height * self.scale))
        source = self.pg.transform.flip(self.art[name], True, False) if flip_x else self.art[name]
        image = _effect_surface(self.pg, source, size, angle, round(opacity * 255))
        center = round(x * self.scale), round(y * self.scale)
        self.screen.blit(image, image.get_rect(center=center))

    def terrain_details(self, name, x, y):
        if name not in self.terrain_layers:
            if self.terrain_mask is None:
                day = self.source_art['field1']
                width, height = day.get_size()
                opacity = foreground_mask(self.pg.image.tobytes(day, 'RGB'), width, height)
                rgba = bytearray(b'\xff') * (4 * width * height)
                rgba[3::4] = opacity
                self.terrain_mask = self.pg.image.frombytes(bytes(rgba), (width, height), 'RGBA')
            layer = self.source_art[name].copy()
            layer.blit(self.terrain_mask, (0, 0), special_flags=self.pg.BLEND_RGBA_MULT)
            self.terrain_layers[name] = self.pg.transform.scale(layer, self.art[name].get_size())
        self.screen.blit(self.terrain_layers[name], (int(x * self.scale), int(y * self.scale)))

    def portrait(self, name, x, y, size):
        key = name, size
        if key not in self.portrait_cache:
            source = self.source_art[name]
            width, height = source.get_size()
            output_size = int(size * self.scale)
            fit_scale = min(output_size / width, output_size / height)
            content_size = (
                max(1, round(width * fit_scale)),
                max(1, round(height * fit_scale)),
            )
            content = self.pg.transform.smoothscale(source, content_size)
            frame = self.pg.Surface(
                (output_size, output_size), self.pg.SRCALPHA
            )
            frame.blit(
                content,
                ((output_size - content_size[0]) // 2,
                 (output_size - content_size[1]) // 2),
            )
            self.portrait_cache[key] = frame
        self.screen.blit(
            self.portrait_cache[key],
            (int(x * self.scale), int(y * self.scale)),
        )

    def sprite(self, name, x, foot_y, *, slot_owner=None, facing_right=False, flash=0):
        art = self.art[name]
        if facing_right:
            if name not in self.flipped_sprite_art:
                self.flipped_sprite_art[name] = self.pg.transform.flip(art, True, False)
            art = self.flipped_sprite_art[name]
        width, height = art.get_size()
        top = foot_y - height / self.scale
        position = int((x - width / self.scale / 2) * self.scale), int(top * self.scale)
        self._blit_actor(art, position, slot_owner, flash=flash)
        return foot_y - self.art_content_heights[name]

    def elite_sprite(self, name, x, foot_y, color, *, flash=0):
        art, outer = _elite_sprite(self.pg, self.art[name], color, self.scale)
        width, height = art.get_size()
        position = int(x * self.scale - width / 2), int(foot_y * self.scale) - height + outer
        self._blit_actor(art, position, flash=flash)
        return foot_y - self.art_content_heights[name]

    def ghost_sprite(self, name, x, foot_y, zoom):
        source = self.art if zoom == 1 or self.zoom_renderer is None else self.zoom_renderer.art
        size = tuple(max(1, round(length * self.scale * zoom)) for length in SPRITE_SIZES[name])
        ghost = _ghost_sprite(self.pg, source[name], size)
        position = int(x * self.scale - size[0] / 2), int(foot_y * self.scale - size[1])
        self.screen.blit(ghost, position)

    def _blit_actor(self, sprite, position, owner=None, *, flash=0):
        if flash:
            sprite = _hit_sprite(self.pg, sprite, flash)
        self.screen.blit(sprite, position)
        if self.slot_occluders is not None:
            self.slot_occluders.append((sprite, position, owner))

    def draw_occluding_rects(self, x, y, runs):
        scale = self.scale
        rects = []
        for dx, dy, width, height, color in runs:
            left, top = int((x + dx) * scale), int((y + dy) * scale)
            right, bottom = int((x + dx + width) * scale), int((y + dy + height) * scale)
            rects.append((self.pg.Rect(left, top, right - left, bottom - top), color))
        bounds = rects[0][0].unionall([rect for rect, _ in rects[1:]])
        art = self.pg.Surface(bounds.size, self.pg.SRCALPHA)
        for rect, color in rects:
            art.fill(color, rect.move(-bounds.left, -bounds.top))
        self._blit_actor(art, bounds.topleft)

    def defender_sprite_frame(self, x, foot_y, frame, facing_right, *, melee=False):
        name = 'defender_melee' if melee else 'defender'
        source = self.art[name]
        width, height = source.get_size()
        if melee:
            # The open palm faces right in the source, opposite the idle sprite.
            frame, facing_right = None, not facing_right
        key = name, frame, facing_right
        if key not in self.defender_walk_art:
            art = source
            if frame is not None:
                bounds = source.get_bounding_rect()
                art = self.pg.Surface((width, height + round(3 * self.scale)), self.pg.SRCALPHA)
                art.blit(source, (0, 0), (0, 0, width, defender_walk.hip_row(bounds)))
                for sx, sy, span, dx, dy, rows in defender_walk.leg_strips(bounds, frame, self.scale):
                    for offset in range(rows):
                        art.blit(source, (dx, dy + offset), (sx, sy, span, 1))
            if facing_right:
                art = self.pg.transform.flip(art, True, False)
            self.defender_walk_art[key] = art
        if frame is not None:
            foot_y -= defender_walk.bob(frame)
        art = self.defender_walk_art[key]
        position = int(x * self.scale - width / 2), int(foot_y * self.scale - height)
        return art, position, foot_y - self.art_content_heights[name]

    def defender_sprite(self, x, foot_y, frame, facing_right, *, melee=False, ghost=False):
        art, position, top = self.defender_sprite_frame(x, foot_y, frame, facing_right, melee=melee)
        if ghost:
            self.screen.blit(_ghost_sprite(self.pg, art, art.get_size()), position)
        else:
            self._blit_actor(art, position)
        return top

    def draw_zoomed_defender(self, art, x, y, zoom):
        """Composite the defender directly above screen-space digits."""
        display_scale = self.display_scale()
        size = tuple(max(1, round(length * zoom * display_scale)) for length in art.get_size())
        target_size = tuple(length * RENDER_SCALE for length in size)
        position = round(x * display_scale) * RENDER_SCALE, round(y * display_scale) * RENDER_SCALE
        self.screen.blit(self.pg.transform.scale(art, target_size), position)

    def boss_sprite(self, x, foot_y, frame, facing_right, club_angle: float | None = None, *, flash=0):
        if club_angle is not None:
            self._swinging_boss(x, foot_y, facing_right, club_angle, flash)
            return foot_y - self.art_content_heights['boss']
        source = self.art['boss']
        width, height = source.get_size()
        key = frame, facing_right
        if key not in self.boss_walk_art:
            art = source
            if frame is not None:
                bounds = source.get_bounding_rect()
                art = self.pg.Surface((width, height + round(3 * self.scale)), self.pg.SRCALPHA)
                art.blit(source, (0, 0), (0, 0, width, hip_row(bounds)))
                for sx, sy, span, dx, dy, rows in leg_strips(bounds, frame, self.scale):
                    for offset in range(rows):
                        art.blit(source, (dx, dy + offset), (sx, sy, span, 1))
            if facing_right:
                art = self.pg.transform.flip(art, True, False)
            self.boss_walk_art[key] = art
        sway, lift = motion(frame) if frame is not None else (0, 0)
        x += -sway if facing_right else sway
        foot_y -= lift
        self._blit_actor(self.boss_walk_art[key], (
            int(x * self.scale - width / 2), int(foot_y * self.scale - height),
        ), flash=flash)
        return foot_y - self.art_content_heights['boss']

    def _swinging_boss(self, x, foot_y, facing_right, angle, flash):
        source = self.art['boss']
        width, height = source.get_size()
        if self.boss_club_parts is None:
            cut = split_club(source.get_bounding_rect())
            left, top, club_width, club_height = cut.bounds
            body = source.copy()
            club = self.pg.Surface((club_width, club_height), self.pg.SRCALPHA)
            for row, right in enumerate(cut.row_ends):
                region = (left, top + row, right - left, 1)
                club.blit(source, (0, row), region)
                body.fill((0, 0, 0, 0), region)
            self.boss_club_parts = cut, club, (body, self.pg.transform.flip(body, True, False))

        cut, club, bodies = self.boss_club_parts
        angle = snap_angle(angle)
        key = angle, facing_right
        if key not in self.boss_club_art:
            art = self.pg.transform.rotate(club, angle)
            dx, dy = club_position(cut, angle, *art.get_size())
            if facing_right:
                art = self.pg.transform.flip(art, True, False)
                dx = width - dx - art.get_width()
            self.boss_club_art[key] = art, dx, dy
        art, dx, dy = self.boss_club_art[key]
        left = int(x * self.scale - width / 2)
        top = int(foot_y * self.scale - height)
        self._blit_actor(bodies[int(facing_right)], (left, top), flash=flash)
        self._blit_actor(art, (left + dx, top + dy), flash=flash)

    def rect(self, x, y, width, height, color, outline=None, line_width=1):
        scale = self.scale
        left, top = int(x * scale), int(y * scale)
        bounds = self.pg.Rect(left, top, int((x + width) * scale) - left,
                              int((y + height) * scale) - top)
        self.pg.draw.rect(self.screen, color, bounds)
        if outline:
            self.pg.draw.rect(
                self.screen, outline, bounds,
                max(1, round(line_width * self.scale)),
            )

    def draw_pixel_frame(self, bounds, fill, edge, ink, highlight, step, rim):
        """Build each side of the frame on the same pixel grid."""
        quantum = RENDER_SCALE if self.display is not None else 1
        scale = self.scale / quantum
        x, y, width, height = bounds
        w, h = round(width * scale), round(height * scale)
        left = round((x + width / 2) * scale - w / 2)
        top = round((y + height / 2) * scale - h / 2)
        corner = max(1, round(step * scale))
        edge_inset = max(1, round(scale))
        face_inset = max(edge_inset + 1, round((rim + 1) * scale))

        def paint(color, x, y, w, h):
            # Clip the rectangle without shifting its origin as it enters the screen.
            self.pg.draw.rect(self.screen, color, (x * quantum, y * quantum, w * quantum, h * quantum))

        def box(color, inset):
            width, height = w - 2 * inset, h - 2 * inset
            if min(width, height) <= 0:
                return
            cut = min(corner, (min(width, height) - 1) // 2)
            x, y = left + inset, top + inset
            paint(color, x + cut, y, width - 2 * cut, height)
            paint(color, x, y + cut, width, height - 2 * cut)

        box(ink, 0)
        box(edge, edge_inset)
        box(fill, face_inset)
        bevel_width = w - 2 * (face_inset + corner)
        face_height = h - 2 * face_inset
        if bevel_width > 0 and face_height >= 2:
            bevel = min(edge_inset, face_height // 2)
            x = left + face_inset + corner
            paint(highlight, x, top + face_inset, bevel_width, bevel)
            paint(ink, x, top + h - face_inset - bevel, bevel_width, bevel)

    def draw_cached_slot(self, x, y, style, paint):
        """Rasterize the frame and lock together before clipping the slot."""
        key = self.scale, style
        tile = self.slot_tiles.get(key)
        if tile is None:
            size = round(48 * self.scale)
            tile = self.pg.Surface((size, size), self.pg.SRCALPHA)
            painter = copy(self)
            painter.screen, painter.display = tile, None
            paint(painter, 24, 24, *style)
            if len(self.slot_tiles) >= 24:
                del self.slot_tiles[next(iter(self.slot_tiles))]
            self.slot_tiles[key] = tile
        half = tile.get_width() / 2
        self.screen.blit(tile, (round(x * self.scale - half), round(y * self.scale - half)))

    def translucent_rect(self, x, y, width, height, color, opacity):
        size = max(1, round(width * self.scale)), max(1, round(height * self.scale))
        overlay = self.pg.Surface(size, self.pg.SRCALPHA)
        rgb = self.pg.Color(color)
        overlay.fill((rgb.r, rgb.g, rgb.b, opacity))
        self.screen.blit(overlay, (int(x * self.scale), int(y * self.scale)))

    def circle(self, x, y, radius, color, outline=None, width=1):
        center = int(x * self.scale), int(y * self.scale)
        if color:
            self.pg.draw.circle(self.screen, color, center, int(radius * self.scale))
        if outline:
            self.pg.draw.circle(self.screen, outline, center, int(radius * self.scale),
                                max(1, round(width * self.scale)))

    def signal_wave(self, x, y, reach, progress, *, shockwave=False):
        clip = self.screen.get_clip()
        viewport = tuple(round(n / self.scale) for n in clip)
        frame = signal_frame(x, y, reach, progress, viewport, shockwave=shockwave)
        if frame is None:
            return
        layer, position = frame
        self.pixel_effect(layer, *position, *layer.get_size())

    def pixel_effect(self, layer, x, y, width, height):
        size = round(width * self.scale), round(height * self.scale)
        self.screen.blit(self.pg.transform.scale(layer, size),
                         (round(x * self.scale), round(y * self.scale)))

    def range_indicator(self, x, y, radius, color):
        radius = round(radius * self.scale)
        if radius <= 0:
            return
        cx, cy = round(x * self.scale), round(y * self.scale)
        diameter = 2 * radius + 1
        clip = self.screen.get_clip()
        x0, y0 = max(clip.left, cx - radius), max(clip.top, cy - radius)
        x1, y1 = min(clip.right, cx + radius + 1), min(clip.bottom, cy + radius + 1)
        if x1 <= x0 or y1 <= y0:
            return
        feather = round(RANGE_FEATHER * self.scale)
        rgb = tuple(self.pg.Color(color))[:3]
        if radius <= 1000:
            x0, y0 = cx - radius, cy - radius
            size = diameter, diameter
        else:
            size = x1 - x0, y1 - y0
        crop = x0 - cx, y0 - cy, *size
        output_size = size
        if size[0] * size[1] > PYGAME_RANGE_CACHE_PIXELS // 2:
            # Fit both previews in the cache even with the enlarged window.
            size = tuple((length + 1) // 2 for length in size)
            crop = round(crop[0] / 2), round(crop[1] / 2), *size
            radius, feather = round(radius / 2), round(feather / 2)
        key = radius, feather, rgb, crop
        area = size[0] * size[1]
        cached = self.range_art.pop(key, None)
        if cached is not None:
            self.range_art[key] = cached
            overlay = cached[0]
        else:
            overlay = self.pg.Surface(size, self.pg.SRCALPHA)
            self._paint_range(overlay, radius, feather, rgb, crop)
            _cache_range(self.range_art, key, overlay, area, PYGAME_RANGE_CACHE_PIXELS)
        if size != output_size:
            if self.range_scratch is None or self.range_scratch.get_size() != output_size:
                self.range_scratch = self.pg.Surface(output_size, self.pg.SRCALPHA)
            overlay = self.pg.transform.scale(overlay, output_size, self.range_scratch)
        self.screen.blit(overlay, (x0, y0))

    def _paint_range(self, overlay, radius, feather, color, crop):
        left, top, width, height = crop
        far_x = max(abs(left), abs(left + width - 1))
        far_y = max(abs(top), abs(top + height - 1))
        layers = _range_layers(radius, feather)
        if far_x ** 2 + far_y ** 2 <= layers[-1][0] ** 2:
            overlay.fill((*color, layers[-1][1]))
        elif radius < 10_000:
            for layer, opacity in layers:
                self.pg.draw.circle(overlay, (*color, opacity), (-left, -top), layer)
        else:
            for x, y, span, opacity in _range_spans(crop, layers):
                overlay.fill((*color, opacity), (x, y, span, 1))

    def line(self, start, end, color, width=1):
        start = (int(start[0] * self.scale), int(start[1] * self.scale))
        end = (int(end[0] * self.scale), int(end[1] * self.scale))
        self.pg.draw.line(
            self.screen, color, start, end, max(1, round(width * self.scale))
        )

    def polygon(self, points, color, outline=None, *, occludes_numbers=False):
        points = [(int(x * self.scale), int(y * self.scale)) for x, y in points]
        if occludes_numbers and self.slot_occluders is not None:
            left, top = min(x for x, _ in points), min(y for _, y in points)
            width = max(x for x, _ in points) - left + 1
            height = max(y for _, y in points) - top + 1
            target = self.pg.Surface((width, height), self.pg.SRCALPHA)
            points = [(x - left, y - top) for x, y in points]
        else:
            target = self.screen
        self.pg.draw.polygon(target, color, points)
        if outline:
            self.pg.draw.polygon(
                target, outline, points, max(1, round(self.scale))
            )
        if target is not self.screen:
            self._blit_actor(target, (left, top))

    def text(self, x, y, value, size, color, anchor, latin_scale=1.0, *, regular_digits=False):
        if not regular_digits and re.search(r'\d', value):
            self._mixed_numeric_text(x, y, value, size, color, anchor, latin_scale)
            return
        surface = self._regular_surface(value, size, color, latin_scale)
        box = surface.get_rect()
        setattr(
            box,
            {'w': 'midleft', 'e': 'midright', 'center': 'center'}[anchor],
            (int(x * self.scale), int(y * self.scale))
        )
        self.screen.blit(surface, box)

    def text_width(self, value, size, latin_scale=1.0):
        return sum(self._regular_font(size * (latin_scale if family == 'latin' else 1), family)
                   .size(part)[0] + (family == 'cjk')
                   for family, part in split_font_runs(value)) / self.scale

    def _regular_font(self, size, family):
        pixel_size = max(1, round(size * self.scale))
        key = pixel_size, family
        if key not in self.fonts:
            self.fonts[key] = self.pg.font.Font(self.font_files[family], pixel_size)
            self.fonts[key].set_bold(family == 'latin')
        return self.fonts[key]

    def _regular_surface(self, value, size, color, latin_scale=1.0):
        runs = split_font_runs(value)
        rendered = []
        for family, part in runs:
            font_size = size * latin_scale if family == 'latin' else size
            font = self._regular_font(font_size, family)
            glyph = (_solid_medium_glyph(self.pg, font, part, color)
                     if family == 'cjk' else font.render(part, False, color))
            rendered.append((font, glyph))
        ascent = max((font.get_ascent() for font, _ in rendered), default=0)
        descent = max((font.get_descent() for font, _ in rendered), default=0)
        surface = self.pg.Surface((max(1, sum(glyph.get_width() for _, glyph in rendered)),
                                   max(1, ascent - descent)), self.pg.SRCALPHA)
        cursor = 0
        for font, glyph in rendered:
            surface.blit(glyph, (cursor, ascent - font.get_ascent()))
            cursor += glyph.get_width()
        return surface

    def _mixed_numeric_text(self, x, y, value, size, color, anchor, latin_scale):
        pixel_size = max(1, round(size * self.scale))
        latin_letters = ''.join(
            character for character in value
            if not character.isdigit() and character.isalpha()
            and east_asian_width(character) not in {'W', 'F'}
        )
        cjk_letters = ''.join(
            character for character in value
            if not character.isdigit() and character.isalpha()
            and east_asian_width(character) in {'W', 'F'}
        )
        reference_text = latin_letters or cjk_letters or '0123456789'
        reference_family = 'latin' if latin_letters else 'cjk'
        reference_size = size * latin_scale if latin_letters else size
        regular_font = self._regular_font(reference_size, reference_family)
        target_height = regular_font.render(
            reference_text, False, color
        ).get_bounding_rect().height
        font_key = (pixel_size, target_height)
        if font_key not in self.number_fonts:
            reference = _bold_pixel_font(self.pg, self.damage_font_file, pixel_size)
            reference_height = max(1, reference.render(
                '0123456789', False, color
            ).get_bounding_rect().height)
            estimate = max(1, round(pixel_size * target_height / reference_height))
            candidates = range(max(1, estimate - 3), estimate + 4)
            self.number_fonts[font_key] = min(
                (_bold_pixel_font(self.pg, self.damage_font_file, candidate)
                 for candidate in candidates),
                key=lambda font: abs(font.render(
                    '0123456789', False, color
                ).get_bounding_rect().height - target_height),
            )
        digit_font = self.number_fonts[font_key]
        tracking = max(1, round(pixel_size * 0.18))
        if font_key not in self.number_cell_widths:
            digit_ink_width = max(
                digit_font.render(str(digit), False, color).get_bounding_rect().width
                for digit in range(10)
            )
            dot_ink_width = digit_font.render('.', False, color).get_bounding_rect().width
            self.number_cell_widths[font_key] = (
                digit_ink_width + tracking,
                max(regular_font.size('.')[0], dot_ink_width + tracking),
            )
        digit_cell_width, dot_cell_width = self.number_cell_widths[font_key]
        pieces = []
        for part in re.split(r'(\d+(?:\.\d+)*)', value):
            if not part:
                continue
            if re.fullmatch(r'\d+(?:\.\d+)*', part):
                for character in part:
                    full_glyph = centered_pixel_glyphs(
                        self.pg, digit_font, character, color
                    )
                    ink = full_glyph.get_bounding_rect()
                    surface = self.pg.Surface(ink.size, self.pg.SRCALPHA)
                    surface.blit(full_glyph, (-ink.left, -ink.top))
                    cell_width = dot_cell_width if character == '.' else digit_cell_width
                    pieces.append((surface, cell_width, True))
            else:
                for family, run in split_font_runs(part):
                    font_size = size * latin_scale if family == 'latin' else size
                    font = self._regular_font(font_size, family)
                    surface = (
                        _solid_medium_glyph(self.pg, font, run, color)
                        if family == 'cjk' else font.render(run, False, color)
                    )
                    pieces.append((surface, surface.get_width(), False))

        total_width = sum(cell_width for _, cell_width, _ in pieces)
        if anchor == 'center' and value.isdecimal():
            first, first_width, _ = pieces[0]
            last, last_width, _ = pieces[-1]
            ink_left = (first_width - first.get_width()) // 2
            ink_right = total_width - last_width + (last_width - last.get_width()) // 2
            ink_right += last.get_width()
            left = round(x * self.scale - (ink_left + ink_right) / 2)
            ink_height = max(piece.get_height() for piece, _, _ in pieces)
            baseline = round(y * self.scale + ink_height / 2)
            for piece, cell_width, _ in pieces:
                self.screen.blit(
                    piece, (left + (cell_width - piece.get_width()) // 2,
                            baseline - piece.get_height()),
                )
                left += cell_width
            return
        left = int(x * self.scale)
        if anchor == 'e':
            left -= total_width
        elif anchor == 'center':
            left -= total_width // 2
        reference = self._regular_surface(value, size, color, latin_scale)
        reference_rect = reference.get_rect(center=(int(x * self.scale), int(y * self.scale)))
        ground_y = reference_rect.top + reference.get_bounding_rect().bottom
        for piece, cell_width, pixel_glyph in pieces:
            ink = piece.get_bounding_rect()
            top = ground_y - ink.bottom if ink.height else reference_rect.top
            draw_left = left + (cell_width - piece.get_width()) // 2 if pixel_glyph else left
            self.screen.blit(piece, (draw_left, top))
            left += cell_width

    def damage_text(self, x, y, value, size, color, outline):
        pixel_size = max(1, round(size * self.scale))
        if pixel_size not in self.damage_fonts:
            self.damage_fonts[pixel_size] = _bold_pixel_font(
                self.pg,
                self.damage_font_file, pixel_size
            )
        font = self.damage_fonts[pixel_size]
        edge = max(1, round(self.scale))
        border = _damage_outline(self.pg, font, value, edge, outline)
        rect = border.get_rect(center=(round(x * self.scale), round(y * self.scale)))
        self.screen.blit(border, rect)
        self.screen.blit(_damage_glyph(font, value, color), (rect.x + edge, rect.y + edge))


class TkCanvas:
    def __init__(self, canvas, families):
        from tkinter import PhotoImage

        self.canvas = canvas
        self._title_photo = None
        self.art = {}
        self._damage_images = []
        self.range_art = {}
        self.range_frame_images = []
        self._damage_fonts = {}
        self._damage_glyphs = {}
        self._number_glyph_fonts = {}
        self._number_cell_widths = {}
        self._regular_fonts = {}
        self._number_glyphs = {}
        self._text_images = {}
        self.effect_sources = {}
        self.effect_frame_images = []
        for name, path in ARTWORK_FILES.items():
            art = PhotoImage(master=canvas, file=str(path))
            size = SPRITE_SIZES[name]
            if name in SPRITE_SOURCE_BOXES:
                art = self._fit_cropped_photo(art, SPRITE_SOURCE_BOXES[name], size)
            elif (art.width(), art.height()) != size:
                art = self._resize_photo(art, *size)
            if name == 'milk_egg':
                for y in range(art.height()):
                    for x in range(art.width()):
                        if not art.transparency_get(x, y):
                            rgb = tuple(c * tint // 255 for c, tint in zip(art.get(x, y), MILK_EGG_TINT))
                            art.put('#%02x%02x%02x' % rgb, (x, y))
            self.art[name] = art
        self.portrait_cache = {}
        self.ghost_art = {}
        self.terrain_layers = {}
        self.terrain_mask = None
        self.flipped_sprite_art = {}
        self.boss_walk_art = {}
        self.defender_walk_art = {}
        self.boss_bounds = None
        self.boss_club_parts = None
        self.boss_club_art = {}
        self.chinese = True  # Chinese glyphs come from the bundled Unifont T font.

    def clear(self, color):
        self.canvas.delete('all')
        self._damage_images.clear()
        self.range_frame_images.clear()
        self.effect_frame_images.clear()
        self.canvas.configure(background=color)

    def shake_field(self, bounds, dx, dy):
        # Called before the HUD or any other controls have been drawn.
        self.canvas.move('all', dx, dy)

    def world_clip(self, bounds):
        # Interface covers the area outside the viewport before drawing the HUD.
        return nullcontext()

    def damage_vignette(self, bounds, strength):
        # Stippled bands approximate the translucent falloff on Tk's canvas.
        stipples = ('gray12', 'gray25', 'gray50', 'gray75')
        left, top, width, height = bounds
        depth = min(62, min(width, height) // 2)
        for inset in range(1, depth, 2):
            opacity = strength * (1 - inset / depth) ** 2
            level = round(4 * opacity)
            if level:
                self.canvas.create_rectangle(
                    left + inset, top + inset,
                    left + width - inset - 1, top + height - inset - 1,
                    outline='#f43836', width=2, outlinestipple=stipples[level - 1],
                )

    def image(self, name, x, y):
        self.canvas.create_image(x, y, image=self.art[name], anchor='nw')

    def title_background(self):
        import pygame
        from tkinter import PhotoImage

        if self._title_photo is None:
            frame = _title_frame((WIDTH, HEIGHT))
            data = f'P6\n{WIDTH} {HEIGHT}\n255\n'.encode() + pygame.image.tobytes(frame, 'RGB')
            self._title_photo = PhotoImage(master=self.canvas, data=data, format='PPM')
        self.canvas.create_image(0, 0, image=self._title_photo, anchor='nw')

    def effect_image(self, name, x, y, width, height, *, angle=0, opacity=1.0, flip_x=False):
        size = max(4, round(width / 4) * 4), max(4, round(height / 4) * 4)
        heading = (round(angle / 5) * 5) % 360
        alpha = min(255, round(opacity * 16) * 16)
        if alpha == 0:
            return
        image = self._effect_photo(name, size, heading, alpha, flip_x)
        self.effect_frame_images.append(image)
        self.canvas.create_image(x, y, image=image)

    @lru_cache(maxsize=128)
    def _effect_photo(self, name, size, angle, opacity, flip_x):
        from tkinter import PhotoImage

        try:
            import pygame
        except ImportError:
            # Keep the texture visible if only Tk's native PNG reader is available.
            source = self.art[name]
            step = 2 if size[0] < source.width() * 0.65 else 1
            horizontal = -step if (90 < angle < 270) != flip_x else step
            return source.subsample(horizontal, step)
        if name not in self.effect_sources:
            original = pygame.image.load(str(ARTWORK_FILES[name]))
            cropped = PygameCanvas._trim_transparent(original, SPRITE_CROP_ALPHA.get(name, 1))
            self.effect_sources[name] = pygame.transform.smoothscale(cropped, SPRITE_SIZES[name])
        source = self.effect_sources[name]
        if flip_x:
            source = pygame.transform.flip(source, True, False)
        image = _effect_surface(pygame, source, size, angle, 255)
        if opacity < 255:
            image.fill((255, 255, 255, opacity), special_flags=pygame.BLEND_RGBA_MULT)
        with BytesIO() as data:
            pygame.image.save(image, data, 'effect.png')
            return PhotoImage(master=self.canvas, data=data.getvalue(), format='png')

    def terrain_details(self, name, x, y):
        if name not in self.terrain_layers:
            source = self.art[name]
            width, height = source.width(), source.height()
            if self.terrain_mask is None:
                day = self.art['field1']
                rgb = bytes(value for py in range(height) for px in range(width)
                            for value in day.get(px, py))
                self.terrain_mask = foreground_mask(rgb, width, height)
            art = self._new_photo(width, height)
            for row in range(height):
                offset = row * width
                stop = offset + width
                start = self.terrain_mask.find(b'\xff', offset, stop)
                while start != -1:
                    end = self.terrain_mask.find(b'\x00', start, stop)
                    end = stop if end == -1 else end
                    art.tk.call(str(art), 'copy', str(source), '-from',
                                start - offset, row, end - offset, row + 1,
                                '-to', start - offset, row)
                    start = self.terrain_mask.find(b'\xff', end, stop)
            self.terrain_layers[name] = art
        self.canvas.create_image(x, y, image=self.terrain_layers[name], anchor='nw')

    def _fit_cropped_photo(self, source, box, size):
        width, height = size
        left, top, right, bottom = box
        cropped = self._new_photo(right - left, bottom - top)
        cropped.tk.call(str(cropped), 'copy', str(source), '-from', *box, '-to', 0, 0)
        factor = max((cropped.width() + width - 1) // width,
                     (cropped.height() + height - 1) // height)
        scaled = cropped.subsample(factor)
        frame = self._new_photo(width, height)
        frame.tk.call(str(frame), 'copy', str(scaled), '-to',
                      (width - scaled.width()) // 2, height - scaled.height())
        return frame

    def _resize_photo(self, source, width, height):
        from tkinter import PhotoImage

        source_width, source_height = source.width(), source.height()
        if source_width >= width and source_height >= height:
            factor = max(1, min(source_width // width, source_height // height))
            scaled = source.subsample(factor)
        else:
            factor = max((width + source_width - 1) // source_width,
                         (height + source_height - 1) // source_height)
            scaled = source.zoom(factor)
        scaled_width, scaled_height = scaled.width(), scaled.height()
        left, top = (scaled_width - width) // 2, (scaled_height - height) // 2
        resized = PhotoImage(master=self.canvas, width=width, height=height)
        resized.tk.call(str(resized), 'copy', str(scaled), '-from', left, top,
                        left + width, top + height, '-to', 0, 0)
        return resized

    def portrait(self, name, x, y, size):
        key = name, size
        if key not in self.portrait_cache:
            source = self.art[name]
            width, height = source.width(), source.height()
            if width <= size and height <= size:
                factor = max(1, min(size // width, size // height))
                scaled = source.zoom(factor)
            else:
                factor = max(1, (width + size - 1) // size,
                             (height + size - 1) // size)
                scaled = source.subsample(factor)
            frame = self._new_photo(size, size)
            left = (size - scaled.width()) // 2
            top = (size - scaled.height()) // 2
            frame.tk.call(str(frame), 'copy', str(scaled), '-to', left, top)
            self.portrait_cache[key] = frame
        self.canvas.create_image(
            x, y, image=self.portrait_cache[key], anchor='nw'
        )

    def _new_photo(self, width, height):
        from tkinter import PhotoImage
        return PhotoImage(master=self.canvas, width=width, height=height)

    @lru_cache(maxsize=64)
    def _hit_photo(self, art, flash):
        import pygame
        from tkinter import PhotoImage

        pixels = art.tk.call(str(art), 'data', '-format', 'png')
        frame = pygame.image.load(BytesIO(pixels), 'sprite.png')
        with BytesIO() as data:
            pygame.image.save(_hit_sprite(pygame, frame, flash), data, 'hit.png')
            return PhotoImage(master=self.canvas, data=data.getvalue(), format='png')

    def _draw_actor(self, art, x, y, flash):
        if flash:
            art = self._hit_photo(art, flash)
        self.canvas.create_image(x, y, image=art, anchor='nw')

    def sprite(self, name, x, foot_y, *, slot_owner=None, facing_right=False, flash=0):
        art = self.art[name]
        if facing_right:
            if name not in self.flipped_sprite_art:
                self.flipped_sprite_art[name] = art.subsample(-1, 1)
            art = self.flipped_sprite_art[name]
        top = foot_y - art.height()
        self._draw_actor(art, x - art.width() / 2, top, flash)
        return top

    def elite_sprite(self, name, x, foot_y, color, *, flash=0):
        return self.sprite(name, x, foot_y, flash=flash)

    def _ghost_photo(self, key, source):
        if key not in self.ghost_art:
            art = source.copy()
            for py in range(art.height()):
                for px in range(py % 2, art.width(), 2):
                    art.transparency_set(px, py, True)
            self.ghost_art[key] = art
        return self.ghost_art[key]

    def ghost_sprite(self, name, x, foot_y, zoom):
        ghost = self._ghost_photo(name, self.art[name])
        self.canvas.create_image(x - ghost.width() / 2, foot_y - ghost.height(),
                                 image=ghost, anchor='nw')

    def defender_sprite(self, x, foot_y, frame, facing_right, *, melee=False, ghost=False):
        if melee and ghost:
            art = self.art['defender_melee']
            if not facing_right:
                art = art.subsample(-1, 1)
            art = self._ghost_photo(('melee', facing_right), art)
            self.canvas.create_image(x - art.width() / 2, foot_y - art.height(), image=art, anchor='nw')
            return foot_y - art.height()
        if melee:
            return self.sprite('defender_melee', x, foot_y, facing_right=not facing_right)
        source = self.art['defender']
        width, height = source.width(), source.height()
        key = frame, facing_right
        if key not in self.defender_walk_art:
            art = source
            if frame is not None:
                bounds = (0, 0, width, height)
                art = self._new_photo(width, height + 3)
                art.tk.call(str(art), 'copy', str(source), '-from',
                            0, 0, width, defender_walk.hip_row(bounds))
                for sx, sy, span, dx, dy, rows in defender_walk.leg_strips(bounds, frame, 1):
                    for offset in range(rows):
                        art.tk.call(str(art), 'copy', str(source),
                                    '-from', sx, sy, sx + span, sy + 1, '-to', dx, dy + offset)
            if facing_right:
                art = art.subsample(-1, 1)
            self.defender_walk_art[key] = art
        top = foot_y - height - (defender_walk.bob(frame) if frame is not None else 0)
        art = self.defender_walk_art[key]
        if ghost:
            art = self._ghost_photo(key, art)
        self.canvas.create_image(x - width / 2, top, image=art, anchor='nw')
        return top

    def _boss_content_bounds(self, source):
        if self.boss_bounds is None:
            width, height = source.width(), source.height()
            left, top, right, bottom = width, height, 0, 0
            for y in range(height):
                for x in range(width):
                    if not source.transparency_get(x, y):
                        left, top = min(left, x), min(top, y)
                        right, bottom = max(right, x + 1), max(bottom, y + 1)
            self.boss_bounds = (left, top, right - left, bottom - top)
        return self.boss_bounds

    def boss_sprite(self, x, foot_y, frame, facing_right, club_angle: float | None = None, *, flash=0):
        if club_angle is not None:
            return self._swinging_boss(x, foot_y, facing_right, club_angle, flash)
        source = self.art['boss']
        width, height = source.width(), source.height()
        key = frame, facing_right
        if key not in self.boss_walk_art:
            art = source
            if frame is not None:
                bounds = self._boss_content_bounds(source)
                art = self._new_photo(width, height + 3)
                art.tk.call(str(art), 'copy', str(source),
                            '-from', 0, 0, width, hip_row(bounds), '-to', 0, 0)
                for sx, sy, span, dx, dy, rows in leg_strips(bounds, frame, 1):
                    for offset in range(rows):
                        art.tk.call(str(art), 'copy', str(source),
                                    '-from', sx, sy, sx + span, sy + 1,
                                    '-to', dx, dy + offset)
            if facing_right:
                art = art.subsample(-1, 1)
            self.boss_walk_art[key] = art
        sway, lift = motion(frame) if frame is not None else (0, 0)
        x += -sway if facing_right else sway
        top = foot_y - lift - height
        self._draw_actor(self.boss_walk_art[key], x - width / 2, top, flash)
        return top

    def _swinging_boss(self, x, foot_y, facing_right, angle, flash):
        source = self.art['boss']
        width, height = source.width(), source.height()
        if self.boss_club_parts is None:
            cut = split_club(self._boss_content_bounds(source))
            left, top, club_width, club_height = cut.bounds
            body = self._new_photo(width, height)
            body.tk.call(str(body), 'copy', str(source), '-from',
                         0, 0, width, top, '-to', 0, 0)
            bottom = top + club_height
            body.tk.call(str(body), 'copy', str(source), '-from',
                         0, bottom, width, height, '-to', 0, bottom)
            pixels = []
            for row, right in enumerate(cut.row_ends):
                source_y = top + row
                body.tk.call(str(body), 'copy', str(source), '-from',
                             right, source_y, width, source_y + 1, '-to', right, source_y)
                colors = [
                    None if source.transparency_get(column, source_y)
                    else '#%02x%02x%02x' % source.get(column, source_y)
                    for column in range(left, right)
                ]
                pixels.append(colors + [None] * (club_width - len(colors)))
            self.boss_club_parts = cut, pixels, (body, body.subsample(-1, 1))

        cut, pixels, bodies = self.boss_club_parts
        angle = snap_angle(angle)
        key = angle, facing_right
        if key not in self.boss_club_art:
            rows = list(rotate_pixels(pixels, angle))
            art = self._new_photo(len(rows[0]), len(rows))
            for row_y, row in enumerate(rows):
                start = 0
                for visible, run in groupby(row, key=lambda color: color is not None):
                    colors = list(run)
                    if visible:
                        art.put('{' + ' '.join(colors) + '}', to=(start, row_y))
                    start += len(colors)
            dx, dy = club_position(cut, angle, art.width(), art.height())
            if facing_right:
                art = art.subsample(-1, 1)
                dx = width - dx - art.width()
            self.boss_club_art[key] = art, dx, dy
        art, dx, dy = self.boss_club_art[key]
        left, top = x - width / 2, foot_y - height
        self._draw_actor(bodies[int(facing_right)], left, top, flash)
        self._draw_actor(art, left + dx, top + dy, flash)
        return top

    def rect(self, x, y, width, height, color, outline=None, line_width=1):
        self.canvas.create_rectangle(x, y, x + width, y + height, fill=color, outline=outline or '', width=line_width)

    def translucent_rect(self, x, y, width, height, color, opacity):
        stipples = ('gray12', 'gray25', 'gray50', 'gray75')
        level = min(len(stipples) - 1, opacity // 55)
        self.canvas.create_rectangle(x, y, x + width, y + height, fill=color,
                                     outline='', stipple=stipples[level])

    def circle(self, x, y, radius, color, outline=None, width=1):
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=color or '',
                                outline=outline or '', width=width)

    def signal_wave(self, x, y, reach, progress, *, shockwave=False):
        frame = signal_frame(x, y, reach, progress, (0, 0, WIDTH, HEIGHT), shockwave=shockwave)
        if frame is None:
            return
        layer, position = frame
        self.pixel_effect(layer, *position, *layer.get_size())

    def pixel_effect(self, layer, x, y, width, height):
        import pygame
        from tkinter import PhotoImage

        if layer.get_size() != (width, height):
            layer = pygame.transform.scale(layer, (round(width), round(height)))
        with BytesIO() as data:
            pygame.image.save(layer, data, 'effect.png')
            image = PhotoImage(master=self.canvas, data=data.getvalue(), format='png')
        self.effect_frame_images.append(image)
        self.canvas.create_image(x, y, image=image, anchor='nw')

    def range_indicator(self, x, y, radius, color):
        from tkinter import PhotoImage

        radius = round(radius)
        if radius <= 0:
            return
        cx, cy = round(x), round(y)
        if radius <= 600:
            diameter = 2 * radius + 1
            crop = (-radius, -radius, diameter, diameter)
        else:
            left, top = max(0, cx - radius), max(0, cy - radius)
            right = min(WIDTH, cx + radius + 1)
            bottom = min(HEIGHT, cy + radius + 1)
            if right <= left or bottom <= top:
                return
            crop = left - cx, top - cy, right - left, bottom - top
        key = radius, crop, color
        cached = self.range_art.pop(key, None)
        if cached is None:
            png = _range_png(crop, _range_layers(radius, RANGE_FEATHER), bytes.fromhex(color[1:]))
            art = PhotoImage(master=self.canvas, data=png, format='png')
            _cache_range(self.range_art, key, art, crop[2] * crop[3])
        else:
            self.range_art[key] = cached
            art = cached[0]
        self.range_frame_images.append(art)
        self.canvas.create_image(cx + crop[0], cy + crop[1], image=art, anchor='nw')

    def line(self, start, end, color, width=1):
        self.canvas.create_line(*start, *end, fill=color, width=width)

    def polygon(self, points, color, outline=None, *, occludes_numbers=False):
        coords = [coord for point in points for coord in point]
        self.canvas.create_polygon(*coords, fill=color, outline=outline or '')

    def text(self, x, y, value, size, color, anchor, latin_scale=1.0, *, regular_digits=False):
        if not regular_digits and re.search(r'\d', value):
            self._mixed_numeric_text(x, y, value, size, color, anchor, latin_scale)
            return
        import pygame

        pygame.font.init()
        key = (value, size, color, latin_scale)
        if key not in self._text_images:
            surface = self._regular_surface(pygame, value, size, color, latin_scale)
            self._text_images[key] = self._photo_from_surface(surface)
        self.canvas.create_image(
            x, y, image=self._text_images[key],
            anchor={'w': 'w', 'e': 'e', 'center': 'center'}[anchor],
        )

    def text_width(self, value, size, latin_scale=1.0):
        import pygame

        return sum(self._regular_font(pygame, size * (latin_scale if family == 'latin' else 1), family)
                   .size(part)[0] + (family == 'cjk')
                   for family, part in split_font_runs(value))

    def _regular_font(self, pygame, size, family):
        pixel_size = max(1, round(size))
        key = (pixel_size, family)
        if key not in self._regular_fonts:
            pygame.font.init()
            filename = ('unifont_t-18.0.02.otf' if family == 'cjk'
                        else 'unifont-18.0.02.otf')
            self._regular_fonts[key] = pygame.font.Font(
                str(ASSET_DIR / 'fonts' / filename), pixel_size
            )
            self._regular_fonts[key].set_bold(family == 'latin')
        return self._regular_fonts[key]

    def _regular_surface(self, pygame, value, size, color, latin_scale=1.0):
        rendered = []
        for family, part in split_font_runs(value):
            font_size = size * latin_scale if family == 'latin' else size
            font = self._regular_font(pygame, font_size, family)
            glyph = (
                _solid_medium_glyph(pygame, font, part, color)
                if family == 'cjk' else font.render(part, False, color)
            )
            rendered.append((font, glyph))
        ascent = max((font.get_ascent() for font, _ in rendered), default=0)
        descent = max((font.get_descent() for font, _ in rendered), default=0)
        surface = pygame.Surface(
            (max(1, sum(glyph.get_width() for _, glyph in rendered)),
             max(1, ascent - descent)), pygame.SRCALPHA
        )
        cursor = 0
        for font, glyph in rendered:
            surface.blit(glyph, (cursor, ascent - font.get_ascent()))
            cursor += glyph.get_width()
        return surface

    def _photo_from_surface(self, surface, crop_to_ink=False):
        from tkinter import PhotoImage

        bounds = surface.get_bounding_rect()
        if crop_to_ink and bounds.width and bounds.height:
            surface = surface.subsurface(bounds).copy()
        image = PhotoImage(
            master=self.canvas, width=surface.get_width(), height=surface.get_height()
        )
        for py in range(surface.get_height()):
            for px in range(surface.get_width()):
                red, green, blue, alpha = surface.get_at((px, py))
                if alpha:
                    image.put(f'#{red:02x}{green:02x}{blue:02x}', (px, py))
        return image

    def _mixed_numeric_text(self, x, y, value, size, color, anchor, latin_scale):
        import pygame

        pygame.font.init()
        latin_letters = ''.join(
            character for character in value
            if not character.isdigit() and character.isalpha()
            and east_asian_width(character) not in {'W', 'F'}
        )
        cjk_letters = ''.join(
            character for character in value
            if not character.isdigit() and character.isalpha()
            and east_asian_width(character) in {'W', 'F'}
        )
        reference_text = latin_letters or cjk_letters or '0123456789'
        reference_family = 'latin' if latin_letters else 'cjk'
        reference_size = size * latin_scale if latin_letters else size
        regular_font = self._regular_font(pygame, reference_size, reference_family)
        target_height = regular_font.render(
            reference_text, False, color
        ).get_bounding_rect().height
        if size not in self._damage_fonts:
            self._damage_fonts[size] = _bold_pixel_font(
                pygame, ASSET_DIR / 'fonts' / 'unifont-18.0.02.otf', max(1, round(size))
            )
        font_key = (size, target_height)
        if font_key not in self._number_glyph_fonts:
            reference = self._damage_fonts[size]
            reference_height = max(1, reference.render(
                '0123456789', False, (255, 255, 255)
            ).get_bounding_rect().height)
            estimate = max(1, round(size * target_height / reference_height))
            self._number_glyph_fonts[font_key] = min(
                (_bold_pixel_font(
                    pygame, ASSET_DIR / 'fonts' / 'unifont-18.0.02.otf', candidate
                ) for candidate in range(max(1, estimate - 3), estimate + 4)),
                key=lambda font: abs(font.render(
                    '0123456789', False, (255, 255, 255)
                ).get_bounding_rect().height - target_height),
            )

        tracking = max(1, round(size * 0.18))
        if font_key not in self._number_cell_widths:
            pixel_font = self._number_glyph_fonts[font_key]
            digit_ink_width = max(
                pixel_font.render(str(digit), False, (255, 255, 255))
                .get_bounding_rect().width
                for digit in range(10)
            )
            dot_ink_width = pixel_font.render(
                '.', False, (255, 255, 255)
            ).get_bounding_rect().width
            self._number_cell_widths[font_key] = (
                digit_ink_width + tracking,
                max(regular_font.size('.')[0], dot_ink_width + tracking),
            )
        digit_cell_width, dot_cell_width = self._number_cell_widths[font_key]
        pieces = []
        for part in re.split(r'(\d+(?:\.\d+)*)', value):
            if not part:
                continue
            if re.fullmatch(r'\d+(?:\.\d+)*', part):
                for character in part:
                    key = (character, font_key, color)
                    if key not in self._number_glyphs:
                        full_glyph = centered_pixel_glyphs(
                            pygame, self._number_glyph_fonts[font_key], character,
                            (255, 255, 255),
                        )
                        self._number_glyphs[key] = self._photo_from_surface(
                            full_glyph, crop_to_ink=True
                        )
                    image = self._number_glyphs[key]
                    cell_width = dot_cell_width if character == '.' else digit_cell_width
                    pieces.append(('image', image, cell_width, image.height()))
            else:
                for family, run in split_font_runs(part):
                    font_size = size * latin_scale if family == 'latin' else size
                    font = self._regular_font(pygame, font_size, family)
                    key = (run, size, color, family, round(font_size, 2))
                    if key not in self._text_images:
                        surface = (
                            _solid_medium_glyph(
                                pygame, font, run, color
                            )
                            if family == 'cjk' else font.render(run, False, color)
                        )
                        self._text_images[key] = self._photo_from_surface(
                            surface, crop_to_ink=True
                        )
                    image = self._text_images[key]
                    width = font.size(run)[0] + (family == 'cjk')
                    pieces.append(('image', image, width, image.height()))

        total_width = sum(piece[2] for piece in pieces)
        left = x
        if anchor == 'e':
            left -= total_width
        elif anchor == 'center':
            left -= total_width / 2
        reference = self._regular_surface(pygame, value, size, color, latin_scale)
        reference_rect = reference.get_rect(center=(round(x), round(y)))
        ground_y = reference_rect.top + reference.get_bounding_rect().bottom
        for _kind, content, cell_width, _height in pieces:
            cell_center = left + cell_width / 2
            self.canvas.create_image(
                cell_center, ground_y, image=content, anchor='s'
            )
            left += cell_width

    def damage_text(self, x, y, value, size, color, outline):
        # Rasterize the bundled OTF through pygame, then display its native
        # glyph pixels in Tk so both launchers use the same actual typeface.
        import pygame
        from tkinter import PhotoImage

        if size not in self._damage_fonts:
            pygame.font.init()
            font_path = ASSET_DIR / 'fonts' / 'unifont-18.0.02.otf'
            self._damage_fonts[size] = _bold_pixel_font(
                pygame, font_path, max(1, round(size))
            )
        key = (value, size)
        if key not in self._damage_glyphs:
            glyph = self._damage_fonts[size].render(value, False, (255, 255, 255))
            mask = pygame.mask.from_surface(glyph)
            ink = {
                (px, py)
                for py in range(glyph.get_height())
                for px in range(glyph.get_width())
                if mask.get_at((px, py))
            }
            edge = 1
            border = {
                (px + dx, py + dy)
                for px, py in ink
                for dx in range(-edge, edge + 1)
                for dy in range(-edge, edge + 1)
                if (px + dx, py + dy) not in ink
            }
            self._damage_glyphs[key] = (glyph.get_size(), ink, border)
        (width, height), ink, border = self._damage_glyphs[key]
        image = PhotoImage(master=self.canvas, width=width + 2, height=height + 2)
        for px, py in border:
            image.put(outline, (px + 1, py + 1))
        for px, py in ink:
            image.put(color, (px + 1, py + 1))
        self.canvas.create_image(x, y, image=image, anchor='center')
        self._damage_images.append(image)

"""Application entry points for Pygame and Tkinter."""

from .artwork import ASSET_DIR
from .audio import load_sounds
from .config import (
    BG, FIELD, HEIGHT, MAX_WINDOW_SCALE, MIN_WINDOW_SCALE, WIDTH,
)
from .geometry import inside
from .interface import (
    Interface, SNIPER_RETICLE_EDGE, SNIPER_RETICLE_EDGE_OFFSETS,
    SNIPER_RETICLE_RADIUS, SNIPER_RETICLE_ROWS,
)
from .canvas import PygameCanvas, TkCanvas
from math import ceil
from time import perf_counter, sleep
import os

FRAME_INTERVAL = 1 / 60

KEY_NAMES = {
    'return': 'enter',
    'kp_enter': 'enter',
    'kp enter': 'enter',
    'kp_1': '1',
    'kp_2': '2',
    'kp_3': '3',
    'kp_4': '4',
    'kp_5': '5',
    'kp_6': '6',
    '[1]': '1',
    '[2]': '2',
    '[3]': '3',
    '[4]': '4',
    '[5]': '5',
    '[6]': '6',
}

SCANCODE_SHORTCUT_KEYS = {
    4: 'a', 7: 'd', 8: 'e', 11: 'h', 19: 'p', 20: 'q', 21: 'r',
    24: 'u', 26: 'w', 22: 's', 30: '1', 31: '2', 32: '3', 33: '4',
    34: '5', 35: '6', 40: 'enter', 41: 'escape', 42: 'backspace', 43: 'tab',
    44: 'space', 76: 'delete', 79: 'right', 80: 'left', 81: 'down', 82: 'up',
    225: 'shift', 229: 'shift',
}
WINDOWS_PHYSICAL_VKS = {
    'w': 0x57, 'a': 0x41, 's': 0x53, 'd': 0x44,
    'h': 0x48, 'q': 0x51, 'r': 0x52, 'u': 0x55, 'p': 0x50,
    '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34, '5': 0x35, '6': 0x36,
    'space': 0x20, 'enter': 0x0D, 'escape': 0x1B, 'backspace': 0x08,
    'tab': 0x09, 'left': 0x25, 'up': 0x26, 'right': 0x27,
    'down': 0x28, 'delete': 0x2E, 'shift': 0x10,
}
_windows_get_async_key_state = None
_windows_key_state_loaded = False

# Taiwan Zhuyin keyboard positions for letter shortcuts. Keep the UI labels in
# Latin letters while accepting the symbol emitted by a Chinese IME.
ZHUYIN_KEY_NAMES = {
    'ㄆ': 'q', 'ㄊ': 'w', 'ㄍ': 'e', 'ㄐ': 'r', 'ㄔ': 't',
    'ㄗ': 'y', 'ㄧ': 'u', 'ㄛ': 'i', 'ㄟ': 'o', 'ㄣ': 'p',
    'ㄇ': 'a', 'ㄋ': 's', 'ㄎ': 'd', 'ㄑ': 'f', 'ㄕ': 'g',
    'ㄘ': 'h', 'ㄨ': 'j', 'ㄜ': 'k', 'ㄠ': 'l',
    'ㄈ': 'z', 'ㄌ': 'x', 'ㄏ': 'c', 'ㄒ': 'v', 'ㄖ': 'b',
    'ㄙ': 'n', 'ㄩ': 'm',
}


def normalize_key(name):
    name = name.lower()
    return KEY_NAMES.get(name, ZHUYIN_KEY_NAMES.get(name, name))


def windows_pressed_physical_keys():
    """Read physical key state even when a Windows IME translates key text."""
    global _windows_get_async_key_state, _windows_key_state_loaded
    if os.name != 'nt':
        return set()
    if not _windows_key_state_loaded:
        _windows_key_state_loaded = True
        try:
            import ctypes
            _windows_get_async_key_state = ctypes.windll.user32.GetAsyncKeyState
        except (AttributeError, OSError):
            _windows_get_async_key_state = None
    if _windows_get_async_key_state is None:
        return set()
    return {
        name for name, virtual_key in WINDOWS_PHYSICAL_VKS.items()
        if _windows_get_async_key_state(virtual_key) & 0x8000
    }


def bounded_window_size(width, height, display_width=None, display_height=None):
    """Keep a resizable window inside both the scale and display limits."""
    scale = min(width / WIDTH, height / HEIGHT)
    max_scale = MAX_WINDOW_SCALE
    if display_width and display_height:
        max_scale = min(max_scale, display_width / WIDTH, display_height / HEIGHT)
    scale = max(min(MIN_WINDOW_SCALE, max_scale), min(max_scale, scale))
    return round(WIDTH * scale), round(HEIGHT * scale)


def initial_window_size(pygame):
    """Use the largest allowed aspect-preserving window that fits the display."""
    info = pygame.display.Info()
    display_width = getattr(info, 'current_w', 0)
    display_height = getattr(info, 'current_h', 0)
    if display_width <= 0 or display_height <= 0:
        return round(WIDTH * MAX_WINDOW_SCALE), round(HEIGHT * MAX_WINDOW_SCALE)

    return bounded_window_size(
        display_width, display_height, display_width, display_height
    )


def load_melee_sound(pygame):
    """Load once, and keep play available even without an audio output device."""
    try:
        pygame.mixer.init(size=-16, buffer=512)
        sound = pygame.mixer.Sound(str(ASSET_DIR / 'audio' / 'naifrog_laughing.mp3'))
        # The supplied laugh starts with 150 ms of silence. Skip only whole silent
        # PCM frames so both stereo channels stay aligned, even at high game speed.
        _, sample_bits, channels = pygame.mixer.get_init()
        if sample_bits < 0:
            data = sound.get_raw()
            frame_size = channels * (-sample_bits // 8)
            silence = len(data) - len(data.lstrip(b'\0'))
            start = silence - silence % frame_size
            if 0 < start < len(data):
                sound = pygame.mixer.Sound(buffer=data[start:])
        sound.set_volume(0.55)
        return sound
    except (pygame.error, OSError, NotImplementedError, ImportError) as error:
        print(f'Melee audio unavailable: {error}')
        return None


def use_crystal_pointer(ui):
    """Keep the original pointer inside standard combat and the Endless reticle."""
    if ui.game.phase != 'combat' or ui.developer_open:
        return True
    if ui.game.mode == 'endless':
        return ui.endless_aim(*ui.pointer) is None
    return not inside(*ui.pointer, FIELD)


def make_crystal_arrow(pygame):
    """Return a cursor with straight alpha and its tip at the top left."""
    art = pygame.Surface((96, 160), pygame.SRCALPHA)
    art.fill((0, 0, 0, 0))

    def facet(color, *points):
        pygame.draw.polygon(art, color, points)

    # Bevels of the dark metal housing, from the tip clockwise.
    facet('#2d222e', (0, 0), (95, 94), (67, 159), (0, 134))
    facet('#896e76', (4, 10), (90, 95), (65, 153), (4, 131))
    facet('#b59a97', (4, 10), (90, 95), (66, 96), (23, 53))
    facet('#e5c6bc', (4, 10), (52, 63), (24, 52))
    facet('#735f70', (4, 10), (21, 53), (21, 112), (4, 131))
    facet('#ae9396', (5, 20), (13, 64), (6, 124))
    facet('#594451', (4, 131), (21, 112), (53, 123), (65, 153))
    facet('#78606a', (8, 131), (23, 118), (63, 151))
    facet('#493744', (90, 95), (65, 153), (53, 123), (66, 96))
    facet('#68515c', (86, 99), (65, 149), (59, 124))
    facet('#ddc8d4', (5, 130), (20, 109), (23, 113))
    facet('#dfced5', (90, 95), (62, 98), (63, 93))
    facet('#bca7c3', (65, 151), (49, 122), (54, 120))
    # Silver lip, recessed socket and cyan crystal.
    facet('#a7c9ed', (17, 45), (70, 96), (54, 127), (17, 114))
    facet('#203653', (20, 51), (67, 96), (52, 124), (20, 113))
    facet('#16b9ed', (25, 63), (61, 97), (49, 118), (25, 109))
    facet('#73f9ff', (25, 63), (42, 95), (25, 109))
    facet('#30dffa', (25, 63), (61, 97), (42, 95))
    facet('#92ffff', (27, 68), (59, 96), (41, 92))
    facet('#009bdc', (25, 109), (43, 102), (49, 118))
    facet('#f1ffff', (37, 85), (43, 93), (56, 97), (42, 97), (32, 104), (39, 95))
    arrow = pygame.transform.smoothscale(art, (24, 40))
    # SDL color cursors expect straight alpha. Scaling opaque art over transparent
    # black averages the RGB values along with alpha, so undo that at the edges.
    for y in range(arrow.get_height()):
        for x in range(arrow.get_width()):
            r, g, b, alpha = arrow.get_at((x, y))
            if 0 < alpha < 255:
                channels = tuple(min(255, round(channel * 255 / alpha)) for channel in (r, g, b))
                arrow.set_at((x, y), (*channels, alpha))
    return arrow


def make_sniper_reticle(pygame, color):
    # Binary transparency skips blank pixels even on a display with zero alpha.
    radius = SNIPER_RETICLE_RADIUS + 1
    size = 2 * radius + 1
    reticle = pygame.Surface((size, size), depth=32)
    reticle.fill((0, 0, 0))
    reticle.set_colorkey((0, 0, 0))
    for ox, oy in SNIPER_RETICLE_EDGE_OFFSETS:
        for dy, start, width in SNIPER_RETICLE_ROWS:
            reticle.fill(SNIPER_RETICLE_EDGE, (radius + start + ox, radius + dy + oy, width, 1))
    for dy, start, width in SNIPER_RETICLE_ROWS:
        reticle.fill(color, (radius + start, radius + dy, width, 1))
    return reticle


def run_pygame(pygame, *, chinese=True):
    # Let SDL deliver the click that activates an unfocused game window.
    os.environ['SDL_MOUSE_FOCUS_CLICKTHROUGH'] = '1'
    pygame.display.init()
    pygame.font.init()
    try:
        initial_size = initial_window_size(pygame)
        # Info() describes the window after set_mode; retain the desktop limits
        # so shrinking the window does not prevent enlarging it again.
        desktop_info = pygame.display.Info()
        desktop_size = (desktop_info.current_w, desktop_info.current_h)
        screen = pygame.display.set_mode(initial_size, pygame.RESIZABLE)
        pygame.display.set_caption('大禮堂防衛戰' if chinese else 'Auditorium Defense')
        canvas = PygameCanvas(pygame, screen)
        canvas.chinese = chinese
        interface = Interface(canvas, melee_sound=load_melee_sound(pygame),
                              sounds=load_sounds(pygame))
        pygame_arrow_keys = {
            pygame.K_LEFT: 'left', pygame.K_UP: 'up',
            pygame.K_RIGHT: 'right', pygame.K_DOWN: 'down',
        }
        windows_keys = set()
        pygame.key.stop_text_input()
        text_input_rect = None
        window_focused = True
        cursors = {
            'system': pygame.cursors.Cursor(pygame.SYSTEM_CURSOR_ARROW),
            'crystal': pygame.cursors.Cursor((0, 0), make_crystal_arrow(pygame)),
        }
        for color in ('#101010', '#e51c2c'):
            reticle = make_sniper_reticle(pygame, color)
            art = pygame.Surface(reticle.get_size(), pygame.SRCALPHA)
            art.blit(reticle, (0, 0))
            cursors[color] = pygame.cursors.Cursor(art.get_rect().center, art)
        current_cursor = None
        pygame.mouse.set_visible(True)
        interface.draw()
        interface.canvas.present()
        pygame.display.flip()
        previous = perf_counter()
        while True:
            now = perf_counter()
            while now - previous < FRAME_INTERVAL:
                sleep(FRAME_INTERVAL - (now - previous))
                now = perf_counter()
            dt = now - previous
            previous = now
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return
                if event.type in (pygame.VIDEORESIZE,
                                  getattr(pygame, 'WINDOWRESIZED', -1)):
                    requested_width = getattr(event, 'w', getattr(event, 'x', WIDTH))
                    requested_height = getattr(event, 'h', getattr(event, 'y', HEIGHT))
                    target_size = bounded_window_size(
                        requested_width, requested_height, *desktop_size,
                    )
                    if screen.get_size() != target_size:
                        screen = pygame.display.set_mode(target_size, pygame.RESIZABLE)
                    interface.canvas.set_display(screen)
                if event.type == pygame.KEYDOWN and window_focused:
                    key = SCANCODE_SHORTCUT_KEYS.get(
                        getattr(event, 'scancode', None),
                        normalize_key(pygame.key.name(event.key)),
                    )
                    key = pygame_arrow_keys.get(event.key, key)
                    interface.key_down(key)
                elif event.type == pygame.KEYUP:
                    key = SCANCODE_SHORTCUT_KEYS.get(
                        getattr(event, 'scancode', None),
                        normalize_key(pygame.key.name(event.key)),
                    )
                    key = pygame_arrow_keys.get(event.key, key)
                    interface.key_up(key)
                elif event.type == pygame.TEXTINPUT and window_focused:
                    interface.score_text_input(event.text)
                elif event.type == pygame.TEXTEDITING and window_focused:
                    interface.score_text_editing(event.text)
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
                    # The activation click can be queued before WINDOWFOCUSGAINED.
                    if not window_focused:
                        window_focused = True
                        interface.focus_gained()
                    scale = interface.canvas.display_scale()
                    interface.click(event.pos[0] / scale, event.pos[1] / scale,
                                    right=event.button == 3)
                elif event.type == pygame.MOUSEWHEEL and window_focused:
                    scale = interface.canvas.display_scale()
                    interface.pointer = tuple(v / scale for v in pygame.mouse.get_pos())
                    interface.scroll_endless_zoom(event.y)
                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    scale = interface.canvas.display_scale()
                    interface.release_pointer(event.pos[0] / scale, event.pos[1] / scale)
                elif event.type == pygame.WINDOWFOCUSLOST:
                    window_focused = False
                    interface.focus_lost()
                    for key in windows_keys:
                        interface.key_up(key)
                    windows_keys.clear()
                elif event.type == pygame.WINDOWFOCUSGAINED:
                    window_focused = True
                    interface.focus_gained()
            if interface.quit_requested:
                return
            text_bounds = interface.score_input_bounds
            if window_focused and text_bounds is not None:
                scale = interface.canvas.display_scale()
                rect = tuple(round(value * scale) for value in text_bounds)
                if text_input_rect != rect:
                    if text_input_rect is None:
                        pygame.key.start_text_input()
                    pygame.key.set_text_input_rect(pygame.Rect(rect))
                    text_input_rect = rect
            elif text_input_rect is not None:
                pygame.key.stop_text_input()
                text_input_rect = None

            pressed = pygame.key.get_pressed()
            read_physical_keys = window_focused and text_bounds is None
            current_windows_keys = windows_pressed_physical_keys() if read_physical_keys else set()
            if read_physical_keys:
                current_windows_keys.update(
                    name for keycode, name in pygame_arrow_keys.items()
                    if pressed[keycode]
                )
            for key in current_windows_keys - windows_keys:
                interface.key_down(key)
            for key in windows_keys - current_windows_keys:
                interface.key_up(key)
            windows_keys = current_windows_keys
            scale = interface.canvas.display_scale()
            mouse_x, mouse_y = pygame.mouse.get_pos()
            interface.move_pointer(mouse_x / scale, mouse_y / scale)
            movement_keys = set()
            if window_focused and pressed[pygame.K_a]:
                movement_keys.add('a')
            if window_focused and pressed[pygame.K_d]:
                movement_keys.add('d')
            if window_focused and pressed[pygame.K_w]:
                movement_keys.add('w')
            if window_focused and pressed[pygame.K_s]:
                movement_keys.add('s')
            movement_keys.update(current_windows_keys & {'w', 'a', 's', 'd'})
            interface.tick(dt, movement_keys)
            hovered = window_focused and pygame.mouse.get_focused()
            cursor = 'system'
            if hovered:
                if use_crystal_pointer(interface):
                    cursor = 'crystal'
                elif interface.endless_aim(*interface.pointer) is not None:
                    cursor = interface.crosshair_color
            if cursor != current_cursor:
                try:
                    pygame.mouse.set_cursor(cursors[cursor])
                except pygame.error:
                    # Some SDL drivers (including headless) only support the default cursor.
                    try:
                        pygame.mouse.set_cursor(cursors['system'])
                    except pygame.error:
                        pass
                current_cursor = cursor
            interface.draw()
            interface.canvas.present()
            pygame.display.flip()
    finally:
        pygame.quit()


def run_tkinter(*, chinese=True):
    import pygame
    import tkinter as tk
    from tkinter import font

    root = tk.Tk()
    root.title('大禮堂防衛戰' if chinese else 'Auditorium Defense')
    root.resizable(False, False)
    widget = tk.Canvas(root, width=WIDTH, height=HEIGHT, highlightthickness=0, background=BG)
    widget.pack()
    canvas = TkCanvas(widget, font.families(root))
    canvas.chinese = chinese
    interface = Interface(canvas, melee_sound=load_melee_sound(pygame),
                              sounds=load_sounds(pygame))

    def key_press(event):
        if interface.score_input_bounds is not None and event.char.isprintable():
            interface.score_text_input(event.char)
        else:
            interface.key_down(normalize_key(event.keysym))

    root.bind('<KeyPress>', key_press)
    root.bind('<KeyRelease>', lambda event: interface.key_up(normalize_key(event.keysym)))
    root.bind('<FocusOut>', lambda event: interface.focus_lost())
    root.bind('<FocusIn>', lambda event: interface.focus_gained())
    widget.bind('<Button-1>', lambda event: interface.click(event.x, event.y))
    widget.bind('<Button-3>', lambda event: interface.click(event.x, event.y, right=True))
    widget.bind('<ButtonRelease-1>', lambda event: interface.release_pointer(event.x, event.y))
    widget.bind('<Motion>', lambda event: interface.move_pointer(event.x, event.y))

    def scroll(event):
        interface.pointer = (event.x, event.y)
        interface.scroll_endless_zoom(1 if event.num == 4 or event.delta > 0 else -1)

    for wheel in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        widget.bind(wheel, scroll)
    widget.bind('<Leave>', lambda event: setattr(interface, 'pointer', (-1, -1)))
    previous = None

    def frame():
        nonlocal previous
        now = perf_counter()
        interface.tick(now - previous if previous is not None else 0.0)
        interface.draw()
        if interface.quit_requested:
            root.destroy()
            return
        previous = now
        remaining = max(0.0, FRAME_INTERVAL - (perf_counter() - now))
        root.after(ceil(remaining * 1000), frame)

    frame()
    try:
        root.mainloop()
    finally:
        pygame.mixer.quit()


def main(*, chinese=True):
    os.environ.setdefault('PYGAME_HIDE_SUPPORT_PROMPT', '1')
    try:
        import pygame
    except ModuleNotFoundError as error:
        if error.name != 'pygame':
            raise
        # TkCanvas also needs pygame for its fonts and image transforms.
        raise SystemExit(
            '缺少 Pygame，請先執行：python -m pip install pygame'
            if chinese else
            'Pygame is required. Install it with: python -m pip install pygame'
        ) from None
    else:
        run_pygame(pygame, chinese=chinese)

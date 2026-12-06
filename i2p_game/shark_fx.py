"""Generated water sprites and collision warnings for Tralalero Tralala."""

from math import atan2, degrees, hypot, sin, tau

from .shark_attacks import (
    DASH_HALF_WIDTH, DASH_RECOVERY, DASH_TRAVEL, DASH_WARNING,
    GEYSER_RADIUS, GEYSER_VISUAL_TIME, SharkDash,
)

WAKE_ART = 'shark_dash_wake'
GEYSER_ART = 'shark_tidal_geyser'
DASH_WARNING_ART = 'shark_dash_warning'
GEYSER_WARNING_ART = 'shark_geyser_warning'


def _dash_warning(canvas, point, length, angle, progress):
    glow = 0.74 + 0.19 * progress + 0.07 * sin(tau * progress) ** 2
    canvas.effect_image(DASH_WARNING_ART, *point(length / 2), length, DASH_HALF_WIDTH * 2,
                        angle=angle, opacity=glow)

    # A faint current travels through the locked lane while it charges.
    flow_width = min(88, length * 0.44)
    if flow_width >= 12:
        center = flow_width / 2 + progress * (length - flow_width)
        canvas.effect_image(WAKE_ART, *point(center), flow_width, flow_width * 0.28,
                            angle=angle, opacity=0.19 + progress * 0.12)


def _dash(canvas, attack, foreground):
    x, y = attack.origin
    dx, dy = attack.end[0] - x, attack.end[1] - y
    length = hypot(dx, dy)
    if length < 1:
        return
    ux, uy = dx / length, dy / length
    angle = degrees(atan2(dy, dx))

    def point(along, across=0):
        return x + ux * along - uy * across, y + uy * along + ux * across

    if attack.age < DASH_WARNING:
        if not foreground:
            _dash_warning(canvas, point, length, angle, attack.age / DASH_WARNING)
        return

    head = attack.progress * length
    fade = max(0.0, (attack.age - DASH_WARNING - DASH_TRAVEL) / DASH_RECOVERY)
    if head <= 0 or fade >= 1:
        return
    # Build the wake along the traveled path and taper it during recovery.
    width = min(164, head + 18) * (1 - 0.16 * fade)
    height = min(47, 18 + head * 0.22) * (1 - 0.46 * fade)
    if foreground:
        center_x, center_y = point(head - width * 0.32)
        canvas.effect_image(WAKE_ART, center_x, center_y + 12, width, height,
                            angle=angle, opacity=(1 - fade) ** 1.3)
        return
    tail_room = head - width * 0.54
    if tail_room > 22:
        tail_width = min(112, tail_room + 5)
        canvas.effect_image(WAKE_ART, *point(tail_room - tail_width / 2, 4 + 8 * fade),
                            tail_width, height * 0.63, angle=angle,
                            opacity=0.44 * (1 - fade))


def _geyser_warning(canvas, x, y, time_left, warning_time):
    progress = 1 - time_left / warning_time
    diameter = GEYSER_RADIUS * 2
    canvas.effect_image(GEYSER_WARNING_ART, x, y, diameter, diameter,
                        opacity=0.72 + 0.28 * progress ** 2)
    countdown = diameter * (0.18 + 0.55 * (1 - progress))
    canvas.effect_image(GEYSER_WARNING_ART, x, y, countdown, countdown,
                        angle=progress * 70, opacity=0.30 + 0.40 * progress)


def _geyser(canvas, x, y, age):
    progress = age / GEYSER_VISUAL_TIME
    if not 0 <= progress < 1:
        return
    ripple = GEYSER_RADIUS * 2 * (0.55 + 0.45 * progress)
    canvas.effect_image(GEYSER_WARNING_ART, x, y, ripple, ripple, opacity=0.55 * (1 - progress))
    rise = min(1, progress / 0.25)
    fall = max(0.0, (progress - 0.31) / 0.69)
    height = (28 + 74 * (1 - (1 - rise) ** 2)) * (1 - 0.80 * fall * fall)
    width = 66 + 29 * rise + 12 * fall
    # Anchor the foamy base to the marked impact point through the whole animation.
    canvas.effect_image(GEYSER_ART, x, y + 8 - height / 2, width, height,
                        opacity=(1 - fall) ** 0.8)


def draw_shark_attack(canvas, attack, *, foreground=False):
    if isinstance(attack, SharkDash):
        _dash(canvas, attack, foreground)
        return
    if foreground:
        return
    for index, (x, y) in enumerate(attack.centers):
        age = attack.burst_age(index)
        if age < 0:
            _geyser_warning(canvas, x, y, -age, attack.burst_time(index))
        else:
            _geyser(canvas, x, y, age)

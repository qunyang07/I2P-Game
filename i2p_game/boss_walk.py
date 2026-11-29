"""A two-foot walk cycle for the supplied Boss sprite."""

from math import cos, sin, tau


STEP_DISTANCE = 18.0
FRAME_COUNT = 12


def frame_at(distance):
    return int(distance / (2 * STEP_DISTANCE) * FRAME_COUNT) % FRAME_COUNT


def motion(frame):
    angle = frame * tau / FRAME_COUNT
    stride = sin(angle)
    return 2 * stride, 2.4 * abs(stride)


def leg_strips(bounds, frame, scale):
    """Yield row copies below the hips, separating the club from the two legs."""
    left, top, width, height = bounds
    right = left + width
    hip = hip_row(bounds)
    bottom = top + height
    angle = frame * tau / FRAME_COUNT
    sway = cos(angle)
    stride = sin(angle)
    _, body_lift = motion(frame)
    leg_height = max(1, bottom - hip - 1)

    def column(master_x):
        return left + round((master_x - 117) * width / 290)

    for source_y in range(hip, bottom):
        # These cuts follow the club and the overlapping legs in the source art.
        master_y = 27 + (source_y - top) * 646 / height
        weapon_cut = column(max(191, 297 - 0.55 * (master_y - 425)))
        foot_cut = 334 + min(14, max(0, (master_y - 425) * 0.083))
        foot_cut -= min(61, max(0, (master_y - 609) * 1.65))
        foot_cut = column(foot_cut)
        depth = (source_y - hip) / leg_height
        next_depth = min(1, depth + 1 / leg_height)
        yield left, source_y, weapon_cut - left, left, source_y, 1
        for start, end, side in ((weapon_cut, foot_cut, 1), (foot_cut, right, -1)):
            dx = round(6.5 * sway * depth * side * scale)
            lift = max(0.0, stride * side) * 8.5
            stretch = (body_lift - lift) * scale
            dy = round(stretch * depth)
            rows = max(1, 1 + round(stretch * next_depth) - dy)
            yield start, source_y, end - start, start + dx, source_y + dy, rows


def hip_row(bounds):
    _, top, _, height = bounds
    return top + round(height * 398 / 646)

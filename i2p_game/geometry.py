"""Coordinate helpers shared by gameplay and input handling."""

from math import hypot, sqrt

def distance(ax, ay, bx, by):
    return hypot(ax - bx, ay - by)


def inside(x, y, bounds):
    left, top, width, height = bounds
    return left <= x < left + width and top <= y < top + height


def slide_past_circle(x, y, dx, dy, center, radius):
    """Sweep a displacement against a solid circle and retain the tangential motion."""
    cx, cy = center
    rx, ry = x - cx, y - cy
    distance_to_center = hypot(rx, ry)
    if distance_to_center < radius:
        # Recover an overlapping start without choosing an arbitrary side on each tick.
        nx, ny = (rx / distance_to_center, ry / distance_to_center) if distance_to_center else (0, 1)
        rx, ry = nx * radius, ny * radius
        x, y = cx + rx, cy + ry
    travel = hypot(dx, dy)
    if not travel:
        return x, y
    ux, uy = dx / travel, dy / travel
    along = -(rx * ux + ry * uy)
    across = rx * uy - ry * ux
    if along <= 0 or abs(across) >= radius:
        return x + dx, y + dy

    # First contact on the segment, including a step that would cross the entire building.
    hit = max(0.0, along - sqrt(radius * radius - across * across))
    if hit >= travel:
        return x + dx, y + dy
    nx, ny = (rx + hit * ux) / radius, (ry + hit * uy) / radius
    inward = (travel - hit) * (ux * nx + uy * ny)
    return x + dx - inward * nx, y + dy - inward * ny

"""KOMOREBI core logic: turns 0..1 values on a wall grid into hole radii.

Plain Python (no numpy, no f-strings) so the same file can be imported
in a Grasshopper Python component (Rhino 8: sys.path.append(folder)).
"""
import math


def apply_gradient(values, heights, strength, closed_at="top"):
    """Close the wall towards one edge.

    heights: 0 = bottom, 1 = top.
    strength 0 = no effect, 1 = the closed edge is fully closed.
    closed_at: "top" (default: closed at the top, open at eye level)
               or "bottom".
    """
    out = []
    for val, h in zip(values, heights):
        d = h if closed_at == "top" else (1.0 - h)
        out.append(val * (1.0 - strength * d))
    return out


def apply_attractors(values, positions, points, strength, falloff):
    """Open the wall up around attractor points (e.g. windows).

    Each point adds up to `strength`, fading smoothly to zero
    about `falloff` metres away (Gaussian falloff).
    """
    out = []
    for val, (x, y) in zip(values, positions):
        boost = 0.0
        for px, py in points:
            d = math.hypot(x - px, y - py)
            boost += strength * math.exp(-(d / falloff) ** 2)
        out.append(val + boost)
    return out


def clamp01(values):
    """Keep every value between 0 and 1."""
    return [min(1.0, max(0.0, val)) for val in values]


def hole_limits(wall_w, wall_h, nu, nv, web=0.010, thickness=0.003, r_min=0.005):
    """Fabrication limits for the holes, in metres.

    cell:  grid spacing (works for non-square cells too)
    r_max: largest radius that still leaves `web` metal between holes
    r_min: smallest radius; a hole is at least as wide as the sheet is thick
    """
    cell = min(float(wall_w) / nu, float(wall_h) / nv)
    r_max = 0.5 * cell - web / 2.0
    r_min = max(r_min, thickness / 2.0)
    if r_max <= r_min:
        raise ValueError("Grid too dense for this web/thickness: "
                         "use fewer cells or a smaller web.")
    return cell, r_min, r_max


def _radii_for_scale(values, k, r_min, r_max, area_mode=False):
    """Radius = k * value (or k * sqrt(value) in area_mode), capped at r_max.

    area_mode=True makes hole AREA proportional to brightness, so the
    screen looks closer to the image. Holes under r_min are dropped.
    """
    radii = []
    for val in values:
        v = math.sqrt(val) if area_mode else val
        r = min(r_max, k * v)
        radii.append(r if r >= r_min else 0.0)
    return radii


def _openness(radii, area):
    return sum(math.pi * r * r for r in radii) / area


def scale_to_openness(values, area, target, r_min, r_max,
                      area_mode=False, iterations=60):
    """Find hole radii whose total area is `target` x the wall area.

    Binary-searches one scale factor k. Returns (radii, achieved_openness).
    If the target is not reachable with r_max, returns the most open
    result possible.
    """
    positive = [v for v in values if v > 0]
    if not positive:
        return [0.0] * len(values), 0.0
    smallest = min(positive)
    if area_mode:
        smallest = math.sqrt(smallest)
    lo, hi = 0.0, r_max / max(smallest, 1e-9)
    for _ in range(iterations):
        mid = (lo + hi) / 2.0
        radii = _radii_for_scale(values, mid, r_min, r_max, area_mode)
        if _openness(radii, area) < target:
            lo = mid
        else:
            hi = mid
    radii = _radii_for_scale(values, hi, r_min, r_max, area_mode)
    return radii, _openness(radii, area)
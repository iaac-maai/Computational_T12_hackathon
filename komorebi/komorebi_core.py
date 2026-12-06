"""KOMOREBI core logic: turns 0..1 values on a wall grid into hole radii.

Plain Python (no numpy, no f-strings) so the same file can be pasted into
a Grasshopper Python component.
"""
import math


def apply_gradient(values, heights, strength):
    """Fade values towards the bottom of the wall.

    heights: 0 = bottom, 1 = top.  strength 0 = no effect,
    1 = bottom row fully closed, top row unchanged.
    """
    return [val * (1.0 - strength + strength * h) for val, h in zip(values, heights)]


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


def _radii_for_scale(values, k, r_min, r_max):
    """Radius = k * value, capped at r_max; holes under r_min are dropped."""
    radii = []
    for val in values:
        r = min(r_max, k * val)
        radii.append(r if r >= r_min else 0.0)
    return radii


def _openness(radii, area):
    return sum(math.pi * r * r for r in radii) / area


def scale_to_openness(values, area, target, r_min, r_max, iterations=60):
    """Find hole radii whose total area is `target` x the wall area.

    Binary-searches one scale factor k (radius = k * value).
    Returns (radii, achieved_openness). If the target is not reachable
    with r_max, returns the most open result possible.
    """
    lo, hi = 0.0, r_max / max(min(v for v in values if v > 0) if any(values) else 1.0, 1e-9)
    for _ in range(iterations):
        mid = (lo + hi) / 2.0
        if _openness(_radii_for_scale(values, mid, r_min, r_max), area) < target:
            lo = mid
        else:
            hi = mid
    radii = _radii_for_scale(values, hi, r_min, r_max)
    return radii, _openness(radii, area)

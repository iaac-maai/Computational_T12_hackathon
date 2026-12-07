"""KOMOREBI core logic: turns 0..1 values on a wall grid into hole radii.

Plain Python (no numpy, no f-strings) so the same file can be imported
in a Grasshopper Python component (Rhino 8: sys.path.append(folder)).
"""
import math
import random


def preset_cells(nu, nv, n_seeds=40, seed=1):
    """Return a seeded Voronoi cell pattern, bright at centres, dark at edges."""
    if n_seeds < 2:
        raise ValueError("n_seeds must be at least 2.")
    rng = random.Random(seed)
    seeds = [(rng.random(), rng.random()) for _ in range(n_seeds)]
    values = []
    for j in range(nv):
        y = (j + 0.5) / float(nv)
        for i in range(nu):
            x = (i + 0.5) / float(nu)
            nearest = float("inf")
            second = float("inf")
            for sx, sy in seeds:
                distance = math.hypot(x - sx, y - sy)
                if distance < nearest:
                    second = nearest
                    nearest = distance
                elif distance < second:
                    second = distance
            ratio = nearest / second if second > 0.0 else 0.0
            # The ratio is lowest at a seed and highest at cell boundaries;
            # invert it so brightness is high in cell centres and dark at edges.
            values.append(1.0 - ratio)
    return values


def preset_leaves(nu, nv, n_leaves=60, seed=1):
    """Return seeded, softly blended random elliptical leaf shapes."""
    rng = random.Random(seed)
    leaves = []
    for _ in range(n_leaves):
        leaves.append((rng.random(), rng.random(),
                       rng.uniform(0.035, 0.13), rng.uniform(0.015, 0.065),
                       rng.uniform(0.0, 2.0 * math.pi)))
    values = []
    for j in range(nv):
        y = (j + 0.5) / float(nv)
        for i in range(nu):
            x = (i + 0.5) / float(nu)
            value = 0.0
            for cx, cy, rx, ry, angle in leaves:
                dx = x - cx
                dy = y - cy
                ca = math.cos(angle)
                sa = math.sin(angle)
                ex = (dx * ca + dy * sa) / rx
                ey = (-dx * sa + dy * ca) / ry
                blend = math.exp(-2.0 * (ex * ex + ey * ey))
                if blend > value:
                    value = blend
            values.append(value)
    return values


def _branch_segments(x, y, angle, length, level, depth, rng, segments):
    if level >= depth or length <= 0.0:
        return
    end_x = x + math.sin(angle) * length
    end_y = y + math.cos(angle) * length
    thickness = 0.035 * (0.78 ** level)
    segments.append((x, y, end_x, end_y, thickness))
    next_length = length * 0.72
    spread = 0.52
    _branch_segments(end_x, end_y, angle - spread + rng.uniform(-0.15, 0.15),
                     next_length, level + 1, depth, rng, segments)
    _branch_segments(end_x, end_y, angle + spread + rng.uniform(-0.15, 0.15),
                     next_length, level + 1, depth, rng, segments)


def _distance_to_segment(px, py, x1, y1, x2, y2):
    dx = x2 - x1
    dy = y2 - y1
    length_squared = dx * dx + dy * dy
    if length_squared <= 0.0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / length_squared
    t = min(1.0, max(0.0, t))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def preset_branches(nu, nv, depth=6, seed=1):
    """Return a seeded branching pattern growing upward from the grid bottom."""
    rng = random.Random(seed)
    segments = []
    _branch_segments(0.5, 0.0, 0.0, 0.30, 0, int(depth), rng, segments)
    values = []
    for j in range(nv):
        y = (j + 0.5) / float(nv)
        for i in range(nu):
            x = (i + 0.5) / float(nu)
            value = 0.0
            for x1, y1, x2, y2, thickness in segments:
                distance = _distance_to_segment(x, y, x1, y1, x2, y2)
                branch_value = math.exp(-distance / thickness)
                if branch_value > value:
                    value = branch_value
            values.append(value)
    return values


def hole_polygon(cx, cy, r, shape="circle", rotation=0.0):
    """Return a polygon approximation of a circular or hexagonal hole."""
    if shape == "hexagon":
        count = 6
    elif shape == "circle":
        count = 48
    else:
        raise ValueError("shape must be 'circle' or 'hexagon'.")
    points = []
    for i in range(count):
        angle = rotation + 2.0 * math.pi * i / float(count)
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def hole_area(radius, shape="circle"):
    """Return the area of a circular or regular hexagonal hole."""
    if shape == "hexagon":
        return (3.0 * math.sqrt(3.0) / 2.0) * radius * radius
    if shape == "circle":
        return math.pi * radius * radius
    raise ValueError("shape must be 'circle' or 'hexagon'.")


def adjust_values(values, contrast=1.0, gamma=1.0, invert=False):
    """Adjust flat 0..1 image values: contrast, gamma, optional inversion."""
    out = []
    for value in values:
        value = (value - 0.5) * contrast + 0.5
        value = min(1.0, max(0.0, value))
        value = value ** gamma
        if invert:
            value = 1.0 - value
        out.append(min(1.0, max(0.0, value)))
    return out


def blur_values(values, nu, nv, radius=1):
    """Box blur a flat row-major grid, with row zero at the bottom."""
    out = []
    radius = max(0, int(radius))
    for j in range(nv):
        for i in range(nu):
            total = 0.0
            count = 0
            first = None
            same = True
            for y in range(max(0, j - radius), min(nv, j + radius + 1)):
                for x in range(max(0, i - radius), min(nu, i + radius + 1)):
                    value = values[y * nu + x]
                    if first is None:
                        first = value
                    elif value != first:
                        same = False
                    total += value
                    count += 1
            if count and same:
                out.append(first)
            else:
                out.append(total / count if count else 0.0)
    return out


def blur_values_masked(values, nu, nv, radius=1, mask=None):
    """Box blur like blur_values, but only over cells where mask is True.

    Masked-out cells (e.g. outside a trimmed face) do not feed their
    neighbours and come back as 0.0. mask=None blurs every cell.
    """
    if mask is None:
        return blur_values(values, nu, nv, radius)
    out = []
    radius = max(0, int(radius))
    for j in range(nv):
        for i in range(nu):
            if not mask[j * nu + i]:
                out.append(0.0)
                continue
            total = 0.0
            count = 0
            first = None
            same = True
            for y in range(max(0, j - radius), min(nv, j + radius + 1)):
                for x in range(max(0, i - radius), min(nu, i + radius + 1)):
                    if not mask[y * nu + x]:
                        continue
                    value = values[y * nu + x]
                    if first is None:
                        first = value
                    elif value != first:
                        same = False
                    total += value
                    count += 1
            if count and same:
                out.append(first)
            else:
                out.append(total / count if count else 0.0)
    return out


def point_in_polygon(x, z, poly):
    """True if (x, z) is inside the polygon [(x, z), ...] (even-odd rule).

    The polygon may be open or closed (last point equal to the first).
    """
    inside = False
    count = len(poly)
    if count < 3:
        return False
    x1, z1 = poly[-1]
    for x2, z2 in poly:
        if (z1 > z) != (z2 > z):
            cross_x = x1 + (z - z1) * (x2 - x1) / (z2 - z1)
            if x < cross_x:
                inside = not inside
        x1, z1 = x2, z2
    return inside


def project_holes(positions, radii, sun_dir, wall_depth, floor_h,
                  room_width=None, screen_y=0.0, windows=None,
                  floor_levels=None):
    """Project wall holes onto the floor and return (x, y, rx, ry) ellipses.

    Wall coordinates are (x, z) on y=0. sun_dir points from the sun into the
    room, so valid directions have dy > 0 and dz < 0. floor_h is accepted as
    part of the room parameters; the floor is z=0 as defined by this model.

    room_width: if given, patches with any part outside 0..room_width
    (x - rx < 0 or x + rx > room_width) are dropped (the side walls of the
    room block them). Patches reaching past wall_depth (y + ry) are dropped.
    screen_y: y of the hole plane. Negative = a screen standing outside the
    wall (e.g. -0.3 for a screen 0.3 m in front of the facade). Patches that
    would land at y < 0 hit the ground outside the room and are dropped.
    windows: if given, a list of polygons [(x, z), ...] in wall coordinates.
    The ray from each hole centre must cross the facade plane (y=0) inside a
    window, otherwise the facade blocks it and the patch is dropped.
    None = no facade masking.
    floor_levels: if given, floor heights in wall coordinates (e.g.
    [0, 3, 6, 9]). A ray that crosses the facade at height z_hit lands on
    the highest level <= z_hit (dropped if there is none), and each patch is
    returned as (x, y, rx, ry, level). wall_depth and room_width apply per
    floor. None = one floor at z=0 and 4-tuples (old behaviour).
    """
    dx, dy, dz = sun_dir
    if dy <= 0.0 or dz >= 0.0:
        raise ValueError("sun_dir must point into the room and down (dy > 0, dz < 0).")
    if wall_depth < 0.0:
        raise ValueError("wall_depth must be non-negative.")
    if room_width is not None and room_width < 0.0:
        raise ValueError("room_width must be non-negative.")
    projected = []
    for position, radius in zip(positions, radii):
        if radius <= 0.0:
            continue
        x, z = position
        level = 0.0
        if windows is not None or floor_levels is not None:
            # Where the ray from the hole crosses the facade plane y=0.
            s = -float(screen_y) / dy
            hit_x = x + s * dx
            hit_z = z + s * dz
            if windows is not None and not any(
                    point_in_polygon(hit_x, hit_z, window) for window in windows):
                continue
            if floor_levels is not None:
                below = [lv for lv in floor_levels if lv <= hit_z]
                if not below:
                    continue
                level = float(max(below))
        t = (level - float(z)) / dz
        floor_y = screen_y + t * dy
        floor_x = x + t * dx
        # Axis-aligned radii of the projected circular patch's bounds.
        rx = radius * math.sqrt(1.0 + (dx / dz) ** 2)
        ry = radius * abs(dy / dz)
        if floor_y + ry > wall_depth or floor_y < 0.0:
            continue
        if room_width is not None and (floor_x - rx < 0.0 or
                                       floor_x + rx > room_width):
            continue
        if floor_levels is not None:
            projected.append((floor_x, floor_y, rx, ry, level))
        else:
            projected.append((floor_x, floor_y, rx, ry))
    return projected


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


def _openness(radii, area, shape="circle"):
    return sum(hole_area(r, shape) for r in radii) / area


def scale_to_openness(values, area, target, r_min, r_max,
                      area_mode=False, iterations=60, shape="circle"):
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
        if _openness(radii, area, shape) < target:
            lo = mid
        else:
            hi = mid
    radii = _radii_for_scale(values, hi, r_min, r_max, area_mode)
    return radii, _openness(radii, area, shape)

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
    if shape == "square":
        return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r),
                (cx - r, cy + r)]
    if shape == "hexagon":
        count = 6
    elif shape == "circle":
        count = 48
    else:
        raise ValueError("shape must be 'circle', 'hexagon' or 'square'.")
    points = []
    for i in range(count):
        angle = rotation + 2.0 * math.pi * i / float(count)
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def hole_area(radius, shape="circle"):
    """Return the area of a circular, regular hexagonal or square hole.

    For a square, radius is half the side.
    """
    if shape == "square":
        return 4.0 * radius * radius
    if shape == "hexagon":
        return (3.0 * math.sqrt(3.0) / 2.0) * radius * radius
    if shape == "circle":
        return math.pi * radius * radius
    raise ValueError("shape must be 'circle', 'hexagon' or 'square'.")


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
                  floor_levels=None, return_index=False):
    """Project wall holes onto the floor and return (x, y, rx, ry) ellipses.

    Wall coordinates are (x, z) on y=0. sun_dir points from the sun into the
    room, so valid directions have dy > 0 and dz < 0. floor_h is accepted as
    part of the room parameters; the floor is z=0 as defined by this model.

    room_width: if given, patches with any part outside 0..room_width
    (x - rx < 0 or x + rx > room_width) are dropped (the side walls of the
    room block them). Patches reaching past wall_depth (y + ry) are dropped.
    screen_y: y of the hole plane (a number, or one number per hole for a
    3D relief screen). Negative = a screen standing outside the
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
    return_index: if True, each tuple ends with the index of its hole.
    """
    dx, dy, dz = sun_dir
    if dy <= 0.0 or dz >= 0.0:
        raise ValueError("sun_dir must point into the room and down (dy > 0, dz < 0).")
    if wall_depth < 0.0:
        raise ValueError("wall_depth must be non-negative.")
    if room_width is not None and room_width < 0.0:
        raise ValueError("room_width must be non-negative.")
    per_hole_y = isinstance(screen_y, (list, tuple))
    projected = []
    for index, (position, radius) in enumerate(zip(positions, radii)):
        if radius <= 0.0:
            continue
        sy = float(screen_y[index]) if per_hole_y else float(screen_y)
        x, z = position
        level = 0.0
        if windows is not None or floor_levels is not None:
            # Where the ray from the hole crosses the facade plane y=0.
            s = -sy / dy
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
        floor_y = sy + t * dy
        floor_x = x + t * dx
        # Axis-aligned radii of the projected circular patch's bounds.
        rx = radius * math.sqrt(1.0 + (dx / dz) ** 2)
        ry = radius * abs(dy / dz)
        if floor_y + ry > wall_depth or floor_y < 0.0:
            continue
        if room_width is not None and (floor_x - rx < 0.0 or
                                       floor_x + rx > room_width):
            continue
        item = (floor_x, floor_y, rx, ry)
        if floor_levels is not None:
            item += (level,)
        if return_index:
            item += (index,)
        projected.append(item)
    return projected


def patch_outline(cx, cy, offsets, sun_dir):
    """Floor outline of a non-round opening (square hole, slat gap).

    offsets: the opening outline as (dx, dz) around its centre on the wall.
    A point dz higher on the wall travels further along the sun before it
    reaches the floor, so (dx, dz) lands at
    (dx - dz*sx/sz, -dz*sy/sz) from the patch centre (cx, cy).
    """
    sx, sy, sz = sun_dir
    return [(cx + dx - dz * sx / sz, cy - dz * sy / sz) for dx, dz in offsets]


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


# ---------------------------------------------------------------------------
# Materials, 3D relief and screen meshing helpers (plain math, no Rhino)
# ---------------------------------------------------------------------------

# Each material is a facade system with its own logic.
#   pattern: has holes          relief: has depth (moves in and out)
#   system : "sheet" (one continuous perforated sheet), "tiles" (separate
#            modules with joints), "slats" (vertical fins with gaps)
# Sizes in metres, density in kg/m3, colour as RGB.
MATERIALS = {
    "steel": {"pattern": True, "relief": False, "system": "sheet",
              "shape": None, "thickness": 0.003, "web": 0.010,
              "min_hole": 0.003, "joint": 0.0, "density": 7850.0,
              "colour": (72, 74, 78)},
    "aluminium": {"pattern": True, "relief": True, "system": "sheet",
                  "shape": None, "thickness": 0.003, "web": 0.010,
                  "min_hole": 0.003, "joint": 0.0, "density": 2700.0,
                  "colour": (198, 202, 207)},
    "ceramic": {"pattern": True, "relief": True, "system": "tiles",
                "shape": "square", "thickness": 0.06, "web": 0.03,
                "min_hole": 0.03, "joint": 0.012, "density": 1900.0,
                "colour": (186, 98, 62)},
    "wood": {"pattern": False, "relief": True, "system": "slats",
             "shape": None, "thickness": 0.10, "web": 0.0,
             "min_hole": 0.0, "joint": 0.0, "density": 500.0,
             "colour": (168, 120, 78)},
}


def material_preset(name):
    """Return a copy of the preset for a material name (case-insensitive)."""
    key = str(name).strip().lower()
    if key == "aluminum":
        key = "aluminium"
    if key not in MATERIALS:
        raise ValueError("material must be one of: " +
                         ", ".join(sorted(MATERIALS)))
    preset = dict(MATERIALS[key])
    preset["name"] = key
    return preset


def relief_from_values(values, nu, nv, smooth=1, sky_cut=1.0, invert=True,
                       mask=None):
    """Turn 0..1 image values into 0..1 relief (1 = furthest out).

    invert=True: dark = near = out (an AI depth PNG made by ai_depth.py has
    near leaves dark). Values at or above sky_cut (bright = far sky) stay
    flat (0). smooth: box blur radius in grid cells.
    """
    out = []
    for value in values:
        if value >= sky_cut:
            out.append(0.0)
        else:
            out.append(1.0 - value if invert else value)
    if smooth and smooth > 0:
        out = blur_values_masked(out, nu, nv, smooth, mask)
        # Smoothing flattens the range. Stretch it back with a soft curve
        # (tanh around the median): most cells use the full depth range, and
        # the extremes round off smoothly instead of being cut flat.
        cells = sorted(v for k, v in enumerate(out) if mask is None or mask[k])
        if cells:
            n = len(cells) - 1
            mid = cells[n // 2]
            spread = 0.5 * (cells[int(0.95 * n)] - cells[int(0.05 * n)])
            if spread > 1e-9:
                out = [0.5 + 0.5 * math.tanh((v - mid) / spread) for v in out]
    return clamp01(out)


def wave_values(positions, wavelength, angle_deg=0.0):
    """0..1 wave relief: 0.5 + 0.5 sin(2 pi s / wavelength).

    s runs along the direction angle_deg on the wall (0 = waves move along
    the wall, crests vertical; 90 = crests horizontal).
    """
    if wavelength <= 0.0:
        raise ValueError("wavelength must be greater than zero.")
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    return [0.5 + 0.5 * math.sin(2.0 * math.pi * (x * ca + z * sa) / wavelength)
            for x, z in positions]


def depths_from_relief(relief, relief_min, relief_max):
    """Map 0..1 relief to metres between relief_min and relief_max."""
    span = relief_max - relief_min
    return [relief_min + span * r for r in relief]


def corner_depths(depths, nu, nv, mask=None):
    """Depth at the (nu+1) x (nv+1) cell corners: mean of the touching cells.

    Row-major, row 0 at the bottom. Cells outside the mask are ignored.
    """
    out = []
    for cj in range(nv + 1):
        for ci in range(nu + 1):
            total, count = 0.0, 0
            for j in (cj - 1, cj):
                for i in (ci - 1, ci):
                    if 0 <= i < nu and 0 <= j < nv:
                        k = j * nu + i
                        if mask is None or mask[k]:
                            total += depths[k]
                            count += 1
            out.append(total / count if count else 0.0)
    return out


def _inner_radius(theta, r, shape):
    if shape == "hexagon":
        sector = math.pi / 3.0
        local = (theta % sector) - sector / 2.0
        return r * math.cos(sector / 2.0) / math.cos(local)
    if shape == "square":
        return r / max(abs(math.cos(theta)), abs(math.sin(theta)))
    return r


def cell_rings(hx, hz, r, shape="circle"):
    """Outer and inner rings of one perforated cell, centred on (0, 0).

    outer: 16 points on the cell rectangle (half sizes hx, hz), counter-
    clockwise from the bottom-left corner, corners included, 3 points per
    edge. Neighbouring cells share their edge points exactly.
    inner: 16 points of the hole in the same directions, or None if r <= 0.
    Quads (outer[m], outer[m+1], inner[m+1], inner[m]) mesh the cell.
    """
    outer = [(-hx, -hz)]
    for f in (-0.5, 0.0, 0.5):
        outer.append((f * hx, -hz))
    outer.append((hx, -hz))
    for f in (-0.5, 0.0, 0.5):
        outer.append((hx, f * hz))
    outer.append((hx, hz))
    for f in (0.5, 0.0, -0.5):
        outer.append((f * hx, hz))
    outer.append((-hx, hz))
    for f in (0.5, 0.0, -0.5):
        outer.append((-hx, f * hz))
    if r <= 0.0:
        return outer, None
    inner = []
    for ox, oz in outer:
        theta = math.atan2(oz, ox)
        rr = _inner_radius(theta, r, shape)
        inner.append((rr * math.cos(theta), rr * math.sin(theta)))
    return outer, inner


def bilinear(u, w, d00, d10, d01, d11):
    """Bilinear blend; u along x (0 left, 1 right), w along z (0 bottom)."""
    return (d00 * (1 - u) * (1 - w) + d10 * u * (1 - w) +
            d01 * (1 - u) * w + d11 * u * w)


def screen_weight(preset, face_area, achieved, slat_area=None):
    """Approximate screen weight in kg (solid area x thickness x density).

    For slats pass slat_area = number of slats x height x fin width (the fin
    depth is the preset thickness).
    """
    if preset["system"] == "slats":
        area = slat_area or 0.0
    else:
        area = face_area * max(0.0, 1.0 - achieved)
    return area * preset["thickness"] * preset["density"]
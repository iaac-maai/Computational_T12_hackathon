"""Rhino 8 Grasshopper Python 3 component script for KOMOREBI.

Inputs (name : type hint, access, default when empty)
  S            : Brep,     item, required  (BrepFace or a one-face Brep)
  source       : str,      item, "image"   ("image"/"cells"/"leaves"/"branches")
  img          : str,      item, none      (full image path; needed for "image")
  seed         : int,      item, 1         (preset random seed)
  NU           : int,      item, 40        (columns along the wall)
  NV           : int,      item, 20        (rows, bottom to top)
  contrast     : float,    item, 1.0
  gamma        : float,    item, 1.0
  invert       : bool,     item, False
  blur         : int,      item, 0         (box blur radius in grid cells)
  shape        : str,      item, "circle"  ("circle"/"hexagon")
  units_scale  : float,    item, 1.0       (1 for metres, 1000 for millimetres)
  openness     : float,    item, 0.30      (target open fraction, 0-1)
  gradient     : float,    item, 0.0       (0 = off, 1 = closed edge fully shut)
  closed_at    : str,      item, "top"     ("top"/"bottom")
  att_pts      : Point3d,  list, empty     (attractors, e.g. window centres)
  att_strength : float,    item, 0.6
  att_falloff  : float,    item, 0.8       (metres)
  web          : float,    item, 0.010     (metres of metal between holes)
  thickness    : float,    item, 0.003     (metres; min hole diameter)
  area_mode    : bool,     item, False     (True: hole area follows brightness)
  sun_dir      : Vector3d, item, none      (sun -> ground, e.g. Ladybug vector)
  room_depth   : float,    item, 5.0       (metres; light beyond it is dropped)
  room_width   : float,    item, wall width (metres; light whose centre falls
                                            outside 0..room_width from the
                                            wall's left edge, seen from
                                            outside, is dropped: side walls)
  flip_normal  : bool,     item, False     (True if the face normal points
                                            into the room instead of outside)
  screen_offset    : float, item, 0.0      (metres; moves the 3D screen along
                                            the outward normal, e.g. 0.3 to
                                            stand in front of a facade; light
                                            is projected from this plane)
  screen_thickness : float, item, 0.02     (metres; 3D screen thickness,
                                            extruded outward)
  build_screen     : bool,  item, False    (True builds the 3D screen; keep
                                            False while designing, it is slow)
  windows          : Curve, list, empty    (closed planar curves on the
                                            facade; light enters only where
                                            its ray crosses the facade inside
                                            a window. Empty = no masking)
  floor_levels     : float, list, empty    (metres above the facade bottom,
                                            e.g. 0, 3, 6, 9; a ray lands on
                                            the highest floor below where it
                                            crosses the facade. Empty = one
                                            floor at the facade bottom)
  context          : Brep/Mesh, list, empty (surrounding buildings; a hole
                                            whose ray back to the sun hits
                                            them is in shadow: no light)
All metre inputs are multiplied by units_scale.
Outputs: holes, radii, achieved_openness, hole_count, light, screen, info
  holes  : hole curves on the face itself (not moved by screen_offset)
  screen : closed perforated solid (Brep), planar faces only

Save the .gh file in the same folder as komorebi_core.py.
"""
import os
import sys
import math
import time

# ---- find komorebi_core.py: folder of the saved .gh file -------------------
# (__file__ is not reliable inside a GH component)
gh_path = ghenv.Component.OnPingDocument().FilePath  # noqa: F821 (GH global)
if not gh_path:
    raise ValueError("Save the .gh file next to komorebi_core.py first.")
core_folder = os.path.dirname(gh_path)
if core_folder not in sys.path:
    sys.path.append(core_folder)

import clr
clr.AddReference("System.Drawing")
from System.Drawing import Bitmap

import Rhino
import Rhino.Geometry as rg
import Rhino.Geometry.Intersect as rgi
from System.Collections.Generic import List
import komorebi_core as core

# Inputs that were not created on the component count as empty (None).
for _name in ["S", "source", "img", "seed", "NU", "NV", "contrast", "gamma",
              "invert", "blur", "shape", "units_scale", "openness", "gradient",
              "closed_at", "att_pts", "att_strength", "att_falloff", "web",
              "thickness", "area_mode", "sun_dir", "room_depth", "flip_normal",
              "room_width", "screen_offset", "screen_thickness",
              "build_screen", "windows", "floor_levels", "context"]:
    if _name not in globals():
        globals()[_name] = None

try:                         # pick up edits to the core without restarting Rhino
    import importlib
    importlib.reload(core)
except Exception:
    pass


def _num(x, default):
    return default if x is None else float(x)


def _int(x, default):
    return default if x is None else int(x)


def _text(x, default):
    return default if x is None or str(x).strip() == "" else str(x).strip().lower()


# Small vector helpers with explicit components (avoids relying on .NET
# struct operators / in-place methods through pythonnet).
def _v(x, y, z):
    return rg.Vector3d(x, y, z)


def _dot(a, b):
    return a.X * b.X + a.Y * b.Y + a.Z * b.Z


def _cross(a, b):
    return _v(a.Y * b.Z - a.Z * b.Y, a.Z * b.X - a.X * b.Z, a.X * b.Y - a.Y * b.X)


def _unit(a):
    length = math.sqrt(_dot(a, a))
    if length < 1e-12:
        return None
    return _v(a.X / length, a.Y / length, a.Z / length)


def _neg(a):
    return _v(-a.X, -a.Y, -a.Z)


def _offset(p, a, s, b=None, t=0.0):
    """Point p + a*s (+ b*t)."""
    x, y, z = p.X + a.X * s, p.Y + a.Y * s, p.Z + a.Z * s
    if b is not None:
        x, y, z = x + b.X * t, y + b.Y * t, z + b.Z * t
    return rg.Point3d(x, y, z)


Z_UP = _v(0.0, 0.0, 1.0)

# ---- defaults for empty inputs ---------------------------------------------
source = _text(source, "image")            # noqa: F821
seed = _int(seed, 1)                       # noqa: F821
NU = _int(NU, 40)                          # noqa: F821
NV = _int(NV, 20)                          # noqa: F821
contrast = _num(contrast, 1.0)             # noqa: F821
gamma = _num(gamma, 1.0)                   # noqa: F821
invert = bool(invert)                      # noqa: F821
blur = _int(blur, 0)                       # noqa: F821
shape = _text(shape, "circle")             # noqa: F821
openness = _num(openness, 0.30)            # noqa: F821
gradient = _num(gradient, 0.0)             # noqa: F821
att_strength = _num(att_strength, 0.6)     # noqa: F821
att_falloff = _num(att_falloff, 0.8)       # noqa: F821
web = _num(web, 0.010)                     # noqa: F821
thickness = _num(thickness, 0.003)         # noqa: F821
units_scale = _num(units_scale, 1.0)       # noqa: F821
room_depth = _num(room_depth, 5.0)         # noqa: F821
flip_normal = bool(flip_normal)            # noqa: F821
closed_at = "bottom" if _text(closed_at, "top") == "bottom" else "top"  # noqa: F821
area_mode = bool(area_mode)                # noqa: F821
room_width = None if room_width is None else float(room_width)  # noqa: F821
screen_offset = _num(screen_offset, 0.0)          # noqa: F821
screen_thickness = _num(screen_thickness, 0.02)   # noqa: F821
build_screen = bool(build_screen)                 # noqa: F821

if units_scale <= 0.0:
    raise ValueError("units_scale must be greater than zero.")
if room_width is not None and room_width <= 0.0:
    raise ValueError("room_width must be greater than zero (leave empty for "
                     "the wall width).")
if screen_thickness <= 0.0:
    raise ValueError("screen_thickness must be greater than zero.")
if source not in ("image", "cells", "leaves", "branches"):
    raise ValueError("source must be image, cells, leaves or branches.")
if shape not in ("circle", "hexagon"):
    raise ValueError("shape must be circle or hexagon.")

holes = []
radii = []
achieved_openness = 0.0
hole_count = 0
light = []
screen = None
info = "No surface provided."

if S is not None and NU > 0 and NV > 0:    # noqa: F821
    nu, nv = NU, NV
    if source == "image" and (not img or not os.path.isfile(str(img))):  # noqa: F821
        raise ValueError("Image not found (use a full path): " + str(img))  # noqa: F821

    # Accept a BrepFace directly or a Brep with exactly one face.
    if hasattr(S, "Faces"):                # noqa: F821
        if S.Faces.Count != 1:             # noqa: F821
            raise ValueError("S must be a Brep with exactly one face.")
        face = S.Faces[0]                  # noqa: F821
    else:
        face = S                           # noqa: F821
    face_brep = face.DuplicateFace(False)  # trimmed copy for area and bbox

    u_dom = face.Domain(0)
    v_dom = face.Domain(1)
    u_mid = u_dom.Mid
    v_mid = v_dom.Mid

    # Choose the parameter axis closest to world horizontal as wall width.
    eval_ok, center_point, derivatives = face.Evaluate(u_mid, v_mid, 1)
    if not eval_ok:
        raise ValueError("Could not evaluate face at its centre.")
    u_dir = derivatives[0]
    v_dir = derivatives[1]
    u_vertical = abs(u_dir.Z) / u_dir.Length if u_dir.Length > 0.0 else 0.0
    v_vertical = abs(v_dir.Z) / v_dir.Length if v_dir.Length > 0.0 else 0.0
    swap_axes = v_vertical < u_vertical
    h_dir = v_dir if swap_axes else u_dir      # parameter axis along the wall
    up_dir = u_dir if swap_axes else v_dir     # parameter axis up the wall

    # Width and height are lengths along the selected face parameter axes.
    if swap_axes:
        width = face.IsoCurve(1, u_mid).GetLength()
        height = face.IsoCurve(0, v_mid).GetLength()
    else:
        width = face.IsoCurve(0, v_mid).GetLength()
        height = face.IsoCurve(1, u_mid).GetLength()
    if width <= 0.0 or height <= 0.0:
        raise ValueError("Face must have non-zero width and height.")

    # Trimmed area (Compute(face) would pick the Surface overload = untrimmed).
    area_props = rg.AreaMassProperties.Compute(face_brep)
    if area_props is None or area_props.Area <= 0.0:
        raise ValueError("Could not compute a positive area for the face.")
    face_area = area_props.Area
    area_props.Dispose()

    # ---- wall frame: outward normal, x along the wall, z up -----------------
    # BrepFace.NormalAt ignores OrientationIsReversed, so apply it here.
    def _outward_normal(u, v):
        n = face.NormalAt(u, v)
        if face.OrientationIsReversed:
            n = _neg(n)
        if flip_normal:
            n = _neg(n)
        return n

    normal = _outward_normal(u_mid, v_mid)
    normal_h = _unit(_v(normal.X, normal.Y, 0.0))   # None for a horizontal face
    if normal_h is not None:
        into_room = _neg(normal_h)                  # local +y
        x_axis = _cross(into_room, Z_UP)            # local +x (right, seen from outside)
    else:
        into_room = None
        x_axis = None

    # Orient the grid so row 0 is at the bottom and column 0 is on the left
    # when seen from outside (fixes upside-down / mirrored images).
    flip_v = up_dir.Z < 0.0
    flip_h = x_axis is not None and _dot(h_dir, x_axis) < 0.0

    def _grid_to_param(hn, vn):
        if flip_h:
            hn = 1.0 - hn
        if flip_v:
            vn = 1.0 - vn
        un, wn = (vn, hn) if swap_axes else (hn, vn)
        return u_dom.ParameterAt(un), v_dom.ParameterAt(wn)

    def _param_to_grid(u, v):
        un = u_dom.NormalizedParameterAt(u)
        wn = v_dom.NormalizedParameterAt(v)
        hn, vn = (wn, un) if swap_axes else (un, wn)
        if flip_h:
            hn = 1.0 - hn
        if flip_v:
            vn = 1.0 - vn
        return hn, vn

    # ---- sample grid -------------------------------------------------------
    heights, positions, sample_uv, sample_pts = [], [], [], []
    world_z = []
    valid_samples = []
    for j in range(nv):
        vertical_n = (j + 0.5) / nv        # 0 bottom, 1 top
        for i in range(nu):
            horizontal_n = (i + 0.5) / nu
            u, v = _grid_to_param(horizontal_n, vertical_n)
            point = face.PointAt(u, v)
            relation = face.IsPointOnFace(u, v)
            valid_samples.append(relation != rg.PointFaceRelation.Exterior)
            world_z.append(point.Z)
            heights.append(0.0)  # filled from world Z after finding face bounds
            positions.append((horizontal_n * width, vertical_n * height))
            sample_uv.append((u, v))
            sample_pts.append(point)

    # ---- raw values: image or preset (row-major, row 0 at the bottom) ------
    if source == "image":
        values = []
        bitmap = Bitmap(str(img))          # noqa: F821
        try:
            iw, ih = bitmap.Width, bitmap.Height
            for j in range(nv):
                vertical_n = (j + 0.5) / nv
                for i in range(nu):
                    horizontal_n = (i + 0.5) / nu
                    px = min(iw - 1, int(horizontal_n * iw))
                    py = min(ih - 1, int((1.0 - vertical_n) * ih))
                    c = bitmap.GetPixel(px, py)
                    values.append((0.299 * c.R + 0.587 * c.G + 0.114 * c.B) / 255.0)
        finally:
            bitmap.Dispose()
    elif source == "cells":
        values = core.preset_cells(nu, nv, seed=seed)
    elif source == "leaves":
        values = core.preset_leaves(nu, nv, seed=seed)
    else:
        values = core.preset_branches(nu, nv, seed=seed)

    # Normalize gradient height against the world-Z extent of the trimmed face.
    face_bbox = face_brep.GetBoundingBox(True)
    if not face_bbox.IsValid:
        raise ValueError("Could not compute the trimmed face bounding box.")
    min_z = face_bbox.Min.Z
    max_z = face_bbox.Max.Z
    z_span = max_z - min_z
    for index in range(len(heights)):
        if valid_samples[index] and z_span > 0.0:
            heights[index] = (world_z[index] - min_z) / z_span

    # ---- logic (same order as test_preview.py) ------------------------------
    values = core.adjust_values(values, contrast, gamma, invert)
    if blur > 0:
        # Cells outside the trimmed face neither feed nor receive the blur.
        values = core.blur_values_masked(values, nu, nv, blur, valid_samples)
    values = core.apply_gradient(values, heights, gradient, closed_at)

    attractors = []
    for p in (att_pts or []):              # noqa: F821
        if hasattr(p, "Location"):
            p = p.Location
        ok, pu, pv = face.ClosestPoint(p)
        if ok:
            hn, vn = _param_to_grid(pu, pv)
            attractors.append((hn * width, vn * height))
    if attractors:
        values = core.apply_attractors(values, positions, attractors,
                                       att_strength, att_falloff * units_scale)
    values = core.clamp01(values)
    for index in range(len(values)):
        if not valid_samples[index]:
            values[index] = 0.0

    cell, r_min, r_max = core.hole_limits(
        width, height, nu, nv, web * units_scale, thickness * units_scale,
        0.005 * units_scale)
    radii, achieved = core.scale_to_openness(values, face_area, openness,
                                             r_min, r_max, area_mode,
                                             shape=shape)
    achieved_openness = round(achieved * 100.0, 1)

    # ---- hole curves: local frame per sample (x along wall, y up the wall) --
    hole_centres = []
    for (u, v), point, r, ok_sample in zip(sample_uv, sample_pts, radii,
                                           valid_samples):
        if r <= 0.0 or not ok_sample:
            continue
        n_p = _outward_normal(u, v)
        x_p = _unit(_cross(Z_UP, n_p))
        if x_p is None:                      # horizontal spot: use the wall x
            x_p = x_axis if x_axis is not None else _unit(h_dir)
        y_p = _cross(n_p, x_p)
        plane = rg.Plane(point, x_p, y_p)
        if shape == "circle":
            holes.append(rg.ArcCurve(rg.Circle(plane, r)))
        else:
            polyline = rg.Polyline()
            corners = core.hole_polygon(0.0, 0.0, r, "hexagon")
            for cx, cy in corners + [corners[0]]:
                polyline.Add(plane.PointAt(cx, cy))
            holes.append(rg.PolylineCurve(polyline))
        hole_centres.append((point, r))
        hole_count += 1

    # ---- 3D screen: planar face with holes, offset, extruded into a solid ---
    doc = Rhino.RhinoDoc.ActiveDoc
    tol = doc.ModelAbsoluteTolerance if doc is not None else 0.001 * units_scale
    offset_m = screen_offset * units_scale
    if not build_screen:
        screen_note = "Screen: off (set build_screen to True to build it)."
    elif not face.IsPlanar(tol):
        screen_note = ("Screen: skipped, the face is curved (only planar faces "
                       "get a 3D screen).")
    else:
        t_start = time.perf_counter()
        # Outer boundary plus any inner trims (e.g. window openings).
        loops = [loop.To3dCurve() for loop in face_brep.Loops]
        curves = List[rg.Curve]()
        for loop_curve in loops:
            curves.Add(loop_curve)
        # A hole that touches a trim edge would break the planar face: skip it
        # in the screen (it stays in the holes output).
        cut_edge = 0
        for hole_curve, (centre, r) in zip(holes, hole_centres):
            touches = False
            for loop_curve in loops:
                ok, t = loop_curve.ClosestPoint(centre)
                if ok and centre.DistanceTo(loop_curve.PointAt(t)) < r + tol:
                    touches = True
                    break
            if touches:
                cut_edge += 1
            else:
                curves.Add(hole_curve)
        planar = rg.Brep.CreatePlanarBreps(curves, tol)
        solids = []
        if planar:
            move = rg.Transform.Translation(_v(normal.X * offset_m,
                                               normal.Y * offset_m,
                                               normal.Z * offset_m))
            depth = screen_thickness * units_scale
            path = rg.LineCurve(rg.Point3d(0.0, 0.0, 0.0),
                                rg.Point3d(normal.X * depth, normal.Y * depth,
                                           normal.Z * depth))
            for plate in planar:
                plate.Transform(move)
                solid = plate.Faces[0].CreateExtrusion(path, True)
                if solid is None:
                    continue
                if solid.SolidOrientation == rg.BrepSolidOrientation.Inward:
                    solid.Flip()
                solids.append(solid)
        build_s = time.perf_counter() - t_start
        if not solids:
            screen_note = ("Screen: failed to build ({} hole curves). Check that "
                           "the hole curves do not overlap.".format(
                               curves.Count - len(loops)))
        else:
            screen = solids[0] if len(solids) == 1 else solids
            closed = all(s.IsSolid for s in solids)
            screen_note = ("Screen: {} perforated solid(s), {} holes, offset {:.4g}, "
                           "thickness {:.4g}, closed: {}; built in {:.2f} s.".format(
                               len(solids), curves.Count - len(loops),
                               offset_m, screen_thickness * units_scale,
                               closed, build_s))
            if len(planar) != 1:
                screen_note += (" Expected 1 planar face, got {}.".format(
                    len(planar)))
        if cut_edge:
            screen_note += (" {} holes touch the face edge and are left out "
                            "of the screen.".format(cut_edge))
        if build_s > 3.0:
            screen_note += (" Slow: keep build_screen False while designing "
                            "and turn it on for the final model.")

    # ---- sun: light patches on a floor at the face's lowest Z --------------
    sun_note = "Sun: no sun_dir given."
    has_sun = (sun_dir is not None and          # noqa: F821
               _unit(sun_dir) is not None)      # noqa: F821
    if has_sun and x_axis is None:
        sun_note = "Sun: face is horizontal, no wall frame for projection."
    elif has_sun:
        sun = _unit(sun_dir)                    # noqa: F821
        local_sun = (_dot(sun, x_axis), _dot(sun, into_room), sun.Z)
        if local_sun[2] >= 0.0:
            sun_note = ("Sun: sun_dir points up. It must point from the sun "
                        "to the ground (Ladybug sun vectors do).")
        elif local_sun[1] <= 0.0:
            sun_note = ("Sun: sun is behind the wall (no light enters). If the "
                        "sun should hit this facade, toggle flip_normal.")
        else:
            centre_floor = rg.Point3d(center_point.X, center_point.Y, min_z)

            def _wall_x(p):
                return _dot(_v(p.X - centre_floor.X, p.Y - centre_floor.Y, 0.0),
                            x_axis)

            # Left edge of the trimmed face (seen from outside) = room x 0.
            edge_pts = [vertex.Location for vertex in face_brep.Vertices]
            outer = face.OuterLoop.To3dCurve()
            for t in outer.DivideByCount(200, True) or []:
                edge_pts.append(outer.PointAt(t))
            left_x = min(_wall_x(p) for p in edge_pts)
            floor_origin = _offset(centre_floor, x_axis, left_x)
            room_w = width if room_width is None else room_width * units_scale

            # Light starts at the offset screen plane, not the wall itself.
            screen_y = -offset_m * math.sqrt(normal.X ** 2 + normal.Y ** 2)

            # Context (surrounding buildings): one joined mesh, built once.
            t_context = time.perf_counter()
            context_mesh, bad_context = None, 0
            for geo in (context or []):            # noqa: F821
                if geo is None:
                    continue
                if isinstance(geo, rg.Extrusion) or isinstance(geo, rg.Surface):
                    geo = geo.ToBrep()
                if isinstance(geo, rg.Mesh):
                    parts = [geo]
                elif isinstance(geo, rg.Brep):
                    parts = rg.Mesh.CreateFromBrep(
                        geo, rg.MeshingParameters.FastRenderMesh) or []
                else:
                    bad_context += 1
                    continue
                for part in parts:
                    if context_mesh is None:
                        context_mesh = rg.Mesh()
                    context_mesh.Append(part)
            min_hit = 0.05 * units_scale
            shadowed = 0
            back_to_sun = _neg(sun)

            wall_pos, wall_r = [], []
            for (u, v), point, r, ok_sample in zip(sample_uv, sample_pts, radii,
                                                   valid_samples):
                if r <= 0.0 or not ok_sample:
                    continue
                if offset_m != 0.0:
                    point = _offset(point, _outward_normal(u, v), offset_m)
                if context_mesh is not None:
                    # Trace back towards the sun; a hit means the hole is in
                    # the shadow of the context and lets no light in.
                    hit = rgi.Intersection.MeshRay(
                        context_mesh, rg.Ray3d(point, back_to_sun))
                    if 0.0 <= hit <= min_hit:
                        # Too close (e.g. own facade in context): look on.
                        start = _offset(point, back_to_sun, min_hit)
                        hit = rgi.Intersection.MeshRay(
                            context_mesh, rg.Ray3d(start, back_to_sun))
                        if hit >= 0.0:
                            hit += min_hit
                    if hit > min_hit:
                        shadowed += 1
                        continue
                wall_pos.append((_wall_x(point) - left_x, point.Z - min_z))
                wall_r.append(r)
            context_s = time.perf_counter() - t_context
            # Windows: closed planar curves on the facade -> wall (x, z).
            window_polys, bad_windows = [], 0
            for curve in (windows or []):          # noqa: F821
                if curve is None or not curve.IsClosed or not curve.IsPlanar(tol):
                    bad_windows += 1
                    continue
                ok, polyline = curve.TryGetPolyline()
                if ok:
                    pts = list(polyline)
                else:
                    pts = [curve.PointAt(t) for t in curve.DivideByCount(64, True)]
                window_polys.append([(_wall_x(p) - left_x, p.Z - min_z)
                                     for p in pts])
            # Floor heights above the facade bottom (min_z), in metres.
            levels = [float(lv) * units_scale for lv in (floor_levels or [])
                      if lv is not None]                       # noqa: F821
            patches = core.project_holes(wall_pos, wall_r, local_sun,
                                         room_depth * units_scale, z_span,
                                         room_width=room_w, screen_y=screen_y,
                                         windows=window_polys or None,
                                         floor_levels=levels or None)
            for patch in patches:
                fx, fy, rx, ry = patch[:4]
                level = patch[4] if len(patch) > 4 else 0.0
                centre = _offset(floor_origin, x_axis, fx, into_room, fy)
                if level:
                    centre = _offset(centre, Z_UP, level)
                plane = rg.Plane(centre, x_axis, into_room)
                light.append(rg.Ellipse(plane, rx, ry).ToNurbsCurve())
            if levels:
                per_floor = {}
                for patch in patches:
                    per_floor[patch[4]] = per_floor.get(patch[4], 0) + 1
                floors_text = ", ".join(
                    "Z={:.3f}: {}".format(min_z + lv, per_floor.get(lv, 0))
                    for lv in sorted(set(levels)))
                sun_note = ("Sun: {} light patches on {} floors ({}) "
                            "(room width {:.3f}, from screen offset {:.4g})."
                            ).format(len(light), len(set(levels)), floors_text,
                                     room_w, offset_m)
            else:
                sun_note = ("Sun: {} light patches on the floor at Z={:.3f} "
                            "(room width {:.3f}, from screen offset {:.4g})."
                            ).format(len(light), min_z, room_w, offset_m)
            if window_polys:
                sun_note += " Masked by {} window(s).".format(len(window_polys))
            if bad_windows:
                sun_note += (" {} window curve(s) skipped (not closed and "
                             "planar).".format(bad_windows))
                if not window_polys:
                    sun_note += " No valid windows: light is not masked."
            if context_mesh is not None:
                sun_note += (" Context: {} holes in shadow (mesh {} faces, "
                             "{:.2f} s).".format(shadowed,
                                                 context_mesh.Faces.Count,
                                                 context_s))
            if bad_context:
                sun_note += (" {} context item(s) skipped (not a Brep or "
                             "Mesh).".format(bad_context))

    skipped = sum(1 for ok_sample in valid_samples if not ok_sample)
    planar_note = "" if face.IsPlanar() else (
        " Face is curved: frame and sun use the face centre (approximate).")
    info = ("Source: {}; shape: {}; holes: {}; samples outside the trim: {}.\n"
            "Width: {:.3f} model units; height: {:.3f} model units; "
            "area: {:.3f} model units^2. Hole radius {:.4g}-{:.4g}.\n"
            "Unit note: web, thickness, att_falloff, room_depth, room_width, "
            "screen_offset and screen_thickness are multiplied by "
            "units_scale={:.6g} (use 1000 for mm models).\n"
            "{}{}\n{}").format(
                source, shape, hole_count, skipped, width, height, face_area,
                r_min, r_max, units_scale, sun_note, planar_note, screen_note)
    if achieved < openness - 0.005:
        info += ("\nTarget openness not reachable with this grid/web; "
                 "use more cells or a smaller web.")

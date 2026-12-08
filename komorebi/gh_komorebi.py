"""Rhino 8 Grasshopper Python 3 component script for KOMOREBI.

A photo (or AI depth map) becomes a 3D facade screen in one of four
material systems:
  steel     : flat perforated sheet          (pattern only)
  aluminium : perforated sheet with relief   (pattern + depth)
  ceramic   : lattice of tiles with holes,   (pattern + depth, stepped)
              each tile pushed out by the relief
  wood      : vertical fins with gaps,       (depth only)
              each fin follows the relief

Inputs (name : type hint, access, default when empty)
  S            : Brep,     item, required  (planar facade: BrepFace or a
                                            one-face Brep)
  material     : str,      item, "aluminium" (steel/aluminium/ceramic/wood)
  source       : str,      item, "image"   ("photo": any photo, AI depth is
                                            made automatically; "image": a
                                            ready grey image; or the presets
                                            "cells"/"leaves"/"branches")
  img          : str,      item, none      (full image path; for "image")
  seed         : int,      item, 1         (preset random seed)
  NU           : int,      item, 40        (columns along the wall; for wood
                                            = number of fins)
  NV           : int,      item, 20        (rows, bottom to top)
  contrast     : float,    item, 1.0
  gamma        : float,    item, 1.0
  invert       : bool,     item, False
  blur         : int,      item, 0         (box blur of the pattern, cells)
  shape        : str,      item, "circle"  ("circle"/"hexagon"; steel and
                                            aluminium only, ceramic = square)
  units_scale  : float,    item, 1.0       (1 for metres, 1000 for mm)
  openness     : float,    item, 0.30      (target open fraction, 0-1)
  gradient     : float,    item, 0.0
  closed_at    : str,      item, "top"     ("top"/"bottom")
  att_pts      : Point3d,  list, empty     (attractors)
  att_strength : float,    item, 0.6
  att_falloff  : float,    item, 0.8       (m)
  web          : float,    item, material  (m between holes; empty = preset)
  thickness    : float,    item, material  (m, min hole diameter; empty =
                                            preset)
  area_mode    : bool,     item, False
  relief       : str,      item, "image"   ("image"/"wave"/"none"; ignored
                                            for steel = always flat)
  relief_min   : float,    item, 0.0       (m out from the screen plane)
  relief_max   : float,    item, 0.4       (m out from the screen plane)
  relief_smooth: int,      item, 2         (blur of the relief, cells)
  sky_cut      : float,    item, 0.9       (image values >= this stay flat:
                                            the bright sky; 1.0 = off)
  relief_invert: bool,     item, True      (True: dark = near = out, as in
                                            the ai_depth.py PNG)
  wave_length  : float,    item, 4.0       (m, for relief "wave")
  wave_angle   : float,    item, 0.0       (deg; 0 = vertical crests)
  edge_fade    : float,    item, 1.0       (m; relief eases to flat near the
                                            screen edges; 0 = off)
  sun_dir      : Vector3d, item, none      (sun -> ground, Ladybug vector)
  room_depth   : float,    item, 5.0       (m)
  room_width   : float,    item, wall width (m)
  flip_normal  : bool,     item, False
  screen_offset    : float, item, 0.4      (m; base plane of the screen in
                                            front of the facade. Relief goes
                                            further out from here)
  screen_thickness : float, item, material (m; sheet/tile thickness or fin
                                            depth; empty = preset)
  build_screen     : bool,  item, False    (True builds the 3D mesh screen)
  windows          : Curve, list, empty    (glass areas on the facade; empty
                                            = full glass facade, no masking)
  floor_levels     : float, list, empty    (m above the facade bottom)
  context          : Brep/Mesh, list, empty (No Type Hint; buildings, trees)
All metre inputs are multiplied by units_scale.
Outputs: holes, radii, achieved_openness, hole_count, light, screen,
         colour, info
  holes  : hole outlines on the screen (closed polylines)
  screen : closed mesh of the screen (only if build_screen is True)
  colour : material colour, for a Custom Preview / Create Material

Save the .gh file in the same folder as komorebi_core.py.
"""
import os
import sys
import math
import time
import subprocess

# Folder with komorebi_core.py / ai_depth.py: next to the .gh file, or the
# repo folder below (so the component also works as a User Object in any file).
KOMOREBI_HOME = globals().get("_KOMOREBI_DIR") or r"C:\Users\barsb\grasshopper\Computational_T12_hackathon\komorebi"
gh_path = ghenv.Component.OnPingDocument().FilePath  # noqa: F821 (GH global)
core_folder = os.path.dirname(gh_path) if gh_path else ""
if not os.path.isfile(os.path.join(core_folder, "komorebi_core.py")):
    core_folder = KOMOREBI_HOME
if not os.path.isfile(os.path.join(core_folder, "komorebi_core.py")):
    raise ValueError("komorebi_core.py not found. Save the .gh next to it or "
                     "fix KOMOREBI_HOME in gh_komorebi.py.")
if core_folder not in sys.path:
    sys.path.append(core_folder)

import clr
clr.AddReference("System.Drawing")
from System.Drawing import Bitmap, Color

import Rhino
import scriptcontext as sc
import Rhino.Geometry as rg
import Rhino.Geometry.Intersect as rgi
import komorebi_core as core

_INPUTS = set()
for _p in ghenv.Component.Params.Input:                    # noqa: F821
    _INPUTS.add(_p.NickName)
    _INPUTS.add(_p.Name)

for _name in ["S", "material", "source", "img", "seed", "NU", "NV",
              "contrast", "gamma", "invert", "blur", "shape", "units_scale",
              "openness", "gradient", "closed_at", "att_pts", "att_strength",
              "att_falloff", "web", "thickness", "area_mode", "relief",
              "relief_min", "relief_max", "relief_smooth", "sky_cut",
              "relief_invert", "wave_length", "wave_angle", "sun_dir",
              "room_depth", "flip_normal", "room_width", "screen_offset",
              "screen_thickness", "build_screen", "windows", "floor_levels",
              "context", "edge_fade"]:
    # Variables keep their value between runs, so anything that is not an
    # input of this component is reset here (otherwise an old value sticks).
    if _name not in _INPUTS:
        globals()[_name] = None

# Friendlier input names (Facade / Columns / Rows) work too.
for _new, _old in (("Facade", "S"), ("Columns", "NU"), ("Rows", "NV")):
    if _new in _INPUTS:
        globals()[_old] = globals().get(_new)

try:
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
    x, y, z = p.X + a.X * s, p.Y + a.Y * s, p.Z + a.Z * s
    if b is not None:
        x, y, z = x + b.X * t, y + b.Y * t, z + b.Z * t
    return rg.Point3d(x, y, z)


Z_UP = _v(0.0, 0.0, 1.0)
THIN_SHEET = 0.01      # m; thinner sheets are shown as one surface (speed)
CONTEXT_REACH = 60.0   # m; context further away is ignored (speed)

# ---- defaults -------------------------------------------------------------
preset = core.material_preset(_text(material, "aluminium"))       # noqa: F821
source = _text(source, "image")                                    # noqa: F821
seed = _int(seed, 1)                                               # noqa: F821
NU = _int(NU, 40)                                                  # noqa: F821
NV = _int(NV, 20)                                                  # noqa: F821
contrast = _num(contrast, 1.0)                                     # noqa: F821
gamma = _num(gamma, 1.0)                                           # noqa: F821
invert = bool(invert)                                              # noqa: F821
blur = _int(blur, 0)                                               # noqa: F821
shape = preset["shape"] or _text(shape, "circle")                  # noqa: F821
units_scale = _num(units_scale, 1.0)                               # noqa: F821
openness = _num(openness, 0.30)                                    # noqa: F821
gradient = _num(gradient, 0.0)                                     # noqa: F821
att_strength = _num(att_strength, 0.6)                             # noqa: F821
att_falloff = _num(att_falloff, 0.8)                               # noqa: F821
web = _num(web, preset["web"])                                     # noqa: F821
thickness = _num(thickness, preset["min_hole"])                    # noqa: F821
area_mode = bool(area_mode)                                        # noqa: F821
relief = _text(relief, "image")                                    # noqa: F821
relief_min = _num(relief_min, 0.0)                                 # noqa: F821
relief_max = _num(relief_max, 0.4)                                 # noqa: F821
relief_smooth = _int(relief_smooth, 2)                             # noqa: F821
sky_cut = _num(sky_cut, 0.9)                                       # noqa: F821
relief_invert = True if relief_invert is None else bool(relief_invert)  # noqa: F821
wave_length = _num(wave_length, 4.0)                               # noqa: F821
wave_angle = _num(wave_angle, 0.0)                                 # noqa: F821
room_depth = _num(room_depth, 5.0)                                 # noqa: F821
flip_normal = bool(flip_normal)                                    # noqa: F821
closed_at = "bottom" if _text(closed_at, "top") == "bottom" else "top"  # noqa: F821
room_width = None if room_width is None else float(room_width)     # noqa: F821
screen_offset = _num(screen_offset, 0.4)                           # noqa: F821
screen_thickness = _num(screen_thickness, preset["thickness"])     # noqa: F821
build_screen = bool(build_screen)                                  # noqa: F821
edge_fade = _num(edge_fade, 1.0)                                   # noqa: F821

if units_scale <= 0.0:
    raise ValueError("units_scale must be greater than zero.")
if screen_thickness <= 0.0:
    raise ValueError("screen_thickness must be greater than zero.")
if source not in ("photo", "image", "cells", "leaves", "branches"):
    raise ValueError("source must be photo, image, cells, leaves or branches.")
if shape not in ("circle", "hexagon", "square"):
    raise ValueError("shape must be circle or hexagon.")
if relief not in ("image", "wave", "none"):
    raise ValueError("relief must be image, wave or none.")
if not preset["relief"]:
    relief = "none"                      # steel: always flat
if relief_max < relief_min:
    raise ValueError("relief_max must be >= relief_min.")

holes = []
radii = []
achieved_openness = 0.0
hole_count = 0
light = []
screen = None
c = preset["colour"]
colour = Color.FromArgb(c[0], c[1], c[2])
info = "No surface provided."

if S is not None and NU > 0 and NV > 0:                            # noqa: F821
    nu, nv = NU, NV
    if source in ("photo", "image") and (not img or not os.path.isfile(str(img))):  # noqa: F821
        raise ValueError("Image not found (use a full path): " + str(img))  # noqa: F821
    img_path = str(img) if img else ""                              # noqa: F821
    depth_note = ""
    if source == "photo":
        # AI step: Depth Anything V2 (ai_depth.py, run in the repo's .venv).
        # The depth map is saved as <photo>_depth.png and reused next time.
        stem = os.path.splitext(img_path)[0]
        depth_png = stem + "_depth.png"
        if (os.path.isfile(depth_png) and
                os.path.getmtime(depth_png) >= os.path.getmtime(img_path)):
            depth_note = "AI depth: reused " + os.path.basename(depth_png) + "."
        else:
            venv_py = os.path.join(os.path.dirname(core_folder), ".venv",
                                   "Scripts", "python.exe")
            if not os.path.isfile(venv_py):
                raise ValueError("Python venv not found: " + venv_py)
            t_ai = time.perf_counter()
            # Rhino's own Python settings must not leak into the venv
            # (they make numpy fail to import), so pass a clean environment.
            clean_env = dict((k, v) for k, v in os.environ.items()
                             if not k.upper().startswith("PYTHON"))
            run = subprocess.run([venv_py, os.path.join(core_folder, "ai_depth.py"),
                                  img_path, "-o", depth_png],
                                 cwd=core_folder, capture_output=True, text=True,
                                 timeout=600, env=clean_env)
            if run.returncode != 0 or not os.path.isfile(depth_png):
                raise ValueError("ai_depth.py failed:\n" + (run.stderr or "")[-800:])
            depth_note = "AI depth: made {} in {:.0f} s.".format(
                os.path.basename(depth_png), time.perf_counter() - t_ai)
        img_path = depth_png

    if hasattr(S, "Faces"):                                         # noqa: F821
        if S.Faces.Count != 1:                                      # noqa: F821
            raise ValueError("S must be a Brep with exactly one face.")
        face = S.Faces[0]                                           # noqa: F821
    else:
        face = S                                                    # noqa: F821
    face_brep = face.DuplicateFace(False)

    doc = Rhino.RhinoDoc.ActiveDoc
    tol = doc.ModelAbsoluteTolerance if doc is not None else 0.001 * units_scale
    if not face.IsPlanar(tol):
        raise ValueError("The facade must be planar (one flat face).")

    u_dom = face.Domain(0)
    v_dom = face.Domain(1)
    u_mid = u_dom.Mid
    v_mid = v_dom.Mid
    eval_ok, center_point, derivatives = face.Evaluate(u_mid, v_mid, 1)
    if not eval_ok:
        raise ValueError("Could not evaluate face at its centre.")
    u_dir = derivatives[0]
    v_dir = derivatives[1]
    u_vertical = abs(u_dir.Z) / u_dir.Length if u_dir.Length > 0.0 else 0.0
    v_vertical = abs(v_dir.Z) / v_dir.Length if v_dir.Length > 0.0 else 0.0
    swap_axes = v_vertical < u_vertical
    h_dir = v_dir if swap_axes else u_dir
    up_dir = u_dir if swap_axes else v_dir

    area_props = rg.AreaMassProperties.Compute(face_brep)
    if area_props is None or area_props.Area <= 0.0:
        raise ValueError("Could not compute a positive area for the face.")
    face_area = area_props.Area
    area_props.Dispose()

    def _outward_normal(u, v):
        n = face.NormalAt(u, v)
        if face.OrientationIsReversed:
            n = _neg(n)
        if flip_normal:
            n = _neg(n)
        return n

    normal = _outward_normal(u_mid, v_mid)
    normal_h = _unit(_v(normal.X, normal.Y, 0.0))
    if normal_h is None:
        raise ValueError("The facade must be vertical (not a roof).")
    into_room = _neg(normal_h)                  # local +y
    x_axis = _cross(into_room, Z_UP)            # local +x (right, from outside)

    flip_v = up_dir.Z < 0.0
    flip_h = _dot(h_dir, x_axis) < 0.0

    def _grid_to_param(hn, vn):
        if flip_h:
            hn = 1.0 - hn
        if flip_v:
            vn = 1.0 - vn
        un, wn = (vn, hn) if swap_axes else (hn, vn)
        return u_dom.ParameterAt(un), v_dom.ParameterAt(wn)

    # ---- wall frame: origin = bottom-left of the face, seen from outside ---
    face_bbox = face_brep.GetBoundingBox(True)
    min_z = face_bbox.Min.Z
    max_z = face_bbox.Max.Z
    height = max_z - min_z
    centre_floor = rg.Point3d(center_point.X, center_point.Y, min_z)

    def _wall_x(p):
        return _dot(_v(p.X - centre_floor.X, p.Y - centre_floor.Y, 0.0), x_axis)

    edge_pts = [vertex.Location for vertex in face_brep.Vertices]
    outer_loop = face.OuterLoop.To3dCurve()
    for t in outer_loop.DivideByCount(200, True) or []:
        edge_pts.append(outer_loop.PointAt(t))
    left_x = min(_wall_x(p) for p in edge_pts)
    right_x = max(_wall_x(p) for p in edge_pts)
    width = right_x - left_x
    if width <= 0.0 or height <= 0.0:
        raise ValueError("Face must have non-zero width and height.")
    origin = _offset(centre_floor, x_axis, left_x)

    def _world(x, z, d):
        """Wall coordinates (x along, z up, d out of the facade) -> world."""
        return rg.Point3d(origin.X + x_axis.X * x + normal_h.X * d,
                          origin.Y + x_axis.Y * x + normal_h.Y * d,
                          origin.Z + z)

    cw = width / nu
    ch = height / nv

    # ---- sample grid (cell centres) ----------------------------------------
    positions, heights, valid = [], [], []
    for j in range(nv):
        vn = (j + 0.5) / nv
        for i in range(nu):
            hn = (i + 0.5) / nu
            u, v = _grid_to_param(hn, vn)
            valid.append(face.IsPointOnFace(u, v) != rg.PointFaceRelation.Exterior)
            positions.append((hn * width, vn * height))
            heights.append(vn)

    # ---- raw values: image or preset ---------------------------------------
    if source in ("photo", "image"):
        raw = []
        bitmap = Bitmap(img_path)
        try:
            iw, ih = bitmap.Width, bitmap.Height
            # Centre-crop the photo to the facade proportions (no stretching).
            facade_ratio = width / height
            if float(iw) / ih > facade_ratio:
                cw_img, ch_img = ih * facade_ratio, float(ih)
            else:
                cw_img, ch_img = float(iw), iw / facade_ratio
            x0, y0 = 0.5 * (iw - cw_img), 0.5 * (ih - ch_img)
            for j in range(nv):
                vn = (j + 0.5) / nv
                for i in range(nu):
                    hn = (i + 0.5) / nu
                    px = min(iw - 1, int(x0 + hn * cw_img))
                    py = min(ih - 1, int(y0 + (1.0 - vn) * ch_img))
                    col = bitmap.GetPixel(px, py)
                    raw.append((0.299 * col.R + 0.587 * col.G + 0.114 * col.B) / 255.0)
        finally:
            bitmap.Dispose()
    elif source == "cells":
        raw = core.preset_cells(nu, nv, seed=seed)
    elif source == "leaves":
        raw = core.preset_leaves(nu, nv, seed=seed)
    else:
        raw = core.preset_branches(nu, nv, seed=seed)

    # ---- relief (depth of every cell, metres, out from the screen plane) --
    if relief == "image":
        rel01 = core.relief_from_values(raw, nu, nv, relief_smooth, sky_cut,
                                        relief_invert, valid)
    elif relief == "wave":
        rel01 = core.wave_values(positions, wave_length * units_scale, wave_angle)
    else:
        rel01 = [0.0] * (nu * nv)
    depths = core.depths_from_relief(rel01, relief_min * units_scale,
                                     relief_max * units_scale)
    # Edge fade: the relief eases back to relief_min near the screen edges,
    # so the screen ends on a straight, buildable line.
    fade_m = edge_fade * units_scale
    if fade_m > 0.0:
        lo_d = relief_min * units_scale
        for k, (x, z) in enumerate(positions):
            e = min(x, width - x, z, height - z) / fade_m
            if e < 1.0:
                e = max(0.0, e)
                e = e * e * (3.0 - 2.0 * e)              # smoothstep
                depths[k] = lo_d + (depths[k] - lo_d) * e
    corners = core.corner_depths(depths, nu, nv, valid)
    base = screen_offset * units_scale

    # ---- pattern values -> hole radii --------------------------------------
    values = core.adjust_values(raw, contrast, gamma, invert)
    if blur > 0:
        values = core.blur_values_masked(values, nu, nv, blur, valid)
    values = core.apply_gradient(values, heights, gradient, closed_at)
    attractors = []
    for p in (att_pts or []):                                       # noqa: F821
        if hasattr(p, "Location"):
            p = p.Location
        attractors.append((_wall_x(p) - left_x, p.Z - min_z))
    if attractors:
        values = core.apply_attractors(values, positions, attractors,
                                       att_strength, att_falloff * units_scale)
    values = core.clamp01(values)
    for k in range(len(values)):
        if not valid[k]:
            values[k] = 0.0

    system = preset["system"]
    joint = preset["joint"] * units_scale
    light_holes = []          # (x, z, d, r, outline) in wall coordinates;
    #                           outline = (dx, dz) offsets, None = round
    weight_kg = 0.0

    if system == "slats":
        # Fins: width so that the gaps give the target openness.
        fin_w = max(0.01 * units_scale, cw * (1.0 - openness))
        gap = cw - fin_w
        achieved = gap / cw
        radii = [0.0] * (nu * nv)
        r_light = 0.5 * min(gap, ch)
        if r_light > 0.0:
            for j in range(nv):
                for i in range(nu - 1):
                    k1, k2 = j * nu + i, j * nu + i + 1
                    if valid[k1] and valid[k2]:
                        x = (i + 1) * cw
                        z = (j + 0.5) * ch
                        hw, hh = 0.5 * gap, 0.5 * ch
                        light_holes.append((x, z, 0.5 * (depths[k1] + depths[k2]),
                                            r_light, [(-hw, -hh), (hw, -hh),
                                                      (hw, hh), (-hw, hh)]))
        weight_kg = core.screen_weight(preset, face_area, achieved,
                                       slat_area=nu * height * fin_w)
    else:
        cell, r_min, r_max = core.hole_limits(
            width, height, nu, nv, (web + preset["joint"]) * units_scale,
            thickness * units_scale, 0.005 * units_scale)
        joint_frac = 0.0
        if system == "tiles":
            joint_frac = 1.0 - ((cw - joint) * (ch - joint)) / (cw * ch)
        target = max(0.0, openness - joint_frac)
        radii, achieved_holes = core.scale_to_openness(
            values, face_area, target, r_min, r_max, area_mode, shape=shape)
        achieved = achieved_holes + joint_frac
        for k, r in enumerate(radii):
            if r > 0.0 and valid[k]:
                x, z = positions[k]
                if shape == "circle":
                    outline = [(r * math.cos(a), r * math.sin(a)) for a in
                               [2.0 * math.pi * q / 16.0 for q in range(16)]]
                else:
                    outline = [(px, pz) for px, pz in
                               core.hole_polygon(0.0, 0.0, r, shape)]
                light_holes.append((x, z, depths[k], r, outline))
        weight_kg = core.screen_weight(preset, face_area, achieved)
    achieved_openness = round(achieved * 100.0, 1)

    # ---- hole outlines on the screen --------------------------------------
    for x, z, d, r, _o in ([] if system == "slats" else light_holes):
        _, inner = core.cell_rings(0.5 * cw, 0.5 * ch, r, shape)
        pl = rg.Polyline()
        for ix, iz in inner + [inner[0]]:
            pl.Add(_world(x + ix, z + iz, base + d))
        holes.append(rg.PolylineCurve(pl))
    hole_count = len(holes)

    # ---- 3D screen mesh -----------------------------------------------------
    th = screen_thickness * units_scale
    cache_key = None
    if build_screen:
        cache_key = hash((system, nu, nv, round(base, 6), round(th, 6),
                          round(joint, 6), shape,
                          round(origin.X, 4), round(origin.Y, 4), round(origin.Z, 4),
                          round(x_axis.X, 6), round(x_axis.Y, 6),
                          round(width, 4), round(height, 4),
                          tuple(round(r, 6) for r in radii),
                          tuple(round(d, 6) for d in depths), tuple(valid)))
    cached = sc.sticky.get("komorebi_screen")
    if not build_screen:
        screen_note = "Screen: off (set build_screen to True to build it)."
    elif cached is not None and cached[0] == cache_key:
        screen = cached[1]
        screen_note = ("Screen: {} mesh ({} faces), reused (nothing that shapes "
                       "the screen changed).").format(system, screen.Faces.Count)
    else:
        t_start = time.perf_counter()
        mesh = rg.Mesh()

        def _corner(ci, cj):
            return corners[cj * (nu + 1) + ci]

        if system == "slats":
            for i in range(nu):
                x0 = (i + 0.5) * cw - 0.5 * fin_w
                x1 = x0 + fin_w
                ring_start = None
                for kz in range(nv + 1):
                    lo, hi = max(0, kz - 1), min(nv - 1, kz)
                    d = base + 0.5 * (depths[lo * nu + i] + depths[hi * nu + i])
                    z = kz * ch
                    a = mesh.Vertices.Add(_world(x0, z, d))
                    mesh.Vertices.Add(_world(x1, z, d))
                    mesh.Vertices.Add(_world(x1, z, d + th))
                    mesh.Vertices.Add(_world(x0, z, d + th))
                    if ring_start is None:
                        mesh.Faces.AddFace(a, a + 3, a + 2, a + 1)       # bottom cap
                    else:
                        p = ring_start
                        for m in range(4):
                            mesh.Faces.AddFace(p + m, p + (m + 1) % 4,
                                               a + (m + 1) % 4, a + m)
                    ring_start = a
                p = ring_start
                mesh.Faces.AddFace(p, p + 1, p + 2, p + 3)               # top cap
            mesh.UnifyNormals()
            mesh.Normals.ComputeNormals()
            mesh.Compact()
            screen = mesh
        else:
            tiles = system == "tiles"
            if tiles:
                # Ceramic: each tile is a small box (square ring) built
                # directly, 4 points per ring -> fast, no mesh offset needed.
                hx, hz = 0.5 * (cw - joint), 0.5 * (ch - joint)
                for k in range(nu * nv):
                    if not valid[k]:
                        continue
                    cx, cz = positions[k]
                    d0 = base + depths[k]
                    d1 = d0 + th
                    r = min(radii[k], 0.95 * min(hx, hz)) if radii[k] > 0.0 else 0.0
                    sq_o = [(-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)]
                    f0 = [mesh.Vertices.Add(_world(cx + x, cz + z, d0)) for x, z in sq_o]
                    f1 = [mesh.Vertices.Add(_world(cx + x, cz + z, d1)) for x, z in sq_o]
                    for m in range(4):                       # outer sides
                        n1 = (m + 1) % 4
                        mesh.Faces.AddFace(f0[m], f0[n1], f1[n1], f1[m])
                    if r <= 0.0:
                        mesh.Faces.AddFace(f1[0], f1[1], f1[2], f1[3])   # front
                        mesh.Faces.AddFace(f0[3], f0[2], f0[1], f0[0])   # back
                        continue
                    sq_i = [(-r, -r), (r, -r), (r, r), (-r, r)]
                    i0 = [mesh.Vertices.Add(_world(cx + x, cz + z, d0)) for x, z in sq_i]
                    i1 = [mesh.Vertices.Add(_world(cx + x, cz + z, d1)) for x, z in sq_i]
                    for m in range(4):
                        n1 = (m + 1) % 4
                        mesh.Faces.AddFace(f1[m], f1[n1], i1[n1], i1[m])  # front ring
                        mesh.Faces.AddFace(f0[n1], f0[m], i0[m], i0[n1])  # back ring
                        mesh.Faces.AddFace(i0[n1], i0[m], i1[m], i1[n1])  # hole wall
                mesh.Normals.ComputeNormals()
                mesh.Compact()
                screen = mesh
            for j in range(nv if not tiles else 0):
                for i in range(nu):
                    k = j * nu + i
                    if not valid[k]:
                        continue
                    cx, cz = positions[k]
                    if tiles:
                        hx, hz = 0.5 * (cw - joint), 0.5 * (ch - joint)
                    else:
                        hx, hz = 0.5 * cw, 0.5 * ch
                    r = radii[k] if radii[k] > 0.0 else 0.0
                    outer, inner = core.cell_rings(hx, hz, r, shape)
                    d00, d10 = _corner(i, j), _corner(i + 1, j)
                    d01, d11 = _corner(i, j + 1), _corner(i + 1, j + 1)

                    def _od(ox, oz):
                        if tiles:
                            return base + depths[k]
                        return base + core.bilinear((ox + hx) / (2 * hx),
                                                    (oz + hz) / (2 * hz),
                                                    d00, d10, d01, d11)
                    o_idx = [mesh.Vertices.Add(_world(cx + ox, cz + oz, _od(ox, oz)))
                             for ox, oz in outer]
                    if inner is None:
                        c_idx = mesh.Vertices.Add(_world(cx, cz, base + depths[k]))
                        for m in range(16):
                            mesh.Faces.AddFace(o_idx[m], o_idx[(m + 1) % 16], c_idx)
                    else:
                        dc = base + depths[k]
                        i_idx = [mesh.Vertices.Add(_world(cx + ix, cz + iz, dc))
                                 for ix, iz in inner]
                        for m in range(16):
                            n1 = (m + 1) % 16
                            mesh.Faces.AddFace(o_idx[m], o_idx[n1], i_idx[n1], i_idx[m])
            if not tiles:
                mesh.Vertices.CombineIdentical(True, True)
            mesh.Normals.ComputeNormals()
            mesh.Compact()
            if tiles:
                pass                   # tiles are already solid boxes
            elif th < THIN_SHEET * units_scale:
                screen = mesh          # 3 mm sheet: one surface is enough
            else:
                solid = mesh.Offset(th, True)
                screen = solid if solid is not None else mesh
        sc.sticky["komorebi_screen"] = (cache_key, screen)
        build_s = time.perf_counter() - t_start
        screen_note = ("Screen: {} mesh ({} faces), base offset {:.3g}, "
                       "thickness {:.3g}, closed: {}; built in {:.2f} s.").format(
                           system, screen.Faces.Count, base, th,
                           screen.IsClosed, build_s)
        if build_s > 3.0:
            screen_note += " Slow: keep build_screen False while designing."

    # ---- sun: light patches on the floors ----------------------------------
    sun_note = "Sun: no sun_dir given."
    if sun_dir is not None and _unit(sun_dir) is not None:          # noqa: F821
        sun = _unit(sun_dir)                                        # noqa: F821
        local_sun = (_dot(sun, x_axis), _dot(sun, into_room), sun.Z)
        if local_sun[2] >= 0.0:
            sun_note = ("Sun: sun_dir points up. It must point from the sun "
                        "to the ground (Ladybug sun vectors do).")
        elif local_sun[1] <= 0.0:
            sun_note = ("Sun: sun is behind the wall (no light enters). If the "
                        "sun should hit this facade, toggle flip_normal.")
        else:
            room_w = width if room_width is None else room_width * units_scale
            t_context = time.perf_counter()
            context_mesh, bad_context, far_context = None, 0, 0
            # Only context near the facade and in front of it can shade it.
            reach = CONTEXT_REACH * units_scale
            facade_mid = _world(0.5 * width, 0.5 * height, 0.0)
            for geo in (context or []):                             # noqa: F821
                if geo is None:
                    continue
                if hasattr(geo, "Value") and not isinstance(geo, rg.GeometryBase):
                    geo = geo.Value
                if isinstance(geo, rg.GeometryBase):
                    box = geo.GetBoundingBox(False)
                    if box.IsValid:
                        near = box.ClosestPoint(facade_mid)
                        front = max(_dot(_v(c.X - origin.X, c.Y - origin.Y, 0.0),
                                         normal_h) for c in box.GetCorners())
                        if (near.DistanceTo(facade_mid) > reach or
                                front < 0.2 * units_scale):
                            far_context += 1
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

            wall_pos, wall_r, wall_y, wall_o = [], [], [], []
            for x, z, d, r, outline in light_holes:
                point = _world(x, z, base + d)
                if context_mesh is not None:
                    hit = rgi.Intersection.MeshRay(context_mesh,
                                                   rg.Ray3d(point, back_to_sun))
                    if 0.0 <= hit <= min_hit:
                        start = _offset(point, back_to_sun, min_hit)
                        hit = rgi.Intersection.MeshRay(context_mesh,
                                                       rg.Ray3d(start, back_to_sun))
                        if hit >= 0.0:
                            hit += min_hit
                    if hit > min_hit:
                        shadowed += 1
                        continue
                wall_pos.append((x, z))
                wall_o.append(outline)
                wall_r.append(r)
                wall_y.append(-(base + d))
            context_s = time.perf_counter() - t_context

            window_polys, bad_windows = [], 0
            for curve in (windows or []):                           # noqa: F821
                if curve is None or not curve.IsClosed or not curve.IsPlanar(tol):
                    bad_windows += 1
                    continue
                ok, polyline = curve.TryGetPolyline()
                pts = list(polyline) if ok else [
                    curve.PointAt(t) for t in curve.DivideByCount(64, True)]
                window_polys.append([(_wall_x(p) - left_x, p.Z - min_z)
                                     for p in pts])
            levels = [float(lv) * units_scale for lv in (floor_levels or [])
                      if lv is not None]                            # noqa: F821
            patches = core.project_holes(wall_pos, wall_r, local_sun,
                                         room_depth * units_scale, height,
                                         room_width=room_w, screen_y=wall_y,
                                         windows=window_polys or None,
                                         floor_levels=levels or None,
                                         return_index=True)
            lit_area = 0.0
            for patch in patches:
                fx, fy, rx, ry = patch[:4]
                level = patch[4] if len(patch) > 5 else 0.0
                outline = wall_o[patch[-1]]
                centre = _offset(origin, x_axis, fx, into_room, fy)
                centre = _offset(centre, Z_UP, level)
                if outline is None:
                    lit_area += math.pi * rx * ry
                    light.append(rg.Ellipse(rg.Plane(centre, x_axis, into_room),
                                            rx, ry).ToNurbsCurve())
                else:
                    pl = rg.Polyline()
                    poly = core.patch_outline(fx, fy, outline, local_sun)
                    lit_area += abs(sum(poly[q][0] * poly[q - 1][1] -
                                        poly[q - 1][0] * poly[q][1]
                                        for q in range(len(poly)))) / 2.0
                    for px, py in poly:
                        pt = _offset(origin, x_axis, px, into_room, py)
                        pl.Add(_offset(pt, Z_UP, level))
                    pl.Add(pl[0])
                    light.append(rg.PolylineCurve(pl))
            if levels:
                per_floor = {}
                for patch in patches:
                    per_floor[patch[4]] = per_floor.get(patch[4], 0) + 1
                floors_text = ", ".join(
                    "Z={:.2f}: {}".format(min_z + lv, per_floor.get(lv, 0))
                    for lv in sorted(set(levels)))
                sun_note = "Sun: {} light patches ({}).".format(len(light),
                                                                floors_text)
            else:
                sun_note = "Sun: {} light patches on the floor at Z={:.2f}.".format(
                    len(light), min_z)
            sun_note += " Room width {:.2f}, depth {:.2f}.".format(
                room_w, room_depth * units_scale)
            floor_area = room_w * room_depth * units_scale * max(1, len(set(levels)))
            if floor_area > 0.0:
                sun_note += (" Sunlit floor: {:.1f} m2 = {:.1f} % of the floor area "
                             "(patches may overlap).").format(
                                 lit_area, 100.0 * lit_area / floor_area)
            if window_polys:
                sun_note += " Masked by {} window(s).".format(len(window_polys))
            if bad_windows:
                sun_note += " {} window curve(s) skipped.".format(bad_windows)
            if context_mesh is not None:
                sun_note += (" Context: {} of {} openings in shadow ({:.2f} s)."
                             .format(shadowed, len(light_holes), context_s))
            if far_context:
                sun_note += (" {} context item(s) ignored (behind the facade or "
                             "more than {:.0f} m away).".format(far_context, reach))
            if bad_context:
                sun_note += " {} context item(s) skipped.".format(bad_context)

    info = ("Material: {} ({}; pattern: {}, relief: {}).\n"
            "Source: {}; shape: {}; holes: {}; openness {:.1f} % (target "
            "{:.0f} %).\n"
            "Facade {:.2f} x {:.2f} m, area {:.1f} m2; cell {:.2f} x {:.2f} m.\n"
            "Relief: {} {:.2f}-{:.2f} m out from a base {:.2f} m in front of the "
            "facade.\n"
            "Weight about {:.0f} kg ({:.1f} kg/m2).\n{}{}\n{}").format(
                preset["name"], preset["system"],
                "yes" if preset["pattern"] else "no",
                "yes" if preset["relief"] else "no",
                source, shape if preset["pattern"] else "-", hole_count,
                achieved_openness, openness * 100.0,
                width, height, face_area, cw, ch,
                relief, relief_min * units_scale, relief_max * units_scale, base,
                weight_kg, weight_kg / face_area,
                (depth_note + "\n") if depth_note else "", sun_note, screen_note)
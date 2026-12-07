"""Rhino 8 Grasshopper Python 3 component script for KOMOREBI.

Component inputs (set Type hints):
  S (Surface), img (str, full path), NU (int), NV (int), openness (float, 0-1),
  gradient (float), closed_at (str: "top"/"bottom"), att_pts (list, Point3d),
  att_strength (float), att_falloff (float, m), web (float, m),
  thickness (float, m), area_mode (bool)
Component outputs: circles, radii, achieved_openness, hole_count

Save the .gh file in the same folder as komorebi_core.py.
"""
import os
import sys
import math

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

import Rhino.Geometry as rg
import komorebi_core as core

try:                         # pick up edits to the core without restarting Rhino
    import importlib
    importlib.reload(core)
except Exception:
    pass


def _num(x, default):
    return default if x is None else float(x)


# ---- defaults for empty inputs ---------------------------------------------
openness = _num(openness, 0.30)            # noqa: F821
gradient = _num(gradient, 0.0)             # noqa: F821
att_strength = _num(att_strength, 0.6)     # noqa: F821
att_falloff = _num(att_falloff, 0.8)       # noqa: F821
web = _num(web, 0.010)                     # noqa: F821
thickness = _num(thickness, 0.003)         # noqa: F821
closed_at = "bottom" if str(closed_at).lower() == "bottom" else "top"  # noqa: F821
area_mode = bool(area_mode)                # noqa: F821

circles = []
radii = []
achieved_openness = 0.0
hole_count = 0

if S is not None and img and NU and NV and int(NU) > 0 and int(NV) > 0:  # noqa: F821
    nu, nv = int(NU), int(NV)              # noqa: F821
    if not os.path.isfile(str(img)):       # noqa: F821
        raise ValueError("Image not found (use a full path): " + str(img))

    u_dom = S.Domain(0)
    v_dom = S.Domain(1)
    u_mid = u_dom.Mid
    v_mid = v_dom.Mid

    # Real lengths along the surface (works for curved walls too):
    # IsoCurve(1, u) runs along v at constant u, IsoCurve(0, v) runs along u.
    width = S.IsoCurve(0, v_mid).GetLength()
    height = S.IsoCurve(1, u_mid).GetLength()
    if width <= 0.0 or height <= 0.0:
        raise ValueError("Surface must have non-zero width and height.")

    # ---- sample the image on the grid --------------------------------------
    bitmap = Bitmap(str(img))              # noqa: F821
    try:
        iw, ih = bitmap.Width, bitmap.Height
        values, heights, positions, sample_uv = [], [], [], []
        for j in range(nv):
            vn = (j + 0.5) / nv            # 0 bottom, 1 top
            for i in range(nu):
                un = (i + 0.5) / nu
                px = min(iw - 1, int(un * iw))
                py = min(ih - 1, int((1.0 - vn) * ih))   # image y goes down
                c = bitmap.GetPixel(px, py)
                values.append((0.299 * c.R + 0.587 * c.G + 0.114 * c.B) / 255.0)
                heights.append(vn)
                positions.append((un * width, vn * height))
                sample_uv.append((u_dom.ParameterAt(un), v_dom.ParameterAt(vn)))
    finally:
        bitmap.Dispose()

    # ---- logic (same as the preview) ----------------------------------------
    values = core.apply_gradient(values, heights, gradient, closed_at)

    attractors = []
    for p in (att_pts or []):              # noqa: F821
        if hasattr(p, "Location"):
            p = p.Location
        ok, pu, pv = S.ClosestPoint(p)
        if ok:
            attractors.append((u_dom.NormalizedParameterAt(pu) * width,
                               v_dom.NormalizedParameterAt(pv) * height))
    if attractors:
        values = core.apply_attractors(values, positions, attractors,
                                       att_strength, att_falloff)
    values = core.clamp01(values)

    cell, r_min, r_max = core.hole_limits(width, height, nu, nv, web, thickness)
    radii, achieved = core.scale_to_openness(values, width * height, openness,
                                             r_min, r_max, area_mode)
    achieved_openness = round(achieved * 100.0, 1)

    # ---- circles on the surface, plane aligned with the surface u/v ---------
    for (u, v), r in zip(sample_uv, radii):
        if r > 0.0:
            ok, frame = S.FrameAt(u, v)
            if not ok:
                frame = rg.Plane(S.PointAt(u, v), rg.Vector3d.ZAxis)
            circles.append(rg.Circle(frame, r))
            hole_count += 1
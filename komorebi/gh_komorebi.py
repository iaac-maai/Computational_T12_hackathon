"""Rhino 8 Grasshopper Python 3 component script for KOMOREBI.

Component inputs (set Type hint S to Brep):
  S (BrepFace or one-face Brep), img (str, full path), NU (int), NV (int),
  units_scale (float; 1 for metres, 1000 for millimetres), openness (float, 0-1),
  gradient (float), closed_at (str: "top"/"bottom"), att_pts (list, Point3d),
  att_strength (float), att_falloff (float, m), web (float, m),
  thickness (float, m), area_mode (bool)
Component outputs: circles, radii, achieved_openness, hole_count, info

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
units_scale = _num(units_scale, 1.0)       # noqa: F821
if units_scale <= 0.0:
    raise ValueError("units_scale must be greater than zero.")
closed_at = "bottom" if str(closed_at).lower() == "bottom" else "top"  # noqa: F821
area_mode = bool(area_mode)                # noqa: F821

circles = []
radii = []
achieved_openness = 0.0
hole_count = 0
info = "No surface provided."

if S is not None and img and NU and NV and int(NU) > 0 and int(NV) > 0:  # noqa: F821
    nu, nv = int(NU), int(NV)              # noqa: F821
    if not os.path.isfile(str(img)):       # noqa: F821
        raise ValueError("Image not found (use a full path): " + str(img))

    # Accept a BrepFace directly or a Brep with exactly one face.
    if hasattr(S, "Faces"):
        if S.Faces.Count != 1:
            raise ValueError("S must be a Brep with exactly one face.")
        face = S.Faces[0]
    else:
        face = S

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

    # Width and height are lengths along the selected face parameter axes.
    if swap_axes:
        width = face.IsoCurve(1, u_mid).GetLength()
        height = face.IsoCurve(0, v_mid).GetLength()
    else:
        width = face.IsoCurve(0, v_mid).GetLength()
        height = face.IsoCurve(1, u_mid).GetLength()
    if width <= 0.0 or height <= 0.0:
        raise ValueError("Face must have non-zero width and height.")

    area_props = rg.AreaMassProperties.Compute(face)
    if area_props is None or area_props.Area <= 0.0:
        raise ValueError("Could not compute a positive area for the face.")
    face_area = area_props.Area
    area_props.Dispose()

    # ---- sample the image on the grid --------------------------------------
    bitmap = Bitmap(str(img))              # noqa: F821
    try:
        iw, ih = bitmap.Width, bitmap.Height
        values, heights, positions, sample_uv = [], [], [], []
        world_z = []
        valid_samples = []
        for j in range(nv):
            vertical_n = (j + 0.5) / nv    # 0 bottom, 1 top
            for i in range(nu):
                horizontal_n = (i + 0.5) / nu
                if swap_axes:
                    un = vertical_n
                    vn = horizontal_n
                else:
                    un = horizontal_n
                    vn = vertical_n
                px = min(iw - 1, int(horizontal_n * iw))
                py = min(ih - 1, int((1.0 - vertical_n) * ih))
                c = bitmap.GetPixel(px, py)
                u = u_dom.ParameterAt(un)
                v = v_dom.ParameterAt(vn)
                point = face.PointAt(u, v)
                relation = face.IsPointOnFace(u, v)
                is_on_face = relation != rg.PointFaceRelation.Exterior
                valid_samples.append(is_on_face)
                world_z.append(point.Z)
                sample_value = (0.299 * c.R + 0.587 * c.G + 0.114 * c.B) / 255.0
                values.append(sample_value if is_on_face else 0.0)
                heights.append(0.0)  # filled from world Z after finding face bounds
                positions.append((horizontal_n * width, vertical_n * height))
                sample_uv.append((u, v))
    finally:
        bitmap.Dispose()

    # Normalize gradient height against the world-Z extent of the trimmed face.
    face_bbox = face.GetBoundingBox(True)
    if not face_bbox.IsValid:
        raise ValueError("Could not compute the trimmed face bounding box.")
    min_z = face_bbox.Min.Z
    max_z = face_bbox.Max.Z
    z_span = max_z - min_z
    for index in range(len(heights)):
        if valid_samples[index] and z_span > 0.0:
            heights[index] = (world_z[index] - min_z) / z_span

    # ---- logic (same as the preview) ----------------------------------------
    values = core.apply_gradient(values, heights, gradient, closed_at)

    attractors = []
    for p in (att_pts or []):              # noqa: F821
        if hasattr(p, "Location"):
            p = p.Location
        ok, pu, pv = face.ClosestPoint(p)
        if ok:
            un = u_dom.NormalizedParameterAt(pu)
            vn = v_dom.NormalizedParameterAt(pv)
            if swap_axes:
                attractors.append((vn * width, un * height))
            else:
                attractors.append((un * width, vn * height))
    if attractors:
        values = core.apply_attractors(values, positions, attractors,
                                       att_strength, att_falloff)
    values = core.clamp01(values)
    for index in range(len(values)):
        if not valid_samples[index]:
            values[index] = 0.0

    cell, r_min, r_max = core.hole_limits(
        width, height, nu, nv, web * units_scale, thickness * units_scale)
    radii, achieved = core.scale_to_openness(values, face_area, openness,
                                             r_min, r_max, area_mode)
    achieved_openness = round(achieved * 100.0, 1)
    info = ("Width: {:.3f} model units; height: {:.3f} model units; "
            "area: {:.3f} model units^2. Unit note: web and thickness are "
            "multiplied by units_scale={:.6g} (use 1000 for mm models).".format(
                width, height, face_area, units_scale))

    # ---- circles on the trimmed face, aligned with its local surface frame --
    for (u, v), r in zip(sample_uv, radii):
        if r > 0.0 and face.IsPointOnFace(u, v) != rg.PointFaceRelation.Exterior:
            ok, frame = face.FrameAt(u, v)
            if not ok:
                frame = rg.Plane(face.PointAt(u, v), rg.Vector3d.ZAxis)
            circles.append(rg.Circle(frame, r))
            hole_count += 1

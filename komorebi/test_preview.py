"""KOMOREBI preview in VS Code (PIL + matplotlib). Not for Grasshopper:
in GH use Divide Surface + Image Sampler and import komorebi_core."""
import math
import sys
from PIL import Image
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Polygon
from komorebi_core import (apply_gradient, apply_attractors, clamp01,
                           hole_limits, scale_to_openness, adjust_values,
                           blur_values, project_holes, preset_cells,
                           preset_leaves, preset_branches, hole_polygon)

# ---- settings (these become sliders in Grasshopper) ----
WALL_W, WALL_H = 6.0, 3.0      # metres
NU, NV = 40, 20                # grid count
OPENNESS = 0.30                # 30 %
GRADIENT = 0.5
CLOSED_AT = "top"              # "top" = closed at the top, open at eye level
ATT_STRENGTH = 0.6
ATT_FALLOFF = 0.8              # metres
WINDOWS = [(1.5, 1.2), (4.5, 1.2)]   # attractor points (x, y)
WEB = 0.010                    # 10 mm metal between holes (laser cutting)
THICKNESS = 0.003              # 3 mm sheet -> hole diameter >= 3 mm
AREA_MODE = False              # True: hole area follows brightness
SOURCE = "image"               # "image", "cells", "leaves", or "branches"
SHAPE = "circle"               # "circle" or "hexagon"
CONTRAST = 1.0
GAMMA = 1.0
INVERT = False
BLUR = 0                        # box blur radius in grid cells
SUN_DIR = (0.25, 1.0, -0.75)   # west facade, summer afternoon
ROOM_DEPTH = 5.0               # metres
IMAGE = sys.argv[1] if len(sys.argv) > 1 else "leaves.jpg"

# ---- grid (in GH: Divide Surface) ----
positions, heights = [], []
for j in range(NV):
    for i in range(NU):
        u = (i + 0.5) / NU
        v = (j + 0.5) / NV          # 0 bottom, 1 top
        positions.append((u * WALL_W, v * WALL_H))
        heights.append(v)

if SOURCE == "image":
    img = Image.open(IMAGE).convert("L")
    iw, ih = img.size
    values = []
    for j in range(NV):
        for i in range(NU):
            u = (i + 0.5) / NU
            v = (j + 0.5) / NV
            px = min(iw - 1, int(u * iw))
            py = min(ih - 1, int((1 - v) * ih))
            values.append(img.getpixel((px, py)) / 255.0)
elif SOURCE == "cells":
    values = preset_cells(NU, NV)
elif SOURCE == "leaves":
    values = preset_leaves(NU, NV)
elif SOURCE == "branches":
    values = preset_branches(NU, NV)
else:
    raise ValueError("SOURCE must be image, cells, leaves, or branches.")

# ---- logic ----
values = adjust_values(values, CONTRAST, GAMMA, INVERT)
if BLUR > 0:
    values = blur_values(values, NU, NV, BLUR)
values = apply_gradient(values, heights, GRADIENT, CLOSED_AT)
values = apply_attractors(values, positions, WINDOWS, ATT_STRENGTH, ATT_FALLOFF)
values = clamp01(values)

cell, r_min, r_max = hole_limits(WALL_W, WALL_H, NU, NV, WEB, THICKNESS)
radii, achieved = scale_to_openness(values, WALL_W * WALL_H, OPENNESS,
                                    r_min, r_max, AREA_MODE, shape=SHAPE)

holes = sum(1 for r in radii if r > 0)
print("Cell: {:.0f} mm, hole radius {:.1f}-{:.1f} mm".format(
    cell * 1000, r_min * 1000, r_max * 1000))
print("Target openness:   {:.1f} %".format(OPENNESS * 100))
print("Achieved openness: {:.1f} %".format(achieved * 100))
if achieved < OPENNESS - 0.005:
    print("Note: target not reachable with this grid/web; "
          "use more cells or a smaller web.")
print("Holes: {}".format(holes))

floor_patches = project_holes(positions, radii, SUN_DIR, ROOM_DEPTH, WALL_H)
print("Sun direction: {}".format(SUN_DIR))
print("Floor patches: {}".format(len(floor_patches)))

# ---- preview ----
fig, (ax, floor_ax) = plt.subplots(1, 2, figsize=(14, 6))
ax.add_patch(plt.Rectangle((0, 0), WALL_W, WALL_H, color="#5F5E5A"))
for (x, y), r in zip(positions, radii):
    if r > 0:
        polygon = Polygon(hole_polygon(x, y, r, SHAPE), closed=True,
                          facecolor="#FAC775", edgecolor="none")
        ax.add_patch(polygon)
for wx, wy in WINDOWS:
    ax.plot(wx, wy, "b+", markersize=12)
ax.set_xlim(0, WALL_W); ax.set_ylim(0, WALL_H); ax.set_aspect("equal")
ax.set_title("KOMOREBI {} {} preview - openness {:.1f} %".format(
    SOURCE, SHAPE, achieved * 100))
ax.set_xlabel("Wall width (m)")
ax.set_ylabel("Height (m)")

floor_ax.add_patch(plt.Rectangle((0, 0), WALL_W, ROOM_DEPTH, color="#5F5E5A"))
for floor_x, floor_y, rx, ry in floor_patches:
    floor_ax.add_patch(Ellipse((floor_x, floor_y), 2.0 * rx, 2.0 * ry,
                               color="#FAC775", alpha=0.85))
floor_ax.plot([0, WALL_W], [0, 0], color="black", linewidth=3)
floor_ax.set_xlim(0, WALL_W); floor_ax.set_ylim(0, ROOM_DEPTH)
floor_ax.set_aspect("equal")
floor_ax.set_title("Floor light patches - sun {}".format(SUN_DIR))
floor_ax.set_xlabel("Along facade (m)")
floor_ax.set_ylabel("Room depth (m)")
fig.tight_layout()
fig.savefig("komorebi_preview.png", dpi=180, bbox_inches="tight")
plt.show()

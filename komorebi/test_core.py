"""Small plain-Python checks for komorebi_core."""
import random

from komorebi_core import (adjust_values, blur_values, blur_values_masked,
                           project_holes, point_in_polygon,
                           scale_to_openness, preset_cells, preset_leaves,
                           preset_branches, hole_area, hole_polygon)


assert adjust_values([0.0, 1.0], invert=True) == [1.0, 0.0]
assert adjust_values([0.0, 0.2, 0.5, 1.0], 1.0, 1.0) == [0.0, 0.2, 0.5, 1.0]

constant = [0.37] * 20
assert blur_values(constant, 5, 4, 2) == constant

random.seed(3)
grid = [random.random() for _ in range(6 * 5)]
assert blur_values_masked(grid, 6, 5, 1, [True] * 30) == blur_values(grid, 6, 5, 1)
assert blur_values_masked(grid, 6, 5, 1) == blur_values(grid, 6, 5, 1)
# Cells outside the face stay 0 and do not darken the cells next to them.
mask = [i % 6 < 4 for i in range(30)]
masked_in = [0.8 if m else 0.0 for m in mask]
masked_out = blur_values_masked(masked_in, 6, 5, 2, mask)
assert all(v == (0.8 if m else 0.0) for v, m in zip(masked_out, mask))

try:
    project_holes([(1.0, 1.0)], [0.1], (0.0, 0.0, -1.0), 5.0, 3.0)
except ValueError:
    pass
else:
    raise AssertionError("A sun direction with dy <= 0 must be rejected.")

patches = project_holes([(2.0, 1.5)], [0.1], (0.0, 1.0, -1.0), 5.0, 3.0)
assert len(patches) == 1
assert abs(patches[0][0] - 2.0) < 1e-12
assert abs(patches[0][1] - 1.5) < 1e-12

# room_width: the side walls block patches whose centre x is outside 0..W.
sun_side = (0.5, 1.0, -1.0)                 # light moves +0.5 x per metre down
side_pos = [(0.2, 1.0), (2.0, 1.0), (3.7, 1.0)]
side_r = [0.05, 0.05, 0.05]
all_side = project_holes(side_pos, side_r, sun_side, 5.0, 3.0)
assert [round(p[0], 9) for p in all_side] == [0.7, 2.5, 4.2]
assert project_holes(side_pos, side_r, sun_side, 5.0, 3.0, None) == all_side
clipped = project_holes(side_pos, side_r, sun_side, 5.0, 3.0, room_width=4.0)
assert [round(p[0], 9) for p in clipped] == [0.7, 2.5]
assert project_holes(side_pos, side_r, (-4.0, 1.0, -1.0), 5.0, 3.0,
                     room_width=4.0) == []    # every patch lands at x < 0
# A patch is dropped if any part crosses a side wall, not only its centre.
# rx = 0.05 * sqrt(1.25) = 0.0559: centres at 0.03 and 3.95 are inside 0..4,
# but their edges reach -0.026 and 4.006.
edge_pos = [(-0.47, 1.0), (3.45, 1.0), (1.0, 1.0)]
edge_kept = project_holes(edge_pos, side_r, sun_side, 5.0, 3.0, room_width=4.0)
assert [round(p[0], 9) for p in edge_kept] == [1.5]
assert len(project_holes(edge_pos, side_r, sun_side, 5.0, 3.0)) == 3
# Same for depth: centre y 1.5, ry 0.1 -> the patch reaches y 1.6.
assert project_holes([(2.0, 1.5)], [0.1], (0.0, 1.0, -1.0), 1.55, 3.0) == []
assert len(project_holes([(2.0, 1.5)], [0.1], (0.0, 1.0, -1.0), 1.6, 3.0)) == 1
try:
    project_holes(side_pos, side_r, sun_side, 5.0, 3.0, room_width=-1.0)
except ValueError:
    pass
else:
    raise AssertionError("A negative room_width must be rejected.")

# screen_y: a screen 0.3 in front of the wall moves every patch 0.3 towards
# the wall; patches that would land outside the room (y < 0) are dropped.
offset_patches = project_holes([(2.0, 1.5), (2.0, 0.2)], [0.1, 0.1],
                               (0.0, 1.0, -1.0), 5.0, 3.0, screen_y=-0.3)
assert len(offset_patches) == 1
assert abs(offset_patches[0][1] - 1.2) < 1e-12
assert project_holes([(2.0, 1.5)], [0.1], (0.0, 1.0, -1.0), 5.0, 3.0,
                     screen_y=0.0) == patches

# point_in_polygon: square, closed or open, and a concave L shape.
square = [(0.0, 0.0), (2.0, 0.0), (2.0, 1.0), (0.0, 1.0)]
assert point_in_polygon(1.0, 0.5, square)
assert point_in_polygon(1.0, 0.5, square + [square[0]])
assert not point_in_polygon(2.5, 0.5, square)
assert not point_in_polygon(1.0, -0.1, square)
assert not point_in_polygon(1.0, 0.5, square[:2])        # not a polygon
ell = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
assert point_in_polygon(0.5, 1.5, ell)
assert not point_in_polygon(1.5, 1.5, ell)               # the notch

# windows: the ray must cross the facade (y=0) inside a window.
window = [(1.0, 1.0), (3.0, 1.0), (3.0, 2.0), (1.0, 2.0)]
win_pos = [(2.0, 1.5), (0.5, 1.5), (2.0, 2.5)]
win_r = [0.05, 0.05, 0.05]
down45 = (0.0, 1.0, -1.0)
# Screen on the wall: the hole itself must be in the window.
on_wall = project_holes(win_pos, win_r, down45, 5.0, 3.0, windows=[window])
assert [(round(p[0], 9), round(p[1], 9)) for p in on_wall] == [(2.0, 1.5)]
assert len(project_holes(win_pos, win_r, down45, 5.0, 3.0)) == 3   # None: old
assert project_holes(win_pos, win_r, down45, 5.0, 3.0, windows=[]) == []
# Screen 0.6 in front: rays drop 0.6 before the facade, so the hole at z=2.5
# hits the facade at z=1.9 (inside) and the one at z=1.5 at z=0.9 (outside).
offset_win = project_holes(win_pos, win_r, down45, 5.0, 3.0, screen_y=-0.6,
                           windows=[window])
assert [(round(p[0], 9), round(p[1], 9)) for p in offset_win] == [(2.0, 1.9)]
# Two windows: a hole behind either one lets light in.
window_b = [(0.0, 1.0), (0.8, 1.0), (0.8, 2.0), (0.0, 2.0)]
assert len(project_holes(win_pos, win_r, down45, 5.0, 3.0,
                         windows=[window, window_b])) == 2

# floor_levels: a ray through a window at z=4.5 lands on the floor at z=3.
upper_window = [(1.0, 4.0), (3.0, 4.0), (3.0, 5.0), (1.0, 5.0)]
ground_window = [(1.0, 1.0), (3.0, 1.0), (3.0, 2.0), (1.0, 2.0)]
storey_pos = [(2.0, 4.5), (2.0, 1.5)]
storey_r = [0.1, 0.1]
storeys = project_holes(storey_pos, storey_r, down45, 5.0, 3.0,
                        windows=[upper_window, ground_window],
                        floor_levels=[0.0, 3.0, 6.0])
assert len(storeys) == 2
fx, fy, rx, ry, level = storeys[0]
assert level == 3.0 and abs(fx - 2.0) < 1e-12 and abs(fy - 1.5) < 1e-12
assert storeys[1][4] == 0.0 and abs(storeys[1][1] - 1.5) < 1e-12
# Order of the levels does not matter; without windows the facade hit is used.
assert project_holes(storey_pos, storey_r, down45, 5.0, 3.0,
                     floor_levels=[6.0, 0.0, 3.0]) == storeys
# room_depth applies per floor (y 1.5 + ry 0.1 > 1.55 on both floors).
assert project_holes(storey_pos, storey_r, down45, 1.55, 3.0,
                     floor_levels=[0.0, 3.0, 6.0]) == []
# No level below the facade hit: dropped.
assert project_holes([(2.0, 0.5)], [0.1], down45, 5.0, 3.0,
                     floor_levels=[1.0, 3.0]) == []
# With a screen offset the facade hit (not the hole) picks the floor:
# hole at z=3.2, screen 0.4 in front -> hit at z=2.8 -> ground floor.
offset_storey = project_holes([(2.0, 3.2)], [0.1], down45, 5.0, 3.0,
                              screen_y=-0.4, floor_levels=[0.0, 3.0])
assert offset_storey[0][4] == 0.0 and abs(offset_storey[0][1] - 2.8) < 1e-12
# Without floor_levels: old 4-tuples on z=0.
assert len(project_holes(storey_pos, storey_r, down45, 5.0, 3.0)[0]) == 4

random.seed(17)
values = [0.2 + random.random() * 0.8 for _ in range(1000)]
target = 0.10
radii, achieved = scale_to_openness(values, 100.0, target, 0.0001, 0.1)
assert abs(achieved - target) < 0.002, (target, achieved)

for preset in (preset_cells, preset_leaves, preset_branches):
    pattern = preset(24, 16)
    assert len(pattern) == 24 * 16
    assert all(0.0 <= value <= 1.0 for value in pattern)
    assert pattern == preset(24, 16)

assert len(hole_polygon(0.0, 0.0, 1.0, "hexagon")) == 6
hex_area = (3.0 * 3.0 ** 0.5 / 2.0) * 0.2 * 0.2
assert abs(hole_area(0.2, "hexagon") - hex_area) < 1e-12
hex_radii, hex_achieved = scale_to_openness(
    [0.5] * 1000, 100.0, 0.10, 0.0001, 0.1, shape="hexagon")
assert abs(hex_achieved - 0.10) < 0.002, hex_achieved
assert abs(sum(hole_area(radius, "hexagon") for radius in hex_radii) /
           100.0 - hex_achieved) < 1e-12

print("Random-grid openness: target {:.3f}, achieved {:.3f}.".format(
    target, achieved))
print("Seeded presets are repeatable and in range.")
print("Hexagon openness: target 0.100, achieved {:.3f}.".format(hex_achieved))
print("All core assertions passed.")

# ---- materials, relief and meshing helpers ----
from komorebi_core import (material_preset, relief_from_values, wave_values,
                           depths_from_relief, corner_depths, cell_rings,
                           bilinear, screen_weight)
import math as _m

assert material_preset("Aluminum")["name"] == "aluminium"
assert material_preset("wood")["pattern"] is False
assert material_preset("steel")["relief"] is False
try:
    material_preset("glass")
except ValueError:
    pass
else:
    raise AssertionError("Unknown material must be rejected.")

assert abs(hole_area(0.1, "square") - 0.04) < 1e-12
assert len(hole_polygon(0.0, 0.0, 0.1, "square")) == 4

# relief: dark = near = out; sky (>= sky_cut) stays flat.
rel = relief_from_values([0.0, 0.5, 0.95], 3, 1, smooth=0, sky_cut=0.9)
assert rel == [1.0, 0.5, 0.0]
rel_n = relief_from_values([0.0, 0.5], 2, 1, smooth=0, invert=False)
assert rel_n == [0.0, 0.5]
assert all(abs(a - b) < 1e-12 for a, b in zip(depths_from_relief([0.0, 0.5, 1.0], 0.1, 0.5), [0.1, 0.3, 0.5]))
wv = wave_values([(0.0, 0.0), (1.0, 0.0)], 4.0)
assert abs(wv[0] - 0.5) < 1e-12 and abs(wv[1] - 1.0) < 1e-12

# corner depths: 2 x 1 cells with depths 0 and 1.
cd = corner_depths([0.0, 1.0], 2, 1)
assert cd == [0.0, 0.5, 1.0, 0.0, 0.5, 1.0]

# cell rings: 16 points, corners included, neighbours share edge points.
outer, inner = cell_rings(0.5, 0.25, 0.1)
assert len(outer) == 16 and len(inner) == 16
assert (-0.5, -0.25) in outer and (0.5, 0.25) in outer
right = sorted(p[1] for p in outer if abs(p[0] - 0.5) < 1e-12)
left = sorted(p[1] for p in outer if abs(p[0] + 0.5) < 1e-12)
assert right == left
assert all(abs(_m.hypot(x, z) - 0.1) < 1e-9 for x, z in inner)
angles = [_m.atan2(z, x) % (2 * _m.pi) for x, z in outer]
steps = [(angles[(i + 1) % 16] - angles[i]) % (2 * _m.pi) for i in range(16)]
assert all(0 < s < _m.pi for s in steps)          # counter-clockwise
_, sq = cell_rings(0.5, 0.5, 0.2, "square")
assert max(abs(x) for x, z in sq) <= 0.2 + 1e-9
assert cell_rings(0.5, 0.5, 0.0)[1] is None

assert abs(bilinear(0.5, 0.5, 0.0, 1.0, 1.0, 2.0) - 1.0) < 1e-12
w = screen_weight(material_preset("steel"), 10.0, 0.3)
assert abs(w - 10.0 * 0.7 * 0.003 * 7850.0) < 1e-9

# per-hole screen_y (3D relief): each hole uses its own plane.
ph = project_holes([(2.0, 1.5), (2.0, 1.5)], [0.1, 0.1], (0.0, 1.0, -1.0),
                   5.0, 3.0, screen_y=[-0.3, -0.5])
assert abs(ph[0][1] - 1.2) < 1e-12 and abs(ph[1][1] - 1.0) < 1e-12
sm = relief_from_values([0.0, 0.2, 0.4, 0.6, 0.8, 1.0], 6, 1, smooth=1)
assert min(sm) < 0.2 and max(sm) > 0.8 and all(0.0 < v < 1.0 for v in sm)  # soft stretch
from komorebi_core import patch_outline
pi = project_holes([(2.0, 1.5)], [0.1], (0.0, 1.0, -1.0), 5.0, 3.0,
                   return_index=True)
assert pi[0][-1] == 0 and len(pi[0]) == 5
# sun at 45 deg straight in: a point 0.1 higher lands 0.1 deeper.
ol = patch_outline(0.0, 1.0, [(0.0, 0.1), (0.2, 0.0)], (0.0, 1.0, -1.0))
assert abs(ol[0][1] - 1.1) < 1e-12 and abs(ol[1][0] - 0.2) < 1e-12
print("Materials, relief and mesh helpers OK.")
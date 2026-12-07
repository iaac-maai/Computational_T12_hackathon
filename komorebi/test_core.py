"""Small plain-Python checks for komorebi_core."""
import random

from komorebi_core import (adjust_values, blur_values, blur_values_masked,
                           project_holes,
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

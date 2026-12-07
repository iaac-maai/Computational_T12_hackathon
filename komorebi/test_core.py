"""Small plain-Python checks for komorebi_core."""
import random

from komorebi_core import (adjust_values, blur_values, project_holes,
                           scale_to_openness, preset_cells, preset_leaves,
                           preset_branches, hole_area, hole_polygon)


assert adjust_values([0.0, 1.0], invert=True) == [1.0, 0.0]
assert adjust_values([0.0, 0.2, 0.5, 1.0], 1.0, 1.0) == [0.0, 0.2, 0.5, 1.0]

constant = [0.37] * 20
assert blur_values(constant, 5, 4, 2) == constant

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

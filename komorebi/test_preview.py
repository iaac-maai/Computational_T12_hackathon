import math
from PIL import Image
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from komorebi_core import apply_gradient, apply_attractors, clamp01, scale_to_openness

# ---- settings (these become sliders in Grasshopper) ----
WALL_W, WALL_H = 6.0, 3.0      # metres
NU, NV = 40, 20                # grid count
OPENNESS = 0.30                # 30 %
GRADIENT = 0.5
ATT_STRENGTH = 0.6
ATT_FALLOFF = 0.8              # metres
WINDOWS = [(1.5, 1.2), (4.5, 1.2)]   # attractor points (x, y)
R_MIN = 0.005                  # 5 mm
IMAGE = "leaves.jpg"

# ---- grid (in GH: Divide Surface) ----
img = Image.open(IMAGE).convert("L")
iw, ih = img.size
positions, heights, values = [], [], []
for j in range(NV):
    for i in range(NU):
        u = (i + 0.5) / NU
        v = (j + 0.5) / NV          # 0 bottom, 1 top
        positions.append((u * WALL_W, v * WALL_H))
        heights.append(v)
        # ---- image sampling (in GH: Image Sampler) ----
        px = min(iw - 1, int(u * iw))
        py = min(ih - 1, int((1 - v) * ih))   # image y goes down
        values.append(img.getpixel((px, py)) / 255.0)

# ---- logic ----
values = apply_gradient(values, heights, GRADIENT)
values = apply_attractors(values, positions, WINDOWS, ATT_STRENGTH, ATT_FALLOFF)
values = clamp01(values)

cell = math.sqrt((WALL_W * WALL_H) / (NU * NV))
r_max = 0.45 * cell
radii, achieved = scale_to_openness(values, WALL_W * WALL_H, OPENNESS, R_MIN, r_max)

holes = sum(1 for r in radii if r > 0)
print("Target openness:  {:.1f} %".format(OPENNESS * 100))
print("Achieved openness: {:.1f} %".format(achieved * 100))
print("Holes: {}".format(holes))

# ---- preview ----
fig, ax = plt.subplots(figsize=(10, 5))
ax.add_patch(plt.Rectangle((0, 0), WALL_W, WALL_H, color="#5F5E5A"))
for (x, y), r in zip(positions, radii):
    if r > 0:
        ax.add_patch(Circle((x, y), r, color="#FAC775"))
for wx, wy in WINDOWS:
    ax.plot(wx, wy, "b+", markersize=12)
ax.set_xlim(0, WALL_W); ax.set_ylim(0, WALL_H); ax.set_aspect("equal")
ax.set_title("KOMOREBI preview - openness {:.1f} %".format(achieved * 100))
plt.show()
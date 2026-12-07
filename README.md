# Computational_T12_hackathon

## AI depth step (`komorebi/ai_depth.py`)

Monocular depth estimation turns a photo into a pattern based on its 3D structure
instead of its brightness: near leaves -> dark -> small holes (solid),
far gaps / sky -> bright -> big holes (open).

- **Model:** [`depth-anything/Depth-Anything-V2-Small-hf`](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf)
  (24.8M params), run on CPU through `transformers.pipeline("depth-estimation")`.
- **Licence:** Apache-2.0, according to the Hugging Face model card. Only the
  Small model is Apache-2.0. The Base/Large/Giant Depth Anything V2 models are
  CC-BY-NC-4.0 (non-commercial), so don't switch to those without checking.
- **Offline:** the first run downloads the weights (~100 MB) into the Hugging Face
  cache (`%USERPROFILE%\.cache\huggingface`). After that it runs offline. Set
  `HF_HUB_OFFLINE=1` to stop it from checking online.

Install (CPU torch is set in requirements.txt):

    .venv\Scripts\python.exe -m pip install -r requirements.txt

Run:

    cd komorebi
    ..\.venv\Scripts\python.exe ai_depth.py leaves.jpg              # -> leaves_depth.png + leaves_compare.png
    ..\.venv\Scripts\python.exe ai_depth.py leaves.jpg --contrast 1.5
    ..\.venv\Scripts\python.exe ai_depth.py leaves.jpg --no-invert   # near = big holes

From code (e.g. a Hops endpoint): `from ai_depth import depth_pattern; depth_pattern("leaves.jpg")`.

## Grasshopper component (`komorebi/gh_komorebi.py`)

A Rhino 8 GH Python 3 component. Paste `gh_komorebi.py` into the component and
save the `.gh` file in the same folder as `komorebi_core.py` (all logic lives
there; tests: `python test_core.py`).

Inputs (type hint, access, default when empty). Every value in metres is
multiplied by `units_scale` (1 for metre models, 1000 for millimetre models).

| Input | Type | Access | Default | Notes |
|---|---|---|---|---|
| `S` | Brep | item | required | BrepFace or one-face Brep |
| `source` | str | item | `"image"` | `image` / `cells` / `leaves` / `branches` |
| `img` | str | item | none | full image path (needed for `image`, e.g. `leaves_depth.png`) |
| `seed` | int | item | 1 | preset random seed |
| `NU` / `NV` | int | item | 40 / 20 | columns along the wall / rows, bottom to top |
| `contrast` / `gamma` | float | item | 1.0 / 1.0 | |
| `invert` | bool | item | False | |
| `blur` | int | item | 0 | box blur radius in grid cells |
| `shape` | str | item | `"circle"` | `circle` / `hexagon` |
| `units_scale` | float | item | 1.0 | |
| `openness` | float | item | 0.30 | target open fraction, 0-1 |
| `gradient` | float | item | 0.0 | 0 = off, 1 = closed edge fully shut |
| `closed_at` | str | item | `"top"` | `top` / `bottom` |
| `att_pts` | Point3d | list | empty | attractors, e.g. window centres |
| `att_strength` | float | item | 0.6 | |
| `att_falloff` | float | item | 0.8 m | |
| `web` | float | item | 0.010 m | metal between holes |
| `thickness` | float | item | 0.003 m | sheet thickness, sets the min hole diameter |
| `area_mode` | bool | item | False | True: hole area follows brightness |
| `sun_dir` | Vector3d | item | none | sun -> ground, e.g. a Ladybug sun vector |
| `room_depth` | float | item | 5.0 m | light beyond it is dropped |
| `room_width` | float | item | wall width | light whose centre is outside 0..room_width (from the wall's left edge, seen from outside) is dropped: the side walls block it |
| `flip_normal` | bool | item | False | True if the face normal points into the room |
| `screen_offset` | float | item | 0.0 m | moves the 3D screen along the outward normal (e.g. 0.3 in front of a facade); light is projected from this plane |
| `screen_thickness` | float | item | 0.02 m | 3D screen thickness, extruded outward |
| `build_screen` | bool | item | False | True builds the 3D `screen`; keep False while designing (it is slow) |
| `windows` | Curve | list | empty | closed planar curves on the facade; light enters only where its ray (from the screen hole along `sun_dir`) crosses the facade inside a window. Empty = no masking |
| `floor_levels` | float | list | empty | floor heights in metres above the facade bottom (e.g. 0, 3, 6, 9); a ray lands on the highest floor below where it crosses the facade, `room_depth`/`room_width` apply per floor. Empty = one floor at the facade bottom |
| `context` | Brep or Mesh | list | empty | surrounding buildings (like Ladybug `context`), joined into one mesh; a hole whose ray back towards the sun hits them (more than 0.05 m away) is in shadow and sends no light. `info` gives the count |

Outputs: `holes` (hole curves on the face, not moved by `screen_offset`),
`radii`, `achieved_openness` (%), `hole_count`, `light` (ellipses on the floor
at the face's lowest Z, or on each floor of `floor_levels`), `screen` (one closed perforated solid, only when
`build_screen` is True; planar faces only, curved faces are skipped and `info`
says so), `info` (summary, including
the screen build time).

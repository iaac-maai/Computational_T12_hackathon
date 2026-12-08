# KOMOREBI: from a photo to a sunlit facade screen

*Komorebi (木漏れ日): Japanese for sunlight filtering through the leaves of trees.*

KOMOREBI is a Grasshopper tool for Rhino 8. You take a photo, for example of a
tree while walking or lying on the beach. An AI depth model reads its 3D
structure, and the tool turns it into a **perforated 3D facade screen** in one of
**four material systems**. It then shows the **sunlight** that the screen lets
into the building, floor by floor, on a real Barcelona street with the
surrounding buildings and trees.


The AI reads near and far in the photo: near leaves and waves stay solid, far
sky and light become holes. The goal is a fast, visual way to tune a screen
between view, privacy and sun in seconds, at the early design stage, before
any slow simulation.

CDSAI hackathon final, IAAC MaAI 2026-27. Team: Bars Babila, Karthikeyan Saravanan.

## Pipeline

```
photo ──► AI depth (Depth Anything V2 Small) ──► grey depth map
      ──► pattern   (holes: open fraction exactly on target)
      ──► relief    (depth of the photo becomes depth of the screen)
      ──► material system (sheet / tiles / slats)
      ──► 3D screen in front of a glass facade
      ──► sun (Ladybug, Barcelona EPW) + context shading
      ──► light patches on every floor + "sunlit floor %"
```

## Images

**1 · Photo → AI depth.** Brightness alone mixes leaves and sky. Depth Anything
separates near leaves (dark) from far gaps and sky (bright); the *local* version
keeps the leaf detail and removes the large near-to-far gradient.

![Original, brightness, AI depth, AI depth local](komorebi/tree1_compare.png)

**2 · Sunlight inside: June vs December** (Barcelona, 21st, 13:00, test wall).
The high June sun keeps the light patches close to the facade; the low December
sun throws them deep into the room.

<table>
  <tr>
    <td><img src="komorebi/june_inside.png" alt="21 June 13:00"></td>
    <td><img src="komorebi/december_inside.png" alt="21 December 13:00"></td>
  </tr>
  <tr>
    <td align="center">21 June, 13:00</td>
    <td align="center">21 December, 13:00</td>
  </tr>
</table>

**3 · Pattern on the facade** (early test with `leaves.jpg`).

![Leaves pattern on a facade](komorebi/facade_leaves_front.png)

**4 · Four materials, one photo** (Barcelona street near Bogatell,
*AI-assisted visualization* from our Rhino views). Top: steel, wood.
Bottom: ceramic, aluminium.

![Steel, wood, ceramic and aluminium screens on the same facade](komorebi/images/four_materials_street.png)

<!-- Still to add (save in komorebi/images/): section with sunlight,
     Grasshopper canvas with the KOMOREBI component. -->

## The four material systems

The same photo gives four different screens. Steel uses the pattern only,
wood the depth only, aluminium and ceramic both.

| Material | Pattern (holes) | Relief (depth) | System | Thickness | Light on the floor | Typical settings |
|---|---|---|---|---|---|---|
| **steel** | yes | no (flat) | one perforated sheet | 3 mm | round dots | Columns 66, Rows 96, openness 0.25 |
| **aluminium** | yes | yes | one perforated sheet, pressed into relief | 3 mm | round dots | 66 × 96, openness 0.28, relief 0–0.8 m, smooth 6 |
| **ceramic** | yes (square) | yes (stepped) | separate terracotta tiles with 12 mm joints | 60 mm | square tiles of light | 33 × 48, openness 0.35, relief 0–0.6 m, smooth 4 |
| **wood** | no | yes | vertical timber slats with gaps | 100 mm fins | stripes | Columns 38 (= slats), Rows 96, openness 0.42, relief 0–0.8 m |


`info` reports the openness reached, the approximate weight (kg, kg/m²) and,
with a sun vector, the number of light patches and the sunlit floor area.

## Folder `komorebi/`

| File | What it is |
|---|---|
| `komorebi_core.py` | All geometry logic in plain Python (no Rhino): patterns, openness, relief, materials, sun projection |
| `test_core.py` | Tests for the core: `..\.venv\Scripts\python.exe test_core.py` |
| `gh_komorebi.py` | The Grasshopper component script (Rhino geometry, mesh building, sun, context) |
| `ai_depth.py` | Photo → depth map with Depth Anything V2 Small |
| `komorebi.gh` | Grasshopper definition with the KOMOREBI component, sliders and previews |
| `street.3dm` | Barcelona street model near IAAC (OSM via Raven) with the glass curtain-wall building |
| `komorebi.3dm` | Small test wall |
| `tree1.jpg`, `leaves.jpg` | Example photos (our own) |

The Barcelona EPW weather file is **not** in the repo (see Licences). Download
`ESP_CT_Barcelona.081800_TMYx` from climate.onebuilding.org into `komorebi/`.

## Install

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Rhino 8 with Grasshopper, the Python 3 script component and Ladybug Tools
(for the sun vector) are needed.

The AI depth model runs on the CPU in the repo's `.venv`, separately from
Rhino, and its result is cached next to each photo.

## User guide

### Quick start

1. Open `street.3dm` in Rhino 8, run `Grasshopper`, open `komorebi/komorebi.gh`.
2. In the **Photo** group, set `img` to your photo's path and `source` = `photo`.
   The component runs `ai_depth.py` in the repo's `.venv` and saves
   `<photo>_depth.png` next to the photo (first time 10–60 s, then reused).
3. Choose a **material**, set **Columns / Rows / openness**, the **relief**
   sliders and the **sun** date (see below).
4. Turn **build_screen** on to build the 3D screen (0.2–3 s).
5. Saved settings per material: *Solution → Restore State* (`steel`,
   `aluminium`, `ceramic`, `wood`).

### How it works

The tool runs six steps inside one component. AI is used in step 2 only;
steps 3 to 6 are our own geometry code.

1. **Photo.** Load a phone photo or any image.
2. **AI depth.** Depth Anything V2 reads near and far, not brightness.
   Brightness alone confuses dark sky with dark leaves.
3. **Pattern and relief.** Far areas become holes until the screen reaches the
   open fraction you set. Depth shapes the relief: near comes out.
4. **Material.** Sheet, tiles or slats (see the four material systems).
5. **Screen in context.** The screen is placed on the glass facade of the real
   Barcelona street in Rhino.
6. **Sun and light.** Each opening is projected along the sun onto every floor
   as a light patch, using Ladybug and the EPW file.

When you move a slider, everything updates in 0.2 to 3 seconds.

### The settings that matter

Every other input has a sensible default, and each material keeps its own preset.

| Setting | Input | What it changes |
|---|---|---|
| Open fraction | `openness` (0.30) | Share of the screen that is open; holes are added until it is reached |
| Relief depth | `relief_max` (0.4) | How far the relief comes out. AI depth is relative (near/far, not metres), so this sets the real depth |
| Material | `material` | One of four systems, each with its own logic, thickness, weight and preset |
| Sun date | `sun_dir` | Sun-to-ground vector from Ladybug's *SunPath*: set month, day and hour (e.g. 6 / 21 / 13) and connect its sun vector to `sun_dir` |

### Reading the results

| Output | How to read it |
|---|---|
| `holes` | The openings as curves |
| `achieved_openness` | Share of the screen that is open, in % |
| `light` | Light patches: openings projected along the sun onto each floor, in their true shape |
| `screen` | The 3D screen on the facade |
| `colour` | Colour of the chosen material (for a Custom Preview) |
| `info` | Openness reached, approximate weight and, with a sun vector, light patch count and sunlit floor area |

Compare 21 June and 21 December at 13:00: in June the high sun keeps the light
close to the facade; in December the low sun reaches deep into the room. For a
physical check of the light patches, use Rhino's *Rendered* mode with the sun.

### Tips for choosing a photo

Pick a view with clear near and far: the depth difference becomes the holes and
the relief. With the same settings, only the photo changes the result.

- **Tree canopy:** leaves and gaps give scattered, irregular openings.
- **Sea waves:** wave crests give long, flowing bands in the relief.
- **Local vs plain depth:** the component uses *local* AI depth, which keeps
  more leaf detail. For plain depth, run
  `.venv\Scripts\python.exe komorebi\ai_depth.py photo.jpg --no-local`
  and load the result with `source` = `image`.

### Optional: User Object

The component is also available as a **User Object** in the *KOMOREBI* tab.
Its script is a short loader that reads `gh_komorebi.py` from the folder of the
`.gh` file, or from `KOMOREBI_HOME`:

```python
import os
KOMOREBI_HOME = r"C:\Users\barsb\grasshopper\Computational_T12_hackathon\komorebi"
_doc = ghenv.Component.OnPingDocument()
_folder = os.path.dirname(_doc.FilePath) if _doc and _doc.FilePath else ""
_path = os.path.join(_folder, "gh_komorebi.py")
if not os.path.isfile(_path):
    _path = os.path.join(KOMOREBI_HOME, "gh_komorebi.py")
exec(open(_path, encoding="utf-8").read())
```

Change `KOMOREBI_HOME` (in the loader and at the top of `gh_komorebi.py`) to
your own clone.

## Use

1. Open `street.3dm` in Rhino 8, run `Grasshopper`, open `komorebi/komorebi.gh`.
2. Set the photo path in the **Photo** group and `source` = `photo`.
   The component runs `ai_depth.py` in the repo's `.venv` and saves
   `<photo>_depth.png` next to the photo (first time 10–60 s, then reused).
3. Choose a **material**, set **Columns / Rows / openness**, the **relief**
   sliders and the **sun** date (Ladybug).
4. Turn **build_screen** on to build the 3D screen (0.2–3 s).
5. Saved settings per material: *Solution → Restore State* (`steel`,
   `aluminium`, `ceramic`, `wood`).

The component is also available as a **User Object** in the *KOMOREBI* tab.
Its script is a short loader that reads `gh_komorebi.py` from the folder of the
`.gh` file, or from `KOMOREBI_HOME`:

```python
import os
KOMOREBI_HOME = r"C:\Users\barsb\grasshopper\Computational_T12_hackathon\komorebi"
_doc = ghenv.Component.OnPingDocument()
_folder = os.path.dirname(_doc.FilePath) if _doc and _doc.FilePath else ""
_path = os.path.join(_folder, "gh_komorebi.py")
if not os.path.isfile(_path):
    _path = os.path.join(KOMOREBI_HOME, "gh_komorebi.py")
exec(open(_path, encoding="utf-8").read())
```

Change `KOMOREBI_HOME` (in the loader and at the top of `gh_komorebi.py`) to
your own clone.

## Component inputs

Empty inputs use the default. Lengths are in metres (× `units_scale`).

| Group | Input | Default | Notes |
|---|---|---|---|
| Photo | `source` | `image` | `photo` (AI depth made automatically), `image` (a ready grey image), or presets `cells` / `leaves` / `branches` |
| | `img` | – | full path of the photo or image; it is centre-cropped to the facade proportions |
| Placement | `Facade` (or `S`) | required | one planar, vertical face |
| | `screen_offset` | 0.4 | base plane of the screen in front of the glass; the relief goes further out |
| | `edge_fade` | 1.0 | the relief eases to flat within this distance of the screen edges (0 = off) |
| Pattern | `Columns` / `Rows` (or `NU` / `NV`) | 40 / 20 | grid; for wood, Columns = number of slats |
| | `openness` | 0.30 | target open fraction (reached exactly for sheets and tiles) |
| | `contrast` | 1.0 | image contrast |
| | `shape` | `circle` | `circle` / `hexagon` (ceramic is always square) |
| Material | `material` | `aluminium` | `steel` / `aluminium` / `ceramic` / `wood` |
| Relief | `relief` | `image` | `image` (from the depth map), `wave`, `none` (steel is always flat) |
| | `relief_min` / `relief_max` | 0.0 / 0.4 | depth range out from the base plane |
| | `relief_smooth` | 2 | blur in grid cells; the result is stretched back to the full range |
| | `sky_cut` | 0.9 | image values at or above it stay flat (bright sky); 1.0 = off |
| | `relief_invert` | True | True: dark = near = out (as in `ai_depth.py` maps) |
| | `wave_length` / `wave_angle` | 4.0 / 0 | for `relief` = `wave` |
| Sun & context | `sun_dir` | – | sun → ground vector (Ladybug SunPath) |
| | `floor_levels` | – | floor heights above the facade bottom (list access), e.g. 0, 3 … 21 |
| | `room_depth` | 5.0 | light patches deeper than this are dropped |
| | `context` | – | buildings and trees (list access, type hint GeometryBase); items behind the facade or more than 60 m away are ignored |
| | `build_screen` | False | True builds the 3D screen mesh |

Advanced inputs that the code still accepts if you add them: `seed`, `gamma`,
`invert`, `blur`, `units_scale`, `gradient`, `closed_at`, `att_pts`,
`att_strength`, `att_falloff`, `web`, `thickness`, `area_mode`, `room_width`,
`flip_normal`, `screen_thickness`, `windows` (window curves for a punched
facade; empty = full glass).

**Outputs:** `holes`, `achieved_openness`, `light`, `screen`, `colour`, `info`
(see *Reading the results* in the User guide).

## Method notes and limits

- **AI depth is relative.** It gives near/far, not metres; the designer sets the
  relief depth (`relief_max`).
- **Light patches** are the openings projected along the sun onto each floor.
  They are geometry, not a daylight simulation (no daylight factor, glare or
  heat gain). Deep elements (100 mm slats, 60 mm tiles) partly block oblique
  sun, which the projection ignores, so wood and ceramic are slightly
  optimistic. Rhino's *Rendered* mode with the sun gives the physical check.
- **Sunlit floor %** adds up the patch areas; patches can overlap, so it is
  approximate.
- **Weight** is solid area × thickness × density, a rough figure.
- One planar facade at a time; no panelisation or substructure yet.

**Future work:** split into four components (Photo→Depth, Pattern, Screen,
Sunlight); optimise openness and relief for a target sunlit % in June and
December; round the relief to a few standard depths for a parts list;
annual daylight with Honeybee.

## Licences and credits

- **KOMOREBI code:** MIT licence (see `LICENSE`).
- **Depth Anything V2 Small** (`depth-anything/Depth-Anything-V2-Small-hf`):
  Apache-2.0 per its model card. The Base/Large/Giant models are CC-BY-NC-4.0,
  so do not switch to them without checking.
- **Map data:** © OpenStreetMap contributors, ODbL. The street model was made
  from OSM data with Raven.
- **Ladybug Tools** (sun path, EPW import): AGPL-3.0.
- **Weather:** Barcelona TMYx EPW from climate.onebuilding.org, linked only,
  not redistributed.
- Photos `tree1.jpg` and `leaves.jpg` are our own.

## AI use statement

- **Claude (Anthropic) / Claude Code:** code writing, debugging and
  documentation, reviewed and tested by the team.
- **Raven (Rhino):** building the street model.
- **Depth Anything V2 Small:** depth estimation inside the tool.
- Renders marked *AI-assisted visualization* were made with an image AI from
  our Rhino views; all other images are model output.
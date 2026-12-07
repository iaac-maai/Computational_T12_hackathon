"""KOMOREBI AI step: monocular depth estimation -> hole-size pattern.

A tree photo becomes a grayscale pattern based on its 3D structure instead of
its brightness. Grasshopper reads the PNG as usual (bright = big hole):
    near leaves  -> dark   -> small holes (solid)
    far gaps/sky -> bright -> big holes (open)

Model: depth-anything/Depth-Anything-V2-Small-hf (Apache-2.0, ~25M params),
run on CPU through transformers.pipeline("depth-estimation"). After the first
download it is cached by Hugging Face and runs offline.

Library use (e.g. from a Hops endpoint):
    from ai_depth import depth_pattern
    png = depth_pattern("leaves.jpg")

CLI:
    python ai_depth.py leaves.jpg [--no-invert] [--contrast 1.5] [--max-size 768]
"""

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

MODEL_ID = "depth-anything/Depth-Anything-V2-Small-hf"

_PIPE = None  # module cache: the model is loaded once per process


# --------------------------------------------------------------------------
# Model code (no CLI here, so a Hops endpoint can import it unchanged)
# --------------------------------------------------------------------------

def get_pipeline():
    """Load the depth pipeline once (CPU) and reuse it."""
    global _PIPE
    if _PIPE is None:
        from transformers import pipeline  # heavy import, only when needed
        _PIPE = pipeline("depth-estimation", model=MODEL_ID, device=-1)
    return _PIPE


def load_image(in_path, max_size=768):
    """Open an image as RGB, apply EXIF rotation, shrink so long side <= max_size."""
    img = Image.open(in_path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max_size and max(img.size) > max_size:
        img.thumbnail((max_size, max_size), Image.LANCZOS)
    return img


def estimate_depth(img):
    """Return a float array (H, W), 0..1, near = 1 (Depth Anything convention)."""
    result = get_pipeline()(img)
    depth = result["depth"]  # PIL image at input size
    if depth.size != img.size:
        depth = depth.resize(img.size, Image.BICUBIC)
    d = np.asarray(depth, dtype=np.float32)
    lo, hi = float(d.min()), float(d.max())
    if hi - lo < 1e-6:
        return np.zeros_like(d)
    return (d - lo) / (hi - lo)


def to_pattern(depth01, invert=True, contrast=1.0):
    """Depth 0..1 -> uint8 0..255 pattern, with optional contrast around mid-grey."""
    v = depth01 * 255.0
    if invert:
        v = 255.0 - v  # near (bright) becomes dark = small holes
    if contrast != 1.0:
        v = (v - 127.5) * contrast + 127.5
    return np.clip(v, 0, 255).astype(np.uint8)


def default_out_path(in_path, suffix):
    base, _ = os.path.splitext(in_path)
    return f"{base}_{suffix}.png"


def depth_pattern(in_path, out_path=None, invert=True, contrast=1.0, max_size=768):
    """Turn an image into a depth-based grayscale PNG. Returns the output path.

    invert=True: near = dark (small holes), far = bright (big holes).
    Default output: <name>_depth.png next to the input.
    """
    img = load_image(in_path, max_size)
    pattern = to_pattern(estimate_depth(img), invert=invert, contrast=contrast)
    out_path = out_path or default_out_path(in_path, "depth")
    Image.fromarray(pattern, mode="L").save(out_path)
    return out_path


def save_comparison(in_path, depth_path, out_path=None, max_size=768):
    """Side by side: original | brightness (grayscale) | depth pattern."""
    img = load_image(in_path, max_size)
    gray = img.convert("L")
    depth = Image.open(depth_path).convert("L").resize(img.size, Image.BICUBIC)

    panels = [("original", img), ("brightness", gray.convert("RGB")),
              ("depth (AI)", depth.convert("RGB"))]
    w, h = img.size
    gap, label_h = 12, 28
    sheet = Image.new("RGB", (3 * w + 4 * gap, h + label_h + 2 * gap), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=20)
    for i, (label, panel) in enumerate(panels):
        x = gap + i * (w + gap)
        sheet.paste(panel, (x, gap + label_h))
        draw.text((x, gap + 2), label, fill="black", font=font)

    out_path = out_path or default_out_path(in_path, "compare")
    sheet.save(out_path)
    return out_path


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv=None):
    import argparse
    import time

    p = argparse.ArgumentParser(description="KOMOREBI: image -> depth-based hole pattern")
    p.add_argument("image", help="input image path")
    p.add_argument("-o", "--out", default=None, help="output PNG (default <name>_depth.png)")
    p.add_argument("--no-invert", action="store_true",
                   help="keep near = bright (near leaves get big holes)")
    p.add_argument("--contrast", type=float, default=1.0, help="contrast around mid-grey")
    p.add_argument("--max-size", type=int, default=768, help="long side limit in px")
    p.add_argument("--no-compare", action="store_true", help="skip the comparison PNG")
    args = p.parse_args(argv)

    t0 = time.perf_counter()
    out = depth_pattern(args.image, args.out, invert=not args.no_invert,
                        contrast=args.contrast, max_size=args.max_size)
    t1 = time.perf_counter()
    print(f"depth pattern: {out}")
    print(f"time: {t1 - t0:.1f} s (includes model load)")
    if not args.no_compare:
        print(f"comparison:    {save_comparison(args.image, out, max_size=args.max_size)}")


if __name__ == "__main__":
    main()

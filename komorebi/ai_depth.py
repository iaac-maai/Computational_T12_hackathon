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
    python ai_depth.py leaves.jpg [--no-local] [--no-invert] [--contrast 1.5] [--max-size 768]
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


def _normalise01(d):
    lo, hi = float(d.min()), float(d.max())
    if hi - lo < 1e-6:
        return np.zeros_like(d, dtype=np.float32)
    return ((d - lo) / (hi - lo)).astype(np.float32)


def estimate_depth(img):
    """Return a float array (H, W), 0..1, near = 1 (Depth Anything convention)."""
    result = get_pipeline()(img)
    depth = result["depth"]  # PIL image at input size
    if depth.size != img.size:
        depth = depth.resize(img.size, Image.BICUBIC)
    return _normalise01(np.asarray(depth, dtype=np.float32))


_DEPTH_CACHE = {}  # (path, mtime, max_size) -> (img, depth01): avoids re-running the model


def depth_for(in_path, max_size=768):
    """Load the image and its depth map, reusing the last result for the same file."""
    key = (os.path.abspath(in_path), os.path.getmtime(in_path), max_size)
    if key not in _DEPTH_CACHE:
        _DEPTH_CACHE.clear()  # keep only one image in memory
        img = load_image(in_path, max_size)
        _DEPTH_CACHE[key] = (img, estimate_depth(img))
    return _DEPTH_CACHE[key]


def local_depth(depth01, blur_frac=1 / 8):
    """Remove the large-scale depth gradient: depth minus a strongly blurred copy.

    Blur is Gaussian with radius = blur_frac * long side. Result re-normalised to 0..1,
    so near/far is judged against the neighbourhood, not the whole photo.
    """
    sigma = max(1.0, blur_frac * max(depth01.shape))
    return _normalise01(depth01 - gaussian_blur(depth01, sigma))


def gaussian_blur(a, sigma):
    """Separable Gaussian blur of a 2D float array (numpy only, reflect edges)."""
    r = int(3 * sigma)
    x = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (x / sigma) ** 2)
    k /= k.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        padded = np.pad(out, pad, mode="symmetric" if r < out.shape[axis] else "edge")
        windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * r + 1, axis=axis)
        out = windows @ k
    return out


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


def depth_pattern(in_path, out_path=None, invert=True, contrast=1.0, max_size=768,
                  local=True):
    """Turn an image into a depth-based grayscale PNG. Returns the output path.

    invert=True: near = dark (small holes), far = bright (big holes).
    local=True: remove the large-scale depth gradient (see local_depth).
    Default output: <name>_depth.png next to the input.
    """
    _, depth = depth_for(in_path, max_size)
    if local:
        depth = local_depth(depth)
    pattern = to_pattern(depth, invert=invert, contrast=contrast)
    out_path = out_path or default_out_path(in_path, "depth")
    Image.fromarray(pattern, mode="L").save(out_path)
    return out_path


def save_comparison(in_path, out_path=None, invert=True, contrast=1.0, max_size=768):
    """Side by side: original | brightness | depth (raw) | depth (local)."""
    img, depth = depth_for(in_path, max_size)
    raw = to_pattern(depth, invert=invert, contrast=contrast)
    loc = to_pattern(local_depth(depth), invert=invert, contrast=contrast)

    panels = [("original", img),
              ("brightness", img.convert("L").convert("RGB")),
              ("depth (AI)", Image.fromarray(raw, mode="L").convert("RGB")),
              ("depth (AI, local)", Image.fromarray(loc, mode="L").convert("RGB"))]
    w, h = img.size
    n = len(panels)
    gap, label_h = 12, 28
    sheet = Image.new("RGB", (n * w + (n + 1) * gap, h + label_h + 2 * gap), "white")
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
    p.add_argument("--local", dest="local", action="store_true", default=True,
                   help="remove the large-scale depth gradient (default)")
    p.add_argument("--no-local", dest="local", action="store_false",
                   help="use the raw depth map")
    p.add_argument("--contrast", type=float, default=1.0, help="contrast around mid-grey")
    p.add_argument("--max-size", type=int, default=768, help="long side limit in px")
    p.add_argument("--no-compare", action="store_true", help="skip the comparison PNG")
    args = p.parse_args(argv)

    t0 = time.perf_counter()
    out = depth_pattern(args.image, args.out, invert=not args.no_invert,
                        contrast=args.contrast, max_size=args.max_size,
                        local=args.local)
    t1 = time.perf_counter()
    print(f"depth pattern: {out}")
    print(f"time: {t1 - t0:.1f} s (includes model load)")
    if not args.no_compare:
        cmp_path = save_comparison(args.image, invert=not args.no_invert,
                                   contrast=args.contrast, max_size=args.max_size)
        print(f"comparison:    {cmp_path}")


if __name__ == "__main__":
    main()

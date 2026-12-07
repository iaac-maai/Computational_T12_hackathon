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

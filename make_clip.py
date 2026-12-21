"""Make a silent clip from a text description, starting ComfyUI if needed.

Text only uses Wan 2.1 1.3B (16 fps). With --image, Wan 2.2 5B animates that picture (24 fps).

python make_clip.py --name beach_dog --quality draft "A golden retriever running on a beach"
python make_clip.py --name shot1 --image C:\\path\\still.png "The camera pushes in as rain falls"
"""
import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\AI-Video")
BASE = "http://127.0.0.1:8188"
STEPS = {"draft": 15, "final": 30}
IMAGE_STEPS = {"draft": 12, "final": 20}
NEGATIVE = ("blurry, distorted, deformed, low quality, worst quality, jpeg artifacts, text, subtitles, "
            "watermark, overexposed, static, still picture, extra limbs, fused fingers")


def call(path, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"ComfyUI rejected the request ({e.code}): {e.read().decode()[:2000]}")


def ensure_server():
    for attempt in range(120):
        try:
            call("/system_stats", timeout=3)
            return
        except OSError:
            if attempt == 0:
                print("starting ComfyUI", flush=True)
                subprocess.Popen(["cmd", "/c", str(ROOT / "start-comfyui.bat")],
                                 creationflags=subprocess.CREATE_NEW_CONSOLE)
            time.sleep(1)
    sys.exit("ComfyUI did not start within 2 minutes")


def node(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


def build_from_image(a, seed, steps):
    return {
        "1": node("UNETLoader", unet_name="wan2.2_ti2v_5B_fp16.safetensors", weight_dtype="default"),
        "2": node("CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default"),
        "3": node("VAELoader", vae_name="wan2.2_vae.safetensors"),
        "4": node("CLIPTextEncode", text=a.prompt, clip=["2", 0]),
        "5": node("CLIPTextEncode", text=a.negative, clip=["2", 0]),
        "12": node("LoadImage", image=a.image_name),
        "6": node("Wan22ImageToVideoLatent", vae=["3", 0], width=a.width, height=a.height, length=a.frames,
                  batch_size=1, start_image=["12", 0]),
        "7": node("ModelSamplingSD3", model=["1", 0], shift=8.0),
        "8": node("KSampler", model=["7", 0], positive=["4", 0], negative=["5", 0], latent_image=["6", 0],
                  seed=seed, steps=steps, cfg=5.0, sampler_name="uni_pc", scheduler="simple", denoise=1.0),
        # Decoding a whole 1280x704 frame at once needs more than 16 GB, so decode overlapping tiles
        "9": node("VAEDecodeTiled", samples=["8", 0], vae=["3", 0], tile_size=384, overlap=64,
                  temporal_size=4096, temporal_overlap=8),
        "10": node("CreateVideo", images=["9", 0], fps=24.0),
        "11": node("SaveVideo", video=["10", 0], filename_prefix=f"video/{a.name}", format="mp4",
                   **{"format.codec": "h264"}),
    }


def build(a, seed, steps):
    if a.image:
        return build_from_image(a, seed, steps)
    return {
        "1": node("UNETLoader", unet_name="wan2.1_t2v_1.3B_fp16.safetensors", weight_dtype="default"),
        "2": node("CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default"),
        "3": node("VAELoader", vae_name="wan_2.1_vae.safetensors"),
        "4": node("CLIPTextEncode", text=a.prompt, clip=["2", 0]),
        "5": node("CLIPTextEncode", text=a.negative, clip=["2", 0]),
        "6": node("EmptyHunyuanLatentVideo", width=a.width, height=a.height, length=a.frames, batch_size=1),
        "7": node("ModelSamplingSD3", model=["1", 0], shift=8.0),
        "8": node("KSampler", model=["7", 0], positive=["4", 0], negative=["5", 0], latent_image=["6", 0],
                  seed=seed, steps=steps, cfg=6.0, sampler_name="uni_pc", scheduler="simple", denoise=1.0),
        "9": node("VAEDecode", samples=["8", 0], vae=["3", 0]),
        "10": node("CreateVideo", images=["9", 0], fps=16.0),
        "11": node("SaveVideo", video=["10", 0], filename_prefix=f"video/{a.name}", format="mp4",
                   **{"format.codec": "h264"}),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("prompt")
    p.add_argument("--name", default="clip")
    p.add_argument("--quality", choices=STEPS, default="draft")
    p.add_argument("--steps", type=int, help="overrides --quality")
    p.add_argument("--seed", type=int, help="reuse a seed to refine the same clip")
    p.add_argument("--negative", default=NEGATIVE)
    p.add_argument("--image", type=Path, help="starting picture; it is cropped to fill the frame")
    p.add_argument("--portrait", action="store_true", help="with --image, make a tall 704x1280 clip")
    p.add_argument("--width", type=int, help="default 832, or 1280 with --image")
    p.add_argument("--height", type=int, help="default 480, or 704 with --image")
    p.add_argument("--frames", type=int, help="4n+1; default 81, or 121 with --image (about 5 seconds)")
    a = p.parse_args()
    a.name = re.sub(r"[^A-Za-z0-9_-]+", "_", a.name)
    wide, tall, count = (1280, 704, 121) if a.image else (832, 480, 81)
    if a.portrait:
        wide, tall = tall, wide
    a.width, a.height, a.frames = a.width or wide, a.height or tall, a.frames or count
    grid = 32 if a.image else 16
    if a.width % grid or a.height % grid:
        p.error(f"--width and --height must be multiples of {grid}")
    if a.image and not a.image.is_file():
        p.error(f"no such picture: {a.image}")
    if a.frames % 4 != 1:
        p.error("--frames must be 4n+1, for example 33, 49 or 81")
    seed = a.seed if a.seed is not None else random.randrange(2**32)
    steps = a.steps or (IMAGE_STEPS if a.image else STEPS)[a.quality]
    if a.image:  # ComfyUI only reads pictures from its own input folder
        a.image_name = f"{a.name}_{seed}{a.image.suffix.lower()}"
        shutil.copyfile(a.image, ROOT / "ComfyUI" / "input" / a.image_name)

    ensure_server()
    q = call("/queue")
    print(f"seed {seed}, steps {steps}, jobs ahead {len(q['queue_running']) + len(q['queue_pending'])}", flush=True)
    start = time.time()
    pid = call("/prompt", {"prompt": build(a, seed, steps)})["prompt_id"]
    print("queued", pid, flush=True)
    misses = 0
    while True:
        try:
            entry = call(f"/history/{pid}").get(pid)
            misses = 0
        except OSError:
            misses += 1
            if misses > 30:
                sys.exit("ComfyUI stopped responding, so this clip was lost")
            entry = None
        if entry and entry["status"].get("status_str"):
            break
        time.sleep(2)
    if entry["status"]["status_str"] != "success":
        print(json.dumps(entry["status"]["messages"])[-2500:])
        sys.exit("render failed or was cancelled")
    f = entry["outputs"]["11"]["images"][0]
    path = ROOT / "ComfyUI" / "output" / f["subfolder"] / f["filename"]
    print(f"done in {time.time() - start:.0f}s: {path}")


if __name__ == "__main__":
    main()

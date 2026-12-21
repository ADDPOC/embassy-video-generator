"""Generate a silent Wan 2.1 1.3B clip through the local ComfyUI server.

Usage: python test_clip.py FRAMES WIDTH HEIGHT STEPS NAME
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8188"
frames, width, height, steps = map(int, sys.argv[1:5])
name = sys.argv[5]

PROMPT = ("A small red paper boat floating on a calm pond at sunrise, gentle ripples, "
          "soft golden light, slow camera push in, realistic, detailed")
NEGATIVE = "blurry, distorted, low quality, text, watermark, static, overexposed"


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode()[:3000]}")


def node(cls, **inputs):
    return {"class_type": cls, "inputs": inputs}


graph = {
    "1": node("UNETLoader", unet_name="wan2.1_t2v_1.3B_fp16.safetensors", weight_dtype="default"),
    "2": node("CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default"),
    "3": node("VAELoader", vae_name="wan_2.1_vae.safetensors"),
    "4": node("CLIPTextEncode", text=PROMPT, clip=["2", 0]),
    "5": node("CLIPTextEncode", text=NEGATIVE, clip=["2", 0]),
    "6": node("EmptyHunyuanLatentVideo", width=width, height=height, length=frames, batch_size=1),
    "7": node("ModelSamplingSD3", model=["1", 0], shift=8.0),
    "8": node("KSampler", model=["7", 0], positive=["4", 0], negative=["5", 0], latent_image=["6", 0],
              seed=42, steps=steps, cfg=6.0, sampler_name="uni_pc", scheduler="simple", denoise=1.0),
    "9": node("VAEDecode", samples=["8", 0], vae=["3", 0]),
    "10": node("CreateVideo", images=["9", 0], fps=16.0),
    "11": node("SaveVideo", video=["10", 0], filename_prefix=f"video/{name}", format="mp4", **{"format.codec": "h264"}),
}

start = time.time()
pid = call("/prompt", {"prompt": graph})["prompt_id"]
print("queued", pid, flush=True)
while True:
    entry = call(f"/history/{pid}").get(pid)
    if entry and entry["status"].get("completed") is not None and entry["status"].get("status_str"):
        break
    time.sleep(1)
print("status", entry["status"]["status_str"], f"in {time.time() - start:.0f}s")
if entry["status"]["status_str"] != "success":
    print(json.dumps(entry["status"]["messages"])[-3000:])
    sys.exit(1)
print("outputs", json.dumps(entry["outputs"]))

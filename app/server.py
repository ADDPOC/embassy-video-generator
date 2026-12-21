"""A small local web program in front of an unmodified ComfyUI. Built on ComfyUI; not made by Comfy Org.

Only this PC can reach it. Settings of each clip are kept in app-data.
"""
import argparse
import asyncio
import io
import json
import os
import random
import re
import subprocess
import sys
import time
import uuid
import webbrowser
from pathlib import Path
from types import SimpleNamespace

import ctypes
from ctypes import wintypes

import aiohttp
import av
from aiohttp import web
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import make_clip  # noqa: E402  (the render recipes are shared with the command-line script)

WEB = ROOT / "app" / "web"
DATA = ROOT / "app-data"
CLIPS = ROOT / "ComfyUI" / "output" / "video"
INPUT = ROOT / "ComfyUI" / "input"
COMFY = make_clip.BASE
PORT = 8190
VERSION = 3  # the page checks this, so a program left running after an update says so
MAX_PICTURE = 40 * 2**20
OUTPUTS = ROOT / "ComfyUI" / "output"
# Seconds per clip measured on an RX 9060 XT; replaced by this PC's own times once it has made some
DEFAULT_SECONDS = {"text": {"draft": 540, "final": 1060}, "picture": {"draft": 400, "final": 650}}

jobs = []  # every job of this run, oldest first
wake = asyncio.Event()
comfy = {"state": "starting", "child": None}


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(part, path)


# ---- clips on disk ----

def clip_files():
    """id -> (path, group label). Ids are made here, so a request can never name a path."""
    found = {}
    folders = [{"path": str(CLIPS), "pattern": "*.mp4", "label": ""}]
    folders += load_json(DATA / "config.json", {}).get("extra_folders", [])
    for folder in folders:
        for path in Path(folder["path"]).glob(folder.get("pattern", "*.mp4")):
            found[uuid.uuid5(uuid.NAMESPACE_URL, str(path).lower()).hex] = (path, folder.get("label", ""))
    return found


def info_path(clip_id):
    return DATA / "clips" / f"{clip_id}.json"


def pretty(stem):
    stem = re.sub(r"_\d{5}_?$|_FINAL$", "", stem)
    return re.sub(r"[_-]+", " ", stem).strip().capitalize() or "Clip"


def measure(path):
    with av.open(str(path)) as f:
        v = f.streams.video[0]
        return {"seconds": round((f.duration or 0) / 1e6, 1), "width": v.width, "height": v.height}


sizes = {}


def list_clips():
    hidden = set(load_json(DATA / "config.json", {}).get("hidden", []))
    out = []
    for clip_id, (path, label) in clip_files().items():
        if path.name in hidden:
            continue
        try:
            made = path.stat().st_mtime
            if sizes.get(clip_id, (None,))[0] != made:
                sizes[clip_id] = (made, measure(path))
        except (OSError, av.error.FFmpegError):
            continue  # still being written, or not a video
        info = load_json(info_path(clip_id), {})
        out.append({"id": clip_id, "title": info.get("title") or pretty(path.stem), "label": label, "made": made,
                    "deletable": made_here(path),
                    "settings": info.get("settings"), **sizes[clip_id][1]})
    return sorted(out, key=lambda c: -c["made"])


def made_here(path):
    """Only clips inside ComfyUI's own output folder can be deleted from this program."""
    return path.resolve().is_relative_to(OUTPUTS.resolve())


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]


def to_recycle_bin(path):
    """Move one file to the Recycle Bin, so a mistake can be undone there."""
    op = SHFILEOPSTRUCTW(wFunc=3, pFrom=str(path) + "\0", fFlags=0x40 | 0x10 | 0x4 | 0x400)  # allow undo, no dialogs
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) or op.fAnyOperationsAborted or path.exists():
        raise OSError("Windows could not move the clip to the Recycle Bin. Close any program playing it and try again.")


def make_thumb(path, target):
    with av.open(str(path)) as f:
        stream = f.streams.video[0]
        middle = int((stream.duration or 0) * 0.6)
        if middle:
            f.seek(middle, stream=stream)
        frame = next(f.decode(stream)).to_image()
    frame.thumbnail((640, 640))
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.save(target, quality=85)


def estimate(mode, quality):
    past = load_json(DATA / "times.json", {}).get(f"{mode}-{quality}", [])
    return sorted(past)[len(past) // 2] if past else DEFAULT_SECONDS[mode][quality]


# ---- ComfyUI ----

async def comfy_up(session):
    try:
        async with session.get(COMFY + "/system_stats", timeout=aiohttp.ClientTimeout(total=5)) as r:
            return r.status == 200
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return False


async def start_comfy(session):
    if await comfy_up(session):
        comfy["state"] = "ready"
        return
    child = comfy["child"]
    if child is None or child.poll() is not None:
        comfy["state"] = "starting"
        # It shares this window, so closing the window stops both
        with open(DATA / "comfyui.log", "w", encoding="utf-8") as log:
            comfy["child"] = child = subprocess.Popen(["cmd", "/c", str(ROOT / "start-comfyui.bat")],
                                                      stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    for _ in range(180):
        if await comfy_up(session):
            comfy["state"] = "ready"
            return
        if child.poll() is not None:
            break
        await asyncio.sleep(1)
    comfy["state"] = "off"
    raise RuntimeError("ComfyUI did not start. The reason is at the end of app-data\\comfyui.log.")


async def post(session, path, body):
    async with session.post(COMFY + path, json=body) as r:
        text = await r.text()
        if r.status != 200:
            raise RuntimeError(f"ComfyUI refused the clip: {text[:400]}")
        return json.loads(text) if text.strip() else {}


async def finished(session, pid):
    async with session.get(f"{COMFY}/history/{pid}") as r:
        entry = (await r.json()).get(pid)
    return entry if entry and entry["status"].get("status_str") else None


async def render(session, job):
    s = job["settings"]
    await start_comfy(session)
    wide, tall, frames = (1280, 704, 121) if s["mode"] == "picture" else (832, 480, 81)
    if s["shape"] == "tall":
        wide, tall = tall, wide
    picture = s.get("picture")
    if picture and not (INPUT / picture).is_file():
        raise RuntimeError("The starting picture is no longer there. Add it again.")
    recipe = SimpleNamespace(prompt=s["prompt"], negative=make_clip.NEGATIVE, name=job["file"], image=picture,
                             image_name=picture, width=wide, height=tall, frames=frames)
    steps = (make_clip.IMAGE_STEPS if picture else make_clip.STEPS)[s["quality"]]
    client = uuid.uuid4().hex
    async with session.ws_connect(f"{COMFY}/ws?clientId={client}", heartbeat=60, max_msg_size=0) as ws:
        if job["cancel"]:
            return None
        reply = await post(session, "/prompt", {"prompt": make_clip.build(recipe, s["seed"], steps),
                                                "client_id": client})
        pid = job["pid"] = reply["prompt_id"]
        job.update(stage="Getting ready", steps=steps, started=time.time())
        while not (entry := await finished(session, pid)):
            if job["cancel"]:
                await post(session, "/queue", {"delete": [pid]})
                await post(session, "/interrupt", {"prompt_id": pid})
                async with session.get(COMFY + "/queue") as r:
                    q = await r.json()
                if not any(item[1] == pid for item in q["queue_running"] + q["queue_pending"]):
                    return None
            try:
                msg = await ws.receive(timeout=5)
            except asyncio.TimeoutError:
                continue
            if msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.ERROR):
                raise RuntimeError("ComfyUI stopped while making this clip.")
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            event = json.loads(msg.data)
            data = event.get("data") or {}
            if data.get("prompt_id") not in (None, pid):
                continue
            if event["type"] == "progress" and data.get("node") == "8":
                job.update(stage="Making the clip", step=data["value"], stepped=time.time())
                if data["value"] >= data["max"]:
                    job["stage"] = "Saving the video"
            elif event["type"] == "executing" and data.get("node") == "9":
                job["stage"] = "Saving the video"
    if entry["status"]["status_str"] != "success":
        if job["cancel"]:
            return None
        notes = [m[1].get("exception_message", "") for m in entry["status"]["messages"] if m[0] == "execution_error"]
        raise RuntimeError("This clip failed. " + (notes[0].strip()[:300] if notes else "It was stopped in ComfyUI."))
    f = entry["outputs"]["11"]["images"][0]
    return ROOT / "ComfyUI" / "output" / f["subfolder"] / f["filename"]


async def worker(app):
    async with aiohttp.ClientSession() as session:
        try:
            await start_comfy(session)
        except RuntimeError as e:
            print(e, flush=True)
        while True:
            job = next((j for j in jobs if j["state"] == "waiting"), None)
            if job is None:
                wake.clear()
                try:
                    await asyncio.wait_for(wake.wait(), 10)
                except asyncio.TimeoutError:
                    comfy["state"] = "ready" if await comfy_up(session) else "off"
                continue
            job.update(state="working", stage="Starting ComfyUI")
            print(f"Making: {job['title']}", flush=True)
            try:
                path = await render(session, job)
            except (RuntimeError, aiohttp.ClientError, OSError, KeyError, ValueError) as e:
                job.update(state="failed", error=str(e) or type(e).__name__)
                print(f"Failed: {job['error']}", flush=True)
                continue
            if path is None:
                job["state"] = "cancelled"
                print("Cancelled", flush=True)
                continue
            clip_id = uuid.uuid5(uuid.NAMESPACE_URL, str(path).lower()).hex
            save_json(info_path(clip_id), {"title": job["title"], "settings": job["settings"]})
            took = round(time.time() - job["started"])
            times = load_json(DATA / "times.json", {})
            key = f"{job['settings']['mode']}-{job['settings']['quality']}"
            times[key] = (times.get(key, []) + [took])[-5:]
            save_json(DATA / "times.json", times)
            job.update(state="done", clip=clip_id, took=took)
            print(f"Done in {took} seconds: {path}", flush=True)


# ---- pages ----

@web.middleware
async def guard(request, handler):
    """Refuse other websites that try to reach this program through the browser."""
    allowed = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
    origin = request.headers.get("Origin")
    if request.host not in allowed or (origin and origin.split("://")[-1] not in allowed) or (
            request.method != "GET" and request.headers.get("X-Local-App") != "1"):
        raise web.HTTPForbidden()
    response = await handler(request)
    if not response.prepared:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
    return response


def public(job):
    out = {k: job.get(k) for k in ("id", "title", "state", "stage", "step", "steps", "error", "clip", "took")}
    if job["state"] == "working":
        expected = estimate(job["settings"]["mode"], job["settings"]["quality"])
        spent = time.time() - job["started"] if job.get("started") else 0
        out["percent"] = round(min(97, 100 * spent / max(expected, 1)))
        if job.get("step") and job["stage"] == "Making the clip":
            # The sampling steps take about nine tenths of the time
            out["percent"] = round(90 * job["step"] / job["steps"])
            expected = spent / (0.9 * job["step"] / job["steps"])
        out["left"] = max(0, round(expected - spent))
    return out


async def state(request):
    clips = await asyncio.to_thread(list_clips)
    return web.json_response({
        "version": VERSION, "comfy": comfy["state"], "clips": clips, "jobs": [public(j) for j in jobs[-20:]],
        "estimates": {m: {q: estimate(m, q) for q in ("draft", "final")} for m in ("text", "picture")}})


def bad(message):
    return web.json_response({"error": message}, status=400)


def keep_picture(raw):
    with Image.open(io.BytesIO(raw)) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((4096, 4096))
        name = f"upload_{uuid.uuid4().hex}.png"
        im.save(INPUT / name)
    return name


async def add_picture(request):
    raw = await request.read()
    try:
        return web.json_response({"picture": await asyncio.to_thread(keep_picture, raw)})
    except (OSError, ValueError, Image.DecompressionBombError):
        return bad("That file is not a picture this program can read. Use PNG, JPG or WebP.")


async def show_picture(request):
    path = INPUT / request.match_info["name"]
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


async def add_job(request):
    try:
        b = await request.json()
        prompt = str(b["prompt"]).strip()
        s = {"prompt": prompt, "mode": b["mode"], "shape": b["shape"], "quality": b["quality"]}
        seed = b.get("seed")
        s["seed"] = random.randrange(2**32) if seed is None else int(seed)
    except (KeyError, TypeError, ValueError):
        return bad("Something in the form is missing.")
    if not prompt:
        return bad("Describe what should happen first.")
    if len(prompt) > 4000:
        return bad("The description is too long. Keep it under 4,000 characters.")
    if s["mode"] not in ("text", "picture") or s["shape"] not in ("wide", "tall") or \
            s["quality"] not in ("draft", "final") or not 0 <= s["seed"] < 2**64:
        return bad("Something in the form is not valid.")
    if s["mode"] == "picture":
        s["picture"] = str(b.get("picture") or "")
        if not re.fullmatch(r"[a-z]{1,12}_[0-9a-f]{32}\.png", s["picture"]) or not (INPUT / s["picture"]).is_file():
            return bad("Add a starting picture first.")
    title = str(b.get("title") or "").strip()[:80] or " ".join(prompt.split()[:6]).rstrip(",.;:")
    job = {"id": uuid.uuid4().hex, "title": title, "settings": s, "state": "waiting", "cancel": False,
           "file": re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")[:50] or "clip"}
    jobs.append(job)
    wake.set()
    return web.json_response({"id": job["id"]})


async def cancel_job(request):
    for job in jobs:
        if job["id"] == request.match_info["id"] and job["state"] in ("waiting", "working"):
            job["cancel"] = True
            if job["state"] == "waiting":
                job["state"] = "cancelled"
            else:
                job["stage"] = "Stopping"
            return web.json_response({})
    raise web.HTTPNotFound()


def find_clip(request):
    found = clip_files().get(request.match_info["id"])
    if not found or not found[0].is_file():
        raise web.HTTPNotFound()
    return found[0]


async def video(request):
    return web.FileResponse(find_clip(request), headers={"Content-Type": "video/mp4"})


async def thumb(request):
    path = find_clip(request)
    target = DATA / "thumbs" / f"{request.match_info['id']}_{int(path.stat().st_mtime)}.jpg"
    if not target.is_file():
        try:
            await asyncio.to_thread(make_thumb, path, target)
        except (OSError, StopIteration, RuntimeError, av.error.FFmpegError):
            raise web.HTTPNotFound()
    return web.FileResponse(target)


async def delete_clip(request):
    clip_id = request.match_info["id"]
    path = find_clip(request)
    if made_here(path):
        try:
            await asyncio.to_thread(to_recycle_bin, path)
        except OSError as e:
            return bad(str(e))
        info_path(clip_id).unlink(missing_ok=True)
        for old in (DATA / "thumbs").glob(f"{clip_id}_*.jpg"):
            old.unlink(missing_ok=True)
        return web.json_response({"done": "deleted"})
    # Clips from other folders (such as a production folder) are only taken off the list; the file stays
    config = load_json(DATA / "config.json", {})
    config["hidden"] = sorted(set(config.get("hidden", [])) | {path.name})
    save_json(DATA / "config.json", config)
    return web.json_response({"done": "hidden"})


async def open_folder(request):
    subprocess.Popen(f'explorer /select,"{find_clip(request)}"')
    return web.json_response({})


def page(path, kind):
    async def send(request):
        return web.FileResponse(path, headers={"Content-Type": kind, "Cache-Control": "no-cache"})
    return send


BRAND_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
               ".svg": "image/svg+xml", ".ico": "image/x-icon"}


def brand():
    """The shared default branding, with anything in app-data/brand/brand.json on top (that file stays on this PC)."""
    out = load_json(ROOT / "app" / "brand" / "brand.json", {})
    mine = load_json(DATA / "brand" / "brand.json", {})
    colors = {**out.get("colors", {}), **mine.get("colors", {})}
    out.update(mine)
    out["colors"] = colors
    return out


def brand_name():
    b = brand()
    return " ".join(x for x in (b.get("name"), b.get("name_highlight")) if x) or "Video Generator"


async def brand_info(request):
    b = brand()
    return web.json_response({k: b.get(k) for k in ("name", "name_highlight", "tagline", "colors")},
                             headers={"Cache-Control": "no-cache"})


async def brand_file(request):
    name = brand().get("about_image" if request.match_info["which"] == "about" else "logo") or "logo.svg"
    for folder in (DATA / "brand", ROOT / "app" / "brand"):
        path = (folder / pathlib_name(name))
        if path.suffix.lower() in BRAND_TYPES and path.is_file():
            return web.FileResponse(path, headers={"Content-Type": BRAND_TYPES[path.suffix.lower()],
                                                   "Cache-Control": "no-cache"})
    raise web.HTTPNotFound()


def pathlib_name(name):
    return Path(str(name)).name  # a file name only, never a path to somewhere else


def make_app():
    app = web.Application(middlewares=[guard], client_max_size=MAX_PICTURE)
    r = app.router
    r.add_get("/", page(WEB / "index.html", "text/html; charset=utf-8"))
    r.add_get("/credits", page(ROOT / "CREDITS.md", "text/plain; charset=utf-8"))
    r.add_get("/licenses/comfyui", page(ROOT / "licenses" / "ComfyUI-GPL-3.0.txt", "text/plain; charset=utf-8"))
    r.add_get("/api/state", state)
    r.add_post("/api/picture", add_picture)
    r.add_get("/picture/{name:[a-z]{1,12}_[0-9a-f]{32}\\.png}", show_picture)
    r.add_get("/brand", brand_info)
    r.add_get("/brand/{which:logo|about}", brand_file)
    r.add_post("/api/job", add_job)
    r.add_post("/api/job/{id}/cancel", cancel_job)
    r.add_get("/video/{id}", video)
    r.add_get("/thumb/{id}", thumb)
    r.add_post("/api/clip/{id}/folder", open_folder)
    r.add_post("/api/clip/{id}/delete", delete_clip)

    async def background(app):
        task = asyncio.create_task(worker(app))
        yield
        task.cancel()
        child = comfy["child"]
        if child and child.poll() is None:  # only the ComfyUI this program started
            subprocess.run(["taskkill", "/PID", str(child.pid), "/T", "/F"], capture_output=True)

    app.cleanup_ctx.append(background)
    return app


async def opened(app):
    print(f"\n  {brand_name()} is running.\n"
          "  Keep this window open while you use it. Close it to shut everything down.\n", flush=True)
    if app["browser"]:
        webbrowser.open(f"http://127.0.0.1:{PORT}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--port", type=int, default=PORT, help="for testing a second copy")
    a = p.parse_args()
    PORT = a.port
    DATA.mkdir(exist_ok=True)
    CLIPS.mkdir(parents=True, exist_ok=True)
    INPUT.mkdir(parents=True, exist_ok=True)
    application = make_app()
    application["browser"] = not a.no_browser

    async def main():
        runner = web.AppRunner(application, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "127.0.0.1", PORT).start()
            await opened(application)
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except OSError as e:
        sys.exit(f"Could not start: {e}")

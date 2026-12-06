"""Vibe Motion: describe an animated graphic (kinetic type, a chart, a logo reveal) and get an MP4.

A chat model writes the animation as a small canvas drawing function. The page plays it in a sandboxed frame so you
see it at once, and "Make the video" draws it frame by frame in your browser; the frames come here and ffmpeg turns
them into an MP4 that is saved like any other creation. Only the writing is billed (one short chat call).
Remix = the same call with the previous code and what you want changed.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Request

import library
from clipping import _choose, _need_ffmpeg, _run, owner_of
from common import json_body, need_key
from providers import ProviderError

router = APIRouter()

SIZES = {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (1080, 1080), "4:3": (960, 720)}
FPS = 30
DURATIONS = (3, 5, 8, 10)
MAX_FRAME_BYTES = 4 * 2**20
KEEP_SECS = 3600
MAX_CODE = 60_000

_renders: dict[str, dict] = {}

BRIEF = """You write a canvas animation for a short motion-graphics video. Answer with ONE JavaScript code block and nothing else.

The block defines exactly one function: function draw(ctx, t, W, H, D)
- ctx is a 2D canvas context, W x H pixels ({W}x{H}), t is the time in seconds from 0 to D, D is {D} seconds.
- draw is called once per frame with any t in any order: it must be a pure function of t. Keep no state between calls.
- These helpers already exist: clamp(x,a,b), lerp(a,b,k), ease(k) (in-out cubic, k from 0 to 1), easeOut(k), easeBack(k) (slight overshoot), rand(seed) (a repeatable number from 0 to 1), PI.
- Paint every pixel each frame (start with a background). Size everything from W and H so it works at this shape.
- No images, no network, no DOM, no Date, no Math.random (use rand(seed)), no external fonts: write text with ctx.font = '700 64px -apple-system, "Segoe UI", Helvetica, Arial, sans-serif'.
- Make it look professional: a considered colour palette, gradients, soft shadows, generous spacing, large readable type, staggered entrances with easing, a clear start, and a hold on the final state for the last second.
"""


def _brief(ratio: str, seconds: int) -> str:
    width, height = SIZES[ratio]
    return BRIEF.replace("{W}", str(width)).replace("{H}", str(height)).replace("{D}", str(seconds))


def prompt_for(body: dict, ratio: str, seconds: int) -> str:
    text = _brief(ratio, seconds)
    previous, error = str(body.get("code") or "")[:MAX_CODE], str(body.get("error") or "")[:400]
    wanted = str(body.get("prompt") or "").strip()[:2000]
    if previous and error:
        return text + f"\nThis code failed when it ran with the error: {error}\nFix it and keep the same look.\n\nCode:\n```js\n{previous}\n```"
    if previous:
        return text + f"\nHere is the current animation. Change it as asked and keep everything else as it is.\n\nChange: {wanted}\n\nCode:\n```js\n{previous}\n```"
    return text + f"\nThe animation to make: {wanted}"


def extract_code(reply: str) -> str:
    match = re.search(r"```(?:js|javascript)?\s*\n(.*?)```", reply or "", re.S)
    code = (match.group(1) if match else reply or "").strip()
    if not re.search(r"function\s+draw\s*\(", code):
        raise ProviderError("The model did not write a usable animation. Try again.", 502)
    return code


@router.post("/studio/api/vibe/write")
async def write(request: Request):
    provider, key = need_key(request)
    if not provider.chat_models:
        raise ProviderError(f"Vibe Motion is not available with {provider.name}. Switch to another provider in Settings.", 400)
    body = await json_body(request)
    ratio = body.get("ratio") if body.get("ratio") in SIZES else "16:9"
    seconds = int(body.get("duration")) if body.get("duration") in DURATIONS else 5
    if not str(body.get("prompt") or "").strip():
        raise ProviderError("Describe the animation first.", 400)
    reply = await _choose(provider, key, prompt_for(body, ratio, seconds))
    return {"code": extract_code(reply), "ratio": ratio, "duration": seconds}


# ── frames to video ──────────────────────────────────────────────────────────────────────
def _sweep() -> None:
    for render_id in [r for r, v in _renders.items() if time.time() - v["at"] > KEEP_SECS]:
        shutil.rmtree(_renders.pop(render_id)["dir"], ignore_errors=True)


@router.post("/studio/api/vibe/render")
async def start_render(request: Request):
    _, key = need_key(request)
    _need_ffmpeg()
    _sweep()
    render_id = uuid.uuid4().hex
    _renders[render_id] = {"owner": owner_of(key), "dir": tempfile.mkdtemp(prefix="oh-vibe-"), "at": time.time(), "n": 0}
    return {"id": render_id}


def _mine(request: Request, render_id: str) -> dict:
    _, key = need_key(request)
    render = _renders.get(render_id)
    if not render or render["owner"] != owner_of(key):
        raise ProviderError("This render is gone. Start again.", 404)
    return render


@router.put("/studio/api/vibe/render/{render_id}/{index}")
async def put_frame(request: Request, render_id: str, index: int):
    render = _mine(request, render_id)
    data = await request.body()
    if not 0 <= index < FPS * max(DURATIONS) or not data or len(data) > MAX_FRAME_BYTES:
        raise ProviderError("That frame is not valid.", 400)
    (Path(render["dir"]) / f"f{index:05d}.jpg").write_bytes(data)
    render["at"] = time.time()
    return {"ok": True}


@router.post("/studio/api/vibe/render/{render_id}/finish")
async def finish_render(request: Request, render_id: str):
    render = _mine(request, render_id)
    provider, _ = need_key(request)
    body = await json_body(request)
    ratio = body.get("ratio") if body.get("ratio") in SIZES else "16:9"
    seconds = int(body.get("duration")) if body.get("duration") in DURATIONS else 5
    folder = Path(render["dir"])
    frames = FPS * seconds
    if len(list(folder.glob("f*.jpg"))) < frames:
        raise ProviderError("Some frames did not arrive. Try again.", 400)
    out = folder / "video.mp4"
    await _run("ffmpeg", "-v", "error", "-nostdin", "-y", "-framerate", str(FPS), "-i", str(folder / "f%05d.jpg"),
               "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(out), timeout=600)
    url = library.save_file(out.read_bytes(), "video/mp4")
    prompt = str(body.get("prompt") or "").strip()[:500]
    creation = library.add_creation(provider=provider.id, mode="video", body={"model": "vibe-motion", "prompt": prompt},
                                    params={"code": str(body.get("code") or "")[:MAX_CODE], "ratio": ratio,
                                            "duration": seconds}, tool="vibe-motion", running=True)
    library.finish_creation(creation, media=[url])
    shutil.rmtree(_renders.pop(render_id)["dir"], ignore_errors=True)
    return {"url": url}

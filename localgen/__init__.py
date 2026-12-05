"""Models that run on this computer: no API key, nothing is sent anywhere.

Optional: each needs its engine first (pictures: `pip install -r requirements-local.txt`; video:
`scripts/build_video_engine.sh` and ffmpeg). Weights are downloaded from Hugging Face when you ask for them, into `./models`.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import random
import shutil
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

import httpx

from providers import ProviderError
from providers.base import Output

ROOT = Path(__file__).parent.parent
MODELS_DIR = Path(os.environ.get("MODELS_DIR") or ROOT / "models").resolve()
PROVIDER_ID = "local"
log = logging.getLogger("open-higgsfield")
ENGINE_DIR = ROOT / "engine"                # where scripts/build_video_engine.sh puts stable-diffusion.cpp

# width x height for each aspect ratio, all about one megapixel
SIZES = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344), "4:3": (1152, 896), "3:4": (896, 1152),
         "3:2": (1216, 832), "2:3": (832, 1216)}
# video sizes, about 0.4 megapixels ("480p"); both sides are multiples of 32
VIDEO_SIZES = {"16:9": (864, 480), "9:16": (480, 864), "1:1": (640, 640), "4:3": (736, 544), "3:4": (544, 736)}
VIDEO_FRAMES = {2: 56, 5: 124}              # seconds shown in the page -> frames at 24 fps (H3 takes 17k + 5)


def _file(role: str, repo: str, revision: str, path: str, size: int, sha256: str) -> dict:
    return {"role": role, "repo": repo, "revision": revision, "path": path, "size": size, "sha256": sha256,
            "name": path.rsplit("/", 1)[-1]}


_H3_REPO, _H3_REV = "Comfy-Org/MiniMax-H3", "4b53a35191437de05370da548e59aeabe2a5a09a"
_H3_GGUF_REPO, _H3_GGUF_REV = "leejet/MiniMax-H3-GGUF", "eee1dd2f05b755b28bd1b785925cbfeebfcba9d9"

# `role` is the engine argument that takes the file. Revisions and checksums are pinned.
MODELS = {
    "local/z-image-turbo": {
        # `key` is the cloud catalog's name for the same model, so this computer is listed as one of its hosts
        "key": "tongyimaizimageturbo", "label": "z-image-turbo", "creator": "Alibaba", "license": "Apache-2.0",
        "kind": "image", "steps": 8, "cfg_scale": 1.0,
        "files": [
            _file("diffusion_model_path", "leejet/Z-Image-Turbo-GGUF", "c61c0e422dc8b541b7548cf33a4ef8302b0f8085",
                  "z_image_turbo-Q4_K.gguf", 3864250304,
                  "14b375ab4f226bc5378f68f37e899ef3c2242b8541e61e2bc1aff40976086fbd"),
            _file("llm_path", "unsloth/Qwen3-4B-Instruct-2507-GGUF", "a06e946bb6b655725eafa393f4a9745d460374c9",
                  "Qwen3-4B-Instruct-2507-Q4_K_M.gguf", 2497281120,
                  "3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597"),
            _file("vae_path", "Comfy-Org/Z-Image-Turbo", "6fc90a3b1b653e935a0d175e260736de25b84df5",
                  "split_files/vae/ae.safetensors", 335304388,
                  "afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"),
        ],
    },
    "local/minimax-h3": {
        "key": "minimaxh3", "label": "minimax/h3", "creator": "MiniMax", "kind": "video", "steps": 20,
        "cfg_scale": 1.0,
        "license": "MiniMax H3 Community License. It gives no rights in the US, EU, UK or South Korea, "
                   "including to the videos you make",
        "files": [
            _file("--diffusion-model", _H3_GGUF_REPO, _H3_GGUF_REV, "minimax_h3_fl2va_pruned-Q4_K_M.gguf",
                  11420663904, "dd948e08ad0ba3c71bd42f368e283dd82e790f5122a63b276e22a3e0283d0c10"),
            _file("--llm", _H3_GGUF_REPO, _H3_GGUF_REV, "qwen3vl_32b_minimax_h3-Q4_K_M.gguf", 18218065024,
                  "11e6efe70a57ce7f4838c47bdbd1a1c4b8ce10e2b7747f1b065990b70f4b05fc"),
            _file("--vae", _H3_REPO, _H3_REV, "vae/minimax_h3_video_vae_fp16.safetensors", 5207808496,
                  "7c1f131492e7eddacaac9069a61b81bdd39de5cc96561e677c5eab1cdce5e522"),
            _file("--audio-vae", _H3_REPO, _H3_REV, "vae/minimax_h3_audio_vae_fp32.safetensors", 605254808,
                  "8e505d95dd1561d47abd43d4238fd40d9bb1ae9e147ed0a4cba778d76ae4db48"),
        ],
    },
}

_downloads: dict[str, dict] = {}        # slug -> {"error": str|None, "running": bool}
_download_lock = threading.Lock()
_generating = asyncio.Lock()            # one at a time: a second model would not fit in memory


def video_engine() -> Optional[str]:
    """The stable-diffusion.cpp command line program that makes videos."""
    built = ENGINE_DIR / "build" / "bin" / "sd-cli"
    return os.environ.get("SD_CLI") or (str(built) if built.is_file() else shutil.which("sd-cli"))


def installed(slug: str) -> bool:
    if MODELS[slug]["kind"] == "video":
        return bool(video_engine() and shutil.which("ffmpeg"))
    return importlib.util.find_spec("stable_diffusion_cpp") is not None


def is_local(model: object) -> bool:
    return str(model or "").startswith("local/")


def _host(slug: str) -> dict:
    """This computer as a host in the model picker. Until the engine is installed it has no price, so the picker
    never chooses it by itself."""
    ready_to_use = installed(slug)
    video = MODELS[slug]["kind"] == "video"
    return {
        "slug": slug, "provider": "This computer",
        "modes": ["text_to_video", "image_to_video"] if video else ["text_to_image"],
        "price": "Free" if ready_to_use else "Free, needs setup", "price_value": 0 if ready_to_use else None,
        "end_image": video, "ratios": list(VIDEO_SIZES if video else SIZES), "img_tiers": [], "img_qualities": [],
        "custom_size": "", "durations": [float(s) for s in VIDEO_FRAMES] if video else None,
        "ref_max_total_secs": None, "resolutions": ["480p"] if video else [], "res_prices": None,
        "ref_video_billed": False, "default_resolution": "480p" if video else None, "img_formats": [],
        "img_backgrounds": [], "img_format_text_only": False}


def add_to_catalog(models: list[dict], kind: str) -> list[dict]:
    """The provider's models with this computer added: first among the hosts once the engine is installed, last
    before that. A model the provider does not have gets its own row."""
    models = list(models)                       # the provider keeps its own list: never change it in place
    for slug, model in MODELS.items():
        if model["kind"] != kind:
            continue
        host = _host(slug)
        at = next((i for i, row in enumerate(models) if row["key"] == model["key"]), None)
        if at is None:
            models.append({"key": model["key"], "label": model["label"], "creator": model["creator"],
                           "providers": [host]})
            continue
        hosts = models[at]["providers"]
        models[at] = {**models[at], "providers": [host, *hosts] if installed(slug) else [*hosts, host]}
    return models


# ── files ────────────────────────────────────────────────────────────────────────────────
def _folder(slug: str) -> Path:
    return MODELS_DIR / slug.split("/", 1)[1]


def _have(slug: str, file: dict) -> bool:
    """A file gets its final name only after its checksum matched."""
    path = _folder(slug) / file["name"]
    return path.is_file() and path.stat().st_size == file["size"]


def ready(slug: str) -> bool:
    return slug in MODELS and all(_have(slug, f) for f in MODELS[slug]["files"])


def status(slug: str) -> dict:
    files = MODELS[slug]["files"]
    done = 0
    for file in files:
        path = _folder(slug) / file["name"]
        part = path.with_name(path.name + ".part")
        done += file["size"] if _have(slug, file) else part.stat().st_size if part.is_file() else 0
    job = _downloads.get(slug) or {}
    return {"slug": slug, "label": MODELS[slug]["label"], "license": MODELS[slug]["license"], "ready": ready(slug),
            "installed": installed(slug), "kind": MODELS[slug]["kind"],
            "downloading": bool(job.get("running")), "error": job.get("error"), "done_bytes": done,
            "total_bytes": sum(f["size"] for f in files)}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fetch(slug: str, file: dict) -> None:
    """Download one file, continuing a partial one."""
    target = _folder(slug) / file["name"]
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if have > file["size"]:
        part.unlink()
        have = 0
    if have < file["size"]:
        url = f"https://huggingface.co/{file['repo']}/resolve/{file['revision']}/{file['path']}"
        headers = {"Range": f"bytes={have}-"} if have else {}
        with httpx.stream("GET", url, headers=headers, follow_redirects=True,
                          timeout=httpx.Timeout(60.0, connect=15.0)) as response:
            response.raise_for_status()
            with part.open("ab" if response.status_code == 206 else "wb") as handle:
                for chunk in response.iter_bytes(1 << 20):
                    handle.write(chunk)
    if part.stat().st_size < file["size"]:
        raise ProviderError("The download stopped early. Try again to continue it.")
    if _sha256(part) != file["sha256"]:
        part.unlink()
        raise ProviderError("The downloaded file is damaged. Try again.")
    part.replace(target)


def _download(slug: str) -> None:
    error = None
    try:
        for file in MODELS[slug]["files"]:
            if not _have(slug, file):
                _fetch(slug, file)
    except ProviderError as exc:
        error = exc.message
    except (httpx.HTTPError, OSError) as exc:
        log.warning("model download failed: %s", exc)
        error = "The download failed. Check your connection and try again."
    _downloads[slug] = {"running": False, "error": error}


def start_download(slug: str) -> None:
    if slug not in MODELS or not installed(slug):
        raise ProviderError("That local model is not available.", 400)
    with _download_lock:
        if ready(slug) or (_downloads.get(slug) or {}).get("running"):
            return
        _folder(slug).mkdir(parents=True, exist_ok=True)
        state = status(slug)
        needed = state["total_bytes"] - state["done_bytes"]
        if shutil.disk_usage(MODELS_DIR).free < needed + 1_000_000_000:
            raise ProviderError(f"Not enough disk space: this needs {needed / 1e9:.1f} GB free.", 400)
        _downloads[slug] = {"running": True, "error": None}
        threading.Thread(target=_download, args=(slug,), daemon=True).start()


# ── generating ───────────────────────────────────────────────────────────────────────────
def _usable(body: dict, kind: str) -> str:
    slug = str(body.get("model") or "")
    if slug not in MODELS or MODELS[slug]["kind"] != kind:
        raise ProviderError("That local model is not available.", 400)
    if not installed(slug):
        raise ProviderError("Install the local engine first: see Local models in the README.", 400)
    if not ready(slug):
        raise ProviderError("Download this model first.", 400)
    return slug


async def generate_image(body: dict) -> list[Output]:
    """Runs in a separate process, so running out of memory cannot take the app down with it."""
    slug = _usable(body, "image")
    if body.get("input_references"):
        raise ProviderError("This local model makes pictures from text only.", 400)
    model = MODELS[slug]
    width, height = SIZES.get(str(body.get("aspect_ratio")), SIZES["1:1"])
    try:
        count = max(1, min(int(body.get("n") or 1), 4))
    except (TypeError, ValueError):
        count = 1
    async with _generating:
        with tempfile.TemporaryDirectory() as out:
            job = {"files": {f["role"]: str(_folder(slug) / f["name"]) for f in model["files"]},
                   "prompt": str(body.get("prompt") or ""), "width": width, "height": height, "count": count,
                   "steps": model["steps"], "cfg_scale": model["cfg_scale"], "out": out}
            process = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "localgen.worker", cwd=ROOT, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            try:
                _, stderr = await asyncio.wait_for(process.communicate(json.dumps(job).encode()), timeout=30 * 60)
            except asyncio.TimeoutError as exc:
                raise ProviderError("The local model took too long.") from exc
            finally:
                if process.returncode is None:
                    process.kill()
            pictures = sorted(Path(out).glob("*.png"))
            if process.returncode != 0 or len(pictures) != count:
                log.warning("local model failed (exit %s): %s", process.returncode,
                            stderr.decode(errors="replace")[-2000:])
                raise ProviderError("The local model failed. It may have run out of memory: close other apps and "
                                    "try again.")
            return [Output(content=p.read_bytes(), content_type="image/png") for p in pictures]


def video_job(body: dict, local_file: Callable[[str], Optional[Path]]) -> dict:
    """Check a video request before it is accepted. `local_file` finds one of this app's own files."""
    slug = _usable(body, "video")
    if body.get("input_references") or body.get("input_video_references") or body.get("input_audio_references"):
        raise ProviderError("This local model takes text, or a first and last frame, not reference files.", 400)
    frames = {}
    for flag, field in (("--init-img", "start_image_url"), ("--end-img", "end_image_url")):
        if body.get(field):
            path = local_file(str(body[field]))
            if not path:
                raise ProviderError("That picture is not in your library. Add it again.", 400)
            frames[flag] = str(path)
    try:
        seconds = float(body.get("duration_secs") or 2)
    except (TypeError, ValueError):
        seconds = 2
    seed = body.get("seed")
    return {"slug": slug, "prompt": str(body.get("prompt") or ""), "frames": frames,
            "size": VIDEO_SIZES.get(str(body.get("aspect_ratio")), VIDEO_SIZES["16:9"]),
            "count": VIDEO_FRAMES[2 if seconds < 4 else 5],
            "seed": seed if isinstance(seed, int) else random.randrange(2**31)}


def _video_command(job: dict, output: Path) -> list[str]:
    model = MODELS[job["slug"]]
    width, height = job["size"]
    command = [video_engine(), "-M", "vid_gen"]
    for file in model["files"]:
        command += [file["role"], str(_folder(job["slug"]) / file["name"])]
    for flag, path in job["frames"].items():
        command += [flag, path]
    # weights wait in main memory until their turn, so a 24 GB graphics card is enough
    return command + ["-p", job["prompt"], "-W", str(width), "-H", str(height), "--video-frames", str(job["count"]),
                      "--fps", "24", "--steps", str(model["steps"]), "--cfg-scale", str(model["cfg_scale"]),
                      "-s", str(job["seed"]), "--rng", "cpu", "--offload-to-cpu", "-o", str(output)]


async def _run(command: list[str], log_file: Path) -> None:
    with log_file.open("wb") as handle:
        process = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.DEVNULL, stdout=handle,
                                                       stderr=handle)
        try:
            await asyncio.wait_for(process.wait(), timeout=2 * 60 * 60)
        except asyncio.TimeoutError as exc:
            raise ProviderError("The local model took too long.") from exc
        finally:
            if process.returncode is None:
                process.kill()
    if process.returncode != 0:
        log.warning("local video failed (exit %s): %s", process.returncode,
                    log_file.read_bytes()[-2000:].decode(errors="replace"))
        raise ProviderError("The local model failed. It may have run out of memory: close other apps and try again.")


async def generate_video(job: dict) -> Output:
    """One video with sound, as an MP4. Takes minutes, and waits for the generation before it."""
    async with _generating:
        with tempfile.TemporaryDirectory() as folder:
            raw, mp4 = Path(folder) / "video.avi", Path(folder) / "video.mp4"
            await _run(_video_command(job, raw), Path(folder) / "engine.log")
            if not raw.is_file():
                raise ProviderError("The local model made no video.")
            # the engine writes AVI, which browsers do not play
            await _run([shutil.which("ffmpeg"), "-loglevel", "error", "-i", str(raw), "-c:v", "libx264", "-crf", "18",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(mp4)],
                       Path(folder) / "ffmpeg.log")
            return Output(content=mp4.read_bytes(), content_type="video/mp4")

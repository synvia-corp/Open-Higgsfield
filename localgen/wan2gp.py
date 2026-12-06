"""Wan2GP (https://github.com/deepbeepmeep/Wan2GP): video and big picture models on your own NVIDIA or AMD graphics card.

You install Wan2GP yourself; this app only drives it. Two ways to reach it, chosen by what you type in the box under the prompt:
  a folder    the Wan2GP folder on this computer: each run is `python wgp.py --process settings.json`
  an address  its MCP server on another computer (`python wgp.py --mcp --mcp-api-version 1 --mcp-transport
              streamable-http --mcp-host 0.0.0.0 --mcp-port 7866`), like http://192.168.1.42:7866/mcp
Wan2GP downloads a model's weights itself the first time the model is used.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import platform
import re
import tempfile
from pathlib import Path
from typing import Optional

import httpx

import library
from providers import ProviderError
from providers.base import Output

log = logging.getLogger("open-higgsfield")
PROTOCOL = "2025-06-18"
TIMEOUT_SECS = 2 * 60 * 60
RES_480 = {"16:9": "832x480", "9:16": "480x832", "1:1": "720x720", "4:3": "832x624", "3:4": "624x832"}
RES_720 = {"16:9": "1280x720", "9:16": "720x1280", "1:1": "960x960", "4:3": "1104x832", "3:4": "832x1104"}
RES_IMAGE = {"1:1": "1024x1024", "16:9": "1280x720", "9:16": "720x1280", "4:3": "1104x832", "3:4": "832x1104"}


def _model(model_type: str, label: str, creator: str, kind: str, sizes: dict, **extra) -> dict:
    return {"engine": "wan2gp", "model_type": model_type, "label": label, "creator": creator, "kind": kind,
            "key": "wan2gp" + model_type.lower().replace("_", "").replace(".", ""), "sizes": sizes, "files": [],
            "license": "set by the model; see Wan2GP", **extra}


# `model_type` is the basename of <Wan2GP>/defaults/<model_type>.json
MODELS = {
    "local/wan2gp-flux": _model("flux", "flux-dev", "Black Forest Labs", "image", RES_IMAGE),
    "local/wan2gp-qwen-image": _model("qwen_image_20B", "qwen-image", "Alibaba", "image", RES_IMAGE),
    "local/wan2gp-wan21-t2v-1.3b": _model("t2v_1.3B", "wan-2.1-1.3b", "Alibaba", "video", RES_480,
                                          modes=["text_to_video"]),
    "local/wan2gp-wan22-t2v": _model("t2v_2_2", "wan-2.2-t2v", "Alibaba", "video", RES_480, modes=["text_to_video"]),
    "local/wan2gp-wan22-i2v": _model("i2v_2_2", "wan-2.2-i2v", "Alibaba", "video", RES_480,
                                     modes=["image_to_video"], end_image=False),
    "local/wan2gp-hunyuan-video": _model("hunyuan_1_5_480_t2v", "hunyuan-video-1.5", "Tencent", "video", RES_480,
                                         modes=["text_to_video"]),
    "local/wan2gp-ltx2-distilled": _model("ltx2_22B_distilled", "ltx-2-distilled", "Lightricks", "video", RES_720,
                                          modes=["text_to_video"]),
}
for _m in MODELS.values():
    if _m["kind"] == "video":
        _m.setdefault("end_image", False)
        _m["frames"] = {5: 0}            # about five seconds: the length is left to the model's own default


# ── where Wan2GP is ──────────────────────────────────────────────────────────────────────
def _config_file() -> Path:
    return library.DATA / "wan2gp.json"


def target() -> str:
    try:
        return str(json.loads(_config_file().read_text()).get("target") or "")
    except (OSError, ValueError):
        return ""


def is_remote(value: str) -> bool:
    return value.lower().startswith(("http://", "https://"))


def mcp_url(value: str) -> str:
    value = value.strip().rstrip("/")
    return value if value.endswith("/mcp") else value + "/mcp"


def is_set() -> bool:
    return bool(target())


def _python(folder: Path) -> Path:
    return folder / "venv" / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")


def _install(value: str) -> tuple[Path, Path]:
    folder = Path(value).expanduser()
    if not folder.is_dir():
        raise ProviderError(f"Folder not found: {folder}", 400)
    if not (folder / "wgp.py").is_file():
        raise ProviderError("wgp.py is not in that folder. Pick the folder where you installed Wan2GP.", 400)
    python = _python(folder)
    if not python.is_file():
        raise ProviderError(f"Python not found at {python}. Install Wan2GP with its install script first.", 400)
    return folder, python


def _tail(text: str, lines: int = 6) -> str:
    return "\n".join([l for l in text.replace("\r", "\n").splitlines() if l.strip()][-lines:])[-600:]


# ── settings ─────────────────────────────────────────────────────────────────────────────
def settings_for(model: dict, job: dict) -> dict:
    sizes = model["sizes"]
    settings = {"model_type": model["model_type"], "prompt": job["prompt"],
                "resolution": sizes.get(job.get("ratio")) or next(iter(sizes.values())), "seed": job["seed"]}
    if job.get("image"):
        settings["image_start"] = job["image"]
    return settings


# ── a folder on this computer ────────────────────────────────────────────────────────────
async def _wgp(folder: Path, python: Path, args: list[str], timeout: float) -> tuple[int, str]:
    process = await asyncio.create_subprocess_exec(
        str(python), "wgp.py", *args, cwd=str(folder), env={**os.environ, "PYTHONUNBUFFERED": "1"},
        stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(process.communicate(), timeout)
    except asyncio.TimeoutError as exc:
        process.kill()
        raise ProviderError("Wan2GP took too long.", 504) from exc
    return process.returncode or 0, out.decode("utf-8", "replace")


async def _check_folder(value: str) -> None:
    folder, python = _install(value)
    with tempfile.TemporaryDirectory() as run:
        settings = Path(run) / "check.json"
        settings.write_text(json.dumps({"model_type": "t2v_1.3B", "prompt": "check", "seed": 1}))
        code, out = await _wgp(folder, python, ["--process", str(settings), "--dry-run"], 180)
    done = re.search(r"Validation complete\.\s*(\d+)/(\d+) task", out)
    if code != 0 or not done or done.group(1) != done.group(2):
        raise ProviderError("Wan2GP did not accept a test run: " + (_tail(out, 3) or f"exit code {code}"), 400)


def _has_model(folder: Path, model_type: str) -> bool:
    return (folder / "defaults" / f"{model_type}.json").is_file()


async def _run_folder(value: str, model: dict, settings: dict) -> Output:
    folder, python = _install(value)
    if not _has_model(folder, model["model_type"]):
        raise ProviderError(f"Your Wan2GP does not have {model['label']}. Update Wan2GP (git pull) and try again.", 400)
    with tempfile.TemporaryDirectory() as run:
        out_dir = Path(run) / "out"
        out_dir.mkdir()
        file = Path(run) / "settings.json"
        file.write_text(json.dumps(settings))
        code, out = await _wgp(folder, python, ["--process", str(file), "--output-dir", str(out_dir)], TIMEOUT_SECS)
        if code != 0:
            log.warning("wan2gp failed (exit %s): %s", code, out[-1500:])
            if "out of memory" in out.lower():
                raise ProviderError("Wan2GP ran out of graphics memory. Try a smaller model.", 500)
            raise ProviderError("Wan2GP failed: " + (_tail(out, 3) or f"exit code {code}"), 500)
        saved = re.search(r"saved to Path:\s*(.+)", out)
        found = Path(saved.group(1).strip()) if saved and Path(saved.group(1).strip()).is_file() else None
        if not found:
            media = [p for p in out_dir.iterdir() if p.suffix.lower() in (".mp4", ".mkv", ".mov", ".webm", ".png", ".jpg", ".jpeg", ".webp")]
            found = max(media, key=lambda p: p.stat().st_mtime, default=None)
        if not found:
            raise ProviderError("Wan2GP finished but made no file.", 500)
        return _output(found.read_bytes(), found.name)


def _output(content: bytes, name: str) -> Output:
    ext = name.rsplit(".", 1)[-1].lower()
    kind = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "webm": "video/webm"}.get(ext, "video/mp4")
    return Output(content=content, content_type=kind)


# ── another computer, over MCP ───────────────────────────────────────────────────────────
class _Mcp:
    def __init__(self, url: str) -> None:
        self.url = mcp_url(url)
        self.session: Optional[str] = None
        self.next = 1
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))

    async def close(self) -> None:
        await self.http.aclose()

    async def rpc(self, method: str, params: dict, notify: bool = False) -> Optional[dict]:
        body = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notify:
            body["id"] = self.next
            self.next += 1
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": PROTOCOL, **({"Mcp-Session-Id": self.session} if self.session else {})}
        try:
            response = await self.http.post(self.url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach Wan2GP at that address. Is its MCP server running?", 502) from exc
        self.session = response.headers.get("mcp-session-id") or self.session
        if response.status_code >= 400:
            raise ProviderError(f"Wan2GP answered with an error ({response.status_code}).", 502)
        if notify:
            return None
        text = response.text
        if "text/event-stream" in response.headers.get("content-type", ""):
            messages = [json.loads(l[5:]) for l in text.splitlines() if l.startswith("data:") and l[5:].strip()]
            message = next((m for m in messages if m.get("id") == body["id"]), None)
        else:
            message = json.loads(text) if text else None
        if not message:
            raise ProviderError("Wan2GP gave no answer.", 502)
        if message.get("error"):
            raise ProviderError("Wan2GP: " + str(message["error"].get("message") or message["error"])[:300], 502)
        return message.get("result") or {}

    async def start(self) -> None:
        await self.rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                      "clientInfo": {"name": "open-higgsfield", "version": "1"}})
        await self.rpc("notifications/initialized", {}, notify=True)

    async def tool(self, name: str, args: dict):
        result = await self.rpc("tools/call", {"name": name, "arguments": args}) or {}
        payload = result.get("structuredContent")
        if payload is None:
            payload = "\n".join(str(c.get("text", "")) for c in result.get("content") or [])
        if result.get("isError"):
            raise ProviderError("Wan2GP: " + str(payload)[:300], 502)
        return payload

    def link(self, relative: str) -> str:
        return str(httpx.URL(self.url).join(relative))


async def _check_remote(value: str) -> None:
    mcp = _Mcp(value)
    try:
        await mcp.start()
        names = {t.get("name") for t in (await mcp.rpc("tools/list", {}) or {}).get("tools") or []}
        if not {"wangp_generate", "wangp_get_job"} <= names:
            raise ProviderError("That server does not offer Wan2GP generation. Start it with --mcp-api-version 1.", 400)
    finally:
        await mcp.close()


async def _run_remote(value: str, model: dict, settings: dict, image: Optional[Path]) -> Output:
    mcp = _Mcp(value)
    try:
        await mcp.start()
        try:
            await mcp.tool("wangp_get_model_availability", {"model_type": model["model_type"]})
        except ProviderError as exc:
            if "unknown model_type" in exc.message.lower():
                raise ProviderError(f"That Wan2GP does not have {model['label']}. Update it and try again.", 400) from exc
        if image:
            slot = await mcp.tool("wangp_create_gallery_upload", {"filename": image.name})
            put = await mcp.http.put(mcp.link(slot["upload_url"]), content=image.read_bytes(),
                                     headers={"Content-Type": "application/octet-stream"})
            media = put.json().get("media_id") if put.status_code < 400 else None
            if not media:
                raise ProviderError("Wan2GP did not take the start picture.", 502)
            settings = {**settings, "image_start": media}
        job = await mcp.tool("wangp_generate", {"source": settings, "wait": False, "event_limit": 0})
        job_id = job.get("job_id")
        if not job_id:
            raise ProviderError("Wan2GP did not start the job.", 502)
        waited = 0.0
        while not job.get("done"):
            if waited > TIMEOUT_SECS:
                raise ProviderError("Wan2GP took too long.", 504)
            await asyncio.sleep(2)
            waited += 2
            job = await mcp.tool("wangp_get_job", {"job_id": job_id, "event_limit": 0})
        result = job.get("result") or {}
        if result.get("cancelled") or not result.get("success"):
            errors = "; ".join(str(e.get("message") or e) for e in result.get("errors") or [])
            raise ProviderError("Wan2GP failed" + (": " + errors[:300] if errors else "."), 500)
        item = (result.get("gallery_items") or [None])[0]
        if not item or not item.get("media_id"):
            raise ProviderError("Wan2GP finished but made no file.", 500)
        slot = await mcp.tool("wangp_create_gallery_download", {"media_id": item["media_id"]})
        got = await mcp.http.get(mcp.link(slot["download_url"]))
        if got.status_code >= 400 or not got.content:
            raise ProviderError("Could not fetch the result from Wan2GP.", 502)
        return _output(got.content, str(slot.get("filename") or item.get("filename") or "out.mp4"))
    finally:
        await mcp.close()


# ── what the app calls ───────────────────────────────────────────────────────────────────
async def check(value: str) -> None:
    value = value.strip()
    if not value:
        raise ProviderError("Enter the Wan2GP folder, or the address of its MCP server.", 400)
    await (_check_remote(value) if is_remote(value) else _check_folder(value))


async def save(value: str) -> None:
    """Check that Wan2GP answers, then remember where it is."""
    await check(value)
    _config_file().parent.mkdir(parents=True, exist_ok=True)
    _config_file().write_text(json.dumps({"target": value.strip()}))


def forget() -> None:
    _config_file().unlink(missing_ok=True)


async def run(slug: str, job: dict) -> Output:
    where = target()
    if not where:
        raise ProviderError("Tell the app where Wan2GP is first: use the box under the prompt.", 400)
    model = MODELS[slug]
    settings = settings_for(model, job)
    image = Path(job["image"]) if job.get("image") else None
    if is_remote(where):
        settings.pop("image_start", None)
        return await _run_remote(where, model, settings, image)
    return await _run_folder(where, model, settings)

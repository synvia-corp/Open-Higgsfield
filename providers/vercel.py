"""Vercel AI Gateway (https://vercel.com/ai-gateway): pictures and video from its models, with your AI Gateway key.

Pictures use the OpenAI-style image endpoints. The picture models come from Vercel's public model list (cached for six
hours). That list says nothing about which aspect ratios or sizes a model takes, so the picker offers the common ones
and sends a pixel size; a model that refuses it gets one more try without it.

Video has no page in Vercel's REST reference; it is the wire protocol its open-source AI SDK speaks (packages/gateway):
`POST /v4/ai/video-model/start` returns an opaque `operation`, `POST /v4/ai/video-model/status` is polled with it. The
video models, their sizes, lengths and per-second prices come from the same public list. Vercel asks for at least $10
of gateway credit before it will run video. Voices and AI Clipping are not offered (its speech endpoints use another
protocol).

Written from Vercel's documentation and SDK source; check a key with `check_key` before relying on a model."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

import httpx

from .base import Output, Provider, ProviderError, VideoStatus

API = os.environ.get("AI_GATEWAY_BASE_URL", "https://ai-gateway.vercel.sh/v1").rstrip("/")
VIDEO_API = os.environ.get("AI_GATEWAY_VIDEO_BASE_URL", API.rsplit("/v1", 1)[0] + "/v4/ai/video-model").rstrip("/")
TIMEOUT = httpx.Timeout(320.0, connect=15.0)
CATALOG_TTL = 6 * 3600
MAX_IMAGE_MB = 20
# Documented as the models that edit a picture you give them (flux-pro-1.0-fill needs a mask, which this app has no way to send)
EDITORS = {"openai/gpt-image-2", "bfl/flux-kontext-pro", "bfl/flux-kontext-max", "google/gemini-3.1-flash-image",
           "spacexai/grok-imagine-image"}
# the shorter side of each named video size; "hd" / "fhd" and the like say nothing about pixels, so no size is sent
SHORT_SIDE = {"480p": 480, "720p": 720, "768p": 768, "1080p": 1080, "2k": 1440, "4k": 2160}
VIDEO_MODES = {"text-to-video": "text_to_video", "image-to-video": "image_to_video",
               "first-last-frame": "image_to_video", "reference-to-video": "reference_to_video"}
RATIOS = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344), "4:3": (1152, 864), "3:4": (864, 1152),
          "3:2": (1216, 832), "2:3": (832, 1216)}


def _message(data: object, status: int) -> str:
    err = data.get("error") if isinstance(data, dict) else None
    text = err.get("message") if isinstance(err, dict) else err if isinstance(err, str) else ""
    if status == 401:
        return "Vercel AI Gateway did not accept this key."
    if status == 402:
        return "Your AI Gateway credits are too low for this. Add credits in your Vercel dashboard."
    return str(text or f"Vercel AI Gateway returned an error ({status}).")[:400]


def _price(model: dict) -> Optional[float]:
    try:
        value = float((model.get("pricing") or {}).get("image"))
    except (TypeError, ValueError):
        return None
    return value if 0 < value < 5 else None      # one entry quotes it per million, which cannot be a picture price


def _row(model: dict) -> dict:
    editor = model["id"] in EDITORS or "image" in (model.get("modalities") or {}).get("input", [])
    price = _price(model)
    name = str(model.get("name") or model["id"])
    return {"key": re.sub(r"[^a-z0-9]", "", model["id"].lower()), "label": name,
            "creator": str(model.get("owned_by") or model["id"].split("/")[0]).replace("-", " ").title(), "providers": [{
                "slug": model["id"], "provider": "Vercel AI Gateway",
                "modes": ["text_to_image", "reference_to_image"] if editor else ["text_to_image"],
                "price": f"${price:g}/image" if price else None, "price_value": price, "end_image": False,
                "ratios": list(RATIOS), "img_tiers": [], "img_qualities": [], "custom_size": "", "durations": None,
                "ref_max_total_secs": None, "resolutions": [], "res_prices": None, "ref_video_billed": False,
                "default_resolution": None, "img_formats": [], "img_backgrounds": [], "img_format_text_only": False}]}


def _rate(entry: dict) -> Optional[float]:
    try:
        return float(entry["cost_per_second"])
    except (KeyError, TypeError, ValueError):
        return None


def _video_prices(model: dict, resolutions: list, fps: int) -> tuple[dict, dict]:
    """({resolution: lowest USD per second}, {resolution: highest}) from Vercel's published prices.

    Plain per-second prices are used as they are. The one family priced per million tokens (Seedance) is turned into
    a per-second price with that family's own rule: tokens = width x height x fps x seconds / 1024 at the no-video-input rate."""
    pricing = model.get("pricing") or {}
    low: dict[str, float] = {}
    high: dict[str, float] = {}
    entries = [e for e in pricing.get("video_duration_pricing") or [] if _rate(e) is not None and not e.get("voice_control")]
    for res in resolutions:
        rates = [_rate(e) for e in entries if e.get("resolution") in (None, res)]
        if rates:
            low[res], high[res] = min(rates), max(rates)
    for tier in (pricing.get("video_token_pricing") or {}).get("tiers") or []:
        res = tier.get("resolution")
        try:
            per_million = float((tier.get("no_video_input") or {})["cost_per_million_tokens"])
        except (KeyError, TypeError, ValueError):
            continue
        width, height = _pixels(res, "16:9")
        if res in resolutions and width:
            low[res] = high[res] = round(width * height * fps / 1024 * per_million / 1e6, 6)
    return low, high


def _pixels(resolution: Optional[str], ratio: Optional[str]) -> tuple[int, int]:
    short = SHORT_SIDE.get(str(resolution or "").lower())
    if not short:
        return 0, 0
    try:
        w, h = (float(x) for x in str(ratio or "16:9").split(":"))
        if w <= 0 or h <= 0:
            raise ValueError
    except ValueError:
        w, h = 16.0, 9.0
    if w >= h:
        return int(round(short * w / h / 2) * 2), short
    return short, int(round(short * h / w / 2) * 2)


def _video_row(model: dict) -> dict:
    caps = model.get("video_capabilities") or {}
    ops = caps.get("supported_operations") or []
    modes = []
    for op in ops:
        mode = VIDEO_MODES.get(op)
        if mode and mode not in modes:
            modes.append(mode)
    resolutions = [r for r in caps.get("supported_resolutions") or [] if str(r).lower() in SHORT_SIDE]
    fps = int((caps.get("supported_fps") or [24])[0] or 24)
    low, high = _video_prices(model, resolutions, fps)
    cheapest = min(low.values()) if low else None
    durations = [float(d) for d in caps.get("supported_durations_seconds") or [] if d and d > 0]
    ratios = [r for r in caps.get("supported_aspect_ratios") or [] if r != "adaptive"]
    sources = {s for kind in ("image", "video", "audio") for s in (caps.get("input_limits") or {}).get(kind, {}).get("supported_sources", [])}
    name = str(model.get("name") or model["id"])
    return {"key": re.sub(r"[^a-z0-9]", "", model["id"].lower()), "label": name,
            "creator": str(model.get("owned_by") or model["id"].split("/")[0]).replace("-", " ").title(), "providers": [{
                "slug": model["id"], "provider": "Vercel AI Gateway", "modes": modes or ["text_to_video"],
                "price": f"from ${cheapest:g}/s" if cheapest else None, "price_value": cheapest,
                "end_image": "first-last-frame" in ops, "ratios": ratios or None, "img_tiers": [], "img_qualities": [],
                "custom_size": "", "durations": durations or None, "ref_max_total_secs": None, "resolutions": resolutions,
                "res_prices": low or None, "ref_video_billed": False,
                "default_resolution": min(low, key=low.get) if low else (resolutions[0] if resolutions else None),
                "img_formats": [], "img_backgrounds": [], "img_format_text_only": False,
                "_audio": bool(caps.get("generate_audio")), "_high": high, "_fps": fps,
                "_web_links_only": bool(sources) and "base64" not in sources and "buffer" not in sources}]}


def _file_part(url: str, kind: str, web_links_only: bool) -> dict:
    """A picture, video or sound as the gateway wants it: a web link as it is, a local file as inline data."""
    if not url.startswith("data:"):
        return {"type": "url", "url": url}
    if web_links_only:
        raise ProviderError("This model only takes pictures, videos and sounds from a web link. "
                            "Use a link to the file, or pick another model.", 400)
    head, _, data = url.partition(",")
    media = head[5:].split(";")[0] or {"image": "image/png", "video": "video/mp4", "audio": "audio/mpeg"}[kind]
    return {"type": "file", "mediaType": media, "data": data}


class VercelGateway(Provider):
    id = "vercel"
    name = "Vercel AI Gateway"
    key_env = "AI_GATEWAY_API_KEY"
    key_url = "https://vercel.com/docs/ai-gateway/authentication-and-byok"
    key_placeholder = "Your AI Gateway key"

    def __init__(self) -> None:
        self._rows: list = []
        self._videos: list = []
        self._at = 0.0
        self._lock = threading.Lock()

    def _load(self) -> list:
        with self._lock:
            if self._rows and time.time() - self._at < CATALOG_TTL:
                return self._rows
            try:
                response = httpx.get(API + "/models", timeout=30)
                response.raise_for_status()
                models = response.json().get("data") or []
            except (httpx.HTTPError, ValueError) as exc:
                if self._rows:
                    return self._rows
                raise ProviderError("Could not load the Vercel AI Gateway model list. Try again in a moment.") from exc
            self._rows = [_row(m) for m in models if m.get("type") == "image"]
            self._videos = [_video_row(m) for m in models if m.get("type") == "video"]
            self._at = time.time()
            return self._rows

    def catalog(self, kind: str) -> list[dict]:
        self._load()
        if kind == "image":
            return self._rows
        return [{**r, "providers": [{k: v for k, v in p.items() if not k.startswith("_")} for p in r["providers"]]}
                for r in self._videos]

    def _host(self, slug: str) -> dict:
        self._load()
        for row in self._videos:
            for p in row["providers"]:
                if p["slug"] == slug:
                    return p
        return {}

    def options(self) -> dict:
        self._load()
        hosts = [p for r in self._videos for p in r["providers"]]
        return {"caps": {}, "auto_locks_duration": [], "auto_upscale": [], "draft": [],
                "ultrawide": [p["slug"] for p in hosts if "21:9" in (p.get("ratios") or [])], "seed": [],
                "no_auto": [], "no_ref_video": [], "pinned": False, "prompt_extend": [],
                "audio": [p["slug"] for p in hosts if p.get("_audio")]}

    def video_caps(self, slug: str) -> dict:
        return {}

    async def _call(self, key: str, method: str, path: str, **kwargs) -> tuple[int, dict]:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.request(method, API + path, headers={"Authorization": f"Bearer {key}"}, **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach Vercel AI Gateway") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data

    async def check_key(self, key: str) -> None:
        status, data = await self._call(key, "GET", "/credits")
        if status >= 400:
            raise ProviderError(_message(data, status), status)

    async def publish_file(self, key: str, path: Path, content_type: str) -> str:
        if path.stat().st_size > MAX_IMAGE_MB * 2**20:
            raise ProviderError(f"A reference file can be at most {MAX_IMAGE_MB} MB with Vercel AI Gateway.", 400)
        return f"data:{content_type};base64,{base64.b64encode(path.read_bytes()).decode()}"

    async def generate_image(self, key: str, body: dict) -> list[Output]:
        refs = [r["image_url"]["url"] for r in body.get("input_references") or []
                if isinstance(r, dict) and r.get("type") == "image_url" and (r.get("image_url") or {}).get("url")]
        request: dict = {"model": body["model"], "prompt": body.get("prompt") or "", "n": int(body.get("n") or 1),
                         "response_format": "b64_json"}
        if refs:
            path = "/images/edits"
            request["images"] = [{"image_url": url} for url in refs]
        else:
            path = "/images/generations"
        sized = dict(request)
        if body.get("aspect_ratio") in RATIOS:
            sized["size"] = "{}x{}".format(*RATIOS[body["aspect_ratio"]])
        status, data = await self._call(key, "POST", path, json=sized)
        if status == 400 and "size" in sized and "size" in str(data).lower():
            status, data = await self._call(key, "POST", path, json=request)
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        outputs = [Output(content=base64.b64decode(item["b64_json"]), content_type="image/png")
                   for item in data.get("data") or [] if item.get("b64_json")]
        outputs += [Output(url=item["url"]) for item in data.get("data") or [] if item.get("url") and not item.get("b64_json")]
        if not outputs:
            raise ProviderError("No image was returned")
        return outputs

    async def _video_call(self, key: str, path: str, model: str, payload: dict) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {key}", "ai-gateway-protocol-version": "0.0.1",
                   "ai-gateway-auth-method": "api-key", "ai-video-model-specification-version": "4", "ai-model-id": model}
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.post(VIDEO_API + path, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach Vercel AI Gateway") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data

    async def start_video(self, key: str, body: dict) -> str:
        model = body["model"]
        host = self._host(model)
        links = bool(host.get("_web_links_only"))
        request: dict = {"prompt": body.get("prompt") or "", "n": 1}
        ratio = body.get("aspect_ratio") if body.get("aspect_ratio") not in (None, "", "auto") else None
        if ratio:
            request["aspectRatio"] = ratio
        if body.get("duration_secs"):
            request["duration"] = int(round(float(body["duration_secs"])))
        if body.get("seed") not in (None, ""):
            request["seed"] = int(body["seed"])
        if "generate_audio" in body:
            request["generateAudio"] = bool(body["generate_audio"])
        first, last = body.get("start_image_url"), body.get("end_image_url")
        if last:
            request["frameImages"] = [{"frameType": t, "image": _file_part(u, "image", links)}
                                      for t, u in (("first_frame", first), ("last_frame", last)) if u]
        elif first:
            request["image"] = _file_part(first, "image", links)
        refs = []
        for ref in body.get("input_references") or []:
            kind = str(ref.get("type") or "").replace("_url", "") if isinstance(ref, dict) else ""
            url = (ref.get(ref["type"]) or {}).get("url") if kind in ("image", "video", "audio") else None
            if url:
                refs.append(_file_part(url, kind, links))
        if refs:
            request["inputReferences"] = refs
        sized = dict(request)
        width, height = _pixels(body.get("resolution"), ratio)
        if width:
            sized["resolution"] = f"{width}x{height}"
        status, data = await self._video_call(key, "/start", model, sized)
        if status == 400 and "resolution" in sized and "resolution" in str(data).lower():
            status, data = await self._video_call(key, "/start", model, request)       # let the model pick its own size
        if status >= 400 or not data.get("operation"):
            raise ProviderError(_message(data, status if status >= 400 else 502), status if status >= 400 else 502)
        packed = json.dumps({"m": model, "o": data["operation"]}, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(packed).decode().rstrip("=")

    async def video_status(self, key: str, job_id: str) -> VideoStatus:
        try:
            job = json.loads(base64.urlsafe_b64decode(job_id + "=" * (-len(job_id) % 4)))
            model, operation = job["m"], job["o"]
        except (ValueError, KeyError, TypeError):
            return VideoStatus("failed", error="This video job is not recognised. Start again.")
        status, data = await self._video_call(key, "/status", model, {"operation": operation})
        if status >= 400:
            return VideoStatus("failed", error=_message(data, status))
        state = data.get("status")
        if state in ("error", "cancelled"):
            err = data.get("error")
            text = err.get("message") if isinstance(err, dict) else err
            return VideoStatus("failed", error=str(text or f"The video was {state}.")[:400])
        if state != "completed":
            return VideoStatus("pending")
        outputs = []
        for video in data.get("videos") or []:
            if video.get("type") == "base64" and video.get("data"):
                outputs.append(Output(content=base64.b64decode(video["data"]), content_type=video.get("mediaType") or "video/mp4"))
            elif video.get("type") == "url" and video.get("url"):
                try:                       # a signed link: a plain GET, no key
                    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                        response = await client.get(video["url"])
                except httpx.HTTPError:
                    continue
                if response.status_code < 400 and response.content:
                    outputs.append(Output(content=response.content, content_type=video.get("mediaType") or "video/mp4"))
        if not outputs:
            return VideoStatus("failed", error="The video finished but could not be downloaded. Try again.")
        return VideoStatus("done", outputs=outputs)

    async def chat(self, key: str, body: dict) -> tuple[int, dict]:
        return await self._call(key, "POST", "/chat/completions", json=body)

    def _quote(self, query: dict) -> dict:
        if query.get("kind") == "image":
            for row in self._rows:
                for p in row["providers"]:
                    if p["slug"] == query.get("model") and p["price_value"]:
                        total = round(p["price_value"] * max(1, int(float(query.get("n") or 1))), 6)
                        return {"available": True, "total": total, "max_total": total}
            return {"available": False}
        try:
            host = self._host(query.get("model", ""))
            seconds = float(query.get("duration_secs") or 0)
        except (ValueError, ProviderError):
            return {"available": False}
        res = query.get("resolution") or host.get("default_resolution") or ""
        low = (host.get("res_prices") or {}).get(res) or host.get("price_value")
        high = (host.get("_high") or {}).get(res) or low
        if not (low and seconds):
            return {"available": False}
        return {"available": True, "total": round(low * seconds, 6), "max_total": round(high * seconds, 6)}

    def estimate_now(self, key: str, query: dict) -> dict:
        return self._quote(query)

    async def estimate(self, key: str, query: dict) -> dict:
        return await asyncio.to_thread(self._quote, query)


provider = VercelGateway()

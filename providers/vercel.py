"""Vercel AI Gateway (https://vercel.com/ai-gateway): pictures from its image models, with your AI Gateway key.

Pictures only. Vercel documents video for its JavaScript SDK but publishes no plain HTTP interface for it, and its
speech endpoints use a different protocol from the others, so video, voices and AI Clipping are not offered here.
The picture models come from Vercel's public model list (cached for six hours). That list says nothing about which
aspect ratios or sizes a model takes, so the picker offers the common ones and sends a pixel size; a model that refuses
it gets one more try without it.

Written from Vercel's documentation; check a key with `check_key` before relying on a model."""

from __future__ import annotations

import base64
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

import httpx

from .base import Output, Provider, ProviderError, VideoStatus

API = os.environ.get("AI_GATEWAY_BASE_URL", "https://ai-gateway.vercel.sh/v1").rstrip("/")
TIMEOUT = httpx.Timeout(320.0, connect=15.0)
CATALOG_TTL = 6 * 3600
MAX_IMAGE_MB = 20
# Documented as the models that edit a picture you give them (flux-pro-1.0-fill needs a mask, which this app has no way to send)
EDITORS = {"openai/gpt-image-2", "bfl/flux-kontext-pro", "bfl/flux-kontext-max", "google/gemini-3.1-flash-image",
           "spacexai/grok-imagine-image"}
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


class VercelGateway(Provider):
    id = "vercel"
    name = "Vercel AI Gateway"
    key_env = "AI_GATEWAY_API_KEY"
    key_url = "https://vercel.com/docs/ai-gateway/authentication-and-byok"
    key_placeholder = "Your AI Gateway key"

    def __init__(self) -> None:
        self._rows: list = []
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
            self._at = time.time()
            return self._rows

    def catalog(self, kind: str) -> list[dict]:
        return self._load() if kind == "image" else []

    def options(self) -> dict:
        return {"caps": {}, "auto_locks_duration": [], "auto_upscale": [], "draft": [], "ultrawide": [], "seed": [],
                "no_auto": [], "no_ref_video": [], "pinned": False, "prompt_extend": [], "audio": []}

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

    async def start_video(self, key: str, body: dict) -> str:
        raise ProviderError("Video is not available with Vercel AI Gateway here. Pick another provider in Settings.", 400)

    async def video_status(self, key: str, job_id: str) -> VideoStatus:
        raise ProviderError("Video is not available with Vercel AI Gateway here. Pick another provider in Settings.", 400)

    async def chat(self, key: str, body: dict) -> tuple[int, dict]:
        return await self._call(key, "POST", "/chat/completions", json=body)

    def _quote(self, query: dict) -> dict:
        if query.get("kind") != "image":
            return {"available": False}
        for row in self._rows:
            for p in row["providers"]:
                if p["slug"] == query.get("model") and p["price_value"]:
                    total = round(p["price_value"] * max(1, int(float(query.get("n") or 1))), 6)
                    return {"available": True, "total": total, "max_total": total}
        return {"available": False}

    def estimate_now(self, key: str, query: dict) -> dict:
        return self._quote(query)

    async def estimate(self, key: str, query: dict) -> dict:
        return self._quote(query)


provider = VercelGateway()

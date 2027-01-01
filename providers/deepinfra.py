"""DeepInfra (https://deepinfra.com): pictures, video, chat and speech to text with your DeepInfra key.

Pictures use the OpenAI-compatible images API (generations and edits). Video runs on DeepInfra's native inference
endpoint: it answers only when the clip is ready, so each video runs as a background task and its state is kept in
this process under a job id the app polls like any other provider's. The model lists and each model's parameters
come from DeepInfra's public model API (cached for six hours).

Not offered here: voices, music, voice changer, lip sync, face swap."""

from __future__ import annotations

import asyncio
import base64
import math
import os
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import httpx

from .base import Output, Provider, ProviderError, VideoStatus

API = os.environ.get("DEEPINFRA_BASE_URL", "https://api.deepinfra.com").rstrip("/")
TIMEOUT = httpx.Timeout(320.0, connect=15.0)
VIDEO_TIMEOUT = httpx.Timeout(1800.0, connect=15.0)
CATALOG_TTL = 6 * 3600
MAX_IMAGE_MB = 20
IMAGE_RATIOS = ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3"]
# app aspect ratio -> pixel size for the OpenAI-compatible images API
RATIO_SIZES = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344), "4:3": (1152, 864),
               "3:4": (864, 1152), "3:2": (1216, 832), "2:3": (832, 1216), "21:9": (1536, 640),
               "4:5": (896, 1120), "5:4": (1120, 896)}
IMAGE_INPUT_RE = re.compile(r"^(?:input_)?image(?:_?\d+)?s?$|^image_urls?$|^img_url$|^reference_image$|^ref_image$"
                            r"|^first_frame_image$|^first_frame$")
START_IMAGE_FIELDS = ("first_frame_image", "image_url", "img_url", "image", "start_image", "first_frame", "input_image")
END_IMAGE_FIELDS = ("last_frame_image", "last_frame_url", "last_frame", "end_image")
VIDEO_INPUT_FIELDS = {"video", "video_url", "input_video", "video_urls"}
REFERENCE_FIELDS = {"reference_image": "reference_images", "reference_video": "reference_videos",
                    "reference_audio": "reference_audios"}

# The chat model names the AI Agent and the studios use -> the same model on DeepInfra
CHAT_ALIASES = {"deepseek-v4-flash": "deepseek-ai/DeepSeek-V4-Flash", "claude-sonnet-5": "anthropic/claude-sonnet-5",
                "claude-opus-4.8": "anthropic/claude-opus-4-8", "gemini-3.1-pro-preview": "google/gemini-3.1-pro",
                "deepseek/V4.1-Flash-1017": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
                "zhipu-ai/GLM-5.3-Flash": "zai-org/GLM-5.3-Flash",
                "google/gemini-3.8-flash": "google/gemini-3.7-flash"}   # 3.8 is not on DeepInfra

_DETAILS: dict[str, dict] = {}
_DETAILS_LOCK = threading.Lock()


def _usd(x: float) -> str:
    text = f"{x:.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _message(data: object, status: int) -> str:
    """The error text DeepInfra sent, or a plain one for the status."""
    err = data.get("error") if isinstance(data, dict) else None
    text = err.get("message") if isinstance(err, dict) else err if isinstance(err, str) else ""
    if not text and isinstance(data, dict) and data.get("detail"):
        detail = data["detail"]
        if isinstance(detail, str):
            text = detail
        elif isinstance(detail, list):
            text = "; ".join(str(d.get("msg") or d) if isinstance(d, dict) else str(d) for d in detail)
    if status == 401:
        return "DeepInfra did not accept this key."
    if status == 402:
        return "Your DeepInfra credits are too low for this. Add credits at deepinfra.com."
    return str(text or f"DeepInfra returned an error ({status}).")[:400]


def _get_public(path: str):
    response = httpx.get(API + path, timeout=60)
    response.raise_for_status()
    return response.json()


def _detail(model: str) -> dict:
    """A model's parameter list and pricing, as DeepInfra publishes it (cached for the process)."""
    with _DETAILS_LOCK:
        found = _DETAILS.get(model)
    if found is not None:
        return found
    try:
        response = httpx.get(API + "/models/" + quote(model, safe="/"), timeout=60)
        data = response.json() if response.status_code < 400 else {}
    except (httpx.HTTPError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if data:
        with _DETAILS_LOCK:
            _DETAILS[model] = data
    return data


def _fields(detail: dict) -> dict[str, dict]:
    return {str(f.get("name")): f for f in detail.get("in_fields") or [] if isinstance(f, dict) and f.get("name")}


def _required(detail: dict) -> set[str]:
    schema = detail.get("in_schema") or {}
    required = schema.get("required") if isinstance(schema, dict) else None
    return {str(name) for name in required} if isinstance(required, list) else set()


def _allowed(field: Optional[dict]) -> list[str]:
    values = (field or {}).get("allowed")
    return [str(v) for v in values] if isinstance(values, list) else []


def _parse_dim(value: object) -> Optional[tuple[int, int]]:
    match = re.fullmatch(r"\s*(\d+)\s*[x*×]\s*(\d+)\s*", str(value))
    return (int(match.group(1)), int(match.group(2))) if match else None


def _short_side(value: object) -> Optional[int]:
    dims = _parse_dim(value)
    if dims:
        return min(dims)
    match = re.fullmatch(r"\s*(\d+)\s*([pPkK]?)\s*", str(value))
    if match:
        number = int(match.group(1))
        return number * 540 if match.group(2).lower() == "k" else number
    return None


def _ratio_value(ratio: object, default: float = 16 / 9) -> float:
    if ratio in (None, "", "auto"):
        return default
    try:
        width, height = (float(x) for x in str(ratio).split(":"))
        return width / height if width > 0 and height > 0 else default
    except (ValueError, ZeroDivisionError):
        return default


def _image_inputs(detail: dict) -> list[str]:
    return [name for name in _fields(detail) if IMAGE_INPUT_RE.match(name)]


def _price_usd(pricing: object) -> Optional[float]:
    if not isinstance(pricing, dict):
        return None
    cents = pricing.get("default_price_cents")
    if cents is None and pricing.get("type") == "image_units":
        cents = pricing.get("cents_per_image_unit")
    try:
        value = float(cents) / 100 if cents is not None else 0.0
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _video_price(pricing: object) -> Optional[float]:
    if not isinstance(pricing, dict) or pricing.get("type") != "output_length":
        return None
    try:
        value = float(pricing.get("cents_per_output_sec")) / 100
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def _label_and_creator(slug: str) -> tuple[str, str]:
    creator, _, label = slug.rpartition("/")
    return label or slug, creator.replace("-", " ").title() or "DeepInfra"


def _key(slug: str) -> str:
    """The model's name without its maker, as the other providers key it: the studios look models up by it."""
    return re.sub(r"[^a-z0-9]", "", slug.rpartition("/")[2].lower())


def _image_row(model: dict, detail: dict) -> dict:
    slug = str(model.get("model_name") or model.get("name") or "")
    label, creator = _label_and_creator(slug)
    fields = _fields(detail)
    inputs = _image_inputs(detail)
    required = _required(detail)
    modes = []
    if not (required & set(inputs)):
        modes.append("text_to_image")
    if inputs:
        modes.append("reference_to_image")
    if not modes:
        modes = ["text_to_image"]
    price = _price_usd(model.get("pricing") or detail.get("pricing"))
    ratios = _allowed(fields.get("aspect_ratio")) or _allowed(fields.get("ratio"))
    ratios = [r for r in ratios if re.fullmatch(r"\d+:\d+", r)] or list(IMAGE_RATIOS)
    tiers = [t for t in _allowed(fields.get("size")) if not _parse_dim(t)]
    return {"key": _key(slug), "label": label, "creator": creator, "providers": [{
        "slug": slug, "provider": "DeepInfra", "modes": modes,
        "price": f"${_usd(price)}/image" if price else None, "price_value": price, "end_image": False,
        "ratios": ratios, "img_tiers": tiers, "img_qualities": [], "custom_size": "", "durations": None,
        "ref_max_total_secs": None, "resolutions": [], "res_prices": None, "ref_video_billed": False,
        "default_resolution": None, "img_formats": [], "img_backgrounds": [], "img_format_text_only": False}]}


def _video_modes(detail: dict) -> Optional[tuple[list[str], bool]]:
    """The modes the app can drive, or None for a video tool (editing, upscaling) that needs a video input."""
    fields = _fields(detail)
    names = set(fields)
    required = _required(detail)
    if required & (VIDEO_INPUT_FIELDS | {"mask"}):
        return None
    image_fields = {n for n in START_IMAGE_FIELDS if n in names}
    end_fields = {n for n in END_IMAGE_FIELDS if n in names}
    ref_fields = {n for n in REFERENCE_FIELDS.values() if n in names}
    media = "media" in names
    media_desc = str((fields.get("media") or {}).get("description") or "").lower()
    needs_media = bool(required & (image_fields | ref_fields | {"media"}))
    modes = []
    if "prompt" in names and not needs_media:
        modes.append("text_to_video")
    can_image = bool(image_fields) or (media and "first_frame" in media_desc)
    if media and "must contain at least one reference" in media_desc:
        can_image = False
    if can_image:
        modes.append("image_to_video")
    if ref_fields or (media and "reference_" in media_desc):
        modes.append("reference_to_video")
    if not modes:
        if image_fields or (media and "first_frame" in media_desc):
            modes = ["image_to_video"]
        else:
            return None
    end_image = bool(end_fields) or (media and "last_frame" in media_desc)
    return modes, end_image


def _durations(field: Optional[dict]) -> list:
    if not field:
        return [5]
    allowed = [v for v in (field.get("allowed") or []) if isinstance(v, (int, float)) and v > 0]
    if allowed:
        return sorted({int(v) if float(v).is_integer() else v for v in allowed})
    low, high = field.get("minimum"), field.get("maximum")
    if low is None and high is None:
        match = re.search(r"(\d+)\s*[-–]\s*(\d+)", str(field.get("description") or ""))
        if match:
            low, high = int(match.group(1)), int(match.group(2))
    try:
        low = int(float(low)) if low is not None else None
        high = int(float(high)) if high is not None else None
    except (TypeError, ValueError):
        low = high = None
    if low and high and high >= low:
        if high - low <= 20:
            return list(range(low, high + 1))
        values = [low] + [v for v in range(((low + 4) // 5) * 5, high, 5)] + [high]
        return sorted(set(v for v in values if low <= v <= high))
    if low:
        return [low]
    if high:
        return [high]
    return [5]


def _resolutions(fields: dict[str, dict]) -> list[str]:
    for name in ("resolution", "quality", "size"):
        values = _allowed(fields.get(name))
        if not values:
            continue
        if all(_parse_dim(v) for v in values):
            return [f"{s}p" for s in sorted({_short_side(v) for v in values if _short_side(v)})]
        return values
    return []


def _video_row(model: dict, detail: dict) -> Optional[dict]:
    slug = str(model.get("model_name") or model.get("name") or "")
    label, creator = _label_and_creator(slug)
    fields = _fields(detail)
    found = _video_modes(detail)
    if found is None:
        return None
    modes, end_image = found
    durations = _durations(fields.get("seconds") or fields.get("duration") or fields.get("duration_seconds"))
    resolutions = _resolutions(fields)
    price = _video_price(model.get("pricing") or detail.get("pricing"))
    ratios = _allowed(fields.get("aspect_ratio")) or _allowed(fields.get("ratio"))
    ratios = [r for r in ratios if re.fullmatch(r"\d+:\d+", r)]
    default_res = next((r for r in resolutions if r.lower() == "720p"), resolutions[0] if resolutions else None)
    return {"key": _key(slug), "label": label, "creator": creator, "providers": [{
        "slug": slug, "provider": "DeepInfra", "modes": modes,
        "price": f"from ${_usd(price)}/s" if price else None, "price_value": price, "end_image": end_image,
        "ratios": ratios or None, "img_tiers": [], "img_qualities": [], "custom_size": "", "durations": durations,
        "ref_max_total_secs": None, "resolutions": resolutions, "res_prices": None, "ref_video_billed": False,
        "default_resolution": default_res, "img_formats": [], "img_backgrounds": [], "img_format_text_only": False}]}


def _fit_duration(field: dict, seconds: int) -> int:
    allowed = [v for v in (field.get("allowed") or []) if isinstance(v, (int, float)) and v > 0]
    if allowed:
        return int(min(allowed, key=lambda v: (abs(float(v) - seconds), float(v))))
    low, high = field.get("minimum"), field.get("maximum")
    try:
        if low is not None:
            seconds = max(seconds, int(float(low)))
        if high is not None:
            seconds = min(seconds, int(float(high)))
    except (TypeError, ValueError):
        pass
    return seconds


def _pick_resolution(field: dict, res: Optional[str], ratio: Optional[str]) -> Optional[str]:
    allowed = _allowed(field)
    if not allowed:
        return res or None
    if res:
        for value in allowed:
            if value.lower() == str(res).lower():
                return value
    dims = [(value, _parse_dim(value)) for value in allowed]
    if all(d for _, d in dims):
        want = _ratio_value(ratio)
        target = _short_side(res) if res else None
        pool = [(v, d) for v, d in dims if target and min(d) == target] or dims
        return min(pool, key=lambda vd: (abs(math.log((vd[1][0] / vd[1][1]) / want)), -vd[1][0] * vd[1][1]))[0]
    if res:
        target = _short_side(res)
        if target:
            return min(allowed, key=lambda v: abs((_short_side(v) or 0) - target))
    return allowed[0]


def _pick_size(field: dict, res: Optional[str], ratio: Optional[str]) -> Optional[str]:
    allowed = _allowed(field)
    dims = [(value, _parse_dim(value)) for value in allowed]
    dims = [(v, d) for v, d in dims if d]
    if not dims:
        return res if res and _parse_dim(res) else None
    want = _ratio_value(ratio)
    target = _short_side(res) if res else None
    pool = [(v, d) for v, d in dims if target and min(d) == target] or dims
    return min(pool, key=lambda vd: (abs(math.log((vd[1][0] / vd[1][1]) / want)), -vd[1][0] * vd[1][1]))[0]


def _video_payload(detail: dict, body: dict) -> dict:
    """The app's video request written as this model's own inference parameters."""
    fields = _fields(detail)
    prompt = body.get("prompt") or ""
    payload: dict = {}
    if "prompt" in fields or "video_prompt" not in fields:
        payload["prompt"] = prompt
    else:
        payload["video_prompt"] = prompt
    if "output_type" in fields:
        allowed = _allowed(fields["output_type"])
        if not allowed or "video" in allowed:
            payload["output_type"] = "video"
    ratio = body.get("aspect_ratio")
    ratio = str(ratio) if ratio not in (None, "", "auto") else None
    res = body.get("resolution")
    res = str(res) if res not in (None, "") else None

    if ratio:
        if "aspect_ratio" in fields:
            payload["aspect_ratio"] = ratio
        elif "ratio" in fields:
            payload["ratio"] = ratio
        elif "orientation" in fields:
            payload["orientation"] = "portrait" if ratio in ("9:16", "3:4", "2:3") else "landscape"

    duration = body.get("duration_secs")
    if duration not in (None, "", "auto"):
        try:
            seconds = int(round(float(duration)))
        except (TypeError, ValueError):
            seconds = 0
        if seconds > 0:
            for name in ("seconds", "duration", "duration_seconds"):
                if name in fields:
                    payload[name] = _fit_duration(fields[name], seconds)
                    break

    if "resolution" in fields:
        value = _pick_resolution(fields["resolution"], res, ratio)
        if value:
            payload["resolution"] = value
    elif "quality" in fields:
        value = _pick_resolution(fields["quality"], res, ratio)
        if value:
            payload["quality"] = value
    elif "size" in fields:
        value = _pick_size(fields["size"], res, ratio)
        if value:
            payload["size"] = value

    if body.get("seed") not in (None, "") and "seed" in fields:
        try:
            payload["seed"] = int(body["seed"])
        except (TypeError, ValueError):
            pass

    refs: list[tuple[str, str]] = []
    for ref in body.get("input_references") or []:
        if not isinstance(ref, dict):
            continue
        kind = str(ref.get("type") or "")
        holder = ref.get(kind)
        url = holder.get("url") if isinstance(holder, dict) else ref.get("url")
        if not url:
            continue
        group = "reference_image" if kind.startswith("image") else "reference_video" if kind.startswith("video") \
            else "reference_audio" if kind.startswith("audio") else ""
        if group:
            refs.append((group, str(url)))
    start, end = body.get("start_image_url"), body.get("end_image_url")
    if "media" in fields:
        media = []
        if start:
            media.append({"type": "first_frame", "url": start})
        if end:
            media.append({"type": "last_frame", "url": end})
        media += [{"type": kind, "url": url} for kind, url in refs]
        if media:
            payload["media"] = media
    else:
        if start:
            for name in START_IMAGE_FIELDS:
                if name in fields:
                    payload[name] = start
                    break
        if end:
            for name in END_IMAGE_FIELDS:
                if name in fields:
                    payload[name] = end
                    break
        for kind, field in REFERENCE_FIELDS.items():
            urls = [url for k, url in refs if k == kind]
            if urls and field in fields:
                payload[field] = urls

    if "generate_audio" in body:
        want = bool(body.get("generate_audio"))
        for name in ("generate_audio", "audio", "generate_audio_switch"):
            if name in fields:
                payload[name] = want
                break
    if "prompt_extend" in body:
        want = bool(body.get("prompt_extend"))
        for name in ("prompt_extend", "enhance_prompt"):
            if name in fields:
                payload[name] = want
                break
    return payload


def _image_size(body: dict) -> Optional[str]:
    dims = RATIO_SIZES.get(str(body.get("aspect_ratio") or ""))
    if not dims:
        return None
    width, height = dims
    scale = {"1k": 1.0, "1.5k": 1.5, "2k": 2.0, "4k": 4.0}.get(str(body.get("resolution") or "").strip().lower())
    if scale:
        width, height = int(round(width * scale / 16) * 16), int(round(height * scale / 16) * 16)
    return f"{width}x{height}"


def _sniff_image(content: bytes) -> str:
    if content.startswith(b"\x89PNG"):
        return "image/png"
    if content.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _video_urls(data: object) -> list[str]:
    urls: list[str] = []

    def add(item: object) -> None:
        if isinstance(item, str) and item:
            urls.append(item)
        elif isinstance(item, dict):
            for key in ("video_url", "url", "video"):
                if isinstance(item.get(key), str) and item[key]:
                    urls.append(item[key])
            if isinstance(item.get("b64_json"), str) and item["b64_json"]:
                urls.append("data:video/mp4;base64," + item["b64_json"])
        elif isinstance(item, list):
            for sub in item:
                add(sub)

    if isinstance(data, dict):
        for key in ("video_url", "url", "video", "videos", "outputs", "data", "output"):
            add(data.get(key))
    return urls


class DeepInfra(Provider):
    id = "deepinfra"
    name = "DeepInfra"
    key_env = "DEEPINFRA_API_KEY"
    key_url = "https://deepinfra.com/dash/api_keys"
    key_placeholder = "Your DeepInfra API key"
    transcribe_models = ["openai/whisper-large-v3-turbo", "openai/whisper-large-v3"]
    chat_models = ["deepseek-ai/DeepSeek-V4-Flash", "Qwen/Qwen3-30B-A3B"]
    agent = {"models": ["deepseek-v4-flash", "claude-sonnet-5", "claude-opus-4.8", "gemini-3.1-pro-preview"],
             "image": "ByteDance/Seedream-5.5", "video": "Lightricks/LTX-2.3-Fast",
             "reference_video": "ByteDance/Seedance-2.5"}

    def __init__(self) -> None:
        self._rows: dict[str, list] = {"image": [], "video": []}
        self._options = {"ultrawide": [], "seed": [], "audio": [], "prompt_extend": []}
        self._at = 0.0
        self._lock = threading.Lock()
        self._jobs: dict[str, dict] = {}
        self._tasks: set[asyncio.Task] = set()
        # warm the model list in the background so the first catalog request is usually instant
        threading.Thread(target=self._warm, daemon=True).start()

    def _warm(self) -> None:
        try:
            self._load()
        except ProviderError:
            pass

    def _load(self) -> None:
        with self._lock:
            if self._rows["image"] and time.time() - self._at < CATALOG_TTL:
                return
            try:
                models = _get_public("/models/list")
                if isinstance(models, dict):
                    models = models.get("models") or models.get("data") or []
                images = [m for m in models if isinstance(m, dict) and m.get("type") == "text-to-image"]
                videos = [m for m in models if isinstance(m, dict) and m.get("type") == "text-to-video"]
                names = [str(m.get("model_name") or m.get("name") or "") for m in images + videos]
                with ThreadPoolExecutor(24) as pool:
                    details = list(pool.map(_detail, names))
            except (httpx.HTTPError, ValueError) as exc:
                if self._rows["image"]:
                    return
                raise ProviderError("Could not load the DeepInfra model list. Try again in a moment.") from exc
            image_details = details[:len(images)]
            video_details = details[len(images):]
            self._rows["image"] = [_image_row(m, d) for m, d in zip(images, image_details)]
            self._rows["video"] = [row for row in (_video_row(m, d) for m, d in zip(videos, video_details)) if row]
            options = {"ultrawide": [], "seed": [], "audio": [], "prompt_extend": []}
            for model, detail in zip(videos, video_details):
                if _video_modes(detail) is None:
                    continue
                slug = str(model.get("model_name") or model.get("name") or "")
                fields = _fields(detail)
                ratios = _allowed(fields.get("aspect_ratio")) or _allowed(fields.get("ratio"))
                if "21:9" in ratios:
                    options["ultrawide"].append(slug)
                if "seed" in fields:
                    options["seed"].append(slug)
                if any(name in fields for name in ("generate_audio", "audio", "generate_audio_switch")):
                    options["audio"].append(slug)
                if any(name in fields for name in ("prompt_extend", "enhance_prompt")):
                    options["prompt_extend"].append(slug)
            self._options = options
            self._at = time.time()

    # ── models ──────────────────────────────────────────────────────────────────────────────────────
    def catalog(self, kind: str) -> list[dict]:
        self._load()
        rows = self._rows["image" if kind == "image" else "video"]
        return [{**r, "providers": [dict(p) for p in r["providers"]]} for r in rows]

    def options(self) -> dict:
        self._load()
        return {"caps": {}, "auto_locks_duration": [], "auto_upscale": [], "draft": [],
                "ultrawide": list(self._options["ultrawide"]), "seed": list(self._options["seed"]),
                "no_auto": [], "no_ref_video": [], "pinned": False,
                "prompt_extend": list(self._options["prompt_extend"]), "audio": list(self._options["audio"])}

    def video_caps(self, slug: str) -> dict:
        fields = _fields(_detail(slug))
        refs = {}
        for kind, name in (("images", "reference_images"), ("videos", "reference_videos"), ("audio", "reference_audios")):
            if name in fields:
                most = re.search(r"up to (\d+)", str(fields[name].get("description") or ""))
                refs[kind] = int(most.group(1)) if most else 1
        return {"refs": refs}

    # ── calls ───────────────────────────────────────────────────────────────────────────────────────
    async def _call(self, key: str, method: str, path: str, **kwargs) -> tuple[int, dict, httpx.Response]:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                response = await client.request(method, API + path, headers={"Authorization": f"Bearer {key}"},
                                                **kwargs)
        except httpx.HTTPError as exc:
            raise ProviderError("Could not reach DeepInfra") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        return response.status_code, data if isinstance(data, dict) else {}, response

    async def check_key(self, key: str) -> None:
        status, data, _ = await self._call(key, "GET", "/v1/openai/models")
        if status >= 400:
            raise ProviderError(_message(data, status), status)

    async def publish_file(self, key: str, path: Path, content_type: str) -> str:
        if path.stat().st_size > MAX_IMAGE_MB * 2**20:
            raise ProviderError(f"A reference file can be at most {MAX_IMAGE_MB} MB with DeepInfra.", 400)
        return f"data:{content_type};base64,{base64.b64encode(path.read_bytes()).decode()}"

    async def generate_image(self, key: str, body: dict) -> list[Output]:
        refs = [r["image_url"]["url"] for r in body.get("input_references") or []
                if isinstance(r, dict) and r.get("type") == "image_url" and (r.get("image_url") or {}).get("url")]
        request: dict = {"model": body["model"], "prompt": body.get("prompt") or "",
                         "n": max(1, int(body.get("n") or 1)), "response_format": "b64_json"}
        size = _image_size(body)
        if size:
            request["size"] = size
        if refs:
            content, content_type = await self._reference_bytes(refs[0])
            data = {"model": request["model"], "prompt": request["prompt"], "n": str(request["n"]),
                    "response_format": "b64_json"}
            if size:
                data["size"] = size
            status, reply, _ = await self._call(key, "POST", "/v1/openai/images/edits", data=data,
                                                files={"image": ("image.png", content, content_type)})
        else:
            status, reply, _ = await self._call(key, "POST", "/v1/openai/images/generations", json=request)
            if status == 400 and "size" in request and "size" in str(reply).lower():
                request.pop("size", None)
                status, reply, _ = await self._call(key, "POST", "/v1/openai/images/generations", json=request)
        if status >= 400:
            raise ProviderError(_message(reply, status), status)
        outputs = []
        for item in reply.get("data") or []:
            if not isinstance(item, dict):
                continue
            if item.get("b64_json"):
                try:
                    content = base64.b64decode(item["b64_json"])
                except (ValueError, TypeError):
                    continue
                outputs.append(Output(content=content, content_type=_sniff_image(content)))
            elif item.get("url"):
                outputs.append(Output(url=item["url"]))
        if not outputs:
            raise ProviderError("No image was returned")
        return outputs

    async def _reference_bytes(self, url: str) -> tuple[bytes, str]:
        if url.startswith("data:"):
            head, _, payload = url.partition(",")
            media = head[5:].split(";")[0] or "image/png"
            try:
                return base64.b64decode(payload), media
            except (ValueError, TypeError) as exc:
                raise ProviderError("A reference image could not be read.", 400) from exc
        if url.startswith(("http://", "https://")):
            try:
                async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                content = response.content
                return content, response.headers.get("content-type") or _sniff_image(content)
            except httpx.HTTPError as exc:
                raise ProviderError("A reference image could not be downloaded.", 400) from exc
        raise ProviderError("A reference image could not be read.", 400)

    async def start_video(self, key: str, body: dict) -> str:
        model = str(body.get("model") or "")
        if not model:
            raise ProviderError("Pick a video model.", 400)
        detail = await asyncio.to_thread(_detail, model)
        if not detail:
            raise ProviderError("This video model was not found on DeepInfra. Refresh the page and pick it again.", 400)
        payload = _video_payload(detail, body)
        now = time.time()
        for old in [jid for jid, job in self._jobs.items()
                    if job["state"] != "pending" and now - job.get("at", now) > 3600]:
            self._jobs.pop(old, None)
        job_id = "di-" + uuid.uuid4().hex
        self._jobs[job_id] = {"state": "pending", "outputs": [], "error": None, "at": now}
        task = asyncio.create_task(self._run_video(key, model, payload, job_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job_id

    async def _run_video(self, key: str, model: str, payload: dict, job_id: str) -> None:
        job = self._jobs[job_id]
        try:
            async with httpx.AsyncClient(timeout=VIDEO_TIMEOUT) as client:
                response = await client.post(f"{API}/v1/inference/{quote(model, safe='/')}",
                                             headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                             json=payload)
                try:
                    data = response.json()
                except ValueError:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                if response.status_code >= 400:
                    job.update(state="failed", error=_message(data, response.status_code), at=time.time())
                    return
                outputs: list[Output] = []
                for url in _video_urls(data):
                    if url.startswith("data:"):
                        head, _, body = url.partition(",")
                        try:
                            content = base64.b64decode(body)
                        except (ValueError, TypeError):
                            continue
                        outputs.append(Output(content=content,
                                              content_type=head[5:].split(";")[0] or "video/mp4"))
                    elif url.startswith("/") or url.startswith(API + "/"):
                        full = url if url.startswith("http") else API + url
                        try:
                            download = await client.get(full, headers={"Authorization": f"Bearer {key}"})
                        except httpx.HTTPError:
                            continue
                        if download.status_code < 400 and download.content:
                            outputs.append(Output(content=download.content,
                                                  content_type=download.headers.get("content-type") or "video/mp4"))
                    elif url.startswith(("http://", "https://")):
                        outputs.append(Output(url=url))
                if not outputs:
                    error = data.get("error") if isinstance(data.get("error"), str) else None
                    if not error:
                        state = (data.get("inference_status") or {}).get("status") if isinstance(
                            data.get("inference_status"), dict) else None
                        if state in ("failed", "error"):
                            error = "DeepInfra could not make this video."
                    job.update(state="failed", error=error or "The video finished but no video was returned.",
                               at=time.time())
                    return
                job.update(state="done", outputs=outputs, at=time.time())
        except httpx.TimeoutException:
            job.update(state="failed", error="DeepInfra took too long to make this video.", at=time.time())
        except httpx.HTTPError:
            job.update(state="failed", error="Could not reach DeepInfra to finish the video.", at=time.time())
        except Exception as exc:  # noqa: BLE001 - one job must not crash the server
            job.update(state="failed", error=str(exc)[:400] or "Generation failed", at=time.time())

    async def video_status(self, key: str, job_id: str) -> VideoStatus:
        job = self._jobs.get(job_id)
        if not job:
            return VideoStatus("failed", error="This video job is no longer running. Start it again.")
        if job["state"] == "failed":
            return VideoStatus("failed", error=job["error"])
        if job["state"] == "done":
            return VideoStatus("done", outputs=list(job["outputs"]))
        return VideoStatus("pending")

    def _quote(self, query: dict) -> dict:
        try:
            self._load()
        except ProviderError:
            return {"available": False}
        if query.get("kind") == "image":
            count = max(1, int(float(query.get("n") or 1)))
            for row in self._rows["image"]:
                for host in row["providers"]:
                    if host["slug"] == query.get("model") and host.get("price_value"):
                        total = round(host["price_value"] * count, 6)
                        return {"available": True, "total": total, "max_total": total}
            return {"available": False}
        try:
            seconds = float(query.get("duration_secs") or 0)
        except (TypeError, ValueError):
            seconds = 0
        for row in self._rows["video"]:
            for host in row["providers"]:
                if host["slug"] == query.get("model"):
                    rate = host.get("price_value")
                    if rate and seconds > 0:
                        total = round(rate * seconds, 6)
                        return {"available": True, "total": total, "max_total": total}
                    return {"available": False}
        return {"available": False}

    def estimate_now(self, key: str, query: dict) -> dict:
        return self._quote(query)

    async def estimate(self, key: str, query: dict) -> dict:
        return await asyncio.to_thread(self._quote, query)

    # ── chat and speech to text (AI Clipping, the AI Agent) ─────────────────────────────────────────
    async def chat(self, key: str, body: dict) -> tuple[int, dict]:
        body = {**body, "model": CHAT_ALIASES.get(body.get("model"), body.get("model"))}
        status, data, _ = await self._call(key, "POST", "/v1/openai/chat/completions", json=body)
        return status, data

    async def transcribe(self, key: str, model: str, audio: bytes, filename: str) -> dict:
        status, data, _ = await self._call(key, "POST", "/v1/openai/audio/transcriptions",
                                           files={"file": (filename, audio, "audio/mpeg")},
                                           data={"model": model, "response_format": "verbose_json",
                                                 "timestamp_granularities[]": "segment"})
        if status >= 400:
            raise ProviderError(_message(data, status), status)
        return data


provider = DeepInfra()

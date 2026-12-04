from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import BackgroundTasks, Request

from auth import store as auth_store
from gateway import marketing_extras
from gateway import ads_store, marketing_store
from gateway.server._shared import _extract_media_urls
from gateway.server.images import images_unified
from gateway.server.pricing import estimate_media, with_platform_fee
from gateway.server.video import _video_caps, videos_create, videos_status

from ._router import router
from .ads_studio import (_IMAGE_EDIT_PREFS, _IMAGE_T2I_PREFS, _VIDEO_PREFS, _closest, _err, _err_message,
                         _pick_provider, _resp_json, _write_prompt, number_attachment_tags)
from .core import _ShimRequest, _auth_err, _catalog, _current_org_id, _gate, _json_body, _unverified_err
from .elements import _element_media_ref_url, _valid_element_key

log = logging.getLogger(__name__)

PENDING_GRACE_S = 15 * 60
MAX_BRIEF_LEN = 4000
MAX_COUNT = 4
IMAGE_ASPECTS = ("3:4", "1:1", "4:5", "9:16", "16:9", "4:3")
VIDEO_ASPECTS = ("9:16", "1:1", "4:5", "16:9")
DURATIONS = (5, 8, 10, 15)

GROUPS: list[dict] = [
    {"id": "product-shot", "label": "Product shot", "kind": "image", "icon": "cube"},
    {"id": "ads", "label": "Ads", "kind": "image", "icon": "screen"},
    {"id": "marketplace", "label": "Marketplace", "kind": "image", "icon": "grid"},
    {"id": "ugc", "label": "UGC", "kind": "video", "icon": "phone"},
    {"id": "motion", "label": "Motion", "kind": "video", "icon": "curve"},
    {"id": "tiktok", "label": "TikTok", "kind": "video", "icon": "note"},
]
_GROUP_KIND = {g["id"]: g["kind"] for g in GROUPS}


_GROUP_HUE = {"product-shot": 252, "ads": 282, "marketplace": 214, "ugc": 322, "motion": 238, "tiktok": 196}
_GROUP_COUNT: dict[str, int] = {}


def _s(sid: str, group: str, label: str, glyph: str, direction: str, person: bool = True) -> dict:
    i = _GROUP_COUNT[group] = _GROUP_COUNT.get(group, -1) + 1
    h = _GROUP_HUE[group] + (i % 6) * 13 - 20
    return {"id": sid, "group": group, "kind": _GROUP_KIND[group], "label": label, "glyph": glyph,
            "colors": [f"hsl({h},46%,33%)", f"hsl({h + 26},52%,15%)"], "direction": direction, "person": person}


STYLES: list[dict] = [
    _s("closeup", "product-shot", "Closeup", "🧴", "A tight beauty-style closeup: a real-looking person smiling and holding the product up beside their face, "
       "bright clean studio light, soft skin tones, shallow depth of field, the product label sharp and legible."),
    _s("faceless", "product-shot", "Faceless", "🤲", "A faceless lifestyle shot: only hands (and at most a torso) interacting with the product — holding, pouring "
       "or presenting it — on a warm colored backdrop, editorial product photography, no face visible."),
    _s("full-body", "product-shot", "Full body", "🛋️", "A candid full-body lifestyle photo of a person naturally using the product in a real home setting, "
       "relaxed pose, natural window light, authentic and unposed, the product clearly visible."),
    _s("editorial", "product-shot", "Editorial", "📸", "A high-fashion editorial photograph: a model gently posing with the product, art-directed styling, "
       "soft diffused light, muted refined palette, magazine-cover composition."),
    _s("ugc-photo", "product-shot", "UGC", "🤳", "A creator-style user-generated photo: a real person casually holding or showing the product, shot on a "
       "phone, natural imperfect light, lived-in background, authentic social-media feel."),
    _s("studio-white", "product-shot", "Studio white", "⚪", "A clean studio packshot on a seamless light-grey/white background: the product floating or angled with a "
       "soft realistic floor reflection and gentle shadow, perfectly even lighting, no people, no props.", False),
    _s("color-pop", "product-shot", "Color pop", "🎨", "A bold color-pop product photo: the product on a saturated solid-color backdrop that contrasts with its "
       "packaging, hard directional light with crisp graphic shadows, playful minimal props, high-contrast "
       "commercial look.", False),
    _s("natural", "product-shot", "Natural", "🪨", "A natural-setting product photograph: the product resting on stone, wood or foliage outdoors, golden "
       "natural light, gentle haze and depth, serene organic mood.", False),
    _s("flat-lay", "product-shot", "Flat lay", "🧺", "A top-down flat lay: the product centered among a few thoughtfully chosen complementary props on a textured "
       "surface, soft overhead light, tidy geometric composition.", False),
    _s("hero-ad", "ads", "Hero ad", "🦸", "A polished scroll-stopping ad: the product as the hero on a tactile on-brand set, a short punchy headline "
       "(6 words max) in clean sans-serif type, 2-3 tiny benefit callouts, soft natural shadows, commercial quality."),
    _s("sale-banner", "ads", "Sale banner", "🏷️", "A promotional sale banner: the product big on a vivid backdrop with bold starburst shapes, a short "
       "'SALE' style headline in heavy type and a clear call-to-action button. Do not invent a price or percentage.",
       False),
    _s("social-post", "ads", "Social post", "💬", "A trendy social-feed post: the product with a person reacting naturally, playful sticker-like graphics, a "
       "catchy short caption overlay in a handwritten or rounded font, vibrant but cohesive palette."),
    _s("billboard", "ads", "Billboard", "🌆", "An outdoor-billboard concept: huge product hero shot, minimal copy (3-5 words) in giant type, strong "
       "single-color field, high-impact composition readable from far away.", False),
    _s("testimonial-ad", "ads", "Testimonial", "⭐", "A testimonial ad card: a smiling customer portrait beside the product, a short five-star quote in "
       "quotes (never a fabricated brand claim), clean card layout with rating stars."),
    _s("main-image", "marketplace", "Main image", "📦", "A marketplace-compliant main listing image: the product only, centered, filling about 85% of the frame, on a "
       "pure white background with a faint natural shadow, no text, no props, no watermark.", False),
    _s("lifestyle-listing", "marketplace", "Lifestyle", "🏡", "A marketplace lifestyle image: the product in realistic everyday use in an aspirational but believable "
       "setting, natural light, the product prominent and identifiable, no text overlay."),
    _s("infographic", "marketplace", "Infographic", "📊", "A marketplace infographic: the product centered with 3-4 thin callout lines to short benefit labels in "
       "clean sans-serif type, light neutral background, tidy balanced layout. Do not invent specifications.", False),
    _s("detail-closeup", "marketplace", "Detail close-up", "🔍", "A macro detail shot: an extreme close-up of the product's most distinctive material, texture or feature, "
       "razor-sharp focus, soft falloff, neutral backdrop.", False),
    _s("scale-shot", "marketplace", "In hand", "✋", "An in-hand scale shot: a single hand holding the product in front of a plain light background so its true "
       "size is obvious, natural light, no face.", False),
    _s("ugc-testimonial", "ugc", "Testimonial", "🗣️", "A selfie-style UGC testimonial: a real-looking person talks to the phone camera in a lived-in room, "
       "holding the product up, speaking natural enthusiastic dialogue about why they love it (include the spoken "
       "line in quotes), handheld framing, natural light, authentic and unpolished."),
    _s("ugc-unboxing", "ugc", "Unboxing", "🎁", "A UGC unboxing: hands open the package and reveal the product, genuine surprised reaction to camera, quick "
       "close-ups on packaging and product details, a short spoken reaction in quotes, handheld phone footage."),
    _s("ugc-grwm", "ugc", "Get ready with me", "💄", "A get-ready-with-me clip: a person at a vanity or mirror using the product as part of their routine, "
       "chatting casually to camera, natural bathroom or bedroom light, short spoken line in quotes."),
    _s("ugc-review", "ugc", "Honest review", "📝", "An honest-review UGC: the person demonstrates the product, points out one concrete thing they like, and "
       "gives a balanced verdict to camera (spoken line in quotes), casual desk or kitchen setting."),
    _s("ugc-problem-solution", "ugc", "Problem → solution", "💡", "A problem-solution UGC: open on a relatable everyday annoyance, the person tries the product, visible "
       "relief or delight at the result, short spoken line in quotes, ending on a clear hero shot of the product."),
    _s("motion-reveal", "motion", "Product reveal", "✨", "A cinematic product reveal: the product emerges from darkness or mist under sweeping rim light, slow "
       "dolly-in, glossy reflections, premium minimal set, no people, no dialogue.", False),
    _s("motion-orbit", "motion", "360° orbit", "🔄", "A smooth 360-degree orbit around the product on a clean pedestal, soft studio light sweeping across its "
       "surface, shallow depth of field, seamless and luxurious, no people, no dialogue.", False),
    _s("motion-splash", "motion", "Splash & burst", "💦", "A high-speed splash: liquid, powder or petals burst around the product in slow motion against a bold "
       "backdrop, crisp highlights, dynamic energy, the product stays sharp and centered, no people.", False),
    _s("motion-float", "motion", "Floating objects", "🎈", "The product levitates among weightlessly drifting ingredients or related objects, soft pastel backdrop, "
       "slow gentle rotation, dreamy depth of field, no people, no dialogue.", False),
    _s("motion-3d", "motion", "3D animation", "🧊", "A polished 3D motion-graphics spot: stylised glossy 3D shapes and typography animate around the product, "
       "smooth eased camera moves, vibrant gradient lighting, modern brand-film look, no people.", False),
    _s("tt-trend", "tiktok", "Trend hook", "🔥", "A TikTok hook-first video: the first second is an attention-grabbing visual or bold statement, quick punchy "
       "cuts every 1-2 seconds, on-trend energy, person demonstrating the product, a short spoken line in quotes."),
    _s("tt-haul", "tiktok", "Haul", "🛍️", "A TikTok haul: a person excitedly shows the product among a few small items, fast jump cuts, bright "
       "bedroom or living-room light, upbeat spoken commentary in quotes."),
    _s("tt-dayinlife", "tiktok", "Day in my life", "☀️", "A day-in-my-life montage: the product appears naturally in a handful of everyday moments (morning, work, "
       "evening), warm candid phone footage, light voiceover line in quotes."),
    _s("tt-asmr", "tiktok", "ASMR", "🎧", "An ASMR-style close-up: macro shots of tapping, opening, pouring or touching the product, crisp satisfying "
       "textures and sounds, slow deliberate movement, soft moody light, no speech.", False),
    _s("tt-reaction", "tiktok", "Reaction", "😮", "A split-energy reaction clip: a person tries the product for the first time, big genuine reaction, a "
       "short exclamation in quotes, snappy zoom-ins, bright social-media look."),
]
_STYLE_BY_ID = {s["id"]: s for s in STYLES}
_DEFAULT_STYLE = {"image": "closeup", "video": "ugc-testimonial"}


def _style_out(s: dict) -> dict:
    return {k: s[k] for k in ("id", "group", "kind", "label", "glyph", "colors", "person")}


def _provider_by_slug(kind: str, slug: str) -> Optional[dict]:
    for g in _catalog(kind):
        for p in g["providers"]:
            if p["slug"] == slug:
                return p
    return None


def _can_run(provider: dict, kind: str, has_refs: bool) -> bool:
    modes = provider["modes"]
    if kind == "image":
        return ("reference_to_image" if has_refs else "text_to_image") in modes
    if has_refs:
        return "reference_to_video" in modes or "image_to_video" in modes
    return "text_to_video" in modes


def _plan(kind: str, aspect: str, want_dur: int, ref_count: int,
          model_slug: str = "", want_res: str = "") -> tuple[Optional[dict], dict, Optional[str]]:
    has_refs = ref_count > 0
    err = None
    if model_slug:
        provider = _provider_by_slug(kind, model_slug)
        if not provider:
            return None, {}, f"model '{model_slug}' isn't available for {kind}"
        if not _can_run(provider, kind, has_refs):
            err = ("This model can't use reference images — pick another model or remove the product, avatar "
                   "and attachments." if has_refs else
                   "This model needs a reference image — attach a product, avatar or image, or pick another model.")
            return None, {}, err
    elif kind == "image":
        provider = _pick_provider("image", _IMAGE_EDIT_PREFS, "reference_to_image") if has_refs \
            else _pick_provider("image", _IMAGE_T2I_PREFS, "text_to_image")
    else:
        mode = "reference_to_video" if has_refs else "text_to_video"
        provider = _pick_provider("video", _VIDEO_PREFS, mode) or (
            _pick_provider("video", _VIDEO_PREFS, "image_to_video") if has_refs else None)
    if kind == "image":
        tiers = (provider or {}).get("img_tiers") or []
        return provider, {"max_refs": 4, "resolution": want_res.upper() if want_res.upper() in tiers else None,
                          "duration_secs": 0}, None
    caps = _video_caps(provider["slug"]) if provider else None
    durs = provider.get("durations") if provider else None
    res_opts = (provider or {}).get("resolutions") or []
    return provider, {
        "max_refs": int((caps.refs or {}).get("images") or 1) if caps else 1,
        "duration_secs": int(_closest(durs, want_dur)) if durs else want_dur,
        "resolution": want_res if want_res in res_opts else (
            "720p" if "720p" in res_opts else ((provider or {}).get("default_resolution")
                                                or (res_opts[0] if res_opts else None))),
    }, None


def _clean_options(body: dict) -> dict:
    kind = "video" if str(body.get("format") or body.get("kind") or "image") == "video" else "image"
    aspects = VIDEO_ASPECTS if kind == "video" else IMAGE_ASPECTS
    aspect = str(body.get("aspect_ratio") or "")
    aspect = aspect if aspect in aspects else aspects[0]
    try:
        dur = int(body.get("duration") or 8)
    except (TypeError, ValueError):
        dur = 8
    try:
        count = int(body.get("count") or 1)
    except (TypeError, ValueError):
        count = 1
    return {"kind": kind, "aspect": aspect, "duration": dur if dur in DURATIONS else 8,
            "count": max(1, min(MAX_COUNT, count))}


@router.get("/studio/api/marketing/extras")
def marketing_video_options():
    return {"hooks": marketing_extras.HOOKS, "settings": marketing_extras.SETTINGS}


def _with_extras(brief: str, kind: str, body: dict) -> str:
    extra = marketing_extras.direction(body.get("hook"), body.get("setting")) if kind == "video" else ""
    return "\n".join(part for part in (brief, extra) if part)


@router.get("/studio/api/marketing/styles")
def marketing_styles(request: Request):
    if not _gate(request):
        return _auth_err()
    return {"groups": GROUPS, "styles": [_style_out(s) for s in STYLES],
            "default_style": _DEFAULT_STYLE, "max_count": MAX_COUNT,
            "model_prefs": {"image_t2i": list(_IMAGE_T2I_PREFS), "image_edit": list(_IMAGE_EDIT_PREFS),
                            "video": list(_VIDEO_PREFS)},
            "aspects": {"image": list(IMAGE_ASPECTS), "video": list(VIDEO_ASPECTS)}, "durations": list(DURATIONS)}


@router.get("/studio/api/marketing/estimate")
def marketing_estimate(request: Request, kind: str = "image", count: int = 1, aspect_ratio: str = "",
                       duration: int = 8, refs: int = 0, model: str = "", resolution: str = ""):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    o = _clean_options({"kind": kind, "count": count, "aspect_ratio": aspect_ratio, "duration": duration})
    provider, plan, perr = _plan(o["kind"], o["aspect"], o["duration"], max(0, min(refs, 5)), model.strip(), resolution.strip())
    if not provider:
        return {"available": False, "error": perr}
    n_refs = min(max(0, refs), plan["max_refs"])
    if o["kind"] == "image":
        est = estimate_media("image", provider["slug"], o["aspect"], o["count"], 0, "", ref_images=n_refs,
                             image_resolution=plan["resolution"])
        est = with_platform_fee(est, "image", provider["slug"], org_id)
        total = est.get("total") if est.get("available") else None
    else:
        est = estimate_media("video", provider["slug"], o["aspect"], 1, plan["duration_secs"],
                             plan["resolution"] or "720p", ref_images=n_refs)
        est = with_platform_fee(est, "video", provider["slug"], org_id)
        total = est["total"] * o["count"] if est.get("available") else None
    if total is None:
        return {"available": False}
    return {"available": True, "total": round(total, 4), "model": provider["slug"], "count": o["count"]}


def _gen_out(g: dict) -> dict:
    st = _STYLE_BY_ID.get(g["style_id"]) or {}
    return {"id": g["id"], "batch_id": g["batch_id"], "style_id": g["style_id"], "style": st.get("label"),
            "group": st.get("group"), "kind": g["kind"], "brief": g["brief"], "prompt": g["prompt"],
            "model": g["model"], "product_id": g["product_id"], "avatar_id": g["avatar_id"],
            "aspect_ratio": g["aspect_ratio"], "status": g["status"], "media_urls": g["media_urls"],
            "error": g["error"], "created_at": g["created_at"]}


_TASKS: set[asyncio.Task] = set()


def _spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


async def _dispatch_image(api_user: dict, provider: dict, prompt: str, aspect: str, ref_urls: list[str],
                          tier: Optional[str]) -> tuple[list[str], Optional[str]]:
    body: dict[str, Any] = {"model": provider["slug"], "prompt": prompt, "n": 1}
    ratios = provider.get("ratios")
    if aspect and (not ratios or aspect in ratios):
        body["aspect_ratio"] = aspect
    if tier:
        body["resolution"] = tier
    if ref_urls and "reference_to_image" in provider["modes"]:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in ref_urls]
    bg = BackgroundTasks()
    try:
        status, data = _resp_json(await images_unified(_ShimRequest(body, api_user), bg))
    finally:
        await bg()
    if status >= 400:
        return [], _err_message(data, "image generation failed")
    urls = _extract_media_urls(data)
    return urls, (None if urls else "the model returned no image")


async def _run_row(row_id: int, api_user: dict, ctx: dict, prompt: str) -> None:
    try:
        provider = ctx["provider"]
        if ctx["kind"] == "image":
            urls, error = await _dispatch_image(api_user, provider, prompt, ctx["aspect"], ctx["ref_urls"], ctx["resolution"])
            await asyncio.to_thread(marketing_store.update_generation, row_id,
                                    status="completed" if urls else "failed", media_urls=urls, error=error)
            return
        body: dict[str, Any] = {"model": provider["slug"], "prompt": prompt, "aspect_ratio": ctx["aspect"],
                                "duration_secs": ctx["duration_secs"]}
        if ctx["resolution"]:
            body["resolution"] = ctx["resolution"]
        refs = ctx["ref_urls"]
        if refs:
            if "reference_to_video" in provider["modes"]:
                body["input_references"] = [{"type": "image_url", "image_url": {"url": u}} for u in refs]
            elif "image_to_video" in provider["modes"]:
                body["start_image_url"] = refs[0]
        bg = BackgroundTasks()
        try:
            status, data = _resp_json(await videos_create(_ShimRequest(body, api_user), bg))
        finally:
            await bg()
        if status >= 400 or not data.get("id"):
            await asyncio.to_thread(marketing_store.update_generation, row_id, status="failed",
                                    error=_err_message(data, "video generation failed"))
            return
        await asyncio.to_thread(marketing_store.update_generation, row_id, video_id=str(data["id"]))
    except Exception as exc:
        log.exception("marketing generation %s crashed", row_id)
        await asyncio.to_thread(marketing_store.update_generation, row_id, status="failed",
                                error=f"generation failed: {exc}")


async def _run_batch(row_ids: list[int], api_user: dict, ctx: dict) -> None:
    try:
        prompt = await _write_prompt(
            api_user, kind=ctx["kind"], style=ctx["style"], brief=ctx["brief"], product=ctx["product"],
            has_avatar=bool(ctx["avatar"]), ref_urls=ctx["ref_urls"], duration=ctx["duration"],
            aspect=ctx["aspect"], speech=ctx["speech"])
        for rid in row_ids:
            await asyncio.to_thread(marketing_store.update_generation, rid, prompt=prompt)
        await asyncio.gather(*[_run_row(rid, api_user, ctx, prompt) for rid in row_ids])
    except Exception as exc:
        log.exception("marketing batch %s crashed", row_ids)
        for rid in row_ids:
            await asyncio.to_thread(marketing_store.update_generation, rid, status="failed",
                                    error=f"generation failed: {exc}")


@router.post("/studio/api/marketing/generate")
async def marketing_generate(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    if auth_store.is_unverified_blocked(user):
        return _unverified_err()
    body, err = await _json_body(request)
    if err:
        return err
    org_id = _current_org_id(user)
    o = _clean_options(body)
    kind, aspect, count = o["kind"], o["aspect"], o["count"]
    brief = str(body.get("brief") or "").strip()[:MAX_BRIEF_LEN]

    style = None
    if body.get("style_id"):
        style = _STYLE_BY_ID.get(str(body["style_id"]))
        if not style:
            return _err(400, "unknown style")
        if style["kind"] != kind:
            return _err(400, f"“{style['label']}” is a {style['kind']} style — switch to {style['kind'].title()} or pick another style")
    product = avatar = None
    if body.get("product_id") is not None:
        product = await asyncio.to_thread(ads_store.get_product, org_id, int(body["product_id"]))
        if not product:
            return _err(400, "that product no longer exists")
    if body.get("avatar_id") is not None:
        avatar = await asyncio.to_thread(ads_store.get_avatar, org_id, int(body["avatar_id"]))
        if not avatar:
            return _err(400, "that avatar no longer exists")
    if style and not style["person"]:
        avatar = None
    if not (brief or style or product):
        return _err(400, "describe what you want, or pick a style or a product")

    ref_keys: list[str] = []
    if avatar:
        ref_keys.append(avatar["image_key"])
    if product:
        ref_keys += product["image_keys"]
    own_start = len(ref_keys)
    for k in (body.get("extra_image_keys") or [])[:3]:
        if _valid_element_key(k):
            ref_keys.append(k)
    tagged_brief = number_attachment_tags(brief, own_start, len(ref_keys) - own_start)
    model_slug = str(body.get("model") or "").strip()
    provider, plan, perr = _plan(kind, aspect, o["duration"], len(ref_keys), model_slug, str(body.get("resolution") or "").strip())
    if perr:
        return _err(400, perr)
    if not provider:
        return _err(503, f"no {kind} model is available right now", "service_unavailable")
    ref_keys = ref_keys[:max(1, min(plan["max_refs"], 5))] if ref_keys else []
    ref_urls = [u for u in (_element_media_ref_url(k) for k in ref_keys) if u]

    batch_id = uuid.uuid4().hex[:12]
    rows = []
    for _ in range(count):
        rows.append(await asyncio.to_thread(
            marketing_store.create_generation, org_id=org_id, user_id=user["id"], batch_id=batch_id,
            style_id=(style or {}).get("id", ""), kind=kind, brief=brief, model=provider["slug"],
            product_id=product["id"] if product else None, avatar_id=avatar["id"] if avatar else None,
            aspect_ratio=aspect))
    api_user = auth_store.get_or_create_studio_key(user["id"], org_id)
    ctx = {"kind": kind, "style": style, "brief": _with_extras(tagged_brief, kind, body), "product": product, "avatar": avatar, "ref_urls": ref_urls,
           "duration": o["duration"], "duration_secs": plan["duration_secs"], "aspect": aspect,
           "speech": bool(body.get("speech", True)), "provider": provider, "resolution": plan["resolution"]}
    _spawn(_run_batch([r["id"] for r in rows], api_user, ctx))
    return {"generations": [_gen_out(r) for r in rows]}


async def _advance_video(g: dict, api_user: dict) -> dict:
    status, data = _resp_json(await videos_status(g["video_id"], _ShimRequest({}, api_user)))
    if status >= 400:
        return g
    st = data.get("status")
    if st in ("completed", "succeeded"):
        urls = _extract_media_urls(data)
        if urls:
            await asyncio.to_thread(marketing_store.update_generation, g["id"], status="completed", media_urls=urls)
            return {**g, "status": "completed", "media_urls": urls}
    elif st == "failed":
        msg = _err_message(data, "video generation failed")
        await asyncio.to_thread(marketing_store.update_generation, g["id"], status="failed", error=msg)
        return {**g, "status": "failed", "error": msg}
    return g


@router.get("/studio/api/marketing/generations")
async def marketing_list_generations(request: Request, limit: int = 40, offset: int = 0):
    user = _gate(request)
    if not user:
        return _auth_err()
    org_id = _current_org_id(user)
    rows = await asyncio.to_thread(marketing_store.list_generations, org_id, max(1, min(limit, 80)), max(0, offset))
    api_user = None
    now = datetime.now(timezone.utc)
    out = []
    for g in rows:
        if g["status"] == "pending":
            if g.get("video_id"):
                api_user = api_user or auth_store.get_or_create_studio_key(user["id"], org_id)
                try:
                    g = await _advance_video(g, api_user)
                except Exception:
                    log.warning("marketing video poll failed", exc_info=True)
            else:
                try:
                    age = (now - datetime.fromisoformat(g["created_at"])).total_seconds()
                except ValueError:
                    age = 0
                if age > PENDING_GRACE_S and not any(not t.done() for t in _TASKS):
                    msg = "generation was interrupted — please try again"
                    await asyncio.to_thread(marketing_store.update_generation, g["id"], status="failed", error=msg)
                    g = {**g, "status": "failed", "error": msg}
        out.append(_gen_out(g))
    return {"generations": out}


@router.delete("/studio/api/marketing/generations/{gen_id}")
async def marketing_delete_generation(gen_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    ok = await asyncio.to_thread(marketing_store.delete_generation, _current_org_id(user), gen_id)
    return {"ok": True} if ok else _err(404, "not found")


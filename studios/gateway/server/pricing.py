"""Price quotes shown before a studio generates."""

from context import current


def estimate_media(kind="video", model="", aspect_ratio="16:9", n=1, duration_secs=8, resolution="720p", **more) -> dict:
    provider, key = current.get()
    query = {"kind": kind, "model": model, "aspect_ratio": aspect_ratio, "n": str(n), "duration_secs": str(duration_secs),
             "resolution": resolution, "task_type": more.get("task_type") or "auto",
             "ref_video_secs": str(more.get("ref_video_secs") or 0)}
    return provider.estimate_now(key, query)


def with_platform_fee(estimate: dict, kind: str, model: str, org_id: int) -> dict:
    return estimate   # the provider's quote is already the full price

"""Video calls, and what each video model can take (from the provider's model list)."""

from types import SimpleNamespace

from bridge import video_create as videos_create
from bridge import video_status as videos_status
from context import current


def _video_caps(slug: str) -> SimpleNamespace:
    return SimpleNamespace(**{"refs": {}, **current.get()[0].video_caps(slug)})


def _supports_task_pin(slug: str, task: str) -> bool:
    return task in current.get()[0].options().get("caps", {}).get(slug, [])

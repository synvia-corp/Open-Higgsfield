"""One local user, identified only by the API key they pasted."""

from __future__ import annotations

from context import current


def get_or_create_studio_key(user_id: int, org_id=None) -> dict:
    """What the model calls are made with."""
    provider, key = current.get()
    return {"user_id": 1, "org_id": 1, "provider": provider, "key": key}


def is_unverified_blocked(user) -> bool:
    return False

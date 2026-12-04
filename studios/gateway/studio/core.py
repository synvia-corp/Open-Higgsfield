"""What the studios share with the main app: who is asking, the model catalog, request helpers."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from bridge import request_for as _ShimRequest
from common import provider_and_key
from context import current

USER = {"id": 1, "email": "local", "role": "user", "active_org_id": 1, "fallback_strategy": "cheapest"}


def _gate(request: Request):
    provider, key = provider_and_key(request.cookies)
    current.set((provider, key))
    return USER   # the library on this computer needs no key; calling a model does (app.py)


def _auth_err() -> JSONResponse:
    return JSONResponse(status_code=401, content={"error": {"message": "Add your API key first.", "type": "auth"}})


def _unverified_err() -> JSONResponse:
    return _auth_err()


def _current_org_id(user: dict) -> int:
    return 1


def _principal(request: Request):
    if not _gate(request):
        return None, _auth_err()
    provider, key = current.get()
    return {"user_id": 1, "org_id": 1, "provider": provider, "key": key}, None


async def _json_body(request: Request):
    try:
        return await request.json(), None
    except ValueError:
        return None, JSONResponse(status_code=400, content={"error": {"message": "invalid JSON body"}})


def _catalog(kind: str, nsfw_priority: bool = False) -> list[dict]:
    return current.get()[0].catalog(kind)

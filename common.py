"""What every route needs: the current provider and key, and request helpers."""

from __future__ import annotations

import os

from fastapi import Request
from fastapi.responses import JSONResponse

import hosted
from providers import DEFAULT, PROVIDERS, Provider, ProviderError
import library

# keys seen since the app started, so unfinished videos are collected even with the page closed
# (hosted: one entry per visitor and provider, named "<visitor>/<provider>")
seen_keys: dict[str, str] = {}


def seen_name(provider_id: str) -> str:
    return f"{library.tenant.get()}/{provider_id}" if hosted.HOSTED else provider_id


def error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"message": message}})


def cookie_key(cookies: dict) -> str:
    """The key this browser has saved for its provider, without the server's own key."""
    provider = PROVIDERS.get(cookies.get("oh_provider", ""), PROVIDERS[DEFAULT])
    return cookies.get(f"oh_key_{provider.id}") or ""


def provider_and_key(cookies: dict) -> tuple[Provider, str]:
    provider = PROVIDERS.get(cookies.get("oh_provider", ""), PROVIDERS[DEFAULT])
    key = cookies.get(f"oh_key_{provider.id}") or ("" if hosted.HOSTED else os.environ.get(provider.key_env, ""))
    if key:
        seen_keys[seen_name(provider.id)] = key
    return provider, key


def current(request: Request) -> tuple[Provider, str]:
    return provider_and_key(request.cookies)


def need_key(request: Request) -> tuple[Provider, str]:
    provider, key = current(request)
    if not key:
        raise ProviderError("Add your API key first.", 401)
    return provider, key


async def json_body(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ProviderError("The request body must be a JSON object", 400)
    return body

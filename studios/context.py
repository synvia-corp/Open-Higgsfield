"""Which provider and key the current request uses; background jobs started by a request inherit it."""

from __future__ import annotations

import contextvars

from providers import DEFAULT, PROVIDERS

current: contextvars.ContextVar[tuple] = contextvars.ContextVar("studio_provider", default=(PROVIDERS[DEFAULT], ""))

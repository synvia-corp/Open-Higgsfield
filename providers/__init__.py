"""API providers. To add one, drop a module in this folder that defines `provider = YourProvider()`
(see `base.py` for what it has to do and `videorouter.py` for a complete example)."""

from __future__ import annotations

import importlib
import os
import pkgutil

from .base import Provider, ProviderError

DEFAULT = "videorouter"
PROVIDERS: dict[str, Provider] = {}

for _module in pkgutil.iter_modules(__path__):
    if _module.name != "base":
        _found = importlib.import_module(f"{__name__}.{_module.name}").provider
        PROVIDERS[_found.id] = _found

# OH_PROVIDER picks the provider the app and the CLI use when the browser has not chosen one.
# Without it, the provider whose key is in the environment is used before falling back to VideoRouter.
_wanted = os.environ.get("OH_PROVIDER", "").strip()
if _wanted in PROVIDERS:
    DEFAULT = _wanted
else:
    for _candidate in PROVIDERS.values():
        if os.environ.get(_candidate.key_env, "").strip():
            DEFAULT = _candidate.id
            break

__all__ = ["DEFAULT", "PROVIDERS", "Provider", "ProviderError"]

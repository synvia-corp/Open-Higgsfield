"""The AI Agent and the studios must only ask a provider for models it has. Run: python tests/test_provider_models.py"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import studios_app  # noqa: E402,F401  (puts ./studios on the path)
from context import current  # noqa: E402
from gateway import agent  # noqa: E402
from gateway.server.video import _video_caps  # noqa: E402
from gateway.studio import ads_studio  # noqa: E402
from providers import PROVIDERS, deepinfra  # noqa: E402


def row(make, slug, *fields):
    return make({"model_name": slug}, {"in_fields": [{"name": f} for f in fields]})


provider = PROVIDERS["deepinfra"]
rows = {"image": [row(deepinfra._image_row, "ByteDance/Seedream-5.5", "prompt", "image")],
        "video": [row(deepinfra._video_row, "Lightricks/LTX-2.3-Fast", "prompt", "image")]}
provider.catalog = lambda kind: rows[kind]
deepinfra._DETAILS["x/refs"] = {"in_fields": [{"name": "reference_images", "description": "up to 30"}]}
user = {"provider": provider, "key": "test"}
current.set((provider, "test"))

# chat names used by the agent and the studios reach DeepInfra under DeepInfra's names
sent = []


async def fake_call(key, method, path, **kwargs):
    sent.append(kwargs["json"]["model"])
    return 200, {}, None

provider._call = fake_call
for name in provider.agent["models"] + [ads_studio.LLM_MODEL]:
    asyncio.run(provider.chat("test", {"model": name}))
assert all("/" in name for name in sent), sent

# a model the provider does not have is refused before anything is billed
result, _ = asyncio.run(agent._dispatch_tool("generate_video", {"prompt": "x", "model": "machgen/minimax-h3"}, user, None))
assert "has no video model" in result["error"], result
names = [t["function"]["name"] for t in agent._tools_for(provider)]
assert "generate_video" in names and "generate_speech" not in names and "generate_lipsync" not in names, names
assert "Lightricks/LTX-2.3-Fast" in agent._provider_note(provider)

# VideoRouter keeps its own names and every tool
assert agent._provider_note(PROVIDERS["videorouter"]) == "" and agent._tools_for(PROVIDERS["videorouter"]) is agent._TOOLS

# the studios find their preferred model, and a model without listed limits does not crash them
for prefs, mode in ((ads_studio._IMAGE_T2I_PREFS, "text_to_image"), (ads_studio._IMAGE_EDIT_PREFS, "reference_to_image")):
    assert ads_studio._pick_provider("image", prefs, mode)["slug"] == "ByteDance/Seedream-5.5"
assert _video_caps("x/refs").refs == {"images": 30}
current.set((PROVIDERS["openrouter"], "test"))
assert _video_caps("any").refs == {}
print("ok")

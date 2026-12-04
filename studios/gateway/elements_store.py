"""The studios' view of your cloned voices (saved on the Audio page)."""

import library
from context import current


def list_voices(org_id: int) -> list[dict]:
    return [{"id": v["id"], "name": v["name"], "is_preset": False, "tts_ref": f"{v['model']}:{v['voice']}",
             "sample_key": "elements-media/" + v["sample"]} for v in library.list_voices(current.get()[0].id)]

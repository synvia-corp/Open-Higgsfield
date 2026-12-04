from context import current


def _edit_video_rows() -> list[dict]:
    return current.get()[0].tool_models("edit")

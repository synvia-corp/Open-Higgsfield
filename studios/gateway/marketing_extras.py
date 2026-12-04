"""Video options of Marketing Studio: how the clip opens (hook) and where it takes place (setting)."""

HOOKS = [
    {"id": "question", "label": "Question", "text": "open on a direct question to the viewer"},
    {"id": "problem", "label": "Problem first", "text": "open on a relatable everyday problem, before the product appears"},
    {"id": "bold-claim", "label": "Bold claim", "text": "open on one short, confident statement"},
    {"id": "unexpected", "label": "Unexpected moment", "text": "open on a surprising visual that stops the scroll"},
    {"id": "close-up", "label": "Product close-up", "text": "open on an extreme close-up of the product"},
    {"id": "before-after", "label": "Before and after", "text": "open on the situation before, then reveal the change"},
    {"id": "pov", "label": "POV", "text": "open from the viewer's own point of view"},
]

SETTINGS = [
    {"id": "bedroom", "label": "Bedroom", "text": "a lived-in bedroom"},
    {"id": "kitchen", "label": "Kitchen", "text": "a bright home kitchen"},
    {"id": "bathroom", "label": "Bathroom", "text": "a clean bathroom with a mirror"},
    {"id": "office", "label": "Office", "text": "a modern office desk"},
    {"id": "street", "label": "City street", "text": "a busy city street"},
    {"id": "cafe", "label": "Cafe", "text": "a cozy cafe"},
    {"id": "gym", "label": "Gym", "text": "a gym floor"},
    {"id": "outdoors", "label": "Outdoors", "text": "outdoors in natural daylight"},
    {"id": "car", "label": "In the car", "text": "the front seat of a parked car"},
    {"id": "studio", "label": "Studio", "text": "a seamless photo studio"},
]


def direction(hook: object, setting: object) -> str:
    """What the chosen options add to the brief the prompt writer reads."""
    lines = []
    for rows, chosen, label in ((HOOKS, hook, "Opening hook"), (SETTINGS, setting, "Setting")):
        text = next((row["text"] for row in rows if row["id"] == chosen), None)
        if text:
            lines.append(f"{label}: {text}.")
    return "\n".join(lines)

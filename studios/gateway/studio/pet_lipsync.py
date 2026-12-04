"""The preset narrator voices (the same list the Audio page offers)."""

from providers import DEFAULT, PROVIDERS

_TTS_PRESET_VOICES = PROVIDERS[DEFAULT].audio().get("speech_voices", [])
_TTS_VOICE_PREVIEW_KEYS: dict = {}

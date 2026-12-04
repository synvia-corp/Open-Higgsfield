"""Files a studio keeps (product photos, avatars, reference clips) and where the page loads them from."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import Request, UploadFile
from fastapi.responses import JSONResponse

import library
from gateway import r2_uploads

from ._router import router
from .core import _auth_err, _gate

_AUDIO_EXT_TYPES = {".wav": "audio/wav", ".wave": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
                    ".aac": "audio/aac", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg",
                    ".flac": "audio/flac", ".webm": "audio/webm", ".mp4": "audio/mp4"}


def _element_media_url(key: Optional[str]) -> Optional[str]:
    return r2_uploads.presigned_url_for_key(key) if key else None


_element_media_ref_url = _element_media_url


def _platform_preset_media_url(key: Optional[str]) -> Optional[str]:
    return None


def _valid_element_key(key: Any) -> bool:
    return (isinstance(key, str) and key.startswith(r2_uploads.ELEMENTS_PREFIX)
            and library.file_path(key) is not None)


@router.post("/studio/api/elements/upload")
async def studio_element_upload(request: Request, file: UploadFile):
    if not _gate(request):
        return _auth_err()
    content_type = (file.content_type or "").split(";")[0]
    prefix = content_type.split("/")[0] + "/"
    if prefix not in ("image/", "video/") or content_type not in library.EXTENSIONS:
        return JSONResponse(status_code=400, content={"error": {"message": "Add an image or video file."}})
    content = await file.read(r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX[prefix] + 1)
    if len(content) > r2_uploads.MAX_UPLOAD_BYTES_BY_PREFIX[prefix]:
        return JSONResponse(status_code=400, content={"error": {"message": "That file is too large."}})
    return {"key": r2_uploads.upload_element_asset(content, file.filename or "upload", content_type),
            "type": prefix[:-1]}

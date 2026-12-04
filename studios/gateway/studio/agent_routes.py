from __future__ import annotations

import asyncio

from fastapi import BackgroundTasks, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from gateway import agent, agent_store

from ._router import router
from .core import _auth_err, _gate, _json_body, _principal

@router.get("/studio/api/agent/skills")
def studio_list_skills(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    return JSONResponse(agent.list_skills())


@router.get("/studio/api/agent/skills/{skill_id}/tile.svg")
def studio_skill_tile(skill_id: str, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    try:
        path = agent.skill_tile_path(skill_id)
    except ValueError:
        return JSONResponse(status_code=404, content={"error": {
            "message": "unknown skill", "type": "invalid_request_error"}})
    if not path:
        return JSONResponse(status_code=404, content={"error": {
            "message": "no tile for this skill", "type": "invalid_request_error"}})
    return Response(content=path.read_text(), media_type="image/svg+xml")


@router.post("/studio/api/agent/sessions")
async def studio_create_agent_session(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    body, err = await _json_body(request)
    if err:
        return err
    skill_id = str((body or {}).get("skill_id") or "")
    try:
        agent.load_skill_context(skill_id)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": {
            "message": str(e), "type": "invalid_request_error"}})
    session = await asyncio.to_thread(agent_store.create_session, user_id=user["id"], skill_id=skill_id)
    return JSONResponse(session)


@router.get("/studio/api/agent/sessions")
async def studio_list_agent_sessions(request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    sessions = await asyncio.to_thread(agent_store.list_sessions, user_id=user["id"])
    return JSONResponse(sessions)


@router.get("/studio/api/agent/sessions/{session_id}")
async def studio_get_agent_session(session_id: int, request: Request):
    user = _gate(request)
    if not user:
        return _auth_err()
    session = await asyncio.to_thread(agent_store.get_session, session_id)
    if not session or session["user_id"] != user["id"]:
        return JSONResponse(status_code=404, content={"error": {
            "message": "session not found", "type": "invalid_request_error"}})
    messages = await asyncio.to_thread(agent_store.messages_for_client, session_id)
    return JSONResponse({"session": session, "messages": messages})


@router.post("/studio/api/agent/sessions/{session_id}/messages")
async def studio_agent_message(session_id: int, request: Request, bg: BackgroundTasks):
    user = _gate(request)
    if not user:
        return _auth_err()
    api_user, err = _principal(request)
    if err:
        return err
    session = await asyncio.to_thread(agent_store.get_session, session_id)
    if not session or session["user_id"] != user["id"]:
        return JSONResponse(status_code=404, content={"error": {
            "message": "session not found", "type": "invalid_request_error"}})
    body, err = await _json_body(request)
    if err:
        return err
    text = str((body or {}).get("content") or "").strip()
    if not text:
        return JSONResponse(status_code=400, content={"error": {
            "message": "'content' is required", "type": "invalid_request_error"}})
    image_urls = (body or {}).get("image_urls") or []
    agent_model = str((body or {}).get("agent_model") or "").strip() or None
    image_model = str((body or {}).get("image_model") or "").strip() or None
    video_model = str((body or {}).get("video_model") or "").strip() or None
    if not session.get("title"):
        await asyncio.to_thread(agent_store.set_title, session_id, text[:60])
    try:
        new_messages = await agent.run_turn(session_id, api_user, text, image_urls, bg,
                                             agent_model=agent_model, image_model=image_model,
                                             video_model=video_model)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": {
            "message": str(e), "type": "invalid_request_error"}})
    return JSONResponse({"messages": new_messages})


_AGENT_DOC_MAX_CHARS = 100_000
_AGENT_DOC_EXTENSIONS = {"txt", "md", "pdf"}


@router.post("/studio/api/agent/uploads/doc")
async def studio_agent_upload_doc(request: Request, file: UploadFile):
    user = _gate(request)
    if not user:
        return _auth_err()
    filename = file.filename or "document"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in _AGENT_DOC_EXTENSIONS:
        return JSONResponse(status_code=400, content={"error": {
            "message": "only .txt, .md, or .pdf files are supported — paste the text directly otherwise",
            "type": "invalid_request_error"}})
    content = await file.read()
    if ext == "pdf":
        import io
        from pypdf import PdfReader
        try:
            reader = PdfReader(io.BytesIO(content))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as e:
            return JSONResponse(status_code=400, content={"error": {
                "message": f"couldn't read this PDF ({e}) — try pasting the text instead",
                "type": "invalid_request_error"}})
    else:
        text = content.decode("utf-8", errors="replace")
    text = text.strip()
    if not text:
        return JSONResponse(status_code=400, content={"error": {
            "message": "no extractable text found in this file (a scanned/image-only PDF has no "
                       "text layer) — try pasting the text instead",
            "type": "invalid_request_error"}})
    truncated = len(text) > _AGENT_DOC_MAX_CHARS
    return JSONResponse({"filename": filename, "text": text[:_AGENT_DOC_MAX_CHARS], "truncated": truncated})


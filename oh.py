#!/usr/bin/env python3
"""Open Higgsfield from the terminal and from AI assistants.

    python oh.py image "a red panda in a teacup"       make a picture
    python oh.py video "a red panda surfing"           make a video (asks first, shows the price)
    python oh.py models --kind video --search kling    what you can pick
    python oh.py history                               your latest creations
    python oh.py mcp                                   an MCP server for Claude Code, Cursor, Codex and others

It talks to the Open Higgsfield app that is running on this computer (`python app.py`, or the desktop app), so
everything you make lands in the same library as in the browser, with the same API key and provider. Nothing to
install: Python 3.9+ and the standard library only.

Settings (all optional):
    OH_URL            where the app runs (default http://127.0.0.1:8787; the hosted one is
                      https://videorouter.sh/open-higgsfield)
    OH_API_KEY        a key to send with each request (the app on your computer uses its own key when this is empty;
                      the hosted app always needs it, and it names your library there)
    OH_PROVIDER       videorouter, openrouter or vercel (default: the app's)
    OH_MAX_COST_USD   refuse a video that is quoted above this price (default 5; the MCP server always applies it)
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

URL = os.environ.get("OH_URL", "http://127.0.0.1:8787").rstrip("/")
_parts = urllib.parse.urlparse(URL)
ORIGIN = f"{_parts.scheme}://{_parts.netloc}"      # links the app hands back start at "/", already with its prefix when hosted
MAX_COST = float(os.environ.get("OH_MAX_COST_USD") or 5)
WAIT_SECS = 900
POLL_SECS = 5


class OhError(Exception):
    """Printed as-is."""


# ── talking to the app ───────────────────────────────────────────────────────────────────
def _cookies() -> str:
    key, provider = os.environ.get("OH_API_KEY", "").strip(), os.environ.get("OH_PROVIDER", "").strip()
    if provider and not key:
        return f"oh_provider={provider}"
    if key:
        return f"oh_provider={provider or 'videorouter'}; oh_key_{provider or 'videorouter'}={key}"
    return ""


def call(method: str, path: str, body=None, form: tuple = None, timeout: float = 900) -> dict:
    headers, data = {"Cookie": _cookies()} if _cookies() else {}, None
    if form:
        boundary = uuid.uuid4().hex
        name, content, content_type = form
        data = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
                f"Content-Type: {content_type}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    request = urllib.request.Request(URL + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read()).get("error", {}).get("message")
        except (ValueError, AttributeError):
            message = None
        raise OhError(message or f"The app answered HTTP {exc.code}.") from None
    except (urllib.error.URLError, OSError):
        raise OhError(f"Open Higgsfield is not running at {URL}. Start it with `python app.py` (or open the desktop app), "
                      "or set OH_URL.") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise OhError("The app sent an answer that is not JSON. Is OH_URL the Open Higgsfield app?") from None


def upload(path: str) -> str:
    """Put a local picture or video into the library and return its link."""
    file = Path(path).expanduser()
    if not file.is_file():
        raise OhError(f"File not found: {path}")
    return call("POST", "/studio/api/uploads", form=(file.name, file.read_bytes(),
                                                      mimetypes.guess_type(file.name)[0] or "application/octet-stream"))["url"]


def download(url: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / Path(urllib.parse.urlparse(url).path).name
    try:
        with urllib.request.urlopen(ORIGIN + url if url.startswith("/") else url, timeout=300) as response:
            target.write_bytes(response.read())
    except (urllib.error.URLError, OSError):
        raise OhError("Could not download the result. It is saved in your library.") from None
    return target


# ── the things you can do ────────────────────────────────────────────────────────────────
def list_models(kind: str = "video", search: str = "", limit: int = 40) -> list[dict]:
    words = search.lower().split()
    rows = []
    for model in call("GET", "/studio/api/catalog?kind=" + urllib.parse.quote(kind))["models"]:
        for host in model.get("providers") or []:
            text = f"{model.get('creator', '')} {model.get('label', '')} {host['slug']}".lower()
            if all(w in text for w in words):
                rows.append({"model": host["slug"], "name": model.get("label"), "by": model.get("creator"),
                             "modes": host.get("modes"), "price": host.get("price"), "_cost": host.get("price_value"), "durations": host.get("durations"),
                             "resolutions": host.get("resolutions") or None, "aspect_ratios": host.get("ratios")})
    rows.sort(key=lambda r: (r["_cost"] is None, r["_cost"] or 0, r["model"]))      # cheapest first
    return [{k: v for k, v in r.items() if k != "_cost"} for r in rows[:max(1, limit)]]


def _default_model(kind: str) -> str:
    rows = list_models(kind, limit=1)
    if not rows:
        raise OhError("No models found. Add your API key in Settings first.")
    return rows[0]["model"]


def quote_video(body: dict) -> float | None:
    query = {"kind": "video", "model": body["model"], "aspect_ratio": body.get("aspect_ratio"),
             "duration_secs": body.get("duration_secs"), "resolution": body.get("resolution")}
    quote = call("GET", "/studio/api/estimate?" + urllib.parse.urlencode({k: v for k, v in query.items() if v}), timeout=30)
    return quote.get("max_total") or quote.get("total") if quote.get("available") else None


def make_images(prompt: str, model: str = "", aspect_ratio: str = "", resolution: str = "", n: int = 1,
                refs: list = (), out: str = ".") -> list[dict]:
    body = {"model": model or _default_model("image"), "prompt": prompt, "n": max(1, min(int(n), 10))}
    if aspect_ratio:
        body["aspect_ratio"] = aspect_ratio
    if resolution:
        body["resolution"] = resolution
    if refs:
        body["input_references"] = [{"type": "image_url", "image_url": {"url": upload(r)}} for r in refs]
    made = call("POST", "/studio/api/generate/image", body)["data"]
    return [{"url": ORIGIN + item["url"], "file": str(download(item["url"], Path(out).expanduser()))} for item in made]


def start_video(prompt: str, model: str = "", duration: float = 0, aspect_ratio: str = "", resolution: str = "",
                image: str = "", confirm=None) -> dict:
    """Quote the video, refuse it above OH_MAX_COST_USD, let `confirm(model, price)` say no, then start it."""
    body = {"model": model or _default_model("video"), "prompt": prompt}
    for field, value in (("duration_secs", duration), ("aspect_ratio", aspect_ratio), ("resolution", resolution)):
        if value:
            body[field] = value
    price = quote_video(body)
    if price is not None and price > MAX_COST:
        raise OhError(f"This video is quoted at up to ${price:.2f}, above your limit of ${MAX_COST:.2f}. "
                      "Raise OH_MAX_COST_USD to allow it, or pick a cheaper model.")
    if confirm and not confirm(body["model"], price):
        raise OhError("Cancelled. Nothing was charged.")
    if image:
        body["start_image_url"] = upload(image)
    job = call("POST", "/studio/api/generate/video", body)
    return {"id": job["id"], "model": body["model"], "price": price}


def video_status(job_id: str, out: str = ".") -> dict:
    status = call("GET", "/studio/api/generate/video/" + urllib.parse.quote(job_id, safe=""))
    if status.get("status") == "completed":
        files = [str(download(item["url"], Path(out).expanduser())) for item in status.get("data") or []]
        return {"id": job_id, "status": "completed", "files": files,
                "urls": [ORIGIN + item["url"] for item in status.get("data") or []]}
    if status.get("status") == "failed":
        return {"id": job_id, "status": "failed", "error": status.get("error") or "Generation failed."}
    return {"id": job_id, "status": "running"}


def wait_video(job_id: str, out: str = ".", timeout: float = WAIT_SECS) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        status = video_status(job_id, out)
        if status["status"] != "running" or time.monotonic() >= deadline:
            return status
        time.sleep(POLL_SECS)


def history(limit: int = 10, tool: str = "") -> list[dict]:
    items = call("GET", "/studio/api/history?" + urllib.parse.urlencode({"limit": max(1, min(limit, 50)), "tool": tool}))["items"]
    return [{"model": i["model"], "prompt": i["prompt"], "kind": i["mode"], "running": i["running"], "error": i["error"],
             "files": [ORIGIN + u for u in i["media_urls"]], "id": i["video_id"], "when": i["ts"]} for i in items]


# ── command line ─────────────────────────────────────────────────────────────────────────
def show(value, as_json: bool) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False) if as_json else value)


def cmd_models(a) -> None:
    rows = list_models(a.kind, a.search, a.limit)
    if a.json:
        return show(rows, True)
    for r in rows:
        print(f"{r['model']:<52} {r['price'] or '':<22} {', '.join(r['modes'] or [])}")
    print(f"\n{len(rows)} shown. Use a model name with --model.", file=sys.stderr)


def cmd_image(a) -> None:
    made = make_images(a.prompt, a.model, a.aspect_ratio, a.resolution, a.n, a.ref or [], a.out)
    show(made if a.json else "\n".join(m["file"] for m in made), a.json)


def cmd_video(a) -> None:
    if a.prompt == "status":
        if not a.rest:
            raise OhError("Usage: oh video status <id>")
        return show(video_status(a.rest[0], a.out), a.json)
    def ask(model: str, price) -> bool:
        if a.yes or a.json or not sys.stdin.isatty():
            return True
        what = f"up to ${price:.2f}" if price is not None else "an unquoted price"
        return input(f"Make this video with {model} for {what}? [y/N] ").strip().lower() in ("y", "yes")

    job = start_video(a.prompt, a.model, a.duration, a.aspect_ratio, a.resolution, a.image or "", ask)
    price = f"${job['price']:.2f}" if job["price"] is not None else "price not quoted"
    print(f"Started {job['id']} ({job['model']}, {price}).", file=sys.stderr)
    if a.no_wait:
        return show(job, a.json)
    status = wait_video(job["id"], a.out, a.timeout)
    if status["status"] == "running":
        print(f"Still running. Check later with: python oh.py video status {job['id']}", file=sys.stderr)
        show(status, a.json)
        sys.exit(3)
    if status["status"] == "failed":
        raise OhError(status["error"])
    show(status if a.json else "\n".join(status["files"]), a.json)


def cmd_history(a) -> None:
    rows = history(a.limit, a.tool)
    if a.json:
        return show(rows, True)
    for r in rows:
        state = "running" if r["running"] else ("failed: " + r["error"] if r["error"] else (r["files"][0] if r["files"] else "-"))
        print(f"{r['model'] or '':<40} {(r['prompt'] or '')[:40]:<42} {state}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="oh", description="Open Higgsfield from the terminal. See the top of oh.py for settings.")
    sub = p.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print JSON, for scripts and agents")
    common.add_argument("--out", default=".", help="folder to save results in (default: here)")

    m = sub.add_parser("models", parents=[common], help="list models and their prices")
    m.add_argument("--kind", choices=["image", "video"], default="video")
    m.add_argument("--search", default="", help="words that must appear in the name")
    m.add_argument("--limit", type=int, default=40)
    m.set_defaults(run=cmd_models)

    i = sub.add_parser("image", parents=[common], help="make pictures")
    i.add_argument("prompt")
    i.add_argument("--model", default="", help="a name from `oh models --kind image` (default: the cheapest)")
    i.add_argument("--aspect-ratio", default="")
    i.add_argument("--resolution", default="")
    i.add_argument("-n", type=int, default=1, help="how many (1-10)")
    i.add_argument("--ref", action="append", help="a reference picture (repeat for more)")
    i.set_defaults(run=cmd_image)

    v = sub.add_parser("video", parents=[common], help="make a video, or `video status <id>`")
    v.add_argument("prompt", help="what to make, or the word status")
    v.add_argument("rest", nargs="*", help="the job id after status")
    v.add_argument("--model", default="", help="a name from `oh models` (default: the cheapest)")
    v.add_argument("--duration", type=float, default=0, help="seconds")
    v.add_argument("--aspect-ratio", default="")
    v.add_argument("--resolution", default="")
    v.add_argument("--image", help="a start picture (image to video)")
    v.add_argument("--no-wait", action="store_true", help="print the job id and stop")
    v.add_argument("--timeout", type=float, default=WAIT_SECS, help="seconds to wait for the result")
    v.add_argument("-y", "--yes", action="store_true", help="do not ask before starting")
    v.set_defaults(run=cmd_video)

    h = sub.add_parser("history", parents=[common], help="your latest creations")
    h.add_argument("--limit", type=int, default=10)
    h.add_argument("--tool", default="", help="only one tool, for example clipping or lip_sync")
    h.set_defaults(run=cmd_history)

    sub.add_parser("mcp", help="run an MCP server on stdin and stdout").set_defaults(run=None)
    return p


# ── MCP server ───────────────────────────────────────────────────────────────────────────
TOOLS = [
    {"name": "generate_image", "description": "Make one or more pictures with Open Higgsfield (text to image, or edit with reference "
     "pictures). Costs money on the user's API key. Saves files and returns their paths.",
     "inputSchema": {"type": "object", "required": ["prompt"], "properties": {
         "prompt": {"type": "string"},
         "model": {"type": "string", "description": "A name from list_models(kind=image). Default: the cheapest."},
         "aspect_ratio": {"type": "string", "description": "For example 1:1, 16:9, 9:16"},
         "resolution": {"type": "string"},
         "n": {"type": "integer", "minimum": 1, "maximum": 4, "default": 1},
         "reference_images": {"type": "array", "items": {"type": "string"}, "description": "Paths of local pictures to edit or use as references"},
         "save_dir": {"type": "string", "description": "Folder for the files (default: the server's folder)"}}}},
    {"name": "generate_video", "description": "Make a video with Open Higgsfield (text to video, or image to video with start_image). "
     "Costs money on the user's API key; refused above OH_MAX_COST_USD. Waits up to wait_secs; if it is not ready the job "
     "id is returned and check_video collects it later.",
     "inputSchema": {"type": "object", "required": ["prompt"], "properties": {
         "prompt": {"type": "string"},
         "model": {"type": "string", "description": "A name from list_models(kind=video). Default: the cheapest."},
         "duration": {"type": "number", "description": "Seconds"},
         "aspect_ratio": {"type": "string"}, "resolution": {"type": "string"},
         "start_image": {"type": "string", "description": "Path of a local picture to animate"},
         "wait_secs": {"type": "number", "default": 50},
         "save_dir": {"type": "string"}}}},
    {"name": "check_video", "description": "Collect a video started by generate_video that was not ready yet.",
     "inputSchema": {"type": "object", "required": ["id"], "properties": {"id": {"type": "string"}, "save_dir": {"type": "string"}}}},
    {"name": "list_models", "description": "Models you can use, with prices, durations and resolutions.",
     "inputSchema": {"type": "object", "properties": {
         "kind": {"type": "string", "enum": ["image", "video"], "default": "video"},
         "search": {"type": "string", "description": "Words in the model name, for example kling"},
         "limit": {"type": "integer", "default": 20}}}},
    {"name": "recent_creations", "description": "The user's latest creations in their Open Higgsfield library.",
     "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer", "default": 10}}}},
]


def run_tool(name: str, a: dict) -> list[dict]:
    """The reply content of one tool call (MCP content blocks)."""
    def text(value) -> list[dict]:
        return [{"type": "text", "text": value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False)}]

    out = a.get("save_dir") or "."
    if name == "generate_image":
        made = make_images(a["prompt"], a.get("model", ""), a.get("aspect_ratio", ""), a.get("resolution", ""),
                           min(int(a.get("n") or 1), 4), a.get("reference_images") or [], out)
        blocks = []
        for m in made:
            data = Path(m["file"]).read_bytes()
            blocks.append({"type": "image", "data": base64.b64encode(data).decode(),
                           "mimeType": mimetypes.guess_type(m["file"])[0] or "image/png"})
        return blocks + text("Saved:\n" + "\n".join(m["file"] for m in made))
    if name == "generate_video":
        job = start_video(a["prompt"], a.get("model", ""), float(a.get("duration") or 0), a.get("aspect_ratio", ""),
                          a.get("resolution", ""), a.get("start_image", ""))
        return text(wait_video(job["id"], out, float(a.get("wait_secs") or 50)) | {"price_usd": job["price"]})
    if name == "check_video":
        return text(video_status(a["id"], out))
    if name == "list_models":
        return text(list_models(a.get("kind") or "video", a.get("search") or "", int(a.get("limit") or 20)))
    if name == "recent_creations":
        return text(history(int(a.get("limit") or 10)))
    raise OhError(f"Unknown tool: {name}")


def serve_mcp() -> None:
    """Newline-delimited JSON-RPC on stdin and stdout (the MCP stdio transport). Logs go to stderr."""
    def send(message: dict) -> None:
        sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue
        method, ident = request.get("method"), request.get("id")
        if ident is None:                       # a notification: no answer
            continue
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": ident, "result": {
                "protocolVersion": (request.get("params") or {}).get("protocolVersion") or "2024-11-05",
                "capabilities": {"tools": {}}, "serverInfo": {"name": "open-higgsfield", "version": "1.0.0"}}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            params = request.get("params") or {}
            try:
                result = {"content": run_tool(params.get("name", ""), params.get("arguments") or {})}
            except OhError as exc:
                result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
            except (KeyError, ValueError, TypeError) as exc:
                result = {"content": [{"type": "text", "text": f"Bad arguments: {exc}"}], "isError": True}
            send({"jsonrpc": "2.0", "id": ident, "result": result})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": ident, "result": {}})
        else:
            send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Method not found: {method}"}})


def main() -> None:
    args = build_parser().parse_args()
    if args.command == "mcp":
        return serve_mcp()
    try:
        args.run(args)
    except OhError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

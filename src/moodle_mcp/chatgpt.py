"""ChatGPT-oriented extensions for Moodle MCP (read-only operations)."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import mimetypes
import os
import time
from urllib.parse import quote

import httpx
from mcp.types import BlobResourceContents, CallToolResult, EmbeddedResource, TextContent, ToolAnnotations

from .client import MoodleError as ExportError
from .client import validated_file_url as _validated_url
from .server import m, mcp

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

MAX_BYTES = min(8 * 1024 * 1024, max(1, int(os.getenv("MOODLE_EXPORT_MAX_BYTES", 4 * 1024 * 1024))))
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True, idempotentHint=True)


def _fetch_file(client, fileurl: str):
    url, params, name = _validated_url(fileurl, client.url)
    params.append(("token", client.token))
    data = bytearray()
    deadline = time.monotonic() + 22
    try:
        with client.http.stream("GET", url, params=params, follow_redirects=False,
                                timeout=httpx.Timeout(12.0, connect=5.0)) as response:
            if 300 <= response.status_code < 400:
                raise ExportError("Redirect blocked to protect the Moodle token.")
            if response.status_code != 200:
                raise ExportError(f"Moodle file request failed (HTTP {response.status_code}).")
            try:
                advertised = int(response.headers.get("content-length", "0"))
            except ValueError:
                advertised = 0
            if advertised > MAX_BYTES:
                raise ExportError(f"File exceeds {MAX_BYTES}-byte export limit.")
            ctype = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            for chunk in response.iter_bytes(chunk_size=64 * 1024):
                if time.monotonic() > deadline:
                    raise ExportError("File transfer exceeded time budget.")
                if len(data) + len(chunk) > MAX_BYTES:
                    raise ExportError(f"File exceeds {MAX_BYTES}-byte export limit.")
                data.extend(chunk)
    except httpx.TimeoutException:
        raise ExportError("Moodle file request timed out.") from None
    except httpx.HTTPError:
        raise ExportError("Moodle file request failed.") from None
    if ctype == "application/json":
        try:
            result = json.loads(data)
            if isinstance(result, dict) and any(k in result for k in ("exception", "errorcode", "error")):
                raise ExportError("Moodle denied the file request or returned an API error.")
        except (UnicodeError, ValueError):
            pass
    guessed = mimetypes.guess_type(name)[0]
    if ctype in {"text/html", "application/xhtml+xml"} and guessed not in {"text/html", "application/xhtml+xml"}:
        raise ExportError("Moodle returned HTML rather than the requested file.")
    return bytes(data), guessed or ctype or "application/octet-stream", name


@mcp.tool(annotations=READ_ONLY, structured_output=False)
def moodle_export_file(fileurl: str) -> CallToolResult:
    """Return original file as an embedded binary resource. Native attachment support depends on the client.
    Use a fileurl from a Moodle resource tool; fall back to moodle_file_text if unsupported."""
    try:
        data, mime, name = _fetch_file(m(), fileurl)
    except ExportError as e:
        return CallToolResult(content=[TextContent(type="text", text=str(e))], isError=True)
    except Exception:
        return CallToolResult(content=[TextContent(type="text", text="File export failed.")], isError=True)
    sha = hashlib.sha256(data).hexdigest()
    uri = f"moodle-export://file/{sha}/{quote(name, safe='')}"
    meta = {"file_name": name, "mime_type": mime, "bytes": len(data), "sha256": sha,
            "delivery_mode": "embedded_resource"}
    return CallToolResult(content=[
        TextContent(type="text", text=json.dumps(meta, ensure_ascii=False)),
        EmbeddedResource(type="resource", resource=BlobResourceContents(
            uri=uri, mimeType=mime, blob=base64.b64encode(data).decode("ascii")))
    ])


@mcp.tool(annotations=READ_ONLY)
def moodle_courses_compact(course_code: str = "") -> list[dict]:
    """List all enrolled courses or filter by EdUHK course code, e.g. INT4089. Includes past and future sections."""
    client = m()
    raw = client.call("core_enrol_get_users_courses", userid=client.me["userid"])
    if course_code.strip():
        code = "".join(course_code.upper().split())
        raw = [c for c in raw if code in "".join(f"{c.get('shortname')} {c.get('fullname')}".upper().split())]
    return [{"id": c["id"], "shortname": c.get("shortname"), "fullname": c.get("fullname")} for c in raw]


@mcp.tool(annotations=READ_ONLY)
def moodle_find_course_files(course_id: int, query: str = "", limit: int = 50) -> dict:
    """Search visible files in one course by activity or filename, without scanning all courses."""
    limit = max(1, min(100, limit))
    q = query.casefold()
    hits = []
    for section in m().course_contents(course_id, include_descriptions=False):
        for module in section.get("modules", []):
            for f in module.get("files", []):
                if q in f"{module.get('name') or ''} {f.get('filename') or ''}".casefold():
                    hits.append({"cmid": module["cmid"], "activity": module.get("name"),
                                 "filename": f.get("filename"), "fileurl": f.get("fileurl"), "size": f.get("size")})
    return {"total": len(hits), "files": hits[:limit], "truncated": len(hits) > limit}


def main():
    mcp.run()


if __name__ == "__main__":
    main()

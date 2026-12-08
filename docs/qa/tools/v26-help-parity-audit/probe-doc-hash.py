#!/usr/bin/env python3
"""Reproduce the documents-binary-v26 download failure at the HTTP layer.

The browser reports DOCUMENT_CONTENT_HASH_MISSING while the server answers the
content GET with 200, so the disagreement is in the header the client reads.
This script drives the *same* stack the local preview serves - the preview
runtime, the real WSGI lifecycle app and the PreviewApplication wrapper - and
prints every response header of GET /api/projects/{id}/documents/{doc}/content/1
plus the hash the version rows carry.

It writes only to its own throwaway SQLite file under .preview/, never to a
production database.

Run from the repository root:
    py -3 docs/qa/tools/v26-help-parity-audit/probe-doc-hash.py
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402
from construction_pm.preview.server import PreviewApplication  # noqa: E402
from construction_pm.preview.storage import (  # noqa: E402
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
)


def call(
    app,
    method: str,
    path: str,
    *,
    body: bytes = b"",
    cookie: str = "",
    headers: dict[str, str] | None = None,
):
    environ = {
        "REQUEST_METHOD": method.upper(),
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "SERVER_NAME": "127.0.0.1",
        "SERVER_PORT": "4174",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(body),
        "CONTENT_LENGTH": str(len(body)),
        "HTTP_HOST": "127.0.0.1:4174",
    }
    if cookie:
        environ["HTTP_COOKIE"] = cookie
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    captured: list = []
    chunks = list(app(environ, lambda status, resp_headers: captured.append((status, resp_headers))))
    status, resp_headers = captured[0]
    return int(status.split(" ", 1)[0]), dict(resp_headers), b"".join(chunks), status


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="cubi-doc-hash-probe-"))
    runtime = open_preview_runtime(tmp / "probe.sqlite3", web_root=ROOT / "apps" / "web", reset=True)
    app = PreviewApplication(runtime, require_web_build=False)
    session = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    cookie = f"cp_session={session.session_id}"
    tenant = PREVIEW_TENANT_ID

    rows = [r for r in runtime.store.project_rows() if str(r.get("tenant_id")) == tenant]
    row = rows[0]
    project_id = str(row.get("project_id"))
    revision = str(row.get("revision", row.get("project_revision", 0)))
    context = {
        "X-Tenant-Id": tenant,
        "X-Project-Id": project_id,
        "X-Project-Revision": revision,
    }
    print(f"project: {project_id} revision {revision} (of {len(rows)} preview projects)")

    doc_id = "DOC-PROBE-HASH-1"
    payload = b"CUBI documents-binary probe payload\n"
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    create = {
        "document_id": doc_id,
        "resource_type": "drawing",
        "title": "Hash probe",
        "status": "draft",
        "storage_ref": f"object://documents/{doc_id}/probe",
        "content_hash": digest,
        "linked_entity_refs": [],
        "idempotency_key": f"create-{doc_id}",
    }
    status, headers, body, _ = call(
        app, "POST", f"/api/projects/{project_id}/documents",
        body=json.dumps(create).encode(), cookie=cookie,
        headers={**context, "Content-Type": "application/json"},
    )
    print(f"create documents: {status} {body[:200].decode(errors='replace')}")

    payload = b"CUBI documents-binary probe payload\n"
    status, headers, body, _ = call(
        app, "POST", f"/api/projects/{project_id}/documents/{doc_id}/content",
        body=payload, cookie=cookie,
        headers={
            **context,
            "Content-Type": "text/plain",
            "X-File-Name": "probe.txt",
            "Idempotency-Key": "upload-probe-1",
        },
    )
    print(f"upload content: {status} {body[:300].decode(errors='replace')}")
    if status in {200, 201}:
        created = json.loads(body)
        print(f"  stored content_hash: {created.get('content', {}).get('content_hash')!r}")

    status, headers, body, _ = call(
        app, "GET", f"/api/projects/{project_id}/documents/{doc_id}/content/1",
        cookie=cookie, headers=context,
    )
    print(f"GET content/1: {status} ({len(body)} bytes)")
    for key, value in sorted(headers.items()):
        if key.lower().startswith(("x-", "content-")):
            print(f"  {key}: {value!r}")
    print(f"  literal 'X-Content-SHA256' lookup: {headers.get('X-Content-SHA256')!r}")
    lowered = {k.lower(): v for k, v in headers.items()}
    print(f"  lowered lookup: {lowered.get('x-content-sha256')!r}")

    status, headers, body, _ = call(
        app, "GET", f"/api/projects/{project_id}/documents/{doc_id}/content/versions",
        cookie=cookie, headers=context,
    )
    print(f"GET versions: {status} {body[:400].decode(errors='replace')}")

    runtime.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

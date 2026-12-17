# -*- coding: utf-8 -*-
"""Copy the row-58/59 evidence set into the repository and write a digest manifest.

Reads the citation list out of the committed document rather than a hand-kept inventory: every `` `name.ext` ``
artifact cited between row 58's heading and the end of the file, plus the six instruments that produced them. The
manifest records size and sha256 for each, so a reader of the PR can check a file against the row's own numbers.

Secret scan runs over the same set before anything is copied; a value-shaped hit aborts the copy.

Usage: py stage-evidence-line4.py [--apply]
"""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time

LANE = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59"
BASE = r"C:/Users/SAAM FF/cubi-probe-evidence"
DOC = os.path.join(LANE, "docs", "deploy", "PRODUCTION_VERCEL.md")
DEST = os.path.join(LANE, "docs", "deploy", "evidence", "line4", "2026-12-17")
ROW_START = "## 2026-12-16 20:15Z"
INSTRUMENTS = ["merge-2515.py", "landing-proof-2515.py", "post-landing-witness-2515.py",
               "row59-host-census-probe.py", "append-row59.py", "pr-body-bytecheck-2515.py",
               "poll-ci-2515.py", "doc-row-exactness-build-59-1797522415.json"]
SECRET = re.compile(r"(set-cookie\s*:|authorization\s*:|bearer\s+[A-Za-z0-9._\-]{8,}|ghp_[A-Za-z0-9]{20,}|"
                    r"github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|sk-[A-Za-z0-9]{16,}|-----BEGIN|"
                    r"access_token\s*[:=]\s*[\"'][A-Za-z0-9._\-]{8,}|refresh_token\s*[:=]\s*[\"']|"
                    r"client_secret\s*[:=]\s*[\"'])", re.I)

text = io.open(DOC, encoding="utf-8").read()
tail = text[text.index(ROW_START):]
cited = sorted(set(re.findall(r"`([A-Za-z0-9._\-]+\.(?:json|log|txt|py))`", tail)))
names = [c for c in cited if os.path.exists(os.path.join(BASE, c))]
missing = [c for c in cited if c not in names]
names += [i for i in INSTRUMENTS if os.path.exists(os.path.join(BASE, i)) and i not in names]
print("cited", len(cited), "staged", len(names), "missing", missing)

entries, hits = [], []
for n in names:
    p = os.path.join(BASE, n)
    b = open(p, "rb").read()
    for m in SECRET.finditer(b.decode("utf-8", "replace")):
        hits.append((n, m.group(0)[:40]))
    # Git normalises CRLF to LF for these paths on this host (core.autocrlf=true), so the digest a reader can
    # reproduce from `git show HEAD:<path>` is the one over the normalised bytes. Both are recorded.
    nb = b.replace(b"\r\n", b"\n")
    entries.append({"name": n, "bytes": len(nb), "sha256": hashlib.sha256(nb).hexdigest(),
                    "raw_bytes": len(b), "raw_sha256": hashlib.sha256(b).hexdigest(),
                    "normalised": nb != b})
print("normalised_files", [e["name"] for e in entries if e["normalised"]])
print("secret_hits", hits)
if hits or missing:
    raise SystemExit("refusing to stage: %d secret hits, %d cited-but-absent" % (len(hits), len(missing)))

manifest = {"instrument": "stage-evidence-line4", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "digest_basis": "`bytes`/`sha256` are over the bytes git stores (CRLF normalised to LF), so they "
                            "reproduce from `git show HEAD:docs/deploy/evidence/line4/2026-12-17/<name>` on any "
                            "platform; `raw_bytes`/`raw_sha256` are the authoring copy on the line-4 host and "
                            "differ only for entries marked `normalised`. The document blob pin is a git blob id, "
                            "so it is CRLF-independent.",
            "row_window": ROW_START, "document_blob_at_staging": hashlib.sha1(
                b"blob %d\x00" % len(text.encode("utf-8")) + text.encode("utf-8")).hexdigest(),
            "cited_in_rows_58_59": cited, "staged": entries, "staged_bytes": sum(e["bytes"] for e in entries),
            "note": "every artifact the two rows quote, plus the instruments that wrote them; digests let a "
                    "reader bind a published number to a file"}
if "--apply" in sys.argv:
    os.makedirs(DEST, exist_ok=True)
    for e in entries:
        shutil.copyfile(os.path.join(BASE, e["name"]), os.path.join(DEST, e["name"]))
    with io.open(os.path.join(DEST, "MANIFEST.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(manifest, ensure_ascii=False, indent=1))
    print("WROTE", os.path.join(DEST, "MANIFEST.json"), manifest["staged_bytes"], "bytes staged")
else:
    print(json.dumps(manifest, ensure_ascii=True)[:900])

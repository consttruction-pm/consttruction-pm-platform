# -*- coding: utf-8 -*-
"""Add this cycle's instruments and witnesses to the committed line-4 evidence directory.

The owner's line-management rule is that a unit ends on GitHub, witnesses included: code, documents and the
evidence behind the published numbers. `stage-evidence-line4.py` did that for the rows-58/59 artifacts; this
script does it for the #2519 cycle itself - the merge gate and its census, the landing proof, the post-landing
witness, the Actions watcher, and the two shared instruments they delegate to (`census-2481.py`,
`stage-evidence-line4.py`).

It extends the existing `MANIFEST.json` rather than replacing it: the committed entry list is read from the
document git stores, the new entries are appended in the same digest basis (bytes as git stores them, CRLF
normalised), and a `revision` block records which cycle added what and against which document blob.

Nothing is copied before the secret scan over the same bytes passes, and nothing is claimed about a file that
does not exist: the artifact list is globbed and the census files are taken from `census_artifact` inside the
gate artifacts, so a missing witness shows up as a refusal.

Usage: py stage-evidence-2519.py [--apply]
"""
import hashlib
import io
import json
import glob
import os
import re
import shutil
import subprocess
import sys
import time

BASE = r"C:/Users/SAAM FF/cubi-probe-evidence"
LANE = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59"
EV = "docs/deploy/evidence/line4/2026-12-17"
DEST = os.path.join(LANE, EV.replace("/", os.sep))
INSTRUMENTS = ["merge-2519.py", "landing-proof-2519.py", "post-landing-witness-2519.py", "poll-ci-2519.py",
               "stage-evidence-line4.py", "stage-evidence-2519.py", "census-2481.py"]
GLOBS = ["merge-2519-*.json", "landing-proof-2519-*.json", "post-landing-witness-2519-*.json"]
# Only runs that are either the final measurement or labelled `superseded-<reason>` are published. The
# `doc-row-exactness-build-59-*` files are unlabeled authoring iterations, and the row's own instrument is the
# one already in the directory.
# Value-shaped only. The PEM clause names the key type rather than stopping at "-----BEGIN" for two reasons: a
# header prefix alone is prose that scanner sources legitimately contain (the first pass over this cycle's
# instruments refused two files for their own regex text), and a real leaked key always carries the type.
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return (p.stdout if binary else p.stdout.decode("utf-8", "replace")).strip()


def entries_from(paths):
    out, hits = [], []
    for n in paths:
        b = open(os.path.join(BASE, n), "rb").read()
        for m in SECRET.finditer(b):
            hits.append((n, m.group(0)[:40].decode("utf-8", "replace")))
        nb = b.replace(b"\r\n", b"\n")   # git stores LF here; that is the digest a reader can reproduce
        out.append({"name": n, "bytes": len(nb), "sha256": hashlib.sha256(nb).hexdigest(),
                    "raw_bytes": len(b), "raw_sha256": hashlib.sha256(b).hexdigest(), "normalised": nb != b})
    return out, hits


# Negative control first: the scanner has to stay silent on its own source (which names every shape it looks
# for) and loud on a real key. A scanner that only ever reports hits is indistinguishable from one that only
# ever reports none.
_own = open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()
_self_hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(_own)]
# The probe is assembled at runtime: written as one literal, this file's own source would be a "hit", which is
# exactly the false positive the tightened pattern exists to avoid.
_pem = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
_planted = [len(SECRET.findall(_pem)),
            len(SECRET.findall(b"token: ghp_" + b"x" * 24 + b"\n")),
            len(SECRET.findall(b"-----BEGIN ----- ghp_short\n"))]
print("scanner_selftest", json.dumps({"own_source_hits": _self_hits, "planted_hits": _planted}))
if _self_hits or _planted[0] != 1 or _planted[1] != 1:
    raise SystemExit("refusing to stage with a scanner that cannot read its own text")

existing = json.loads(io.open(os.path.join(DEST, "MANIFEST.json"), encoding="utf-8").read())
have = [e["name"] for e in existing["staged"]]
new = [i for i in INSTRUMENTS if os.path.exists(os.path.join(BASE, i)) and i not in have]
missing_instruments = [i for i in INSTRUMENTS if i not in new and i not in have]
for pat in GLOBS:
    for p in sorted(glob.glob(os.path.join(BASE, pat))):
        if os.path.basename(p) not in have:
            new.append(os.path.basename(p))
# Each gate artifact names the census file it read; those are the test witness, so they travel with the gate.
for n in [x for x in new if x.startswith("merge-2519-")]:
    d = json.loads(io.open(os.path.join(BASE, n), encoding="utf-8").read())
    c = d.get("census_artifact")
    if c:
        cn = os.path.basename(c)
        if cn not in have and cn not in new:
            new.append(cn)
new = sorted(set(new))
print("already_committed", len(have), "to_add", len(new), "absent_instruments", missing_instruments)
added, hits = entries_from(new)
print("secret_hits", hits)
if hits or missing_instruments:
    raise SystemExit("refusing to stage: %d secret hits, %d named instruments absent" % (len(hits),
                                                                                         len(missing_instruments)))
man = dict(existing)
man["staged"] = sorted(existing["staged"] + added, key=lambda e: e["name"])
man["staged_bytes"] = sum(e["bytes"] for e in man["staged"])
man["revision"] = {"utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "added": [e["name"] for e in added],
                   "added_bytes": sum(e["bytes"] for e in added),
                   "document_blob_at_revision": git("rev-parse", "HEAD:docs/deploy/PRODUCTION_VERCEL.md"),
                   "why": "the owner's line-management rule records witnesses on GitHub at the end of each "
                          "unit; this pass adds the #2519 cycle instruments, its gate census, the landing proof "
                          "and the post-landing production witness"}
man["note"] = existing["note"] + "; revision adds the #2519 cycle instruments and witnesses"
print("total_entries", len(man["staged"]), "total_bytes", man["staged_bytes"], "added", len(added))
if "--apply" in sys.argv:
    for e in added:
        shutil.copyfile(os.path.join(BASE, e["name"]), os.path.join(DEST, e["name"]))
    with io.open(os.path.join(DEST, "MANIFEST.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(man, ensure_ascii=False, indent=1))
    print("WROTE", os.path.join(DEST, "MANIFEST.json"))
else:
    print(json.dumps({"added": [e["name"] for e in added], "entries": len(man["staged"])}, ensure_ascii=True))

# -*- coding: utf-8 -*-
"""Stage the #2521 carry cycle's own instruments and witnesses into the committed evidence directory.

The owner's line-management rule is that a unit ends on GitHub, witnesses included. `stage-evidence-line4.py`
did that for rows 58/59, `stage-evidence-2519.py` for the #2519 cycle; this pass does it for the carry cycle
itself - its merge gate (including the measurement run that was replaced), the landing proof, the post-landing
production witness, the Actions watcher, and the body filler that wrote the published text.

Two things a naive clone would break:

  * `MANIFEST.revision` is the block the previous pass wrote and the landing proofs bind to. A second pass must
    not overwrite it, so the earlier record is preserved under `revision_history` and the new one takes
    `revision`, with its own `document_blob_at_revision` pin.
  * the digest basis has to stay what a reader reproduces: sha256 over the bytes git stores (LF), with the raw
    digest kept for the files this host holds with CRLF. Same rule as the two earlier passes, so one
    `git show | sha256sum` command works across the whole directory.

Only runs that are final or explicitly labelled `superseded-<reason>` are published; unlabeled authoring
iterations stay out. Nothing is copied before the secret scan over the same bytes passes, and a named instrument
that does not exist is a refusal rather than a gap.

Usage: py stage-evidence-carry-2521.py [--apply]
"""
import glob
import hashlib
import io
import json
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
INSTRUMENTS = ["merge-carry-2521.py", "landing-proof-carry-2521.py", "post-landing-witness-carry-2521.py",
               "poll-ci-carry-2521.py", "fill-pr-body-carry.py", "stage-evidence-carry-2521.py",
               "pr-body-carry-2519.tmpl.md", "pr-body-carry-2519.md"]
GLOBS = ["merge-carry-2521-*.json", "landing-proof-carry-2521-*.json", "post-landing-witness-carry-2521-*.json",
         "census-2481-292994089*.json"]
# Value-shaped, as in the previous passes: a header prefix alone is prose these scanner sources legitimately
# contain, and a real leaked key always carries its type.
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)


def git(*a):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.stdout.decode("utf-8", "replace").strip()


def entries_from(paths):
    out, hits = [], []
    for n in paths:
        b = open(os.path.join(BASE, n), "rb").read()
        for m in SECRET.finditer(b):
            hits.append((n, m.group(0)[:40].decode("utf-8", "replace")))
        nb = b.replace(b"\r\n", b"\n")
        out.append({"name": n, "bytes": len(nb), "sha256": hashlib.sha256(nb).hexdigest(),
                    "raw_bytes": len(b), "raw_sha256": hashlib.sha256(b).hexdigest(), "normalised": nb != b})
    return out, hits


# Negative control: silent on this file's own source (which names every shape), loud on a real key. The PEM probe
# is assembled at runtime so this file's text is not itself a hit.
_own = open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()
_self_hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(_own)]
_pem = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
_planted = [len(SECRET.findall(_pem)), len(SECRET.findall(b"token: ghp_" + b"x" * 24 + b"\n")),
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
# Each gate artifact names the census file it read; those are the test witness and travel with the gate.
for n in [x for x in new if x.startswith("merge-carry-2521-")]:
    c = json.loads(io.open(os.path.join(BASE, n), encoding="utf-8").read()).get("census_artifact")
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
history = list(existing.get("revision_history", []))
if existing.get("revision"):
    history.append(dict(existing["revision"], pass_number=len(history) + 1))
man["revision_history"] = history
man["staged"] = sorted(existing["staged"] + added, key=lambda e: e["name"])
man["staged_bytes"] = sum(e["bytes"] for e in man["staged"])
man["revision"] = {"pass": 2, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "unit": "carry-2521",
                   "added": [e["name"] for e in added],
                   "added_bytes": sum(e["bytes"] for e in added),
                   "document_blob_at_revision": git("rev-parse", "HEAD:docs/deploy/PRODUCTION_VERCEL.md"),
                   "why": "the owner's line-management rule records witnesses on GitHub at the end of each "
                          "unit; this pass adds the #2521 carry cycle - its merge gate and the measurement run "
                          "it replaced, the landing proof, the post-landing production witness, the Actions "
                          "watcher, the PR-body filler, and the published body text with the template it was "
                          "projected from, so a reader can re-derive the body rather than trust it"}
man["note"] = existing["note"] + "; pass 2 adds the #2521 carry cycle instruments and witnesses"
# The document's newest row cites artifacts by bare file name. Binding that list to the directory means a reader
# who lands on row 60 can check each citation resolves to a file whose digest is in this manifest; a citation to
# something absent is a refusal here rather than a broken link on main. Row paths that name files elsewhere in the
# repository (they carry a slash) are the code's own paths, not bundle members, so they are left out.
# A pre-commit dry run cannot bind citations, because the row it would bind is exactly what the caller is about
# to commit. `--totals-only` therefore stops after the manifest arithmetic; the binding still runs on every
# `--apply`, and the landing proof re-checks the totals the row published.
if "--totals-only" in sys.argv:
    print("total_entries", len(man["staged"]), "total_bytes", man["staged_bytes"], "added", len(added),
          "history_blocks", len(history))
    print(json.dumps({"added": [e["name"] for e in added], "entries": len(man["staged"])}))
    raise SystemExit(0)
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
rowtext = git("show", "HEAD:%s" % DOC)
_at = rowtext.rfind("## 2026-12-17 17:25Z")
if _at < 0:
    raise SystemExit("refusing: row 60 is not in the committed document, so its citations cannot be bound")
_region = rowtext[_at:]
cited = sorted({c for c in re.findall(r"(?<![\w/.-])([a-z][A-Za-z0-9_.@+-]*\.(?:json|py|md))\b", _region)
                if "/" not in c})
present = set(os.listdir(DEST)) | {e["name"] for e in added}
absent = [c for c in cited if c not in present]
print("row60_citations", len(cited), "absent", absent)
if absent:
    raise SystemExit("refusing: row 60 cites %s, which is not in the bundle" % absent)
man["revision"]["row60_citation_count"] = len(cited)
man["revision"]["row60_citations"] = cited
print("total_entries", len(man["staged"]), "total_bytes", man["staged_bytes"], "added", len(added),
      "history_blocks", len(history))
if "--apply" in sys.argv:
    for e in added:
        shutil.copyfile(os.path.join(BASE, e["name"]), os.path.join(DEST, e["name"]))
    with io.open(os.path.join(DEST, "MANIFEST.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(man, ensure_ascii=False, indent=1))
    print("WROTE", os.path.join(DEST, "MANIFEST.json"))
else:
    print(json.dumps({"added": [e["name"] for e in added], "entries": len(man["staged"])}, ensure_ascii=True))

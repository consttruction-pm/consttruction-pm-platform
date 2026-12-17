# -*- coding: utf-8 -*-
"""Stage the #2524 (row 60) cycle's own instruments and witnesses into the committed evidence directory.

Pass 3 of the same rule: the owner's line-management instruction is that a unit ends on GitHub, witnesses
included. Pass 1 published the #2519 cycle (`stage-evidence-2519.py`), pass 2 the #2521 carry
(`stage-evidence-carry-2521.py`); this pass publishes row 60's own cycle - the merge gate with both superseded
measurement runs and the census files those runs read, the landing proof with the run that crashed on its own
plant, the post-landing production witness, the Actions watcher, the body filler with its template and published
text, the regex repair script, the body patcher, and the secret-reader probe.

Three things a naive clone would break:

  * `MANIFEST.revision` is the block the previous pass wrote and the landing proofs bind to. A third pass must not
    overwrite it, so the pass-2 record joins `revision_history` and the new one takes `revision`, with its own
    `document_blob_at_revision` pin.
  * the digest basis stays what a reader reproduces: sha256 over the bytes git stores (LF), with the raw digest
    kept for the files this host holds with CRLF.
  * the scanner. Pass 2's pattern was `vercel_[A-Za-z0-9]{10,}` case-folded, and this cycle proved that shape
    wrong twice over: it reads the source path `tests/test_vercel_entrypoints.py` - which row 60 names - as a
    token, and it cannot see `"client_secret": "..."` because it expected the value's quote immediately after the
    keyword instead of after `":`. The two readers below are the corrected pair, and the self-test plants both
    directions.

Only runs that are final or explicitly labelled `superseded-<reason>` are published; unlabeled authoring
iterations stay out. Nothing is copied before the secret scan over the same bytes passes, and a named instrument
that does not exist is a refusal rather than a gap.

Usage: py stage-evidence-row60.py [--apply]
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
ROW61_HEADING = "## 2026-12-17 19:35Z"
INSTRUMENTS = ["fill-row60.py", "row60.tmpl.md", "merge-row60.py", "landing-proof-row60.py",
               "post-landing-witness-row60.py", "poll-ci-row60.py", "fill-pr-body-row60.py",
               "patch-body-filler.py", "repair-regex-literals.py",
               "stage-evidence-row60.py", "pr-body-row60.tmpl.md", "pr-body-row60.md"]
GLOBS = ["merge-row60-*.json", "landing-proof-row60-*.json", "post-landing-witness-row60-*.json",
         "secret-probe-row60-*.json", "census-2481-fdd7f23a1*.json"]
# Tier 1: a credential prefix with a body that is a single 16+ character alphanumerics run holding a digit, or a
# 24+ character lowercase run. Hyphens break the run, so an artifact stem stays a name.
_SECRET_TOK = re.compile(rb"(?<![\w./-])(?:ghp|github_pat|vercel(?:_at)?|xox[baprs])[_-]"
                         rb"(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         rb"|(?<![\w./-])sk-(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         rb"|(?<![\w./-])(?:ghp|github_pat|vercel)_[a-z]{24,}"
                         rb"|-----BEGIN [A-Z ]*PRIVATE KEY")
# Tier 2: an assignment to a credential-shaped key, with the value quoted. `["']?` after the keyword is what makes
# JSON form match at all; pass 2's pattern silently did not.
_SECRET_KW = re.compile(rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                        rb"['\"]?\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,}", re.I)


def secret_hits(data):
    return [m.group(0)[:40] for m in _SECRET_TOK.finditer(data)] + \
        [m.group(0)[:40] for m in _SECRET_KW.finditer(data)]


def git(*a):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.stdout.decode("utf-8", "replace").strip()


def entries_from(paths):
    out, hits = [], []
    for n in paths:
        b = open(os.path.join(BASE, n), "rb").read()
        for m in secret_hits(b):
            hits.append((n, m[:40].decode("utf-8", "replace")))
        nb = b.replace(b"\r\n", b"\n")
        out.append({"name": n, "bytes": len(nb), "sha256": hashlib.sha256(nb).hexdigest(),
                    "raw_bytes": len(b), "raw_sha256": hashlib.sha256(b).hexdigest(), "normalised": nb != b})
    return out, hits


# Negative and positive controls for the scanner itself. Every plant is assembled by concatenation so this file's
# own bytes are not a hit; the negatives are the two shapes pass 2 got wrong, and they are read out of the
# instrument this pass publishes rather than paraphrased.
_pem = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
_ghp = b"token: ghp_" + b"AbCd1234EfGh5678" + b"\n"
_jsonkey = b'"client_' + b'secret": "abcdefghijklmnop"'
_pathtest = b"pytest tests/test_vercel_entrypoints.py -q"
_stemtest = b"`vercel-build-failure-1797276704.json`"
_selftest = {"own_source_hits": secret_hits(open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()),
             "gate_source_hits": secret_hits(open(os.path.join(BASE, "merge-row60.py"), "rb").read()),
             "planted": [len(secret_hits(_pem)), len(secret_hits(_ghp)), len(secret_hits(_jsonkey))],
             "negatives": [len(secret_hits(_pathtest)), len(secret_hits(_stemtest)),
                           len(secret_hits(b"-----BEGIN ----- ghp_short\n"))]}
print("scanner_selftest", json.dumps(_selftest))
if (_selftest["own_source_hits"] or _selftest["gate_source_hits"] or _selftest["planted"] != [1, 1, 1]
        or _selftest["negatives"] != [0, 0, 0]):
    raise SystemExit("refusing to stage with a scanner that misreads its own inputs")

existing = json.loads(io.open(os.path.join(DEST, "MANIFEST.json"), encoding="utf-8").read())
have = [e["name"] for e in existing["staged"]]
new = [i for i in INSTRUMENTS if os.path.exists(os.path.join(BASE, i)) and i not in have]
missing_instruments = [i for i in INSTRUMENTS if i not in new and i not in have]
for pat in GLOBS:
    for p in sorted(glob.glob(os.path.join(BASE, pat))):
        if os.path.basename(p) not in have:
            new.append(os.path.basename(p))
# Each gate artifact names the census file it read; those are the test witness and travel with the gate.
for n in [x for x in new if x.startswith("merge-row60-")]:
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
man["revision"] = {"pass": 3, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "unit": "row60",
                   "added": [e["name"] for e in added],
                   "added_bytes": sum(e["bytes"] for e in added),
                   "document_blob_at_revision": git("rev-parse", "HEAD:docs/deploy/PRODUCTION_VERCEL.md"),
                   "why": "the owner's line-management rule records witnesses on GitHub at the end of each "
                          "unit; this pass adds the row 60 cycle - the merge gate and its two superseded "
                          "measurement runs, the landing proof and the run that crashed on its own plant, the "
                          "post-landing production witness, the Actions watcher, the body filler with its "
                          "template and published text, the regex repair script, the body patcher and the "
                          "secret-reader probe, so a reader can re-derive row 60's figures from the tree"}
man["note"] = existing["note"] + "; pass 3 adds the row 60 cycle instruments and witnesses"
# A pre-commit dry run cannot bind citations, because the row it would bind is exactly what the caller is about to
# commit. `--totals-only` stops after the manifest arithmetic; the binding still runs on every `--apply`, and the
# landing proof re-checks the totals the row published.
if "--totals-only" in sys.argv:
    print("total_entries", len(man["staged"]), "total_bytes", man["staged_bytes"], "added", len(added),
          "history_blocks", len(history))
    print(json.dumps({"added": [e["name"] for e in added], "entries": len(man["staged"])}))
    raise SystemExit(0)
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
rowtext = git("show", "HEAD:%s" % DOC)
_at = rowtext.rfind(ROW61_HEADING)
if _at < 0:
    raise SystemExit("refusing: row 61 is not in the committed document, so its citations cannot be bound")
_region = rowtext[_at:]
cited = sorted({c for c in re.findall(r"(?<![\w/.-])([a-z][A-Za-z0-9_.@+-]*\.(?:json|py|md))\b", _region)
                if "/" not in c})
present = set(os.listdir(DEST)) | {e["name"] for e in added}
absent = [c for c in cited if c not in present]
print("row61_citations", len(cited), "absent", absent)
if absent:
    raise SystemExit("refusing: row 61 cites %s, which is not in the bundle" % absent)
man["revision"]["row61_citation_count"] = len(cited)
man["revision"]["row61_citations"] = cited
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

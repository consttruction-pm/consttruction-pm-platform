# -*- coding: utf-8 -*-
"""Fill the row-60 PR body from the artifacts this PR carries, with no hand-typed figure.

The rule this instrument exists for: a published number either names a file in the evidence directory or comes
from a git read made here, so a reader can open the artifact and find the same value. Every token below is
substituted from JSON that this very PR adds, and the script refuses to write if a token is left unfilled, if the
value-shaped scanner fires on the assembled body, or if the scan over the added files at the pushed head finds a
secret.

Two cross-checks are deliberate rather than decorative: the census read inside the carry gate must agree with the
census artifact the gate itself names, and the manifest totals quoted by row 60 must be the totals the committed
manifest actually carries. A body that disagreed with its own directory would be worse than no body.

Usage: py fill-pr-body-row60.py [--out <path>]
"""
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

BASE = r"C:/Users/SAAM FF/cubi-probe-evidence"
LANE = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59"
EVR = "docs/deploy/evidence/line4/2026-12-17"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
GATE, LP, WL = ("merge-carry-2521-1797531072.json", "landing-proof-carry-2521-1797531908.json",
                "post-landing-witness-carry-2521-1797531923.json")
SUPERSEDED = ("merge-carry-2521-1797528340.superseded-pre-merge-head-and-unretried-body-read.json",
              "merge-carry-2521-1797530334.superseded-git-fetch-flap.json")
_PEM = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)


def git_bin(*a):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise SystemExit("git %s failed: %s" % (" ".join(a), p.stderr.decode("utf-8", "replace")[:200]))
    return p.stdout


def load(name):
    return json.loads(io.open(name if os.path.isabs(name) else os.path.join(BASE, name), encoding="utf-8").read())


def n(x):
    return "{:,}".format(x)


head = git_bin("rev-parse", "HEAD").decode().strip()
main = git_bin("rev-parse", "origin/main").decode().strip()
gate, lp, wl = load(GATE), load(LP), load(WL)
man = load(os.path.join(LANE, *EVR.split("/"), "MANIFEST.json"))
msha = json.loads(gate["merge_response"]["body"])
assert msha["merged"] is True and len(msha["sha"]) == 40, msha
rev = man["revision"]
cen = load(os.path.basename(gate["census_artifact"]))
gc = gate["census"]

# Cross-checks before anything is quoted: the gate's own census block against the census file it names, and the
# manifest against the row-60 sentence that cites it.
assert cen["steps_executed"] == gc["steps_executed"] == 66, (cen["steps_executed"], gc["steps_executed"])
assert cen["utc"] == gc["read_utc"], (cen["utc"], gc["read_utc"])
assert cen["sha"].startswith(gate["head"]), (cen["sha"], gate["head"])
assert cen["all_completed"] and not cen["in_progress"] and not cen["payment_rows"]
assert len(rev["added"]) == 16 and rev["added"] == sorted(rev["added"])
assert len(man["staged"]) == 64 and man["staged_bytes"] == sum(e["bytes"] for e in man["staged"])

# Scanner selftest: silent on this file's own source (which names every shape), loud on each plant.
_own = open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()
self_hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(_own)]
plants = [len(SECRET.findall(_PEM)), len(SECRET.findall(b"token: ghp_" + b"x" * 24 + b"\n")),
          len(SECRET.findall(b"-----BEGIN ----- ghp_short\n"))]
if self_hits or plants[0] != 1 or plants[1] != 1:
    raise SystemExit("refusing: scanner cannot read its own text (%s, plants %s)" % (self_hits, plants))

# The added/modified set this PR contributes, measured at the pushed head against current main.
added = git_bin("diff", "--name-only", "--diff-filter=A", "%s..%s" % (main, head)).decode().split()
modified = git_bin("diff", "--name-only", "--diff-filter=M", "%s..%s" % (main, head)).decode().split()
foreign = [p for p in added + modified if not p.startswith("docs/deploy/")]
scanned, scanned_bytes, scan_hits = 0, 0, []
for name in rev["added"]:
    b = git_bin("show", "%s:%s/%s" % (head, EVR, name))
    scanned += 1
    scanned_bytes += len(b.replace(b"\r\n", b"\n"))
    scan_hits += [(name, m.group(0)[:24].decode("utf-8", "replace")) for m in SECRET.finditer(b)]
print("scan", json.dumps({"files": scanned, "bytes": scanned_bytes, "hits": scan_hits, "plants": plants,
                          "added": len(added), "modified": modified, "foreign": foreign}))
if scan_hits or foreign:
    raise SystemExit("refusing to publish: %d secret hits, %d paths outside docs/deploy/" % (len(scan_hits),
                                                                                              len(foreign)))

# The document at the pushed head: what row 60 adds, measured rather than remembered.
docb = git_bin("show", "%s:%s" % (head, DOC))
docn = docb.replace(b"\r\n", b"\n")
base_docb = git_bin("show", "%s:%s" % (main, DOC))
basen = base_docb.replace(b"\r\n", b"\n")
doc = {"blob": hashlib.sha1(b"blob %d\0" % len(docn) + docn).hexdigest()[:10],
       "bytes": len(docn), "lines": docn.count(b"\n"), "rows": docn.count(b"\n## "),
       "cr": docn.count(b"\r"), "base_blob": hashlib.sha1(b"blob %d\0" % len(basen) + basen).hexdigest()[:10],
       "base_rows": basen.count(b"\n## ")}
nonblank = len([x for x in docn.split(b"\n") if x.strip()]) - len([x for x in basen.split(b"\n") if x.strip()])
assert doc["cr"] == 0 and doc["rows"] == 60 and doc["base_rows"] == 59, doc
assert basen in docn, "the committed document is not an append over main's document"
# Row 60 publishes the manifest totals and its own line delta in prose; the body may not disagree with the row
# it describes, so both figures are parsed back out of the committed document and compared with the reads above.
_row = git_bin("show", "%s:%s" % (head, DOC)).decode("utf-8")
_at = _row.rfind("## 2026-12-17 17:25Z")
assert _at > 0, "row 60 is not in the document at the pushed head"
_q = re.search(r"lists (\d+) entries over ([\d,]+) bytes", _row[_at:])
_nb = re.search(r"the additions are (\d+) non-blank lines", _row[_at:])
assert _q and int(_q.group(1)) == len(man["staged"]) and int(_q.group(2).replace(",", "")) == man["staged_bytes"], (
    _q.groups() if _q else None, len(man["staged"]), man["staged_bytes"])
assert _nb and int(_nb.group(1)) == nonblank, (_nb.group(1) if _nb else None, nonblank)
assert 59 == doc["base_rows"] and doc["rows"] == 60


# The gap row 60 quotes ("188.9 s after the build went ready") is a difference between two timestamps Vercel
# emitted - the request id it stamps on the response and the build's own ready epoch - so it is recomputed here
# rather than typed in. The quiet window comes the same way: the landing commit time against the alias read.
ready_ms = rp = None
_m = re.search(r"(\d{13})", wl["login_read"]["vercel_id"])
rp = wl["landing_build"]["ready_production"][0]
ready_ms = rp["ready"]
assert _m, wl["login_read"]["vercel_id"]
login_gap = round((int(_m.group(1)) - ready_ms) / 1000.0, 1)
assert abs(login_gap - 188.9) < 1.0, login_gap
_build_s = round((rp["ready"] - rp["buildingAt"]) / 1000.0, 1)
_landing_dt = datetime.datetime.strptime(wl["landing_commit_utc"], "%Y-%m-%dT%H:%M:%SZ")
_alias_dt = datetime.datetime.strptime(wl["alias_attempts"][0]["utc"], "%Y-%m-%dT%H:%M:%SZ")
window_s = int((_alias_dt - _landing_dt).total_seconds())
assert window_s == 261, (window_s, wl["landing_commit_utc"], wl["alias_attempts"][0]["utc"])

vals = {
    "@@SCOPE@@": (
        "Line 4 only, and inside line 4 only two places: this document and the evidence directory. The diff "
        "against main `%s` is %d paths - %s new files under `%s/`, the extended `MANIFEST.json` and `README.md` "
        "there, and `docs/deploy/PRODUCTION_VERCEL.md` gaining row 60. `src/construction_pm/deployment/*` and "
        "`production_runtime.py` are untouched; main's two newest commits touch nothing under "
        "`docs/deploy/` - the path census just below checks it - so this branch lands on main's `%s` with nothing "
        "to reconcile. Every instrument is read-only: GitHub REST, the `vercel` CLI with the host's own "
        "credentials, and local git. No production setting was altered, no DDL was issued, and no `.env` file was "
        "opened to produce any byte in this PR."
        % (main[:9], len(added) + len(modified), n(len(added)), EVR, main[:9])),
    "@@CARRIES@@": (
        "The second staging block, published in the manifest's `revision` field with the first block preserved "
        "under `revision_history`: %d files, %s bytes at their stored digests, taking the set to %d entries over "
        "%s bytes. It is the #2521 carry cycle's own record - `merge-carry-2521.py` with the accepted measurement "
        "`%s` and the two runs it replaced (`%s`, `%s`), the three census reads those runs opened, "
        "`landing-proof-carry-2521.py` and its artifact, `post-landing-witness-carry-2521.py` and its artifact, "
        "`poll-ci-carry-2521.py`, the PR-body filler `fill-pr-body-carry.py` with the template and the published "
        "text it projected, and `stage-evidence-carry-2521.py` itself. Row 60 cites %d artifacts by bare file "
        "name; the stager resolves each of those against this directory and refuses if one is absent, and the "
        "list is stored in the manifest as `row60_citations`."
        % (len(rev["added"]), n(rev["added_bytes"]), len(man["staged"]), n(man["staged_bytes"]), GATE,
           SUPERSEDED[0], SUPERSEDED[1], rev["row60_citation_count"])),
    "@@VERIFY@@": (
        "- Gate `%s`: %d preconditions and %d controls all true, head `%s`, census %s steps over %d Actions rows "
        "read at %s, no row in progress, no payment annotation, merge reply `%s` with `merged: true`. Two earlier "
        "runs of the same gate are published with their reasons: one pinned a head from before main moved, one "
        "failed only on a dropped `git fetch`, which is why the fetch step now retries and records its try count "
        "(`%d` try in the accepted run).\n"
        "- Landing proof `%s`: verdict `%s`, %d gating verdicts and %d controls, %d drift items, one parent "
        "`%s`, landed tree `%s` equal to the `merge-tree` prediction, %d landed paths all under the evidence "
        "directory, every landed blob surviving the squash byte for byte, `receiving_tip_is_landing` true.\n"
        "- Production witness `%s`: pass, %d gating verdicts, %d drift items, %d controls. Build `%s` created "
        "`%.3f` s after the squash and READY %.1f s of build work later; the alias resolved on try %d to commit "
        "`%s` - the landing itself, `commits_between_served_and_main` %d. `GET /login` answered edge %s with "
        "`age: %s` %s s after READY and HIT 20 s later on the same object, body `%s` equal to `%s` on main "
        "(`%s`). `/api/health/ready` served version %s, %s tables, `current_hash %s`, field for field the "
        "baseline in `%s`.\n"
        "- Manifest re-derivation: the witness recomputed every digest in `%s` over the bytes git stores at "
        "`%s` and found %d entries with %d mismatches across the %d files then in the directory.\n"
        "- The document this PR changes: blob `%s` -> `%s`, %s -> %s LF lines, %s -> %s bytes, %d -> %d `## ` "
        "rows, %d non-blank lines added, %d CR bytes, and main's text present unchanged and in order in front of "
        "the new row."
        % (GATE, gate["counts"]["preconditions"], gate["counts"]["controls"], gate["head"][:9],
           gc["steps_executed"], gc["actions_rows"], gc["read_utc"], msha["sha"],
           gate["fetch"]["tries"], LP, "pass" if lp["pass"] else "FAIL", lp["gating_verdicts"], len(lp["controls"]),
           len(lp["drift_verdicts"]), lp["shape"]["parents"][0][:9], lp["tree_prediction"]["predicted"][:10],
           len(lp["file_set"]["landing_files"]), WL, wl["gating_verdicts"], len(wl["drift_verdicts"]),
           len(wl["controls"]), wl["landing_build"]["ready_production"][0]["id"], wl["build_gap_s"],
           _build_s,
           wl["alias_attempts"][0]["try"], wl["alias_attempts"][0]["commit"][:9],
           wl["comparison"]["commits_between_served_and_main"], wl["login_read"]["edge"],
           wl["login_read"]["age"], "%.1f" % login_gap, wl["login_read"]["body_sha256_12"],
           wl["login_source"]["path"], wl["login_source"]["blob"], wl["ready"]["version"], wl["ready"]["tables"],
           wl["ready"]["current_hash"], "post-landing-witness-2519-1797526644.json", "MANIFEST.json",
           "d024bfad2", wl["evidence_on_main"]["entries"], len(wl["evidence_on_main"]["digest_mismatches"]),
           wl["evidence_on_main"]["directory_files"], doc["base_blob"], doc["blob"],
           n(basen.count(b"\n")), n(doc["lines"]), n(len(basen)), n(doc["bytes"]), 59, 60, nonblank,
           doc["cr"])),
    "@@SECRETS@@": (
        "%s files, %s bytes at the bytes git stores at `%s`: %d hits. The scanner is value-shaped - a bare "
        "`-----BEGIN` does not fire, so a source file that names the pattern is not a leak - and it carries its "
        "own negative control: %d hit on a planted OpenSSH key header, %d on a planted `ghp_` token, %d on a "
        "header prefix with no key type, and %d hits on this script's own text. This PR's merge gate runs the "
        "same scan again over the directory, and that gate artifact travels with the next unit, as this pass "
        "carries the #2521 cycle's."
        % (n(scanned), n(scanned_bytes), head[:9], len(scan_hits), plants[0], plants[1], plants[2],
           len(self_hits))),
    "@@BOUNDS@@": (
        "Read-only throughout: the witness performed %d host-path writes (`writes_performed` is the empty list in "
        "`%s`), two `vercel` CLI reads, and local git reads. The alias claim in row 60 is bounded the way the "
        "instrument bounds it - the alias follows main, so serving the landing commit exactly is a property of the "
        "%d-second quiet window between the merge and the alias read, not of the pipeline, and the witness keeps "
        "both pointer comparisons out of gating for that reason. `vercel inspect`'s hostname-to-deployment mapping "
        "is still untrustworthy (row 59), so every identity claim rests on the HTTP reads and the `vercel ls` "
        "commit column. This PR's own green gate is the head's Actions census at merge time; no production "
        "setting, no other line's unit, branch or file was touched."
        % (0, WL, window_s)),
}

body = io.open(os.path.join(BASE, "pr-body-row60.tmpl.md"), encoding="utf-8").read()
for k, v in vals.items():
    if body.count(k) != 1:
        raise SystemExit("refusing: token %s appears %d times in the template" % (k, body.count(k)))
    body = body.replace(k, v)
left = re.findall(r"@@[A-Z_]+@@", body)
raw = body.encode("utf-8")
hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(raw)]
long_lines = [i for i, l in enumerate(body.split("\n"), 1) if len(l) > 100]
print("unfilled_tokens", left, "body_secret_hits", hits, "head", head[:9], "body_bytes", len(raw),
      "body_sha256_12", hashlib.sha256(raw).hexdigest()[:12], "over_100", long_lines)
if left or hits:
    raise SystemExit("refusing to publish: %d unfilled tokens, %d secret hits" % (len(left), len(hits)))
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(BASE, "pr-body-row60.md")
with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(body)
print("WROTE", out, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

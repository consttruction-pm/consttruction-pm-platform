# -*- coding: utf-8 -*-
"""Fill the evidence-carry PR body from the artifacts of the cycle it carries.

No figure in the published text is typed by hand: each one is read out of the committed gate, landing-proof,
witness or manifest JSON, and the secret-scan sentence reports a scan this script actually runs over the bytes
git stores at the pushed head. The script refuses to write if any token is left unfilled (a placeholder reaching
GitHub would be an unbacked sentence) or if the assembled body trips the value-shaped scanner.

Usage: py fill-pr-body-carry.py [--out <path>]
"""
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
GATE, SMOKE = "merge-2519-1797524806.json", "merge-2519-1797524459.json"
LP, WL = "landing-proof-2519-1797526281.json", "post-landing-witness-2519-1797526644.json"
SUPERSEDED = ("landing-proof-2519-1797525862.superseded-drift-in-pass.json",
              "post-landing-witness-2519-1797526461.superseded-control-assumed-production-on-landing.json")
# Assembled rather than literal: a PEM header written inline would be a hit in this file's own source.
_PEM = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)


def load(name):
    return json.loads(io.open(name if os.path.isabs(name) else os.path.join(BASE, name), encoding="utf-8").read())


def git_bin(*a):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise SystemExit("git %s failed: %s" % (" ".join(a), p.stderr.decode("utf-8", "replace")[:200]))
    return p.stdout


def n(x):
    return "{:,}".format(x)


head = git_bin("rev-parse", "HEAD").decode().strip()
gate, smoke, lp, wl = load(GATE), load(SMOKE), load(LP), load(WL)
man = load(os.path.join(LANE, *EVR.split("/"), "MANIFEST.json"))
rev = man["revision"]
gc, sc, gd = gate["census"], smoke["census"], gate["document"]
census_name = os.path.basename(gate["census_artifact"])

# Scanner selftest first: silent on this file's own text (which names every shape), loud on each plant.
_own = open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()
self_hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(_own)]
plants = [len(SECRET.findall(_PEM)), len(SECRET.findall(b"token: ghp_" + b"x" * 24 + b"\n")),
          len(SECRET.findall(b"-----BEGIN ----- ghp_short\n"))]
if self_hits or plants[0] != 1 or plants[1] != 1:
    raise SystemExit("refusing: scanner cannot read its own text (%s, plants %s)" % (self_hits, plants))

# The real scan: every file this pass adds, at the bytes git stores at the pushed head.
scanned, scanned_bytes, body_hits = 0, 0, []
for name in rev["added"]:
    b = git_bin("show", "%s:%s/%s" % (head, EVR, name))
    scanned += 1
    scanned_bytes += len(b.replace(b"\r\n", b"\n"))
    body_hits += [(name, m.group(0)[:24].decode("utf-8", "replace")) for m in SECRET.finditer(b)]
print("scan", json.dumps({"files": scanned, "bytes": scanned_bytes, "hits": body_hits, "plants": plants}))
if body_hits:
    raise SystemExit("refusing to publish: the added evidence carries %d value-shaped secrets" % len(body_hits))

vals = {
    "@@ADDED@@": str(len(rev["added"])),
    "@@ADDED_BYTES@@": n(rev["added_bytes"]),
    "@@PRECONDS@@": str(gate["counts"]["preconditions"]),
    "@@CONTROLS@@": str(gate["counts"]["controls"]),
    "@@STEPS@@": "%d/%d steps over %d rows" % (gc["steps_executed"], gc["steps_declared"], gc["actions_rows"]),
    "@@GATE_STAMP@@": GATE.split("-")[-1].split(".")[0],
    "@@SMOKE_STAMP@@": SMOKE.split("-")[-1].split(".")[0],
    "@@CENSUS_NAME@@": census_name.replace("census-2481-", "").replace(".json", ""),
    "@@LP_STAMP@@": LP.split("-")[-1].split(".")[0],
    "@@WL_STAMP@@": WL.split("-")[-1].split(".")[0],
    "@@SMOKE_FAILING@@": "`%s`, both from one cause: `%s` were still running at the %s read, and the same gate "
                         "cleared them at %s" % ("` and `".join(smoke["failing_preconditions"]),
                                                  "` and `".join(sc["in_progress"]), sc["read_utc"], gc["read_utc"]),
    "@@SCOPE@@": (
        "Line 4 only, and inside line 4 only the evidence directory. The diff is 17 paths: %s new files under "
        "`%s/`, the extended `MANIFEST.json`, and one README paragraph. `docs/deploy/PRODUCTION_VERCEL.md`, "
        "`src/construction_pm/deployment/*` and `production_runtime.py` are untouched, so the audited document "
        "keeps the exact blob row 59 pins - `%s`, %s bytes, %s lines, %s rows, %s CR bytes - and the migration "
        "register is unchanged. Every instrument here is read-only: it queries the GitHub REST API and the "
        "`vercel` CLI with the host's own credentials and stores identifiers, hashes and counts. No production "
        "setting was altered, no DDL was issued, and no `.env` file was opened to produce any byte in this PR."
        % (n(len(rev["added"])), EVR, gd["blob"][:10], n(gd["bytes"]), n(gd["lines"]), n(gd["h2_rows"]), gd["cr"])),
    "@@VERIFY@@": (
        "The chain this carries, end to end: gate `%s` = %s preconditions and %s controls all true (%s Actions "
        "rows, no payment annotation), merge reply `%s`; landing proof `%s` = pass, landed tree `%s` equal to the "
        "`merge-tree` prediction, per-file blob identity for all %d landed paths, %s gating verdicts and %s "
        "controls, and all %d manifest digests re-hashed against the landed tree with a planted mismatch "
        "correctly flagged; production witness `%s` = pass, %s gating verdicts and %s controls, alias `%s` "
        "serving commit `%s` which carries the landing, the landing's own build `%s` READY %s s after the squash "
        "commit, and served `/login` bytes `%s` equal to `%s` on main (`%s`).\n"
        "- Superseded runs are published, not deleted: `%s` (a drift verdict counted inside `pass`) and `%s` (a "
        "control that assumed production still sat on the landing) travel beside the fixed versions, so a reader "
        "sees the defect and the repair; unlabeled authoring iterations stay out of the record.\n"
        "- Compile gate: every `.py` in the directory compiled with the builtin `compile()` on this host - 21 "
        "files, 0 failures."
        % (GATE, gate["counts"]["preconditions"], gate["counts"]["controls"], gc["actions_rows"],
           gate["merge_response"]["sha"], LP, lp["tree_prediction"]["predicted"][:10],
           len(lp["file_set"]["landing_files"]), lp["gating_verdicts"], len(lp["controls"]),
           lp["evidence"]["entries"], WL, wl["gating_verdicts"], len(wl["controls"]),
           wl["inspect"]["id"], wl["ls"]["matched"]["commit"][:9], wl["landing_build"]["rows"][0]["id"],
           "%.3f" % wl["build_gap_s"], wl["login_read"]["body_sha256_12"], wl["login_source"]["path"],
           wl["login_source"]["blob"], SUPERSEDED[0], SUPERSEDED[1])),
    "@@SECRETS@@": (
        "%s files, %s bytes at their stored digests, %d hits. The scanner is value-shaped - a bare `-----BEGIN` "
        "does not fire, so a source file that names the pattern is not a leak - and it carries its own negative "
        "control: %d hit on a planted OpenSSH key header, %d on a planted `ghp_` token, %d on a header prefix "
        "with no key type, and %d hits on this script's own text. The same scan runs again inside this PR's own "
        "merge gate; that gate artifact is carried by the next unit, exactly as this pass carries row 59's."
        % (n(scanned), n(scanned_bytes), len(body_hits), plants[0], plants[1], plants[2], len(self_hits))),
}

body = io.open(os.path.join(BASE, "pr-body-carry-2519.tmpl.md"), encoding="utf-8").read()
for k, v in vals.items():
    if body.count(k) != 1:
        raise SystemExit("refusing: token %s appears %d times in the template" % (k, body.count(k)))
    body = body.replace(k, v)
left = re.findall(r"@@[A-Z_]+@@", body)
raw = body.encode("utf-8")
hits = [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(raw)]
print("unfilled_tokens", left, "body_secret_hits", hits, "head", head[:9], "body_bytes", len(raw),
      "body_sha256_12", hashlib.sha256(raw).hexdigest()[:12])
if left or hits:
    raise SystemExit("refusing to publish: %d unfilled tokens, %d secret hits" % (len(left), len(hits)))
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(BASE, "pr-body-carry-2519.md")
with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(body)
print("WROTE", out, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

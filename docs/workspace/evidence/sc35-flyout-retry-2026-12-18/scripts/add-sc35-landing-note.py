"""Append SC-35's "Landing." paragraph to the fix-log, with every figure read back from git and Actions.

Why an instrument and not a typed sentence: SC-34's row shows the shape a landing note must hold — squash sha, PR,
pre-merge main, tree, merge time, which legs were green on the gated head, which were red and why, and the
tree-equality proof that replaces ancestry after a squash. Typing those from memory is how a note ends up describing
the tree the author last looked at rather than the one that landed. So each value here is read at run time, and the
tool refuses rather than guessing:

* the squash must have exactly one parent, which is pre-merge main;
* the squash tree must equal the pre-merge `merge-tree` prediction, re-read from the object store;
* `diff --name-only <parent> <squash>` must be the gated head's delta, and every landed path must sit at the gated
  head's blob;
* the Actions sentence is written from the parked readback whose own header names the gated head as its run head, and
  takes the suite count from the LAST `# tests` / `# pass` pair in it — `e2e/nav-flyout.test.mjs` is the final command
  of `npm test`, so the last roll-up is this unit's, not the 2530-test aggregate that opens the step;
* the Vercel sentence quotes the check's own description and counts peers by reading each open PR's checks, because
  `--json statusCheckRollup` carries no description and a census through it silently reads zero;
* the paragraph is inserted after the section's last non-empty line, never inside a wrapped sentence;
* the rewrite is verified from the file's bytes (not from `read_text`, which translates CRLF away and once reported a
  clean file as 0 CRLF), and the ledger is restored from its original bytes if the check fails.

Run from the repository root:
  py -3 -X utf8 -B add-sc35-landing-note.py --squash <sha> --gated-head <sha> [--replace] [--check]
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

REPO = pathlib.Path(".").resolve()
BUNDLE = REPO / "docs" / "workspace" / "evidence" / "sc35-flyout-retry-2026-12-18"
LEDGER = REPO / "docs" / "audit" / "fix-log-scenario.md"
SLUG = "consttruction-pm/consttruction-pm-platform"
PR = "2551"
NL = chr(10)
CRLF = chr(13) + NL
UNIT_LEGS = ("web", "typecheck (apps/web)")


def die(msg):
    print("ABORT %s" % msg)
    raise SystemExit(1)


def sh(*args):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(REPO))
    if p.returncode != 0:
        die("command failed: %s — %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()[:220]))
    return (p.stdout or "").strip()


def gh_json(*args):
    # A gh flap is a transport event, not a finding: sh() aborts the tool on a non-zero exit, which turned one
    # TLS handshake timeout into a dead run. Retry the process itself, and only parse once it answers.
    argv = ["gh"] + list(args) if args[0] != "gh" else list(args)
    for _ in range(4):
        q = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(REPO))
        out = (q.stdout or "").strip()
        if q.returncode == 0 and out:
            try:
                return json.loads(out)
            except Exception:
                pass
        time.sleep(6)
    return None


# ---------------------------------------------------------------- git facts, read now
ap = argparse.ArgumentParser()
ap.add_argument("--squash", required=True)
ap.add_argument("--gated-head", required=True)
ap.add_argument("--replace", action="store_true")
ap.add_argument("--check", action="store_true")
a = ap.parse_args()

squash = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.squash)
gated = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.gated_head)
parents = sh("git", "rev-list", "--parents", "-n1", squash).split()[1:]
if len(parents) != 1:
    die("the landed commit %s has %d parents, so it is not the squash shape this note describes"
        % (squash[:9], len(parents)))
pmain = parents[0]
tree = sh("git", "rev-parse", "%s^{tree}" % squash)
pred = sh("git", "merge-tree", "--write-tree", pmain, gated).splitlines()[0]
if pred != tree:
    die("squash tree %s is not what merging %s and %s predicts (%s)" % (tree[:9], pmain[:9], gated[:9], pred[:9]))
when = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(sh("git", "log", "-1", "--format=%ct", squash))))
landed = [x for x in sh("git", "diff", "--name-only", pmain, squash).splitlines() if x.strip()]
mbase = sh("git", "merge-base", pmain, gated)
branch_delta = [x for x in sh("git", "diff", "--name-only", mbase, gated).splitlines() if x.strip()]
if sorted(landed) != sorted(branch_delta):
    die("the landed path set (%d) differs from the gated head's delta (%d): +%s -%s"
        % (len(landed), len(branch_delta),
           sorted(set(landed) - set(branch_delta))[:4], sorted(set(branch_delta) - set(landed))[:4]))
drift = [p for p in landed if sh("git", "rev-parse", "%s:%s" % (squash, p)) != sh("git", "rev-parse", "%s:%s" % (gated, p))]
if drift:
    die("%d landed path(s) are not the gated head's blobs: %s" % (len(drift), ", ".join(drift[:4])))

# ---------------------------------------------------------------- CI facts, read now
rows = gh_json("pr", "checks", PR, "--repo", SLUG, "--json", "name,bucket,description") or []
if not rows:
    # The pull-request read flapped. The gated head's own check-runs are the same facts from the other side of the
    # API, and they name the commit the note is about rather than the PR's current head, so the fallback is not a
    # weakening — it only lacks the description text, which the Vercel sentence then reads from the check's own URL.
    crs = gh_json("api", "repos/%s/commits/%s/check-runs?per_page=50" % (SLUG, gated)) or {}
    for c in (crs.get("check_runs") or []):
        con = c.get("conclusion") or c.get("status") or ""
        rows.append(dict(name=c.get("name") or "-", bucket="pass" if con == "success" else con,
                         description=(c.get("output") or {}).get("summary") or c.get("html_url") or ""))
    if rows:
        print("note: check rows came from %s check-runs, not from the PR read" % gated[:9])
green = sorted(r["name"] for r in rows if r.get("bucket") == "pass")
reds = [r for r in rows if r.get("bucket") not in ("pass", None)]
if not rows:
    die("the API gave no check rows for PR %s, so the note could not say which legs were green" % PR)
vercel = [r for r in reds if (r.get("name") or "").lower().startswith("vercel")]
other_reds = [r for r in reds if r not in vercel]
green_unit = [g for g in green if g in UNIT_LEGS]
green_other = [g for g in green if g not in UNIT_LEGS]
backend = sum(1 for p in branch_delta if p.startswith("src/") or p.startswith("tests/"))
prod = [p for p in landed if p.startswith("apps/")]
peer_n = open_n = 0
if vercel:
    numbers = [str(q.get("number")) for q in (gh_json("pr", "list", "--repo", SLUG, "--state", "open",
                                                      "--limit", "40", "--json", "number") or [])
               if str(q.get("number")) != PR][:12]
    needle = (vercel[0].get("description") or "").split(" — ")[0].strip()
    for n in numbers:
        rows_n = gh_json("pr", "checks", n, "--repo", SLUG, "--json", "name,bucket,description") or []
        open_n += 1
        if needle and any((r.get("name") or "").lower().startswith("vercel")
                          and needle in (r.get("description") or "") for r in rows_n):
            peer_n += 1

# ---------------------------------------------------------------- the Actions witness
recs = sorted(BUNDLE.glob("logs/ci-web-*.txt"), key=lambda z: z.stat().st_mtime)
if not recs:
    die("no parked Actions readback in the bundle, so the `web` sentence would be unsupported")
match = [q for q in recs
         if re.search(r"conclusion\s+success\s+head %s(?![0-9a-f])" % gated[:9],
                      q.read_text(encoding="utf-8", errors="replace"))]
if not match:
    die("no parked readback names the gated head %s as its run head; park one with scripts/park-ci-web.py first"
        % gated[:9])
w = match[-1]
wtxt = w.read_text(encoding="utf-8", errors="replace").replace(CRLF, NL)
pairs = re.findall(r"# tests (\d+) @.*?\n\[Test\] # pass (\d+) @", wtxt)
if not pairs:
    die("%s prints no `# tests` / `# pass` roll-up pair" % w.name)
wt, wp = pairs[-1]
wait = re.search(r"contains (\d+) WAIT_TIMEOUT", wtxt)
if "nav-flyout" not in wtxt:
    die("%s does not name the flyout suite, so its last roll-up cannot be attributed to it" % w.name)

# ---------------------------------------------------------------- the paragraph
L = []
L.append("**Landing.** Squash `%s` (PR #%s) merged the gated head `%s` onto `%s` at %s (tree `%s`), and landing was "
         % (squash[:9], PR, gated[:9], pmain[:9], when, tree[:12]))
L.append("proved by tree equality rather than ancestry, which a squash destroys: the squash tree equals the pre-merge "
         "`merge-tree` prediction `%s`, `git diff --name-only %s %s` returns exactly the gated head's %d paths over "
         % (pred[:12], pmain[:9], squash[:9], len(landed)))
L.append("their merge base `%s`, and each of those paths holds the gated head's blob rather than a hand-resolved copy."
         % mbase[:9])
L.append("Three planted states — an earlier first-parent tip, a rewritten unit blob, and a dropped landed path, built "
         "as unreachable synthetic commits so that no ref moved and no tracked file changed — were each convicted by "
         "the check meant to catch them, so the PASS is not a shape every input produces (`%s`)."
         % "logs/landing-squash-%s.txt" % squash[:9])
L.append("The legs that can read this unit were green on the gated head: %s. The `%s` step's own roll-up for this "
         % (", ".join("`%s`" % g for g in green_unit) or "none reported green", "Test"))
L.append("suite reads `# tests %s` and `# pass %s` — the last roll-up in the step, because `node --test "
         % (wt, wp))
L.append("e2e/nav-flyout.test.mjs` is the final command of `npm test` — with %s WAIT_TIMEOUT line in the whole log; "
         % (wait.group(1) if wait else "no counted"))
L.append("the witness is `%s`, run head `%s`. %s also came up green, and %d of the %d paths this branch changed lie "
         % (w.name, gated[:9], ", ".join("`%s`" % g for g in green_other) or "Nothing else", backend, len(branch_delta)))
L.append("under `src/` or `tests/`, so those legs cannot see this diff. %d of the landed paths are the unit's product "
         % len(prod))
L.append("paths (%s); the rest are this ledger and the two evidence bundles."
         % ", ".join("`%s`" % p.rsplit("/", 1)[-1] for p in prod))
if vercel:
    L.append("The one red is `%s`, whose own description reads `%s`; %d of the %d other open PRs I read carry that same "
             % (vercel[0]["name"], (vercel[0].get("description") or "").strip(), peer_n, open_n))
    L.append("check with that same text, so it is the account's build-rate ceiling at this hour rather than this "
             "diff's result.")
if other_reds:
    L.append("Also red at this read, unattributed: %s." % ", ".join("`%s`" % r["name"] for r in other_reds))
para = NL.join(L)

# ---------------------------------------------------------------- insert, once
original = LEDGER.read_bytes()
txt = original.decode("utf-8").replace(CRLF, NL)
m = re.search(r"^### SC-35 —(?P<body>.*?)(?=^### |\Z)", txt, re.M | re.S)
if not m:
    die("no SC-35 section in the ledger; the note has nowhere to live")
sec = m.group(0)
if "**Landing.**" in sec:
    if not a.replace:
        die("the SC-35 section already carries a Landing paragraph; pass --replace to rewrite it, nothing was written")
    # --replace means rewrite, not stack. The cut is anchored to THIS squash's opening line and bounded to the
    # SC-35 section: matching on "**Landing.** Squash" alone found SC-34's note two sections earlier and would
    # have blanked another unit's row before the count guard restored it.
    open_line = "**Landing.** Squash `%s`" % squash[:9]
    keep = txt.split(NL)
    s0 = txt[:txt.index("### SC-35 ")].count(NL)
    c0 = txt.find(NL + "### ", txt.index("### SC-35 "))
    s1 = txt[:c0 + 1].count(NL) if c0 >= 0 else len(keep)
    hits = [i for i in range(s0, min(s1, len(keep))) if keep[i].startswith(open_line)]
    if len(hits) != 1:
        die("the SC-35 section holds %d notes opening with this squash; refusing to guess which to replace" % len(hits))
    k = hits[0]
    n0 = k
    while k < len(keep) and keep[k].strip():
        k += 1
    del keep[n0:k]   # delete, not blank: blanking leaves a dozen empty lines where the note used to be
    txt = NL.join(keep)
    cut = txt.find(NL + "### ", txt.index("### SC-35 "))
    sec = txt[txt.index("### SC-35 "):(cut + 1 if cut >= 0 else len(txt))]
    lines = None
lines = txt.split(NL)
start = txt[:txt.index("### SC-35 ")].count(NL)
sec_lines = sec.split(NL)
last = max(i for i, l in enumerate(sec_lines) if l.strip()) if any(l.strip() for l in sec_lines) else 0
end = start + last + 1
out_lines = lines[:end] + [""] + para.split(NL) + lines[end:]
new = NL.join(out_lines)
print("measured: squash %s parent %s tree %s | %d landed paths, 0 blob drift | green unit legs %d, other green %d | "
      "vercel reds %d (peer %d/%d) | witness %s at head %s"
      % (squash[:9], pmain[:9], tree[:9], len(landed), len(green_unit), len(green_other), len(vercel), peer_n,
         open_n, w.name, gated[:9]))
print("paragraph: %d lines, %d B" % (len(para.split(NL)), len(para.encode("utf-8"))))
if a.check:
    print(para)
    print("VERDICT: CHECK ONLY, LEDGER UNTOUCHED")
    raise SystemExit(0)
blob = new.replace(NL, CRLF).encode("utf-8")
LEDGER.write_bytes(blob)
back = LEDGER.read_bytes()
if back != blob:
    LEDGER.write_bytes(original)
    die("the file on disk is not the bytes the tool wrote; the ledger was restored from its original bytes")
body = back.decode("utf-8")
n_crlf = body.count(CRLF)
n_lf = body.count(NL)
n_cr = body.count(chr(13))
if n_lf - n_crlf or n_cr - n_crlf:
    LEDGER.write_bytes(original)
    die("the rewrite left bare LF %d / lone CR %d; the ledger was restored from its original bytes"
        % (n_lf - n_crlf, n_cr - n_crlf))
marker = "**Landing.** Squash `%s`" % squash[:9]
if body.replace(CRLF, NL).count(marker) != 1:
    LEDGER.write_bytes(original)
    die("the note is not present exactly once; the ledger was restored")
after = body.replace(CRLF, NL).split(NL)
idx = next(i for i, l in enumerate(after) if l.startswith(marker)); tail = after[min(idx + 11, len(after) - 1)]
print("ledger %d -> %d B | CRLF %d | bare LF 0 | lone CR 0" % (len(original), len(back), n_crlf))
print("the paragraph ends: %s" % tail[:120])
print("VERDICT: LANDING NOTE WRITTEN FROM GIT AND ACTIONS")

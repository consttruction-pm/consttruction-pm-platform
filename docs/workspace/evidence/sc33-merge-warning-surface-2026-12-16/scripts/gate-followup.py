"""Gate the follow-up evidence set before it is committed: scope, bytes, compile, provenance, quote-and-verify, self-consistency.

Six checks, each of which has caught something real on this unit:

1. Scope. Every path being committed must live inside the unit's evidence folder. A docs commit that quietly carries a
   product path makes the CI record describe a tree nobody gated.
2. Bytes. No CR in the bytes the commit will carry. Windows stdout translation under a shell redirect is exactly how the
   previous attempt at this commit was rejected. On an autocrlf host `git checkout` rewrites every text file to CRLF, so
   a raw worktree read reports CR in files whose committed blobs are LF. The gate therefore reproduces git's own clean
   filter from `check-attr text`/`eol` and `core.autocrlf` — the same inputs git uses, which is the only route that
   works before staging — and prints which route produced each count. Because a self-described filter that nobody
   validated is the vacuous-tool failure this unit keeps hitting, the reproduction is then cross-checked against the real
   index blob for every path that is already clean, and a disagreement is a problem.
3. Compile. Every .py shipped here must compile with the builtin `compile()` — `ast.parse` accepts shapes a merged file
   cannot hold, and a splice that de-escapes a backslash produces a file that fails here rather than at run time.
4. Provenance. Each parked record must name a head in its header, and if a sha appears in its filename it must also
   appear inside the record; a record cannot be pinned to a commit it never mentions.
5. Quote-and-verify. Every number the write-up attributes to a record is searched for *in that record*, with arrows
   normalised. This is the check that stops the prose from drifting a digit away from the transcript. A claim about this
   gate's *own* selftest transcript is deliberately excluded — that line is written by the run whose clean control has
   to read the bundle, so pinning it would refuse a tree for not yet containing the answer to the question being asked.
   Section 6 proves that count a different way.
6. Self-consistency. The number of planted states the write-up claims equals the number the shipped selftest declares in
   its `STATES` list, read with `ast` so a state tuple spanning lines counts once and a comment cannot inflate it, and
   the defect count is exactly one fewer (the clean control).

Usage: python gate-followup.py --wt <worktree> --bundle <evidence folder> [--staged] [--paths <file>]
Exit 0 only when problems 0. The git plumbing comparison at the end is skipped, with a printed line saying so, when the
checkout cannot read the commit named — the digest assertion above is what binds the artifact, so the skip costs nothing
in the real run and lets the selftest drive a copied tree.
"""
import argparse
import ast
import hashlib
import os
import re
import subprocess
import sys

ARROW = {"→": "->", "—": "-", "’": "'"}

WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "twenty-one": 21, "twenty-two": 22,
         "twenty-three": 23, "twenty-four": 24, "twenty-five": 25}


def word_num(s):
    return int(s) if s.isdigit() else WORDS.get(s.lower())


# (token the write-up asserts, record it must be found in)
CLAIMS = [
    ("1065 tokens", "logs/arm-parse-census.txt"),
    ("line 124: Missing closing", "logs/arm-parse-census.txt"),
    ("line 126: Unexpected token", "logs/arm-parse-census.txt"),
    ("1066 tokens", "logs/arm-parse-after-carry.txt"),
    ("ALL NAMED COPIES PARSE", "logs/arm-parse-after-carry.txt"),
    ("ARM SCRIPT IDENTITY HOLDS", "logs/arm-script-identity.txt"),
    ("ARM SCRIPT IDENTITY DOES NOT HOLD", "logs/arm-script-identity.txt"),
    ("ABORT the lane path names no file", "logs/arm-script-identity.txt"),
    ("ABORT the lane path is empty", "logs/arm-script-identity.txt"),
    ("1065 tokens", "logs/arm-parse-newline-control.txt"),
    ("10524", "logs/arm-parse-newline-control.txt"),
    ("10652", "logs/arm-parse-newline-control.txt"),
    ("rows 545 -> 545", "census-tree-256722220-vs-d35871649.txt"),
    ("NOT-IN-CORPUS 142 -> 141", "census-tree-256722220-vs-d35871649.txt"),
    ("ANCHOR-AGREE 95 -> 96", "census-tree-256722220-vs-d35871649.txt"),
    ("blind 314 -> 313", "census-tree-256722220-vs-d35871649.txt"),
    ("rows 544 -> 545", "census-two-trees-control-a7fc0933d.txt"),
    ("CENSUS MOVED PAST THE CLAIM", "census-two-trees-control-a7fc0933d.txt"),
    ("9885 passed", "ci-green-d35871649.txt"),
    ("failed 0", "ci-green-d35871649.txt"),
    ("skipped 25", "ci-green-d35871649.txt"),
    ("headSha d35871649", "ci-green-d35871649.txt"),
    ("pass=10", "ci-green-d35871649.txt"),
    ("prchecks pass=10 fail=0 pending=0 total=10", "logs/watch-ci-ca5b6120f.txt"),
    ("VERDICT: CI WATCH COMPLETE ON ca5b6120f", "logs/watch-ci-ca5b6120f.txt"),
    ("Client Typecheck=50149862365", "logs/watch-ci-ca5b6120f.txt"),
    ("headSha ca5b6120f", "ci-green-ca5b6120f.txt"),
    ("passed 9885 failed 0 errors 0 skipped 25", "ci-green-ca5b6120f.txt"),
    ("bucket tally: pass=10 | total 10", "ci-green-ca5b6120f.txt"),
    ("jobs_with_steps 3", "ci-green-ca5b6120f.txt"),
    ("job 154644325408", "ci-green-ca5b6120f.txt"),
    ("states 11 | misjudged 0", "logs/instrument-park-selftest.txt"),
    ("VERDICT: PARK JUDGES EVERY PLANTED STATE", "logs/instrument-park-selftest.txt"),
    ("VERDICT: WATCH TOOL IDENTITY HOLDS", "logs/watch-tool-identity.txt"),
    ("9ce9902dd173", "logs/watch-tool-identity.txt"),
    ("no upper-case character to flip", "logs/watch-tool-identity.txt"),
    # Not the selftest's `states 13 | misjudged 0` totals: that line is produced by the run whose clean control reads
    # this bundle, so pinning it would make the gate refuse the tree for not yet containing the answer to the question
    # it is asking. The totals are proved against the shipped source instead, in section 6. Two state names are quoted
    # here because every run of the transcript prints them, so a record from a stale selftest still fails this check.
    ("a record carries a stray CR that git will commit", "logs/instrument-gate-selftest.txt"),
    ("the shipped watcher is not the digest the write-up names", "logs/instrument-gate-selftest.txt"),
    ("files gated 13 | problems 0", "logs/gate-byte-route-mutant-control.txt"),
    ("inside the unit folder 15 | outside 0", "logs/gate-run-e0a0cb5e6.txt"),
    ("CONVERSION MISMATCH", "logs/gate-byte-route-mutant-control.txt"),
    ("VERDICT: CROSS-CHECK CONVICTS THE MUTANT", "logs/gate-byte-route-mutant-control.txt"),
    ("56 passed", "pytest-repair-1351298ea.txt"),
    ("PAIRS rows checked 39", "verify-ledger-1351298ea.txt"),
    ("VERDICT: LEDGER PINS HOLD", "verify-ledger-1351298ea.txt"),
    ("paths the branch changed: 123 | inside the unit folder 114 | outside 9 | of those, product (non-test, non-tool) 7",
     "logs/landing-proof-dd6cb8b50.txt"),
    ("landed 123 | branch delta 123 | landed but not in the branch delta 0 | in the branch delta but not landed 0",
     "logs/landing-proof-dd6cb8b50.txt"),
    ("paths whose blob on main differs from the branch's blob: 0", "logs/landing-proof-dd6cb8b50.txt"),
    ("VERDICT: 2487 LANDING PROOF PASS", "logs/landing-proof-dd6cb8b50.txt"),
    ("control convicted, as it must be", "logs/landing-proof-dd6cb8b50.txt"),
    ("VERDICT: 2487 LANDING PROOF REFUSES", "logs/landing-proof-dd6cb8b50.txt"),
    ("of the last 8 runs of this workflow, 8 concluded failure", "logs/main-ci-dd6cb8b50.txt"),
    ("attribution: this workflow was already failing on d7a09bf2c, so the red on dd6cb8b50 is pre-existing on main, not introduced by the merge",
     "logs/main-ci-dd6cb8b50.txt"),
    ("VERDICT: MAIN CI READ ON dd6cb8b50 WITH 1 NON-SUCCESS RUN(S): Deploy CUBI Web to GitHub Pages",
     "logs/main-ci-dd6cb8b50.txt"),
    ("flagged paths: 13 | inside the unit folder 0 | outside it 13", "logs/dirty-scope-e0a0cb5e6.txt"),
    ("equal to blob 13 | differ 0 | absent 0", "logs/dirty-scope-e0a0cb5e6.txt"),
    ("VERDICT: DIRTY SCOPE ACCOUNTED FOR", "logs/dirty-scope-e0a0cb5e6.txt"),
    ("the comparison sees the planted change, so the identical verdicts above mean something",
     "logs/dirty-scope-e0a0cb5e6.txt"),
    ("candidate e0a0cb5e6 changes 15 path(s) over its parent dd6cb8b50", "logs/cherry-pick-e0a0cb5e6.txt"),
    ("origin    5ceaced42 changes 15 path(s) over its parent ca5b6120f", "logs/cherry-pick-e0a0cb5e6.txt"),
    ("parent of e0a0cb5e6 is dd6cb8b50 | main is dd6cb8b50 | yes, a descendant of the landing",
     "logs/cherry-pick-e0a0cb5e6.txt"),
    ("identical True | files on main 114", "logs/cherry-pick-e0a0cb5e6.txt"),
    ("VERDICT: FOLLOW-UP CARRY PROVEN", "logs/cherry-pick-e0a0cb5e6.txt"),
    ("control refused: the two commits do not change the same set of paths; 6 path(s) carry different bytes than the commit being reproduced",
     "logs/cherry-pick-e0a0cb5e6.txt"),
    # The head this branch actually pushes. Nothing above describes 9c9aea4f0, so every sentence the write-up says about
    # it is pinned to a record read off GitHub after that commit existed.
    ("headSha 9c9aea4f0 == the pushed repaired head 9c9aea4f0", "ci-head-9c9aea4f0.txt"),
    ("passed 9895 failed 0 errors 0 skipped 25", "ci-head-9c9aea4f0.txt"),
    ("bucket tally: fail=3, pass=7 | total 10", "ci-head-9c9aea4f0.txt"),
    ("jobs 3 | jobs_with_steps 3 | jobs_zero_steps 0", "ci-head-9c9aea4f0.txt"),
    ("VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD (3 test job(s), all success) | HEAD NOT FULLY GREEN because the PR check table has failing or pending rows",
     "ci-head-9c9aea4f0.txt"),
    ("prchecks pass=7 fail=3 pending=0 total=10", "logs/watch-close-9c9aea4f0.txt"),
    ("VERDICT: CI WATCH COMPLETE ON 9c9aea4f0 WITH 6 NON-SUCCESS ANSWER(S)", "logs/watch-close-9c9aea4f0.txt"),
    ("rc=1 with rows (gh pr checks exits non-zero on a failing check)", "logs/watch-close-9c9aea4f0.txt"),
    ("reds 3 | attributed 3 | unattributed 0", "logs/vercel-attribution-9c9aea4f0.txt"),
    ("VERDICT: REDS ATTRIBUTED TO THE PLATFORM, NOT THIS UNIT", "logs/vercel-attribution-9c9aea4f0.txt"),
    ("cubi-web-preview                           Ready 19 of 40 rows (preview 14, production 5), newest age 16m, exit 0",
     "logs/vercel-attribution-9c9aea4f0.txt"),
    ("the same context is failure on 3 commit(s) this branch did not author", "logs/vercel-attribution-9c9aea4f0.txt"),
    ("states 6 | misjudged 0", "logs/attribution-selftest.txt"),
    ("VERDICT: ATTRIBUTER JUDGES EVERY PLANTED WORLD", "logs/attribution-selftest.txt"),
    ("states 13 | misjudged 0", "logs/prchecks-route-probe.txt"),
    ("VERDICT: PRCHECKS ROUTE JUDGES EVERY PLANTED STATE", "logs/prchecks-route-probe.txt"),
    ("convicted: the old route turns a real 10-row table into no rows", "logs/prchecks-route-probe.txt"),
    ("VERDICT: WATCH TOOL V1 IDENTITY HOLDS", "logs/watch-identity-v1-vs-v2.txt"),
    ("32c78c59daf8", "logs/watch-identity-v1-vs-v2.txt"),
    ("b4da11cec5e7", "logs/watch-identity-v1-vs-v2.txt"),
    ("total def test_ delta: +10", "logs/test-delta-ca5b6120f-to-9c9aea4f0.txt"),
    ("VERDICT: TEST DELTA MEASURED AND SELF-CONSISTENT", "logs/test-delta-ca5b6120f-to-9c9aea4f0.txt"),
    ("control 3: the same delta read from the patch text instead of the trees", "logs/test-delta-ca5b6120f-to-9c9aea4f0.txt"),
    ("VERDICT: INSTRUMENT INCONSISTENT", "logs/count-test-delta-v1-selfconviction.txt"),
    ("states 12 | misjudged 0", "logs/body-assembler-selftest.txt"),
    ("VERDICT: BODY ASSEMBLER JUDGES EVERY PLANTED WORLD", "logs/body-assembler-selftest.txt"),
    ("no checkout was given", "logs/body-assembler-selftest.txt"),
    ("states 15 | misjudged 0", "logs/instrument-gate-selftest-9c9aea4f0.txt"),
    ("VERDICT: GATE JUDGES EVERY PLANTED STATE", "logs/instrument-gate-selftest-9c9aea4f0.txt"),
]


def norm(t):
    for k, v in ARROW.items():
        t = t.replace(k, v)
    return t


def attr_of(root, rel, name):
    p = subprocess.run(["git", "-C", root, "check-attr", name, "--", rel], capture_output=True, text=True)
    if p.returncode != 0 or ":" not in (p.stdout or ""):
        return "unknown"
    return p.stdout.strip().split(": ")[-1].strip() or "unknown"


def git_config(root, name):
    p = subprocess.run(["git", "-C", root, "config", "--get", name], capture_output=True, text=True)
    return (p.stdout or "").strip() if p.returncode == 0 else ""


def stored_bytes(root, rel, full):
    """The bytes git will store for this file, derived the way git derives them, and cross-checked against the index.

    On an autocrlf host `git checkout` rewrites every text file to CRLF, so a raw read of the working copy reports CR in
    files whose committed blobs are LF. Staging has not happened yet when this gate is asked to judge a pending commit,
    and reading the index for a file nobody staged would measure the PREVIOUS content and pass a record that no longer
    holds the number the write-up quotes. So the conversion is reproduced from the same two inputs git uses — the
    `text` attribute and `core.autocrlf` — folding CRLF to LF only for a path git treats as text, and the answer is
    checked against the index for every file that is clean in the worktree, which is where the real blob lives.
    """
    raw = open(full, "rb").read()
    text = attr_of(root, rel, "text")
    eol = attr_of(root, rel, "eol")
    autocrlf = git_config(root, "core.autocrlf").lower()
    # git's own order, not a guess: an explicit `text` attribute decides, `eol` implies text because it only means
    # something for a text file, and only when neither is set does core.autocrlf get to decide. Reading this wrong is
    # what made the first version of this route call a CRLF-smudged write-up "raw" and then disagree with the index.
    if text in ("set", "auto"):
        treated_as_text = True
    elif text == "unset":
        treated_as_text = False
    elif eol in ("lf", "crlf", "native"):
        treated_as_text = True
    else:
        treated_as_text = autocrlf in ("true", "input")
    normalised = raw.replace(b"\r\n", b"\n") if treated_as_text else raw
    route = "text→LF" if treated_as_text else "raw"
    if eol != "unspecified":
        route += ", eol=%s" % eol
    return normalised, route


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", required=True)
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--paths", help="file of repo-relative paths, one per line; skips git entirely (the selftest uses it)")
    a = ap.parse_args()
    if a.paths:
        out = open(a.paths, encoding="utf-8").read()
        paths = [x.strip().strip('"') for x in out.splitlines() if x.strip()]
    elif a.staged:
        subprocess.run(["git", "-C", a.wt, "add", "-A", "--", a.bundle], check=True)
        out = subprocess.run(["git", "-C", a.wt, "diff", "--cached", "--name-only"],
                             capture_output=True, text=True).stdout
        paths = [x.strip('"') for x in out.splitlines() if x.strip()]
    else:
        out = subprocess.run(["git", "-C", a.wt, "status", "--porcelain"],
                             capture_output=True, text=True).stdout
        paths = []
        for x in out.splitlines():
            if not x.strip():
                continue
            # `git status --porcelain` puts the two-column status in front of the path; `diff --cached --name-only` does not.
            p = x[3:] if len(x) > 3 and x[:2].strip() in {"M", "A", "D", "R", "??"} and not x.startswith("docs/") else x
            paths.append(p.strip('"'))
    inside, outside = [], []
    deleted = 0
    outside_deleted = []
    for p in paths:
        full = os.path.join(a.wt, p.replace("\\", "/"))
        if not os.path.isfile(full):
            deleted += 1
            if not p.startswith(a.bundle):
                outside_deleted.append(p)
            continue
        (inside if p.startswith(a.bundle) else outside).append((p, full))
    if outside_deleted:
        print("  DELETED OUTSIDE THE UNIT (a commit that removes a path it should not touch): %s"
              % ", ".join(outside_deleted))
    problems = 0
    print("SC-33 follow-up gate, %s" % datetime_stamp())
    print("== 1. scope")
    print("  tracked files under review: %d | inside the unit folder %d | outside %d | paths named but no longer on disk %d"
          % (len(inside) + len(outside), len(inside), len(outside), deleted))
    for p, _ in outside:
        print("  OUTSIDE %s" % p)
    problems += len(outside) + len(outside_deleted)
    print("== 2/3. bytes and compile")
    routes = set()
    for p, full in inside:
        raw, route = stored_bytes(a.wt, p, full)
        routes.add(route)
        cr = raw.count(b"\r")
        note = ""
        if cr:
            note = " | CR %d" % cr
            problems += 1
        if p.endswith(".py"):
            try:
                compile(raw.decode("utf-8"), p, "exec")
            except SyntaxError as e:
                note += " | SYNTAX ERROR line %s: %s" % (e.lineno, e.msg)
                problems += 1
        print("  %-96s %6d B | read from the %s%s" % (p, len(raw), route, note or " | clean"))
    print("  core.autocrlf on this host is %s, so a worktree read of a text file can show CR that never reaches a blob; "
          "byte counts above are of the bytes the commit will carry"
          % (subprocess.run(["git", "-C", a.wt, "config", "--get", "core.autocrlf"],
                            capture_output=True, text=True).stdout.strip() or "unset"))
    # A self-described conversion that nobody validated is the vacuous-tool failure this unit keeps hitting, so the
    # reproduction above is checked against git's own answer wherever the worktree and the index already agree — the
    # only paths where the index still holds the content under review.
    agree = checked = 0
    for p, full in inside:
        if subprocess.run(["git", "-C", a.wt, "diff", "--quiet", "--", p], capture_output=True).returncode != 0:
            continue
        idx = subprocess.run(["git", "-C", a.wt, "show", ":%s" % p], capture_output=True)
        if idx.returncode != 0:
            continue
        checked += 1
        if stored_bytes(a.wt, p, full)[0] == idx.stdout:
            agree += 1
        else:
            print("  CONVERSION MISMATCH %s | reproduced %d B | index %d B"
                  % (p, len(stored_bytes(a.wt, p, full)[0]), len(idx.stdout)))
    problems += checked - agree
    print("  conversion cross-checked against git's index on %d clean path(s): %d reproduced byte for byte"
          % (checked, agree))
    if checked == 0:
        # Disclosed, not hidden: the selftest drives a copied tree with no repository, so the only route that can
        # validate the reproduction is absent there. In the real staged run this line is a count of files.
        print("  NOTE no clean path in this checkout let the reproduction be compared, so section 2 is unvalidated in "
              "this run — the staged run over the real worktree is the one that certifies the bytes")
    print("== 4. provenance")
    for p, full in inside:
        if not p.endswith(".txt"):
            continue
        txt = norm(stored_bytes(a.wt, p, full)[0].decode("utf-8", "replace"))
        head = re.search(r"Head ([0-9a-f]{7,40})", txt)
        fname = re.findall(r"[0-9a-f]{9}", os.path.basename(p))
        if not head:
            print("  NO HEAD %s" % p)
            problems += 1
            continue
        for s in fname:
            if s not in txt and head.group(1)[:9] != s[:9]:
                print("  UNPINNED %s names %s in its filename, which the record never mentions" % (p, s))
                problems += 1
        print("  %-96s header head %s | filename shas %s" % (p, head.group(1)[:9], ",".join(fname) or "-"))
    print("== 5. every number the write-up quotes must be in the record it cites")
    doc = os.path.join(a.wt, a.bundle, "ci-repair-2026-12-17.md")
    dtxt = ""
    if not os.path.isfile(doc):
        print("  NO DOC %s" % doc)
        problems += 1
    else:
        dtxt = norm(open(doc, encoding="utf-8").read())
        miss = 0
        for token, rel in CLAIMS:
            rec = os.path.join(a.wt, a.bundle, rel)
            if not os.path.isfile(rec):
                print("  MISSING RECORD %s" % rel)
                miss += 1
                continue
            rtxt = norm(open(rec, encoding="utf-8", errors="replace").read())
            if token not in rtxt:
                print("  NOT IN RECORD  %-34s %r" % (rel, token))
                miss += 1
        print("  claims checked %d | absent from their record %d" % (len(CLAIMS), miss))
        problems += miss
        # The write-up cites files by basename. A `.txt` name must be a record this bundle actually ships; other
        # extensions may be repo or lane files, so they resolve against the worktree instead.
        bases = set()
        for root, _, files in os.walk(os.path.join(a.wt, a.bundle)):
            for f in files:
                bases.add(f)
        named = re.findall(r"`([A-Za-z0-9_./-]+\.(?:txt|md|py|ps1|yml|log))`", dtxt)
        # The lane folders live beside the checkout, not inside it. A name under one of them is resolved against the
        # parent directory, so a citation of the live lane log is still checked for existence rather than waved through.
        lanes = {"sc33-witness-build", "sc33-probe", "sc33-ci-fix"}
        lane_roots = [os.path.dirname(os.path.abspath(a.wt)),
                      os.path.dirname(os.path.dirname(os.path.abspath(a.wt)))]
        dangling = []
        for n in sorted(set(named)):
            base = os.path.basename(n)
            first = n.replace("\\", "/").split("/")[0]
            in_bundle = base in bases or os.path.isfile(os.path.join(a.wt, a.bundle, n))
            in_repo = os.path.isfile(os.path.join(a.wt, n.replace("\\", "/")))
            if first in lanes:
                rel = n.replace("\\", "/")
                hit = next((r for r in lane_roots if os.path.isfile(os.path.join(r, rel))), None)
                if hit:
                    print("  lane path (outside the repo, exists): %s -> %s" % (n, os.path.join(hit, rel)))
                else:
                    dangling.append(n + " (a lane path that exists beside neither the checkout nor its parent)")
            elif base.endswith(".txt") and not in_bundle:
                dangling.append(n + " (a .txt the bundle does not carry)")
            elif not in_bundle and not in_repo:
                dangling.append(n + " (named, but nowhere in the bundle or the worktree)")
        print("  files the write-up names: %d | unresolvable: %s"
              % (len(set(named)), ", ".join(dangling) if dangling else "none"))
        problems += len(dangling)
        # == 6. The write-up's count of planted states is proved against the shipped selftest's source, not against the
        # transcript that run produces (see the note on CLAIMS). ast, not a regex over the text: a state tuple split
        # across lines still counts once, and a comment mentioning "states" cannot inflate it.
        print("== 6. the state count the write-up gives must be the count the shipped selftest declares")
        st = os.path.join(a.wt, a.bundle, "scripts", "gate-followup-selftest.py")
        declared = None
        if not os.path.isfile(st):
            print("  NO SELFTEST %s" % st)
            problems += 1
        else:
            for node in ast.parse(open(st, encoding="utf-8").read()).body:
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.List) \
                        and any(getattr(t, "id", None) == "STATES" for t in node.targets):
                    declared = len(node.value.elts)
            if declared is None:
                print("  NO STATES LIST in scripts/gate-followup-selftest.py")
                problems += 1
            else:
                m = re.search(r"through ([a-z]+|\d+) planted states - ([a-z]+|\d+) defects", dtxt)
                said = word_num(m.group(1)) if m else None
                said_defects = word_num(m.group(2)) if m else None
                if not m:
                    print("  NO STATE COUNT in the write-up (it must say how many states the gate is driven through)")
                    problems += 1
                elif said != declared or said_defects != declared - 1:
                    print("  COUNT DRIFT the write-up says %s states and %s defects, the shipped selftest declares %d"
                          % (m.group(1), m.group(2), declared))
                    problems += 1
                else:
                    print("  states declared by the source %d | defects %d | the write-up says the same"
                          % (declared, declared - 1))
    print("== shipped-tool digests (the pin is the digest the write-up names, so the gate hashes the file it ships)")
    # Each pin below was read off the write-up's own sentence. What the gate measures is the file: a tool that no longer
    # matches its pin has to be disclosed in the document before the set can be committed.
    for name, want in (("scripts/arm-sc33.ps1", "61e863e605ba"),
                       ("scripts/arm-sc33-prefix-d35871649.ps1", "ea5df3a223ac"),
                       # Two watcher digests are pinned, because the bundle ships both texts on purpose: the fix moved
                       # `watch-ci.py`, and the version that produced logs/watch-ci-ca5b6120f.txt had to stay readable to
                       # keep that older claim re-runnable. Its bytes are the copy named below, proved byte-identical to
                       # the original by logs/watch-identity-v1-vs-v2.txt.
                       ("scripts/watch-ci.py", "32c78c59daf8"),
                       ("scripts/watch-ci-v1-prchecks-blind.py", "b4da11cec5e7"),
                       ("scripts/watch-ci-pinned-d35871649.py", "9ce9902dd173"),
                       ("scripts/prove-2487-landing.py", "8642f1037929"),
                       ("scripts/prove-cherry-pick.py", "8079d309ce31"),
                       ("scripts/record-main-ci.py", "90efed7aeaaa"),
                       ("scripts/count-test-delta.py", "d02886b37bd5"),
                       ("scripts/record-vercel-attribution.py", "9dd85eb36c71"),
                       ("scripts/probe-watch-prchecks-route.py", "10b5f00078ae"),
                       ("scripts/patch-pr-body-checks.py", "02ea27e3a29f"),
                       ("scripts/check-dirty-scope.py", "b98d804a9251")):
        full = os.path.join(a.wt, a.bundle, name)
        d = hashlib.sha256(stored_bytes(a.wt, os.path.join(a.bundle, name).replace("\\", "/"), full)[0]
                           .replace(b"\r\n", b"\n")).hexdigest()[:12]
        ok = d == want
        problems += 0 if ok else 1
        print("  %-42s sha %s | %s" % (name, d, "as the write-up says" if ok else "DRIFT from the claimed " + want))
    art = os.path.join(a.wt, a.bundle, "scripts/arm-sc33-prefix-d35871649.ps1")
    blob = subprocess.run(["git", "-C", a.wt, "show", "d35871649:%s/scripts/arm-sc33.ps1" % a.bundle],
                          capture_output=True)
    if blob.returncode != 0:
        # A disclosed skip, not a silent one: the digest line above is what binds the artifact to ea5df3a223ac, and a
        # tree without that commit (the selftest's temp copy) simply cannot answer the plumbing question.
        print("  blob check skipped: this checkout cannot read d35871649, so only the digest line binds the artifact")
    else:
        same = blob.stdout == open(art, "rb").read()
        print("  the artifact equals d35871649's committed arm-sc33.ps1: %s" % same)
        problems += 0 if same else 1
    print("files gated %d | problems %d" % (len(inside), problems))
    print("VERDICT: %s" % ("STAGED FILES CLEAN" if problems == 0 else "GATE REFUSES THIS COMMIT"))
    return 1 if problems else 0


def datetime_stamp():
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())

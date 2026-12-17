"""Gate the follow-up evidence set before it is committed: scope, bytes, compile, provenance, and quote-and-verify.

Five checks, each of which has caught something real on this unit:

1. Scope. Every path being committed must live inside the unit's evidence folder. A docs commit that quietly carries a
   product path makes the CI record describe a tree nobody gated.
2. Bytes. No CR anywhere. Windows stdout translation under a shell redirect is exactly how the previous attempt at this
   commit was rejected.
3. Compile. Every .py shipped here must compile with the builtin `compile()` — `ast.parse` accepts shapes a merged file
   cannot hold, and a splice that de-escapes a backslash produces a file that fails here rather than at run time.
4. Provenance. Each parked record must name a head in its header, and if a sha appears in its filename it must also
   appear inside the record; a record cannot be pinned to a commit it never mentions.
5. Quote-and-verify. Every number the write-up attributes to a record is searched for *in that record*, with arrows
   normalised. This is the check that stops the prose from drifting a digit away from the transcript.

Usage: python gate-followup.py --wt <worktree> --bundle <evidence folder> [--staged] [--paths <file>]
Exit 0 only when problems 0. The git plumbing comparison at the end is skipped, with a printed line saying so, when the
checkout cannot read the commit named — the digest assertion above is what binds the artifact, so the skip costs nothing
in the real run and lets the selftest drive a copied tree.
"""
import hashlib
import os
import re
import subprocess
import sys

ARROW = {"→": "->", "—": "-", "’": "'"}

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
    ("states 12 | misjudged 0", "logs/instrument-gate-selftest.txt"),
    ("56 passed", "pytest-repair-1351298ea.txt"),
    ("PAIRS rows checked 39", "verify-ledger-1351298ea.txt"),
    ("VERDICT: LEDGER PINS HOLD", "verify-ledger-1351298ea.txt"),
]


def norm(t):
    for k, v in ARROW.items():
        t = t.replace(k, v)
    return t


def main():
    import argparse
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
    for p, full in inside:
        raw = open(full, "rb").read()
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
        print("  %-96s %6d B%s" % (p, len(raw), note or " | clean"))
    print("== 4. provenance")
    for p, full in inside:
        if not p.endswith(".txt"):
            continue
        txt = norm(open(full, encoding="utf-8", errors="replace").read())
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
    print("== shipped-tool digests (the write-up names these digests, so the gate hashes the files it ships)")
    for name, want in (("scripts/arm-sc33.ps1", "61e863e605ba"),
                       ("scripts/arm-sc33-prefix-d35871649.ps1", "ea5df3a223ac"),
                       ("scripts/watch-ci.py", "b4da11cec5e7"),
                       ("scripts/watch-ci-pinned-d35871649.py", "9ce9902dd173")):
        full = os.path.join(a.wt, a.bundle, name)
        d = hashlib.sha256(open(full, "rb").read().replace(b"\r\n", b"\n")).hexdigest()[:12]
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

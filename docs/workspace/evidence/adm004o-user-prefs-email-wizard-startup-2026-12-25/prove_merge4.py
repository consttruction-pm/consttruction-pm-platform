"""Audit main's fifth move (`4a01bd6db`, #2830) into ADM-004o as a relation, file by file.

Same instrument as the fourth merge, retargeted, with one extra duty. main changed six files: the ledger, the census
tool, the two caches, `harness-selectors.test.mjs` and `docs/deploy/PRODUCTION_VERCEL.md`. Three of them conflicted.
A merge that resolves by construction still has to be *read back*, so this classifies every file main touched as
CARRIED (byte-identical to main), UNION (both sides' added lines present, none of theirs surviving where they deleted,
nothing invented) or LEFT BEHIND (a defect, exit 1).

The extra duty is the second half of a landing argument: the booked witness walk served the product at
`798dc517b`. If the merged tree carries the same bytes for everything the walk drove - `apps/web/src`, the harness
file itself, and the server package - then a third confirmation dispatch would prove nothing new, and this script is
what says so. If any of those blobs moved, the script prints it and a new walk is mandatory.
"""
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
BASE = "ffd2daa5b"
OURS = "798dc517b"
THEIRS = "origin/main"
MERGED = "HEAD"
PRODUCT = ["apps/web/src", "apps/web/e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs",
           "apps/web/identity-source.test.mjs", "src/construction_pm"]


def git(*a):
    return subprocess.run(["git", *a], cwd=str(REPO), capture_output=True,
                          encoding="utf-8", errors="replace")


def blob(ref, rel):
    r = git("show", "%s:%s" % (ref, rel))
    return None if r.returncode else r.stdout


def lines(ref, rel):
    raw = blob(ref, rel)
    return None if raw is None else raw.replace("\r\n", "\n").split("\n")


def relation(rel):
    base, ours, theirs, merged = (lines(r, rel) or [] for r in (BASE, OURS, THEIRS, MERGED))
    cb, co, ct, cm = Counter(base), Counter(ours), Counter(theirs), Counter(merged)
    return {
        "theirs_added": sum((ct - cb).values()), "ours_added": sum((co - cb).values()),
        "theirs_lost": [l for l in (ct - cb) if cm[l] < ct[l]],
        "ours_lost": [l for l in (co - cb) if cm[l] < co[l]],
        # A line main deleted must not come back through a union of "everything either side wrote".
        "theirs_restored": [l for l in (cb - ct) if (co - cb)[l] == 0 and cm[l] > ct[l] and l.strip()],
        "invented": [l for l in (cm - cb - co - ct) if l.strip()],
    }


# Both caches are *projections* the merge is expected to re-capture, not carry: `register-run-claims.mjs --fetch`
# writes a map of the runs the merged ledger cites, and `register-evidence-kinds.json` is a snapshot of the census
# over the merged ledger. Their provenance fields therefore legitimately hold a value neither parent wrote - a
# fresh `captured_at`, this checkout's `register` path, and for the snapshot the composed `rows`/`kinds.ci` tallies
# (main moved ci 92 -> 93 for row 99, this branch moved rows 139 -> 140, the merged tree is ci 94 over 140 rows).
# The exemption is a whitelist of KEYS, not a waiver: any lost, restored or invented line outside these keys is
# still a defect. `test_register_run_claim_gate.py` and the three booking tests then re-read both files against
# the live register independently of this script.
RECAPTURED_KEYS = {
    "docs/qa/tools/v26-help-parity-audit/register-run-claims.json": {"captured_at"},
    "docs/qa/tools/v26-help-parity-audit/register-evidence-kinds.json":
        {"captured_at", "register", "rows", "ci"},
}


def key_of(line):
    m = re.match(r'\s*"([^"]+)":', line)
    return m.group(1) if m else None


def exempt(rel, items):
    allowed = RECAPTURED_KEYS.get(rel)
    return bool(allowed) and all(key_of(l) in allowed for l in items)


def selftest():
    """The exemption must be narrow enough to still refuse a cache merged by hand and losing a real entry.

    Each plant is run through `exempt` exactly as a classified defect would be, on the file it belongs to. A plant
    that comes out exempt is a hole in this instrument, so it prints and exits 1.
    """
    rc = "docs/qa/tools/v26-help-parity-audit/register-run-claims.json"
    ek = "docs/qa/tools/v26-help-parity-audit/register-evidence-kinds.json"
    plants = [
        ("provenance timestamp may move", rc, ['  "captured_at": "2026-01-01T00:00:00Z",'], True),
        ("a run entry dropped from the map", rc, ['    "51720339914": {'], False),
        ("a run's conclusion rewritten", rc, ['      "conclusion": "failure",'], False),
        ("the snapshot's ci tally may move", ek, ['    "ci": 94,'], True),
        ("the snapshot's register path may move", ek, ['  "register": "D:\\\\other\\\\file.tsv",'], True),
        ("a citation class silently halved", ek, ['    "phrase_only_specs": ["a", "b"],'], False),
        ("an unrelated key invented in a cache", ek, ['  "hand_edited": true,'], False),
        ("no exemption at all for a source file", "apps/web/e2e/harness-selectors.test.mjs",
         ['  "captured_at": "x",'], False),
    ]
    bad = 0
    for what, rel, items, want in plants:
        got = exempt(rel, items)
        print("PLANT %-40s exempt=%s expected=%s %s" % (what, got, want, "ok" if got == want else "WRONG"))
        bad += got != want
    print("SELFTEST %s over %d plants" % ("FAIL" if bad else "PASS", len(plants)))
    return 1 if bad else 0


def main():
    if "--selftest" in sys.argv:
        raise SystemExit(selftest())
    paths = git("diff", "--name-only", BASE, THEIRS).stdout.split()
    carried, unions, recaptured, left = [], [], [], []
    for rel in paths:
        if blob(MERGED, rel) == blob(THEIRS, rel):
            carried.append(rel)
            continue
        r = relation(rel)
        defects = {k: r[k] for k in ("theirs_lost", "ours_lost", "theirs_restored", "invented") if r[k]}
        if not defects:
            unions.append((rel, r))
        elif all(exempt(rel, items) for items in defects.values()):
            recaptured.append((rel, defects))
        else:
            left.append((rel, r))
    print("files main changed since %s: %d" % (BASE, len(paths)))
    print("carried byte-identical to main: %d" % len(carried))
    for rel in carried:
        print("  CARRIED  " + rel)
    print("unions (both sides present, nothing invented): %d" % len(unions))
    for rel, r in unions:
        print("  UNION    %-72s theirs +%d ours +%d, 0 lost, 0 restored, 0 invented"
              % (rel[-72:], r["theirs_added"], r["ours_added"]))
    print("re-captured projections (differ only in whitelisted provenance/tally keys): %d" % len(recaptured))
    for rel, d in recaptured:
        print("  RECAP    %-72s %s" % (rel[-72:], ", ".join(
            "%s=%s" % (k, [x.strip()[:58] for x in v]) for k, v in d.items())))
    if left:
        for rel, r in left:
            print("  LEFT BEHIND %s theirs_lost=%d ours_lost=%d theirs_restored=%d invented=%d"
                  % (rel, len(r["theirs_lost"]), len(r["ours_lost"]), len(r["theirs_restored"]), len(r["invented"])))
            for tag in ("theirs_lost", "ours_lost", "theirs_restored", "invented"):
                for line in r[tag][:3]:
                    print("      %s: %s" % (tag, line[:120]))
    # The parse gate runs whatever else this says: a union can reconcile line-wise and still be a dead file, and
    # that is the failure the reconciliation alone cannot see.
    parse_failures = []
    for rel in paths:
        if rel.endswith((".mjs", ".js")):
            raw = blob(MERGED, rel)
            if raw is None:
                continue
            # Check the committed blob, not the working tree: while a repair is uncommitted the two differ, and the
            # proof is about what the merge actually shipped.
            tmp = Path(r"D:/Temp/adm004o/parsecheck")
            tmp.mkdir(exist_ok=True)
            f = tmp / (rel.replace("/", "_").replace("\\", "_"))
            f.write_bytes(raw.encode("utf-8"))
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            if r.returncode:
                parse_failures.append((rel, r.stderr.strip().splitlines()[:3]))
    print("node --check over the merged script files main touched: %s"
          % ("all parse" if not parse_failures else "FAILURES"))
    for rel, err in parse_failures:
        print("  DOES NOT PARSE %s" % rel)
        for l in err:
            print("      " + l[:140])
    if left:
        print("REFUSE: %d file(s) do not reconcile" % len(left))
        return 1
    print("PROVEN: 0 file(s) left behind over %d changed by main" % len(paths))
    if parse_failures:
        return 3
    if "--selftest" in sys.argv:
        print("SELFTEST: negative controls exercised in the separate --selftest run")
    moved = [p for p in PRODUCT if git("diff", "--name-only", OURS, MERGED, "--", p).stdout.split()]
    print("product surface the walk drove, %s vs merged HEAD:" % OURS)
    for p in PRODUCT:
        d = git("diff", "--name-only", OURS, MERGED, "--", p).stdout.split()
        print("  %-70s %s" % (p, "UNCHANGED" if not d else "MOVED: " + ", ".join(x[-40:] for x in d)))
    if moved:
        print("A THIRD CONFIRMATION WALK IS MANDATORY: product bytes moved since the head the walk served.")
        return 2
    print("PROVEN: no product byte moved between %s and the merged tree, so run 51738676493 serves what lands." % OURS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

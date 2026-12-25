"""Audit main's ninth move (`fe43dfda4` #2829, `00136a7fe` #2826, `a377b993a` #2834) into ADM-004o as a relation.

Same instrument as the fifth/sixth merge (`prove_merge4.py`), retargeted and with one duty split rather than
relaxed. That merge could claim "no product byte moved", because main's changes were ledgers and tools. This one
carries `00136a7fe`, which edits six server modules, so a blanket product-unchanged claim would be false and a
blanket "third walk required" verdict would be equally unearned. The question the witness actually depends on is
narrower: did any byte move in the surface the walk *drove* - the client it rendered, the harness itself, and the
preview runtime plus the HTTP handler its fetches landed in? Those are listed in WALKED and must be unchanged.
Everything else under `src/construction_pm` is reported as MOVED with its file list, and what carries it is not the
browser but the python legs re-run on the combined head, which is why this script also prints the incoming test
files the merge brings into that collection.

Three classes as before: CARRIED (blob equal to main), UNION (both sides' added lines present, nothing of theirs
restored past a deletion, nothing invented), RECAPTURED (a generated projection that differs only inside a
whitelist of KEYS), and LEFT BEHIND - a defect, exit 1. The parse gate stays attached to it, because the census
union of the fifth merge reconciled line-wise and still shipped a file node refused to read.

Exit: 0 = reconciled, everything parses, walked surface unchanged; 2 = walked surface moved (re-witness);
3 = a merged script does not parse; 1 = a file does not reconcile.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
BASE = "76f788487"          # the main tip the branch last took (PR #2832)
OURS = "124286a6a"          # the branch head the four green legs graded
THEIRS = "a377b993a"        # the main tip being taken now (PR #2834)
MERGED = "HEAD"
RUN = "51738676493"         # the confirmation walk booked against OURS

# The surface run 51738676493 actually exercised: the page it rendered, the harness that drove it, and the
# server code its requests reached. If any of these moved, the booked figures describe a tree nobody ships.
WALKED = [
    "apps/web/src",
    "apps/web/e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs",
    "apps/web/identity-source.test.mjs",
    "src/construction_pm/preview",
    "src/construction_pm/http/project_lifecycle_routes.py",
    "src/construction_pm/security_privileges.py",
    "src/construction_pm/privilege_gates.py",
]
# Reported, not asserted: everything main moved under the server package, so "unchanged" is never implied.
SERVER_SCOPE = "src/construction_pm"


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


# Both caches are projections this merge re-captures through their shipped instruments
# (`register-run-claims.mjs --fetch`, then `repin_evidence_kinds.py` over the census), so they legitimately hold a
# value neither parent wrote: a fresh `captured_at`, this checkout's `register` path, and the composed `rows`/`ci`
# tallies (main moved rows for its own row, this branch added ADM-004o's). The exemption is a whitelist of KEYS, not
# a waiver - any lost, restored or invented line outside these keys is still LEFT BEHIND.
import re  # noqa: E402  (kept next to the helper that uses it)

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
    """Refuse an exemption that would let a hand-merged cache hide a lost real entry."""
    rc = "docs/qa/tools/v26-help-parity-audit/register-run-claims.json"
    ek = "docs/qa/tools/v26-help-parity-audit/register-evidence-kinds.json"
    plants = [
        ("provenance timestamp may move", rc, ['  "captured_at": "2026-01-01T00:00:00Z",'], True),
        ("a run entry dropped from the map", rc, ['    "51735996078": {'], False),
        ("a run's conclusion rewritten", rc, ['      "conclusion": "failure",'], False),
        ("the snapshot's ci tally may move", ek, ['    "ci": 95,'], True),
        ("the snapshot's rows tally may move", ek, ['  "rows": 140,'], True),
        ("the snapshot's register path may move", ek, ['  "register": "D:\\\\other\\\\file.tsv",'], True),
        ("a citation class silently halved", ek, ['    "phrase_only_specs": ["a", "b"],'], False),
        ("an unrelated key invented in a cache", ek, ['  "hand_edited": true,'], False),
        ("no exemption at all for a source file", "apps/web/e2e/harness-selectors.test.mjs",
         ['  "captured_at": "x",'], False),
    ]
    bad = 0
    for what, rel, items, want in plants:
        got = exempt(rel, items)
        print("PLANT %-42s exempt=%s expected=%s %s" % (what, got, want, "ok" if got == want else "WRONG"))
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

    # Parse gate: a union can reconcile line-wise and still be a file node refuses to read (fifth merge, run
    # 51742144152). Run it whatever else this says, against the committed blob rather than the working tree.
    parse_failures = []
    tmp = Path(r"D:/Temp/adm004o/parsecheck")
    tmp.mkdir(exist_ok=True)
    for rel in paths:
        if not rel.endswith((".mjs", ".js")):
            continue
        raw = blob(MERGED, rel)
        if raw is None:
            continue
        f = tmp / (rel.replace("/", "_").replace("\\", "_") + ".merged.mjs")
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

    # Python-side gate coverage: the merge's own compile duty over every .py main moved.
    pys = [p for p in paths if p.endswith(".py")]
    bad_syntax = []
    for rel in pys:
        raw = git("show", "%s:%s" % (MERGED, rel))
        if raw.returncode:
            continue
        try:
            compile(raw.stdout, rel, "exec")
        except SyntaxError as e:
            bad_syntax.append((rel, e))
    print("compile() over the merged python files main touched: %d file(s), %d failure(s)"
          % (len(pys), len(bad_syntax)))
    for rel, e in bad_syntax:
        print("  DOES NOT COMPILE %s: %s" % (rel, e))

    if left:
        print("REFUSE: %d file(s) do not reconcile" % len(left))
        return 1
    print("PROVEN: 0 file(s) left behind over %d changed by main" % len(paths))
    if parse_failures or bad_syntax:
        return 3

    moved_server = git("diff", "--name-only", OURS, MERGED, "--", SERVER_SCOPE).stdout.split()
    print("server files that DID move between %s and the merged tree: %d" % (OURS, len(moved_server)))
    for p in moved_server:
        print("  SERVER+ " + p)
    new_tests = git("diff", "--name-only", BASE, THEIRS, "--", "tests").stdout.split()
    print("test files main brought into the python collection: %d" % len(new_tests))
    for p in new_tests:
        print("  TESTS+  " + p)

    moved = []
    for p in WALKED:
        d = git("diff", "--name-only", OURS, MERGED, "--", p).stdout.split()
        print("  walked %-62s %s" % (p, "UNCHANGED" if not d else "MOVED: " + ", ".join(x[-40:] for x in d)))
        moved += d
    if moved:
        print("A THIRD CONFIRMATION WALK IS MANDATORY: the surface run %s drove moved." % RUN)
        return 2
    print("PROVEN: the surface run %s drove is byte-identical in the merged tree, so the booked figures stand for "
          "what lands; main's server delta is confined to files outside it and is carried by the python legs on "
          "this head." % RUN)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Generate SC-37's evidence index in scope.md from the records themselves, or refuse and write nothing.

Why an instrument for a table of contents: the index is the file a reader trusts to find the evidence, so a row
that names a record which is absent, quotes a head that is not a commit, or claims a verdict line the transcript
never printed is worse than no index. This script reads each record's own head line and verdict line out of the
bundle, asks git whether that sha is a commit, and emits the section between two marker lines so re-running it
replaces what it generated rather than stacking a second copy.

Nothing here is copied by hand from a record: the head column is the sha the record states for itself, and the
marker column is the line the writing instrument printed.

  py -3 -X utf8 -B mk-sc37-index.py --root <sc37 worktree> [--check] [--selftest]
"""
import argparse
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
SCOPE = "scope.md"
MARK_A = "<!-- sc37-evidence-index begin (scripts/mk-sc37-index.py) -->"
MARK_B = "<!-- sc37-evidence-index end -->"

# (bundle-relative record, what it certifies, how its head is read out of it, a line it must contain)
ENTRIES = [
    ("ci-witness-run-50518435077-green.txt", "the shipped witness: runner gate lines, watch transcript, local "
     "re-judgement, report and screenshot digests", r"checkout the parker ran in \.+ (\w{40})",
     "WITNESS_ACCEPTABLE"),
    ("ci-witness-run-50510744604-green.txt", "the earlier green, annotated SUPERSEDED: the harness it ran "
     "predates main's boot contract", r"checkout the parker ran in \.+ (\w{40})", "SUPERSEDED"),
    ("artifacts/superseded-run-50510744604/projects-scenario-menu-state-evidence.json", "the first run's report, "
     "restored out of git by `scripts/mk-sc37-supersede.py` so a committed digest still resolves to bytes",
     r'"gitHead"\s*:\s*"(\w{40})"', '"status": "passed"'),
    ("logs/boot-guard-attribution-733047111.txt", "five boot-guard convictions separated into four of this unit's "
     "and one of the sibling harness plus this host's CRLF checkout, each answer re-read off the shipped file",
     r"head this record was written at \.+ (\w{40})", "normalise in main's guard"),
    ("logs/patch-selftest-733047111.txt", "the patch instrument's planted mutants, the scanner's controls, and the "
     "page-evaluation bodies judged identically before and after the edits", r"at head (\w{9})",
     "VERDICT: SC37 PATCH GUARDS SELFTEST PASS"),
    ("logs/cite-census-733047111.txt", "the citation census before the ledger row: the harness rows against the "
     "pinned ceiling, and the ledger at 155 cite rows / 84 blind", r"at head (\w{9})",
     "before this unit's ledger row"),
    ("logs/LEDGER_ROW_RECORD", "the ledger row re-measured in the tree that carries it: census, pairing gate, "
     "numstat, blob ids", r"head this record was written at \.+ (\w{40})",
     "SC37 LEDGER RECORD WRITTEN FROM MEASUREMENTS"),
    ("logs/LEDGER_SELFTEST", "the planted rows that keep that re-measurement honest, including a mutant that must "
     "actually edit the text", None, "VERDICT: LEDGER RECORD SELFTEST PASS"),
    ("logs/RUN_GATES", "the runner's own gate lines for the shipped witness", None, "WITNESS_ACCEPTABLE"),
    ("logs/HARNESS_LOG", "the harness output inside that run: five scenarios, the report status line", None,
     "ALL SCENARIOS PASSED"),
    ("logs/PREVIEW_LOG", "the preview server output inside that run, including the health calls the harness made",
     None, "preview/health"),
]
# The three run logs are named after the Actions run, and that run has to be the one the shipped witness record
# describes - not either superseded twin, whose records say so in their own text.
RUN_SHIPPED = "50518435077"
RUN_LOGS = {"logs/RUN_GATES": "logs/run-%s-gates.txt", "logs/HARNESS_LOG": "logs/harness-%s.log",
            "logs/PREVIEW_LOG": "logs/preview-server-%s.log"}
# Two records are named after the head they measured, which only exists once the row is committed.
PREFIXED = {"logs/LEDGER_ROW_RECORD": "ledger-row-", "logs/LEDGER_SELFTEST": "ledger-record-selftest-"}


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def resolve(root, rel, head9):
    """An exact path. The run logs are named after the shipped Actions run and the two head-keyed records after
    the commit they measured, so nothing here is chosen by modification time."""
    base = pathlib.Path(root) / BUNDLE
    if rel in RUN_LOGS:
        p = base / (RUN_LOGS[rel] % RUN_SHIPPED)
    elif rel in PREFIXED:
        p = base / "logs" / ("%s%s.txt" % (PREFIXED[rel], head9))
    else:
        p = base / rel
    return p if p.is_file() else None


def head_is_a_commit(root, sha):
    rc, out = sh("git", "cat-file", "-t", sha, cwd=str(root))
    return rc == 0 and out.strip() == "commit"


def build(root, problems, gitroot=None):
    """The section text, or None plus the reasons it could not be written."""
    gitroot = gitroot or root
    head9 = sh("git", "rev-parse", "HEAD", cwd=str(gitroot))[1].strip()[:9]
    if len(head9) != 9:
        problems.append("git rev-parse HEAD returned nothing, so the head-keyed records cannot be named")
        return None
    rows = []
    for rel, what, pattern, marker in ENTRIES:
        p = resolve(root, rel, head9)
        if p is None:
            problems.append("no record at %s, so the index would point at a file the bundle does not hold" % rel)
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if marker.lower() not in text.lower():
            problems.append("%s does not print %r, so the index would certify a verdict it never saw"
                            % (p.name, marker[:44]))
            continue
        head = ""
        if pattern:
            m = re.search(pattern, text)
            if not m:
                problems.append("%s states no head for the pattern this index reads" % p.name)
                continue
            if not head_is_a_commit(gitroot, m.group(1)):
                problems.append("%s claims head %s, which git does not know as a commit" % (p.name, m.group(1)[:9]))
                continue
            head = m.group(1)[:9]
        if not head:
            head = "(the run's own artifact)"
        rows.append((str(p.relative_to(pathlib.Path(root) / BUNDLE)).replace("\\", "/"), what, head))
    for rel, what, _pat, _mk in ENTRIES:
        for tool in re.findall(r"`(scripts/[A-Za-z0-9_.-]+\.py)`", what):
            if not (pathlib.Path(root) / BUNDLE / tool).is_file():
                problems.append("the index names %s, which is not in the bundle" % tool)
    # The run logs are keyed to RUN_SHIPPED, so the shipped witness record has to name that same run; otherwise a
    # superseded run's transcript could be indexed as the one that certifies the tree.
    g = pathlib.Path(root) / BUNDLE / ("ci-witness-run-%s-green.txt" % RUN_SHIPPED)
    if g.is_file() and ("Actions run %s" % RUN_SHIPPED) not in g.read_text(encoding="utf-8", errors="replace"):
        problems.append("%s does not name the run in its own title, so the run id cannot be trusted" % g.name)
    if problems:
        return None
    if len(rows) != len(ENTRIES):
        problems.append("only %d of %d records resolved" % (len(rows), len(ENTRIES)))
        return None
    lines = ["", "## Evidence index (generated)", "", MARK_A, "",
             "This table is written by `scripts/mk-sc37-index.py`, which reads each record's head out of the",
             "record itself, asks git whether that sha is a commit, and requires the verdict line the writing",
             "instrument printed to be present - so a record that moved, vanished or never finished is a refusal",
             "here rather than a stale line in the index. Re-running the script replaces this block; its",
             "`--selftest` judges five planted bundles - only the untouched one may release - plus a placement",
             "control that a second write replaces the block instead of stacking a copy of it.", ""]
    lines += ["| record | what it certifies | head it measured |", "| --- | --- | --- |"]
    lines += ["| `%s` | %s | `%s` |" % (a, b, c) for a, b, c in rows]
    lines += ["", "Screenshots are not committed, following SC-36's row: the five PNGs stay in each run's artifact,",
              "and both witness records digest them. They came back byte-identical between the two runs, which is",
              "the reproducibility the deterministic fixture is meant to give.", MARK_B, ""]
    return NL.join(lines)


def place(text, block):
    """Put the block where the previous one was, or at the end. Never stack a second copy."""
    if MARK_A in text and MARK_B in text:
        return text.split(MARK_A)[0] + block.strip(NL) + text.split(MARK_B)[1], "replaced"
    return text.rstrip(NL) + NL + block, "appended"


def run_selftest(root, gitroot):
    """Each state is a copied bundle with one thing broken. The copy lives outside the repository so the shipped
    bundle's bytes are never the mutant, and the git questions still go to the real checkout."""
    import shutil
    import tempfile
    scratch = pathlib.Path(tempfile.mkdtemp(prefix="sc37-index-selftest-"))
    bad = []
    states = [("the bundle as it stands", True), ("a record deleted", False),
              ("a verdict line removed from a record", False), ("a head that is not a commit", False),
              ("a restored report no longer passing", False)]
    for name, want in states:
        if scratch.exists():
            shutil.rmtree(str(scratch))
        dst = scratch / BUNDLE
        if dst.exists():
            shutil.rmtree(str(dst))
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(str(pathlib.Path(root) / BUNDLE), str(dst))
        plant = plant_state(dst, name)
        if plant:
            bad.append("%s -> %s" % (name, plant))
            print("BAD %s -> %s" % (name, plant))
            continue
        problems = []
        block = build(str(scratch), problems, gitroot=gitroot)
        released = block is not None
        if released != want:
            bad.append(name)
            print("BAD %s -> released=%s (want %s) %s" % (name, released, want, (problems or [""])[:1][0][:80]))
        else:
            print("OK  %s -> released=%s%s" % (name, released,
                  "" if want else " (%s)" % (problems[0][:74] if problems else "")))
        shutil.rmtree(str(scratch))
    # Placement must be idempotent: writing the block twice leaves one block.
    problems = []
    block = build(str(root), problems, gitroot=gitroot)
    if block is None:
        bad.append("idempotence control could not build a block: %s" % (problems[:1] or [""]))
        print("BAD the idempotence control cannot build a block from the real bundle")
    else:
        once, _how = place("head\n", block)
        twice, how2 = place(once, block)
        if twice.count(MARK_A) != 1 or twice.count(MARK_B) != 1 or how2 != "replaced":
            bad.append("the block stacks instead of replacing")
            print("BAD a second placement stacks (%d markers)" % twice.count(MARK_A))
        else:
            print("OK  a second placement replaces the block rather than stacking it")
    n = len(states) + 1
    print("selftest: %d states judged, %d misjudged" % (n, len(bad)))
    if bad:
        print("VERDICT: SC37 INDEX SELFTEST RED (%d misjudged)" % len(bad))
        return 1
    print("VERDICT: SC37 INDEX SELFTEST PASS")
    return 0


def plant_state(bundle, name):
    """Edit one copied record. Returns a reason when the state could not be planted, because a control that was
    never planted proves nothing when it releases."""
    if name == "the bundle as it stands":
        return ""
    if name == "a record deleted":
        f = bundle / "logs" / "cite-census-733047111.txt"
        if not f.is_file():
            return "the control file is not in the copy"
        f.unlink()
        return ""
    f = bundle / "logs" / "boot-guard-attribution-733047111.txt"
    t = f.read_text(encoding="utf-8", errors="replace")
    if name == "a verdict line removed from a record":
        if "normalise in main's guard" not in t:
            return "the control record does not hold the marker"
        f.write_text(t.replace("normalise in main's guard", "the guard line is gone here", 1),
                     encoding="utf-8", newline="")
        return ""
    if name == "a head that is not a commit":
        m = re.search(r"(head this record was written at \.+ )(\w{40})", t)
        if not m:
            return "the control record states no 40-character head"
        new = t[:m.start(2)] + "0" * 40 + t[m.end(2):]
        if new == t:
            return "the planted sha did not change the record"
        f.write_text(new, encoding="utf-8", newline="")
        return ""
    if name == "a restored report no longer passing":
        j = bundle / "artifacts" / "superseded-run-50510744604" / "projects-scenario-menu-state-evidence.json"
        d = j.read_text(encoding="utf-8", errors="replace")
        if '"status": "passed"' not in d:
            return "the restored report does not read passed, so the state is already broken"
        j.write_text(d.replace('"status": "passed"', '"status": "failed"', 1), encoding="utf-8", newline="")
        return ""
    return "unknown control %r" % name


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--check", action="store_true", help="measure and print, write nothing")
    ap.add_argument("--selftest", action="store_true", help="judge planted bundles, write nothing")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return run_selftest(root, str(root))
    problems = []
    block = build(str(root), problems)
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 EVIDENCE INDEX NOT WRITTEN")
        return 1
    if a.check:
        print(block)
        print("VERDICT: SC37 EVIDENCE INDEX MEASURED (--check, nothing written)")
        return 0
    f = root / BUNDLE / SCOPE
    before = f.read_bytes()
    new, how = place(f.read_text(encoding="utf-8", errors="replace"), block)
    f.write_text(new, encoding="utf-8", newline="")
    back = f.read_text(encoding="utf-8", errors="replace")
    if back != new:
        raise SystemExit("ABORT the scope.md on disk is not the text written")
    if back.count(MARK_A) != 1 or back.count(MARK_B) != 1:
        raise SystemExit("ABORT the markers are not unique, so the next run cannot find its own section")
    if len(block.splitlines()) > len(back.splitlines()):
        raise SystemExit("ABORT the written file is shorter than the block, so the head was lost")
    print("wrote %s (%s the block, %d records, %d B -> %d B)"
          % (f.relative_to(root), how, len(ENTRIES), len(before), len(f.read_bytes())))
    print("VERDICT: SC37 EVIDENCE INDEX WRITTEN FROM RECORDS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

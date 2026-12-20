"""Measure SC-37's local-only scratch folder, so "nothing local-only is left" can be checked rather than asserted.

The unit's charter keeps drafts, run transcripts and mutant copies out of the repository: they live in
`%LOCALAPPDATA%/cubi-gates/sc37-plan`. That is correct for the tree and wrong for a handover, because a folder
nobody can see is a folder nobody can verify. So this script walks it and prints, for every entry, its real size,
whether the bundle carries the same-named instrument and whether the two are byte-identical, which committed
records name the file, and a one-line role. Only the role column is written knowledge; the four columns that could
lie about the state of the machine are read off it.

It refuses rather than guessing: a scratch folder that is not this unit's `sc37-plan` is a different line's work,
and this line does not touch other lines' files.

  py -3 -X utf8 -B mk-sc37-scratch-list.py --root <sc37 worktree> [--scratch <folder>]

Output goes to stdout; `mk-sc37-headstamp.py` turns it into a head-pinned record.
"""
import argparse
import datetime
import os
import pathlib
import re
import subprocess
import sys

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
OWNER = "sc37-plan"
# The prefix of the record this script's stdout becomes, via `mk-sc37-headstamp.py`. Excluded from the citation
# scan for the same reason the script is: the inventory naming a file cannot be the evidence that a file is cited.
RECORD_PREFIX = "scratch-inventory-"

# Written knowledge, not measurement: what each scratch entry was for. Anything absent here is reported as
# unclaimed rather than given a plausible sentence.
ROLES = {
    "patch-scratch-roles-sc37.py": "this patcher: it writes the entries below into the lister and checks that removing the block returns the original bytes, so an instrument edit cannot half-apply",
    "probe-ownmove-sc37.py": "reads the shipped index as a module, plants the conviction state in a temp copy, and prints the whole refusal: the selftest truncates its BAD line, so which rule fired was otherwise a guess",
    "mutant-cap-index.py": "a copy of the index with the rejected-name cap restored, run against this checkout to show the new twin state bites; the shipped file is never the mutant, and the lane carries the same plant as its eighth mutant",
    "procs-sc37.ps1": "the process census read before a lane was armed: free memory, every python child with its CPU seconds, and every git child - list-sc37-procs.ps1 is the earlier shape of the same probe",
    "controls-run-b89ee232a-retry.log": "the wrapper output of the retry that produced logs/index-controls-b89ee232a.txt after the first attempt hit its own ceiling; buffered, so it stays empty until the record appears",
    "controls-run-c512cceee.log": "this lane's wrapper output, held by the headstamp until it writes logs/index-controls-c512cceee.txt",
    "candidate-sc37.mjs": "the harness text under edit before it was patched in place; kept because the patch "
                          "instrument's before/after pair is the only record of what the scanner rewrite changed",
    "harness-next.mjs": "the patched harness as it stood before it was committed; the committed blob supersedes it",
    "main-copy.mjs": "the harness read out of origin/main, used to prove this unit's edits are additive",
    "pristine-menu-state.mjs": "the harness as it arrived from main before any SC-37 edit",
    "pristine-for-record.mjs": "the copy `scripts/mk-sc37-pristine.py` regenerated so a committed record's digest "
                               "resolves to bytes outside the repository",
    "committed-instrument.py": "the bundle's own instrument read back out of the commit, used to show the file "
                               "that ran is the file that ships",
    "patch-sc37-harness.before-scanner.py": "the patch instrument as it stood before the scanner rewrite; cited "
                                            "by the patch selftest record as the red it replaced",
    "diag-eval-parse.py": "diagnostic that proved a page evaluation serialised an unresolved Promise as an empty "
                          "object, which is why the harness awaits explicitly",
    "index-mutant-copy.py": "the live target of `scripts/mutant-sc37-index.py`: the copy that is mutated, so the "
                            "shipped index is never the mutant",
    "mutant-copy-index.py": "an earlier target of that same driver, kept because the record that named it is "
                            "committed",
    "mutant-copy-records.py": "the live target of `scripts/mutant-sc37-records.py`",
    "splice-selftest-mutant.py": "the mutated copy the ledger splice's selftest judges",
    "splice-selftest.py": "an earlier copy of the splice selftest, superseded by the committed instrument",
    "patch-index-2.py": "one-shot patch script that moved the index's heading inside its generated block; kept "
                        "because its anchor assertions are the record of that edit",
    "patch-index-heading.py": "the first version of that patch, which the heading rule in the record replaced",
    "scanner-block.txt": "the scanner block the harness rewrite inserted, extracted for the patch selftest",
    "landing-dry-2.txt": "the recorder's own traceback when its regexes did not match the prover's real output; "
                         "the crash shape is a planted state in the recorder's selftest now",
    "prover-sc37-1803.txt": "the shared prover's first run output for this squash, before the recorder wrapped it",
    "record-sc37-landing.py": "the recorder draft from before its fixes; the committed blob supersedes it",
    "index-controls-run2.txt": "a bare run of the mutant driver, superseded by the stamped record",
    "mutant-out.txt": "a bare run of the records mutant driver, superseded by the stamped record",
    "sc37-scope.md": "the scope document as it stood before the evidence index generated its section",
    "scope-index-block.md": "the generated block extracted for comparison with scope.md",
    "main-delta-694d1c3e0.txt": "main's delta against this branch at the carry, cited by the carry record",
    "ledger-with-row-52592d3d9.md": "the ledger with the SC-37 row spliced in, before it was committed",
    "ledger-row1-two-quote-733047111.md": "the ledger with one row carrying two citations, which is the planted "
                                          "state the splice selftest convicts",
    "run-50413514962.log": "an empty transcript: the run was cancelled before its first log line, which is why "
                           "no record cites it as a witness",
    "witness-boot-test-sc37head.txt": "the boot contract run against this branch's head",
    "witness-boot-test-carried-03db0ec69.txt": "the boot contract run against the carried tree",
    "witness-boot-test-after-usage-fix.txt": "the boot contract after the usage-line fix",
    "witness-boot-test-final.txt": "the boot contract, final of three before the harness edit",
    "witness-boot-test-final2.txt": "the boot contract, second attempt at the same tree",
    "witness-boot-test-final3.txt": "the boot contract's tail, which is the shape the runner prints",
    "sc37-selftest-patch-29edits.txt": "the patch instrument judging its 29 planted edits",
    "sc37-selftest-patch-final.txt": "the same instrument after the scanner rewrite",
    "pr-body-sc37.md": "the first draft of the PR body, before the body instrument generated it",
    "pr-body-2584-current.md": "the published PR body read back from gh, for the regeneration comparison",
    "pr-body-2584-generated.md": "the body the instrument generated, compared byte-for-byte with the published one",
    "body-check-8f0655c22.txt": "the body instrument's --check output at one head, cited by the body selftest",
    "watch-2584.sh": "the shell poller for #2584's checks; the committed copy is `scripts/watch-2584.sh`",
    "watch-sc37-run.py": "the Actions run poller; `scripts/watch-sc37-run.py` is the committed copy",
    "plant-attribution-block.txt": "the replacement attribution plant, spliced into the index by "
                                   "`splice-plant.py`; kept because the splice's anchor assertions are the record "
                                   "of which lines it replaced",
    "plant-attribution-block.py": "the same block under its earlier name, before it was fed to the splicer as text",
    "splice-plant.py": "the anchor-asserted splicer that replaced the plant, and compiled the result",
    "selftest-after-plant.txt": "the index selftest transcript after the plant rewrite, superseded by the stamped "
                                "controls record",
    "mk-sc37-docs-body.py": "the follow-up docs PR body instrument, before `close-sc37-1.sh` placed it into this "
                            "bundle; the committed copy is what the body record cites",
    "place-docs-body.py": "the placer that copies that instrument into the bundle byte-identically, compiles the "
                          "placed copy, and refuses if any probe differs",
    "diag-mutants.py": "the escapee finder: plants each mutant in its own copy and keeps each run's transcript, so "
                       "a red controls lane names which plant escaped instead of losing the output",
    "close-sc37-1.sh": "the mechanical half of the closure, in absolute paths, run after the controls record is "
                       "green; step 0 refuses unless that record is present and passing",
    "controls-run-h2.log": "the headstamp wrapper's 3-line refusal for the red controls run, which is what showed "
                           "the wrapper discards a red transcript and led to `keep_refusal`",
    "index-controls-a629d5959.superseded.txt": "the controls run that measured an older instrument head, parked so "
                                               "the newer record cannot be quoted against it",
    "list-sc37-procs.ps1": "the process census that proved a sibling line's runner was holding the memory this lane "
                           "was waiting on; reads only, kills nothing",
}

# Two families of scratch file carry the head their run measured in their own name, so an exact key would stale on
# the next commit and the folder would read as unclaimed. A pattern states what the file is for without pretending
# its name is fixed.
PATTERN_ROLES = [
    (re.compile(r"^diag-mutant-\d+\.py$"),
     "the out-of-repository copy `diag-mutants.py` planted one mutant in, so the shipped index is never the mutant"),
    (re.compile(r"^mutant-\d+-\w{9}\.log$"),
     "one mutant's own transcript, written by its subprocess so a red controls lane says which plant escaped"),
    (re.compile(r"^diag-mutants(-\d+)?\.(out|log)$"),
     "the escapee summary: per-mutant verdicts plus the count that planted, escaped, and was convicted"),
    (re.compile(r"^selftest-[a-z0-9-]+\.txt$"),
     "an unstamped index selftest transcript, kept beside the stamped record that supersedes it"),
    (re.compile(r"^(ram|cpu)-probe.*\.ps1$"),
     "a host-pressure probe the lanes read between steps; it measures free memory and CPU, and touches nothing"),
    (re.compile(r"^close-sc37-\d+\.sh$"),
     "the mechanical half of the closure, in absolute paths; each part refuses at its own gate rather than "
     "continuing on a red step"),
    (re.compile(r"^stamp-\w+-sc37\w*\.sh$"),
     "one headstamp invocation kept as a file, because the note text a record carries holds apostrophes that a shell "
     "command string cannot carry, and a relaunch has to repeat the same words"),
    (re.compile(r"^controls-run-\w{9}\.log$"),
     "the headstamp wrapper's own transcript for a controls run, named for the head the lane measured"),
    (re.compile(r"^NEXT-sc37-\d+\.md$"),
     "the closure plan prose written while a lane runs: which heads are measured, what the next part has to do, and what a refused lane taught about the order"),
    (re.compile(r"^patch-scratch-roles-sc37\w*\.py$"),
     "an anchored inserter for this lister's own role tables, which asserts the byte round-trip before it writes and keeps a second run idempotent"),
]


def role_for(name):
    """The exact table first, then the pattern families. A file that matches neither still prints its size and its
    committed twin, so an unclaimed draft is visible rather than silent."""
    r = ROLES.get(name)
    if r:
        return r
    for pat, why in PATTERN_ROLES:
        if pat.match(name):
            return why
    return None


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def blob(root, rel):
    """The committed bytes of a bundle path, normalised for a host that checks CRLF out of an LF blob."""
    rc, out = sh("git", "show", "HEAD:%s" % rel, cwd=str(root))
    if rc != 0:
        return None
    return out.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


SELF_NAMES = ("mk-sc37-scratch-list.py",)


def citing(root, name):
    """Committed records in this bundle that name a scratch file. The point is not the list itself: it is that a
    record which cites a scratch path makes that path part of the audit trail, so deleting it would break a
    citation rather than tidy a folder.

    Two files are excluded from the scan, and both exclusions are the difference between a measurement and a
    tautology. This instrument's own ROLES table names every scratch file it knows about, so if it counted as a
    citation then the "cited by" column would be this file quoting itself and the UNCLAIMED list below could never
    fire; and the inventory record this instrument produces repeats the names too, which is the same quote one
    commit later. A citation has to come from a record written for some other purpose.
    """
    hits = []
    base = pathlib.Path(root) / BUNDLE
    for p in sorted(list((base / "logs").glob("*.txt")) + list(base.glob("*.txt"))
                    + list(base.glob("*.md")) + list((base / "scripts").glob("*.py"))):
        if p.name in SELF_NAMES or p.name.startswith(RECORD_PREFIX):
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if name in t:
            hits.append(p.relative_to(base).as_posix())
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scratch")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    scratch = (pathlib.Path(a.scratch) if a.scratch
               else pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "cubi-gates" / OWNER)
    if scratch.name != OWNER:
        print("ABORT %s is not this unit's %s folder; another line's work is not this instrument's to list"
              % (scratch, OWNER))
        return 2
    if not scratch.is_dir():
        print("ABORT %s does not exist, so the inventory would be a claim about an empty folder" % scratch)
        return 2
    files = sorted(p for p in scratch.iterdir() if p.is_file())
    dirs = sorted(p for p in scratch.iterdir() if p.is_dir())
    fb = sum(p.stat().st_size for p in files)
    db = 0
    dn = 0
    rows = []
    for p in files:
        rel = "%s/scripts/%s" % (BUNDLE, p.name)
        committed = blob(root, rel)
        if committed is None:
            state = "no committed instrument of this name"
        else:
            same = p.read_bytes().replace(b"\r\n", b"\n") == committed
            state = "byte-identical to the committed blob" if same else "differs from the committed blob"
        cites = citing(root, p.name)
        role = role_for(p.name) or ("the scratch draft of `scripts/%s`; the committed blob is what the records "
                                    "in this bundle ran" % p.name if committed is not None else
                                    "(unclaimed: no committed record or instrument names a role for this file)")
        rows.append((p.name, p.stat().st_size, state, cites, role))
    for p in dirs:
        n = 0
        b = 0
        for q in p.rglob("*"):
            if q.is_file():
                n += 1
                b += q.stat().st_size
        db += b
        dn += n
    print("SC-37 - what is still local-only, measured from the folder rather than recalled from the journal.")
    print("Folder ....... %s" % scratch.as_posix())
    print("Bundle root .. %s" % BUNDLE)
    print("Measured ..... %s"
          % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    print("Totals ....... %d files (%d B) and %d directories (%d files, %d B) - %d entries in all"
          % (len(files), fb, len(dirs), dn, db, len(files) + len(dirs)))
    print("")
    print("A scratch file is not a lost deliverable when the bundle carries the committed instrument it became, or")
    print("when a committed record cites this path as the copy that was measured. Both columns below are read, not")
    print("asserted: the first compares bytes with `git show HEAD:...`, the second greps the bundle for the name.")
    print("")
    missing = []
    for name, size, state, cites, role in rows:
        print("%s (%d B)" % (name, size))
        print("   committed twin: %s" % state)
        print("   cited by ...... %s" % (", ".join(cites) if cites else "nothing in this bundle"))
        print("   role .......... %s" % role)
        if not cites and state.startswith("no committed"):
            missing.append(name)
    print("")
    for p in dirs:
        n = sum(1 for q in p.rglob("*") if q.is_file())
        b = sum(q.stat().st_size for q in p.rglob("*") if q.is_file())
        print("%s/ (%d files, %d B)" % (p.name, n, b))
        print("   role .......... %s" % DIR_ROLES.get(p.name, "(unclaimed)"))
    print("")
    if missing:
        print("UNCLAIMED %d file(s) that no committed record outside this inventory names, and that have no "
              "committed instrument of the same name:" % len(missing))
        for m in missing:
            print("   %s" % m)
        print("A role line above can still come from this instrument's own table, which is written knowledge about")
        print("what the draft was for; it is not a citation, and only a citation is part of another record's proof.")
        print("They stay on disk (the no-deletion rule outlives this unit), and they are named here so a reader")
        print("knows the folder was walked, not trusted.")
    print("VERDICT: SC37 SCRATCH INVENTORY MEASURED (%d files, %d dirs, %d entries)"
          % (len(files), len(dirs), len(files) + len(dirs)))
    return 0


DIR_ROLES = {
    "__pycache__": "the interpreter's bytecode cache for the scratch drafts; regenerates on the next import",
    "artifact-50480460361": "the Actions artifact folder for the first cancelled witness run",
    "artifact-50510744604": "the artifact for the superseded green run, whose record is committed and annotated",
    "artifact-50518435077": "the artifact for the shipped green run: report, screenshots, harness log",
    "artifact-50518435077.dup-attempt": "a second download of that artifact, taken to prove the two are identical "
                                        "rather than assuming it",
    "parked-ledger-records-733047111": "two ledger records parked out of the worktree when a run had to be "
                                       "annotated superseded instead of deleted",
    "screenshots-not-committed-50510744604": "the five PNGs of the superseded run; the committed records digest "
                                             "them and the bundle does not carry binaries",
    "screenshots-not-committed-50518435077": "the five PNGs of the shipped run, digested by the witness record",
}

if __name__ == "__main__":
    sys.exit(main())

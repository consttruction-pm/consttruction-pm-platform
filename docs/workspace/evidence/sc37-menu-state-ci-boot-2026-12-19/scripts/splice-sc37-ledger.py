"""Append SC-37's row to docs/audit/fix-log-scenario.md, anchor-counted and CRLF-safe, or refuse.

The ledger is prose, not a table, and it is the one file in this unit whose edit can move a cite count. So the
splicer: (1) requires its anchor to appear exactly once, (2) refuses if an SC-37 heading already exists,
(3) writes CRLF only and proves the result is the old text plus the row and nothing else, (4) reads every Help
sentence it quotes back through the committed checker before it writes them, and (5) re-runs the census and the
pairing gate afterwards and prints what moved.

  py -3 -X utf8 -B splice-sc37-ledger.py --root <sc37 worktree> [--verify] [--selftest]
"""
import argparse
import importlib.util
import pathlib
import re
import subprocess

NL = chr(10)
CRLF = chr(13) + chr(10)
LEDGER = "docs/audit/fix-log-scenario.md"
ANCHOR = "That is the difference between a broken merge and a busy repository."
HEAD = "### SC-37 \u2014 the pp.24-25 menu witness boots on CI instead of dying on its own plumbing (harness, 2026-12-19)"
CHECKER = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
CORPUS = "docs/reference/help/engineering-v26/pages.txt"
CENSUS_TOOL = "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/scripts/dump-cites.py"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
FAKE = "The merge dialog refuses to render on a Tuesday"
# Each is (sentence, cited page). All must AGREE through the checker, or the row is not written.
QUOTES = [
    ("Q. Why is the Merge Reflection into Source Project disabled?", 25),
    ("The source project has been checked out", 25),
    ("The system responds with a message that the merge process failed, creating the", 25),
]

ROW = """%s

**What this unit is.** `%s` is the browser witness of the right-click menu on a scenario register row. Help
asks and answers that menu's behaviour on p.25 of 61 in one line each: "Q. Why is the Merge Reflection into
Source Project disabled?" and "The source project has been checked out". The file came from SC-12 and had
never finished a run: Actions run 50413514962 died inside scenario P3 with `PAGE_EVALUATION_FAILED:
TypeError: (intermediate value).then is not a function`, and the gate then refused the whole artifact for
`no_evidence_json` - a browser leg that looked fine in its steps and proves nothing, because an empty artifact
directory is not a witness. Six defects in the probe are fixed here; the product it probes was answering
correctly all along, which is why P1 and P2 passed against the live routes on that dead run.

**The six, and what each was measured against.** (1) Two `page.evaluate` bodies mixed `await` with `.then` on
the same Response; both now use the shape the same file already uses at `readMenuState`, and that shape is what
the parse gate below judges. (2) Four URLs interpolated a JS variable straight into a quoted path; they are
wrapped in `encodeURIComponent`, the idiom `projects-scenario-e2e.mjs` uses and the one that cost run 50427903836
its green. (3) `record()` spread its detail object after `status`, so P5's HTTP status overwrote the scenario
verdict, and the CI gate counts `status === "pass"` per row - a fully green browser leg would have been refused
for the shape of one record; the recorder now puts `status` last and P5 reports `answerStatus`. (4) The report
folder was named `projects-scenario-menu-state` while the gate looks in `apps/web/e2e/artifacts/<harness base>`,
so the artifact was unreachable by construction; the name now matches the working harness. (5) The report
carried `gitHead` but no `testedCodeSha`, no `status`, and no counters; those come from `stampWitnessReport` in
`apps/web/e2e/witness-boot.mjs`, the shared boot module that landed on main through SC-35's carry, together with
the harness-error bundle so a death before the report object exists reads as a failed witness instead of as no
artifact at all. (6) `mkdirSync` ran at module load, so a run that never booted anything still left two empty
directories behind; both creates moved to the point of first use, in `capture()` and in the report writer.

**Two more, found while making the witness honest rather than merely alive.** The first is why this unit almost
shipped a red for a correct product. The harness counted every failed HTTP response into `apiFailures`,
including a menu-state read that DEC-014 says may legitimately answer nothing, so the gate would have convicted
the run for an answer the service gives by design; the filter now names that route, and the
`assert(preview.disabled === true, ...)` assertion the p.25 clause depends on was pinned as untouchable inside
the instrument that edits this file, with a planted mutant proving the guard convicts anyone who weakens it. The
second is P3's refresh. The product paints that menu from a cache and refetches it when the row is right-clicked,
so the *next* menu is the current one - SC-27 and SC-28's synchronous-menu decision, recorded as DEC-014 with
the rule that a stale read may remove an entry but never invent one. P3 slept and then asked the menu to already
know a state that the UI-performed action had not yet been re-read for. It now drives one probe round and waits
on a counted `menu-state` response rather than on the clock, so its own failure message distinguishes "the
service never answered" from "the menu was wrong".

**Instruments.** Every edit to the harness goes through `scripts/patch-sc37-harness.py`: 26 anchor-counted
edits, 7 forbidden patterns, 12 required needles and 11 untouchable strings, applied in order with a refusal if
any count is not the one declared. Its `--selftest` drives 18 planted mutants, each convicted by the guard named
on its own line, releases the fully patched text, and convicts the untouched one. Body discovery moved off a
regex onto a lexical scanner (`scripts/splice-sc37-scanner.py`) that tracks backticks, interpolation nesting and
the regex-vs-division state; its 6 planted controls print what the replaced pattern would have counted - the
first plants a comment spelling a template assignment, where the pattern sees two body starts and the scanner
finds one - and the gate judges 24 page-evaluation bodies identically before and after the edits, up from 20
because the scanner also reads `page.waitFor` bodies. `scripts/mk-sc37-pristine.py` materialises the pre-edit
blob as CRLF so a record is written against the text the anchors were authored on. `scripts/mk-sc37-records.py`
writes the two static records from its instruments' own output only, and refuses if a verdict line is absent.
`scripts/mk-sc37-green.py` copies the evidence JSON into this bundle, runs the verdict tool against the copy
rather than the download, and quotes the runner's gate lines by taking the last line that says them: its
`--selftest` convicts an echoed `echo "WITNESS_ACCEPTABLE"` command line, because quoting a command as if it
were output is exactly how a record starts certifying a sentence nobody printed. This row's splicer carries a
six-state `--selftest` of its own, and it reads the three Help sentences above back through the committed
checker before it will write them, with a fabricated sentence as the control that keeps that check honest.

**Witness.** Actions run 50510744604 on head 52592d3d9, judged by
`docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=52592d3d9` both on the runner and on the
copy committed here: `status passed pass 5 nonpass 0 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0
expected 1`, `harness_exit=0`, `VERDICT ok artifacts=1 red=0`, `WITNESS_ACCEPTABLE`, and the evidence JSON
reading `verdict=GREEN ... gitHead=52592d3d9 testedCodeSha=52592d3d9` - the same sha, which is the point: the
witness measured the tree the branch ships. Five scenarios, five passing, including the two that used to kill
the run: a checked-out source and an already-merged reflection, each with its menu item disabled and carrying
the reason sentence. Screenshots are not committed, following SC-36's row; their digests are in
`ci-witness-run-50510744604-green.txt` and the images stay in that run's artifact.

**Numbers that moved.** The citation census over the shipped harness reads 6 cite rows and 4 blind against the
ceiling of 4 that `tests/test_help_quote_pairing.py` holds for this file, and 0 of this unit's 118 added lines
carry a printed-page address: the repair is about the harness's plumbing, not about the booklet. The pairing
gate is green on the tree this row lands on, and the ledger's own census is re-measured by this splicer after
the append, which is the only edit in the unit that can move a cite count.
""" % (HEAD, HARNESS.split("/")[-1])


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def checker(root):
    spec = importlib.util.spec_from_file_location("ec3", str(pathlib.Path(root) / CHECKER))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def verify_quotes(root, problems):
    ec = checker(root)
    c = ec.Corpus(str(pathlib.Path(root) / CORPUS))
    for s, page in QUOTES:
        hits = c.occurrences(s)
        verdict = ec.judge3(c, page, page, 61, hits)
        if verdict[0] != "AGREE":
            problems.append("the row quotes %r and the checker says %s" % (s[:44], verdict[0]))
        else:
            print("quote AGREE p.%d corpus line %s: %s" % (page, verdict[1][0][0], s[:56]))
    # A fabricated sentence must be convicted by the same call, or the loop above proves nothing.
    if c.occurrences(FAKE):
        problems.append("the corpus matcher found a sentence it should not find, so the quote gate is vacuous")
    else:
        print("quote control: a fabricated sentence resolves to no occurrence, as it must")


def census(root, label):
    rc, out = sh("py", "-3", "-X", "utf8", "-B", CENSUS_TOOL, str(pathlib.Path(root).resolve()), CHECKER,
                 CORPUS, HARNESS, LEDGER, cwd=str(root))
    m = re.search(r"%s: (\d+) cite rows, (\d+) blind" % re.escape(LEDGER), out)
    h = re.search(r"%s: (\d+) cite rows, (\d+) blind" % re.escape(HARNESS.split("/")[-1]), out)
    print("census (%s): ledger %s rows / %s blind | harness %s rows / %s blind | rc=%d"
          % (label, m.group(1) if m else "?", m.group(2) if m else "?",
             h.group(1) if h else "?", h.group(2) if h else "?", rc))
    return (m.groups() if m else None), (h.groups() if h else None), rc


def judge(text):
    """Pure gate over the ledger text, so --selftest can plant states into it."""
    problems = []
    if CRLF not in text and len(text) > 200:
        problems.append("the ledger has no CRLF, so it is not the file this repository carries")
    if NL in text.replace(CRLF, ""):
        problems.append("the ledger carries a bare LF, which the next writer would inherit")
    if text.count(ANCHOR) != 1:
        problems.append("the append anchor appears %d time(s), not exactly once" % text.count(ANCHOR))
    found = len(re.findall(r"^### SC-37 \u2014", text, re.M))
    if found:
        problems.append("%d SC-37 heading(s) already in the ledger, so this row would be a duplicate" % found)
    return problems


def selftest():
    """Six planted ledgers: only the real shape may release."""
    base = ("x" * 300 + NL).replace(NL, CRLF) + ANCHOR + CRLF + CRLF
    cases = [
        ("the real shape: one anchor, no SC-37 heading, CRLF throughout", base, True),
        ("the anchor appears twice, which means the row was appended before", base + ANCHOR + CRLF, False),
        ("the anchor is gone, because main rewrote SC-36's closing sentence",
         base.replace(ANCHOR, "something else entirely"), False),
        ("an SC-37 heading already exists", base + HEAD.split(NL)[0] + CRLF, False),
        ("a bare LF slipped into the tail", base + NL, False),
        ("the file is LF-only", base.replace(CRLF, NL), False),
    ]
    bad = 0
    for name, text, want in cases:
        probs = judge(text)
        got = not probs
        if got != want:
            bad += 1
        print("%s%-66s -> %s (%s)" % ("OK " if got == want else "WRONG ", name,
                                      "release" if got else "refuse",
                                      probs[0][:58] if probs else "clean"))
    print("selftest: %d states judged, %d misjudged" % (len(cases), bad))
    print("VERDICT: LEDGER SPLICER SELFTEST PASS" if not bad else "VERDICT: LEDGER SPLICER SELFTEST RED")
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="", help="the SC-37 worktree; required unless --selftest")
    ap.add_argument("--verify", action="store_true", help="judge and quote-check, write nothing")
    ap.add_argument("--selftest", action="store_true", help="judge planted ledgers, touch nothing")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.root:
        raise SystemExit("ABORT --root is required (or pass --selftest)")
    root = pathlib.Path(a.root)
    path = root / LEDGER
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    problems = judge(text)
    verify_quotes(str(root), problems)
    before_l, before_h, rc_b = census(str(root), "before the row")
    if rc_b != 0:
        problems.append("the census tool exited %d, so nothing could be measured before the append" % rc_b)
    if before_h and int(before_h[1]) > 4:
        problems.append("the harness already reads %s blind cites, above the ceiling of 4" % before_h[1])
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: LEDGER ROW NOT WRITTEN")
        return 1
    if a.verify:
        print("VERDICT: LEDGER SPLICER GATES MET (verify only, nothing written)")
        return 0

    base = text.replace(CRLF, NL).rstrip(NL)
    expect = (base.replace(NL, CRLF) + CRLF + CRLF + ROW.replace(NL, CRLF)).encode("utf-8")
    path.write_bytes(expect)
    back_bytes = path.read_bytes()
    if back_bytes != expect:
        raise SystemExit("ABORT the bytes on disk are not the bytes composed")
    back = back_bytes.decode("utf-8")
    # The round trip both ways: the new file must be the old text plus the row, and taking the row away must give
    # the old text back. A tail check alone would pass on a file whose middle had been rewritten.
    if not back.endswith(ROW.replace(NL, CRLF)):
        raise SystemExit("ABORT the ledger does not end with the row that was written")
    stripped = back.replace(CRLF, NL)[: -len(ROW)].rstrip(NL)
    if stripped != base:
        raise SystemExit("ABORT removing the row does not give the old ledger back, so something else changed")
    if NL in back.replace(CRLF, "") or b"\r\r" in back_bytes:
        raise SystemExit("ABORT the written ledger mixes line endings")
    if back.count("### SC-36") != text.count("### SC-36"):
        raise SystemExit("ABORT the append changed SC-36's heading count")

    after_l, after_h, rc_a = census(str(root), "after the row")
    rc, diff = sh("git", "diff", "--numstat", "--", LEDGER, cwd=str(root))
    rc2, pair = sh("py", "-3", "-X", "utf8", "-B", "-m", "pytest", "tests/test_help_quote_pairing.py", "-q",
                   cwd=str(root))
    tail = [l for l in pair.splitlines() if re.search(r"\d+ (passed|failed|error)", l)]
    print("pairing gate: rc=%d %s" % (rc2, tail[-1].strip() if tail else pair.splitlines()[-3:]))
    print("numstat %s: %s" % (LEDGER, diff.strip() or "(no diff)"))
    if after_h and after_h != before_h:
        print("PROBLEM the harness census moved with a ledger-only edit (%s -> %s), which it must not"
              % (before_h, after_h))
        print("VERDICT: LEDGER ROW WRITTEN BUT UNPROVED")
        return 1
    if rc_a != 0 or rc2 != 0:
        print("PROBLEM the after-run instruments did not exit clean (census %d, pairing %d)" % (rc_a, rc2))
        print("VERDICT: LEDGER ROW WRITTEN BUT UNPROVED")
        return 1
    if after_l:
        print("ledger cites: %s rows / %s blind before -> %s rows / %s blind after, and the new row quotes %d "
              "sentences that each AGREE on p.25"
              % (before_l[0], before_l[1], after_l[0], after_l[1], len(QUOTES)))
    print("VERDICT: LEDGER ROW SPLICED AND MEASURED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

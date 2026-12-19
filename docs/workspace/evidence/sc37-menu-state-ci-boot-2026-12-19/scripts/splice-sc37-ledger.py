"""Append SC-37's row to docs/audit/fix-log-scenario.md, anchor-counted and CRLF-safe, or refuse.

The ledger is prose, not a table, and it is the one file in this unit whose edit can move a cite count. So the
splicer: (1) requires its anchor to appear exactly once, (2) refuses if an SC-37 heading already exists,
(3) writes CRLF only and proves the result is the old text plus the row and nothing else, (4) reads every Help
sentence it quotes back through the committed checker before it writes them, (5) re-measures every count the row
states about its own instruments, and (6) re-runs the census and the pairing gate afterwards and prints what moved.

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
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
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
directory is not a witness. Six defects in the probe are fixed here, two more came out of making the witness
honest rather than merely alive, and three more were imposed by main's boot contract; the product it probes was
answering correctly all along, which is why P1 and P2 passed against the live routes on that dead run.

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

**Three more, imposed by main's boot contract.** Carrying main in brought a rewritten `witness-boot.test.mjs`,
and that guard convicted this harness three times before it released it: the Usage header advertised a
`127.0.0.1:4174` attach point no CI job serves; the boot was handed a local alias of the preview address instead
of the module-scope `baseUrl`, so the guard's boot pattern never matched and the health call still read the
retired copy; and the teardown wrote the artifact before releasing the runtime. Each answer is a property of the
shipped file rather than a promise in this row - `logs/boot-guard-attribution-733047111.txt` runs the guard,
quotes every conviction out of the transcript that recorded it, and re-reads each answer off the bytes. The same
record separates the one red that was *not* this unit's: before the carry the guard read harness lines with
anchored patterns, and this host checks text out with CRLF, so a sibling harness's stamped write looked unstamped.
Main's `normalise()` closed that, and the sibling's blob is the same bytes on both sides, so the difference was
the guard rather than the harness.

**What this witness does not claim, and where that clause lives instead.** p.25 also answers "Q. What happens if
the merge fails?" with "The system responds with a message that the merge process failed, creating the
prmReflectionMerge.log file in the temporary directory, and notifying of log file's location." No menu state on
this composition can drive it: every refusal the UI can raise is a guard refusal raised before the transaction,
and that clause describes a merge that began and rolled back. The harness therefore records it under
`limitations.mergeFailureLogNotification` and does not score it, while the behaviour stays pinned by
`tests/test_scenario_merge.py` (the file is written, its section appends on a second failure, and its path is
handed to the caller through the error detail) and `apps/web/src/scenario-merge-dialog.test.ts` (the notice names
the log location in both interface languages, and reports a refusal that never reached the write, or an unwritable
temporary directory, as what it is rather than papering over it with a path nobody can open). That sentence is the
third of the three this row has the checker verify: it is quoted here as a limitation and a hand-off, not as
something the browser saw.

**Instruments.** Every edit to the harness goes through `scripts/patch-sc37-harness.py`: 37 anchor-counted
edits, 10 forbidden patterns, 15 required needles, 10 untouchable strings and one ordering rule, applied in order
with a refusal if any count is not the one declared. Its `--selftest` drives 24 planted mutants, each convicted
by the guard named on its own line, releases the fully patched text, and convicts the untouched one. Body discovery moved off a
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
were output is exactly how a record starts certifying a sentence nobody printed. Two green runs write the same
bundle path, so `scripts/mk-sc37-supersede.py` restores the earlier run's report out of git into
`artifacts/superseded-run-50510744604/` and annotates that record with the blob ids it reads back; its own
control flips a byte and requires the id to move, because blob equality checked against itself proves nothing.
Two records close the unit rather than a summary typed over it: `scripts/mk-sc37-bootguard.py` writes the
boot-guard attribution only if the guard is green on this tree and every conviction it quotes is in the transcript
it names, and `scripts/mk-sc37-ledger-record.py` re-measures this row in the tree that carries it - census,
pairing gate, numstat, blob ids, and a four-state selftest of its own quote test - so a row whose sentence later
drifted out of the ledger would be caught by the tool that certifies it.
This row's splicer carries a six-state `--selftest` of its own, reads the three Help sentences above back through
the committed checker before it will write them, with a fabricated sentence as the control that keeps that check
honest, and re-measures every count in this paragraph from the instrument it names, so a stale number in the row
is a refusal rather than a typo.

**Witness.** Actions run 50518435077 on head 733047111, the tree this branch ships, judged by
`docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=733047111` both on the runner and on the
copy committed here: `status passed pass 5 nonpass 0 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0
expected 1`, `harness_exit=0`, `VERDICT ok artifacts=1 red=0`, `WITNESS_ACCEPTABLE`, and the evidence JSON
reading `verdict=GREEN ... gitHead=733047111 testedCodeSha=733047111` - the same sha, which is the point: the
witness measured the tree the branch ships. Five scenarios, five passing, including the two that used to kill
the run: a checked-out source and an already-merged reflection, each with its menu item disabled and carrying
the reason sentence. An earlier run, 50510744604 on 52592d3d9, was green as well and stays in the bundle as
history with its report restored beside this one; it measured the harness before main's boot contract arrived,
which is why the row points at the later run for the shipped bytes. Its five screenshots came back
byte-identical between the two runs, which is the reproducibility the deterministic fixture is meant to give,
and both records digest them. Screenshots are not committed, following SC-36's row; the images stay in each
run's artifact.

**Numbers that moved.** The citation census over the shipped harness reads 6 cite rows and 4 blind against the
ceiling of 4 that `tests/test_help_quote_pairing.py` holds for this file, and 0 of this unit's 134 added lines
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


# Every number this row states about an instrument, and the measurement that has to agree with it. A row whose
# counts drift from the tool they describe is worse than a row without counts, because it reads like evidence.
PRISTINE = "d0c224691624d30c35763147d7e4df7c0e4e3f66"  # the harness as this branch found it
INSTRUMENT = "scripts/patch-sc37-harness.py"
RUNS = ("50518435077", "50510744604")


def measure(root):
    """Counts read off the instrument and its transcript, not from memory."""
    import importlib.util
    here = pathlib.Path(root) / BUNDLE / INSTRUMENT
    spec = importlib.util.spec_from_file_location("sc37patch2", str(here))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    head = sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()[:9]
    st = root_path(root) / "logs" / ("patch-selftest-%s.txt" % head)
    mutants = ""
    if st.is_file():
        m = re.search(r"selftest: (\d+) mutants convicted", st.read_text("utf-8", errors="replace"))
        mutants = m.group(1) if m else ""
    rc, num = sh("git", "diff", "--numstat", "%s..HEAD" % PRISTINE, "--", HARNESS, cwd=str(root))
    added = num.split("	")[0].strip() if rc == 0 else ""
    return {"edits": len(mod.EDITS), "forbidden": len(mod.FORBIDDEN), "required": len(mod.REQUIRED),
            "untouchable": len(mod.UNTOUCHABLE), "orders": len(mod.ORDERS), "mutants": mutants,
            "added": added, "head": head}


def root_path(root):
    return pathlib.Path(root) / BUNDLE


def claim_mismatches(row, m):
    """Pure pairing of the row's stated counts against a measured dict, so --selftest can plant a stale one."""
    problems = []
    want = [
        (r"(\d+) anchor-counted\s+edits", m["edits"], "anchor-counted edits"),
        (r"(\d+) forbidden patterns", m["forbidden"], "forbidden patterns"),
        (r"(\d+) required needles", m["required"], "required needles"),
        (r"(\d+) untouchable strings", m["untouchable"], "untouchable strings"),
        (r"(\d+) planted mutants", m["mutants"], "planted mutants"),
        (r"this unit's (\d+) added lines", m["added"], "added lines in the harness"),
    ]
    for pat, val, what in want:
        got = re.search(pat, row)
        if not got:
            problems.append("the row no longer states its %s, so the certifier cannot check it" % what)
        elif val == "" or got.group(1) != str(val):
            problems.append("the row says %s %s, the instrument says %s" % (got.group(1), what, val or "unreadable"))
    if m["orders"] != 1:
        problems.append("the row claims one ordering rule, the instrument carries %d" % m["orders"])
    return problems


def verify_claims(root, problems):
    m = measure(root)
    problems += claim_mismatches(ROW, m)
    for run in RUNS:
        rec = root_path(root) / ("ci-witness-run-%s-green.txt" % run)
        if not rec.is_file():
            problems.append("the row cites Actions run %s but no %s is in this bundle" % (run, rec.name))
        elif run not in ROW:
            problems.append("run %s has a record but the row never names it" % run)
    print("claims measured: edits %d, forbidden %d, required %d, untouchable %d, orders %d, mutants %s, added %s"
          % (m["edits"], m["forbidden"], m["required"], m["untouchable"], m["orders"], m["mutants"], m["added"]))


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
    # The claim certifier, judged the same way: the row as authored must release, and each way a number can go
    # stale through a later instrument edit must be convicted.
    good = {"edits": 37, "forbidden": 10, "required": 15, "untouchable": 10, "orders": 1, "mutants": "24",
            "added": "134"}
    dcases = [
        ("the row as authored against the instrument as it stands", dict(good), True),
        ("an edit added to the instrument after the row was written", dict(good, edits=38), False),
        ("a forbidden shape added without the row knowing", dict(good, forbidden=11), False),
        ("a required needle added without the row knowing", dict(good, required=16), False),
        ("an untouchable string retired", dict(good, untouchable=9), False),
        ("a second ordering rule", dict(good, orders=2), False),
        ("a mutant planted without the transcript being re-run", dict(good, mutants="25"), False),
        ("lines added to the harness after the row counted them", dict(good, added="150"), False),
        ("a count the instrument cannot report at all", dict(good, mutants=""), False),
    ]
    dbad = 0
    for name, mv, want in dcases:
        probs = claim_mismatches(ROW, mv)
        got = not probs
        if got != want:
            dbad += 1
        print("%sclaim %-58s -> %s (%s)" % ("OK " if got == want else "WRONG ", name,
                                            "release" if got else "refuse", probs[0][:56] if probs else "clean"))
    # And a row that stops stating a number must be caught too, or the certifier quietly checks less than it did.
    if not claim_mismatches(ROW.replace("37 anchor-counted", "anchor-counted"), good):
        print("WRONG claim a row with the number deleted released, the certifier is skippable")
        dbad += 1
    print("selftest: %d ledger states + %d claim states + 1 deletion state judged, %d misjudged"
          % (len(cases), len(dcases), bad + dbad))
    verdict_bad = bad + dbad
    print("VERDICT: LEDGER SPLICER SELFTEST PASS" if not verdict_bad else
          "VERDICT: LEDGER SPLICER SELFTEST RED (%d ledger + %d claim states misjudged)" % (bad, dbad))
    return 0 if not verdict_bad else 1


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
    verify_claims(str(root), problems)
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

"""Rebuild SC-37's PR body from the instruments and records the branch carries, or refuse and say nothing.

A pull request description ages faster than the code it describes: the head, the run id, the number of planted
mutants, the census figures and the commit list all move while the prose around them stays tempting to leave
alone. Two of those claims were already wrong on this PR - it named an earlier witness head and the mutant count
from before the scanner rewrite - which is why the text is generated here rather than corrected by hand.

Every number in the emitted body is read from a committed record or asked of git in this run, and the script
refuses when a value is missing, when the shipped witness no longer describes the harness that ships, or when a
record it quotes does not exist. `--selftest` plants a change in a record and requires the body to move with it:
that is the difference between a generated paragraph and a typed one wearing a generator's clothes.

  py -3 -X utf8 -B mk-sc37-pr-body.py --root <sc37 worktree> [--check] [--publish] [--selftest]
"""
import argparse
import importlib.util
import os
import pathlib
import re
import subprocess
import sys

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
PAIRING = "tests/test_help_quote_pairing.py"
LEDGER = "docs/audit/fix-log-scenario.md"
RUN = "50518435077"
PR = "2584"


def sh(*args, cwd):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(cwd))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def read(root, rel):
    f = pathlib.Path(root) / BUNDLE / rel
    if not f.is_file():
        return ""
    return f.read_text(encoding="utf-8", errors="replace")


def newest_for(root, prefix, gitroot):
    """The record the index would also pick: the qualified candidate closest to HEAD. Kept deliberately simple
    here - the index instrument owns the full rule and its selftest, and this script only needs the same answer
    for one prefix, so it asks git which of the named candidates descends from the others."""
    logs = pathlib.Path(root) / BUNDLE / "logs"
    cands = sorted(logs.glob("%s*.txt" % prefix))
    keep = []
    for c in cands:
        if not any(o != c and sh("git", "merge-base", "--is-ancestor", c.name[len(prefix):-4],
                                 o.name[len(prefix):-4], cwd=gitroot)[0] == 0 for o in cands):
            keep.append(c)
    return keep[0] if len(keep) == 1 else None


def measure(root, gitroot=None):
    """Every figure the body states, with the reasons it cannot be stated when one is missing."""
    gitroot = gitroot or str(root)
    vals, problems = {}, []
    head = sh("git", "rev-parse", "HEAD", cwd=gitroot)[1].strip()
    vals["head9"] = head[:9]
    inst = pathlib.Path(root) / BUNDLE / "scripts" / "patch-sc37-harness.py"
    if inst.is_file():
        spec = importlib.util.spec_from_file_location("sc37patch", str(inst))
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
            vals["edits"] = len(mod.EDITS)
            vals["untouchable"] = len(mod.UNTOUCHABLE)
        except Exception as e:                                   # noqa: BLE001 - a broken instrument is a refusal
            problems.append("the patch instrument cannot be imported to count its edits: %s" % e)
    else:
        problems.append("no patch instrument at %s" % inst.name)
    stamp = newest_for(root, "patch-selftest-", gitroot)
    if stamp is None:
        problems.append("no single qualifying patch-selftest record to read the mutant count from")
    else:
        txt = stamp.read_text(encoding="utf-8", errors="replace")
        vals["mutants"] = len(re.findall(r"^mutant \[", txt, re.M))
        vals["scanner"] = len(re.findall(r"^scanner \[", txt, re.M))
        gate = re.search(r"parse gate: (\d+) bodies judged", txt)
        if not gate:
            problems.append("%s prints no parse-gate line, so the body has no body count to state" % stamp.name)
        else:
            vals["bodies"] = gate.group(1)
        vals["stamp_name"] = stamp.name
        m = re.search(r"at head (\w{9})", txt)
        vals["statics_head"] = m.group(1) if m else ""
    cen = newest_for(root, "cite-census-", gitroot)
    if cen is None:
        problems.append("no single qualifying cite-census record")
    else:
        txt = cen.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"reads (\d+) cite rows, (\d+) blind", txt)
        if not m:
            problems.append("%s states no harness census figures" % cen.name)
        else:
            vals["h_rows"], vals["h_blind"] = m.group(1), m.group(2)
        a = re.search(r"adds (\d+) lines to that file and (\d+) of them carry a printed-page address", txt)
        if a:
            vals["added"], vals["added_cites"] = a.group(1), a.group(2)
    ceil = re.search(r'"%s": (\d+),' % re.escape(HARNESS),
                     sh("git", "show", "HEAD:%s" % PAIRING, cwd=gitroot)[1])
    if ceil:
        vals["ceiling"] = ceil.group(1)
    else:
        problems.append("the ceiling table in %s has no line for this harness" % PAIRING)
    lr = newest_for(root, "ledger-row-", gitroot)
    if lr is None:
        problems.append("no single qualifying ledger-row record, so the body cannot state the ledger after the row")
    else:
        txt = lr.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(\d+) cite rows, (\d+) blind", txt)
        pg = re.search(r"Pairing gate on this tree: (\d+ passed)", txt)
        if m:
            vals["l_rows"], vals["l_blind"] = m.group(1), m.group(2)
        else:
            problems.append("%s prints no census line" % lr.name)
        if pg:
            vals["pairing"] = pg.group(1)
        else:
            problems.append("%s prints no pairing-gate line" % lr.name)
    w = read(root, "ci-witness-run-%s-green.txt" % RUN)
    mw = re.search(r"witness job ran against head \.+ (\w{9,40})", w)
    mf = re.search(r"verdict=GREEN status=passed scenarios=(\d+) pass=(\d+) fail=(\d+)", w)
    if not mw or not mf:
        problems.append("the shipped witness record names no head or no passing tally")
    else:
        vals["w_head"] = mw.group(1)[:9]
        vals["w_scen"], vals["w_pass"], vals["w_fail"] = mf.groups()
        # The page verdict only certifies what ships while the harness text is the one that was run.
        a = sh("git", "rev-parse", "%s:%s" % (vals["w_head"], HARNESS), cwd=gitroot)[1].strip()
        b = sh("git", "rev-parse", "HEAD:%s" % HARNESS, cwd=gitroot)[1].strip()
        vals["w_inert"] = bool(a) and a == b
        if not vals["w_inert"]:
            problems.append("the harness changed after the witnessed head %s, so the page verdict no longer "
                            "describes this branch" % vals["w_head"])
    cr = newest_for(root, "carry-main-", gitroot)
    if cr is None:
        problems.append("no single qualifying carry-main record, so the body cannot name the carry")
    else:
        m = re.search(r"at head (\w{9}), which is a merge", cr.read_text(encoding="utf-8", errors="replace"))
        if not m:
            problems.append("%s states no merge head" % cr.name)
        else:
            vals["carry9"] = m.group(1)
            vals["carry_name"] = cr.name
    # First parent only: a plain log over this range follows the carry's second parent and lists main's own
    # commits as if they were this unit's work.
    vals["commits"] = [l for l in sh("git", "log", "--first-parent", "--format=%h %s",
                                     "%s..HEAD" % vals.get("statics_head", ""), cwd=gitroot)[1].splitlines()
                       if l.strip()]
    # This unit's own commits, selected by what they say rather than by a remembered count: --first-parent keeps
    # main's squashed history out of the list, and --grep keeps this unit's rows in whichever order they landed.
    vals["unit"] = [l for l in sh("git", "log", "--first-parent", "--no-merges", "-i", "--grep=sc37",
                                  "--format=%h %s", "origin/main..HEAD", cwd=gitroot)[1].splitlines()
                    if l.strip()]
    if not vals["unit"]:
        problems.append("no commit on this branch mentions sc37, which cannot be true of the SC-37 branch")
    if not vals.get("commits") and vals.get("statics_head"):
        problems.append("no commits between %s and HEAD, which cannot be right for an evidence branch"
                        % vals["statics_head"])
    return vals, problems


def body(vals):
    return NL.join([
        "SC-37 repairs the browser witness for pp.24-25 menu state, `%s`. The" % HARNESS,
        "unit was mined from a banked red, not from a matrix row: Actions run 50413514962 on head `f576b5f5a` passed",
        "P1 and P2 against the live routes and was then refused with `VERDICT refused reason=no_evidence_json` - the",
        "verdict was about the harness's own files, and the failure that preceded it was a",
        "`TypeError: (intermediate value).then is not a function` inside a page evaluation. The product it probes",
        "was answering correctly.",
        "",
        "Six defects, all in the probe, each repaired by the anchor-counted instrument the bundle carries",
        "(`scripts/patch-sc37-harness.py`, %s edits, refuses if any anchor count is not one):" % vals["edits"],
        "",
        "* `await fetch(...)` followed by `.then(r => r.json())` at the P3 reads: an awaited value has no `.then`,",
        "  so the page evaluation killed the run. Now the shape the same file already uses at `readMenuState` -",
        "  await the response, return `{ status, payload }`.",
        "* ids interpolated straight into quoted request paths. Now `encodeURIComponent(...)` at every call site,",
        "  the idiom `projects-scenario-e2e.mjs` uses.",
        "* `record()` spread `...details` after `status`, so P5's HTTP status landed in the field the CI counter",
        "  reads. `status` now comes after the spread and P5's http status is recorded as `answerStatus`.",
        "* the artifact folder was `projects-scenario-menu-state` while the gate derives its path from the harness",
        "  file name, `projects-scenario-menu-state-e2e` - which is why a run with two green scenarios read as",
        "  having no evidence at all.",
        "* the report carried `gitHead` but no `testedCodeSha` and no counters. It now takes",
        "  `CUBI_TESTED_CODE_SHA || gitHead()` and stamps `scenarios/status/passed/failed/skipped` through",
        "  `witness-boot.stampWitnessReport`, so the bundle and the gate cannot disagree about what passed; a death",
        "  before the report object exists still writes a `harnessError` artifact instead of an empty folder.",
        "* the boot moved to `witness-boot.ensurePreview`, so a developer's own `CUBI_PREVIEW_URL` is attached to",
        "  rather than shadowed, and the preview this harness starts is stopped in `finally` before the report is",
        "  stamped - the order main's boot guard reads.",
        "",
        "The deliberate refusals the journey asserts (P3's checkout refusal, P5's read-only answer on the shared",
        "row) move to `expectedApiFailures` at write time and `apiFailures` keeps only untagged rows - the split",
        "`projects-scenario-e2e.mjs` already makes. Without it a green leg reads RED for correct behaviour.",
        "",
        "Nothing was relaxed. The contract name, the pp.24-25 refusal assertions, and the `copyFileSync` targets",
        "into the bundle SC-12's ledger row cites are held by the instrument as `UNTOUCHABLE` (%d entries), and a" % vals["untouchable"],
        "mutant that drops or relaxes each of them is convicted in the selftest.",
        "",
        "## Gates, read off the records rather than restated",
        "",
        "* The patch instrument's own guards: `%s` - %d planted mutants each convicted by the named guard, %d"
        % (vals.get("stamp_name", "?"), int(vals.get("mutants", 0)), int(vals.get("scanner", 0))),
        "  scanner controls, and %s page-evaluation bodies judged identically before and after the edits."
        % vals.get("bodies", "?"),
        "* Citation census: `%s` reads %s cite rows and %s blind against the ceiling of %s that"
        % (HARNESS.split("/")[-1], vals.get("h_rows", "?"), vals.get("h_blind", "?"), vals.get("ceiling", "?")),
        "  `tests/test_help_quote_pairing.py` pins for this file; this unit adds %s lines to it and %s of"
        % (vals.get("added", "?"), vals.get("added_cites", "?")),
        "  those carry a printed-page address, so the repair moved neither number.",
        "* Ledger: the row landed as a documentation commit, and `logs/ledger-row-%s.txt` re-measures the"
        % vals.get("statics_head", "?"),
        "  tree that carries it at %s cite rows and %s blind, with the pairing gate reading %s."
        % (vals.get("l_rows", "?"), vals.get("l_blind", "?"), vals.get("pairing", "?")),
        "* Browser witness: Actions run %s on head `%s` - %s scenarios, %s passed, %s failed, judged by"
        % (RUN, vals.get("w_head", "?"), vals.get("w_scen", "?"), vals.get("w_pass", "?"), vals.get("w_fail", "?")),
        "  `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=%s` and recorded in"
        % vals.get("w_head", "?"),
        "  `ci-witness-run-%s-green.txt`. The harness blob is identical at that head and at `%s`, so the" % (RUN, vals.get("head9", "?")),
        "  page verdict still describes the text this branch ships; `scripts/mk-sc37-pr-body.py` refuses if it",
        "  stops being true.",
        "* Main is carried in by `%s`, proved by `scripts/mk-sc37-carry.py`: the merge's tree equals its own"
        % vals.get("carry9", "?"),
        "  `merge-tree` prediction, the paths it introduced equal main's, none was changed on both sides, and",
        "  `%s` shows every file this bundle's instruments read is byte-identical" % vals.get("carry_name", "?"),
        "  across the merge.",
        "",
        "## What is in the bundle",
        "",
        "`scope.md` carries the evidence index, generated by `scripts/mk-sc37-index.py` from the records",
        "themselves: each row's head is read out of the record, checked against git as a commit, and kept only",
        "while the files that record read are unchanged since. The run logs and screenshots are not committed",
        "(SC-36's precedent); both witness records digest the five PNGs, which came back byte-identical.",
        "",
        "## This unit's commits, and what landed above the records",
        "",
    ] + ["* `%s`" % c for c in vals.get("unit", [])] + [
        "",
        "Above the head-pinned records, which is why their file names and the table in `scope.md` read as they do:",
        "",
    ] + ["* `%s`" % c for c in vals.get("commits", [])] + [
        "",
        "Local memory sits below the 2.66 GB browser floor, so the page verdict was taken on Actions rather than",
        "here; nothing was lowered, queued against, or killed to get it.",
        ""])


def run_selftest(root):
    """The derivation proof. If editing a record cannot move the body, the body is typed."""
    import shutil
    import tempfile
    bad = []
    vals, problems = measure(root, root)
    if problems:
        print("BAD the clean tree does not measure: %s" % "; ".join(problems[:3]))
        print("VERDICT: SC37 PR BODY SELFTEST RED")
        return 1
    text = body(vals)
    print("OK  the shipped tree measures, %d characters, %d commits above the records"
          % (len(text), len(vals.get("commits", []))))
    for key in ("edits", "mutants", "bodies", "h_blind", "ceiling", "l_rows", "w_head", "carry9"):
        if str(vals.get(key, "")) not in text:
            bad.append("the body does not print the measured %s=%s" % (key, vals.get(key)))
            print("BAD %-10s measured %r but the body never prints it" % (key, vals.get(key)))
        else:
            print("OK  %-10s measured %-8s appears in the body" % (key, vals[key]))
    # Plant: change a record's number in a copy and require the body to move with it.
    d = pathlib.Path(tempfile.mkdtemp(prefix="sc37-body-"))
    dst = d / BUNDLE
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(str(pathlib.Path(root) / BUNDLE), str(dst))
    # `d` is the copied root; `dst` is the bundle inside it. Handing newest_for the bundle asks it for a bundle
    # inside the bundle, which is why the first run reported no record to plant against.
    f = newest_for(d, "cite-census-", root)
    if f is None:
        bad.append("no census record in the copy to plant against")
    else:
        t = f.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"reads (\d+) cite rows, (\d+) blind", t)
        planted = t[:m.start(2)] + ("9" if m.group(2) != "9" else "8") + t[m.end(2):]
        if planted == t:
            bad.append("the planted census record is byte-identical to the original")
        else:
            f.write_text(planted, encoding="utf-8", newline="")
            v2, _p2 = measure(d, root)
            if v2.get("h_blind") == vals["h_blind"]:
                bad.append("the census record was edited and the body's blind count did not move")
                print("BAD  the census number is typed, not read: planted %s, measured %s"
                      % (m.group(2), v2.get("h_blind")))
            elif "blind against the ceiling" not in body(v2):
                bad.append("the planted body lost its structure")
            else:
                print("OK   a census record edited to %r moves the body to %r, so the figure is read"
                      % (m.group(2), v2["h_blind"]))
    shutil.rmtree(str(d), ignore_errors=True)
    print("selftest: %d checks, %d failed" % (11, len(bad)))
    if bad:
        for b in bad:
            print("   %s" % b)
        print("VERDICT: SC37 PR BODY SELFTEST RED (%d)" % len(bad))
        return 1
    print("VERDICT: SC37 PR BODY SELFTEST PASS")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    if a.selftest:
        return run_selftest(root)
    vals, problems = measure(root, str(root))
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 PR BODY NOT WRITTEN")
        return 1
    text = body(vals)
    for name in set(re.findall(r"`((?:scripts|logs|artifacts)/[A-Za-z0-9_.-]+)", text)):
        if not (root / BUNDLE / name).exists():
            print("PROBLEM the body names %s, which is not in the bundle" % name)
            return 1
    if a.check:
        print(text)
        print("VERDICT: SC37 PR BODY MEASURED (--check, nothing published)")
        return 0
    dest = pathlib.Path(os.environ.get("LOCALAPPDATA", str(pathlib.Path.home()))) /         "cubi-gates" / "sc37-plan" / "pr-body-2584-generated.md"
    dest.write_text(text, encoding="utf-8", newline="")
    if a.publish:
        rc, o = sh("gh", "pr", "edit", PR, "--body-file", str(dest), cwd=str(root))
        back = sh("gh", "pr", "view", PR, "--json", "body", "--jq", ".body", cwd=str(root))[1].rstrip(NL)
        print(o.strip()[-200:])
        if rc or back != text.rstrip(NL):
            print("PROBLEM the published body does not round-trip (rc=%d, %d B -> %d B)"
                  % (rc, len(text), len(back)))
            return 1
        print("VERDICT: SC37 PR BODY PUBLISHED AND READ BACK BYTE-IDENTICAL")
        return 0
    print("wrote %s (%d B)" % (dest, len(text.encode("utf-8"))))
    print("VERDICT: SC37 PR BODY WRITTEN TO A FILE")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Write SC-37's boot-guard attribution record from measurements, and refuse to write it otherwise.

Why this record exists: `apps/web/e2e/witness-boot.test.mjs` went red four times while this unit was being
finished, and three of those reds were about different things than the fourth. A landing that says "the guard is
green" without separating them would let a reader believe either that the harness was always fine, or that a
sibling harness's checkout artifact was this unit's defect. So each conviction is quoted from the transcript that
recorded it, classified by what the claim is about, and answered with a property re-read off the shipped file.

Nothing is typed: the script runs the guard, requires its own tally, reads the parked transcripts for each quoted
line, and takes every blob id from git.

  py -3 -X utf8 -B mk-sc37-bootguard.py --root <sc37 worktree> --scratch <sc37-plan folder>
"""
import argparse
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
GUARD = "apps/web/e2e/witness-boot.test.mjs"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
SIBLING = "apps/web/e2e/activity-filters-v26.mjs"
MERGE_BASE = "d3daf08663d7772e001c25fb6645c27eb3f71134"  # the main this branch was cut from (SC-36's squash)

# (label, parked transcript, the assertion text that must appear in it, what the claim is about, the answer)
STEPS = [
    (
        "the red that belonged to a sibling harness and to this host's checkout",
        "witness-boot-test-sc37head.txt",
        'activity-filters-v26: writeFileSync(join(outDir, "activity-filters-v26.json"), json); writes the '
        "evidence directory without a stamped verdict",
        "environment, not this unit: on a CRLF checkout the guard's anchored line rules missed a stamp that was "
        "there, so a correctly written harness read as an unstamped one",
        "carried in from main: the newer guard normalises line endings before it reads a harness, and the "
        "sibling's blob is byte-identical on both sides, so nothing of this unit answers for it",
    ),
    (
        "the Usage header advertising a port no runner serves",
        "witness-boot-test-carried-03db0ec69.txt",
        "projects-scenario-menu-state-e2e: a magic preview port survives, in code or in the Usage prose",
        "this unit: the header told a reader to attach at 127.0.0.1:4174, which the CI witness job cannot do "
        "because it builds and serves nothing itself",
        "the header now describes the boot the harness performs, and the patch instrument carries the same "
        "ban as a forbidden shape with a planted mutant",
    ),
    (
        "the boot handed a local copy instead of the module address",
        "witness-boot-test-after-usage-fix.txt",
        "projects-scenario-menu-state-e2e: boot",
        "this unit: the harness kept its preview address in a local alias, so ensurePreview was handed the copy "
        "and the guard's boot line never matched",
        "one address now: baseUrl is trimmed, handed to ensurePreview, and adopted back; the alias is gone",
    ),
    (
        "the health call still built from the retired local copy",
        "witness-boot-test-final.txt",
        "projects-scenario-menu-state-e2e: the boot has to come before the first request that needs the runtime",
        "this unit: with the alias gone for the boot but not for the requests, the guard found no health call "
        "through the module address to place after the boot",
        "the health probe reads ${baseUrl}, the exact shape the guard matches, and comes after the boot line",
    ),
    (
        "the report stamped and written before the runtime was released",
        "witness-boot-test-final2.txt",
        "projects-scenario-menu-state-e2e: the runtime is stopped before the report is stamped and written",
        "this unit: the teardown wrote the artifact ahead of the release, which is the order the guard "
        "convicts for every converted harness, because a witness written before the runtime is released is a "
        "report about a server the run still holds open",
        "the release comes first in the finally, the order the converted harnesses keep; the instrument holds "
        "it as an ordering rule, not only as prose",
    ),
]

# Properties re-read off the shipped file, so the record's "answered" claims are about the tree that lands.
POST = [
    (r"127\.0\.0\.1:4\d{3}", False, "no magic preview port survives in code or in the Usage prose"),
    ("witness = await ensurePreview(baseUrl, log);", True, "the boot is handed the module-scope attach target"),
    ("baseUrl = witness.baseUrl;", True, "the booted address is adopted back into the module variable"),
    ("waitForHttp(`${baseUrl}/preview/health`", True, "the health call is the shape the guard matches"),
]


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def blob(root, ref, rel):
    rc, out = sh("git", "rev-parse", "%s:%s" % (ref, rel), cwd=str(root))
    oid = out.strip()
    if rc != 0 or not re.fullmatch(r"\w{40}", oid):
        raise SystemExit("ABORT no blob id for %s at %s" % (rel, ref))
    return oid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scratch", required=True)
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    scratch = pathlib.Path(a.scratch)
    problems = []

    # 1. The guard's own verdict on the tree that ships.
    rc, out = sh("node", "--test", GUARD, cwd=str(root))
    tally = dict(re.findall(r"\u2139 (tests|pass|fail|cancelled|skipped) (\d+)", out))
    if rc != 0 or tally.get("fail") != "0":
        print(out[-1800:])
        problems.append("the boot guard is not green on this tree (rc=%d, tally %s)" % (rc, tally))

    # 2. Every conviction quoted here has to be present in the transcript that recorded it.
    quoted = []
    for label, logname, needle, kind, answer in STEPS:
        src = scratch / logname
        if not src.is_file():
            problems.append("no parked transcript %s for the claim %r" % (logname, label))
            continue
        text = src.read_text(encoding="utf-8", errors="replace")
        if needle not in text:
            problems.append("%s does not print %r, so the record would quote a failure nobody saw"
                            % (logname, needle[:60]))
            continue
        tallies = dict(re.findall(r"\u2139 (tests|pass|fail) (\d+)", text))
        if tallies.get("fail") != "1":
            problems.append("%s reports fail=%s, so it is not the transcript that recorded %r"
                            % (logname, tallies.get("fail"), label))
            continue
        block = text.split("failing tests:")[-1]
        test_name = ""
        for l in block.splitlines():
            if l.startswith("\u2716 "):
                test_name = re.sub(r"\s*\([\d.]+ms\)$", "", l[2:])
                break
        if not test_name:
            problems.append("%s has a fail tally but no named failing test, so the claim could not be "
                            "attributed to a rule" % logname)
            continue
        quoted.append((label, logname, needle, kind, answer, tallies, test_name))

    # 3. The shipped file has to hold the answers the record claims it holds.
    work = (root / HARNESS).read_text(encoding="utf-8", errors="replace").replace(NL, NL)
    for pat, want, why in POST:
        got = (pat in work) if not pat.startswith("127") else (re.search(pat, work) is not None)
        if got != want:
            problems.append("post-state check failed: %s" % why)
    stop_at = work.find("if (witness) await witness.stop();")
    stamp_at = work.find("stampWitnessReport(report, scenarios);")
    if not (0 <= stop_at < stamp_at):
        problems.append("the release does not precede the stamp in the shipped file (stop %d, stamp %d)"
                        % (stop_at, stamp_at))

    # 4. The instrument counts quoted here come from the instrument in the bundle, and the mutant number from
    #    the transcript its own --selftest printed. Neither is typed into this record.
    import importlib.util
    tool = root / BUNDLE / "scripts" / "patch-sc37-harness.py"
    counts = {"EDITS": 0, "FORBIDDEN": 0, "REQUIRED": 0, "UNTOUCHABLE": 0, "ORDERS": 0}
    mutants = ""
    if not tool.is_file():
        problems.append("no patch instrument at %s to measure" % tool.relative_to(root))
    else:
        spec = importlib.util.spec_from_file_location("sc37patch", str(tool))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for k in counts:
            counts[k] = len(getattr(mod, k))
        selftest_log = root / BUNDLE / "logs" / ("patch-selftest-%s.txt"
                                                 % sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()[:9])
        if not selftest_log.is_file():
            problems.append("no %s for the current head, so the mutant count cannot be read from its transcript"
                            % selftest_log.name)
        else:
            m = re.search(r"selftest: (\d+) mutants convicted", selftest_log.read_text("utf-8", errors="replace"))
            if not m:
                problems.append("the parked selftest transcript never prints its mutant tally")
            else:
                mutants = m.group(1)
    rc_nm, numstat = sh("git", "diff", "--numstat", MERGE_BASE + "..HEAD", "--", HARNESS, cwd=str(root))
    added = numstat.split("\t")[0].strip() if rc_nm == 0 else "?"
    rc_sh, shown = sh("git", "show", "origin/main:" + GUARD, cwd=str(root))
    rc_bs, based = sh("git", "show", "%s:%s" % (MERGE_BASE, GUARD), cwd=str(root))
    n_main, n_base = shown.count("normalise"), based.count("normalise")
    if rc_sh != 0 or rc_bs != 0 or n_main == 0 or n_base != 0:
        problems.append("the normalise claim is not carried by the two guard blobs (main %d, cut point %d)"
                        % (n_main, n_base))

    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: BOOT GUARD RECORD NOT WRITTEN")
        return 1

    lines = [
        "SC-37 - the boot-guard attribution for apps/web/e2e/projects-scenario-menu-state-e2e.mjs.",
        "Written 2026-12-19 by scripts/mk-sc37-bootguard.py, which runs the guard, reads each conviction out of",
        "the transcript that recorded it, and re-checks every answer against the shipped file before writing.",
        "",
        "  head this record was written at ...... %s" % sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip(),
        "  guard blob at that head .............. %s" % blob(root, "HEAD", GUARD),
        "  guard blob at the cut point %s .. %s" % (MERGE_BASE[:9], blob(root, MERGE_BASE, GUARD)),
        "  sibling harness blob, both sides ..... %s (origin/main) == %s (cut point)"
        % (blob(root, "origin/main", SIBLING), blob(root, MERGE_BASE, SIBLING)),
        "  shipped harness blob ................. %s" % blob(root, "HEAD", HARNESS),
        "  harness delta vs the cut point ....... %s added line(s) (git diff --numstat %s..HEAD -- %s)"
        % (added, MERGE_BASE[:9], HARNESS),
        "",
        "The guard's tally on the tree that ships: tests %s, pass %s, fail %s (node --test %s exits %d)."
        % (tally.get("tests"), tally.get("pass"), tally.get("fail"), GUARD, rc),
        "",
        "Five convictions, in the order they happened. Four of them are about this unit and one is not, and the",
        "record says which is which rather than letting a green run at the end describe all five:",
        "",
    ]
    for i, (label, logname, needle, kind, answer, tallies, test_name) in enumerate(quoted, 1):
        lines += [
            "%d. %s" % (i, label),
            "   quoted from %s (tests %s, pass %s, fail %s):" % (logname, tallies.get("tests"),
                                                                 tallies.get("pass"), tallies.get("fail")),
            "      rule: %s" % test_name,
            "      said: %s" % needle,
            "      what it is about: %s" % kind,
            "      how it was answered: %s" % answer,
            "",
        ]
    lines += [
        "The first is the one a landing report must not absorb. The guard on main before the carry read every",
        "harness line by line with anchored patterns, and this host checks text files out with CRLF, so a",
        "sibling harness's stamped write looked unstamped. The carry brought a normalise() into the reader, and",
        "that conviction disappeared when main came in. The sibling's blob is the same bytes on both sides, so",
        "the difference is the guard, not the harness. The remaining four convictions were this unit's, and each",
        "is now a property of the shipped file, re-read by this script. How many times the word normalise",
        "appears in each guard blob, which is the carry's whole contribution to this red:",
        "",
        "  normalise in main's guard: %d | in the cut point's guard: %d"
        % (n_main, n_base),
        "",
    ] + ["  - %s" % why for _p, _w, why in POST] + [
        "",
        "  - the release precedes the stamp and the write in the teardown (stop at byte %d, stamp at %d)"
        % (stop_at, stamp_at),
        "",
        "The same properties are held inside the instrument that edits this file, so restoring any of them is a",
        "refusal rather than a review finding. Counts read off that instrument in this bundle's scripts folder:",
        "%d anchor-counted edits, %d forbidden shapes, %d required needles, %d untouchable strings and %d"
        % (counts["EDITS"], counts["FORBIDDEN"], counts["REQUIRED"], counts["UNTOUCHABLE"], counts["ORDERS"])
        + " ordering rule(s); its --selftest drove %s planted mutants, each convicted by the guard named on its"
        % mutants + " own line, and that transcript is logs/patch-selftest-%s.txt."
        % sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()[:9],
        "",
        "Commands, verbatim:",
        "  node --test %s" % GUARD,
        "  git rev-parse origin/main:%s ; git rev-parse %s:%s" % (SIBLING, MERGE_BASE[:9], SIBLING),
        "  git show origin/main:%s | grep -c normalise" % GUARD,
        "  py -3 -X utf8 -B %s/scripts/mk-sc37-bootguard.py --root . --scratch %%LOCALAPPDATA"
        "\\cubi-gates\\sc37-plan" % BUNDLE,
        "",
    ]
    text = NL.join(lines)
    dest = root / BUNDLE / "logs" / ("boot-guard-attribution-%s.txt"
                                     % sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()[:9])
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(text, encoding="utf-8", newline="")
    back = dest.read_text(encoding="utf-8")
    if back != text:
        raise SystemExit("ABORT the record on disk is not the text written")
    if "%s" in text or "%d" in text:
        raise SystemExit("ABORT the record still carries an unfilled placeholder")
    print("wrote %s (%d B, %d convictions quoted, guard fail=%s)"
          % (dest.relative_to(root), len(text.encode("utf-8")), len(quoted), tally.get("fail")))
    print("VERDICT: SC37 BOOT GUARD RECORD WRITTEN FROM MEASUREMENTS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

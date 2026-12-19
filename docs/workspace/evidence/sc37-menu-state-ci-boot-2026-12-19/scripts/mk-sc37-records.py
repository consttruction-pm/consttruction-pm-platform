"""Park SC-37's two static records next to the harness they measure, generated from the tools' own output.

Nothing here is typed: the script runs the instrument and the census, requires each to end with its own verdict
line, and writes the transcript under a provenance header that names the command, the head, and the file counts.
It writes only inside the evidence bundle and refuses if the bundle path is not the one this unit owns.

  py -3 -X utf8 -B mk-sc37-records.py --root <sc37 worktree> --scratch <sc37-plan folder>
"""
import argparse
import datetime
import pathlib
import re
import subprocess

NL = chr(10)
BUNDLE = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
INSTRUMENT = "patch-sc37-harness.py"
HARNESS = "apps/web/e2e/projects-scenario-menu-state-e2e.mjs"
CHECKER = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
CORPUS = "docs/reference/help/engineering-v26/pages.txt"
# The census tool is SC-36's, which lands before this unit. Inside this checkout it is repo-relative; the
# --dumper flag exists because this worktree can be cut from a main that does not carry that bundle yet, in
# which case the same tool is read from the SC-36 line's own checkout.
DUMPER = "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/scripts/dump-cites.py"


def sh(*args, cwd=None):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=cwd)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def head(root):
    return sh("git", "rev-parse", "HEAD", cwd=str(root))[1].strip()


def porcelain(root):
    return [l for l in sh("git", "status", "--porcelain", cwd=str(root))[1].splitlines() if l.strip()]


def state(root):
    """Describe the tree the measurement ran on: tracked edits would change what is measured, the bundle's own
    untracked records are this script writing itself into the folder, which changes no cite and no assertion."""
    rows = porcelain(root)
    tracked = [r for r in rows if not r.startswith("??")]
    untracked = [r for r in rows if r.startswith("??")]
    inside = all(r[3:].strip('"').replace("\\", "/").startswith(BUNDLE) for r in untracked)
    return "%d tracked modification(s), %d untracked%s" % (
        len(tracked), len(untracked), " (this bundle's own records)" if inside and untracked else "")


def header(title, root, commands, extra=()):
    lines = [
        "SC-37 - " + title,
        "Taken 2026-12-19 in the Line 2 SC-37 worktree at head %s (%s), branch %s."
        % (head(root)[:9], state(root),
           sh("git", "rev-parse", "--abbrev-ref", "HEAD", cwd=str(root))[1].strip()),
        "Commands, verbatim:",
    ]
    lines += ["  " + c for c in commands]
    lines += list(extra)
    lines.append("")
    return lines


def ledger_paragraph(has_row, rows, blind):
    """The census dumps the ledger as the tree holds it, so the sentence has to know whether this unit's row is
    already in that tree. Written unconditionally it lied on the second run of the same unit: after the row landed,
    the record still said "before this unit's ledger row" while printing the after numbers."""
    if has_row:
        return [
            "The same dump covers the ledger as this head holds it, with this unit's row already in it: %s cite"
            % rows,
            "rows, %s blind. The row's own record re-measures those numbers, the pairing gate, the numstat and the"
            % blind,
            "blob ids in the tree that carries the append, because an append to that file is the one edit in this",
            "unit that can move a cite count.",
        ]
    return [
        "The same dump covers the ledger as the tree holds it now, before this unit's ledger row: %s cite rows,"
        % rows,
        "%s blind. The ledger row is measured again by its own record once it is written, because an append to that"
        % blind,
        "file is the one edit in this unit that can move a cite count.",
    ]


def ledger_has_row(root):
    text = (pathlib.Path(root) / "docs" / "audit" / "fix-log-scenario.md").read_text("utf-8", errors="replace")
    return "### SC-37 " in text


def selftest():
    """Both shapes must be said by the tree they describe and never by the other. The control is the opposite
    clause: a paragraph that can produce both wordings is not describing anything."""
    bad = []
    cases = [(False, "before this unit's ledger row", "with this unit's row already in it"),
             (True, "with this unit's row already in it", "before this unit's ledger row")]
    for has_row, want, forbid in cases:
        lines = ledger_paragraph(has_row, "155", "84")
        text = NL.join(lines)
        if want.replace(" this unit's", "") not in text.replace(" this unit's", ""):
            bad.append("has_row=%s does not say %r" % (has_row, want))
        if forbid in text:
            bad.append("has_row=%s also says %r" % (has_row, forbid))
        if "155" not in text or "84" not in text:
            bad.append("has_row=%s loses one of the two numbers it must print" % has_row)
        print("%s has_row=%-5s -> %s" % ("OK " if not [b for b in bad if "has_row=%s" % has_row in b] else "BAD",
                                          has_row, want))
    print("selftest: %d states judged, %d misjudged" % (len(cases), len(bad)))
    if bad:
        for b in bad:
            print("   %s" % b)
        print("VERDICT: SC37 RECORDS SELFTEST RED (%d misjudged)" % len(bad))
        return 1
    print("VERDICT: SC37 RECORDS SELFTEST PASS")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="judge the two ledger sentences the census can write, without measuring")
    ap.add_argument("--pristine-ref", default="HEAD~1",
                    help="the commit whose harness blob is the unpatched text the instrument anchors on")
    ap.add_argument("--dumper", default=DUMPER,
                    help="path to SC-36's dump-cites.py, inside this checkout or in the SC-36 worktree")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    dumper = str(pathlib.Path(a.dumper) if pathlib.Path(a.dumper).is_absolute()
                 else pathlib.Path(a.root) / a.dumper)
    if not pathlib.Path(dumper).is_file():
        print("ABORT no census tool at %s; pass --dumper at the line that carries it" % dumper)
        return 1
    root = pathlib.Path(a.root)
    scratch = pathlib.Path(a.scratch)
    bundle = root / BUNDLE
    if not bundle.is_dir():
        print("ABORT the bundle folder %s does not exist yet" % bundle)
        return 1
    logs = bundle / "logs"
    logs.mkdir(exist_ok=True)
    problems = []

    # 1. The patch instrument's own guard selftest, run against the pristine bytes this branch carries.
    inst = scratch / INSTRUMENT
    pristine = scratch / "pristine-for-record.mjs"
    rc, blob = 1, ""
    raw = subprocess.run(["git", "show", a.pristine_ref + ":" + HARNESS], capture_output=True, cwd=str(root)).stdout
    if not raw or b"\r" in raw:
        problems.append("HEAD blob of the harness is empty or already carries CR")
    else:
        pristine.write_bytes(raw.replace(b"\n", b"\r\n"))
        rc, out = sh("py", "-3", "-X", "utf8", "-B", str(inst), "--file", str(pristine), "--selftest")
        if rc != 0 or "VERDICT: SC37 PATCH GUARDS SELFTEST PASS" not in out:
            problems.append("selftest rc=%d, verdict line absent" % rc)
        else:
            mutants = len(re.findall(r"^mutant \[", out, re.M))
            scanned = re.findall(r"^scanner \[(.*?)\]: (\w+)", out, re.M)
            gate = re.search(r"parse gate: (\d+) bodies judged", out)
            released = [s for s in scanned if s[1] != "released" and s[1] != "reported"]
            if scanned and released:
                problems.append("scanner control %s came out %s" % (released[0][0], released[0][1]))
            scanner_lines = [
                "The bodies are found by a lexical scanner now, not by a pattern over the whole file, and the",
                "%d scanner controls in the transcript are the reason that is worth saying: the first one plants"
                % len(scanned),
                "a comment that spells a template assignment, and the pattern the scanner replaced counts two",
                "body starts on that text where the scanner counts one. The harness text itself is judged",
                "%d page-evaluation bodies, and every control line names what the replaced pattern saw."
                % (int(gate.group(1)) if gate else 0),
                "",
            ] if scanned and gate else []
            lines = header(
                "the patch instrument's guard selftest, driven against the pristine harness",
                root,
                ["git show %s:%s  (blob LF-normalised to CRLF into %s, the text the anchors were written against)"
                 % (a.pristine_ref, HARNESS, pristine.name),
                 "py -3 -X utf8 -B %s --file %s --selftest" % (INSTRUMENT, pristine.name)],
                ["%d mutants, each convicted by the guard named on its own line; the fully patched text is"
                 % mutants,
                 "released by the same judge and the untouched text is convicted, which is what stops the",
                 "guards being decoration. The parse-gate line above it counts the page-evaluation bodies the",
                 "splicer extracts, before and after the edits, so an edit that truncated a template would move",
                 "that number rather than pass silently.",
                 "",
                 ] + scanner_lines + ["transcript:", ""] + out.rstrip().splitlines() + [""])
            text = NL.join(lines)
            (logs / ("patch-selftest-%s.txt" % head(root)[:9])).write_text(text, encoding="utf-8", newline="")
            print("wrote patch-selftest-%s.txt (%d B, %d mutants)" % (head(root)[:9], len(text.encode('utf-8')), mutants))

    # 2. The citation census over the shipped harness and the ledger, with the harness diff checked for new cites.
    rc_c, census = sh("py", "-3", "-X", "utf8", "-B", dumper,
                      str(root), CHECKER, CORPUS, HARNESS, "docs/audit/fix-log-scenario.md", cwd=str(root))
    m = re.search(r"%s: (\d+) cite rows, (\d+) blind" % re.escape(HARNESS.split("/")[-1]), census)
    lm = re.search(r"docs/audit/fix-log-scenario\.md: (\d+) cite rows, (\d+) blind", census)
    total = re.search(r"files scanned (\d+) \| rows (\d+) \| markdown code-span mentions skipped (\d+)", census)
    if rc_c != 0 or not m or not lm or not total:
        problems.append("census rc=%d, summary lines absent (harness %s, ledger %s, header %s)"
                        % (rc_c, bool(m), bool(lm), bool(total)))
    elif int(m.group(2)) > 4:
        problems.append("census reads %s blind rows for the harness, above the ceiling of 4 that "
                        "tests/test_help_quote_pairing.py holds for this file" % m.group(2))
    # The added lines must carry no printed-page address, or the ceiling statement above would be about a
    # different file than the one this unit shipped.
    rc_d, diff = sh("git", "diff", "-U0", a.pristine_ref + "..HEAD", "--", HARNESS, cwd=str(root))
    CITE = re.compile(r"\bp\.\s?\d{1,3}(?:\s?(?:-|--)\s?(?:pp?\.\s?)?\d{1,3})?\b")
    added = [l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    new_cites = [l for l in added if CITE.search(l[1:])]
    lines = header("citation census over the shipped harness", root,
                   ["py -3 -X utf8 -B %s %s %s %s %s docs/audit/fix-log-scenario.md"
                    % (dumper, str(root), CHECKER, CORPUS, HARNESS)])
    block = []
    cl = census.splitlines()
    for i, l in enumerate(cl):
        if l.startswith("== ") and HARNESS.split("/")[-1] in l:
            for j in range(i, len(cl)):
                if j > i and cl[j].startswith("== "):
                    break
                if cl[j].strip():
                    block.append(cl[j])
            break
    if not block:
        problems.append("the harness block is absent from the census output, so nothing could be quoted verbatim")
    lines += [
        "tests/test_help_quote_pairing.py holds a ceiling of 4 blind cite rows for this file (BLIND_AFTER). The",
        "census over the shipped harness reads %s cite rows, %s blind, so the ceiling is met. This unit's commit"
        % (m.group(1), m.group(2)),
        "adds %d lines to that file and %d of them carry a printed-page address, so the repair moved neither"
        % (len(added), len(new_cites)),
        "number: the sentences it writes are about the harness's own plumbing, not about the Help booklet.",
        "",
    ]
    lines += (ledger_paragraph(ledger_has_row(root), lm.group(1), lm.group(2)) if lm
              else ["The dump prints no ledger summary line, so this record has no ledger number to state."])
    lines += [
        "",
        "harness rows, verbatim from the dump:",
        "",
    ] + block + [""]
    rc_n2, num2 = sh("git", "diff", "--numstat", a.pristine_ref + "..HEAD", "--", HARNESS, cwd=str(root))
    lines += ["git diff --numstat %s..HEAD -- %s: %s" % (a.pristine_ref, HARNESS, num2.strip() or "(no diff)"),
              "git diff --numstat %s..HEAD -- docs/audit/fix-log-scenario.md: %s"
              % (a.pristine_ref, sh("git", "diff", "--numstat", a.pristine_ref + "..HEAD", "--",
                                    "docs/audit/fix-log-scenario.md", cwd=str(root))[1].strip() or "(no diff)"), ""]
    text = NL.join(lines)
    if not a.check_only:
        (logs / ("cite-census-%s.txt" % head(root)[:9])).write_text(text, encoding="utf-8", newline="")
    print("census: harness %s rows %s blind | added lines %d | added cite lines %d | file %d B"
          % (m.group(1) if m else "?", m.group(2) if m else "?", len(added), len(new_cites),
             len(text.encode("utf-8"))))

    # 3. The diffstat of the unit's code change, quoted from git rather than retyped.
    rc_n, num = sh("git", "diff", "--numstat", a.pristine_ref + "..HEAD", "--", HARNESS, cwd=str(root))
    print("numstat: %s" % num.strip())
    if problems:
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: SC37 RECORDS NOT WRITTEN")
        return 1
    print("VERDICT: SC37 RECORDS WRITTEN FROM THE TOOLS OWN OUTPUT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

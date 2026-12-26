"""Book the CB-62c hold into D-727 and into ADM-004p's acceptance row, with every number measured.

Run 51895007813 (PR #2850, head `1e14f35bd`) went red on three legs of `tests/test_toolbar_icon_first_run.py`, and the
cause is not this unit's product: adding `dict.global-codes` to the command register required running the extractor, and
the extractor answers `default_visible` from the live registry, which since CB-62c derives that field inside `cmd()` from
the very generated list the icon tool emits. `revert_first_run_collateral.py` holds the eleven cells that loop touches
back to main's bytes and restores `icon-first-run.tsv`; this script writes what that decision costs, so the ledger names
the staleness instead of inheriting it silently.

Nothing here is typed from memory: the eleven ids, the flip direction and the icon rows come from that script's own
measurements, the CHECK FAILED / ERR_MODULE_NOT_FOUND / CHECK GREEN lines come from re-running the three tools at
execution time, the test tallies come from pytest, and the booking-path census comes from `git diff` against the
witnessed head plus the untracked files this commit adds. The register and the matrix are pure CRLF and the matrix row is
one unbroken line whose cells may not contain a pipe, so every replacement is count-asserted before it is written and the
field count and date-led census are re-measured after.

Usage: py -3 -u book_first_run_hold.py
Exit: 0 = both files rewritten and every cited measurement reproduced.
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOLS = "docs/qa/tools/v26-help-parity-audit"
REG = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
WIT = "6bc586e7ea0a6999d65361f0a3eeba4b8b054761"
RUN = "51895007813"
EXTRACT = TOOLS + "/extract-cubi-commands.mjs"
ICONTOOL = TOOLS + "/help-icon-first-run.mjs"
NUMBER = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
          10: "ten", 11: "eleven", 12: "twelve"}


def run(*args):
    p = subprocess.run(args, cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def lines(text):
    return text.replace("\r\n", "\n").split("\n")


# --- measurements -------------------------------------------------------------------------------------------------
rc_tsx, out_tsx = run("node", "apps/web/node_modules/tsx/dist/cli.mjs", EXTRACT, "--check")
printed = re.findall(r"^\s+line (\d+):", out_tsx, re.M)
tail = re.search(r"regenerate (\d+) commands / (\d+) families", out_tsx)
assert rc_tsx == 1 and printed and tail, (rc_tsx, out_tsx[:300])
rc_node, out_node = run("node", EXTRACT, "--check")
err = re.search(r"(ERR_[A-Z_]+)", out_node)
assert rc_node == 1 and err, (rc_node, out_node[:300])
rc_icon, out_icon = run("node", ICONTOOL, "--check")
m = re.search(r"dispositions (\{[^}]*\})", out_icon)
assert rc_icon == 0 and m, (rc_icon, out_icon[:300])
icon_disp = m.group(1).replace('"', "")
hide_n = re.search(r'"hide":\s*(\d+)', out_icon).group(1)

rc_py, out_py = run(sys.executable, "-m", "pytest", "tests/test_toolbar_icon_first_run.py",
                    "tests/test_cubi_command_register_check.py", "-q")
tally = re.search(r"(\d+) passed, (\d+) skipped", out_py)
assert rc_py == 0 and tally, out_py[-800:]
first_run_n, register_skip_n = tally.group(1), tally.group(2)
print("measured: tsx --check rc=%d printing %d of the drift lines, tail %s commands / %s families"
      % (rc_tsx, len(printed), tail.group(1), tail.group(2)))
print("measured: bare node rc=%d %s | icon --check rc=%d %s, hide=%s" % (rc_node, err.group(1), rc_icon, icon_disp, hide_n))
print("measured: pytest first-run %s passed, register gate %s skipped" % (first_run_n, register_skip_n))

held_ids = sorted(re.findall(r"^\s+file:\s+(\S+)\t", out_tsx, re.M))
print("measured: ids named in the printed drift block: %d" % len(held_ids))

import json
hold = json.loads((REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/first-run-hold.json")
                  .read_bytes().decode("utf-8"))
held = sorted(hold["held"])
assert len(held) == 11 and set(held_ids) <= set(held), (len(held), held_ids)
assert hold["bare_node_err"] == err.group(1) and hold["icon_rc"] == rc_icon, hold
print("measured: first-run-hold.json pins %d held ids, tsx rc %s, bare node rc %s, icon rc %s"
      % (len(held), hold["extractor_tsx_rc"], hold["bare_node_rc"], hold["icon_rc"]))

rc_head, head_sha = run("git", "rev-parse", "HEAD")
assert head_sha.strip().startswith("1e14f35bd"), head_sha

TOOLS_TSV = TOOLS + "/cubi-command-register.tsv"
work_reg = [l for l in lines((REPO / TOOLS_TSV).read_bytes().decode("utf-8")) if l.strip()][1:]
rc_m, main_reg = run("git", "show", "ed41d42c1adc3d0418c6b68d031fc7848b43b01f:" + TOOLS_TSV)
main_ids = {l.split("\t")[0] for l in lines(main_reg) if l.strip()}
added_rows = [l.split("\t")[0] for l in work_reg if l.split("\t")[0] not in main_ids]
assert added_rows == ["dict.global-codes", "tools.progress-spotlight"], added_rows
print("measured: register rows this unit adds: %s" % added_rows)

rc_un, untracked = run("git", "status", "--porcelain", "--untracked-files=all",
                       "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26")
adds = [l[3:].strip() for l in lines(untracked) if l.startswith("??") and "warning:" not in l]
adds = [p for p in adds if "prove_" not in p]          # the landing instruments join the follow-up paperwork commit
rc_d, diffd = run("git", "diff", "--name-only", WIT)
booking = sorted(set(p for p in lines(diffd) if p and not p.startswith("warning:")) | set(adds) | {
    REG.relative_to(REPO).as_posix(), MD.relative_to(REPO).as_posix()})
qa = [p for p in booking if p.startswith("docs/qa")]
ws = [p for p in booking if p.startswith("docs/workspace")]
assert not [p for p in booking if p.startswith(("src/", "apps/"))], booking
assert REG.relative_to(REPO).as_posix() in qa and MD.relative_to(REPO).as_posix() in ws
assert TOOLS + "/cubi-command-register.tsv" in qa and TOOLS + "/icon-first-run.tsv" in qa
print("booking set against %s: %d paths, docs/qa %d, docs/workspace %d" % (WIT[:9], len(booking), len(qa), len(ws)))
for p in booking:
    print("   ", p)


def sub(path, pairs):
    raw = path.read_bytes().decode("utf-8")
    assert "\n" not in raw.replace("\r\n", ""), "%s: expected a pure CRLF file" % path.name
    for old, new, want in pairs:
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
        got = raw.count(old)
        assert got == want, (path.name, old[:70], "found %d, wanted %d" % (got, want))
        raw = raw.replace(old, new)
    path.write_bytes(raw.encode("utf-8"))
    back = path.read_bytes().decode("utf-8")
    assert "\n" not in back.replace("\r\n", ""), "%s: mixed terminators written" % path.name
    return back


# --- the decision entry -------------------------------------------------------------------------------------------
# The anchor is spliced out of the register itself rather than retyped, so a rewrap of the paragraph cannot make this
# script write into the wrong place; the paragraph runs from the "guarded by hand" sentence to the "does not widen" close.
_reg_lines = REG.read_bytes().decode("utf-8").split("\r\n")
_i = next(n for n, l in enumerate(_reg_lines) if "The register is therefore guarded by hand:" in l)
_j = next(n for n, l in enumerate(_reg_lines) if l.endswith("does not widen to it."))
assert _i < _j and _j - _i < 8, (_i, _j)
OLD_TAIL = "\n".join([_reg_lines[_i][_reg_lines[_i].index("The register is therefore guarded by hand:"):]]
                     + _reg_lines[_i + 1:_j + 1])   # bare LF here; sub() applies the file's CRLF exactly once
NEW_TAIL = (
    "The register is therefore guarded by hand, and on this head it is guarded by hand *and* held stale on purpose, "
    "because of what the guard found.\n"
    "\n"
    "The other half of that hole is what this unit's own CI caught, and it is booked here because it changed how this row\n"
    "was written. Gate run %(run)s on head `1e14f35bd` failed three legs of `tests/test_toolbar_icon_first_run.py`, and no\n"
    "product file of CB-62c's moved: this unit had to add `dict.global-codes` to the register, so the register was\n"
    "regenerated, and the extractor answers `default_visible` from the live registry (`extract-cubi-commands.mjs:58`,\n"
    "`command.default_visible === false ? \"no\" : \"yes\"`), which since CB-62c computes that field inside `cmd()` as\n"
    "`!ICON_FIRST_RUN_HIDDEN_IDS.includes(id)` (`workspace-toolbar-registry.ts:257`). An honest regeneration therefore\n"
    "flips %(nheld)s cells `yes` -> `no` - %(held)s - and `help-icon-first-run.mjs` takes its shipped default from exactly\n"
    "those cells (:178 `const shipped = cat.default_visible`), so %(hide)s rows of `icon-first-run.tsv` move from\n"
    "`disagrees`/`hide` to `agrees`/`already-hidden`. That pair is self-consistent - `--check` on the icon tool stayed\n"
    "GREEN through the whole episode - and it is the *tests* that read the table which went red: the plant loses its\n"
    "`hide` anchor, `generated [...] vs derived []` reports eleven generated ids against an empty derived set, and the\n"
    "`disagrees` booking disappears. The generator shows why main's stale cells are load-bearing rather than merely old:\n"
    "its emit path writes `toolbar-icon-first-run.generated.ts` from `derived.filter(x => x.action === \"hide\")` (:248),\n"
    "so re-emitting against the honest register ships an empty hidden list and un-hides the eleven rail icons the\n"
    "derivation exists to hide. The loop is closed on itself, and nothing on the line can see it because the register's\n"
    "own gate skips.\n"
    "\n"
    "This unit therefore holds the %(nheld)s cells at main's bytes and restores `icon-first-run.tsv` to main's blob\n"
    "(`revert_first_run_collateral.py`, with `first-run-hold.json` beside it pinning the eleven held ids and the four\n"
    "runnability and derivation results), and keeps the %(rows)s rows the extractor legitimately added\n"
    "(`dict.global-codes`, `tools.progress-spotlight`). The cost is stated rather than hidden, measured on the held tree:\n"
    "`extract-cubi-commands.mjs --check` under tsx now exits %(tsxfc)d reporting the held cells - it prints %(printed)d of\n"
    "them, first `line %(firstline)s`, over %(cmds)s commands / %(fams)s families - while under bare node the same\n"
    "invocation exits %(nodefc)d with `%(err)s`, which is the skip this entry opened with. The icon tool is green again\n"
    "with %(hide)s `hide` rows and dispositions %(disp)s, `tests/test_toolbar_icon_first_run.py` passes %(frn)s legs and\n"
    "`tests/test_cubi_command_register_check.py` reports %(rns)s skipped. Breaking the loop - an emit path that reads the\n"
    "derivation instead of a register column, and a fixture whose runner can import TypeScript - is the follow-up unit this\n"
    "entry has named twice now; a witness unit does not decide another unit's evidence contract to get its own gate green."
) % dict(run=RUN, nheld=NUMBER[len(held)], held=", ".join("`%s`" % i for i in held), rows=NUMBER[len(added_rows)],
         tsxfc=rc_tsx, printed=len(printed), firstline=printed[0], cmds=tail.group(1), fams=tail.group(2),
         nodefc=rc_node, err=err.group(1), hide=hide_n, disp=icon_disp, frn=first_run_n, rns=register_skip_n)

reg_text = sub(REG, [(OLD_TAIL, NEW_TAIL, 1)])
assert "CHECK OK over 135 commands" not in reg_text.replace("\r\n", " ")
print("register rewritten; D-727 still the entry at line",
      1 + next(n for n, l in enumerate(reg_text.split("\r\n")) if l.startswith("### D-727 ")))

# --- the acceptance row -------------------------------------------------------------------------------------------
md_pairs = [
    (
        "No product file moved in the booking commits: git diff --name-only 6bc586e7e HEAD names six docs/qa paths and "
        "three docs/workspace paths - the suite register row, the re-scored parity rows, the two pinned evidence files, "
        "this unit's decision entry, this acceptance row and the scripts that wrote them - nothing under src/ or apps/web/.",
        "No product file moved in the booking commits: git diff --name-only 6bc586e7e HEAD names %(qan)s docs/qa paths and "
        "%(wsn)s docs/workspace paths - the suite register row, the re-scored parity rows, the two pinned evidence files, "
        "the command register and the first-run table held to main's bytes, this unit's decision entry, this acceptance row "
        "and the scripts that wrote and measured them - nothing under src/ or apps/web/.",
        1,
    ),
    (
        "which D-727 measures and books as a named follow-up instead of hardening inside a witness unit.",
        "which D-727 measures and books as a named follow-up instead of hardening inside a witness unit; and the register "
        "this row ships holds %(nheld)s of its default_visible cells at main's bytes on purpose - an honest regeneration turns "
        "them no, which is true of the shipped product and empty of CB-62c's emit path, because that path builds the hidden "
        "list from rows whose action is hide (help-icon-first-run.mjs:248), so this row books the held cells, the CHECK "
        "FAILED that now covers them, and the loop as D-727's follow-up rather than deciding another unit's evidence "
        "contract to get this gate green.",
        1,
    ),
]
vals = dict(qan=NUMBER[len(qa)], wsn=NUMBER[len(ws)], nheld=NUMBER[len(held)])
sub(MD, [(a % vals, b % vals, n) for a, b, n in md_pairs])

back = MD.read_bytes().decode("utf-8")
row = next(l for l in back.split("\r\n") if l.startswith("| 2026-12-26 | ADM-004p ("))
cells = row.split("|")
bl = back.split("\r\n")
print("matrix row at file line:", bl.index(row) + 1, "| fields:", len(cells) - 2, "| cell lengths:",
      [len(c.strip()) for c in cells])
print("date-led rows now:", sum(1 for l in bl if l.startswith("| 2026-")))
assert len(cells) - 2 == 4 and cells[0] == "" and cells[-1] == ""
assert sum(1 for l in bl if l.startswith("| 2026-")) == 269
assert "%(" not in row, "a format placeholder survived into the row"
sys.exit(0)

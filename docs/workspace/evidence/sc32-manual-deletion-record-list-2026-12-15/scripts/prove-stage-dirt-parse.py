"""Prove the staging tool reads `git status --porcelain` correctly, and prove the bug it replaced was real.

Why this exists: `stage-2480-evidence.py` builds its `git()` helper with `.strip()` over the whole stdout, which removes
the leading space of the FIRST status line only. Until this run it then sliced each line at a fixed offset (`l[3:]`),
so exactly one path - whichever sorts first - was read one character short. On the live worktree that misread a file the
bundle owns (`logs/instrument-compile-census.txt`) as "somebody else's dirt" and aborted a staging run whose sources were
correct, and the same slice in the post-`add` block would have dropped a staged path and aborted a correct commit with
`staged N paths for M planned files`.

The function under test is read out of the shipped file between its `#PORCELAIN_ROWS_START` / `#PORCELAIN_ROWS_END`
markers and executed here, so this proves the bytes that ship, not a copy kept in this file. Every state is driven twice:
once with git's real output (leading space) and once with the first line stripped the way `git()` delivers it. A parse
that only works on one of those two is the bug.

The old rule is driven over the same states as a control. It must misread at least one state, otherwise this proof has
nothing to show - a guard that never fails proves nothing.

Run: py -X utf8 prove-stage-dirt-parse.py
"""
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SRC = MS / "stage-2480-evidence.py"
WT = MS / "wt-2480"
REL = "docs/workspace/evidence/sc32-manual-deletion-record-list-2026-12-15"

text = SRC.read_text(encoding="utf-8")
# Slice by marker positions rather than one combined regex: take the def block from its signature to the end marker.
# The function is exec'd whole (an indented body alone is an IndentationError), and the markers are the anchor that this
# is the guarded function and not a lookalike elsewhere in the file.
head = "def porcelain_rows(text):"
start = text.find(head)
end = text.find("#PORCELAIN_ROWS_END")
if start < 0 or end < start:
    print("ABORT the shipped staging tool carries no porcelain_rows definition closed by its PORCELAIN_ROWS_END marker "
          "(def at %d, marker at %d), so there is nothing to judge" % (start, end))
    sys.exit(1)
ns = {"re": re}
exec(text[start:end], ns)
rows = ns["porcelain_rows"]

head9 = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True,
                       text=True).stdout.strip()
if len(head9) != 9:
    print("ABORT cannot read the worktree head, so no head-bound target name can be built")
    sys.exit(1)
# Two shapes of target name ship in FILES: a literal, and a head-bound one written as `"logs/x-%s.txt" % head9`. Reading
# only the first shape makes every head-bound record look like foreign dirt, which is a bug in this parse, not in the
# tool - so both are collected and the head comes from the worktree rather than from memory.
plain = re.findall(r'\(\s*(?:MS|SP)\s*/\s*"[^"]+"\s*,\s*"([^"]+)"\s*\)', text)
bound = re.findall(r'\(\s*(?:MS|SP)\s*/\s*\([^)]*\)\s*,\s*"([^"]+)"\s*%\s*head9\s*\)', text)
targets = set(str(REL) + "/" + t for t in plain)
targets |= set(str(REL) + "/" + (t % head9) for t in bound)
print("FILES targets parsed: %d literal + %d head-bound at %s = %d" % (len(plain), len(bound), head9, len(targets)))
if len(targets) < 40:
    print("ABORT parsed only %d targets from the shipped FILES list; the parse is broken, not the tool" % len(targets))
    sys.exit(1)

# (label, git line as git prints it, owned?) - owned means "a path this bundle's FILES list writes".
# Lane logs are deliberately not used here: `logs/gates-2480-carried<N>.log` names enter FILES at runtime (the
# superseded-lane loop), so a static parse of the shipped file cannot name them, and claiming one here would test the
# table rather than the tool. The live cross-check below covers the real worktree, including paths FILES only builds
# while running. Lane logs are
# appended to FILES at runtime by the superseded-loop below it, so a static parse of the literal cannot name them; this
# table therefore uses only targets that are literals in the file, and the live cross-check under it is what reads the
# worktree as it actually is.
STATES = [
    ("modified, bundle-owned, first line (the strip victim)", " M %s/logs/instrument-compile-census.txt" % REL, True),
    ("modified, bundle-owned, second line", " M %s/scripts/stage-2480-evidence.py" % REL, True),
    ("untracked, bundle-owned", "?? %s/logs/lag-guard-probe.txt" % REL, True),
    ("modified, foreign path", " M src/construction_pm/scenario_service.py", False),
    ("untracked, foreign path", "?? spike/tmp-notes.txt", False),
    ("staged+unstaged, bundle-owned", "MM %s/logs/preflight-head-guard.txt" % REL, True),
    ("deleted, foreign path", " D docs/deploy/PRODUCTION_VERCEL.md", False),
]

problems = []
checked = 0
for label, raw_line, owned in STATES:
    # `git()` gives the whole output stripped, so a leading space only disappears on the first line.
    for form, blob in (("as git prints it", raw_line), ("as git() delivers the first line", raw_line.strip())):
        got = rows(blob)
        checked += 1
        if len(got) != 1:
            problems.append("%s / %s: parsed %d rows, expected 1 (%r)" % (label, form, len(got), blob))
            continue
        status, path = got[0]
        if path != blob.split(None, 1)[1]:
            problems.append("%s / %s: path read as %r, expected %r" % (label, form, path, blob.split(None, 1)[1]))
        if (path in targets) != owned:
            problems.append("%s / %s: ownership read as %s, expected %s for %r"
                            % (label, form, path in targets, owned, path))

# The old fixed-offset rule, driven over the same states, must be caught by the very first one.
old_misreads = []
for label, raw_line, owned in STATES:
    for form, blob in (("plain", raw_line), ("stripped", raw_line.strip())):
        if blob[3:] != blob.split(None, 1)[1]:
            old_misreads.append("%s / %s -> %r" % (label, form, blob[3:60]))
if not old_misreads:
    problems.append("the control found no misread, so this proof shows nothing")
print("old fixed-offset rule misreads %d of %d line forms:" % (len(old_misreads), 2 * len(STATES)))
for m in old_misreads[:4]:
    print("  %s" % m)

# The staging delta rule, extracted the same way, judged over planted sets. `expected` here means "targets whose
# committed blob is not today's source bytes", which is exactly what `git add` can legitimately stage.
dfn_s = text.find("def staged_delta_problems(")
dfn_e = text.find("#STAGED_DELTA_END")
if dfn_s < 0 or dfn_e < dfn_s:
    problems.append("the shipped staging tool carries no staged_delta_problems closed by its STAGED_DELTA_END marker")
    delta = None
else:
    dns = {}
    exec(text[dfn_s:dfn_e], dns)
    delta = dns["staged_delta_problems"]

A, B, C = "REL/logs/a.txt", "REL/logs/b.txt", "REL/src/foreign.py"
if delta is None:
    problems.append("the delta rule could not be judged because its definition was not extracted")
DELTA_STATES = ([
    ("partial re-run: one moved file, staged as measured", delta([A], {A}, None), False),
    ("all-new bundle: staged equals every planned file", delta([A, B], {A, B}, None), False),
    ("a planned change was not staged", delta([A], {A, B}, None), True),
    ("a path nobody planned got staged", delta([A, B], {A}, None), True),
    ("nothing differs from the commit: an empty commit is refused", delta([], set(), None), True),
    ("amend inside the commit's own delta", delta([A], {A}, {A, B}), False),
    ("amend reaches outside the commit's own delta", delta([A, C], {A, C}, {"A"}), True),
] if delta else [])
for label, got, must_refuse in DELTA_STATES:
    checked += 1
    refused = bool(got)
    if refused != must_refuse:
        problems.append("delta rule judged %s as %s, expected %s (%s)"
                        % (label, "refused" if refused else "released", "refused" if must_refuse else "released",
                           (got or [""])[:1][0][:90]))

# Control for the rule that was there before: it demanded `len(staged) == len(FILES)`, which refuses the first state
# above - a correct partial re-run of a 3-file bundle in which only one file moved. If that control does not convict,
# this repair has no bug to show.
PLANNED = [A, B, "REL/logs/c.txt"]
old_refused_first = len([A]) != len(PLANNED)
if not old_refused_first:
    problems.append("the old count rule did not refuse the partial re-run, so the repair is unjustified")
print("delta rule judged %d planted states; the old count rule would refuse the correct partial re-run: %s"
      % (len(DELTA_STATES), old_refused_first))

# Live cross-check: today's worktree dirt, read by the shipped rule, must be bundle-owned or named honestly.
out = subprocess.run(["git", "-C", str(WT), "status", "--porcelain"], capture_output=True, text=True,
                     encoding="utf-8", errors="replace").stdout
live = rows(out.strip())
outside_unit = [p for _s, p in live if not p.startswith(str(REL) + "/")]
unparsed = [p for _s, p in live if p not in targets]
print("live worktree: %d change(s), %d outside the unit's evidence folder, %d named by the static FILES parse, %d are "
      "lane logs that FILES only builds while running"
      % (len(live), len(outside_unit), len(live) - len(unparsed), len(unparsed)))
for p in unparsed[:5]:
    print("  RUNTIME-NAMED %s" % p.split("/")[-1])
if outside_unit:
    problems.append("the worktree carries dirt this bundle cannot own: %s" % outside_unit[:4])
if [p for p in unparsed if "gates-2480-carried" not in p]:
    problems.append("a live path is neither inside FILES nor a lane log: %s"
                    % [p for p in unparsed if "gates-2480-carried" not in p][:4])

print("checked %d states, problems %d" % (checked, len(problems)))
for p in problems:
    print("  ! %s" % p)
print("VERDICT: %s" % ("PORCELAIN PARSE PROVEN" if not problems else "PORCELAIN PARSE NEEDS REPAIR"))
sys.exit(0 if not problems else 1)

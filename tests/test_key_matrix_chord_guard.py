r"""The keyboard-matrix chord guard must classify per shortcut id, and its classes must be true.

Why this file exists: ``build-key-matrix.mjs`` has warned about dump/scan chord disagreement since
stage 28, but it keyed the test on the chord string. Measured on the stage 33 dump
(``at 2026-12-02T00:43:39.037Z``, 33 rows) against the committed 27-row ``cubi-shortcut-catalogue.tsv``
on ``cc90f0341``, that key printed exactly one line::

    WARNING: cubi-shortcut-catalogue.tsv is missing chords the running app declares
    (shortcut.leveling "F7") - regenerate it with scan-shortcut-catalogue.mjs ...

Two things were wrong with it. The advice cannot cure the case it fired on: ``scan-shortcut-catalogue.mjs
--check`` is green on that head, so the scan already matches ``DESKTOP_SHORTCUTS`` and regenerating it
reproduces the same 27 rows - ``shortcut.leveling`` is in the scan, at
``apps/web/src/workspace-desktop-shell.ts:2627``, under ``Shift+F9``, because ``0186e7a25`` gave that chord
back to Level Resources and took F7 away. The disagreement is in the stage dump, not the scan. And the
chord key hides the second finding entirely: ``shortcut.schedule-options`` is absent from the scan while the
chord it declares, ``Shift+F9``, is present under a *different* id - so a filter of the form "chord not in
the scan" drops that row precisely because the chord is there. Rows join on id, so the guard has to compare
ids. ``KEY_GUARD_CONTROL=1`` now plants one case per class and refuses the run when a class is mis-bucketed;
these tests pin that control, prove it bites, and verify that what the guard reports about the committed
scan is actually true of it.
The first CI run of this unit (run 51929614526, all three ``test (3.x)`` legs) added a second lesson:
the guard cited ``0186e7a25`` locally and ``unknown`` in CI, because ``actions/checkout@v7`` defaults to
``fetch-depth: 1`` - a leg holds one commit, so ``git log -S`` returns an empty success and the commit
route is simply not available there. The clause now states which fact it hit, and the tests below
require that clause to agree with the history this checkout actually has.

"""

from __future__ import annotations

import io
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_REL = "docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs"
TOOL_DIR = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit"
SCANNER_REL = (TOOL_DIR / "scan-shortcut-catalogue.mjs").as_posix()
MUTANT_REL = (TOOL_DIR / ".kb02-chord-keyed-mutant.mjs").as_posix()
MUTANT2_REL = (TOOL_DIR / ".kb03-stale-dump-mutant.mjs").as_posix()
EVIDENCE_DIR = pathlib.Path("docs") / "workspace" / "evidence" / "v26-keyboard-parity-2026-12-01"
#: The stamp the guard prints in its warning label, read from the dump it is expected to have read.
STAGE44_DUMP_STAMP = json.loads(
    (REPO / EVIDENCE_DIR / "stage44" / "catalogue-selected.json").read_text(encoding="utf-8")
)["at"][:19]
SHELL_REL = "apps/web/src/workspace-desktop-shell.ts"
SCAN_REL = (
    pathlib.Path("docs") / "workspace" / "evidence" / "v26-keyboard-parity-2026-12-01"
    / "cubi-shortcut-catalogue.tsv"
)

#: The six planted classes. A control that stops naming them stopped testing something.
CONTROL_NAMES = (
    "class_a_dump_predates_tree",
    "class_b_retired_id_named_with_its_new_owner",
    "class_c_is_the_only_regenerate",
    "chord_keyed_guard_would_have_missed_class_b",
    "window_and_bound_rows_produce_nothing",
    "regenerate_advice_silent_on_a_current_scan",
)

#: How the guard renders one finding of each class, so the assertions below read the ids and chords the
#: warning actually printed instead of re-deriving the classification in Python.
CLASS_A_RE = re.compile(
    r"([A-Za-z0-9._\-]+) \(dump \"([^\"]+)\" vs this head \"([^\"]+)\" at "
    + re.escape(SHELL_REL) + r":(\d+)\)"
)
CLASS_B_RE = re.compile(
    r"([A-Za-z0-9._\-]+) \"([^\"]+)\" \((?:the chord now belongs to ([A-Za-z0-9._\-]+)"
r"|the chord is bound nowhere)\) \[last touched ([^\]]+)\]"
)


def _require_node() -> None:
    if shutil.which("node") is None:
        pytest.skip("node is not on PATH, so the generator cannot be exercised here")


def _run(tool: str, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(
        ["node", tool, *args], capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(REPO)
    )


def _out(proc: subprocess.CompletedProcess) -> str:
    return (proc.stdout or "") + (proc.stderr or "")


def _warnings(proc: subprocess.CompletedProcess) -> list[str]:
    return [l for l in _out(proc).splitlines() if l.startswith("WARNING:")]


def _scan_rows() -> dict[str, dict[str, str]]:
    lines = io.open(REPO / SCAN_REL, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    cols = lines[0].split("\t")
    out: dict[str, dict[str, str]] = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        cells = line.split("\t")
        out[cells[0]] = dict(zip(cols, cells))
    return out


def _norm(keys: str) -> str:
    return re.sub(r"\s*\+\s*", "+", re.sub(r"<\s*([A-Za-z0-9]+)\s*>", r"\1", keys)).upper()


def _git(*args: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() if r.returncode == 0 else ""


def _git_ok(*args: str) -> bool:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True).returncode == 0


def _touch_kind(token: str) -> str:
    """``sha`` when a commit is named, else the reason the guard stated for not naming one."""

    if re.fullmatch(r"[0-9a-f]{7,40}", token):
        return "sha"
    for prefix, kind in (("no-history:", "shallow"), ("not-in-history:", "unfound"),
                         ("no-git:", "nogit")):
        if token.startswith(prefix):
            return kind
    return "bogus"


def _plant(text: str, old: str, new: str) -> str:
    """Write a mutated copy of the guard beside the real tool (so ``HERE`` still resolves to the audit
    folder), return its repo-relative path, and never touch the committed file."""

    assert text.count(old) == 1, "the anchor this plant attacks moved: %r" % old[:60]
    mutant = text.replace(old, new)
    assert mutant != text
    path = REPO / TOOL_DIR / pathlib.Path(MUTANT_REL).name
    path.write_text(mutant, encoding="utf-8", newline="")
    return MUTANT_REL, path


#: The pre-CB-18 chord table, which is what stage33 carried: `0186e7a25` moved `shortcut.leveling` from
#: <F7> onto Shift+<F9> and deleted `shortcut.schedule-options`, whose chord leveling now holds. KB-02 read
#: these two rows out of the committed dump; KB-03 re-staged the dumps, so the committed pair agrees and the
#: rows are planted instead - every class and both routes stay under test on a head that has no drift left.
STALE_DUMP_ROWS = ('[{ id: "shortcut.schedule-options", keys: "Shift+F9" },'
                   ' { id: "shortcut.leveling", keys: "F7" }]')
_DRIFT_CALL = "classifyChordDrift(ctxCatalogue, catalogue,"


def _plant_stale_dump_pair() -> tuple[str, pathlib.Path]:
    """Swap the guard's dump table for the stale one in a copy beside the real tool, at both call sites, so
    the per-class route and the forced-stale-scan route read the same planted rows."""

    text = io.open(REPO / TOOL_REL, encoding="utf-8", newline="").read()
    assert text.count(_DRIFT_CALL) == 2, (
        "the drift classifier is called %d times; this plant expects the per-class call and the forced "
        "stale-scan call, and neither may be renamed without the plant going blind"
        % text.count(_DRIFT_CALL))
    mutant = text.replace(_DRIFT_CALL, _DRIFT_CALL.replace("ctxCatalogue", STALE_DUMP_ROWS))
    assert mutant != text
    path = REPO / TOOL_DIR / pathlib.Path(MUTANT2_REL).name
    path.write_text(mutant, encoding="utf-8", newline="")
    return MUTANT2_REL, path


# ---------------------------------------------------------------- the control


def test_control_mode_passes_and_names_every_class() -> None:
    _require_node()
    proc = _run(TOOL_REL, "--check", KEY_GUARD_CONTROL="1")
    out = _out(proc)
    assert proc.returncode == 0, out[-2500:]
    for name in CONTROL_NAMES:
        hits = [l for l in out.splitlines() if l.startswith("CONTROL %s " % name)]
        assert len(hits) == 1, "control %s reported %d times" % (name, len(hits))
        assert hits[0].endswith("caught=true"), hits[0]
    assert any(l.startswith("CONTROL PASS:") for l in out.splitlines()), out[-2500:]


def test_control_refuses_a_chord_keyed_guard() -> None:
    """Re-planting the old blind spot has to fail the run, or the guard can decay back to it unnoticed:
    the chord filter swallows class (b), which is the finding the unit exists to surface."""

    _require_node()
    text = io.open(REPO / TOOL_REL, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    anchor = "    if (s && norm(s.keys) === norm(r.keys)) continue;"
    rel, path = _plant(
        text, anchor,
        anchor + nl + "    if (scanRows.some((x) => norm(x.keys) === norm(r.keys))) continue;",
    )
    try:
        proc = _run(rel, "--check", KEY_GUARD_CONTROL="1")
    finally:
        path.unlink(missing_ok=True)
    out = _out(proc)
    assert proc.returncode == 1, out[-2500:]
    assert any(l.startswith("CONTROL FAIL:") for l in out.splitlines()), out[-2500:]
    for name in ("class_b_retired_id_named_with_its_new_owner",
                 "chord_keyed_guard_would_have_missed_class_b"):
        assert "CONTROL %s caught=false" % name in out, out[-2500:]


def test_control_refuses_a_guard_that_reaches_for_regenerate_anyway() -> None:
    """Class (c) must stay conditional on the scan really being stale. Ignoring the flag re-creates the old
    message-for-everything behaviour, so it must not pass the control either."""

    _require_node()
    text = io.open(REPO / TOOL_REL, encoding="utf-8", newline="").read()
    anchor = "    if (opts.scanStale) {"
    rel, path = _plant(text, anchor, "    if (opts.scanStale || opts.scanStale === false) {")
    try:
        proc = _run(rel, "--check", KEY_GUARD_CONTROL="1")
    finally:
        path.unlink(missing_ok=True)
    out = _out(proc)
    assert proc.returncode == 1, out[-2500:]
    assert "CONTROL class_a_dump_predates_tree caught=false" in out, out[-2500:]
    assert "CONTROL class_b_retired_id_named_with_its_new_owner caught=false" in out, out[-2500:]


def test_a_dead_control_block_is_visible_as_an_absence() -> None:
    """Why the tests above match named lines and not just a status: a control that never runs exits 0 and
    prints nothing at all, which is the failure mode a green suite hides."""

    _require_node()
    text = io.open(REPO / TOOL_REL, encoding="utf-8", newline="").read()
    anchor = 'if (process.env.KEY_GUARD_CONTROL === "1") {'
    rel, path = _plant(text, anchor, 'if (process.env.KEY_GUARD_CONTROL === "never") {')
    try:
        proc = _run(rel, "--check", KEY_GUARD_CONTROL="1")
    finally:
        path.unlink(missing_ok=True)
    out = _out(proc)
    assert proc.returncode == 0, out[-1500:]
    assert "CONTROL" not in out


# ---------------------------------------------------------------- what the guard says about this head


def test_scanner_gate_is_green_so_the_current_scan_premise_holds() -> None:
    """The guard only withholds "regenerate" because the scanner says its committed output still matches
    ``DESKTOP_SHORTCUTS``. If that premise goes, this test names it instead of the guard lying quietly."""

    _require_node()
    proc = _run(SCANNER_REL, "--check")
    assert proc.returncode == 0, _out(proc)
    assert proc.stdout.startswith("CHECK OK:"), proc.stdout


def test_clean_run_reports_no_regenerate_advice() -> None:
    _require_node()
    proc = _run(TOOL_REL, "--check")
    out = _out(proc)
    assert proc.returncode == 0, out[-2500:]
    assert not [w for w in _warnings(proc) if "regenerate" in w], _warnings(proc)
    # and a guard must not turn the audit it annotates red.
    assert any(l.startswith("CHECK RESULT GREEN") for l in out.splitlines()), out[-2500:]


def test_the_committed_pair_is_clean_and_a_planted_stale_dump_reports_both_classes() -> None:
    """KB-03 discharged the premise this test was written against. It asserted that the committed stage dump
    and the committed scan still disagreed on the F9 family - true of stage33, false of stage44 on gitHead
    45d2c2b05, where the dumps are re-staged and the scan regenerated, so the guard has nothing to report
    about this head. Both halves stay tested: the committed pair must stay silent, and a planted stale table
    must still produce exactly one class-(a) and one class-(b) finding. A guard that only passes while the
    world is drifted is not a guard, which is the lesson of the stage-33 sentence."""

    _require_node()
    proc = _run(TOOL_REL, "--check")
    clean = _warnings(proc)
    assert proc.returncode == 0, (proc.stdout + proc.stderr)[-1500:]
    assert not [w for w in clean if "predates this head's DESKTOP_SHORTCUTS" in w], clean
    assert not [w for w in clean if "no longer binds" in w], clean

    rel, path = _plant_stale_dump_pair()
    try:
        planted = _run(rel, "--check")
    finally:
        path.unlink(missing_ok=True)
    warns = _warnings(planted)
    stale = [w for w in warns if "predates this head's DESKTOP_SHORTCUTS" in w]
    retired = [w for w in warns if "no longer binds" in w]
    assert len(stale) == 1, warns
    assert len(retired) == 1, warns
    assert CLASS_A_RE.findall(stale[0]) and CLASS_B_RE.findall(retired[0]), (stale, retired)
    assert STAGE44_DUMP_STAMP in stale[0], (
        "the warning does not name the dump it read, so a reader cannot tell which stage is stale: %s"
        % stale[0])

def test_reported_findings_are_true_of_the_committed_scan() -> None:
    """Re-read every cell the planted warnings cite from ``cubi-shortcut-catalogue.tsv`` itself: class (a) must
    name an id the scan does have, with the chord and source line it claims, and class (b) must name an id the
    scan does not have, with the chord owned by the id it says now holds it. KB-03 moved the source of the
    findings from the committed stage33 dump to a planted stale table; the re-read against this head's scan is
    unchanged, which is the point - the classes are now verified whatever the dumps happen to agree on."""

    _require_node()
    rows = _scan_rows()
    by_chord = {_norm(r["keys"]): r for r in rows.values() if r["keys"]}
    rel, path = _plant_stale_dump_pair()
    try:
        proc = _run(rel, "--check")
    finally:
        path.unlink(missing_ok=True)
    stale = [w for w in _warnings(proc) if "predates this head's DESKTOP_SHORTCUTS" in w]
    retired = [w for w in _warnings(proc) if "no longer binds" in w]
    assert stale and retired, _warnings(proc)
    for ident, dump_chord, head_chord, line in CLASS_A_RE.findall(stale[0]):
        assert ident in rows, "class (a) named an id the scan does not have: %s" % ident
        assert rows[ident]["keys"] == head_chord, "%s binds %s, not %s" % (
            ident, rows[ident]["keys"], head_chord)
        assert rows[ident]["line"] == line, "%s is scanned at line %s, not %s" % (
            ident, rows[ident]["line"], line)
        assert _norm(dump_chord) != _norm(head_chord), "class (a) fired on a chord that agrees"
    for ident, chord, owner, touch in CLASS_B_RE.findall(retired[0]):
        assert ident not in rows, "class (b) named an id the scan still has: %s" % ident
        holder = by_chord.get(_norm(chord))
        assert holder is not None, "class (b) named a chord that is not in the scan: %s" % chord
        if owner:
            assert holder["id"] == owner, "%s holds %s, not %s" % (holder["id"], chord, owner)
        kind = _touch_kind(touch)
        assert kind != "bogus", "the guard printed %r for %s: neither a commit nor a stated reason" % (
            touch, ident)
        shallow = _git("rev-parse", "--is-shallow-repository") == "true"
        same_query = _git("log", "-S", '"%s"' % ident, "--format=%h", "-1", "--", SHELL_REL)
        if kind == "sha":
            assert not shallow, "a commit was named from a checkout git calls shallow"
            assert _git("rev-parse", "--verify", touch + "^{commit}"), \
                "%s is not an object on this head" % touch
            assert _git_ok("merge-base", "--is-ancestor", touch, "HEAD"), \
                "%s is not an ancestor of HEAD" % touch
            assert same_query == touch, "the guard's commit is not what this history answers for %s" % ident
        elif kind == "shallow":
            assert shallow, "the guard said %r while git calls this checkout complete" % touch
        else:
            assert not shallow, "%s is not a claim a checkout with history may make" % touch

def test_control_refuses_a_touch_clause_that_hides_the_gap() -> None:
    """Run 51929614526 failed on exactly this shape: a clause that reads like a lookup bug (``unknown``)
    rather than naming a commit or the checkout fact that prevented one. Planting it before the branch
    that picks the token makes the plant bite in either world, which is the point of the control."""

    _require_node()
    text = io.open(REPO / TOOL_REL, encoding="utf-8", newline="").read()
    nl = "\r\n" if "\r\n" in text else "\n"
    # KB-03 grew `headRelation` and `headRelationClause`, both of which open with the same statement, so the
    # plant anchors on the function it attacks rather than on a line that is no longer unique.
    anchor = ("function touchToken(id) {" + nl
              + "  if (touchCache.has(id)) return touchCache.get(id);" + nl
              + "  const h = historyState();")
    rel, path = _plant(text, anchor, anchor + " if (1) return \"unknown\";")
    try:
        proc = _run(rel, "--check", KEY_GUARD_CONTROL="1")
    finally:
        path.unlink(missing_ok=True)
    out = _out(proc)
    assert proc.returncode == 1, out[-2500:]
    assert "CONTROL class_b_retired_id_named_with_its_new_owner caught=false" in out, out[-2500:]




def test_forcing_a_stale_scan_routes_every_finding_to_regenerate() -> None:
    """Class (c) is the only route allowed to say "regenerate", and on a stale scan it must swallow the
    other two rather than report them: no per-id conclusion holds when the scan itself is untrusted. The
    findings come from KB-03's planted stale table, because this head's committed pair produces none."""

    _require_node()
    rel, path = _plant_stale_dump_pair()
    try:
        proc = _run(rel, "--check", KEY_GUARD_SCAN_STALE="1")
    finally:
        path.unlink(missing_ok=True)
    warns = _warnings(proc)
    assert len(warns) == 1, warns
    assert "regenerate" in warns[0]
    assert "predates this head" not in warns[0] and "no longer binds" not in warns[0]
    for ident in ("shortcut.leveling", "shortcut.schedule-options"):
        assert ident in warns[0], "%s is not in the class-(c) list: %s" % (ident, warns[0])

def test_runtime_window_rows_are_never_reported_as_drift() -> None:
    """``getDesktopShortcuts(openWindows)`` appends ``shortcut.window.*`` rows at runtime and the static
    scan omits them on purpose, so the guard must not blame that difference on either side."""

    _require_node()
    for extra in ({}, {"KEY_GUARD_SCAN_STALE": "1"}):
        proc = _run(TOOL_REL, "--check", **extra)
        for w in _warnings(proc):
            assert "shortcut.window." not in w, w

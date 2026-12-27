r"""KB-03 item 2: an unserviceable verdict has to come from the tracked scan, not from a dialogue dump.

Why this file exists. `build-key-matrix.mjs` decided `DECLARED_BUT_UNSERVICEABLE` and
`CATALOGUE_STATUS_MISMATCH` from `runRow`, which is `stage33/catalogue-selected.json` - the dialogue as it
looked at one moment with one selection state. Measured on `81935d64d`: that dump marks 4 ids unavailable
(redo, refresh-ctrl-r, leveling, commit) while `cubi-shortcut-catalogue.tsv` - generated from
`DESKTOP_SHORTCUTS`, and the file the matrix already cites in its evidence column - carries the distinction
the verdict needs. 12 ids state `REASONS.<x>` with a `caps.*` gating expression, i.e. "grey until a
precondition holds", and 2 are `always-unavailable`, i.e. `unavailable: REASONS.<x>` with no `requires` test
at all: the catalogue entry can never be served. Only the second kind is a source fact about the product, so
only the second kind may drive a verdict; the dump is kept as a cross-check and a disagreement is written into
the row instead of being resolved by preference.

Two supporting holes showed up while measuring this.

The scanner could not state the permanent case. An unconditional entry is written `unavailable:
REASONS.commit` - a bare token, not the `{ en: "..." }` object `scan-shortcut-catalogue.mjs` read - so both
always-unavailable rows reached the generator with an empty `unavailable_reason` while their gating column
said `always-unavailable`. That missing cell is precisely what the dump had been filling in, so the scanner
learned the token form and the tracked file was regenerated: 2 cells changed, `REASONS.browserReload` on
`shortcut.refresh-ctrl-r` and `REASONS.commit` on `shortcut.commit`.

And a decision source nobody can name is not evidence: the row's cite now says
`cubi-shortcut-catalogue.tsv (apps/web/src/workspace-desktop-shell.ts:<line>, <state>) decides availability` on a
gate-free row, and `... , <state>) is why the dialogue dump cannot decide` on a caps-gated one, and only on rows
where a source actually spoke, so the other rows keep the byte-identical cite they carried before. The coordinate
is labelled as the shell's because that is what the scan's `line` column records; the scan file has 28 lines.

The tests below pin the scanner's three reason forms against a fixture shell, name the six availability plants in
the instrument's own control block (KB-02's six chord classes plus these six = 12), prove one of them still bites
by mutating the predicate in a copy written beside the tool, and pin the committed scan's and register's data
shape.
"""

from __future__ import annotations

import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_DIR = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit"
GEN_REL = (TOOL_DIR / "build-key-matrix.mjs").as_posix()
SCAN_TOOL_REL = (TOOL_DIR / "scan-shortcut-catalogue.mjs").as_posix()
SCAN_TSV_REL = (
    pathlib.Path("docs") / "workspace" / "evidence" / "v26-keyboard-parity-2026-12-01"
    / "cubi-shortcut-catalogue.tsv"
).as_posix()
MATRIX_REL = "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv"
MUTANT_REL = (TOOL_DIR / ".kb03-availability-mutant.mjs").as_posix()

#: The six plants this unit added to the instrument's control block.
AVAILABILITY_PLANTS = (
    "scan_gate_free_row_drives_the_verdict",
    "caps_gated_row_is_never_downgraded",
    "dump_claim_on_a_gated_row_is_written_as_disagreement",
    "agreeing_sources_say_nothing",
    "id_absent_from_the_scan_names_the_scan",
    "gated_row_cite_names_the_gate_not_a_verdict",
)

#: KB-03's six provenance classes: a dump reached by fixed path still reports the head it was taken on, an
#: unrecorded head says so instead of borrowing this head, the relation classifier never guesses, and the
#: prose guard refuses a `gitHead` citation that neither a read dump nor a booked CI run carries.
PROVENANCE_PLANTS = (
    "recorded_head_travels_into_the_dump_sentence",
    "unrecorded_head_says_so_instead_of_borrowing_this_head",
    "relation_classifier_never_guesses",
    "relation_never_enters_an_artefact_sentence",
    "fixed_path_dumps_report_their_heads",
    "prose_head_guard_refuses_an_unsourced_sha",
)

#: KB-02's six chord classes, these six availability plants, and KB-03's six provenance plants: the PASS line
#: has to count all of them, so a plant cannot be dropped from the block or added to it without one of the two
#: test files going red.
ALL_PLANTS = 18

PASS_RE = re.compile(r"CONTROL PASS: all (\d+) planted chord-drift and availability classes")

#: A shell of the four shapes the scanner has to tell apart. Deliberately not the repo's shell: the object
#: form and the plain form do not occur in today's `DESKTOP_SHORTCUTS`, and "the scanner ignores a shape the
#: source no longer writes" is only visible against a fixture that still writes it.
FIXTURE_SHELL = """\
const DESKTOP_SHORTCUTS = [
  { id: "fixture.always", label: { en: "Commit changes", fa: "cc" }, keys: "F10", chord: { key: "F10" }, unavailable: REASONS.commit },
  { id: "fixture.gated", label: { en: "Cut", fa: "ct" }, keys: "Ctrl+X", requires: { test: (caps) => caps.canWrite && caps.hasSelectedActivity, reason: REASONS.noSelection }, command: "cut" },
  { id: "fixture.enobject", label: { en: "Legacy", fa: "lg" }, keys: "Ctrl+L", unavailable: { en: "Not in this build" } },
  { id: "fixture.plain", label: { en: "New project", fa: "np" }, keys: "Ctrl+N", command: "new" },
];
"""


def _require_node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not on PATH in this checkout (%s)" % REPO)
    return node


def _rows_text(text: str) -> list[dict]:
    lines = [l.split("\t") for l in text.replace("\r\n", "\n").split("\n") if l.strip()]
    head = lines[0]
    return [dict(zip(head, r + [""] * (len(head) - len(r)))) for r in lines[1:]]


def _rows(rel: str) -> list[dict]:
    return _rows_text((REPO / rel).read_text(encoding="utf-8"))


def _run(tool_rel: str, *args: str, **env_extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run([_require_node(), str(REPO / tool_rel), *args], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8", env=env)


def _out(proc: subprocess.CompletedProcess) -> str:
    return (proc.stdout or "") + "\n" + (proc.stderr or "")


@pytest.fixture(scope="module")
def control_output():
    """One run of the instrument's control block, read by three tests below. The block exits before the
    matrix is regenerated, so this is a seconds-cheap measurement of the whole predicate set."""
    proc = _run(GEN_REL, "--check", KEY_GUARD_CONTROL="1")
    return proc, _out(proc)


# ------------------------------------------------------- the data the verdict reads

def test_the_scan_states_a_reason_for_every_always_unavailable_row() -> None:
    """The data pin. If a row is gate-free in the source, the scan has to name why - otherwise the generator
    is back to inferring it from a dialogue dump, which is the thing this unit removed."""
    rows = _rows(SCAN_TSV_REL)
    always = {r["id"] for r in rows if r["gating"].strip() == "always-unavailable"}
    assert len(always) >= 2, "the scan names %r always-unavailable rows; the plants need two" % len(always)
    by_id = {r["id"]: r for r in rows}
    silent = sorted(i for i in always if not re.fullmatch(r"REASONS\.[A-Za-z]+", by_id[i]["unavailable_reason"].strip()))
    assert not silent, "gate-free rows state no reason token: %s" % silent
    stated = [r for r in rows if r["unavailable_reason"].strip()]
    ungated = sorted(r["id"] for r in stated if not r["gating"].strip() and r["id"] not in always)
    assert not ungated, (
        "a REASONS.* row with an empty gating column cannot be told apart from a permanent one: %s" % ungated)


def test_the_scanner_reads_all_three_unavailable_forms(tmp_path) -> None:
    """Behavioural, on a fixture shell rather than the repo's: a token (`unavailable: REASONS.x`), a gated
    entry (`requires: { test, reason }`), the older `{ en: "..." }` object, and a plain row. Only the first two
    shapes exist in today's source, so the object form's survival is pinned here and nowhere else."""
    shell = tmp_path / "shell.ts"
    shell.write_text(FIXTURE_SHELL, encoding="utf-8")
    tool = tmp_path / "scanner.mjs"
    text = (REPO / SCAN_TOOL_REL).read_text(encoding="utf-8").replace(
        'const SHELL = join(REPO_ROOT, "apps/web/src/workspace-desktop-shell.ts");',
        'const SHELL = process.env.FIXTURE_SHELL;')
    assert 'process.env.FIXTURE_SHELL' in text, "the scanner's shell path is no longer the pinned line"
    tool.write_text(text, encoding="utf-8")
    out = tmp_path / "scan.tsv"
    proc = subprocess.run([_require_node(), str(tool), "--out", str(out)], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8",
                          env={**dict(os.environ), "FIXTURE_SHELL": str(shell)})
    assert proc.returncode == 0, _out(proc)[-1200:]
    got = {r["id"]: r for r in _rows_text(out.read_text(encoding="utf-8"))}
    assert got["fixture.always"]["unavailable_reason"] == "REASONS.commit", got["fixture.always"]
    assert got["fixture.always"]["gating"] == "always-unavailable"
    assert got["fixture.gated"]["unavailable_reason"] == "REASONS.noSelection", got["fixture.gated"]
    assert got["fixture.gated"]["gating"] == "caps.canWrite,caps.hasSelectedActivity", got["fixture.gated"]
    assert got["fixture.enobject"]["unavailable_reason"] == "Not in this build", (
        "the object form is the only reason the generator's legacy rows still name a reason")
    assert got["fixture.plain"]["unavailable_reason"] == "" and got["fixture.plain"]["gating"] == ""


# ------------------------------------------------------- the instrument's own control

def test_the_control_block_names_the_availability_plants(control_output) -> None:
    proc, text = control_output
    assert proc.returncode == 0, text[-2500:]
    for name in AVAILABILITY_PLANTS + PROVENANCE_PLANTS:
        hits = [l for l in text.splitlines() if l.startswith("CONTROL %s " % name)]
        assert len(hits) == 1, "control %s reported %d times" % (name, len(hits))
        assert hits[0].endswith("caught=true"), hits[0]
    m = PASS_RE.search(text)
    assert m, "no PASS line naming both plant families: %s" % text[-600:]
    assert int(m.group(1)) == ALL_PLANTS, (
        "the PASS line counts %s plants, this file pins %s - KB-02's six chord classes, these six "
        "availability plants and KB-03's six provenance plants"
        % (m.group(1), ALL_PLANTS))


def test_the_generator_no_longer_decides_from_the_dump() -> None:
    """Static pin of the source rule: the verdict branches read the scan's state, and the dump survives only
    where a claim is recorded as a disagreement. An edit that re-adds `runRowData?.unavailable` to a branch
    condition is the regression this unit exists to prevent."""
    gen = (REPO / GEN_REL).read_text(encoding="utf-8")
    for needle in ('if (avail.state === "always") {', '} else if (avail.state === "always") {',
                   'decidesUnavailable = (id) => availabilityOf(id).state === "always"',
                   "CATALOGUE_SOURCE_DISAGREEMENT", "always-unavailable",
                   'function availabilityCite(avail, conflicted) {'):
        assert needle in gen, "the availability model lost %r" % needle
    deciding = re.findall(r"^\s*(?:\} else )?if \(.*\bunavailable\b.*\) \{", gen, flags=re.M)
    assert not [d for d in deciding if "runRowData" in d], (
        "a verdict branch decides on the dialogue dump again: %s" % deciding)


def test_a_dead_availability_predicate_still_fails_the_control(control_output) -> None:
    """Non-vacuity: with the predicate neutered - the state this file was written to leave behind - the plant
    has to report `caught=false` and the run has to exit non-zero. A control that cannot be killed is not a
    control. The copy is written beside the tool so its `HERE`/`REPO_ROOT` still resolve, and deleted after."""
    proc, _ = control_output
    assert proc.returncode == 0, "the unmutated control run is not green, so this plant proves nothing"
    gen = (REPO / GEN_REL).read_text(encoding="utf-8")
    anchor = 'const decidesUnavailable = (id) => availabilityOf(id).state === "always";'
    assert gen.count(anchor) == 1, "the predicate is no longer the single place the rule is stated"
    path = REPO / TOOL_DIR / pathlib.Path(MUTANT_REL).name
    path.write_text(gen.replace(anchor, "const decidesUnavailable = () => false;"),
                    encoding="utf-8", newline="")
    try:
        r = _run(MUTANT_REL, "--check", KEY_GUARD_CONTROL="1")
    finally:
        path.unlink(missing_ok=True)
    out = _out(r)
    assert r.returncode != 0, out[-1200:]
    assert "CONTROL scan_gate_free_row_drives_the_verdict caught=false" in out, out[-1200:]
    assert "CONTROL FAIL:" in out, out[-1200:]


# ------------------------------------------------------- what the register now says

def test_no_carried_row_claims_an_unserviceable_verdict_from_the_dump() -> None:
    """What the change did to the ledger, measured rather than assumed. Four censuses, all read back out of
    the tracked matrix on this head: the rows the scan now decides for (K119, K129), the rows that state an
    unserviceable verdict (only K119 - K129's verdict is `DIVERGENCE_BY_DECISION`), the dump-era wording that
    used to survive on the one carried row and no longer survives anywhere, and the cite wording that must
    never appear. KB-02 wrote this as a tripwire for KB-03 item 4: K130's `actual` was hand prose pinned in
    `key-matrix-overrides.tsv` (`ENG-KEY-K130 / actual / 9a0b1017b`), which no generator change could
    rewrite. The carry is released on 45d2c2b05's re-staged dumps, so the list is now asserted empty in both
    directions - it stays empty unless a unit pins dump wording back in."""
    rows = _rows(MATRIX_REL)
    by_id = {r["row_id"]: r for r in rows}

    def ids(pred):
        return sorted(r["row_id"] for r in rows if pred(r))

    scan_decided = ids(lambda r: "scan declares" in r.get("actual", ""))
    assert scan_decided == ["ENG-KEY-K119", "ENG-KEY-K129"], scan_decided
    for row_id in scan_decided:
        cite = by_id[row_id]["evidence"]
        assert re.search(
            r"cubi-shortcut-catalogue\.tsv \(apps/web/src/workspace-desktop-shell\.ts:\d+, always\) "
            r"decides availability", cite), (
            "%s states a scan verdict without citing the deciding row and its source line: %s"
            % (row_id, cite))
        assert "catalogue marks it unavailable" not in by_id[row_id]["actual"], row_id

    verdicts = ids(lambda r: "DECLARED_BUT_UNSERVICEABLE" in r.get("divergence", "")
                   or "CATALOGUE_STATUS_MISMATCH" in r.get("divergence", ""))
    for row_id in verdicts:
        cite = by_id[row_id]["evidence"]
        assert "cubi-shortcut-catalogue.tsv" in cite and re.search(
            r"workspace-desktop-shell\.ts:\d+, always\) decides availability", cite), (
            "row %s states an unserviceable verdict without citing the scan row and its shell line: %s"
            % (row_id, cite))

    # KB-03 item 4 discharged this tripwire. The wording used to survive on exactly one row, ENG-KEY-K130,
    # because that cell was hand prose pinned in `key-matrix-overrides.tsv` (`ENG-KEY-K130 / actual /
    # 9a0b1017b`) - leveling's unavailability sentence pasted into a Spell Check row's actual cell by the
    # stage-33 dump. The carry is released and the row publishes the stage44 reading on gitHead 45d2c2b05, so
    # nothing in the register may claim a verdict it took from a dialogue dump any more; if a later unit
    # re-pins such a cell, this list names it.
    residue = ids(lambda r: "catalogue marks it unavailable" in r.get("actual", ""))
    assert not residue, (
        "dialogue-dump wording is back in the register's actual cells, owned by no unit: %s" % residue)

    # Two wording rules the register has to keep. A cite may only claim a verdict where the source states one
    # (the generator's raw output does put a gated cite on ENG-KEY-K133, whose evidence cell is carried hand
    # prose, so this census is the guard that the wrong wording never reaches a committed row); and a
    # coordinate belongs to the file it came from - the scan's `line` column holds
    # `apps/web/src/workspace-desktop-shell.ts` line numbers, and the scan file itself has 28 lines, so a
    # `cubi-shortcut-catalogue.tsv:<n>` cite would point at nothing.
    mislabelled = ids(lambda r: re.search(
        r"workspace-desktop-shell\.ts:\d+, (?:conditional|serviceable|unlisted)\) decides availability",
        " ".join(r.values())))
    assert not mislabelled, (
        "a row cites the scan as deciding availability where the scan only gates: %s" % mislabelled)
    orphan = ids(lambda r: re.search(r"cubi-shortcut-catalogue\.tsv:\d+", " ".join(r.values())))
    assert not orphan, (
        "a row gives a shell line number as if it were a line of the scan file: %s" % orphan)

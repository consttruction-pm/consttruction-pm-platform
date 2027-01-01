"""HS-025 - the two remaining prose rows book from CI artifacts, and a VERIFIED row with a PRODUCT:(fixed)
cause is never scope-held.

Rows 18 (`activity-shortcuts-v26`) and 36 (`dialog-open-state-v26`) were the register's last prose summary cells,
each VERIFIED against a 2026-12-15/16 browser witness on a non-ancestor head. HS-024's scopeHeld opened a
regression for exactly their shape: both causes open with `PRODUCT:` (and carry the register's own `(fixed)`
vocabulary), so the landed sync's clean-witness booking printed `status=PARTIAL` with a Scope-held note over row
18 - a silent downgrade of a verified row, the mirror image of the HS-024 damage. The fix requires the row to be
PARTIAL *now*: status is what carries the decision. The fourteenth falsification `verified_scope_not_held` pins
it, and the booking here rides fresh CI witnesses on the landed HS-024 squash:

- row 18: run 51747994893 green (9 scenarios, 9 pass / 0 fail, gitHead == testedCodeSha == the landed squash, a
  main ancestor so the certificate needs no ancestry caveat) - books VERIFIED 9+0-9 with the cause untouched.
- row 36: run 51748344195 red - the harness's scenario 1 asserted `dialog.resource-codes: no element bound to the
  command`, and `status "harness-error"` was the artifact's shape, so the row booked PARTIAL through `--allow-red`
  and the acceptance blamed the workspace shell. HS-027 measured that premise instead of inheriting it: the id is bound
  by no menu row at all, only by the Dictionaries rail's own row (`workspace-toolbar-registry.ts:495`), which the
  shipped default hides (`:68`, Help `pages.txt:4300`), so a first-run workspace could never answer the click. The
  walk now takes Help's View > Toolbars step first, and both of its CI legs - 51864793049 on the pre-merge head
  2d3229aab and 51866903388 on the merged 42d4fa062 - print 10 scenarios, 10 pass / 0 fail. The row re-books
  VERIFIED 10+0-10 from the merged leg, and the promotion is licensed by the cause move rather than by the clean
  artifact alone: `test-side:harness-premise` does not open with `PRODUCT:`, so the HS-024 scope hold - which is
  what kept a clean witness from silently promoting row 18 - has nothing to hold here.

Offline pins here, plus two live legs that re-book the landed rows over the tracked corpus and require no byte
change (the idempotence contract the earlier booking tests carry for their own rows)."""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs/qa/tools/v26-help-parity-audit"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
HEAD = "a377b993a972a1fd2213114a4aa847e39ffdae6e"
RUN18 = "51747994893"
# HS-027: row 36 books from the green leg on the merged unit head. The red leg it replaces, run 51748344195 on
# a377b993a, stays in the row's note as the superseded witness rather than in these constants.
RUN36 = "51866903388"
HEAD36 = "42d4fa062eed22e00bf83ab054a49ef354fae095"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the register's booking instrument is a node tool",
)


def run_sync(*args, control=False, timeout=900):
    env = dict(os.environ)
    env["CI"] = "true"
    if control:
        env["CB53_SYNC_CONTROL"] = "1"
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def rows():
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv_dictreader(handle) if r.get("spec")}


def csv_dictreader(handle):
    import csv
    return csv.DictReader(handle, delimiter="\t")


def clean_report(head):
    return {
        "scenarios": [{"id": "S1", "status": "pass"}, {"id": "S2", "status": "pass"}],
        "status": "passed",
        "passed": 2,
        "failed": 0,
        "gitHead": head,
        "testedCodeSha": head,
    }


def verified_product_row():
    """A register row shaped like row 18 - VERIFIED with a PRODUCT:(fixed) cause - over the register's own header."""
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
    row = ["activity-shortcuts-v26", "VERIFIED", "2", "0", "2 scenarios, 2 pass / 0 fail",
           "docs/workspace/evidence/activity-shortcuts-v26-old", "2/2", "2/2",
           "PRODUCT:shortcut-search-monolingual (fixed); PRODUCT:shortcut-search-query-lost-on-repaint-and-dismissal (fixed)",
           "browser witness on an older head", ""]
    return header, row


def row_line(out, spec):
    lines = out.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("ROW %s " % spec):
            assert lines[i + 1].startswith("    "), out[:400]
            return lines[i + 1][4:].split("\t")
    raise AssertionError("no ROW %s line in:\n%s" % (spec, out[:600]))


def test_a_verified_product_cause_row_books_verified_not_held(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = verified_product_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    out = run_sync("--artifacts=%s" % artifacts.as_posix(), "--register=%s" % reg.as_posix(),
                   "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:], out.stderr[-400:])
    booked = row_line(out.stdout, "activity-shortcuts-v26")
    cause = ("PRODUCT:shortcut-search-monolingual (fixed); "
             "PRODUCT:shortcut-search-query-lost-on-repaint-and-dismissal (fixed)")
    assert booked[1] == "VERIFIED", booked[:3]
    assert booked[4] == "2+0-2", booked[4]
    assert booked[6] == "2/2" and booked[7] == "2/2", (booked[6], booked[7])
    assert booked[8] == cause, booked[8]
    assert " Scope held: " not in booked[9], booked[9][:200]
    assert " Previously: " in booked[9], booked[9][:200]


def test_a_sync_that_regresses_the_guard_is_caught(tmp_path):
    """Negative control: the same inputs, scored by the sync with HS-025's status guard surgically removed
    (the HS-024 predicate), must go red - that exact shape measured the row-18 downgrade."""
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = verified_product_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    src = SYNC.read_text(encoding="utf-8")
    anchor = ('return String(existing[1] ?? "").trim() === "PARTIAL"\n'
              '    && /^PRODUCT:/.test(String(existing[8] ?? "").trim());')
    assert src.count(anchor) == 1, "the guard's anchor is no longer unique in the instrument"
    mutant = tmp_path / "sync-mutant-hs025.py.mjs"
    mutant.write_text(src.replace(anchor, 'return /^PRODUCT:/.test(String(existing[8] ?? "").trim());', 1),
                      encoding="utf-8")
    # The instrument's tree guard resolves `apps/web/e2e` from its own location, so the mutant must sit in the
    # tools directory to be a faithful negative control - a scratch copy aborts before it reaches the falsification.
    planted = TOOLS / "sync-mutant-hs025.mjs"
    planted.write_text(mutant.read_text(encoding="utf-8"), encoding="utf-8", newline="")
    try:
        env = dict(os.environ)
        env["CI"] = "true"
        env["CB53_SYNC_CONTROL"] = "1"
        done = subprocess.run(
            ["node", str(planted), "--artifacts=%s" % artifacts.as_posix(),
             "--register=%s" % reg.as_posix(), "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26"],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, env=env,
        )
    finally:
        planted.unlink(missing_ok=True)
    assert done.returncode != 0, done.stdout[-500:]
    assert "CONTROL verified_scope_not_held caught=false" in done.stdout, done.stdout[-700:]
    assert "CONTROL FAIL" in done.stdout, done.stdout[-700:]


def test_the_shipped_control_refuses_the_verified_downgrade(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    out = run_sync("--artifacts=%s" % artifacts.as_posix(), "--register=%s" % REGISTER,
                   "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26", control=True)
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "CONTROL verified_scope_not_held caught=true" in out.stdout, out.stdout[-800:]
    # HS-027 raised this instrument's floor from fourteen falsifications to nineteen, WT-002's one plus
    # HS-028's three took it to twenty-three, and WT-003's three pre-stamp readings take it to twenty-six; the
    # count is asserted because the sentence and the exit are the same claim (HS-013's guard keeps them that way).
    assert "CONTROL PASS: all 26 planted falsifications were refused" in out.stdout, out.stdout[-800:]


def test_row_18_re_books_from_its_tracked_artifact_without_a_byte_change(tmp_path):
    row, run, payload, report = tracked_artifact("activity-shortcuts-v26", RUN18)
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync("--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
                   "--head=%s" % payload["gitHead"], "--run=%s" % run, "--only=activity-shortcuts-v26", "--apply")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]
    booked = row_line(out.stdout, "activity-shortcuts-v26")
    assert booked[1] == "VERIFIED", booked[:3]
    assert booked[4] == "9+0-9", booked[4]
    assert booked[8].startswith("PRODUCT:") and booked[8].count("(fixed)") == 2, booked[8][:120]
    assert " Scope held: " not in booked[9], booked[9][:160]


def test_row_36_re_books_from_its_tracked_green_artifact_without_a_byte_change(tmp_path):
    row, run, payload, report = tracked_artifact("dialog-open-state-v26", RUN36)
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync("--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
                   "--head=%s" % payload["gitHead"], "--run=%s" % run, "--only=dialog-open-state-v26", "--apply")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:], out.stderr[-400:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]
    booked = row_line(out.stdout, "dialog-open-state-v26")
    assert booked[1] == "VERIFIED", booked[:3]
    assert booked[4] == "10+0-10", booked[4]
    assert not booked[8].startswith("PRODUCT:"), booked[8][:60]
    assert " Scope held: " not in booked[9], booked[9][:200]
    assert "Red because" not in booked[9].split(" Previously: ")[0], booked[9][:200]


def test_row_18_keeps_the_verified_shape_the_unit_booked():
    row, run, payload, report = tracked_artifact("activity-shortcuts-v26", RUN18)
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD
    assert payload["status"] == "passed" and payload["passed"] == 9 and payload["failed"] == 0
    assert len(payload["scenarios"]) == 9
    assert run == RUN18
    assert row["status"] == "VERIFIED"
    assert row["scenarios"] == "9+0-9", row["scenarios"]
    assert row["batch"] == "9/9" and row["isolated"] == "9/9", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51747994893 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "", row["first_failure"]
    assert row["root_cause"].startswith("PRODUCT:") and row["root_cause"].count("(fixed)") == 2
    assert row["note"].startswith("Scenario conversion witnessed in CI on a377b993a:")
    assert "ids 01,02,02b,03,04,05,06,07,+1" in row["note"], row["note"][:200]
    assert " Previously: browser witness run 13 on b20b1b475" in row["note"], "the superseded witness must stay named"
    assert " Scope held: " not in row["note"], row["note"][:200]
    assert row["note"].count(" Previously: ") == 1, row["note"][:200]


def test_row_36_keeps_the_verified_shape_the_unit_booked():
    row, run, payload, report = tracked_artifact("dialog-open-state-v26", RUN36)
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD36
    assert payload["status"] == "passed" and payload["passed"] == 10 and payload["failed"] == 0
    assert len(payload["scenarios"]) == 10, len(payload["scenarios"])
    assert all(entry["status"] == "pass" for entry in payload["scenarios"])
    assert run == RUN36
    assert row["status"] == "VERIFIED"
    assert row["scenarios"] == "10+0-10", row["scenarios"]
    assert row["batch"] == "10/10" and row["isolated"] == "10/10", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51866903388 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "", row["first_failure"][:120]
    cause = row["root_cause"]
    assert cause.startswith("test-side:harness-premise"), cause[:80]
    assert "(fixed by the per-family *ReadResult rules, CB-37)" in cause, cause[-160:]
    # The red stays named one level deep, which is the register's carry rule, and the walk's own measured premise
    # is what retired it: the show step and the hidden-first fact are both in the booked artifact.
    head, _, carried = row["note"].partition(" Previously: ")
    assert " Previously: " in row["note"] and " Previously: " not in carried, row["note"][:200]
    assert "Red because" not in head, head[:200]
    assert "Red because" in carried and "(older notes: the history of this file)" in carried, carried[:240]


def test_row_36s_artifact_records_the_toolbar_step_the_premise_needed():
    """HS-027's booking rests on a state change, not only on a green count: the artifact has to say the family
    started hidden and that the rail button answering the click is the row's own target."""
    row, run, payload, report = tracked_artifact("dialog-open-state-v26", RUN36)
    scenario1 = next(entry for entry in payload["scenarios"] if str(entry.get("id")) == "1")
    assert scenario1["toolbarsShown"] == ["resource-codes=dictionaries:was-hidden"], scenario1["toolbarsShown"]
    entry = next(e for e in scenario1["census"] if e["dialog"] == "resource-codes")
    shown = entry["shown"]
    assert shown["family"] == "dictionaries" and shown["tickedBefore"] is False, shown
    assert shown["button"] == "dict.resource-codes" and shown["railButtons"] > 0, shown
    assert all(e["shown"] is None for e in scenario1["census"] if e["dialog"] != "resource-codes"), [
        e["dialog"] for e in scenario1["census"] if e["shown"]]


def tracked_artifact(spec, run):
    """The tracked CI artifact a row cites, with the run id and the head it was captured on."""
    row = rows().get(spec)
    assert row, "the register has no %s row" % spec
    citation = "github-actions run %s (line5-browser-witness)" % run
    assert row["evidence_source"] == citation, row["evidence_source"]
    art = EVIDENCE / ("%s-ci-%s" % (spec, run))
    report = art / ("%s.json" % spec)
    assert report.is_file(), "the row cites run %s but %s is not tracked" % (run, report)
    payload = json.loads(report.read_text(encoding="utf-8"))
    return row, run, payload, report

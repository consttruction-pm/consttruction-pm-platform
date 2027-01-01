"""WT-003: three register rows booked a harness death as a product failure; the ledger now says what the bytes say.

`administration-v26` and `exchange-v26` on run 51858102549 and `tools005-summary-periods-v26` on 51484082146 are
superseded legs whose reports the register quotes verbatim: "2 scenarios, 0 pass / 2 fail ... ids 01,
administration-aborted. Red because 2 scenario(s) recorded as failed". Opening the CI reports for those runs shows one
failing scenario and one `*-aborted` entry that is the harness's own teardown death record, written before the shared
stamp existed. For administration and exchange the death carries the failing scenario's error byte for byte; for
tools005 it carries the same first line with the stack stripped. Either way the row published a product failure that
no scenario in the walk ever was, and `tools005` published "2 fail" for a walk with one red leg.

Four things hold this line:

* the four CI reports are tracked, so a reader can open what the register now cites instead of taking its word,
* the booking instrument imports the abort rule from `apps/web/e2e/witness-boot.mjs` - it has no copy of its own -
  and scores product legs apart from deaths,
* each re-booked history level reproduces from its artifact through the instrument, with the acceptance clause the
  row already carried preserved verbatim,
* the relation the instrument publishes between a death and the leg it repeats is the relation the bytes hold,
  measured per artifact rather than typed once for all three shapes.
"""

import csv
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs/qa/tools/v26-help-parity-audit"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
BOOT = REPO / "apps/web/e2e/witness-boot.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
MARK = "acceptance stated by the scoring unit: "
TAIL = " (older notes: the history of this file)"
HEADS = {"51858102549": "152042083ac1bb44feb5c8068414869dd258a712",
         "51478989663": "78de3204c1dd6ee749e9811f065a89dd4aea2b9d"}
# The three rows this unit re-books, and the sibling leg of the third one: both tools005 runs are tracked because the
# note's acceptance clause names them together, they agree on the shape of the death, and only one of them was
# dispatched at the head the sentence names - which is the one the level cites.
REBOOKED = (("administration-v26", "51858102549"), ("exchange-v26", "51858102549"),
            ("tools005-summary-periods-v26", "51478989663"))
SIBLING = ("tools005-summary-periods-v26", "51484082146")
RUN_MAP = TOOLS / "register-run-claims.json"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the booking instrument and the tracked-artifact check are node and git tools",
)


def raw(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read().replace("\r\n", "\n")


def rows(path=REGISTER):
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def artifact(spec, run):
    return EVIDENCE / f"{spec}-ci-{run}" / f"{spec}.json"


def payload_of(spec, run):
    path = artifact(spec, run)
    assert path.is_file(), f"nothing tracked at {path}"
    return json.loads(path.read_text(encoding="utf-8"))


def run_sync(*args, timeout=900, control=False):
    env = {**os.environ, "CB53_SYNC_CONTROL": "1"} if control else None
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def history_level(row):
    return row["note"].split(" Previously: ")[-1]


def deaths(payload):
    return [s for s in payload["scenarios"]
            if str(s.get("id", "")).endswith("-aborted") and "teardown" in str(s.get("name", ""))
            and s.get("status") != "pass"]


def first_line(text):
    return re.sub(r"^Error:\s*", "", text or "").split("\n")[0].strip()


def measured_relation(payload):
    """What the artifact's own bytes say about the death, computed here rather than read from the sync."""
    dead = deaths(payload)
    assert len(dead) == 1, [s.get("id") for s in payload["scenarios"]]
    reds = [s for s in payload["scenarios"] if s is not dead[0] and s.get("status") != "pass"]
    err = dead[0].get("error") or ""
    if not err:
        return "records no error of its own"
    for leg in reds:
        if (leg.get("error") or "") == err:
            return f"repeats scenario {leg['id']}'s error byte for byte"
    for leg in reds:
        if first_line(leg.get("error")) and first_line(leg.get("error")) == first_line(err):
            return f"carries scenario {leg['id']}'s first line without its stack"
    return "names a refusal no product leg carries"


@pytest.mark.parametrize("spec,run", REBOOKED)
def test_the_reports_the_rebooked_levels_quote_are_tracked(spec, run):
    path = artifact(spec, run)
    rel = path.relative_to(REPO).as_posix()
    tracked = subprocess.run(["git", "ls-files", "--", rel], cwd=str(REPO),
                             capture_output=True, text=True).stdout.strip()
    assert tracked == rel, f"the row points a reader at {rel}, which is not tracked"
    payload = payload_of(spec, run)
    assert payload["gitHead"] == HEADS[run], payload["gitHead"]
    assert payload["status"] == "failed", payload["status"]
    dead = [s["id"] for s in deaths(payload)]
    assert dead and len(dead) == 1, f"{spec} {run} carries no single teardown death record: {dead}"


@pytest.mark.parametrize("spec,run", REBOOKED)
def test_the_history_level_books_product_legs_and_names_the_death_apart(spec, run):
    row = rows()[spec]
    level = history_level(row)
    payload = payload_of(spec, run)
    assert level.startswith(f"Run {run}: scenario conversion witnessed in CI on {HEADS[run][:9]}: "), level[:120]
    assert level.endswith(TAIL), level[-80:]
    assert f"The leg's own report is tracked at {artifact(spec, run).relative_to(REPO).as_posix()}" in level, level[-160:]
    product = [s["id"] for s in payload["scenarios"] if s not in deaths(payload)]
    quoted = re.search(r"; ids ([^.]*)\. Red because", level)
    assert quoted, level[:200]
    assert quoted.group(1).split(",") == product, (quoted.group(1), product)
    assert "-aborted" not in quoted.group(1), "the id list still counts the death as a leg"
    assert "counts the run's own death record among the legs" in level, level[:300]
    assert "recorded inside the scenario list, before the shared stamp" in level, level[:300]
    assert f"{len(product)} scenarios," in level, level[:200]
    assert f"{payload['failed']} scenario(s) recorded as failed" not in level, level[:300]


@pytest.mark.parametrize("spec,run", REBOOKED)
def test_the_rebooked_level_reproduces_from_its_artifact(tmp_path, spec, run):
    """The register's sentence is the instrument's output over the artifact, with the acceptance clause preserved."""
    row = rows()[spec]
    level = history_level(row)
    body = level[: -len(TAIL)] if level.endswith(TAIL) else level
    pointer = " The leg's own report is tracked at"
    assert pointer in body, body[-160:]
    claim = body.split(pointer)[0]
    prefix = f"Run {run}: "
    assert claim.startswith(prefix), claim[:80]
    rest = claim[len(prefix):]
    published = rest[0].upper() + rest[1:]
    acceptance = published.split(MARK, 1)[1]
    copy = tmp_path / "register.tsv"
    copy.write_text(raw(REGISTER), encoding="utf-8", newline="")
    proc = run_sync(f"--artifacts={artifact(spec, run).parent.as_posix()}", f"--register={copy.as_posix()}",
                    f"--head={HEADS[run]}", f"--run={run}", f"--only={spec}",
                    f"--allow-red={acceptance}", "--apply")
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "APPLIED 1 rows" in proc.stdout, proc.stdout[-500:]
    derived = rows(copy)[spec]["note"].split(" Previously: ")[0]
    assert derived.endswith(acceptance), derived[-200:]
    assert derived == published, "\nDERIVED: " + derived[:400] + "\nBOOKED:  " + published[:400]


@pytest.mark.parametrize("spec,run", REBOOKED + (SIBLING,))
def test_the_error_relation_the_row_publishes_is_the_relation_the_bytes_hold(spec, run):
    payload = payload_of(spec, run)
    expected = measured_relation(payload)
    if run == SIBLING[1]:
        assert payload["finishedAt"] != payload_of(*REBOOKED[2])["finishedAt"], "the two tools005 legs are one file"
        assert expected == measured_relation(payload_of(*REBOOKED[2])), "the two legs disagree about the death"
        return
    level = history_level(rows()[spec])
    assert expected in level, (expected, level[:400])


def test_the_level_cites_the_run_that_was_dispatched_at_the_head_it_names():
    """Why tools005's level names 51478989663 and not the sibling the same clause cites.

    Both tracked reports test `78de3204c1dd` and agree on the death's shape, but the captured Actions map says run
    51484082146 was dispatched at a different head. A level that paired that run id with "witnessed in CI on
    78de3204c" would be a claim the register's own gate can disprove, so the sentence names the run whose dispatch
    head is the tested head and leaves the other leg to the evidence directory it is tracked in.
    """
    runs = json.loads(RUN_MAP.read_text(encoding="utf-8"))["runs"]
    for spec, run in REBOOKED:
        assert runs[run]["head_sha"] == payload_of(spec, run)["gitHead"], (run, runs[run]["head_sha"])
        assert f"Run {run}: scenario conversion witnessed in CI on {runs[run]['head_sha'][:9]}" in history_level(rows()[spec])
    sibling_run = SIBLING[1]
    assert runs[sibling_run]["head_sha"] != payload_of(*SIBLING)["gitHead"], (
        "the sibling's dispatch head now matches its report, so this leg no longer explains the choice")
    assert f"Run {sibling_run}:" not in " ".join(rows()[s]["note"] for s, _ in REBOOKED), sibling_run


def test_the_instrument_reads_the_abort_rule_from_the_boot_rather_than_keeping_its_own():
    sync_src = raw(SYNC)
    boot_src = raw(BOOT)
    assert "witness-boot.mjs" in sync_src, "the sync no longer names the boot it reads the rule from"
    assert "splitWitnessAborts, isWitnessAbort" in sync_src.replace("\n", " ").replace("  ", " ") or (
        "const { splitWitnessAborts, isWitnessAbort } = boot;" in sync_src), sync_src[:400]
    for name in ("function isWitnessAbort", "function splitWitnessAborts"):
        assert name not in sync_src, f"{name} moved into the sync; the boot is the only owner of the rule"
        assert name in boot_src, f"{name} has left the boot, which the sync imports it from"


def test_the_control_measures_the_three_legacy_shapes():
    spec, run = REBOOKED[0]
    payload = payload_of(spec, run)
    proc = run_sync(f"--artifacts={artifact(spec, run).parent.as_posix()}", f"--register={REGISTER.as_posix()}",
                    f"--head={payload['gitHead']}", f"--run={run}", f"--only={spec}", control=True)
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "all 26 planted falsifications were refused" in proc.stdout, proc.stdout[-700:]
    verdicts = {l.split()[1]: l for l in proc.stdout.splitlines() if l.startswith("CONTROL ") and "caught=" in l}
    assert len(verdicts) == 26, sorted(verdicts)
    for plant in ("legacy_abort_is_not_a_product_leg", "abort_error_relation_is_measured",
                  "legacy_death_with_green_legs_stays_refused"):
        assert plant in verdicts, f"{plant} is not in the control's verdict list"
        assert " caught=true " in verdicts[plant] or verdicts[plant].endswith("caught=true"), verdicts[plant]

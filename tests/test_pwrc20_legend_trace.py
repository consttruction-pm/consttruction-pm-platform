r"""PWRC-20: the legend witness reports the read that produced its own value, and that behaviour is executed.

Three dispatches of line5-browser-witness.yml score the same line in the same scenario - run 51898904977 on
`b68d3eb0d`, run 51929978959 on `e04129086`, run 52028346353 on `3a6c6ae13` - with
`graphics legend is "Graphic", not "Graphics"`. The third one also printed what the page held a moment later:
`legendOuter":"<legend>Graphics</legend>"`, `legendNodes":["3:\"Graphics\""]`, and the served main.bundle.js
counted `graphicsPlural: 10` against `graphicSingular: 0`. So the compared value and the painted markup are both
measured, and they disagree; what nothing measured was the read in between. A paint race explains a value the page
held briefly, and a race misses on some runs - three runs, same assertion, first legend, is not that.

This gate executes the harness's own rule against a scripted page, which is the only way to test a settle rule
without a browser. The page stub answers `page.evaluate` from a queue, so nothing here fakes the product: the
product is not in the room. What is in the room is the code that decides what the witness compares, and its
instrument is pinned five ways:

  L1 two equal reads settle, and the trace holds one entry per read with its elapsed offset, its legend and the
     legend's own markup from that same evaluate;
  L2 a dialog that never repeats answers with its last read and a trace that still carries every read made, so
     "settled" can never be quietly assumed;
  L3 the trace is attached after the comparison rather than inside what is compared - three reads whose last two
     agree must settle on the third, because a rule that wrote its own trace into a read before comparing would
     make every pair differ and spend all its attempts instead;
  L4 a matching legend costs no diagnosis fetch at all, so a green run pays nothing for the instrument;
  L5 a mismatching legend carries the same-read markup, the whole read timeline, and the diagnosis, which is the
     three-way split that names the cause: product paints it, the read shortens it, or the settle rule is not one.

Plus the structural legs, which keep the three call sites honest: a legend assertion that stops passing its own
provenance would otherwise keep failing with a message that no longer says anything.
"""

import json
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
HARNESS = REPO / "apps" / "web" / "e2e" / "project-website-v26.mjs"
ENTRY = "await main();"


def _module(tmp_path, sabotage="as-shipped"):
    """The harness with its run replaced by exports, so a test can call the rule without booting a preview.

    `preview-e2e.mjs` and `witness-boot.mjs` sit beside it and resolve relatively, and the copied pair only
    computes paths and makes an artifacts directory at import, so the whole e2e folder travels with it. The
    patched file keeps its own name for the same reason: an import seam that renames the module is a seam that
    stops resolving. The two sabotages are planted in a copy, never in the repository: `no-record` stops keeping
    the reads, and `instant-settle` answers the first frame as if it were a settled one.
    """
    shutil.copytree(HARNESS.parent, tmp_path, dirs_exist_ok=True, ignore=shutil.ignore_patterns("artifacts", "*.log", "*.png", "*.json"))
    source = HARNESS.read_text(encoding="utf-8")
    assert source.count(ENTRY) == 1, "the harness's entry point moved; the export seam has to move with it"
    if sabotage == "no-record":
        anchor = "    stamp(next, (step + 1) * gapMs);\n"
        assert source.count(anchor) == 1, "the read stamp moved; the planted flaw has nowhere to go"
        source = source.replace(anchor, "")
    elif sabotage == "instant-settle":
        anchor = "    if (JSON.stringify(next) === JSON.stringify(previous)) {"
        assert source.count(anchor) == 1, "the settle comparison moved; the planted flaw has nowhere to go"
        source = source.replace(anchor, "    if (trace.length > 0) {")
    elif sabotage != "as-shipped":
        raise AssertionError(f"unknown sabotage {sabotage!r}")
    shipped = source.replace(ENTRY, "export { settledDialogState, assertLegend, dialogState };\n")
    target = tmp_path / HARNESS.name
    target.write_text(shipped, encoding="utf-8")
    return target


def _driver(tmp_path, sabotage="as-shipped"):
    target = _module(tmp_path, sabotage)
    assert target.exists()
    driver = tmp_path / "driver.mjs"
    driver.write_text(
        """
import { settledDialogState, assertLegend } from "./project-website-v26.mjs";

const out = {};
const state = (legend, html) => ({
  present: true,
  graphics: { legend, legendHtml: html, include: false, boxes: [] },
  reports: { legend: "Reports", legendHtml: "<legend>Reports</legend>", include: false, boxes: [] },
});

class Stub {
  constructor(queue) {
    this.queue = queue;
    this.calls = 0;
  }
  async evaluate() {
    const item = this.queue[Math.min(this.calls, this.queue.length - 1)];
    this.calls += 1;
    return typeof item === "function" ? item() : item;
  }
}

// L1 two equal reads settle, and every read is in the trace.
{
  const page = new Stub([state("Graphic", "<legend>Graphic</legend>"), state("Graphic", "<legend>Graphic</legend>")]);
  const got = await settledDialogState(page, { attempts: 10, gapMs: 5 });
  out.L1 = {
    legend: got.graphics.legend,
    reads: got.trace.length,
    offsets: got.trace.map((r) => typeof r.ms === "number"),
    graphics: got.trace.map((r) => r.graphics),
    html: got.trace.map((r) => r.graphicsHtml),
    reports: got.trace.map((r) => r.reports),
  };
}

// L2 a dialog that keeps changing answers with its last read, and the trace says how many reads that took.
{
  const page = new Stub([
    state("A", "<legend>A</legend>"),
    state("B", "<legend>B</legend>"),
    state("C", "<legend>C</legend>"),
    state("D", "<legend>D</legend>"),
  ]);
  const got = await settledDialogState(page, { attempts: 3, gapMs: 1 });
  out.L2 = { legend: got.graphics.legend, reads: got.trace.length };
}

// L3 the trace is attached after the comparison, not inside the compared value: three reads of which only the
// last two agree must settle on the third. A rule that wrote its own trace into a read before comparing would
// make every pair differ and burn all attempts instead.
{
  const page = new Stub([
    state("A", "<legend>A</legend>"),
    state("Graphic", "<legend>Graphic</legend>"),
    state("Graphic", "<legend>Graphic</legend>"),
  ]);
  const got = await settledDialogState(page, { attempts: 5, gapMs: 5 });
  out.L3 = { reads: got.trace.length, legend: got.graphics.legend, last: got.trace.at(-1).graphicsHtml };
}

// L4 a matching legend costs nothing: the green path must not fetch a bundle.
{
  const page = new Stub([{ painted: {}, served: {} }]);
  await assertLegend(page, "data-pw-graphics", "Graphics", "Graphics", "graphics legend", "<legend>Graphics</legend>", []);
  out.L4 = { calls: page.calls };
}

// L5 a mismatching legend answers with the read, the timeline and the diagnosis. labelDiagnosis returns
// { painted, served } from two evaluates, so the stub answers the two halves.
{
  const trace = [{ ms: 0, graphics: "Graphic", graphicsHtml: "<legend>Graphic</legend>", reports: "Reports" }];
  const page = new Stub([
    { groups: 1, legendOuter: "<legend>Graphics</legend>", legendNodes: ["3:\\"Graphics\\""] },
    { status: 200, bytes: 6721388, graphicsPlural: 10, graphicSingular: 0 },
  ]);
  let message = null;
  try {
    await assertLegend(page, "data-pw-graphics", "Graphic", "Graphics", "graphics legend", "<legend>Graphic</legend>", trace);
  } catch (error) {
    message = String(error && error.message);
  }
  out.L5 = { message, calls: page.calls };
}

process.stdout.write(JSON.stringify(out) + "\\n");
""",
        encoding="utf-8",
    )
    return driver


def _run(tmp_path, sabotage="as-shipped"):
    driver = _driver(tmp_path, sabotage)
    done = subprocess.run(
        ["node", str(driver)],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, f"the driver died: {done.stderr[-2000:]}"
    return json.loads(done.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def legs(tmp_path_factory):
    if shutil.which("node") is None:
        pytest.skip("the settle rule is module code, and only node can run it")
    return _run(tmp_path_factory.mktemp("pwrc20"))


@pytest.mark.parametrize("flaw", ["no-record", "instant-settle"])
def test_the_trace_legs_bite_against_planted_flaws(tmp_path, flaw):
    """A control that cannot fail is decoration. Two ways the instrument could quietly stop meaning anything are
    planted in a copy of the module: stop recording the reads, and answer the first frame as a settled one. Neither
    may still report three reads whose last two agreed."""
    if shutil.which("node") is None:
        pytest.skip("the control runs the same module code")
    sabotaged = _run(tmp_path, sabotage=flaw)
    assert sabotaged["L3"]["reads"] != 3, f"{flaw} still passes the settle leg"
    assert sabotaged["L3"]["reads"] == (1 if flaw == "no-record" else 2), f"{flaw} reported {sabotaged['L3']['reads']}"


def test_two_equal_reads_settle_and_the_trace_holds_both(legs):
    l1 = legs["L1"]
    assert l1["legend"] == "Graphic"
    assert l1["reads"] == 2, f"the rule made {l1['reads']} reads for a two-read settle"
    assert l1["offsets"] == [True, True]
    assert l1["graphics"] == ["Graphic", "Graphic"]
    assert l1["html"] == ["<legend>Graphic</legend>", "<legend>Graphic</legend>"], "the legend markup is not its own"
    assert l1["reports"] == ["Reports", "Reports"]


def test_an_unsettled_dialog_answers_with_its_last_read(legs):
    l2 = legs["L2"]
    assert l2["legend"] == "D", "the last read is what the witness compares, so the trace must end there too"
    assert l2["reads"] == 4, f"attempts=3 means four reads, the trace said {l2['reads']}"


def test_the_trace_cannot_influence_what_the_rule_decides(legs):
    l3 = legs["L3"]
    assert l3["reads"] == 3, f"three reads with the last two equal must settle on the third, not at {l3['reads']}"
    assert l3["legend"] == "Graphic"
    assert l3["last"] == "<legend>Graphic</legend>"


def test_a_matching_legend_pays_no_diagnosis(legs):
    assert legs["L4"]["calls"] == 0, f"a green run fetched {legs['L4']['calls']} times for nothing"


def test_a_mismatch_names_the_read_the_timeline_and_the_page(legs):
    message = legs["L5"]["message"]
    assert message is not None, "the mismatch did not throw"
    assert message.startswith("ASSERTION_FAILED: graphics legend is \"Graphic\", not \"Graphics\"")
    assert "the same read held \"<legend>Graphic</legend>\"" in message
    assert "settle reads [{\"ms\":0,\"graphics\":\"Graphic\"" in message
    assert "painted {\"painted\":{\"groups\":1" in message
    assert "\"served\":{\"status\":200" in message
    assert "graphicSingular\":0" in message
    assert legs["L5"]["calls"] == 2, "the diagnosis is the painted group plus the served bundle, not more"


def test_every_legend_assertion_carries_its_own_provenance():
    source = HARNESS.read_text(encoding="utf-8")
    calls = [line for line in source.split("\n") if "assertLegend(page" in line or "openedGraphics.legend," in line]
    assert source.count("await assertLegend(") == 3, "the witness has three legend assertions to instrument"
    for name in (
        "openedGraphics.legendHtml",
        "openedReports.legendHtml",
        "before.reports.legendHtml",
        "openedElements.legendHtml",
    ):
        assert name in source, f"{name} never reaches a legend comparison"
    for name in ("state.trace,", "before.trace,"):
        assert name in source, f"{name} never reaches assertLegend"
    # PUB-001d added the Display Properties caption, so the read carries three legend markup probes. The
    # fourth provenance rule holds without `assertLegend` for it, and the harness says why at
    # `project-website-v26.mjs:580-590`: `labelDiagnosis` counts the Graphics spellings in the served bundle,
    # which says nothing about this caption. So this leg pins that the inline comparison still carries the
    # same-read markup and the settle trace, which is what the rule is for.
    assert source.count('legendHtml: (group.querySelector("legend")?.outerHTML || "").slice(0, 160),') == 3
    inline = source.split("openedElements.legend === ")[1].split("\n      );")[0]
    assert "the same read held ${JSON.stringify(openedElements.legendHtml)}" in inline, (
        "the Display Properties comparison lost its same-read markup"
    )
    assert "settle reads ${JSON.stringify(state.trace)}" in inline, (
        "the Display Properties comparison lost its settle trace"
    )
    assert "startsWith(" not in inline and "includes(" not in inline, (
        "the Display Properties comparison matched on a prefix instead of the caption"
    )
    assert "legendReads: state.trace," in source, "a passing scenario 01 must still book the trace"
    assert "next.trace = trace;" in source and "previous.trace = trace;" in source


def test_the_instrument_does_not_soften_a_single_assertion():
    source = HARNESS.read_text(encoding="utf-8")
    body = source.split("async function assertLegend(")[1].split("\n\nasync function")[0]
    assert "if (observed === expected) return;" in body
    assert "assert(\n    false," in body, "the mismatch must still be a hard failure"
    assert "toler" not in body.lower() and "includes" not in body, "no partial match may replace the comparison"
    assert "startsWith(\"Graphic\")" not in source, "a prefix match would score the observed red as a pass"

"""A harness that only health-checks a port nobody owns can never certify in CI.

`.github/workflows/line5-browser-witness.yml` builds the bundle, exports `CUBI_TESTED_CODE_SHA` and runs
`node e2e/<harness>` with `CUBI_PREVIEW_URL` unset; it deliberately does not start a preview server, because
the boot lives in `apps/web/e2e/witness-boot.mjs` so a developer's own preview is still attachable. A harness
that resolves its target as `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4197"` and then only calls
`waitForHttp` therefore dies before its first scenario on the runner while working perfectly on a workstation
where something is listening on 4197.

That is exactly what happened to `gantt-bar-styles-v26` twice: runs 50727983823 and 50728070969 on head
`0751e1680732e74ecf960082e4843ae5957b80fc` printed

    CUBI_TESTED_CODE_SHA=0751e1680732e74ecf960082e4843ae5957b80fc
    Error: PREVIEW_DID_NOT_START: fetch failed
        at waitForHttp (file:///.../apps/web/e2e/preview-e2e.mjs:1818:9)
        at async main (file:///.../apps/web/e2e/gantt-bar-styles-v26.mjs:193:18)
    harness_exit=1

and produced no artifact, while `activity-scale-v26` (run 50727566303) and `activity-wbs-collapse-v26`
(run 50727208310) - same workflow, same head, same lane - certified green because they go through
`ensurePreview`. Two identical failures on the same head are deterministic, not flake.

These tests pin the four properties that make a harness CI-certifiable, per harness, so the class of defect
cannot be re-landed silently. Every rule is exercised by a planted mutant: a guard that cannot fail certifies
nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E2E = ROOT / "apps" / "web" / "e2e"

# Harnesses line 2 has to certify in CI for the transferred activity/Gantt rows. The three repaired here
# (gantt-bar-styles, activity-gantt-overlays, activity-details-behavior) plus the exemplars that already
# certify, so a later edit cannot quietly drop them off the boot path. Batch 2 adds the five that the
# transferred WBS/project/relationship/resource/calendar/tracking/issues rows need: calendars-v26,
# tracking-layouts-v26, issue-navigator-v26, res006-primary-resource-v26 and relationships-v26.
CI_CERTIFIABLE = [
    "gantt-bar-styles-v26",
    "activity-gantt-overlays-v26",
    "activity-details-behavior-v26",
    "activity-scale-v26",
    "activity-wbs-collapse-v26",
    "activity-relationships-v26",
    "activity-usage-v26",
    "gantt-calendar-nonworking-toggle-v26",
    "gantt-calendar-exceptions-v26",
    "calendars-v26",
    "tracking-layouts-v26",
    "issue-navigator-v26",
    "res006-primary-resource-v26",
    "relationships-v26",
    # Group 5's half-open rows: REF-001's Customize Columns dialog is witnessed on the shipped
    # bundle, so it has to boot its own preview like every other CI witness.
    "ref001-register-columns-v26",
    # Group 4's RES-007 D6: the Planned/Remaining mirror is proved in the browser only if the harness
    # boots its own preview, so the same four rules guard it.
    "res007-d6-project-link-v26",
    # Group 5's TRK-002 field walk: the harness boots its own preview and stamps its own report,
    # so the four rules below are what make its CI run certifiable rather than decorative.
    "trk002-layout-fields-v26",
    # HS-008: these two already went through `witness-boot.mjs`; what made them uncertifiable was that the
    # report landed in `artifactsDir/<suite>` instead of `apps/web/e2e/artifacts/<stem>`, which the verdict
    # step reads. With the directory renamed they satisfy the same four rules, measured empty below.
    "admin-time-abbreviations-v26",
    "help-online-preference-v26",
    # HS-007: `auto-reorg-v26` and `tools005b-baseline-source-v26` were refused by the verdict step for
    # `status_absent`, not for a missing boot route. Both now go through `witness-boot.mjs`, so they belong
    # under the same four rules rather than only under line 5's corpus guard.
    "auto-reorg-v26",
    "tools005b-baseline-source-v26",
    # HS-009: ADM-006's walk booted its own runtime all along, but it stamped nothing and wrote to
    # `artifactsDir/adm-006-industry-tab`, so the verdict step read an empty directory. Both moved in
    # this unit: `ensurePreview` + `stampWitnessReport` + the harness's own stem as the artifact dir.
    "adm006-industry-tab-v26",
    # ACT-008's two timescale drags: the harness drives real pointer events over the axis rows, so it has
    # to reach a preview it owns and stamp the field the verdict step reads, like every other CI witness.
    "gantt-pan-zoom-v26",
    # HS-011: the CB-15 pair is this file's own defect twice over - a `|| "http://127.0.0.1:4198"` fallback that
    # made a CI dispatch poll a port nobody had opened, and no stamp at all, so even a green local walk serialised
    # an artifact the verdict step refused with `[status_absent]`. Both now go through `witness-boot.mjs`, so
    # `violations()` measures empty for them and the four rules above guard them too.
    "report-wizard-v26",
    "report-organizations-v26",
    # HS-012: three more pinned-on-both-sides harnesses, converted with the same five lines. Their walks now
    # produce what the verdict step reads; whether each walk is *green* is a separate question, and print-letters
    # is not green - see the note above `UNBOOTABLE_BASELINE` for the four absences its S3 still asserts.
    "portfolio-v26",
    "print-letters-v26",
    "publish-layouts-v26",
    # ACT-009: Help p.13 step 6 puts a pattern on the Start Endpoint and the Finish Endpoint as well as the
    # body, and steps 7's two band flags were wired in `groupBandBarLayers` but had never been read out of a
    # browser. This unit's harness therefore has to own its boot and stamp its own verdict, like ACT-008's.
    "gantt-bar-endpoint-patterns-v26",
    # HS-013: UTIL-002c's nine-leg remote-exchange walk. `violations()` below measures the four ways a harness can
    # be unwitnessable from the CI job; this one had two of them (no boot it owned, no stamp) and a third the other
    # conversions did not carry - its report was serialised in a module-level catch that stopped nothing.
    "remote-exchange-v26",
    # ACT-004: the WBS band harness now reads each band's own painted background and ink, and its row in
    # docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv went 6+0-6 -> 7+0-7 on CI artifact 51310272911. That
    # row only stays an evidence claim while the harness keeps owning its boot and stamping the field the
    # verdict step reads, so it belongs under the four rules above; violations() measures empty for it here.
    "activity-wbs-band-v26",
    "activity-udf-values-v26",
    "external-applications-v26",
    "formula-columns-v26",

    # CB-66: `edit-replace-v26` is here because it is the harness these four rules could not save. It imported the
    # shared boot, stamped its report and copied it to the judged directory, so `violations()` measured empty - and
    # it still witnessed nothing, because its first act was a navigation to the guarded `/app` route, which the
    # preview answers with a redirect to `/login` and `Page.navigate` then waits on forever. Two dispatches died
    # that way on main - run 51286857201 (tested `d85a360f6`) and run 51301455792 (tested `4ad3dc99a`, report
    # `WAIT_TIMEOUT: first load document`, 0 screenshots, 1 recorded leg of the 8 the file declares) - and the
    # third, 51307016330 on `7ddd9d43b`, got past the boot and failed inside the walk. Pinned so the boot contract
    # keeps covering it, and paired with the order rule this unit added to apps/web/e2e/harness-selectors.test.mjs:
    # a harness may not wait on a guarded route before it authenticates.
    "edit-replace-v26",
    # ACT-015: register row `activity-usage-spreadsheet-top-v26` was VERIFIED from a local artifact (run
    # 50937579468 on `2b0be91fb`), and nothing in this file held that harness to the boot path, so an edit
    # that dropped `ensurePreview` could have left the row standing on a witness the runner could no longer
    # reproduce. Both rows this unit books now name a CI run whose artifact stamps the tested head:
    # `activity-usage-v26` from run 51479835911 and this harness from run 51479857234, both at `cdb53c0c9`.
    # Its sibling `activity-usage-v26` has been listed since batch 1, so the pair line 56 describes is now
    # both held to the boot path.
    "activity-usage-spreadsheet-top-v26",

    # ADM-004o (line 1): the user-tier walk whose register row is booked from a CI artifact. The four rules
    # are what make that artifact certifiable rather than decorative: the harness boots its own preview
    # through witness-boot.mjs, stamps the field the verdict step reads, and writes its report under its own
    # stem, so violations() measures empty for it here.
    "adm004o-user-prefs-email-wizard-startup-v26",
    # HS-024 (E2E row 100): the visual-acceptance walk always owned its boot and stamped its report, so
    # violations() measures empty for it here; what made its CI leg uncitable was that a failing cell unwound
    # the whole loop, so a red walk published *fewer* scenarios instead of a failed one. With the per-cell
    # try/catch and the recorded status, the six viewport/locale pairs are the scenario list the verdict step
    # reads, and the row can be booked off a CI artifact rather than an isolated exit code.
    "workspace-visual-acceptance-v26",

    # K023 (line 2): the §6 Edit > Dissolve walk writes through the served UI and reverts in the same
    # scenario, so its artifact is the only record that the command was witnessed against a real preview
    # rather than a unit double. It boots its own runtime through `witness-boot.mjs`, stamps its own verdict,
    # and writes under its own stem, so `violations()` measures empty for it here and the four rules keep it
    # that way. Its register row still waits for a CI batch — see the pinned name in
    # `UNREGISTERED_BASELINE` in tests/test_e2e_harness_register_census.py.
    "dissolve-v26",

    # REG-CI-4 (line 2, witness governance): eight register rows carried a VERIFIED status whose evidence column
    # named a local run rather than a CI witness - register lines 3, 11, 28, 29, 30, 31, 51 and 54 at
    # `ef4d11c9b`, all reading `isolated-log` or `artifact-json`. The census pin
    # `docs/qa/tools/v26-help-parity-audit/register-evidence-kinds.json` calls that bucket phrase-only: the
    # text mentions a run but no downloadable artifact was cited. Listing a harness here is what makes the CI
    # leg citable at all, because the witness verdict step only certifies a harness the boot contract covers.
    # Measured before listing, not assumed: violations() returns [] for all nine (they all call
    # ensurePreview through witness-boot.mjs and stamp the report the verdict step reads), the batch run
    # 52251308951 was dispatched at main's own tip `ef4d11c9b7`, and `ci-witness-verdict.mjs
    # --expect=ef4d11c9b7...` exits 0 on each downloaded artifact with gitHead == testedCodeSha == that head.
    # The scenario counts those artifacts publish - 9, 8, 7, 14, 6, 6, 13, 11 - are what the register rows now
    # carry, and three of them correct the row: budget-v26 had 12 where the harness declares 14
    # `await scenario(` bodies, calendars-jalali-v26 had 4 against 6, calendars-usage-v26 had 1 against 6.
    # `activity-grid-keyboard-v26` is the one listing here that a green verdict step does not stand behind: its
    # harness finished 8 pass / 0 fail on two dispatches and stamped both reports, but its node process never
    # exited, so GitHub cut each job at the workflow's 30-minute timeout before the verdict step ran. The
    # boot contract above is what this list actually asserts; the teardown defect is an open finding, recorded
    # in `docs/workspace/evidence/register-ci-certifiable-2026-12-28/witness.md` rather than hidden here.
    "activity-add-edit-v26",
    "activity-grid-keyboard-v26",
    "backup-v26",
    "budget-v26",
    "calendars-jalali-v26",
    "calendars-usage-v26",
    "issues-v26",
    "layout-trace-v26",
]

OWN_PREVIEW = re.compile(r"ensurePreview\(|startManagedRuntime")
HARDCODED_TARGET = re.compile(r'CUBI_PREVIEW_URL\s*(?:\|\||\?)\s*[^;\n]*"http://127\.0\.0\.1:\d+"')
STAMPS_GATE_FIELD = re.compile(r"stampWitnessReport\(|report\.status\s*=")
WRITES_JUDGED_COPY = re.compile(
    r'writeFileSync\(\s*join\(\s*outDir\s*,\s*[^)\n]*\.json|copyFileSync\([^;\n]*outDir[^;\n]*\.json'
)


def violations(source: str) -> list[str]:
    """Every way this harness can be unwitnessable by the CI job that runs it."""

    found: list[str] = []
    if "preview/health" in source and not OWN_PREVIEW.search(source):
        found.append("waits_for_a_preview_it_never_boots")
    if HARDCODED_TARGET.search(source):
        found.append("falls_back_to_a_hardcoded_port")
    if "writeReport" in source or "witness-report.json" in source or ".json\"" in source:
        if not STAMPS_GATE_FIELD.search(source):
            found.append("report_never_stamped")
        if not WRITES_JUDGED_COPY.search(source):
            found.append("artifact_copy_never_reaches_apps/web/e2e/artifacts")
    return found


def _read(name: str) -> str:
    path = E2E / f"{name}.mjs"
    assert path.is_file(), path
    return path.read_text(encoding="utf-8")


def test_each_ci_witnessed_harness_is_bootable_and_stampable() -> None:
    broken = {name: violations(_read(name)) for name in CI_CERTIFIABLE}
    assert {n: v for n, v in broken.items() if v} == {}, broken


def test_the_guard_refuses_each_planted_regression() -> None:
    """Each rule has to fire on its own mutant, otherwise the green suite above is vacuous."""

    base = _read("gantt-bar-styles-v26")
    mutants = {
        "waits_for_a_preview_it_never_boots": base.replace(
            "const witness = await ensurePreview(baseUrl, log);", ""
        ),
        "falls_back_to_a_hardcoded_port": base.replace(
            'let baseUrl = process.env.CUBI_PREVIEW_URL || "";',
            'let baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4197";',
        ),
        "report_never_stamped": base.replace("stampWitnessReport(report, scenarios);", "report.selfReported = true;"),
        "artifact_copy_never_reaches_apps/web/e2e/artifacts": base.replace(
            'writeFileSync(join(outDir, "gantt-bar-styles-v26.json"), json);',
            'writeFileSync(join(evidenceDir, "only-in-tree.json"), json);',
        ),
    }
    for expected, mutant in mutants.items():
        assert mutant != base, f"mutant {expected} changed nothing"
        assert expected in violations(mutant), f"guard stayed silent on {expected}"
        assert violations(base) == [], "the unmutated harness itself is not clean"


def test_the_mutants_do_not_all_fire_together() -> None:
    """One mutant must trip exactly its own rule, so a rule cannot be passing off another's detection."""

    base = _read("gantt-bar-styles-v26")
    singles = {
        "waits_for_a_preview_it_never_boots": base.replace(
            "const witness = await ensurePreview(baseUrl, log);", ""
        ),
        "report_never_stamped": base.replace("stampWitnessReport(report, scenarios);", "report.selfReported = true;"),
    }
    for expected, mutant in singles.items():
        assert violations(mutant) == [expected], violations(mutant)


def test_the_guard_names_a_file_that_is_not_on_the_boot_path() -> None:
    """Negative control in the other direction: a harness outside the list that still hardcodes a port must
    be refused by the same predicate, proving the rule is about the code and not about the allowlist."""

    offenders = [
        name
        for name in sorted(p.stem for p in E2E.glob("*-v26.mjs"))
        if name not in CI_CERTIFIABLE and violations(_read(name))
    ]
    assert offenders, "the predicate never fires on any harness in the tree, so it detects nothing"

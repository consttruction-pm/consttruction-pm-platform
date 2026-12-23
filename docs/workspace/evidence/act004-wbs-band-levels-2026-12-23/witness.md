ACT-004 - each WBS band's own painted level colour, and the ink recomputed from that colour

Unit: matrix line 45, `ACT-004 | Group band fonts, colors and row styling`, stays WIRED_WRITE.
Register: `activity-wbs-band-v26` row 23, 6+0-6 -> 7+0-7, re-scored from CI artifact 51316398717 by
`docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` (control mode first, 8/8 refused).
Branch: `line2/act004-wbs-band-levels-2026-12-23`, witnessed head `7714d3150`.

== the gap this closes ==

Six legs already ran against this window, and none of them could tell a per-level renderer from one
that paints every band alike. `bandState()` read `fontFamily`, `fontSize` and `color` from
`getComputedStyle(row.querySelector("td.cp-p6-tree-cell"))` of the FIRST band and copied those three
values onto all seven entries; no leg read `backgroundColor` anywhere. A renderer that painted the
root's blue on all seven rows would have passed all six.

Leg 07 does three things the suite could not do before:
  1. reads each band's own cell, so colour/ink/background are per-row facts, not one row's facts;
  2. recomputes the expected ink in this file from the painted background, with its own copy of the
     WCAG rule (`channelLuminance`, `hexLuminance`, `contrastRatio`), instead of reading back the
     `--cp-wbs-ink` the renderer declares for itself - the product's own `wbsLevelInk`
     (apps/web/src/workspace-presentation.ts:805) keeps the shipped pairing when it clears 3:1 and
     otherwise falls to black or white by luminance > 0.45, and the leg drives BOTH branches;
  3. checks the second consumer of the same palette - the gutter spine staircase, which takes
     `--cp-spine` at workspace-view.ts:6967 and paints it at styles.css:8707 - and stores the palette
     round-trip (`wbs.levelColors`) before and after a reload and after `[data-dialog-reset]`.

== what the CI walk painted, from the artifact, not from the source ==

`spineLevels: [1, 2]` and `paintedPalette: ["#101010", "#ffff66"]` are recorded in the report, which is
why they are stated here rather than inferred: this fixture's WBS is two levels deep (the RPS root at
depth 0 plus six children at depth 1, and spines only at levels 1-2), so a browser walk on this data
reaches palette indices 0 and 1 and no further. Matrix line 45's `6 level backgrounds` is therefore
evidenced in the browser for two of six slots; the other four are evidenced as stored, clamped
(`wbsLevelColor` :777 clamps `round(depth)` into `MAX_WBS_LEVELS = 6` at :470) and round-tripped, which
is what the row keeps as WIRED_WRITE instead of calling VERIFIED.

== what leg 07 does NOT witness, in its own terms ==

  * palette indices 2-5 are never painted by this fixture (above);
  * the Gantt summary row's `--cp-wbs-level` is inert: workspace-view.ts:7902 publishes it on
    `.cp-gantt-group-row[data-gantt-wbs-id]`, and the only rule for that element (styles.css:8784)
    sets `background-color: #fff`. The leg asserts the shipped white so that a future change to
    either the declaration or the rule fails here; it does not claim the Gantt row is level-tinted;
  * `inkMode: "custom"` (`wbsBandInk`, :818 -> `wbs.textColor`) is not exercised by leg 07, which tests
    the automatic rule; leg 02 owns the custom path (it sets `select[name="wbs.inkMode"]` to custom at
    apps/web/e2e/activity-wbs-band-v26.mjs:443, and leg 04 returns it to auto at :498). Leg 07 does not
    re-read the dialog's `inkMode` before asserting, so the guard is indirect: the recorded inks are two
    distinct values (`0:#000000`, `1:#ffffff` under the fallback palette) each equal to what
    `wbsLevelInk` computes, and a single custom `textColor` cannot produce that pair. A future edit that
    leaves `inkMode` on custom before leg 07 will fail on that equality rather than pass silently;
  * the leg's expected values come from the palette it typed, not from a screenshot: no visual
    comparison is made, and `07-wbs-band-custom-palette-en-1366.png` /
    `07b-wbs-band-palette-reset-en-1366.png` are captures for a human, not the assertion.

== the two witnesses, and why only one is booked ==

51310272911 (head `0e1feaf98`, 7/7 green, capturedAt 2026-12-23T10:39:06.449Z) was the first CI pass on
the new leg. It is kept here as `superseded-before-booking-51310272911.json` and NOT booked, because
the commit after it changed the harness itself - it added `spineLevels` and `paintedPalette` to the
report, which is the fact this file's central residual rests on. A head change is carried on byte
identity of the read set, and here the read set's own file moved, so the earlier run could not carry
even though it was green. 51316398717 (head `7714d3150`, 7/7, capturedAt 2026-12-23T11:07:05.089Z,
exceptions=0 consoleErrors=0 apiFailures=0, 8 screenshots) is the booked one.

Both were gated by `node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs <artifact> --expect=<head>`,
which returned `verdict=GREEN ... VERDICT ok` for each.

After the booked run, #2776 (ACT-011) and then #2769 (HS-013) landed on main, and this branch was rebased
onto each of them in turn, which rewrote the sha of the booked commit itself: `git merge-base --is-ancestor
7714d3150 HEAD` is false at the tip these notes were re-measured on. The certificate survives that because the read set
is byte-identical at the booked head and at the rebased tip - 10 of 10 paths, measured in `blob-carry.txt` -
and the 2 apps/web files that did move above the booked head (`activity-gantt-overlays-v26.mjs`, `remote-exchange-v26.mjs`) are both sibling harnesses, which this leg
neither boots nor imports. The register row keeps naming `7714d3150` because that is the
sha CI actually stamped; the carry note is where the tip is accounted for, not the row.

== one more thing that changed on this branch ==

`activity-wbs-band-v26` was added to `CI_CERTIFIABLE` in tests/test_witness_ci_boot_contract.py, so the
list goes 30 -> 31 on the tree this lands on, after #2769 put `remote-exchange-v26` in at 30. The harness already booted its own preview through `witness-boot.mjs` and
stamped the field the verdict step reads, so `violations()` measures empty for it; listing it is what
stops row 23's VERIFIED from outliving an edit that drops the boot. No other harness's status and no
product file changed.

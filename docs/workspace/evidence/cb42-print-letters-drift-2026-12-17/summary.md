# CB-42 print-letter drift census — head 70f9004216f24df916e6a6b37d6118ad93a95409, 2026-12-17

Docs-only unit. No browser was launched: free physical memory measured 1.8 GB against the 2.50 GB
witness gate, and CB-39's rig owns the queue. Every claim in the corrected rows is carried by an
already-merged witness (CB-29 / CB-30 / CB-31) plus the static census below.

## What was measured

| item | CB-19 (2026-12-11, edcd33637) | CB-42 (2026-12-17, 70f900421) | witness |
| --- | --- | --- | --- |
| Page Setup tabs | Paper + Margins | page, margins, header, footer, options (PAGE_SETUP_TABS, workspace-page-setup.ts:504) | CB-31 b5d7692d8, S15-S19 of 19 |
| scaling | absent | percent / fit-pages / fit-timescale (:78), inputs at workspace-dialogs.ts:3431-3500 | CB-29 eaa91b13d, 3 of 9 scenarios |
| Header band | absent | pageSetupBandMarkup + PAGE_SETUP_HEADER_INCLUDE_ON (:134) | CB-30 f03b9526e, 4 of 14 |
| Footer band | absent | PAGE_SETUP_FOOTER_INCLUDE_ON (:135-136) | CB-30 f03b9526e, 4 of 14 |
| printer chooser | absent | still absent — 10 mentions of "printer" in apps/web/src (4 in tests, 6 prose), printerName/selectPrinter 0, src/construction_pm 0 | none; stays K005's open call |
| dialog hooks | (not counted) | 32 | census |
| pageSetup identifiers | (not counted) | 50 | census |

DRIFT-COUNT 4/5; survivors: printer. See census-before-correction.txt (instrument exits 1) and
census-after-correction.txt (CENSUS-GREEN, exit 0). anchor-verify.txt re-reads all 18 line anchors the
corrected rows now cite.

## The tooling defect found on the way

generator-regeneration-hazard.txt is the log of running docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs
unmodified over HEAD. The committed register cites stage41; the artifacts directory is untracked
(git ls-files apps/web/e2e/artifacts = 0) and no worktree on this box holds stage41 today, so the generator picked
the newest stage it could find (stage23c: 6 cascades, 107 menu items) and emitted 136 rows from that
thinner probe: 73 FAILED (64 MENU_NOT_RENDERED) and 11 VERIFIED, where the committed register holds
VERIFIED 95 / BLOCKED 12 / DOCUMENTED DIVERGENCE 29 and no FAILED row at all. The deliverable shrank
180181 -> 148658 bytes (the .md 61944 -> 54869). Both files were restored with git restore
before anything was committed. Consequence for this and future units: keyboard-matrix row prose is corrected by
counted anchors in both the generator and the emitted .tsv, never by regeneration.

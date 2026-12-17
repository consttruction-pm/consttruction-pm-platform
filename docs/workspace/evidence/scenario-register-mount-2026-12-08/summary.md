# SC-18w — the post-merge instruction read off the painted register (en + fa)

This bundle records the page-level witness for the clause merged as `a1d79e80f` (`#2382`). Before this run the
clause had a served HTTP witness and a pinned client witness only; `docs/audit/fix-log-scenario.md:1199-1203`
named the missing piece as "no page-level browser record yet". This is that record.

## What ran

| item | value |
|---|---|
| probe | `apps/web/e2e/projects-scenario-e2e.mjs` |
| head the click ran on | `b07534fd97d95ba217a0377fdb955c8987eb2c30` (`gitHead` field of the artifact) |
| contract | `cubi-scenario-register-mount.v7` |
| served page under test | `http://127.0.0.1:49923` (preview build of this checkout) |
| run stamp | `capturedAt` 2026-12-14T09:42:31.018Z; scenario stamps span 09:42:39.174Z → 09:43:45.742Z (66 s) |
| scenarios | 18 declared, 18 `pass`, 0 failures |
| screenshots | 25 listed, 25 on disk (19 in this directory, 6 under `scenario-difference-report-print-2026-12-09/`) |
| exceptions | 0 |
| console errors | 0 |
| API failures | 2, both tagged `expected` by the probe itself — see below |
| artifact | `projects-scenario-evidence.json`, 17,500 bytes, blob `626adc8969226b5495fc62de572f0dac3ce2275a` |

Scenario order as recorded: S1, S2, S2b, S3, S4, S4b, S5, S5b, S8, S9, S10, S11, S12, S13, S14, S6, S7, S16.
`fixtures.sharedReference` names `apps/web/e2e/stage-shared-reference.py` against project `CUBI-DAM-001`.

## The two rows this unit owes

Both read the instruction out of the DOM the browser painted, once immediately after the apply answer and once
again after the refresh that applying a merge causes (`durable.connected` true in both), and both compare the
painted text to the string the probe expects (`equal` and `durableEqual` true). `applyVia` is `both` in each: the
apply was observed from `fetch` and from the CDP network layer, so the claim does not rest on a patched wrapper
alone. `role` is `status`, `tag` is `p`, `insideRegister` is true, `nodes` is 1 — one element, in the register,
not a toast that the observer happened to catch mid-flight.

- **S5b** (09:42:49.570Z) — English, 145 characters, `open_and_schedule_source`, 1 record operation:
  "Merge applied: 1 record operations written to preview-rps-01. We suggest opening and scheduling the source
  project after merging changes into it." Screenshot `s5b-post-merge-notice-en.png` (229,754 bytes).
- **S16** (09:43:45.742Z) — Persian, locale `fa`, reflection `preview-rps-01-R7`, 170 characters:
  «ادغام اعمال شد: 1 عملیات روی رکوردها در پروژهٔ preview-rps-01 نوشته شد. توصیه می‌شود پس از ادغام تغییرات در
  پروژهٔ مبدأ، آن پروژه را باز کنید و زمان‌بندی‌اش را اجرا کنید.» Screenshot `s16-post-merge-notice-fa.png`
  (211,311 bytes). `cdpRows` shows `POST /api/projects/preview-rps-01-R7/scenario/merge` = 200 with a body.

## The two API failures are the probe's own assertions

`apiFailures` has two entries and each carries an `expected` field naming the scenario that asked for it, so
neither is a regression:

- `409` on `/api/projects/preview-rps-01-R2/scenario/merge/preview` — S9 asserts that a merged reflection refuses
  a second merge (decision DEC-008). The refusal *is* the expected outcome; the scenario passes on receiving it.
- `403` on `/api/projects/CUBI-DAM-001/scenario/reflections` — S7 asserts that a staged shared reference refuses
  a reflection read-only. Same shape: the scenario passes because the server said no.

## What this run does not claim

- The instruction text is the register's own notice string; this run proves it reaches the painted page in both
  locales and survives the refresh. It does not re-litigate whether p.23's wording is the wording the Help
  prints — that comparison lives in the citation audit (`docs/workspace/evidence/sc25-citation-page-truth-2026-12-14/`).
- The 6 screenshots under `scenario-difference-report-print-2026-12-09/` (S13, S14) belong to the print/display
  clause and were recaptured by the same journey run; they are not new evidence for the notice.
- Nothing here was measured on a tree other than `b07534fd9`. If main moves before this merges, the row is
  re-measured on the merged tree rather than carried over.

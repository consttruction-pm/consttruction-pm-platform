# SCH-006 — the population line read off a painted page (browser witness, 2026-12-14)

This bundle closes the one cell §12 of
`docs/workspace/evidence/line3-sch006-completeness-2026-12-10/sch-006-audit-and-plan.md` owed: the population
sentence `#cp-schedule-run .cp-schedule-population` had been measured from a served answer and from a renderer
call, never read off a page the browser painted. The row can therefore move from `WIRED_WRITE` to `VERIFIED`
for the population line, which is what that paragraph carries.

## What ran

Two scripts, both beside this file. `stage-and-serve.py` refuses to spend the window on the wrong tree: it
re-reads the branch tip at stage time and stops unless the worktree matches it and the branch is this unit's,
asserts the parked database holds 2,100 activities for `preview-rps-01`, builds `main.bundle.js`, starts the
preview server from that build, and runs the served half first through the committed driver
`docs/workspace/evidence/line3-sch006-completeness-2026-12-10/sch-006-browser-witness-served.py`, dying if any
locale comes back other than 2,100-all-equal. `probe-run.log` is the browser leg that follows it. In effect:

```
py -3 stage-and-serve.py                       # pins head c117e491d, asserts 2,100, builds, serves, proves served
cd apps/web && CUBI_PREVIEW_URL=http://127.0.0.1:4199 \
  SCH006_SERVED_DIR=<the parking dir> node e2e/schedule-population-v26.mjs
```

The server is `construction_pm.preview.server --database <parking dir>\sch006-copy.sqlite3 --web-root apps/web
--host 127.0.0.1 --port 4199`, pid 26460. `stage-summary.json` records the staging (`head c117e491d`,
`port 4199`, `bundle_bytes 5254614`, `bundle_md5 0830848646055ca08848895b61d8ed1a`, `free_gb_start 2.67`); the
paths inside these scripts are this machine's parking spots, not part of the claim. The window opened through
the RAM watch, whose floor was never lowered: two consecutive reads at 2.66 GB (09:36:27Z) and 2.68 GB
(09:37:13Z) after 8,463 s of waiting.

## What the browser reported

`gitHead` in `schedule-population-evidence.json` is `c117e491db32bef64f358de2b84d9562808366e0` — this PR's head —
and `capturedAt` is `2026-12-14T09:38:09.203Z`. Contract `cubi-schedule-population-browser.v1`.

| leg | status | elapsed | answer at | run digest | painted digest | painted rows |
| --- | --- | --- | --- | --- | --- | --- |
| B-en | pass | 12,575 ms | 09:39:25.893Z | `185ea04cd2c5…` | `185ea04cd2c5…` | 2,100 |
| B-fa | pass | 8,242 ms | 09:40:53.300Z | `0147bb5bc7d8…` | `0147bb5bc7d8…` | 2,100 |

Both legs signed in through the third login form (**Project administrator مدیر پروژه**, `adminIndex 2` of 6
forms), opened project `preview-rps-01` (the Persian leg ran after the locale switch and found the project
already open, `projectPick false`; its run identity names the same project at revision 7), and pressed
**Calculate and show results** (`button[data-run-schedule]`) exactly once. After the click the paragraph exists
once on the page — `paintedCount 1`, `totalOnPage 1`, `insideScheduleRun 1`, `inResultsPanel true` — with
`data-schedule-population="consistent"`.

English, read off the DOM:

> Population of this calculation: stored: 2,100 · in the snapshot: 2,100 · calculated: 2,100 · returned: 2,100
> 105 of them are Level of Effort or WBS Summary rows, which the shared core dates outside the
> predecessor-driven network. Completeness source: activity_master_count.

Persian, same paragraph, Persian digits in all four places and ۱۰۵ exclusions:

> جامعهٔ این محاسبه: ذخیره‌شده: ۲٬۱۰۰ · در تصویر: ۲٬۱۰۰ · محاسبه‌شده: ۲٬۱۰۰ · بازگردانده‌شده: ۲٬۱۰۰ ۱۰۵ ردیف از
> آن‌ها سطح تلاش یا خلاصهٔ WBS است و هستهٔ مشترک زمان‌بندی تاریخ‌هایشان را بیرون از شبکهٔ پیش‌نیازها به دست
> می‌آورد. منبع این سنجش: activity_master_count.

The served half ran the same three calls without a browser (`served-2100-en.json`, `served-2100-fa.json`):
stored 2100, snapshot 2100, output 2100, returned_facts 2100, cpm_network 1995, cpm_network_excluded 105,
requested null, source `activity_master_count`, `consistent true`, all three equalities true, at project
revision 7.

## The three comparisons §12 asked for

1. **Painted text against Line 3's rendered line.** `comparisons.textEqual true` and `htmlEqual true` against
   `sch-006-client-line-2100.txt`, normalised through the same browser's HTML parser, at 2,100 expected rows.
2. **Painted digest against the digest of that run's own answer.** `digestMatchesOwnRun true` in both locales.
   The file's digest is `a1648ad93cf5…` and neither painted digest equals it, which is the expected outcome: a
   calculation run publishes a fresh snapshot (`snapshot_id` differs per leg, and the staging digests
   `12fbbd667c44…` en / `e250e96bc372…` fa differ again), so a digest can only be compared inside one run.
3. **Painted numbers against the served numbers.** `countsMatchServed true`; the key order differs between the
   two artefacts and the probe records both orders rather than sorting them.

Totals: 2 of 2 scenarios pass, 2 screenshots (`b-en-population-line.png`, `b-fa-population-line.png`), 0 page
exceptions, 0 console errors, 0 failed API calls. `probe-run.log` is the run transcript, ending
`ALL SCENARIOS PASSED`.

## What this does not cover

The matrix §5 comparison of project finish, critical path and float under an active filter, with WBS branches
collapsed, and with rows scrolled outside the viewport stays with line 1's
`docs/workspace/evidence/activity-scale-v26-2026-11-12/` bundle; nothing in this bundle claims it. What is
claimed is the population line at volume in both locales, off a painted page, with its digest matching the run
that painted it.

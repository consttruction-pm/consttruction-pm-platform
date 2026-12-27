# PWRC-20 — the legend witness reports the read that produced its own value; PR #2865

Unit branch `line3/pwrc20-legend-trace`, cut from `45d2c2b05` and rebuilt onto main `a32c03d42` (#2863) with
`c709e45a1` merged in, decision register **D-732**, the follow-up to
PWRC-19 (`3a6c6ae13`, PR #2857) whose instrument was measured for the first time on run 52028346353.

## The artifact PWRC-19 produced

Dispatch `line5-browser-witness.yml -f harness=project-website-v26.mjs -f sha=3a6c6ae13d5d73d8b633edd9b2a2a1e8317b3394`,
run 52028346353, `gitHead` and `testedCodeSha` both `3a6c6ae13`, `capturedAt 2026-12-27T00:01:01.530Z`,
`finishedAt 2026-12-27T00:01:08.772Z`, `passed 0 / failed 1`, `exceptions []`, `consoleErrors []`,
`apiFailures []`. The failure is the third identical one — run 51898904977 on `b68d3eb0d`, run 51929978959 on
`e04129086`, this one on `3a6c6ae13` — at `apps/web/e2e/project-website-v26.mjs:407` through `assertLegend` `:271`
to `assert` `:76`, with the new payload in its own text:

```
graphics legend is "Graphic", not "Graphics"; painted
  {"painted":{"groups":1,
              "legendOuter":"<legend>Graphics</legend>",
              "legendNodes":["3:\"Graphics\""],
              "legends":["General","Topics","Graphics","Reports"],
              "groupHead":"<fieldset data-pw-graphics=\"\">\n        <legend>Graphics</legend>\n ...",
              "scripts":["/dist/main.bundle.js","/dist/global-assistant-launcher.bundle.js"]},
   "served":{"status":200,"url":"http://127.0.0.1:38845/dist/main.bundle.js",
             "bytes":6721388,"graphicsPlural":10,"graphicSingular":0}}
```

`preview-server.log` carries `GET /dist/main.bundle.js HTTP/1.1" 200 1367816`, which is the same artifact: the
preview handler compresses when the client offers `gzip` and logs the compressed `Content-Length`
(`src/construction_pm/preview/server.py:494-512`), 6721388 / 1367816 = 4.91. So the served probe is trustworthy,
and the numbers it returned are the numbers below.

## What those numbers establish

1. The page holds the plural. `groups: 1`, `legendOuter: <legend>Graphics</legend>`, and the child-node list is a
   single text node `3:"Graphics"` — not an element, not an entity, not two nodes.
2. Every legend in the dialog is plural: `["General","Topics","Graphics","Reports"]`. There is no short legend
   elsewhere that the read could have walked into.
3. The bundle the page ran contains no singular. `graphicsPlural: 10`, `graphicSingular: 0` for `/Graphic(?!s)/`.
   A repo-wide `grep -P "Graphic(?!s)"` over the tree — excluding the Help corpus, `node_modules` and `.git` —
   returns three files: this harness (the probe's own regex), and two copies of the brand SVG. `src/` returns
   nothing. The panel's only producer is `apps/web/src/workspace-project-website.ts:388`,
   `<legend>${esc(say(locale, "Graphics", "نمودارها"))}</legend>`, pinned in the markup by
   `apps/web/src/workspace-project-website.test.ts:658`.
4. Three dispatches failed at the same assertion in the same first scenario. A race that survives three heads and
   never once passes is not a race.

PWRC-19's D-728 tail therefore overreached in one direction and is corrected rather than extended: it concluded
that «the value comes from the served page rather than from a string anyone wrote», and the page PWRC-19's own
instrument fetched says the opposite. The unmeasured distance is now the one between the settled read and the
value that read returned.

## What this unit adds

`dialogState` answers with `legendHtml` — the legend's own `outerHTML` sliced to 160 characters, taken in the same
`evaluate` that produced `legend` — for both the graphics and the reports groups. `settledDialogState` keeps every
read its rule made as `state.trace`: elapsed offset, the graphics legend, the graphics legend's markup, the reports
legend. `assertLegend` prints `observed`, the same-read markup, the whole trace, and then the diagnosis, so a
mismatch distinguishes three causes without a fourth dispatch:

| what the next artifact shows | what it means |
| --- | --- |
| `observed="Graphic"` with same-read `<legend>Graphic</legend>` | the product paints it, and D-728's original reading stands |
| `observed="Graphic"` with same-read `<legend>Graphics</legend>` | the read pipeline shortens the value, and the harness is the defect |
| a trace whose reads disagree | `settledDialogState` is not a settle rule, and every booking that leaned on it is suspect |

Scenario 01 books `legendReads: state.trace` in its pass details, so a green run carries the same proof rather than
losing it. No assertion softened: the comparison is still `observed === expected`, the expectation is still
`"Graphics"`, and the red is still `assert(false, ...)`.

## Legs

`tests/test_pwrc20_legend_trace.py` — **9 passed in 6.89s**. It runs the module's own rule, not a copy of it: the
harness is imported from a temp tree with `await main();` replaced by an export seam, and a scripted page answers
`page.evaluate` from a queue. Nothing about the product is faked because the product is not in the room; what is
tested is the instrument that decides what the witness compares.

- two equal reads settle and the trace holds both, with markup distinct from text;
- an unsettled dialog answers its last read and the trace says how many reads that took (`attempts=3` → 4);
- three reads whose last two agree settle on the third, which is what proves the trace is not what the rule is
  comparing;
- a matching legend costs **0** evaluates — a green run pays nothing for the instrument;
- a mismatching legend costs exactly 2 (the painted group, the served bundle) and its message carries the read,
  the timeline and the diagnosis verbatim;
- two planted flaws in a copy, `no-record` and `instant-settle`, must not still report three reads (measured: 1
  and 2), which is the non-vacuity pin for the legs above;
- structural pins: three legend assertions, `legendHtml` in both group readers, provenance at all three call sites,
  `legendReads` booked, and a text guard that no `startsWith("Graphic")` or partial match reappears.

## Gates on this tree

`node --check apps/web/e2e/project-website-v26.mjs` clean. `preflight-witness-hooks.mjs
apps/web/e2e/project-website-v26.mjs`: attr names 24/24, attr=value 19/20, command ids 1/1, api routes 3/3 — the
one finding is the pre-existing `STALE: value="admin"`, painted by `src/construction_pm/preview/server.py:988-990`
outside the tool's `apps/web/src` scan root and already recorded by the PUB-001c and PWRC-19 packs; this diff adds
no selector. `line5-closure-census.mjs` GREEN and `LINE5_CENSUS_CONTROL=1` PASS on all 9 planted falsifications.

## What this does not claim

It does not identify the mechanism behind `"Graphic"`; it makes the next artifact state which of three it is. No
booking moves: register row 86 stays at six scenarios (HS-024 — a red artifact books nothing), matrix line 129 keeps
`WIRED_WRITE`, and PUB-001b's owed browser leg stays owed. The witness for this change is the same dispatch on the
landed sha, and the payload it prints is the deliverable.

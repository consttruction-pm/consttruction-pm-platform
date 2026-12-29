# PWRC-23 evidence: the CI witness that found the defect, and the repair it asked for

Booked against the landed sha `0f35b08af1` (the squash of #2903 / D-745). Scenario 08 of
`apps/web/e2e/project-website-v26.mjs` had never executed before this run; see logs/x3-record-census.log
for the census of every witness record already in the tree.

## the run

| field | value |
| --- | --- |
| workflow | `line5-browser-witness.yml` (dispatch-only), event `workflow_dispatch` |
| run | 52523817441 · https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/52523817441 |
| harness | `project-website-v26.mjs` |
| `gitHead` / `testedCodeSha` | `0f35b08af150356fc0e9f8984b06ba84196b2eff` / `0f35b08af150356fc0e9f8984b06ba84196b2eff` |
| verdict | `failed`, 7 passed, 1 failed, ids 01, 02, 03, 04, 05, 06, 07, 08 |
| captured / finished | 2026-12-29T12:50:00.864Z / 2026-12-29T12:50:31.500Z |
| exceptions / consoleErrors / apiFailures | 0 / 0 / 0 |
| artifact | `project-website-v26.mjs-witness-ci-52523817441.zip`, id 18144638571, 1,900,694 B |
| judging | `VERDICT refused red=1 of 1 reports (fixtures_skipped=0)` (logs/witness-run.log) |

## the scenarios, as the artifact records them

| id | status | name | first line of the error |
| --- | --- | --- | --- |
| 01 | pass | Tools ▸ Publish ▸ Project Web Site opens the publisher dialog on p6-project-website.v1 with the Default scheme protected | — |
| 02 | pass | Publish renders a static site that is listed and fetched back from its own route | — |
| 03 | pass | Witness Site Edited | — |
| 04 | pass | Save Scheme adds a named scheme and Delete Scheme removes only that scheme | — |
| 05 | pass | Delete removes only that published site and its files | — |
| 06 | pass | Graphics tab assigns the project's layouts and the site serves their report pages | — |
| 07 | pass | Reports tab assigns the project's reports and the site serves their pages | — |
| 08 | fail | Display Properties edits one scheme element at a time and Save As keeps those lines on that element | `Error: ASSERTION_FAILED: format_color answers "#abcdef", not undefined` |

The trace pins the comparison, not the helper that throws:

```
Error: ASSERTION_FAILED: format_color answers "#abcdef", not undefined
    at assert (file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:104:25)
    at file:///home/runner/work/consttruction-pm-platform/consttruction-pm-platform/apps/web/e2e/project-website-v26.mjs:956:9
...
```


## the fixture, before and after

X1 (`logs/x1-sweep-before.log`, run against the landed blob) printed the contract four ways and
convicted one index:

```
  ELEMENT_STYLE keys            (6): color, formatColor, x, y, font, size
  data-pw-element-field typed   (7): bold, color, font, format_color, size, x, y
  ELEMENT_LINE_ORDER literal    (8): item, color, location, font, size, format_color, bold, italic
  the read-back loop            (6): color, format_color, x, y, font, size
  keys the loop reads but the fixture lacks: format_color
  keys the fixture has that no read-back touches: formatColor
  mismatches (a name the loop can produce is not a key): 1
    harness line 956: ELEMENT_STYLE[field] can be format_color, which ELEMENT_STYLE does not have (keys: color, formatColor, x, y, font, size)
```

The same sweep on the repaired file (`logs/x1-sweep-after.log`) prints:

```
schemeId           .schemeId on lines 512, 714, 715, 717, 717, 721, 1075, 1160   <-> the file also says "scheme_id"
fixture indexes examined: 1
mismatches (a name the loop can produce is not a key): 0
"formatColor" occurrences: 0 at lines
```

The only camel/snake pair left in the file is `schemeId`, a JavaScript local the harness never uses to
index a fixture - `data-pw-field="scheme_id"` is the DOM spelling and the file agrees with it.

X2 (`logs/x2-repair-plan.log`) planned the change against the landed blob and X2 `--apply` wrote it:
the fixture key and its four property reads became `format_color`, and one line was added:

```js
assert(field in ELEMENT_STYLE, `${field} is not a key of this run's ELEMENT_STYLE fixture, so the comparison below could only fail by luck`);
```

## the screenshots the run kept

Only the PNGs are left out of the pack: they are the panel's pixels, and this unit's claim is about a
fixture key. The report itself is committed, as `witness.json`. Census of the extracted artifact:

- `01-publisher-dialog.png` · 284596 B · sha256:321d1f7be13f
- `02-site-published.png` · 276608 B · sha256:8ca6510e517c
- `03-site-edited.png` · 281926 B · sha256:48ee7ea6e949
- `04-scheme-lifecycle.png` · 282231 B · sha256:600b0ed73fa4
- `05-site-deleted.png` · 289700 B · sha256:2bba43f3f3fc
- `06-graphics-tab.png` · 282944 B · sha256:af1e961c6e10
- `07-reports-tab.png` · 236010 B · sha256:fb8a86ddb045
- `witness.json` · 4749 B · sha256:21efe7879c8b — committed here as `witness.json`
- `project-website-v26.mjs.log` · 2302 B · sha256:ea8f84c5b461 — committed under `logs/`
- `preview-server.log` · 15646 B · sha256:de13cc2b5494 — kept out: it carries the preview DSN

## what the run does not prove

Scenario 08 failed at its sixth read-back, so everything after the loop - the sample paint, the
per-item isolation, Save As, the stored scheme bytes, Load - is unexecuted, and 09 and 10 were never
reached. `logs/x3-record-census.log` counts what the tree has ever recorded for this harness:
ids 01-06 in two artifacts. Ledger row 86 therefore keeps its own citation until a green witness
runs on a landed sha, which is the second half of the two-step sequence D-734 set and D-745 followed.

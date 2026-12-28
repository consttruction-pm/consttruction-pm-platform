# PUB-001d — the Display Properties dialog edits one scheme element at a time; PR #2872

Unit branch `line3/pub001d-scheme-elements`, cut from `dfa60977d` (#2871, PWRC-21 / D-734), decision register
**D-735** — the slot D-734's tail held open for this unit. This unit moves product code: the publisher's
per-element settings are built, stored, served, painted and witnessed.

## The authority, quoted

`docs/reference/help/engineering-v26/pages.txt`, G57535-02. Chapter 10 *Customize a Project Website*, printed
pp. 4-5 of 5 (`:22897-22909`):

```
22899  Click the General tab, then click Edit Scheme.
22901  Click a splash screen element to select it, or choose an element from the item selector (see image
       below), then customize it in the fields at the top of the dialog box.
22904  Click a screen element to select it, or choose an element from the item selector (see image below),
       then customize it in the fields at the top of the dialog box.
22906  Click Save As to save the modified scheme. Use the existing scheme name to replace the old scheme
       with the modified one, or give the scheme a new name to save it as a separate project Web site scheme.
```

Chapter 14 prints the panel itself, twice. Splash tab, printed p.167 of 187 (`:36581-36589`), and Main Form
tab, printed p.97 of 187 (`:33040-33049`) — the same eight lines in the same order:

```
36581  Splash tab - Web Site Display Properties dialog box
36582  Item: Select the item you want to customize, or click the item in the sample area.
36583  Color: Specify a color for the selected item.
36584  Location: Specify the location of a graphical element to add to the splash page.
36585  Font: Specify a font for the selected item.
36586  Size: Select a size for the selected item.
36587  Color: Format the selected item.
36588  B: Apply bold formatting to the selected item.
36589  I: Apply italic formatting to the selected item.
```

and the dialog's own entry, printed p.186 of 187 (`:37550-37559`):

```
37550  Web Site Display Properties dialog box
37551  Use the Web Site Display Properties dialog box to customize the appearance of a project Web site.
37553  Scheme: Lists the project Web site schemes you defined.
37557  The Web Site Display Properties dialog box contains two tabs:
37558  •     Splash tab - Web Site Display Properties dialog box
37559  •     Main Form tab - Web Site Display Properties dialog box
```

## What the server publishes as its own inventory

Measured with `scripts/dump-rule.py` (this pack, run from the repo root) against this tree (`ProjectWebsiteService.catalogue("T1")`),
not typed into the client:

```
== catalogue scheme_tabs: [{'value': 'splash', 'label': 'Splash'}, {'value': 'main', 'label': 'Main Form'}]
== catalogue element_limits: {'size_min': 6, 'size_max': 96, 'x_min': -200, 'x_max': 1200, 'y_min': -200, 'y_max': 800}
   element site-name | splash | Web Site Name | ['header.splash h1']
   element splash-text | splash | Splash Text | ['header.splash p.splash-text']
   element description | splash | Web Site Description | ['header.splash p.description']
   element navigation | main | Navigation | ['nav.panes', 'nav.panes a']
   element page-heading | main | Page Heading | ['main h2']
   element table-heading | main | Table Heading | ['main th']
   element body-text | main | Body Text | ['main td']
```

Seven items, three on the splash and four in the page body, each carrying the selector the renderer of this
module actually paints. `navigation` carries two selectors because the pane links hold their own colour in the
base stylesheet: an element that styled only `nav.panes` would be a control that changes nothing an operator
could see.

## The rule as the served page prints it

Same script, a scheme holding two elements, published through `ProjectWebsiteService.publish` and read back out
of the stored site files:

```
== files served: activities.html, activities/A100.html, documents.html, index.html, issues.html,
                 resources.html, roles.html, wbs.html
== site-name rule: header.splash h1{background:#1b3a5c;font-size:28px;font-weight:700}
== page-heading rule: main h2{background:#7a2e12;color:#fff3e0;position:relative;left:12px;top:-4px;
     font-family:Georgia, 'Times New Roman', serif;font-size:16px;font-style:italic}
== untouched item painted? False
== page-heading appears once on activities.html: 1
```

Three things are visible in that output rather than asserted about it. A line left blank is absent from the
declaration list, not defaulted: `site-name` carries no `color:` because only `background` was typed. An item
nobody selected contributes no rule at all, so a scheme nobody customized renders byte-for-byte as it did
before this unit. And the rule is emitted once per page, after the base stylesheet, under its own
`/* scheme-element <id> */` comment (`_scheme_element_rules`, `project_website.py:929-946`), so the page's own
rules stay readable and the witness can find which element produced which declaration.

Location is `position:relative;left/top` — the divergence the panel states in its own note, because Help's
"graphical element to add to the splash page" describes a canvas this renderer does not have. Size is emitted in
`px` (`css()`, `:506-523`); the panel's limits sentence quotes the accepted range without a unit, which is what
Help's own Size line does ("Size: Select a size for the selected item").

## Refusals, with the payload each one answers

```
== size out of range   -> INVALID_WEBSITE_SIZE {'element': 'site-name', 'field': 'size', 'min': 6, 'max': 96}
== x out of range      -> INVALID_WEBSITE_LOCATION {'element': 'site-name', 'field': 'x', 'min': -200, 'max': 1200}
== font not a family   -> INVALID_WEBSITE_FONT {'element': 'site-name', 'field': 'font'}
== unknown field       -> INVALID_WEBSITE_ELEMENT_FIELD {'element': 'site-name', 'fields': ['shade']}
== non-boolean flag    -> INVALID_WEBSITE_ELEMENT_FLAG {'element': 'site-name', 'field': 'bold'}
== unknown element     -> INVALID_WEBSITE_SCHEME_ELEMENT {'element': 'ghost'}
```

Every refusal names the element it came from, because the dialog edits one element at a time and an operator
who is told "size is invalid" while eight lines are on screen has to be told which line. A `elements` value
that is not a mapping is `INVALID_WEBSITE_SCHEME_ELEMENTS` (`:333`, and `:342` for a per-element value that is
not a mapping).

## Storage is one additive TEXT column

Measured with `scripts/dump-store.py` (this pack, run from the repo root) on a live `SqliteProjectWebsiteRegister`:

```
== scheme columns: tenant_id, scheme_id, name, splash_text, accent_color, background_color, font_family,
                   elements_json, is_default, revision, created_at, updated_at, contract_version
== stored column text: {"page-heading": {"bold": null, "color": null, "font": "serif", "format_color":
     "#fff3e0", "italic": null, "size": null, "x": 12, "y": -4}, "site-name": {"bold": true, "color":
     "#1b3a5c", ...}}
== read back: identical to the stored map, ordered by WEBSITE_SCHEME_ELEMENTS rather than by the request
== what step 74 leaves behind ({}): reader={} get_scheme={}
== unreadable json: reader={} get_scheme={}
== unknown element: reader={} get_scheme={}
== element with no field set: reader={} get_scheme={}
== not an object: reader={} get_scheme={}
```

`elements_json TEXT NOT NULL DEFAULT '{}'` (`project_website_persistence.py:111`) is what migration step 74
adds (`migrations.py:2036-2061`, `:2412-2417`), so a database that predates this unit loads its existing
schemes with no element styles, which is what they held then. The reader (`:228-251`) answers `{}` rather than
inventing a style for a row whose JSON has gone unreadable, and drops an element name the inventory does not
know, so a stale map cannot paint a selector the renderer does not have.

## Where the Help is silent, with the inference named (rule 3)

1. **The element list.** Ch. 14 prints the fields and never enumerates the items, so an item is offered only
   when this module's own renderer paints a node for it (`ELEMENT_SELECTORS`, `project_website.py:120-128`).
   The inference is "the dialog can name what the page can show", and the inventory is served from the server
   that renders the page rather than from a list the client keeps.
2. **No font chosen.** "Font: Specify a font for the selected item" (`:36585`) does not say how *no* font is
   expressed, and a `<select>` with no empty option cannot hold it — the first paint answered `sans` for an
   item whose scheme stores nothing, which is a value the operator never chose reported back as one they did.
   `elementFontOptions` prefixes a blank option reading "(the scheme's font)"
   (`workspace-project-website.ts:338-345`). This is the only product change the witness forced.
3. **Two lines, one label.** Help's two `Color:` lines carry the same label (`:36583` "Specify a color for the
   selected item", `:36587` "Format the selected item"), so their identity is their printed order: line one is
   `background`, line two is `color`. Held by
   `test_the_two_colour_lines_mean_background_then_text_in_helps_printed_order`.
4. **A canvas that does not exist.** "Location: Specify the location of a graphical element to add to the
   splash page" (`:36584`) describes placing a graphic; this renderer has no canvas, so an offset moves the
   element's own box. The panel says so in its own divergence note
   (`workspace-project-website.ts:580`) and scenario 08 books it as a divergence rather than passing it off as
   Help's shape.

## Three instrument legs this unit had to repair before it could see its own result

**`waitForNotice` returned a state the page had not finished painting.** The product writes the notice, then
re-reads the register (`workspace-project-website.ts:798-816`), and a refresh keeps the old rows on screen
because the loading paragraph only paints when nothing has ever loaded (`:219-226`). On a fresh database a poll
could therefore answer "Published …" over zero site rows — which is exactly what local run 3 recorded at
scenario 02:

```
[02] Publish renders a static site that is listed and fetched back from its own route
  FAIL 02. Publish renders a static site that is listed and fetched back from its own route
FAILED: Error: ASSERTION_FAILED: published site is not listed: []
```

The helper now returns only a state two reads 250 ms apart agree on — D-732's settle rule for labels, applied
to notices — and a state that never settles is a TIMEOUT, not a quiet pass (`project-website-v26.mjs:375-400`).

**`openPublisher` read a flyout that had already gone.** `Tools ▸ Publish ▸ Project Web Site` is painted by a
submenu that opens on the frame after the trigger expands and disappears again on the next repaint, so one fixed
300 ms sleep was the only thing between the read and an empty one. Four of this unit's seven local runs failed
there (`ASSERTION_FAILED: Tools ▸ Publish ▸ Project Web Site is missing or disabled`). Waiting for the row in a
*separate* read did not fix it either — run 6 passed the wait and the click immediately after it still found
nothing — so the check and the click now live inside one read, under HS-029's rule, with an explicit 15 s
budget and the time spent recorded in scenario 01's details as `menuWaitMs` (`:157-172`).

**The teardown suite's external-handle leg waited a duration instead of the handle.** Re-running the gate
batch on the rebased head is what surfaced it: the five e2e suites came back 60/61 with
`a profile another process is holding open is not reported as removed`
(`apps/web/e2e/witness-teardown.test.mjs:110-162`) red on
`AssertionError: a held profile must not be counted as reclaimed on Windows`, and the same file run alone gave
14/14. The leg spawns a second node process to hold a file inside an aged profile, sleeps a fixed 1 200 ms, and
then expects the claim rename to answer `EPERM`. Polled until the veto first appeared, that child needed
**4 362 ms** to boot and open the file on this host, so the probe ran against an unheld profile, the rename
succeeded, and a teardown that had done nothing wrong was reported as having deleted a live profile. This is the
same class D-734 landed its guard against — a fixed sleep standing where an observable state belongs — so the
child now announces its `openSync` over an IPC channel and the parent waits for that message under an explicit
`HANDLE_BUDGET_MS = 15_000`, with `holder.once("exit")` answering `HOLDER_EXITED_BEFORE_OPEN` and the budget
answering `HOLDER_HANDLE_TIMEOUT` rather than a pass; the elapsed wait prints in the test's own diagnostics
(`handleWaitMs=571` and `723` on the two rounds). `witness-teardown.test.mjs` is not a file this unit otherwise
touches, and `apps/web/package.json` runs each e2e file as its own `node --test` process, which is why CI's
`web` leg never saw the leg red: the failing shape was this batch's five files in one command.

That repair is not what ships. **#2884** took the same race on the same leg as **D-739** while block PM ran and
cured it with a marker file instead of an IPC message: the holder writes `cubi-witness-holder-<name>.ready` after
its `openSync` returns (`apps/web/e2e/witness-teardown.test.mjs:113`), the parent polls that marker under a named
`READY_BUDGET_MS = 20_000` (:132) and refuses with `the holder never reported its open within 20000 ms, so nothing
was holding the profile` (:138) rather than grading a profile nobody held. One leg gets one readiness condition and
main landed first, so the twelfth replay took main's blob whole and this unit's `HANDLE_BUDGET_MS` variant went out
of the branch: `git diff --quiet origin/main HEAD -- apps/web/e2e/witness-teardown.test.mjs` answers rc=0,
`git rev-list --count origin/main..HEAD -- apps/web/e2e/witness-teardown.test.mjs` is 0 where the eleventh head had
`20afa6cfb`, and that commit replays as `4ce1581de` holding 6 paths and 140 insertions instead of 7 and 177. The
`:110-162` above and the `handleWaitMs` figures with it therefore describe the blob the leg was measured against,
which neither tree still has; they stand in this pack as the diagnosis that found the race, beside D-739's
independent measurement of the same window (1,232-1,820 ms cold, 590-1,154 ms warm, 6 of 10 shipped-shape trials
losing the hold), and the shipped e2e figure is block F1's reading of main's file on the twelfth head.

None of the three legs softens an expectation; all three refuse louder than before.

## The seven local runs, and what each one proved

| run | outcome | what it settled |
|---|---|---|
| 1 | FAIL, menu leg | the flyout race is real, not a slow machine |
| 2 | FAIL, `graphics legend is "Graphic", not "Graphics"` | the tree was still pre-D-734: the witness was eating its own `\s` |
| 3 | **scenario 01 PASS**, then FAIL at 02 with `published site is not listed: []` | D-734's fix works in a real browser, and the notice race is a second, separate instrument fault |
| 4, 5 | FAIL, menu leg | a fixed sleep after a separate wait is not a fix |
| 6 | FAIL, menu leg *after* adding `page.waitFor` | wait-then-read is still two reads; the check and the click must be one |
| 7 | `PREVIEW_DID_NOT_START: fetch failed` | the host stopped booting a preview (an unrelated pytest and chromedriver were running); local browser legs are recorded as blocked |

Scenario 01 on the rebased tree is the local green this unit got; the rest of the harness is witnessed by CI,
whose Ubuntu lane is authoritative for row 86. The last CI leg on this line is **run 52058346108**, dispatched
on D-734's landed sha `dfa60977d`: `verdict=RED status=failed scenarios=6 pass=5 fail=1`, scenario 06 red at
`ASSERTION_FAILED: the graphics-free republish served 21 pages` (`project-website-v26.mjs:641`, main numbering),
with `exceptions=[]`, `consoleErrors=[]`, `apiFailures=[]`. Per HS-024 that artifact books nothing. The count it
complains about is the pre-switch-off page count, i.e. the same read-the-old-listing class that run 3 caught
two scenarios earlier on this machine, and it is the subject of the next unit on this line (PWRC-22) rather than
a claim inside this one.

## Gates on this tree

Main took #2873 (`D-736`) while this unit sat open, so the branch was rebased a second time onto `50d8bfb45`; the
one rebase conflict was the two new register headings meeting at D-734's tail, and both are kept in numeric order.
Main then took #2874 (an identity cap note) and #2875, which only books D-736's Landing paragraph, so the
branch was rebased a third time onto `b2b8b11b6` and met no conflict there: #2875 edits the body of D-736 rather
than the heading boundary D-735 sits at. Main then took #2850 (`D-731`, 52 paths), #2876 (HS-031: `D-737`,
the decision-number tool, its python leg and the rule that a number books once) and #2877 (31 lines in the
register, D-737's own Landing paragraph), so the branch was rebased a fourth time onto `322631bf6`, a
fifth onto `396046e31`, a sixth onto `81a830f90` and a seventh onto `a405608dd`, none with a conflict. Main's
two PRs since the sixth base are measured rather than assumed: **#2878** (`a405608dd`, line5 KB-04, 24 paths,
54 of the 65 lines of `key-matrix-overrides.tsv`) and **#2879** (`7604a362d`, the identity KPI denominator, 6
paths), and neither touches this register or the acceptance matrix, which is why that seventh rebase was clean.
The two main took after it do. **#2880** (`7634bb083`, HS-032's line-regime fence: 5 paths, +790/−0, 88 of them
this register as `D-738`) took the branch an eighth time onto that base as `009d44e12`, **#2783**
(`af6b05089`, line 2 ACT-015, 67 paths, +20,627/−18) a ninth onto `af6b05089` as `9d2648d22`, and **#2881**
(`f8b044d77`, `D-738`'s Landing paragraph: 2 paths, +33/−2, 30 of them this register and the other three the two
docstring cites corrected inside `tests/test_line_regime_needles_v26.py`) a tenth onto that base as `5f859017d`.
#2880 files its row below D-735, #2783 rewrites requirement line 56 of the acceptance matrix and inserts a
section 2.1 row below this unit's, leaving this row at matrix line 141 while touching the register not at all,
and #2881 writes inside `D-738`, whose heading sits below this row, so this row stays at register `:3156`.
Blocks S6 and S7 measure what that moved rather than arguing it - the ninth and tenth heads move the same 67
paths with an empty symmetric difference and four of them carrying a different blob between them (this register,
the matrix, this file and `logs/gates-rebase8.log`), three of the four being this pack's own restatement commit
and the register being the one path #2881 rewrote - which is what lets the legs that read no document carry from
`009d44e12` to the head that lands. Every figure below comes from `logs/gates-rebase8.log` unless an earlier head
is named, and every leg that reads this register, that matrix or that fence test is re-measured on this settled
text in block G11, with the census run again in a checkout pinned to the landing base in block D11, the fence
re-audited in blocks S8 and S8b and the provenance control re-pinned in block R9b; block G10 ran the same legs on
this head a quarter of an hour earlier and is kept as a green reading rather than a booking, because this pack's
prose was still moving under it while it read, block G12 ran the same legs again on the committed text at
`head b11aa0048` with nothing dirty in the worktree and read the tallies booked here, and block G13 read them a third
time on the commit that carries G12's prose (`head 2af7e0678`, `docgate_exit=0` on 45 passed in 320.55 s, the
coverage check 5 passed in 27.72 s and the decision-number pytest 8 passed in 30.12 s) with the same result; main
took #2883 as `1b8ba9c89` while that leg ran and the branch went an eleventh time onto it as `6e5a282b8`, which
block S9 measures at 19 replayed commits with 0 of the 67 paths carrying a different blob and 0 of main's 9 paths
inside this branch's set, so the legs that read this branch's own blobs carry across the base change while the
legs whose scope is the whole repository re-ran on the merged tree in block PM; main then took **#2884** as
`998a6efe1` while PM ran, and this time the two histories collide — 1 of main's 6 moved paths is this register,
which grew 3,527 → 3,652 lines, and #2884 also rewrote the teardown leg this pack repaired a different way — so the
twelfth replay as `e674afa9c` is the first of the twelve that stopped on a conflict and the first that gave a path
up: block S10 measures it at 20 replayed commits, the branch set going 67 → 66 paths, one blob differing against the
eleventh head (this register) and this unit's row still at register line 3,156, and block F1 re-measures on that
head every booked leg whose input moved rather than carrying it, and block F2 read the doc gates and the
doc-reading tallies again on the committed text at `head e5220639c` with nothing dirty in the worktree - `docgate_exit=0`
on 45 passed in 157.88 s, the coverage check 5 passed in 10.11 s, the decision-number pytest 8 passed in 6.63 s and
the heading census still 69 distinct with a maximum of D-739 - while block F2c corrects the one figure that batch
printed wrong (its commit-count leg counted the tokens of `git rev-list --count` instead of reading 0, and the
correction is measured in the log against block S10's rc=0); **#2885** then moved this register a thirteenth time
before the row could land, and block S11 measures that replay as 24 commits with no conflict stop, this branch's set
steady at 66 paths, 1 of them carrying a different blob because both sides write this register, the matrix, the fence
test and the decision-number tool byte-identical across the two bases, and `apps/web/e2e/witness-teardown.test.mjs`
still main's blob at rc=0 with 0 commits touching it - so block F4 re-ran only the legs that read a document, at
`docgate_exit=0` on 45 passed in 149.06 s, the coverage check 5 passed in 20.31 s and the decision-number pytest 8
passed in 7.15 s, with the census, run claims, citation coverage and the fence audit's report contract identical to
block F1's and the heading census still 69 headings and 69 distinct; the e2e suites, the harness, the `node --check`
files and the provenance control carry from F1 because #2885 touched none of the files they read, which is a
difference from the twelfth replay that the log prints rather than the prose asserting. **#2886** and **#2889** then
moved main a fourteenth time and that replay stopped sixteen times, all sixteen in the acceptance matrix's section 2.1
row; block S12 measures it - 25 commits, 16 `rebase (continue)` and 9 picks, head `2831b430d`, 26 paths moved between
the bases with 0 under `apps/` or `src/`, the branch set steady at 66 paths with 3 blobs differing - and corrects the
selector the two earlier stop counts used, because `git reflog show --format=%gS` expands as the literal `%gS` on this
git and can only print 0, while the working `%gs` gives 16 stops here, 0 on the thirteenth and 1 on the twelfth. Block
F5 re-runs what those PRs moved: doc gates 45 passed in 287.33 s, coverage check 5 passed in 13.47 s, decision-number
pytest 11 passed in 9.21 s, the tool at 70 headings / 70 distinct / max D-740 with its four plants biting, the census,
run claims and citation coverage unchanged apart from the row count the register grew, the fence audit's report contract
identical at 1046 files and 1 finding, and the key-matrix file green at 25 passed in 265.35 s with its provenance leg
exiting 0 on a checkout pinned to `ef4d11c9b` and on this head alike - the state block F5d ends on the sixteenth head, where that file reads 2 failed and 29 passed in 266.53 s and the same `--verify` exits 1 on `PROVENANCE_UNREACHABLE_COMMIT`, which block S15 pins to #2891's regenerated carry rather than to this pack. Block F5b re-runs the fence audit under the
exception contract its own usage line states and books block F5's rc=2 as a script error, and block S12b re-reads the
two landing-tense conditions the register row states - the `D-735` mention census on main and the section 2.1 row count -
on the new base rather than carrying them. The e2e suites, the harness, the `node --check` files and the product pytest
carry from F1 on the printed reason that neither PR touched a file under `apps/` or `src/`. **#2890** then filed
`D-740`'s landing paragraph - 1 path, this register, 38 lines below that row's own heading - and the branch went a
fifteenth time onto `843c636be` as `9c8567ef5`, which block S13 measures as 26 commits with 0 `rebase (continue)`
entries, the set steady at 66 paths and 1 blob differing. That replay is the diffstat's: with the head on
`ef4d11c9b` and main on `843c636be`, `git diff origin/main HEAD` counted #2890's 38 lines as this pack's deletions, so
the number the settle was about to book read -126 where the replayed head reads -88, and the base and the tip are one
object again. Block F5c re-runs the legs that read this register on the head that lands: doc gates 45 passed in 570.06 s
(0:09:30), the coverage-matrix check 5 passed in 22.18 s, the decision-number pytest 11 passed in 18.90 s,
`register-decision-numbers.mjs --check` rc=0 at 70 row headings / 70 distinct / max D-740 / 0 duplicated / 0 malformed
with `--control` biting on all four plants, `line5-closure-census.mjs` rc=0, `register-run-claims.mjs --check` rc=0 at
141 rows / 158 citations / 136 distinct runs / 0 cited runs absent, `src-citation-coverage.mjs` GREEN at 38 carriers /
153 cites / 57 unanchored against the pinned 57, `lf-needle-audit.py` rc=0 in both contracts at 1046 files with the one
bare-LF-split finding present in the report and suppressed under `--check --except`, and
`key-matrix-drift-provenance.mjs --verify` rc=0 at 64 drifted cells across 15 rows carried and 0 refreshed with the four
named commits reachable. Block S13's own prints carried the rest for exactly one head: one path moved between the bases, one blob moved between the fourteenth and fifteenth heads, and the fence test (`c92c4aa5d`), the carry TSV (`f96dfb29c`) and the provenance tool (`826c37c87`) were each one object on both sides, which is why the harness, the e2e suites and the `node --check` legs still carry from F5 on that measurement while the key-matrix suite no longer can. **#2891** rewrote that carry TSV to `b0e1430d0`, its test to `3b0912c2a` and its builder to `01a8c534d` and **#2892** filed 117 lines of this register below `D-740`, so the pack went a sixteenth time onto `fe23e4fff` as `fd9055433` - block S14 measuring 27 `rebase (pick)` entries with 0 `rebase (continue)`, the set steady at 66 paths with 2 blobs differing and the matrix one object across the bases - and block F5d re-measured the document-reading legs there, where `tests/test_key_matrix_check.py` reads 2 failed and 29 passed in 266.53 s with both red legs in the provenance class and `key-matrix-drift-provenance.mjs --verify` exits 1 on `PROVENANCE_UNREACHABLE_COMMIT` for `8f8e0f22b`. Block S15 attributes it instead of inheriting it in silence: none of the six files those legs read is among this branch's 66 paths and each carries main's blob on this head, and a detached worktree pinned to `fe23e4fff` - a tree this pack ships nothing to - prints the same refusal over the same 64 drifted cells across 15 rows and the same two legs red at 2 failed and 29 passed in 340.85 s, with `8f8e0f22b` in this object store as a commit unreachable from HEAD, from `origin/main` and from the fifteenth head alike. #2892's four paths leave the carry file alone, so the red is #2891's squash naming a commit its own merge discarded; this pack books that as the state it lands onto and repairs nothing in it. No batch ran on `322631bf6`
because #2876 landed before it
started,
`logs/gates-rebase3.log` holds the batch on `b2b8b11b6` and `logs/gates-rebase2.log` carries it on
`50d8bfb45` in two passes, the first
of which printed nothing for the python legs because it invoked `python`, which this host's Git Bash PATH
does not carry, and the re-pass of which used `py -3`; that is recorded rather than quietly corrected.

`node --test apps/web/e2e/harness-selectors.test.mjs` 71 tests / 71 pass / 0 fail — widened legs, not new
ones: the collapse census inside them is 13 now and the fake host paints the panel. `node --check` clean
on harness, guard, the teardown leg as it ships and pre-flight, all four at rc=0 again in block F1 on the twelfth
head. `npx tsx --test src/workspace-project-website.test.ts
src/project-website-api.test.ts`, run from `apps/web/` where those two files live, 64 / 64. The other five e2e node
suites 61 / 61, twice: in one `node --test` process, and one process per file as `apps/web/package.json` chains them
(18 + 12 + 3 + 14 + 14), which are blocks A2 and A3 on the eighth head and where the single-process run records
the repaired wait as `handleWaitMs=862 budgetMs=15000` — after the handle-wait leg was repaired; before that repair the batch re-run on the first
rebased head measured 60 / 61, and the earlier 61 / 61 on the pre-rebase head is now read as that same leg having won
its race rather than as evidence. Both of those greens were read from this unit's variant of the teardown file, which
#2884 did not ship; block F1 reads the same two shapes on main's file on the twelfth head at 61 tests / 61 pass /
0 fail in one `node --test` process and 18, 12, 3, 14 and 14 one process per file with every file at rc=0, so the
tally this pack books is unchanged and the instrument underneath it is main's. `witness-teardown.test.mjs` also sweeps the profile families in `%TEMP%`, so two
copies at once produce a false "counted a name it could not classify", which is why this batch runs sequentially. The
eight project-website pytest suites: 146 passed in 27.73 s on the eighth head (block F), 43 of them the new
`tests/test_pub001d_scheme_elements.py`; the migration trio this unit's step touches gives 21 passed, 3 skipped
in 9.50 s (block B3). `preflight-witness-hooks.mjs`: GREEN on this harness at 33/33
names, 27/27 pairs, 1/1 commands, 3/3 routes, `HOOK_CONTROL=1` ok after the checker learned the preview
server's own markup (12 references resolved across four harnesses, measured old-checker vs new on the
same tree). `line5-closure-census.mjs`: GREEN exit 0 at `register=141 rows, line-5 verified=51
partial=1 zero-scenario=0`, and `LINE5_CENSUS_CONTROL=1` prints `CONTROL PASS: all 9 planted
falsifications were refused` (block D); the keyboard ledger it reads is 136 rows at 91 VERIFIED / 21 BLOCKED / 24
DOCUMENTED DIVERGENCE here against 98/10/28 on the sixth head, which is the base's own re-stage moving under
#2878 rather than anything this unit changed — block D11 runs the census in a checkout pinned to
`f8b044d77`, proves that checkout carries none of this branch, and prints the identical four tallies on both sides.
`register-run-claims.mjs --check`: 141
rows / 155 citations / 135 distinct runs / 14 claims / 0 rows refusing / 0 unresolvable, with 24 non-CI evidence
rows and phrase-only 21 against the baseline of 21 (block G11; block E on the eighth head read 154 / 134 / 25
non-CI / phrase-only 22 against 22, and that one each way is #2783's re-pin of the suite register and of
`register-run-claims.json` rather than anything this pack wrote), and
`src-citation-coverage.mjs`: GREEN at 153 cites / 96 anchored / 57 unanchored, pinned set unmoved, 0 broken
(identical in blocks E, G10 and G11).
`tests/test_pwrc20_legend_trace.py` 9 passed in 20.32 s (block H); the five doc-gate files 45 passed in 488.66 s
at `docgate_exit=0` on the eighth head (block G, whose ram line the log prints beside it), re-passed on the ninth
head in block G8 and on this settled text in block G11 at 45 passed in 186.85 s, and on the twelfth head in
block F1 at 45 passed in 251.39 s with the coverage-matrix check 5 passed in 10.45 s and the decision-number pytest
8 passed in 10.58 s; the
same five files on the sixth head measured 45 passed in 427.14 s, 45 again in 577.62 s behind a busy host and
45 in 240.92 s on their settled text, every one at exit 0, so the tally is the measurement and the spread is
the host; the census/boot/report-contract trio 45 passed in 6.75 s (block I, run again in G11 at 45 passed in
13.27 s because #2783 adds nine lines to the boot-contract file this row rides);
`tests/test_key_matrix_check.py` alone 1 failed, 23 passed in 97.71 s with the red assertion named as
`test_the_provenance_tool_verifies_the_committed_carry_file` (block I2, the same 1 failed and 23 passed re-timed at
68.08 s in block G11), and that one failure is the base's rather than this unit's — #2886 has since taken it out of
the base, and block F5 reads that file at 25 passed in 265.35 s with no red leg on the fourteenth head, which block F5c carries to the fifteenth on one differing blob and block F5d takes back to 2 failed and 29 passed in 266.53 s on the sixteenth for #2891's carry file rather than this pack's: the same
`--verify` run in a checkout pinned to `f8b044d77` with none of this branch prints the identical (block R9b
re-pins that control onto the base the tenth replay landed onto, on a checkout this pack proves to sit on
`f8b044d77`
with nothing dirty in it — where block R8 had pinned `7634bb083`, main at the eighth rebase, and block R9 named a
worktree this host does not have, leaving rc=128 greps and a missing-module node run in the log as a broken leg —
proves the ancestry in the direction that matters, `merge-base --is-ancestor 5f859017d HEAD` answering rc=1 with
`f8b044d77` as the merge-base, finds `normalize_scheme_elements`,
`project-website-scheme-elements` and `ELEMENT_FIELDS` absent there with each `git grep -c` answering rc=1, and
takes both exits from `node` and prints both sides: `control_verify_exit=1`, `head_verify_exit=1`, `drift
identical on control and head: True` — and block F1 re-pins that same control onto `998a6efe1`, the base the
twelfth replay lands onto, on a checkout the log prints clean at that sha, reading `control_verify_exit=1`,
`head_verify_exit=1` and `drift identical on control and head: True` over 64 drifted cells across 15 rows on both
sides there too, which is the base's red re-pinned rather than inherited; block F5 runs the same control on `ef4d11c9b` after #2886
rewrote the tool and reads `control_verify_exit=0` and `head_verify_exit=0` with `PROVENANCE VERIFIED` over the same 64
drifted cells across 15 rows on both sides, so the rc=1 readings above are what the older bases showed rather than what
the landing base shows; block R asked the ancestry backwards and read `git grep`'s exit off `head`,
and the seventh head's block I2 read the `tail`'s, and the log says so) `PROVENANCE_DRIFT ... line 2` and prints
`carried prose comes from 4 commits` — `b45b2a3a5`, `e053b6c70`, `322631bf6` (#2850) and
`a405608dd` (#2878) — where the sixth head named one, on a row that sits at line 2 here and read line 64
there because the history moved and the carry file's 65 content lines did not: ENG-KEY-K013 runs 2-7 and
ENG-KEY-K134 64-65 on each base, and the tool's `tracked 66` counts the empty entry after the file's final CRLF.
#2850 moved 44 lines of each
keyboard-matrix file without re-emitting `key-matrix-overrides.tsv`, and #2878 re-emitted 54 of that file's 65
lines and left the class standing one row over; CI cannot see the class because the checkout is shallow and
the leg skips on that - and that half is #2891's own KB-04b booking rather than an unwritten gate: the two
missing `--verify` steps and the `fetch-depth: 0` they need are tracked beside the tool as
`line5-key-matrix-repro.pending-2026-12-28.patch` (blob `316043bc79ee`, 3,525 bytes in the object store, 3,584
here because its 59 lines materialise CRLF), which block F5h prints `git apply --check` clean against the
committed workflow and which this host cannot push because its credential carries no `workflow` scope. #2876's `tests/test_register_decision_numbers.py` gives 8 passed in 11.80 s (block L,
re-timed at 8 passed in 8.23 s in block S8 because its `test_the_gate_passes_the_register_as_landed` leg reads
this register at `:27`)
and its tool reads 68 headings / 68 distinct / max D-738 / 0 duplicated / 0 malformed with all four control plants
biting (block M on the eighth head, whose register blob block S6 proves byte-identical to the ninth's, and block
G11 on the settled text); #2884's D-739 row is the one figure in this pack a base change was always going to move,
and block F1 reads the same tool on the twelfth head at 69 headings / 69 distinct / max D-739 / 0 duplicated /
0 malformed, which is the census the booking above quotes from there on, and block F5 reads it on the fourteenth head at 70
headings / 70 distinct / max D-740 / 0 duplicated / 0 malformed with the same four plants biting, its pytest leg re-timed
at 11 passed in 9.21 s because #2889 grew that test file rather than this pack doing so. The fence #2880
ships scores this pack's own instruments: `tests/test_line_regime_needles_v26.py` alone 12 passed in 159.44 s and
`lf-needle-audit.py` audits 1046 test files - 31 added and 30 edited by this branch among them, against an
exceptions file that names one entry - for that single finding, `tests/test_project_website_reports_v26.py:880`,
which main already carries and which this branch touches only to move the applied-step tail from 73 to 74
(block S, re-run in blocks S8 and S8b because #2881 rewrote three lines of that test file; S8b is the leg that
names which contract produced which exit, the report run block S used at rc=0 on 1 finding, `--check` against
main's exceptions file at rc=0 on 0 findings beside its `before exceptions: 1 findings, 1 suppressed` line, and
bare `--check` at rc=1, which is the flag block S8's own audit line passed). A tail-pin
sweep on this head finds no assertion left
behind by step 74: the one file a crude `grep` flags, `tests/integration/test_postgres_mcp_project_selection_live.py`,
pins step 73 by position, since `_STEP_VERSION = 73` at `:45` is indexed as `_STEP_VERSION - 1` at `:166`, rather than the tail, which is why its Postgres leg was green on the pushed head.
Block F5f prints the equality this landing is booked on rather than asserting it: `git rev-parse HEAD^{tree}`
and `git merge-tree --write-tree origin/main HEAD` return `1d510568069699f2f5ca971e86d9f65e1815725d` for the same head
`15d753520`, and `git merge-base --is-ancestor origin/main HEAD` returns 0 because `merge-base(origin/main, HEAD)` is
main's tip `fe23e4fff` - so the squash has no third tree to produce, and the read-back after the merge checks the 66
blobs against whatever commit the squash produces rather than trusting a verdict line - which is why block F5g
re-takes the two prints on `c923a875c`, the head its own batch ran on, and the read-back names the landed tree. Main then moved three times inside this settle - **#2893** (`cdd1f4806`) landed while block F5h ran, **#2887** (`a6bc9a525`, 58 paths) while block F5i ran and **#2895** (`f42ec8ede`, 11 identity paths) while block F5j ran - which is why those three blocks print `equal=False` with `--is-ancestor` rc=1 for their own heads rather than the equality above. Blocks S16, F5j and F5k book the seventeenth, eighteenth and nineteenth replays at 33, 34 and 35 `rebase (pick)` entries with 0 `rebase (continue)` and 0 conflict-bearing subjects, this branch's set steady at 66 paths, main's `D-741` row byte-identical across all three at 14,712 characters, and the single overlapping path `tests/test_ai_action_decision_tools.py` rebuilt on main's copy with this branch's step-74 tail on top. The read-back is no longer only a blob comparison: `refs/pull/2872/merge` is fetched and its tree printed before the squash button, and main's `pr-merge-ref-drift.mjs --check` is run against the landed commit after it, with the cut point rather than the declared PR base, because D-741 measures that the merge ref prints nothing once the squash is in. Every changed file is CRLF-clean: the bare-LF census over the 66 files in `git diff --name-only f42ec8ede`
returns 66 ok, 0 bare, on the head that lands with this pack staged, against `origin/main` `f42ec8ede`,
+5,916/−88. The five doc-gate files and every node audit are re-passed on this text in block G11, where
`tests/test_help_coverage_matrix_check.py` measures 5 passed again in 10.59 s against the 5 passed in 17.28 s
that the eighth head's own leg recorded (block N), because this booking
touches a register row the coverage matrix reads. Browser legs are recorded as blocked on this host
and none of them is booked: CI run 52058346108 is D-734's and is red at scenario 06, and HS-024 holds a
red or unrun artifact out of ledger row 86.

## The CI leg this unit's pushed head produced, and what it caught

`gh run list --branch line3/pub001d-scheme-elements` on head `fa286ceb9`: web CI, PostgreSQL integration and
client typecheck succeeded; **run 52067609577** (ConstructionPM CI) failed with the same three assertions in
each of its python lanes — 3.11, 3.12, 3.13, `3 failed, 13050 passed, 32 skipped` in all three. The failures
are `test_a_deployment_without_the_register_starts_answering_a_summarize_run`,
`test_a_deployment_without_the_baseline_register_starts_answering_a_baseline_run` and
`test_a_production_shaped_database_starts_answering_session_reads`, each an `AssertionError` comparing a
pinned ordered applied-step list to what the migration chain now reaches.

The cause is this unit's migration step 74: the three files carry an ordered list of applied-step *names*
beside a list of *versions*, and the branch had added `74` without `project-website-scheme-elements`, so the
assertion came back as a name mismatch rather than a length one. Naming the step in each tail (`356f3139f`)
gives 21 passed / 3 skipped locally. The raw excerpt is `logs/ci-52067609577-python-legs.txt`. Nothing here
softens the standing rule: this is a repaired instrument assertion, not a booked browser leg — CI's last
witness on the line is still D-734's run 52058346108, red at scenario 06, and ledger row 86 stays unbooked
until a witness runs on this unit's landed sha.

## What else is in this pack

`scripts/dump-rule.py` and `scripts/dump-store.py` produced the two measured blocks above and run from the repo
root (`py scripts/dump-rule.py`); they import this tree, so they need the checkout they ship in rather than an
installed package. Both were re-run on the second rebase head and reproduce the blocks byte for byte — the raw
output is `logs/dump-rerun-rebase2.txt`. `logs/` carries the raw tool output behind the gate numbers: `gates-run.log` (the first sequential
batch: both node suites, the tsx legs, the four pre-flight profiles, the census and its control,
`register-run-claims.mjs --check`, the website and doc-gate pytest tallies), `gates-rebase.log` (the same batch
re-run on the rebased head, which is where the handle-wait leg was caught at 60/61 and where every other figure
above was re-measured), `gates-rebase2.log` (the same batch a third time on the second rebase head `50d8bfb45`,
where the second-rebase figures were re-measured), `gates-rebase3.log` (the same batch again on the third rebase
head `5e49d44c9`, which is where every figure in the section above was taken, along with the diffstat and the
bare-LF census with this pack staged and the tail-pin and register-structure sweeps), `gates-rebase5.log` (the
clean rebuild on the fifth and sixth rebase heads: the node suites, the website and migration legs, the
decision-number tool and its python leg that arrived with #2876, the census and its control at full output,
the provenance control run against a checkout pinned to `81a830f90`, the tail-pin sweep, the diffstat and the
bare-LF census with this pack staged, and the doc gates and node audits re-passed on the settled text),
`gates-rebase7.log` (the same batch on the seventh head `47fda0b6e` on base `a405608dd`: every node and
pytest leg re-measured on that head rather than carried, the census, run claims and citation coverage at full
output, the provenance control re-pinned to the new base in block R7b with the two earlier control lines'
defects named, the census run again on a checkout pinned to `a405608dd` to show the keyboard split is the
base's in block D3, the tail-pin sweep, the diffstat and the bare-LF census with this pack staged, and the doc
gates and node audits re-passed on the settled text in block G4, with blocks G2 and G3 kept as that same batch
run on two earlier drafts of the paragraph that books it), `gates-rebase8.log` (the batch on the eighth head
`009d44e12` on base `7634bb083` and what the ninth rebase moved: blocks A1/A2/A3 the node suites with the handle
wait recorded, B the tsx legs and B2 the `node --check` set, B3 the migration trio, F the website suites, H
pwrc20, L the decision-number leg, I the quartet and I2 the key-matrix leg with its red assertion named, S the
line-regime fence and its 1046-file audit, R8 the provenance control re-pinned to `7634bb083` with both exits
taken from `node`, C the pre-flight and its hook control, D the census and its nine-plant control, D8 the census
again in a checkout pinned to the base, E the run claims and citation coverage, M the decision-number tool and
its four plants, K the tail-pin sweep, N the coverage-matrix check, G the doc gates, P2 the section 2.1 row count,
S6 the path-set, blob and tree comparison between the eighth and ninth heads and S7 the same between the ninth and
tenth, G10 and D10 a first settled-text batch that read this register while its prose was still moving under it
and is therefore kept as a green reading rather than a booking, and G11, D11, S8, S8b and R9b the batch, the census
control on the landing base, the fence re-audit under three contracts and the provenance control on a proved
checkout that this pack books - R9 staying in the log as the leg whose control worktree was not on this host -
G12 and G13 the confirmation batches that re-ran the doc gates and every doc-reading tally on the two
committed heads, S9 the eleventh replay and its merge-tree identity, S9v the one path that separates the tree that
lands from the preview merge, PM the repo-wide legs re-run on that merged tree, S10 the twelfth replay, the path it
gave up and the register it merged, F1 the batch that re-measured every booked leg whose input #2884 moved on that
head, in both e2e shapes and against a provenance control at main's own tip, and F2 the confirmation batch that
re-read the doc tallies on the committed text, S11 the thirteenth replay onto `371ce8b8d` (#2885, 45 lines of this
register and no other file) with the one blob it left differing and the single cite it pushed down, and F4 the legs
that read a document re-run on that head with the reason the rest carry printed beside them,
S12 the fourteenth replay onto `ef4d11c9b` with the 16 stops that landed in this pack's own matrix row, the path sets it
compared and the reflog selector it corrects, F5 the legs whose inputs #2886 and #2889 rewrote, re-run on that head
including the provenance tool against a control pinned to the new base, F5b the fence audit run under its three real
contracts beside the usage error it replaces, and S12b the two landing-tense conditions this pack's row states re-read on
the new base rather than carried, S13 the fifteenth replay onto `843c636be` with the one path #2890 moved, the blob that
differed and the diffstat that move made untrue, and F5c the legs that read this register re-run on the head that lands, S14 the sixteenth replay onto `fe23e4fff` with the two PRs that made F5's key-matrix figures uncarriable, the blob table that says which legs cannot carry and the three diffstat readings that settled which base this pack books, F5d the whole document-reading battery re-run on that head including the leg whose sign changes there, and S15 the pinned-checkout and blob-identity runs that name whose red it is, F5e the same document-reading set re-read on the committed settled text with the two prints this round's prose cites - that both provenance leg names were already on `843c636be`, so neither red is an assertion #2891 added, and that #2892's new `tests/test_pr_merge_ref_drift.py` is the only test-tree addition between the bases - and F5f the doc gates re-read after the row is corrected to say which half of the fifteenth head's carry fell -
with its audit leg mis-invoked through `node` and re-read correctly in F5g, which also prints why neither provenance leg
reaches CI on this PR and what the tree equality says about a squash of this head - and F5g that correction block itself,
with F5h the identity of that tracked CI patch and the `git apply --check` rc printed on the head that carries
these bookings, S16 and F5i the seventeenth replay onto `cdd1f4806` with the legs re-read on it and the two
prints that block made wrongly (its `[]` register-heading line and its `62 paths for #2893` label, which counts
two landings), F5j the eighteenth replay onto `a6bc9a525` at 34 picks with 0 `rebase (continue)` plus the
four-way blob triple of the one path both sides moved - and the three lines of that block that are kept as
mis-invoked rather than quoted: its head line pairs a 22:34 snapshot of `origin/main` with a `merge-tree` call
made an hour later against `f42ec8ede`, and its `123 paths` / `57` / `58 inside` lines diff the seventeenth
head against main instead of main against the head, and F5k the nineteenth replay onto `f42ec8ede` with the
path-set leg re-taken four ways, the blob identities that license carrying the non-doc legs, and the five doc
gates and `--verify` re-read on the settled head,
with Z0/Z0b the
diffstat and the tree-hash argument that the rebase moved no content and Z1 the diffstat this pack books once the
prose settles; blocks G2 and G3 of `gates-rebase7.log` have no counterpart here because G11 is the settled-text
leg for this batch),
`doc-gates-final.log` (the five
doc-gate files plus `register-run-claims.mjs --check` and `src-citation-coverage.mjs` re-run after the handle
handshake and the prose edits: 45 passed, 14 claims / 0 rows refusing, 0 broken cites), `teardown-cishape.log` (the six e2e guard files, one `node --test` per file as
`apps/web/package.json` runs them, on the repaired leg), `node-hs2.log` (the 71 harness
guard legs), `tsx-unit.log`, `ci-52067609577-python-legs.txt` (the CI excerpt above), and
`preflight-old-checker-pairs.txt` / `preflight-new-checker-pairs.txt` with `preflight-old-vs-new.md` beside
them for the checker repair. Two files record instrument collisions rather than product results and are kept
because they are why the batch runs sequentially: `teardown-unit.log` is `witness-teardown.test.mjs` failing
its temp-root census while a second copy of the suite was in flight, and `teardown-main.log` is the same file
green on `origin/main` on this host with nothing else running.

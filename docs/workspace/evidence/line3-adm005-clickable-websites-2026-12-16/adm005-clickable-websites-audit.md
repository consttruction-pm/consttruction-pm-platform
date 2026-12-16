# ADM-005 — Define Clickable Websites (Admin Preferences > Exception Site List)

Matrix row 130, line 3, unit branch `feat/line3-adm005-clickable-websites`, branched from landed main
`2491fb788` (the commit after TOOLS-003's own landing `8029bf5d5` plus its docs record `#2488`).

Authority: *P6 Professional Help* G57535-02, two printed pages of one capability —

* Ch. 12 "Defining Administrative Preferences (P6 Professional Only)", section **Define Clickable
  Websites**, corpus **24734-24788**, footer `Page 4 of 49` at corpus 24777.
* Ch. 14 dialog-box reference, **Exception Site List tab - Admin Preferences dialog box (P6 Professional
  Only)**, corpus **31243-31297**, footer `Page 62 of 187` at corpus 31273.

Every phrase below was read out of the committed corpus text by
`adm005-help-citations-verify.py`, which splits the corpus on `\n` only — the file holds 815 control breaks
that `str.splitlines()` would count as line ends and every citation would move by hundreds. The run that
covers this whole unit is `adm005-citations-verify-leg3.txt`: `CITATION_VERIFY quotes=31 problems=0
controls_fired=6/6 controls_ok=True`, `verify_exit=0`; the earlier leg-1/2 run is kept beside it as
`adm005-citations-verify.txt` (26 quotes, 4 controls) so the growth of the list is visible. The verifier
caught one wrapped sentence of its own: "You can edit a website in this list by double clicking on it" spans
31251-31252, not 31252 alone. That is the same class of defect the TOOLS-003 citation sweep fixed, found
here before any code was written against it.

## 1. What the two printed pages actually require

Read as one specification, p. 4 gives the procedure and the template rules, p. 62 gives the tab's controls.

| Requirement | Corpus | Words |
| --- | --- | --- |
| The list is defined in Admin Preferences, on a tab named Exception Site List | 24742-24743 | "Choose Admin, Admin Preferences." / "Click the Exception Site List tab." |
| A row is added with Add and typed | 24744 | "Click Add and enter the website." |
| Each row carries a checkbox that decides whether users can use it | 24745, 31250 | "Mark the checkbox next to a website to make it clickable by users." / "Checkbox: Marked websites are launchable by users." |
| The list is sortable, and a row is edited by double-clicking it | 31251-31252 | "Site list: Displays a sortable list of sites you want to allow users to be able to launch. You can edit a website in this list by double clicking on it." |
| Add and Delete are the list's other two controls | 31253-31254 | "Add: Select to add a website to the list." / "Delete: Removes the selected website." |
| A user reaches a site from three record surfaces, by double-clicking and choosing Launch | 24735-24737 | "you can launch from user defined fields (UDFs), projects websites, and Notebook topics, by double clicking on the website and selecting Launch" |
| In an editable text field, right-click offers launch **or copy** | 24738-24739 | "For any text field in edit mode, users can right click on the website, then choose to either launch or copy the site." |
| Paths hold no literal space; `%20` stands for one | 24747-24748 | "Website paths cannot contain spaces. You can include %20 in a path to represent a space." |
| Wildcards are allowed, including whole-scheme entries | 24749-24750 | "Wildcards are allowed. For example, you can add https://* and http://*" |
| A template must begin with one of six schemes | 24752-24753 | "https:// http:// ftps:// ftp:// mailto: telnet://" |
| A plain template covers itself and anything below its path, not another scheme, not another path | 24754-24762 | the `https://www.magnacorp.com/document` example and its two refusals |
| A wildcarded host needs something between the scheme and the host | 24768-24771 | "because the template requires there to be something between https:// and magnacorp.com." |
| A **selected** wildcard beats an **unselected** exact entry that matches it | 24782-24787 | "A selected item with a wildcard in the site allow list overrides an unselected item if it matches the template specified with the wildcard." with the `https://*.magnacorp.com` / `https://apps.magnacorp.com` worked pair |

## 2. Code as found on main (the reason this row must not be re-scored MISSING)

The rule engine exists and is tested. `src/construction_pm/exception_sites.py` (216 lines) holds
`normalize_site_template` (58-77: scheme list, no-space rule, non-empty), `site_template_matches` (80-102:
`*` = `[^/?#]+`, prefix-plus-below semantics, case-insensitive, a url holding a space matches nothing),
`ExceptionSite` (105-113: `template`, `is_launchable`), `parse_exception_sites` (116-151: a row is the pair
or a bare string, and one rule-breaking entry refuses the whole list), `sites_to_json` /
`sites_from_json` (154-185: the stored array, and an unreadable cell meaning "no list"), and
`resolve_site_launchable` (188-204: a matching marked entry makes a site launchable; the wildcard override
falls out of that single rule). Its module docstring already quotes the printed pages.

Persistence and the write path are wired: `administration_persistence.py` stores the column
(`sites_to_json` at 2002 and 3412, read back with `sites_from_json` at 1914 and 3333), and the administrative
options payload carries the field — `project_lifecycle_routes.py:7583` keeps `exception_sites` inside the
`AdministrationPreferences` construction, beside the other Options-tab fields, with the printed rules cited
in the comment at 7576-7582. `tests/test_exception_sites_v26.py` and
`tests/test_admin_general_options_v26.py` cover the schemes, `%20`, both worked examples, the
wildcard-stops-at-`/` decision, marked-only launchability, the override, the round-trip, and a malformed
payload refusing the list.

What does not exist, verified on `2491fb788` rather than assumed:

* **No consumer of the decision.** `grep -rn "resolve_site_launchable" src --include="*.py"` returns two
  lines only — the definition at `exception_sites.py:188` and its own `__all__` entry at `:212` — so the rule
  is never asked about a real record. The tests call it 11 times; the product never does.
* **No client surface at all.** `grep -rn "exception_sites|exceptionSites|Exception Site" apps/web/src
  apps/web/e2e` returns zero hits, and the Admin Preferences dialog in `workspace-administration.ts`, which
  does read and write `/preferences` (GET at 568, PUT at 585, `invalid_document_types` at 450/613), has no
  Exception Site List tab in its `AdminPreferences` shape.
* **No launch or copy gesture over the three record surfaces.** The project-website input exists
  (`main.ts:1296-1303` `website_url`, `dataset.projectWebsite`), so at least one of Help's three surfaces is
  present in this deployment; nothing on it is clickable in Help's sense.

## 3. Scope this unit builds (no reduction from row 130's capability)

Row 130's capability is "Website dictionary and its use from records", and its proof is "A defined website
is stored, listed, and a record referencing it opens the right URL". Stored is done. So the unit is:

1. **Served list, served decision.** A route family under the administration preferences path that reads the
   ordered rows with their revision, writes the tab's rows through the same revision-guarded preferences
   write that already keeps `exception_sites`, and answers `is this url launchable` from
   `resolve_site_launchable` — the product's own rule, so the browser never re-implements matching and
   cannot disagree with the server. Privilege-gated the way the rest of Admin Preferences is.
2. **The tab itself**, with exactly the four printed controls: sortable list, per-row checkbox, Add, Delete,
   plus double-click to edit a row (31251-31252), and the six-scheme / no-space rules surfaced as the reason
   a typed template is refused rather than as a silent rejection.
3. **The gesture**: double-click a website shown from a record to get Launch, and right-click in an editable
   text field to get Launch or Copy, offered only when the served decision says the site is launchable.
   Where a record surface in this deployment has no website field, that is recorded as a divergence with the
   Help line named, not silently dropped.

Decisions to leave to the owner (recorded, not decided here) will be numbered D1.. in §5 once the design is
in place — the first is already visible: Help's list is a *Windows* exception-site list whose launch means
starting the desktop browser, while this deployment is a browser application, so "launch" here means the
product opening the URL, and no process is spawned. That is the same D1 shape TOOLS-003 left open.

## 4. What was built, and the SHA each claim belongs to

Four commits on `feat/line3-adm005-clickable-websites`, all after the TOOLS-003 landing, carried to main as
PR #2489: `6e6e6e06e` (corpus read + this audit) → `79721acd8` (leg 1, server) → `6d1162042` (leg 2, tab) →
`1ff4023b1` (leg 3, gestures) → `2aeeeb041` (this section, the transcripts, and the CI census).
The product side of the unit is 12 files: 7 under `apps/web/src`, 4 under
`src/construction_pm`, and `tests/test_adm005_exception_sites_v26.py`; the rest of the diff is this evidence
directory. `docs/reference/help/engineering-v26/pages.txt` is byte-identical to `2491fb788` —
`git diff --name-only 2491fb788 HEAD -- docs/reference` prints nothing, so the reference corpus was read and
never edited.

### 4.1 Leg 1 — the list is served, and so is the verdict (`79721acd8`)

The rule engine gained a report instead of a second rule: `SiteDecision` and `site_decision()` in
`src/construction_pm/exception_sites.py` return the boolean *and* which template decided it and which marked
template it overrides (`decided_by`, `override_of`). `resolve_site_launchable()` is now that decision's
boolean, so there is still exactly one matching rule in the product and the browser is free of a copy of it.
`AdministrationPreferences.validate()` refuses a template that breaks a printed rule with
`INVALID_ADMIN_SITE_TEMPLATE` before a row is written, and the `_kept` behaviour of the preferences write is
untouched — a save that names only the list leaves every other field alone.

The route family in `src/construction_pm/http/project_lifecycle_routes.py` is
`GET|PUT|PATCH …/preferences/exception-sites` (dispatch at 7666 and 7677) and
`GET|POST …/preferences/exception-sites/launchable` (7705), behind the same
`_require_preferences_privileges` gate the rest of Admin Preferences uses (`administration_api.py:1727`).
The launchable read answers the printed override pair; refusals are named: `MISSING_SITE_LIST` (7690) instead
of clearing the tab, `INVALID_ADMIN_REVISION` (7683) when the body does not carry an integer revision, the
store's own `ADMIN_PREFERENCES_REVISION_CONFLICT` (`administration_persistence.py:1947`) answered as 409 by
`_admin_reply` (7162-7163) with the rows left as they were, and `SITE_URL_LIST_TOO_LONG` (7731) above 200
urls — a request guard, not a printed rule, and the comment at 7728-7730 says so.

The launchable read takes the raw query string and does not percent-decode it. That is a printed-page
consequence, not a shortcut: p. 4's own example address is a `%20` path (24748), and decoding it would hand
the engine a literal space — the one character 24747 says a path cannot hold. A client that must ask about
such a url sends `POST {"urls": [...]}`, where JSON carries the value unchanged.

`tests/test_adm005_exception_sites_v26.py` is the served surface: 20 collected tests over privilege
(viewing stays open, only the box writes), revision conflict, a rule-breaking template refusing the whole
list, a payload that names no list, `%20` launchable against a literal space never, the batch answering one
verdict per url in order, the decision reading the stored list rather than the request, served verdict
equals engine verdict, and a list save leaving every other preferences field alone.

### 4.2 Leg 2 — the Exception Site List tab (`6d1162042`)

`apps/web/src/workspace-administration.ts` (+564) adds the tab to `AdminTab` and renders exactly the four
printed controls: a sortable list (31251), a per-row checkbox (31250), Add (31253), Delete (31254), plus
double-click to edit a row (31251-31252). The tab reads and writes through the existing preferences transport
— `GET`/`PUT /preferences/exception-sites` with `expected_revision` — and a failed read sets `*Error` rather
than blanking the page, the convention the other tabs already follow. The six schemes (24752-24753) and the
no-space rule (24747) appear as the *reason* a typed template is refused, in English and Persian, instead of a
silent rejection. 17 new tests in `workspace-administration.test.ts` cover the read, the write, the revision
refusal, each printed rule, the sort as a view, and double-click edit.

One red came from my own expectation, not from the product: the sorting test assumed the descending order was
the ascending order reversed element-wise, while `exceptionSiteOrder()` sorts on the lowercased template and
keeps the draft index for equal keys. The corrected expectations are the real lexicographic ones —
`[1, 2, 0]` ascending, `[0, 2, 1]` descending — and the test now says which key produced them.
`adm005-leg2-client.txt` is the 151/152 run, `adm005-leg2-client-2.txt` the green 152/152 rerun of the same
file. Nothing in `workspace-administration.ts` was changed to make a test pass.

### 4.3 Leg 3 — Launch on the double-click, Launch or Copy on the right-click (`1ff4023b1`)

`apps/web/src/workspace-website-launch.ts` (511 lines) is the whole gesture and decides nothing about
launchability. The token under the pointer is the whitespace-delimited run — 24747's no-space rule supplies
that boundary, so a `%20` survives the split untouched — and the verdict is asked of the server over leg 1's
batch route, in JSON, for the reason in §4.1. `isSiteShaped()` is shape only; availability always comes from
the served decision. The menu is composed from the verdict: Launch is enabled when the answer says launchable,
disabled with the refusal sentence when it does not, and Copy appears only for a right-click inside a field in
edit mode (24738-24739) and never waits on the verdict, because it moves text rather than opening a site.
`bindWebsiteGestures()` awaits the verdict *before* showing the menu, so the UI never displays availability the
server did not give.

Each refusal is its own code, and each sentence is the corpus's own words: `SITE_NOT_LAUNCHABLE` for a row
whose checkbox is unmarked ("Marked websites are launchable by users", 31250), the uncovered case in p. 4's
words (24745), `SITE_DECISION_MISSING` / `SITE_DECISION_URL_MISMATCH` / `INVALID_SITE_LAUNCHABILITY` when the
answer cannot be read, `SITE_LAUNCH_BLOCKED` / `SITE_LAUNCH_REFUSED` when the browser will not open the tab,
`SITE_CLIPBOARD_UNAVAILABLE` / `SITE_CLIPBOARD_REFUSED` when the clipboard says no. A notice never claims an
action that did not happen; a refused copy prints the address so the user can still use it.

Markers make Help's three surfaces reachable, and one delegated bind on the app root covers all of them:
`data-website-field` on the UDF text inputs (`workspace-activity-details.ts:586`) and the notes textarea
(`workspace-comments.ts:155`) and the project-website input (`main.ts:1310`), `data-website-text` on the
read-only UDF span (`workspace-activity-details.ts:1401`), the notebook note paragraph (`:1126`) and the
comments rail body (`workspace-comments.ts:98`). `main.ts:2284` binds once and
`dataset.websiteGestures` stops a re-render stacking listeners. 27 tests in
`workspace-website-launch.test.ts` — token and shape rules, the batch read with `%20` intact, every menu
composition, both refusal sets in English and Persian, launch and copy against injected effects, the binder's
five branches, the status-line reporter, and a static proof that every surface Help names carries a marker and
that `main.ts` calls `bindWebsiteGestures(` exactly once.

Two defects were fixed at the root rather than tuned away. `siteTokenAt` first stepped back a whole token when
the caret landed on the separating space, which returned the *previous* url — the opposite of what 24747
implies; it now steps back only at the end of the string. And a fixture caret at offset 30 in
"see https://x.example/a%20b here" pointed into the word "here", not the address; the caret moved to 12.

## 5. Decisions and divergences that stay the owner's

**D1 — "Launch" is the product handing the address to the browser.** `window.open(url, "_blank",
"noopener,noreferrer")`, the same call the shell already makes for the Help documentation at `main.ts:3209`.
No process is spawned. Help's page describes a desktop browser; this deployment is a browser application. The
identical decision is open on TOOLS-003's row 113, and this row should move with it.

**D2 — sorting is a view.** Clicking the column header reorders what the admin sees; the save writes draft
order, so a sort cannot silently rewrite the register. 31251 says "sortable", not "the sorted order is the
stored order".

**D3 — Notebook topics are the widest gap, and it is recorded rather than closed.** Both pages name Notebook
topics as one of the three surfaces (24735-24737; Ch. 14's twin at 31245-31247 says "or Notebook topics").
This deployment does not store Notebook entries in its read model — `workspace-activity-details.ts:1568` and
`:1620` tell the user exactly that, in both languages — so the surface the gesture reaches is the browser-local
note body in the Comments rail and the note paragraph in the Details pane. The difference between a stored P6
Notebook topic and these local notes is a divergence of this build, not a claim that Help's sentence is
satisfied. Whether D3 is closed by storing notes server-side is the owner's call.

**D4 — no client-side matching rule.** The browser decides a token's shape; the server decides availability.
The owner's constraint — do not present `resolve_site_launchable` as an existing operational capability until
its contract and its real consumer are defined — is met structurally: leg 1 named the contract
(`SiteDecision`, `decided_by`, `override_of`) and gave it a consumer (the decision route, then the tab and the
gesture), so the capability is *wired*, and §7 keeps it at `WIRED_WRITE` rather than claiming it is verified.

**D5 — Copy does not depend on launchability.** It is offered for any site-shaped token in a field in edit
mode, because copying text opens nothing. Launch always waits for the verdict and fails closed.

**D6 — the `%20` contract is explicit in both directions.** The GET read leaves the value raw; the POST body
is the documented way to ask about an address that holds `%20`. Any consumer that percent-decodes the query
will disagree with the engine, and the route comment says so at the point of the choice.

## 6. Gates, each pinned to the SHA it measured

| SHA | Gate | Transcript | Result |
| --- | --- | --- | --- |
| `79721acd8` | targeted pytest, four-file selection | `adm005-leg1-targeted.txt` | `152 passed in 966.34s (0:16:06)`, `targeted_exit=0` |
| `6d1162042` | `workspace-administration.test.ts` | `adm005-leg2-client.txt` → `adm005-leg2-client-2.txt` | 151 pass / 1 fail, then `tests 152 pass 152 fail 0` |
| `1ff4023b1` | `workspace-website-launch.test.ts` | `adm005-leg3-client-5.txt` | `tests 27 pass 27 fail 0 cancelled 0` |
| `1ff4023b1` | sibling client files (details, comments, rails, toolbar) | `adm005-leg3-siblings.txt` | `tests 186 pass 186 fail 0` |
| `1ff4023b1` | full client suite, 199 test files | `adm005-gate-client-full.txt` | `tsc -p tsconfig.test.json` then `tests 2386 pass 2386 fail 0 skipped 0`, `tests 16 pass 16`, `tests 2 pass 2`, `client_full_exit=0` |
| `1ff4023b1` | Persian leak scan of the leg-3 pair (`adm005-leg3-persian-scan.py`) | `adm005-leg3-persian-scan.txt` | `scan_exit=0 files=2 problems=0` |
| `2aeeeb041` | Help citation verifier, 31 quotes | `adm005-citations-verify-leg3.txt` | `problems=0 controls_fired=6/6 controls_ok=True`, `verify_exit=0` |
| `2aeeeb041` | hosted CI and Preview status read back from the API | `adm005-2aeeeb041-ci.txt` | 8 jobs `steps=0`, `log not found`, census `failure=100` of 100 runs — **BLOCKED**, infrastructure |

Three things about that table are worth stating rather than assuming.

The typecheck is not a separate empty log. The leg-2 and leg-3 `tsc` runs printed nothing and were recorded as
`tsc_exit=0` in the shell, so the durable proof here is `adm005-gate-client-full.txt`: `npm test` begins with
`tsc -p tsconfig.test.json &&`, and the whole command exited 0 — the test tree typechecks on `1ff4023b1`.

Leg 1's python verdict carries to `1ff4023b1` by proof, and the selection is now named.
`git diff --name-only 79721acd8 HEAD` lists only `apps/web/**`, and
`git diff --name-only 79721acd8 HEAD -- 'src/**/*.py' 'tests/*.py' | wc -l` prints `0` — legs 2 and 3 changed
no python file, so the 152-pass run is the same tree's answer and repeating it would buy nothing. Because the
original log did not echo its arguments, the selection was measured instead of remembered: `--collect-only -q`
on `tests/test_adm005_exception_sites_v26.py` (20) + `tests/test_exception_sites_v26.py` (42) +
`tests/test_admin_general_options_v26.py` (88) + `tests/test_admin_preferences_v26.py` (2) reports
**152 tests collected in 29.81s**, so the passing tally belongs to a named set of files.

The legs are not summed. 27 + 186 + 152 are overlapping runs of different scopes; the whole client tree is the
single 2386 + 16 + 2 in the last row, and only those numbers describe `1ff4023b1`.

## 7. What is not green, and the stamp row 130 takes

**BLOCKED, and not covered up by the greens above.** There is no Chromium witness for this head: the
double-click and right-click gestures are proven against a fake DOM and the served route, not against a real
page in a real browser, and the walk needs the owner's click step on a Preview server that this line must not
touch. There is no executed hosted CI either — `adm005-2aeeeb041-ci.txt` records what the API says about the
PR head: eight jobs across the three `pull_request` runs, every one `steps=0` finishing in three seconds,
`gh run view --log-failed` answering "log not found" because no step produced a log, the same census TOOLS-003
took the day before, 100 of the last 100 workflow runs red across 10 branches, and Vercel's own description for
the preview: "Cannot deploy from a private GitHub organization repository on the Hobby plan". That is
organisation capacity and plan state, not a product red, and nothing was changed to dress it up as one. The
full python suite was not run for this unit — the targeted four-file selection plus the zero-python-diff carry
is the measurement made here, and the gap is named as a gap.

Row 130 therefore moves to **`WIRED_WRITE`**: a defined website is stored, listed, edited in the tab the pages
describe, and obeyed by the two gestures over the three record surfaces this deployment serves — with tests —
while "opens the right URL" remains unproven on a browser. Not `VERIFIED`. The reference blob stays untouched,
the dated §2.1 history row says the same thing in one cell, no row is added to the browser-suite register
because no browser walk ran, and this section is the source those rows quote.

## 8. Landing

PR #2489 squashed onto main as `317c83c79`, whose parent is the base `2491fb788`. The proof that a squash makes
unanswerable — "is the gated head an ancestor of main?" — is replaced by the equality that does answer it, in
`adm005-landing-proof.py` (transcript `adm005-landing-proof.txt`, `proof_exit=0`):

- the tree of the gated head `88e6d1fa8`, the tree `git merge-tree --write-tree origin/main HEAD` predicted
  before the merge, and the tree of the landed commit are one object: `33cfeb0b8d9ab3a46c4418de9c4464d5cfa92cad`;
- `git diff --name-only 2491fb788 317c83c79` names exactly the unit's 26 paths, and every one of them carries
  the same blob on both sides — `per_file_blob_identity paths=26 mismatches=0`;
- two controls fire in the same run, because "all identical" is only evidence if the test can see a difference:
  the matrix file's blob moves from `9ccf2c2ce` on the pre-merge main to `c0d5dca8b` on the landed commit, and
  the corpus blob `docs/reference/help/engineering-v26/pages.txt` is `45e98cc37` on both.

Landing changes nothing about §7. Row 130 stays `WIRED_WRITE`; the Chromium walk, the hosted CI leg, the full
python suite, and decisions D1-D6 are exactly as unresolved on `317c83c79` as they were on `88e6d1fa8`.

## 9. The landing record, checked on the committed blob

The matrix edits were applied by a guarded splice, which proves the edit it made. It does not prove the file a
reader of main receives is still a table, so `adm005-matrix-postcommit.py` reads `git show HEAD:` — the
committed object rather than the working copy — and reports `matrix_postcommit problems=0`,
`postcommit_exit=0` (transcript `adm005-matrix-postcommit.txt`):

- the ADM-005 row has 6 cells and the main table header has 6 (`header_cells=6 row130_cells=6`), so neither
  splice opened a cell boundary; the status cell still opens `WIRED_WRITE`, and every `VERIFIED` in the row
  sits inside a negation, which the script treats as a failure if it ever stands alone;
- the history table carries exactly one ADM-005 row of 4 parts, newest first, and the landing SHA appears
  three times: the row's status cell plus the two mentions in the dated sentence that names it and its diff
  range;
- the control fires: appending one pipe to the same row moves the count from 6 to 7, so the equal-count
  verdict is a measurement and not a script that cannot see a broken table.

This section records the shape of the ledger. It walks no browser, runs no suite, and changes no status.


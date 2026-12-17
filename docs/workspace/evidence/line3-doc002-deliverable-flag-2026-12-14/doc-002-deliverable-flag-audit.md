# DOC-002 — Identify a work product or document as a deliverable

Unit: **DOC-002**, matrix row 121 of `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
Branch: `feat/line3-doc002-deliverable`, started from main `25f96e7ee` (RES-007 landed).
Date of this audit: 2026-12-14.

Every figure in §4 and §5 is read out of a transcript in this folder stamped with the commit it
ran on. Help quotations in §1 are grepped from the committed corpus
`docs/reference/help/engineering-v26/` (`outline.json`, 988 bookmarks over 815 PDF pages); the
corpus line, the PDF page and the printed-page footer are recorded together because the footer
counter (`Page 56 of 61`) restarts per chapter and is not the matrix's `printed_page` index.

## 1. What Help actually says

The feature exists three times in the manual — as a procedure, as a field reference (twice, in
two different chapters' field tables), and as a named task in the window's own task list:

| corpus line | PDF page | printed footer | text |
| --- | --- | --- | --- |
| 655 | 15 | `Page xiii of xxiv` | "Identify a work product or document as a deliverable … 56" (contents entry) |
| 1568 | 33 | `Page 4 of 93` | "Work Product or Document Deliverable" (a field-list heading) |
| 10652 | 195 | — | "Work products and documents and deliverables" (ADM feature list) |
| 17291-17293 | 316 | `Page 54 of 61` | "The Work Products and Documents feature enables you to catalog and track all project-related documents and deliverables …" |
| 17308-17309 | 317 | — | "identify project deliverables, documents that will be delivered to the end user or customer at the end of the project." |
| 17347 | 317 | `Page 55 of 61` | "project deliverables. You create document status and document category designations through …" |
| **17396** | **318** | `Page 56 of 61` | **"Identify a work product or document as a deliverable"** (section heading) |
| 17397 | 318 | `Page 56 of 61` | "1. Choose Project, Work Products & Documents, then select the work product or document." |
| 17398 | 318 | `Page 56 of 61` | "2. Display WP & Doc Details, then click the General tab." |
| **17399** | **318** | `Page 56 of 61` | **"3. Mark the Deliverable checkbox."** |
| 25376-25379 | 470 | — | "You can create status types … A document's status helps you determine which documents are approved work products and documents, standards, and deliverables …" |
| **40725-40726** | **769** | `Page 33 of 79` | **"Deliverable: Mark this checkbox to indicate that the work product or document is a project deliverable."** (General tab — Work Product and Document Details) |
| **42837-42838** | **810** | `Page 74 of 79` | the same field reference repeated in the second field table |
| 43066 | 815 | `Page 79 of 79` | "WPs & Docs window" |
| **43078** | **815** | `Page 79 of 79` | **"Identify a work product or document as a deliverable"** (the window's task list) |

Three readings follow from that text and nothing else.

**The flag is a property of the record, reached from the General tab.** Help's procedure names no
dialog, no status change and no second object: the checkbox sits on WP & Doc Details ▸ General
beside the fields DOC-001 already renders (17398, 40709). So the obligation is one boolean on the
document record, editable wherever that record's metadata is editable.

**It is orthogonal to status.** 25376-25379 makes *status* the thing that says whether a document
is "approved", and 17308-17309 makes *deliverable* the thing that says whether the document goes to
the customer at the end of the project. A superseded deliverable is still a deliverable. That is
why the flag rides along on a status transition instead of being re-derived from it — and why a
caller cannot smuggle a new flag value through the transition request.

**The register has to be able to show only the deliverables.** 17308 defines the flag by what a
project hands over, and the window's task list (43066-43079) is written as a list of things a user
does *in the window*. A boolean nobody can filter on cannot separate "the client-facing products"
from "guidelines, procedures, standards, plans, design templates, worksheets" (17291-17293), so the
column and the tri-state selector are part of the row's obligation, not an extra.

## 2. Obligations this unit takes on

1. `DocumentRecord` carries a `deliverable` boolean; a non-boolean is refused
   (`INVALID_DOCUMENT_DELIVERABLE_FLAG`), never coerced, because Help's checkbox has no third state.
2. The flag is published by the read model, so the register can render it and a client can read it
   back after a reload rather than trusting the request that set it.
3. Creating a record without the field means "not a deliverable"; a row written before this unit
   existed must deserialize as `False` instead of raising on the absent key. Metadata lives in one
   JSON column, so **no schema migration is owed** and none was written.
4. The list route filters on it in three states — `true`, `false`, or no parameter at all — and
   refuses any other value before it builds SQL. "All" must not collapse into `false`.
5. Editing the flag is an ordinary revision-guarded metadata edit that lands an `updated` audit
   event; the create fingerprint covers the flag, so the same idempotency key with a flipped
   checkbox cannot pass as a replay.
6. A status transition carries the stored value forward; the transition request cannot restamp it.
7. The client renders Help's gesture: the Deliverable checkbox on the General tab of the editor,
   a Deliverable column in the register, and the selector beside Type and Status, in English and
   in Persian.

Out of scope, deliberately: no deliverable *set* (a project-level list of deliverables to be
completed by a date), which is a different Help feature; no transmittal or receipt tracking; no
per-status derivation of the flag. Those belong to their own rows.

## 3. The gap that was measured

At `327de401c` the row was opened MISSING on a single grep: the only `deliverable` hit in the
product tree was demo copy at `apps/web/src/workspace-visual-demo.ts:838`. Re-measured on main
`25f96e7ee` before this unit (`git grep -in deliverable 25f96e7ee -- src apps/web/src`), the word
survives in exactly three files and none of them is behaviour: the demo copy above, the generated
reference catalogue (`apps/web/src/scheduling-reference-catalog.generated.ts:1083-1088`) and its
source entry `src/construction_pm/p6_code_reference.py:824-827`, where **DOC-001's own reference
semantics already promise** "stable identity, category/status, location/version reference and
deliverable flag" and list "Work product/deliverable flags" as a user option. The register itself
stored and served everything else about a document — `document_id`, `resource_type`, `title`,
`status`, `storage_ref`, `content_hash`, `linked_entity_refs`, `revision` — with no field, no filter
parameter, no column and no checkbox for Help's Deliverable: `DocumentRecord`
(src/construction_pm/document_persistence.py) had seven validated attributes and the list predicate
had three (`resource_type`, `status`, `search`), so a project could not tell the client-facing
products apart from the working files that 17291-17293 puts in the same register. DOC-001 is
therefore the row this unit closes a promised half of, which is why the flag is a field on the
existing record rather than a new object.


## 4. Gates and witnesses

Seven combined trees carry legs, plus one harness commit, and every leg's transcript (or the JSON beside it)
names the head it ran on. Main was merged into this branch seven times while the unit was being witnessed, and
each merge was measured rather than argued around because each one moved the input of a real leg: the third
edited `src/construction_pm/http/project_lifecycle_routes.py`, the file this unit edits (§4.5); the fourth moved
both stylesheets, which the parity pins read (§4.6); the fifth moved the matrix and conflicted on it (§4.7); the
sixth moved one module under `src/` and one test under `tests/` (§4.8); the seventh rewrote both stylesheets
again, along with three modules under `src/` and ten files under `apps/web/src` (§4.10). The set this unit
stands on is now the seventh combined tree `8195bc7d4` — one head for python legs, client legs and both
witnesses, which is why §4.9 exists: the sixth round's push (`4fbb78527`) closed hosted CI green at eleven
checks, and main moved during that run. §4.1 to §4.8 are kept because each was the landing candidate until main
moved again, because §4.2 is where the two real faults were found, and because every leg was re-measured on its
own tree. No figure is transferred between heads except where a written oid comparison names the areas that are
byte-identical and therefore carry (§4.7's client areas, §4.8's ten areas); §4.10 transfers nothing, since its
inputs all moved.

The documentation commits that carry this audit change nothing the gates measure. Against the witnessed landing
tree `8195bc7d4` the delta is 52 files under `docs/` only with 0 files outside `docs/`, and the `src` and `apps`
subtree oids of the tree being committed are the ones `8195bc7d4` already holds
(`ac8a1a187c9f48b049284219ad2b8734e91eb8ba` and `315e016310ee22a2f6e32f61f08d4316cc43b4a4`) — recorded by
`doc002-docs-scope-vs-8195bc7d4.txt`, which is itself part of the docs-only delta it counts, so the check is
re-runnable on any later head with `bash doc002-docs-scope-landing.sh <head>`, or by hand with
`git diff --name-only <head>..HEAD | grep -v '^docs/'` (empty) and `git rev-parse <head>:src HEAD:src`. The same
measurement against the earlier landing trees is kept as `doc002-docs-scope-vs-e36a3d7d8.txt` (88 files),
`doc002-docs-scope-vs-da113bea2.txt` (44 files,
`src` `6a7a488c7ef9f3ec07767f396677da2cf1271ce9`), `doc002-docs-scope-vs-fbbf3e85e.txt` and
`doc002-docs-scope-vs-64ea5dcb1.txt`.

### 4.1 First combined tree `64ea5dcb1` (gates)

Merge attribution: `doc002-mergegate-64ea5dcb1-hunk-attribution.txt` — merge-base `25f96e7ee`,
`git merge-tree --write-tree` printed `bca0dee287155455890d844c1cfd5fd72a9ab5ca` with no conflicted
path and exited 0, and `git rev-parse HEAD^{tree}` on the merge commit is that same oid. The two
deltas share **zero** files (unit: 13 files; main `f7aa8d4d4`: `src/construction_pm/deployment/migrations.py`
plus two migration test files), so no hunk of this unit competes with main's — and the merge still
re-ran every leg rather than transferring figures.

| leg | command | result | transcript |
| --- | --- | --- | --- |
| compile() sweep | `res007-compile-sweep.py <root> 25f96e7ee` | `COMPILE_SCANNED=10 COMPILE_FAILED=0 COMPILE_DELETED=0`, `COMPILE_EXIT=0` | `doc002-64ea5dcb1-compile-sweep.txt` |
| module origin | `importlib` over six document modules | every `MODULE_ORIGIN_*` line points into `cubi-line3-res007\src\` | `doc002-64ea5dcb1-module-origin.txt` |
| the flag's two suites together | `pytest -q tests/test_document_persistence.py tests/test_document_http_routes.py` | `28 passed in 11.64s` | `doc002-64ea5dcb1-targeted-suites.txt` |
| the same files apart | per file | `14 passed in 0.71s` + `14 passed in 11.54s`, both `exit=0` | `doc002-64ea5dcb1-targeted-per-file.txt` |
| document family + shared HTTP host | 14 neighbour files | `268 passed in 68.32s (0:01:08)` | `doc002-64ea5dcb1-neighbour-suites.txt` |
| merged-in main delta | the two migration test files main brought | `12 passed in 3.34s`, `INCOMING_EXIT=0` | `doc002-64ea5dcb1-incoming-main-delta.txt` |
| client typecheck | `npm run typecheck` (`tsc --noEmit`) | `TYPECHECK_EXIT=0` | `doc002-64ea5dcb1-typecheck.txt` |
| client build | `npm run build` | `BUILD_EXIT=0`, `main.bundle.js` 5358140 bytes, sha256 `bcaac96d5f828db9895a729d03d0fd0c5de8c98ef1e41183abb8bb26b3c94d6f` | `doc002-64ea5dcb1-build.txt` |
| client suite | `npm test` = `tsc -p tsconfig.test.json && tsx --test src/*.test.ts && node --test preview-server.test.mjs` | `CLIENT_EXIT=0 DURATION_MS=294965`; block 1 `tests 2203`, `pass 2203`, `fail 0`, `duration_ms 205310.4829`; block 2 `tests 16`, `pass 16`, `fail 0`, `duration_ms 1080.1841` — two blocks, never summed | `doc002-64ea5dcb1-client-tests.txt` |

The sweep covers **10** Python files, not the 7 of the pre-merge head: this unit's four `src/`
modules and three test files, plus main's `migrations.py` and its two test files. That is the point
of sweeping from the merge-base rather than from the branch tip.

### 4.2 The two branch heads the faults were found on

`ddf05265e` (implementation) and `9311191ba` (after the two fixes) ran the same set. Both printed
`COMPILE_SCANNED=7 COMPILE_FAILED=0 COMPILE_DELETED=0`, `28 passed` for the targeted pair
(14 + 14 per file), `268 passed` for the neighbours, `TYPECHECK_EXIT=0` and `BUILD_EXIT=0` with the
same bundle: **5358140 bytes / sha256 `bcaac96d5f828db9895a729d03d0fd0c5de8c98ef1e41183abb8bb26b3c94d6f`
on all three heads**. The bundle cannot move between them — `632a3ea4f` touches only the two
stylesheets and `9311191ba` only `apps/web/e2e/`, and CSS is served as a separate file rather than
bundled — so the identical digest is the expected result, and it is recorded as a check that the
build leg is not silently rebuilding nothing.

`npm test` on `ddf05265e` is the run that caught the real fault: `tests 2203`, `pass 2201`,
`fail 2`, `CLIENT_EXIT=1 DURATION_MS=354085`
(`doc002-ddf05265e-client-tests.txt`). Both failures were the stylesheet-parity pins —
"the two stylesheet copies stay byte-identical across the migration" and "workspace CSS copies are
identical for preview and published assets" — because the implementation commit added the
Deliverable rules to `apps/web/styles.css` only. `632a3ea4f` fixes that at the cause (the published
copy now holds the committed source bytes, taken from the HEAD blob rather than retyped), and the
two suites re-ran green on the combined tree: `tests 14`, `pass 14`, `fail 0`,
`duration_ms 998.5776`, `CSS_PAIR_EXIT=0` (`doc002-64ea5dcb1-css-parity-rerun.txt` —
`workspace-modal-register-css.test.ts` + `workspace-presentation-css.test.ts` alone, so the pair is
attributable rather than buried in the 2203-test block). The `npm test` leg started on `9311191ba` was cut
short by the harness's ten-minute background limit — its transcript ends at 1472 `✔` lines with 0
`✖` and no summary — so that head has no client-suite figure and none is quoted; at this round the full-client
figure the bundle stands on was §4.1's, from the first combined tree, and every round since has re-measured it
on its own head (the witnessed one is §4.8's).

### 4.3 Witnesses on `64ea5dcb1`

Both legs boot their own preview server on a fresh database, and the artifacts name the code
they tested: served `"tested_code_sha": "64ea5dcb1"`, `"port": 4192`,
`"ran_at": "2026-12-14T07:31:14.642731+00:00"`; page witness `"testedCodeSha": "64ea5dcb1"` /
full `"gitHead": "64ea5dcb19a9277c31a7d5589f0ff9466fade2bb"` against `"baseUrl": "http://127.0.0.1:4193"`,
`"capturedAt": "2026-12-14T07:32:06.186Z"`.

**Served HTTP witness** — `doc002-64ea5dcb1-served-witness.txt` and `doc002-64ea5dcb1-served.json`:
`DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0`. The clauses, in the order the transcript prints them:

- PASS `login-as-admin` — {"status": 303}
- PASS `project-under-test` — {"project_id": "preview-rps-01", "visible": 5}
- PASS `create-without-flag-defaults-false` — {"status": 200, "code": null, "deliverable": false, "keys_have_flag": true, "revision": 1}
- PASS `create-with-flag-true` — {"status": 200, "code": null, "deliverable": true}
- PASS `create-with-string-flag-refused` — {"status": 400, "code": "DOCUMENT_REQUEST_INVALID", "register": ["DOC-W26-FLAG-073112", "DOC-W26-PLAIN-073112"]}
- PASS `list-unfiltered-shows-both` — {"status": 200, "records": {"DOC-W26-FLAG-073112": true, "DOC-W26-PLAIN-073112": false}}
- PASS `list-filter-true-only-deliverable` — {"status": 200, "records": [["DOC-W26-FLAG-073112", true]]}
- PASS `list-filter-false-only-plain` — {"status": 200, "records": [["DOC-W26-PLAIN-073112", false]]}
- PASS `list-filter-non-boolean-refused` — {"status": 400, "code": "DOCUMENT_REQUEST_INVALID"}
- PASS `list-filter-combines-with-search` — {"yes": [["DOC-W26-FLAG-073112", true]], "no": []}
- PASS `metadata-edit-toggles-flag` — {"status": 200, "code": null, "deliverable": true, "revision": 2, "events_before": ["created"]}
- PASS `flag-edit-lands-an-updated-event` — {"status": 200, "events": ["created", "updated"]}
- PASS `replay-with-flipped-flag-refused` — {"status": 409, "code": "DOCUMENT_IDEMPOTENCY_KEY_REUSE", "stored_flag": true, "stored_revision": 2, "read_status": 200}
- PASS `status-transition-carries-flag-forward` — {"status": 200, "code": null, "status_after": "submitted", "flag_after": true}
- PASS `legacy-row-without-key-reads-false` — {"status": 200, "stored_keys_before_edit": ["content_hash", "deliverable", "document_id", "linked_entity_refs", "project_id", "resource_type", "status", "storage_ref", "tenant_id", "title"], "deliverable": false, "key_in_body": true}
- PASS `legacy-row-filters-as-plain` — {"yes": [["DOC-W26-PLAIN-073112", true]], "no": [["DOC-W26-FLAG-073112", false]]}

The legacy-row clause needed direct sqlite surgery, which the JSON records rather than
hides: `legacy_surgery={"performed": true, "stored_keys": ["content_hash", "deliverable", "document_id", "linked_entity_refs", "project_id", "resource_type", "status", "storage_ref", "tenant_id", "title"]}`.

**Page witness** — `doc002-64ea5dcb1-browser-witness.txt`: `Scenarios: 17 passed, 0 failed` over the 17 scenarios
of `apps/web/e2e/documents-v26.mjs` (13 before this unit), headless Chromium at 1280x720
against the bundle §4.1 built. Scenarios 14-17 are the new ones: the checkbox write and its
register marker, the flag surviving a full reload and returning to unticked, the tri-state
filter separating the deliverable from the plain rows in both directions and combined with
search, and the non-boolean refusal on create, on the query parameter and on the update. The
reader is proven parseable and the asserted selectors are proven against the component
source by `doc002-e2e-precheck.mjs` before the browser is started — and that check fails
when pointed at the pre-feature client, which is its negative control.

The run JSON also carries the cleanliness counters as three empty arrays — `"exceptions": []`,
`"consoleErrors": []`, `"apiFailures": []` — beside 17 scenario records, and 14 entries under
`"screenshots"` between `"capturedAt": "2026-12-14T07:32:06.186Z"` and
`"finishedAt": "2026-12-14T07:34:38.374Z"`. The harness writes the whole set into its own working directory
`docs/workspace/evidence/documents-v26-2026-12-14/` (a scratch capture folder, not committed); this
unit keeps copies of the four deliverable-relevant captures — `doc002-64ea5dcb1-13-documents-1280x720-fa.png`,
`doc002-64ea5dcb1-14-deliverable-flagged.png`, `doc002-64ea5dcb1-15-deliverable-unset.png`,
`doc002-64ea5dcb1-16-deliverable-filters.png` — plus `doc002-64ea5dcb1-documents-v26.json`, whose
`"screenshots"` array names all 14 captures, beside this audit so the figures and the images behind
§4.3 live in one committed bundle. The harness's own working folder
`docs/workspace/evidence/documents-v26-2026-12-14/` is scratch: an earlier docs commit on this branch
(`490e6177d`) carried its captures, and this unit removes them again so that no unstamped image — one
whose head can only be inferred — survives in the tree that lands. Only the `doc002-<head>-*` copies
above are committed.

### 4.4 Second combined tree `fbbf3e85e` (gates and witnesses)

Main advanced again while the first combined tree was being witnessed (`c8352907c`, which
brought SC-25's `src/construction_pm/scenario_api.py` + `scenario_merge.py` and two docs
folders), so the branch merged it and every leg re-ran rather than transferring figures.
Merge attribution: `doc002-mergegate-fbbf3e85e-hunk-attribution.txt` — merge-base `f7aa8d4d4`,
`git merge-tree --write-tree` printed `395fbea3def70bab409ddb87c41ff9835c3d5544` and exited 0, `git rev-parse HEAD^{tree}`
on the merge commit is that same oid, the conflict list it prints is `[]`, and the line
`shared files between the two deltas:` is empty — the two deltas again share no file, so no hunk of
this unit competes with main's.

The identity claims are discriminating, not vacuous: this time both subtrees moved, so the
comparator prints three different oids on each side — `src_HEAD=adb64ca6e1a6ce11f2c2b49a99438c3ba79a2de7 src_unit=9d1d7b4660e3daf599f4d73c71f479cde2157196` and `apps_HEAD=9f1af4d47a9d809dd523f89bc784a845e2443fac apps_unit=74a5150cd64c625e5a62f243bf56cb8c709a0449`, with main's own
`src` and `apps` differing from both. A tool that always said "identical" could not print
that.

| leg | command | result | transcript |
| --- | --- | --- | --- |
| compile() sweep | `res007-compile-sweep.py <root> 25f96e7ee` | `COMPILE_SCANNED=17 COMPILE_FAILED=0 COMPILE_DELETED=0`, `COMPILE_EXIT=0` | `doc002-fbbf3e85e-compile-sweep.txt` |
| module origin | `importlib` over six document modules | every `MODULE_ORIGIN_*` line points into `cubi-line3-res007\src\` (6 of 6) | `doc002-fbbf3e85e-module-origin.txt` |
| the flag's two suites together | `pytest -q tests/test_document_persistence.py tests/test_document_http_routes.py` | `28 passed in 38.54s` | `doc002-fbbf3e85e-targeted-suites.txt` |
| the same files apart | per file | `tests/test_document_persistence.py` `14 passed in 1.63s`; `tests/test_document_http_routes.py` `14 passed in 23.23s` | `doc002-fbbf3e85e-targeted-per-file.txt` |
| document family + shared HTTP host | 14 neighbour files | `268 passed in 108.87s` | `doc002-fbbf3e85e-neighbour-suites.txt` |
| merged-in main code neighbours | `tests/test_scenario_*.py` (SC-25 touched scenario code) | `165 passed in 98.06s` | `doc002-fbbf3e85e-main-code-neighbours.txt` |
| merged-in main test delta | the migration test files main brought | `12 passed in 12.24s` | `doc002-fbbf3e85e-incoming-main-delta.txt` |
| client typecheck | `npm run typecheck` (`tsc --noEmit`) | `TYPECHECK_EXIT=0` | `doc002-fbbf3e85e-typecheck.txt` |
| client build | `npm run build` | `BUILD_EXIT=0`, `main.bundle.js` 5358140 bytes, sha256 `bcaac96d5f828db9895a729d03d0fd0c5de8c98ef1e41183abb8bb26b3c94d6f` | `doc002-fbbf3e85e-build.txt` |
| client suite | `npm test` | `CLIENT_EXIT=0 DURATION_MS=394013`; `tests 2203`, `pass 2203`, `fail 0`, `duration_ms 309514.8172`, `tests 16`, `pass 16`, `fail 0`, `duration_ms 1957.5351` — two blocks, never summed | `doc002-fbbf3e85e-client-tests.txt` |
| stylesheet pair alone | the two CSS-parity files | tests 14 / pass 14 / fail 0 / duration_ms 4034.7 / CSS_PAIR_EXIT=0 | `doc002-fbbf3e85e-css-parity-rerun.txt` |

**Served HTTP witness re-run** — `doc002-fbbf3e85e-served-witness.txt` and `doc002-fbbf3e85e-served.json`:
`DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0` over 16 clauses, `"tested_code_sha": "fbbf3e85e"`, `"port": 4192`,
`"ran_at": "2026-12-14T08:24:35.672332+00:00"`. The clause set is the one §4.3 lists; the transcript
prints every verdict line again for this tree, including the direct-sqlite legacy surgery
(`legacy_surgery={"performed": true, "stored_keys": ["content_hash", "deliverable", "document_id", "linked_entity_refs", "project_id", "resource_type", "status", "storage_ref", "tenant_id", "title"]}`).

**Page witness re-run** — `doc002-fbbf3e85e-browser-witness.txt`: `Scenarios: 17 passed, 0 failed`, with
`"testedCodeSha": "fbbf3e85e"`, `"gitHead": "fbbf3e85e498769ee15bb62b0abc25f4a32ab3e9"`,
`"baseUrl": "http://127.0.0.1:4193"`, `"capturedAt": "2026-12-14T08:25:10.622Z"`,
14 PNG captures, and `"exceptions": []`,
`"consoleErrors": []`, `"apiFailures": []` in `doc002-fbbf3e85e-documents-v26.json`.

The §4.1 figures stay where they are as the first combined-tree round on `64ea5dcb1`; the
earlier transcripts for the `64ea5dcb1` served JSON are kept as `doc002-64ea5dcb1-served.json`
because the witness writes one unstamped filename per run and the second run would otherwise
overwrite the head the §4.3 text names.

### 4.5 Third combined tree `da113bea2` (main moved a shared file)

Main moved again — `aa85076e6`, PR #2442, *fix(scheduling): completed activities keep their
recorded actual dates* — and across this merge-base main brings 187 files while this
branch brings 89, exactly one of which the two sides share:
`src/construction_pm/http/project_lifecycle_routes.py`. The merge is clean, which proves only that the hunks do not overlap textually, so
the combination was re-measured rather than assumed. Merge attribution:
`doc002-mergegate-da113bea2-hunk-attribution.txt` — merge-base `c8352907c`, main side `aa85076e6`,
`git merge-tree --write-tree` printed `b8d33cb21a51c9225f5c67cad8692d1a4dd48de2` and exited 0, which is the tree the merge commit
holds; `conflict_list_from_merge_tree: []`.

The shared file is 12458 lines on the combined tree. This unit's hunks start at
lines 4587, 4776, 4801, 5026, 5064 (the document routes) and main's at 7743, 7810, 7828
(the exchange-workbook routes); the closest pair of hunks is 2,679 lines apart, which is why git could merge them without a conflict. The merged blob is
then compared against each parent on its own:
against the unit side it differs by +62/-0 (main's lines arrive,
nothing of this unit's is removed) and against main's side by +28/-0.
Grepping the merged file for each side's vocabulary gives 10 `deliverable` lines and
6 `workbook` lines, while the unit's parent carries 0 `workbook`
lines and main's parent carries 0 `deliverable` lines — neither side's
contribution was silently dropped. The
subtree identity claims stay discriminating: `src_HEAD=6a7a488c7ef9f3ec07767f396677da2cf1271ce9 src_unit=adb64ca6e1a6ce11f2c2b49a99438c3ba79a2de7 src_main=5e0aa990a721c56ff5dfb6c4c620349f9b2a2a92` and `apps_HEAD=31dfebf5ef4e9a929173a85a80e5876640111ed3 apps_unit=9f1af4d47a9d809dd523f89bc784a845e2443fac apps_main=8722f3d3e2927bd686efebf0c3b16f87689cf9c8`, three different oids per
row.

| leg | command | result | transcript |
| --- | --- | --- | --- |
| compile() sweep | `res007-compile-sweep.py <root> 25f96e7ee` | `COMPILE_SCANNED=71 COMPILE_FAILED=0 COMPILE_DELETED=0`, `COMPILE_EXIT=0` | `doc002-da113bea2-compile-sweep.txt` |
| module origin | `importlib` over six document modules | 6 of 6 lines point into `cubi-line3-res007\src\` | `doc002-da113bea2-module-origin.txt` |
| the flag's two suites together | `pytest -q tests/test_document_persistence.py tests/test_document_http_routes.py` | `28 passed in 37.59s` | `doc002-da113bea2-targeted-suites.txt` |
| the same files apart | per file | `tests/test_document_persistence.py` `14 passed in 2.34s`; `tests/test_document_http_routes.py` `14 passed in 36.46s` | `doc002-da113bea2-targeted-per-file.txt` |
| document family + shared HTTP host | 14 neighbour files | `268 passed in 128.06s` | `doc002-da113bea2-neighbour-suites.txt` |
| merged-in main code neighbours | derived from main's changed modules: `MAIN_MODULES_CHANGED=25 MATCHED_TEST_FILES=35` | `535 passed, 2 skipped in 316.50s` / `SCENARIO_NEIGHBOURS_EXIT=0` | `doc002-da113bea2-main-code-neighbours.txt` |
| merged-in main test delta | the `tests/` files between the merge-base and main's side (`c8352907c`..`aa85076e6`) | `341 passed, 3 skipped in 706.76s` / `INCOMING_EXIT=0` | `doc002-da113bea2-incoming-main-delta.txt` |
| client typecheck | `npm run typecheck` | `TYPECHECK_EXIT=0` | `doc002-da113bea2-typecheck.txt` |
| client build | `npm run build` | `BUILD_EXIT=0`, `main.bundle.js` 5382607 bytes, sha256 `265fafb340427ae84b79c140b10486b749b3b405514c3615d47b7fae38f3bf7a` | `doc002-da113bea2-build.txt` |
| client suite | `npm test` | `CLIENT_EXIT=0 DURATION_MS=361868`; `tests 2211`; `pass 2211`; `fail 0`; `duration_ms 273746.185`; `tests 16`; `pass 16`; `fail 0`; `duration_ms 831.0156` — two blocks, never summed | `doc002-da113bea2-client-tests.txt` |
| stylesheet pair alone | the two CSS-parity files | `tests 14` / `pass 14` / `fail 0` / `duration_ms 1541.1103` / `CSS_PAIR_EXIT=0` | `doc002-da113bea2-css-parity-rerun.txt` |
| e2e static precheck | `node doc002-e2e-precheck.mjs` in `apps/web` (selector, `say()` pair and header-order assertions before the browser window) | `DOC002_E2E_PRECHECK_PASS` / `PRECHECK_EXIT=0` | `doc002-da113bea2-e2e-precheck.txt` |

**Served HTTP witness re-run** — `doc002-da113bea2-served-witness.txt` and `doc002-da113bea2-served.json`:
`DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0` over 16 clauses, `"tested_code_sha": "da113bea2"`,
`"port": 4192`, `"ran_at": "2026-12-14T11:39:31.845755+00:00"`, with the same clause set
§4.3 lists and the direct-sqlite legacy surgery again performed
(`legacy_surgery={"performed": true, "stored_keys": ["content_hash", "deliverable", "document_id", "linked_entity_refs", "project_id", "resource_type", "status", "storage_ref", "tenant_id", "title"]}`).

**Page witness re-run** — `doc002-da113bea2-browser-witness.txt`: `Scenarios: 17 passed, 0 failed`, with
`"testedCodeSha": "da113bea2"`, `"gitHead": "da113bea245995c1d7d8f39e8ae8bb264c9859d0"`,
`"baseUrl": "http://127.0.0.1:4193"`, `"capturedAt": "2026-12-14T11:40:03.189Z"`,
14 PNG captures and `"exceptions": []`, `"consoleErrors": []`,
`"apiFailures": []` in `doc002-da113bea2-documents-v26.json`.

This was the tree the PR landed from at its round, and the matrix row and the PR body carried these numbers
until main moved that shared file again (§4.6, §4.7 and §4.8 are the rounds after it); the
`fbbf3e85e` round stays above as the second combined tree, with its own transcripts and its own
served JSON, and nothing is transferred between the two.

### 4.6 Fourth combined tree `009b27b45` (both stylesheets shared with main)

Main moved a fourth time while this unit was being documented: `4866aa297` is TRK-003, the
Resource Explorer window (Help Ch.8), landed through PR #2427 together with two documentation
pulls. Across the merge-base `aa85076e6` main brings 105 files and this branch brings
102, and this time the two deltas share four files — `apps/web/public/styles.css`, `apps/web/styles.css`, `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, `src/construction_pm/http/project_lifecycle_routes.py`. Two of them are the
stylesheet copies a parity test compares, and the fourth is the traceability matrix itself, so
"the merge had no conflicts" is the least informative fact available about this combination.
Attribution (`doc002-mergegate-009b27b45-hunk-attribution.txt`): `git merge-tree --write-tree` printed
`a476e1c9b818b273c0c3153e99a987a732edb6b7` and exited 0, which is the tree the merge commit itself holds, and
`conflict_list_from_merge_tree: []`. Each shared file was then attributed on its own, in base coordinates, because that
is what decides whether git could merge them at all:

| shared file | merged lines | this unit's hunk positions in the base | main's hunk positions in the base | nearest pair |
| --- | --- | --- | --- | --- |
| `apps/web/public/styles.css` | 11119 | 9597 | 10955 | 1,358 lines apart |
| `apps/web/styles.css` | 11119 | 9597 | 10955 | 1,358 lines apart |
| `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` | 425 | 121, 139 | 125, 140 | 1 line apart |
| `src/construction_pm/http/project_lifecycle_routes.py` | 12525 | 4586, 4753, 4775, 4999, 5036 | 198, 489, 564, 4560 | 26 lines apart |

The last column is arithmetic on the two position columns, not a fourth measurement. The stylesheet distance
`1,358 = 10955 − 9597` was quoted here without any transcript printing it, so it is now recorded in
`doc002-css-hunk-gap-recheck.txt`, which re-derives both operands from the `@@` headers of
`doc002-mergegate-009b27b45-hunk-attribution.txt` and states that the sixth tree has no stylesheet hunk pair
to re-measure because its two deltas share no path.

Neither side's work was dropped by the merge, and the counts below are the proof rather than an
assertion: each row greps the merged blob for one marker per side, then greps both parents for the
same markers. The unit-side marker of the stylesheets is `deliverable`, of the route module
`deliverable`, and of the matrix the most-added row id in each side's own diff (`DOC-002` against
`TRK-003`), so no marker was chosen to fit a result:

| shared file | unit marker in HEAD (parents unit/main) | main marker in HEAD (parents unit/main) | HEAD vs unit side | HEAD vs main side |
| --- | --- | --- | --- | --- |
| `apps/web/public/styles.css` | `deliverable` 4 (4/0) | `.cp-p6` 1719 (1667/1715) | +57/−0 | +5/−0 |
| `apps/web/styles.css` | `deliverable` 4 (4/0) | `.cp-p6` 1719 (1667/1715) | +57/−0 | +5/−0 |
| `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` | `DOC-002` 3 (3/2) | `TRK-003` 3 (2/3) | +2/−1 | +2/−1 |
| `src/construction_pm/http/project_lifecycle_routes.py` | `deliverable` 10 (10/0) | `resource_explorer` 5 (0/5) | +67/−0 | +28/−0 |

The matrix row is the one place the two sides genuinely touched adjacent lines: the unit rewrites
line 121 and inserts a §2.1 history row after base line 139, main rewrites line 125 and inserts its
own history row after base line 140. Git kept both insertions, so the merged cell counts are 3
`DOC-002` and 3
`TRK-003` against 3/2 and 2/3 on the two parents, and the table's shape is checked structurally
rather than by eye (`doc002-matrix-structure-check-009b27b45.txt` records the column counts of every row
in the merged file). The subtree claims stay discriminating — three different oids per row, which a
comparator that always said "identical" could not print: `src_HEAD=1dc1c6f3c50d81710d1d9e47b1f9cc5ea92041e7 src_unit=6a7a488c7ef9f3ec07767f396677da2cf1271ce9 src_main=20ca9a4a815646ea96fe282071b78fedd94ff0f8` and `apps_HEAD=6248ddf04cff13b1af819c1e18bded7413104050 apps_unit=31dfebf5ef4e9a929173a85a80e5876640111ed3 apps_main=438e9c7542ff01e337c9d4822c068fece89607cf`.

Every gate leg was then re-measured on this tree:

| leg | command | result | transcript |
| --- | --- | --- | --- |
| compile() sweep | `res007-compile-sweep.py <root> 25f96e7ee` | `COMPILE_SCANNED=79 COMPILE_FAILED=0 COMPILE_DELETED=0`, `COMPILE_EXIT=0` | `doc002-009b27b45-compile-sweep.txt` |
| module origin | `importlib` over six document modules | 6 of 6 lines point into `cubi-line3-res007\src\` | `doc002-009b27b45-module-origin.txt` |
| the flag's two suites together | `pytest -q tests/test_document_persistence.py tests/test_document_http_routes.py` | `28 passed in 13.42s` | `doc002-009b27b45-targeted-suites.txt` |
| the same files apart | per file | `tests/test_document_persistence.py` `14 passed in 1.57s`; `tests/test_document_http_routes.py` `14 passed in 23.98s` | `doc002-009b27b45-targeted-per-file.txt` |
| document family + shared HTTP host | 14 neighbour files | `268 passed in 103.46s` / `NEIGHBOURS_EXIT=0` | `doc002-009b27b45-neighbour-suites.txt` |
| merged-in main code neighbours | derived from main's changed modules: `MAIN_MODULES_CHANGED=6 MATCHED_TEST_FILES=10` | `300 passed in 109.10s` / `SCENARIO_NEIGHBOURS_EXIT=0` | `doc002-009b27b45-main-code-neighbours.txt` |
| merged-in main test delta | the `tests/` files between `aa85076e6` and `4866aa297` | `97 passed in 17.92s` / `INCOMING_EXIT=0` | `doc002-009b27b45-incoming-main-delta.txt` |
| client typecheck | `npm run typecheck` | `TYPECHECK_EXIT=0` | `doc002-009b27b45-typecheck.txt` |
| client build | `npm run build` | `BUILD_EXIT=0`, `main.bundle.js` 5434139 bytes, sha256 `fed7671de0279c2619a6e236d5d83717da73ca64a94dc8487bd53c26549d52b0` | `doc002-009b27b45-build.txt` |
| client suite | `npm test` | `CLIENT_EXIT=0 DURATION_MS=325198`; `tests 2241`; `pass 2241`; `fail 0`; `duration_ms 190229.293`; `tests 16`; `pass 16`; `fail 0`; `duration_ms 1171.8599` — two blocks, reported separately and never summed | `doc002-009b27b45-client-tests.txt` |
| stylesheet pair alone | `workspace-modal-register-css.test.ts` + `workspace-presentation-css.test.ts` | `tests 15` / `pass 15` / `fail 0` / `duration_ms 5804.0686` / `CSS_PAIR_EXIT=0` | the pair grew from 14 to 15 tests because main's Resource Explorer CSS test arrives with the merge, which is the parity suite doing its job | `doc002-009b27b45-css-parity-rerun.txt` |
| e2e static precheck | `node doc002-e2e-precheck.mjs` in `apps/web` | `DOC002_E2E_PRECHECK_PASS` / `PRECHECK_EXIT=0` | `doc002-009b27b45-e2e-precheck.txt` |

**Served HTTP witness re-run** — `doc002-009b27b45-served-witness.txt` and `doc002-009b27b45-served.json`:
`DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0` over 16 clauses on port 4192 with `"tested_code_sha": "009b27b45"`
and `"ran_at": "2026-12-14T13:15:37.700343+00:00"`, the same clause set §4.3 lists, and the direct-sqlite legacy
surgery again performed (`legacy_surgery={"performed": true, "stored_keys": ["content_hash", "deliverable", "document_id", "linked_entity_refs", "project_id", "resource_type", "status", "storage_ref", "tenant_id", "title"]}`).

**Page witness re-run** — `doc002-009b27b45-browser-witness.txt`: `Scenarios: 17 passed, 0 failed`, with
`"testedCodeSha": "009b27b45"`, `"gitHead": "009b27b453aacaefa0321dd2059dd9e161380359"`,
`"baseUrl": "http://127.0.0.1:4193"`, `"capturedAt": "2026-12-14T13:16:35.867Z"`,
14 PNG captures and `"exceptions": []`, `"consoleErrors": []`,
`"apiFailures": []` in `doc002-009b27b45-documents-v26.json`.

Main moved a fifth time after this round (`063b2fe26`, recorded here against `063b2fe26`), through
two documentation pulls. That advance was checked rather than waved through:
`doc002-nonoverlap-vs-origin-main.txt` lists its 5 files, records that the intersection with
this unit's own delta is empty, counts `0` files under `src/`, `apps/` or `tests/`, and
asks `git merge-tree --write-tree` to predict the landing tree (`823743072`). That prediction holds
this tree's code subtrees byte for byte — `src` `1dc1c6f3c50d81710d1d9e47b1f9cc5ea92041e7` and `apps` `6248ddf04cff13b1af819c1e18bded7413104050` on both sides, with
0/0/0 changed files under `src`, `apps` and `tests` respectively
between the witnessed tree and the predicted landing tree. A measured figure is invalidated by a
change to its inputs, and a documentation advance changes none of the inputs any leg reads, so no
leg was re-run for that tip. The next advance did move a shared file, and that one is merged and
measured rather than carried: §4.7 records the fifth combined tree.

This is the fourth combined tree. §4.7 records the fifth (`e072134bc`), which main forced by
moving the shared matrix again through `14f229382`; there each leg is either re-measured or
carried on an explicit blob-identity argument, and no figure is moved between the two sections by
assertion. The `da113bea2` round stays above as the third combined tree with its own transcripts and
both of its witnesses, `64ea5dcb1` and `fbbf3e85e` stay as the first and second, and nothing is
transferred between them: a figure appears here only if a file named `doc002-009b27b45-*` prints it.

### 4.7 Fifth combined tree `e072134bc` (the merge conflicted, so the resolution is proved)

Main moved a sixth time (`14f229382`, PR #2412: SCH-006's population line read off a painted
page, plus the two documentation pulls already counted above), and this advance moved a file this
unit moves. Unlike the fifth tip, it could not be waved through on a docs-only argument, so it was
merged: `e072134bc` has parents `009b27b45` and `14f229382` over merge-base `4866aa297`. The changed areas
are `src` 0, `apps/web/src` 0, `apps/web/e2e` 1, `apps/web/public` 0, `tests` 0, `docs` 16, stylesheets 0, configs 0.

**The merge conflicted, and `git merge-tree` says so.** Its exit is `1` and its conflict
list names the matrix at all three stages — base `ee0e1ec31`, ours `634d13529`, theirs `2c2622bca` — so the tree it
wrote (`14ec7effc6a3fe7e45d39b05e0d79c8c161f75c7`) is *not* this commit's tree (`ff5bf24ddb081706fa6b7f55139ea80098528bf2`). Every earlier round in §4 leaned
on those two oids agreeing; here the only proof that both sides survived is the resolution itself,
checked against the committed blob rather than asserted:

* each side's added lines, taken from its own diff against `4866aa297`, are present verbatim in
  `git show e072134bc` of the file: side=HEAD^1 (this unit) added=2 kept=2 dropped=0 removed=1 reintroduced_nonprose=0 and side=HEAD^2 (main) added=2 kept=2 dropped=0 removed=1 reintroduced_nonprose=0, with the checker's own negative
  control passing (`doc002-resolution-proof.py --selftest` refuses a resolution that drops a row).
* the 3 2026-12-14 history rows that result are `DOC-002` 1 and
  `SCH-006` 1 occurrence each, ordered newest-evidence-first, which is the rule the
  section's own header states.
* the merged file is 426 lines and its shape is checked structurally, not by eye:
  `5` tables, `427` lines, and the history table reads `table_start_line=138 rows=108 cells=4 mismatched_rows=2`. The
  `2` rows that do not match their header are already malformed on the tip the structure
  check compared against (`14f229382`, recorded in the artifact's provenance line) and on
  `da113bea2` (`pre_existing_keys=['2026-11-12 / ACT-009 (bar styles)', '2026-11-14 / SCH-004 (Schedule Check and diagnostics)']`), so they belong to other units and are reported, not repaired here;
  `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0`.
* marker counts round the resolution: `DOC-002` appears 3 times in the merged
  blob against 3/2 on the two parents, and `SCH-006` 3 against 2/3.
  The one-sided diffs are symmetric and small — +2/−1 against this unit's side and +2/−1 against
  main's (added/removed), which is what a union of two single-row insertions has to look like.

**What carries to this tree, and on what evidence.** A leg carries only if every input it reads is
byte-identical between the witnessed tree and this one, measured by subtree oid rather than by
filename: `apps/web/public/styles.css` IDENTICAL, `apps/web/src` IDENTICAL, `apps/web/styles.css` IDENTICAL, `src` IDENTICAL, `tests` IDENTICAL.
That covers `src/` and `tests/`, so the compile sweep's inputs, the module-origin check, the
flag's two suites, the document-family and HTTP-host neighbours, main's incoming test delta, and
both witnesses' server code are the same bytes §4.6 measured. It covers both stylesheet copies, so
the CSS-parity pair has the same input. And it covers `apps/web/src`, which is the client the
e2e precheck parses and the page witness loads. The single changed area is `apps/web/e2e`, main's
new `schedule-population-v26.mjs`, and the reason no leg above reads it is printed rather than
assumed: the client suite is `tsc -p tsconfig.test.json && tsx --test src/*.test.ts && node --test preview-server.test.mjs`, typecheck is `tsc --noEmit` and build is `tsc -p tsconfig.build.json && npx --yes esbuild@0.28.2 src/main.ts src/landing-entry.ts src/global-assistant-launcher.ts…`,
with `['src/**/*.ts']` in `tsconfig.json` and `['src/**/*.test.ts']` in `tsconfig.test.json` — the `e2e/` directory
appears only in the two `test:e2e:*` scripts and `audit:responsive`, none of which is a DOC-002
gate leg. The matrix itself is cited by 4 python files, but the only consumer that touches it is
`tests/test_p6_code_reference.py::test_every_referenced_cubi_repository_path_exists`, which asserts
existence and not content; `tests/test_tracking_layout_*.py` name it in docstrings only.

**What was re-measured on this tree anyway**, because it is cheap or because it is the thing the
merge touched:

| leg | result | transcript |
| --- | --- | --- |
| reference path list (the suite that reads the matrix path) | `21 passed in 2.16s`, `P6REF_EXIT=0` | `doc002-fifth-tree-resolution-and-carry.txt` §6 |
| compile() sweep over this tree | `80` where §4.6 measured `79`; the extra file is main's `docs/workspace/evidence/line2-sch006-population-browser-2026-12-12/stage-and-serve.py`, and the sweep is `git diff --name-only 25f96e7ee...HEAD -- '*.py'`, so the count is explained rather than absorbed | same transcript §6 |
| merged matrix, structural | `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0` and the run's verdict line `MATRIX_STRUCTURE_OK head=e072134bc introduced=0` | `doc002-matrix-structure-check-e072134bc.txt`, quoted in `doc002-fifth-tree-resolution-and-carry.txt` §5 |
| hand resolution | `RESOLUTION_PROOF_OK`, both sides `dropped=0` | `doc002-fifth-tree-resolution-and-carry.txt` §4 |
| client typecheck | `TYPECHECK_EXIT=0` | `doc002-e072134bc-client-rebuild.txt` |
| client rebuild | `BUILD_EXIT=0`, and `main.bundle.js` comes back 5434139 bytes / sha256 `fed7671de0279c2619a6e236d5d83717da73ca64a94dc8487bd53c26549d52b0` — the same bytes §4.6 records from the fourth tree, so the page witness's downloaded file is this tree's file too | `doc002-e072134bc-client-rebuild.txt` (ran 2026-12-14T13:57:25Z) |

The witnesses were not re-run on this tree, and the reason is the two lines above rather than
convenience: the server reads `src/` and the page reads the bundle, both proved unchanged by oid
and by a rebuild that reproduces the witnessed digest byte for byte. §4.6's witness records
(`doc002-009b27b45-served.json`, `doc002-009b27b45-documents-v26.json`) are therefore the figures this tree
presents, and they are named as such instead of being restamped to a head that did not run them.

This was the tree the PR landed from at its round, and §4.8 is the head the rows are stamped to now.
`009b27b45` stays §4.6 with its own transcripts and both of its
witnesses, the earlier rounds stay where they are, and what moves between sections is only the
carry argument above — which is a measured oid comparison, not a transferred number.

### 4.8 Sixth combined tree `e84ca1e32` (clean merge), harness commit `e36a3d7d8`, every leg re-run

Main moved a seventh time (`de97d2fff`, `perf(scheduling): resolve each exception-overlay date once (#2454)`). It shares no path with this unit — 10 incoming
files against 102 of ours, intersection empty, the matrix not among them — but it does move one module under
`src/` and one test under `tests/`, which are the inputs of real legs, and the rule this bundle has
followed is that an advance which moves a leg's input is measured rather than argued around. So
`e84ca1e32` has parents `e072134bc` and `de97d2fff` over merge-base `14f229382`.

**The merge applied cleanly, and that is itself a measurement.** `git merge-tree` exited `0`, its
conflict list is `[]`, and the tree it wrote is the same oid as the commit's tree
(`9826612b5f193c8447aa41f22c8cc7442dc83822`) — printed independently in both transcripts. §4.7 could not say this: that merge
conflicted on the matrix and needed a line-exact resolution proof. Where the two oids agree, nothing
about the combination is taken on trust, because the landing content was predictable before the merge existed.

**What carries, by oid.** Byte-identical from §4.7's tree to this one: `apps/web/src`, `apps/web/styles.css`, `apps/web/public/styles.css`, `apps/web/package.json`, `apps/web/tsconfig.json`, `apps/web/tsconfig.test.json`, `apps/web/tsconfig.build.json`, `apps/web/e2e/documents-v26.mjs`, `apps/web/e2e/schedule-population-v26.mjs`, `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, `.github/workflows/ci.yml`, `.github/workflows/client-typecheck.yml`
(— that is 12 areas). Moved: `src`, `tests`, `apps/web/e2e`: 1 file under `src/`, 1 under `tests/`, 1 added under
`apps/web/e2e/`, 0 under `apps/web/src/`, out of 10 changed files. That split decided the round:
the python legs were re-run, and the client legs — whose whole input area is unchanged — were re-run too,
on the head the witnesses then used, so that this row can be stamped to one commit instead of four.

| leg | measured on | result | transcript |
| --- | --- | --- | --- |
| compile() sweep over `25f96e7ee...e84ca1e32` | `e84ca1e32` | `COMPILE_SCANNED=82 COMPILE_FAILED=0 COMPILE_DELETED=0`; the 2 files past §4.7's `COMPILE_SCANNED=80` are main's own `src/construction_pm/scheduling/calendar_exception_overlay.py` and `tests/scheduling/test_calendar_exception_overlay_cache.py`, derived from a set difference rather than absorbed | `doc002-e84ca1e32-compile-sweep.txt` |
| module origin | `e84ca1e32` | all 6 import targets resolve under this checkout's `src/` (6/6), not an installed copy | `doc002-e84ca1e32-module-origin.txt` |
| the flag's two suites together | `e84ca1e32` | `28 passed in 26.65s` | `doc002-e84ca1e32-targeted-suites.txt` |
| the same two files apart | `e84ca1e32` | `14 passed in 1.64s` (`tests/test_document_persistence.py`), `14 passed in 23.71s` (`tests/test_document_http_routes.py`), both `exit=0` | `doc002-e84ca1e32-targeted-per-file.txt` |
| document family + shared HTTP host | `e84ca1e32` | `268 passed in 100.06s` | `doc002-e84ca1e32-neighbour-suites.txt` |
| main's delta across *this* merge | `e84ca1e32` | `7 passed in 3.54s` over one file, `tests/scheduling/test_calendar_exception_overlay_cache.py` | `doc002-e84ca1e32-incoming-main-delta.txt` |
| suites covering main's merged code | `e84ca1e32` | `172 passed in 95.28s`, `MAIN_MODULES_CHANGED=1 MATCHED_TEST_FILES=1`, the derived set including main's new cache test | `doc002-e84ca1e32-main-code-neighbours.txt` |
| stylesheet parity pair | `e84ca1e32` | `tests 15 / pass 15`, `CSS_PAIR_EXIT=0` | `doc002-e84ca1e32-css-parity-rerun.txt` |
| `npm run typecheck` | `e36a3d7d8` | `TYPECHECK_EXIT=0` | `doc002-e36a3d7d8-typecheck.txt` |
| `npm run build` | `e36a3d7d8` | `BUILD_EXIT=0`; `5434139 bytes sha256 fed7671de0279c2619a6e236d5d83717da73ca64a94dc8487bd53c26549d52b0` — the same bytes and digest §4.6 built and §4.7 rebuilt, so the bundle the witnesses drove is this tree's | `doc002-e36a3d7d8-build.txt`, `doc002-e36a3d7d8-bundle-identity.txt` |
| `npm test` | `e36a3d7d8` | `CLIENT_EXIT=0 DURATION_MS=271749`, blocks tests 2241 / pass 2241 / fail 0 + tests 16 / pass 16 / fail 0 (two suites, never summed) | `doc002-e36a3d7d8-client-tests.txt` |
| e2e static precheck | `e36a3d7d8` | `DOC002_E2E_PRECHECK_PASS`, injected reader `3664` chars | `doc002-e36a3d7d8-e2e-precheck.txt` |
| served HTTP witness | `e36a3d7d8` | `checks=16 passed=16 failed=0`, `"tested_code_sha": "e36a3d7d8"` | `doc002-e36a3d7d8-served-witness.txt`, `doc002-e36a3d7d8-served.json` |
| browser page witness | `e36a3d7d8` | `Scenarios: 17 passed, 0 failed`, `4 PNGs`, `"gitHead": "e36a3d7d8e871316c61d3a4fe7cef2b829aadb48"`, `"testedCodeSha": "e36a3d7d8"`, empty `exceptions` and `consoleErrors` | `doc002-e36a3d7d8-browser-witness.txt`, `doc002-e36a3d7d8-documents-v26.json` |
| matrix, structural | `e36a3d7d8` | `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0`; the matrix blob is byte-identical to §4.7's, and the 2 rows that do not match their header are the ones already malformed on `7ecb56a1d` | `doc002-matrix-structure-check-e36a3d7d8.txt` |

**The two red page-witness attempts on `e84ca1e32`, and what their records do and do not say.** Their raw
transcripts are in this directory (`doc002-attempt-a-e84ca1e32-*`, `doc002-attempt-b-e84ca1e32-*`, copied
verbatim by `doc002-attempt-timings.py`, whose own record `doc002-attempt-timings.txt` is where the seconds
below come from), and the earlier reading of them — that the host was 4–8× slow
across the run — is not supported by the timestamps and is withdrawn here:

* attempt a stopped at scenario 05 with `ASSERTION_FAILED: authoritative revision after conflict undefined`,
  a median stamp of 5.2s across the four steps it timed, against 4.2s and 3.6s for the two green runs;
* attempt b passed 01–08 and then spent 23.8 s on the row-count wait for the type filter, against the
  harness's own 20 s budget and the same scenario's 6.2s in the green run on `e36a3d7d8`; its median for the
  whole run was 4.9s — 3.9x on that one step inside an otherwise ordinary run.
* under both red runs the served leg — same code, same server, no browser — was 16/16, and
  `apps/web/src` is one oid across every tree in the list, so the client bytes the red and green page
  runs drove are identical.

That leaves the two failures disclosed and unreproduced rather than explained. What was missing was the
ability to tell a late answer from a wrong one at the moment of the timeout: `renderRegister` in
`apps/web/src/workspace-documents.ts` draws *no rows* plus a "Reading project documents…" placeholder
while its fetch is in flight, so `length === 1` is false for two unrelated reasons.

**So the harness was made to speak, and only the harness changed.** On `e36a3d7d8`: 29 added and 8 deleted
lines in one file, routing the 8 row-count waits through a helper that prints the observed ids,
placeholder, notice and live filter values before rethrowing the same error; the other 12
`page.waitFor` calls are untouched, no assertion was widened and no budget was raised. Its scope is
measured (`doc002-e36a3d7d8-harness-scope.txt`): 0 python files, 0 files under `apps/web/src`, 1 under
`apps/web/e2e/`, with `src`, `tests`, both stylesheets, `package.json`, all three tsconfigs and the
matrix byte-identical to `e84ca1e32`; the only npm scripts naming that directory are test:e2e:preview / test:e2e:forms / audit:responsive, none of
them a DOC-002 gate leg. Because a wrapper that is dormant on a green run proves nothing by existing,
it was exercised against a stub page in both directions (`doc002-waitdiag-proof.txt`): the original
message survives, the diagnostic attaches only on timeout — `observed {"rows":[],"placeholder":"Reading project documents…","notice":null,"filters":["document-filter-type=evidence"…`.

`e84ca1e32` is the tree the code lands from and `e36a3d7d8` is the tree every leg above is stamped to; main had
reached `645fdb482` by the time attribution ran, and §4.9 records what the hosted run says about
that combination. The earlier rounds keep their own transcripts and their own witness records, and what
moves between sections is only a measured oid comparison — no figure is restamped to a head that did
not produce it.

**What the two matrix rows were checked against after the restamp.** `doc002-restamp-sixth.py` rewrites rows
121 and 140 of the matrix by reading each old literal out of the superseded round's own artifact
(`da113bea2`, kept in §4.5 as the earlier landing candidate) and each new literal out of the artifact of the
head that measured that leg, and it aborts when an old literal is no longer in the row; it applied 34
substitutions across 2 lines and left the matrix otherwise untouched. After it
`doc002-matrix-fig-verify.py` reports 64 figures with 0 unbacked and both rows still one line each;
`doc002-figure-verify.py` reports 143 audit figures all backed across 160 artifacts, with its `--selftest`
still refusing an invented figure, so the pass is not vacuous; `doc002-head-scope-verify.py e36a3d7d8` prints
`HEAD_SCOPE_OK blocks=3 figures=72`, and it admits `e84ca1e32`'s python figures into a block stamped to
`e36a3d7d8` only because `doc002-e36a3d7d8-harness-scope.txt` proves the 10 byte-identical areas listed
above — that tool's whole purpose is to refuse a mixed-head row without such a record. The structural check
on the restamped matrix gives `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0`. Two things
the restamp surfaced as row defects rather than as figure changes: the bundle was quoted path-first
(`main.bundle.js` then its size), a word order no `ls -la` transcript prints, since there the path follows the
size, so both rows now print `dist/web/src/main.bundle.js` = 5434139 bytes as the record does; and §4.4's
`1,358 lines apart` was arithmetic on two hunk positions that nothing printed, so it is derived into
`doc002-css-hunk-gap-recheck.txt` from the round-4 attribution's own `@@` headers — `1,358 = 10955 − 9597`,
the same gap on both stylesheets — and that file also records why it cannot be re-measured here: the sixth
round's deltas share no path, so no stylesheet hunk pair exists on it.

### 4.9 Hosted CI on the pushed sixth-round head `4fbb78527`

- The watcher ran on that head alone (`doc002-ci-4fbb78527.txt`, closed `watch_done_utc=2026-12-14T17:16:31Z
  ALL_GREEN`); the rollup is `doc002-ci-record-4fbb78527.txt`: `checks_seen=11
  not_green=0`, commit-status rollup `success`. The slowest legs were
  `test (3.11)` at 13m47s and `test (3.12)` at 10m41s.
- Only this branch's own Vercel project reported a commit status on this head
  (`Vercel – cubi-web-preview` = success, "Deployment has completed"). The two foreign Vercel contexts
  discussed in §4.6's note are absent here as they are on main's own heads, which is why they are recorded as
  project state and not as a gate for this unit.
- This head is the one §4.8's numbers were stamped to, so the hosted result confirms the sixth round rather
  than the head this unit lands on: main moved again while it ran, and §4.10 is the round that answers it.

### 4.10 Seventh combined tree `8195bc7d4` — every leg re-run on one head

**Why the round exists.** `origin/main` advanced to `20822fcde` — 7 commits past the level
§4.8 was witnessed on, of which 90 files belong to main's side of this merge against 189 on
this branch's side of the same base. The two deltas share `apps/web/public/styles.css` and `apps/web/styles.css` — the published stylesheet copy and
its source, which is precisely the
pair the two stylesheet-parity suites compare byte-for-byte. Main's side also moved 3 files under
`src/`, 10 under `apps/web/src`, 0 under `tests/` and 74 under `docs/`.
So nothing from §4.8 is carried: every leg below re-ran on this one head, which removes the split that made
§4.8 need an oid table to say which figure belonged to which commit.

**The merge identity.** `8195bc7d4` has parents `4fbb78527` (the branch) and `20822fcde` (main) over
merge-base `de97d2fff`. `git merge-tree` exited `0`, its conflict list is `[empty]`, and the
tree it wrote — `2bc02daebc5d2d0aab183e166c00e7e1ef98f208` — is the commit's own tree, printed independently in
`doc002-8195bc7d4-tree-merge-and-carry.txt` and `doc002-mergegate-8195bc7d4-hunk-attribution.txt`. The landing
content was again predicted before it existed. The thirteen non-docs files this unit carries are unchanged in
count and identity (`count=13` in the carry record); the matrix differs from `e36a3d7d8` only
because of the branch's own restamp commits `4fbb78527` and its parent — main did not touch the matrix
between `de97d2fff` and `20822fcde` (`tests/` and the matrix blob are byte-identical on both sides,
so the merge had one author there). Both stylesheets now sit at blob `0f26eb9db4fc6c46cf9813a4a8869c5f7de1c81d` on this head.

**Python legs on `8195bc7d4`** (`doc002-8195bc7d4-*.txt`, produced by the same runner as §4.8's so the figures are
comparable): compile() sweep `COMPILE_SCANNED=96 COMPILE_FAILED=0 COMPILE_DELETED=0`; the flag's two suites `28 passed in 16.59s` together and
`14 passed in 1.02s` / `14 passed in 14.85s` apart; document-family and shared-HTTP-host neighbours `268 passed in 164.26s`;
main's incoming test delta over this merge is no merged-in python test delta (main changed 0 files under `tests/`); the suites covering main's merged code report
`MAIN_MODULES_CHANGED=3 MATCHED_TEST_FILES=3` and `165 passed, 3 skipped in 114.42s` — main changed `scenario_api.py`, `scenario_merge.py`, `scenario_repository.py`, and the leg's file list is
checked against `git ls-files tests/**/test_scenario_*.py`
for set equality rather than against a name-per-module mapping the script does not implement; stylesheet-parity
pair alone `tests 15 / pass 15 / fail 0` (`CSS_PAIR_EXIT=0`).

**Client legs and both witnesses on the same head.** `npm run typecheck` `TYPECHECK_EXIT=0`; `npm run build`
`BUILD_EXIT=0` with `dist/web/src/main.bundle.js` = 5459558 bytes / sha256 `235405a345062896a66daa68bd731493322352bbd618551dd063b99442c3ebcf`, which
necessarily differs from §4.8's bundle because the stylesheet inputs moved — the identity transcript reports
`BUILD_MATCHES_WITNESSED=NO` rather than quietly dropping the comparison. `npm test`
`CLIENT_EXIT=0 DURATION_MS=630804` with block 1 `tests 2258` / `pass 2258` / `fail 0` /
`duration_ms 452789.5197` then block 2 `tests 16` / `pass 16` / `fail 0` /
`duration_ms 3211.754`, reported separately and never summed. Served HTTP witness
`checks=16 passed=16 failed=0` on port 4192 (`doc002-8195bc7d4-served-witness.txt`, `doc002-8195bc7d4-served.json`,
`"tested_code_sha": "8195bc7d4"`); page witness `Scenarios: 17 passed, 0 failed` on port 4193
(`doc002-8195bc7d4-browser-witness.txt`, `doc002-8195bc7d4-documents-v26.json`, `"testedCodeSha": "8195bc7d4"`,
`"gitHead"` starting `8195bc7d4`) with 14 captures listed in that JSON's `screenshots` array, of which the 4 the
matrix row names are kept head-stamped beside this audit. Empty
`exceptions`, `consoleErrors` and `apiFailures`. Static e2e pre-flight `DOC002_E2E_PRECHECK_PASS`. Matrix structure on
this head: `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0` (`doc002-matrix-structure-check-8195bc7d4.txt`).

### 4.11 Both matrix rows re-stamped onto the seventh head; the docs commit that carries them `4d5e7cd5c`

The two DOC-002 rows still carried §4.8's figures, which are stamped to two different commits — python legs on
`e84ca1e32`, client legs and both witnesses on its harness child `e36a3d7d8` — while §4.10 measured everything on
one head. `doc002-restamp-seventh.py` rewrote rows 121 and 140
from the seventh round's artifacts: 21 distinct figure substitutions covering 41 occurrences across
the two rows, each old literal read out of the round-6 transcript that produced it and each
new one out of `doc002-8195bc7d4-*.txt` or the JSON beside it, with refusals wired for an old form missing from both
rows, a witness JSON naming another head, a conflicted merge, and an old head still referenced outside the
kept-rounds list. The history row's merge sentence was rebuilt from
`doc002-mergegate-8195bc7d4-hunk-attribution.txt` and `doc002-8195bc7d4-tree-merge-and-carry.txt` in the same run —
merge-base `de97d2fff`, main's `7`-commit advance of `90` files against this branch's `189`, the two
deltas sharing `apps/web/styles.css` and its published copy `apps/web/public/styles.css`, and the predicted tree
`2bc02daebc5d2d0aab183e166c00e7e1ef98f208` equal to the commit's own — and the run's stdout is kept as `doc002-restamp-seventh-output.txt` rather
than paraphrased.

What the rows now print, re-checked after the substitution rather than before it: the served witness
`DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0` on port 4192 stamped with the JSON's own
`"ran_at": "2026-12-14T17:46:44.956373+00:00"`, and the page witness `Scenarios: 17 passed, 0 failed` on port
4193 over the 14
captures its JSON lists — of which 4 are kept head-stamped beside this
audit (`4d5e7cd5c`'s own copies of `13-documents-1280x720-fa`, `14-deliverable-flagged`, `15-deliverable-unset` and
`16-deliverable-filters`).

Three verifiers ran against the restamped working copy, and their output is in the bundle:
`doc002-figure-verify.py` → `DOC002_FIGURES_ALL_BACKED`, whose `--selftest` feeds fabricated probes through the
same matcher and prints `SELFTEST_PASS: invented figures are rejected`
(`doc002-verify-figure-7b.txt`);
`doc002-matrix-fig-verify.py` → `MATRIX_DOC002_FIGURES total=60 unbacked=0` on `line_lengths [5075, 7015]`
with the multi-line guard active; `doc002-head-scope-verify.py 8195bc7d4` → `HEAD_SCOPE_OK head=8195bc7d4 blocks=3 figures=69`, i.e. the audit section and
both rows read only figures present in `8195bc7d4`-stamped or declared-neutral artifacts, and its selftest rejects
the previous head's witness timestamp. The rows are 5075 and 7015 characters apiece, so the
table's shape also had to survive: `doc002-matrix-structure.py`
counts cells outside inline code spans and reports `problems_on_this_head=2 introduced_by_this_merge_or_this_unit=0` for the docs commit `4d5e7cd5c`
(`doc002-matrix-structure-check-4d5e7cd5c.txt`). A docs commit cannot record the structure check of its own content,
so this section names the commit whose blob was analysed and the artifact lands in the next docs commit — the
same self-reference the docs-scope paragraph above states for `doc002-docs-scope-vs-8195bc7d4.txt`. That scope
measurement was taken again after the restamp and reads `52` files under `docs/`, 0 outside it,
with the `src` and `apps` subtrees unchanged at `ac8a1a187` and `315e01631`.

### 4.12 Eighth combined tree `0a9dc786f` — main moved again, and what that delta could and could not touch

**Why the round exists.** While §4.11's rows were being pushed, `origin/main` advanced twice more:
`7bd916635` (WS-009, RTL/LTR across windows, menus, dialogs, context menus and empty/error states,
PR #2459) and `a9e6ad7dd` (SC-28, corpus addresses for the eighteen Engineering plural citations,
PR #2462). `gh pr view 2446` answered `mergeable=CONFLICTING` with `mergeStateStatus=DIRTY` at
20:12Z on the head still published there (`3f73a6eeb`; the same call nine minutes later returned
`UNKNOWN` while GitHub recomputed against the new main — `doc002-pr2446-mergeability.txt`), and the
matrix showed a real content collision: WS-009
edits the same two parity stylesheets this unit edits and the same §2.1 table this unit writes a row
into. The merge-chase law therefore applies again — merge, resolve, re-measure whatever the delta
moves — rather than landing onto a stale base.

**The merge identity.** `0a9dc786f` has parents `d690baf6b` (branch) and `7bd916635` (main) over
merge-base `20822fcde`. `git merge-tree` exited 0 with the predicted tree `166cb504…`, and the real
merge commit's tree is the same object (`doc002-0a9dc786f-tree-merge-and-carry.txt`). One file
conflicted: `v26-window-traceability-and-acceptance-matrix.md`, at the §2.1 insertion point, because
both sides appended a dated row after the same line. It was resolved by verbatim union — the DOC-002
row first, WS-009's after it — and no body line was rewritten (`doc002-eighth-merge-resolution.txt`
records the conflict list and the ordering rule). Both stylesheets auto-merged to one blob,
`f71c695ec58102fc1c39c132385c0dbb0585d5da`, and the published copy is byte-identical to its source,
which is the assertion the parity pair exists to make.

**What the delta moves and what it cannot.** main's side of this merge is 248 files, 243 of them under
`docs/`. Non-docs: `apps/web/styles.css`, `apps/web/public/styles.css`,
`apps/web/e2e/page-setup-v26.mjs`, `apps/web/e2e/localization-rtl-v26.mjs` and
`apps/web/src/workspace-presentation-css.test.ts`. So `src/` moved by 0 files and `tests/` by 0 files:
the subtrees stay `ac8a1a187c9f48b049284219ad2b8734e91eb8ba` and `a831dbc05b7c302e5455d679e4c3c935b169111c`
from `8195bc7d4` to `0a9dc786f`. That is a measurement, not an assumption, and it is what lets the four
hosted python legs and the served HTTP witness of §4.10 carry into this round instead of being re-run —
stated here rather than reused quietly.

**Re-measured legs on `0a9dc786f`.**
`npm run typecheck` `TYPECHECK_EXIT=0` with `head_tree=166cb50465879933baca31da5ff13d3f8eb4d24e`
printed in the same transcript; `npm run build` `BUILD_EXIT=0` with
`dist/web/src/main.bundle.js` = 5459558 bytes / sha256
`235405a345062896a66daa68bd731493322352bbd618551dd063b99442c3ebcf` — the same digest §4.10 recorded,
because stylesheets are not inputs of that bundle; `STYLES_SAME_AS_SEVENTH=NO` in the same transcript,
because they are inputs of the served CSS. The stylesheet-parity pair alone: `tests 16 / pass 16 /
fail 0`, `CSS_PAIR_EXIT=0`, `duration_ms 13509.4167` (`doc002-0a9dc786f-css-parity.txt`). The served
HTTP witness re-ran on this head too: `DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0`
(`doc002-0a9dc786f-served-witness.txt`, `doc002-0a9dc786f-served.json`).

**The client suite is carried on a per-blob proof, not on the subtree oid.** Here the subtree argument
does not reach: `apps` moved, because `apps/web/src` holds the changed parity test. So the suite's own
inputs were enumerated (`doc002-0a9dc786f-client-carry.txt`): `apps/web/src` contains 416
`.ts`/`.tsx` files on both heads and `git diff --raw` between the heads lists exactly one changed
blob — `bb4512f0d` to `9f03e8c8c`, `apps/web/src/workspace-presentation-css.test.ts` — while
`package.json`, `package-lock.json`, `tsconfig.json`, `tsconfig.test.json`, `preview-server.mjs` and
`preview-server.test.mjs` are each `IDENTICAL`. The three blocks `npm test` runs (`tsc -p
tsconfig.test.json`, `tsx --test src/*.test.ts`, `node --test preview-server.test.mjs`) therefore had
one moved input between them, and that input's own block is the parity pair, re-run above at 16/16/0.
§4.10's `CLIENT_EXIT=0 DURATION_MS=630804` with its `2258 tests / 2258 pass / 0 fail` and `16/16`
blocks is carried on that evidence and named as carried; the ten-minute suite was not re-run to dress
up the round.

**The CSS delta is scoped, and that was checked rather than assumed.**
`git diff --numstat 8195bc7d4 0a9dc786f -- apps/web/styles.css apps/web/public/styles.css` is `19 0`
for each file, and `git diff -U0` shows exactly one purely additive hunk per file at
`@@ -3753,0 +3754,19 @@`. Every added selector is scoped to
`.cp-desktop-dialog[data-desktop-dialog="shortcuts"]`. Grepping the added lines for `register`,
`table-wrap`, `issue-filters`, `details` or `main` returns nothing, and the Documents window is not a
shortcuts dialog, so the cascade that reaches `.cp-register-table-wrap` is identical on both heads.
`apps/web/e2e/page-setup-v26.mjs` moved by 5 inserted and 3 deleted lines, all inside one comment that
re-points `styles.css` line numbers (`11005` to `11128`, `3796` to `3815`).

**Hosted CI on the pushed seventh-round docs head `3f73a6eeb`, taken to its final number.**
`doc002-ci-record-3f73a6eeb.txt`: `checks_seen=10 not_green=2`. The two reds were the shared
`web` job and the Vercel context; all four python legs, the postgres leg and all four typecheck legs
passed. The `web` failure was `WAIT_TIMEOUT: schedule flyout opens` in
`apps/web/e2e/preview-e2e.mjs`, i.e. the 20 s `Page.waitFor` on `[data-nav-flyout]` — a control this
unit never edits, since `data-nav-flyout-toggle` is referenced only by that e2e script (§5 of the
attribution). Two things settled it. First, the tested merge of the red run is `8010198037` =
`37eee7752` + `3f73a6eeb`, whose `merge-tree` prediction is `d79770a6…`, and its `src`, `apps`,
`tests`, `apps/web/src`, `styles.css`, shell and `preview-e2e.mjs` oids are identical to the green
tested merge `4fd90234…` (`20822fcde` + `4fbb78527`, tree `2bc02dae…`) that passed the same step 90
minutes earlier; only `docs/` differs (`2cc778f3…` vs `fa92052f…`). Second, main's own
`7bd916635` failed the same assertion at 18:39:33Z and passed it at 19:05:07Z with no code change at
all. The remedy allowed by the charter was then applied — `gh run rerun 49360679346 --failed`, twice —
and attempt 3 (`job 151937801004`) reported `web pass 6m3s` on that same tested merge, leaving
`checks_seen=10 not_green=1` (`doc002-ci-record-3f73a6eeb-attempt3.txt`,
`doc002-ci-3f73a6eeb-attempt3.txt`) with the single remaining red being the Vercel plan-level refusal
("Cannot deploy from a private GitHub organization repository on the Hobby plan", no Ready preview
behind it), recorded as project state per the owner's standing instruction. No workflow file,
repository setting, or test was edited anywhere in this round.

**The page witness did not complete on this head, and four attempts are on record.** Attempt 1
(`doc002-0a9dc786f-browser-witness.txt`) stopped at scenario 11 with
`WAIT_TIMEOUT: document register settled`; attempt 2
(`doc002-0a9dc786f-browser-witness-rerun.txt`), started with the host at 0.49 GB free, passed 11 and
12 and stopped at 13 with `ASSERTION_FAILED: the register has no layout box at 1280x720`; attempt 3
(`doc002-0a9dc786f-browser-witness-rerun2.txt`), the first one that gated before launching Chromium,
stopped at scenario 03 with `edited revision undefined`. Each of the three JSONs carries
`gitHead=0a9dc786f5ab4f71764a19adb4b2e57985c153dc`, `exceptions=0 consoleErrors=0 apiFailures=0`, and
the server log answers all 29 `GET /api/projects/preview-rps-01/documents` calls with 200 and no 5xx
(`doc002-0a9dc786f-browser-witness-attempt1.txt` sections 1-8). Three failures at three different
scenarios on byte-identical bundle, HTML and register cascade is a capacity signature, not a content
one. The host census says the same: five foreign `construction_pm.preview` servers, four foreign
`preview-full.mjs` ports and another clone's `npm run build` -> esbuild chain resident while this
unit's runs were mid-scenario. A fourth attempt (`doc002-eighth-browser-gated.sh`, `TAG=rerun4`,
`MIN_FREE=2.5`, two consecutive qualifying probes, 36 rounds) never passed its gate: free RAM read
2.03 GB then 1.41 GB in the same minute, and the runner shell was stopped at its 25-minute harness
limit while still probing, so no `rerun4` transcript exists. That gap is recorded as a gap rather
than as a `GATE_NOT_MET` line the script never printed. One defect in that runner is worth naming:
its `Get-CimInstance -Filter "Name=''python.exe''"` clause is a malformed WQL string once bash quoting
is resolved, so every probe printed `PYTHON=0` while foreign python servers were alive. The gate
condition itself was `FREE_GB` and `BUSY_NODE`, both of which were read correctly, so no run started
on a false pass; the python column simply proved nothing, and the attempt-1 census that does back the
contention claim was taken separately.

**Why the two rows are still stamped to `8195bc7d4`.** A row moves only to a head whose own transcripts
say what the row prints. Nothing was loosened to make this head reach 17/17 — no wait, no selector, no
scenario was edited — so the rows keep the `8195bc7d4` stamp, §4.10's witness figures stay there, and
this round's re-measured legs are recorded above with their own transcripts. The three failed runs'
captures were parked under `failed-run-captures-0a9dc786f/` and the dated evidence directory restored
to `8195bc7d4`'s blobs, because the witness's copy step renames whatever pixels are already in that
directory — shipping them under an `0a9dc786f` name would have stamped stale captures to a head that
never produced them.

**The next combination was measured, and it owes no local merge.**
`gh pr view 2446` reports the conflict against the head that is actually published (`3f73a6eeb`), which
is one docs commit behind `d690baf6b` and predates the WS-009 resolution above. Against this line the
next step is clean: `git merge-tree --write-tree 0a9dc786f a9e6ad7dd` exits 0 with predicted tree
`3fbad2c7119621ec367e85c706ef343318631c2b` and zero conflicted files over merge-base `7bd916635`
(`doc002-ninth-merge-prediction.txt`, `doc002-pr2446-mergeability.txt`). That combination touches 34
files, 27 of them `docs/`, and exactly 7 non-docs: `src/construction_pm/scenario_merge.py`,
`tests/test_scenario_merge.py`, `tests/test_scenario_http_routes.py`, `apps/web/src/scenario-api.ts`,
`apps/web/src/scenario-api.test.ts`, `apps/web/src/scenario-merge-dialog.test.ts` and
`apps/web/e2e/projects-scenario-menu-state-e2e.mjs`. All 17 files this unit's figures are read from are
`IDENTICAL` between `0a9dc786f` and that predicted tree — both stylesheets at `f71c695ec581…`,
`page-setup-v26.mjs`, `documents-v26.mjs`, `preview-e2e.mjs`, `workspace-desktop-shell.ts`,
`workspace-documents.ts` and its test, the parity test, `document_api.py`, `document_application.py`,
`document_persistence.py`, `project_lifecycle_routes.py`, `test_document_http_routes.py`,
`test_document_persistence.py`, `tests/integration/test_document_postgres_live.py` and the matrix at
`9b7317a63ccc…` — and the artifact prints `doc002-authored_commits_touching_it=0` for each of the
seven, because `scenario_merge.py` reaches this branch only through SC-25's squash `c8352907c`.
So a ninth local merge would re-measure nothing: it is a landing target, not a measurement. The sentence
this paragraph ended with was written before `486c79486` landed, and it named `3fbad2c71…` as that target;
the target is now whatever `git merge-tree` predicts against main at merge time, which after CB-32 is
`f3a1270039ce…`. §4.13 records the re-measurement on that tree and the landing proof against it.

### 4.13 Tenth combined tree `e83f19e0a` — the first merge that moves a file this unit reads, and every leg re-measured on it

**Why the round exists.** `486c79486` (CB-32 "Edit > Dissolve", PR #2461) landed on main after
`a9e6ad7dd`, and unlike WS-009 and SC-28 it edits a file this unit's own figures are read from:
`apps/web/src/workspace-desktop-shell.ts` goes from blob `194867969c4b5850bf90e803b25331bfd8e90304` to
`5b51cae0d434544e2c39085800973cb01f85bb4a`. That file is in the 17-input list §4.10 stamps the rows
against, so carrying the client-side legs again would have been the dishonest option. `doc002-tenth-merge-identity.txt`
is the round's identity record and it is where the "one of 17" figure comes from.

**Merge identity.** `git merge-tree --write-tree 2cfc6892a 486c79486` reports rc=0, zero CONFLICT lines,
tree `f3a1270039ce02991b0bc966b8b955bb47a1ea9c` over merge-base `7bd916635`; the merge commit `e83f19e0a`
(parents `2cfc6892afd8f249c7cebaca4ee1a443e886a315` + `486c794861236a5d2b492a67435aeeef747acec5`) has that
same tree, `TREE_EQUALS_MERGE_TREE_PREDICTION=YES`. One honesty note, printed in the artifact itself: this
merge-tree was computed *after* the merge, not filed before it, so the label says when it ran. Both
parents are pushed commits, so it is the same computation an advance prediction would have been.
Against §4.12's ninth prediction `3fbad2c71…` the areas `src`, `tests` and `apps/web/e2e` are identical —
SC-28's contribution landed untouched — while `apps`, `apps/web/src` and `docs` differ by CB-32's own
18 files. §4.12's closing sentence named `3fbad2c71…` as the squash target; that was written before
`486c79486` existed and the amended sentence now points at the live prediction instead.

**What the delta reaches.** `a9e6ad7dd..486c79486` is 18 files, 8 non-docs and 10 docs. Of the 17 files
this unit's figures are read from, 16 are `UNCHANGED_BY_CB32` and one is `MOVED_BY_CB32`, the shell file
above; `inputs_moved_by_cb32=1 of 17`. Both stylesheets stay at `f71c695ec581…`, the matrix stays at
`9b7317a63ccc…`, the e2e scripts and every python document file stay where §4.10 put them. So the legs
whose inputs are the untouched files could have been carried again on the same argument §4.12 makes; they
were re-run anyway because the one moved file is a client-source file that the build, the bundle and the
client suite all consume, and running the pair costs seconds next to the argument.

| leg | command | result on `e83f19e0a` | transcript |
| --- | --- | --- | --- |
| typecheck | `npm run typecheck` (apps/web) | `TYPECHECK_EXIT=0`, `head_tree=f3a127003…` | `doc002-e83f19e0a-typecheck.txt` |
| build | `npm run build` | `BUILD_EXIT=0`; `main.bundle.js` 5464559 bytes, sha256 `0fb9cc81de961e3ffac14049372eed10ca0ba9d4471a14b120bbfed73a3afb5b`; `STYLES_SAME_AS_EIGHTH=YES`, `STYLES_SAME_AS_SEVENTH=NO`, `BUNDLE_MATCHES_EIGHTH=NO` — the bundle must differ, the shell file it bundles is the moved one | `doc002-e83f19e0a-build.txt` |
| stylesheet parity pair | `npx tsx --test src/workspace-modal-register-css.test.ts src/workspace-presentation-css.test.ts` | `tests 16`, `pass 16`, `fail 0`, `CSS_PAIR_EXIT=0` | `doc002-e83f19e0a-css-parity.txt` |
| served HTTP witness | preview server on port 4196, fresh sqlite `doc002-witness-served-tenth.sqlite3`, then `doc-002-served-witness.py` | server ready after 5 s; `DOC002_SERVED_SUMMARY checks=16 passed=16 failed=0`, `SERVED_EXIT=0`; host free RAM read 0.45 GB at the end of the leg | `doc002-e83f19e0a-served-witness.txt`, `doc002-e83f19e0a-served.json` |
| client suite | `npm test` | `CLIENT_EXIT=0 DURATION_MS=309288`; block 1 `tests 2266`, `pass 2266`, `fail 0`, `duration_ms 199811.0619`; block 2 `tests 16`, `pass 16`, `fail 0`, `duration_ms 669.9087` — two blocks, never summed | `doc002-e83f19e0a-client-tests.txt` |

The suite is eight cases bigger than §4.10's `2258`, and the arithmetic closes on main's own files rather
than on anything this unit touched: WS-009 added one registration to `workspace-presentation-css.test.ts`
(the single moved blob §4.12's carry block names) and CB-32 adds seven, six of them the top-level clauses
of the new `activity-dissolve.test.ts`. That is 2258 + 1 + 7 = 2266.

**Hosted CI on the published head `2cfc6892a`, and the one red context.** `doc002-ci-record-2cfc6892a.txt`
reports `checks_seen=10 not_green=1`. Nine are green: `postgres`, `test (3.11)` 21m59s, `test (3.12)`
14m55s, `test (3.13)` 12m10s, `typecheck (apps/client-sync)` 48s, `typecheck (apps/desktop)` 42s,
`typecheck (apps/mobile)` 39s, `typecheck (apps/web)` 1m41s, `web` 6m9s. The tenth,
`Vercel – cubi-web-preview`, fails with "Cannot deploy from a private GitHub organization repository on
the Hobby plan" and an `?upgradeToPro=` URL. `doc002-ci-vercel-attribution.txt` proves that red is
account state rather than this branch: the same context was *green* on this unit's own earlier head
`4fbb78527` at 17:12:01Z with a completed deployment URL, turned red from 18:29:52Z onward across two
heads and many polls, and reports the identical refusal text on PR #2463 (line 4, a docs branch) and
PR #2416 (line 2, branched 2026-12-12, none of this unit's commits) — under a second Vercel account on
top of it. Clearing it would mean changing the Vercel plan or the repository visibility, which is a
settings change made to turn a check green, so the block is documented instead and the gate rests on the
nine green contexts plus the local legs. GitHub's own read of the PR is
`{"mergeable":"MERGEABLE","mergeStateStatus":"UNSTABLE"}`, where UNSTABLE is GitHub's label for a
non-passing check, not a conflict.

**What this head does not re-stamp.** The page witness is deliberately absent from the tenth round: no
browser leg starts on a host that just read 0.45 GB free during a python request loop, and §4.12 records
why three attempts and a gated fourth produced nothing usable. The two matrix rows therefore keep their
`8195bc7d4` stamp and §4.10's figures; what `e83f19e0a` adds is the knowledge that the merge which moved
a measured input left every leg that consumes it green, and a served witness that is now 16/16 on three
different heads. The landing proof below is stated against `e83f19e0a`'s tree.

One bookkeeping line, because the file is shared by name: `doc-002-served.json` is whatever the last
served run wrote, and this round's run rewrote it to `"tested_code_sha": "e83f19e0a"`, `"port": 4196`
with documents `DOC-W26-PLAIN-211447` / `DOC-W26-FLAG-211447`. Every earlier capture keeps its own
per-head copy (`doc002-0a9dc786f-served.json`, `doc002-8195bc7d4-served.json`), so a reader who wants
§4.10's page-witness input takes the named file, not the shared one. The browser captures — the PNGs and
`documents-v26.json` — remain `8195bc7d4`'s, exactly as §4.12 explains.

**A verifier defect this round found, because it changes what earlier green runs meant.** Re-running
`doc002-head-scope-verify.py` for §4.12 turned up three figures that had been accepted as backed and no
longer were. The cause was the tool's own saved logs: `doc002-verify-figure-7b.txt`,
`doc002-verify-headscope-7b.txt` and `doc002-verify-matrix-7b.txt` carry no head in their names, so the
corpus rule admitted them into every section's scope, and they quote the figures they had checked —
including another head's witness timestamps. A proof tool that reads its own transcripts can certify
anything, which is the vacuity failure mode §4.4 was written to avoid. The three logs are now refused as
backing, and per-head logs are named for the head they verify (`doc002-e83f19e0a-verify-headscope.txt`,
`doc002-0a9dc786f-verify-headscope-r2.txt`, `doc002-8195bc7d4-verify-headscope-r2.txt`). Two of the three
newly-unbacked figures in §4.12 are GitHub run ids quoted from the ancestor head `3f73a6eeb`'s CI
attribution; rather than loosen the rule for prose, the tool gained an ancestry clause that is proved by
`git merge-base --is-ancestor` — the negative control with a non-ancestor head returns ANCESTRY_FAIL, and
the built-in selftest, which failed before the fix, passes after it. With both rules in place the three
sections come back `HEAD_SCOPE_OK`: `8195bc7d4` over 69 figures and three blocks, `0a9dc786f` over 13,
`e83f19e0a` over 14. Nothing in a row or a cell moved; the figures themselves are unchanged.

### 4.14 Landing of #2446, and the CI record on `b4995e116`

**The squash was predictable before it happened.** `origin/main` had not moved since CB-32 (`486c79486`),
and the unit's branch had that commit as an ancestor (`main_is_ancestor_of_pr_head=yes`, merge base
`486c79486`), so `git merge-tree --write-tree b4995e116 486c79486` returned rc=0 with zero conflict lines
and printed `26a389dc026dff3b81dfa6d2af335f8779850b99`, which is also `b4995e116^{tree}`. A squash-merge
recomputes exactly that combination, so the landed tree was known in advance; the prediction and both
checks are filed in `doc002-pr2446-preland-prediction.txt`, written before the merge ran, not after it.

**Hosted CI on the head that landed.** `doc002-ci-record-b4995e116.txt` reads `checks_seen=10 not_green=1`:
`postgres` 2m0s, `test (3.11)` 14m11s, `test (3.12)` 14m1s, `test (3.13)` 15m50s, four typecheck jobs
(`apps/client-sync` 54s, `apps/desktop` 40s, `apps/mobile` 39s, `apps/web` 1m57s) and `web` 4m36s all
pass, and the only red is `Vercel – cubi-web-preview`, the same Hobby-plan refusal §4.13 attributes for
`2cfc6892a` — green on this unit's own `4fbb78527` at 17:12:01Z, red from 18:29:52Z with no client-facing
change between the two, and reporting the identical refusal text on PR #2463 and PR #2416, neither of
which carries these commits (`doc002-ci-vercel-attribution.txt`). Clearing it means changing the Vercel
plan or the repository visibility, which is the owner's call and not a step this unit may take to go
green, so the block stays documented as project state. `gh pr view` for the PR at merge time reads
`mergeable=MERGEABLE`, `mergeStateStatus=UNSTABLE`, which is that one red context and nothing else.

**The merge.** PR #2446 was squash-merged at 2026-12-14T21:55:54Z as
`f4443d5b72cd4a0c3cd0abdfb45367fa90b176eb`, subject "DOC-002: identify a work product as a deliverable
(matrix row 121) (#2446)". Nothing was pushed to `main` directly and nothing was force-pushed. The four
CI-record artifacts and the landing proof below could not ride that commit — a docs-only commit on top of
it would have restarted the hosted suite for evidence files — so they are carried on the landing-record
branch instead, and that choice is stated here rather than left to inference.

**Landing proof.** `doc002-landing-proof.txt` records, against `origin/main` at the moment it was read:
`landed_tree=26a389dc026dff3b81dfa6d2af335f8779850b99` equal to the pre-merge prediction
(`TREE_EQUALS_PREDICTION=YES`); `src` = `eded65e04088371116bb6e00358d9129a066099c` and `apps` =
`aebe72725c609028dfa94125db66343e00a94e16` identical across the witnessed tenth head `e83f19e0a`, the PR
head `b4995e116` and landed main; 13 of 13 code blobs identical between `e83f19e0a` and main, 19 of 19
docs blobs identical between `b4995e116` and main, and `non_docs_paths_in_the_docs_delta=0`.
`pr_head_is_ancestor_of_main=no` is what a squash does to history, which is precisely why the claim is
carried by tree equality instead of ancestry. Both controls ran in the same pass: the planted mismatch
reports the witnessed tree `f3a1270039ce…` against the predicted `26a389dc02…` (so the equality line can
fail), and the discrimination control finds 13 of 13 code files changed against the pre-unit base
`25f96e7ee` (so "identical" cannot come from a comparator that sees nothing), with `README.md` as the
untouched-file negative control. Behaviour markers on the landed tree: `document_persistence.py` carries
20 deliverable lines, `http/project_lifecycle_routes.py` 10 deliverable and 6 workbook lines.

**What the landing does not change.** No row moved status. The register row and the §2.1 history row keep
their `8195bc7d4` stamp because no browser leg ran on the tenth head (0.45 GB free at the end of the
served witness on `0a9dc786f`, §4.13), the unit stays WIRED_WRITE rather than VERIFIED, decisions D1-D6 in
§5 remain the owner's, and VERIFIED still requires the owner's click on a deployed Preview.

## 5. Decisions left to the owner

The row stays **WIRED_WRITE**, not VERIFIED: the behaviour is implemented and witnessed end to
end, but each reading below is a judgement Help does not settle, so it is recorded rather than
buried.

- **D1 — reference-import records stay non-deliverable.** `p6_code_reference.py:824-827` describes
  the flag for DOC-001's imported reference catalogue, and the generated client copy carries the
  phrase. The one other place in the product tree that builds a `DocumentRecord` —
  `src/construction_pm/importing/reference_enterprise.py:486` — passes no `deliverable`, so an
  imported work product arrives unmarked through the dataclass default rather than through a rule
  nobody wrote. If the owner wants reference-imported work products to arrive pre-marked, that is a
  mapping change in the importer, not a change to this field's default.
- **D2 — "All" is the absence of the parameter.** The wire filter is `deliverable=true` or
  `deliverable=false`, never `deliverable=all` or `deliverable=`. The alternative (an explicit
  third value) is friendlier to a hand-written URL but makes "no filter" and "filter to false"
  distinguishable only by a string the server must special-case; the register's other selectors
  already work this way, so the page and the API agree.
- **D3 — a non-boolean flag is a bad request, not a coercion.** Help gives the checkbox two states,
  so `"yes"`, `1` and `"true"` are refused with the register's existing 400
  `DOCUMENT_REQUEST_INVALID` instead of a new code. A stricter contract could name the field
  (`INVALID_DOCUMENT_DELIVERABLE_FLAG` is the internal code that surfaces as that 400); a looser one
  would accept JSON-ish strings. The unit tests pin the refusal in both stores.
- **D4 — a status transition cannot restamp the flag.** The route rebuilds the record from the
  stored value (`bool(current.get("deliverable", False))`) and ignores a contradicting flag in the
  transition body. The alternative — letting the transition body win — would make 25376-25379's
  *status* silently overwrite 17308's *flag*, which the two passages read as independent.
- **D5 — the flag carries no due date, owner or completion.** 17308-17309 says a deliverable is
  "delivered to the end user or customer at the end of the project", which invites a date and a
  receipt. Help puts those in other features (transmittals, activity association), so this row
  claims the boolean only.
- **D6 — nothing else keys off the flag.** No approval gate, no WBS link rule, no report filter is
  wired to it here. It is stored, shown, filtered and preserved; a downstream capability that
  wants it is its own row.

## 6. Reproduction

Backend, from the checkout root (`PYTHONPATH=$ROOT/src`, interpreter
`Documents/cubi-ci-tools/Python313/python.exe`):

```
python -m pytest -q -p no:cacheprovider tests/test_document_persistence.py tests/test_document_http_routes.py
python -m pytest -q -p no:cacheprovider tests/test_document_api_v1.py tests/test_document_application_reads.py   tests/test_document_sqlite_store.py tests/test_document_search.py tests/test_document_retention.py   tests/test_document_binary_storage.py tests/test_document_backup_consistency.py tests/test_document_ocr.py   tests/test_document_ocr_pipeline.py tests/test_document_scan_and_object_storage.py tests/test_document_scan_http.py   tests/test_document_storage_reconciliation.py tests/test_preview_documents.py tests/test_project_lifecycle_http_routes.py
```

Client, from `apps/web`: `npm run typecheck`, `npm run build`, `npm test` (which is
`tsc -p tsconfig.test.json && tsx --test src/*.test.ts && node --test preview-server.test.mjs`).

Witnesses, from the checkout root — each leg on its own fresh database and its own port
(4192/4193; 4190/4191 are on undici's and Chromium's bad-port lists):

```
bash "$LOCALAPPDATA/cubi-gates/doc002-witnesses.sh"          # served HTTP + 17-scenario page witness
node "$LOCALAPPDATA/cubi-gates/doc002-e2e-precheck.mjs"      # static pre-flight for the page leg
node "$LOCALAPPDATA/cubi-gates/doc002-e2e-precheck.mjs" <pre-feature client>   # the same check's negative control
```

Tenth round, from the checkout root — the legs that CB-32's delta made payable, then the three
verifiers, with the carry and ancestry clauses the sections rest on (`HEAD_SCOPE_OK` for all three heads,
and the non-ancestor control refusing):

```
bash "$LOCALAPPDATA/cubi-gates/doc002-tenth-legs.sh"                 # typecheck, build, css pair, served witness, npm test
bash "$LOCALAPPDATA/cubi-gates/doc002-tenth-identity.sh"             # merge-tree identity + the 17-input blob table
python "$LOCALAPPDATA/cubi-gates/doc002-head-scope-verify.py" e83f19e0a
python "$LOCALAPPDATA/cubi-gates/doc002-head-scope-verify.py" 0a9dc786f 8195bc7d4 --ancestor 3f73a6eeb
python "$LOCALAPPDATA/cubi-gates/doc002-head-scope-verify.py" 8195bc7d4
python "$LOCALAPPDATA/cubi-gates/doc002-head-scope-verify.py" 0a9dc786f --ancestor e83f19e0a   # must print ANCESTRY_FAIL
python "$LOCALAPPDATA/cubi-gates/doc002-head-scope-verify.py" --selftest                        # must print SELFTEST_PASS
python "$LOCALAPPDATA/cubi-gates/doc002-figure-verify.py"
```

## 7. What this unit does not prove

- **No PostgreSQL leg ran locally.** The live postgres test
  `tests/integration/test_document_postgres_live.py::test_document_deliverable_flag_live_round_trip_filter_and_legacy_row`
  needs a database this host does not have; it is the CI leg's job and its result is recorded
  against the CI head, not against this branch's local runs.
- **No real EPPM project was touched.** Every write went to a scratch preview database under
  `$LOCALAPPDATA/cubi-gates`, seeded by the preview's own demo role picker.
- **The served witness edits a stored row with direct sqlite** for the legacy-row clause. That is
  deliberate — the point is that a row this code never wrote still reads — but it means the
  fingerprint on that one row no longer matches its JSON, and the witness never replays a create
  on it afterwards.
- **VERIFIED needs the owner's click.** Row 121 can go VERIFIED only from a Preview session the
  owner drives on the deployed build; the page witness here is the strongest substitute this host
  can produce, and it is labelled as such.

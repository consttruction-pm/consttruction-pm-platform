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

Five heads carry legs, and every leg's transcript (or the JSON beside it) names the head it ran on.
The branch moved three times while it was being witnessed — RES-007 landed as `25f96e7ee`, then main
advanced to `f7aa8d4d4`, then to `c8352907c`, then to `aa85076e6` — so the set this unit stands on is
the third combined tree `da113bea2`: every gate leg and both witnesses re-run there (§4.5). That third
merge was not housekeeping: main's `aa85076e6` edits
`src/construction_pm/http/project_lifecycle_routes.py`, the same file this unit edits, so a clean
textual merge is not evidence the combination runs and the whole set was measured on it. §4.4 is the
second combined tree `fbbf3e85e`, kept because it was the landing candidate until main moved that
shared file and because its legs were measured and witnessed in full; §4.1 and §4.3 are the first
combined tree `64ea5dcb1`, kept because that is the tree the witnesses were first taken on and because
its served JSON is stamped to it (`doc002-64ea5dcb1-served.json`); §4.2 is kept because those heads are
the runs that found the two real faults described at its end. No figure is transferred between heads.

The documentation commits that carry this audit change nothing the gates measure. Against the landing
tree `da113bea2` the delta is 44 files under `docs/` only with 0 files outside `docs/`, and the `src`
and `apps` subtree oids of the tree being committed are the ones `da113bea2` already holds
(`6a7a488c7ef9f3ec07767f396677da2cf1271ce9` and `31dfebf5ef4e9a929173a85a80e5876640111ed3`) — recorded by
`doc002-docs-scope-vs-da113bea2.txt`, which is itself part of the docs-only delta it counts, so the
check is re-runnable on any later head with `git diff --name-only da113bea2..HEAD | grep -v '^docs/'`
(empty) and `git rev-parse da113bea2:src HEAD:src`. The same measurement against the earlier trees is
kept as `doc002-docs-scope-vs-fbbf3e85e.txt` and `doc002-docs-scope-vs-64ea5dcb1.txt`.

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
`✖` and no summary — so that head has no client-suite figure and none is quoted; the full-client
figure this unit stands on is §4.1's, from the combined head `64ea5dcb1`.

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

This is the tree the PR lands from, so the matrix row and the PR body carry these numbers; the
`fbbf3e85e` round stays above as the second combined tree, with its own transcripts and its own
served JSON, and nothing is transferred between the two.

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

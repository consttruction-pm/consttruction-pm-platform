"""Insert ADM-004p's status row at the top of §2.1 of the acceptance matrix.

docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md is a CRLF file and §2.1 is a
newest-first four-column ledger: header on file line 139, delimiter on 140, and the topmost row on 141 is
ADM-004o's 2026-12-25 booking. The new row therefore goes between the delimiter and that row, not at the end.

tests/test_matrix_row_shape.py is the gate that reads this file: it splits every row on unescaped pipes and
refuses a row whose field count disagrees with its own table's header, so the body below carries no literal
pipe and the script asserts the joined line splits into exactly four fields. The census sentence at the end
follows the convention set by the rows above (see the DOC-002 row's "Census: section 2.1 date-led rows = ..."),
and its numbers are measured, not assumed: 268 date-led rows on 6e1a1ea2d, 268 on HEAD before this row, 269
after it. Every path:line, run id, counter and gate tally here was read off this tree or off the downloaded
witness artifact for run 51879998311 before it was written.
"""
import pathlib
import sys

MD = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md")
TOP_ROW = "| 2026-12-25 | ADM-004o ("

DATE = "2026-12-26"

IDENT = (
    "ADM-004p (a code labelled Global is filed once for the tenant and read by every project in it - Help v26 ch. 3,"
    " printed pp. 145-148, Help-topic ledger rows 127-135 - and the window that says so reaches a served browser for the"
    " first time; register D-724 opened)"
)

STATUS = (
    "section 2 line ADM-002 (matrix line 100) stays WIRED_WRITE and its dictionary residual narrows from a tenancy that"
    " did not exist to the verbs and the colour field this unit did not ship: the activity-code dictionary now has a"
    " tenant-wide tier that a served browser writes once and reads back from another project, and ADM-002's own cell -"
    " \"five-code dictionary ... server filters\" - is now true of a scope it never named. Section 2 line ADM-004 is not"
    " this unit's line and is untouched by it. Help-topic rows 127 GAP -> PARTIAL, 128 GAP -> PARTIAL, 129 GAP -> PARTIAL,"
    " and rows 130, 131, 132, 133, 134 and 135 keep GAP on re-measured grounds rather than on the clause this unit"
    " falsified, so the parity ledger moves GAP 41 -> 38 and PARTIAL 91 -> 94 of 192 scored rows with MATCH 58 and"
    " DOCUMENTED_DIVERGENCE 2 unchanged. The suite register's 141st row, adm004p-global-activity-codes-v26, is booked"
    " VERIFIED 6+0-6 on github-actions run 51879998311 (gitHead == testedCodeSha == 6e1a1ea2d, capturedAt"
    " 2026-12-26T01:52:10.185Z, 0 exceptions / 0 consoleErrors / 0 apiFailures, noise attribution claimed 4 / unclaimed 0"
    " / unusedClaims 0) by scenario-register-row-sync.mjs --apply over the downloaded artifact, with"
    " register-evidence-kinds.json re-pinned 140 -> 141 rows and 98 -> 99 CI kinds, register-run-claims.json refreshed by"
    " its own --fetch over the same run, and the coverage ledger regenerated so that exactly the nine topic rows differ"
    " (974 topics, --check clean). No product file moved in the booking commits: git diff --name-only 6e1a1ea2d HEAD names"
    " five docs/qa paths and two evidence scripts, nothing under src/ or apps/web/src/."
)

EVIDENCE = (
    "Help basis, read from the page that states the tenancy as a fact about the product: "
    "docs/reference/help/engineering-v26/pages.txt:7945-7946, printed p. 144 - \"You can assign global activity codes and"
    " values to activities in all projects\" - a sentence the shipped route could not honour before this head, because the"
    " create copied the body's scope_kind onto the record and left the BackendScope the opened project's, so all nine rows"
    " sat at GAP behind \"No global activity-code register exists\". What ships is one route branch and one scope helper:"
    " src/construction_pm/http/project_lifecycle_routes.py:11079-11090 rebuilds the definition on"
    " global_catalogue_scope(context.tenant_id) (src/construction_pm/p6_code_repository.py:32-39, sentinel and fixed"
    " revision at :23-24) while passing the opened project separately so its ceiling still binds the write"
    " (src/construction_pm/p6_code_api.py:220-259), and the repository refuses the two shapes that would lie quietly"
    " (:48-63 - GLOBAL_CATALOGUE_SCOPE_MISMATCH, GLOBAL_CATALOGUE_REVISION_IMMUTABLE). "
    "**What the served walk shows** (apps/web/e2e/adm004p-global-activity-codes-v26.mjs, six scenarios, witness.json"
    " 19,906 bytes and seven screenshots in the artifact): 01-global-codes-window-first-run proves Customize puts the"
    " Dictionaries family on the rail (apps/web/src/workspace-toolbar-registry.ts:68 off on a first run, :505 the command,"
    " apps/web/src/workspace-dialogs.ts:3412-3440 the window); 02-filtered-empty-while-wire-holds-rows plants one"
    " PROJECT-scope activity code that is listed on the wire and absent from the window, so the empty state is the scope"
    " filter (apps/web/src/workspace-code-dictionary.ts:65) rather than an unread dictionary; 03-tenant-scoped-create-read-back"
    " sends one POST whose own answer names __global_catalogue__ at revision 0; 04-same-row-from-the-other-project lists that"
    " row from the tenant's second project with otherProjectWrites 0; 05-absent-controls-and-three-404-verbs counts Help's"
    " five controls at 0 against a planted set of 5 (mutant nodes 5, counted colourControls 1 / deleteControls 1 /"
    " shiftControls 1 / maxLengthControls 1 / scopePicker 1 / colorInputs 1 for the plant) and PUT, PATCH and DELETE on the"
    " row path answering 404 ROUTE_NOT_FOUND with the row still listed after all three; 06-viewer-refusal-rendered-and-read-back"
    " is refused by the served gate - 403 AUTHORIZATION_PERMISSION_DENIED, messageKey error.authorization.denied"
    " (src/construction_pm/privilege_gates.py:807-816, verb map :878-883) - rendered in the window in the module's own"
    " fallback sentence, which the walk reads out of apps/web/src/workspace-code-dictionary.ts:337-425 instead of retyping"
    " it. **Why six rows stay GAP:** 130 and 133 because no stored value can hold a colour (P6CodeValue is id, value and"
    " description at src/construction_pm/p6_code_repository.py:66-70) against pages.txt:8070's \"Colors assigned to activity"
    " code values are used only in Visualizer drawings\", printed p. 146; 131, 132, 134 and 135 because only POST has a"
    " handler standing on the box, which is how the shipped gate comment states ADM-004q's share"
    " (src/construction_pm/privilege_gates.py:872-877). **What the walk had to learn about itself** is in D-724 and named"
    " here for the next harness author: run 51876096951 timed out on WAIT_TIMEOUT: rail customization menu because"
    " realClick sends a coordinate and the revealed command row sat at y 2456 of an overflow-y: auto scroller"
    " (apps/web/e2e/preview-e2e.mjs:5358-5381, apps/web/public/styles.css:10527-10537), so rail presses now scroll into"
    " view and ask elementFromPoint, and the artifact carries that census (customizePress present true / ownsPoint true,"
    " rect y 806 in a 1440x900 viewport); run 51877846260 failed an undefined === \"GLOBAL\" comparison because the harness"
    " read SERVER_CONSTANTS.globalScopeKind while its IIFE returned the key as scopeKind. **Gates on the booked tree:**"
    " node --check on the harness; the six apps/web/e2e node suites 124/124 (harness-selectors 63, witness-control 18,"
    " witness-teardown 14, nav-flyout 14, witness-boot 12, ram-instrument 3); py -3 -m pytest over test_matrix_row_shape,"
    " test_help_quote_pairing, test_e2e_harness_register_census, test_witness_ci_boot_contract, test_help_coverage_matrix_check,"
    " test_register_evidence_citations and test_register_run_claim_gate = 71 passed; line5-closure-census GREEN with"
    " register 141 rows and line-5 verified 33 / partial 1, and LINE5_CENSUS_CONTROL=1 refusing all 8 planted"
    " falsifications; register-run-claims --check clean (134 citations, 130 distinct runs, 14 claims, 0 rows refusing) and"
    " --control exit 0. **Not claimed:** this row does not make ADM-002 VERIFIED - the create is witnessed end to end and"
    " the edit surface is not, so ADM-004q owns PUT, PATCH and DELETE on a stored code and a colour contract, and this unit"
    " books both as gaps rather than closing them; the Dictionaries family is still off on a first run, so nothing here"
    " claims a user finds the window without Customize; and the toolbar command register stays hand-guarded because"
    " tests/test_cubi_command_register_check.py skips every leg on every run (4 skipped on this branch: its fixture copies"
    " three files into a throwaway tree at :60-66 while apps/web/src/workspace-toolbar-registry.ts:5 imports a generated"
    " module, and it invokes bare node at :54), which D-724 measures and books as a named follow-up instead of hardening"
    " inside a witness unit. Census: section 2.1 date-led rows = 268 on the witnessed head 6e1a1ea2d, 268 on the tree this"
    " row joins before the row is written, and 269 on the tree this row joins, where it is the newest of the 269."
)

row = "| " + DATE + " | " + IDENT + " | " + STATUS + " | " + EVIDENCE + " |"
for cell in (DATE, IDENT, STATUS, EVIDENCE):
    assert "|" not in cell, "a literal pipe would split the row"
    assert "\r" not in cell and "\n" not in cell

raw = MD.read_bytes().decode("utf-8")
assert "\r\n" in raw and "\n" not in raw.replace("\r\n", ""), "expected a pure CRLF file"
lines = raw.split("\r\n")
assert lines[136] == "### 2.1 Status updates (evidence-backed, newest first)", lines[136][:60]
assert lines[137] == "", repr(lines[137][:40])
assert lines[138] == "| Date | ID | New status | Evidence |", lines[138]
assert lines[139] == "|---|---|---|---|", lines[139]
assert lines[140].startswith(TOP_ROW), lines[140][:60]
if "\n| 2026-12-26 | ADM-004p" in "\n" + raw.replace("\r\n", "\n"):
    sys.exit("the row is already booked")

out = lines[:140] + [row] + lines[140:]
MD.write_bytes("\r\n".join(out).encode("utf-8"))

back = MD.read_bytes().decode("utf-8")
assert "\n" not in back.replace("\r\n", ""), "mixed terminators written"
bl = back.split("\r\n")
print("file lines:", len(bl))
print("row at file line:", bl.index(row) + 1)
n = sum(1 for l in bl if l.startswith("| 2026-"))
print("date-led rows now:", n)
cells = bl[bl.index(row)].split("|")
print("field count:", len(cells) - 2, "empty outer fields:", cells[0] == "" and cells[-1] == "")
print("cell lengths:", [len(c.strip()) for c in cells])
if n != 269 or len(cells) - 2 != 4:
    sys.exit("the row is not the fourth-column line this ledger expects")
sys.exit(0)

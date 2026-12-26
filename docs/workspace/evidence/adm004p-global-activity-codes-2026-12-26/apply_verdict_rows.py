"""Move ADM-004p's three create-side parity rows GAP -> PARTIAL and re-measure the six that stay GAP.

docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv is a CRLF TSV of six columns
(help_chapter, help_section, help_title, printed_page, verdict, evidence). Data row N sits at list
index N because index 0 is the header, so ADM-004p's nine rows are indices 127-135.

Three rows change disposition because the create is now witnessed end to end in a served browser
(github-actions run 51889147029 on 6bc586e7e, apps/web/e2e/adm004p-global-activity-codes-v26.mjs
scenarios 01-04): a tenant-wide row is written once, read back by name, and listed again by the
tenant's other project with zero writes sent from there.

The run id and head are the second witness, not the first: the booking was scored from run 51879998311 on
6e1a1ea2d, and renumbering the decision entry to D-727 rewrote comment text in ten files under src/ and
apps/web/ - this unit's harness among them, plus privilege_gates.py, p6_code_api.py, p6_code_repository.py,
project_lifecycle_routes.py and workspace-code-dictionary.ts - so §2.1's precedent, "the witness was re-run
on that head instead of carried over", applies and the
ledger had to be scored from the artifact that walked the shipped tree. Nothing else changed here: the
same script, the same nine rows, the same verdicts, and the walk re-ran 6 pass / 0 fail with the same
noise attribution (claimed 4 / unclaimed 0 / unusedClaims 0).

Six rows keep GAP, but their old evidence sentences are now false in one clause each - they all
asserted "no global activity-code register exists". The register exists; the missing half is a
colour contract and an edit/delete verb. Each of those six is rewritten onto what the walk measured
instead, so the ledger's GAP claims survive the unit that contradicted them. Every path:line cited
here was opened in this tree before it was written down.
"""
import pathlib
import sys

REG = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv")
WIT = "github-actions run 51889147029 on 6bc586e7e"
HARN = "apps/web/e2e/adm004p-global-activity-codes-v26.mjs"

EXPECTED = {
    127: "Defining Global Activity Codes and Values and Values Colors",
    128: "Create global activity codes",
    129: "Create global activity code values",
    130: "Assign color to global activity code value",
    131: "Edit global activity codes",
    132: "Edit global activity code values",
    133: "Edit color of global activity code value",
    134: "Delete global activity codes",
    135: "Delete global activity code values",
}
NEW_VERDICT = {127: "PARTIAL", 128: "PARTIAL", 129: "PARTIAL"}

EVIDENCE = {
    127: (
        "The family is a served, tenant-wide surface now: the Dictionaries rail family is off on a first run"
        " (apps/web/src/workspace-toolbar-registry.ts:68) and carries dict.global-codes (:505), the command opens the"
        " global-codes window (apps/web/src/workspace-dialogs.ts:3412-3440), its list keeps GLOBAL rows only"
        " (apps/web/src/workspace-code-dictionary.ts:65) and writes the shared scope kind (:69, apps/web/src/main.ts:5489-5556),"
        " which the route rebuilds on the catalogue scope (src/construction_pm/http/project_lifecycle_routes.py:11079-11090 ->"
        " global_catalogue_scope at src/construction_pm/p6_code_repository.py:32-39, sentinel and fixed revision at :23-24)."
        f" Served-browser witness: {HARN} scenarios 01-04, {WIT} - Customize puts the family on the rail; one planted"
        " PROJECT-scope code is listed on the wire and not in the window, so the empty state is the scope filter rather than"
        " an unread dictionary; the create's own answer names __global_catalogue__ at revision 0; and the tenant's other"
        " project lists the same row after zero writes sent from it. Missing part: the page's own controls - Enterprise >"
        " Activity Codes, the Modify step, Max Length, the Colour column and Shift Up/Down - are absent (scenario 05 counts"
        " 0 of 5 against a planted set of 5), so this row is PARTIAL for want of the edit surface, not for want of a tenancy."
    ),
    128: (
        "One POST files a name with the tenant: the editor's Add sends code_id, name and the first value with scope_kind"
        " GLOBAL and scope_key = the tenant id (apps/web/src/workspace-dialogs.ts:3471-3487, apps/web/src/main.ts:5489-5556,"
        " apps/web/src/workspace-code-dictionary.ts:65-69), the route rebuilds the definition on the catalogue scope while the"
        " opened project keeps the ceiling (src/construction_pm/http/project_lifecycle_routes.py:11079-11090,"
        " src/construction_pm/p6_code_api.py:220-259), and the repository refuses a label that disagrees with where the row is"
        " filed (src/construction_pm/p6_code_repository.py:48-63 - GLOBAL_CATALOGUE_SCOPE_MISMATCH, GLOBAL_CATALOGUE_REVISION_IMMUTABLE)."
        f" Served-browser witness: {HARN} scenario 03 then 04, {WIT} - the notice, the row cells"
        " ACTIVITY / GLOBAL, and the same row listed from preview-nse-02 with 0 writes sent from there. Missing part: Help's"
        " steps 1-3 (Enterprise, Activity Codes, Global, Modify) and step 5 (Max Length) have no counterpart in this window -"
        " it is a rail dialog and carries no maxlength attribute anywhere (scenario 05, maxLengthControls 0)."
    ),
    129: (
        "A global value is created, stored and read back inside its code: values[] rides the same POST"
        " (apps/web/src/workspace-dialogs.ts:3471-3483 -> apps/web/src/main.ts:5489-5556), the DTO returns them"
        " (src/construction_pm/p6_code_api.py:77-97) and the row cell prints each value with its description"
        f" (apps/web/src/workspace-dialogs.ts:3428-3436). Served-browser witness: {HARN} scenario 03, {WIT} - ADM004PV"
        " / WitnessValue appears in the window and again in the wire row read by the tenant's other project (scenario 04)"
        " from one write filed at __global_catalogue__. Missing part: the value only exists inside its code's create body - no"
        " verb appends a value to a stored code (PUT/PATCH/DELETE on the row path answer 404 ROUTE_NOT_FOUND, scenario 05) -"
        " and Help's hierarchical arrow buttons and its Data Limits level count have no contract at all"
        " (src/construction_pm/p6_code_repository.py:66-70)."
    ),
    130: (
        "There is no colour to assign: a stored value is value_id, value and description and nothing else"
        " (src/construction_pm/p6_code_repository.py:66-70), the DTO returns those three (src/construction_pm/p6_code_api.py:77-97),"
        " and the window paints neither a Color column nor an input[type=color]"
        f" (apps/web/src/workspace-dialogs.ts:3428-3483). The walk proved its own census can see one instead of trusting an"
        f" empty count: it planted Help's five controls into the live dialog and the same counter then reported 1 colour control"
        f" and 1 colour input ({HARN} scenario 05, {WIT}). Help's Visualizer half is not in the product, so the row stays GAP"
        " for want of a field rather than for want of a witness."
    ),
    131: (
        "No verb edits a code at any scope: PUT, PATCH and DELETE on the row path each answered 404 ROUTE_NOT_FOUND against a"
        f" row this walk had just created ({HARN} scenario 05, {WIT}), and the codes surface implements GET collection, GET row"
        " and POST collection only (src/construction_pm/http/project_lifecycle_routes.py:11013-11090). What this row used to"
        " lack - a tenant-wide register - now exists: a GLOBAL row is filed at __global_catalogue__ revision 0 and read by every"
        " project in the tenant (src/construction_pm/p6_code_repository.py:23-24, :32-39; scenarios 03-04), so the gap is Help's"
        " Modify step alone, which is how the shipped gate states it too (src/construction_pm/privilege_gates.py:872-883: only"
        " POST has a handler standing on the box, and rows 131/132/134/135 stay GAP until ADM-004q)."
    ),
    132: (
        "A value is not an addressable record: it is nested in the definition body at create time"
        " (src/construction_pm/http/project_lifecycle_routes.py:11045-11090 -> src/construction_pm/p6_code_repository.py:66-70)"
        f" and no verb reaches one afterwards - the walk sent PUT, PATCH and DELETE to the code's own row path and got 404"
        f" ROUTE_NOT_FOUND three times ({HARN} scenario 05, {WIT}), with the row still listed after all three. Help's"
        " double-click-to-retype and its Shift Up/Down therefore have no target, while the box such a write would need is"
        " already mapped at gate level (global.edit_global_activity_codes, src/construction_pm/privilege_gates.py:878-883) and"
        " proven in pytest rather than at a door a client can walk through."
    ),
    133: (
        "Two absences compound: no colour is stored on a value (src/construction_pm/p6_code_repository.py:66-70) and no verb"
        f" reaches a stored row (PUT/PATCH/DELETE answer 404 ROUTE_NOT_FOUND, {HARN} scenario 05, {WIT}). The census is"
        " non-vacuous by construction - the walk planted Help's Color column into the open dialog and its own counter reported"
        " 1 colour control and 1 colour input for the plant, then 0 for the shipped window - so the gap is measured, not"
        " assumed, and it is the same missing surface that keeps the dict.activity-codes toolbar row PARTIAL"
        " (docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv)."
    ),
    134: (
        f"No delete route exists: DELETE /api/projects/<id>/p6/codes/<code_id> answered 404 ROUTE_NOT_FOUND on a row the walk"
        f" had created and then verified was still listed ({HARN} scenario 05, {WIT}); the codes branches stop at the POST"
        " collection (src/construction_pm/http/project_lifecycle_routes.py:11045-11090). The gate is ready for it before the"
        " route is: the verb-to-box map already names global.delete_global_activity_codes for DELETE"
        " (src/construction_pm/privilege_gates.py:878-883), which is the box Ch.12 prints for this window"
        " (docs/reference/help/engineering-v26/pages.txt:26110-26117). A privilege with no route cannot be walked, so the row"
        " stays GAP until ADM-004q ships the window."
    ),
    135: (
        "Help deletes one value out of a code; the product has no addressable value record and no verb that would remove one -"
        f" the row path answers 404 ROUTE_NOT_FOUND to PUT, PATCH and DELETE alike ({HARN} scenario 05, {WIT}), and values live"
        " inside the definition payload (src/construction_pm/p6_code_repository.py:66-70). The cascade Help warns about, where"
        " assignments to the deleted value go with it, therefore has no code path either, and the delete box exists at gate"
        " level only (src/construction_pm/privilege_gates.py:878-883). This row keeps GAP on those two measured grounds rather"
        " than on the old claim that no global register exists."
    ),
}

raw = REG.read_bytes().decode("utf-8")
assert "\r\n" in raw and "\n" not in raw.replace("\r\n", ""), "expected a pure CRLF file"
lines = raw.split("\r\n")
before = len([l for l in lines[1:] if l])
header = lines[0].split("\t")
assert header == ["help_chapter", "help_section", "help_title", "printed_page", "verdict", "evidence"], header

for idx, title in EXPECTED.items():
    fields = lines[idx].split("\t")
    assert len(fields) == 6, (idx, len(fields))
    assert fields[2] == title, (idx, fields[2], title)
    assert fields[4] in ("GAP", NEW_VERDICT.get(idx, "GAP")), (idx, fields[4])
    prose = EVIDENCE[idx]
    assert "\t" not in prose and "\n" not in prose and WIT in prose, idx
    fields[4] = NEW_VERDICT.get(idx, "GAP")
    fields[5] = prose
    lines[idx] = "\t".join(fields)

out = "\r\n".join(lines)
if not out.endswith("\r\n"):
    out += "\r\n"
REG.write_bytes(out.encode("utf-8"))

back = REG.read_bytes().decode("utf-8").split("\r\n")
data = [l for l in back[1:] if l]
assert len(data) == before, (len(data), before)
bad = [(i, l.count("\t")) for i, l in enumerate(data, 1) if l.count("\t") != 5]
print("data rows:", len(data), "wrong-column rows:", bad)
for idx in EXPECTED:
    f = back[idx].split("\t")
    print(f"data row {idx:>3} {f[4]:<8} evidence {len(f[5]):>4} chars  {f[2][:44]}")
moved = sorted(idx for idx in EXPECTED if back[idx].split("\t")[4] == "PARTIAL")
print("moved to PARTIAL:", moved)
if moved != sorted(NEW_VERDICT):
    sys.exit("the wrong rows moved")
if any(back[idx].split("\t")[5] != EVIDENCE[idx] for idx in EXPECTED):
    sys.exit("a rewritten cell does not equal what this script wrote")
sys.exit(0)

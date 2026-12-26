"""Insert decision D-724 between D-723 and D-725 in docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md.

The register is a pure-CRLF file whose entries are ordered by id, not by arrival: D-723 ends at the `---` rule on
line 2145 and D-725 opens on line 2147, so the new entry goes into the gap between them. The number is not a
courtesy - src/construction_pm/p6_code_repository.py:25 already cites "D-724: the reason this unit exists" in a
tracked comment, so an entry under any other id would leave that comment pointing at nothing.

No landing paragraph is written here. The precedent is D-723 itself: its entry shipped inside PR #2817 and the
`squash/base/landing-time` paragraph arrived afterwards in 87cb99df5, written from the landed tree. A PR cannot
name its own squash sha, so this unit books the landing paperwork the same way after the merge.
"""
import pathlib
import sys

REG = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md")
ANCHOR = "### D-725 — HS-027: row 36's red was the walk's own premise, not a shell removal"

BODY = r"""### D-724 — ADM-004p: a code labelled Global was filed with one project, and the window that said "tenant" had never been opened in a served browser

Help states the tenancy as a fact about the product rather than a preference: "You can assign global activity codes and
values to activities in all projects" (docs/reference/help/engineering-v26/pages.txt:7945-7946, ch. 3, printed p. 144).
The shipped surface could not honour it. `POST /api/projects/<id>/p6/codes` copied the body's `scope_kind` onto the
record and left the `BackendScope` the opened project's, so a code named Global in project A was simply absent from
project B - the label was the whole of the tenancy. Nine parity rows describe that window (127-135, printed pp. 145-148)
and all nine sat at GAP behind a sentence that was true when written: "No global activity-code register exists". The
client half had been built for them - the three dialogs, subject areas, scope filter and scope kind at
`apps/web/src/workspace-code-dictionary.ts:42-69`, the command `dict.global-codes` at
`apps/web/src/workspace-toolbar-registry.ts:505` inside a family that is off on a first run (:68), the window markup at
`apps/web/src/workspace-dialogs.ts:3412-3487` - and no served browser had ever opened it.

What ships here is one route branch and one scope helper. `src/construction_pm/http/project_lifecycle_routes.py:11079-11090`
recognises `GLOBAL_SCOPE_KIND` in the body and rebuilds the definition on `global_catalogue_scope(context.tenant_id)`
(`src/construction_pm/p6_code_repository.py:32-39`, sentinel and fixed revision at :23-24), passing the opened project
separately so the ceiling that binds the write stays the project's own (`P6CodeAPI.create_global`,
`src/construction_pm/p6_code_api.py:220-259`). The repository refuses the two shapes that would lie quietly: a row filed
at the catalogue key that is not labelled Global, and a labelled row filed at a project key
(`GLOBAL_CATALOGUE_SCOPE_MISMATCH`, `GLOBAL_CATALOGUE_REVISION_IMMUTABLE`, :48-63). The client names the tenant in the
body (`workspace-code-dictionary.ts:65`, `:69`, applied at `apps/web/src/main.ts:5489-5556`), and the box the write costs
is chosen from the record's own fields (`src/construction_pm/privilege_gates.py:807-816`, verb map at :878-883).

The served walk is `apps/web/e2e/adm004p-global-activity-codes-v26.mjs`, and the ledger now rests on it: run
51879998311 (capturedAt 2026-12-26T01:52:10.185Z, `gitHead == testedCodeSha == 6e1a1ea2d`, 6 scenarios / 6 pass / 0 fail,
0 exceptions, 0 consoleErrors, 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0). It shows
Customize putting the Dictionaries family on the rail; one planted PROJECT-scope activity code listed on the wire and
deliberately absent from the window, so the empty state is the scope filter rather than an unread dictionary; one POST
whose own answer names `__global_catalogue__` at revision 0; the same row read back by the tenant's other project with
zero writes sent from it; Help's five controls counted 0 against a planted set of 5; PUT, PATCH and DELETE on the row path
answering 404 ROUTE_NOT_FOUND with the row still listed afterwards; and a viewer session refused by the served gate -
403 AUTHORIZATION_PERMISSION_DENIED, `privilege_gates.py:807-816` - rendered in the window in the module's own sentence.
Suite register row 141 is booked VERIFIED 6+0-6 from that artifact, and parity rows 127-129 move GAP → PARTIAL. The six
rows that stay GAP were rewritten as well, because the clause this unit falsified lives in all of them: rows 130/133 have
no field to hold a colour (`P6CodeValue` is id, value and description - `p6_code_repository.py:66-70` - while Help p. 146
prints a Colour column, "Colors assigned to activity code values are used only in Visualizer drawings",
pages.txt:8070) and rows 131/132/134/135 have no verb, which is the limitation the shipped gate comment already names for
ADM-004q (`privilege_gates.py:872-883`: only POST has a handler standing on the box).

Three defects this unit's own instrument had to learn, each measured on a red dispatch rather than reasoned about:

1. *A press is a coordinate, not an act.* `realClick` sends raw x/y and does nothing else
   (`apps/web/e2e/preview-e2e.mjs:5358-5381`), the rail's Customize button sits at y ≈ 806 of a 1440x900 window, and the
   command row it reveals lands at y ≈ 2456 inside a scroller that is `overflow-y: auto`
   (`apps/web/public/styles.css:10527-10537`). Run 51876096951 timed out on `WAIT_TIMEOUT: rail customization menu` for
   exactly that reason. Every rail press in the walk now scrolls the target into view and asks `document.elementFromPoint`
   whether the button owns its own press point, and that census travels into the artifact (`customizePress`, `menu`), so
   a press that would miss reports its geometry instead of waiting out a timeout that describes nothing.
2. *An assertion inside `finally` destroyed the evidence that would have explained it.* The noise-accounting check ran
   after the legs were recorded but before the witness was serialised, and `apps/web/e2e/witness-boot.mjs:65-69` is
   explicit: "Call it before serialising on every exit path, green or not." Run 51876096951 therefore shipped a
   1,964-byte artifact holding two logs and no witness.json - `ASSERTION_FAILED: noise the walk cannot account for:
   {"claimed":0,"unclaimed":0,"unusedClaims":4}` thrown at harness :1343 - so the red could only be read from the job
   console. Unaccounted noise now turns the leg that claimed it red with a reason and the artifact always ships: run
   51877846260 went red and still delivered artifact 17884313388.
3. *A derived name has to be checked against the module that publishes it.* The harness read
   `SERVER_CONSTANTS.globalScopeKind` while its IIFE returned the key as `scopeKind`, so run 51877846260 failed an
   `undefined === "GLOBAL"` comparison and reported a typo in product words. The harness now refuses to boot when any
   derived key publishes nothing, and
   `docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/derived_key_audit.cjs` is the auditor that reads the
   names the walk uses against the literal it returns. The same class produced a prose trap in scenario 06: the walk first
   asserted that the rendered refusal contains the served code, but `apps/web/src/workspace-code-dictionary.ts:337-425`
   writes sentences for AUTHORIZATION_DENIED and PRIVILEGE_DENIED that deliberately do not repeat their code, so the
   assertion would have reddened correct behaviour. It compares the rendered sentence against the mapped sentence read out
   of the shipped module, with an OR-guard for the fallback - and the measurement is that the served code is unmapped, so
   the fallback is what renders.

Two findings this unit records and does not act on. First, the colour rows are not waiting for a window: no stored value
can hold a colour, so ADM-004q's edit/delete surface and a colour contract are two changes rather than one, and rows
130/133 will not close as a side effect of rows 131/132. Second, a hole in the line's own tooling, measured here instead
of assumed: `tests/test_cubi_command_register_check.py` skips every leg on every run (this branch reports `4 skipped`,
reason `node cannot import the TypeScript registry here`, ERR_MODULE_NOT_FOUND for
`apps/web/src/toolbar-icon-first-run.generated.js`), because its fixture copies exactly three files into the throwaway
tree (:60-66 - the tool, `cubi-command-register.tsv`, and `apps/web/src/workspace-toolbar-registry.ts`) while that
registry imports the generated module at :5, and because it invokes bare `node` (:54), which cannot import TypeScript at
all. Nothing under `.github/workflows` runs the extractor either. The register is therefore guarded by hand: run through
`apps/web/node_modules/.bin/tsx` on this head the tool reports CHECK OK over 135 commands and 24 families - the
measurement that shows the ledger is honest today and that the gate which would catch it drifting is the one that never
executes. Hardening that fixture is booked as a named follow-up; this is a witness unit and does not widen to it.

---
"""

raw = REG.read_bytes().decode("utf-8")
assert "\r\n" in raw and "\n" not in raw.replace("\r\n", ""), "expected a pure CRLF file"
lines = raw.split("\r\n")
assert "### D-724" not in raw, "the entry is already booked"
assert lines[2144] == "---", lines[2144]
assert lines[2146] == ANCHOR, lines[2146]
block = [l for l in BODY.replace("\r\n", "\n").split("\n")]
wrapped = [l.replace("\n", "\r\n") for l in block]
out = lines[:2146] + wrapped + lines[2146:]
REG.write_bytes("\r\n".join(out).encode("utf-8"))

back = REG.read_bytes().decode("utf-8")
assert "\n" not in back.replace("\r\n", ""), "mixed terminators written"
bl = back.split("\r\n")
print("file lines:", len(bl))
print("D-724 header at file line:", bl.index("### D-724 — ADM-004p: a code labelled Global was filed with one project, and the window that said \"tenant\" had never been opened in a served browser") + 1)
ids = [l[4:9] for l in bl if l.startswith("### D-7")]
print("D-7xx order:", ids[-8:])
order_ok = all(int(a[2:]) < int(b[2:]) for a, b in zip(ids, ids[1:]))
print("strictly ascending:", order_ok)
if not order_ok:
    sys.exit("the register is no longer ordered by decision id")
sys.exit(0)

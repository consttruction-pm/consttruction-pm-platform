/* Global Change specifications register: the browser client, fed the bodies the deployed
 * composition actually served.
 *
 * Run from the repository root (needs apps/web/node_modules):
 *
 *   TMPB="$TMPDIR/gcd-bodies.json"
 *   PYTHONPATH=src GCD_BODIES_OUT="$TMPB" \
 *     py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-live-witness.py
 *   cd apps/web && GCD_BODIES="$TMPB" ./node_modules/.bin/tsx \
 *     ../../docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-web-parse.mts
 *
 * Nothing here is a fixture. `global-change-definition-live-witness.py` records the responses
 * over WSGI into the file `GCD_BODIES` names; this script hands those same objects to
 * `src/global-change-api.ts` and `src/global-change-contract.ts` and compares what the parsers
 * return with what the server said. It also checks the paths and bodies the client *sends*,
 * because a client that parses a correct response for the wrong URL is still broken. The
 * recorded console output is `global-change-definition-web-witness.txt`.
 *
 * SCOPE: the client layer of the Engineering register only.
 */
import { readFileSync } from "node:fs";

const bodiesPath = process.env.GCD_BODIES;
if (!bodiesPath) {
  console.error("set GCD_BODIES to the JSON that global-change-definition-live-witness.py wrote");
  process.exit(2);
}
const appBase = new URL(`file://${process.cwd().replace(/\\/g, "/")}/`);
const api = await import(new URL("./src/global-change-api.js", appBase).href);
const bodies = JSON.parse(readFileSync(bodiesPath, "utf8"));

const PROJECT = "preview-rps-01";
const definitionId = bodies.definition.definition_id;
const context = { tenant_id: "preview", project_id: PROJECT, revision: bodies.run_plan.expected_revision };
const wanted: Record<string, unknown> = {
  [`GET /api/projects/${PROJECT}/p6/global-change-definitions?limit=50`]: bodies.list,
  [`GET /api/projects/${PROJECT}/p6/global-change-definitions/catalogue`]: bodies.catalogue,
  [`GET /api/projects/${PROJECT}/p6/global-change-definitions/${definitionId}`]: bodies.definition,
  [`POST /api/projects/${PROJECT}/p6/global-change-definitions/${definitionId}/run-plan`]: bodies.run_plan,
  [`POST ${bodies.run_plan.statements[0].preview.path}`]: bodies.preview,
  [`POST ${bodies.run_plan.statements[0].apply.path}`]: bodies.run,
  [`GET /api/projects/${PROJECT}/p6/global-changes?limit=50`]: bodies.runs,
  [`POST /api/projects/${PROJECT}/p6/global-change-definitions/${definitionId}/run-record`]: bodies.receipt,
};

const sent: string[] = [];
let lastPostBody: any = null;
const transport = {
  async get(path: string) {
    sent.push(`GET ${path}`);
    return { ok: true, data: wanted[`GET ${path}`] ?? null };
  },
  async post(path: string, request: unknown) {
    sent.push(`POST ${path}`);
    lastPostBody = request;
    return { ok: true, data: wanted[`POST ${path}`] ?? null };
  },
};

let failures = 0;
function check(label: string, got: unknown, want: unknown) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failures += 1;
  console.log(`${ok ? "PASS" : "FAIL"}  ${label}: ${JSON.stringify(got)}${ok ? "" : ` -> wanted ${JSON.stringify(want)}`}`);
}

console.log(`bodies: ${bodiesPath}`);
const listed = await api.listDefinitions(transport, context);
check("listDefinitions reads the served page", listed.ok && listed.data.definitions.length, bodies.list.definitions.length);
const catalogue = await api.loadCatalogue(transport, context);
check("loadCatalogue: max_statements", catalogue.ok && catalogue.data.max_statements, bodies.catalogue.max_statements);
check("loadCatalogue: max_name_chars", catalogue.ok && catalogue.data.max_name_chars, bodies.catalogue.max_name_chars);
check("loadCatalogue: field count", catalogue.ok && catalogue.data.fields.length, bodies.catalogue.fields.length);
check("loadCatalogue: not_supported survives", catalogue.ok && Object.keys(catalogue.data.not_supported).sort(), Object.keys(bodies.catalogue.not_supported).sort());
check(
  "loadCatalogue: operators survive per field",
  catalogue.ok && catalogue.data.fields.map((f: any) => `${f.name}:${f.filter_operators.length}/${f.assignment_operators.length}`).join(","),
  bodies.catalogue.fields.map((f: any) => `${f.name}:${f.filter_operators.length}/${f.assignment_operators.length}`).join(","),
);
const opened = await api.openDefinition(transport, context, definitionId);
check("openDefinition: revision", opened.ok && opened.data.revision, bodies.definition.revision);
check("openDefinition: statement digests are byte-preserved", opened.ok && opened.data.statements.map((s: any) => s.digest), bodies.definition.statements.map((s: any) => s.digest));
check(
  "openDefinition: filter/action normalise to match/conditions/assignments",
  opened.ok && opened.data.statements.map((s: any) => [s.match, s.conditions.length, s.assignments[0].field, s.assignments[0].operator]),
  bodies.definition.statements.map((s: any) => [s.filter.match, s.filter.conditions.length, s.action.assignments[0].field, s.action.assignments[0].operator]),
);
check(
  "parsed statements rebuild the drafts a save document carries",
  api.statementsToDrafts(opened.data.statements).map((draft: any) => draft.assignments[0].field),
  bodies.definition.statements.map((s: any) => s.action.assignments[0].field),
);
const plan = await api.planDefinitionRun(transport, context, definitionId, { projectRevision: bodies.run_plan.expected_revision });
check("planDefinitionRun: ordered steps", plan.ok && plan.data.statements.map((s: any) => s.position), bodies.run_plan.statements.map((s: any) => s.position));
check("planDefinitionRun: caveats survive", plan.ok && plan.data.caveats.length, bodies.run_plan.caveats.length);
check("the run-plan request names its kind", lastPostBody?.kind, "global_change_definition_run_plan");
check("the run-plan request sends the project revision as `revision`", lastPostBody?.revision, bodies.run_plan.expected_revision);
const preview = await api.previewStatement(transport, context, plan.data.statements[0].preview.body);
check("previewStatement: matched_count", preview.ok && preview.data.matched_count, bodies.preview.matched_count);
check(
  "previewStatement: before/after of the served rows",
  preview.ok && preview.data.rows.map((row: any) => [row.before.duration_value, row.after.duration_value]),
  bodies.preview.rows.map((row: any) => [row.before.duration_value, row.after.duration_value]),
);
const applyBody = { ...plan.data.statements[0].apply.body, preview_token: preview.data.preview_token };
const run = await api.applyPreview(transport, context, applyBody);
check("applyPreview: status", run.ok && run.data.status, bodies.run.status);
check(
  "applyPreview: record revisions of the served entries",
  run.ok && run.data.entries.map((e: any) => [e.previous_record_revision, e.new_record_revision]),
  bodies.run.entries.map((e: any) => [e.previous_record_revision, e.new_record_revision]),
);
check(
  "applyPreview: project revision reported unchanged",
  run.ok && [run.data.project_revision_before, run.data.project_revision_after],
  [bodies.run.project_revision_before, bodies.run.project_revision_after],
);
const runs = await api.loadRuns(transport, context);
check("loadRuns: the v1 register parses", runs.ok && Array.isArray(runs.data.runs), true);
const receipt = await api.recordDefinitionRun(transport, context, definitionId, {
  planId: bodies.run_plan.plan_id,
  statementCount: bodies.run_plan.statements.length,
  results: bodies.run_plan.statements.map((step: any) => ({
    position: step.position,
    status: bodies.receipt.run_ids[step.position] ? "applied" : "skipped",
    run_id: bodies.receipt.run_ids[step.position] ?? null,
  })),
});
check("recordDefinitionRun: applied", receipt.ok && receipt.data.applied, bodies.receipt.applied);
check("recordDefinitionRun: reported", receipt.ok && receipt.data.reported, bodies.receipt.reported);
check("recordDefinitionRun: run ids survive", receipt.ok && receipt.data.run_ids, bodies.receipt.run_ids);
check("the run-record request names its kind", lastPostBody?.kind, "global_change_definition_run_record");
check("the run-record request carries the plan the register issued", lastPostBody?.plan_id, bodies.run_plan.plan_id);
check(
  "the run-record results fold to what the server said it folded",
  receipt.ok && [receipt.data.applied, receipt.data.failed, receipt.data.skipped],
  [bodies.receipt.applied, bodies.receipt.failed, bodies.receipt.skipped],
);
check("the client asked for exactly the endpoints the envelope named", sent, Object.keys(wanted));

// Reachability: a window nobody can open is not a covered module. Each site is the one
// `tools.period-performance` uses, read from the sources the shipped bundle compiles.
const shell = readFileSync("./src/workspace-desktop-shell.ts", "utf8");
const toolbar = readFileSync("./src/workspace-toolbar-registry.ts", "utf8");
const icons = readFileSync("./src/workspace-command-icons.ts", "utf8");
const help = readFileSync("./src/workspace-command-help.ts", "utf8");
const main = readFileSync("./src/main.ts", "utf8");
check("the Tools menu offers the command", shell.includes('command: "tools.global-change"'), true);
check("the command has an Alt+T, G mnemonic", /"tools\.global-change": "g"/.test(shell), true);
check("a toolbar row reaches it", toolbar.includes('cmd("tools.global-change"'), true);
check("the row carries an icon", icons.includes('"tools.global-change": "tools"'), true);
check(
  "the shortcuts dialog knows its help state",
  help.includes('"tools.global-change": "ENG-WS-') || help.includes('"tools.global-change": "Help Ch.11'),
  true,
);
check("the shell dispatches it to the window", /case "tools\.global-change":/.test(main) && main.includes("mountWorkspaceGlobalChangesDialog"), true);
console.log(failures === 0 ? "\nALL WEB-CLIENT CHECKS PASSED against the bodies the composition served" : `\n${failures} CHECK(S) FAILED`);
process.exit(failures === 0 ? 0 : 1);

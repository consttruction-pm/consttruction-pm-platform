/* PRO-002 Apply Actuals: the browser client, fed the bodies the composed application served.
 *
 * Run from the repository root (needs apps/web/node_modules):
 *
 *   TMPB="$TMPDIR/aa-bodies.json"
 *   PYTHONPATH=src AA_BODIES_OUT="$TMPB" \
 *     py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-live-witness.py
 *   cd apps/web && AA_BODIES="$TMPB" ./node_modules/.bin/tsx \
 *     ../../docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-web-parse.mts
 *
 * Nothing here is a fixture. `apply-actuals-live-witness.py` records the real WSGI responses into
 * the file `AA_BODIES` names; this script hands those same objects to `src/apply-actuals-api.ts`
 * and to `src/workspace-apply-actuals.ts`, then compares what the client returns and renders with
 * what the server said. It also inspects the requests the client *sends*, because a client that
 * parses a correct answer for the wrong URL is still broken, and it feeds the four refusal
 * envelopes the witness measured so the codes the server chose reach the window instead of
 * becoming a generic error. The recorded console output is `apply-actuals-web-witness.txt`.
 *
 * SCOPE: the client layer of the Engineering Apply Actuals family only.
 */
import { readFileSync } from "node:fs";

const bodiesPath = process.env.AA_BODIES;
if (!bodiesPath) {
  console.error("set AA_BODIES to the JSON that apply-actuals-live-witness.py wrote");
  process.exit(2);
}
const appBase = new URL(`file://${process.cwd().replace(/\\/g, "/")}/`);
const api = await import(new URL("./src/apply-actuals-api.js", appBase).href);
const page = await import(new URL("./src/workspace-apply-actuals.js", appBase).href);
const recorded = JSON.parse(readFileSync(bodiesPath, "utf8"));

const block = (title: string) => recorded[title];
const bodyOf = (title: string) => block(title).body;
const row = bodyOf("1. GET /p6/apply-actuals (the row)");
const catalogue = bodyOf("2. GET /p6/apply-actuals/catalogue");
const planBody = bodyOf("3. POST /p6/apply-actuals/plan");
const plan = planBody.response;
const receipt = bodyOf("4. POST /p6/apply-actuals/run");
const runList = bodyOf("5. GET /p6/apply-actuals/runs?limit=50");
const reread = bodyOf("8. GET /p6/apply-actuals (re-read after the run)");
const viewerRead = bodyOf("9. GET /p6/apply-actuals as a viewer");
const viewerPlan = bodyOf("10. POST /p6/apply-actuals/plan as a viewer");
const viewerRun = bodyOf("11. POST /p6/apply-actuals/run as a viewer");
const boxRun = bodyOf("12. POST /p6/apply-actuals/run with the Admin box off");
const boxPlan = bodyOf("13. POST /p6/apply-actuals/plan with the Admin box off");
const repeatRun = bodyOf("6. POST /p6/apply-actuals/run (same period again)");
const staleRun = bodyOf("7. POST /p6/apply-actuals/run (spent revision)");

const AA = `/api/projects/${row.project_id}/p6/apply-actuals`;
const context = { tenant_id: row.scope.tenant_id, project_id: row.project_id, revision: row.scope.project_revision };
const rowPath = `${AA}?project_name=${encodeURIComponent(row.project_name)}`;

// The routes as the server answered them. A body only reaches the client when the client asks for
// the exact path the witness used, so an invented tail fails the "asked for exactly" check below.
const getRoutes: Record<string, unknown> = {
  [rowPath]: row,
  [`${AA}/catalogue`]: catalogue,
  [`${AA}/runs?limit=50`]: runList,
  [`${AA}/runs/${receipt.run_id}`]: receipt,
  [AA]: reread,
};
const postRoutes: Record<string, unknown> = {
  [`${AA}/plan`]: plan,
  [`${AA}/run`]: receipt,
};

const sent: string[] = [];
const postBodies: Record<string, unknown> = {};
function makeTransport(overrides: Record<string, unknown> = {}) {
  return {
    async get(path: string) {
      sent.push(`GET ${path}`);
      if (path in overrides) return overrides[path];
      return { ok: true, data: getRoutes[path] ?? null };
    },
    async post(path: string, request: unknown) {
      sent.push(`POST ${path}`);
      postBodies[path] = request;
      if (path in overrides) return overrides[path];
      return { ok: true, data: postRoutes[path] ?? null };
    },
  };
}
const transport = makeTransport();

let failures = 0;
let checks = 0;
/** Key order is not a fact the contract states (the dump sorts keys, the client builds in
 *  declaration order), so compare documents by content: same keys, same values, same array order.
 *  A dropped or renamed field still fails, because the key set changes. */
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>).sort(([a], [b]) => (a < b ? -1 : 1)).map(([k, v]) => [k, canonical(v)]),
    );
  }
  return value;
}
function check(label: string, got: unknown, want: unknown) {
  checks += 1;
  const ok = JSON.stringify(canonical(got)) === JSON.stringify(canonical(want));
  if (!ok) failures += 1;
  const shown = String(JSON.stringify(got));
  console.log(`${ok ? "PASS" : "FAIL"}  ${label}: ${shown.length > 220 ? `${shown.slice(0, 217)}...` : shown}`
    + (ok ? "" : ` -> the server said ${String(JSON.stringify(want))}`));
}
function note(text: string) {
  console.log(`      ${text}`);
}

console.log(`bodies: ${bodiesPath}`);
console.log(`served contract: ${row.contract_version}  project: ${row.project_id} "${row.project_name}"`);

// ---- 1. the row the window opens on -----------------------------------------------------------
const loaded = await api.loadApplyActualsRow(transport, context, row.project_name);
check("loadApplyActualsRow accepts the served row", loaded.ok, true);
const parsedRow = loaded.data;
check("row: current data date survives parsing", parsedRow.current_data_date, row.current_data_date);
check("row: planned start survives parsing", parsedRow.planned_start, row.planned_start);
check("row: period candidates the arrows may offer", parsedRow.period_candidates, row.period_candidates);
check("row: period count", parsedRow.period_count, row.period_count);
check("row: settings revision the plan must carry", parsedRow.settings_revision, row.settings_revision);
check("row: settings_present", parsedRow.settings_present, row.settings_present);
check("row: schedule mode", parsedRow.schedule_mode, row.schedule_mode);
check("row: project name and its source", [parsedRow.project_name, parsedRow.project_name_source],
  [row.project_name, row.project_name_source]);
check("row: recalculate modes keep their served labels",
  parsedRow.recalculate_modes.map((m: any) => `${m.value}/${m.label_en}`),
  row.recalculate_modes.map((m: any) => `${m.value}/${m.label_en}`));
check("row: data-date modes keep their served labels",
  parsedRow.data_date_modes.map((m: any) => `${m.value}/${m.label_en}`),
  row.data_date_modes.map((m: any) => `${m.value}/${m.label_en}`));
check("row: last_run is absent before anything was applied", parsedRow.last_run, row.last_run);
check("row: help citations are kept, not dropped", Object.keys(parsedRow.help).sort(), Object.keys(row.help).sort());
note(`help cites: ${Object.entries(parsedRow.help).map(([k, v]) => `${k}=${v}`).join("  ")}`);

// ---- 2. the catalogue is the dialog's two switches ---------------------------------------------
const cat = await api.loadApplyActualsCatalogue(transport, context);
check("loadApplyActualsCatalogue accepts the served catalogue", cat.ok, true);
check("catalogue: recalculate modes", cat.data.recalculate_modes, catalogue.recalculate_modes);
check("catalogue: data-date modes", cat.data.data_date_modes, catalogue.data_date_modes);
check("catalogue: progress bases", cat.data.progress_bases, catalogue.progress_bases);
check("catalogue: limitations the engine may state", cat.data.limitations, catalogue.limitations);
check("catalogue: duration-type branches", cat.data.duration_type_branches, catalogue.duration_type_branches);
check("catalogue: immutability statement", cat.data.immutability, catalogue.immutability);

// ---- 3. the plan, from the body the window builds ----------------------------------------------
const request = api.applyActualsRequestBody(parsedRow, plan.new_data_date, plan.recalculate_mode, plan.data_date_mode);
check("applyActualsRequestBody builds the request the server accepted",
  Object.entries(request).sort(), Object.entries(planBody.request).sort());
const planned = await api.planApplyActuals(transport, context, request);
check("planApplyActuals accepts the served plan", planned.ok, true);
const sentPlan = postBodies[`${AA}/plan`];
check("the plan request is the four fields the contract names", Object.keys(sentPlan).sort(),
  ["data_date_mode", "expected_settings_revision", "new_data_date", "recalculate_mode"]);
check("the plan request sends the row's own revision", sentPlan.expected_settings_revision, row.settings_revision);
check("the plan request names the date the row offered", sentPlan.new_data_date, row.period_candidates[0]);
check("plan: writes is false on the preview", planned.data.writes, plan.writes);
check("plan: activity count", planned.data.activities.length, plan.activities.length);
check("plan: per-activity promise preserved (id, formula, changed)",
  planned.data.activities.map((a: any) => `${a.activity_id}/${a.formula}/${a.changed}`),
  plan.activities.map((a: any) => `${a.activity_id}/${a.formula}/${a.changed}`));
check("plan: before/after of every promised row",
  planned.data.activities.map((a: any) =>
    `${a.before.status}>${a.after.status}/${a.before.remaining_duration}>${a.after.remaining_duration}`
    + `/${a.before.actual_start}>${a.after.actual_start}`),
  plan.activities.map((a: any) =>
    `${a.before.status}>${a.after.status}/${a.before.remaining_duration}>${a.after.remaining_duration}`
    + `/${a.before.actual_start}>${a.after.actual_start}`));
check("plan: the window it covers", [planned.data.window.period_ids, planned.data.window.period_ids_applied_to],
  [plan.window.period_ids, plan.window.period_ids_applied_to]);
check("plan: periods carry their served status",
  planned.data.window.periods.map((p: any) => `${p.period_id}:${p.status}:${p.end_date}`),
  plan.window.periods.map((p: any) => `${p.period_id}:${p.status}:${p.end_date}`));
check("plan: totals", planned.data.totals, plan.totals);
check("plan: limitations the server states alongside the arithmetic", planned.data.limitations, plan.limitations);
check("plan: project stamp", planned.data.project, plan.project);
note(`plan promises ${plan.totals.activities_changed} of ${plan.totals.activities_in_window} activities, `
  + `${plan.totals.applied_actual_units} units / ${plan.totals.applied_actual_cost} cost from period(s) `
  + `${plan.window.period_ids.join(", ")}`);

// ---- 4. the run: same object, and the receipt the register banked -------------------------------
const ran = await api.runApplyActuals(transport, context, request);
check("runApplyActuals accepts the served receipt", ran.ok, true);
check("the window posts the identical body it previewed with", postBodies[`${AA}/run`], sentPlan);
check("receipt: run id", ran.data.run_id, receipt.run_id);
check("receipt: dates it moved between", [ran.data.previous_data_date, ran.data.new_data_date],
  [receipt.previous_data_date, receipt.new_data_date]);
check("receipt: content hash is the 64 hex the register stored",
  [ran.data.content_sha256, /^[0-9a-f]{64}$/.test(ran.data.content_sha256)],
  [receipt.content_sha256, true]);
check("receipt: applied periods and updated activities",
  [ran.data.applied_period_ids, ran.data.updated_activity_ids],
  [receipt.applied_period_ids, receipt.updated_activity_ids]);
check("receipt: applied summary", ran.data.applied, receipt.applied);
check("receipt: totals", ran.data.totals, receipt.totals);
check("receipt: actor and clock", [ran.data.actor_user_id, ran.data.requested_at],
  [receipt.actor_user_id, receipt.requested_at]);
check("receipt: the plan it was built from parses too",
  ran.data.plan?.activities.map((a: any) => a.activity_id), plan.activities.map((a: any) => a.activity_id));
check("receipt: settings revision the run spent", ran.data.settings_revision, receipt.settings_revision);

// ---- 5. the register reads back what it banked ---------------------------------------------------
const listed = await api.listApplyActualsRuns(transport, context);
check("listApplyActualsRuns accepts the served page", listed.ok, true);
check("register: count and rows", [listed.data.count, listed.data.runs.length], [runList.count, runList.runs.length]);
check("register: the row indexes the receipt",
  listed.data.runs.map((r: any) => `${r.run_id}/${r.new_data_date}/${r.activities_changed}/${r.content_sha256.slice(0, 12)}`),
  runList.runs.map((r: any) => `${r.run_id}/${r.new_data_date}/${r.activities_changed}/${r.content_sha256.slice(0, 12)}`));
check("the list request never sends a limit the router refuses",
  [api.applyActualsListLimit(undefined), api.applyActualsListLimit(0), api.applyActualsListLimit(-5),
   api.applyActualsListLimit(500), api.applyActualsListLimit(7)], [50, 50, 50, 200, 7]);
const openedRun = await api.openApplyActualsRun(transport, context, receipt.run_id);
check("openApplyActualsRun accepts the served document", openedRun.ok, true);
check("openApplyActualsRun: same hash as the register row",
  openedRun.data.content_sha256, runList.runs[0].content_sha256);
check("an empty run id is refused before the network is touched",
  (await api.openApplyActualsRun(transport, context, "")).error?.code, "APPLY_ACTUALS_RUN_ID_REQUIRED");

// ---- 6-8. the refusals the server actually answered -----------------------------------------------
const refusalTransport = (path: string, envelope: unknown) =>
  makeTransport({ [path]: { ok: false, error: envelope } });
const refused = await api.runApplyActuals(refusalTransport(`${AA}/run`, repeatRun), context, request);
check("re-applying the same period reaches the window as the refusal the server chose",
  [refused.ok, refused.error?.code, refused.error?.message_key],
  [false, repeatRun.code, repeatRun.message_key]);
note(`over the composed app the second attempt answers ${repeatRun.code}: once the run landed, the date is`
  + ` already ${receipt.new_data_date}, so the walk forward stops before the period table is consulted.`
  + " APPLY_ACTUALS_PERIOD_ALREADY_APPLIED itself is proven one layer down:"
  + " tests/test_apply_actuals_persistence.py:178 (the bank refuses a second period row) and"
  + " tests/test_apply_actuals_routes.py:638 (the router maps it to 409).");
const stale = await api.runApplyActuals(refusalTransport(`${AA}/run`, staleRun), context, request);
check("a spent settings revision surfaces as stale, not as a silent retry",
  [stale.ok, stale.error?.code, stale.error?.retryable], [false, staleRun.code, staleRun.retryable]);
const noWrite = await api.runApplyActuals(refusalTransport(`${AA}/run`, viewerRun), context, request);
check("a coarse role without the write sees the refusal",
  [noWrite.ok, noWrite.error?.code, noWrite.error?.available_actions],
  [false, viewerRun.code, viewerRun.available_actions]);
const noWritePlan = await api.planApplyActuals(refusalTransport(`${AA}/plan`, viewerPlan), context, request);
check("the same role is refused the preview too, so disabling Plan matches the server",
  [noWritePlan.ok, noWritePlan.error?.code], [false, viewerPlan.code]);
const noBox = await api.runApplyActuals(refusalTransport(`${AA}/run`, boxRun), context, request);
check("Admin > Project 'Apply Actuals' off names the privilege that refused",
  [noBox.ok, noBox.error?.code, noBox.error?.details?.route ?? noBox.error?.details],
  [false, boxRun.code, boxRun.details?.route ?? boxRun.details]);
const noBoxPlan = await api.planApplyActuals(refusalTransport(`${AA}/plan`, boxPlan), context, request);
check("the same box gates the preview too", [noBoxPlan.ok, noBoxPlan.error?.code], [false, boxPlan.code]);
check("a reader may still read the row", (await api.loadApplyActualsRow(transport, context)).ok, true);
check("the viewer's row is the same document, not a stripped one",
  [viewerRead.current_data_date, viewerRead.settings_revision],
  [reread.current_data_date, reread.settings_revision]);

// ---- 9. fail-closed: the parsers do not invent a document -----------------------------------------
const garbage = makeTransport({ [AA]: { ok: true, data: { contract_version: "p6-apply-actuals.v9" } } });
check("a foreign contract version is refused",
  (await api.loadApplyActualsRow(garbage, { tenant_id: "T-1", project_id: "P-1", revision: 7 })).error?.code,
  "INVALID_APPLY_ACTUALS_RESPONSE");
const wrongKind = makeTransport({ [AA]: { ok: true, data: { ...row, kind: "p6_apply_actuals_plan" } } });
check("a body of another kind is refused",
  (await api.loadApplyActualsRow(wrongKind, { tenant_id: "T-1", project_id: "P-1", revision: 7 })).error?.code,
  "INVALID_APPLY_ACTUALS_RESPONSE");
const blankHash = makeTransport({ [`${AA}/runs/${receipt.run_id}`]: { ok: true, data: { ...receipt, content_sha256: "" } } });
check("a receipt with no hash of its own is refused",
  (await api.openApplyActualsRun(blankHash, context, receipt.run_id)).error?.code,
  "INVALID_APPLY_ACTUALS_RESPONSE");
const notAnObject = makeTransport({ [`${AA}/runs/${receipt.run_id}`]: { ok: true, data: "receipt" } });
check("a receipt that is not a document is refused",
  (await api.openApplyActualsRun(notAnObject, context, receipt.run_id)).error?.code,
  "INVALID_APPLY_ACTUALS_RESPONSE");
note("the client's job here is to preserve the hash verbatim (checked above) and refuse a document"
  + " that does not carry one; re-hashing the register row belongs to the server, which answers"
  + " APPLY_ACTUALS_RUN_TAMPERED over real HTTP (tests/test_apply_actuals_production_composition.py:1032).");

// ---- 10. the window renders the served numbers ------------------------------------------------------
function fakeHost() {
  const listeners = new Map<string, (event: Event) => void>();
  const host: any = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, listener: (event: Event) => void) => listeners.set(type, listener),
    querySelectorAll: () => [],
    querySelector: () => null,
    contains: () => true,
    appendChild: () => undefined,
  };
  const fire = (type: string, dataset: Record<string, unknown>, extra: Record<string, unknown> = {}) => {
    const element: any = {
      dataset,
      value: (extra.value as string) ?? "",
      checked: (extra.checked as boolean) ?? false,
      matches: (selector: string) => selector === "[data-apply-action]" ? dataset.applyAction !== undefined : false,
      closest: (selector: string) => {
        const key = selector === "[data-apply-tab]" ? "applyTab" : selector === "[data-apply-action]" ? "applyAction" : "";
        return key && dataset[key] !== undefined ? element : null;
      },
    };
    listeners.get(type)?.({ target: element } as unknown as Event);
  };
  return { host: host as HTMLElement, html: () => host.innerHTML, click: fire, change: fire };
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

const writer = fakeHost();
page.mountWorkspaceApplyActualsPage(writer.host, {
  transport,
  context,
  projects: [{ project_id: row.project_id, tenant_id: row.scope.tenant_id, name: row.project_name, revision: row.scope.project_revision }],
  locale: "en",
  canRecord: true,
});
await settle();
await settle();
const writerHtml = writer.html();
check("the window shows the project's own data date", writerHtml.includes(row.current_data_date), true);
check("the window offers only the dates the server listed",
  [writerHtml.includes(row.period_candidates[0]), writerHtml.includes("2027-01-31")], [true, false]);
check("the window offers Apply when the Admin box is on",
  /data-apply-action="apply"(?![^>]*disabled)/.test(writerHtml), true);
check("and Plan, with the served candidates driving the date arrows",
  [/data-apply-action="plan"(?![^>]*disabled)/.test(writerHtml),
   writerHtml.includes(`value="${row.period_candidates[0]}"`)], [true, true]);
const reader = fakeHost();
page.mountWorkspaceApplyActualsPage(reader.host, {
  transport,
  context,
  projects: [{ project_id: row.project_id, tenant_id: row.scope.tenant_id, name: row.project_name, revision: row.scope.project_revision }],
  locale: "en",
  canRecord: false,
});
await settle();
await settle();
const readerHtml = reader.html();
check("a profile without the Admin box sees no enabled Apply",
  /data-apply-action="apply"(?![^>]*disabled)/.test(readerHtml), false);
check("and no enabled Plan either, which is what the two 403s above measured",
  /data-apply-action="plan"(?![^>]*disabled)/.test(readerHtml), false);
const readerPlanTag = /<button type="button" data-apply-action="plan"[^>]*>/.exec(readerHtml)?.[0] ?? "";
check("the disabled Plan button says why, in the Admin box's own words",
  [readerPlanTag.includes("disabled"), readerPlanTag.includes("Admin &gt; Project"),
   readerPlanTag.includes("POST /plan")], [true, true, true]);
check("the reader still gets the row: the projects tab lists the served data date",
  readerHtml.includes(row.current_data_date), true);
// Plan on the served project, then read the rendered plan rows.
const planner = fakeHost();
page.mountWorkspaceApplyActualsPage(planner.host, {
  transport,
  context,
  projects: [{ project_id: row.project_id, tenant_id: row.scope.tenant_id, name: row.project_name, revision: row.scope.project_revision }],
  locale: "en",
  canRecord: true,
});
await settle();
await settle();
planner.click("click", { applyRow: row.project_id });
planner.click("click", { applyAction: "focus-project", project: row.project_id });
planner.click("click", { applyAction: "plan" });
await settle();
await settle();
const planHtml = planner.html();
check("Plan renders the activities the server promised",
  plan.activities.map((a: any) => planHtml.includes(`data-apply-plan-row="${a.activity_id}"`)),
  plan.activities.map(() => true));
check("the rendered plan names the date it would move to", planHtml.includes(plan.new_data_date), true);
check("the rendered plan shows the arithmetic it promised (remaining 4 after)",
  planHtml.includes(">4<") || planHtml.includes("4 "), true);
// The two counts in the totals line measure different things (window membership vs rows rewritten),
// so the line has to say which is which. Before this unit's fix the first label read
// "activities in window" next to a second count, which is how the ambiguity surfaced on the preview.
const planTotals = /<p data-apply-plan-totals>([\s\S]*?)<\/p>/.exec(planHtml)?.[1] ?? "";
check("the totals line labels the window count as the rows *with actuals* in it",
  [planTotals.includes(`rows with actuals in window: ${plan.totals.activities_in_window}`),
   planTotals.includes(`changed: ${plan.totals.activities_changed}`),
   planTotals.includes("activities in window")],
  [true, true, false]);
check("and the two counts read back out of the HTML are the JSON's",
  [...planTotals.matchAll(/: (\d+)/g)].slice(0, 2).map((m) => Number(m[1])),
  [plan.totals.activities_in_window, plan.totals.activities_changed]);
planner.click("click", { applyTab: "runs" });
await settle();
await settle();
const runsHtml = planner.html();
check("the runs tab lists the receipt the register banked", runsHtml.includes(receipt.run_id), true);
check("the runs tab shows the banked hash", runsHtml.includes(receipt.content_sha256.slice(0, 12)), true);

// ---- 11. reachability: nobody covers a module nobody can open ---------------------------------------
const shell = readFileSync("./src/workspace-desktop-shell.ts", "utf8");
const toolbar = readFileSync("./src/workspace-toolbar-registry.ts", "utf8");
const icons = readFileSync("./src/workspace-command-icons.ts", "utf8");
const help = readFileSync("./src/workspace-command-help.ts", "utf8");
const main = readFileSync("./src/main.ts", "utf8");
const windowSrc = readFileSync("./src/workspace-apply-actuals.ts", "utf8");
check("the Tools menu offers Apply Actuals", shell.includes('command: "tools.apply-actuals"'), true);
check("the command has its Alt+T, A mnemonic", /"tools\.apply-actuals": "a"/.test(shell), true);
check("a toolbar row reaches it", toolbar.includes('cmd("tools.apply-actuals"'), true);
check("the row carries an icon", icons.includes('"tools.apply-actuals": "tracking"'), true);
check("the shortcuts dialog cites Help Ch.6 and the Admin box",
  help.includes('"tools.apply-actuals": "Help Ch.6') && help.includes("chunk 489"), true);
check("the shell dispatches it to the window",
  /case "tools\.apply-actuals":/.test(main) && main.includes("mountWorkspaceApplyActualsDialog"), true);
check("the mount is handed the Admin box, not a guess", main.includes("canRecord: canWriteProject(activeWorkspaceRoles)"), true);
check("the dialog frame carries the shared modal scope (owner decision ب)",
  /dialog\.className = "[^"]*cp-modal-register"/.test(windowSrc), true);
const css = readFileSync("./styles.css", "utf8");
check("the stylesheet gives that scope its own base rule",
  /\.cp-modal-register\s*\{/.test(css), true);
check("and each chrome class this window itself emits has a modal alias",
  ["cp-desktop-dialog", "cp-register-toolbar", "cp-register-tabs", "cp-register-notice", "cp-dialog-buttons"]
    .map((name) => `${name}=${
      new RegExp(`\\.cp-modal-register${name === "cp-desktop-dialog" ? "" : " "}(\\.?[a-z-]*\\.?)?${name}[,{} ]`)
        .test(css) ? "styled" : "MISSING"}`),
  ["cp-desktop-dialog=styled", "cp-register-toolbar=styled", "cp-register-tabs=styled",
   "cp-register-notice=styled", "cp-dialog-buttons=styled"]);
check("every modal alias in the stylesheet is one a register window's markup can satisfy",
  (css.match(/\.cp-modal-register[^,{]*/g) ?? []).filter((s) => /\.cp-p6(?![\w-])/.test(s)).length, 0);
note(`${(css.match(/\.cp-modal-register[^,{]*/g) ?? []).length} selectors carry the shared scope in apps/web/styles.css,`
  + " the same text the shipped public/styles.css duplicates byte for byte.");
note("modal-register-css-reach.py measured this window at 72 rules naming its classes before the"
  + " migration (20 reachable as a modal) and 96 after (57 reachable); the two transcripts come from"
  + " one code path with one metric: modal-register-css-reach-before.txt / -after.txt.");

console.log(`\n${checks} checks, ${failures} failed`);
console.log(failures === 0
  ? "ALL WEB-CLIENT CHECKS PASSED against the bodies the composition served"
  : "SEE THE FAILURES ABOVE");
process.exit(failures === 0 ? 0 : 1);

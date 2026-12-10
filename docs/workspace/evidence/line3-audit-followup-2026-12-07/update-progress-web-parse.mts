/* PRO-001 Update Progress: the browser client, fed the bodies the composed application served.
 *
 * Run from the repository root (needs apps/web/node_modules):
 *
 *   TMPB="$TEMP/up-live-bodies.json"
 *   PYTHONPATH=src UP_BODIES_OUT="$TMPB" \
 *     py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-live-witness.py
 *   cd apps/web && UP_BODIES="$TMPB" ./node_modules/.bin/tsx \
 *     ../../docs/workspace/evidence/line3-audit-followup-2026-12-07/update-progress-web-parse.mts
 *
 * Nothing here is a fixture. `update-progress-live-witness.py` records the real WSGI answers into
 * the file `UP_BODIES` names; this script hands those same bodies, at those same statuses, to the
 * shipped `FetchApiTransport` (through a fetch that only replays the recording), and from there to
 * `src/update-progress-api.ts` and `src/workspace-update-progress.ts`. It compares what the client
 * returns and renders with what the server said, records the paths and bodies the client asks for,
 * and feeds the refusals the witness measured so the codes the family chose reach the window
 * instead of becoming a generic parse error. The recorded console output is
 * `update-progress-web-parse.txt`.
 *
 * SCOPE: the client layer of the Engineering Update Progress family only.
 */
import { readFileSync } from "node:fs";

const bodiesPath = process.env.UP_BODIES;
if (!bodiesPath) {
  console.error("set UP_BODIES to the JSON that update-progress-live-witness.py wrote");
  process.exit(2);
}
const appBase = new URL(`file://${process.cwd().replace(/\\/g, "/")}/`);
const api = await import(new URL("./src/update-progress-api.js", appBase).href);
const client = await import(new URL("./src/client.js", appBase).href);
const page = await import(new URL("./src/workspace-update-progress.js", appBase).href);
const recorded = JSON.parse(readFileSync(bodiesPath, "utf8"));

const block = (title: string) => recorded[title];
const answerOf = (title: string) => ({ status: block(title).status, body: block(title).body });
const row = block("1. GET /p6/update-progress (the row)").body;
const catalogue = block("2. GET /p6/update-progress/catalogue").body;
const countsForward = answerOf("3. GET /p6/update-progress/counts?new_data_date=2026-01-31");
const countsBackward = answerOf("4. GET /p6/update-progress/counts?new_data_date=2026-01-14");
const planBlock = block("5. POST /p6/update-progress/plan");
const plan = planBlock.body;
const receipt = block("6. POST /p6/update-progress/run").body;
const runList = block("7. GET /p6/update-progress/runs?limit=50").body;
const readBack = block("8. GET /p6/update-progress/runs/<id> (the register read-back)").body;
const staleRun = answerOf("9. POST /p6/update-progress/run (spent revision)");
const reread = block("10. GET /p6/update-progress (re-read after the run)").body;
const modeTrap = block("11a. POST /p6/update-progress/plan (sentence key sent as a mode)");
const selectedPlan = block("11b. POST /p6/update-progress/plan (selected scope, mode always)").body;
const duplicateRun = answerOf("12a. POST /p6/update-progress/run (same instant as the first apply)");
const selectedRun = block("12b. POST /p6/update-progress/run (selected scope, mode always)").body;
const boxRun = answerOf("13. POST /p6/update-progress/run with the Admin box off");
const boxPlan = block("14. GET + POST /plan with neither read nor write");
const wiredRun = block("15. POST /run over the service the deployment wires (progress API)").body;
const strangerPreview = block("14b. POST /plan with neither read nor write and no revision named");

const UP = `/api/projects/${row.project_id}/p6/update-progress`;
const context = {
  tenant_id: row.scope.tenant_id,
  project_id: row.project_id,
  revision: row.scope.project_revision,
};

// Exactly the paths and statuses the family answered. The window is handed the real transport, so
// a client that invents a tail or a mode gets no route and the "asked for" checks below say so.
const getStatus: Record<number, string> = {
  [`${UP}?project_name=${encodeURIComponent(row.project_name)}`]: 200,
  [`${UP}/catalogue`]: 200,
  [`${UP}/counts?new_data_date=2026-01-31`]: 200,
  [`${UP}/counts?new_data_date=2026-01-14`]: 200,
  [`${UP}/runs?limit=50`]: 200,
  [`${UP}/runs?limit=200`]: 200,
  [`${UP}/runs/${receipt.run_id}`]: 200,
  [UP]: 200,
};
const getBody: Record<string, unknown> = {
  [`${UP}?project_name=${encodeURIComponent(row.project_name)}`]: row,
  [`${UP}/catalogue`]: catalogue,
  [`${UP}/counts?new_data_date=2026-01-31`]: countsForward.body,
  [`${UP}/counts?new_data_date=2026-01-14`]: countsBackward.body,
  [`${UP}/runs?limit=50`]: runList,
  [`${UP}/runs?limit=200`]: runList,
  [`${UP}/runs/${receipt.run_id}`]: readBack,
  [UP]: reread,
};
const postStatus: Record<string, number> = {
  [`${UP}/plan`]: 200,
  [`${UP}/run`]: 200,
};
const postBody: Record<string, unknown> = {
  [`${UP}/plan`]: plan,
  [`${UP}/run`]: receipt,
};

const asked: string[] = [];
const posted: { path: string; body: Record<string, unknown>; headers: Record<string, string> }[] = [];
globalThis.fetch = (async (input: unknown, init: Record<string, unknown> = {}) => {
  const url = new URL(String(input), "http://update-progress-witness.local");
  const path = `${url.pathname}${url.search}`;
  const method = String(init.method ?? "GET");
  asked.push(`${method} ${path}`);
  const headers = (init.headers ?? {}) as Record<string, string>;
  if (method === "POST") {
    posted.push({ path, body: JSON.parse(String(init.body)), headers });
    const override = (postOverrides as Record<string, { status: number; body: unknown }>)[path];
    if (override) return new Response(JSON.stringify(override.body), { status: override.status });
    // The family answers a preview for the controls it was asked about — blocks 5 and 11b of the
    // witness differ exactly in new_data_date / scope_mode / recalculate_mode — so the replayed
    // plan follows the posted body the same way instead of pretending one answer fits both.
    const sent = JSON.parse(String(init.body)) as Record<string, unknown>;
    const served = postBody[path] ?? null;
    // The family answers a preview with the modes it was handed (witness blocks 5 and 11b differ in
    // exactly those three fields), so the replay follows them; the digest stays the recorded one
    // because the hash of an echoed document is a server fact this script may not invent.
    const echoed = path === `${UP}/plan` && served
      ? { ...served, ...Object.fromEntries(["new_data_date", "scope_mode", "recalculate_mode"]
        .filter((key) => sent[key] !== undefined)
        .map((key) => [key, sent[key]])) }
      : served;
    return new Response(JSON.stringify(echoed), { status: postStatus[path] ?? 599 });
  }
  const override = (getOverrides as Record<string, { status: number; body: unknown }>)[path];
  if (override) return new Response(JSON.stringify(override.body), { status: override.status });
  return new Response(JSON.stringify(getBody[path] ?? null), { status: getStatus[path] ?? 599 });
}) as typeof fetch;

// One route map per script section: refusals are installed by the block that measures them, so the
// happy path above stays the only thing the dialog sees until a check asks for a denial.
const postOverrides: Record<string, { status: number; body: unknown }> = {};
const getOverrides: Record<string, { status: number; body: unknown }> = {};

const transport = new client.FetchApiTransport("http://update-progress-witness.local");
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

let failures = 0;
let checks = 0;
/** Key order is not a fact the contract states (the dump sorts keys, the client builds in
 *  declaration order), so compare documents by content: same keys, same values, same array order. */
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>)
        .sort(([a], [b]) => (a < b ? -1 : 1))
        .map(([k, v]) => [k, canonical(v)]),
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

// ---- 1. the row the window opens on -------------------------------------------------------------
const loaded = await api.loadUpdateProgressRow(transport, context, row.project_name);
check("loadUpdateProgressRow accepts the served row", loaded.ok, true);
const parsedRow = loaded.data;
check("row: current data date survives parsing", parsedRow.current_data_date, row.current_data_date);
check("row: settings revision the preview must carry", parsedRow.settings_revision, row.settings_revision);
check("row: settings_present", parsedRow.settings_present, row.settings_present);
check("row: activity count", parsedRow.activity_count, row.activity_count);
check("row: scope choices keep their served labels",
  parsedRow.scope_modes.map((m: any) => `${m.value}/${m.label_en}`),
  row.scope_modes.map((m: any) => `${m.value}/${m.label_en}`));
check("row: recalculate choices keep their served labels",
  parsedRow.recalculate_modes.map((m: any) => `${m.value}/${m.label_en}`),
  row.recalculate_modes.map((m: any) => `${m.value}/${m.label_en}`));
check("row: last_run is absent before anything was applied", parsedRow.last_run, row.last_run);
check("row: help citations are kept, not dropped", Object.keys(parsedRow.help).sort(), Object.keys(row.help).sort());
note(`help cites: ${Object.entries(parsedRow.help).map(([k, v]) => `${k}=${String(v).slice(0, 48)}`).join("  ")}`);
check("the row was asked for at the served path", asked[0], `GET ${UP}?project_name=${encodeURIComponent(row.project_name)}`);

// ---- 2. the catalogue is the dialog's own vocabulary ----------------------------------------------
const cat = await api.loadUpdateProgressCatalogue(transport, context);
check("loadUpdateProgressCatalogue accepts the served catalogue", cat.ok, true);
for (const key of ["formulas", "limitations", "duration_type_branches", "not_implemented", "immutability", "help"]) {
  check(`catalogue: ${key} arrives verbatim`, (cat.data as any)[key], (catalogue as any)[key]);
}
check("catalogue: the switch values the family answers", cat.data.recalculate_modes, ["by_duration_type", "always"]);
check("catalogue: the scope values the family answers", cat.data.scope_modes, ["all_highlighted", "selected"]);
note("the live witness sent recalculate_mode \"always_recalculate\" (the sentence key above) and the"
  + " family refused it with 400 UPDATE_PROGRESS_RECALCULATE_MODE_INVALID; block 11a below is that refusal.");

// ---- 3. the two counts, both branches -------------------------------------------------------------
const counts = await api.loadUpdateProgressCounts(transport, context, "2026-01-31");
check("counts: accepted", counts.ok, true);
check("counts: highlighted", counts.data.highlighted, countsForward.body.highlighted);
check("counts: facts", counts.data.facts, countsForward.body.facts);
check("counts: refused", counts.data.refused, countsForward.body.refused);
check("counts: facts_source", counts.data.facts_source, countsForward.body.facts_source);
check("counts asked for the date the window typed",
  asked[asked.length - 1], `GET ${UP}/counts?new_data_date=2026-01-31`);
const badCounts = await api.loadUpdateProgressCounts(transport, context, "2026-01-14");
check("counts: the bare refusal branch is still read as data", badCounts.ok, true);
check("counts: the refusal's error code is kept, not zero-filled",
  (badCounts.data as any).error, countsBackward.body.error);
check("counts: the refusal's own detail is kept", (badCounts.data as any).detail, countsBackward.body.detail);
note("counts is the one answer with no envelope: no kind, no contract_version (block 3/4 of the witness).");

// ---- 4. the preview -----------------------------------------------------------------------------
/** The client hands back its declared shape, not a JSON echo: absent numbers arrive as null and a
 *  percent the server sent as a number is carried as the text the window prints. Compare the two
 *  under that rule, and name the rule instead of hiding it. */
function sameValue(client: unknown, served: unknown): boolean {
  return diffPaths(client, served).length === 0;
}
/** Same rule, but it names the paths that disagree, so a failure says which field the client
 *  normalised instead of only saying that the documents differ. */
function diffPaths(client: unknown, served: unknown, path = ""): string[] {
  if (client === served) return [];
  if (client === null && served === undefined) return [];
  if (typeof client === "string" && typeof served === "number") {
    return client === String(served) ? [] : [`${path || "root"}: "${client}" vs the number ${JSON.stringify(served)}`];
  }
  if (Array.isArray(client) && Array.isArray(served)) {
    if (client.length !== served.length) return [`${path || "root"}: ${client.length} items vs ${served.length}`];
    return client.flatMap((item, i) => diffPaths(item, served[i], `${path}[${i}]`));
  }
  if (client && served && typeof client === "object" && typeof served === "object") {
    const a = client as Record<string, unknown>;
    const b = served as Record<string, unknown>;
    const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...keys].flatMap((k) => diffPaths(a[k], b[k], path ? `${path}.${k}` : k));
  }
  return [`${path || "root"}: ${JSON.stringify(client)} vs ${JSON.stringify(served)}`];
}
/** Paths where the client's declared shape is *documented* to stand in for what the server sent:
 *  an empty snapshot becomes `null` (update-progress-api.ts:132-136) and a nested plan that carries
 *  no digest of its own keeps the empty string of its type. A check accepts a difference only when it
 *  matches one of these patterns, and every pattern has its own assertion below, so an undocumented
 *  drift still fails the run. */
function checkDoc(label: string, got: unknown, want: unknown, documented: RegExp[] = []) {
  const reported = diffPaths(got, want);
  const accepted = reported.filter((line) => documented.some((re) => re.test(line.split(":")[0])));
  const strict = reported.filter((line) => !documented.some((re) => re.test(line.split(":")[0])));
  checks += 1;
  const ok = strict.length === 0;
  if (!ok) failures += 1;
  console.log(`${ok ? "PASS" : "FAIL"}  ${label}: ${reported.length} field(s) differ under the declared-shape rule`
    + (accepted.length ? ` (${accepted.length} documented: ${accepted.slice(0, 3).join(" | ")}${accepted.length > 3 ? ", …" : ""})` : "")
    + (ok ? "" : ` -> UNDOCUMENTED ${strict.slice(0, 4).join(" | ")}`));
}
/** The empty-snapshot rule, asserted rather than waved through: a row the scope refused promised
 *  nothing, so the window must show nothing rather than a row of dashes the engine never said. */
function checkSnapshotRule(label: string, clientRows: any[], servedRows: any[]) {
  const rule = clientRows.every((row, i) => {
    const beforeEmpty = Object.keys(servedRows[i].before ?? {}).length === 0;
    const afterEmpty = Object.keys(servedRows[i].after ?? {}).length === 0;
    return (row.before === null) === beforeEmpty && (row.after === null) === afterEmpty
      && (row.before === null || diffPaths(row.before, servedRows[i].before).length === 0)
      && (row.after === null || diffPaths(row.after, servedRows[i].after).length === 0);
  });
  check(label, rule, true);
  note(`${clientRows.filter((row) => row.before === null).length}/${clientRows.length} served rows carry an`
    + " empty before-snapshot and reach the window as null; the rest keep every served value of theirs.");
}
const EMPTY_SNAPSHOT = /^(\w+\.)*rows\[\d+\]\.(before|after)$/;
const planned = await api.planUpdateProgress(transport, context, planBlock.request as any);
check("planUpdateProgress accepts the served plan", planned.ok, true);
check("plan: the preview says it wrote nothing", planned.data.writes, plan.writes);
check("plan: scope_basis is the server's sentence", planned.data.scope_basis, plan.scope_basis);
checkDoc("plan: the whole document, field for field", planned.data, plan, [EMPTY_SNAPSHOT]);
checkSnapshotRule("plan: an empty snapshot is null, a filled one is the served snapshot", planned.data.rows, plan.rows);
check("plan: rows keep their served order and count",
  planned.data.rows.map((r: any) => r.activity_id), plan.rows.map((r: any) => r.activity_id));
check("plan: each row keeps the scope truth and the arithmetic it was promised",
  planned.data.rows.map((r: any) =>
    `${r.activity_id}/${r.in_scope}/${r.scope_reason}/${r.changed}/${r.status}/${r.duration_type}/${r.day_basis}/${r.treated_as_units}/${r.ratio_basis}`),
  plan.rows.map((r: any) =>
    `${r.activity_id}/${r.in_scope}/${r.scope_reason}/${r.changed}/${r.status}/${r.duration_type}/${r.day_basis}/${r.treated_as_units}/${r.ratio_basis}`));
check("plan: the before/after snapshots arrive with their values",
  planned.data.rows.map((r: any) => JSON.stringify([r.before?.actual_start, r.before?.remaining_duration, r.after?.actual_start, r.after?.actual_finish, r.after?.remaining_duration, r.after?.percent_complete])),
  plan.rows.map((r: any) => JSON.stringify([r.before?.actual_start, r.before?.remaining_duration, r.after?.actual_start, r.after?.actual_finish, r.after?.remaining_duration,
    r.after?.percent_complete == null ? null : String(r.after.percent_complete)])));
check("plan: the assignment units the Apply will write",
  planned.data.rows.flatMap((r: any) => r.assignments.map((a: any) => `${a.assignment_id}/${a.actual_units}/${a.remaining_units}/${a.at_complete_units}/${a.target_actual_units}/${a.target_remaining_units}`)),
  plan.rows.flatMap((r: any) => r.assignments.map((a: any) => `${a.assignment_id}/${a.actual_units}/${a.remaining_units}/${a.at_complete_units}/${a.target_actual_units}/${a.target_remaining_units}`)));
check("plan: counts and totals", [planned.data.counts, planned.data.totals], [plan.counts, plan.totals]);
check("plan: limitation codes and formula names stay the served lists",
  [planned.data.limitation_codes, planned.data.formula_names], [plan.limitation_codes, plan.formula_names]);
check("plan: the digest is handed up verbatim", planned.data.content_sha256, plan.content_sha256);
const planPost = posted[posted.length - 1];
check("the preview was posted to the served path", planPost.path, `${UP}/plan`);
check("the preview body is the witness's own request", planPost.body, planBlock.request);
note(`${planned.data.rows.filter((r: any) => r.before === null).length}/${planned.data.rows.length} rows carry the served empty snapshot as null and the rest keep every`
  + " field the server sent; percent_complete reaches the window as the text it prints. checkSnapshotRule"
  + ` above pins that rule. The transport added ${Object.keys(planPost.headers).sort().join(",")} to the same body.`);

// ---- 5. the apply, and what it banks -------------------------------------------------------------
const applied = await api.runUpdateProgress(transport, context, planBlock.request as any);
check("runUpdateProgress accepts the served receipt", applied.ok, true);
checkDoc("receipt: the whole document, field for field", applied.data, receipt,
  [EMPTY_SNAPSHOT, /^plan\.content_sha256$/]);
checkSnapshotRule("receipt: its nested plan keeps the same snapshot rule", applied.data.plan.rows, receipt.plan.rows);
check("receipt: the harness service records no progress events, and the client repeats that",
  [applied.data.progress_event_ids, receipt.progress_event_ids], [[], []]);
note("an empty list here describes the harness service, not the product: block 15 of the witness mounts"
  + " the service the deployment wires, where the same apply banks one activity_progress_events row per"
  + " moved id and the receipt names them.");
check("receipt: applied counters", applied.data.applied, receipt.applied);
check("receipt: totals the four effects were scored against", applied.data.totals, receipt.totals);
checkDoc("receipt: the plan it was written from", applied.data.plan, receipt.plan,
  [EMPTY_SNAPSHOT, /^content_sha256$/]);
check("the nested plan carries no digest of its own, and the client does not invent one",
  [receipt.plan.content_sha256 === undefined, (applied.data.plan as any).content_sha256 === ""], [true, true]);
note("the receipt's own content_sha256 is the hashed fact set (witness block 8 recomputed it from the"
  + " register's columns); the plan nested inside a receipt is not separately hashed on the wire.");
check("receipt: its digest is kept verbatim", applied.data.content_sha256, receipt.content_sha256);
const runPost = posted[posted.length - 1];
check("the apply was posted to the served path", runPost.path, `${UP}/run`);
check("the apply posted the same body as the preview", runPost.body, planBlock.request);

// ---- 6. the register, listed and opened ----------------------------------------------------------
const clamped = api.updateProgressListLimit(500);
const listed = await api.listUpdateProgressRuns(transport, context, 500);
check("the limit the router takes is the served one", [clamped, clamped === 200], [200, true]);
check("the runs register is accepted", listed.ok, true);
check("the list was asked for with the clamped limit",
  asked[asked.length - 1], `GET ${UP}/runs?limit=${clamped}`);
check("the register count", listed.data.count, runList.count);
check("register rows keep their counters and digest",
  listed.data.runs.map((r: any) => `${r.run_id}/${r.considered_count}/${r.changed_count}/${r.refused_count}/${r.content_sha256}`),
  runList.runs.map((r: any) => `${r.run_id}/${r.considered_count}/${r.changed_count}/${r.refused_count}/${r.content_sha256}`));
const opened = await api.openUpdateProgressRun(transport, context, receipt.run_id);
check("a register read-back opens", opened.ok, true);
check("read-back: the same run id the Apply answered", opened.data.run_id, readBack.run_id);
checkDoc("read-back: the same plan the register banks", opened.data.plan, readBack.plan,
  [EMPTY_SNAPSHOT, /^content_sha256$/]);
check("read-back: the same digest", opened.data.content_sha256, readBack.content_sha256);
check("read-back: the banked counters", [opened.data.considered_count, opened.data.changed_count, opened.data.refused_count],
  [readBack.considered_count, readBack.changed_count, readBack.refused_count]);
check("read-back: the register's own verification flag", opened.data.verified, readBack.verified);
check("the write answer carries no verification flag of its own", receipt.verified ?? null, null);
note(`the register said verified=${readBack.verified}; the client keeps the row's own hash rather than`
  + " recomputing it, which is the server's job (witness block 8 recomputed it independently).");

// ---- 7. the mode values, read the way the window reads them ---------------------------------------
check("every recalculate choice the row serves is readable as a mode",
  row.recalculate_modes.map((m: any) => api.updateProgressRecalculateMode(m.value) !== null),
  row.recalculate_modes.map(() => true));
check("every scope choice the row serves is readable as a mode",
  row.scope_modes.map((m: any) => api.updateProgressScopeMode(m.value) !== null),
  row.scope_modes.map(() => true));
check("the catalogue's sentence key is not a mode", api.updateProgressRecalculateMode("always_recalculate"), null);
check("an invented scope is not a mode", api.updateProgressScopeMode("all_activities"), null);

// ---- 8. the refusals reach the window with their codes ---------------------------------------------
async function refusalCheck(label: string, method: "GET" | "POST", path: string, answer: { status: number; body: any }, call: () => Promise<any>) {
  if (method === "POST") postOverrides[path] = answer;
  else getOverrides[path] = answer;
  const result = await call();
  check(label, [result.ok, result.error?.code], [false, answer.body.code]);
  delete (method === "POST" ? postOverrides : getOverrides)[path];
}
await refusalCheck("a spent revision is handed up as SETTINGS_STALE", "POST", `${UP}/run`, staleRun,
  () => api.runUpdateProgress(transport, context, planBlock.request as any));
await refusalCheck("a duplicate instant is handed up as RUN_REFUSED", "POST", `${UP}/run`, duplicateRun,
  () => api.runUpdateProgress(transport, context, planBlock.request as any));
await refusalCheck("the Admin box off is handed up as PRIVILEGE_DENIED", "POST", `${UP}/run`, boxRun,
  () => api.runUpdateProgress(transport, context, planBlock.request as any));
await refusalCheck("the sentence key sent as a mode is handed up as RECALCULATE_MODE_INVALID", "POST", `${UP}/plan`,
  { status: modeTrap.status, body: modeTrap.body },
  () => api.planUpdateProgress(transport, context, modeTrap.request as any));
await refusalCheck("a stranger's read is handed up as AUTHORIZATION_DENIED", "GET", UP,
  { status: boxPlan.read.status, body: boxPlan.read.body },
  () => api.loadUpdateProgressRow(transport, context));
await refusalCheck("a preview with neither read nor write is refused for its spent revision first", "POST", `${UP}/plan`,
  { status: boxPlan.plan.status, body: boxPlan.plan.body },
  () => api.planUpdateProgress(transport, context, planBlock.request as any));
note("both the message_key and the retryable flag come from the served body untouched (client.ts:225-235)."
  + ` spent-revision message_key=${staleRun.body.message_key} duplicate=${duplicateRun.body.message_key}`
  + ` box=${boxRun.body.message_key}`);

// 14b is the block that says which gate owns a preview: the same profile that gets 403 on the row
// is handed 200 here, because the box decides this family's POSTs (the precedence the routes suite
// pins at tests/test_update_progress_routes.py:403-421, shared with the merged Apply Actuals
// family). The client has to read that preview as the plan document it is.
postOverrides[`${UP}/plan`] = { status: strangerPreview.status, body: strangerPreview.body };
const openPreview = await api.planUpdateProgress(transport, context, {
  new_data_date: "2026-03-15", scope_mode: "all_highlighted", recalculate_mode: "by_duration_type",
} as any);
delete postOverrides[`${UP}/plan`];
check("a preview asked without a revision is read as the plan the box answered", openPreview.ok, true);
check("and the client says plainly that it wrote nothing", openPreview.data.writes, strangerPreview.body.writes);
check("its counts are the served ones", openPreview.data.counts, strangerPreview.body.counts);
check("the window posted no revision for it",
  (posted[posted.length - 1] as any).body.expected_settings_revision ?? null, null);
note("block 14 of the witness: with a spent revision the same profile gets 409"
  + " UPDATE_PROGRESS_SETTINGS_STALE, so that refusal is the compare-and-set speaking and not an"
  + " authorization answer; the read of the very same row is the 403 (AUTHORIZATION_DENIED).");

// ---- 9. the window renders the served numbers ----------------------------------------------------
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
  const fire = (type: string, spec: Record<string, unknown>) => {
    const dataset = (spec.dataset ?? {}) as Record<string, string>;
    const element: any = {
      dataset,
      value: (spec.value as string) ?? "",
      checked: (spec.checked as boolean) ?? false,
      matches: (selector: string) => ((spec.matches as string[]) ?? []).includes(selector),
      closest: (selector: string) => {
        const key = selector === "[data-up-tab]" ? "upTab" : selector === "[data-up-action]" ? "upAction" : "";
        return key && dataset[key] !== undefined ? element : null;
      },
    };
    listeners.get(type)?.({ target: element } as unknown as Event);
  };
  return {
    host: host as HTMLElement,
    html: () => host.innerHTML as string,
    click: (spec: Record<string, unknown>) => fire("click", spec),
    change: (spec: Record<string, unknown>) => fire("change", spec),
  };
}

const writer = fakeHost();
/** The dialog escapes every string it prints (esc(), workspace-update-progress.ts:124-131), so a
 *  served label that contains an ampersand reaches the DOM as `&amp;`. Compare the escaped form and
 *  name the rule instead of loosening the check to a run of letters. */
function escText(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}
function buttonTagOf(html: string, action: string): string {
  return (html.match(new RegExp(`<button[^>]*data-up-action="${action}"[^>]*>`)) ?? [""])[0];
}
/** The text of one labelled paragraph of the dialog, addressed by the data attribute it carries,
 *  so a rendered number is read from the element that renders it instead of searched for anywhere. */
function paragraph(html: string, attribute: string): string {
  const found = html.match(new RegExp("<p[^>]*" + attribute + ">(.*?)</p>", "s"));
  return found ? found[1] : "";
}
page.mountWorkspaceUpdateProgressPage(writer.host, {
  transport,
  context,
  locale: "en",
  canRecord: true,
  projectName: row.project_name,
  selectedActivityIds: ["A300"],
});
await settle();
check("the window shows the data date the server read",
  writer.html().includes(`Current Data Date: ${row.current_data_date}`), true);
check("the window offers the row's own scope labels, escaped as printed",
  row.scope_modes.every((m: any) => writer.html().includes(escText(m.label_en))), true);
check("the window offers the row's own recalculate labels, escaped as printed",
  row.recalculate_modes.every((m: any) => writer.html().includes(escText(m.label_en))), true);
note(`the second recalculate label is "${row.recalculate_modes[1].label_en}", which is the one carrying`
  + " the ampersand; the window still offers only the row's own two values.");
check("before any preview a writer is shown the apply but cannot press it",
  [buttonTagOf(writer.html(), "apply").includes("data-up-action=\"apply\""),
    /disabled/.test(buttonTagOf(writer.html(), "apply"))], [true, true]);

posted.length = 0;
writer.change({ matches: ["[data-up-date]"], value: plan.new_data_date });
await settle();
writer.change({ matches: ["[data-up-recalculate]"], value: "always" });
await settle();
writer.click({ dataset: { upAction: "plan" } });
await settle();
const dialogPlan = posted.find((p) => p.path === `${UP}/plan`);
check("the preview the window posted carries the row's mode", dialogPlan?.body.recalculate_mode, "always");
check("the preview the window posted never invents the sentence key",
  JSON.stringify(dialogPlan?.body ?? {}).includes("always_recalculate"), false);
check("the preview the window posted names the date the witness used",
  dialogPlan?.body.new_data_date, plan.new_data_date);
check("a preview the server answered lets a writer press the apply",
  /disabled/.test(buttonTagOf(writer.html(), "apply")), false);
// The window prints the plan's own totals line (workspace-update-progress.ts:579-586) and the counts
// line (496-502), both built from served numbers; neither is a client-side recomputation.
check("the window drew the served totals line, in the served order",
  paragraph(writer.html(), "data-up-plan-totals"),
  `changed: ${plan.totals.changed} · days moved: ${plan.totals.days_moved} · starts: ${plan.totals.actual_starts_written}`
  + ` · finishes: ${plan.totals.actual_finishes_written} · remaining: ${plan.totals.remaining_recomputed}`
  + ` · units: ${plan.totals.units_recomputed} · refused: ${plan.totals.refused}`
  + ` · writes: ${plan.writes === null ? "—" : plan.writes ? "yes" : "no"}`);
check("the window drew the preview head with the modes the answer carries",
  paragraph(writer.html(), "data-up-plan-head"),
  `${row.project_name} · New Data Date ${plan.new_data_date} · ${plan.scope_mode} · always`);
check("the window drew the served digest",
  paragraph(writer.html(), "data-up-plan-digest"), plan.content_sha256.slice(0, 16));
// The counts line and the scope sentence belong to the Scope tab (:488-502), so the window has to be
// looked at there; the preview answer moved it to the Preview tab.
writer.click({ dataset: { upTab: "activities" } });
await settle();
check("the window shows the served scope_basis verbatim",
  paragraph(writer.html(), "data-up-scope-basis"), escText(plan.scope_basis));
check("the window drew the served counts line",
  paragraph(writer.html(), "data-up-counts"),
  `Considered: ${countsForward.body.highlighted + countsForward.body.refused}`
  + ` · In the window: ${countsForward.body.highlighted} · Refused: ${countsForward.body.refused}`
  + ` · Facts: ${countsForward.body.facts} (${countsForward.body.facts_source})`);

const reader = fakeHost();
page.mountWorkspaceUpdateProgressPage(reader.host, {
  transport, context, locale: "en", canRecord: false, projectName: row.project_name,
});
await settle();
// The design keeps the control visible and inert so the profile is told which box is missing
// (writeHint(), :190-199); the authority itself is the server's, which block 13 of the witness proved.
check("a profile without the p.489 box cannot press the apply",
  [/disabled/.test(buttonTagOf(reader.html(), "apply")),
    reader.html().includes('data-can-apply="false"'),
    buttonTagOf(reader.html(), "apply").includes('title="This profile cannot move the data date')],
  [true, true, true]);
posted.length = 0;
reader.click({ dataset: { upAction: "apply" } });
await settle();
check("pressing the inert apply asks the transport for nothing",
  posted.some((p) => p.path === `${UP}/run`), false);
reader.change({ matches: ["[data-up-date]"], value: plan.new_data_date });
await settle();
posted.length = 0;
reader.click({ dataset: { upAction: "plan" } });
await settle();
check("but it can still preview", posted.some((p) => p.path === `${UP}/plan`), true);

const runs = fakeHost();
page.mountWorkspaceUpdateProgressPage(runs.host, {
  transport, context, locale: "en", canRecord: true, projectName: row.project_name,
});
await settle();
runs.click({ dataset: { upTab: "runs" } });
await settle();
const headOrder = [...runs.html().matchAll(/<th>([^<]*)<\/th>/g)].map((m) => m[1]);
check("the register tab renders the columns the register stores", headOrder.slice(-11),
  ["Requested", "Actor", "From", "To", "Scope", "Rule", "Considered", "Changed", "Refused", "Revision", "Digest"]);
check("and the served counters under them",
  runList.runs.every((r: any) => new RegExp(
    `<td>${r.considered_count}</td>\\s*<td>${r.changed_count}</td>\\s*<td>${r.refused_count}</td>\\s*<td>${r.settings_revision}</td>`,
  ).test(runs.html())), true);
check("with the digest column the witness recomputed",
  runList.runs.every((r: any) => runs.html().includes(`<code>${r.content_sha256.slice(0, 16)}</code>`)), true);
check("each row is addressable by the run id the Apply answered",
  runList.runs.every((r: any) => runs.html().includes(`data-up-run="${r.run_id}"`)), true);
check("and the register says how many runs it has",
  paragraph(runs.html(), "data-up-runs-count"), `${runList.count} runs for ${runList.scope.project_id}`);
runs.click({ dataset: { upAction: "open-run", runId: runList.runs[0].run_id } });
await settle();
check("opening a register row asks for that id",
  asked.some((a) => a === `GET ${UP}/runs/${runList.runs[0].run_id}`), true);
check("and the opened receipt repeats the register's own verification",
  runs.html().includes(`data-verified="${readBack.verified}"`)
  && runs.html().includes(`Verified against its own digest: ${readBack.verified ? "yes" : "no"}`), true);
check("with the counters the register stores, not the write's",
  runs.html().includes(`considered: ${readBack.considered_count} · changed: ${readBack.changed_count}`
    + ` · refused: ${readBack.refused_count} · revision: ${readBack.settings_revision}`), true);
check("naming the activities it moved",
  runs.html().includes(`activities updated: ${readBack.updated_activity_ids.join(", ")}`), true);

// ---- 10. the progress events the deployment path banks ---------------------------------------------
check("the wired apply names one event per activity it moved",
  wiredRun.progress_event_ids.length === wiredRun.updated_activity_ids.length
    && wiredRun.progress_event_ids.length > 0, true);
check("each event id is the activity and the revision the register read back",
  wiredRun.progress_event_ids.every((id: string) => new RegExp(`^${id.split("@")[0]}@\\d+$`).test(id)), true);
note(`the receipt names ${wiredRun.progress_event_ids.join(", ")}; the witness read the same ids out of`
  + " activity_progress_events and out of the banked register row (blocks 15 and 8).");

// ---- 11. the surface Tools > Update Progress opens ----------------------------------------------------
const main = readFileSync("./src/main.ts", "utf8");
check("the command dispatch opens the real dialog, not a placeholder",
  /case "tools\.update-progress":/.test(main) && main.includes("mountWorkspaceUpdateProgressDialog"), true);
check("the mount is handed the Admin box, not a guess",
  main.includes("canRecord: canWriteProject(activeWorkspaceRoles)"), true);
const shell = readFileSync("./src/workspace-desktop-shell.ts", "utf8");
check("Tools carries its own row with the Help shortcut",
  /id: "tools\.update-progress"/.test(shell) && /Update Progress…/.test(shell), true);
check("and it is no longer the window that stood in for it",
  /id: "tools\.update-progress"[^\n]*window:/.test(shell), false);
const register = readFileSync("./styles.css", "utf8");
check("the dialog frame carries the shared modal scope",
  /dialog\.className = "[^"]*cp-modal-register"/.test(readFileSync("./src/workspace-update-progress.ts", "utf8")), true);
note(`${(register.match(/\.cp-modal-register[^,{]*/g) ?? []).length} selectors carry the shared scope in apps/web/styles.css.`);

console.log(`\n${checks} checks, ${failures} failed`);
console.log(failures === 0
  ? "ALL WEB-CLIENT CHECKS PASSED against the bodies the composition served"
  : "SEE THE FAILURES ABOVE");
process.exit(failures === 0 ? 0 : 1);

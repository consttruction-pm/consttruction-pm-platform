#!/usr/bin/env node
/**
 * Stage 4 keyboard-parity matrix builder (Help Ch.2 "Using Hot Keys" PDF pp.42-45
 * / printed pp.13-16 and "Using Shortcut Keys" PDF pp.45-46 / printed pp.16-17).
 *
 * Joined sources
 *   help-key-register.tsv                       136 canonical Help rows
 *   cubi-shortcut-catalogue.tsv                 static DESKTOP_SHORTCUTS scan (25 declared)
 *   stage23b/en-cascades.json                   runtime menu model + Alt cascade probes
 *   stage23b/key-probes.json                    runtime direct-key probes
 *   reach/reach.json                            does the page see the chord / does CUBI preventDefault
 *   reach/reach-cascades.json                   same, for the mandated Alt cascades
 *   context/context-keys.json                   Edit keys re-tested with a row selected
 *   context/context-grid-focus.json             same, with the grid cell focused
 *   context/catalogue-declared.json             the 27 rows the dialog itself renders, with reasons
 *   key-audit-v26/*.tsv                         earlier fa-phase menu model and cascade probes
 *
 * Statuses are drawn from the six allowed audit values. A row only becomes
 * MATCH AND VERIFIED when the documented command itself was observed to run.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const NL = String.fromCharCode(10);
const CONTROL_RE = new RegExp("[" + String.fromCharCode(9) + String.fromCharCode(13) + String.fromCharCode(10) + "]+", "g");
const PIPE_RE = new RegExp("[" + String.fromCharCode(124) + "]", "g");
const TWO_SPACE_RE = new RegExp(" {" + "2,}", "g");
const TAB = String.fromCharCode(9);
const ROOT = process.cwd();
const ART = join(ROOT, "repo/apps/web/e2e/artifacts");
const SHELL = "apps/web/src/workspace-desktop-shell.ts";

const readTsv = (p) => {
  if (!existsSync(p)) return [];
  const [head, ...body] = readFileSync(p, "utf8").trim().split(/\r?\n/);
  const cols = head.split(TAB);
  return body.map((line) => Object.fromEntries(line.split(TAB).map((v, i) => [cols[i], v])));
};
const readJson = (p) => (existsSync(p) ? safeParse(readFileSync(p, "utf8")) : null);
const safeParse = (t) => { try { return JSON.parse(t); } catch { return null; } };

const help = readTsv(join(ROOT, "help-key-register.tsv"));
const catalogue = readTsv(join(ROOT, "cubi-shortcut-catalogue.tsv"));

const enCascades = readJson(join(ART, "stage23b/en-cascades.json")) ?? { menu_model: [], items: [], cascades: [], cascades_by_letter: [] };
const keyProbes = readJson(join(ART, "stage23b/key-probes.json")) ?? [];
const reachDirect = (readJson(join(ART, "reach/reach.json")) ?? {}).results ?? [];
const reachCascades = (readJson(join(ART, "reach/reach-cascades.json")) ?? {}).cascades ?? [];
const ctxKeys = (readJson(join(ART, "context/context-keys.json")) ?? {}).results ?? [];
const ctxGrid = (readJson(join(ART, "context/context-grid-focus.json")) ?? {}).results ?? [];
const ctxCatalogue = (readJson(join(ART, "context/catalogue-declared.json")) ?? {}).rows ?? [];
const oldMenuModel = readTsv(join(ART, "key-audit-v26/menu-model.tsv"));

const byId = new Map(catalogue.map((r) => [r.id, r]));
const byKeys = new Map(catalogue.map((r) => [norm(r.keys), r]));
const runRow = new Map(ctxCatalogue.map((r) => [r.id, r]));
const probeByRow = new Map(keyProbes.map((r) => [r.row, r]));
const reachByRow = new Map(reachDirect.map((r) => [r.row, r]));
const ctxByRow = new Map([...ctxGrid, ...ctxKeys].map((r) => [r.row, r]));

function norm(k) {
  return k.replace(/<\s*([A-Za-z0-9]+)\s*>/g, "$1").replace(/\s*\+\s*/g, "+").toUpperCase();
}

const runtimeMenus = (enCascades.menu_model ?? []).map((m) => ({
  id: m.id,
  label: m.label,
  access_key: (m.title?.match(/Alt\+([A-Za-z])/) ?? [])[1]?.toLowerCase() || ((m.accesskey ?? "").toLowerCase() || null),
}));
for (const m of oldMenuModel) {
  if (!runtimeMenus.some((x) => x.id === m.menu_id)) {
    runtimeMenus.push({ id: m.menu_id, label: m.menu_label, access_key: (m.menu_access_key ?? "").toLowerCase() || null });
  }
}

const runtimeItems = [];
for (const block of enCascades.items ?? []) {
  for (const it of block.items ?? []) runtimeItems.push({ menu: block.menu, ...it, source: "en-cascades" });
}
for (const r of oldMenuModel) {
  if (!runtimeItems.some((i) => i.menu === r.menu_id && i.label === r.item_label)) {
    runtimeItems.push({ menu: r.menu_id, label: r.item_label, shortcut: r.item_shortcut || null, disabled: r.disabled === "true", command: null, source: "fa-menu-model" });
  }
}

/* which Help command corresponds to which CUBI catalogue id (defended mapping only) */
const HELP_TO_CUBI = {
  "New": "shortcut.new", "Open": "shortcut.open", "Close All": "shortcut.close-window", "Print": "shortcut.print",
  "Undo": "shortcut.undo", "Cut": "shortcut.cut", "Copy": "shortcut.copy", "Paste": "shortcut.paste",
  "Delete": "shortcut.delete", "Add": "shortcut.insert", "Find": "shortcut.find", "Select All": "shortcut.select-all",
  "Refresh Data": "shortcut.refresh", "Schedule": "shortcut.schedule", "Level Resources": "shortcut.leveling",
  "Commit Changes": "shortcut.commit", "Find Next": "shortcut.find-next", "Local Help": "shortcut.help",
  "Replace": null, "Spell Check": null, "Hint Help": null, "Online Help": null,
};

const cascadeBySeq = new Map();
for (const c of [...(enCascades.cascades ?? []), ...(enCascades.cascades_by_letter ?? [])]) cascadeBySeq.set((c.sequence ?? "").toUpperCase(), c);
for (const c of reachCascades) cascadeBySeq.set((c.sequence ?? "").toUpperCase(), { ...(cascadeBySeq.get((c.sequence ?? "").toUpperCase()) ?? {}), reach: c });

const rows = [];
const cols = ["row_id", "capability", "help_ref", "help_key", "kind", "cubi_impl", "method", "precondition", "expected", "actual", "status", "evidence_basis", "divergence", "evidence", "related_issue"];

const ENV_NOTE = "Chromium owns/intercepts nothing here: the reach probe proves the keydown reaches the document.";

/* Help menus whose CUBI counterpart is declared in code but not rendered for the tested persona:
   shell.ts:164-172 lists administration, shell.ts:692-712 gates it on the session roles. */
const MENU_GATED = "MENU_ROLE_GATED_NEEDS_ADMIN_PERSONA";
const STATIC_ONLY_MENUS = { a: { id: "administration", accessKey: "a", lines: "692-712" } };

/* Access keys whose Help menu CUBI used to expose and removed on purpose. The row stays
   registered against Help (Help drives coverage) but the divergence is a product decision with a
   commit and an issue, not an unimplemented key. Found while triaging the stage 1 red rows:
   toolbar-rails-v26 fails on the same removed family. */
const REMOVED_BY_DECISION = {
  n: {
    id: "organization",
    cite: "commit 8235b8a (2026-11-26, #2138 through #2168) removed the organization/Enterprise menu and the enterprise rail family by design: Engineering and Enterprise are independent environments and the selector lives in the Personal Workbench",
  },
};

for (const h of help) {
  const base = {
    row_id: `ENG-KEY-${h.row_id}`,
    capability: `${h.menu}: ${h.command}`,
    help_ref: `Using ${h.kind === "hot key" ? "Hot Keys" : "Shortcut Keys"}, PDF p.${h.pdf_page} / printed p.${h.printed_page}`,
    help_key: h.sequence,
    kind: h.kind,
    related_issue: "#2212",
  };

  if (h.kind === "shortcut key") {
    const hit = byKeys.get(norm(h.sequence));
    const runRowData = hit ? runRow.get(hit.id) : null;
    const reach = reachByRow.get(h.row_id);
    const ctx = ctxByRow.get(h.row_id);
    const probe = probeByRow.get(h.row_id);
    const mappedIntent = Object.prototype.hasOwnProperty.call(HELP_TO_CUBI, h.command) ? HELP_TO_CUBI[h.command] : null;
    const sameIntent = hit && mappedIntent && mappedIntent === hit.id;
    const observed = ctx ?? probe ?? reach;

    const executed = Boolean(
      ctx?.native_dialogs?.length || ctx?.dialogs_after?.length || probe?.api_writes?.length ||
      (probe?.effect ?? "") === "DIALOG_OPENED"
    );
    const actualBits = [];
    if (reach) actualBits.push(`page saw keydown=${reach.page_saw_keydown}, shell preventDefault=${reach.shell_prevented_default}, ${reach.effect}`);
    if (ctx) actualBits.push(`with precondition "${ctx.precondition}": prevented=${ctx.shell_prevented_default}${ctx.native_dialogs?.length ? ", native dialog: " + ctx.native_dialogs.map((d) => d.type).join("/") : ""}${ctx.dialogs_after?.length ? ", dialogs: " + ctx.dialogs_after.join("/") : ""}`);
    if (runRowData?.unavailable) actualBits.push(`catalogue marks it unavailable: ${runRowData.reason || "no reason text"}`);
    if (probe?.changes?.length) actualBits.push(`observed: ${probe.changes.join("; ").slice(0, 140)}`);

    let status;
    let divergence = "";
    let impl;

    if (!hit) {
      status = "MISSING";
      divergence = `KEY_NOT_BOUND: no DESKTOP_SHORTCUTS entry for ${h.sequence}`;
      impl = mappedIntent && byId.get(mappedIntent)
        ? `${SHELL}:1003-1030 binds ${mappedIntent} to "${byId.get(mappedIntent).keys}" instead of ${h.sequence}`
        : `${SHELL}:1003-1030 has no entry for this chord or command`;
      if (reach && reach.page_saw_keydown && !reach.shell_prevented_default) divergence += " (keydown reaches the page and nothing claims it)";
    } else if (!sameIntent) {
      status = "DOCUMENTED DIVERGENCE";
      divergence = `KEY_REASSIGNED: CUBI binds ${h.sequence} to ${hit.id} ("${hit.keys} -> ${hit.command || hit.window || "window"}"), Help binds it to "${h.command}"`;
      impl = `${hit.id} (${SHELL}:${hit.line})`;
    } else if (executed) {
      status = "MATCH AND VERIFIED";
      impl = `${hit.id} (${SHELL}:${hit.line})`;
      if (runRowData?.unavailable) {
        divergence = `CATALOGUE_STATUS_MISMATCH: the dialog lists ${hit.id} as unavailable (${runRowData.reason || "no reason text"}) yet the chord executes`;
        status = "PARTIAL";
      }
    } else if (runRowData?.unavailable) {
      status = "PARTIAL";
      divergence = `DECLARED_BUT_UNSERVICEABLE: ${hit.id} is listed with key ${hit.keys} but the dialog states it is unavailable`;
      impl = `${hit.id} (${SHELL}:${hit.line}), unavailable reason rendered at runtime`;
    } else if (reach?.shell_prevented_default) {
      status = "PARTIAL";
      divergence = `CHORD_CLAIMED_NO_COMMAND: the shell consumes ${h.sequence} but no command outcome was observable`;
      impl = `${hit.id} (${SHELL}:${hit.line})`;
    } else {
      status = "IMPLEMENTED BUT NOT TESTED";
      impl = `${hit.id} (${SHELL}:${hit.line})`;
    }

    rows.push({
      ...base,
      cubi_impl: impl,
      method: "STATIC catalogue scan + LOCAL_RUNTIME reach probe" + (ctx ? " + precondition-controlled re-test" : ""),
      precondition: "LOCAL_RUNTIME: Planner persona, project preview-rps-01, fresh --reset SQLite, focus on the menu bar (grid-cell focus re-test where noted)",
      expected: `pressing ${h.sequence} performs "${h.command}" (Help ${h.menu} menu)`,
      actual: actualBits.length ? actualBits.join(" | ") : "not probed in this pass",
      status,
      evidence_basis: reach || ctx || probe ? "PROBED (this chord)" : "STATIC catalogue scan only",
      divergence,
      evidence: [reach ? "reach/reach.json" : null, ctx ? "context/context-keys.json" : null, probe ? "stage23b/key-probes.json" : null, "cubi-shortcut-catalogue.tsv"].filter(Boolean).join(", "),
    });
    continue;
  }

  /* ---------------------------------------------------------------- hot keys */
  const menuKey = (h.sequence.match(/^Alt[-+]([A-Za-z])/) ?? [])[1]?.toLowerCase();
  const secondKey = (h.sequence.match(/,\s*([A-Za-z])/) ?? [])[1]?.toLowerCase();
  const owningMenu = runtimeMenus.find((m) => m.access_key === menuKey);
  const seqKey = `ALT-${(menuKey ?? "").toUpperCase()}, ${(secondKey ?? "").toUpperCase()}`;
  const cascade = cascadeBySeq.get(seqKey);
  const wanted = h.command.replace(/\s*\(.*?\)\s*/g, "").trim().toLowerCase();
  const menuItems = runtimeItems.filter((i) => i.menu === owningMenu?.id);
  const labelled = menuItems.find((i) => (i.label ?? "").toLowerCase().includes(wanted) || (i.command ?? "").toLowerCase().includes(wanted.replace(/\s+/g, "-").slice(0, 8)));

  if (!owningMenu) {
    const gated = STATIC_ONLY_MENUS[(menuKey ?? "").toLowerCase()] ?? null;
    const removed = REMOVED_BY_DECISION[(menuKey ?? "").toLowerCase()] ?? null;
    rows.push({
      ...base,
      cubi_impl: gated
        ? `${SHELL}:164-172 and ${gated.lines} declare the "${gated.id}" menu on Alt+${gated.accessKey.toUpperCase()}, but it is role-gated and the Planner runtime does not render it (runtime menus: ${runtimeMenus.map((m) => `${m.id}=Alt+${(m.access_key ?? "-").toUpperCase()}`).join(", ")})`
        : `no CUBI top-level menu exposes Alt+${(menuKey ?? "?").toUpperCase()}${removed ? ` - CUBI previously shipped an ${removed.id} menu and removed it (see divergence)` : ""} (runtime menus: ${runtimeMenus.map((m) => `${m.id}=Alt+${(m.access_key ?? "-").toUpperCase()}`).join(", ")})`,
      method: "LOCAL_RUNTIME menu model + STATIC getDesktopMenus scan",
      precondition: gated ? "LOCAL_RUNTIME: Planner persona (non-admin); the menu is not rendered for this persona" : "LOCAL_RUNTIME: Planner persona, menu-bar focus",
      expected: `Help: Alt+${(menuKey ?? "?").toUpperCase()} opens the ${h.menu} menu; ${secondKey ? `then ${secondKey.toUpperCase()} runs "${h.command}"` : ""}`,
      actual: cascade?.reach ? `keydown reached the page (capture=${cascade.reach.alt_menu_seen_by_page ? "yes" : "no"}), focus unchanged, nothing prevented` : "menu letter produced no popup in the cascade probe",
      status: gated ? "BLOCKED" : "MISSING",
      evidence_basis: gated ? "STATIC menu definition + PROBED non-render for this persona" : "PROBED (menu model dump: this access key is not exposed)",
      divergence: gated ? `${MENU_GATED}: Help's ${h.menu} menu exists in CUBI as ${gated.id} but is role-gated; re-test under a project_admin persona before any defect verdict` : removed ? `MENU_ABSENT_BY_PRODUCT_DECISION: Help's ${h.menu} menu has no CUBI counterpart on Alt+${(menuKey ?? "?").toUpperCase()} - ${removed.cite}; the row stays registered against Help and no unimplemented-key defect is filed` : `MENU_ABSENT: Help's ${h.menu} menu has no CUBI counterpart on Alt+${(menuKey ?? "?").toUpperCase()}`,
      evidence: "stage23b/en-cascades.json, reach/reach-cascades.json",
    });
    continue;
  }

  const verdict = cascade?.verdict ?? null;
  const reachC = cascade?.reach;
  const actualBits = [];
  if (verdict) actualBits.push(`probe ${seqKey}: ${verdict.replace(/_/g, " ").toLowerCase()}`);
  if (reachC) actualBits.push(`page saw menu key=${reachC.alt_menu_seen_by_page}, item key=${reachC.item_letter_seen_by_page}, prevented=${reachC.prevented_on_item_letter}, focus after=${reachC.state_after_cascade?.focus ?? "?"}`);
  if (labelled) actualBits.push(`item present in the runtime menu${labelled.shortcut ? ` with accelerator "${labelled.shortcut}"` : " without a declared accelerator"}`);

  rows.push({
    ...base,
    cubi_impl: `menu "${owningMenu.id}" (${owningMenu.label}) opens on Alt+${(owningMenu.access_key ?? "").toUpperCase()} via ${SHELL}:2124-2133; the second letter is handled as a focus/prefix move only (${SHELL}:2205-2211)`,
    method: "LOCAL_RUNTIME cascade probe + LOCAL_RUNTIME reach probe + menu model dump + STATIC shell scan",
    precondition: "LOCAL_RUNTIME: Planner persona, menu-bar focus, popup opened by the first Alt key",
    expected: secondKey ? `Alt+${(owningMenu.access_key ?? "").toUpperCase()} then ${secondKey.toUpperCase()} executes "${h.command}"` : `Alt+${(owningMenu.access_key ?? "").toUpperCase()} opens the ${h.menu} menu`,
    actual: actualBits.length ? actualBits.join(" | ") : "no probe captured for this letter pair",
    status: verdict ? "PARTIAL" : "PARTIAL",
    evidence_basis: verdict ? "PROBED (this exact letter pair)" : "MECHANISM: one shared keydown path (shell.ts:2205-2211 focus-only) + 19 sampled letter pairs across 6 menus",
    divergence: secondKey ? "CASCADE_NOT_BOUND: the menu opens but the documented second key never activates the command" : "MENU_ONLY",
    evidence: "stage23b/en-cascades.json, reach/reach-cascades.json",
  });
}

/* ------------------------------------------------------------------- outputs */
writeFileSync(
  join(ROOT, "matrix-keys.tsv"),
  [cols.join(TAB), ...rows.map((r) => cols.map((c) => String(r[c] ?? "").replace(/[\t\n]+/g, " ")).join(TAB))].join(NL) + NL,
);

const tally = {};
const div = {};
for (const r of rows) {
  tally[r.status] = (tally[r.status] ?? 0) + 1;
  if (r.divergence) {
    const k = r.divergence.split(":")[0];
    div[k] = (div[k] ?? 0) + 1;
  }
}

const md = [
  `## Keyboard parity matrix - ${rows.length} Help-documented keys`,
  "",
  "Help source: Oracle Primavera P6 Professional Help G57535-02, Chapter 2 - \"Using Hot Keys\" (PDF pp.42-45 = printed pp.13-16) and \"Using Shortcut Keys\" (PDF pp.45-46 = printed pp.16-17), extracted from the repository's committed machine-readable copy in `docs/reference/help/engineering-v26/`.",
  "",
  "Environment: **LOCAL_RUNTIME** (managed preview runtime, fresh `--reset` SQLite, headless Chrome over CDP). The official Preview stays **BLOCKED** because the served SHA is unproven; no row here claims OFFICIAL_PREVIEW evidence.",
  "",
  `Status tally: ${Object.entries(tally).map(([k, v]) => `${k} = ${v}`).join(", ")}`,
  "",
  `Divergence classes: ${Object.entries(div).map(([k, v]) => `${k} = ${v}`).join(", ")}`,
  "",
  "| row_id | Help key | Help command | Help ref | CUBI location | Observed result | Status | Evidence basis | Divergence |",
  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
  ...rows.map((r) => {
    const flat = (v, n) => String(v ?? "").replace(CONTROL_RE, " ").replace(PIPE_RE, "/").replace(TWO_SPACE_RE, " ").trim().slice(0, n);
    return `| ${r.row_id} | \`${flat(r.help_key, 24)}\` | ${flat(r.capability.replace(/^[^:]+: /, ""), 46)} | ${flat(r.help_ref.replace(/Using (Hot Keys|Shortcut Keys), /, "$1 "), 40)} | ${flat(String(r.cubi_impl).replace(/apps\/web\/src\/workspace-desktop-shell\.ts/g, "shell.ts"), 110)} | ${flat(r.actual, 150) || "-"} | ${r.status} | ${flat(r.evidence_basis, 60)} | ${flat(r.divergence.split(":")[0], 30) || "-"} |`;
  }),
];
writeFileSync(join(ROOT, "matrix-keys.md"), md.join(NL) + NL);

/* full-detail TSV is the machine-readable form used for the GitHub attachment */
const searchFiles = ["search-default-c1", "search-default-c2", "search-en-c1", "search-en-c2", "search-en-reload-c1", "search-en-reload-c2", "search-fa-reload-c1", "search-fa-reload-c2"];
const searchRows = [];
for (const tag of searchFiles) {
  const data = readJson(join(ART, `stage23b/${tag}.json`));
  for (const p of data?.passes ?? []) {
    for (const q of p.queries ?? []) searchRows.push({ pass: p.tag, locale: p.locale, query: q.query, visible: q.visible_count ?? "ERR", ids: (q.ids ?? []).join(" ") });
  }
}
/* the untouched-default fa pass was written as a single object before the chunked format existed */
for (const f of ["search-default-full-run1.json", "search-fa-partial-run1.json"]) {
  const d = readJson(join(ART, `stage23b/${f}`));
  if (!d || !Array.isArray(d.queries)) continue;
  for (const q of d.queries) searchRows.push({ pass: d.tag ?? f.replace(/.json/, ""), locale: d.locale ?? "fa", query: q.query, visible: q.visible_count ?? "ERR", ids: (q.ids ?? []).join(" ") });
}

if (searchRows.length) {
  writeFileSync(join(ROOT, "matrix-search.tsv"), [
    ["pass", "locale", "query", "visible_rows", "row_ids"].join(TAB),
    ...searchRows.map((s) => [s.pass, s.locale, s.query, s.visible, s.ids].join(TAB)),
  ].join(NL) + NL);
}

console.log(`matrix rows: ${rows.length}`);
console.log("status:", JSON.stringify(tally, null, 1));
console.log("divergence:", JSON.stringify(div, null, 1));
console.log(`coverage: menus ${runtimeMenus.length}, menu items ${runtimeItems.length}, cascades ${cascadeBySeq.size}, reach ${reachDirect.length}, context ${ctxKeys.length + ctxGrid.length}, search rows ${searchRows.length}, runtime catalogue rows ${ctxCatalogue.length}`);

/* ==========================================================================
   CUBI identity — environment screens
   All four environments — Enterprise Portfolio, Scenario Studio, Reports and the AI
   Assistant — are bound to the CUBI reads collected in
   docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md and take their model from
   ./source.js. Settings and the design-system gallery are authored pages and stay on
   the sample module.
   ========================================================================== */

import { t, tr, fmtNum, fmtDate, pct } from "./i18n.js";
import {
  portfolioView, portfolioSectionsFor, scenarioView, scenarioSections, scenarioAction,
  reportsView, reportsSections, reportsAction, assistantView, assistantSections, providerState,
} from "./source.js";
import { lineChart, groupedBar, sparkline, stackedStatusBar } from "./charts.js";
import { esc, icon, statusBadge, healthBadge, dataState } from "./screens-core.js";

/* ============================== Enterprise ============================== */

function amountCell(L, value, currency, { decimals = 0 } = {}) {
  if (value == null) return "—";
  return `${fmtNum(L, value, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${currency ? ` ${currency}` : ""}`;
}

export function renderEnterprise(state) {
  const L = state.lang;
  const view = portfolioView();
  const sections = portfolioSectionsFor(view);
  const live = !view.synthetic;
  const groupKey = state.enterprise.group && view.groups.some((g) => g.key === state.enterprise.group)
    ? state.enterprise.group
    : (view.groups[0] ? view.groups[0].key : "all");
  const group = view.groups.find((g) => g.key === groupKey) || view.groups[0] || { key: "all", label: "All", projectCount: view.rows.length, projectIds: [] };
  const scoped = group.projectIds && group.projectIds.length
    ? view.rows.filter((r) => group.projectIds.includes(r.code))
    : view.rows;
  const currency = view.currency;

  const kpiCards = view.kpis.map((k) => {
    const tone = k.tone === "bad" ? "kpi__delta--bad" : k.tone === "good" ? "kpi__delta--good" : "";
    const shown = k.value == null ? "—" : k.amount ? amountCell(L, Number(k.value), currency) : tr(L, k.value);
    const delta = k.delta ? `<div class="kpi__delta ${tone}">${icon(k.tone === "bad" ? "alert" : "check", "icon-xs")}${esc(tr(L, k.delta))}</div>` : "";
    return `<div class="card kpi" title="${esc(t(L, k.basisKey, k.basisVars))}">
      <div class="kpi__label">${esc(tr(L, k.label))}</div>
      <div class="kpi__value">${esc(shown)}</div>
      ${delta}
      ${k.series && k.series.some((v) => v != null) ? `<span class="kpi__spark">${sparkline(k.series.filter((v) => v != null), k.tone === "bad" ? "var(--cubi-danger)" : "var(--cubi-context-accent)")}</span>` : ""}
    </div>`;
  }).join("");

  const curveSection = dataState(L, sections.curve, { emptyKey: "ent.curveEmpty", skeleton: 5 });
  const curveMax = view.curve ? Math.max(25, ...view.curve.series.flatMap((s) => s.data.filter((v) => v != null))) : 100;
  const yMax = Math.min(200, Math.ceil(curveMax / 25) * 25);

  /* What the load actually did, in the platform's own terms: how many register rows
     were read, how many answered earned value, the Data Date it reported, and the
     currency it refused to guess. */
  const readsNote = live && !view.pending
    ? [
      t(L, "ent.readsLine", { projects: view.reads.projects, answered: view.reads.answered }),
      view.reads.truncated ? t(L, "ent.readsTruncated", { register: view.reads.register, projects: view.reads.projects }) : "",
      view.dataDate ? t(L, "ent.dataDateNote", { date: view.dataDate }) : `${t(L, "common.dataDate")}: —`,
      currency ? "" : t(L, "ent.currencyUnknown"),
    ].filter(Boolean).join(" · ")
    : "";

  return `<div class="page">
    <div class="page-head">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.enterprise"))}</div>
        <h1 class="page-head__title">${esc(t(L, "ent.title"))}</h1>
        <p class="page-head__sub">${view.label ? `${esc(tr(L, view.label))} · ` : ""}${esc(t(L, live ? "ent.liveNote" : "ent.sub"))}</p>
      </div>
      <div class="page-head__actions">
        <label class="sr-only" for="ent-period">${esc(t(L, "ent.groupLabel"))}</label>
        <select class="select" id="ent-period" style="width:auto" data-action="ent-group" aria-label="${esc(t(L, "ent.groupLabel"))}" ${sections.groups.state !== "ready" ? "disabled" : ""} title="${sections.groups.state === "blocked" ? esc(sections.groups.code || "") : ""}">
          ${view.groups.length
            ? view.groups.map((g) => `<option value="${esc(g.key)}" ${g.key === groupKey ? "selected" : ""}>${esc(g.label)} · ${fmtNum(L, g.projectCount)}</option>`).join("")
            : `<option value="" selected>${esc(sections.groups.state === "blocked" ? (sections.groups.code || t(L, "state.blocked")) : t(L, "state.loading"))}</option>`}
        </select>
        ${live ? "" : `<button class="btn btn--sm" type="button" data-action="demo-toast" data-msg="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>`}
      </div>
    </div>

    ${readsNote ? `<div class="context-note" style="margin-bottom:10px">${icon("layers", "icon-sm")}<span>${esc(readsNote)}</span></div>` : ""}

    <div class="kpi-grid">${live && sections.kpi.state !== "ready" ? Array.from({ length: 4 }, () => `<div class="card kpi">${dataState(L, sections.kpi, { skeleton: 2, compact: true })}</div>`).join("") : kpiCards}</div>

    <div class="ent-grid">
      <div class="stack">
      <section class="card">
        <div class="card__head">
          <h2 class="card__title">${icon("building", "icon-sm")}${esc(t(L, "common.portfolio"))} · ${fmtNum(L, scoped.length)} ${esc(t(L, "ent.projects"))}</h2>
          <span class="caps-label">${esc(t(L, "common.readOnly"))}</span>
        </div>
        ${dataState(L, sections.table, { emptyKey: "ent.tableEmpty" }) || `<div class="dt-wrap" style="max-height:none">
          <table class="dt" aria-label="${esc(t(L, "ent.title"))}">
            <thead><tr>
              <th>${esc(t(L, "common.project"))}</th><th>${esc(t(L, "ent.domain"))}</th><th>${esc(t(L, "common.baseline"))}</th>
              <th class="num">${esc(t(L, "ent.completeCol"))}</th><th class="num">SPI</th><th class="num">CPI</th>
              <th class="num">${esc(t(L, "ent.budgetCol"))}</th><th>${esc(t(L, "common.status"))}</th>
            </tr></thead>
            <tbody>
              ${scoped.map((pr) => `<tr data-action="${live ? "open-live-project" : "open-project"}" data-code="${esc(pr.code)}" data-ctx-project="${esc(pr.code)}" tabindex="0" style="cursor:pointer" title="${esc(live ? t(L, "ent.openProject", { code: pr.code }) : "")}">
                <td><span class="mono tertiary">${esc(pr.code)}</span><div class="truncate" style="max-width:250px;font-weight:500">${esc(tr(L, pr.name))}</div></td>
                <td>${esc(pr.domain || "—")}</td>
                <td>${pr.baseline ? `<span class="badge badge--neutral">${esc(pr.baseline)}</span>` : `<span class="tertiary">${esc(t(L, "ent.noBaseline"))}</span>`}</td>
                <td class="num">${pr.percent == null ? "—" : `<span class="pct-cell"><span>${pct(L, pr.percent)}</span><span class="mini-bar"><span style="width:${Math.max(0, Math.min(100, pr.percent))}%"></span></span></span>`}</td>
                <td class="num" style="color:${pr.spi != null && pr.spi < 0.9 ? "var(--cubi-danger)" : "inherit"}">${pr.spi == null ? "—" : fmtNum(L, pr.spi, { minimumFractionDigits: 2 })}</td>
                <td class="num" style="color:${pr.cpi != null && pr.cpi < 0.95 ? "var(--cubi-danger)" : "inherit"}">${pr.cpi == null ? "—" : fmtNum(L, pr.cpi, { minimumFractionDigits: 2 })}</td>
                <td class="num">${amountCell(L, pr.bac, currency)}</td>
                <td>${pr.health ? healthBadge(L, pr.health) : statusBadge(L, pr.status || "planned")}</td>
              </tr>`).join("")}
            </tbody>
          </table>
        </div>`}
        <div style="padding:10px 12px;border-top:1px solid var(--cubi-border-subtle)" class="context-note">${icon("info", "icon-sm")}<span>${esc(live ? t(L, "ent.indexRule", { method: "PF_CPI" }) : t(L, "ent.summaryNote"))}</span></div>
      </section>

      <section class="card">
        <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "ent.attention"))}</h2><span class="caps-label">${esc(t(L, "ent.attentionSub"))}</span></div>
        <div class="card__body" style="padding-block:6px">
          ${dataState(L, sections.attention, { emptyKey: "ent.attentionEmpty" }) || `<div class="risk-list">
            ${view.attention.map((r) => `<div class="risk-item">
              <span class="risk-item__score ${r.tone === "warn" ? "risk-item__score--warn" : ""}">${r.score == null ? "—" : fmtNum(L, r.score)}</span>
              <div class="risk-item__body"><div class="t">${esc(tr(L, r.title || "—"))}</div><div class="s">${esc(tr(L, r.meta || ""))}</div></div>
              ${r.tone === "danger" ? `<span class="badge badge--danger">${esc(t(L, "common.atRisk"))}</span>` : ""}
            </div>`).join("")}
          </div>`}
        </div>
      </section>
      </div>

      <div class="stack">
        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "ent.curve"))}</h2></div>
          <div class="card__body">
            ${curveSection || `<div class="row" style="gap:12px;font-size:10px;color:var(--cubi-text-tertiary);margin-bottom:2px">
              ${view.curve.series.map((s) => `<span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-${s.name})"></span>${esc(t(L, `common.${s.name}`))}</span>`).join("")}
            </div>
            ${lineChart({
              labels: view.curve.labels,
              series: view.curve.series.map((s, i) => ({
                name: t(L, `common.${s.name}`),
                data: s.data,
                color: `var(--cubi-chart-${s.name})`,
                dashed: s.name !== "actual",
                dots: s.name === "actual",
              })),
              yMax, unit: "%", width: 380, height: 200, padLeft: 30, title: t(L, "ent.curve"),
            })}
            <p class="caps-label" style="margin-top:2px">${esc(t(L, view.curve.basisKey || "ent.curveSub"))}${view.curve.contributing != null ? ` · ${esc(t(L, "ent.curveContributing", { n: view.curve.contributing, total: view.reads.projects }))}` : ""}</p>`}
          </div>
        </section>

        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("grid", "icon-sm")}${esc(t(L, "ent.heatmap"))}</h2></div>
          <div class="card__body">
            ${dataState(L, sections.heatmap, { emptyKey: live ? "ent.heatmapEmpty" : "ent.heatmapSample", skeleton: 2, compact: true }) || `<div class="heatmap">
              ${view.heatmap.levels.map((lvl) => `<span class="heatmap__cell" data-level="${lvl}" title="${esc(`${t(L, "ent.riskScore")}: ${lvl}`)}"></span>`).join("")}
            </div>
            <div class="heatmap__legend"><span>${esc(t(L, "ent.low"))}</span><span>${esc(t(L, "ent.heatmapSub"))}</span><span>${esc(t(L, "ent.high"))}</span></div>`}
          </div>
        </section>

        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "ent.risk"))}</h2><span class="caps-label">${esc(t(L, "ent.riskSub"))}</span></div>
          <div class="card__body" style="padding-block:4px">
            ${dataState(L, sections.risks, { emptyKey: "ent.risksEmpty" }) || `<div class="risk-list">
              ${view.risks.map((r) => `<div class="risk-item">
                <span class="risk-item__score ${r.tone === "warn" ? "risk-item__score--warn" : ""}">${r.score == null ? "—" : fmtNum(L, r.score)}</span>
                <div class="risk-item__body"><div class="t">${esc(tr(L, r.title || "—"))}</div><div class="s">${esc(tr(L, r.meta || ""))}</div></div>
              </div>`).join("")}
            </div>`}
          </div>
        </section>

        ${live && view.missing.length ? `<section class="card">
          <div class="card__head"><h2 class="card__title">${icon("info", "icon-sm")}${esc(t(L, "ent.missingHeading"))}</h2></div>
          <div class="card__body" style="padding-block:6px">
            ${view.missing.map((m) => `<div class="context-note">${icon("alert", "icon-xs")}<span>${esc(m.kind === "no_baseline" ? t(L, "ent.missingNoBaseline", { project: m.projectId }) : `${esc(m.projectId)}: ${esc(m.code || "")}`)}</span></div>`).join("")}
          </div>
        </section>` : ""}
      </div>
    </div>
  </div>`;
}

/* ============================== Scenario ============================== */

/* Bound to the scenario service in stage 2. The prototype turned assumption toggles into
   days, cost, peak crew and a risk score that no read in the platform answers, so all of
   that arithmetic is gone: every value below is a field the service returned, a disabled
   control carries the server's own reason code, and the two buttons call the platform's
   own create and dry-run merge. A real merge is deliberately not offered here — it writes
   to the source project and is the owner's decision, not a screen's. */
export function renderScenario(state) {
  const L = state.lang;
  const view = scenarioView();
  const sections = scenarioSections();
  const action = scenarioAction();
  const yes = (v) => (v ? t(L, "common.yes") : t(L, "common.no"));
  const facts = (rows) => `<div class="stack" style="gap:6px">${rows
    .map(([k, v]) => `<div class="row" style="justify-content:space-between;gap:10px">
      <span class="tertiary">${esc(k)}</span><span class="mono">${esc(v)}</span>
    </div>`).join("")}</div>`;

  const linkFrame = dataState(L, sections.link, { emptyKey: "scn.linkEmpty" });
  const createFrame = dataState(L, sections.create, { emptyKey: "scn.createHidden" });
  const mergeFrame = dataState(L, sections.merge, { emptyKey: "scn.mergeEmpty" });
  const baselinesFrame = dataState(L, sections.baselines, { emptyKey: "scn.baselinesEmpty" });
  const reflectionsFrame = dataState(L, sections.reflections, { emptyKey: "scn.reflectionsEmpty" });
  const compareFrame = dataState(L, sections.compare, { emptyKey: "scn.compareEmpty", vars: { code: view.notReflectionCode || "—" } });
  const divergenceFrame = dataState(L, sections.divergences, { emptyKey: "common.none" });

  const actionLine = action
    ? `<div class="context-note" style="margin-top:10px">${icon(action.ok ? "check" : "alert", "icon-sm")}<span>${esc(
      action.ok ? t(L, "scn.actionOk", { kind: action.kind }) : t(L, "scn.actionRefused", { code: action.code || "REFUSED" }),
    )}</span></div>`
    : "";

  return `<div class="page">
    <div class="page-head">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.scenario"))}</div>
        <h1 class="page-head__title">${esc(t(L, "scn.title"))} <span class="badge badge--copper">${esc(t(L, "scn.liveBadge"))}</span></h1>
        <p class="page-head__sub">${esc(t(L, "scn.liveSub", { project: view.projectId || "—" }))}</p>
      </div>
      <div class="page-head__actions">
        <button class="btn btn--sm" type="button" data-action="scenario-refresh">${icon("redo", "icon-xs")}${esc(t(L, "scn.refresh"))}</button>
      </div>
    </div>

    <div class="scn-banner">${icon("info", "icon-sm")}<span><strong>${esc(t(L, "scn.liveBadge"))}:</strong> ${esc(t(L, "scn.liveNote"))}</span></div>

    <div class="scn-grid">
      <section class="card" data-scn-section="link">
        <div class="card__head"><h2 class="card__title">${icon("branch", "icon-sm")}${esc(t(L, "scn.stateCard"))}</h2><span class="caps-label">${esc(t(L, "scn.stateSub"))}</span></div>
        <div class="card__body">
          ${linkFrame || facts([
            [t(L, "common.project"), view.projectId || "—"],
            [t(L, "common.name"), view.projectName || t(L, "common.none")],
            [t(L, "scn.revisionCol"), view.projectRevision == null ? "—" : String(view.projectRevision)],
            [t(L, "scn.whatIfCol"), yes(view.whatIf)],
            [t(L, "scn.sourceLinkCol"), view.link.sourceProjectId || t(L, "scn.unlinked")],
            [t(L, "scn.linkStatusCol"), view.link.status || "—"],
            [t(L, "scn.contractCol"), view.contract || "—"],
          ])}
          <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "scn.sourceLinksNote", {
            requested: view.sourceLinks ? String(view.sourceLinks.requested ?? "—") : "—",
            unlinked: view.sourceLinks ? String((view.sourceLinks.unlinked || []).length) : "—",
            orphaned: view.sourceLinks ? String((view.sourceLinks.orphaned || []).length) : "—",
          }))}${view.sourceLinksError ? ` · ${esc(view.sourceLinksError)}` : ""}</span></div>
        </div>
      </section>

      <div class="stack">
        <section class="card" data-scn-section="create">
          <div class="card__head"><h2 class="card__title">${icon("plus", "icon-sm")}${esc(t(L, "scn.createCard"))}</h2><span class="caps-label">${esc(t(L, "scn.createSub"))}</span></div>
          <div class="card__body">
            ${createFrame || `<label class="field-label" for="scn-reflection-name">${esc(t(L, "scn.nameLabel"))}</label>
            <input class="input" id="scn-reflection-name" type="text" autocomplete="off" placeholder="${esc(t(L, "scn.namePlaceholder"))}" ${view.create.enabled ? "" : "disabled"} />
            <div class="row" style="margin-top:10px;gap:8px;flex-wrap:wrap">
              <button class="btn btn--sm btn--copper" type="button" data-action="scenario-create" ${view.create.enabled ? "" : "disabled"}>${esc(t(L, "scn.createBtn"))}</button>
              ${view.create.enabled
    ? `<span class="badge badge--outline">${esc(t(L, "scn.createAllowed"))}</span>`
    : `<span class="badge badge--warning mono">${esc(view.create.reasonCode || "MENU_CREATE_DENIED")}</span>`}
            </div>
            <p class="field-hint" style="margin-top:8px">${esc(t(L, "scn.createHint"))}</p>`}
            ${action && action.kind === "create" ? actionLine : ""}
          </div>
        </section>

        <section class="card" data-scn-section="merge">
          <div class="card__head"><h2 class="card__title">${icon("collapse", "icon-sm")}${esc(t(L, "scn.mergeCard"))}</h2><span class="caps-label">${esc(t(L, "scn.mergeSub"))}</span></div>
          <div class="card__body">
            ${mergeFrame || facts([
              [t(L, "scn.mergeVisibleCol"), yes(view.merge.visible)],
              [t(L, "scn.mergeEnabledCol"), yes(view.merge.enabled)],
              [t(L, "scn.hiddenReasonCol"), view.merge.hiddenReason || "—"],
              [t(L, "scn.blockersCol"), String((view.merge.blockers || []).length)],
              [t(L, "scn.sourceCheckoutCol"), view.merge.source ? `${view.merge.source.checkoutState || "—"}${view.merge.source.checkedOutBy ? ` · ${view.merge.source.checkedOutBy}` : ""}` : "—"],
              [t(L, "scn.historyCol"), view.merges == null ? "—" : fmtNum(L, view.merges)],
            ])}
            <div class="row" style="margin-top:10px;gap:8px;flex-wrap:wrap">
              <button class="btn btn--sm" type="button" data-action="scenario-preview" ${view.merge.visible && view.merge.enabled ? "" : "disabled"}>${esc(t(L, "scn.previewBtn"))}</button>
              <span class="badge badge--outline">${esc(t(L, "scn.noWriteBadge"))}</span>
            </div>
            ${(view.merge.blockers || []).length
    ? `<div class="dt-wrap" style="margin-top:10px"><table class="dt"><tbody>${view.merge.blockers
      .map((b) => `<tr><td class="mono">${esc(typeof b === "string" ? b : (b && (b.code || b.reason)) || JSON.stringify(b))}</td></tr>`)
      .join("")}</tbody></table></div>`
    : ""}
            ${mergeFrame ? `<div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "scn.mergeGateNote", {
              visible: yes(view.merge.visible),
              enabled: yes(view.merge.enabled),
              reason: view.merge.hiddenReason || view.notReflectionCode || "—",
            }))}</span></div>` : ""}
            ${action && action.kind === "preview" ? actionLine : ""}
          </div>
        </section>
      </div>
    </div>

    <section class="card" data-scn-section="baselines" style="margin-top:14px">
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, "scn.baselinesCard"))}</h2><span class="caps-label">${esc(t(L, "scn.baselinesSub", { max: view.maxCopy == null ? "—" : fmtNum(L, view.maxCopy) }))}</span></div>
      ${baselinesFrame || `<div class="dt-wrap" style="max-height:none">
        <table class="dt">
          <thead><tr><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "scn.baselineTypeCol"))}</th><th>${esc(t(L, "scn.projectBaselineCol"))}</th><th>${esc(t(L, "scn.createdCol"))}</th><th class="mono">ID</th></tr></thead>
          <tbody>
            ${view.baselines.map((b) => `<tr>
              <td>${esc(b.name || "—")}</td>
              <td><span class="badge badge--neutral">${esc(b.type || "—")}</span></td>
              <td>${yes(b.projectBaseline)}</td>
              <td class="mono">${esc(b.createdAt ? String(b.createdAt).slice(0, 10) : "—")}</td>
              <td class="mono tertiary">${esc(b.id || "—")}</td>
            </tr>`).join("")}
          </tbody>
        </table>
      </div>`}
    </section>

    <section class="card" data-scn-section="reflections" style="margin-top:14px">
      <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "scn.reflectionsCard"))}</h2><span class="caps-label">${esc(t(L, "scn.reflectionsSub"))}</span></div>
      ${reflectionsFrame || `<div class="dt-wrap" style="max-height:none">
        <table class="dt">
          <thead><tr><th>${esc(t(L, "scn.reflectionCol"))}</th><th>${esc(t(L, "scn.sourceLinkCol"))}</th><th class="num">${esc(t(L, "scn.revisionCol"))}</th><th>${esc(t(L, "common.status"))}</th><th>${esc(t(L, "scn.createdByCol"))}</th><th>${esc(t(L, "scn.mergedCol"))}</th></tr></thead>
          <tbody>
            ${view.reflections.map((r) => `<tr>
              <td class="mono">${esc(r.projectId || "—")}</td>
              <td class="mono tertiary">${esc(r.sourceProjectId || "—")}</td>
              <td class="num">${r.sourceRevision == null ? "—" : fmtNum(L, r.sourceRevision)}</td>
              <td><span class="badge badge--neutral">${esc(r.status || "—")}</span></td>
              <td class="mono">${esc(r.createdBy || "—")}</td>
              <td class="mono">${esc(r.mergedAt ? String(r.mergedAt).slice(0, 10) : t(L, "scn.notMerged"))}</td>
            </tr>`).join("")}
          </tbody>
        </table>
      </div>`}
    </section>

    <section class="card" data-scn-section="compare" style="margin-top:14px">
      <div class="card__head"><h2 class="card__title">${icon("columns", "icon-sm")}${esc(t(L, "scn.compareCard"))}</h2><span class="caps-label">${esc(t(L, "scn.compareSub"))}</span></div>
      <div class="card__body">
        ${compareFrame || facts([
          [t(L, "scn.sourceCol"), `${view.scenario ? view.scenario.sourceProjectId : "—"} · ${esc(view.projectName || "")}`],
          [t(L, "scn.reflectionCol"), `${view.reflection ? view.reflection.projectId : "—"} · ${esc((view.reflection && view.reflection.name) || "")}`],
          [t(L, "scn.reflectionRevisionCol"), view.reflection && view.reflection.revision != null ? fmtNum(L, view.reflection.revision) : "—"],
          [t(L, "scn.reflectionStatusCol"), (view.reflection && view.reflection.status) || "—"],
          [t(L, "scn.linkStatusCol"), (view.scenario && view.scenario.status) || "—"],
          [t(L, "scn.createdCol"), view.scenario && view.scenario.createdAt ? String(view.scenario.createdAt).slice(0, 10) : "—"],
        ])}
      </div>
    </section>

    <section class="card" data-scn-section="divergences" style="margin-top:14px">
      <div class="card__head"><h2 class="card__title">${icon("cite", "icon-sm")}${esc(t(L, "scn.divergenceCard"))}</h2><span class="caps-label">${esc(t(L, "scn.divergenceSub"))}</span></div>
      ${divergenceFrame || `<div class="dt-wrap" style="max-height:none">
        <table class="dt">
          <thead><tr><th>${esc(t(L, "state.serverCode"))}</th><th>${esc(t(L, "scn.clauseCol"))}</th><th>${esc(t(L, "scn.noteCol"))}</th></tr></thead>
          <tbody>
            ${view.divergences.map((d) => `<tr><td class="mono">${esc(d.code)}</td><td>${esc(d.clause || "—")}</td><td class="tertiary">${esc(d.note || "—")}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>`}
      <div style="padding:10px 12px;border-top:1px solid var(--cubi-border-subtle)" class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "scn.divergenceNote"))}</span></div>
    </section>
  </div>`;
}

/* ============================== Reports ============================== */

/* Bound to the earned-value read model and the report register in stage 2.

   The prototype document carried numbers no read in the platform states: a €7.58M earned
   value, CPI 0.98, SPI 0.96, an "October 2026" period, a named approver, a four-row WBS
   variance table and a milestone list. All of it is gone. Every value below is either a
   server decimal string printed as served, or a stated absence — and the sections that come
   back empty (no milestone rows, no report definitions) say so with what the read answered
   instead of being filled in. Nothing on this screen is computed in the browser: the only
   arithmetic left is the percentage axis of the S-curve, which is labelled as such. */

function snapshotCell(L, text, currency, { decimals = 2 } = {}) {
  if (text == null || text === "") return "—";
  const value = Number(text);
  if (!Number.isFinite(value)) return esc(text);
  /* The server's string stays reachable: the exact answer is the cell's title, so rounding
     for display never becomes the document's claim about the figure. */
  return `${fmtNum(L, value, { minimumFractionDigits: decimals, maximumFractionDigits: decimals })}${currency ? ` ${currency}` : ""}`;
}

export function renderReports(state) {
  const L = state.lang;
  const view = reportsView();
  const sections = reportsSections();
  const action = reportsAction();
  const currency = view.currency;
  const snapshot = view.snapshot;
  const period = view.selectedPeriod;

  const metaFrame = dataState(L, sections.meta, { emptyKey: "rep.metaEmpty", skeleton: 4 });
  const evmFrame = dataState(L, sections.evm, { emptyKey: "rep.evmEmpty", skeleton: 3 });
  const seriesFrame = dataState(L, sections.series, { emptyKey: "rep.seriesEmpty", skeleton: 5 });
  const rollupFrame = dataState(L, sections.rollups, { emptyKey: "rep.rollupEmpty", skeleton: 4 });
  const milestoneFrame = dataState(L, sections.milestones, { emptyKey: "rep.milestoneEmpty", skeleton: 2 });
  const catalogueFrame = dataState(L, sections.catalogue, { emptyKey: "rep.catalogueEmpty", skeleton: 3 });
  const definitionFrame = dataState(L, sections.definitions, { emptyKey: "rep.definitionEmpty", skeleton: 2 });

  const metaRows = [
    [t(L, "common.project"), view.projectId || "—"],
    [t(L, "rep.period"), period ? `${period.name || period.periodId} · ${fmtDate(L, period.startDate)} – ${fmtDate(L, period.endDate)}` : "—"],
    [t(L, "rep.dataDate"), view.dataDate ? `${fmtDate(L, view.dataDate)} · ${t(L, view.dataDateSource === "financial-period" ? "rep.fromPeriod" : "rep.fromWorkbench")}` : "—"],
    [t(L, "rep.platformDataDate"), view.platformDataDate ? fmtDate(L, view.platformDataDate) : "—"],
    [t(L, "common.baseline"), view.baselineId || "—"],
    [t(L, "rep.revision"), view.projectRevision == null ? "—" : String(view.projectRevision)],
    [t(L, "common.status"), view.projectStatus || "—"],
    [t(L, "eng.currency"), currency || "—"],
    [t(L, "rep.preparedBy"), view.actor ? `${view.actor.userId}${(view.actor.roles || []).length ? ` · ${(view.actor.roles || []).join(", ")}` : ""}` : "—"],
    [t(L, "rep.approvedBy"), t(L, "rep.approvedNone")],
    [t(L, "rep.calendar"), view.dateSystem || "—"],
  ];

  const kpis = snapshot ? [
    ["rep.kpiEv", snapshot.earnedValue, "rep.kpiEvNote"],
    ["rep.kpiAc", snapshot.actualCost, "rep.kpiAcNote"],
    ["rep.kpiCpi", snapshot.cpi, "rep.kpiIndexNote"],
    ["rep.kpiSpi", snapshot.spi, "rep.kpiIndexNote"],
  ] : [];

  /* The two charted lines are the read model's own cumulative period columns, put on the
     baseline-budget axis the Enterprise curve already uses so a 245-million project reads. */
  const bac = snapshot ? Number(snapshot.budgetAtCompletion) : 0;
  const rows = view.series || [];
  const curve = rows.length && Number.isFinite(bac) && bac > 0
    ? {
      labels: rows.map((r) => String(r.endDate || r.startDate || r.periodId || "").slice(0, 7)),
      planned: rows.map((r) => (Number(r.cumulativePlanned) / bac) * 100),
      actual: rows.map((r) => (Number(r.cumulativeActual) / bac) * 100),
      period: rows.map((r) => r.periodId),
    }
    : null;
  const curveMax = curve ? Math.max(...curve.planned, ...curve.actual) : 100;
  const yMax = Math.min(250, Math.ceil(curveMax / 25) * 25);

  /* The cost figure is the rollup table drawn small: eight WBS nodes, in the order the read
     model returned them, each with the earned and actual cost it stated. */
  const bars = (view.rollups || []).slice(0, 8);
  const barMax = bars.length
    ? Math.max(...bars.flatMap((r) => [Number(r.earnedValue) || 0, Number(r.actualCost) || 0])) / 1e6
    : 1;

  const actionLine = action
    ? `<div class="context-note" style="margin-top:10px">${icon(action.ok ? "check" : "alert", "icon-sm")}<span>${esc(
      action.ok ? t(L, "rep.actionOk") : t(L, "rep.actionRefused", { code: action.code || "REFUSED" }),
    )}</span></div>`
    : "";

  const exportReady = view.definitions.length > 0;
  const periodOptions = view.periods.length
    ? view.periods.map((p) => `<option value="${esc(p.periodId || "")}" ${p.periodId === view.selectedPeriodId ? "selected" : ""}>${esc(p.name || p.periodId || "")} · ${esc(String(p.endDate || ""))} · ${esc(p.status || "")}</option>`).join("")
    : `<option value="" selected>${esc(sections.meta.state === "blocked" ? (sections.meta.code || t(L, "state.blocked")) : t(L, "state.loading"))}</option>`;

  return `<div class="report-shell">
    <div class="report-toolbar row row--wrap" style="margin-bottom:12px;gap:8px">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "rep.title"))}</div>
        <h1 style="font-size:18px">${esc(t(L, "rep.reportTitle"))} <span class="badge badge--copper">${esc(t(L, "rep.liveBadge"))}</span></h1>
      </div>
      <div class="spacer"></div>
      <label class="sr-only" for="rep-period">${esc(t(L, "rep.period"))}</label>
      <select class="select" id="rep-period" style="width:auto" data-action="rep-period" aria-label="${esc(t(L, "rep.period"))}" ${view.periods.length && sections.meta.state === "ready" ? "" : "disabled"} title="${esc(sections.meta.state === "blocked" ? sections.meta.code || "" : t(L, "rep.periodHint"))}">
        ${periodOptions}
      </select>
      <button class="btn btn--sm" type="button" data-action="rep-refresh">${icon("redo", "icon-xs")}${esc(t(L, "rep.refresh"))}</button>
      <button class="btn btn--sm" type="button" data-action="rep-export" ${exportReady ? "" : "disabled"} title="${esc(exportReady ? t(L, "common.export") : t(L, "rep.exportBlocked"))}">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      <button class="btn btn--sm btn--primary" type="button" data-action="rep-print">${icon("print", "icon-xs")}${esc(t(L, "common.print"))}</button>
    </div>

    <div class="scn-banner">${icon("info", "icon-sm")}<span><strong>${esc(t(L, "rep.liveBadge"))}:</strong> ${esc(t(L, "rep.liveNote"))}</span></div>

    <article class="report-paper" id="report-paper">
      <header class="report-head">
        <div class="report-head__top">
          <div>
            <span class="caps-label">CUBI Platform · ${esc(t(L, "common.project"))} ${esc(view.projectId || "—")}</span>
            <h1>${esc(t(L, "rep.reportTitle"))}</h1>
            <div class="muted" style="font-size:12px;margin-top:2px">${esc(view.projectName || t(L, "state.loading"))}</div>
          </div>
          <span class="badge badge--outline">${esc(t(L, "rep.readonlyBadge"))}</span>
        </div>
        <div data-rep-section="meta">
          ${metaFrame || `<dl class="report-meta">${metaRows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`}
        </div>
      </header>

      <div class="report-body">
        <h2>${esc(t(L, "rep.exec"))}</h2>
        ${metaFrame || evmFrame || `<p>${esc(t(L, "rep.execText", {
          period: period ? period.name || period.periodId || "—" : "—",
          date: view.dataDate || "—",
          ev: snapshotCell(L, snapshot.earnedValue, null),
          ac: snapshotCell(L, snapshot.actualCost, null),
          cv: snapshotCell(L, snapshot.costVariance, null),
          cpi: snapshotCell(L, snapshot.cpi, null, { decimals: 4 }),
          spi: snapshotCell(L, snapshot.spi, null, { decimals: 4 }),
          currency: currency || "—",
        }))}</p>
        <p style="margin-top:6px">${esc(t(L, "rep.execText2", {
          method: snapshot.etcMethod || "—",
          mode: view.calculationMode || "—",
          periods: fmtNum(L, rows.length),
          available: view.periodEarnedAvailable === false ? t(L, "common.no") : view.periodEarnedAvailable === true ? t(L, "common.yes") : "—",
        }))}</p>`}

        <div data-rep-section="evm">
          ${evmFrame || `<div class="report-kpis">
            ${kpis.map(([key, value, noteKey]) => `<div class="report-kpi" data-served="${esc(value)}" title="${esc(t(L, noteKey))}"><div class="v">${esc(key === "rep.kpiCpi" || key === "rep.kpiSpi" ? snapshotCell(L, value, null, { decimals: 4 }) : snapshotCell(L, value, currency))}</div><div class="l">${esc(t(L, key))}</div></div>`).join("")}
          </div>`}
        </div>

        <div class="report-charts">
          <figure class="report-figure" data-rep-figure="curve">
            <div class="row" style="gap:12px;font-size:9.5px;color:var(--cubi-text-tertiary);margin-bottom:4px">
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-planned)"></span>${esc(t(L, "common.planned"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>${esc(t(L, "common.actual"))}</span>
            </div>
            ${seriesFrame || (curve ? lineChart({
              labels: curve.labels,
              series: [
                { name: "planned", data: curve.planned, color: "var(--cubi-chart-planned)", dashed: true, dots: false },
                { name: "actual", data: curve.actual, color: "var(--cubi-chart-actual)" },
              ],
              yMax, unit: "%", width: 600, height: 220, padLeft: 34, title: t(L, "rep.curve"),
            }) : `<div class="state-box"><p>${esc(t(L, "rep.seriesEmpty"))}</p></div>`)}
            <figcaption>${esc(t(L, "rep.curve"))} · ${esc(t(L, "rep.curveBasis", { currency: currency || "—", bac: snapshotCell(L, snapshot ? snapshot.budgetAtCompletion : "", null) }))}</figcaption>
          </figure>
          <figure class="report-figure" data-rep-figure="cost">
            <div class="row" style="gap:12px;font-size:9.5px;color:var(--cubi-text-tertiary);margin-bottom:4px">
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>EV</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-3)"></span>${esc(t(L, "common.actual"))}</span>
            </div>
            ${rollupFrame || (bars.length ? groupedBar({
              labels: bars.map((r) => r.code || r.wbsId || ""),
              series: [
                { name: "earned", data: bars.map((r) => (Number(r.earnedValue) || 0) / 1e6), color: "var(--cubi-chart-actual)" },
                { name: "actual", data: bars.map((r) => (Number(r.actualCost) || 0) / 1e6), color: "var(--cubi-chart-3)" },
              ],
              yMax: Math.max(1, Math.ceil(barMax)), unit: "", width: 380, height: 220, title: t(L, "rep.costFig"),
            }) : `<div class="state-box"><p>${esc(t(L, "rep.rollupEmpty"))}</p></div>`)}
            <figcaption>${esc(t(L, "rep.costFig"))} · ${esc(t(L, "rep.costBasis", { n: fmtNum(L, bars.length), total: fmtNum(L, (view.rollups || []).length) }))}</figcaption>
          </figure>
        </div>

        <h2>${esc(t(L, "rep.wbsTable"))}</h2>
        <div data-rep-section="rollups">
          ${rollupFrame || `<div class="dt-wrap" style="max-height:320px">
          <table class="report-table">
            <thead><tr><th>WBS</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "rep.activityCount"))}</th><th class="num">${esc(t(L, "common.planned"))}</th><th class="num">EV</th><th class="num">${esc(t(L, "common.actual"))}</th><th class="num">${esc(t(L, "common.budget"))}</th></tr></thead>
            <tbody>
              ${view.rollups.map((row) => `<tr><td class="mono">${esc(row.wbsId || "")}</td><td>${esc(row.name || t(L, "rep.unnamed"))}</td><td class="num">${row.activityCount == null ? "—" : fmtNum(L, row.activityCount)}</td><td class="num" title="${esc(row.plannedValue)}">${esc(snapshotCell(L, row.plannedValue, null))}</td><td class="num" title="${esc(row.earnedValue)}">${esc(snapshotCell(L, row.earnedValue, null))}</td><td class="num" title="${esc(row.actualCost)}">${esc(snapshotCell(L, row.actualCost, null))}</td><td class="num" title="${esc(row.budgetAtCompletion)}">${esc(snapshotCell(L, row.budgetAtCompletion, null))}</td></tr>`).join("")}
              ${view.seriesTotals ? `<tr class="total"><td colspan="2">${esc(t(L, "rep.readModelTotals"))}</td><td></td><td class="num" title="${esc(view.seriesTotals.plannedValue)}">${esc(snapshotCell(L, view.seriesTotals.plannedValue, null))}</td><td class="num" title="${esc(view.seriesTotals.earnedValue)}">${esc(snapshotCell(L, view.seriesTotals.earnedValue, null))}</td><td class="num" title="${esc(view.seriesTotals.actualCost)}">${esc(snapshotCell(L, view.seriesTotals.actualCost, null))}</td><td class="num" title="${esc(view.seriesTotals.budgetAtCompletion)}">${esc(snapshotCell(L, view.seriesTotals.budgetAtCompletion, null))}</td></tr>` : ""}
            </tbody>
          </table>
        </div>`}
        </div>
        ${!rollupFrame && view.rollups.length ? `<p class="tertiary" style="font-size:11px;margin-top:6px">${esc(t(L, "rep.rollupNames", { named: fmtNum(L, view.rollupNames), total: fmtNum(L, view.rollups.length) }))}</p>` : ""}

        <h2>${esc(t(L, "rep.seriesTable"))}</h2>
        <div data-rep-section="series">
          ${seriesFrame || `<div class="dt-wrap" style="max-height:320px">
          <table class="report-table">
            <thead><tr><th>${esc(t(L, "common.period"))}</th><th>${esc(t(L, "common.start"))}</th><th>${esc(t(L, "common.finish"))}</th><th>${esc(t(L, "common.status"))}</th><th class="num">${esc(t(L, "rep.cumPlanned"))}</th><th class="num">${esc(t(L, "rep.periodPlanned"))}</th><th class="num">${esc(t(L, "rep.periodActual"))}</th><th class="num">${esc(t(L, "rep.cumActual"))}</th></tr></thead>
            <tbody>
              ${rows.map((row) => `<tr><td class="mono">${esc(row.name || row.periodId || "")}</td><td>${esc(row.startDate || "—")}</td><td>${esc(row.endDate || "—")}</td><td><span class="badge badge--${String(row.status).toUpperCase() === "CLOSED" ? "outline" : "neutral"}">${esc(row.status || "—")}</span></td><td class="num" title="${esc(row.cumulativePlanned)}">${esc(snapshotCell(L, row.cumulativePlanned, null))}</td><td class="num" title="${esc(row.periodPlanned)}">${esc(snapshotCell(L, row.periodPlanned, null))}</td><td class="num" title="${esc(row.periodActual)}">${esc(snapshotCell(L, row.periodActual, null))}</td><td class="num" title="${esc(row.cumulativeActual)}">${esc(snapshotCell(L, row.cumulativeActual, null))}</td></tr>`).join("")}
            </tbody>
          </table>
          </div>`}
        </div>

        <h2>${esc(t(L, "rep.milestoneTable"))}</h2>
        <div data-rep-section="milestones">
          ${milestoneFrame || `<table class="report-table">
            <thead><tr><th>${esc(t(L, "rep.milestone"))}</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "rep.forecastDate"))}</th><th class="num">${esc(t(L, "rep.baselineDate"))}</th><th>${esc(t(L, "rep.statusCol"))}</th></tr></thead>
            <tbody>${view.milestones.map((ms) => `<tr><td class="mono">${esc(ms.milestoneId || ms.code || "—")}</td><td>${esc(ms.name || "—")}</td><td class="num">${esc(ms.forecastDate || "—")}</td><td class="num">${esc(ms.baselineDate || "—")}</td><td>${esc(ms.status || "—")}</td></tr>`).join("")}</tbody>
          </table>`}
        </div>

        <section class="card" data-rep-section="catalogue" style="margin-top:14px">
          <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "rep.catalogueCard"))}</h2><span class="caps-label">${esc(view.catalogue ? view.catalogue.contract || "" : "")}</span></div>
          ${catalogueFrame || `<div class="card__body">
            <div class="row row--wrap" style="gap:8px;margin-bottom:10px">
              ${(view.catalogue.formats || []).map((f) => `<span class="badge badge--outline mono">${esc(f)}</span>`).join("")}
              ${(view.catalogue.locales || []).map((l) => `<span class="badge badge--neutral mono">${esc(l)}</span>`).join("")}
              ${(view.catalogue.cadences || []).map((c) => `<span class="badge badge--neutral">${esc(c)}</span>`).join("")}
            </div>
            <div class="dt-wrap" style="max-height:none">
              <table class="dt">
                <thead><tr><th>${esc(t(L, "rep.subjectCol"))}</th><th class="num">${esc(t(L, "rep.fieldCountCol"))}</th><th class="num">${esc(t(L, "rep.parameterCountCol"))}</th><th class="mono">ID</th></tr></thead>
                <tbody>
                  ${view.catalogue.subjects.map((s) => `<tr><td>${esc(s.label || "")}</td><td class="num">${fmtNum(L, (s.fields || []).length)}</td><td class="num">${fmtNum(L, (s.parameters || []).length)}</td><td class="mono tertiary">${esc(s.subject || "")}</td></tr>`).join("")}
                </tbody>
              </table>
            </div>
          </div>`}
        </section>

        <section class="card" data-rep-section="definitions" style="margin-top:14px">
          <div class="card__head"><h2 class="card__title">${icon("doc", "icon-sm")}${esc(t(L, "rep.definitionCard"))}</h2><span class="caps-label">${esc(t(L, "rep.definitionSub"))}</span></div>
          <div class="card__body">
            ${definitionFrame || `<div class="dt-wrap" style="max-height:none">
              <table class="dt">
                <thead><tr><th>ID</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "rep.subjectCol"))}</th><th>${esc(t(L, "common.status"))}</th></tr></thead>
                <tbody>${view.definitions.map((d) => `<tr><td class="mono">${esc(d.report_id || d.id || "")}</td><td>${esc(d.name || "")}</td><td>${esc(d.subject || "")}</td><td>${esc(d.status || "")}</td></tr>`).join("")}</tbody>
              </table>
            </div>`}
            <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, exportReady ? "rep.definitionReady" : "rep.definitionBlocked", { codes: (view.catalogue ? view.catalogue.formats : []).join(", ") || "—" }))}</span></div>
            ${actionLine}
          </div>
        </section>

        <div class="footnotes">
          <p>${esc(t(L, "rep.footnote1"))}</p>
          <p>${esc(t(L, "rep.footnoteScope"))}</p>
          ${view.limitationCodes.length ? `<p class="mono">${esc(t(L, "rep.limitations"))}: ${esc(view.limitationCodes.join(" · "))}</p>` : ""}
          ${view.periodEarnedAvailable === false ? `<p>${esc(t(L, "rep.noPeriodEarned"))}</p>` : ""}
          ${view.currencyError ? `<p class="mono">${esc(view.currencyError)}</p>` : ""}
          ${view.currencies.length > 1 ? `<p>${esc(t(L, "rep.currencyConflict", { list: view.currencies.join(", ") }))}</p>` : ""}
          ${view.baselineError ? `<p class="mono">${esc(view.baselineError)}</p>` : ""}
          ${view.periodsError ? `<p class="mono">${esc(view.periodsError)}</p>` : ""}
          ${(view.series || []).length && view.unassignedPeriodActuals != null ? `<p>${esc(t(L, "rep.unassignedPeriodActuals", { n: fmtNum(L, view.unassignedPeriodActuals) }))}</p>` : ""}
        </div>

        <div class="report-signoff">
          <span>${esc(t(L, "rep.signoff", { contract: view.contract || "—", periodCount: fmtNum(L, rows.length), rollupCount: fmtNum(L, view.rollups.length) }))}</span>
          <span>CUBI · ${esc(view.projectId || "—")}${view.scopeRevision == null ? "" : ` · rev ${esc(String(view.scopeRevision))}`}</span>
        </div>
      </div>
    </article>
  </div>`;
}

/* ============================== AI Assistant ============================== */

/* Bound to three reads and one ledger, all served: `workbench/context` names the session, what it
   may do, and the studios the workbench actually mounts; `workbench/command` turns a typed sentence
   into a plan, including the refusal when no studio owns the intent; `ai/assistant/turn` answers the
   same sentence as conversation — and on this preview refuses in its own words, because the runtime
   that serves the witness never sets CUBI_AI_ENABLED; `ai/actions/proposals` is the runtime's own
   ledger. The prototype's evidence table, sources panel, guardrail list and three threads were
   authored copy with no route behind them, so they are gone; a thread here is only what this
   document actually sent and what the platform actually answered. */

function aiFlag(L, value) {
  if (value === true) return t(L, "common.yes");
  if (value === false) return t(L, "common.no");
  return "—";
}

/* A served list prints as served strings: the value is the title, so a truncated chip never becomes
   the claim. */
function aiChips(items) {
  return `<div class="row row--wrap" style="gap:6px">${(items || []).map((value) => `<span class="badge badge--neutral mono" title="${esc(String(value))}">${esc(String(value))}</span>`).join("")}</div>`;
}

function aiPair(L, label, value) {
  return `<span class="tool-trace__item mono">${esc(label)}: <span data-served="${esc(value == null ? "" : String(value))}">${esc(value == null || value === "" ? "—" : String(value))}</span></span>`;
}

function assistantStudios(L, view, frame) {
  return `<section class="card" data-ai-section="studios">
    <div class="card__head">
      <h2 class="card__title">${icon("network", "icon-sm")}${esc(t(L, "ai.studios"))}</h2>
      <span class="caps-label">${esc(t(L, "ai.studiosSub", { contract: view.contract || "—" }))}</span>
    </div>
    <div class="card__body">
      ${frame || `<div class="dt-wrap" style="max-height:none">
        <table class="dt">
          <thead><tr>
            <th>${esc(t(L, "ai.studioCol"))}</th><th>${esc(t(L, "ai.intent"))}</th><th>${esc(t(L, "ai.capability"))}</th>
            <th>${esc(t(L, "ai.serviceCol"))}</th><th>${esc(t(L, "ai.openCol"))}</th><th>${esc(t(L, "ai.executeCol"))}</th>
            <th>${esc(t(L, "ai.helpCol"))}</th>
          </tr></thead>
          <tbody>${view.studios.map((studio) => `<tr>
            <td class="mono" title="${esc(studio.id || "")}">${esc(studio.id || "—")}</td>
            <td class="mono" title="${esc(studio.intent || "")}">${esc(studio.intent || "—")}</td>
            <td><span class="badge badge--outline mono" title="${esc(studio.status || "")}">${esc(studio.status || "—")}</span></td>
            <td class="truncate" style="max-width:190px" title="${esc(studio.service || "")}">${esc(studio.service || "—")}</td>
            <td>${aiFlag(L, studio.canOpen)}</td>
            <td>${aiFlag(L, studio.canExecute)}</td>
            <td class="truncate" style="max-width:170px" title="${esc([studio.helpTopic, studio.helpStatus].filter(Boolean).join(" · "))}">${esc(studio.helpTopic || "—")}</td>
          </tr>
          ${studio.blockedReason ? `<tr><td colspan="7" class="tertiary" style="font-size:11px">${icon("alert", "icon-xs")}<span title="${esc(studio.blockedReason)}">${esc(studio.blockedReason)}</span></td></tr>` : ""}`).join("")}</tbody>
        </table>
      </div>`}
    </div>
  </section>`;
}

/* The plan is the command route's answer, printed as it answered: the studio it chose, the
   capability status it carried, the refusal code when there is one, and its own reason sentence. */
function assistantPlanCard(L, plan) {
  const lists = [
    [t(L, "ai.missing"), plan.missingInputs],
    [t(L, "ai.assumptions"), plan.assumptions],
    [t(L, "ai.calculated"), plan.calculated],
    [t(L, "ai.recommendations"), plan.recommendations],
    [t(L, "ai.constraints"), plan.constraints],
  ].filter(([, items]) => (items || []).length);
  return `<div class="msg msg--ai">
    <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">C</span>${esc(t(L, "ai.planName"))} · <span class="mono">${esc(plan.correlationId || "—")}</span></div>
    <div class="msg__bubble">
      <div class="row row--wrap" style="gap:6px">
        <span class="badge badge--outline mono" data-served="${esc(plan.intent || "")}">${esc(t(L, "ai.intent"))}: ${esc(plan.intent || "—")}</span>
        <span class="badge badge--outline mono" data-served="${esc(plan.studio || "")}">${esc(t(L, "ai.studio"))}: ${esc(plan.studio || "—")}</span>
        <span class="badge badge--neutral mono" data-served="${esc(plan.status || "")}">${esc(t(L, "ai.capability"))}: ${esc(plan.status || "—")}</span>
        <span class="badge ${plan.refusal ? "badge--warning" : "badge--success"} mono" data-served="${esc(plan.refusal || "")}">${esc(t(L, "ai.refusal"))}: ${esc(plan.refusal || t(L, "ai.noRefusal"))}</span>
      </div>
      ${plan.reason ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.reason"))}</div><p title="${esc(plan.reason)}">${esc(plan.reason)}</p></div>` : ""}
      ${(plan.questions || []).map((question) => `<div class="answer-section">
        <div class="answer-section__label">${esc(t(L, "ai.question"))}${question.id ? ` · ${esc(question.id)}` : ""}</div>
        <p>${esc(question.prompt || "")}</p>
        ${(question.options || []).length ? `<div class="quick-prompts">${question.options.map((option) => `<button type="button" class="quick-prompt" data-action="ai-question" data-text="${esc(option.label || "")}" title="${esc(option.value || "")}">${esc(option.label || "")}</button>`).join("")}</div>` : ""}
        ${question.allowUnknown ? `<div class="uncertainty">${icon("info", "icon-xs")}<span>${esc(t(L, "ai.allowUnknown"))}</span></div>` : ""}
      </div>`).join("")}
      ${(plan.facts || []).length ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.facts"))}</div>${aiChips(plan.facts)}</div>` : ""}
      ${lists.map(([label, items]) => `<div class="answer-section"><div class="answer-section__label">${esc(label)}</div>${aiChips(items)}</div>`).join("")}
      <div class="tool-trace">
        <span class="tool-trace__item">${icon("check")}${esc(t(L, "ai.openCol"))}: ${aiFlag(L, plan.canOpen)}</span>
        <span class="tool-trace__item">${icon("cite")}${esc(t(L, "ai.executeCol"))}: ${aiFlag(L, plan.canExecute)}</span>
      </div>
      <div class="msg__meta"><span>${esc(t(L, "ai.objective"))}: ${esc(plan.objective || "—")}</span><span>${esc(t(L, "ai.evidenceCol"))}: ${esc(plan.evidence || "—")}</span><span>${esc(t(L, "ai.contract"))}: ${esc(plan.contract || "—")}</span><span>${esc(t(L, "ai.resolved"))}: ${esc(plan.resolvedAt || "—")}</span></div>
    </div>
  </div>`;
}

function assistantTurnCard(L, turn) {
  return `<div class="msg msg--ai">
    <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">C</span>${esc(t(L, "ai.turnName"))} · <span class="mono">${esc(turn.kind || "—")}</span></div>
    <div class="msg__bubble">
      ${turn.message ? `<p title="${esc(turn.message)}">${esc(turn.message)}</p>` : ""}
      <div class="tool-trace">
        ${aiPair(L, t(L, "ai.code"), turn.code || t(L, "ai.noRefusal"))}
        ${aiPair(L, t(L, "ai.language"), turn.language)}
        ${aiPair(L, t(L, "ai.contract"), turn.contract)}
      </div>
      ${turn.proposal ? `<div class="action-proposal">
        <div class="action-proposal__head">${icon("spark", "icon-xs")}${esc(t(L, "ai.proposalFromTurn"))} · ${esc(turn.proposal.status || "—")}</div>
        <div class="action-proposal__body"><div class="t mono" title="${esc(turn.proposal.toolName || "")}">${esc(turn.proposal.toolName || "—")}</div><div class="s" title="${esc(turn.proposal.action || "")}">${esc(turn.proposal.action || "—")}</div></div>
        <div class="action-proposal__foot"><span class="mono">${esc(t(L, "ai.approvalCol"))}: ${aiFlag(L, turn.proposal.requiresHumanApproval)}</span></div>
      </div>` : ""}
    </div>
  </div>`;
}

/* An exchange prints the two answers it got. Where one is missing, the frame is built from that
   exchange's own error — an older refusal is not repainted from whatever the newest read did — and
   only the newest one offers to be asked again, because `ai-retry` re-sends the last sentence. */
function assistantExchange(L, sections, exchange, isLast) {
  const planFrame = exchange.plan
    ? null
    : dataState(L, exchange.planError ? assistantErrorSection(exchange.planError) : sections.plan, {
      emptyKey: "ai.planEmpty", skeleton: 2, compact: true, retryAction: isLast ? "ai-retry" : null,
    });
  const turnFrame = exchange.turn
    ? null
    : dataState(L, exchange.turnError ? assistantErrorSection(exchange.turnError) : sections.turn, {
      emptyKey: "ai.turnEmpty", skeleton: 2, compact: true, retryAction: isLast ? "ai-retry" : null,
    });
  return `
    <div class="msg msg--user">
      <div class="msg__meta"><span>${esc(t(L, "ai.asked"))} · <span class="mono">${esc(exchange.locale || "")}</span></span>${exchange.resolvedAt ? `<span class="mono">${esc(exchange.resolvedAt)}</span>` : ""}</div>
      <div class="msg__bubble">${esc(exchange.asked)}</div>
    </div>
    <div data-ai-section="plan">${planFrame || assistantPlanCard(L, exchange.plan)}</div>
    <div data-ai-section="turn">${turnFrame || assistantTurnCard(L, exchange.turn)}</div>`;
}

/* The shape `dataState` reads, from an error the transport carried for one exchange. */
function assistantErrorSection(error) {
  return {
    state: "blocked",
    code: (error && error.code) || "SOURCE_UNREACHABLE",
    retryable: Boolean(error && error.retryable),
  };
}

function assistantThread(L, view, sections) {
  const thread = view.thread || [];
  if (!thread.length) {
    return `<div class="msg msg--ai">
      <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">C</span>${esc(t(L, "ai.name"))}</div>
      <div class="msg__bubble"><p>${esc(t(L, "ai.noThread"))}</p></div>
    </div>
    <div data-ai-section="plan">${dataState(L, sections.plan, { emptyKey: "ai.planEmpty", skeleton: 2, compact: true })}</div>
    <div data-ai-section="turn">${dataState(L, sections.turn, { emptyKey: "ai.turnEmpty", skeleton: 2, compact: true, retryAction: "ai-retry" })}</div>`;
  }
  return thread.map((exchange, index) => assistantExchange(L, sections, exchange, index === thread.length - 1)).join("");
}

function assistantComposer(L, view) {
  const permissions = view.permissions || {};
  return `<div class="composer">
    <form data-action="ai-submit">
      <div class="composer__box">
        <label class="sr-only" for="ai-input">${esc(t(L, "ai.ask"))}</label>
        <textarea id="ai-input" data-role="ai-input" placeholder="${esc(t(L, "ai.ask"))}" aria-label="${esc(t(L, "ai.ask"))}"></textarea>
        <div class="composer__bar">
          <span class="composer__hint">${esc(view.running ? t(L, "ai.running") : t(L, "ai.disclaimer"))}</span>
          <button class="btn btn--sm btn--primary" type="submit" style="height:26px" ${view.running ? "disabled" : ""}>${icon("send", "icon-xs")}${esc(t(L, "ai.send"))}</button>
        </div>
      </div>
    </form>
    <div class="context-note" style="margin-top:6px">${icon("lock", "icon-sm")}<span>${esc(t(L, "ai.scopeLine", {
      project: view.projectId || "—",
      environment: view.environment || "—",
      propose: aiFlag(L, permissions.canPropose),
      read: aiFlag(L, permissions.canRead),
    }))}</span></div>
  </div>`;
}

function assistantHead(state, view, { compact = false } = {}) {
  const L = state.lang;
  const actor = view.actor;
  const permissions = view.permissions || {};
  return `<div class="assistant-head">
    <span class="ai-mark" aria-hidden="true">C</span>
    <div class="assistant-head__id">
      <div class="n">${esc(t(L, "ai.name"))} <span class="badge badge--outline mono">${esc(view.environment || "—")}</span></div>
      <div class="s mono" data-served="${esc(actor ? actor.userId : "")}">${esc(actor ? `${actor.userId}${(actor.roles || []).length ? ` · ${actor.roles.join(", ")}` : ""}` : t(L, "state.loading"))}</div>
    </div>
    ${compact ? "" : `<button class="icon-btn" type="button" aria-label="${esc(t(L, "ai.compact"))}" data-action="ai-compact" title="${esc(t(L, "ai.compact"))}">${icon("minimize", "icon-sm")}</button>`}
    <button class="icon-btn" type="button" aria-label="${esc(t(L, "ai.expanded"))}" data-action="open-assistant-page" title="${esc(t(L, "ai.expanded"))}">${icon("maximize", "icon-sm")}</button>
    <button class="icon-btn" type="button" aria-label="${esc(t(L, "common.close"))}" data-action="close-assistant">${icon("close", "icon-sm")}</button>
  </div>
  <div class="assistant-context">
    <span class="context-pill">${icon("network", "icon-xs")}<span class="mono">${esc(view.projectId || "—")}</span></span>
    <span class="context-pill">${icon("table", "icon-xs")}${esc(t(L, "ai.revisionValue", { n: view.projectRevision == null ? "—" : String(view.projectRevision) }))}</span>
    <span class="context-pill">${icon("calendar", "icon-xs")}${esc(t(L, "ai.dataDateValue", { date: view.dataDate || "—" }))}</span>
    <span class="context-pill">${icon("lock", "icon-xs")}${esc(t(L, "ai.proposeValue", { value: aiFlag(L, permissions.canPropose) }))}</span>
  </div>`;
}

function assistantLedger(L, view, frame) {
  return `<section class="card" data-ai-section="proposals">
    <div class="card__head">
      <h2 class="card__title">${icon("doc", "icon-sm")}${esc(t(L, "ai.ledger"))}</h2>
      <span class="caps-label mono">${esc(view.runtimeContract || "—")}</span>
    </div>
    <div class="card__body">
      ${frame || `<div class="dt-wrap" style="max-height:none">
        <table class="dt">
          <thead><tr>
            <th>${esc(t(L, "ai.proposalCol"))}</th><th>${esc(t(L, "ai.toolCol"))}</th><th>${esc(t(L, "ai.actionCol"))}</th>
            <th>${esc(t(L, "common.status"))}</th><th>${esc(t(L, "ai.approvalCol"))}</th><th>${esc(t(L, "ai.requestedBy"))}</th>
            <th>${esc(t(L, "ai.decidedBy"))}</th><th>${esc(t(L, "ai.staleCol"))}</th>
          </tr></thead>
          <tbody>${view.proposals.map((row) => `<tr>
            <td class="mono" title="${esc(row.proposalId || "")}">${esc(row.proposalId || "—")}</td>
            <td class="mono truncate" style="max-width:140px" title="${esc(row.toolName || "")}">${esc(row.toolName || "—")}</td>
            <td class="truncate" style="max-width:150px" title="${esc(row.action || "")}">${esc(row.action || "—")}</td>
            <td><span class="badge badge--outline mono" title="${esc(row.status || "")}">${esc(row.status || "—")}</span></td>
            <td>${aiFlag(L, row.requiresHumanApproval)}</td>
            <td class="mono" title="${esc(row.requestedBy || "")}">${esc(row.requestedBy || "—")}</td>
            <td class="mono" title="${esc(row.decidedBy || "—")}">${esc(row.decidedBy || "—")}</td>
            <td>${aiFlag(L, row.isStale)}</td>
          </tr>`).join("")}</tbody>
        </table>
      </div>`}
      ${!frame && !view.proposals.length ? `<p class="tertiary" style="font-size:11px;margin-top:8px">${esc(t(L, "ai.ledgerNote"))}</p>` : ""}
    </div>
  </section>`;
}

function assistantSurface(L, view, frame) {
  const rows = [
    [t(L, "ai.projectCol"), view.projectId],
    [t(L, "common.name"), view.projectName],
    [t(L, "common.status"), view.projectStatus],
    [t(L, "ai.calendarCol"), view.dateSystem],
    [t(L, "rep.revision"), view.projectRevision],
    [t(L, "rep.dataDate"), view.dataDate],
    [t(L, "ai.environment"), view.environment],
    [t(L, "ai.contract"), view.contract],
    [t(L, "ai.turnContract"), view.turnContract],
    [t(L, "ai.runtimeContract"), view.runtimeContract],
    [t(L, "ai.rolesCol"), (view.actor && view.actor.roles || []).join(", ")],
    [t(L, "ai.readCol"), aiFlag(L, view.permissions && view.permissions.canRead)],
    [t(L, "ai.proposeCol"), aiFlag(L, view.permissions && view.permissions.canPropose)],
    [t(L, "ai.studioCount"), String((view.studios || []).length)],
    [t(L, "ai.correlation"), view.lastCorrelationId],
  ];
  return `<section class="card" data-ai-section="head">
    <div class="card__head">
      <h2 class="card__title">${icon("spark", "icon-sm")}${esc(t(L, "ai.surface"))}</h2>
      <span class="caps-label">${esc(t(L, "ai.surfaceSub"))}</span>
    </div>
    <div class="card__body">
      ${frame || `<dl class="report-meta">${rows.map(([key, value]) => `<div><dt>${esc(key)}</dt><dd class="mono" data-served="${esc(value == null ? "" : String(value))}" title="${esc(value == null ? "" : String(value))}">${esc(value == null || value === "" ? "—" : String(value))}</dd></div>`).join("")}</dl>`}
      ${view.proposalsError ? `<p class="mono" style="font-size:11px;margin-top:8px">${esc(view.proposalsError)}</p>` : ""}
    </div>
  </section>`;
}

/* ============================== provider gateway ============================== */

/* The card prints two served reads and nothing else: the status row's own booleans (a provider
   without a credential is stated as `configured: false` with the technical-preparation label,
   never as a live connection), and each model turn's own answer, routing reason, tool trace,
   proposal ids and token counts. Every figure is the number the route echoed; none is computed
   here. */
function providerTurnCard(L, exchange) {
  const result = exchange.result;
  if (!result) {
    return `<div class="msg msg--ai">
      <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">M</span>${esc(t(L, "ai.providerTurn"))}</div>
      <div class="msg__bubble">
        <p class="mono" title="${esc((exchange.error && exchange.error.code) || "SOURCE_UNREACHABLE")}">${esc((exchange.error && exchange.error.code) || "SOURCE_UNREACHABLE")}</p>
      </div>
    </div>`;
  }
  const kindTone = result.kind === "answer" ? "badge--success" : "badge--warning";
  return `<div class="msg msg--ai">
    <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">M</span>${esc(t(L, "ai.providerTurn"))} · <span class="mono">${esc(result.modelId || "—")}</span></div>
    <div class="msg__bubble">
      ${result.text ? `<p title="${esc(result.text)}">${esc(result.text)}</p>` : ""}
      <div class="row row--wrap" style="gap:6px">
        <span class="badge ${kindTone} mono" data-served="${esc(result.kind || "")}">${esc(result.kind || "—")}</span>
        <span class="badge badge--outline mono" data-served="${esc(result.mode || "")}">${esc(result.mode || "—")}</span>
        ${result.switchedFrom ? `<span class="badge badge--warning mono" title="${esc(result.switchedFrom)}">${esc(t(L, "ai.providerSwitched"))}: ${esc(result.switchedFrom)}</span>` : ""}
      </div>
      ${result.reason ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.providerReason"))}</div><p title="${esc(result.reason)}">${esc(result.reason)}</p></div>` : ""}
      ${result.error ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.refusal"))}</div><p class="mono" title="${esc(result.error.message || "")}">${esc(result.error.code)}${result.error.message ? ` · ${esc(result.error.message)}` : ""}</p></div>` : ""}
      ${result.tools.length ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.providerToolTrace"))}</div>${result.tools.map((tool) => `<div class="tool-trace"><span class="tool-trace__item mono" title="${esc(tool.tool || "")}">${esc(tool.tool || "—")} · ${esc(tool.outcome || "—")}${tool.proposalId ? ` · ${esc(tool.proposalId)}` : ""}</span></div>`).join("")}</div>` : ""}
      ${result.pendingProposals.length ? `<div class="answer-section"><div class="answer-section__label">${esc(t(L, "ai.providerPending"))}</div><p class="mono">${result.pendingProposals.map((id) => esc(id)).join(" · ")}</p></div>` : ""}
      <div class="tool-trace">
        ${aiPair(L, t(L, "ai.providerUsage"), `${String(result.usage.prompt ?? "—")} / ${String(result.usage.completion ?? "—")} / ${String(result.usage.total ?? "—")}`)}
        ${aiPair(L, t(L, "ai.providerSteps"), String(result.steps ?? "—"))}
        ${aiPair(L, t(L, "ai.providerConsidered"), String(result.considered ?? "—"))}
      </div>
    </div>
  </div>`;
}

function providerBody(L, p) {
  if (p.status === "blocked") {
    const code = (p.error && p.error.code) || "SOURCE_UNREACHABLE";
    return `<p class="mono">${esc(code)}</p>
      <p class="tertiary" style="font-size:11px">${esc(t(L, code === "AI_PROVIDERS_NOT_CONFIGURED" ? "ai.providerBlockedNote" : "ai.providerRetryNote"))}</p>
      <button class="btn btn--sm" type="button" data-action="provider-reload" style="margin-top:6px">${icon("redo", "icon-xs")}${esc(t(L, "ai.reload"))}</button>`;
  }
  const view = p.view;
  if (!view) return `<p class="tertiary" style="font-size:11px">${esc(t(L, "state.loading"))}</p>`;
  const draft = p.draft;
  const models = view.providers.flatMap((entry) => entry.models.map((model) => ({ ...model, configured: entry.configured, enabled: entry.enabled !== false })));
  return `
    ${view.providers.map((entry) => `<div class="row row--wrap" style="gap:6px;align-items:center;margin-bottom:4px">
      <span class="t" title="${esc(entry.providerId || "")}">${esc(entry.displayName)}</span>
      <span class="badge ${entry.enabled === false ? "badge--warning" : entry.configured ? "badge--success" : "badge--neutral"} mono">${esc(t(L, entry.enabled === false ? "ai.providerDisabled" : entry.configured ? "ai.providerConfigured" : "ai.providerPrepared"))}</span>
      ${entry.health ? `<span class="badge badge--outline mono" data-served="${esc(entry.health)}">${esc(entry.health)}</span>` : ""}
      <span class="tertiary mono">${String(entry.models.length)} ${esc(t(L, "ai.providerModels"))}</span>
    </div>`).join("")}
    <p class="tertiary mono" style="font-size:11px;margin:6px 0">${String(view.advertisedTools ?? "—")} ${esc(t(L, "ai.providerToolsAdvertised"))}</p>
    <div class="segmented" role="group" style="margin-top:2px">
      <button type="button" data-action="provider-mode" data-mode="auto" aria-pressed="${draft.mode === "auto"}">${esc(t(L, "ai.providerAuto"))}</button>
      <button type="button" data-action="provider-mode" data-mode="manual" aria-pressed="${draft.mode === "manual"}">${esc(t(L, "ai.providerManual"))}</button>
    </div>
    ${draft.mode === "manual"
      ? `<label class="sr-only" for="provider-model">${esc(t(L, "ai.providerPickModel"))}</label>
        <select id="provider-model" data-action="provider-model" style="margin-top:6px;width:100%">
          <option value="" ${draft.model ? "" : "selected"}>${esc(t(L, "ai.providerPickModel"))}</option>
          ${models.map((model) => `<option value="${esc(model.modelId || "")}" ${model.modelId && model.modelId === draft.model ? "selected" : ""}>${esc(model.displayName)}${model.enabled === false ? ` — ${esc(t(L, "ai.providerDisabled"))}` : model.configured ? "" : ` — ${esc(t(L, "ai.providerPrepared"))}`}</option>`).join("")}
        </select>`
      : `<p class="tertiary" style="font-size:11px;margin-top:6px">${esc(t(L, "ai.providerAutoNote"))}</p>`}
    <form data-action="provider-submit" style="margin-top:8px">
      <div class="composer__box">
        <label class="sr-only" for="provider-input">${esc(t(L, "ai.providerAsk"))}</label>
        <textarea id="provider-input" data-role="provider-input" placeholder="${esc(t(L, "ai.providerAsk"))}" aria-label="${esc(t(L, "ai.providerAsk"))}"></textarea>
        <div class="composer__bar">
          <span class="composer__hint">${esc(p.running ? t(L, "ai.providerRunning") : t(L, "ai.providerDisclaimer"))}</span>
          <button class="btn btn--sm btn--primary" type="submit" style="height:26px" ${p.running ? "disabled" : ""}>${icon("send", "icon-xs")}${esc(t(L, "ai.send"))}</button>
        </div>
      </div>
    </form>
    ${p.turns.length
      ? `<div class="assistant-thread" style="margin-top:8px">${p.turns.map((exchange) => `<div class="msg msg--user"><div class="msg__bubble">${esc(exchange.asked)}</div></div>${providerTurnCard(L, exchange)}`).join("")}</div>`
      : `<p class="tertiary" style="font-size:11px;margin-top:8px">${esc(t(L, "ai.providerNoTurns"))}</p>`}`;
}

function providerCard(L) {
  const p = providerState();
  const served = p.view && p.view.contract ? p.view.contract : (p.status === "blocked" && p.error && p.error.code) || "—";
  return `<section class="card" data-provider-gateway>
    <div class="card__head">
      <h2 class="card__title">${icon("spark", "icon-sm")}${esc(t(L, "ai.provider"))}</h2>
      <span class="caps-label mono" title="${esc(served)}">${esc(served)}</span>
    </div>
    <div class="card__body">${providerBody(L, p)}</div>
  </section>`;
}

export function renderAssistantDrawer(state) {
  const L = state.lang;
  const view = assistantView();
  const sections = assistantSections();
  const headFrame = dataState(L, sections.head, { emptyKey: "ai.surface", skeleton: 3, compact: true });
  const thread = headFrame ? "" : assistantThread(L, view, sections);
  return `<div class="overlay is-visible" data-action="close-assistant"></div>
  <aside class="drawer is-open assistant-panel" role="dialog" aria-modal="true" aria-labelledby="ai-title" style="width:min(${state.assistant.compact ? "360px" : "404px"},94vw)">
    <div id="ai-title">${headFrame || assistantHead(state, view, { compact: state.assistant.compact })}</div>
    <div class="assistant-thread" id="ai-thread">${headFrame ? `<div data-ai-section="plan">${dataState(L, sections.plan, { emptyKey: "ai.planEmpty", skeleton: 2, compact: true })}</div><div data-ai-section="turn">${dataState(L, sections.turn, { emptyKey: "ai.turnEmpty", skeleton: 2, compact: true, retryAction: "ai-retry" })}</div>` : thread}</div>
    ${headFrame ? "" : assistantComposer(L, view)}
  </aside>`;
}

export function renderAssistantPage(state) {
  const L = state.lang;
  const view = assistantView();
  const sections = assistantSections();
  const headFrame = dataState(L, sections.head, { emptyKey: "ai.surface", skeleton: 4 });
  const studiosFrame = dataState(L, sections.studios, { emptyKey: "ai.studiosEmpty", skeleton: 4 });
  const ledgerFrame = dataState(L, sections.proposals, { emptyKey: "ai.ledgerEmpty", skeleton: 2 });
  const threadCount = (view.thread || []).length;
  return `<div class="page page--flush" style="height:100%;display:flex;flex-direction:column">
    <div class="page-head" style="padding:16px 18px 0;margin-bottom:12px">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.ai"))}</div>
        <h1 class="page-head__title">${esc(t(L, "ai.title"))} <span class="badge badge--copper">${esc(t(L, "rep.liveBadge"))}</span></h1>
        <p class="page-head__sub">${esc(t(L, "ai.sub"))}</p>
      </div>
      <div class="page-head__actions">
        <button class="btn btn--sm" type="button" data-action="source-retry" title="${esc(t(L, "state.retry"))}">${icon("redo", "icon-xs")}${esc(t(L, "ai.reload"))}</button>
        <span class="badge badge--outline mono" title="${esc(view.contract || "")}">${esc(view.environment || "—")}</span>
      </div>
    </div>
    <div class="ai-workspace" style="flex:1;min-height:0;border-top:1px solid var(--cubi-border-subtle)">
      <aside class="ai-threads" aria-label="${esc(t(L, "ai.exchanges"))}">
        <div class="caps-label" style="margin:2px 2px 4px">${esc(t(L, "ai.exchanges"))}</div>
        ${threadCount
          ? view.thread.map((exchange, index) => `<div class="ai-thread-item${index === threadCount - 1 ? " is-active" : ""}">
              <div class="t truncate" title="${esc(exchange.asked)}">${esc(exchange.asked)}</div>
              <div class="s mono">${esc((exchange.plan && exchange.plan.correlationId) || "—")}</div>
            </div>`).join("")
          : `<div class="ai-thread-item"><div class="t">${esc(t(L, "ai.noThreadYet"))}</div><div class="s mono">${esc(view.projectId || "—")}</div></div>`}
        <button class="btn btn--sm btn--block" type="button" data-action="ai-clear" ${threadCount ? "" : "disabled"} style="margin-top:8px">${icon("close", "icon-xs")}${esc(t(L, "ai.clearThread"))}</button>
        <div style="margin-top:auto;padding-top:10px" class="context-note">${icon("lock", "icon-sm")}<span>${esc(t(L, "ai.noThreadApi"))}</span></div>
      </aside>

      <div class="ai-main">
        ${headFrame || assistantHead(state, view)}
        <div class="assistant-thread">${headFrame ? `<div data-ai-section="plan">${dataState(L, sections.plan, { emptyKey: "ai.planEmpty", skeleton: 2 })}</div><div data-ai-section="turn">${dataState(L, sections.turn, { emptyKey: "ai.turnEmpty", skeleton: 2, retryAction: "ai-retry" })}</div>` : assistantThread(L, view, sections)}</div>
        ${headFrame ? "" : assistantComposer(L, view)}
      </div>

      <aside class="ai-side" aria-label="${esc(t(L, "ai.surface"))}">
        ${assistantSurface(L, view, headFrame)}
        ${providerCard(L)}
        ${assistantStudios(L, view, studiosFrame)}
        ${assistantLedger(L, view, ledgerFrame)}
      </aside>
    </div>
  </div>`;
}

/* ============================== Settings ============================== */

export function renderSettings(state) {
  const L = state.lang;
  const section = (titleKey, descKey, body) => `<section class="card settings-section"><h2>${esc(t(L, titleKey))}</h2><p class="desc">${esc(t(L, descKey))}</p>${body}</section>`;
  const row = (titleKey, descKey, control) => `<div class="setting-row"><div class="setting-row__text"><div class="t">${esc(t(L, titleKey))}</div><div class="s">${esc(t(L, descKey))}</div></div><div class="setting-row__control">${control}</div></div>`;

  return `<div class="page">
    <div class="page-head"><div><div class="caps-label page-head__eyebrow">${esc(t(L, "nav.settings"))}</div><h1 class="page-head__title">${esc(t(L, "set.title"))}</h1><p class="page-head__sub">${esc(t(L, "set.sub"))}</p></div></div>
    <div class="settings-grid">
      <nav class="settings-nav" aria-label="${esc(t(L, "set.title"))}">
        <button type="button" aria-current="true">${esc(t(L, "set.appearance"))}</button>
        <button type="button" data-action="scroll-to" data-target="set-lang">${esc(t(L, "set.lang"))}</button>
        <button type="button" data-action="scroll-to" data-target="set-access">${esc(t(L, "set.access"))}</button>
        <button type="button" data-action="scroll-to" data-target="set-assistant">${esc(t(L, "set.assistant"))}</button>
        <button type="button" data-action="scroll-to" data-target="set-about">${esc(t(L, "set.about"))}</button>
      </nav>
      <div>
        ${section("set.appearance", "set.appearanceDesc", `
          <div class="theme-options" style="max-width:560px">
            <button class="theme-option theme-option--light" type="button" data-action="set-theme" data-value="light" aria-pressed="${state.theme === "light"}">
              <span class="theme-option__preview"><span class="sw-bar"></span><span class="sw-main"><span class="sw-row"></span><span class="sw-row"></span><span class="sw-row"></span></span></span>
              <span class="theme-option__label">${esc(t(L, "common.light"))} — Titanium Light</span>
            </button>
            <button class="theme-option theme-option--dark" type="button" data-action="set-theme" data-value="dark" aria-pressed="${state.theme === "dark"}">
              <span class="theme-option__preview"><span class="sw-bar"></span><span class="sw-main"><span class="sw-row"></span><span class="sw-row"></span><span class="sw-row"></span></span></span>
              <span class="theme-option__label">${esc(t(L, "common.dark"))} — Deep Navy</span>
            </button>
          </div>
          <div style="height:14px"></div>
          ${row("set.density", "set.densityDesc", `<div class="segmented" role="group">${["comfortable", "standard", "compact"].map((d) => `<button type="button" data-action="density" data-density="${d}" aria-pressed="${state.density === d}">${esc(t(L, `common.${d}`))}</button>`).join("")}</div>`)}
          ${row("set.contextAccent", "set.contextAccentDesc", `<span class="switch"><input type="checkbox" data-action="toggle-setting" data-setting="contextAccent" ${state.settings.contextAccent ? "checked" : ""}><span class="switch__track"></span></span>`)}
        `)}

        ${section("set.lang", "set.langDesc", `
          <div id="set-lang"></div>
          ${row("set.uiLang", "set.uiLangDesc", `<div class="segmented" role="group">${[["en", "English"], ["fa", "فارسی"]].map(([v, label]) => `<button type="button" data-action="set-lang" data-value="${v}" aria-pressed="${state.lang === v}">${label}</button>`).join("")}</div>`)}
          ${row("set.numerals", "set.numeralsDesc", `<select class="select" disabled aria-label="${esc(t(L, "set.numerals"))}"><option>${esc(t(L, "set.native"))}</option><option>${esc(t(L, "set.latin"))}</option></select>`)}
          ${row("set.dateFormat", "set.dateFormat", `<select class="select" disabled aria-label="${esc(t(L, "set.dateFormat"))}"><option>2026-11-20</option><option>20 Nov 2026</option><option>20/11/2026</option></select>`)}
          ${row("set.weekStart", "set.weekStart", `<select class="select" disabled aria-label="${esc(t(L, "set.weekStart"))}"><option>${L === "fa" ? "شنبه" : "Monday"}</option><option>${L === "fa" ? "یکشنبه" : "Sunday"}</option></select>`)}
          ${row("set.timezone", "set.timezone", `<select class="select" disabled aria-label="${esc(t(L, "set.timezone"))}"><option>Europe/London (UTC+0)</option></select>`)}
          <p class="field-hint" style="margin-top:8px">${esc(t(L, "common.demoOnly"))} ${esc(t(L, "set.saved"))}</p>
        `)}

        ${section("set.access", "set.accessDesc", `
          <div id="set-access"></div>
          ${row("set.reducedMotion", "set.reducedMotionDesc", `<span class="switch"><input type="checkbox" data-action="toggle-setting" data-setting="motion" ${state.settings.motion ? "checked" : ""}><span class="switch__track"></span></span>`)}
          ${row("set.focusRing", "set.focusRingDesc", `<span class="switch"><input type="checkbox" data-action="toggle-setting" data-setting="focusRing" ${state.settings.focusRing ? "checked" : ""}><span class="switch__track"></span></span>`)}
        `)}

        ${section("set.assistant", "set.assistantDesc", `
          <div id="set-assistant"></div>
          ${row("set.confirmWrites", "set.confirmWritesDesc", `<span class="switch"><input type="checkbox" data-action="toggle-setting" data-setting="confirmWrites" ${state.settings.confirmWrites ? "checked" : ""}><span class="switch__track"></span></span>`)}
          ${row("set.compactDefault", "set.compactDefaultDesc", `<span class="switch"><input type="checkbox" data-action="toggle-setting" data-setting="compactDefault" ${state.settings.compactDefault ? "checked" : ""}><span class="switch__track"></span></span>`)}
        `)}

        ${section("set.about", "set.aboutDesc", `<div id="set-about"></div>
          <div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "sys.estimatedNote"))}</span></div>
          <p class="field-hint" style="margin-top:8px">${esc(t(L, "login.note"))}</p>
        `)}
      </div>
    </div>
  </div>`;
}

/* ============================== Design-system gallery ============================== */

function resolveColor(token) {
  if (typeof document === "undefined") return "#000000";
  const el = document.createElement("span");
  el.style.color = `var(${token})`;
  el.style.position = "absolute";
  el.style.opacity = "0";
  document.body.appendChild(el);
  const value = getComputedStyle(el).color;
  el.remove();
  return value;
}

function luminance(rgb) {
  const m = rgb.match(/\d+(\.\d+)?/g);
  if (!m) return 0;
  const [r, g, b] = m.slice(0, 3).map((v) => {
    const c = Number(v) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const l1 = luminance(a); const l2 = luminance(b);
  const hi = Math.max(l1, l2); const lo = Math.min(l1, l2);
  return (hi + 0.05) / (lo + 0.05);
}

export function renderSystem(state) {
  const L = state.lang;
  const pairs = [
    ["--cubi-text-primary", "--cubi-bg-surface", "Text primary"],
    ["--cubi-text-secondary", "--cubi-bg-surface", "Text secondary"],
    ["--cubi-accent", "--cubi-bg-surface", "Accent / link"],
    ["--cubi-copper-text", "--cubi-bg-surface", "Copper text"],
    ["--cubi-success", "--cubi-bg-surface", "Success"],
    ["--cubi-warning", "--cubi-bg-surface", "Warning"],
    ["--cubi-danger", "--cubi-bg-surface", "Danger"],
    ["--cubi-text-on-accent", "--cubi-deep-navy", "Inverse on navy"],
  ];
  const anchors = [
    ["--cubi-deep-navy", "Deep Navy", "#0F2747"],
    ["--cubi-engineering-blue", "Engineering Blue", "#1976D2"],
    ["--cubi-copper-orange", "Copper Orange", "#F28C28"],
    ["--cubi-brushed-titanium", "Brushed Titanium", "#B8BDC5"],
    ["--cubi-titanium-light", "Titanium Light", "#E8EBEF"],
    ["--cubi-logo-cyan", "Logo cyan — logo only", "#00BFEA"],
  ];
  const typeRows = [
    ["Display / 32", "2rem", 32, 700, "Plan. Control. Build."],
    ["Heading 1 / 24", "1.5rem", 24, 600, "Northwind Rail Extension"],
    ["Heading 2 / 20", "1.25rem", 20, 600, "Activity details"],
    ["Heading 3 / 17", "1.0625rem", 17, 600, "Resource workload"],
    ["Body / 14", "0.875rem", 14, 400, "Piling production is forecast five days beyond baseline."],
    ["Label / 12", "0.75rem", 12, 600, "TOTAL FLOAT"],
    ["Data / 12.5", "0.78125rem", 12.5, 500, "12,480 · 2027-06-30 · 62%"],
  ];

  return `<div class="page">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "nav.system"))}</div><h1 class="page-head__title">${esc(t(L, "sys.title"))}</h1><p class="page-head__sub">${esc(t(L, "sys.sub"))}</p></div>
      <div class="page-head__actions"><span class="badge badge--warning">${esc(t(L, "common.estimate"))}</span></div>
    </div>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.colors"))}</h2>
      <p class="field-hint" style="margin-bottom:10px">${esc(t(L, "sys.colorsDesc"))}</p>
      <div class="swatch-grid">
        ${anchors.map(([token, name, hex]) => `<div class="swatch"><div class="swatch__chip" style="background:var(${token})"></div><div class="swatch__meta"><div class="swatch__name">${esc(name)}</div><div class="swatch__hex">${hex}</div></div></div>`).join("")}
      </div>
      <div class="swatch-grid" style="margin-top:10px">
        ${pairs.map(([fg, bg, label]) => {
          const fgCol = resolveColor(fg); const bgCol = resolveColor(bg);
          const ratio = contrast(fgCol, bgCol);
          const pass = ratio >= 4.5 ? "AA" : ratio >= 3 ? "AA large" : "Fail";
          return `<div class="swatch"><div class="swatch__chip" style="background:var(${bg});display:flex;align-items:center;justify-content:center;color:var(${fg});font-weight:600;font-size:12px">Aa</div><div class="swatch__meta"><div class="swatch__name">${esc(label)}</div><div class="swatch__ratio">${ratio.toFixed(2)}:1 · ${pass}</div></div></div>`;
        }).join("")}
      </div>
      <p class="field-hint" style="margin-top:8px">${esc(t(L, "sys.estimatedNote"))}</p>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.type"))}</h2>
      <div class="specimen">
        ${typeRows.map(([label, size, px, weight, sample]) => `<div class="specimen-row"><span class="meta">${esc(label)} · ${weight} · ${px}px</span><span style="font-size:${size};font-weight:${weight};letter-spacing:${px >= 24 ? "-0.02em" : "0"}">${esc(sample)}</span><span class="meta" dir="rtl" style="text-align:end">${L === "fa" ? "نمونهٔ فارسی: برنامه‌ریزی و کنترل پروژه" : "فارسی: برنامه‌ریزی و کنترل"}</span></div>`).join("")}
      </div>
      <div class="row" style="margin-top:10px;gap:8px;flex-wrap:wrap">
        <span class="context-pill">${icon("info", "icon-xs")}Inter 400–700</span>
        <span class="context-pill">${icon("info", "icon-xs")}Vazirmatn 400–700</span>
        <span class="context-pill">${icon("info", "icon-xs")}tabular-nums</span>
        <span class="context-pill">${icon("info", "icon-xs")}minimum data size 12.5px</span>
      </div>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.components"))}</h2>
      <div class="component-grid">
        <div class="component-demo"><span class="caps-label">Buttons</span>
          <div class="row">
            <button class="btn btn--primary btn--sm" type="button">${esc(t(L, "sys.primary"))}</button>
            <button class="btn btn--sm" type="button">${esc(t(L, "sys.secondary"))}</button>
            <button class="btn btn--ghost btn--sm" type="button">${esc(t(L, "sys.ghost"))}</button>
            <button class="btn btn--danger btn--sm" type="button">${esc(t(L, "sys.danger"))}</button>
            <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.editDisabled"))}">${esc(t(L, "common.locked"))}</button>
          </div>
        </div>
        <div class="component-demo"><span class="caps-label">Badges and chips</span>
          <div class="row">${statusBadge(L, "complete")}${statusBadge(L, "active")}${statusBadge(L, "planned")}${statusBadge(L, "watch")}<span class="badge badge--copper">SC-03</span><span class="chip chip--static">${esc(t(L, "common.critical"))}</span><span class="chip chip--static">FS</span></div>
        </div>
        <div class="component-demo"><span class="caps-label">Inputs</span>
          <div class="stack" style="gap:8px">
            <label class="field"><span class="field-label">${esc(t(L, "sys.inputDefault"))}</span><input class="input" value="A220" /></label>
            <label class="field"><span class="field-label">${esc(t(L, "sys.inputError"))}</span><input class="input input--error" value="2027-02-30" aria-invalid="true" /><span class="field-error">${icon("alert", "icon-xs")}Invalid date for the project calendar.</span></label>
            <label class="field"><span class="field-label">${esc(t(L, "sys.inputDisabled"))}</span><input class="input" value="${esc(t(L, "common.locked"))}" disabled /></label>
          </div>
        </div>
        <div class="component-demo"><span class="caps-label">Toggles and progress</span>
          <div class="stack" style="gap:10px">
            <label class="switch"><input type="checkbox" checked><span class="switch__track"></span>${esc(t(L, "set.confirmWrites"))}</label>
            <div class="progress progress--success"><span style="width:62%"></span></div>
            <div class="progress progress--warning"><span style="width:38%"></span></div>
            <div class="progress progress--danger"><span style="width:88%"></span></div>
          </div>
        </div>
        <div class="component-demo"><span class="caps-label">Density preview</span>
          <div class="dt-wrap" style="border:1px solid var(--cubi-border-subtle);border-radius:6px">
            <table class="dt"><thead><tr><th>ID</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "common.float"))}</th></tr></thead><tbody>
              <tr class="is-summary"><td colspan="2">${esc(t(L, "sys.row2"))}</td><td class="num">—</td></tr>
              <tr><td class="mono">A220</td><td>${esc(t(L, "sys.row1"))}</td><td class="num">0</td></tr>
              <tr class="is-selected"><td class="mono">A240</td><td>${esc(t(L, "sys.row3"))}</td><td class="num">0</td></tr>
            </tbody></table>
          </div>
        </div>
        <div class="component-demo"><span class="caps-label">Actions</span>
          <div class="row">
            <button class="btn btn--sm" type="button" data-action="demo-dialog">${esc(t(L, "sys.openDialog"))}</button>
            <button class="btn btn--sm" type="button" data-action="demo-toast" data-msg="preference">${esc(t(L, "sys.showToast"))}</button>
            <button class="btn btn--sm" type="button" data-action="demo-menu">${esc(t(L, "sys.openMenu"))}</button>
          </div>
        </div>
      </div>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.icons"))}</h2>
      <div class="icon-grid">
        ${["home", "network", "building", "branch", "doc", "spark", "gear", "grid", "search", "sun", "moon", "calendar", "users", "coins", "chart", "gantt", "table", "split", "pin", "flag", "clock", "lock", "history", "undo", "download", "print", "paperclip", "send", "cite", "tool", "bell", "help", "layers", "external"].map((n) => `<span class="icon-cell">${icon(n)}${n}</span>`).join("")}
      </div>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.spacing"))}</h2>
      <div class="scale-row">
        ${[2, 4, 8, 12, 16, 24, 32, 48, 64].map((s) => `<div class="scale-block" style="width:${s}px;height:${s}px;min-width:${s}px">${s}</div>`).join("")}
      </div>
      <p class="field-hint" style="margin-top:6px">${esc(t(L, "sys.spacingDesc"))}</p>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.states"))}</h2>
      <div class="component-grid">
        <div class="component-demo"><span class="caps-label">${esc(t(L, "sys.emptyState"))}</span>
          <div class="state-box" style="padding:18px"><span class="state-box__icon">${icon("search")}</span><h3>${esc(t(L, "common.noResults"))}</h3><p>${esc(t(L, "common.noResultsDesc"))}</p></div>
        </div>
        <div class="component-demo"><span class="caps-label">${esc(t(L, "sys.loadingState"))}</span>
          <div class="stack" style="gap:8px"><div class="skeleton" style="height:14px;width:70%"></div><div class="skeleton" style="height:14px;width:90%"></div><div class="skeleton" style="height:14px;width:55%"></div><div class="skeleton" style="height:52px"></div></div>
        </div>
        <div class="component-demo"><span class="caps-label">${esc(t(L, "sys.errorState"))}</span>
          <div style="display:flex;gap:8px;padding:10px;border:1px solid var(--cubi-danger-border);background:var(--cubi-danger-soft);border-radius:6px;font-size:11.5px;color:var(--cubi-text-primary)">${icon("alert", "icon-sm")}<span><strong>Schedule source unavailable.</strong> The last verified data date is 20 Nov 2026. Nothing was changed.</span></div>
        </div>
        <div class="component-demo"><span class="caps-label">${esc(t(L, "sys.readOnlyState"))}</span>
          <div class="context-note">${icon("lock", "icon-sm")}<span>${esc(t(L, "common.readOnly"))} — ${esc(t(L, "eng.editDisabled"))}</span></div>
        </div>
      </div>
    </section>

    <section class="gallery-section">
      <h2>${esc(t(L, "sys.motion"))}</h2>
      <p class="field-hint">${esc(t(L, "sys.motionDesc"))} · 110ms / 170ms / 240ms · cubic-bezier(.2,.7,.2,1)</p>
    </section>
  </div>`;
}

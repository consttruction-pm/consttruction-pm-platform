/* ==========================================================================
   CUBI prototype — environment screens (Enterprise, Scenario, Reports,
   CUBI AI Assistant, Settings, Design-system gallery)
   ========================================================================== */

import { t, tr, fmtNum, fmtDate, fmtDateShort, money, pct, addWorkingDays } from "./i18n.js";
import { project, portfolio, scenario, reports, wbs, activities } from "./data.js";
import { lineChart, groupedBar, waterfall, sparkline, stackedStatusBar } from "./charts.js";
import { esc, icon, statusBadge, healthBadge } from "./screens-core.js";

/* ============================== Enterprise ============================== */

export function renderEnterprise(state) {
  const L = state.lang;
  const p = portfolio;
  const spark = {
    active: [2, 3, 3, 4, 4, 5, 5, 6],
    risk: [1, 1, 2, 1, 2, 2, 2, 2],
    budget: [360, 372, 380, 388, 396, 404, 409, 413],
    overrun: [0.6, 0.8, 1.1, 1.3, 1.6, 1.8, 2.0, 2.1],
  };

  return `<div class="page">
    <div class="page-head">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.enterprise"))}</div>
        <h1 class="page-head__title">${esc(t(L, "ent.title"))}</h1>
        <p class="page-head__sub">${esc(tr(L, p.name))} · ${esc(t(L, "ent.sub"))}</p>
      </div>
      <div class="page-head__actions">
        <label class="sr-only" for="ent-period">${esc(t(L, "common.period"))}</label>
        <select class="select" id="ent-period" style="width:auto" data-action="demo-toast" data-msg="period" aria-label="${esc(t(L, "common.period"))}">
          <option>${esc(t(L, "rep.periodOpt"))}</option>
          <option>${L === "fa" ? "سپتامبر ۲۰۲۶" : "September 2026"}</option>
          <option>${L === "fa" ? "اوت ۲۰۲۶" : "August 2026"}</option>
        </select>
        <button class="btn btn--sm" type="button" data-action="demo-toast" data-msg="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      </div>
    </div>

    <div class="kpi-grid">
      ${p.kpis.map((k) => {
        const values = spark[k.key] || spark.active;
        const tone = k.tone === "bad" ? "kpi__delta--bad" : k.tone === "good" ? "kpi__delta--good" : "";
        return `<div class="card kpi">
          <div class="kpi__label">${esc(tr(L, k.label))}</div>
          <div class="kpi__value">${esc(tr(L, k.value))}</div>
          <div class="kpi__delta ${tone}">${icon(k.tone === "bad" ? "alert" : "check", "icon-xs")}${esc(tr(L, k.delta))}</div>
          <span class="kpi__spark">${sparkline(values, k.tone === "bad" ? "var(--cubi-danger)" : "var(--cubi-context-accent)")}</span>
        </div>`;
      }).join("")}
    </div>

    <div class="ent-grid">
      <div class="stack">
      <section class="card">
        <div class="card__head">
          <h2 class="card__title">${icon("building", "icon-sm")}${esc(t(L, "common.portfolio"))} · ${fmtNum(L, p.projects.length)} ${esc(t(L, "ent.projects"))}</h2>
          <span class="caps-label">${esc(t(L, "common.readOnly"))}</span>
        </div>
        <div class="dt-wrap" style="max-height:none">
          <table class="dt" aria-label="${esc(t(L, "ent.title"))}">
            <thead><tr>
              <th>${esc(t(L, "common.project"))}</th><th>${esc(t(L, "common.region"))}</th><th>${esc(t(L, "common.health"))}</th>
              <th class="num">${esc(t(L, "common.pctComplete"))}</th><th class="num">SPI</th><th class="num">CPI</th>
              <th class="num">${esc(t(L, "ent.finishVar"))}</th><th class="num">${esc(t(L, "ent.budgetM"))}</th>
            </tr></thead>
            <tbody>
              ${p.projects.map((pr) => `<tr data-action="open-project" data-code="${pr.code}" data-ctx-project="${pr.code}" tabindex="0" style="cursor:pointer">
                <td><span class="mono tertiary">${pr.code}</span><div class="truncate" style="max-width:250px;font-weight:500">${esc(tr(L, pr.name))}</div></td>
                <td>${esc(pr.region)}</td>
                <td>${healthBadge(L, pr.health)}</td>
                <td class="num"><span class="pct-cell"><span>${pct(L, pr.pct)}</span><span class="mini-bar"><span style="width:${pr.pct}%"></span></span></span></td>
                <td class="num" style="color:${pr.spi < 0.9 ? "var(--cubi-danger)" : "inherit"}">${fmtNum(L, pr.spi, { minimumFractionDigits: 2 })}</td>
                <td class="num" style="color:${pr.cpi < 0.95 ? "var(--cubi-danger)" : "inherit"}">${fmtNum(L, pr.cpi, { minimumFractionDigits: 2 })}</td>
                <td class="num">${esc(pr.finishVar)} ${esc(t(L, "ent.month"))}</td>
                <td class="num">${fmtNum(L, pr.budget, { minimumFractionDigits: 1 })}</td>
              </tr>`).join("")}
            </tbody>
          </table>
        </div>
        <div style="padding:10px 12px;border-top:1px solid var(--cubi-border-subtle)" class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "ent.summaryNote"))}</span></div>
      </section>

      <section class="card">
        <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "ent.attention"))}</h2><span class="caps-label">${esc(t(L, "ent.attentionSub"))}</span></div>
        <div class="card__body" style="padding-block:6px">
          <div class="risk-list">
            <div class="risk-item"><span class="risk-item__score">16</span><div class="risk-item__body"><div class="t">Metro Line C — recover 3.1 months of systems delay</div><div class="s">Decision owner: Systems board · due 27 Nov</div></div><span class="badge badge--danger">${esc(t(L, "common.atRisk"))}</span></div>
            <div class="risk-item"><span class="risk-item__score risk-item__score--warn">12</span><div class="risk-item__body"><div class="t">Hydrogen plant permits remain open</div><div class="s">Decision owner: Country director · due 4 Dec</div></div><span class="badge badge--warning">${esc(t(L, "common.watch"))}</span></div>
            <div class="risk-item"><span class="risk-item__score risk-item__score--warn">9</span><div class="risk-item__body"><div class="t">Northwind Rail — approve steel price mitigation</div><div class="s">Decision owner: Procurement · due 2 Dec</div></div><span class="badge badge--warning">${esc(t(L, "common.watch"))}</span></div>
          </div>
        </div>
      </section>
      </div>

      <div class="stack">
        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "ent.curve"))}</h2></div>
          <div class="card__body">
            <div class="row" style="gap:12px;font-size:10px;color:var(--cubi-text-tertiary);margin-bottom:2px">
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-planned)"></span>${esc(t(L, "common.planned"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>${esc(t(L, "common.actual"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-forecast)"></span>${esc(t(L, "common.forecast"))}</span>
            </div>
            ${lineChart({
              labels: p.sCurve.labels,
              series: [
                { name: "Planned", data: p.sCurve.planned, color: "var(--cubi-chart-planned)", dashed: true, dots: false },
                { name: "Actual", data: p.sCurve.actual, color: "var(--cubi-chart-actual)" },
                { name: "Forecast", data: p.sCurve.forecast, color: "var(--cubi-chart-forecast)", dashed: true, dots: false },
              ],
              yMax: 100, unit: "%", width: 380, height: 200, padLeft: 30, title: "Portfolio S-curve",
            })}
            <p class="caps-label" style="margin-top:2px">${esc(t(L, "ent.curveSub"))}</p>
          </div>
        </section>

        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("grid", "icon-sm")}${esc(t(L, "ent.heatmap"))}</h2></div>
          <div class="card__body">
            <div class="heatmap">
              ${p.heatmap.map((lvl, i) => `<span class="heatmap__cell" data-level="${lvl}" title="${esc(`${t(L, "ent.riskScore")}: ${lvl}`)}"></span>`).join("")}
            </div>
            <div class="heatmap__legend"><span>${esc(t(L, "ent.low"))}</span><span>${esc(t(L, "ent.heatmapSub"))}</span><span>${esc(t(L, "ent.high"))}</span></div>
          </div>
        </section>

        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "ent.risk"))}</h2><span class="caps-label">${esc(t(L, "ent.riskSub"))}</span></div>
          <div class="card__body" style="padding-block:4px">
            <div class="risk-list">
              ${p.risks.map((r) => `<div class="risk-item">
                <span class="risk-item__score ${r.tone === "warn" ? "risk-item__score--warn" : ""}">${fmtNum(L, r.score)}</span>
                <div class="risk-item__body"><div class="t">${esc(tr(L, r.title))}</div><div class="s">${esc(tr(L, r.meta))}</div></div>
              </div>`).join("")}
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>`;
}

/* ============================== Scenario ============================== */

function scenarioMetrics(state) {
  const on = scenario.assumptions.filter((a) => state.scenario.assumptions[a.id]);
  const days = on.reduce((s, a) => s + a.days, 0);
  const costDelta = on.reduce((s, a) => s + a.cost, 0);
  const peakDelta = on.reduce((s, a) => s + a.peak, 0);
  const finish = addWorkingDays(scenario.base.finish, days);
  const cost = scenario.base.cost + costDelta;
  const peak = scenario.base.peak + peakDelta;
  const bufferOn = state.scenario.assumptions.buffer;
  const crew2 = state.scenario.assumptions.crew2;
  const risk = 62 + (bufferOn ? 9 : 0) - (crew2 ? 3 : 0);
  return { on, days, costDelta, peakDelta, finish, cost, peak, risk, critical: scenario.base.critical + (bufferOn ? 1 : -1) };
}

export function renderScenario(state) {
  const L = state.lang;
  const m = scenarioMetrics(state);
  const base = scenario.base;

  const deltaChip = (text, good) => `<span class="badge ${good ? "badge--success" : "badge--danger"}">${esc(text)}</span>`;
  const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "");
  const wd = L === "fa" ? "روز کاری" : "wd";

  const metrics = [
    ["scn.finish", fmtDate(L, base.finish), fmtDate(L, m.finish), `${sign(m.days)}${fmtNum(L, Math.abs(m.days))} ${wd}`, m.days <= 0],
    ["scn.cost", money(L, base.cost, { compact: true }), money(L, m.cost, { compact: true }), `${sign(m.costDelta)}€ ${fmtNum(L, Math.abs(m.costDelta) / 1000)}k`, m.costDelta <= 0],
    ["scn.peak", fmtNum(L, base.peak), fmtNum(L, m.peak), `${sign(m.peakDelta)}${fmtNum(L, Math.abs(m.peakDelta))}`, m.peakDelta <= 0],
    ["scn.critical", fmtNum(L, base.critical), fmtNum(L, m.critical), `${sign(m.critical - base.critical)}${fmtNum(L, Math.abs(m.critical - base.critical))}`, m.critical <= base.critical],
  ];

  const waterfallItems = [
    { label: t(L, "scn.base"), value: base.cost / 1e6, kind: "base" },
    ...m.on.filter((a) => a.cost !== 0).map((a) => ({ label: tr(L, a.title).split(" ").slice(0, 3).join(" "), value: a.cost / 1e6, kind: "delta" })),
  ];

  return `<div class="page">
    <div class="page-head">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.scenario"))}</div>
        <h1 class="page-head__title">${esc(t(L, "scn.title"))} <span class="badge badge--copper">${esc(t(L, "scn.simulation"))}</span></h1>
        <p class="page-head__sub">${esc(t(L, "scn.sub"))}</p>
      </div>
      <div class="page-head__actions">
        <button class="btn btn--sm" type="button" data-action="reset-scenario">${icon("undo", "icon-xs")}${esc(t(L, "common.reset"))}</button>
        <button class="btn btn--sm btn--copper" type="button" data-action="apply-scenario">${icon("check", "icon-xs")}${esc(t(L, "scn.apply"))}</button>
      </div>
    </div>

    <div class="scn-banner">${icon("alert", "icon-sm")}<span><strong>${esc(t(L, "scn.simulation"))}:</strong> ${esc(t(L, "scn.assumptionNote"))} ${esc(t(L, "common.demoOnly"))}</span></div>

    <div class="scn-grid">
      <section class="card">
        <div class="card__head"><h2 class="card__title">${icon("branch", "icon-sm")}${esc(t(L, "scn.assumptions"))}</h2><span class="caps-label">${esc(t(L, "scn.current"))}: SC-03</span></div>
        <div class="card__body">
          <p class="field-hint" style="margin-bottom:8px">${esc(t(L, "scn.assumptionsSub"))}</p>
          <div class="assumption-list">
            ${scenario.assumptions.map((a) => `<div class="assumption">
              <label class="check"><input type="checkbox" data-action="assumption" data-id="${a.id}" ${state.scenario.assumptions[a.id] ? "checked" : ""} aria-label="${esc(tr(L, a.title))}" />
              <span class="assumption__text"><span class="t">${esc(tr(L, a.title))}</span><span class="s">${esc(tr(L, a.detail))} · ${a.days > 0 ? "+" : ""}${fmtNum(L, a.days)} ${esc(t(L, "scn.assumptionDays"))}</span></span></label>
            </div>`).join("")}
          </div>
          <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "scn.assumptionNote"))}</span></div>
        </div>
      </section>

      <div class="stack">
        <section class="card">
          <div class="card__head">
            <h2 class="card__title">${esc(t(L, "scn.base"))} <span class="tertiary" style="font-weight:400;font-size:11px">${esc(t(L, "scn.baselineName"))}</span></h2>
            <span class="badge badge--outline">v12</span>
          </div>
          <div class="card__body">
            <div class="compare-cards">
              ${metrics.map(([labelKey, baseV, scnV, deltaTxt, good]) => `<div class="compare-card">
                <div class="compare-card__k">${esc(t(L, labelKey))}</div>
                <div class="compare-card__v">${scnV}</div>
                <div class="compare-card__sub">${esc(t(L, "scn.base"))}: ${baseV}</div>
                <div style="margin-top:6px">${deltaChip(deltaTxt, good)}</div>
              </div>`).join("")}
            </div>
            <div class="row" style="margin-top:12px;gap:8px;flex-wrap:wrap">
              <span class="context-pill">${icon("flag", "icon-xs")}${esc(t(L, "scn.scenario"))}: ${esc(tr(L, scenario.current.name))}</span>
              <span class="context-pill">${icon("alert", "icon-xs")}${esc(t(L, "scn.riskScore"))}: ${fmtNum(L, m.risk)} / 100</span>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "scn.costDelta"))}</h2><span class="caps-label">${esc(t(L, "common.estimate"))}</span></div>
          <div class="card__body">
            ${waterfall({ items: waterfallItems, width: 640, height: 230, unit: "€M", title: "Scenario cost waterfall", yMin: Math.max(0, base.cost / 1e6 - 1) })}
          </div>
        </section>
      </div>
    </div>

    <section class="card" style="margin-top:14px">
      <div class="card__head"><h2 class="card__title">${esc(t(L, "scn.impact"))} — ${esc(t(L, "scn.scenario"))}</h2><span class="caps-label">${esc(t(L, "common.estimate"))}</span></div>
      <div class="dt-wrap" style="max-height:none">
        <table class="scn-table">
          <thead><tr><th>WBS</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "common.baseline"))} (€M)</th><th class="num">${esc(t(L, "scn.scenario"))} (€M)</th><th class="num">${esc(t(L, "common.variance"))}</th><th>${esc(t(L, "common.finish"))}</th></tr></thead>
          <tbody>
            ${scenario.wbsCompare.map((r) => {
              const d = r.scnCost - r.baseCost;
              return `<tr><td class="mono">${r.code}</td><td>${esc(tr(L, r.name))}</td><td class="num">${fmtNum(L, r.baseCost, { minimumFractionDigits: 3 })}</td><td class="num">${fmtNum(L, r.scnCost, { minimumFractionDigits: 3 })}</td><td class="num ${d > 0 ? "delta-pos" : d < 0 ? "delta-neg" : ""}">${d === 0 ? "—" : `${d > 0 ? "+" : "−"}${fmtNum(L, Math.abs(d), { minimumFractionDigits: 3 })}`}</td><td>${esc(fmtDate(L, r.scnFinish))}</td></tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>
    </section>
  </div>`;
}

/* ============================== Reports ============================== */

export function renderReports(state) {
  const L = state.lang;
  const r = reports;
  const ev = r.rows.reduce((s, x) => s + x.ev, 0);
  const ac = r.rows.reduce((s, x) => s + x.ac, 0);
  const variance = ev - ac;

  const forecastSeries = r.sCurve.forecast.map((v, i) => (i < 2 ? null : v));

  return `<div class="report-shell">
    <div class="report-toolbar row row--wrap" style="margin-bottom:12px;gap:8px">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "rep.title"))}</div>
        <h1 style="font-size:18px">${esc(t(L, "rep.reportTitle"))}</h1>
      </div>
      <div class="spacer"></div>
      <label class="sr-only" for="rep-period">${esc(t(L, "rep.period"))}</label>
      <select class="select" id="rep-period" style="width:auto" data-action="demo-toast" data-msg="period" aria-label="${esc(t(L, "rep.period"))}"><option>${esc(t(L, "rep.periodOpt"))}</option></select>
      <label class="sr-only" for="rep-template">${esc(t(L, "rep.template"))}</label>
      <select class="select" id="rep-template" style="width:auto" data-action="demo-toast" data-msg="template" aria-label="${esc(t(L, "rep.template"))}"><option>${esc(t(L, "rep.templateExec"))}</option><option>${esc(t(L, "rep.templateDetail"))}</option></select>
      <button class="btn btn--sm" type="button" data-action="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      <button class="btn btn--sm btn--primary" type="button" data-action="print">${icon("print", "icon-xs")}${esc(t(L, "common.print"))}</button>
    </div>

    <article class="report-paper" id="report-paper">
      <header class="report-head">
        <div class="report-head__top">
          <div>
            <span class="caps-label">CUBI Platform · ${esc(t(L, "common.project"))} ${project.id}</span>
            <h1>${esc(t(L, "rep.reportTitle"))}</h1>
            <div class="muted" style="font-size:12px;margin-top:2px">${esc(tr(L, project.name))}</div>
          </div>
          <span class="badge badge--warning">${esc(t(L, "rep.draft"))}</span>
        </div>
        <dl class="report-meta">
          <div><dt>${esc(t(L, "rep.period"))}</dt><dd>${esc(t(L, "rep.periodOpt"))}</dd></div>
          <div><dt>${esc(t(L, "rep.revision"))}</dt><dd>${r.revision}</dd></div>
          <div><dt>${esc(t(L, "rep.dataDate"))}</dt><dd>${esc(fmtDate(L, project.dataDate))}</dd></div>
          <div><dt>${esc(t(L, "rep.status"))}</dt><dd>${esc(t(L, "rep.draft"))}</dd></div>
          <div><dt>${esc(t(L, "rep.preparedBy"))}</dt><dd>${esc(r.preparedBy)}</dd></div>
          <div><dt>${esc(t(L, "rep.approvedBy"))}</dt><dd>${esc(r.approvedBy)}</dd></div>
          <div><dt>${esc(t(L, "eng.baseline"))}</dt><dd>${esc(tr(L, project.baseline))}</dd></div>
          <div><dt>${esc(t(L, "eng.currency"))}</dt><dd>EUR</dd></div>
        </dl>
      </header>

      <div class="report-body">
        <h2>${esc(t(L, "rep.exec"))}</h2>
        <p>${esc(t(L, "rep.execText"))}</p>
        <p style="margin-top:6px">${esc(t(L, "rep.execText2"))}</p>

        <div class="report-kpis">
          <div class="report-kpi"><div class="v">${esc(money(L, ev * 1000, { compact: true }))}</div><div class="l">${esc(t(L, "rep.kpiEv"))}</div></div>
          <div class="report-kpi"><div class="v">${esc(money(L, ac * 1000, { compact: true }))}</div><div class="l">${esc(t(L, "rep.kpiAc"))}</div></div>
          <div class="report-kpi"><div class="v">0.98</div><div class="l">${esc(t(L, "rep.kpiCpi"))}</div></div>
          <div class="report-kpi"><div class="v">0.96</div><div class="l">${esc(t(L, "rep.kpiSpi"))}</div></div>
        </div>

        <div class="report-charts">
          <figure class="report-figure">
            <div class="row" style="gap:12px;font-size:9.5px;color:var(--cubi-text-tertiary);margin-bottom:4px">
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-planned)"></span>${esc(t(L, "common.planned"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>${esc(t(L, "common.actual"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-forecast)"></span>${esc(t(L, "common.forecast"))}</span>
            </div>
            ${lineChart({
              labels: r.sCurve.labels,
              series: [
                { name: "Planned", data: r.sCurve.planned, color: "var(--cubi-chart-planned)", dashed: true, dots: false },
                { name: "Actual", data: r.sCurve.actual, color: "var(--cubi-chart-actual)" },
                { name: "Forecast", data: forecastSeries, color: "var(--cubi-chart-forecast)", dashed: true, dots: false },
              ],
              yMax: 100, unit: "%", width: 600, height: 220, padLeft: 30, title: t(L, "rep.curve"),
            })}
            <figcaption>${esc(t(L, "rep.curve"))}</figcaption>
          </figure>
          <figure class="report-figure">
            <div class="row" style="gap:12px;font-size:9.5px;color:var(--cubi-text-tertiary);margin-bottom:4px">
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-planned)"></span>${esc(t(L, "common.budget"))}</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>EV</span>
              <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-3)"></span>${esc(t(L, "common.actual"))}</span>
            </div>
            ${groupedBar({
              labels: r.cost.labels,
              series: [
                { name: "Budget", data: r.cost.budget, color: "var(--cubi-chart-planned)" },
                { name: "Earned", data: r.cost.earned, color: "var(--cubi-chart-actual)" },
                { name: "Actual", data: r.cost.actual, color: "var(--cubi-chart-3)" },
              ],
              yMax: 3, unit: "", width: 380, height: 220, title: t(L, "rep.costFig"),
            })}
            <figcaption>${esc(t(L, "rep.costFig"))}</figcaption>
          </figure>
        </div>

        <h2>${esc(t(L, "rep.wbsTable"))}</h2>
        <table class="report-table">
          <thead><tr><th>WBS</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "common.budget"))}</th><th class="num">${esc(t(L, "common.pctComplete"))}</th><th class="num">EV</th><th class="num">AC</th><th class="num">${esc(t(L, "common.variance"))}</th></tr></thead>
          <tbody>
            ${r.rows.map((row) => `<tr><td class="mono">${row.code}</td><td>${esc(tr(L, row.name))}</td><td class="num">${esc(money(L, wbs.find((w) => w.code === row.code)?.cost || 0, { compact: true }))}</td><td class="num">${pct(L, row.actual)}</td><td class="num">${fmtNum(L, row.ev)}k</td><td class="num">${fmtNum(L, row.ac)}k</td><td class="num" style="color:${row.var < 0 ? "var(--cubi-danger)" : "inherit"}">${row.var > 0 ? "+" : ""}${fmtNum(L, row.var)}k</td></tr>`).join("")}
            <tr class="total"><td colspan="2">${esc(t(L, "common.total"))}</td><td class="num">${esc(money(L, project.budget, { compact: true }))}</td><td class="num">${pct(L, 34)}</td><td class="num">${fmtNum(L, ev)}k</td><td class="num">${fmtNum(L, ac)}k</td><td class="num">${variance > 0 ? "+" : ""}${fmtNum(L, variance)}k</td></tr>
          </tbody>
        </table>

        <h2>${esc(t(L, "rep.milestoneTable"))}</h2>
        <table class="report-table">
          <thead><tr><th>${esc(t(L, "rep.milestone"))}</th><th class="num">${esc(t(L, "rep.forecastDate"))}</th><th class="num">${esc(t(L, "rep.baselineDate"))}</th><th>${esc(t(L, "rep.statusCol"))}</th><th class="num">${esc(t(L, "rep.varianceCol"))}</th></tr></thead>
          <tbody>
            ${r.milestones.map((ms) => `<tr><td>${esc(tr(L, ms.name))}</td><td class="num">${esc(fmtDate(L, ms.date))}</td><td class="num">${esc(fmtDate(L, ms.baseline))}</td><td>${statusBadge(L, ms.status === "onplan" ? "active" : "watch")}</td><td class="num">${esc(ms.variance)}</td></tr>`).join("")}
          </tbody>
        </table>

        <div class="footnotes">
          <p>${esc(t(L, "rep.footnote1"))}</p>
          <p>${esc(t(L, "rep.footnote2"))}</p>
          <p>${esc(t(L, "rep.footnotes"))}</p>
        </div>

        <div class="report-signoff">
          <span>${esc(t(L, "rep.generated"))}</span>
          <span>CUBI · ${project.id} · ${r.revision}</span>
        </div>
      </div>
    </article>
  </div>`;
}

/* ============================== AI Assistant ============================== */

function assistantThread(state) {
  const L = state.lang;
  const asked = state.assistant.asked || t(L, "ai.userQ");
  const evidence = [
    ["A220", tr(L, activities.find((a) => a.id === "A220").name), "2026-12-11", "0"],
    ["A230", tr(L, activities.find((a) => a.id === "A230").name), "2027-01-08", "0"],
    ["A240", tr(L, activities.find((a) => a.id === "A240").name), "2027-03-05", "0"],
    ["A300", tr(L, activities.find((a) => a.id === "A300").name), "2027-01-22", "5"],
  ];
  const cite = (id) => `<button type="button" class="citation" data-action="open-details" data-id="${id}">${icon("cite", "icon-xs")}${id}</button>`;

  return `
    <div class="msg msg--user">
      <div class="msg__meta"><span>${esc(t(L, "common.open"))} · 09:38</span></div>
      <div class="msg__bubble">${esc(asked)}</div>
    </div>

    <div class="msg msg--ai">
      <div class="msg__meta"><span class="ai-mark" style="width:16px;height:16px;border-radius:4px;font-size:8px">C</span>${esc(t(L, "ai.name"))} · ${esc(t(L, "ai.verified"))} · 09:38</div>
      <div class="msg__bubble">
        <p>${esc(t(L, "ai.answerLead"))}</p>

        <div class="answer-section">
          <div class="answer-section__label">${esc(t(L, "ai.finding"))}</div>
          <p>${esc(t(L, "ai.findingText"))}</p>
        </div>

        <div class="answer-section">
          <div class="answer-section__label">${esc(t(L, "ai.evidence"))}</div>
          <table class="evidence-table">
            <thead><tr><th>ID</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "common.finish"))}</th><th>${esc(t(L, "common.float"))}</th></tr></thead>
            <tbody>${evidence.map(([id, name, finish, float]) => `<tr><td>${cite(id)}</td><td class="truncate" style="max-width:120px">${esc(name)}</td><td>${esc(fmtDateShort(L, finish))}</td><td>${float}</td></tr>`).join("")}</tbody>
          </table>
        </div>

        <div class="answer-section">
          <div class="answer-section__label">${esc(t(L, "ai.inference"))}</div>
          <p>${esc(t(L, "ai.inferenceText"))}</p>
        </div>

        <div class="answer-section">
          <div class="answer-section__label">${esc(t(L, "ai.recommendation"))}</div>
          <p>${esc(t(L, "ai.recommendationText"))}</p>
        </div>

        <div class="uncertainty">${icon("alert", "icon-xs")}<span>${esc(t(L, "ai.uncertainty"))}</span></div>

        <div class="tool-trace">
          <span class="tool-trace__item">${icon("check")}${esc(t(L, "ai.tools"))}</span>
          <span class="tool-trace__item">${icon("cite")}${esc(t(L, "ai.sourcesCount", { n: 3 }))}</span>
        </div>

        <div class="action-proposal">
          <div class="action-proposal__head">${icon("spark", "icon-xs")}${esc(t(L, "ai.proposal"))} · ${esc(t(L, "ai.proposalType"))}</div>
          <div class="action-proposal__body"><div class="t">${esc(t(L, "ai.proposalTitle"))}</div><div class="s">${esc(t(L, "ai.proposalBody"))}</div></div>
          <div class="action-proposal__foot">
            <button class="btn btn--sm btn--primary" type="button" data-action="ai-review">${esc(t(L, "ai.review"))}</button>
            <button class="btn btn--sm btn--ghost" type="button" data-action="ai-dismiss">${esc(t(L, "ai.dismiss"))}</button>
          </div>
        </div>
      </div>
      <div class="msg__meta">${esc(t(L, "ai.permission"))}</div>
    </div>`;
}

function assistantComposer(state) {
  const L = state.lang;
  return `<div class="composer">
    <form data-action="ai-submit">
      <div class="composer__box">
        <label class="sr-only" for="ai-input">${esc(t(L, "ai.ask"))}</label>
        <textarea id="ai-input" data-role="ai-input" placeholder="${esc(t(L, "ai.ask"))}" aria-label="${esc(t(L, "ai.ask"))}"></textarea>
        <div class="composer__bar">
          <button class="icon-btn" type="button" style="width:24px;height:24px" aria-label="${esc(t(L, "ai.attach"))}" data-action="demo-toast" data-msg="attach">${icon("paperclip", "icon-xs")}</button>
          <span class="composer__hint">${esc(t(L, "ai.disclaimer"))}</span>
          <button class="btn btn--sm btn--primary" type="submit" style="height:26px">${icon("send", "icon-xs")}${esc(t(L, "ai.send"))}</button>
        </div>
      </div>
    </form>
    <div class="quick-prompts" style="padding:6px 0 0">
      ${["ai.quick1", "ai.quick2", "ai.quick3"].map((k, i) => `<button type="button" class="quick-prompt" data-action="ai-prompt" data-prompt="${esc(t(L, k))}" data-key="${k}">${esc(t(L, k))}</button>`).join("")}
    </div>
  </div>`;
}

function assistantHead(state, { compact = false } = {}) {
  const L = state.lang;
  return `<div class="assistant-head">
    <span class="ai-mark" aria-hidden="true">C</span>
    <div class="assistant-head__id">
      <div class="n">${esc(t(L, "ai.name"))} <span class="badge badge--success">${esc(t(L, "ai.verified"))}</span></div>
      <div class="s">${esc(t(L, "ai.contextProject"))} · ${esc(t(L, "ai.role"))}</div>
    </div>
    ${compact ? "" : `<button class="icon-btn" type="button" aria-label="${esc(t(L, "ai.compact"))}" data-action="ai-compact" title="${esc(t(L, "ai.compact"))}">${icon("minimize", "icon-sm")}</button>`}
    <button class="icon-btn" type="button" aria-label="${esc(t(L, "ai.expanded"))}" data-action="open-assistant-page" title="${esc(t(L, "ai.expanded"))}">${icon("maximize", "icon-sm")}</button>
    <button class="icon-btn" type="button" aria-label="${esc(t(L, "common.close"))}" data-action="close-assistant">${icon("close", "icon-sm")}</button>
  </div>
  <div class="assistant-context">
    <span class="context-pill">${icon("network", "icon-xs")}${esc(t(L, "ai.contextProject"))}</span>
    <span class="context-pill">${icon("table", "icon-xs")}${esc(t(L, "ai.contextSelection"))}</span>
    <span class="context-pill">${icon("calendar", "icon-xs")}${esc(t(L, "ai.contextData"))}</span>
  </div>`;
}

export function renderAssistantDrawer(state) {
  const L = state.lang;
  return `<div class="overlay is-visible" data-action="close-assistant"></div>
  <aside class="drawer is-open assistant-panel" role="dialog" aria-modal="true" aria-labelledby="ai-title" style="width:min(${state.assistant.compact ? "360px" : "404px"},94vw)">
    <div id="ai-title">${assistantHead(state, { compact: state.assistant.compact })}</div>
    <div class="assistant-thread" id="ai-thread">${assistantThread(state)}</div>
    ${assistantComposer(state)}
  </aside>`;
}

export function renderAssistantPage(state) {
  const L = state.lang;
  return `<div class="page page--flush" style="height:100%;display:flex;flex-direction:column">
    <div class="page-head" style="padding:16px 18px 0;margin-bottom:12px">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "nav.ai"))}</div>
        <h1 class="page-head__title">${esc(t(L, "ai.title"))}</h1>
        <p class="page-head__sub">${esc(t(L, "ai.sub"))}</p>
      </div>
      <div class="page-head__actions">
        <span class="badge badge--success">${esc(t(L, "ai.permission"))}</span>
        <a class="btn btn--sm" href="#/engineering/activities">${icon("network", "icon-xs")}${esc(t(L, "ai.contextProject"))}</a>
      </div>
    </div>
    <div class="ai-workspace" style="flex:1;min-height:0;border-top:1px solid var(--cubi-border-subtle)">
      <aside class="ai-threads" aria-label="${esc(t(L, "ai.threads"))}">
        <button class="btn btn--sm btn--block" type="button" data-action="demo-toast" data-msg="thread">${icon("plus", "icon-xs")}${esc(t(L, "ai.newThread"))}</button>
        <div class="caps-label" style="margin:10px 2px 4px">${esc(t(L, "ai.threads"))}</div>
        <div class="ai-thread-item is-active"><div class="t">${esc(t(L, "ai.thread1"))}</div><div class="s">${esc(t(L, "ai.thread1Meta"))}</div></div>
        <div class="ai-thread-item"><div class="t">${esc(t(L, "ai.thread2"))}</div><div class="s">${esc(t(L, "ai.thread2Meta"))}</div></div>
        <div class="ai-thread-item"><div class="t">${esc(t(L, "ai.thread3"))}</div><div class="s">${esc(t(L, "ai.thread3Meta"))}</div></div>
        <div style="margin-top:auto;padding-top:10px" class="context-note">${icon("lock", "icon-sm")}<span>${esc(t(L, "ai.readOnlyScope"))}</span></div>
      </aside>

      <div class="ai-main">
        ${assistantHead(state)}
        <div class="assistant-thread">${assistantThread(state)}</div>
        ${assistantComposer(state)}
      </div>

      <aside class="ai-side" aria-label="${esc(t(L, "ai.sources"))}">
        <h3>${esc(t(L, "ai.sources"))}</h3>
        <div class="source-card"><div class="t">${icon("table", "icon-xs")}${esc(t(L, "common.activityName"))}</div><div class="s">${L === "fa" ? "۱۷ سطر خوانده شد · دادهٔ ۲۰ نوامبر" : "17 rows read · data date 20 Nov"}</div></div>
        <div class="source-card"><div class="t">${icon("network", "icon-xs")}${esc(t(L, "common.relationships"))}</div><div class="s">${L === "fa" ? "۱۶ پیوند FS/SS" : "16 FS/SS links"}</div></div>
        <div class="source-card"><div class="t">${icon("calendar", "icon-xs")}${esc(t(L, "eng.tabCalendars"))}</div><div class="s">${esc(t(L, "eng.workingDays"))}: ${L === "fa" ? "دوشنبه تا جمعه" : "Monday – Friday"}</div></div>
        <div class="source-card"><div class="t">${icon("gantt", "icon-xs")}${esc(t(L, "eng.tabGantt"))}</div><div class="s">${esc(t(L, "gantt.criticalPath"))}: ${L === "fa" ? "۴ فعالیت" : "4 activities"}</div></div>
        <h3 style="margin-top:16px">${esc(t(L, "ai.guardrails"))}</h3>
        <div class="guardrail">${icon("check")}<span>${esc(t(L, "ai.guard1"))}</span></div>
        <div class="guardrail">${icon("check")}<span>${esc(t(L, "ai.guard2"))}</span></div>
        <div class="guardrail">${icon("check")}<span>${esc(t(L, "ai.guard3"))}</span></div>
        <div class="guardrail">${icon("check")}<span>${esc(t(L, "ai.guard4"))}</span></div>
        <div class="context-note" style="margin-top:12px">${icon("lock", "icon-sm")}<span>${esc(t(L, "ai.readOnlyScope"))}</span></div>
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

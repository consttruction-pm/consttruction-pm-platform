/* ==========================================================================
   CUBI prototype — dependency-free SVG chart primitives
   These are presentation-only. They never compute schedule or cost truth.
   ========================================================================== */

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function niceTicks(max, count) {
  const step = max / count;
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

/**
 * Multi-series line/area chart.
 * series: [{ name, data: (number|null)[], color, dashed?, area?, width? }]
 */
export function lineChart(opts) {
  const {
    labels, series, width = 620, height = 230, yMax = 100, yTicks = 4,
    unit = "", title = "Chart", padLeft = 36,
  } = opts;
  const pad = { l: padLeft, r: 12, t: 10, b: 24 };
  const iw = width - pad.l - pad.r;
  const ih = height - pad.t - pad.b;
  const n = labels.length;
  const x = (i) => pad.l + (n === 1 ? iw / 2 : (i * iw) / (n - 1));
  const y = (v) => pad.t + ih - (v / yMax) * ih;

  let out = `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(title)}" preserveAspectRatio="xMidYMid meet">`;
  out += `<title>${esc(title)}</title>`;

  for (const t of niceTicks(yMax, yTicks)) {
    out += `<line class="grid" x1="${pad.l}" x2="${width - pad.r}" y1="${y(t)}" y2="${y(t)}"/>`;
    out += `<text class="axis-label" x="${pad.l - 7}" y="${y(t) + 3}" text-anchor="end">${esc(Math.round(t))}${esc(unit)}</text>`;
  }
  out += `<line class="axis-line" x1="${pad.l}" x2="${width - pad.r}" y1="${y(0)}" y2="${y(0)}"/>`;

  const labelEvery = Math.ceil(n / 7);
  /* The last period is always worth naming, so it is a candidate tick even when it
     falls between steps — but a candidate that lands inside the previous label's own
     width is dropped, which is what the live monthly series hits at the right edge. */
  const ticks = [];
  for (let i = 0; i < n; i += labelEvery) ticks.push(i);
  if (ticks[ticks.length - 1] !== n - 1) ticks.push(n - 1);
  ticks.forEach((i, k) => {
    if (k < ticks.length - 1 && x(ticks[k + 1]) - x(i) < 46) return;
    out += `<text class="axis-label" x="${x(i)}" y="${height - 6}" text-anchor="middle">${esc(labels[i])}</text>`;
  });

  for (const s of series) {
    const pts = s.data.map((v, i) => (v == null ? null : [x(i), y(v)])).filter(Boolean);
    if (!pts.length) continue;
    if (s.area) {
      const first = pts[0];
      const last = pts[pts.length - 1];
      out += `<path d="M${first[0]},${y(0)} L${pts.map((p) => p.join(",")).join(" L")} L${last[0]},${y(0)} Z" fill="${s.color}" class="series-area"/>`;
    }
    out += `<path d="M${pts.map((p) => p.join(",")).join(" L")}" class="series-line" stroke="${s.color}"${s.dashed ? ' stroke-dasharray="5 4"' : ""}${s.width ? ` stroke-width="${s.width}"` : ""}/>`;
    if (s.dots !== false) {
      for (const p of pts) {
        if (pts.length > 12 && p !== pts[pts.length - 1]) continue;
        out += `<circle class="dot" cx="${p[0]}" cy="${p[1]}" r="2.6" fill="${s.color}"/>`;
      }
    }
  }
  out += "</svg>";
  return out;
}

/**
 * Grouped vertical bars.
 * series: [{ name, data: number[], color }]
 */
export function groupedBar(opts) {
  const { labels, series, width = 420, height = 210, yMax, yTicks = 4, unit = "", title = "Bar chart" } = opts;
  const pad = { l: 36, r: 10, t: 10, b: 24 };
  const iw = width - pad.l - pad.r;
  const ih = height - pad.t - pad.b;
  const max = yMax ?? Math.max(...series.flatMap((s) => s.data)) * 1.15;
  const y = (v) => pad.t + ih - (v / max) * ih;
  const groupW = iw / labels.length;
  const barW = Math.min(15, (groupW - 8) / series.length);

  let out = `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(title)}">`;
  out += `<title>${esc(title)}</title>`;
  for (const t of niceTicks(max, yTicks)) {
    out += `<line class="grid" x1="${pad.l}" x2="${width - pad.r}" y1="${y(t)}" y2="${y(t)}"/>`;
    out += `<text class="axis-label" x="${pad.l - 6}" y="${y(t) + 3}" text-anchor="end">${esc(t.toFixed(t % 1 ? 1 : 0))}${esc(unit)}</text>`;
  }
  labels.forEach((label, i) => {
    const cx = pad.l + groupW * i + groupW / 2;
    out += `<text class="axis-label" x="${cx}" y="${height - 6}" text-anchor="middle">${esc(label)}</text>`;
    series.forEach((s, si) => {
      const v = s.data[i] ?? 0;
      const bx = cx - (series.length * barW) / 2 + si * barW;
      out += `<rect x="${bx}" y="${y(v)}" width="${barW - 1.5}" height="${Math.max(0, y(0) - y(v))}" rx="2" fill="${s.color}"/>`;
    });
  });
  out += `<line class="axis-line" x1="${pad.l}" x2="${width - pad.r}" y1="${y(0)}" y2="${y(0)}"/>`;
  out += "</svg>";
  return out;
}

/**
 * Waterfall of deltas around a base value.
 * items: [{ label, value, kind: 'base'|'delta' }]
 */
export function waterfall(opts) {
  const { items, width = 520, height = 220, unit = "€M", title = "Waterfall", yMin } = opts;
  const pad = { l: 44, r: 10, t: 20, b: 34 };
  const iw = width - pad.l - pad.r;
  const ih = height - pad.t - pad.b;
  let cum = 0;
  const points = items.map((it) => {
    let start; let end;
    if (it.kind === "base") { start = 0; end = it.value; cum = it.value; }
    else { start = cum; end = cum + it.value; cum = end; }
    return { ...it, start, end };
  });
  const min = yMin ?? Math.min(0, ...points.map((p) => Math.min(p.start, p.end)));
  const max = Math.max(...points.map((p) => Math.max(p.start, p.end))) * 1.06;
  const y = (v) => pad.t + ih - ((v - min) / (max - min)) * ih;
  const step = iw / points.length;
  const bw = Math.min(58, step * 0.62);

  let out = `<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(title)}">`;
  out += `<title>${esc(title)}</title>`;
  for (let i = 0; i <= 4; i += 1) {
    const t = min + ((max - min) * i) / 4;
    out += `<line class="grid" x1="${pad.l}" x2="${width - pad.r}" y1="${y(t)}" y2="${y(t)}"/>`;
    out += `<text class="axis-label" x="${pad.l - 6}" y="${y(t) + 3}" text-anchor="end">${esc(t.toFixed(1))}</text>`;
  }
  points.forEach((p, i) => {
    const cx = pad.l + step * i + step / 2;
    const high = Math.max(p.start, p.end);
    const low = Math.max(min, Math.min(p.start, p.end));
    const top = y(high);
    const h = Math.max(1, y(low) - top);
    const neg = p.kind !== "base" && p.value < 0;
    const color = p.kind === "base" ? "var(--cubi-chart-2)" : neg ? "var(--cubi-success)" : "var(--cubi-copper)";
    out += `<rect x="${cx - bw / 2}" y="${top}" width="${bw}" height="${h}" rx="2" fill="${color}"/>`;
    const val = p.value;
    const txt = `${val > 0 && p.kind !== "base" ? "+" : ""}${val.toFixed(2)}`;
    out += `<text x="${cx}" y="${top - 5}" text-anchor="middle" class="axis-label" style="fill:var(--cubi-text-secondary);font-weight:600">${esc(txt)}</text>`;
    const words = p.label.split(" ");
    const lines = [];
    let line = "";
    for (const w of words) {
      if ((line + " " + w).trim().length > 12) { lines.push(line.trim()); line = w; } else line += " " + w;
    }
    if (line.trim()) lines.push(line.trim());
    lines.slice(0, 2).forEach((l, li) => {
      out += `<text x="${cx}" y="${height - 18 + li * 10}" text-anchor="middle" class="axis-label">${esc(l)}</text>`;
    });
    if (i < points.length - 1) {
      const nx = pad.l + step * (i + 1) + step / 2;
      out += `<line x1="${cx + bw / 2}" x2="${nx - bw / 2}" y1="${y(p.end)}" y2="${y(p.end)}" stroke="var(--cubi-border-strong)" stroke-dasharray="3 3"/>`;
    }
  });
  out += "</svg>";
  return out;
}

export function sparkline(values, color = "var(--cubi-accent)", w = 84, h = 26) {
  const max = Math.max(...values);
  const min = Math.min(...values);
  const range = max - min || 1;
  const pts = values.map((v, i) => [ (i * w) / (values.length - 1), h - 2 - ((v - min) / range) * (h - 4) ]);
  return `<svg class="chart" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">` +
    `<path d="M${pts.map((p) => p.join(",")).join(" L")}" fill="none" stroke="${color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>` +
    `<circle cx="${pts[pts.length - 1][0]}" cy="${pts[pts.length - 1][1]}" r="2" fill="${color}"/>` +
    "</svg>";
}

export function stackedStatusBar(parts) {
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return `<div style="display:flex;height:6px;border-radius:999px;overflow:hidden;background:var(--cubi-bg-sunken)" role="img" aria-label="${esc(parts.map((p) => `${p.label} ${p.value}`).join(", "))}">` +
    parts.map((p) => `<span style="width:${(p.value / total) * 100}%;background:${p.color}"></span>`).join("") +
    "</div>";
}

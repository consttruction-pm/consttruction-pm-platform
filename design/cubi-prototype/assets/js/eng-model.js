/* ==========================================================================
   CUBI prototype — Engineering hierarchy model
   One deterministic model feeds both the Activity grid and the Gantt chart.
   View state (collapse/group/sort/filter) never mutates project data.
   ========================================================================== */

import { wbsNodes, activities, activityMeta, activityCodeSets } from "./data.js";
import { workingDaysBetween } from "./i18n.js";

export const nodesById = new Map(wbsNodes.map((n) => [n.id, n]));
export const nodeChildren = new Map();
export const activityByNode = new Map();
export const topNodes = [];

/* The indexes are rebuilt after an activity edit, so a new or deleted activity is visible to the
   grid, the Gantt and the roll-ups in the same render. */
export function rebuildModel() {
  nodesById.clear();
  for (const n of wbsNodes) nodesById.set(n.id, n);
  nodeChildren.clear();
  activityByNode.clear();
  topNodes.length = 0;
  for (const n of wbsNodes) {
    if (!nodeChildren.has(n.parent)) nodeChildren.set(n.parent, []);
    nodeChildren.get(n.parent).push(n);
    if (!n.parent) topNodes.push(n);
  }
  for (const a of activities) {
    if (!activityByNode.has(a.node)) activityByNode.set(a.node, []);
    activityByNode.get(a.node).push(a);
  }
  nodeStats.clear();
  for (const n of wbsNodes) {
    const list = allDescActivities(n.id);
    if (!list.length) {
      nodeStats.set(n.id, { start: null, finish: null, baselineFinish: null, cost: 0, pct: 0, count: 0, critical: false, status: "planned", duration: 0 });
      continue;
    }
    const start = list.reduce((m, a) => (a.start < m ? a.start : m), list[0].start);
    const finish = list.reduce((m, a) => (a.finish > m ? a.finish : m), list[0].finish);
    const baselineFinish = list.reduce((m, a) => (a.baselineFinish > m ? a.baselineFinish : m), list[0].baselineFinish);
    const cost = list.reduce((s, a) => s + a.cost, 0);
    const weight = cost || list.reduce((s, a) => s + Math.max(1, a.duration), 0);
    const pct = Math.round(list.reduce((s, a) => s + a.pct * (cost ? a.cost : Math.max(1, a.duration)), 0) / weight);
    const complete = list.every((a) => a.status === "complete");
    const active = list.some((a) => a.status === "active" || a.pct > 0 && a.pct < 100);
    nodeStats.set(n.id, {
      start, finish, baselineFinish, cost, pct,
      count: list.length,
      critical: list.some((a) => a.critical),
      status: complete ? "complete" : active ? "active" : "planned",
      duration: Math.max(0, workingDaysBetween(start, finish) + 1),
    });
  }
  for (const [id, st] of nodeStats) {
    const n = nodesById.get(id);
    if (n) Object.assign(n, { start: st.start, finish: st.finish, pct: st.pct, cost: st.cost, status: st.status });
  }
}

const allDescActivities = (id) => {
  const out = [...(activityByNode.get(id) || [])];
  for (const child of nodeChildren.get(id) || []) out.push(...allDescActivities(child.id));
  return out;
};

/** Roll-up values derived only from leaf activities (dates, cost, weighted %). */
export const nodeStats = new Map();
rebuildModel();

export function nodePath(id) {
  const out = [];
  let cur = nodesById.get(id);
  while (cur) { out.unshift(cur); cur = cur.parent ? nodesById.get(cur.parent) : null; }
  return out;
}

export function subtreeHasMatch(id, matchSet) {
  for (const a of activityByNode.get(id) || []) if (matchSet.has(a.id)) return true;
  for (const child of nodeChildren.get(id) || []) if (subtreeHasMatch(child.id, matchSet)) return true;
  return false;
}

export function subtreeMatchCount(id, matchSet) {
  let n = 0;
  for (const a of activityByNode.get(id) || []) if (matchSet.has(a.id)) n += 1;
  for (const child of nodeChildren.get(id) || []) n += subtreeMatchCount(child.id, matchSet);
  return n;
}

export function metaValue(id, field) {
  const m = activityMeta[id] || {};
  if (field === "discipline" || field === "phase") {
    const set = activityCodeSets.find((s) => s.id === field);
    const val = set?.values.find((v) => v.code === m[field]);
    return { code: m[field] || "—", label: val ? val.name : { en: m[field] || "—", fa: m[field] || "—" } };
  }
  return { code: m[field] || "—", label: { en: m[field] || "—", fa: m[field] || "—" } };
}

export function matchesFilters(state, a) {
  const q = (state.eng.filter || "").trim().toLowerCase();
  if (state.eng.status === "active" && a.status !== "active") return false;
  if (state.eng.status === "complete" && a.status !== "complete") return false;
  if (state.eng.status === "planned" && a.status !== "planned") return false;
  if (state.eng.status === "critical" && !a.critical) return false;
  if (state.eng.criticalOnly && !a.critical) return false;
  if (state.eng.codeFilter && state.eng.codeFilter !== "all" && activityMeta[a.id]?.discipline !== state.eng.codeFilter) return false;
  if (q) {
    const m = activityMeta[a.id] || {};
    const hay = `${a.id} ${a.name.en} ${a.name.fa} ${nodesById.get(a.node)?.code || ""} ${m.discipline || ""} ${m.zone || ""} ${m.package || ""}`.toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}

export function sortActivities(list, sort) {
  const key = sort?.key || "id";
  const dir = sort?.dir === -1 ? -1 : 1;
  const val = (a) => {
    switch (key) {
      case "name": return a.name.en.toLowerCase();
      case "duration": return a.duration;
      case "start": return a.start;
      case "finish": return a.finish;
      case "pct": return a.pct;
      case "float": return a.float;
      case "cost": return a.cost;
      case "code": return activityMeta[a.id]?.discipline || "";
      default: return a.id;
    }
  };
  return [...list].sort((a, b) => {
    const av = val(a); const bv = val(b);
    if (av < bv) return -1 * dir;
    if (av > bv) return 1 * dir;
    return a.id.localeCompare(b.id);
  });
}

export const hasActiveFilter = (state) => Boolean(state.eng.filter.trim() || state.eng.status !== "all" || state.eng.criticalOnly || (state.eng.codeFilter && state.eng.codeFilter !== "all"));

const collapsed = (state, id) => Boolean(state.eng.collapsed?.[id]);

export function buildRows(state) {
  const matched = activities.filter((a) => matchesFilters(state, a));
  const matchSet = new Set(matched.map((a) => a.id));
  const forceOpen = hasActiveFilter(state);
  const levels = state.eng.groupLevels || ["wbs"];

  if (!levels.length || levels[0] === "wbs" || levels[0] === "none") {
    const rows = [];
    const walk = (node, level) => {
      /* A WBS element is project data of its own: an element with no activities yet still belongs in
         the hierarchy (Help p.190-194), so rows are pruned by match only when a filter is active. */
      if (forceOpen && !subtreeHasMatch(node.id, matchSet)) return;
      const acts = sortActivities((activityByNode.get(node.id) || []).filter((a) => matchSet.has(a.id)), state.eng.sort);
      const kids = nodeChildren.get(node.id) || [];
      const isCollapsed = collapsed(state, node.id) && !forceOpen;
      rows.push({
        type: "wbs", node, level,
        stats: nodeStats.get(node.id),
        count: subtreeMatchCount(node.id, matchSet),
        total: nodeStats.get(node.id)?.count || 0,
        collapsed: isCollapsed,
        hasChildren: kids.length > 0 || acts.length > 0,
      });
      if (isCollapsed) return;
      for (const child of kids) walk(child, level + 1);
      for (const a of acts) rows.push({ type: "activity", activity: a, level: level + 1 });
    };
    for (const root of topNodes) walk(root, 0);
    return { rows, matched, matchSet, grouped: false, forceOpen };
  }

  // Grouped view: a flat, sortable list under up to three grouping bands.
  const groupLevels = levels.filter((l) => l && l !== "none").slice(0, 3);
  const list = sortActivities(matched, state.eng.sort);
  const rows = [];
  const groupCollapsed = state.eng.groupCollapsed || {};
  const groupKeyFor = (a, field) => {
    if (field === "critical") return a.critical ? "critical" : "normal";
    if (field === "status") return a.status;
    return activityMeta[a.id]?.[field] || "—";
  };
  const groupLabel = (field, value) => {
    if (field === "critical") return value === "critical" ? { en: "Critical", fa: "بحرانی" } : { en: "Non-critical", fa: "غیربحرانی" };
    if (field === "status") return { en: value[0].toUpperCase() + value.slice(1), fa: value === "complete" ? "تکمیل‌شده" : value === "active" ? "فعال" : "برنامه‌ریزی‌شده" };
    if (field === "discipline") {
      const set = activityCodeSets.find((s) => s.id === "discipline");
      return set?.values.find((v) => v.code === value)?.name || { en: value, fa: value };
    }
    return { en: value, fa: value };
  };
  const walk = (items, depth, prefix) => {
    if (depth >= groupLevels.length) {
      for (const a of items) rows.push({ type: "activity", activity: a, level: groupLevels.length });
      return;
    }
    const field = groupLevels[depth];
    const bands = new Map();
    for (const a of items) {
      const k = groupKeyFor(a, field);
      if (!bands.has(k)) bands.set(k, []);
      bands.get(k).push(a);
    }
    for (const [value, members] of bands) {
      const key = `${prefix}/${field}:${value}`;
      const isCollapsed = Boolean(groupCollapsed[key]);
      rows.push({ type: "group", key, field, value, label: groupLabel(field, value), level: depth, count: members.length, collapsed: isCollapsed });
      if (!isCollapsed) walk(members, depth + 1, key);
    }
  };
  walk(list, 0, "g");
  return { rows, matched, matchSet, grouped: true, forceOpen };
}

export function rowsToActivities(rows) {
  return rows.filter((r) => r.type === "activity").map((r) => r.activity);
}

export function activityLevel(rows, id) {
  const r = rows.find((x) => x.type === "activity" && x.activity.id === id);
  return r ? r.level : 0;
}

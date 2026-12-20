import type { WorkspaceActivityRow, WorkspaceRelationshipRow, WorkspaceRelationshipType } from "./workspace-model.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";
import {
  NETWORK_BOX_PADDING_X,
  NETWORK_BOX_PADDING_Y,
  NETWORK_OPTIONS_DEFAULTS,
  networkBoxFontCss,
  networkBoxSize,
  normalizeNetworkOptions,
  type ActivityNetworkOptions,
  type ActivityNetworkPosition,
  type NetworkBoxFieldId,
} from "./workspace-network-options.js";

/**
 * Presentation-only Activity Network.
 *
 * The network is a projection of the activities and persisted relationships
 * already loaded into the workspace read model. It never calculates schedules,
 * never infers missing logic and never invents nodes or edges. Level assignment
 * is a deterministic longest-path layout over the stored predecessor/successor
 * pairs, so the same revision always renders the same diagram.
 *
 * Help v26 Ch.7 (:18850-18895) adds the layout choices this module now applies:
 * Organization Options, Adjust to Show All Relationships, Always Zoom to Best Fit,
 * Show Progress, vertical/horizontal spacing factors, Network Order Options
 * (Longest on Top / Shortest on Top), user-positioned boxes and Reorganize /
 * Reorganize All. Where Help states an outcome but not an algorithm, the
 * conservative deterministic reading is documented beside the function.
 */

export type ActivityNetworkNode = {
  id: string;
  name: string;
  level: number;
  row: number;
  critical: boolean;
  progressLabel: string;
};

export type ActivityNetworkEdge = {
  relationshipId: string;
  from: string;
  to: string;
  type: WorkspaceRelationshipType;
  lagValue: string;
  lagUnit: string;
  label: string;
};

export type ActivityNetworkModel = {
  nodes: readonly ActivityNetworkNode[];
  edges: readonly ActivityNetworkEdge[];
  levelCount: number;
  rowCount: number;
  cycleDetected: boolean;
  omittedActivities: number;
  omittedRelationships: number;
};

export type ActivityNetworkRenderOptions = {
  /** Activity Network Layout tab values (Help Ch.7 p.22 of 48). */
  options?: unknown;
  /** Boxes the operator positioned; these win over the calculator and Reorganize keeps them. */
  userPositions?: Readonly<Record<string, ActivityNetworkPosition>>;
  /** Auto-Reorganization resolution over the calculator's coordinates (Help Ch.11 p.26). */
  resolvePositions?: (computed: Record<string, ActivityNetworkPosition>) => Record<string, ActivityNetworkPosition>;
};

export type ActivityNetworkLayout = {
  positions: Record<string, ActivityNetworkPosition>;
  width: number;
  height: number;
  rowCount: number;
  levelCount: number;
};

export const MAX_NETWORK_ACTIVITIES = 150;

export const NETWORK_ZOOM_MIN = 0.2;
export const NETWORK_ZOOM_MAX = 2;
export const NETWORK_ZOOM_DEFAULT = 1;

/** View scaling for the diagram; never affects the layout or any stored data. */
export function clampNetworkZoom(value: number): number {
  if (!Number.isFinite(value)) return NETWORK_ZOOM_DEFAULT;
  return Math.min(NETWORK_ZOOM_MAX, Math.max(NETWORK_ZOOM_MIN, Math.round(value * 20) / 20));
}

export function readNetworkZoom(storageKey: string, storage?: Storage): number {
  try {
    const raw = (storage ?? (typeof window === "undefined" ? null : window.localStorage))?.getItem(storageKey);
    const parsed = raw === null || raw === undefined ? Number.NaN : Number.parseFloat(raw);
    return Number.isFinite(parsed) ? clampNetworkZoom(parsed) : NETWORK_ZOOM_DEFAULT;
  } catch {
    return NETWORK_ZOOM_DEFAULT;
  }
}

export function storeNetworkZoom(storageKey: string, value: number, storage?: Storage): number {
  const zoom = clampNetworkZoom(value);
  try {
    (storage ?? (typeof window === "undefined" ? null : window.localStorage))?.setItem(storageKey, String(zoom));
  } catch {
    // Preference storage is optional; the chosen zoom still applies to this render.
  }
  return zoom;
}

const COLUMN_GAP = 96;
const ROW_GAP = 18;
const PADDING = 26;

function cellText(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : "—";
  if (typeof value === "string") return value.trim() === "" ? "—" : value;
  if (typeof value === "boolean") return value ? "1" : "0";
  return String(value);
}

/**
 * Resolves one Activity Box Template field from the loaded activity row (Help Ch.7 :18913-18917
 * lets each field pick an activity field). Only facts the workspace row actually carries are
 * offered; a missing value renders an em dash rather than a fabricated number.
 */
export function activityNetworkFieldValue(
  activity: WorkspaceActivityRow,
  field: NetworkBoxFieldId,
  locale = "en",
): string {
  switch (field) {
    case "id":
      return activity.id;
    case "code":
      return activity.code && activity.code.trim() !== "" ? activity.code : activity.id;
    case "name":
      return activity.name;
    case "progress":
      return `${activity.gantt?.progressPercent ?? 0}%`;
    case "start":
      return activity.gantt?.start ?? cellText(activity.cells?.start);
    case "finish":
      return activity.gantt?.finish ?? cellText(activity.cells?.finish);
    case "duration":
      return cellText(activity.cells?.duration);
    case "total_float":
      return cellText(activity.cells?.["activity.total_float"]);
    case "critical": {
      const critical = activity.gantt?.critical === true;
      return translateWorkspaceUiText(locale, critical ? "Yes" : "No", critical ? "بله" : "خیر");
    }
  }
}

function lagLabel(edge: WorkspaceRelationshipRow): string {
  const numeric = Number(edge.lagValue);
  const amount = Number.isFinite(numeric) && numeric !== 0
    ? `${numeric > 0 ? "+" : ""}${edge.lagValue}${edge.lagUnit === "working-hour" ? "h" : "d"}`
    : "";
  return `${edge.type}${amount}`;
}

export function buildActivityNetwork(
  activities: readonly WorkspaceActivityRow[],
  relationships: readonly WorkspaceRelationshipRow[],
): ActivityNetworkModel {
  const visible = activities.slice(0, MAX_NETWORK_ACTIVITIES);
  const order = new Map(visible.map((activity, index) => [activity.id, index]));
  const known = new Set(order.keys());

  const edges: ActivityNetworkEdge[] = [];
  let omittedRelationships = 0;
  for (const relationship of relationships) {
    if (!known.has(relationship.predecessorId) || !known.has(relationship.successorId)) {
      omittedRelationships += 1;
      continue;
    }
    if (relationship.predecessorId === relationship.successorId) {
      omittedRelationships += 1;
      continue;
    }
    edges.push({
      relationshipId: relationship.id,
      from: relationship.predecessorId,
      to: relationship.successorId,
      type: relationship.type,
      lagValue: relationship.lagValue,
      lagUnit: relationship.lagUnit,
      label: lagLabel(relationship),
    });
  }

  const indegree = new Map<string, number>();
  const outgoing = new Map<string, ActivityNetworkEdge[]>();
  for (const id of known) {
    indegree.set(id, 0);
    outgoing.set(id, []);
  }
  for (const edge of edges) {
    indegree.set(edge.to, (indegree.get(edge.to) ?? 0) + 1);
    outgoing.get(edge.from)?.push(edge);
  }

  const levels = new Map<string, number>();
  for (const id of known) levels.set(id, 0);
  const queue = visible.filter((activity) => (indegree.get(activity.id) ?? 0) === 0).map((activity) => activity.id);
  const processed = new Set<string>();
  while (queue.length) {
    const id = queue.shift();
    if (id === undefined) break;
    if (processed.has(id)) continue;
    processed.add(id);
    for (const edge of outgoing.get(id) ?? []) {
      const candidate = (levels.get(id) ?? 0) + 1;
      if (candidate > (levels.get(edge.to) ?? 0)) levels.set(edge.to, candidate);
      const remaining = (indegree.get(edge.to) ?? 0) - 1;
      indegree.set(edge.to, remaining);
      if (remaining === 0) queue.push(edge.to);
    }
  }

  let cycleDetected = false;
  let maxLevel = 0;
  for (const level of levels.values()) maxLevel = Math.max(maxLevel, level);
  const unprocessed = visible.filter((activity) => !processed.has(activity.id));
  if (unprocessed.length) {
    // A persisted cycle is a data defect, not something to hide. Keep the
    // nodes visible in a terminal column and let the caller show a notice.
    cycleDetected = true;
    maxLevel += 1;
    for (const activity of unprocessed) levels.set(activity.id, maxLevel);
  }

  const rowsByLevel = new Map<number, number>();
  const nodes: ActivityNetworkNode[] = visible.map((activity) => {
    const level = levels.get(activity.id) ?? 0;
    const row = rowsByLevel.get(level) ?? 0;
    rowsByLevel.set(level, row + 1);
    return {
      id: activity.id,
      name: activity.name,
      level,
      row,
      critical: activity.gantt?.critical === true,
      progressLabel: activity.gantt ? `${activity.gantt.progressPercent}%` : "",
    };
  });

  const levelCount = nodes.reduce((count, node) => Math.max(count, node.level + 1), 0);
  const rowCount = nodes.reduce((count, node) => Math.max(count, node.row + 1), 0);

  return {
    nodes,
    edges,
    levelCount,
    rowCount,
    cycleDetected,
    omittedActivities: Math.max(0, activities.length - visible.length),
    omittedRelationships,
  };
}

type LayoutNode = { id: string; level: number; row: number; index: number };

/**
 * Calculates each box's coordinate for the current options.
 *
 * - Network Order Options (:18867-18870): connected groups are stacked by their
 *   longest linked path — descending for Longest on Top, ascending for Shortest on
 *   Top — with the first visible activity breaking ties.
 * - Adjust to Show All Relationships (:18858-18861): boxes inside a level are
 *   ordered by the average vertical position of their predecessors (stable
 *   barycenter) and every row gap grows by half when a relationship skips a level,
 *   the conservative deterministic reading of "reposition the boxes so all lines
 *   are visible".
 * - Organize Along the Top / Organize Centered (:18855-18857): the top mode aligns
 *   the boxes row by row; the centered mode shifts each box toward the average
 *   centre of its predecessors (or successors when it has none yet), resolving
 *   collisions downward by one row gap.
 * - Spacing factors multiply the horizontal and vertical gaps.
 */
export function layoutActivityNetwork(
  model: ActivityNetworkModel,
  rawOptions?: unknown,
  userPositions?: Readonly<Record<string, ActivityNetworkPosition>>,
): ActivityNetworkLayout {
  const options: ActivityNetworkOptions = normalizeNetworkOptions(rawOptions ?? NETWORK_OPTIONS_DEFAULTS);
  const box = networkBoxSize(options.boxTemplate);
  const nodes: LayoutNode[] = model.nodes.map((node, index) => ({
    id: node.id,
    level: node.level,
    row: node.row,
    index,
  }));
  const nodeById = new Map(nodes.map((node) => [node.id, node] as const));

  // Connected groups over the persisted edges; an isolated node is its own group.
  const parent = new Map<string, string>();
  for (const node of nodes) parent.set(node.id, node.id);
  const find = (start: string): string => {
    let root = start;
    while ((parent.get(root) ?? root) !== root) root = parent.get(root) ?? root;
    let cursor = start;
    while (cursor !== root) {
      const next = parent.get(cursor) ?? root;
      parent.set(cursor, root);
      cursor = next;
    }
    return root;
  };
  for (const edge of model.edges) {
    if (!nodeById.has(edge.from) || !nodeById.has(edge.to)) continue;
    const a = find(edge.from);
    const b = find(edge.to);
    if (a !== b) parent.set(b, a);
  }
  const components = new Map<string, LayoutNode[]>();
  for (const node of nodes) {
    const root = find(node.id);
    const list = components.get(root) ?? [];
    list.push(node);
    components.set(root, list);
  }
  const orderedComponents = [...components.values()].map((list) => {
    const minLevel = Math.min(...list.map((node) => node.level));
    const maxLevel = Math.max(...list.map((node) => node.level));
    return { list, path: maxLevel - minLevel + 1, first: Math.min(...list.map((node) => node.index)) };
  });
  orderedComponents.sort((a, b) => {
    if (a.path !== b.path) return options.order === "longest-top" ? b.path - a.path : a.path - b.path;
    return a.first - b.first;
  });
  let rowBase = 0;
  for (const component of orderedComponents) {
    const byLevel = new Map<number, LayoutNode[]>();
    for (const node of component.list) {
      const list = byLevel.get(node.level) ?? [];
      list.push(node);
      byLevel.set(node.level, list);
    }
    let span = 0;
    for (const level of [...byLevel.keys()].sort((a, b) => a - b)) {
      const list = byLevel.get(level) ?? [];
      list.sort((a, b) => a.index - b.index);
      list.forEach((node, row) => { node.row = rowBase + row; });
      span = Math.max(span, list.length);
    }
    rowBase += span;
  }

  const predecessors = new Map<string, string[]>();
  const successors = new Map<string, string[]>();
  for (const node of nodes) {
    predecessors.set(node.id, []);
    successors.set(node.id, []);
  }
  let skipLevelEdge = false;
  for (const edge of model.edges) {
    if (!nodeById.has(edge.from) || !nodeById.has(edge.to)) continue;
    successors.get(edge.from)?.push(edge.to);
    predecessors.get(edge.to)?.push(edge.from);
    const from = nodeById.get(edge.from);
    const to = nodeById.get(edge.to);
    if (from && to && to.level - from.level > 1) skipLevelEdge = true;
  }

  if (options.adjustToShowAllRelationships) {
    const levelList = new Map<number, LayoutNode[]>();
    for (const node of nodes) {
      const list = levelList.get(node.level) ?? [];
      list.push(node);
      levelList.set(node.level, list);
    }
    for (const level of [...levelList.keys()].sort((a, b) => a - b)) {
      const list = levelList.get(level) ?? [];
      const keyOf = (node: LayoutNode): number => {
        const preds = (predecessors.get(node.id) ?? [])
          .map((id) => nodeById.get(id))
          .filter((entry): entry is LayoutNode => entry !== undefined && entry.level < node.level);
        if (!preds.length) return node.row;
        return preds.reduce((sum, entry) => sum + entry.row, 0) / preds.length;
      };
      list.sort((a, b) => keyOf(a) - keyOf(b) || a.row - b.row || a.index - b.index);
      list.forEach((node, row) => { node.row = row; });
    }
  }

  const colGap = COLUMN_GAP * options.horizontalSpacing;
  const rowGap = ROW_GAP * options.verticalSpacing * (options.adjustToShowAllRelationships && skipLevelEdge ? 1.5 : 1);
  const xOf = (level: number): number => PADDING + level * (box.width + colGap);
  const baseYOf = (row: number): number => PADDING + row * (box.height + rowGap);

  const positions: Record<string, ActivityNetworkPosition> = {};
  if (options.organize === "top") {
    for (const node of nodes) {
      positions[node.id] = { x: Math.round(xOf(node.level)), y: Math.round(baseYOf(node.row)) };
    }
  } else {
    const centreById = new Map<string, number>();
    const levelList = new Map<number, LayoutNode[]>();
    for (const node of nodes) {
      const list = levelList.get(node.level) ?? [];
      list.push(node);
      levelList.set(node.level, list);
    }
    for (const level of [...levelList.keys()].sort((a, b) => a - b)) {
      const list = levelList.get(level) ?? [];
      const desired = list.map((node) => {
        const predCentres = (predecessors.get(node.id) ?? [])
          .filter((id) => (nodeById.get(id)?.level ?? level) < level)
          .map((id) => centreById.get(id))
          .filter((value): value is number => typeof value === "number");
        if (predCentres.length) {
          return {
            node,
            centre: predCentres.reduce((sum, value) => sum + value, 0) / predCentres.length,
          };
        }
        const succCentres = (successors.get(node.id) ?? [])
          .map((id) => nodeById.get(id))
          .filter((entry): entry is LayoutNode => entry !== undefined && entry.level > level)
          .map((entry) => baseYOf(entry.row) + box.height / 2);
        if (succCentres.length) {
          return {
            node,
            centre: succCentres.reduce((sum, value) => sum + value, 0) / succCentres.length,
          };
        }
        return { node, centre: baseYOf(node.row) + box.height / 2 };
      });
      desired.sort((a, b) => a.centre - b.centre || a.node.row - b.node.row || a.node.index - b.node.index);
      let previousBottom = Number.NEGATIVE_INFINITY;
      for (const entry of desired) {
        const wanted = entry.centre - box.height / 2;
        const y = Math.max(PADDING, wanted, previousBottom + rowGap);
        const rounded = Math.round(y);
        positions[entry.node.id] = { x: Math.round(xOf(entry.node.level)), y: rounded };
        centreById.set(entry.node.id, rounded + box.height / 2);
        previousBottom = rounded + box.height;
      }
    }
  }

  for (const [id, position] of Object.entries(userPositions ?? {})) {
    if (id in positions) {
      positions[id] = { x: Math.max(0, Math.round(position.x)), y: Math.max(0, Math.round(position.y)) };
    }
  }

  let maxRight = 0;
  let maxBottom = 0;
  for (const position of Object.values(positions)) {
    maxRight = Math.max(maxRight, position.x + box.width);
    maxBottom = Math.max(maxBottom, position.y + box.height);
  }
  const rowCount = nodes.reduce((count, node) => Math.max(count, node.row + 1), 0);
  const colWidth = PADDING * 2 + Math.max(1, model.levelCount) * box.width + Math.max(0, model.levelCount - 1) * colGap;
  const colHeight = PADDING * 2 + Math.max(1, rowCount) * box.height + Math.max(0, rowCount - 1) * rowGap;
  return {
    positions,
    width: Math.round(Math.max(colWidth, maxRight + PADDING)),
    height: Math.round(Math.max(colHeight, maxBottom + PADDING)),
    rowCount,
    levelCount: model.levelCount,
  };
}

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

const escapeAttribute = escapeHtml;

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, Math.max(0, max - 1))}…` : value;
}

function edgePathAt(
  from: ActivityNetworkPosition,
  to: ActivityNetworkPosition,
  box: { width: number; height: number },
): string {
  const sx = from.x + box.width;
  const sy = from.y + box.height / 2;
  const tx = to.x;
  const ty = to.y + box.height / 2;
  if (tx > sx + 12) {
    const middle = sx + (tx - sx) / 2;
    return `M ${sx} ${sy} H ${middle} V ${ty} H ${tx}`;
  }
  // Back edge (cycle) or same column: curve around so it stays visible.
  return `M ${sx} ${sy} C ${sx + 48} ${sy}, ${tx - 48} ${ty}, ${tx} ${ty}`;
}

export function renderActivityNetwork(
  activities: readonly WorkspaceActivityRow[],
  relationships: readonly WorkspaceRelationshipRow[],
  locale: string,
  selectedActivityId: string | null,
  zoom: number = NETWORK_ZOOM_DEFAULT,
  storageKey = "",
  renderOptions?: ActivityNetworkRenderOptions,
): string {
  const model = buildActivityNetwork(activities, relationships);
  const options = normalizeNetworkOptions(renderOptions?.options ?? NETWORK_OPTIONS_DEFAULTS);
  const template = options.boxTemplate;
  const box = networkBoxSize(template);
  const fontCss = networkBoxFontCss(template.fontFamily);
  const activityById = new Map(activities.map((activity) => [activity.id, activity] as const));
  const t = (en: string, fa: string): string => translateWorkspaceUiText(locale, en, fa);

  if (!activities.length) {
    return `<section class="cp-p6-network" data-network-view><div class="cp-empty">${escapeHtml(t(
      "No activities are loaded, so no activity network can be drawn.",
      "فعالیتی بارگذاری نشده است؛ بنابراین شبکهٔ فعالیت قابل ترسیم نیست.",
    ))}</div></section>`;
  }

  const layout = layoutActivityNetwork(model, options, renderOptions?.userPositions);
  const positions = renderOptions?.resolvePositions
    ? renderOptions.resolvePositions({ ...layout.positions })
    : layout.positions;
  let maxRight = 0;
  let maxBottom = 0;
  for (const node of model.nodes) {
    const position = positions[node.id] ?? layout.positions[node.id];
    if (!position) continue;
    maxRight = Math.max(maxRight, position.x + box.width);
    maxBottom = Math.max(maxBottom, position.y + box.height);
  }
  const baseWidth = Math.round(Math.max(layout.width, maxRight + PADDING));
  const baseHeight = Math.round(Math.max(layout.height, maxBottom + PADDING));
  const level = clampNetworkZoom(zoom);
  const width = Math.round(baseWidth * level);
  const height = Math.round(baseHeight * level);
  const nodesById = new Map(model.nodes.map((node) => [node.id, node] as const));
  const userPositions = renderOptions?.userPositions ?? {};

  const edgeMarkup = model.edges
    .filter((edge) => nodesById.has(edge.from) && nodesById.has(edge.to))
    .map((edge) => {
      const from = nodesById.get(edge.from);
      const to = nodesById.get(edge.to);
      if (!from || !to) return "";
      const fromPosition = positions[from.id] ?? layout.positions[from.id] ?? { x: PADDING, y: PADDING };
      const toPosition = positions[to.id] ?? layout.positions[to.id] ?? { x: PADDING, y: PADDING };
      const sx = fromPosition.x + box.width;
      const sy = fromPosition.y + box.height / 2;
      const tx = toPosition.x;
      const ty = toPosition.y + box.height / 2;
      const labelX = tx > sx + 12 ? sx + (tx - sx) / 2 + 4 : Math.max(sx, tx) + 14;
      const labelY = (sy + ty) / 2 - 5;
      const title = `${edge.type} ${edge.from} → ${edge.to}${edge.lagValue === "0" ? "" : ` (${edge.lagValue} ${edge.lagUnit})`}`;
      const path = edgePathAt(fromPosition, toPosition, box);
      return `<g class="cp-network-edge-group${from.critical && to.critical ? " is-critical" : ""}" data-network-relationship-id="${escapeHtml(edge.relationshipId)}" data-link-from="${escapeHtml(edge.from)}" data-link-to="${escapeHtml(edge.to)}" data-link-type="${escapeHtml(edge.type)}" role="button" tabindex="0" aria-label="${escapeHtml(title)}"><title>${escapeHtml(title)}</title><path class="cp-network-edge-hit" data-network-edge-hit="${escapeHtml(edge.relationshipId)}" d="${path}" /><path class="cp-network-edge" d="${path}" marker-end="url(#cp-network-arrowhead)" /><text class="cp-network-edge-label" x="${labelX}" y="${labelY}">${escapeHtml(edge.label)}</text></g>`;
    })
    .join("");

  const progressInTemplate = template.fields.some((entry) => entry.field === "progress");
  const nodeMarkup = model.nodes.map((node) => {
    const position = positions[node.id] ?? layout.positions[node.id] ?? { x: PADDING, y: PADDING };
    const positioned = Object.prototype.hasOwnProperty.call(userPositions, node.id);
    const selected = selectedActivityId === node.id;
    const activity = activityById.get(node.id);
    let fieldCursor = position.y + NETWORK_BOX_PADDING_Y;
    const fields = template.fields.map((entry) => {
      const baseline = fieldCursor + entry.height - 4;
      const capacity = Math.max(4, Math.floor((entry.width - 4) / 7));
      const value = activity ? activityNetworkFieldValue(activity, entry.field, locale) : "—";
      fieldCursor += entry.height;
      const className = entry.field === "id"
        ? "cp-network-node-id"
        : entry.field === "name"
          ? "cp-network-node-name"
          : "cp-network-node-field";
      return `<text class="${className}" data-network-box-field="${entry.field}" x="${position.x + NETWORK_BOX_PADDING_X}" y="${baseline}" style="font-family:${escapeAttribute(fontCss)}">${escapeHtml(truncate(value, capacity))}</text>`;
    }).join("");
    const progress = options.showProgress && node.progressLabel && !progressInTemplate
      ? `<text class="cp-network-node-status" x="${position.x + box.width - 12}" y="${position.y + 22}" text-anchor="end">${escapeHtml(node.progressLabel)}</text>`
      : "";
    const surfaceStyle = template.boxColor ? ` style="fill:${escapeAttribute(template.boxColor)}"` : "";
    return `<g class="cp-network-node${node.critical ? " is-critical" : ""}${selected ? " is-selected" : ""}" data-gantt-activity-id="${escapeHtml(node.id)}" data-network-x="${position.x}" data-network-y="${position.y}"${positioned ? ' data-network-positioned="true"' : ""} role="button" tabindex="0" aria-pressed="${selected ? "true" : "false"}" aria-label="${escapeHtml(`${node.id} — ${node.name}`)}"><title>${escapeHtml(`${node.id} — ${node.name}`)}</title><rect class="cp-network-node-surface" x="${position.x}" y="${position.y}" width="${box.width}" height="${box.height}" rx="8"${surfaceStyle} /><rect class="cp-network-node-accent" x="${position.x}" y="${position.y}" width="4" height="${box.height}" rx="2" />${fields}${progress}</g>`;
  }).join("");

  const notices: string[] = [];
  if (!model.edges.length) {
    notices.push(t(
      "No persisted relationships are loaded; only activity nodes are shown.",
      "هیچ رابطهٔ ذخیره‌شده‌ای بارگذاری نشده است؛ فقط گره‌های فعالیت نمایش داده می‌شوند.",
    ));
  }
  if (model.cycleDetected) {
    notices.push(t(
      "A circular dependency exists in the persisted relationships. The affected activities are grouped in the final column and no schedule was recalculated here.",
      "در روابط ذخیره‌شده وابستگی چرخه‌ای وجود دارد. فعالیت‌های متأثر در ستون پایانی گروه‌بندی شده‌اند و هیچ زمان‌بندی در اینجا بازمحاسبه نشد.",
    ));
  }
  if (model.omittedActivities || model.omittedRelationships) {
    notices.push(t(
      "The diagram is limited to 150 activities; some nodes or relationships are not drawn.",
      "نمودار به ۱۵۰ فعالیت محدود شده است؛ برخی گره‌ها یا روابط ترسیم نشده‌اند.",
    ));
  }

  return `<section class="cp-p6-network" data-network-view data-network-levels="${model.levelCount}" data-network-nodes="${model.nodes.length}" data-network-edges="${model.edges.length}" data-network-base-width="${baseWidth}" data-network-base-height="${baseHeight}" data-network-zoom="${level}" data-network-storage-key="${escapeHtml(storageKey)}" data-network-organize="${options.organize}" data-network-order="${options.order}" data-network-show-progress="${options.showProgress ? "true" : "false"}" data-network-spacing-v="${options.verticalSpacing}" data-network-spacing-h="${options.horizontalSpacing}" data-network-box-template="${template.preset}" data-network-box-width="${box.width}" data-network-box-height="${box.height}">
    <header class="cp-p6-network-head">
      <div>
        <h2>${escapeHtml(t("Activity Network", "شبکهٔ فعالیت‌ها"))}</h2>
        <span>${escapeHtml(t(
          `${model.nodes.length} activities · ${model.edges.length} relationships`,
          `${model.nodes.length} فعالیت · ${model.edges.length} رابطه`,
        ))}</span>
      </div>
      <div class="cp-p6-network-actions">
        <span class="cp-p6-network-zoom-label" data-network-zoom-label>${Math.round(level * 100)}%</span>
        <button type="button" data-network-zoom="in" title="${escapeAttribute(t("Zoom In", "بزرگ‌نمایی"))}" aria-label="${escapeAttribute(t("Zoom In", "بزرگ‌نمایی"))}"${level >= NETWORK_ZOOM_MAX ? " disabled" : ""}>+</button>
        <button type="button" data-network-zoom="out" title="${escapeAttribute(t("Zoom Out", "کوچک‌نمایی"))}" aria-label="${escapeAttribute(t("Zoom Out", "کوچک‌نمایی"))}"${level <= NETWORK_ZOOM_MIN ? " disabled" : ""}>−</button>
        <button type="button" data-network-zoom="fit" title="${escapeAttribute(t("Zoom to Best Fit", "تنظیم برای بهترین جاگیری"))}" aria-label="${escapeAttribute(t("Zoom to Best Fit", "تنظیم برای بهترین جاگیری"))}">${escapeHtml(t("Fit", "جاگیری"))}</button>
        <button type="button" data-network-options-open title="${escapeAttribute(t("Activity Network Options", "گزینه‌های شبکهٔ فعالیت‌ها"))}" aria-label="${escapeAttribute(t("Activity Network Options", "گزینه‌های شبکهٔ فعالیت‌ها"))}">${escapeHtml(t("Options", "گزینه‌ها"))}</button>
      </div>
      <span class="cp-p6-network-note">${escapeHtml(t(
        "Projection of the persisted plan logic. Dates are read from the shared scheduling result and are not recalculated in this view.",
        "نمایشی از منطق ذخیره‌شدهٔ برنامه. تاریخ‌ها از نتیجهٔ زمان‌بندی هستهٔ مشترک خوانده می‌شوند و در این نما بازمحاسبه نمی‌شوند.",
      ))}</span>
    </header>
    ${notices.map((notice) => `<p class="cp-register-notice">${escapeHtml(notice)}</p>`).join("")}
    <div class="cp-network-scroll" dir="ltr"${template.backColor ? ` style="background-color:${escapeAttribute(template.backColor)}"` : ""}>
      <svg class="cp-network-svg" role="img" dir="ltr" aria-label="${escapeHtml(t("Activity Network diagram", "نمودار شبکهٔ فعالیت‌ها"))}" width="${width}" height="${height}" viewBox="0 0 ${baseWidth} ${baseHeight}">
        <defs><marker id="cp-network-arrowhead" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M 0 0 L 8 4 L 0 8 Z" class="cp-network-arrow" /></marker></defs>
        <g class="cp-network-edges">${edgeMarkup}</g>
        <g class="cp-network-nodes">${nodeMarkup}</g>
      </svg>
    </div>
  </section>`;
}

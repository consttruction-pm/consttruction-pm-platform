import type { WorkspaceWbsNode } from "./workspace-model.js";

/**
 * One row of the authoritative WBS hierarchy in display order.
 *
 * `depth` is 1-based so it can be written directly to `aria-level`. Nodes whose
 * parent is missing from the loaded snapshot are promoted to the project root
 * (never dropped) and flagged with `orphan`, so a partial read degrades visibly
 * instead of silently hiding persisted records.
 */
export type WbsHierarchyRow = {
  node: WorkspaceWbsNode;
  depth: number;
  hasChildren: boolean;
  orphan: boolean;
};

function siblingOrder(a: WorkspaceWbsNode, b: WorkspaceWbsNode): number {
  return (
    a.sequenceNumber - b.sequenceNumber ||
    a.localCode.localeCompare(b.localCode) ||
    a.id.localeCompare(b.id)
  );
}

/**
 * Flatten the loaded WBS nodes into project order.
 *
 * The result is the single ordering source for both the table and chart views:
 * siblings sort by sequence number, then local code, then ID; descendants are
 * emitted depth-first immediately after their parent. Cycles and duplicate
 * parent links cannot produce an infinite walk or duplicate rows because every
 * node ID is visited at most once.
 */
export function buildWbsHierarchy(nodes: readonly WorkspaceWbsNode[]): WbsHierarchyRow[] {
  const byId = new Map<string, WorkspaceWbsNode>();
  for (const node of nodes) {
    if (!byId.has(node.id)) byId.set(node.id, node);
  }
  const children = new Map<string, WorkspaceWbsNode[]>();
  const roots: WorkspaceWbsNode[] = [];
  const orphans = new Set<string>();
  for (const node of byId.values()) {
    const parentId = node.parentKind === "wbs" ? node.parentWbsId : null;
    if (!parentId || !byId.has(parentId) || parentId === node.id) {
      roots.push(node);
      if (parentId && parentId !== node.id && !byId.has(parentId)) orphans.add(node.id);
      continue;
    }
    const siblings = children.get(parentId) ?? [];
    siblings.push(node);
    children.set(parentId, siblings);
  }
  roots.sort(siblingOrder);
  for (const siblings of children.values()) siblings.sort(siblingOrder);

  const rows: WbsHierarchyRow[] = [];
  const visited = new Set<string>();
  const walk = (node: WorkspaceWbsNode, depth: number): void => {
    if (visited.has(node.id)) return;
    visited.add(node.id);
    const nested = (children.get(node.id) ?? []).filter((child) => !visited.has(child.id));
    rows.push({
      node,
      depth,
      hasChildren: (children.get(node.id) ?? []).length > 0,
      orphan: orphans.has(node.id),
    });
    for (const child of nested) walk(child, depth + 1);
  };
  for (const root of roots) walk(root, 1);

  // A pure cycle has no root; emit its nodes once at the root level rather than
  // pretending the project has no WBS. The server rejects cycles, so this path
  // only reflects a damaged snapshot.
  for (const node of byId.values()) {
    if (!visited.has(node.id)) {
      walk(node, 1);
    }
  }
  return rows;
}

/**
 * Siblings grouped exactly the way `buildWbsHierarchy` orders them, keyed by the
 * effective parent (the project root is `null`, and a node whose parent is not
 * loaded joins the root instead of disappearing).
 */
function siblingGroups(nodes: readonly WorkspaceWbsNode[]): Map<string | null, WorkspaceWbsNode[]> {
  const byId = new Map<string, WorkspaceWbsNode>();
  for (const node of nodes) {
    if (!byId.has(node.id)) byId.set(node.id, node);
  }
  const groups = new Map<string | null, WorkspaceWbsNode[]>();
  for (const node of byId.values()) {
    const parentLoaded = node.parentKind === "wbs" && !!node.parentWbsId && node.parentWbsId !== node.id && byId.has(node.parentWbsId);
    const key = parentLoaded ? (node.parentWbsId as string) : null;
    const group = groups.get(key) ?? [];
    group.push(node);
    groups.set(key, group);
  }
  for (const group of groups.values()) group.sort(siblingOrder);
  return groups;
}

/**
 * Help v26 "Edit a work breakdown structure element" (printed p.128) moves an
 * element between its siblings with the up/down arrow buttons. The product
 * stores that position in `sequence_number`, so a move is one or two writes of
 * the existing WBS update route and never touches the parent link.
 *
 * The plan swaps the two records' sequence numbers. When the siblings already
 * share a sequence number the display order is decided by code, so a swap would
 * be invisible; the moved element then takes the neighbour's number plus one
 * step in the direction asked for, which always places it past that sibling.
 */
export function wbsMovePlan(
  nodes: readonly WorkspaceWbsNode[],
  wbsId: string,
  direction: "up" | "down",
): Array<Pick<WorkspaceWbsNode, "id" | "localCode" | "name" | "sequenceNumber" | "recordRevision" | "parentKind" | "parentWbsId">> | null {
  const groups = siblingGroups(nodes);
  const node = nodes.find((item) => item.id === wbsId);
  if (!node) return null;
  const parentLoaded = node.parentKind === "wbs" && !!node.parentWbsId && node.parentWbsId !== node.id && nodes.some((item) => item.id === node.parentWbsId);
  const siblings = groups.get(parentLoaded ? (node.parentWbsId as string) : null) ?? [];
  const index = siblings.findIndex((item) => item.id === wbsId);
  const target = direction === "up" ? index - 1 : index + 1;
  if (index < 0 || target < 0 || target >= siblings.length) return null;
  const neighbour = siblings[target] as WorkspaceWbsNode;
  // Equal sequence numbers are ordered by code, so a swap would not move
  // anything; the moved element then steps one past the neighbour instead and
  // only its own record is written.
  const tie = neighbour.sequenceNumber === node.sequenceNumber;
  const moved = {
    ...node,
    sequenceNumber: tie
      ? neighbour.sequenceNumber + (direction === "up" ? -1 : 1)
      : neighbour.sequenceNumber,
  };
  const writes = tie
    ? [moved]
    : [moved, { ...neighbour, sequenceNumber: node.sequenceNumber }];
  return writes.map((item) => ({
    id: item.id,
    localCode: item.localCode,
    name: item.name,
    sequenceNumber: item.sequenceNumber,
    recordRevision: item.recordRevision,
    parentKind: item.parentKind,
    parentWbsId: item.parentWbsId,
  }));
}

/** Which directions a move is possible for, so a button can state why it is off. */
export function wbsMoveAvailability(
  nodes: readonly WorkspaceWbsNode[],
): ReadonlyMap<string, { up: boolean; down: boolean }> {
  const result = new Map<string, { up: boolean; down: boolean }>();
  for (const siblings of siblingGroups(nodes).values()) {
    siblings.forEach((node, index) => {
      result.set(node.id, { up: index > 0, down: index < siblings.length - 1 });
    });
  }
  return result;
}

/** Activity counts per WBS node, keyed by the persisted WBS ID. */export function wbsActivityCounts(
  activities: readonly { wbsId: string }[],
): ReadonlyMap<string, number> {
  const counts = new Map<string, number>();
  for (const activity of activities) {
    counts.set(activity.wbsId, (counts.get(activity.wbsId) ?? 0) + 1);
  }
  return counts;
}

/** The selected node plus every descendant, using the same ordering rules. */
export function wbsSubtreeIds(
  nodes: readonly WorkspaceWbsNode[],
  wbsId: string,
): ReadonlySet<string> {
  const ids = new Set<string>();
  const rows = buildWbsHierarchy(nodes);
  const start = rows.findIndex((row) => row.node.id === wbsId);
  if (start < 0) return ids;
  const depth = rows[start].depth;
  ids.add(wbsId);
  for (let index = start + 1; index < rows.length; index += 1) {
    if (rows[index].depth <= depth) break;
    ids.add(rows[index].node.id);
  }
  return ids;
}

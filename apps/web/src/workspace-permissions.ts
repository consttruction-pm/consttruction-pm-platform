/**
 * Project roles the authenticated session exposes to the Engineering workspace.
 *
 * The browser never grants a capability: these helpers only decide which
 * already-authorized surfaces to show. Every write and administration action
 * is authorized again by the server against the same session roles.
 */
export const PROJECT_ROLE = {
  viewer: "viewer",
  owner: "owner",
  planner: "planner",
  projectAdmin: "project_admin",
  /** Platform owner role issued by the session service, not a project membership. */
  globalAdmin: "global_admin",
} as const;

export type ProjectRole = (typeof PROJECT_ROLE)[keyof typeof PROJECT_ROLE];

/** Roles that may write project data; the server enforces PROJECT_WRITE. */
export const PROJECT_WRITE_ROLES: readonly string[] = [
  PROJECT_ROLE.owner,
  PROJECT_ROLE.planner,
  PROJECT_ROLE.projectAdmin,
  PROJECT_ROLE.globalAdmin,
];

/**
 * Roles that may open project administration.
 *
 * `owner` is emitted only for the authenticated owner of a personal project;
 * `project_admin` is scoped to the current organization-owned project.
 * The unique `global_admin` site owner is the explicit platform-wide exception.
 */
export const PROJECT_ADMIN_ROLES: readonly string[] = [
  PROJECT_ROLE.owner,
  PROJECT_ROLE.projectAdmin,
  PROJECT_ROLE.globalAdmin,
];

export function hasAnyRole(roles: readonly string[], wanted: readonly string[]): boolean {
  return roles.some((role) => wanted.includes(role));
}

export function canWriteProject(roles: readonly string[]): boolean {
  return hasAnyRole(roles, PROJECT_WRITE_ROLES);
}

export function canAdministerProject(roles: readonly string[]): boolean {
  return hasAnyRole(roles, PROJECT_ADMIN_ROLES);
}

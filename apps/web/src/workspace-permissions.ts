/**
 * Project roles the authenticated session exposes to the Engineering workspace.
 *
 * The browser never grants a capability: these helpers only decide which
 * already-authorized surfaces to show. Every write and administration action
 * is authorized again by the server against the same session roles.
 */
export const PROJECT_ROLE = {
  viewer: "viewer",
  planner: "planner",
  projectAdmin: "project_admin",
  /** Platform owner role issued by the session service, not a project membership. */
  globalAdmin: "global_admin",
} as const;

export type ProjectRole = (typeof PROJECT_ROLE)[keyof typeof PROJECT_ROLE];

/**
 * Roles that may write project data; the server enforces PROJECT_WRITE.
 *
 * `global_admin` is not listed here because it is not a project role: the
 * platform owner receives the effective planner/project-administrator pair in
 * every project through `effectiveProjectRoles`, mirroring the server policy.
 */
export const PROJECT_WRITE_ROLES: readonly string[] = [
  PROJECT_ROLE.planner,
  PROJECT_ROLE.projectAdmin,
];

/**
 * Roles that may open project administration.
 *
 * `project_admin` is the project-scoped administrator; `global_admin` is the
 * platform owner the session service issues. Both are server-issued roles, so
 * recognizing the platform owner here does not widen any server permission.
 */
export const PROJECT_ADMIN_ROLES: readonly string[] = [
  PROJECT_ROLE.projectAdmin,
  PROJECT_ROLE.globalAdmin,
];

export function hasAnyRole(roles: readonly string[], wanted: readonly string[]): boolean {
  return roles.some((role) => wanted.includes(role));
}

/**
 * Effective project roles of a session.
 *
 * `global_admin` acts as planner and project administrator in every project of
 * its tenant (see the server's `effective_project_roles`). Ordinary sessions
 * keep exactly the roles the session service issued.
 */
export function effectiveProjectRoles(roles: readonly string[]): readonly string[] {
  return roles.includes(PROJECT_ROLE.globalAdmin)
    ? [...roles, PROJECT_ROLE.planner, PROJECT_ROLE.projectAdmin]
    : roles;
}

export function canWriteProject(roles: readonly string[]): boolean {
  return hasAnyRole(effectiveProjectRoles(roles), PROJECT_WRITE_ROLES);
}

export function canAdministerProject(roles: readonly string[]): boolean {
  return hasAnyRole(effectiveProjectRoles(roles), PROJECT_ADMIN_ROLES);
}

export function isProjectAdmin(roles: readonly string[]): boolean {
  return hasAnyRole(effectiveProjectRoles(roles), [PROJECT_ROLE.projectAdmin]);
}

/**
 * The platform-owner session, named the same way the server names it
 * (`is_platform_owner`, src/construction_pm/application/authorization.py:359-360, over
 * `PLATFORM_OWNER_ROLE` at :351).
 *
 * Only one consumer needs the account itself rather than what it may do: Data Limits
 * ceilings are lifted for this session alone (p6_data_limits.py:413-429), so a surface
 * that predicts a refusal has to know it, and predicting one the server would not
 * produce is a false gate. Recognising the role here grants nothing; every write is
 * still authorized server-side against the same session roles.
 */
export function isPlatformOwner(roles: readonly string[] | null | undefined): boolean {
  return Array.isArray(roles) && roles.includes(PROJECT_ROLE.globalAdmin);
}

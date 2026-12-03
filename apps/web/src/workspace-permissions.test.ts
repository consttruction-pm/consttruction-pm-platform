import assert from "node:assert/strict";
import test from "node:test";
import {
  PROJECT_ADMIN_ROLES,
  PROJECT_ROLE,
  PROJECT_WRITE_ROLES,
  canAdministerProject,
  canWriteProject,
  effectiveProjectRoles,
  hasAnyRole,
  isProjectAdmin,
} from "./workspace-permissions.js";

test("personal owner and project-scoped planner/admin roles can write", () => {
  assert.deepEqual(PROJECT_WRITE_ROLES, ["owner", "planner", "project_admin"]);
  assert.equal(canWriteProject([]), false);
  assert.equal(canWriteProject([PROJECT_ROLE.viewer]), false);
  assert.equal(canWriteProject([PROJECT_ROLE.owner]), true);
  assert.equal(canWriteProject([PROJECT_ROLE.planner]), true);
  assert.equal(canWriteProject([PROJECT_ROLE.projectAdmin]), true);
});

test("the personal project owner administers only the active personal project", () => {
  assert.deepEqual(
    [...effectiveProjectRoles([PROJECT_ROLE.owner])],
    ["owner", "project_admin"],
  );
  assert.equal(canWriteProject([PROJECT_ROLE.owner]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.owner]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.viewer]), false);
});

test("the platform owner writes and administers every project", () => {
  // The server policy grants the owner the effective planner/project
  // administrator pair in every project of its tenant, without a membership.
  assert.deepEqual(
    [...effectiveProjectRoles([PROJECT_ROLE.globalAdmin])].sort(),
    ["global_admin", "planner", "project_admin"],
  );
  assert.equal(canWriteProject([PROJECT_ROLE.globalAdmin]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.globalAdmin]), true);
  assert.equal(isProjectAdmin([PROJECT_ROLE.globalAdmin]), true);
  // Ordinary sessions keep exactly the roles they were issued.
  assert.deepEqual(effectiveProjectRoles([PROJECT_ROLE.viewer]), [PROJECT_ROLE.viewer]);
});

test("administration recognizes the project administrator and the platform owner", () => {
  assert.deepEqual(PROJECT_ADMIN_ROLES, ["owner", "project_admin", "global_admin"]);
  assert.equal(canAdministerProject([]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.planner]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.viewer]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.projectAdmin]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.globalAdmin]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.planner, PROJECT_ROLE.projectAdmin]), true);
});

test("project administrator capabilities are not implied by planner", () => {
  assert.equal(isProjectAdmin([PROJECT_ROLE.planner]), false);
  assert.equal(isProjectAdmin([PROJECT_ROLE.projectAdmin]), true);
  assert.equal(isProjectAdmin([]), false);
});

test("role matching is exact and never accepts a loose substring", () => {
  assert.equal(hasAnyRole(["project_admin_reader"], PROJECT_ADMIN_ROLES), false);
  assert.equal(hasAnyRole(["planners"], PROJECT_WRITE_ROLES), false);
  assert.equal(hasAnyRole([], PROJECT_WRITE_ROLES), false);
});

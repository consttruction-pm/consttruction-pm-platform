import assert from "node:assert/strict";
import test from "node:test";
import {
  PROJECT_ADMIN_ROLES,
  PROJECT_ROLE,
  PROJECT_WRITE_ROLES,
  canAdministerProject,
  canWriteProject,
  hasAnyRole,
} from "./workspace-permissions.js";

test("personal project owner and scoped planner/admin grants may write project data", () => {
  assert.deepEqual(PROJECT_WRITE_ROLES, ["owner", "planner", "project_admin", "global_admin"]);
  assert.equal(canWriteProject([]), false);
  assert.equal(canWriteProject([PROJECT_ROLE.viewer]), false);
  assert.equal(canWriteProject([PROJECT_ROLE.owner]), true);
  assert.equal(canWriteProject([PROJECT_ROLE.planner]), true);
  assert.equal(canWriteProject([PROJECT_ROLE.projectAdmin]), true);
  // The unique platform owner is an explicit exception to project grants.
  assert.equal(canWriteProject([PROJECT_ROLE.globalAdmin]), true);
});

test("only personal owner and project administrator can open project administration", () => {
  assert.deepEqual(PROJECT_ADMIN_ROLES, ["owner", "project_admin", "global_admin"]);
  assert.equal(canAdministerProject([]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.planner]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.viewer]), false);
  assert.equal(canAdministerProject([PROJECT_ROLE.owner]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.projectAdmin]), true);
  assert.equal(canAdministerProject([PROJECT_ROLE.globalAdmin]), true);
});

test("role matching is exact and never accepts a loose substring", () => {
  assert.equal(hasAnyRole(["project_admin_reader"], PROJECT_ADMIN_ROLES), false);
  assert.equal(hasAnyRole(["planners"], PROJECT_WRITE_ROLES), false);
  assert.equal(hasAnyRole([], PROJECT_WRITE_ROLES), false);
});

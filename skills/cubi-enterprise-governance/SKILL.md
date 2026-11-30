---
name: cubi-enterprise-governance
description: Inspect and implement CUBI Enterprise organization, tenant, portfolio, program, project registry, memberships, role assignment, delegated management, approvals, governance, and cross-project reporting. Use for Enterprise workflows and authorization reviews.
---

# CUBI Enterprise Governance

## Separation of authority

- Enterprise and Engineering have independent authorization domains.
- Organization ownership and delegated manager scope are enforced server-side.
- Global administrators may have broader authority only through explicit canonical grants.
- An Enterprise role does not automatically grant local Engineering project-control rights.
- An Engineering planner/admin role does not imply organization-wide Enterprise authority.

## Procedure

1. Resolve the authenticated actor, organization/tenant, workspace, project and scope from trusted server context.
2. Inspect canonical Enterprise services, permission policies and tests; do not infer behavior from UI labels.
3. Map each operation (read, create, update, delete, invite, assign role, approve, export, admin) to an explicit grant.
4. Enforce least privilege and default deny; check delegated scope for every target object.
5. For consequential changes, show exact before/after impact and require explicit approval.
6. Reauthorize immediately before execution; record actor, scope, decision and result in audit.
7. Verify by fresh read-back and negative cross-organization tests.

Do not add Enterprise implementation to the Qoder plugin if the underlying CUBI Enterprise service is absent. Mark it `PLANNED` or `BLOCKED` and preserve Engineering priority.

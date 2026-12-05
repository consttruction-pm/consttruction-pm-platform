# CUBI Architecture Decision — Unified Engineering Roles and Enterprise Reporting-Only

**Decision ID:** CUBI-ARCH-ROLE-001  
**Status:** Accepted — product-owner decision  
**Decision date:** 2026-12-05  
**Authority:** Product owner  
**Supersedes:** Conflicting role, permission, organization-access and Enterprise operational-scope provisions in `CUBI-ARCH-ENV-001` and earlier Enterprise architecture documents. The two-environment product structure remains; this decision changes Enterprise's responsibility and authority boundary.

## 1. Decision

CUBI has one authoritative role and permission model. The roles used in CUBI Enterprise must be the same roles defined and governed by CUBI Engineering. Enterprise must not introduce a separate, parallel, renamed, inherited or conflicting role system.

CUBI Enterprise is a reporting and visibility layer only. Its purpose is to present reports and management views derived from data the signed-in user is already authorized to access through the shared Engineering role/permission model.

## 2. Engineering is the authority

- Engineering is the authoritative source for role definitions, permission semantics and project-level access decisions.
- Role creation, modification, assignment and permission administration are governed by the Engineering role/permission system.
- The same role identity and permission meaning must be used wherever a user enters Enterprise; Enterprise must not map a user's Engineering role to a different Enterprise role with broader or narrower operational authority.
- A user's ownership and administrator authority over their personal Engineering environment and projects must remain intact. Enterprise organization membership, reporting hierarchy or dashboard configuration must not override, reduce, suspend or condition that authority.
- Project-level roles and grants continue to apply at their defined project scope. This decision does not grant users access to projects or records they are not authorized to see.

## 3. Enterprise is reporting-only

Enterprise may provide:
- Project, portfolio and cross-project reports over records the user is authorized to view.
- Management dashboards, KPIs, trends, summaries and visualizations.
- Read-only reporting, filtering, grouping, comparison and export of authorized information.
- Report configuration and presentation preferences that do not alter authoritative Engineering records or permissions.

Enterprise must not act as a separate operational authority. In particular, it must not:
- Define, create, rename, assign or administer a second set of roles or permissions.
- Create an organization-level hierarchy or Enterprise manager role that overrides Engineering access or ownership.
- Approve, reject, mutate, schedule, reassign or otherwise execute Engineering project operations merely by virtue of Enterprise access.
- Bypass Engineering authorization through cached data, report endpoints, exports, integrations or aggregate views.
- Present data that the current user's shared Engineering permissions do not authorize them to access.

## 4. Authorization and reporting contract

- Every Enterprise report, dashboard, query, export and drill-down must enforce the same authenticated identity and Engineering role/permission decisions as the source records.
- Authorization must be enforced server-side, not only by hiding UI elements.
- Aggregations must not leak restricted information through totals, counts, filters, comparisons, metadata or export files.
- Reports must identify their source and, where applicable, the source revision or reporting timestamp.
- Enterprise is read-only with respect to authoritative Engineering data. Any future write-back or operational workflow requires a new explicit product-owner architecture decision; it is not implied by this decision.
- Existing report infrastructure should be reused where appropriate; do not create a shadow authorization service.

## 5. Migration and implementation

1. Inventory all Enterprise role definitions, permission tables, organization-level grants, role mappings, policy checks and UI assumptions.
2. Identify conflicts with Engineering's authoritative model and document each affected component.
3. Reuse the Engineering role/permission model; remove duplicate Enterprise role authority only after dependency analysis and safe migration.
4. Convert Enterprise operational surfaces to reporting-only behavior. Do not silently leave active write paths behind reporting UI.
5. Verify user access parity between Engineering and Enterprise for the same identity, project and record scope.
6. Add tests for owner/admin non-regression, project-role enforcement, denied cross-project access, report aggregation leakage, exports and direct API access.
7. Do not claim completion based on documentation or UI appearance alone; require implementation and test evidence.

## 6. Precedence and preserved boundaries

This decision supersedes any earlier document or implementation assumption that Enterprise owns independent roles, organizational access governance, operational approvals, task execution or project mutations.

The two-environment product entry and separate Engineering/Enterprise presentation may remain. Engineering remains the primary product environment and its release priority is unchanged. Enterprise may remain a distinct reporting experience, but it is not a second authority or a second permission system.

**Governing principle: One Role System — Engineering as the Authority — Enterprise as Reporting Only.**

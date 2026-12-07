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

## 7. The platform owner exception (recorded decision D-59)

`global_admin` is the platform owner's exclusive role. It is a deliberate,
independent exception to the operational role model, not a gap, a deviation or an
architectural flaw, and it is not required to conform to the official Engineering
Help. The owner is exempt from every restriction surface — organizational and
project membership, Enterprise and project grants, feature gates, security
profiles and the normal-role Permission Matrix — and no organizational role,
project role, Enterprise role, grant or middleware may take precedence over that
authority. The role belongs to the owner account alone and is not delegable
through any normal workflow, membership or role-assignment path.

> در معماری CUBI، global_admin نقش انحصاری مالک پلتفرم و یک استثنای آگاهانه از مدل نقش‌های عملیاتی محسوب می‌شود. این نقش ملزم به تطبیق با Help رسمی Engineering نیست و اختیارات کامل مالکیت و مدیریت پلتفرم را حفظ می‌کند. تمام نقش‌های دیگر باید مطابق مدل نقش‌ها و مجوزهای Engineering و Help رسمی پیاده‌سازی شوند. Enterprise مجاز به ایجاد Role Model یا Authorization مستقل نیست و صرفاً نقش گزارش‌دهی و مشاهده دارد. هیچ تغییر معماری یا فنی نباید موجب تضعیف اختیارات global_admin شود.

**Decision ID:** D-59 (CUBI Design/Identity/Experience Decision Register,
`docs/branding/design-system/11-decision-log.md`)  
**Date:** 2026-12-07  
**Status:** APPROVED  
**Authority:** Product owner directive of 2026-12-07, "دستور جامع اصلاح معماری نقش‌ها و
مجوزهای CUBI", which restates and extends §1–§6 of this decision.

Except for that exception, every normal and operational role follows the unified
Engineering model: the official Engineering Help, the Engineering role/permission
model, project ownership rules, the approved Permission Matrix and the tested
workflow. Where Enterprise and Engineering behavior conflict, this decision and the
Engineering model are the reference.

## 8. Implementation record (2026-12-07)

The parallel Enterprise authority that §5 required removing was a role *vocabulary*
plus two registers, consumed at five gates. It is removed; the inventory and its
disposition are:

| Parallel authority found | Where it decided access | Disposition |
| --- | --- | --- |
| `enterprise_admin` / `enterprise_user` / `enterprise_viewer` | `enterprise_workbench_http.py` read/write/admin gates, `enterprise_dashboard_application.py` view/manage/tenant-ceiling gates, `enterprise_task_application.py` entitlement gate, `preview/server.py` `/cubi` document gate, `deployment/production_web.py` document gate | Gates now compare `unified_roles(session.roles)` against `ENGINEERING_READ/WRITE/ADMIN_ROLES` plus `PLATFORM_OWNER_ROLE`. The legacy tokens survive only as synonyms in `application/authorization.py:LEGACY_ENTERPRISE_ROLE_TOKENS`, so an existing session keeps working and gains nothing new. |
| `/api/enterprise/roles`, `/api/enterprise/grants` registers | Workbench kind tables (`_KINDS`, `_ADMIN_KINDS`) and seeded role rows | Removed from the route table, so both answer 404 `ROUTE_NOT_FOUND` for every session, the owner included. Seeded rows are gone. |
| `TEAM_ROLES` (owner/admin/project_manager/approver/field_worker/member/viewer) | `enterprise_organization_access.py` | Demoted to membership *data labels*: they validate a membership row's label and never decide an act. Creating a team requires the Engineering `project_admin` act (plus the entitlement gate); managing a team requires `project_admin` or the owner. |
| Enterprise tier derived from Enterprise roles | `apps/web/src/enterprise/session.ts`, `pages/roles.ts`, `pages/access.ts` | Tier derives from the Engineering role on the session. The access screen is read-only reporting: no create/update/delete control and no role or grant register remains in the client. |
| `global_admin` offered as an assignable role | `global_administration.py` catalogue, `tokens_for`, `update_user`, Global Administration UI | Catalogue marks it `assignable: false`; `tokens_for(["global_admin"])` raises `GLOBAL_ADMIN_NOT_ASSIGNABLE`; `update_user` refuses both granting and demoting it. The client lists only assignable roles and renders the owner row as a locked, disabled checkbox. |
| Preview/hosted demo answered `/api/admin/*` with 403 `GLOBAL_ADMIN_REQUIRED` | `preview/server.py`, `deployment/vercel_preview.py` | Those runtimes mount no administration service, so they never evaluated a role. They now answer 503 `GLOBAL_ADMINISTRATION_NOT_MOUNTED`, which the workbench renders as an unverified environment instead of a false denial of the owner. |

Personal and organizational project access was reviewed, not changed: the owner
bypass runs through `effective_project_roles` and `is_platform_owner`, and normal
roles remain bound by their project membership, as the negative tests show.

Two consequences of the preview change are visible and are now witnessed by
`apps/web/e2e/preview-e2e.mjs`. Because a preview probe can no longer return a
definitive denial, the Global Administration environment is rendered as
*unverified* for every preview persona: visible, retryable, never openable. The
silent removal a 403 produced hid the owner environment behind a capability gap,
so the card stays and carries the honest note; no administration code, role or
grant is reachable from it. Enterprise admission follows the unified model too:
an Engineering planner reads the Enterprise reporting area without a separate
Enterprise grant, while a session with no identity at all is still redirected to
sign-in, so retiring the second role model did not remove the gate.

## 9. Architecture guard tests

`tests/test_role_architecture_guards_v26.py` fails the build if any of these
regress: the Enterprise gate sets equal the Engineering sets plus the owner; legacy
tokens behave as synonyms and never as a second authority; no Enterprise role or
grant register returns to the workbench kind tables; `global_admin` stays
non-assignable and is admitted by every Enterprise gate; no source file outside the
declared synonym/catalogue allowlist decides anything on an `enterprise_*` token;
the preview runtimes never emit an owner denial for administration; and the
Enterprise access screen stays free of write controls.

Each guard was falsified by mutation before it was accepted (an added
`enterprise_specialist` authority, the restored `roles`/`grants` kinds, an
assignable owner row, and a restored preview 403 each turned exactly one guard red).

**Governing principle: One Role System — Engineering as the Authority — Enterprise as Reporting Only.**

# CUBI Universal AI Gateway — internal core

## Purpose

The gateway is an internal CUBI application capability, not a ChatGPT or Qoder
plugin. Host adapters will be added later and must consume the same canonical
capability contracts. Canonical CUBI application services remain authoritative;
the gateway must not duplicate scheduling, project, resource, cost, or workflow
business logic and must never access the database directly.

## Implemented in this slice

- Versioned capability contracts with stable IDs, service binding, permission,
  tenant/project/revision scope, side-effect and approval metadata, typed input
  and output schemas, host compatibility, units, and date semantics.
- A thread-safe in-process registry with duplicate-version rejection.
- Dynamic discovery filtered by enabled state, host support, and a fresh
  server-side authorization check.
- Invocation with a second authorization check, revision precondition, input
  and output validation, idempotency-key requirement for side effects, and
  audit events before and after canonical service execution.
- Fail-closed behavior for missing authorization, invalid contracts, schema
  mismatch, unsupported hosts, and audit failures.

## Security invariants

1. A caller must be authenticated and GatewayPrincipal must be constructed
   from trusted CUBI session/identity data, including the active organization
   context where the operation is organization-scoped. Never populate it from
   model or request-body claims.
2. Discovery is not authorization. Re-check the current permission on every
   invocation; default deny belongs in the production authorizer.
3. Every capability exposed to a user must be authorized within that user's
   active organization context and effective organizational role—not merely
   because the user is authenticated or has a generic/global role label.
   Resolve the user's active membership, organization, role grants, delegated
   authority and organizational hierarchy from trusted CUBI identity/policy
   data. Apply the resulting grants to the requested operation and its exact
   tenant/workspace/project/object scope. A user's role in one organization
   must never confer authority in another; suspended/revoked memberships and
   out-of-scope subordinate branches must fail closed. Where personal
   Engineering workspace permissions are distinct from Enterprise
   organization roles, preserve that boundary rather than conflating them.
4. The organization and effective role context must be server-derived; never
   accept organization IDs, role claims, hierarchy claims or delegated scope
   from model output or request payload as authority. Discovery must expose
   only capabilities currently granted in the selected organization context,
   and invocation must independently re-evaluate membership, role, hierarchy,
   scope and operation permission to prevent stale-discovery privilege use.
5. Tenant, workspace, project, object and revision scope are trusted context,
   never payload overrides.
6. Write and destructive contracts require human approval metadata and a
   caller-supplied idempotency key. Their executor must create/advance the
   existing CUBI approval workflow; it must not directly bypass approval.
7. The gateway is an adapter boundary only. It delegates to canonical
   application services and does not connect to Postgres/Supabase itself.
8. If the operation may have committed but success audit confirmation fails,
   return an uncertain outcome and do not automatically replay it.

## Existing authorization model — verified repository findings

The current repository already provides these authorization sources:

- `identity_users` and persisted sessions supply authenticated user, tenant and base role tokens.
- `enterprise_teams` and `enterprise_team_memberships` represent tenant-owned teams, active/suspended/removed membership, team roles (`owner`, `admin`, `project_manager`, `approver`, `field_worker`, `member`, `viewer`) and explicit `scope_project_ids`.
- The existing project authorization policy maps base roles (`viewer`, `planner`, `project_admin`) to project permissions; the Enterprise team model uses a different set (`owner`, `admin`, `project_manager`, `approver`, `field_worker`, `member`, `viewer`). No authoritative mapping between those role sets was found in the inspected code. Do not silently equate `project_manager` with `planner`, or `admin` with `project_admin`.
- The existing project policy's `global_admin` shortcut is a project-policy behavior and must not be copied as an unrestricted bypass into organization-scoped gateway authorization.
- The current team/membership model inspected here does not expose an explicit parent-team/organization hierarchy or delegated-subtree relation. Do not claim hierarchical delegation is enforced by this model, and do not invent a parallel hierarchy store inside the gateway.

Implementation consequence: the production authorizer must resolve the active tenant and current team membership from the canonical repositories, enforce active team status, active membership, exact project scope and operation permission, and fail closed for absent/ambiguous context. The organization hierarchy/delegation and Enterprise-team-role-to-operation-permission mapping requirements remain canonical domain-model integration gaps: locate and reuse authoritative sources if they exist elsewhere in the platform; otherwise design those extensions in the canonical Enterprise organization domain, with owner review, before relying on hierarchical or role-derived grants. The gateway itself must remain an adapter and must not own organization membership or hierarchy data.

## Explicitly not complete yet

This first code slice is an in-process core with automated unit coverage, not a
production-ready network gateway. The current PR CI run is the authority for
whether that coverage passes; until it completes successfully, do not call this
slice validated. It is not yet mounted in ProductionRuntime. A PostgreSQL capability catalogue,
write-invocation idempotency journal, and append-only audit store plus migration
24 are implemented in this branch. The in-process gateway now requires that
journal for every write, atomically claims/replays the idempotency result around
the registered canonical executor, and records organization/project-scoped
audit events. This is still not composed into the live production request path. HTTP/MCP transport, authorization adapter wired to production
identity, end-to-end read-back/reconciliation, and deployment/Preview evidence
remain outstanding. No external
assistant plugin or provider-specific package is part of this slice.

## Required next implementation slices

1. Compose the new migration-24 PostgreSQL capability catalogue, invocation
   idempotency journal and audit store into the gateway runtime. Ensure the
   idempotency claim and AIActionRuntime proposal creation share one transaction;
   verify replay and read-back with a fresh connection.
2. Implement a production authorizer backed by CUBI identity, organization
   membership, organizational role/hierarchy/delegation and project policy;
   resolve active organization context server-side, apply effective grants to
   exact tenant/workspace/project/revision/permission scope, and re-check all
   of it on every call. Do not invent a parallel role model or let a role in
   one organization leak into another. Preserve separate personal Engineering
   workspace authority where it is not governed by Enterprise membership.
3. Add an adapter over existing AIActionRuntime so write capabilities create
   proposals and only execute through its approval, revision, idempotency,
   persistence and audit lifecycle. Reads must bind to existing read APIs.
4. Mount an authenticated internal gateway route in production composition;
   derive principal from the session and authorize project scope before
   discovery or invocation. Add bounded request sizes, correlation IDs,
   no-store responses, and safe error envelopes.
5. Add end-to-end tests against the actual production composition and a real
   test database, including positive and negative authorization, tenant and
   project isolation, revision conflict, approval, duplicate request replay,
   audit persistence/read-back, and service side-effect verification.
6. Add the CI capability-onboarding gate only after the registry and gateway
   path are available to feature tests. A static manifest or mock executor
   must never satisfy the gate.

## Delivery order

This internal core can be developed on its own branch while Engineering
acceptance remains the product priority. It does not authorize external plugin
work, paid infrastructure, a second assistant orchestrator, or direct database
access from adapters.

## Core validation hardening added in the current branch

- Capability contracts validate at construction and registration, so invalid
  write approval metadata or unsafe service bindings cannot exist transiently.
- Nested object/array schemas are recursively checked before registration and
  recursively enforced against request/response values.
- Invalid host identifiers and non-finite JSON numbers are rejected before
  capability execution.
- These checks remain unit-level only; they do not substitute for the pending
  durable-store, production-authorizer, approval-adapter, or end-to-end gates.


## Durable persistence slice added on this branch

- New `PostgresAIGatewayStore` persists immutable versioned capability
  contracts, enable/disable state, scoped write-invocation idempotency claims,
  successful proposal-result replay and append-only audit events. The idempotency
  namespace includes organization, workspace, project, object and revision scope
  so the same key cannot replay a result across contexts.
- Migration version 24 creates the three gateway tables and applies the same
  restrictive direct-API/RLS hardening used by later production tables.
- `PostgresCapabilityRegistry` connects durable contracts to exact code-owned
  service handlers. A persisted contract with no registered canonical handler
  is hidden from discovery and cannot be invoked.
- The store is dependency-injected and uses the caller-owned connection; it
  does not open connections or access Supabase directly.
- A PostgreSQL integration test covers registry read-back, idempotency replay,
  mismatched-payload rejection, cross-organization idempotency isolation, audit
  read-back and disablement.
- This is not yet a production runtime integration. The claim/result operations
  must be composed atomically with the canonical AIActionRuntime proposal path
  before any write capability is exposed.


## Gateway invocation journal and audit scope

- Every write/destructive invocation now fails closed unless a durable
  `GatewayInvocationJournal` is supplied. The gateway claims the idempotency
  key before calling the canonical executor, returns a verified stored result
  for a completed replay, and persists the validated result after execution.
- The journal must share the caller-owned transaction with canonical proposal
  creation. If execution or audit fails, the request owner must roll back; a
  committed `started` claim is treated as in-progress and is never executed
  again automatically.
- Audit rows persist tenant, active organization, workspace, project, object,
  revision, subject and capability context. Read-back requires exact tenant,
  organization, subject and capability, with an optional exact project filter.
- Capability contract JSON is immutable per (capability_id, version); the
  publication enabled/disabled state is stored separately and can be changed
  without rewriting the versioned contract.


## Declared scope enforcement

- Capability scope is a canonical ordered path made from `tenant`,
  `organization`, `workspace`, `project`, `object` and `revision`.
- Discovery hides a capability when any scope component declared by its
  contract is absent from the trusted server-derived principal.
- Invocation rejects the same missing context with
  `GATEWAY_REQUIRED_SCOPE_MISSING` before authorization or executor dispatch.
  In particular, an Enterprise capability declaring `organization` cannot be
  discovered or invoked without an active organization identifier resolved by
  the authenticated application layer.
- This is a scope-presence guard, not a substitute for authorization: the
  authorizer must still verify active membership, effective role, delegation
  and exact project/object grants on every call.


## Organization membership and role authorizer boundary

- `OrganizationScopedGatewayAuthorizer` is implemented as a reusable
  fail-closed adapter. For organization-scoped contracts it resolves the
  membership from an injected canonical Enterprise resolver, verifies exact
  tenant/organization/subject, active organization and membership status,
  checks explicit project inclusion, and asks an injected role policy for the
  exact contract permission.
- It does not trust `GatewayPrincipal.roles` or model/request role claims for
  Enterprise authorization. A `global_admin` claim alone cannot bypass
  missing membership, inactive membership, organization mismatch or project
  scope.
- Personal Engineering contracts delegate to a separate injected personal
  authorizer; Enterprise membership does not alter personal Engineering
  authority.
- The adapter intentionally does not invent the current missing Enterprise
  role-to-operation map or hierarchical delegation model. Production composition
  remains blocked until those are supplied by the canonical Enterprise domain
  and tested against its authoritative source.


## Explicit context and entitlement boundary

- `GatewayPrincipal.active_context` is explicit (`personal` or `organization`). A personal context cannot carry an organization ID; an organization context must carry one. There is no implicit fallback between them.
- `EntitlementScopedGatewayAuthorizer` composes a server-resolved plan/feature grant with the context-specific authorizer. It binds the grant to the authenticated subject, tenant and active context, and only allows capability IDs explicitly granted by the canonical entitlement resolver.
- The entitlement resolver is an injected boundary, not a local billing implementation. It must use authoritative subscription/entitlement services; request/model role claims are not a source of plan or capability grants.
- This slice does not implement quota reservation or the Free 100-activity limit. Those must be enforced by the canonical application write services and API/UI paths, in the same authoritative transaction; the gateway must not introduce a parallel counter or trust a preflight-only quota check.
- Production composition remains blocked until the canonical entitlement resolver, personal/org context resolver, quota enforcement and delegated organization authority are available and verified.

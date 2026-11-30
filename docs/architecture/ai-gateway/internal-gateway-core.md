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
   from trusted CUBI session/identity data. Never populate it from model or
   request-body claims.
2. Discovery is not authorization. Re-check the current permission on every
   invocation; default deny belongs in the production authorizer.
3. Tenant, workspace, project, object and revision scope are trusted context,
   never payload overrides.
4. Write and destructive contracts require human approval metadata and a
   caller-supplied idempotency key. Their executor must create/advance the
   existing CUBI approval workflow; it must not directly bypass approval.
5. The gateway is an adapter boundary only. It delegates to canonical
   application services and does not connect to Postgres/Supabase itself.
6. If the operation may have committed but success audit confirmation fails,
   return an uncertain outcome and do not automatically replay it.

## Explicitly not complete yet

This first code slice is a tested in-process core, not a production-ready
network gateway. It is not yet mounted in ProductionRuntime, and it does not
yet include a durable registry, durable gateway-level idempotency, HTTP/MCP
transport, authorization adapter wired to production identity, audit
read-back/reconciliation, or deployment/Preview evidence. No external
assistant plugin or provider-specific package is part of this slice.

## Required next implementation slices

1. Design and add a versioned Postgres migration for durable capability
   publication and gateway invocation/idempotency records, following the
   existing migration registry and transaction ownership.
2. Implement a production authorizer backed by CUBI identity/project policy;
   use exact tenant/workspace/project/revision/permission grants and re-check
   on every call. Do not invent a parallel role model.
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
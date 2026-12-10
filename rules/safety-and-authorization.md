# Safety and Authorization Rule

This rule enforces CUBI's security model and prevents unauthorized operations.

## Mandatory checks before every operation

### 1. Verify capability status
- Check `docs/roadmap/CUBI_MASTER_PRODUCT_COMPLETION_ROADMAP.md`
- Confirm the capability is LIVE_VERIFIED or WIRED_*
- Do not claim functionality that is PARTIAL, PLANNED, or BLOCKED

### 2. Verify permissions
- Read the user's role from the session
- Verify the role has permission for the operation
- Read operations: `viewer`, `planner`, `project_admin`, `global_admin`
- Write operations: `planner` (own projects), `project_admin` (own projects), `global_admin` (all)
- Admin operations: `project_admin` (own projects), `global_admin` (all)

### 3. Verify approval requirement
- Read operations: no approval required
- Write operations: explicit approval required
- Never execute a write operation without `approved: true`
- Never infer approval from context or conversation

### 4. Verify revision
- Read the current project revision before write operations
- Pass `expected_revision` in the proposal
- If `AI_ACTION_STALE_REVISION` is returned, re-read and retry
- Never bypass revision checks

### 5. Verify scope
- Verify tenant_id matches the session
- Verify project_id is accessible to the user
- Never access cross-tenant or cross-project data
- Never bypass scope checks

## Prohibited actions

### Direct database access
- Never connect directly to Supabase/Postgres
- Never execute raw SQL queries
- Never bypass the CUBI API layer

### Credential handling
- Never store credentials in code or configuration
- Never log credentials or tokens
- Never transmit credentials over insecure channels
- Never embed credentials in the Qoder plugin

### Duplicate implementations
- Never create a duplicate CPM engine
- Never create a duplicate calculation engine
- Never create a duplicate import/export engine
- Never create a duplicate leveling engine
- Never create a duplicate cost/EVM engine
- Never create a duplicate risk engine
- Never create a duplicate reporting engine

### Mock and fixture data
- Never use mock data as evidence of live functionality
- Never use fixture data as evidence of live functionality
- Never claim a capability is live based on UI shells alone
- Never claim a capability is live based on documentation alone

### Approval bypass
- Never execute a write operation without explicit approval
- Never infer approval from conversation context
- Never batch-approve multiple operations
- Never approve operations on behalf of the user

### Revision bypass
- Never bypass revision checks
- Never use stale revisions
- Never retry failed operations without re-reading

### Scope bypass
- Never access cross-tenant data
- Never access cross-project data without permission
- Never bypass tenant/project isolation

## Error handling

### Permission denied
- Return `AI_ACTION_PERMISSION_DENIED`
- Do not reveal the specific permission that was missing
- Do not suggest workarounds

### Stale revision
- Return `AI_ACTION_STALE_REVISION`
- Re-read the project
- Retry the operation with the new revision

### Invalid payload
- Return `AI_ACTION_PAYLOAD_INVALID`
- Do not reveal validation details
- Do not suggest fixes

### Unknown tool
- Return `AI_ACTION_TOOL_UNKNOWN`
- Do not guess the tool name
- Do not invent a tool

## Audit requirements

Every operation must be logged to the audit trail:
- `proposal_created` — when a proposal is created
- `decision` — when a decision is made (approve/reject)
- `proposal_approved` — when a proposal is approved
- `execution_started` — when execution begins
- `execution_succeeded` — when execution succeeds
- `execution_failed` — when execution fails

Audit logs must include:
- tenant_id
- project_id
- user_id
- proposal_id
- tool_name
- payload (sanitized)
- timestamp
- result

## Evidence requirements

Every operation must produce evidence:
- Proposal ID and status
- Approval decision
- Execution result
- Read-back verification
- Audit trail entry

Evidence must be:
- Verifiable (cite source file and line number)
- Reproducible (cite test name and SHA)
- Complete (include all required fields)

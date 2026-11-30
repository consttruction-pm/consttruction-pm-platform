---
name: cubi-safe-change-execution
description: Prepare, review, approve, execute, and audit consequential CUBI project or Enterprise changes safely. Use for proposals, approvals, imports, schedule changes, role changes, project updates, and any write operation.
---

# CUBI Safe Change Execution

## Mandatory lifecycle

`request → authoritative read → typed proposal → impact analysis → exact diff → scoped permission check → explicit approval bound to proposal version + base revision → fresh authorization/revision check → canonical service execution → idempotency/transaction → fresh read-back → durable audit`

## Stop conditions

Stop without mutation if:
- canonical service or typed contract is missing;
- actor identity or target scope is ambiguous;
- grant is missing, revoked or not revalidated;
- source revision is stale;
- approval does not bind to the exact proposal version;
- transaction/idempotency guarantees are absent for a consequential operation;
- fresh read-back or audit cannot be verified.

Never treat the user's broad request, an assistant suggestion, or a previous approval as blanket consent for a materially different proposal. Bulk, destructive, financial, membership and administrator operations require separate explicit confirmation.

## Output

Separate proposal, decision, execution and verification. State whether data changed. Include exact revision, actor scope, service, idempotency key (redacted if sensitive), audit reference and fresh-read evidence when available.

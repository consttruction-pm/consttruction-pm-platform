"""Server-side AI usage ledger (mission 83419, closes 63844 gap G1).

One immutable row per provider turn: the raw token counts the provider
reported, the routing provenance (provider, model, failover) and the acting
identity. This is the durable fact layer a future billing engine reads — it
is NOT a billing engine:

* Model tokens and internal CUBI credit units are deliberately separate
  columns. The ``internal_credit_units`` column carries a CHECK that forces
  it NULL: no code may silently start pricing consumption. The owner decides
  tariffs (63844 G6) and only a NEW migration can lift the constraint.
* Reserve/settle/refund lifecycles (G2) will live in their own table keyed
  by this ledger's ``turn_id`` — an idempotency anchor that replay-safe
  billing needs; this store never mutates rows.
* Nothing about the conversation is stored: no prompt, no answer, no tool
  payload, no credential. Identity values here are opaque ids, exactly the
  columns the ``ai_gateway_*`` family already persists.

Conventions mirror ``ai_gateway_persistence.PostgresAIGatewayStore``:
CREATE TABLE IF NOT EXISTS DDL in ``initialize()``, a single migration step
(76 "ai-usage-ledger") runs it plus the post-step-16 Revoke/RLS hardening,
and an append-only trigger refuses UPDATE/DELETE like the gateway audit log.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Protocol, Tuple

LEDGER_CONTRACT_VERSION = "ai-usage-ledger.v1"

# The five token fields a provider reports; the ledger stores them as raw
# provenance. Any future cost maths multiplies THESE by owner-set factors —
# it never rewrites them.
TOKEN_FIELDS = (
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "reasoning_tokens",
    "cached_tokens",
)

_TURN_OUTCOMES = ("answer", "truncated", "failed", "unavailable", "cancelled")


@dataclass(frozen=True)
class UsageLedgerRow:
    turn_id: str
    tenant_id: str
    subject_id: str
    provider_id: str
    model_id: str
    outcome: str
    project_id: str = ""
    switched_from: str = ""
    steps: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0
    happened_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.turn_id:
            raise ValueError("AI_USAGE_LEDGER_TURN_ID_REQUIRED")
        if not self.tenant_id or not self.subject_id:
            raise ValueError("AI_USAGE_LEDGER_IDENTITY_REQUIRED")
        if self.outcome not in _TURN_OUTCOMES:
            raise ValueError("AI_USAGE_LEDGER_OUTCOME_UNKNOWN")
        for name in TOKEN_FIELDS:
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise ValueError(f"AI_USAGE_LEDGER_TOKENS_INVALID:{name}")

    def token_dict(self) -> Dict[str, int]:
        return {name: getattr(self, name) for name in TOKEN_FIELDS}

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": LEDGER_CONTRACT_VERSION,
            "turn_id": self.turn_id,
            "tenant_id": self.tenant_id,
            "project_id": self.project_id,
            "subject_id": self.subject_id,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "switched_from": self.switched_from,
            "outcome": self.outcome,
            "steps": self.steps,
            **self.token_dict(),
            # The credit-unit seam exists but is policy-locked until the owner
            # sets tariffs (63844 G6): always None in every read surface.
            "internal_credit_units": None,
            "happened_at": self.happened_at.isoformat() if self.happened_at else None,
        }


class UsageLedger(Protocol):
    """Insert-only store keyed by turn_id; a repeated record is a replay, not
    a second charge — the duplicate-billing guard (63844 G1)."""

    def record(self, row: UsageLedgerRow) -> str:  # -> "inserted" | "replayed"
        ...

    def rows_for(self, tenant_id: str, *, subject_id: str = "", limit: int = 100) -> Tuple[UsageLedgerRow, ...]:
        ...

    def totals(self, tenant_id: str) -> Dict[str, int]:
        ...


class InMemoryUsageLedger:
    """Dev/preview sink and the offline-test twin of the Postgres store."""

    def __init__(self) -> None:
        self._rows: List[UsageLedgerRow] = []
        self._index: Dict[str, int] = {}

    def record(self, row: UsageLedgerRow) -> str:
        if row.turn_id in self._index:
            return "replayed"
        self._index[row.turn_id] = len(self._rows)
        self._rows.append(row if row.happened_at else _stamp(row))
        return "inserted"

    def rows_for(self, tenant_id: str, *, subject_id: str = "", limit: int = 100) -> Tuple[UsageLedgerRow, ...]:
        rows = [
            r for r in self._rows
            if r.tenant_id == tenant_id and (not subject_id or r.subject_id == subject_id)
        ]
        return tuple(rows[-max(1, int(limit)):])

    def totals(self, tenant_id: str) -> Dict[str, int]:
        out = {name: 0 for name in TOKEN_FIELDS}
        for row in self._rows:
            if row.tenant_id == tenant_id:
                for name in TOKEN_FIELDS:
                    out[name] += getattr(row, name)
        return out


def _stamp(row: UsageLedgerRow) -> UsageLedgerRow:
    from dataclasses import replace

    return replace(row, happened_at=datetime.now(timezone.utc))


class PostgresUsageLedger:
    """Durable append-only ledger on the canonical connection wrapper
    (``connection.execute(sql, params)`` — same contract the gateway store
    uses)."""

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_usage_ledger (
                turn_id TEXT PRIMARY KEY,
                happened_at TIMESTAMPTZ NOT NULL,
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL DEFAULT '',
                subject_id TEXT NOT NULL,
                provider_id TEXT NOT NULL,
                model_id TEXT NOT NULL,
                switched_from TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL CHECK (outcome IN ('answer','truncated','failed','unavailable','cancelled')),
                steps INTEGER NOT NULL DEFAULT 0,
                prompt_tokens BIGINT NOT NULL DEFAULT 0,
                completion_tokens BIGINT NOT NULL DEFAULT 0,
                total_tokens BIGINT NOT NULL DEFAULT 0,
                reasoning_tokens BIGINT NOT NULL DEFAULT 0,
                cached_tokens BIGINT NOT NULL DEFAULT 0,
                internal_credit_units NUMERIC(18,6) CHECK (internal_credit_units IS NULL)
            )
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_usage_ledger_tenant_idx
            ON ai_usage_ledger (tenant_id, subject_id, happened_at DESC)
            """
        )
        self.connection.execute(
            """
            CREATE OR REPLACE FUNCTION cubi_ai_usage_ledger_immutable()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'AI_USAGE_LEDGER_APPEND_ONLY';
            END;
            $$
            """
        )
        self.connection.execute(
            "DROP TRIGGER IF EXISTS ai_usage_ledger_immutable ON ai_usage_ledger"
        )
        self.connection.execute(
            """
            CREATE TRIGGER ai_usage_ledger_immutable
            BEFORE UPDATE OR DELETE ON ai_usage_ledger
            FOR EACH ROW EXECUTE FUNCTION cubi_ai_usage_ledger_immutable()
            """
        )

    def record(self, row: UsageLedgerRow) -> str:
        when = row.happened_at or datetime.now(timezone.utc)
        if when.tzinfo is None or when.utcoffset() is None:
            raise ValueError("AI_USAGE_LEDGER_TIMESTAMP_MUST_BE_AWARE")
        seen = self.connection.execute(
            "SELECT 1 FROM ai_usage_ledger WHERE turn_id=%s", (row.turn_id,)
        ).fetchone()
        if seen is not None:
            # The durable fact already exists; a retry can never double-count.
            return "replayed"
        self.connection.execute(
            """
            INSERT INTO ai_usage_ledger
                (turn_id, happened_at, tenant_id, project_id, subject_id, provider_id,
                 model_id, switched_from, outcome, steps, prompt_tokens, completion_tokens,
                 total_tokens, reasoning_tokens, cached_tokens)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (turn_id) DO NOTHING
            """,
            (
                row.turn_id, when, row.tenant_id, row.project_id, row.subject_id,
                row.provider_id, row.model_id, row.switched_from, row.outcome, row.steps,
                row.prompt_tokens, row.completion_tokens, row.total_tokens,
                row.reasoning_tokens, row.cached_tokens,
            ),
        )
        readback = self.connection.execute(
            "SELECT 1 FROM ai_usage_ledger WHERE turn_id=%s", (row.turn_id,)
        ).fetchone()
        if readback is None:
            raise ValueError("AI_USAGE_LEDGER_RECORD_READBACK_FAILED")
        # Concurrent twins race into the PK: only one row exists either way.
        return "inserted" if seen is None and readback is not None else "replayed"

    def rows_for(self, tenant_id: str, *, subject_id: str = "", limit: int = 100) -> Tuple[UsageLedgerRow, ...]:
        sql = """
            SELECT turn_id, happened_at, tenant_id, project_id, subject_id, provider_id,
                   model_id, switched_from, outcome, steps, prompt_tokens, completion_tokens,
                   total_tokens, reasoning_tokens, cached_tokens
              FROM ai_usage_ledger
             WHERE tenant_id=%s
        """
        params: List[object] = [tenant_id]
        if subject_id:
            sql += " AND subject_id=%s"
            params.append(subject_id)
        sql += " ORDER BY happened_at DESC LIMIT %s"
        params.append(max(1, int(limit)))
        rows = self.connection.execute(sql, tuple(params)).fetchall()
        out: List[UsageLedgerRow] = []
        for r in rows:
            out.append(
                UsageLedgerRow(
                    turn_id=r[0], happened_at=r[1], tenant_id=r[2], project_id=r[3],
                    subject_id=r[4], provider_id=r[5], model_id=r[6], switched_from=r[7],
                    outcome=r[8], steps=int(r[9]), prompt_tokens=int(r[10]),
                    completion_tokens=int(r[11]), total_tokens=int(r[12]),
                    reasoning_tokens=int(r[13]), cached_tokens=int(r[14]),
                )
            )
        return tuple(out)

    def totals(self, tenant_id: str) -> Dict[str, int]:
        row = self.connection.execute(
            """
            SELECT COALESCE(SUM(prompt_tokens),0), COALESCE(SUM(completion_tokens),0),
                   COALESCE(SUM(total_tokens),0), COALESCE(SUM(reasoning_tokens),0),
                   COALESCE(SUM(cached_tokens),0)
              FROM ai_usage_ledger WHERE tenant_id=%s
            """,
            (tenant_id,),
        ).fetchone()
        return {name: int(value) for name, value in zip(TOKEN_FIELDS, row or (0,) * len(TOKEN_FIELDS))}

"""Service behind the Leveling Log register (SCH-005).

Two roles, deliberately different:

* :meth:`LevelingLogService.record_run` is the **only** way a row appears. It is called
  from the schedule evaluation seam with the objects the leveling engine produced, so a
  log cannot be typed into existence by a client. It is idempotent per run and returns
  ``created`` so callers (and tests) can tell a first record from a replay.
* the read methods (:meth:`list_logs`, :meth:`open_log`, :meth:`export_log`) are what the
  Leveling Log window uses, and they never mutate.

The refusal of writes over HTTP lives here rather than only in the router, because
immutability is a property of the *register*, not of one transport:
:meth:`refuse_mutation` answers ``LEVELING_LOG_IMMUTABLE`` for any attempt to change or
destroy a recorded run, which is what makes "the log says what the run did" a statement
that can be checked later.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Mapping, Protocol, Sequence

from .leveling_log import (
    DEFERRED_REASONS,
    FEASIBILITY_VERDICTS,
    LEVELING_LOG_CONTRACT,
    MOVE_DIRECTIONS,
    PRIORITY_SORT_ORDERS,
    LevelingLog,
    LevelingLogError,
    LevelingRunFacts,
    RunIdentity,
    leveling_log_from_run,
)
from .leveling_log_persistence import DEFAULT_LIST_LIMIT, LIST_LIMIT_MAX, LevelingLogStore

LOG_ID_PREFIX = "ll-"
LOG_ID_HEX = 16

EXCHANGE_FORMAT = "cubi-leveling-log.v1"


class AuditRecorder(Protocol):
    def record(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None = None,
        detail: dict[str, object] | None = None,
    ) -> None: ...


def log_id_for(*, tenant_id: str, project_id: str, calculation_run_identity: str) -> str:
    """The row's identity is derived from the run, so a replay cannot fork it."""

    seed = "\x1f".join((tenant_id, project_id, calculation_run_identity))
    return LOG_ID_PREFIX + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:LOG_ID_HEX]


class LevelingLogService:
    """Record, read and export one project's leveling history."""

    def __init__(
        self,
        *,
        store: LevelingLogStore,
        clock: Any | None = None,
        audit_recorder: AuditRecorder | None = None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._audit_recorder = audit_recorder

    # -- the write seam ---------------------------------------------------
    def record_run(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        run: RunIdentity,
        leveling_input: Any,
        forward_shifts: Sequence[Any] = (),
        backward_shifts: Sequence[Any] = (),
        conflicts_before: Sequence[Any] = (),
        residual_over_allocations: Sequence[Any] = (),
        resource_dependent_placement: Any = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        """Build the log for one leveling run and record it."""

        if not tenant_id or not project_id or not actor_user_id:
            raise LevelingLogError("LEVELING_LOG_SCOPE_REQUIRED", project_id or tenant_id, status=403)
        log = leveling_log_from_run(
            log_id=log_id_for(
                tenant_id=tenant_id,
                project_id=project_id,
                calculation_run_identity=run.calculation_run_identity,
            ),
            run=run,
            leveling_input=leveling_input,
            forward_shifts=forward_shifts,
            backward_shifts=backward_shifts,
            conflicts_before=conflicts_before,
            residual_over_allocations=residual_over_allocations,
            resource_dependent_placement=resource_dependent_placement,
            logged_at=self._now().isoformat(),
            note=note,
        )
        stored, created = self._store.insert(
            log,
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
            now=self._now(),
        )
        if created:
            self._record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action="leveling_log.recorded",
                entity_id=stored.log_id,
                detail={
                    "verdict": stored.feasibility.verdict,
                    "conflict_count": stored.feasibility.conflict_count,
                    "moved_activity_count": stored.feasibility.moved_activity_count,
                    "deferred_activity_count": stored.feasibility.deferred_activity_count,
                    "calculation_run_identity": stored.run.calculation_run_identity,
                },
            )
        return {
            "contract_version": LEVELING_LOG_CONTRACT,
            "kind": "leveling_log_recorded",
            "log": stored.as_document(),
            "created": created,
        }

    # -- the sink the evaluation seam calls --------------------------------
    def sink(
        self,
        facts: LevelingRunFacts,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
    ) -> None:
        """Adapt one evaluation's facts to a register row.

        A refused run that found no conflict has nothing a leveling log can claim, so
        it is skipped rather than written as an empty row; every other run is recorded,
        including the run the scheduler refused to return, whose verdict is the
        unresolved conflict it died on.
        """

        if facts.outcome == "failed" and not facts.conflicts_before:
            return
        self.record_run(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
            run=RunIdentity(
                snapshot_id=facts.snapshot_id,
                snapshot_hash=facts.snapshot_hash,
                calculation_identity=facts.calculation_identity,
                calculation_run_identity=facts.calculation_run_identity,
                project_revision=facts.project_revision,
                mode=facts.mode,
            ),
            leveling_input=facts.leveling_input,
            forward_shifts=facts.forward_shifts,
            backward_shifts=facts.backward_shifts,
            conflicts_before=facts.conflicts_before,
            residual_over_allocations=facts.residual_over_allocations,
            resource_dependent_placement=facts.resource_dependent_placement,
            note=(None if facts.error is None else f"leveling refused: {facts.error}"[:512]),
        )

    # -- reads ------------------------------------------------------------
    def list_logs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        verdict: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        if verdict is not None and verdict not in FEASIBILITY_VERDICTS:
            raise LevelingLogError("LEVELING_LOG_VERDICT_FILTER", verdict)
        rows = self._store.list_logs(
            tenant_id=tenant_id, project_id=project_id, verdict=verdict, limit=limit
        )
        return {
            "contract_version": LEVELING_LOG_CONTRACT,
            "kind": "leveling_log_list",
            "verdicts": list(FEASIBILITY_VERDICTS),
            "limit_max": LIST_LIMIT_MAX,
            "logs": [log.as_entry() for log, _ in rows],
        }

    def open_log(
        self, *, tenant_id: str, project_id: str, actor_user_id: str, log_id: str
    ) -> dict[str, Any]:
        log, logged_at = self._store.get(
            tenant_id=tenant_id, project_id=project_id, log_id=log_id
        )
        return {
            "contract_version": LEVELING_LOG_CONTRACT,
            "kind": "leveling_log_document",
            "log": log.as_document(),
            "logged_at": logged_at,
            "summary": log.as_entry(),
        }

    def export_log(
        self, *, tenant_id: str, project_id: str, actor_user_id: str, log_id: str
    ) -> dict[str, Any]:
        """The log-file form of index 301: presentation, with no scope columns.

        A file handed to another project's user must not carry this tenant, this
        project, or who recorded it -- only what the run concluded.
        """

        log, _ = self._store.get(tenant_id=tenant_id, project_id=project_id, log_id=log_id)
        return to_exchange_document(log)

    def open_run_log(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        calculation_run_identity: str,
    ) -> dict[str, Any]:
        """The log of one calculation, addressed the way the read model names it.

        The window already knows the ``calculation_run_identity`` of the schedule it is
        showing, so it can ask "what did leveling do to reach these dates" without
        first browsing a list of ids.
        """

        if not calculation_run_identity.strip():
            raise LevelingLogError("LEVELING_LOG_RUN_ID", calculation_run_identity)
        found = self._store.find_by_run(
            tenant_id=tenant_id,
            project_id=project_id,
            calculation_run_identity=calculation_run_identity,
        )
        if found is None:
            raise LevelingLogError(
                "LEVELING_LOG_NOT_FOUND", calculation_run_identity, status=404
            )
        log, logged_at = found
        return {
            "contract_version": LEVELING_LOG_CONTRACT,
            "kind": "leveling_log_document",
            "log": log.as_document(),
            "logged_at": logged_at,
            "summary": log.as_entry(),
        }

    def catalogue(self) -> dict[str, Any]:
        """The contract's vocabularies, so the window cannot invent a filter."""

        return {
            "contract_version": LEVELING_LOG_CONTRACT,
            "kind": "leveling_log_catalogue",
            "verdicts": list(FEASIBILITY_VERDICTS),
            "move_directions": list(MOVE_DIRECTIONS),
            "deferred_reasons": list(DEFERRED_REASONS),
            "priority_sort_orders": list(PRIORITY_SORT_ORDERS),
            # The register has no write surface: a row exists because a leveling run
            # produced it (see construction_pm.schedule_evaluator).
            "client_writable": False,
            "list_limit_default": DEFAULT_LIST_LIMIT,
            "limit_max": LIST_LIMIT_MAX,
            "help_basis": {
                "document": "G57535-02",
                "chapter": "Leveling Resources",
                "log_to_file": {"page_index": 301, "printed": "Page 39 of 61"},
                "failed_assignments_noted": {"page_index": 302, "printed": "Page 40 of 61"},
            },
        }

    # -- immutability -----------------------------------------------------
    def refuse_mutation(self, *, action: str, target: str | None = None) -> None:
        raise LevelingLogError(
            "LEVELING_LOG_IMMUTABLE",
            f"{action}{'' if target is None else ':' + target}",
            status=409,
        )

    # -- helpers ----------------------------------------------------------
    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        return datetime.now()

    def _record(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        action: str,
        entity_id: str,
        detail: dict[str, object] | None = None,
    ) -> None:
        """Best-effort central audit; an audit failure never loses a log row."""

        recorder = self._audit_recorder
        if recorder is None:
            return
        try:
            recorder.record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind="leveling_log",
                entity_id=entity_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001 - same policy as the tracking-layout routes
            return


def to_exchange_document(log: LevelingLog) -> dict[str, Any]:
    """A portable leveling report: the document, plus its own content hash."""

    document = log.as_document()
    return {
        "format": EXCHANGE_FORMAT,
        "contract_version": LEVELING_LOG_CONTRACT,
        "kind": "leveling_log_exchange",
        "log": document,
        "content_sha256": log.content_hash(),
    }


def exchange_document_text(document: Mapping[str, Any]) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "EXCHANGE_FORMAT",
    "FEASIBILITY_VERDICTS",
    "LOG_ID_HEX",
    "LOG_ID_PREFIX",
    "AuditRecorder",
    "LevelingLog",
    "LevelingLogService",
    "log_id_for",
    "to_exchange_document",
    "exchange_document_text",
]

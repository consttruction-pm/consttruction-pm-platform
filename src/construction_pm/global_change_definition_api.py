"""Service behind the Tools / Global Change specifications register.

The register is the part of UTIL-001 that the v1 routes could not carry: chunk 439
("Change data globally") has the user "Click New", name the specification, and
build a statement list; chunk 442 has them rearrange it; chunk 443 has them delete
a specification. None of that survives a page reload without a store, and until now
CUBI had nowhere to put it -- ``global_change_persistence.py`` holds previews and
runs only.

What this service does, and does not, do:

* It validates a document by handing each statement to the engine's own
  ``validate_plan`` (see ``global_change_definition.py``), so a stored statement is
  exactly a statement the v1 preview route accepts.
* It never evaluates a condition, never touches an activity row, and never
  produces a preview token. Running a specification is the v1 family's job, through
  ``POST /api/projects/<id>/p6/global-changes/preview`` and ``POST …/global-changes``,
  one statement at a time. That is the honest scope: **CUBI applies a specification
  statement by statement**, because ``p6-global-change-api.v1`` has no whole-program
  transaction. The window says so, and the evidence records it.
* It answers with the engine's own vocabulary: the catalogue hands back the
  whitelisted fields, the per-kind operator sets and the enum values read from
  ``FILTERABLE_FIELDS`` / ``FILTER_OPERATORS`` / ``ASSIGNMENT_OPERATORS`` /
  ``FIELD_ENUMS``, so the Change area cannot offer a parameter the server would
  refuse. Nothing here is a second copy of that table -- the objects are imported.
* It enforces the register's own rules (visibility, ownership, name uniqueness,
  revision CAS). Whether the caller may make a specification **available to all
  users** is the ``global.edit_global_change_definitions`` box, and that is decided
  by ``privilege_gates.py`` at the route, not here.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any, Callable, Mapping, Protocol

from .global_change_api import (
    ASSIGNABLE_FIELDS,
    ASSIGNMENT_OPERATORS,
    CONTRACT_VERSION,
    FIELD_ENUMS,
    FILTERABLE_FIELDS,
    FILTER_OPERATORS,
    PREVIEW_LIMIT_MAX,
    SUPPORTED_SUBJECTS,
    GlobalChangeError,
)
from .global_change_definition import (
    AVAILABLE_TO,
    DEFAULT_AVAILABILITY,
    DEFAULT_LIST_LIMIT,
    DEFINITIONS_CONTRACT_VERSION,
    MAX_LIST_LIMIT,
    MAX_NAME_CHARS,
    MAX_STATEMENTS,
    GlobalChangeDefinition,
    definition_document_from_request,
    definition_from_row,
    normalise_name,
    validate_availability,
    validate_name,
)
from .global_change_definition_persistence import (
    GlobalChangeDefinitionStore,
    new_definition_id,
)
from .global_change_persistence import canonical_json

# Identity of one *drive* of a specification, distinct from the engine's ``run_id``:
# a plan of three statements produces up to three ``global_change_run`` rows, and the
# plan id is the only thing that ties them back to the specification they came from.
PLAN_ID_PREFIX = "gcp-"
PLAN_ID_BYTES = 8

# How many run ids a receipt will carry into the audit row. A specification is capped
# at MAX_STATEMENTS, so this only bounds a caller that reports more than it planned.
RECEIPT_RUN_IDS_MAX = MAX_STATEMENTS


def new_plan_id() -> str:
    return PLAN_ID_PREFIX + secrets.token_hex(PLAN_ID_BYTES)


def _summarise_results(results: object) -> dict[str, Any]:
    """Fold the caller's per-statement outcome list into audit fields.

    Deliberately forgiving about shape and silent about content: the truth of what
    changed lives in ``global_change_run``/``global_change_run_entry``, and this
    receipt only records that a plan of this specification ran, how far it got, and
    which runs it produced. An unrecognised item counts as failed rather than as
    nothing, so a malformed report can never inflate the applied count.
    """

    applied = failed = skipped = 0
    run_ids: list[str] = []
    if isinstance(results, (list, tuple)):
        for item in results:
            if not isinstance(item, Mapping):
                failed += 1
                continue
            status = str(item.get("status") or "").strip().lower()
            if status == "applied":
                applied += 1
            elif status == "skipped":
                skipped += 1
            else:
                failed += 1
            run_id = item.get("run_id")
            if isinstance(run_id, str) and run_id.strip() and run_id not in run_ids:
                run_ids.append(run_id)
    return {
        "applied": applied,
        "failed": failed,
        "skipped": skipped,
        "run_ids": run_ids[:RECEIPT_RUN_IDS_MAX],
        "reported": len(results) if isinstance(results, (list, tuple)) else 0,
    }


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


class GlobalChangeDefinitionService:
    """One tenant's Global Change specification register."""

    def __init__(
        self,
        *,
        store: GlobalChangeDefinitionStore,
        clock: Any | None = None,
        audit_recorder: AuditRecorder | None = None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._audit_recorder = audit_recorder

    # -- reads -----------------------------------------------------------
    def catalogue(self) -> dict[str, Any]:
        """What the dialog may offer, read out of the engine's own tables.

        The three subject areas of chunk 439/602 are *named* here but only the
        supported one is offered: ``subjects`` lists what the register accepts, and
        ``subjects_named_in_help`` records what exists so the window can say why a
        choice is missing instead of silently dropping it.
        """

        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definitions_catalogue",
            "subjects": sorted(SUPPORTED_SUBJECTS),
            "subjects_named_in_help": ["activities", "activity-resource-assignments", "project-expenses"],
            "available_to": list(AVAILABLE_TO),
            "default_available_to": DEFAULT_AVAILABILITY,
            "max_statements": MAX_STATEMENTS,
            "max_name_chars": MAX_NAME_CHARS,
            "fields": [
                {
                    "name": name,
                    "kind": spec.kind,
                    "filterable": True,
                    "assignable": spec.writable,
                    "filter_operators": sorted(FILTER_OPERATORS[spec.kind]),
                    "assignment_operators": sorted(ASSIGNMENT_OPERATORS[spec.kind]),
                    "enum_values": sorted(spec.enum_values) if spec.enum_values else None,
                }
                for name, spec in sorted(FILTERABLE_FIELDS.items())
            ],
            "assignment_fields": sorted(ASSIGNABLE_FIELDS),
            "enum_backed_fields": sorted(FIELD_ENUMS),
            "not_supported": {
                "else_assignments": "p6-global-change-api.v1 carries one action per statement",
                "text_concatenation": 'the "&" concatenation operator of chunk 443 has no v1 operator',
                "functions": ["SubString", "RightString", "LeftString", "DayOfWeek"],
                "blank_field_search": 'chunk 442\'s " " operand; a literal empty string is expressible',
                # CB-68 retired "row_selection_in_apply". Help p.19 step 5 of "Preview Global
                # Change in a report" says "Select the rows to apply to your data.", and apply
                # now takes that selection (``selected_activity_ids``), so v1 apply is no longer
                # all-or-nothing. ``tests/test_global_change_definition_api.py`` pins this key set
                # exactly, so claiming the gap again is a red test, not a quiet regression.
            },
        }

    def list_definitions(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        project_id: str = "",
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        rows = self._store.list_visible(
            tenant_id=tenant_id, actor_id=actor_id, limit=self._bounded_limit(limit)
        )
        definitions = [definition_from_row(row) for row in rows]
        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definition_list",
            "limit": self._bounded_limit(limit),
            "definitions": [
                definition.summary(actor_id=actor_id) for definition in definitions
            ],
        }

    def open_definition(
        self, *, tenant_id: str, actor_id: str, definition_id: str, project_id: str = ""
    ) -> dict[str, Any]:
        definition = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        return definition.as_dict(actor_id=actor_id)

    # -- writes ----------------------------------------------------------
    def save_definition(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        document: object,
        project_id: str = "",
        all_users_allowed: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        fields = definition_document_from_request(document)
        # The create path can publish immediately, which is what the definitions box
        # is worded for ("create … specifications available to all users"), so it is
        # guarded the same way the availability path is.
        self._require_all_users(
            fields["available_to"],
            previous=None,
            all_users_allowed=all_users_allowed,
        )
        if self._store.find_by_name(tenant_id=tenant_id, name=fields["name"]):
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_TAKEN", 409, fields["name"])
        now = self._now()
        definition_id = new_definition_id()
        self._store.insert(
            {
                "tenant_id": tenant_id,
                "definition_id": definition_id,
                "name": fields["name"],
                "subject": fields["subject"],
                "available_to": fields["available_to"],
                "shared_with": fields["shared_with"],
                "created_by": actor_id,
                "updated_by": actor_id,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "revision": 1,
                "statements": [statement.as_dict() for statement in fields["statements"]],
            }
        )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.save",
            entity_id=definition_id,
            detail={
                "name": fields["name"],
                "statement_count": len(fields["statements"]),
                "available_to": fields["available_to"],
            },
        )
        created = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        return created.as_dict(actor_id=actor_id)

    def update_definition(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        document: object,
        expected_revision: int,
        project_id: str = "",
        all_users_allowed: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        current = self._require_writable(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        fields = definition_document_from_request(document)
        # Editing an all-users specification is "modify … available to all users" in
        # the box's own words, whether or not this edit changes the audience.
        self._require_all_users(
            fields["available_to"],
            previous=current.available_to,
            all_users_allowed=all_users_allowed,
        )
        expected_revision = self._revision(expected_revision)
        clash = self._store.find_by_name(
            tenant_id=tenant_id, name=fields["name"], except_definition_id=definition_id
        )
        if clash:
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_TAKEN", 409, fields["name"])
        applied = self._store.update(
            tenant_id=tenant_id,
            definition_id=definition_id,
            expected_revision=expected_revision,
            values={
                "name": fields["name"],
                "subject": fields["subject"],
                "available_to": fields["available_to"],
                "shared_with": fields["shared_with"],
                "updated_by": actor_id,
                "updated_at": self._now().isoformat(),
                "statements_json": self._statements_json(fields["statements"]),
            },
        )
        if not applied:
            # Either the row moved under the caller or it is gone; the register says
            # which, because a re-read answers 404 only for a row that is really gone.
            if self._store.get(tenant_id=tenant_id, definition_id=definition_id) is None:
                raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NOT_FOUND", 404, definition_id)
            raise GlobalChangeError(
                "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT",
                409,
                f"stored={current.revision} sent={expected_revision}",
            )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.update",
            entity_id=definition_id,
            detail={
                "name": fields["name"],
                "statement_count": len(fields["statements"]),
                "revision_before": expected_revision,
                "available_to": fields["available_to"],
            },
        )
        return self.open_definition(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id, project_id=project_id
        )

    def copy_definition(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        name: object,
        project_id: str = "",
    ) -> dict[str, Any]:
        """chunk 443 "Copy/paste a specification": a copy is a new document, owned
        by the copier, and -- per chunk 621 -- assigned to Current User."""

        source = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        copied_name = validate_name(name)
        if self._store.find_by_name(tenant_id=tenant_id, name=copied_name):
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_TAKEN", 409, copied_name)
        now = self._now()
        new_id = new_definition_id()
        self._store.insert(
            {
                "tenant_id": tenant_id,
                "definition_id": new_id,
                "name": copied_name,
                "subject": source.subject,
                "available_to": DEFAULT_AVAILABILITY,
                "shared_with": "",
                "created_by": actor_id,
                "updated_by": actor_id,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
                "revision": 1,
                "statements": [statement.as_dict() for statement in source.statements],
            }
        )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.copy",
            entity_id=new_id,
            detail={"name": copied_name, "copied_from": definition_id},
        )
        return self.open_definition(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=new_id, project_id=project_id
        )

    def delete_definition(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        expected_revision: int,
        project_id: str = "",
        all_users_allowed: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        current = self._require_writable(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        # "remove Global Change specifications available to all users" (chunk 482):
        # the DELETE body carries no audience, so the row itself is what says which
        # box the request belongs to.
        self._require_all_users(
            current.available_to,
            previous=current.available_to,
            all_users_allowed=all_users_allowed,
        )
        expected_revision = self._revision(expected_revision)
        if not self._store.delete(
            tenant_id=tenant_id, definition_id=definition_id, expected_revision=expected_revision
        ):
            raise GlobalChangeError(
                "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT",
                409,
                f"stored={current.revision} sent={expected_revision}",
            )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.delete",
            entity_id=definition_id,
            # The name is kept in the trail: a deleted specification has no row to
            # join back to, and "Delete a specification" is the one write that
            # cannot be replayed.
            detail={"name": current.name, "statement_count": len(current.statements)},
        )
        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definition_deleted",
            "definition_id": definition_id,
            "deleted": True,
        }

    def set_availability(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        available_to: object,
        shared_with: object = None,
        expected_revision: int,
        project_id: str = "",
        all_users_allowed: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """The "Available To" box on its own, because it is the one field whose
        wider values cost a global privilege (chunk 482)."""

        current = self._require_writable(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        value = validate_availability(available_to)
        self._require_all_users(
            value, previous=current.available_to, all_users_allowed=all_users_allowed
        )
        if value == "another-user":
            if not isinstance(shared_with, str) or not shared_with.strip():
                raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED", 400, "shared_with")
            addressee = shared_with.strip()
        elif value == "current-user":
            addressee = current.created_by
        else:
            addressee = ""
        if not self._store.update(
            tenant_id=tenant_id,
            definition_id=definition_id,
            expected_revision=self._revision(expected_revision),
            values={
                "available_to": value,
                "shared_with": addressee,
                "updated_by": actor_id,
                "updated_at": self._now().isoformat(),
            },
        ):
            raise GlobalChangeError(
                "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT",
                409,
                f"stored={current.revision} sent={expected_revision}",
            )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.availability",
            entity_id=definition_id,
            detail={"available_to": value, "revision_before": expected_revision},
        )
        return self.open_definition(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id, project_id=project_id
        )

    # -- running a specification ----------------------------------------
    def plan_bodies(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        expected_revision: int,
        preview_limit: int,
        project_id: str = "",
    ) -> list[dict[str, Any]]:
        """The ordered v1 preview bodies one specification expands to.

        Nothing here calls the engine. Each item is a request body the caller posts
        to ``POST /api/projects/<id>/p6/global-changes/preview``, exactly as if it had
        been typed into the Change area by hand -- which is why a stored statement
        cannot drift from what the engine accepts: it is the engine's own validated
        normalisation, re-emitted.
        """

        definition = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        revision = self._revision(expected_revision)
        return [
            {
                "position": statement.position,
                "digest": statement.sha256,
                "body": statement.plan_body(
                    expected_revision=revision, preview_limit=preview_limit
                ),
            }
            for statement in definition.statements
        ]

    def run_plan(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        expected_revision: int,
        preview_limit: int = PREVIEW_LIMIT_MAX,
        project_id: str = "",
    ) -> dict[str, Any]:
        """The run envelope: one plan per statement, plus how to apply each.

        This is a *plan*, not a run. CUBI has no whole-program transaction --
        ``p6-global-change-api.v1`` previews and applies one plan at a time -- so a
        specification of three statements becomes three preview/apply pairs issued by
        the caller in the order the dialog lists them (chunk 442: "Global change
        statements run in the order they are presented"). Returning a single object
        with the idempotency keys keeps that sequence deterministic: a retry of the
        same ``run_id`` replays the statement that was already applied instead of
        applying it twice, which is the closest thing this contract has to the
        transaction the reference product's dialog implies.

        Two facts the caller has to carry, recorded in the envelope rather than left
        for the UI to discover:

        * ``expected_revision`` is one number, taken from the opened project and copied
          into every plan body. It is the guard the v1 preview compares against the live
          project revision, so a plan issued against a project somebody has since
          restructured is refused with ``GLOBAL_CHANGE_REVISION_CONFLICT`` at the first
          preview. What it does *not* do is advance during a drive: applying a statement
          moves each touched activity's ``record_revision`` and leaves the project
          revision where it was (``global_change_run.project_revision_before ==
          project_revision_after``), so the statements of one plan are applied in order
          without re-planning between them. Verified against stored data in
          ``tests/test_global_change_definition_production_composition.py``, where the
          second statement's filter only matches because the first one already ran.
        * ``partial_apply_risk`` is real. A statement that fails midway leaves the
          earlier statements applied; G57535-02 offers no post-commit undo for Global
          Change (only the pre-commit Cancel Changes of chunk 443), and the run
          register is the way back -- one stored run per applied statement, each with
          its own before/after rows. Within a statement the same protection runs
          per record: an apply whose row moved since the preview is refused with
          ``GLOBAL_CHANGE_PREVIEW_STALE`` instead of writing a value nobody saw.
        """

        bodies = self.plan_bodies(
            tenant_id=tenant_id,
            actor_id=actor_id,
            definition_id=definition_id,
            expected_revision=expected_revision,
            preview_limit=preview_limit,
            project_id=project_id,
        )
        definition = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        plan_id = new_plan_id()
        scoped = bool(project_id) and definition.subject in SUPPORTED_SUBJECTS
        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definition_run_plan",
            "definition": definition.summary(actor_id=actor_id),
            "plan_id": plan_id,
            "project_id": project_id or None,
            "project_scoped": scoped,
            "expected_revision": self._revision(expected_revision),
            "preview_limit": preview_limit,
            "statements": [
                {
                    "position": item["position"],
                    "digest": item["digest"],
                    "preview": {
                        "method": "POST",
                        "path": (
                            f"/api/projects/{project_id}/p6/global-changes/preview"
                            if project_id
                            else "/api/projects/<project-id>/p6/global-changes/preview"
                        ),
                        "body": item["body"],
                    },
                    "apply": {
                        "method": "POST",
                        "path": (
                            f"/api/projects/{project_id}/p6/global-changes"
                            if project_id
                            else "/api/projects/<project-id>/p6/global-changes"
                        ),
                        "body": {
                            "contract_version": CONTRACT_VERSION,
                            "kind": "global_change_apply",
                            "preview_token": "<from the preview response>",
                            "idempotency_key": f"{plan_id}:{item['position']}",
                        },
                    },
                }
                for item in bodies
            ],
            "caveats": [
                "applies one statement at a time; the v1 contract has no whole-program transaction",
                "expected_revision is the project revision the plan was issued against: "
                "applying a statement moves each touched activity's record revision, not "
                "the project revision, so one plan can be driven statement by statement",
                "if the project revision moves between a preview and its apply, v1 answers "
                "GLOBAL_CHANGE_PREVIEW_STALE rather than writing a row nobody previewed",
                "a failure midway leaves earlier statements applied; see the run register for their before/after rows",
                "no Else section: p6-global-change-api.v1 carries one action per statement",
                "every statement needs at least one condition: the v1 contract refuses an unfiltered plan",
                "a statement whose filter matches nothing is refused with GLOBAL_CHANGE_NO_MATCHES, "
                "so replaying a drive is not a no-op: the second pass changes what the later filters see",
            ],
        }

    def record_run(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        definition_id: str,
        project_id: str,
        plan_id: str,
        results: object,
        statement_count: int | None = None,
    ) -> dict[str, Any]:
        """Write the audit row for a drive of this register's plan.

        The register does not know whether an apply succeeded -- the v1 family owns
        that -- so the caller reports what happened and this is the place the
        association between a specification and the runs of it is recorded. It
        writes no table of its own: chunk 621's "Multiple instances of global change
        specifications are not stored" means the register must not grow a shadow
        history, and ``global_change_run`` already holds the per-statement truth.
        """

        definition = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        if not isinstance(plan_id, str) or not plan_id.strip():
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_PLAN_ID_REQUIRED", 400, "plan_id")
        summary = _summarise_results(results)
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="global_change.definition.run_recorded",
            entity_id=definition_id,
            detail={
                "name": definition.name,
                "plan_id": plan_id,
                "statement_count": (
                    statement_count
                    if statement_count is not None
                    else len(definition.statements)
                ),
                "applied": summary["applied"],
                "failed": summary["failed"],
                "skipped": summary["skipped"],
                "run_ids": summary["run_ids"],
            },
        )
        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definition_run_receipt",
            "definition_id": definition_id,
            "plan_id": plan_id,
            "project_id": project_id,
            **summary,
        }

    # -- shared helpers --------------------------------------------------
    def _require(self, *, tenant_id: str, definition_id: str) -> GlobalChangeDefinition:
        row = self._store.get(tenant_id=tenant_id, definition_id=definition_id)
        if row is None:
            # An unknown id and an id the caller may not see answer identically: the
            # register never confirms that someone else's specification exists.
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NOT_FOUND", 404, definition_id)
        return definition_from_row(row)

    def _require_visible(
        self, *, tenant_id: str, actor_id: str, definition_id: str
    ) -> GlobalChangeDefinition:
        definition = self._require(tenant_id=tenant_id, definition_id=definition_id)
        if not definition.visible_to(actor_id):
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NOT_FOUND", 404, definition_id)
        return definition

    def _require_writable(
        self, *, tenant_id: str, actor_id: str, definition_id: str
    ) -> GlobalChangeDefinition:
        definition = self._require_visible(
            tenant_id=tenant_id, actor_id=actor_id, definition_id=definition_id
        )
        if not definition.writable_by(actor_id):
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NOT_OWNED", 403, definition_id)
        return definition

    @staticmethod
    def _statements_json(statements: Any) -> str:
        return canonical_json([statement.as_dict() for statement in statements])

    @staticmethod
    def _require_all_users(
        available_to: object,
        *,
        previous: object,
        all_users_allowed: Callable[[], bool] | None,
    ) -> None:
        """Ask the caller whether this user may touch the *all-users* audience.

        The box's own words decide the shape of the test: "create, modify, and remove
        Global Change specifications available to all users" (chunk 482). So a write is
        asked about whenever the specification is or becomes everybody's -- keeping an
        all-users specification all-users is still modifying one. One exception:
        withdrawing an all-users specification back to its author *reduces* reach and is
        the safest write the register has, so it always goes through. Refusing it would
        trap a publication behind the very privilege it is undoing.

        With no callback wired the register does not decide the question at all: that is
        the deployment where ``privilege_gates.py`` answers it from the profile matrix.
        """

        if all_users_allowed is None:
            return
        if previous == "all-users" and available_to != "all-users":
            return
        if "all-users" not in (available_to, previous):
            return
        if not all_users_allowed():
            raise GlobalChangeError(
                "GLOBAL_CHANGE_DEFINITION_GLOBAL_NOT_AUTHORIZED",
                403,
                "global.edit_global_change_definitions",
            )

    @staticmethod
    def _revision(value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED", 400, "expected_revision")
        return value

    @staticmethod
    def _bounded_limit(limit: int) -> int:
        try:
            value = int(limit)
        except (TypeError, ValueError):
            return DEFAULT_LIST_LIMIT
        return max(1, min(value, MAX_LIST_LIMIT))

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
        """Best-effort central audit; an audit failure never fails the write."""

        recorder = self._audit_recorder
        if recorder is None:
            return
        try:
            recorder.record(
                tenant_id=tenant_id,
                project_id=project_id or None,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind="global_change_definition",
                entity_id=entity_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001 - same policy as the tracking-layout register
            return


__all__ = [
    "AuditRecorder",
    "PLAN_ID_BYTES",
    "PLAN_ID_PREFIX",
    "GlobalChangeDefinitionService",
    "new_plan_id",
]

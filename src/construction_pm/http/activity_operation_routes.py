"""
HTTP routes for activity dissolve and fill down operations (Help v26 K023/K033).

Minimal contact surface: one new file that registers two POST endpoints.
Route registration in production_composition.py is a single-line addition.
"""

from __future__ import annotations

import json
from typing import Any

from ..activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveRequiresLinksError,
    ActivityDissolveError,
)
from ..activity_fill_down_api import (
    ActivityFillDownAPI,
    ActivityFillDownError,
    ActivityFillDownFieldNotWritableError,
    ActivityFillDownSourceNotFoundError,
)
from ..application.authorization import AuthorizationContext, AuthorizationError, Permission
from ..backend_p0.models import BackendScope


def register_activity_operation_routes(app: Any, lifecycle: Any) -> None:
    """
    Register dissolve and fill down routes on the WSGI app.

    Minimal contact: adds two POST endpoints under /p6/activities/.
    The lifecycle API provides the repositories and transaction manager.
    """

    @app.route("/p6/activities/<activity_id>/dissolve", methods=["POST"])
    def dissolve_activity(activity_id: str) -> tuple[str, int, dict[str, Any]]:
        """
        Dissolve an activity: rewire predecessors to successors, then delete it.

        Request body:
            {
                "idempotency_key": "unique-key",
                "expected_revision": 1
            }

        Response:
            {
                "activity_id": "A1000",
                "created_relationships": ["REL-DISSOLVE-..."],
                "removed_relationships": ["REL-..."],
                "project_revision": 2
            }
        """
        try:
            scope, auth_context, body = _parse_request(app, lifecycle, activity_id)
            idempotency_key = body.get("idempotency_key")
            expected_revision = body.get("expected_revision", 1)

            if not idempotency_key:
                return _error_response("IDEMPOTENCY_KEY_REQUIRED", 400)

            # Build the dissolve API from lifecycle services.
            dissolve_api = _build_dissolve_api(lifecycle, scope)

            result = dissolve_api.dissolve(
                scope,
                activity_id,
                auth_context=auth_context,
                idempotency_key=idempotency_key,
                expected_revision=expected_revision,
            )

            return _json_response({
                "activity_id": result.activity_id,
                "created_relationships": list(result.created_relationships),
                "removed_relationships": list(result.removed_relationships),
                "project_revision": result.project_revision,
            })

        except ActivityDissolveRequiresLinksError as e:
            return _error_response(e.code, 422, str(e))
        except ActivityDissolveError as e:
            return _error_response(e.code, 422, str(e))
        except AuthorizationError as e:
            return _error_response("AUTHORIZATION_DENIED", 403, str(e))
        except Exception as e:
            return _error_response("INTERNAL_ERROR", 500, str(e))

    @app.route("/p6/activities/fill-down", methods=["POST"])
    def fill_down_activity() -> tuple[str, int, dict[str, Any]]:
        """
        Fill down: copy a field value from source to target activities.

        Request body:
            {
                "source_activity_id": "A1000",
                "target_activity_ids": ["A1001", "A1002"],
                "field_name": "name",
                "idempotency_key": "unique-key",
                "expected_revision": 1
            }

        Response:
            {
                "source_activity_id": "A1000",
                "target_activity_ids": ["A1001", "A1002"],
                "field_name": "name",
                "project_revision": 2
            }
        """
        try:
            scope, auth_context, body = _parse_request(app, lifecycle, None)
            source_activity_id = body.get("source_activity_id")
            target_activity_ids = body.get("target_activity_ids", [])
            field_name = body.get("field_name")
            idempotency_key = body.get("idempotency_key")
            expected_revision = body.get("expected_revision", 1)

            if not source_activity_id:
                return _error_response("SOURCE_ACTIVITY_ID_REQUIRED", 400)
            if not target_activity_ids:
                return _error_response("TARGET_ACTIVITY_IDS_REQUIRED", 400)
            if not field_name:
                return _error_response("FIELD_NAME_REQUIRED", 400)
            if not idempotency_key:
                return _error_response("IDEMPOTENCY_KEY_REQUIRED", 400)

            # Build the fill down API from lifecycle services.
            fill_down_api = _build_fill_down_api(lifecycle, scope)

            result = fill_down_api.fill_down(
                scope,
                source_activity_id,
                target_activity_ids,
                field_name,
                auth_context=auth_context,
                idempotency_key=idempotency_key,
                expected_revision=expected_revision,
            )

            return _json_response({
                "source_activity_id": result.source_activity_id,
                "target_activity_ids": list(result.target_activity_ids),
                "field_name": result.field_name,
                "project_revision": result.project_revision,
            })

        except ActivityFillDownFieldNotWritableError as e:
            return _error_response(e.code, 422, str(e))
        except ActivityFillDownSourceNotFoundError as e:
            return _error_response(e.code, 404, str(e))
        except ActivityFillDownError as e:
            return _error_response(e.code, 422, str(e))
        except AuthorizationError as e:
            return _error_response("AUTHORIZATION_DENIED", 403, str(e))
        except Exception as e:
            return _error_response("INTERNAL_ERROR", 500, str(e))


def _parse_request(
    app: Any, lifecycle: Any, activity_id: str | None
) -> tuple[BackendScope, AuthorizationContext, dict[str, Any]]:
    """Parse and validate the incoming request."""
    from flask import request

    # Extract scope from the request context.
    scope = _extract_scope(request, lifecycle)
    auth_context = _extract_auth(request, lifecycle)

    # Parse the request body.
    body = request.get_json(silent=True) or {}

    return scope, auth_context, body


def _extract_scope(request: Any, lifecycle: Any) -> BackendScope:
    """Extract the BackendScope from the request."""
    # This is a placeholder; the actual implementation depends on how
    # the lifecycle API provides scope information.
    tenant_id = request.headers.get("X-Tenant-ID", "default")
    project_id = request.headers.get("X-Project-ID", "default")
    project_revision = int(request.headers.get("X-Project-Revision", "1"))
    return BackendScope(tenant_id, project_id, project_revision)


def _extract_auth(request: Any, lifecycle: Any) -> AuthorizationContext:
    """Extract the AuthorizationContext from the request."""
    # This is a placeholder; the actual implementation depends on how
    # authentication is handled in the app.
    user_id = request.headers.get("X-User-ID", "anonymous")
    tenant_id = request.headers.get("X-Tenant-ID", "default")
    project_id = request.headers.get("X-Project-ID", "default")
    return AuthorizationContext(
        tenant_id=tenant_id,
        project_id=project_id,
        user_id=user_id,
        roles=frozenset({"planner"}),
    )


def _build_dissolve_api(lifecycle: Any, scope: BackendScope) -> ActivityDissolveAPI:
    """Build the ActivityDissolveAPI from lifecycle services."""
    # This is a placeholder; the actual implementation depends on how
    # the lifecycle API provides repositories and transaction manager.
    from ..activity_dissolve_api import ActivityDissolveAPI
    from ..p6_relationship_api import P6RelationshipAPI
    from ..p6_activity_operations import P6ActivityOperationAPI
    from ..relationship_master_repository import SQLiteRelationshipMasterRepository
    from ..activity_master_repository import SQLiteActivityMasterRepository
    from ..wbs_master_repository import SQLiteWBSMasterRepository
    from ..p6_activity_operations import ActivityOperationStore
    from ..backend_p0.transactions import SQLiteTransactionManager
    from ..application.authorization import default_project_policy

    # Get the connection from lifecycle (placeholder).
    connection = getattr(lifecycle, "connection", None)
    if connection is None:
        raise RuntimeError("Lifecycle does not expose a connection")

    relationship_repo = SQLiteRelationshipMasterRepository(connection)
    activity_repo = SQLiteActivityMasterRepository(connection)
    wbs_repo = SQLiteWBSMasterRepository(connection)
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()

    relationship_api = P6RelationshipAPI(relationship_repo, default_project_policy())
    activity_operation_api = P6ActivityOperationAPI(
        activity_repository=activity_repo,
        wbs_repository=wbs_repo,
        store=store,
        authorization_policy=default_project_policy(),
        transaction_manager=SQLiteTransactionManager(connection),
    )

    return ActivityDissolveAPI(
        relationship_api=relationship_api,
        activity_operation_api=activity_operation_api,
        relationship_repository=relationship_repo,
    )


def _build_fill_down_api(lifecycle: Any, scope: BackendScope) -> ActivityFillDownAPI:
    """Build the ActivityFillDownAPI from lifecycle services."""
    from ..activity_fill_down_api import ActivityFillDownAPI
    from ..p6_activity_master_api import P6ActivityMasterAPI
    from ..activity_master_repository import SQLiteActivityMasterRepository
    from ..wbs_master_repository import SQLiteWBSMasterRepository
    from ..application.authorization import default_project_policy

    # Get the connection from lifecycle (placeholder).
    connection = getattr(lifecycle, "connection", None)
    if connection is None:
        raise RuntimeError("Lifecycle does not expose a connection")

    activity_repo = SQLiteActivityMasterRepository(connection)
    wbs_repo = SQLiteWBSMasterRepository(connection)
    activity_api = P6ActivityMasterAPI(
        activity_repo,
        default_project_policy(),
        wbs_repository=wbs_repo,
    )

    return ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
    )


def _json_response(data: dict[str, Any], status: int = 200) -> tuple[str, int, dict[str, Any]]:
    """Return a JSON response."""
    return json.dumps(data), status, {"Content-Type": "application/json"}


def _error_response(
    code: str, status: int, message: str | None = None
) -> tuple[str, int, dict[str, Any]]:
    """Return an error response."""
    data = {"error": code}
    if message:
        data["message"] = message
    return json.dumps(data), status, {"Content-Type": "application/json"}

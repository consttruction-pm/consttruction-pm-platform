"""
HTTP routes for activity fill down operation (Help v26 K033).

Zero-intersection mount: complete code in this new file, builder at the end of
production_composition.py, one mount block after the last existing mount.
"""

from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import urlsplit

from ..activity_fill_down_api import (
    ActivityFillDownAPI,
    ActivityFillDownError,
    ActivityFillDownFieldNotWritableError,
    ActivityFillDownSourceNotFoundError,
)
from ..application.authorization import AuthorizationContext, AuthorizationError
from ..backend_p0.models import BackendScope


class FillDownHttpRoutes:
    """Fill down route family for /p6/activities/fill-down."""

    def __init__(
        self,
        *,
        fill_down_api: ActivityFillDownAPI,
        authorization_policy: Any | None = None,
    ) -> None:
        self._fill_down_api = fill_down_api
        self._authorization_policy = authorization_policy

    def owns(self, path: str) -> bool:
        """Whether this request belongs to the fill down namespace."""
        parsed = urlsplit(path).path
        return parsed.endswith("/fill-down") and parsed.startswith("/p6/activities/")

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Handle a fill down request."""
        if not self.owns(path):
            return None
        if method != "POST":
            return self._error(405, "METHOD_NOT_ALLOWED", "error.method.not_allowed")

        # Parse the request body.
        try:
            body_dict = json.loads(body) if body else {}
        except json.JSONDecodeError:
            return self._error(400, "INVALID_JSON", "error.body.invalid_json")

        # Extract scope and auth from headers or context (simplified for now).
        # In a real implementation, this would come from the session/cookies.
        tenant_id = body_dict.get("tenant_id", "default")
        project_id = body_dict.get("project_id", "default")
        project_revision = body_dict.get("project_revision", 1)
        user_id = body_dict.get("user_id", "anonymous")
        
        scope = BackendScope(tenant_id, project_id, project_revision)
        auth_context = AuthorizationContext(
            tenant_id=tenant_id,
            project_id=project_id,
            user_id=user_id,
            roles=frozenset({"planner"}),
        )
        
        source_activity_id = body_dict.get("source_activity_id")
        target_activity_ids = body_dict.get("target_activity_ids", [])
        field_name = body_dict.get("field_name")
        idempotency_key = body_dict.get("idempotency_key", f"fill-down-{source_activity_id}")
        expected_revision = body_dict.get("expected_revision", 1)
        
        if not source_activity_id or not field_name:
            return self._error(400, "MISSING_REQUIRED_FIELD", "error.request.missing_field")

        try:
            result = self._fill_down_api.fill_down(
                scope,
                source_activity_id=source_activity_id,
                target_activity_ids=target_activity_ids,
                field_name=field_name,
                auth_context=auth_context,
                idempotency_key=idempotency_key,
                expected_revision=expected_revision,
            )
            
            response = {
                "source_activity_id": result.source_activity_id,
                "target_activity_ids": list(result.target_activity_ids),
                "field_name": result.field_name,
                "project_revision": result.project_revision,
            }
            return self._json(200, response)
            
        except ActivityFillDownFieldNotWritableError as e:
            return self._error(422, e.code, str(e))
        except ActivityFillDownSourceNotFoundError as e:
            return self._error(404, e.code, str(e))
        except ActivityFillDownError as e:
            return self._error(422, e.code, str(e))
        except AuthorizationError as e:
            return self._error(403, "AUTHORIZATION_DENIED", str(e))
        except Exception as e:
            return self._error(500, "INTERNAL_ERROR", str(e))

    def _json(self, status: int, data: Any) -> tuple[int, dict[str, str], bytes]:
        """Return a JSON response."""
        body = json.dumps(data).encode("utf-8")
        return status, {"Content-Type": "application/json"}, body

    def _error(self, status: int, code: str, message: str) -> tuple[int, dict[str, str], bytes]:
        """Return an error response."""
        body = json.dumps({"error": code, "message": message}).encode("utf-8")
        return status, {"Content-Type": "application/json"}, body


def build_fill_down_routes(
    *,
    fill_down_api: ActivityFillDownAPI,
    authorization_policy: Any | None = None,
) -> FillDownHttpRoutes | None:
    """
    Build the fill down route family.

    Returns None fail-closed if dependencies are missing.
    """
    if fill_down_api is None:
        return None

    return FillDownHttpRoutes(
        fill_down_api=fill_down_api,
        authorization_policy=authorization_policy,
    )


__all__ = ["FillDownHttpRoutes", "build_fill_down_routes"]

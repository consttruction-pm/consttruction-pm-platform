"""
HTTP routes for activity dissolve operation (Help v26 K023).

Zero-intersection mount: complete code in this new file, builder at the end of
production_composition.py, one mount block after the last existing mount.
"""

from __future__ import annotations

import json
from typing import Any, Mapping
from urllib.parse import urlsplit

from ..activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveRequiresLinksError,
    ActivityDissolveError,
    ActivityNotFoundError,
)
from ..application.authorization import AuthorizationContext, AuthorizationError
from ..backend_p0.models import BackendScope


class DissolveHttpRoutes:
    """Dissolve route family for /p6/activities/<id>/dissolve."""

    def __init__(
        self,
        *,
        dissolve_api: ActivityDissolveAPI,
        authorization_policy: Any | None = None,
    ) -> None:
        self._dissolve_api = dissolve_api
        self._authorization_policy = authorization_policy

    def owns(self, path: str) -> bool:
        """Whether this request belongs to the dissolve namespace."""
        parsed = urlsplit(path).path
        return "/dissolve" in parsed and parsed.startswith("/p6/activities/")

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Handle a dissolve request."""
        if not self.owns(path):
            return None
        if method != "POST":
            return self._error(405, "METHOD_NOT_ALLOWED", "error.method.not_allowed")

        # Parse the activity ID from the path.
        # Expected format: /p6/activities/<activity_id>/dissolve
        parsed = urlsplit(path).path
        parts = parsed.strip("/").split("/")
        # parts should be ["p6", "activities", "<activity_id>", "dissolve"]
        if len(parts) != 4 or parts[0] != "p6" or parts[1] != "activities" or parts[3] != "dissolve":
            return self._error(404, "NOT_FOUND", "error.route.not_found")
        activity_id = parts[2]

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
        
        idempotency_key = body_dict.get("idempotency_key", f"dissolve-{activity_id}")
        expected_revision = body_dict.get("expected_revision", 1)

        try:
            result = self._dissolve_api.dissolve(
                scope,
                activity_id,
                auth_context=auth_context,
                idempotency_key=idempotency_key,
                expected_revision=expected_revision,
            )
            
            response = {
                "activity_id": result.activity_id,
                "created_relationships": list(result.created_relationships),
                "removed_relationships": list(result.removed_relationships),
                "project_revision": result.project_revision,
            }
            return self._json(200, response)
            
        except ActivityNotFoundError as e:
            return self._error(404, e.code, str(e))
        except ActivityDissolveRequiresLinksError as e:
            return self._error(422, e.code, str(e))
        except ActivityDissolveError as e:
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


def build_dissolve_routes(
    *,
    dissolve_api: ActivityDissolveAPI,
    authorization_policy: Any | None = None,
) -> DissolveHttpRoutes | None:
    """
    Build the dissolve route family.

    Returns None fail-closed if dependencies are missing.
    """
    if dissolve_api is None:
        return None

    return DissolveHttpRoutes(
        dissolve_api=dissolve_api,
        authorization_policy=authorization_policy,
    )


__all__ = ["DissolveHttpRoutes", "build_dissolve_routes"]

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
)
from ..application.authorization import AuthorizationContext, AuthorizationError
from ..backend_p0.models import BackendScope


class DissolveHttpRoutes:
    """Dissolve route family for /p6/activities/<id>/dissolve."""

    def __init__(
        self,
        *,
        lifecycle_api: Any,
        authorization_policy: Any | None = None,
    ) -> None:
        self._lifecycle_api = lifecycle_api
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
        parsed = urlsplit(path).path
        parts = parsed.strip("/").split("/")
        if len(parts) != 3 or parts[2] != "dissolve":
            return self._error(404, "NOT_FOUND", "error.route.not_found")
        activity_id = parts[1]

        # Parse the request body.
        try:
            body_dict = json.loads(body) if body else {}
        except json.JSONDecodeError:
            return self._error(400, "INVALID_JSON", "error.body.invalid_json")

        # Extract scope from headers or context (simplified for now).
        # In a real implementation, this would come from the session/cookies.
        scope = BackendScope("default", "default", 1)
        auth_context = AuthorizationContext(
            tenant_id="default",
            project_id="default",
            user_id="anonymous",
            roles=frozenset({"planner"}),
        )

        try:
            # Build the dissolve API from lifecycle services.
            # This is a simplified version; real implementation would get APIs from lifecycle.
            return self._error(501, "NOT_IMPLEMENTED", "error.dissolve.not_implemented")
        except ActivityDissolveRequiresLinksError as e:
            return self._error(422, e.code, str(e))
        except ActivityDissolveError as e:
            return self._error(422, e.code, str(e))
        except AuthorizationError as e:
            return self._error(403, "AUTHORIZATION_DENIED", str(e))
        except Exception as e:
            return self._error(500, "INTERNAL_ERROR", str(e))

    def _error(self, status: int, code: str, message: str) -> tuple[int, dict[str, str], bytes]:
        """Return an error response."""
        body = json.dumps({"error": code, "message": message}).encode("utf-8")
        return status, {"Content-Type": "application/json"}, body


def build_dissolve_routes(
    *,
    lifecycle_api: Any,
    authorization_policy: Any | None = None,
) -> DissolveHttpRoutes | None:
    """
    Build the dissolve route family.

    Returns None fail-closed if dependencies are missing.
    """
    if lifecycle_api is None:
        return None

    return DissolveHttpRoutes(
        lifecycle_api=lifecycle_api,
        authorization_policy=authorization_policy,
    )


__all__ = ["DissolveHttpRoutes", "build_dissolve_routes"]

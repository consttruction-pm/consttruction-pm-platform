"""
Targeted tests for activity operation route registration (Help v26 K023/K033).

Tests that the routes are registered correctly with minimal contact surface.
"""

import pytest

from construction_pm.http.activity_operation_routes import register_activity_operation_routes


class MockApp:
    """Mock WSGI app for testing route registration."""

    def __init__(self):
        self.routes = {}

    def route(self, path: str, methods: list[str] = None):
        """Decorator to register a route."""
        def decorator(func):
            self.routes[path] = {"func": func, "methods": methods or ["GET"]}
            return func
        return decorator


class MockLifecycle:
    """Mock lifecycle API for testing."""

    def __init__(self):
        self.connection = None  # Will be set by tests if needed


def test_register_activity_operation_routes_adds_two_endpoints():
    """Route registration adds exactly two POST endpoints."""
    app = MockApp()
    lifecycle = MockLifecycle()

    register_activity_operation_routes(app, lifecycle)

    # Verify exactly two routes were added.
    assert len(app.routes) == 2

    # Verify the dissolve endpoint.
    assert "/p6/activities/<activity_id>/dissolve" in app.routes
    dissolve_route = app.routes["/p6/activities/<activity_id>/dissolve"]
    assert dissolve_route["methods"] == ["POST"]

    # Verify the fill-down endpoint.
    assert "/p6/activities/fill-down" in app.routes
    fill_down_route = app.routes["/p6/activities/fill-down"]
    assert fill_down_route["methods"] == ["POST"]


def test_route_functions_are_callable():
    """Registered route functions are callable."""
    app = MockApp()
    lifecycle = MockLifecycle()

    register_activity_operation_routes(app, lifecycle)

    # Verify the route functions are callable.
    dissolve_func = app.routes["/p6/activities/<activity_id>/dissolve"]["func"]
    fill_down_func = app.routes["/p6/activities/fill-down"]["func"]

    assert callable(dissolve_func)
    assert callable(fill_down_func)


def test_route_paths_follow_rest_conventions():
    """Route paths follow REST conventions for activity operations."""
    app = MockApp()
    lifecycle = MockLifecycle()

    register_activity_operation_routes(app, lifecycle)

    paths = list(app.routes.keys())

    # Dissolve is a POST on a specific activity.
    assert any("/dissolve" in path for path in paths)

    # Fill-down is a POST on the activities collection.
    assert any("/fill-down" in path for path in paths)

    # Both are under /p6/activities/.
    assert all(path.startswith("/p6/activities/") for path in paths)

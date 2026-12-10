"""Tests for MCP authentication against real CUBI identity."""
from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone

import pytest

from construction_pm.identity_session import (
    IdentityService,
    SQLiteIdentityStore,
    hash_password,
)
from construction_pm.mcp_authentication import (
    AUTH_FAILED,
    AUTH_INVALID_TOKEN,
    AUTH_REQUIRED,
    MCPAuthenticatedIdentity,
    MCPAuthenticationError,
    MCPAuthenticator,
    extract_token,
)


@pytest.fixture()
def identity_service():
    conn = sqlite3.connect(":memory:")
    store = SQLiteIdentityStore(conn)
    store.initialize()
    return IdentityService(store, csrf_secret="x" * 64)


@pytest.fixture()
def authenticator(identity_service):
    return MCPAuthenticator(identity_service)


def _register(identity_service, username="testuser", password="TestPassword123"):
    return identity_service.register(username, password)


class TestMCPAuthenticatorLogin:
    def test_login_with_valid_credentials(self, authenticator, identity_service):
        _register(identity_service)
        result = authenticator.login(username="testuser", password="TestPassword123")
        assert "token" in result
        assert result["user_id"]
        assert result["tenant_id"]
        assert result["account_type"]

    def test_login_with_wrong_password(self, authenticator, identity_service):
        _register(identity_service)
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.login(username="testuser", password="WrongPassword123")
        assert exc.value.code == AUTH_FAILED

    def test_login_with_unknown_user(self, authenticator):
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.login(username="nosuchuser", password="TestPassword123")
        assert exc.value.code == AUTH_FAILED

    def test_login_with_unregistered_account(self, authenticator):
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.login(username="ghost", password="TestPassword123")
        assert exc.value.code == AUTH_FAILED


class TestMCPAuthenticatorResolve:
    def test_resolve_valid_token(self, authenticator, identity_service):
        _register(identity_service)
        login = authenticator.login(username="testuser", password="TestPassword123")
        identity = authenticator.resolve(login["token"])
        assert identity.user_id == login["user_id"]
        assert identity.tenant_id == login["tenant_id"]

    def test_resolve_missing_token(self, authenticator):
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.resolve(None)
        assert exc.value.code == AUTH_REQUIRED

    def test_resolve_empty_token(self, authenticator):
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.resolve("")
        assert exc.value.code == AUTH_REQUIRED

    def test_resolve_invalid_token(self, authenticator):
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.resolve("not-a-real-token")
        assert exc.value.code == AUTH_INVALID_TOKEN

    def test_resolve_after_logout(self, authenticator, identity_service):
        _register(identity_service)
        login = authenticator.login(username="testuser", password="TestPassword123")
        authenticator.logout(login["token"])
        with pytest.raises(MCPAuthenticationError) as exc:
            authenticator.resolve(login["token"])
        assert exc.value.code == AUTH_INVALID_TOKEN


class TestMCPAuthenticatorStatus:
    def test_status_unauthenticated(self, authenticator):
        assert authenticator.status(None) == {"authenticated": False}

    def test_status_authenticated(self, authenticator, identity_service):
        _register(identity_service)
        login = authenticator.login(username="testuser", password="TestPassword123")
        status = authenticator.status(login["token"])
        assert status["authenticated"] is True
        assert status["user_id"] == login["user_id"]

    def test_status_invalid_token(self, authenticator):
        assert authenticator.status("bogus") == {"authenticated": False}


class TestTokenExtraction:
    def test_extract_from_params(self):
        assert extract_token({"_cubi_token": "abc"}) == "abc"

    def test_extract_from_meta(self):
        assert extract_token({"_meta": {"cubi_session_token": "xyz"}}) == "xyz"

    def test_extract_none(self):
        assert extract_token({}) is None
        assert extract_token(None) is None
        assert extract_token("string") is None

    def test_extract_blank(self):
        assert extract_token({"_cubi_token": "   "}) is None


class TestMCPServerAuthEnforcement:
    def test_tools_list_requires_auth(self):
        from construction_pm.mcp_server import MCPServer, MCPServerConfig
        from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway

        class _Auth:
            def allowed(self, principal, contract):
                return True

        class _Audit:
            def record(self, **kwargs):
                pass

        registry = CapabilityRegistry()
        gateway = UniversalCapabilityGateway(registry, authorizer=_Auth(), audit_sink=_Audit())
        server = MCPServer(gateway=gateway, config=MCPServerConfig())
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

        response = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        )
        assert "error" in response
        assert "AUTHENTICATION" in response["error"]["message"]

    def test_tools_call_requires_auth(self):
        from construction_pm.mcp_server import MCPServer, MCPServerConfig
        from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway

        class _Auth:
            def allowed(self, principal, contract):
                return True

        class _Audit:
            def record(self, **kwargs):
                pass

        registry = CapabilityRegistry()
        gateway = UniversalCapabilityGateway(registry, authorizer=_Auth(), audit_sink=_Audit())
        server = MCPServer(gateway=gateway, config=MCPServerConfig())
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

        response = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "form.template-read", "arguments": {"mode": "list"}},
            }
        )
        assert "error" in response
        assert "AUTHENTICATION" in response["error"]["message"]

    def test_auth_status_without_authenticator(self):
        from construction_pm.mcp_server import MCPServer, MCPServerConfig
        from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway

        class _Auth:
            def allowed(self, principal, contract):
                return True

        class _Audit:
            def record(self, **kwargs):
                pass

        registry = CapabilityRegistry()
        gateway = UniversalCapabilityGateway(registry, authorizer=_Auth(), audit_sink=_Audit())
        server = MCPServer(gateway=gateway, config=MCPServerConfig())
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

        response = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "auth/status", "params": {}}
        )
        assert response["result"] == {"authenticated": False}

    def test_authenticated_tools_list(self, identity_service):
        from construction_pm.mcp_server import MCPServer, MCPServerConfig
        from construction_pm.ai_gateway import CapabilityRegistry, UniversalCapabilityGateway

        class _Auth:
            def allowed(self, principal, contract):
                return True

        class _Audit:
            def record(self, **kwargs):
                pass

        registry = CapabilityRegistry()
        gateway = UniversalCapabilityGateway(registry, authorizer=_Auth(), audit_sink=_Audit())
        authenticator = MCPAuthenticator(identity_service)
        server = MCPServer(
            gateway=gateway,
            config=MCPServerConfig(),
            authenticator=authenticator,
        )
        server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})

        _register(identity_service)
        login = authenticator.login(username="testuser", password="TestPassword123")

        response = server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/list",
                "params": {"_cubi_token": login["token"]},
            }
        )
        assert "result" in response
        assert "tools" in response["result"]

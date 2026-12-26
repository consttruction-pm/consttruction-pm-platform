"""The canonical MCP project-context resolution, leg by leg.

``mcp_project_context.resolve_project_context`` is the single implementation both MCP transports
now run through - the stdio launcher hands it the preview store, the Streamable-HTTP transport
hands it the deployment's project repository, and :class:`construction_pm.mcp_server.MCPServer`
is the only caller. The hosted legs live in
``tests/test_mcp_http_production_composition.py``; these legs pin the rules themselves, including
the three refusals the transports have to be able to tell apart.

Each leg is written so a plausible wrong implementation fails it: a resolver that defaulted to a
project, that trusted a caller-supplied id, that preferred the pin over an explicit selection, or
that answered "no context" with an empty list instead of a refusal all go red here.
"""
from __future__ import annotations

import pytest

from construction_pm.application.authorization import ACCOUNT_GLOBAL_ADMIN
from construction_pm.mcp_authentication import MCPAuthenticatedIdentity
from construction_pm.mcp_project_context import (
    CONTEXT_SOURCE_DEPLOYMENT_DEFAULT,
    CONTEXT_SOURCE_MEMBERSHIP,
    CONTEXT_SOURCE_SELECTED,
    CONTEXT_SOURCE_UNRESOLVED,
    MCPProjectContext,
    REFUSAL_CONTEXT_UNRESOLVED,
    REFUSAL_MEMBERSHIP_AMBIGUOUS,
    REFUSAL_MEMBERSHIP_REQUIRED,
    resolve_project_context,
)
from construction_pm.mcp_server import MCPServer, build_server_config


TENANT = "t-ctx"
USER = "u-ctx"


class _Row:
    """A ``ProjectSummary`` as the repository returns it: an id and that project's data version."""

    def __init__(self, project_id, revision) -> None:
        self.project_id = project_id
        self.revision = revision


class _Reader:
    def __init__(self, rows=(), *, raises=None) -> None:
        self.rows = tuple(rows)
        self.raises = raises
        self.queries: list[tuple[str, str]] = []

    def list_for_user(self, tenant_id, user_id):
        self.queries.append((tenant_id, user_id))
        if self.raises is not None:
            raise self.raises
        return self.rows


class _Grants:
    """A ``ProjectAccessService`` stand-in that answers only for the projects it was given."""

    def __init__(self, projects=()) -> None:
        self.projects = set(projects)
        self.queries: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id, project_id, user_id):
        self.queries.append((tenant_id, project_id, user_id))
        return object() if project_id in self.projects else None


def _resolve(rows=(), *, grants=None, raises=None, **kwargs):
    reader = _Reader(rows, raises=raises)
    context = resolve_project_context(
        reader=reader,
        tenant_id=TENANT,
        user_id=USER,
        project_access=grants if grants is not None else _Grants(),
        **kwargs,
    )
    return context, reader


class TestTheSourcesInOrder:
    def test_a_selection_outranks_every_other_source(self):
        context, reader = _resolve(
            [_Row("project-member", 4)],
            selected=("project-selected", "9"),
            pinned_project_id="project-pinned",
            pinned_revision_id="1",
            grants=_Grants(["project-selected"]),
        )
        assert context.available is True
        assert (context.project_id, context.revision_id, context.source) == (
            "project-selected",
            "9",
            CONTEXT_SOURCE_SELECTED,
        )
        # The chosen scope is not second-guessed by a membership read. What it *is* checked against
        # is the grant row, which outlives nothing and is the same read the Gateway authorizer makes
        # on every call - a selection stored under a membership that has gone is refused, not served.
        assert reader.queries == []

    def test_a_deployment_pin_is_honoured_without_a_membership_read(self):
        context, reader = _resolve(
            [_Row("project-member", 4)],
            pinned_project_id="project-pinned",
            pinned_revision_id="1",
        )
        assert context.source == CONTEXT_SOURCE_DEPLOYMENT_DEFAULT
        assert (context.project_id, context.revision_id) == ("project-pinned", "1")
        assert reader.queries == []

    def test_a_single_membership_row_is_the_context_when_nothing_is_chosen(self):
        context, reader = _resolve([_Row("project-member", 4)], grants=_Grants(["project-member"]))
        assert context.available is True
        assert context.source == CONTEXT_SOURCE_MEMBERSHIP
        assert context.project_id == "project-member"
        # The revision came off the same row the id came off.
        assert context.revision_id == "4"
        assert context.membership_count == 1
        assert reader.queries == [(TENANT, USER)]

    def test_a_selection_naming_nothing_is_a_fault_not_a_fallback(self):
        context, reader = _resolve([_Row("project-member", 4)], selected=(None, None))
        assert context.available is False
        assert context.refusal == REFUSAL_CONTEXT_UNRESOLVED
        assert context.source == CONTEXT_SOURCE_UNRESOLVED
        # It did not quietly fall through to the pin or to the membership read.
        assert reader.queries == []


class TestTheRefusals:
    def test_no_membership_row_is_named_as_such(self):
        context, reader = _resolve([])
        assert context.refusal == REFUSAL_MEMBERSHIP_REQUIRED
        assert context.membership_count == 0
        assert context.candidates == ()
        assert context.available is False
        assert "cubi/project_select" in context.detail
        assert reader.queries == [(TENANT, USER)]

    def test_several_rows_are_refused_rather_than_guessed(self):
        grants = _Grants(["project-a", "project-b"])
        context, reader = _resolve(
            [_Row("project-a", 1), _Row("project-b", 2)], grants=grants
        )
        assert context.refusal == REFUSAL_MEMBERSHIP_AMBIGUOUS
        assert context.project_id is None
        assert context.revision_id is None
        assert context.membership_count == 2
        assert context.candidates == ("project-a", "project-b")
        # Both rows were read for their grants; the membership read ran exactly once.
        assert grants.queries == [(TENANT, "project-a", USER), (TENANT, "project-b", USER)]
        assert reader.queries == [(TENANT, USER)]
        assert context.available is False

    def test_the_refusal_names_the_count_but_caps_the_ids_it_lists(self):
        rows = [_Row(f"project-{index}", index) for index in range(9)]
        context, _ = _resolve(rows, grants=_Grants([row.project_id for row in rows]))
        assert context.membership_count == 9
        assert context.candidates == tuple(f"project-{index}" for index in range(8))
        assert len(context.candidates) == 8
        assert context.detail.count("project-") == 8
        # The refusal still reads as an instruction, so the truncation cannot swallow it.
        assert ", ...)" in context.detail
        assert "cubi/project_select" in context.detail

    def test_a_transport_with_no_reader_says_so(self):
        context = resolve_project_context(tenant_id=TENANT, user_id=USER)
        assert context.refusal == REFUSAL_CONTEXT_UNRESOLVED
        assert context.membership_count is None
        assert "cubi/project_select" in context.detail

    def test_an_object_that_cannot_list_projects_is_not_treated_as_a_reader(self):
        class _NotAReader:
            def list_for_user(self):  # wrong arity: never called
                raise AssertionError("must not be reached")

        context = resolve_project_context(
            reader=_NotAReader(), tenant_id=TENANT, user_id=USER
        )
        assert context.refusal == REFUSAL_CONTEXT_UNRESOLVED

    def test_an_identity_without_a_tenant_or_user_cannot_be_resolved(self):
        for missing in ({"tenant_id": None}, {"user_id": ""}):
            kwargs = {"tenant_id": TENANT, "user_id": USER}
            kwargs.update(missing)
            context = resolve_project_context(reader=_Reader([_Row("p", 1)]), **kwargs)
            assert context.refusal == REFUSAL_CONTEXT_UNRESOLVED
            assert "tenant" in context.detail or "user" in context.detail

    def test_a_store_failure_is_a_refusal_and_never_an_empty_catalog(self):
        context, _ = _resolve([], raises=RuntimeError("connection reset"))
        assert context.refusal == REFUSAL_CONTEXT_UNRESOLVED
        assert "RuntimeError" in context.detail
        # The exception's own text - which can carry a DSN - is not repeated back.
        assert "connection reset" not in context.detail

    def test_a_grant_row_that_has_gone_removes_the_candidate(self):
        grants = _Grants([])
        context, _ = _resolve([_Row("project-member", 4)], grants=grants)
        assert context.refusal == REFUSAL_MEMBERSHIP_REQUIRED
        assert grants.queries == [(TENANT, "project-member", USER)]

    def test_a_listing_row_and_a_grant_row_disagree_narrowly(self):
        """One row granted, one not: the granted one is the only candidate, so it is the context."""

        context, _ = _resolve(
            [_Row("project-gone", 1), _Row("project-live", 2)],
            grants=_Grants(["project-live"]),
        )
        assert context.available is True
        assert (context.project_id, context.revision_id) == ("project-live", "2")
        assert context.membership_count == 1


class TestTheShapeOfTheRead:
    def test_a_global_admin_is_not_asked_for_a_grant_row(self):
        grants = _Grants([])
        context, _ = _resolve(
            [_Row("project-member", 4)], grants=grants, global_admin=True
        )
        assert context.available is True
        assert grants.queries == []

    def test_a_global_admin_with_no_row_is_still_refused(self):
        context, _ = _resolve([], grants=_Grants(), global_admin=True)
        assert context.refusal == REFUSAL_MEMBERSHIP_REQUIRED

    def test_blank_and_duplicate_rows_are_not_candidates(self):
        context, _ = _resolve(
            [_Row("   ", 1), _Row("project-a", 2), _Row("project-a", 2)],
            grants=_Grants(["project-a"]),
        )
        assert context.available is True
        assert context.project_id == "project-a"
        assert context.membership_count == 1

    def test_a_row_without_a_version_resolves_the_project_and_carries_nothing(self):
        context, _ = _resolve(
            [_Row("project-a", None), _Row("project-b", 7)],
            grants=_Grants(["project-a"]),
        )
        # project-b is not a candidate (no grant), so its revision must not travel to project-a.
        assert context.available is True
        assert (context.project_id, context.revision_id) == ("project-a", None)


class TestTheCanonicalConfigBuilder:
    """``build_server_config`` is what makes "unpinned" mean one thing on both transports."""

    def test_nothing_passed_is_an_absent_pin(self):
        config = build_server_config()
        assert (config.project_id, config.revision_id, config.credential) == (None, None, None)

    def test_blank_values_are_not_pins(self):
        config = build_server_config(project_id="   ", revision_id="", credential=None)
        assert config.project_id is None
        assert config.revision_id is None
        # A whitespace pin would have been honoured as a real project and produced exactly the
        # ambiguous zero-tool catalog this unit removes.
        assert resolve_project_context(
            pinned_project_id=config.project_id, reader=_Reader([_Row("p", 1)])
        ).source == CONTEXT_SOURCE_UNRESOLVED

    def test_surrounding_space_is_trimmed_rather_than_rejected(self):
        config = build_server_config(project_id=" project-1 ", revision_id=" 3 ")
        assert (config.project_id, config.revision_id) == ("project-1", "3")

    def test_a_non_bearer_credential_is_refused_at_construction(self):
        with pytest.raises(ValueError, match="MCP_CREDENTIAL_MUST_BE_A_BEARER_TOKEN"):
            build_server_config(credential="sess_1234")


class _StubAuthenticator:
    """Resolves one identity and admits every scope, like a bearer that holds them."""

    def __init__(self, identity: MCPAuthenticatedIdentity) -> None:
        self.identity = identity

    def resolve(self, token):
        return self.identity

    def require_scope(self, identity, scope):
        return None

    def status(self, token):
        return {"authenticated": True}


def _identity(**kwargs) -> MCPAuthenticatedIdentity:
    fields = {
        "user_id": USER,
        "tenant_id": TENANT,
        "roles": frozenset({"planner"}),
        "account_type": "pro_user",
        "scope_key": "mcp-token-hash",
    }
    fields.update(kwargs)
    return MCPAuthenticatedIdentity(**fields)


class TestTheServerCarriesTheResolution:
    """The refusal reaches a connector as a named error, and the grant path is untouched."""

    def test_a_refused_context_never_reaches_the_gateway(self):
        calls: list[object] = []

        class _NeverGateway:
            def __getattr__(self, name):
                calls.append(name)
                raise AssertionError(f"the surface was used: {name}")

        server = MCPServer(
            gateway=_NeverGateway(),
            config=build_server_config(),
            authenticator=_StubAuthenticator(_identity()),
            project_access=_Grants([]),
            project_reader=_Reader([]),
        )
        context_refused = server._project_context(_identity())
        assert context_refused.refusal == REFUSAL_MEMBERSHIP_REQUIRED
        with pytest.raises(Exception) as raised:
            server._require_project_context(_identity())
        assert calls == [], "refusing a context still touched the capability surface"
        assert raised.value.to_dict()["data"]["refusal"] == REFUSAL_MEMBERSHIP_REQUIRED

    def test_the_resolved_context_is_what_the_principal_carries(self):
        server = MCPServer(
            gateway=object(),
            config=build_server_config(),
            authenticator=_StubAuthenticator(_identity()),
            project_access=_Grants(["project-member"]),
            project_reader=_Reader([_Row("project-member", 12)]),
        )
        session = server._get_session(_identity())
        assert session.principal.project_id == "project-member"
        assert session.principal.revision_id == "12"
        # Identity still comes only from the authenticator: no default user, no default role.
        assert session.principal.subject_id == USER
        assert session.principal.active_context == "personal"

    def test_a_pinned_server_never_reads_the_reader(self):
        reader = _Reader([_Row("project-member", 1)])
        server = MCPServer(
            gateway=object(),
            config=build_server_config(project_id="project-pinned"),
            authenticator=_StubAuthenticator(_identity()),
            project_access=_Grants(["project-member", "project-pinned"]),
            project_reader=reader,
        )
        session = server._get_session(_identity())
        assert session.principal.project_id == "project-pinned"
        assert reader.queries == []

    def test_the_context_dataclass_defaults_to_unavailable(self):
        assert MCPProjectContext().available is False

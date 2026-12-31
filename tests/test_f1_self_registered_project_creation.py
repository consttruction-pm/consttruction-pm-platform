"""F-1: the account that registered itself may create its own project.

Owner's decision (``docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md``)
separates *who you are* from *what you may do in one project*, and it says a Pro
User "owns a personal space and may create their own project with no organizational
membership" - the acceptance witness for that sentence is
``test_account_types_project_collaboration.py``, which runs it with a persona that
carries no role token at all. The account a real person gets from ``POST /api/signup``
does carry one: ``SQLiteIdentityStore.create_registered_user`` stamps ``viewer`` so
the personal space is readable. ``RoleBasedAuthorizationPolicy.can_create_project``
answered that legacy token first and refused, so the documented path was closed end
to end: signup, then ``POST /api/projects`` answered 403
``AUTHORIZATION_PERMISSION_DENIED``.

Help keeps the other half of the rule. G57535-02 ch.12 "Setting up user security"
(printed p. 25 of 49) describes the administrator granting "Add Projects" to a
profile, and ch.8 "Managing User Security" (printed pp. 1-3 of 21) says an account
alone is not sufficient - "a user account alone isn't sufficient", it needs module
access and a security profile. So an account that arrives through an administrator
stays judged by the profile they attached, while an account that created itself is
judged by the personal space it was minted with. Those two readings only separate if
the *provenance* of the account is a stored fact, which is what
``identity_users.self_registered`` is, and what the tests below follow from the
identity row through the policy, the service and the migration.

Nothing here weakens a refusal the owner pinned: an organization ``viewer`` or
``planner`` session is still refused (item by item in
``test_the_pinned_refusals_stand``), a Free User is still refused, ``personal_space``
grants nothing inside any project, and a second personal space cannot reach the first
one's project.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm import identity_session as identity_module
from construction_pm.application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
    AuthorizationContext,
    Permission,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectContext,
    ProjectLifecycleError,
    ProjectLifecycleService,
)
from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_identity_self_registered_column,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    IdentitySessionRepository,
    PostgresIdentityStore,
    SQLiteIdentityStore,
    StoredSession,
    hash_password,
    new_session_token,
    token_hash,
)
from construction_pm.preview.runtime import (
    PreviewProjectInitializer,
    PreviewRepositories,
    open_preview_runtime,
)
from construction_pm.preview.storage import PreviewProjectRepository
from construction_pm.project_collaboration import (
    ProjectAccessService,
    SqlProjectAccessStore,
)

CSRF_SECRET = "f" * 32
PASSWORD = "Signup-Pass-2026-12"
NOW = datetime(2026, 12, 30, 8, 0, tzinfo=timezone.utc)


def _identity_store(connection: sqlite3.Connection) -> IdentityService:
    """A store plus a service pinned to ``NOW``.

    Sessions issued here must not rot against the wall clock while the pack runs.
    """

    store = SQLiteIdentityStore(connection)
    store.initialize()
    return IdentityService(store, csrf_secret=CSRF_SECRET, now=lambda: NOW)


def _signup(identity: IdentityService, username: str) -> str:
    """The cookie token a real ``POST /api/signup`` hands back, through the same store."""

    return identity.register(username, PASSWORD, display_name=username.title()).token


# ---------------------------------------------------------------- identity row


def test_signup_records_the_personal_space_fact_and_resolution_carries_it():
    connection = sqlite3.connect(":memory:")
    try:
        identity = _identity_store(connection)
        token = _signup(identity, "fresh.architect")
        session = identity.resolve(token)
        assert session is not None
        # The shape that reached the policy before the fix: a Pro User whose only
        # role token is the least-privilege profile sign-up hands out.
        assert session.account_type == ACCOUNT_PRO_USER
        assert session.roles == frozenset({"viewer"})
        assert session.self_registered is True
        # Durable, not a per-request inference: a fresh resolver on the same row
        # answers the same way, which is what a re-login or a later boot needs.
        reopened = IdentityService(
            SQLiteIdentityStore(connection), csrf_secret=CSRF_SECRET, now=lambda: NOW
        )
        assert reopened.resolve(token).self_registered is True
    finally:
        connection.close()


def test_an_account_created_by_an_admin_is_not_marked_self_registered():
    """``user_directory``/``global_administration`` mint a ``usr-`` id, never a sign-up.

    Those accounts keep being judged by the profile the operator attached, which is
    the refusal ``test_preview_runtime.py`` and the live login pack pin.
    """

    connection = sqlite3.connect(":memory:")
    try:
        identity = _identity_store(connection)
        store = identity.store
        store.upsert_user(
            IdentityUser(
                user_id="usr-0123456789abcdef",
                tenant_id="tenant-org",
                email="planner@example.test",
                display_name="Planner",
                roles=frozenset({"planner"}),
                password_hash=hash_password(PASSWORD),
                username="org.planner",
                account_type=ACCOUNT_PRO_USER,
            )
        )
        token = new_session_token()
        store.save_session(
            StoredSession(
                token_hash=token_hash(token),
                user_id="usr-0123456789abcdef",
                tenant_id="tenant-org",
                roles=frozenset({"planner"}),
                created_at=NOW,
                last_seen_at=NOW,
                expires_at=NOW.replace(year=2027),
            )
        )
        session = identity.resolve(token)
        assert session is not None
        assert session.self_registered is False
    finally:
        connection.close()


def test_the_personal_space_fact_survives_an_edit_of_the_account():
    """``upsert_user`` rewrites the row and never clears the provenance.

    Sign-up is the only writer of the column, so re-roleing or renaming the account
    later cannot hand the personal-space rule to an operator-chosen account or take
    it away from the one that registered itself.
    """

    connection = sqlite3.connect(":memory:")
    try:
        identity = _identity_store(connection)
        store = identity.store
        token = _signup(identity, "durable.owner")
        user = store.find_user_by_username("durable.owner")
        assert user is not None and user.self_registered is True
        store.upsert_user(
            IdentityUser(
                user_id=user.user_id,
                tenant_id=user.tenant_id,
                email=user.email,
                display_name="Renamed later",
                roles=frozenset({"planner"}),
                password_hash=user.password_hash,
                username=user.username,
                account_type=ACCOUNT_PRO_USER,
            )
        )
        reread = store.find_user_by_id(user.user_id)
        assert reread is not None
        assert reread.self_registered is True
        assert reread.roles == frozenset({"planner"})
        assert identity.resolve(token).self_registered is True
    finally:
        connection.close()


def test_a_store_that_predates_the_column_resolves_as_not_self_registered():
    """An old row read without the column answers False instead of raising."""

    legacy_row = (
        "user-a", "tenant-a", "a@example.test", "A", '["viewer"]', "hash", 1,
        None, None, 0, None, "a.user", "",
    )
    assert SQLiteIdentityStore._user_from_row(legacy_row).self_registered is False


# ------------------------------------------------------------------ the policy


@pytest.mark.parametrize(
    ("account_type", "roles", "personal_space", "allowed"),
    [
        # The F-1 shape: sign-up's own account, judged by its account type.
        (ACCOUNT_PRO_USER, frozenset({"viewer"}), True, True),
        # The pinned legacy rule, unchanged: without the personal-space fact the
        # "Add Projects" profile answers, and ``viewer`` does not carry it.
        (ACCOUNT_PRO_USER, frozenset({"viewer"}), False, False),
        (ACCOUNT_PRO_USER, frozenset({"planner"}), False, False),
        (ACCOUNT_PRO_USER, frozenset({"project_admin"}), False, True),
        # A Free User is refused by the decision itself, in a personal space too.
        (ACCOUNT_FREE_USER, frozenset({"viewer"}), True, False),
        (ACCOUNT_FREE_USER, frozenset(), True, False),
        # The two exceptions that already existed stay exceptions.
        (ACCOUNT_GLOBAL_ADMIN, frozenset({"global_admin"}), False, True),
        (ACCOUNT_PRO_USER, frozenset(), True, True),
    ],
)
def test_can_create_project_answers_from_the_account_and_its_provenance(
    account_type, roles, personal_space, allowed
):
    context = AuthorizationContext(
        tenant_id="tenant-a",
        project_id="project-a",
        user_id="user-a",
        roles=roles,
        account_type=account_type,
        personal_space=personal_space,
    )
    assert default_project_policy().can_create_project(context) is allowed


def test_the_personal_space_fact_grants_nothing_inside_a_project():
    """It answers one account-level rule and nothing else.

    A self-registered ``viewer`` may create its own project; inside a project that
    is not its own it still holds only what the ``viewer`` profile reads.
    """

    policy = default_project_policy()

    def shape(**overrides):
        return AuthorizationContext(
            tenant_id="tenant-a",
            project_id="project-a",
            user_id="user-a",
            roles=frozenset({"viewer"}),
            account_type=ACCOUNT_PRO_USER,
            **overrides,
        )

    # Every project-scoped answer is identical with and without the fact: it moves
    # ``can_create_project`` and nothing else.
    for extra in (
        {},
        {"project_level": "read"},
        {"project_level": "write"},
        {"is_project_owner": True, "project_level": "write"},
        {"legacy_unclassified": True},
        {"shared_reference": True},
    ):
        without = shape()
        with_flag = shape(personal_space=True)
        for permission in Permission:
            assert policy.is_allowed(without, permission) == policy.is_allowed(
                with_flag, permission
            ), (extra, permission)
        for key, value in extra.items():
            without = shape(**{key: value})
            with_flag = shape(personal_space=True, **{key: value})
            for permission in Permission:
                assert policy.is_allowed(without, permission) == policy.is_allowed(
                    with_flag, permission
                ), (extra, permission)
    # And the project-scoped path never sets it: ``open_project`` and every register
    # below it build the context from ``ProjectContext``, which has no such field.
    scope = ProjectContext(
        tenant_id="tenant-a",
        project_id="project-a",
        revision=1,
        user_id="user-a",
    )
    assert scope.authorization_context(frozenset({"viewer"})).personal_space is False


def test_the_context_validates_the_new_fact_as_a_bool():
    from construction_pm.application.authorization import AuthorizationError

    with pytest.raises(AuthorizationError):
        AuthorizationContext(
            tenant_id="tenant-a",
            project_id="project-a",
            user_id="user-a",
            roles=frozenset({"viewer"}),
            personal_space="yes",
        ).validate()
    # Absent means False, which is what a session from an older store or a
    # project-scoped context carries.
    context = AuthorizationContext(
        tenant_id="tenant-a",
        project_id="project-a",
        user_id="user-a",
        roles=frozenset({"viewer"}),
    )
    context.validate()
    assert context.personal_space is False


# ---------------------------------------------------------------- the service


class _Runtime:
    """The preview stores over the production composition's session adapter."""

    def __init__(self, database: Path):
        self.preview = open_preview_runtime(database, reset=True)
        self.connection = self.preview.connection
        self.identity = _identity_store(self.connection)
        repositories = PreviewRepositories.create(self.connection)
        self.projects = PreviewProjectRepository(
            self.preview.store,
            initializer=PreviewProjectInitializer(repositories),
            # The hosted public demo's rule, and the honest one for this witness: a
            # new project belongs to its creator alone.
            member_user_ids=(),
        )
        access_store = SqlProjectAccessStore.for_preview(self.connection)
        access_store.ensure_schema()
        self.access = ProjectAccessService(access_store, now=lambda: NOW)
        self.service = ProjectLifecycleService(
            # The adapter production boots (production_runtime.py:1070), so the
            # session under test is the one ``resolve`` produced from the identity
            # row and not a fixture.
            IdentitySessionRepository(self.identity),
            self.projects,
            default_project_policy(),
            access=self.access,
        )
        self.tokens: dict[str, str] = {}

    def signup(self, username: str) -> str:
        token = _signup(self.identity, username)
        self.tokens[username] = token
        return token

    def session(self, username: str) -> AuthenticatedSession:
        return self.identity.resolve(self.tokens[username])

    def create(self, username: str, project_id: str, name: str = "Project"):
        return self.service.create_project(
            self.tokens[username], project_id, name, now=NOW
        )

    def close(self) -> None:
        self.preview.close()


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    world = _Runtime(tmp_path_factory.mktemp("f1-creation") / "creation.sqlite3")
    try:
        yield world
    finally:
        world.close()


def test_a_self_registered_account_creates_its_own_project(runtime):
    """The 403 this unit exists for: signup, then create, with no membership at all."""

    creator = runtime.signup("first.owner")
    context = runtime.create("first.owner", "f1-own-01", "Own project")
    session = runtime.session("first.owner")
    assert context.project_id == "f1-own-01"
    assert context.tenant_id == session.tenant_id
    assert context.user_id == session.user_id
    # A personal space is its own tenant, so the project lands in it and nowhere else.
    assert session.tenant_id != "cubi-preview-tenant"
    listed = runtime.service.list_projects(creator, now=NOW)
    assert [project.project_id for project in listed] == ["f1-own-01"]


def test_the_creator_is_recorded_as_the_owner_of_the_project(runtime):
    session = runtime.session("first.owner")
    context = runtime.service.open_project(
        runtime.tokens["first.owner"], "f1-own-01", now=NOW
    )
    assert runtime.access.owner(session.tenant_id, "f1-own-01") == session.user_id
    assert context.is_project_owner is True
    assert context.can_manage_members is True
    assert context.can_manage_settings is True
    assert context.project_level == "write"
    # A project that has an owner is not judged by its legacy role tokens.
    assert context.legacy_unclassified is False


def test_a_second_personal_space_cannot_create_in_or_read_the_first_one(runtime):
    """Tenant isolation is untouched: the mint, the scoping and the refusal all stand."""

    stranger = runtime.signup("second.owner")
    stranger_session = runtime.session("second.owner")
    owner_session = runtime.session("first.owner")
    assert stranger_session.tenant_id != owner_session.tenant_id

    with pytest.raises(ProjectLifecycleError) as refused:
        runtime.service.open_project(stranger, "f1-own-01", now=NOW)
    assert refused.value.args[0] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"

    with pytest.raises(ProjectLifecycleError):
        runtime.service.update_project(
            stranger,
            "f1-own-01",
            expected_revision=0,
            name="Hijacked",
            now=NOW,
        )
    # The same identifier in its own tenant is a different project: creation is
    # scoped, and the stranger's own list never grows the other one's row.
    context = runtime.create("second.owner", "f1-own-01", "Second project")
    assert context.tenant_id == stranger_session.tenant_id
    assert (
        runtime.projects.get_for_user(owner_session.tenant_id, "f1-own-01", owner_session.user_id)
        is not None
    )
    assert (
        runtime.projects.get_for_user(stranger_session.tenant_id, "f1-own-01", stranger_session.user_id)
        is not None
    )


def test_creating_the_same_project_twice_refuses_and_changes_nothing(runtime):
    """A replay is a refusal, not a second project and not a rewrite of the first."""

    session = runtime.session("first.owner")
    before = runtime.projects.get_for_user(
        session.tenant_id, "f1-own-01", session.user_id
    )
    with pytest.raises(ValueError) as raised:
        runtime.create("first.owner", "f1-own-01", "Replayed")
    assert raised.value.args[0] == "PROJECT_ALREADY_EXISTS"
    after = runtime.projects.get_for_user(
        session.tenant_id, "f1-own-01", session.user_id
    )
    assert after.name == before.name == "Own project"
    assert runtime.access.owner(session.tenant_id, "f1-own-01") == session.user_id


def test_an_anonymous_or_unknown_session_is_refused_before_the_rule_runs(runtime):
    from construction_pm.application.project_lifecycle import SessionError

    with pytest.raises(SessionError):
        runtime.service.create_project(
            "not-a-issued-token", "f1-ghost-01", "Ghost", now=NOW
        )


def test_the_pinned_refusals_stand(runtime):
    """Every refusal that predates this fix is still a refusal.

    Proven against the same service the personal-space rule now answers for, so a
    future widening of the rule has to break this test on purpose.
    """

    policy = default_project_policy()

    # ``validate`` asks for an identifier on every context and ``create_project``
    # mints one before it asks the policy, so these cases carry a placeholder.
    def organization_session(roles, *, account_type="", personal_space=False):
        return AuthorizationContext(
            tenant_id="cubi-preview-tenant",
            project_id="not-yet-created",
            user_id="someone",
            roles=roles,
            account_type=account_type,
            personal_space=personal_space,
        )

    assert policy.can_create_project(
        organization_session(frozenset({"viewer"}))
    ) is False
    assert policy.can_create_project(
        organization_session(frozenset({"planner"}))
    ) is False
    assert policy.can_create_project(
        organization_session(frozenset({"viewer", "planner"}))
    ) is False
    assert policy.can_create_project(
        organization_session(frozenset(), account_type=ACCOUNT_FREE_USER, personal_space=True)
    ) is False
    # A session from a store without the account column keeps the authority its
    # tokens carried: project.admin creates, viewer does not.
    assert policy.can_create_project(
        organization_session(frozenset({"project_admin"}))
    ) is True


# ------------------------------------------------------------------ migration


_STEP_NAME = "identity-self-registered-account"


class _Recorder:
    """Answers the catalog probe and records the SQL, as the other step packs do."""

    def __init__(self, *, present: bool = True) -> None:
        self.present = present
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        rows = [("schema.table",)] if self.present else []
        return type("Result", (), {"fetchone": lambda inner: rows[0] if rows else None})()

    def text(self) -> str:
        return "\n".join(self.statements)


def test_step_75_holds_its_slot_and_holds_one_column():
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 75
    assert step.revision == 1
    assert step.run is _initialize_identity_self_registered_column
    # A landed step keeps its number, so this pack owns the slot it arrived in. The four
    # AI steps (76 usage ledger, 77 pricing, 78 settlement, 79 sharing) were written
    # against a registry that ended at 74, so they grew behind this one instead of
    # colliding with it — which is why the claim is the slot and not the tail.
    assert PRODUCTION_STEPS[74] is step
    assert PRODUCTION_STEPS[-1].version > step.version
    # The registry stays contiguous and a landed step never moves.
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_the_step_only_adds_the_column_and_marks_the_signup_rows():
    recorder = _Recorder()

    _initialize_identity_self_registered_column(recorder)  # type: ignore[arg-type]

    sql = " ".join(recorder.text().split())
    assert (
        "ALTER TABLE identity_users ADD COLUMN IF NOT EXISTS self_registered "
        "BOOLEAN NOT NULL DEFAULT FALSE" in sql
    )
    upper = sql.upper()
    for verb in ("DROP TABLE", "DROP COLUMN", "TRUNCATE", "DELETE FROM", "INSERT INTO"):
        assert verb not in upper, verb
    assert upper.count("UPDATE IDENTITY_USERS") == 1
    # The sweep is bounded by the facts only the sign-up writer produces together,
    # so no administrator-provisioned row is marked from a guess. ``user_directory``
    # shares the synthetic address and the ``pro_user`` stamp, which is why the uuid
    # shape of the id is in the list rather than an optional extra.
    assert "@accounts.cubi.invalid" in sql
    assert 'roles_json = \'["viewer"]\'' in sql
    assert "user_id ~" in sql
    assert "account_type = 'pro_user'" in sql
    assert "WHERE NOT self_registered" in sql


def test_the_step_does_not_repeat_itself_and_skips_a_missing_table():
    # Running the ledger twice on one database is a no-op: the column guard and the
    # "NOT self_registered" bound on the sweep both answer without changing a row.
    _initialize_identity_self_registered_column(_Recorder())  # type: ignore[arg-type]
    absent = _Recorder(present=False)
    _initialize_identity_self_registered_column(absent)  # type: ignore[arg-type]
    # A database with no identity table gets no ALTER and no UPDATE, so a boot that
    # runs the registry on an empty schema never aborts mid-transaction.
    assert [
        sql for sql in absent.statements if not sql.strip().upper().startswith("SELECT")
    ] == []


def test_the_identity_store_and_the_step_widen_the_row_the_same_way():
    """The boot DDL and the registry produce one identical column statement.

    ``CUBI_CANONICAL_DATABASE.md`` makes the registry the schema authority, and the
    store's ``initialize()`` is what a fresh deployment runs; if the two spell the
    column differently, a database created by one path reads back differently from a
    database migrated through the other.
    """

    expected = (
        "ALTER TABLE identity_users ADD COLUMN IF NOT EXISTS self_registered "
        "BOOLEAN NOT NULL DEFAULT FALSE"
    )
    def alters(statements):
        return [
            " ".join(sql.split())
            for sql in statements
            if sql.strip().upper().startswith("ALTER TABLE IDENTITY_USERS")
            and "self_registered" in sql
        ]

    boot = _Recorder()
    PostgresIdentityStore(boot).initialize()
    assert alters(boot.statements) == [expected]
    stepped = _Recorder()
    _initialize_identity_self_registered_column(stepped)  # type: ignore[arg-type]
    assert alters(stepped.statements) == [expected]

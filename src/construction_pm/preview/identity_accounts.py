"""The preview's demo identities as real account rows in the identity directory.

Admin > Users (G57530-01 pp. 73-76) lists the accounts of the environment and is the only
surface that shows which product each account may enter (Module Access, p. 60) and how many
hold each one (Count, p. 74). The window reads ``identity_users`` joined to
``user_directory_extras`` and ``user_module_access`` - :mod:`construction_pm.user_directory`
states the rows live in the identity table "without inventing a second access model".

The preview composition signed reviewers in as six personas that existed only in memory
(``storage.PreviewSessionRepository.create``: "no password or production identity"), while those
same personas were already project members, already carried an account type, and were already the
``current_user_id`` the window itself reports. Measured on a fresh preview database the route
answered ``200`` with ``users: []``, zero for both module counts, and no row for the signed-in
account, so the entitlement state of the people a reviewer signs in as was invisible and
unmanageable. The same route's write path created and listed an account correctly, and a viewer
persona still read the directory with ``can_edit_users: false`` - which is what locates the gap
in the seed rather than in the wiring or the permission gate.

This module closes that gap by projecting each demo persona into the directory the window reads.
It is deliberately not a second source of truth:

* every field is derived from ``storage.DEMO_USERS`` - the login name is the persona id, the
  personal name is its English label, the account type and the role tokens are the persona's own
  - so no persona gains an entitlement it does not already hold;
* Engineering is granted to every persona except the Free User, because ``storage.py`` states the
  Free User "has no entry into the Engineering environment", and Enterprise is granted exactly to
  the persona whose roles carry the legacy Enterprise-admin synonym that the one synonym table
  resolves to the project-admin authority (CUBI-ARCH-ROLE-001);
* ``password_hash`` is written empty, which is not a blank password: ``verify_password`` requires
  a self-describing ``scrypt$N$r$p$salt$digest`` string and returns ``False`` for anything else, so
  these rows authenticate nobody. Preview sign-in stays the in-memory persona it was;
* no demo persona holds ``global_admin``, so no seeded row is the platform owner and none is
  reported ``protected`` - the window can manage every account it lists;
* the extras row marks All Resource Access instead of applying p. 58's new-account default, because
  an unchecked box with no node is ``MODE_NONE`` to :func:`resolve_resource_access`, and these
  personas reached the environment through no row at all. The seed describes accounts, it does not
  disarm them;
* an account row that already exists for the tenant is left exactly as it is, so an administrator
  who renamed, deactivated or re-granted one of these accounts wins over the projection, and -
  because the projection also records which personas it ran for - an account removed through the
  window is not resurrected on the next open.

It is called from ``seed_database`` and from ``open_preview_runtime``, the same idempotent pair
``ensure_reference_projects`` uses, so a preview database created before this feature gains the
accounts on next open without a seed-version bump or a reset.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Iterable

from construction_pm.application.authorization import (
    ACCOUNT_FREE_USER,
    ENGINEERING_ADMIN_ROLES,
    LEGACY_ENTERPRISE_ROLE_TOKENS,
)
from construction_pm.security_privileges import MODULE_KEYS
from construction_pm.security_profiles import SecurityProfileStore
from construction_pm.user_directory import ACCOUNT_EMAIL_DOMAIN, UserDirectoryStore

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids importing runtime at import time
    from construction_pm.preview.runtime import PreviewRepositories

# The author recorded on the seeded rows. It is not a persona: these rows were not written by a
# person through the Users window, and stamping a demo id as the author would make an account look
# like it had edited itself. ``updated_by`` on the extras and module rows is the only place it
# appears; it is never a directory row.
SEED_ACTOR_ID = "preview-identity-seed"

# ``preview_meta`` already records the preview database's own state (its seed version), so the
# projection records which personas it has run for here rather than re-deriving it from the rows.
# That distinction is the point: an account removed through the Users window is gone from
# ``identity_users`` but stays in the marker, so the next open does not resurrect it. One row per
# tenant, because which accounts a projection has run for is a fact about one tenant's directory.
SEED_MARKER_KEY = "identity-directory-seed"


def marker_key(tenant_id: str) -> str:
    """The ``preview_meta`` row that records this tenant's projected personas."""

    return f"{SEED_MARKER_KEY}:{tenant_id}"


# Which persona earns the Enterprise module: the one whose roles carry the legacy
# Enterprise-admin synonym of the project-admin authority. The token is read out of
# ``LEGACY_ENTERPRISE_ROLE_TOKENS`` rather than written here, because that table is the one
# place the legacy vocabulary lives (application/authorization.py:389) and
# ``tests/test_role_architecture_guards_v26.py`` refuses any other module that names it -
# CUBI-ARCH-ROLE-001 makes Enterprise a reporting surface reached by an Engineering authority,
# so a second module spelling the token would be a second authority deciding who may enter it.
ENTERPRISE_ADMIN_TOKENS = frozenset(
    legacy
    for legacy, engineering in LEGACY_ENTERPRISE_ROLE_TOKENS.items()
    if engineering in ENGINEERING_ADMIN_ROLES
)
ENGINEERING_MODULE = "engineering"
ENTERPRISE_MODULE = "enterprise"


@dataclass(frozen=True)
class DemoAccount:
    """One directory row the preview ships, derived from a demo persona."""

    user_id: str
    login_name: str
    personal_name: str
    email: str
    account_type: str
    roles: tuple[str, ...]
    modules: tuple[str, ...]


def demo_accounts(personas: Iterable[object]) -> tuple[DemoAccount, ...]:
    """Project demo personas into directory rows, keeping the personas' declared order.

    ``personas`` is any iterable of objects carrying ``user_id``, ``label_en``, ``roles`` and
    ``account_type`` - in practice ``storage.DEMO_USERS``. Nothing here invents a field: a Free
    User holds no module at all, and the Enterprise grant follows the persona's own
    ``enterprise_admin`` token.
    """

    rows: list[DemoAccount] = []
    for persona in personas:
        user_id = str(getattr(persona, "user_id", "") or "").strip()
        if not user_id:
            continue
        roles = frozenset(str(token) for token in (getattr(persona, "roles", ()) or ()))
        account_type = str(getattr(persona, "account_type", "") or "").strip()
        if account_type == ACCOUNT_FREE_USER:
            modules: tuple[str, ...] = ()
        elif roles & ENTERPRISE_ADMIN_TOKENS:
            modules = (ENGINEERING_MODULE, ENTERPRISE_MODULE)
        else:
            modules = (ENGINEERING_MODULE,)
        personal_name = str(getattr(persona, "label_en", "") or "").strip() or user_id
        rows.append(
            DemoAccount(
                user_id=user_id,
                login_name=user_id,
                personal_name=personal_name,
                # The same synthetic-address convention the window uses for an account created
                # without an email (UserDirectoryService.create_user), so a seeded row is not
                # distinguishable from one an administrator added by its key shape.
                email=f"{user_id}@{ACCOUNT_EMAIL_DOMAIN}",
                account_type=account_type,
                roles=tuple(sorted(roles)),
                modules=modules,
            )
        )
    return tuple(rows)


def ensure_identity_accounts(
    repositories: "PreviewRepositories",
    *,
    tenant_id: str,
    personas: Iterable[object],
    when: datetime | None = None,
    actor_id: str = SEED_ACTOR_ID,
) -> tuple[str, ...]:
    """Write a directory row for every persona that has none; return the ids it created.

    Idempotent and non-destructive in three ways. An existing ``identity_users`` row for the
    tenant is left untouched, including its extras and module rows, because that row is what an
    administrator maintains through the window. The personas already projected are remembered per
    tenant in ``preview_meta``, so an account deliberately removed through the window is not
    resurrected on the next open. Nothing outside these rows is read or written.
    """

    directory = repositories.user_directory
    profiles = repositories.security_profiles
    connection = directory.connection
    projected = _read_marker(connection, tenant_id)
    present = {
        str(row[0])
        for row in connection.execute(
            "SELECT user_id FROM identity_users WHERE tenant_id = ?", (tenant_id,)
        ).fetchall()
    }
    stamp = when or datetime.now(timezone.utc)
    created: list[str] = []
    for account in demo_accounts(personas):
        if account.user_id in present or account.user_id in projected:
            continue
        try:
            _write_account(
                directory, profiles, account, tenant_id=tenant_id, stamp=stamp,
                actor_id=actor_id,
            )
        except Exception:
            # One account's rows are one unit: a half-written directory row would list an
            # account whose Module Access or extras are missing, which is worse than the gap
            # this seed exists to close.
            directory.rollback()
            raise
        projected.add(account.user_id)
        _write_marker(connection, tenant_id, projected)
        directory.commit()
        created.append(account.user_id)
    return tuple(created)


def _read_marker(connection: object, tenant_id: str) -> set[str]:
    """The personas a previous open already projected, empty for a database that predates them."""

    table = connection.execute(  # type: ignore[attr-defined]
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='preview_meta'"
    ).fetchone()
    if table is None:
        return set()
    row = connection.execute(  # type: ignore[attr-defined]
        "SELECT value FROM preview_meta WHERE key = ?", (marker_key(tenant_id),)
    ).fetchone()
    if row is None:
        return set()
    return {token.strip() for token in str(row[0] or "").split(",") if token.strip()}


def _write_marker(connection: object, tenant_id: str, user_ids: set[str]) -> None:
    # The same additive shape ``storage._set_meta`` uses for the preview's own bookkeeping,
    # written here so the projection also works against a database opened directly.
    connection.execute(  # type: ignore[attr-defined]
        "CREATE TABLE IF NOT EXISTS preview_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    connection.execute(  # type: ignore[attr-defined]
        "INSERT INTO preview_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (marker_key(tenant_id), ",".join(sorted(user_ids))),
    )


def _write_account(
    directory: UserDirectoryStore,
    profiles: SecurityProfileStore,
    account: DemoAccount,
    *,
    tenant_id: str,
    stamp: datetime,
    actor_id: str,
) -> None:
    directory.insert_account(
        user_id=account.user_id,
        tenant_id=tenant_id,
        login_name=account.login_name,
        personal_name=account.personal_name,
        email=account.email,
        # Not a blank password: see the module docstring. ``verify_password`` needs the
        # six-part scrypt encoding, so an empty stored value authenticates nobody.
        password_hash="",
        when=stamp,
        account_type=account.account_type,
        roles=account.roles,
    )
    directory.upsert_extras(
        tenant_id=tenant_id,
        user_id=account.user_id,
        office_phone="",
        calendar_resource_id="",
        # Not p. 58's new-account default. p. 58 makes "unchecked box, no node" the starting state
        # of an account the administrator has just created through this window, and
        # ``resolve_resource_access`` honours that literally: such a row answers ``MODE_NONE``, and
        # every resource write behind it is refused ``RESOURCE_SECURITY_NO_ACCESS``. These personas
        # had no row at all, which the resolver reports as unconfigured and lets reach everything.
        # Writing the new-account default here would therefore have stripped resource access from
        # every reviewer identity - measured, not theorised: three suites that drive the preview's
        # resource master went from 200 to 403 the moment this row said ``False``. Marking All
        # Resource Access (p. 59: "Enable or disable resource security for the user") is the value
        # that states what these accounts can already do, so the directory agrees with the grant
        # instead of silently narrowing it.
        resource_all_access=True,
        resource_nodes=(),
        actor_id=actor_id,
        when=stamp,
    )
    # One row per module, marked or unmarked, exactly as the window's Add writes them
    # (``create_user`` loops ``MODULE_KEYS`` rather than storing only grants), so the Module
    # Access checkboxes read back what the seed claimed.
    for module_key in MODULE_KEYS:
        profiles.set_module_access(
            tenant_id=tenant_id,
            user_id=account.user_id,
            module_key=module_key,
            granted=module_key in account.modules,
            actor_id=actor_id,
            when=_iso(stamp),
        )


def _iso(value: datetime) -> str:
    """The module-access rows' timestamp spelling: ISO-8601 UTC to the second, which is what
    ``SecurityProfileStore`` records for the rows the Users window itself writes."""

    moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


__all__ = [
    "DemoAccount",
    "ENGINEERING_MODULE",
    "ENTERPRISE_ADMIN_TOKENS",
    "ENTERPRISE_MODULE",
    "SEED_ACTOR_ID",
    "SEED_MARKER_KEY",
    "demo_accounts",
    "ensure_identity_accounts",
    "marker_key",
]

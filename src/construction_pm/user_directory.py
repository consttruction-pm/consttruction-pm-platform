"""Admin > Users: the P6 v26 Users window over the real account rows.

Implements *Admin, Users* as *Primavera P6 Professional Administration Guide*
G57530-01 Chapter 8 defines it (PDF pp. 58-78):

* a user account alone is not enough - it needs module access and a security
  profile ("a user account requires access to modules, and to be assigned
  security profiles", p. 58);
* **Login names** are 1-255 characters (p. 59);
* **password rules** follow the Admin Preferences policy toggle: with
  "Enable Password Policy" cleared a password is 1-20 characters, with it
  selected it is at least 8 characters with one alpha and one numeric
  (p. 59, restated on the Password dialog notes on p. 75);
* the Add dialog and the Password dialog both ask for the credential **twice**
  ("Enter new password, and Confirm new password", G57535-02 pp. 493 and 495, and
  the dialogs on G57530-01 pp. 73 and 75): a request that names the confirmation
  has to name the same value, and the refusal never repeats either entry;
* **General tab**: login name, personal name, Password button, and the resource
  linked to the personal calendar (p. 59, p. 73);
* **Contact tab**: email address and office phone (p. 73);
* **Global Access tab**: the global security profile plus resource security -
  "By default, new users do not have access to resources", All Resource Access,
  up to five resource nodes, and Admin Superusers automatically get all resource
  access (p. 59, p. 76);
* **Project Access tab**: Assign / Remove an OBS element (responsible manager)
  and the project profile that applies to it (p. 59, pp. 76-77);
* **Module Access tab**: mark the module checkbox to let the user sign in
  (p. 60, p. 76);
* **Add** creates the account, and a new user "is automatically assigned the
  default global profile" (pp. 73-74);
* **Count** lists the users that hold access to each module (p. 74);
* **Delete** removes the user after a confirmation (p. 76);
* only an Admin Superuser may add, edit or delete an Admin Superuser or change
  its password (p. 60).

The rows live in the identity store's ``identity_users`` table, so an account
created here is a real signable account rather than a shadow list, and the
profile/module halves reuse :mod:`construction_pm.security_profiles` instead of
inventing a second access model. The fields the identity table does not carry
(office phone, personal-calendar resource, resource-node selection) live in
``user_directory_extras``, created by migration step 33.

Owner invariant (fixed by the product owner for this line, and already enforced
for profiles in :mod:`construction_pm.security_profiles`): nothing reachable from
this surface can read the owner's secret, change the owner's login name, email,
role, status or password, restrict the owner's modules, or delete the owner -
including another account that holds the owner role. ``GLOBAL_ADMIN_PROTECTED``
answers every such attempt; the owner's own password is changed in Global
Administration after re-authentication, which is the platform's native path.
"""

from __future__ import annotations

import json
import secrets
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from .application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
    ACCOUNT_TYPES,
    PLATFORM_OWNER_ROLE,
    account_type_for_roles,
)
from .identity_session import hash_password, normalize_email
from .security_privileges import (
    GLOBAL_SCOPE,
    LOGIN_NAME_MAX_LENGTH,
    MODULES,
    MODULE_KEYS,
    PROJECT_SCOPE,
    password_policy_error,
)
from .security_profiles import (
    ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED,
    Actor,
    GLOBAL_ADMIN_PROTECTED,
    SecurityProfileError,
    SecurityProfileService,
    TargetUser,
    USER_NOT_FOUND,
    admin_superuser_maintenance_allowed,
    register_error_categories,
)

CONTRACT_VERSION = "cubi-user-directory.v1"

PERSONAL_NAME_MAX_LENGTH = 100
PHONE_MAX_LENGTH = 30
RESOURCE_NODE_MAX = 5
RESOURCE_NODE_ID_MAX_LENGTH = 64
# Guide silence, CUBI decision: an administrator who is signed in cannot delete
# their own account through this window. P6 states no rule either way, so this is
# recorded as a platform guard rather than a Help claim.
CANNOT_DELETE_SELF = "USER_DELETE_SELF"
LOGIN_NAME_REQUIRED = "USER_LOGIN_NAME_INVALID"
LOGIN_NAME_TAKEN = "USER_LOGIN_NAME_TAKEN"
PERSONAL_NAME_REQUIRED = "USER_PERSONAL_NAME_INVALID"
EMAIL_INVALID = "USER_EMAIL_INVALID"
EMAIL_TAKEN = "USER_EMAIL_TAKEN"
STATUS_INVALID = "USER_STATUS_INVALID"
PASSWORD_REJECTED = "USER_PASSWORD_REJECTED"
# G57535-02 p. 493 (Add User) and p. 495 (Password dialog), restated by the
# guide's own dialogs on pp. 73 and 75: the operator types the password twice.
PASSWORD_CONFIRM_MISMATCH = "USER_PASSWORD_CONFIRM_MISMATCH"
RESOURCE_NODES_INVALID = "USER_RESOURCE_NODES_INVALID"
RESOURCE_NODES_LIMIT = "USER_RESOURCE_NODES_LIMIT"
NO_UPDATES = "USER_NO_UPDATES"
REVISION_CONFLICT = "USER_REVISION_CONFLICT"
DIRECTORY_UNAVAILABLE = "USER_DIRECTORY_UNAVAILABLE"

STATUSES = ("active", "inactive")

ERROR_CATEGORY_BY_CODE: dict[str, str] = {
    USER_NOT_FOUND: "not_found",
    GLOBAL_ADMIN_PROTECTED: "authorization",
    LOGIN_NAME_REQUIRED: "validation",
    PERSONAL_NAME_REQUIRED: "validation",
    EMAIL_INVALID: "validation",
    STATUS_INVALID: "validation",
    PASSWORD_REJECTED: "validation",
    PASSWORD_CONFIRM_MISMATCH: "validation",
    RESOURCE_NODES_INVALID: "validation",
    RESOURCE_NODES_LIMIT: "validation",
    NO_UPDATES: "validation",
    LOGIN_NAME_TAKEN: "conflict",
    EMAIL_TAKEN: "conflict",
    REVISION_CONFLICT: "conflict",
}

# Teach the shared error table about these codes: a malformed Users payload and an
# unavailable window are both request problems (400), while a missing account is a
# 404. Without this the default ``conflict`` category would call them clashes.
ERROR_CATEGORY_BY_CODE[DIRECTORY_UNAVAILABLE] = "validation"
ERROR_CATEGORY_BY_CODE[ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED] = "authorization"
ERROR_CATEGORY_BY_CODE["USER_DIRECTORY_INVALID_MODULES"] = "validation"
ERROR_CATEGORY_BY_CODE[USER_NOT_FOUND] = "not_found"
register_error_categories(ERROR_CATEGORY_BY_CODE)

# Synthetic domain for an account created without an email address, matching the
# identity store's own signup convention so a login name still has a unique key.
ACCOUNT_EMAIL_DOMAIN = "accounts.cubi.invalid"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS user_directory_extras (
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    office_phone TEXT NOT NULL DEFAULT '',
    calendar_resource_id TEXT NOT NULL DEFAULT '',
    resource_all_access INTEGER NOT NULL DEFAULT 0,
    resource_nodes TEXT NOT NULL DEFAULT '[]',
    revision INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    PRIMARY KEY (tenant_id, user_id)
);
"""


def _now_iso(when: datetime | None = None) -> str:
    value = when or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _text(value: Any, limit: int) -> str:
    return str(value if value is not None else "").strip()[:limit]


def normalized_email(email: Any) -> str:
    """``normalize_email`` raises ``IdentityError``; this window has to answer with
    its own code so the HTTP layer maps the Contact tab's bad address to a 400
    instead of a 500."""

    try:
        return normalize_email(email)
    except Exception:
        raise SecurityProfileError(
            EMAIL_INVALID, {"email": _text(email, 80)}
        ) from None


def module_labels() -> list[dict[str, Any]]:
    """The Module Access tab's rows (p. 60: one checkbox per product)."""

    return [
        {
            "key": module.key,
            "label": module.label_en,
            "label_fa": module.label_fa,
            "route": module.route,
            "page": module.help_page,
            "summary": module.note_en,
        }
        for module in MODULES
    ]


def login_name_error(login_name: Any) -> str | None:
    """p. 58: "Login names for users must be between 1 and 255 characters long".

    The sentence sits in the guide's Rules for Usernames and Passwords list on
    p. 58; p. 75 repeats the same rule for the Add dialog.
    """

    value = _text(login_name, LOGIN_NAME_MAX_LENGTH + 1)
    if not value or len(value) > LOGIN_NAME_MAX_LENGTH:
        return LOGIN_NAME_REQUIRED
    if any(char in value for char in ("\r", "\n", "\t", " ", "@")):
        return LOGIN_NAME_REQUIRED
    return None


def parse_resource_nodes(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        raise SecurityProfileError(RESOURCE_NODES_INVALID)
    nodes: list[str] = []
    for item in value:
        node = _text(item, RESOURCE_NODE_ID_MAX_LENGTH)
        if not node:
            raise SecurityProfileError(RESOURCE_NODES_INVALID)
        if node not in nodes:
            nodes.append(node)
    return nodes


@dataclass(frozen=True)
class DirectoryUser:
    """One row of the Users window, with the tabs' data joined in."""

    user_id: str
    tenant_id: str
    login_name: str
    personal_name: str
    email: str
    status: str
    roles: frozenset[str] = frozenset()
    office_phone: str = ""
    calendar_resource_id: str = ""
    resource_all_access: bool = False
    resource_nodes: tuple[str, ...] = ()
    module_access: Mapping[str, bool] = field(default_factory=dict)
    global_profile_id: str | None = None
    project_profiles: tuple[tuple[str, str], ...] = ()
    # (obs_id, profile_id) rows of the same tab: the Help keys a project
    # profile to an OBS element, not to a project (G57530-01 pp. 60, 77).
    obs_project_profiles: tuple[tuple[str, str], ...] = ()
    created_at: str = ""
    last_login_at: str = ""
    revision: int = 1
    # One of the three account types of the decision. Empty means the row
    # predates the column, in which case the roles still describe the account.
    account_type: str = ""

    @property
    def is_platform_owner(self) -> bool:
        return PLATFORM_OWNER_ROLE in self.roles

    @property
    def effective_account_type(self) -> str:
        """What the account is, as the authorization policy sees it.

        The stored column wins; only an unclassified row falls back to its role
        tokens. This is the same derivation a session uses, so the Users window
        cannot show one account type while the backend enforces another.
        """

        return self.account_type or account_type_for_roles(self.roles)

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": self.user_id,
            "login_name": self.login_name,
            "personal_name": self.personal_name,
            "email": self.email,
            "status": self.status,
            "roles": sorted(self.roles),
            "account_type": self.effective_account_type,
            "office_phone": self.office_phone,
            "calendar_resource_id": self.calendar_resource_id,
            "resource_all_access": self.resource_all_access,
            "resource_nodes": list(self.resource_nodes),
            "module_access": dict(self.module_access),
            "global_profile_id": self.global_profile_id,
            "obs_project_profiles": [
                {"obs_id": obs_id, "profile_id": profile_id}
                for obs_id, profile_id in self.obs_project_profiles
            ],
            "project_profiles": [
                {"project_id": project_id, "profile_id": profile_id}
                for project_id, profile_id in self.project_profiles
            ],
            "protected": self.is_platform_owner,
            "created_at": self.created_at,
            "last_login_at": self.last_login_at,
            "revision": self.revision,
        }


class UserDirectoryStore:
    """SQLite/PostgreSQL reads and writes over ``identity_users`` and the extras.

    The statement text is written once with ``?`` placeholders and rewritten for
    PostgreSQL, mirroring :class:`construction_pm.security_profiles.SecurityProfileStore`.
    Only the columns this window owns are touched; the password hash is written
    through :func:`construction_pm.identity_session.hash_password` so the account
    stays verifiable by the existing login path.
    """

    def __init__(self, connection: Any, *, dialect: str = "sqlite") -> None:
        if dialect not in ("sqlite", "postgres"):
            raise ValueError(f"UNSUPPORTED_DIALECT:{dialect}")
        self.connection = connection
        self.dialect = dialect

    def _flag(self, value: Any) -> Any:
        """Render a boolean for the ``identity_users.active`` column of this dialect.

        ``active`` is BOOLEAN on PostgreSQL (identity_session.py) and INTEGER on
        the SQLite preview file, so a bare 1 binds happily on one and is refused
        by the other. Booleans bind as integers in SQLite, so this changes only
        what PostgreSQL receives.
        """

        if self.dialect == "postgres":
            return bool(value)
        return 1 if value else 0

    def _sql(self, statement: str) -> str:
        if self.dialect == "sqlite":
            return statement
        return statement.replace("?", "%s").replace(
            "INTEGER NOT NULL DEFAULT 0", "SMALLINT NOT NULL DEFAULT 0"
        ).replace("INTEGER NOT NULL DEFAULT 1", "SMALLINT NOT NULL DEFAULT 1")

    def _execute(self, statement: str, params: Sequence[Any] = ()) -> Any:
        return self.connection.execute(self._sql(statement), tuple(params))

    def _fetchone(self, statement: str, params: Sequence[Any] = ()) -> Any:
        return self._execute(statement, params).fetchone()

    def _fetchall(self, statement: str, params: Sequence[Any] = ()) -> list[Any]:
        return self._execute(statement, params).fetchall()

    def commit(self) -> None:
        if self.dialect == "sqlite":
            self.connection.commit()

    def rollback(self) -> None:
        if self.dialect == "sqlite":
            self.connection.rollback()

    def _timestamp(self, when: datetime | None) -> Any:
        """SQLite stores ISO text, PostgreSQL wants the datetime itself."""

        value = when or datetime.now(timezone.utc)
        return value if self.dialect == "postgres" else _now_iso(value)

    # -- lifecycle -------------------------------------------------------
    def initialize(self) -> None:
        if self.dialect == "sqlite":
            self.connection.executescript(self._sql(_SCHEMA))
        else:
            for statement in filter(None, (part.strip() for part in _SCHEMA.split(";"))):
                self._execute(statement)
        self.commit()

    def has_identity_table(self, tenant_id: str = "") -> bool:
        """Whether accounts can be reached at all in this deployment."""

        try:
            self._fetchone("SELECT user_id FROM identity_users WHERE 1 = 0")
            return True
        except Exception:
            self.rollback()
            return False

    # -- reads -----------------------------------------------------------
    def select_users(
        self,
        tenant_id: str,
        *,
        query: str = "",
        status: str = "",
        module_key: str = "",
        limit: int = 200,
    ) -> list[DirectoryUser]:
        sql = [
            "SELECT u.user_id, u.tenant_id, u.username, u.display_name, u.email,",
            "       u.roles_json, u.active, u.last_login_at, u.created_at,",
            "       x.office_phone, x.calendar_resource_id, x.resource_all_access,",
            "       x.resource_nodes, x.revision, u.account_type",
            "FROM identity_users u",
            "LEFT JOIN user_directory_extras x",
            "  ON x.tenant_id = u.tenant_id AND x.user_id = u.user_id",
            "WHERE u.tenant_id = ?",
        ]
        params: list[Any] = [tenant_id]
        if query:
            sql.append("  AND (lower(u.username) LIKE ? OR lower(u.display_name) LIKE ?)")
            needle = f"%{query.lower()}%"
            params += [needle, needle]
        if status in STATUSES:
            sql.append("  AND u.active = ?")
            params.append(self._flag(status == "active"))
        if module_key in MODULE_KEYS:
            # A user with no stored row holds nothing, so the join has to be
            # explicit rather than trusting the effective view.
            sql.append(
                "  AND EXISTS (SELECT 1 FROM user_module_access m"
                "    WHERE m.tenant_id = u.tenant_id AND m.user_id = u.user_id"
                "      AND m.module_key = ? AND m.granted = 1)"
            )
            params.append(module_key)
        sql.append("ORDER BY lower(u.username) LIMIT ?")
        params.append(max(1, min(int(limit), 500)))
        rows = self._fetchall(" ".join(sql), params)
        users = [self._map_row(row) for row in rows]
        for index, user in enumerate(users):
            users[index] = replace(
                user,
                module_access=self.module_access(user.tenant_id, user.user_id),
                global_profile_id=self.profile_assignment(
                    user.tenant_id, user.user_id, GLOBAL_SCOPE
                ),
                project_profiles=self.project_assignments(user.tenant_id, user.user_id),
                obs_project_profiles=self.obs_project_assignments(
                    user.tenant_id, user.user_id
                ),
            )
        return users

    def _map_row(self, row: Any) -> DirectoryUser:
        roles: frozenset[str] = frozenset()
        try:
            decoded = json.loads(str(row[5] or "[]"))
            if isinstance(decoded, list):
                roles = frozenset(str(item) for item in decoded)
        except ValueError:
            roles = frozenset()
        nodes: tuple[str, ...] = ()
        try:
            raw_nodes = json.loads(str(row[12] or "[]"))
            if isinstance(raw_nodes, list):
                nodes = tuple(str(item) for item in raw_nodes)
        except ValueError:
            nodes = ()
        return DirectoryUser(
            user_id=str(row[0]),
            tenant_id=str(row[1]),
            login_name=str(row[2] or ""),
            personal_name=str(row[3] or ""),
            email=str(row[4] or ""),
            roles=roles,
            status="active" if bool(row[6]) else "inactive",
            last_login_at=_text(row[7], 40),
            created_at=_text(row[8], 40),
            office_phone=_text(row[9], PHONE_MAX_LENGTH),
            calendar_resource_id=_text(row[10], RESOURCE_NODE_ID_MAX_LENGTH),
            resource_all_access=bool(row[11]),
            resource_nodes=nodes,
            revision=int(row[13] or 1) if row[13] is not None else 1,
            account_type=_text(row[14], 40) if len(row) > 14 else "",
        )

    def get_user(self, tenant_id: str, user_id: str) -> DirectoryUser | None:
        for user in self.select_users(tenant_id, query="", limit=500):
            if user.user_id == user_id:
                return user
        return None

    def module_access(self, tenant_id: str, user_id: str) -> dict[str, bool]:
        rows = self._fetchall(
            "SELECT module_key, granted FROM user_module_access"
            " WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        granted = {str(row[0]): bool(row[1]) for row in rows}
        return {key: bool(granted.get(key, False)) for key in MODULE_KEYS}

    def profile_assignment(
        self, tenant_id: str, user_id: str, scope: str, project_id: str = ""
    ) -> str | None:
        row = self._fetchone(
            "SELECT profile_id FROM user_security_profiles"
            " WHERE tenant_id = ? AND user_id = ? AND scope = ? AND project_id = ?"
            " AND obs_id = ''",
            (tenant_id, user_id, scope, project_id),
        )
        return str(row[0]) if row else None

    def project_assignments(
        self, tenant_id: str, user_id: str
    ) -> tuple[tuple[str, str], ...]:
        """Rows named per project; the element rows are :meth:`obs_project_assignments`."""

        rows = self._fetchall(
            "SELECT project_id, profile_id FROM user_security_profiles"
            " WHERE tenant_id = ? AND user_id = ? AND scope = ? AND obs_id = ''"
            " ORDER BY project_id",
            (tenant_id, user_id, PROJECT_SCOPE),
        )
        return tuple((str(row[0]), str(row[1])) for row in rows)

    def obs_project_assignments(
        self, tenant_id: str, user_id: str
    ) -> tuple[tuple[str, str], ...]:
        """The Project Access rows keyed on an OBS element (p. 60, p. 77)."""

        rows = self._fetchall(
            "SELECT obs_id, profile_id FROM user_security_profiles"
            " WHERE tenant_id = ? AND user_id = ? AND scope = ? AND obs_id <> ''"
            " ORDER BY obs_id",
            (tenant_id, user_id, PROJECT_SCOPE),
        )
        return tuple((str(row[0]), str(row[1])) for row in rows)

    def extras(self, tenant_id: str, user_id: str) -> dict[str, Any]:
        row = self._fetchone(
            "SELECT office_phone, calendar_resource_id, resource_all_access,"
            " resource_nodes, revision FROM user_directory_extras"
            " WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        if not row:
            return {
                "office_phone": "",
                "calendar_resource_id": "",
                "resource_all_access": False,
                "resource_nodes": (),
                "revision": 1,
            }
        return {
            "office_phone": _text(row[0], PHONE_MAX_LENGTH),
            "calendar_resource_id": _text(row[1], RESOURCE_NODE_ID_MAX_LENGTH),
            "resource_all_access": bool(row[2]),
            "resource_nodes": parse_resource_nodes(json.loads(str(row[3] or "[]"))),
            "revision": int(row[4] or 1),
        }

    def count_by_module(self, tenant_id: str) -> dict[str, list[str]]:
        """The Count dialog: which logins hold access to each module (p. 74)."""

        out: dict[str, list[str]] = {key: [] for key in MODULE_KEYS}
        rows = self._fetchall(
            "SELECT m.module_key, u.username FROM user_module_access m"
            " JOIN identity_users u ON u.tenant_id = m.tenant_id AND u.user_id = m.user_id"
            " WHERE m.tenant_id = ? AND m.granted = 1 AND u.active = ?",
            (tenant_id, self._flag(True)),
        )
        for module_key, login_name in rows:
            if str(module_key) in out:
                out[str(module_key)].append(str(login_name or ""))
        for names in out.values():
            names.sort(key=str.lower)
        return out

    # -- writes ----------------------------------------------------------
    def insert_account(
        self,
        *,
        user_id: str,
        tenant_id: str,
        login_name: str,
        personal_name: str,
        email: str,
        password_hash: str,
        when: datetime | None,
        account_type: str = ACCOUNT_PRO_USER,
        roles: Iterable[str] | None = None,
    ) -> None:
        stamp = self._timestamp(when)
        # The account type is written on the row that creates it, so the identity
        # answer never has to be guessed again from a role token. The legacy
        # ``viewer`` token stays on an ordinary account because existing sessions,
        # stores and tests read it; a Free User gets no role token at all, since the
        # decision says completing a form does not make anyone a team member.
        if roles is None:
            roles_json = (
                "[]"
                if account_type == ACCOUNT_FREE_USER
                else json.dumps(["viewer"], separators=(",", ":"))
            )
        else:
            # A row that states its own roles: the preview seed uses this so an
            # account the Users window lists carries the tokens that describe what
            # it is, rather than the default a freshly-Add-ed account gets.
            tokens = sorted({str(token).strip() for token in roles if str(token).strip()})
            roles_json = json.dumps(tokens, separators=(",", ":"))
        self._execute(
            "INSERT INTO identity_users (user_id, tenant_id, email, display_name,"
            " roles_json, password_hash, username, active, created_at,"
            " password_changed_at, account_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                tenant_id,
                email,
                personal_name,
                roles_json,
                password_hash,
                login_name,
                self._flag(True),
                stamp,
                stamp,
                account_type,
            ),
        )

    def update_account(
        self,
        tenant_id: str,
        user_id: str,
        fields: Mapping[str, Any],
    ) -> None:
        if not fields:
            return
        values = dict(fields)
        if "active" in values:
            # The service speaks in 1/0 because that is what the preview file
            # stores; PostgreSQL needs the boolean itself.
            values["active"] = self._flag(values["active"])
        columns = ", ".join(f"{name} = ?" for name in values)
        self._execute(
            f"UPDATE identity_users SET {columns} WHERE tenant_id = ? AND user_id = ?",
            (*values.values(), tenant_id, user_id),
        )

    def set_password_hash(
        self, tenant_id: str, user_id: str, password_hash: str, when: datetime | None
    ) -> None:
        self._execute(
            "UPDATE identity_users SET password_hash = ?, password_changed_at = ?"
            " WHERE tenant_id = ? AND user_id = ?",
            (password_hash, self._timestamp(when), tenant_id, user_id),
        )

    def delete_account(self, tenant_id: str, user_id: str) -> None:
        for statement in (
            "DELETE FROM user_security_profiles WHERE tenant_id = ? AND user_id = ?",
            "DELETE FROM user_module_access WHERE tenant_id = ? AND user_id = ?",
            "DELETE FROM user_directory_extras WHERE tenant_id = ? AND user_id = ?",
            "DELETE FROM identity_sessions WHERE user_id = ?",
            "DELETE FROM identity_users WHERE tenant_id = ? AND user_id = ?",
        ):
            params: tuple[Any, ...]
            if statement.startswith("DELETE FROM identity_sessions"):
                params = (user_id,)
            else:
                params = (tenant_id, user_id)
            self._execute(statement, params)

    def upsert_extras(
        self,
        *,
        tenant_id: str,
        user_id: str,
        office_phone: str,
        calendar_resource_id: str,
        resource_all_access: bool,
        resource_nodes: Sequence[str],
        actor_id: str,
        when: datetime | None,
        expected_revision: int | None = None,
    ) -> int:
        current = self._fetchone(
            "SELECT revision FROM user_directory_extras"
            " WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        revision = int(current[0] or 1) if current else 0
        if expected_revision is not None and current and revision != expected_revision:
            raise SecurityProfileError(
                REVISION_CONFLICT, {"user_id": user_id, "revision": revision}
            )
        next_revision = revision + 1 if current else 1
        self._execute(
            "DELETE FROM user_directory_extras WHERE tenant_id = ? AND user_id = ?",
            (tenant_id, user_id),
        )
        self._execute(
            "INSERT INTO user_directory_extras (tenant_id, user_id, office_phone,"
            " calendar_resource_id, resource_all_access, resource_nodes, revision,"
            " updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                tenant_id,
                user_id,
                office_phone,
                calendar_resource_id,
                1 if resource_all_access else 0,
                json.dumps(list(resource_nodes), separators=(",", ":")),
                next_revision,
                _now_iso(when),
                actor_id,
            ),
        )
        return next_revision


class UserDirectoryService:
    """The Users window's rules: validation, the p. 60 guard, the p. 74 default."""

    def __init__(
        self,
        store: UserDirectoryStore,
        profiles: SecurityProfileService | None = None,
        *,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store
        self.profiles = profiles
        self._now = now or (lambda: datetime.now(timezone.utc))

    # -- helpers ---------------------------------------------------------
    def _clock(self) -> datetime:
        return self._now()

    def _target(self, user: DirectoryUser) -> TargetUser:
        return TargetUser(user.user_id, user.tenant_id, user.roles)

    def _require_target(self, tenant_id: str, user_id: str) -> DirectoryUser:
        user = self.store.get_user(tenant_id, user_id)
        if user is None:
            raise SecurityProfileError(USER_NOT_FOUND, {"user_id": user_id})
        return user

    def _assert_writable(self, actor: Actor, target: DirectoryUser) -> None:
        """p. 60 plus the owner invariant.

        An ordinary administrator may edit an ordinary account. The platform
        owner's row is out of reach from this surface entirely: its login name,
        email, status, modules, profile, password and existence cannot be changed
        here by anybody, so no path in Administration can lock the owner out.

        The p. 60 sentence adds the other half of that symmetry: "Only an Admin
        Superuser can add, edit, or delete Admin Superusers or change an Admin
        Superuser's password" (G57530-01 §8 p. 60, G57535-02 p. 480). CUBI shipped
        the owner-account case and not this one, so an administrator who was not an
        Admin Superuser could rename, deactivate, re-module or delete an account
        holding the Admin Superuser profile. The predicate is the shared one in
        security_profiles.py, which is what keeps this window and the profile
        service answering the same way for the same pair of rows.
        """

        if target.is_platform_owner:
            raise SecurityProfileError(
                GLOBAL_ADMIN_PROTECTED,
                {"user_id": target.user_id, "actor_user_id": actor.user_id},
            )
        if not admin_superuser_maintenance_allowed(
            (target.global_profile_id,),
            (
                self.store.profile_assignment(
                    actor.tenant_id, actor.user_id, GLOBAL_SCOPE
                ),
            ),
            actor_is_platform_owner=actor.is_platform_owner,
        ):
            raise SecurityProfileError(
                ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED,
                {
                    "user_id": target.user_id,
                    "actor_user_id": actor.user_id,
                    "profile_id": target.global_profile_id or "",
                },
            )

    def _password_code(self, password: Any, *, policy_enabled: bool) -> str | None:
        # The caller passes the Admin Preferences toggle, so the same rule judges
        # a password entered at Add and one entered later at Password (p. 59,
        # restated on the Password dialog notes on p. 75).
        return password_policy_error(password, policy_enabled=bool(policy_enabled))

    def _assert_password_confirmed(
        self, password: str, password_confirm: str | None
    ) -> None:
        """The dialog's second entry, checked where the decision is made.

        Both the Add dialog and the Password dialog ask for the credential twice
        (G57535-02 pp. 493, 495; G57530-01 pp. 73, 75), so a request that carries
        the confirmation has to carry the same value. A caller that names no
        confirmation at all keeps working: the guide states the rule for the
        dialog's two fields, not for an API that never has them, and inventing a
        required field here would be a contract the Help does not have.

        The refusal repeats nothing of the credential - the detail carries only
        the fact that the two entries differ.
        """
        if password_confirm is None:
            return
        if password_confirm != password:
            raise SecurityProfileError(PASSWORD_CONFIRM_MISMATCH)

    # -- reads -----------------------------------------------------------
    def users(
        self,
        tenant_id: str,
        *,
        query: str = "",
        status: str = "",
        module_key: str = "",
        password_policy_enabled: bool = False,
    ) -> dict[str, Any]:
        users = self.store.select_users(
            tenant_id, query=query, status=status, module_key=module_key
        )
        counts = self.store.count_by_module(tenant_id)
        return {
            "contract_version": CONTRACT_VERSION,
            "users": [user.as_dict() for user in users],
            "modules": module_labels(),
            "counts": {
                key: {"total": len(names), "login_names": names}
                for key, names in counts.items()
            },
            "password_policy": {
                "enabled": bool(password_policy_enabled),
                "login_name_max_length": LOGIN_NAME_MAX_LENGTH,
                "resource_node_max": RESOURCE_NODE_MAX,
            },
        }

    # -- General / Contact tabs ------------------------------------------
    def create_user(
        self,
        actor: Actor,
        *,
        login_name: str,
        personal_name: str,
        password: str,
        password_confirm: str | None = None,
        email: str = "",
        office_phone: str = "",
        calendar_resource_id: str = "",
        global_profile_id: str | None = None,
        modules: Iterable[str] = (),
        resource_all_access: bool = False,
        password_policy_enabled: bool = False,
        account_type: str = ACCOUNT_PRO_USER,
    ) -> dict[str, Any]:
        # The account type is the identity question, so the Users window answers it
        # when the account is created. Only two of the three can be created here:
        # Global Admin is the product owner's own account and no dialog grants it
        # (the role catalogue refuses the token too), and a Pro User is the default.
        if account_type not in ACCOUNT_TYPES:
            raise SecurityProfileError("ACCOUNT_TYPE_INVALID")
        if account_type == ACCOUNT_GLOBAL_ADMIN:
            raise SecurityProfileError("ACCOUNT_TYPE_NOT_ASSIGNABLE")
        login = _text(login_name, LOGIN_NAME_MAX_LENGTH)
        code = login_name_error(login)
        if code:
            raise SecurityProfileError(code, {"login_name": login[:64]})
        personal = _text(personal_name, PERSONAL_NAME_MAX_LENGTH)
        if not personal:
            raise SecurityProfileError(PERSONAL_NAME_REQUIRED)
        email_value = normalized_email(email) if email else ""
        if email and not email_value:
            raise SecurityProfileError(EMAIL_INVALID, {"email": _text(email, 80)})
        policy_code = self._password_code(
            password, policy_enabled=password_policy_enabled
        )
        if policy_code:
            raise SecurityProfileError(
                PASSWORD_REJECTED,
                {
                    "reason": policy_code,
                    "policy_enabled": bool(password_policy_enabled),
                },
            )
        wanted_modules = set(modules)
        self._assert_password_confirmed(password, password_confirm)
        unknown = sorted(key for key in wanted_modules if key not in MODULE_KEYS)
        if unknown:
            raise SecurityProfileError("MODULE_UNKNOWN", {"module_keys": unknown})

        user_id = f"usr-{secrets.token_hex(8)}"
        # p. 59 / p. 76: the login name is the unique key. The identity store's
        # unique indexes answer for it, so a race surfaces as USER_LOGIN_NAME_TAKEN.
        email_or_synthetic = email_value or f"{login}@{ACCOUNT_EMAIL_DOMAIN}"
        try:
            self.store.insert_account(
                user_id=user_id,
                tenant_id=actor.tenant_id,
                login_name=login,
                personal_name=personal,
                email=email_or_synthetic,
                password_hash=hash_password(password),
                when=self._clock(),
                account_type=account_type,
            )
        except Exception as error:
            self.store.rollback()
            message = str(error).lower()
            if "unique" in message or "duplicate" in message:
                if "email" in message:
                    raise SecurityProfileError(
                        EMAIL_TAKEN, {"email": email_or_synthetic}
                    ) from None
                raise SecurityProfileError(
                    LOGIN_NAME_TAKEN, {"login_name": login}
                ) from None
            raise
        self.store.upsert_extras(
            tenant_id=actor.tenant_id,
            user_id=user_id,
            office_phone=_text(office_phone, PHONE_MAX_LENGTH),
            calendar_resource_id=_text(calendar_resource_id, RESOURCE_NODE_ID_MAX_LENGTH),
            resource_all_access=bool(resource_all_access),
            resource_nodes=(),
            actor_id=actor.user_id,
            when=self._clock(),
        )
        service = self._profiles()
        subject = TargetUser(user_id, actor.tenant_id, frozenset({"viewer"}))
        # Module Access rows go through the profile service so the same stored
        # shape the login path reads is what Add writes (p. 60).
        for module_key in MODULE_KEYS:
            service.set_module_access(
                actor,
                subject,
                module_key=module_key,
                granted=module_key in wanted_modules,
            )
        # pp. 73-74: a new user lands on the default global profile unless one is
        # named, and only the owner may name a superuser profile (p. 60, p. 76).
        chosen = global_profile_id or service.default_profile_id(
            actor.tenant_id, GLOBAL_SCOPE
        )
        assigned_default = not bool(global_profile_id)
        if chosen:
            service.assign_global_profile(actor, subject, chosen)
        self.store.commit()
        created = self._require_target(actor.tenant_id, user_id)
        return {
            "contract_version": CONTRACT_VERSION,
            "user": created.as_dict(),
            "assigned_default_profile": bool(assigned_default and chosen),
        }

    def update_user(
        self,
        actor: Actor,
        user_id: str,
        *,
        personal_name: str | None = None,
        email: str | None = None,
        status: str | None = None,
        office_phone: str | None = None,
        calendar_resource_id: str | None = None,
        resource_all_access: bool | None = None,
        resource_nodes: Sequence[str] | None = None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        self._assert_writable(actor, target)
        account_fields: dict[str, Any] = {}
        if personal_name is not None:
            personal = _text(personal_name, PERSONAL_NAME_MAX_LENGTH)
            if not personal:
                raise SecurityProfileError(PERSONAL_NAME_REQUIRED)
            account_fields["display_name"] = personal
        if email is not None:
            email_value = normalized_email(email)
            if not email_value:
                raise SecurityProfileError(
                    EMAIL_INVALID, {"email": _text(email, 80)}
                )
            account_fields["email"] = email_value
        if status is not None:
            clean_status = _text(status, 10)
            if clean_status not in STATUSES:
                raise SecurityProfileError(STATUS_INVALID, {"status": clean_status})
            account_fields["active"] = 1 if clean_status == "active" else 0
        extras_touched = any(
            value is not None
            for value in (
                office_phone,
                calendar_resource_id,
                resource_all_access,
                resource_nodes,
            )
        )
        if not account_fields and not extras_touched:
            raise SecurityProfileError(NO_UPDATES)
        nodes = target.resource_nodes
        if resource_nodes is not None:
            nodes = tuple(parse_resource_nodes(resource_nodes))
            if len(nodes) > RESOURCE_NODE_MAX:
                raise SecurityProfileError(
                    RESOURCE_NODES_LIMIT,
                    {"limit": RESOURCE_NODE_MAX, "selected": len(nodes)},
                )
        self.store.update_account(actor.tenant_id, user_id, account_fields)
        self.store.upsert_extras(
            tenant_id=actor.tenant_id,
            user_id=user_id,
            office_phone=(
                _text(office_phone, PHONE_MAX_LENGTH)
                if office_phone is not None
                else target.office_phone
            ),
            calendar_resource_id=(
                _text(calendar_resource_id, RESOURCE_NODE_ID_MAX_LENGTH)
                if calendar_resource_id is not None
                else target.calendar_resource_id
            ),
            resource_all_access=(
                bool(resource_all_access)
                if resource_all_access is not None
                else target.resource_all_access
            ),
            resource_nodes=nodes,
            actor_id=actor.user_id,
            when=self._clock(),
            expected_revision=expected_revision,
        )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user": self._require_target(actor.tenant_id, user_id).as_dict(),
        }

    def set_password(
        self,
        actor: Actor,
        user_id: str,
        password: str,
        *,
        password_confirm: str | None = None,
        password_policy_enabled: bool = False,
    ) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        # The owner invariant is deliberately stricter than p. 60, which lets an
        # Admin Superuser change another superuser's password: the platform
        # owner's credential may only move through the owner's own authenticated
        # action in Global Administration.
        self._assert_writable(actor, target)
        code = self._password_code(
            password, policy_enabled=password_policy_enabled
        )
        if code:
            raise SecurityProfileError(
                PASSWORD_REJECTED,
                {
                    "reason": code,
                    "policy_enabled": bool(password_policy_enabled),
                },
            )
        self._assert_password_confirmed(password, password_confirm)
        self.store.set_password_hash(
            actor.tenant_id, user_id, hash_password(password), self._clock()
        )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": user_id,
            "password_changed": True,
            # Never echo the credential, not even hashed.
        }

    def delete_user(self, actor: Actor, user_id: str) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        self._assert_writable(actor, target)
        if user_id == actor.user_id:
            raise SecurityProfileError(
                CANNOT_DELETE_SELF, {"user_id": user_id}
            )
        self.store.delete_account(actor.tenant_id, user_id)
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "deleted": {"user_id": user_id, "login_name": target.login_name},
        }

    # -- Module Access tab (p. 60, p. 76) --------------------------------
    def set_modules(
        self, actor: Actor, user_id: str, modules: Iterable[str]
    ) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        self._assert_writable(actor, target)
        wanted = set(modules)
        unknown = sorted(key for key in wanted if key not in MODULE_KEYS)
        if unknown:
            raise SecurityProfileError("MODULE_UNKNOWN", {"module_keys": unknown})
        when = _now_iso(self._clock())
        for module_key in MODULE_KEYS:
            if self.profiles is None:
                raise SecurityProfileError(DIRECTORY_UNAVAILABLE)
            self.profiles.store.set_module_access(
                tenant_id=actor.tenant_id,
                user_id=user_id,
                module_key=module_key,
                granted=module_key in wanted,
                actor_id=actor.user_id,
                when=when,
            )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user_id": user_id,
            "module_access": self.store.module_access(actor.tenant_id, user_id),
        }

    # -- Global / Project Access tabs (p. 59, pp. 76-77) -----------------
    def _profiles(self) -> SecurityProfileService:
        if self.profiles is None:
            raise SecurityProfileError(DIRECTORY_UNAVAILABLE)
        return self.profiles

    def assign_profile(
        self,
        actor: Actor,
        user_id: str,
        *,
        scope: str,
        profile_id: str,
        project_id: str = "",
        obs_id: str = "",
    ) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        service = self._profiles()
        subject = self._target(target)
        if scope == GLOBAL_SCOPE:
            result = service.assign_global_profile(actor, subject, profile_id)
        elif scope == PROJECT_SCOPE:
            result = service.assign_project_profile(
                actor,
                subject,
                profile_id,
                project_id=project_id,
                obs_id=obs_id,
            )
        else:
            raise SecurityProfileError(
                "INVALID_PRIVILEGE_SCOPE", {"scope": scope}
            )
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user": self._require_target(actor.tenant_id, user_id).as_dict(),
            "profile": result.get("profile"),
            "obs_id": result.get("obs_id", ""),
            "obs_element": result.get("obs_element"),
            "governs_projects": result.get("governs_projects", []),
            "effective_privileges": result.get("effective_privileges", []),
        }

    def unassign_profile(
        self,
        actor: Actor,
        user_id: str,
        *,
        scope: str,
        project_id: str = "",
        obs_id: str = "",
    ) -> dict[str, Any]:
        target = self._require_target(actor.tenant_id, user_id)
        service = self._profiles()
        subject = self._target(target)
        if scope == PROJECT_SCOPE:
            result = service.unassign_project_profile(
                actor, subject, project_id=project_id, obs_id=obs_id
            )
        elif scope == GLOBAL_SCOPE:
            # A user must keep a global profile (p. 61), so clearing the field
            # means falling back to the default rather than holding none.
            default = service.default_profile_id(actor.tenant_id, GLOBAL_SCOPE)
            if not default:
                raise SecurityProfileError(
                    "PROFILE_NOT_FOUND", {"scope": GLOBAL_SCOPE, "default": True}
                )
            result = service.assign_global_profile(actor, subject, default)
        else:
            raise SecurityProfileError("INVALID_PRIVILEGE_SCOPE", {"scope": scope})
        self.store.commit()
        return {
            "contract_version": CONTRACT_VERSION,
            "user": self._require_target(actor.tenant_id, user_id).as_dict(),
            "unassigned": True,
            "profile": result.get("profile"),
        }


__all__ = [
    "ACCOUNT_EMAIL_DOMAIN",
    "CANNOT_DELETE_SELF",
    "CONTRACT_VERSION",
    "DIRECTORY_UNAVAILABLE",
    "EMAIL_INVALID",
    "EMAIL_TAKEN",
    "ERROR_CATEGORY_BY_CODE",
    "LOGIN_NAME_MAX_LENGTH",
    "LOGIN_NAME_REQUIRED",
    "LOGIN_NAME_TAKEN",
    "NO_UPDATES",
    "PERSONAL_NAME_MAX_LENGTH",
    "PERSONAL_NAME_REQUIRED",
    "PHONE_MAX_LENGTH",
    "PASSWORD_CONFIRM_MISMATCH",
    "PASSWORD_REJECTED",
    "REVISION_CONFLICT",
    "RESOURCE_NODE_MAX",
    "RESOURCE_NODES_INVALID",
    "RESOURCE_NODES_LIMIT",
    "STATUSES",
    "STATUS_INVALID",
    "DirectoryUser",
    "UserDirectoryService",
    "UserDirectoryStore",
    "login_name_error",
    "module_labels",
    "parse_resource_nodes",
]

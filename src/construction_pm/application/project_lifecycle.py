from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from typing import Protocol
from urllib.parse import urlsplit

from ..administration_scope import APPLICATION_SCOPE_PROJECT_ID
from ..p6_id_lengths import P6IdLengthError, P6IdLengthPolicy, limits_or_defaults

from .authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_GLOBAL_ADMIN,
    ACCOUNT_PRO_USER,
    ACCOUNT_TYPES,
    AuthorizationContext,
    AuthorizationError,
    Permission,
    ProjectAccessResolver,
    RoleBasedAuthorizationPolicy,
    account_type_for_roles,
    is_platform_owner,
)


class SessionError(ValueError):
    """Raised when a session is invalid or expired."""


class ProjectLifecycleError(ValueError):
    """Raised when a project lifecycle operation cannot be completed."""


@dataclass(frozen=True)
class AuthenticatedSession:
    session_id: str
    user_id: str
    tenant_id: str
    roles: frozenset[str]
    expires_at: datetime
    # ``pro_user`` / ``global_admin`` / ``free_user``. The identity store fills
    # it; an empty value means a session issued before the column existed, and
    # the account type is then derived from the role tokens.
    account_type: str = ""
    # True for an account that created itself through ``POST /api/signup``. The
    # identity store records that fact on the account row and the resolver carries it
    # here, because the sign-up flow hands out ``pro_user`` together with the
    # least-privilege ``viewer` default - and the recorded decision says such an
    # account owns its personal space and may create its own project. A session from
    # a store without the column stays ``False``, so an account an administrator
    # provisioned keeps being judged by its profile.
    self_registered: bool = False

    @property
    def effective_account_type(self) -> str:
        return self.account_type or account_type_for_roles(self.roles)

    def validate(self, *, now: datetime) -> None:
        for name, value in (
            ("session_id", self.session_id),
            ("user_id", self.user_id),
            ("tenant_id", self.tenant_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise SessionError(f"INVALID_SESSION_{name.upper()}")
        if not isinstance(self.roles, frozenset) or any(
            not isinstance(role, str) or not role.strip() for role in self.roles
        ):
            raise SessionError("INVALID_SESSION_ROLES")
        if self.account_type and self.account_type not in ACCOUNT_TYPES:
            raise SessionError("INVALID_SESSION_ACCOUNT_TYPE")
        if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
            raise SessionError("SESSION_EXPIRY_MUST_BE_TIMEZONE_AWARE")
        if now.tzinfo is None or now.utcoffset() is None:
            raise SessionError("NOW_MUST_BE_TIMEZONE_AWARE")
        if now >= self.expires_at:
            raise SessionError("SESSION_EXPIRED")


@dataclass(frozen=True)
class ProjectSummary:
    project_id: str
    tenant_id: str
    name: str
    revision: int
    description: str = ""
    start_date: str | None = None
    date_system: str = "gregorian"
    primary_calendar_id: str | None = None
    # Configuration edits are guarded by their own optimistic token. The
    # ``revision`` column identifies the workspace data version every
    # activity/WBS/relationship row is stamped with; reusing it for metadata
    # edits would make existing workspace data unreadable after a rename.
    settings_revision: int = 0
    # V26 Project Details General tab status. Metadata edits carry their own
    # revision; the status change is a separate, audited lifecycle operation.
    status: str = "active"
    # CUBI replaces the P6 EPS classification with a Business Domain. It is a
    # persisted project attribute, so the Projects register groups real records
    # rather than deriving a hierarchy from names. The empty string means the
    # record has not been classified yet.
    business_domain: str = ""
    # V26 Project Details General/Defaults values. The responsible manager is
    # stored on the project record until the Enterprise OBS domain (Agent 3)
    # exposes a hierarchy reference; it is never a display-only decoration.
    obs_responsible_manager: str = ""
    website_url: str = ""
    # V26 Project Details Defaults tab: values applied to newly added
    # activities. They are copied at creation only; changing a default never
    # rewrites existing activities.
    default_activity_type: str = "Task Dependent"
    default_percent_complete_type: str = "DURATION"
    default_duration_type: str = "Fixed Duration & Units"
    activity_id_prefix: str = ""
    activity_id_suffix: str = ""
    activity_id_increment: int = 10
    increment_activity_id: bool = False
    # P6 project checkout: while a project is checked out by one user, other
    # sessions may read it but metadata/status edits are rejected until that
    # user (or the checkout owner) checks it in.
    checkout_state: str = "checked_in"
    checked_out_by: str = ""
    checked_out_at: str | None = None
    # V26 Defaults tab: the stored cost-account reference applied to newly
    # created activities. It must exist in this project's real cost-account
    # hierarchy; the empty string means no default.
    default_cost_account_id: str = ""
    # V26 General tab: the Responsibility Structure (OBS) node this project
    # belongs to. It points into the tenant-wide hierarchy; the empty string
    # means unassigned.
    obs_id: str = ""


DATE_SYSTEMS = frozenset({"gregorian", "jalali"})
PROJECT_STATUSES = frozenset({"active", "inactive", "planned", "what_if"})
# CUBI Business Domain taxonomy (workspace-information-architecture.md). The
# stored value is a stable code; the browser localizes the label.
BUSINESS_DOMAINS = frozenset(
    {"construction", "oil_gas", "infrastructure", "industrial", "energy", "other"}
)
MAX_PROJECT_DESCRIPTION = 2000
MAX_PROJECT_CALENDAR_ID = 200
MAX_PROJECT_OBS_MANAGER = 160
MAX_PROJECT_WEBSITE_URL = 2048
CHECKOUT_STATES = frozenset({"checked_in", "checked_out"})
# V26 Defaults tab enumerations. The stored strings are the same values the
# Activity Master API accepts, so the default can be copied verbatim.
DEFAULT_ACTIVITY_TYPES = frozenset(
    {
        "Task Dependent",
        "Resource Dependent",
        "Level of Effort",
        "Start Milestone",
        "Finish Milestone",
        "WBS Summary",
    }
)
DEFAULT_PERCENT_COMPLETE_TYPES = frozenset({"DURATION", "UNITS", "PHYSICAL", "SCOPE"})
# P6 Activity.DurationType values (V26 Help: "Duration Type"). The stored string
# is the P6 label the Activity Master API already accepts.
DEFAULT_DURATION_TYPES = frozenset(
    {
        "Fixed Units/Time",
        "Fixed Duration & Units/Time",
        "Fixed Units",
        "Fixed Duration & Units",
    }
)
MAX_ACTIVITY_ID_AFFIX = 20
MAX_ACTIVITY_ID_INCREMENT = 10000
DEFAULT_ACTIVITY_ID_INCREMENT = 10


def normalize_project_description(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_DESCRIPTION_INVALID")
    description = value.strip()
    if len(description) > MAX_PROJECT_DESCRIPTION:
        raise ProjectLifecycleError("PROJECT_DESCRIPTION_TOO_LONG")
    return description


def normalize_project_start_date(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ProjectLifecycleError("PROJECT_START_DATE_INVALID")
    start_date = value.strip()
    try:
        parsed = date.fromisoformat(start_date)
    except ValueError as exc:
        raise ProjectLifecycleError("PROJECT_START_DATE_INVALID") from exc
    if parsed.isoformat() != start_date:
        raise ProjectLifecycleError("PROJECT_START_DATE_INVALID")
    return start_date


def normalize_project_date_system(value: object) -> str:
    if value is None or value == "":
        return "gregorian"
    if not isinstance(value, str) or value not in DATE_SYSTEMS:
        raise ProjectLifecycleError("PROJECT_DATE_SYSTEM_INVALID")
    return value


def normalize_project_calendar_id(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ProjectLifecycleError("PROJECT_PRIMARY_CALENDAR_ID_INVALID")
    calendar_id = value.strip()
    if len(calendar_id) > MAX_PROJECT_CALENDAR_ID:
        raise ProjectLifecycleError("PROJECT_PRIMARY_CALENDAR_ID_INVALID")
    return calendar_id


def normalize_project_business_domain(value: object) -> str:
    """Normalise the CUBI Business Domain classification.

    ``None`` and the empty string are the explicit "not classified" state for
    records created before the field existed. Any other value must be one of
    the six documented domains; the API never stores an arbitrary grouping
    label, so the Projects tree cannot invent a domain from a typo.
    """
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_BUSINESS_DOMAIN_INVALID")
    cleaned = value.strip().lower()
    # Accept the human label from the V26 Help taxonomy as well as the stable
    # code, so a form can submit "Oil & Gas" without inventing a new domain.
    aliases = {
        "oil & gas": "oil_gas",
        "oil and gas": "oil_gas",
    }
    domain = aliases.get(cleaned, cleaned.replace("-", "_").replace(" ", "_"))
    if domain not in BUSINESS_DOMAINS:
        raise ProjectLifecycleError("PROJECT_BUSINESS_DOMAIN_INVALID")
    return domain


def normalize_project_obs_responsible_manager(value: object) -> str:
    """Normalise the project's responsible-manager label.

    CUBI's Enterprise OBS hierarchy is a separate domain. Until that reference
    exists, the project stores the manager label as a first-class attribute so
    Project Details can persist and read it back instead of showing a control
    that discards its value.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_OBS_RESPONSIBLE_MANAGER_INVALID")
    manager = value.strip()
    if len(manager) > MAX_PROJECT_OBS_MANAGER:
        raise ProjectLifecycleError("PROJECT_OBS_RESPONSIBLE_MANAGER_TOO_LONG")
    return manager


def normalize_project_website_url(value: object) -> str:
    """Normalise an optional http(s) project web-site address.

    Only absolute HTTP(S) URLs are accepted. The value is persisted verbatim
    (after trimming) so Project Details re-opens with exactly what the user
    saved, and a ``javascript:`` or scheme-relative entry is never stored.
    """
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_WEBSITE_URL_INVALID")
    url = value.strip()
    if not url:
        return ""
    if len(url) > MAX_PROJECT_WEBSITE_URL or any(character.isspace() for character in url):
        raise ProjectLifecycleError("PROJECT_WEBSITE_URL_INVALID")
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ProjectLifecycleError("PROJECT_WEBSITE_URL_INVALID") from exc
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ProjectLifecycleError("PROJECT_WEBSITE_URL_INVALID")
    if parsed.username or parsed.password:
        raise ProjectLifecycleError("PROJECT_WEBSITE_URL_INVALID")
    return url


def normalize_default_activity_type(value: object) -> str:
    if value is None or value == "":
        return "Task Dependent"
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_DEFAULT_ACTIVITY_TYPE_INVALID")
    activity_type = value.strip()
    if activity_type not in DEFAULT_ACTIVITY_TYPES:
        raise ProjectLifecycleError("PROJECT_DEFAULT_ACTIVITY_TYPE_INVALID")
    return activity_type


def normalize_default_percent_complete_type(value: object) -> str:
    if value is None or value == "":
        return "DURATION"
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_DEFAULT_PERCENT_COMPLETE_TYPE_INVALID")
    percent_type = value.strip().upper()
    if percent_type not in DEFAULT_PERCENT_COMPLETE_TYPES:
        raise ProjectLifecycleError("PROJECT_DEFAULT_PERCENT_COMPLETE_TYPE_INVALID")
    return percent_type


def normalize_default_duration_type(value: object) -> str:
    if value is None or value == "":
        return "Fixed Duration & Units"
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_DEFAULT_DURATION_TYPE_INVALID")
    duration_type = value.strip()
    if duration_type not in DEFAULT_DURATION_TYPES:
        raise ProjectLifecycleError("PROJECT_DEFAULT_DURATION_TYPE_INVALID")
    return duration_type


def normalize_default_cost_account_id(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_DEFAULT_COST_ACCOUNT_INVALID")
    account_id = value.strip()
    if not account_id:
        return ""
    if len(account_id) > 120 or any(ord(character) < 32 for character in account_id):
        raise ProjectLifecycleError("PROJECT_DEFAULT_COST_ACCOUNT_INVALID")
    return account_id


def normalize_obs_id(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_OBS_ID_INVALID")
    obs_id = value.strip()
    if not obs_id:
        return ""
    if len(obs_id) > 120 or any(ord(character) < 32 for character in obs_id):
        raise ProjectLifecycleError("PROJECT_OBS_ID_INVALID")
    return obs_id


def normalize_activity_id_affix(value: object, code: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ProjectLifecycleError(code)
    affix = value.strip()
    if len(affix) > MAX_ACTIVITY_ID_AFFIX or any(character.isspace() for character in affix):
        raise ProjectLifecycleError(code)
    return affix


def normalize_activity_id_increment(value: object) -> int:
    if value is None or value == "":
        return DEFAULT_ACTIVITY_ID_INCREMENT
    if isinstance(value, bool):
        raise ProjectLifecycleError("PROJECT_ACTIVITY_ID_INCREMENT_INVALID")
    if isinstance(value, str):
        try:
            value = int(value.strip())
        except ValueError as exc:
            raise ProjectLifecycleError("PROJECT_ACTIVITY_ID_INCREMENT_INVALID") from exc
    if not isinstance(value, int) or not 1 <= value <= MAX_ACTIVITY_ID_INCREMENT:
        raise ProjectLifecycleError("PROJECT_ACTIVITY_ID_INCREMENT_INVALID")
    return value


def normalize_increment_activity_id(value: object) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ProjectLifecycleError("PROJECT_INCREMENT_ACTIVITY_ID_INVALID")
    return value


def normalize_project_status(value: object) -> str:
    """Normalise a V26 project status to its stored form.

    The General tab offers Active, Inactive, Planned and What-If; the stored
    value keeps the Help labels' meaning in a stable snake_case form.
    """
    if not isinstance(value, str):
        raise ProjectLifecycleError("PROJECT_STATUS_INVALID")
    normalized = value.strip().lower().replace("-", "_").replace(" ", "_")
    if normalized not in PROJECT_STATUSES:
        raise ProjectLifecycleError("PROJECT_STATUS_INVALID")
    return normalized


@dataclass(frozen=True)
class ProjectStatusEvent:
    """Append-only record of one accepted project status change."""

    tenant_id: str
    project_id: str
    event_id: str
    from_status: str
    to_status: str
    actor_user_id: str
    recorded_at: datetime
    settings_revision: int

    def validate(self) -> None:
        for name, value in (
            ("tenant_id", self.tenant_id),
            ("project_id", self.project_id),
            ("event_id", self.event_id),
            ("actor_user_id", self.actor_user_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ProjectLifecycleError(f"INVALID_PROJECT_STATUS_EVENT_{name.upper()}")
        for name, value in (
            ("from_status", self.from_status),
            ("to_status", self.to_status),
        ):
            if value not in PROJECT_STATUSES:
                raise ProjectLifecycleError(f"INVALID_PROJECT_STATUS_EVENT_{name.upper()}")
        if not isinstance(self.recorded_at, datetime) or self.recorded_at.tzinfo is None:
            raise ProjectLifecycleError("INVALID_PROJECT_STATUS_EVENT_RECORDED_AT")
        if (
            isinstance(self.settings_revision, bool)
            or not isinstance(self.settings_revision, int)
            or self.settings_revision < 0
        ):
            raise ProjectLifecycleError("INVALID_PROJECT_STATUS_EVENT_REVISION")


def normalize_expected_revision(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProjectLifecycleError("PROJECT_REVISION_INVALID")
    return value


@dataclass(frozen=True)
class ProjectDefaultsApplicationEvent:
    """Append-only record of the project defaults applied to one new activity.

    The server writes this record; the client never supplies it. Each element
    stays empty when the request carried an explicit value, so the history
    shows exactly what the defaults contributed.
    """

    tenant_id: str
    project_id: str
    event_id: str
    activity_id: str
    applied_activity_type: str = ""
    applied_percent_complete_type: str = ""
    applied_duration_type: str = ""
    applied_cost_account_id: str = ""
    actor_user_id: str = ""
    recorded_at: datetime | None = None

    def validate(self) -> None:
        for name, value in (
            ("tenant_id", self.tenant_id),
            ("project_id", self.project_id),
            ("event_id", self.event_id),
            ("activity_id", self.activity_id),
            ("actor_user_id", self.actor_user_id),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ProjectLifecycleError(
                    f"INVALID_PROJECT_DEFAULTS_EVENT_{name.upper()}"
                )
        applied = (
            self.applied_activity_type,
            self.applied_percent_complete_type,
            self.applied_duration_type,
            self.applied_cost_account_id,
        )
        if not any(applied):
            raise ProjectLifecycleError("INVALID_PROJECT_DEFAULTS_EVENT_APPLIED")
        for value in applied:
            if not isinstance(value, str) or len(value) > 120:
                raise ProjectLifecycleError("INVALID_PROJECT_DEFAULTS_EVENT_APPLIED")
        if not isinstance(self.recorded_at, datetime) or self.recorded_at.tzinfo is None:
            raise ProjectLifecycleError(
                "INVALID_PROJECT_DEFAULTS_EVENT_RECORDED_AT"
            )


@dataclass(frozen=True)
class ProjectContext:
    tenant_id: str
    project_id: str
    revision: int
    user_id: str
    shared_reference: bool = False
    # --- the caller's standing in *this* project --------------------------
    account_type: str = ""
    project_level: str = ""
    is_project_owner: bool = False
    can_manage_members: bool = False
    can_manage_settings: bool = False
    wbs_scope_limited: bool = False
    wbs_roots: frozenset[str] = frozenset()
    legacy_unclassified: bool = False

    def document(self) -> dict[str, object]:
        """The response shape of this scope.

        ``asdict`` leaves a frozenset for the client's JSON encoder to stringify,
        which produced ``"wbs_roots": "frozenset()"`` in the project responses. The
        scope is a list of branch ids in the collaboration contract, so it is
        serialized as one here too.
        """

        payload = asdict(self)
        payload["wbs_roots"] = sorted(self.wbs_roots)
        return payload

    def authorization_context(self, roles: frozenset[str]) -> AuthorizationContext:
        return AuthorizationContext(
            tenant_id=self.tenant_id,
            project_id=self.project_id,
            user_id=self.user_id,
            roles=roles,
            shared_reference=self.shared_reference,
            account_type=self.account_type,
            project_level=self.project_level,
            is_project_owner=self.is_project_owner,
            can_manage_members=self.can_manage_members,
            can_manage_settings=self.can_manage_settings,
            wbs_scope_limited=self.wbs_scope_limited,
            wbs_roots=self.wbs_roots,
            legacy_unclassified=self.legacy_unclassified,
        )

    def with_grant(self, grant: object | None) -> "ProjectContext":
        """Attach one membership row (or none) to the resolved project scope."""

        return replace(
            self,
            project_level=str(getattr(grant, "level", "") or ""),
            is_project_owner=bool(getattr(grant, "is_owner", False)),
            can_manage_members=bool(getattr(grant, "can_manage_members", False)),
            can_manage_settings=bool(getattr(grant, "can_manage_settings", False)),
            wbs_scope_limited=bool(getattr(grant, "wbs_scope_limited", False)),
            wbs_roots=frozenset(getattr(grant, "wbs_roots", ()) or ()),
            legacy_unclassified=bool(
                getattr(grant, "legacy_unclassified", False)
            ),
        )


class ProjectCostAccountLookup(Protocol):
    """Read-only check that a cost account belongs to the project's hierarchy."""

    def cost_account_exists(
        self,
        tenant_id: str,
        project_id: str,
        project_revision: int,
        account_id: str,
    ) -> bool: ...


class ProjectOBSLookup(Protocol):
    """Read-only check that a Responsibility Structure node exists for the tenant."""

    def obs_node_exists(self, tenant_id: str, obs_id: str) -> bool: ...


class ProjectRepository(Protocol):
    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]: ...
    def get_for_user(self, tenant_id: str, project_id: str, user_id: str) -> ProjectSummary | None: ...
    def list_shared_reference_for_user(self, tenant_id: str) -> tuple[ProjectSummary, ...]: ...
    def is_shared_reference_project(self, tenant_id: str, project_id: str) -> bool: ...
    def create_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        name: str,
        *,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str = "",
        obs_responsible_manager: str = "",
        website_url: str = "",
        default_activity_type: str = "Task Dependent",
        default_percent_complete_type: str = "DURATION",
        default_duration_type: str = "Fixed Duration & Units",
        default_cost_account_id: str = "",
        obs_id: str = "",
        activity_id_prefix: str = "",
        activity_id_suffix: str = "",
        activity_id_increment: int = 10,
        increment_activity_id: bool = False,
    ) -> ProjectSummary: ...
    def update_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        expected_revision: int,
        name: str,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str | None = None,
        obs_responsible_manager: str | None = None,
        website_url: str | None = None,
        default_activity_type: str | None = None,
        default_percent_complete_type: str | None = None,
        default_duration_type: str | None = None,
        default_cost_account_id: str | None = None,
        obs_id: str | None = None,
        activity_id_prefix: str | None = None,
        activity_id_suffix: str | None = None,
        activity_id_increment: int | None = None,
        increment_activity_id: bool | None = None,
    ) -> ProjectSummary | None: ...
    def set_checkout_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        actor_user_id: str,
        changed_at: datetime,
    ) -> ProjectSummary | None: ...
    def set_status_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        status: str,
        expected_revision: int,
        actor_user_id: str,
        recorded_at: datetime,
    ) -> ProjectSummary | None: ...
    def status_history_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> tuple[ProjectStatusEvent, ...]: ...
    def record_defaults_application_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        activity_id: str,
        applied_activity_type: str,
        applied_percent_complete_type: str,
        applied_duration_type: str,
        applied_cost_account_id: str,
        actor_user_id: str,
        recorded_at: datetime,
    ) -> ProjectDefaultsApplicationEvent: ...
    def defaults_history_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]: ...


class SessionRepository(Protocol):
    def get(self, session_id: str) -> AuthenticatedSession | None: ...


class ProjectLifecycleService:
    """Authoritative session-bound project lifecycle boundary.

    The browser never supplies an authoritative tenant/user identity. A transport
    adapter resolves the opaque session first, then this service derives project
    context from that session and the authorized project repository.

    Creating a project also consults the administration store. The sixth field of the Admin Preferences
    ID Lengths tab is an application-wide parameter - "parameters and values that apply to all projects"
    (ch. 12 printed p. 3 of 49, administration chunk 36 printed p. 1 of 7) - so the maximum a new project ID
    is measured against comes from the tenant's application-wide row, which exists before the project does.
    """

    def __init__(
        self,
        sessions: SessionRepository,
        projects: ProjectRepository,
        policy: RoleBasedAuthorizationPolicy,
        cost_accounts: ProjectCostAccountLookup | None = None,
        obs_nodes: ProjectOBSLookup | None = None,
        access: ProjectAccessResolver | None = None,
        id_lengths: P6IdLengthPolicy | None = None,
    ) -> None:
        self._sessions = sessions
        self._projects = projects
        self._policy = policy
        self._cost_accounts = cost_accounts
        self._obs_nodes = obs_nodes
        # The project-collaboration store. Absent only in the unit harnesses that
        # predate it, where the legacy role tokens still decide project access.
        self._access = access
        # The Admin Preferences ID Lengths tab, read live over the preferences store. Absent only where no
        # Administration window is composed, and an absent policy answers with the tab's widest length -
        # the same fail-open convention the other five codes follow.
        self._id_lengths = id_lengths

    def _grant_for(
        self, session: AuthenticatedSession, project_id: str
    ) -> object | None:
        """One membership row for this account and project, or ``None``.

        Read per request rather than cached on the session: revoking a
        collaborator must cut their access on the next call, not on their next
        sign-in.
        """

        if self._access is None or not project_id:
            return None
        return self._access.grant_for(session.tenant_id, project_id, session.user_id)

    def _shared_reference(self, project: ProjectSummary) -> bool:
        """Whether this project is one of the shared reference projects.

        The list gate and the open gate have to agree on the flag: the decision
        lets every authenticated account read a shared reference project, so a
        list gate that leaves it out hides those projects from a Pro User.
        """

        shared_check = getattr(self._projects, "is_shared_reference_project", None)
        return bool(
            callable(shared_check)
            and shared_check(project.tenant_id, project.project_id)
        )

    def _unclassified_project(self, session: AuthenticatedSession, project_id: str) -> bool:
        """Whether this project stands outside the account-type decision.

        A project is *classified* once the collaboration store recorded who owns
        it. Everything else predates the decision: the unit harnesses that never
        wire a store, and the projects an earlier deployment seeded or an importer
        created, which have membership rows but no owner. There the account keeps
        the authority its role tokens carried before, because stating a level the
        owner never chose is exactly how a live collaborator gets dropped without
        a migration plan - which this decision forbids.
        """

        if self._access is None or not project_id:
            return True
        owner = getattr(self._access, "owner", None)
        if not callable(owner):
            return True
        try:
            return not str(owner(session.tenant_id, project_id) or "")
        except Exception:  # a database whose schema predates step 44
            return True

    def _standing(
        self,
        context: AuthorizationContext | ProjectContext,
        session: AuthenticatedSession,
        project_id: str,
        grant: object | None,
    ) -> AuthorizationContext | ProjectContext:
        """The context, marked so an old project keeps its legacy reach."""

        if grant is not None or not self._unclassified_project(session, project_id):
            return context
        return replace(context, legacy_unclassified=True)

    def session(self, session_id: str, *, now: datetime) -> AuthenticatedSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise SessionError("SESSION_NOT_FOUND")
        session.validate(now=now)
        return session

    def list_shared_reference_projects(
        self, session_id: str, *, now: datetime
    ) -> tuple[ProjectSummary, ...]:
        session = self.session(session_id, now=now)
        list_shared = getattr(self._projects, "list_shared_reference_for_user", None)
        if not callable(list_shared):
            return ()
        return tuple(list_shared(session.tenant_id))

    def list_projects(
        self, session_id: str, *, now: datetime
    ) -> tuple[ProjectSummary, ...]:
        session = self.session(session_id, now=now)
        list_owner = getattr(self._projects, "list_for_platform_owner", None)
        if is_platform_owner(session.roles) and callable(list_owner):
            listed = list_owner(session.tenant_id)
        else:
            listed = self._projects.list_for_user(session.tenant_id, session.user_id)
        # Membership decides which rows the query may return; the account type and
        # that project's access level decide whether this session may read it. Both
        # gates apply, so a membership row alone cannot surface a project and a
        # role alone cannot reach a project the account is not on.
        # The stored column, not the role-derived value: an account that has been
        # migrated is judged on its membership rows, while a session from before
        # the migration keeps its legacy role authority until it is rewritten.
        account_type = session.account_type
        visible: list[ProjectSummary] = []
        for project in listed:
            grant = self._grant_for(session, project.project_id)
            context = AuthorizationContext(
                tenant_id=project.tenant_id,
                project_id=project.project_id,
                user_id=session.user_id,
                roles=session.roles,
                shared_reference=self._shared_reference(project),
                account_type=account_type,
            ).with_grant(grant)
            if self._policy.is_allowed(
                self._standing(context, session, project.project_id, grant),
                Permission.PROJECT_READ,
            ):
                visible.append(project)
        return tuple(visible)

    def _project_for_session(
        self, session: AuthenticatedSession, project_id: str
    ) -> ProjectSummary | None:
        """Resolve a project without letting a missing membership hide it from
        the platform owner, whose effective role is project administrator in
        every project of its tenant."""
        if is_platform_owner(session.roles):
            lookup = getattr(self._projects, "get_for_platform_owner", None)
            if callable(lookup):
                project = lookup(session.tenant_id, project_id)
                if project is not None:
                    return project
        return self._projects.get_for_user(
            session.tenant_id, project_id, session.user_id
        )

    def _project_write_scope(self, session: AuthenticatedSession) -> dict[str, bool]:
        """Repository flag that applies the owner's project-wide write scope.

        Kept out of the call for ordinary sessions so every repository keeps
        enforcing its membership predicate unchanged.
        """
        return {"platform_owner": True} if is_platform_owner(session.roles) else {}

    def _context_for_project(
        self, session: AuthenticatedSession, project: ProjectSummary
    ) -> ProjectContext:
        """Resolve the project scope *with* this account's standing in it.

        One place reads the membership row, so every caller downstream — the
        project open, the workspace read, the P6 registers, the lifecycle edits —
        decides from the same grant instead of re-deriving it.
        """

        grant = self._grant_for(session, project.project_id)
        context = ProjectContext(
            tenant_id=project.tenant_id,
            project_id=project.project_id,
            revision=project.revision,
            user_id=session.user_id,
            shared_reference=self._shared_reference(project),
            account_type=session.account_type,
        ).with_grant(grant)
        return self._standing(context, session, project.project_id, grant)

    def _open_project_for_session(
        self, session: AuthenticatedSession, project_id: str
    ) -> ProjectContext:
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        context = self._context_for_project(session, project)
        self._policy.require(
            context.authorization_context(session.roles), Permission.PROJECT_READ
        )
        return context

    def open_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> ProjectContext:
        session = self.session(session_id, now=now)
        return self._open_project_for_session(session, project_id)

    def authorize_project(
        self,
        session_id: str,
        project_id: str,
        permission: Permission,
        *,
        now: datetime,
    ) -> ProjectContext:
        """Resolve scope once from the authenticated session, then enforce permission."""
        session = self.session(session_id, now=now)
        context = self._open_project_for_session(session, project_id)
        self._policy.require(context.authorization_context(session.roles), permission)
        return context

    def create_project(
        self,
        session_id: str,
        project_id: str,
        name: str,
        *,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str = "",
        obs_responsible_manager: str = "",
        website_url: str = "",
        default_activity_type: str = "Task Dependent",
        default_percent_complete_type: str = "DURATION",
        default_duration_type: str = "Fixed Duration & Units",
        default_cost_account_id: str = "",
        obs_id: str = "",
        activity_id_prefix: str = "",
        activity_id_suffix: str = "",
        activity_id_increment: int = 10,
        increment_activity_id: bool = False,
        now: datetime,
    ) -> ProjectContext:
        session = self.session(session_id, now=now)
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProjectLifecycleError("PROJECT_ID_REQUIRED")
        if not isinstance(name, str) or not name.strip():
            raise ProjectLifecycleError("PROJECT_NAME_REQUIRED")
        # Creation is an account-type rule, not a project permission: the project
        # and its owner row do not exist yet, so there is nothing to be a member
        # of. A Pro User may create a project without any organizational
        # membership; a Free User may not. A session from before the account
        # column keeps the authority it always had (project.admin) so no existing
        # account loses the ability it was given.
        #
        # ``personal_space`` is the same kind of account-level fact and comes from
        # the same place: the identity row, never the request. It answers for the
        # account that registered itself through ``POST /api/signup``, which holds
        # only the least-privilege ``viewer`` profile and therefore has no
        # ``project.admin`` token to be judged by.
        creation_context = AuthorizationContext(
            tenant_id=session.tenant_id,
            project_id=project_id,
            user_id=session.user_id,
            roles=session.roles,
            account_type=session.account_type,
            personal_space=bool(getattr(session, "self_registered", False)),
        )
        if not self._policy.can_create_project(creation_context):
            # Two different refusals reach this point. A Free User is refused by the
            # decision itself; any other account is refused by the "Add Projects"
            # privilege its role tokens do not carry, which is what the contract
            # reported before the decision and what the scenario tests assert. An
            # account that registered itself never reaches the second refusal for
            # its own space: ``viewer`` is simply not the profile that rule reads.
            if creation_context.effective_account_type == ACCOUNT_FREE_USER:
                raise AuthorizationError(
                    "authorization denied for account_type="
                    f"{ACCOUNT_FREE_USER}: PROJECT_CREATE_FORBIDDEN"
                )
            raise AuthorizationError("authorization denied for permission=project.admin")
        # The sixth field of the ID Lengths tab, "Project ID maximum characters" (ch. 12 printed p. 6 of 49
        # prints the field list, ch. 14 printed p. 72 the same tab). A project being created has no
        # preferences row of its own, so the ceiling is read from the tenant's application-wide row - the
        # tier ch. 12 printed p. 3 of 49 describes and the half of D-711 that was open until it existed.
        # Where no application-wide row was ever written, the tab's shipped maximum answers, so an
        # organization that never set one can still create what it could create before. The platform-owner
        # exemption rides the same ``for_actor`` predicate the other five codes use.
        try:
            limits_or_defaults(
                self._id_lengths,
                session.tenant_id,
                APPLICATION_SCOPE_PROJECT_ID,
                actor_roles=session.roles,
            ).check("project_id", project_id.strip())
        except P6IdLengthError as exc:
            raise ProjectLifecycleError(exc.code) from exc
        normalized_description = normalize_project_description(description)
        normalized_start_date = normalize_project_start_date(start_date)
        normalized_date_system = normalize_project_date_system(date_system)
        normalized_calendar_id = normalize_project_calendar_id(primary_calendar_id)
        normalized_business_domain = normalize_project_business_domain(business_domain)
        normalized_obs_manager = normalize_project_obs_responsible_manager(
            obs_responsible_manager
        )
        normalized_website_url = normalize_project_website_url(website_url)
        normalized_default_cost_account_id = normalize_default_cost_account_id(
            default_cost_account_id
        )
        # A project that is being created cannot yet own a cost-account
        # hierarchy, so a non-empty reference cannot be verified.
        if normalized_default_cost_account_id:
            raise ProjectLifecycleError("PROJECT_DEFAULT_COST_ACCOUNT_NOT_FOUND")
        normalized_obs_id = normalize_obs_id(obs_id)
        if normalized_obs_id:
            if self._obs_nodes is None:
                raise ProjectLifecycleError("PROJECT_OBS_NODE_UNAVAILABLE")
            if not self._obs_nodes.obs_node_exists(session.tenant_id, normalized_obs_id):
                raise ProjectLifecycleError("PROJECT_OBS_NODE_NOT_FOUND")
        project = self._projects.create_for_user(
            session.tenant_id,
            session.user_id,
            project_id.strip(),
            name.strip(),
            description=normalized_description,
            start_date=normalized_start_date,
            date_system=normalized_date_system,
            primary_calendar_id=normalized_calendar_id,
            business_domain=normalized_business_domain,
            obs_responsible_manager=normalized_obs_manager,
            website_url=normalized_website_url,
            default_activity_type=normalize_default_activity_type(
                default_activity_type
            ),
            default_percent_complete_type=normalize_default_percent_complete_type(
                default_percent_complete_type
            ),
            default_duration_type=normalize_default_duration_type(
                default_duration_type
            ),
            default_cost_account_id=normalized_default_cost_account_id,
            obs_id=normalized_obs_id,
            activity_id_prefix=normalize_activity_id_affix(
                activity_id_prefix, "PROJECT_ACTIVITY_ID_PREFIX_INVALID"
            ),
            activity_id_suffix=normalize_activity_id_affix(
                activity_id_suffix, "PROJECT_ACTIVITY_ID_SUFFIX_INVALID"
            ),
            activity_id_increment=normalize_activity_id_increment(
                activity_id_increment
            ),
            increment_activity_id=normalize_increment_activity_id(
                increment_activity_id
            ),
        )
        # The creator becomes the project owner in the same request: the decision
        # says the one who creates a project invites, re-levels and revokes the
        # members of *that* project, and that authority has to be a recorded row
        # rather than an inference from a role. A runtime without an access store
        # keeps the previous behaviour of a plain membership row.
        ensure_owner = getattr(self._access, "ensure_owner", None)
        if callable(ensure_owner):
            ensure_owner(project.tenant_id, project.project_id, session.user_id)
        return self._context_for_project(session, project)

    def _member_management_context(
        self, session: AuthenticatedSession, project_id: str, permission: Permission
    ) -> ProjectContext:
        """Authorise a member-management call, then hand back the project scope.

        The grant on the row is what decides it: the project owner, or a member the
        owner explicitly gave ``can_manage_members``. No global role except the
        owner's own account can reach here, and a session that is not on the
        project cannot manage it either.
        """

        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        context = self._context_for_project(session, project)
        self._policy.require(context.authorization_context(session.roles), permission)
        return context

    def project_members(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[dict, ...]:
        session = self.session(session_id, now=now)
        context = self._member_management_context(
            session, project_id, Permission.PROJECT_MEMBERS_MANAGE
        )
        if self._access is None:
            return tuple(
                {
                    "user_id": user_id,
                    "level": "",
                    "is_owner": False,
                    "can_manage_members": False,
                    "can_manage_settings": False,
                    "wbs_scope_limited": False,
                    "wbs_roots": [],
                }
                for user_id in getattr(
                    self._projects, "member_ids", lambda *a: ()
                )(context.tenant_id, context.project_id)
            )
        return tuple(
            grant.as_dict()
            for grant in self._access.list_members(context.tenant_id, context.project_id)
        )

    def invite_project_member(
        self,
        session_id: str,
        project_id: str,
        *,
        target_user_id: str,
        level: str,
        can_manage_members: bool = False,
        can_manage_settings: bool = False,
        wbs_roots: tuple[str, ...] = (),
        now: datetime,
    ) -> dict:
        session = self.session(session_id, now=now)
        context = self._member_management_context(
            session, project_id, Permission.PROJECT_MEMBERS_MANAGE
        )
        if self._access is None:
            raise ProjectLifecycleError("PROJECT_COLLABORATION_UNAVAILABLE")
        grant = self._access.grant(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            target_user_id=target_user_id,
            level=level,
            can_manage_members=can_manage_members,
            can_manage_settings=can_manage_settings,
            wbs_roots=wbs_roots,
        )
        return grant.as_dict()

    def revoke_project_member(
        self,
        session_id: str,
        project_id: str,
        *,
        target_user_id: str,
        now: datetime,
    ) -> dict:
        """Drop a collaborator's membership row.

        The next request re-reads the grant through :meth:`_context_for_project`,
        so removal takes effect immediately; nothing caches a project permission
        across requests.
        """

        session = self.session(session_id, now=now)
        context = self._member_management_context(
            session, project_id, Permission.PROJECT_MEMBERS_MANAGE
        )
        if self._access is None:
            raise ProjectLifecycleError("PROJECT_COLLABORATION_UNAVAILABLE")
        removed = self._access.revoke(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            target_user_id=target_user_id,
        )
        return {
            "tenant_id": context.tenant_id,
            "project_id": context.project_id,
            "user_id": target_user_id,
            "revoked": bool(removed),
        }

    def set_project_member_wbs_scope(
        self,
        session_id: str,
        project_id: str,
        *,
        target_user_id: str,
        wbs_roots: tuple[str, ...],
        now: datetime,
    ) -> dict:
        session = self.session(session_id, now=now)
        context = self._member_management_context(
            session, project_id, Permission.PROJECT_MEMBERS_MANAGE
        )
        if self._access is None:
            raise ProjectLifecycleError("PROJECT_COLLABORATION_UNAVAILABLE")
        grant = self._access.set_wbs_scope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            target_user_id=target_user_id,
            wbs_roots=wbs_roots,
        )
        return grant.as_dict()

    def get_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> ProjectSummary:
        session = self.session(session_id, now=now)
        self._open_project_for_session(session, project_id)
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        return project

    def supports_project_delete(self) -> bool:
        """Whether the project repository wired here can delete a project (DEC-023)."""

        return callable(getattr(self._projects, "delete_for_user", None))

    def delete_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> dict[str, object]:
        """Delete one project and every project-scoped row it owns (DEC-023).

        The caller must hold project-admin authority on the project. Shared reference
        projects are read-only for every account. A composition whose repository has
        no deletion path refuses with ``PROJECT_DELETE_UNAVAILABLE`` instead of leaving
        the project half-removed.
        """

        session = self.session(session_id, now=now)
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        context = self._context_for_project(session, project)
        self._policy.require(
            context.authorization_context(session.roles), Permission.PROJECT_ADMIN
        )
        if self._shared_reference(project):
            raise ProjectLifecycleError("PROJECT_SHARED_REFERENCE_READ_ONLY")
        delete = getattr(self._projects, "delete_for_user", None)
        if not callable(delete):
            raise ProjectLifecycleError("PROJECT_DELETE_UNAVAILABLE")
        removed = delete(session.tenant_id, session.user_id, project_id)
        return {
            "tenant_id": session.tenant_id,
            "project_id": project_id,
            "deleted": True,
            "removed": dict(removed or {}),
        }

    def update_project(
        self,
        session_id: str,
        project_id: str,
        *,
        name: str,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str | None = None,
        obs_responsible_manager: str | None = None,
        website_url: str | None = None,
        default_activity_type: str | None = None,
        default_percent_complete_type: str | None = None,
        default_duration_type: str | None = None,
        default_cost_account_id: str | None = None,
        obs_id: str | None = None,
        activity_id_prefix: str | None = None,
        activity_id_suffix: str | None = None,
        activity_id_increment: int | None = None,
        increment_activity_id: bool | None = None,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        """Replace project metadata under optimistic-concurrency control.

        ``expected_revision`` is the configuration revision the editor loaded
        (``ProjectSummary.settings_revision``), not the workspace data revision.
        A stale value never overwrites newer metadata: the repository performs a
        conditional update and the service reports a conflict for the caller to
        resolve by reloading.
        """
        session = self.session(session_id, now=now)
        existing = self._project_for_session(session, project_id)
        if existing is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, existing).authorization_context(
                session.roles
            ),
            Permission.PROJECT_ADMIN,
        )
        # A checked-out project is editable only by the session that checked it
        # out. This guard runs before validation so a blocked editor gets the
        # checkout conflict rather than a misleading field error.
        if (
            existing.checkout_state == "checked_out"
            and existing.checked_out_by
            and existing.checked_out_by != session.user_id
        ):
            raise ProjectLifecycleError("PROJECT_CHECKED_OUT_BY_OTHER")
        if not isinstance(name, str) or not name.strip():
            raise ProjectLifecycleError("PROJECT_NAME_REQUIRED")
        revision = normalize_expected_revision(expected_revision)
        normalized_description = normalize_project_description(description)
        normalized_start_date = normalize_project_start_date(start_date)
        normalized_date_system = normalize_project_date_system(date_system)
        normalized_calendar_id = normalize_project_calendar_id(primary_calendar_id)
        # ``None`` keeps the stored classification: a client that only edits
        # the name must not silently erase the Business Domain. An explicit
        # empty string clears it.
        normalized_business_domain = (
            None
            if business_domain is None
            else normalize_project_business_domain(business_domain)
        )
        normalized_obs_manager = (
            None
            if obs_responsible_manager is None
            else normalize_project_obs_responsible_manager(obs_responsible_manager)
        )
        normalized_website_url = (
            None
            if website_url is None
            else normalize_project_website_url(website_url)
        )
        # A ``None`` value keeps the stored default (used by metadata-only
        # clients); an explicit value replaces it. Changing a default never
        # rewrites existing activities.
        normalized_default_activity_type = (
            None
            if default_activity_type is None
            else normalize_default_activity_type(default_activity_type)
        )
        normalized_default_percent_complete_type = (
            None
            if default_percent_complete_type is None
            else normalize_default_percent_complete_type(default_percent_complete_type)
        )
        normalized_default_duration_type = (
            None
            if default_duration_type is None
            else normalize_default_duration_type(default_duration_type)
        )
        normalized_default_cost_account_id = (
            None
            if default_cost_account_id is None
            else normalize_default_cost_account_id(default_cost_account_id)
        )
        if normalized_default_cost_account_id:
            if self._cost_accounts is None:
                raise ProjectLifecycleError("PROJECT_DEFAULT_COST_ACCOUNT_UNAVAILABLE")
            if not self._cost_accounts.cost_account_exists(
                existing.tenant_id,
                existing.project_id,
                existing.revision,
                normalized_default_cost_account_id,
            ):
                raise ProjectLifecycleError("PROJECT_DEFAULT_COST_ACCOUNT_NOT_FOUND")
        normalized_obs_id = None if obs_id is None else normalize_obs_id(obs_id)
        if normalized_obs_id:
            if self._obs_nodes is None:
                raise ProjectLifecycleError("PROJECT_OBS_NODE_UNAVAILABLE")
            if not self._obs_nodes.obs_node_exists(
                existing.tenant_id, normalized_obs_id
            ):
                raise ProjectLifecycleError("PROJECT_OBS_NODE_NOT_FOUND")
        normalized_activity_id_prefix = (
            None
            if activity_id_prefix is None
            else normalize_activity_id_affix(
                activity_id_prefix, "PROJECT_ACTIVITY_ID_PREFIX_INVALID"
            )
        )
        normalized_activity_id_suffix = (
            None
            if activity_id_suffix is None
            else normalize_activity_id_affix(
                activity_id_suffix, "PROJECT_ACTIVITY_ID_SUFFIX_INVALID"
            )
        )
        normalized_activity_id_increment = (
            None
            if activity_id_increment is None
            else normalize_activity_id_increment(activity_id_increment)
        )
        normalized_increment_activity_id = (
            None
            if increment_activity_id is None
            else normalize_increment_activity_id(increment_activity_id)
        )
        updated = self._projects.update_for_user(
            session.tenant_id,
            session.user_id,
            project_id,
            expected_revision=revision,
            name=name.strip(),
            description=normalized_description,
            start_date=normalized_start_date,
            date_system=normalized_date_system,
            primary_calendar_id=normalized_calendar_id,
            business_domain=normalized_business_domain,
            obs_responsible_manager=normalized_obs_manager,
            website_url=normalized_website_url,
            default_activity_type=normalized_default_activity_type,
            default_percent_complete_type=normalized_default_percent_complete_type,
            default_duration_type=normalized_default_duration_type,
            default_cost_account_id=normalized_default_cost_account_id,
            obs_id=normalized_obs_id,
            activity_id_prefix=normalized_activity_id_prefix,
            activity_id_suffix=normalized_activity_id_suffix,
            activity_id_increment=normalized_activity_id_increment,
            increment_activity_id=normalized_increment_activity_id,
            **self._project_write_scope(session),
        )
        if updated is None:
            if self._project_for_session(session, project_id) is None:
                raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
            raise ProjectLifecycleError("PROJECT_REVISION_CONFLICT")
        return updated

    def set_project_status(
        self,
        session_id: str,
        project_id: str,
        *,
        status: str,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        """Change the V26 project status under the configuration revision guard.

        Setting the status a project already has is a no-op: it returns the
        stored row without bumping the revision or appending an event, so a
        retried request cannot create duplicate history.
        """
        session = self.session(session_id, now=now)
        existing = self._project_for_session(session, project_id)
        if existing is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, existing).authorization_context(
                session.roles
            ),
            Permission.PROJECT_ADMIN,
        )
        if (
            existing.checkout_state == "checked_out"
            and existing.checked_out_by
            and existing.checked_out_by != session.user_id
        ):
            raise ProjectLifecycleError("PROJECT_CHECKED_OUT_BY_OTHER")
        normalized_status = normalize_project_status(status)
        revision = normalize_expected_revision(expected_revision)
        if existing.status == normalized_status:
            return existing
        updated = self._projects.set_status_for_user(
            session.tenant_id,
            session.user_id,
            project_id,
            status=normalized_status,
            expected_revision=revision,
            actor_user_id=session.user_id,
            recorded_at=now,
            **self._project_write_scope(session),
        )
        if updated is None:
            if self._project_for_session(session, project_id) is None:
                raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
            raise ProjectLifecycleError("PROJECT_REVISION_CONFLICT")
        return updated

    def set_project_checkout(
        self,
        session_id: str,
        project_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        """Check a project out or in under the configuration revision guard.

        Checkout is an exclusive-edit lease: while another user holds it, this
        service rejects metadata and status edits. Repeating the current state
        is idempotent and does not bump the revision. The repository performs a
        conditional write so two simultaneous checkout requests cannot both
        win.
        """
        session = self.session(session_id, now=now)
        if not isinstance(checked_out, bool):
            raise ProjectLifecycleError("PROJECT_CHECKOUT_STATE_INVALID")
        existing = self._project_for_session(session, project_id)
        if existing is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, existing).authorization_context(
                session.roles
            ),
            Permission.PROJECT_ADMIN,
        )
        revision = normalize_expected_revision(expected_revision)
        if checked_out:
            if existing.checkout_state == "checked_out":
                if existing.checked_out_by == session.user_id:
                    return existing
                raise ProjectLifecycleError("PROJECT_CHECKOUT_CONFLICT")
        else:
            if existing.checkout_state != "checked_out":
                return existing
            if existing.checked_out_by != session.user_id:
                raise ProjectLifecycleError("PROJECT_CHECKOUT_CONFLICT")
        updated = self._projects.set_checkout_for_user(
            session.tenant_id,
            session.user_id,
            project_id,
            checked_out=checked_out,
            expected_revision=revision,
            actor_user_id=session.user_id,
            changed_at=now,
            **self._project_write_scope(session),
        )
        if updated is None:
            current = self._project_for_session(session, project_id)
            if current is None:
                raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
            if current.settings_revision != revision:
                raise ProjectLifecycleError("PROJECT_REVISION_CONFLICT")
            raise ProjectLifecycleError("PROJECT_CHECKOUT_CONFLICT")
        return updated

    def project_status_history(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[ProjectStatusEvent, ...]:
        session = self.session(session_id, now=now)
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, project).authorization_context(
                session.roles
            ),
            Permission.PROJECT_READ,
        )
        return self._projects.status_history_for_user(
            session.tenant_id,
            project_id,
            session.user_id,
            **self._project_write_scope(session),
        )

    def record_defaults_application(
        self,
        session_id: str,
        project_id: str,
        *,
        activity_id: str,
        applied_activity_type: str = "",
        applied_percent_complete_type: str = "",
        applied_duration_type: str = "",
        applied_cost_account_id: str = "",
        now: datetime,
    ) -> ProjectDefaultsApplicationEvent:
        """Record the defaults a creation request actually inherited.

        Called by the activity route after the activity is stored. The actor
        and timestamp come from the authenticated session, never the request
        body, and the event identity is deterministic so a retried write cannot
        duplicate the history row.
        """
        session = self.session(session_id, now=now)
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, project).authorization_context(
                session.roles
            ),
            Permission.PROJECT_WRITE,
        )
        event = ProjectDefaultsApplicationEvent(
            tenant_id=project.tenant_id,
            project_id=project.project_id,
            event_id=f"{project.project_id}@{activity_id}",
            activity_id=activity_id,
            applied_activity_type=applied_activity_type,
            applied_percent_complete_type=applied_percent_complete_type,
            applied_duration_type=applied_duration_type,
            applied_cost_account_id=applied_cost_account_id,
            actor_user_id=session.user_id,
            recorded_at=now,
        )
        event.validate()
        return self._projects.record_defaults_application_for_user(
            session.tenant_id,
            session.user_id,
            project.project_id,
            activity_id=event.activity_id,
            applied_activity_type=event.applied_activity_type,
            applied_percent_complete_type=event.applied_percent_complete_type,
            applied_duration_type=event.applied_duration_type,
            applied_cost_account_id=event.applied_cost_account_id,
            actor_user_id=event.actor_user_id,
            recorded_at=now,
        )

    def project_defaults_history(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]:
        session = self.session(session_id, now=now)
        project = self._project_for_session(session, project_id)
        if project is None:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED")
        self._policy.require(
            self._context_for_project(session, project).authorization_context(
                session.roles
            ),
            Permission.PROJECT_READ,
        )
        return self._projects.defaults_history_for_user(
            session.tenant_id,
            project_id,
            session.user_id,
            **self._project_write_scope(session),
        )

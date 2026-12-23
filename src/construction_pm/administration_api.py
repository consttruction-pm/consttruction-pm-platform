"""Versioned transport adapter for project administration."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Mapping, Protocol

from .administration_application import (
    AdministrationApplicationService,
    AdministrationAuthorizationError,
)
from .administration_persistence import (
    CONSENT_STATUS_UNRESPONDED,
    DICTIONARY_CODES,
    AdminCurrency,
    AdministrationPersistenceError,
    AdministrationPreferences,
    ConsentNotice,
    DictionaryEntry,
    NotebookNote,
)
from .application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_PRO_USER,
    AuthorizationContext,
    Permission,
    default_role_permissions,
    normalize_account_type,
)
from .exception_sites import (
    SITE_TEMPLATE_SCHEMES,
    parse_exception_sites,
)
from .administration_scope import (
    APPLICATION_SCOPE_PROJECT_ID,
    SCOPE_APPLICATION,
    SCOPE_PROJECT,
)
from .p6_data_limits import DataLimits, P6DataLimitError
from .p6_earned_value_defaults import (
    EV_TAB_LABELS,
    EarnedValueDefaults,
    P6EarnedValueDefaultsError,
)
from .p6_id_lengths import IdLengths, P6IdLengthError
from .p6_summarize_periods import (
    P6SummarizePeriodError,
    SUMMARIZE_PERIOD_LABELS,
    SummarizePeriods,
)
from .p6_time_periods import P6TimePeriodError, TimePeriods
from .free_user_forms import FreeUserFormStore
from .privilege_gates import (
    BRIDGE_PERMISSION,
    ENGINEERING_MODULE,
    GateDecision,
    RoutePrivilege,
    evaluate_gate,
    evaluate_module_gate,
    evaluate_project_access_gate,
)
from .security_privileges import (
    GLOBAL_SCOPE,
    PRIVILEGE_BY_KEY,
    PROJECT_SCOPE,
    catalogue_payload,
)
from .security_profiles import (
    CONTRACT_VERSION,
    INVALID_SCOPE,
    Actor,
    SecurityProfileError,
    SecurityProfileService,
    TargetUser,
)
from .user_directory import (
    DIRECTORY_UNAVAILABLE,
    USER_NOT_FOUND,
    UserDirectoryService,
)
from .p6_financial_period_calendar_api import (
    FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE,
)

ADMIN_API_VERSION = "p6-administration-api.v1"

# G57530-01 p. 63 names the privilege that owns each half of the security area.
SECURITY_PROFILE_WRITE_PRIVILEGE = "global.add_edit_delete_security_profiles"
USER_WRITE_PRIVILEGE = "global.add_edit_delete_users"
# G57530-01 §6 p.52 reserves changing the base currency and adding view
# currencies to an Admin Superuser; the catalogue names that privilege at p.66.
CURRENCY_WRITE_PRIVILEGE = "global.add_edit_delete_currencies"
# G57530-01 §5 pp.43-51 and §4 p.36: the two boxes the Categories and
# Preferences writes are gated on (catalogue pp.61 and 66).
DICTIONARY_WRITE_PRIVILEGE = "global.add_edit_delete_categories"
PREFERENCE_WRITE_PRIVILEGE = "global.edit_admin_preferences"

# Accounts that hold the coarse CUBI administrator role before any profile has
# been assigned to them keep the write path open, so switching the Administration
# surface onto security profiles cannot lock out an administrator who could
# already reach it. The bridge disappears the moment a profile is assigned.
LEGACY_ADMIN_ROLE = "project_admin"
LEGACY_ADMIN_PRIVILEGES = frozenset(
    {
        SECURITY_PROFILE_WRITE_PRIVILEGE,
        USER_WRITE_PRIVILEGE,
        CURRENCY_WRITE_PRIVILEGE,
        DICTIONARY_WRITE_PRIVILEGE,
        PREFERENCE_WRITE_PRIVILEGE,
        # G57535-02 printed p.24 gates the financial period calendar register by
        # name, and the Administration window reaches it the same way it reaches
        # currencies, so the pre-profile administrator bridge covers it too.
        FINANCIAL_PERIOD_CALENDAR_WRITE_PRIVILEGE,
    }
)


def _preferences_dto(
    preferences: AdministrationPreferences, *, scope: str = ""
) -> dict[str, Any]:
    """The dialog's fields, and - when the caller knows it - which row answered.

    ``scope`` is ``project``, ``application`` or ``defaults``: the tier of
    :mod:`construction_pm.administration_scope` that produced the values. It is carried because the printed
    page describes two tiers of settings and a dialog that shows inherited values has to say so, rather
    than let an administrator read an application-wide number as a choice this project made.
    """

    dto: dict[str, Any] = {"contract_version": ADMIN_API_VERSION, **preferences.as_dict()}
    if scope:
        dto["scope"] = scope
    return dto


#: The keys ``PUT /administration/application-preferences`` may name. Every one of them is a control the
#: printed dialog carries on a tab, so the application-wide row can hold what the tab holds. ``view_currency``
#: is deliberately missing: Admin, Currencies is keyed on (tenant, project) in CUBI, so an application-wide
#: row has no currency list to choose from, and a body that names it is refused by name below rather than
#: dropped - the same reason the project path refuses a key the tab has never heard of. The two envelope
#: keys a read returns (``expected_revision``, ``contract_version``) are not row fields, so a body that
#: echoes the DTO it was given stays legal.
APPLICATION_PREFERENCE_FIELDS = frozenset(
    {
        "currency",
        "unit_of_measure",
        "date_display",
        "decimal_places",
        "fiscal_year_start_month",
        "wbs_category_name",
        "password_policy_enabled",
        "code_separator",
        "week_start_day",
        "default_activity_duration",
        "invalid_document_types",
        "exception_sites",
        "id_lengths",
        "data_limits",
        "time_periods",
        "summarize_periods",
        "earned_value",
        "online_help_url",
        "online_help_f1_enabled",
        "industry_type",
    }
)

REFUSED_APPLICATION_FIELDS = {
    "view_currency": "ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED"
}


def application_record_from_changes(
    current: AdministrationPreferences,
    changes: Mapping[str, Any],
    *,
    tenant_id: str,
    expected_revision: int,
) -> AdministrationPreferences:
    """The application-wide row a body asks for, merged over the row the tenant holds.

    Merging happens over ``current`` - the stored application row, or the shipped defaults where nobody has
    written one - and not over the defaults, because this surface patches one tab of a dialog whose result
    bounds every project that has never saved. A body that names ``{"project_id": 12}`` inside ``id_lengths``
    changes that one maximum and leaves the other five as the administrator set them. A section the tab
    refuses is reported with the tab's own code, which is what marks the control in the dialog.
    """

    if not isinstance(changes, Mapping):
        raise AdministrationPersistenceError("INVALID_ADMIN_APPLICATION_PAYLOAD")
    for key, code in REFUSED_APPLICATION_FIELDS.items():
        if key in changes:
            raise AdministrationPersistenceError(code)
    unknown = sorted(
        str(key)
        for key in changes
        if key not in APPLICATION_PREFERENCE_FIELDS
        and key not in ("expected_revision", "contract_version")
    )
    if unknown:
        raise AdministrationPersistenceError("INVALID_ADMIN_APPLICATION_FIELD")

    def _kept(key: str) -> object:
        return changes[key] if key in changes else getattr(current, key)

    def _text(key: str, *, fold: Any = lambda v: v.strip()) -> str:
        return fold(str(_kept(key) or ""))

    def _section(cls: Any, key: str) -> Any:
        # The tab's own guard runs here, unchanged: each of the five modules raises its own
        # ``ValueError`` subclass carrying the code, the field and the bound, and
        # ``update_application_preferences`` answers with that pair rather than with a
        # form-level code. Wrapping it would cost the dialog the field it has to mark.
        return cls.merged(getattr(current, key), changes.get(key))

    return replace(
        current,
        tenant_id=tenant_id,
        project_id=APPLICATION_SCOPE_PROJECT_ID,
        revision=expected_revision,
        currency=_text("currency"),
        unit_of_measure=_text("unit_of_measure"),
        date_display=_text("date_display"),
        decimal_places=_kept("decimal_places"),
        fiscal_year_start_month=_kept("fiscal_year_start_month"),
        wbs_category_name=_text("wbs_category_name"),
        password_policy_enabled=bool(_kept("password_policy_enabled")),
        code_separator=_text("code_separator"),
        week_start_day=_text("week_start_day", fold=lambda v: v.strip().lower()),
        default_activity_duration=_text(
            "default_activity_duration", fold=lambda v: v.strip().lower()
        ),
        invalid_document_types=_text("invalid_document_types"),
        exception_sites=_kept("exception_sites"),
        id_lengths=_section(IdLengths, "id_lengths"),
        data_limits=_section(DataLimits, "data_limits"),
        time_periods=_section(TimePeriods, "time_periods"),
        summarize_periods=_section(SummarizePeriods, "summarize_periods"),
        earned_value=_section(EarnedValueDefaults, "earned_value"),
        online_help_url=_text("online_help_url"),
        online_help_f1_enabled=bool(_kept("online_help_f1_enabled")),
        industry_type=_text("industry_type"),
    )


def _tab_refusal(exc: Exception) -> dict[str, Any]:
    """A tab's own refusal, in the body the Administration dialog marks a field with.

    The project route answers these five error classes with the code the tab module raised plus
    the field it named (the clauses that sit between the Data Limits collapse and the
    ``ValueError`` collapse in ``src/construction_pm/http/project_lifecycle_routes.py``). The
    application-wide row runs the same guards, so it has to give the same answer: one stored
    number refusing twice with two different bodies is the bug, not the design.
    """

    code = str(getattr(exc, "code", "") or exc)
    if isinstance(exc, P6IdLengthError):
        detail: dict[str, Any] = {
            "kind": exc.kind,
            "limit": exc.limit,
            "length": exc.length,
        }
    elif isinstance(exc, (P6DataLimitError, P6TimePeriodError)):
        detail = {"kind": exc.kind, "limit": exc.limit, "value": exc.value}
    elif isinstance(exc, P6SummarizePeriodError):
        detail = {
            "field": exc.field,
            "label": SUMMARIZE_PERIOD_LABELS.get(str(exc.field), ""),
            "value": exc.value,
        }
    elif isinstance(exc, P6EarnedValueDefaultsError):
        detail = {
            "field": exc.field,
            "label": EV_TAB_LABELS.get(str(exc.field), ""),
            "value": exc.value,
        }
    else:  # pragma: no cover - the caller only passes the five classes above
        detail = {}
    return {
        "contract_version": ADMIN_API_VERSION,
        "code": code,
        "category": "validation",
        "message": code,
        "detail": detail,
    }


def _entry_dto(entry: DictionaryEntry) -> dict[str, Any]:
    return {"contract_version": ADMIN_API_VERSION, **entry.as_dict()}


def _note_dto(note: NotebookNote) -> dict[str, Any]:
    """One Activity Details notebook row, on the wire beside the entry it names."""

    return {"contract_version": ADMIN_API_VERSION, **note.as_dict()}


def _currency_dto(currency: AdminCurrency) -> dict[str, Any]:
    """One Admin, Currencies row, with the §6 exchange rate kept exact."""

    return {"contract_version": ADMIN_API_VERSION, **currency.as_dict()}


MEMBERSHIP_UNAVAILABLE = "PROJECT_MEMBERSHIP_STORE_UNAVAILABLE"
FREE_FORM_STORE_UNAVAILABLE = "FREE_FORM_STORE_UNAVAILABLE"
ACCOUNT_TYPE_NOT_FREE_USER = "ACCOUNT_TYPE_NOT_FREE_USER"
PROJECT_NOT_FOUND = "PROJECT_NOT_FOUND"

# Project Access rows are a project-store concern, not a security-profile one:
# the same table decides whether a login can list and open a project. Both the
# preview store and the production repository answer this shape.
class ProjectMembershipStore(Protocol):
    def project_exists(self, tenant_id: str, project_id: str) -> bool: ...

    def add_members(
        self, tenant_id: str, project_id: str, user_ids: tuple[str, ...]
    ) -> int: ...

    def remove_members(
        self, tenant_id: str, project_id: str, user_ids: tuple[str, ...]
    ) -> int: ...

    def member_ids(self, tenant_id: str, project_id: str) -> tuple[str, ...]: ...


def password_confirm_field(payload: Mapping[str, Any]) -> str | None:
    """The Users dialogs' second credential entry, read the same way everywhere.

    Add User and Password both type the password twice (G57535-02 pp. 493, 495;
    G57530-01 pp. 73, 75). An absent field and an empty string are not the same
    answer - the first says the caller has no confirmation field, the second says
    the operator left it blank - so only an absent or null value means "nothing to
    check here". The service compares it against the password and refuses a
    difference without repeating either value.
    """

    value = payload.get("password_confirm")
    return None if value is None else str(value)


@dataclass(frozen=True)
class AdministrationAPI:
    """Thin DTO boundary over the administration application service."""

    service: AdministrationApplicationService
    security_profiles: SecurityProfileService | None = None
    user_directory: UserDirectoryService | None = None
    # The store the Admin > Users > Project Access tab writes through: one row
    # per account and project, read back by the project list and the project-open
    # gate. The preview runtime hands it the ``preview_project_member`` store and
    # production the ``project_lifecycle_memberships`` repository, so granting
    # access works the same in both.
    project_membership: "ProjectMembershipStore | None" = None
    # The per-account form selection of a Free User (Admin > Users). It is a store
    # rather than a role because the decision says completing a form grants no
    # membership and no permission beyond that form, so it must not widen the
    # role matrix. Absent means no account can be a Free User yet.
    free_form_store: FreeUserFormStore | None = None

    def permission_matrix(self) -> dict[str, Any]:
        grants = default_role_permissions()
        permissions = sorted(permission.value for permission in Permission)
        return {
            "contract_version": ADMIN_API_VERSION,
            "roles": [
                {
                    "role": role,
                    "permissions": [
                        permission
                        for permission in permissions
                        if Permission(permission) in grants[role]
                    ],
                }
                for role in sorted(grants)
            ],
            "permissions": permissions,
        }

    def preferences(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            stored, scope = self.service.preferences_scoped(
                tenant_id=tenant_id, project_id=project_id, context=context
            )
            return _preferences_dto(stored, scope=scope)
        except Exception as exc:
            return self.service.error_dto(exc)

    def application_preferences(
        self, *, tenant_id: str, context: AuthorizationContext
    ) -> dict[str, Any]:
        """The tenant's application-wide row - the values a project with no row of its own shows.

        ch. 12 printed p. 3 of 49 defines the dialog's contents as "application-wide parameters and values
        that apply to all projects", and administration chunk 36 printed p. 1 of 7 prints the same paragraph
        as the introduction to the whole tab family. The row is read with the session's own project scope,
        which is what authorizes the call; it is not what owns the row.
        """

        try:
            stored, scope = self.service.application_preferences(
                tenant_id=tenant_id, context=context
            )
            return _preferences_dto(stored, scope=scope)
        except Exception as exc:
            return self.service.error_dto(exc)

    def update_application_preferences(
        self,
        *,
        tenant_id: str,
        changes: Mapping[str, Any],
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        """Patch the application-wide row with the keys a body names, over the keys it holds.

        The record is built here rather than in the transport so that a key the row cannot carry is refused
        with its own code (``ADMIN_REQUEST_INVALID`` would hide which one), and so the same rule is reachable
        from a test without an HTTP layer.
        """

        try:
            current, _ = self.service.application_preferences(
                tenant_id=tenant_id, context=context
            )
            record = application_record_from_changes(
                current,
                changes,
                tenant_id=tenant_id,
                expected_revision=expected_revision,
            )
            self._require_preferences_privileges(
                context=context,
                tenant_id=tenant_id,
                project_id=APPLICATION_SCOPE_PROJECT_ID,
                wbs_category_name=record.wbs_category_name,
            )
            return _preferences_dto(
                self.service.update_application_preferences(
                    record,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ),
                scope=SCOPE_APPLICATION,
            )
        except (
            P6DataLimitError,
            P6EarnedValueDefaultsError,
            P6IdLengthError,
            P6SummarizePeriodError,
            P6TimePeriodError,
        ) as exc:
            # Above the generic collapse below, so the tab keeps its own code and field.
            return _tab_refusal(exc)
        except Exception as exc:
            return self.service.error_dto(exc)

    def update_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_preference_write(preferences, context)
            return _preferences_dto(
                self.service.update_preferences(
                    preferences,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ),
                # A project-row save leaves the project's own row answering, so the write
                # states the tier the following read would report.
                scope=SCOPE_PROJECT,
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    # ------------------------------------------------ Exception Site List
    #
    # G57535-02 ch. 12 printed p. 4 and ch. 14 printed p. 62. Three surfaces: the tab
    # reads its rows, the tab writes its rows, and a record surface asks whether a
    # website it is showing may be launched. The third is the reason the answer is served
    # rather than computed in the client - the printed rule lives in
    # ``construction_pm.exception_sites``, and a second implementation of it in the
    # browser is a rule that can disagree with the administrator's list.

    def exception_sites(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            current = self.service.preferences(
                tenant_id=tenant_id, project_id=project_id, context=context
            )
            return self._exception_sites_dto(
                parse_exception_sites(current.exception_sites) or (),
                revision=current.revision,
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def _exception_sites_dto(
        self, sites: Any, *, revision: int | None = None
    ) -> dict[str, Any]:
        """The tab's own payload: rows in list order, the guard revision, the six schemes.

        The schemes ride along because ch. 12 printed p. 4 lists them as the rule a typed
        template is refused against, and a dialog that refuses a row without naming the
        accepted forms is a dialog the administrator cannot use.
        """

        dto: dict[str, Any] = {
            "contract_version": ADMIN_API_VERSION,
            "sites": [site.as_dict() for site in sites],
            "site_schemes": list(SITE_TEMPLATE_SCHEMES),
        }
        if revision is not None:
            dto["revision"] = revision
        return dto

    def set_exception_sites(
        self,
        *,
        tenant_id: str,
        project_id: str,
        sites: object,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            # The same privilege Edit Admin Preferences costs the whole preferences body,
            # and no category box: the WBS name is carried unchanged, so
            # ``wbs_category_name=None`` says this write renames nothing.
            self._require_preferences_privileges(
                context=context,
                tenant_id=tenant_id,
                project_id=project_id,
                wbs_category_name=None,
            )
            written = self.service.set_exception_sites(
                tenant_id=tenant_id,
                project_id=project_id,
                sites=sites,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return self._exception_sites_dto(
                parse_exception_sites(written.exception_sites) or (),
                revision=written.revision,
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def site_launchability(
        self,
        *,
        tenant_id: str,
        project_id: str,
        urls: tuple[str, ...],
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "decisions": [
                    decision.as_dict()
                    for decision in self.service.site_launchability(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        urls=urls,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def dictionary(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        dictionary_code: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "dictionary_codes": list(DICTIONARY_CODES),
                "entries": [
                    _entry_dto(entry)
                    for entry in self.service.dictionary(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        context=context,
                        dictionary_code=dictionary_code,
                        search=search,
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return _entry_dto(
                self.service.dictionary_entry(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    dictionary_code=dictionary_code,
                    entry_id=entry_id,
                    context=context,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_category_write(context)
            return _entry_dto(
                self.service.create_dictionary_entry(
                    entry,
                    idempotency_key=idempotency_key,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_category_write(context)
            return _entry_dto(
                self.service.update_dictionary_entry(
                    entry,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        cascade_children: bool = False,
        confirm_in_use: bool = False,
    ) -> dict[str, Any]:
        try:
            self._require_category_write(context)
            result = self.service.delete_dictionary_entry(
                tenant_id=tenant_id,
                project_id=project_id,
                dictionary_code=dictionary_code,
                entry_id=entry_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
                cascade_children=cascade_children,
                confirm_in_use=confirm_in_use,
            )
            return {
                "contract_version": ADMIN_API_VERSION,
                "deleted": True,
                "deleted_entries": list(result.get("deleted", [])),
                "children_removed": list(result.get("children_removed", [])),
                "references": dict(result.get("references", {})),
                "detached_assignments": dict(result.get("detached", {})),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    # ------------------------------------------------ the Notebook (ADM-005b)
    #
    # The notebook tab of Activity Details (ch. 14 printed p. 67) and its EPS twin
    # are served here so the row lives in the store instead of one browser's
    # ``cubi:workspace-comments:v1``. Reads answer with the same envelope every
    # other administration surface uses; refusals keep the code the service raised
    # so the dialog can say what to fix.

    def notebook_notes(
        self,
        *,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "entity_kind": entity_kind,
                "entity_id": entity_id,
                "notes": [
                    _note_dto(note)
                    for note in self.service.notebook_notes(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        entity_kind=entity_kind,
                        entity_id=entity_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def add_notebook_note(
        self,
        *,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        topic_code: str,
        body: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        note_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            return _note_dto(
                self.service.add_notebook_note(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    entity_kind=entity_kind,
                    entity_id=entity_id,
                    topic_code=topic_code,
                    body=body,
                    note_id=note_id,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def modify_notebook_note(
        self,
        *,
        tenant_id: str,
        project_id: str,
        note_id: str,
        topic_code: str,
        body: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _note_dto(
                self.service.modify_notebook_note(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    note_id=note_id,
                    topic_code=topic_code,
                    body=body,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def remove_notebook_note(
        self,
        *,
        tenant_id: str,
        project_id: str,
        note_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self.service.remove_notebook_note(
                tenant_id=tenant_id,
                project_id=project_id,
                note_id=note_id,
                expected_revision=expected_revision,
                context=context,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return {
                "contract_version": ADMIN_API_VERSION,
                "deleted": True,
                "note_id": note_id,
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def category_tabs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "tabs": [dict(tab) for tab in self.service.category_tabs(
                    tenant_id=tenant_id, project_id=project_id, context=context
                )],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def dictionary_grid(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        context: AuthorizationContext,
        search: str | None = None,
    ) -> dict[str, Any]:
        try:
            reply = {
                "contract_version": ADMIN_API_VERSION,
                **self.service.dictionary_grid(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    dictionary_code=dictionary_code,
                    context=context,
                    search=search,
                ),
            }
            # Every administration row on this wire names the contract it answers, because the client
            # reads a grid row with the same entry parser as a single-entry reply and refuses one that
            # does not (workspace-administration.ts:1123-1125, 1618-1637). The service builds the grid's
            # rows from the store's own dump, so the stamp belongs to this layer, beside _entry_dto
            # (:289) and the move reply (:919-931). Without it the Categories tab parses its reply,
            # throws INVALID_ADMIN_CATEGORY_GRID, and paints "Admin Categories are not available" for
            # any category that holds a value - which row 95 measured on the served preview rather than
            # inferred. A reply that carries no list of rows is left exactly as it arrived.
            if isinstance(reply.get("rows"), list):
                reply["rows"] = [
                    {"contract_version": ADMIN_API_VERSION, **row}
                    for row in reply["rows"]
                    if isinstance(row, dict)
                ]
            return reply
        except Exception as exc:
            return self.service.error_dto(exc)

    def move_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        direction: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_category_write(context)
            return {
                "contract_version": ADMIN_API_VERSION,
                "direction": direction,
                "entries": [
                    _entry_dto(entry)
                    for entry in self.service.move_dictionary_entry(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        dictionary_code=dictionary_code,
                        entry_id=entry_id,
                        direction=direction,
                        context=context,
                        actor_id=actor_id,
                        occurred_at=occurred_at,
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "events": [
                    event.as_dict()
                    for event in self.service.history(
                        tenant_id=tenant_id,
                        project_id=project_id,
                        context=context,
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    # ------------------------------------------------------------- currencies
    #
    # G57530-01 §6 (printed pp. 52-53): Admin, Currencies keeps one base
    # currency plus its view currencies, and the guide's note reserves changing
    # the base currency and adding view currencies to an Admin Superuser. The P6
    # privilege that names that authority is already in the catalogue as
    # "Add/Edit/Delete Currencies" (p. 66), so the write path is checked against
    # it the same way the security-profile writes are.

    def currencies(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "currencies": [
                    _currency_dto(currency)
                    for currency in self.service.currencies(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def create_currency(
        self,
        currency: AdminCurrency,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_currency_write(context)
            return _currency_dto(
                self.service.create_currency(
                    currency,
                    idempotency_key=idempotency_key,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def update_currency(
        self,
        currency: AdminCurrency,
        *,
        current_currency_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_currency_write(context)
            return _currency_dto(
                self.service.update_currency(
                    currency,
                    current_currency_id=current_currency_id,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def delete_currency(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            self._require_currency_write(context)
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.delete_currency(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    currency_id=currency_id,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def set_view_currency(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return _preferences_dto(
                self.service.set_view_currency(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    currency_id=currency_id,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            )
        except Exception as exc:
            return self.service.error_dto(exc)

    def convert_amount(
        self,
        *,
        tenant_id: str,
        project_id: str,
        amount: object,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Apply the §6 conversion to one base amount without writing anything."""

        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.currency_conversion(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    amount=amount,
                    context=context,
                ),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    # ------------------------------------------------------------ consent notices

    def consent_notices(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """The Consent Type list with the message and enable flag of each type."""

        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                "notices": [
                    row.as_dict()
                    for row in self.service.consent_notices(
                        tenant_id=tenant_id, project_id=project_id, context=context
                    )
                ],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def save_consent_notice(
        self,
        notice: ConsentNotice,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.save_consent_notice(
                    notice,
                    expected_revision=expected_revision,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ).as_dict(),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def consent_acceptance_grid(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Status of User Acceptance rows, with the identity columns joined (p.168).

        The guide lists Personal Name, Status, Modified Date, User Email Address and
        Office Phone for one consent notice type, so the grid is built from the user
        directory and the answers are laid over it. That is also what makes the third
        state visible: a user who never answered has no answer row at all.
        """

        try:
            answers = {
                row["user_id"]: row
                for row in self.service.consent_acceptance_rows(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=consent_type,
                    context=context,
                )
            }
            directory = self.user_directory
            rows: list[dict[str, Any]] = []
            listed: set[str] = set()
            if directory is not None:
                users = directory.users(tenant_id).get("users", [])
                for user in users:
                    user_id = str(user.get("user_id", ""))
                    listed.add(user_id)
                    answer = answers.get(user_id, {})
                    rows.append(
                        {
                            "user_id": user_id,
                            "personal_name": str(
                                user.get("personal_name")
                                or user.get("login_name")
                                or user_id
                            ),
                            "email": str(user.get("email", "")),
                            "office_phone": str(user.get("office_phone", "")),
                            "status": answer.get(
                                "status", CONSENT_STATUS_UNRESPONDED
                            ),
                            "responded_at": answer.get("responded_at", ""),
                        }
                    )
            # An answer without a directory row is still an answer the tab has to
            # report: ch.12 printed p.3 emails "users who have rejected or not
            # responded", and dropping the row would hide a rejection. The identity
            # columns stay empty instead of being invented.
            for user_id, answer in answers.items():
                if user_id in listed:
                    continue
                rows.append(
                    {
                        "user_id": user_id,
                        "personal_name": user_id,
                        "email": "",
                        "office_phone": "",
                        "status": answer["status"],
                        "responded_at": answer["responded_at"],
                    }
                )
            counts = {
                status: sum(1 for row in rows if row["status"] == status)
                for status in ("accepted", "rejected", CONSENT_STATUS_UNRESPONDED)
            }
            return {
                "contract_version": ADMIN_API_VERSION,
                "consent_type": consent_type,
                "rows": rows,
                "counts": counts,
                "directory_available": directory is not None,
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def consent_email_request(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        """Email on the Status of User Acceptance tab: recorded, not delivered.

        The audience is the rows the tab itself paints whose Status is Rejected
        or Not Responded - ch.12 printed p.3, "To email users who have rejected or
        not responded to a consent notice click Email" - so this composes that grid
        instead of deriving the list a second way, then hands its names to the
        service. The counts travel with the receipt because they are the numbers
        the administrator had on screen when they clicked, and ``delivered`` stays
        false: there is no mail transport in this product, which is what ledger
        row 113 "Enter email settings" is about.
        """

        grid = self.consent_acceptance_grid(
            tenant_id=tenant_id,
            project_id=project_id,
            consent_type=consent_type,
            context=context,
        )
        if "rows" not in grid:
            return grid
        audience = tuple(
            str(row["user_id"])
            for row in grid["rows"]
            if row["status"] in ("rejected", CONSENT_STATUS_UNRESPONDED)
        )
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.email_consent_notice(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=consent_type,
                    recipients=audience,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ),
                "rejected": grid["counts"].get("rejected", 0),
                "not_responded": grid["counts"].get(CONSENT_STATUS_UNRESPONDED, 0),
                "directory_available": grid["directory_available"],
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def consent_status(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.consent_status(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=consent_type,
                    context=context,
                ),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def record_consent_answer(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        decision: str,
        context: AuthorizationContext,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            answer = self.service.record_consent_answer(
                tenant_id=tenant_id,
                project_id=project_id,
                consent_type=consent_type,
                decision=decision,
                context=context,
                occurred_at=occurred_at,
            )
            return {"contract_version": ADMIN_API_VERSION, **answer.as_dict()}
        except Exception as exc:
            return self.service.error_dto(exc)

    def forget_all_consent_acceptance(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.forget_all_consent_acceptance(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=consent_type,
                    context=context,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                ),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def forget_consent_answer(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        consent_type: str | None = None,
    ) -> dict[str, Any]:
        try:
            return {
                "contract_version": ADMIN_API_VERSION,
                **self.service.forget_consent_answer(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    context=context,
                    occurred_at=occurred_at,
                    consent_type=consent_type,
                ),
            }
        except Exception as exc:
            return self.service.error_dto(exc)

    def _require_currency_write(self, context: AuthorizationContext) -> None:
        """Enforce the guide's Admin Superuser note through its named privilege."""

        if self.security_profiles is None:
            return
        if not self.security_write_allowed(
            self._security_actor(context), CURRENCY_WRITE_PRIVILEGE
        ):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")

    # ------------------------------------------------ security profiles
    #
    # G57530-01 Chapter 8 (PDF pp. 58-78). The global and project security
    # profiles are the native P6 mechanism for "what may this user do", so the
    # Administration window edits them directly instead of keeping the coarse
    # role matrix as the only answer. Reads stay inside the administration scope
    # check; writes additionally require the privilege the guide names (p. 63).

    def _security_actor(self, context: AuthorizationContext) -> Actor:
        return Actor(context.user_id, context.tenant_id, frozenset(context.roles))

    def _security_error(self, exc: Exception) -> dict[str, Any]:
        if isinstance(exc, SecurityProfileError):
            return {"contract_version": ADMIN_API_VERSION, **exc.as_dict()}
        return self.service.error_dto(exc)

    def security_write_allowed(self, actor: Actor, privilege_key: str) -> bool:
        """Whether this session may use the privilege-named write path.

        The security-profile model answers first. The coarse-role bridge only
        applies to an account that has never been assigned a global profile, so
        assigning "Read Only" to an administrator really does take it away.
        """

        service = self.security_profiles
        if service is None:
            return False
        target = TargetUser(actor.user_id, actor.tenant_id, actor.roles)
        if service.can(target, privilege_key):
            return True
        if actor.is_platform_owner:
            return True
        return bool(
            LEGACY_ADMIN_ROLE in actor.roles
            and privilege_key in LEGACY_ADMIN_PRIVILEGES
            and not service.assigned_profile_ids(target, GLOBAL_SCOPE)
        )

    def _require_security(self, actor: Actor, privilege_key: str) -> SecurityProfileService:
        service = self.security_profiles
        if service is None:
            raise SecurityProfileError("SECURITY_PROFILES_UNAVAILABLE")
        if not self.security_write_allowed(actor, privilege_key):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")
        return service

    def _authorize_admin_write(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        *,
        privilege_key: str,
    ) -> None:
        """Open an administration write on the authority Chapter 8 gives it.

        ``Permission.PROJECT_ADMIN`` is the coarse Engineering answer, and an
        account created through the Users window carries no coarse role at all -
        its access is the security profile it was assigned. So the named privilege
        is asked first: when the account's profile holds the box, the write is
        open. Every caller of this method still runs :meth:`_require_security` on
        the same privilege before it touches a row, which is what refuses a
        profile that lacks the box; this only stops the coarse answer from
        subtracting a grant the matrix has already made. An environment with no
        profile store falls through to the coarse check unchanged, and the
        platform owner keeps its precedence inside
        :meth:`security_write_allowed`.
        """

        if self.security_write_allowed(self._security_actor(context), privilege_key):
            return
        self.service.authorize(
            context, tenant_id, project_id, Permission.PROJECT_ADMIN
        )

    def privilege_catalogue(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        scope: str = GLOBAL_SCOPE,
    ) -> dict[str, Any]:
        """The Global/Project Privilege Definitions list, with its guide pages."""

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_READ
            )
            if self.security_profiles is not None:
                self.security_profiles.ensure_tenant(tenant_id)
            if scope not in (GLOBAL_SCOPE, PROJECT_SCOPE):
                raise SecurityProfileError(INVALID_SCOPE, {"scope": scope})
            payload = catalogue_payload()
            actor = self._security_actor(context)
            return {
                "contract_version": ADMIN_API_VERSION,
                "scope": scope,
                "privileges": payload[scope],
                "groups": payload["groups"][scope],
                "modules": payload["modules"],
                "password_policy": payload["password_policy"],
                "can_edit_security_profiles": self.security_write_allowed(
                    actor, SECURITY_PROFILE_WRITE_PRIVILEGE
                ),
                "can_edit_users": self.security_write_allowed(actor, USER_WRITE_PRIVILEGE),
            }
        except Exception as exc:
            return self._security_error(exc)

    def security_profiles_view(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        scope: str = GLOBAL_SCOPE,
    ) -> dict[str, Any]:
        """The Security Profiles dialog: its profile list and applied privileges."""

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_READ
            )
            service = self.security_profiles
            if service is None:
                raise SecurityProfileError("SECURITY_PROFILES_UNAVAILABLE")
            service.ensure_tenant(tenant_id)
            view = service.profiles(tenant_id, scope)
            catalogue = catalogue_payload()
            actor = self._security_actor(context)
            target = TargetUser(actor.user_id, actor.tenant_id, actor.roles)
            return {
                **view,
                "contract_version": ADMIN_API_VERSION,
                # G57530-01 pp. 67 and 73: "The previous table groups each privilege by
                # functionality. The privileges are listed in the same order as
                # displayed in the Security Profiles dialog box." The dialog draws one
                # section per group, in that order, so the payload carries it instead
                # of leaving the client to infer it from insertion order -- and the
                # window refuses a list without it (workspace-administration.ts:2622).
                "groups": list(catalogue["groups"][scope]),
                "can_edit_security_profiles": self.security_write_allowed(
                    actor, SECURITY_PROFILE_WRITE_PRIVILEGE
                ),
                "can_edit_users": self.security_write_allowed(actor, USER_WRITE_PRIVILEGE),
                "assigned_profile_ids": list(
                    service.assigned_profile_ids(target, scope, project_id)
                ),
                "effective_privileges": sorted(
                    service.effective_privileges(target, scope, project_id)
                ),
            }
        except Exception as exc:
            return self._security_error(exc)

    def create_security_profile(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        scope: str,
        name: str,
        privileges: list[str] | None = None,
        is_default: bool = False,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=SECURITY_PROFILE_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._require_security(actor, SECURITY_PROFILE_WRITE_PRIVILEGE)
            created = service.create_profile(
                actor,
                scope=scope,
                name=name,
                privileges=privileges or [],
                is_default=is_default,
            )
            return {"contract_version": ADMIN_API_VERSION, "profile": created["profile"]}
        except Exception as exc:
            return self._security_error(exc)

    def update_security_profile(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        profile_id: str,
        expected_revision: int,
        name: str | None = None,
        privileges: list[str] | None = None,
        is_default: bool | None = None,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=SECURITY_PROFILE_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._require_security(actor, SECURITY_PROFILE_WRITE_PRIVILEGE)
            updated = service.update_profile(
                actor,
                profile_id,
                expected_revision=expected_revision,
                name=name,
                privileges=privileges,
                is_default=is_default,
            )
            return {"contract_version": ADMIN_API_VERSION, "profile": updated["profile"]}
        except Exception as exc:
            return self._security_error(exc)

    def delete_security_profile(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        profile_id: str,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=SECURITY_PROFILE_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._require_security(actor, SECURITY_PROFILE_WRITE_PRIVILEGE)
            result = service.delete_profile(actor, profile_id)
            return {"contract_version": ADMIN_API_VERSION, "deleted": result["deleted"]}
        except Exception as exc:
            return self._security_error(exc)

    def effective_security(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """What the signed-in account actually holds, once profiles are applied.

        This is the read-back that proves a saved matrix row has an effect; the
        platform owner answers with the full catalogue whatever is stored.
        """

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_READ
            )
            service = self.security_profiles
            if service is None:
                raise SecurityProfileError("SECURITY_PROFILES_UNAVAILABLE")
            service.ensure_tenant(tenant_id)
            actor = self._security_actor(context)
            target = TargetUser(actor.user_id, actor.tenant_id, actor.roles)
            return {
                **service.user_security_view(target, project_id),
                "contract_version": ADMIN_API_VERSION,
                "security_contract_version": CONTRACT_VERSION,
                "can_edit_users": self.security_write_allowed(actor, USER_WRITE_PRIVILEGE),
            }
        except Exception as exc:
            return self._security_error(exc)

    # ------------------------------------------------ users (Admin > Users)
    #
    # G57530-01 Chapter 8, PDF pp. 58-78. The Users window is where a profile is
    # actually put on an account, so the write gate is the privilege the guide
    # names on p. 63 ("Add/Edit/Delete Users"), with PROJECT_ADMIN as the coarse
    # fallback for an account the matrix has never touched. Reads stay
    # inside the administration scope so the window can show a list to anyone who
    # can already see administration.

    def _users(self, actor: Actor) -> UserDirectoryService:
        service = self.user_directory
        if service is None:
            raise SecurityProfileError(DIRECTORY_UNAVAILABLE)
        self._require_security(actor, USER_WRITE_PRIVILEGE)
        return service

    def _password_policy_enabled(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> bool:
        """The Admin Preferences checkbox the password rules follow (p. 59, p. 75)."""

        try:
            return bool(
                self.service.preferences(
                    tenant_id=tenant_id, project_id=project_id, context=context
                ).password_policy_enabled
            )
        except Exception:
            # A project with no readable preferences row falls back to the printed
            # default of the control, which is marked: ch.14 printed p.72 says "The
            # Enable password policy checkbox is marked by default… password
            # limitations are not put into effect until this checkbox is marked".
            # Failing closed here is also the looser reading of the same sentence,
            # since an unreadable row is not an administrator having cleared the box.
            return True

    def users_view(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        query: str = "",
        status: str = "",
        module_key: str = "",
    ) -> dict[str, Any]:
        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_READ
            )
            service = self.user_directory
            if service is None:
                raise SecurityProfileError(DIRECTORY_UNAVAILABLE)
            if self.security_profiles is not None:
                self.security_profiles.ensure_tenant(tenant_id)
            actor = self._security_actor(context)
            payload = service.users(
                tenant_id,
                query=query,
                status=status,
                module_key=module_key,
                password_policy_enabled=self._password_policy_enabled(
                    tenant_id=tenant_id, project_id=project_id, context=context
                ),
            )
            return {
                **payload,
                "contract_version": ADMIN_API_VERSION,
                "can_edit_users": self.security_write_allowed(
                    actor, USER_WRITE_PRIVILEGE
                ),
                "current_user_id": actor.user_id,
            }
        except Exception as exc:
            return self._security_error(exc)

    def create_user(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._users(actor)
            modules = payload.get("modules", [])
            if not isinstance(modules, list) or any(
                not isinstance(item, str) for item in modules
            ):
                raise SecurityProfileError("USER_DIRECTORY_INVALID_MODULES")
            result = service.create_user(
                actor,
                login_name=str(payload.get("login_name", "")),
                personal_name=str(payload.get("personal_name", "")),
                password=str(payload.get("password", "")),
                # The Add dialog's second entry: forwarded so the store, not the
                # browser, has the last word (G57535-02 p. 493).
                password_confirm=password_confirm_field(payload),
                email=str(payload.get("email", "")),
                office_phone=str(payload.get("office_phone", "")),
                calendar_resource_id=str(payload.get("calendar_resource_id", "")),
                global_profile_id=(
                    str(payload["global_profile_id"])
                    if payload.get("global_profile_id")
                    else None
                ),
                modules=[str(item) for item in modules],
                resource_all_access=bool(payload.get("resource_all_access", False)),
                password_policy_enabled=self._password_policy_enabled(
                    tenant_id=tenant_id, project_id=project_id, context=context
                ),
                # Empty means the default Pro User; anything outside the three
                # account types is refused rather than coerced into a role token.
                account_type=(
                    normalize_account_type(str(payload.get("account_type") or ""))
                    if str(payload.get("account_type") or "").strip()
                    else ACCOUNT_PRO_USER
                ),
            )
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)

    def update_user(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        payload: Mapping[str, Any],
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._users(actor)
            nodes = payload.get("resource_nodes")
            if nodes is not None and (
                not isinstance(nodes, list)
                or any(not isinstance(item, str) for item in nodes)
            ):
                raise SecurityProfileError("USER_RESOURCE_NODES_INVALID")
            expected = payload.get("expected_revision")
            result = service.update_user(
                actor,
                user_id,
                personal_name=(
                    str(payload["personal_name"])
                    if "personal_name" in payload
                    else None
                ),
                email=str(payload["email"]) if "email" in payload else None,
                status=str(payload["status"]) if "status" in payload else None,
                office_phone=(
                    str(payload["office_phone"])
                    if "office_phone" in payload
                    else None
                ),
                calendar_resource_id=(
                    str(payload["calendar_resource_id"])
                    if "calendar_resource_id" in payload
                    else None
                ),
                resource_all_access=(
                    bool(payload["resource_all_access"])
                    if "resource_all_access" in payload
                    else None
                ),
                resource_nodes=(
                    [str(item) for item in nodes] if nodes is not None else None
                ),
                expected_revision=(
                    expected
                    if isinstance(expected, int) and not isinstance(expected, bool)
                    else None
                ),
            )
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)

    def delete_user(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            result = self._users(actor).delete_user(actor, user_id)
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)

    def set_user_password(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        password: str,
        password_confirm: str | None = None,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            result = self._users(actor).set_password(
                actor,
                user_id,
                password,
                # The Password dialog's second entry (G57535-02 p. 495).
                password_confirm=password_confirm,
                password_policy_enabled=self._password_policy_enabled(
                    tenant_id=tenant_id, project_id=project_id, context=context
                ),
            )
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)

    def set_user_modules(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        modules: list[str],
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            result = self._users(actor).set_modules(actor, user_id, modules)
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)

    def assign_user_profile(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        scope: str,
        profile_id: str,
        assignment_project_id: str = "",
        obs_id: str = "",
        remove: bool = False,
    ) -> dict[str, Any]:
        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            service = self._users(actor)
            if remove:
                result = service.unassign_profile(
                    actor,
                    user_id,
                    scope=scope,
                    project_id=assignment_project_id,
                    obs_id=obs_id,
                )
            else:
                result = service.assign_profile(
                    actor,
                    user_id,
                    scope=scope,
                    profile_id=profile_id,
                    project_id=assignment_project_id,
                    obs_id=obs_id,
                )
            return {"contract_version": ADMIN_API_VERSION, **{
                key: value for key, value in result.items() if key != "contract_version"
            }}
        except Exception as exc:
            return self._security_error(exc)


    def assign_user_project(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        target_project_id: str = "",
        remove: bool = False,
    ) -> dict[str, Any]:
        """Assign or remove one Project Access row (G57530-01 pp. 75-78).

        Chapter 8 gives the Admin, Users dialog an Assign and a Remove button on
        the Project Access tab, and chapter 10 makes the row behind them the
        thing that decides whether the account can reach the project at all.
        Until now nothing in the product wrote that row: the harness had to call
        the store directly, so no administrator could grant access.

        Three rules from the brief decide the shape:

        * the write is gated like every other Users edit - the Add/Edit/Delete
          Users privilege of p. 63 decides, with ``PROJECT_ADMIN`` on the
          administration scope as the coarse fallback for an account no profile
          has touched, so a viewer or a profile without that box is refused
          (403);
        * ``global_admin`` is never narrowed, because the platform owner sits
          above the profile matrix everywhere else in this surface;
        * access is granted to the *project*, not through an organizational
          unit, so an owner can put a colleague on their own Engineering project
          without making anyone a member of an organization.
        """

        try:
            self._authorize_admin_write(
                context, tenant_id, project_id, privilege_key=USER_WRITE_PRIVILEGE
            )
            actor = self._security_actor(context)
            # Raises when the directory is missing or the profile lacks
            # Add/Edit/Delete Users; the platform owner passes both.
            directory = self._users(actor)
            store = self.project_membership
            if store is None:
                raise SecurityProfileError(MEMBERSHIP_UNAVAILABLE)
            account = directory.store.get_user(tenant_id, user_id)
            if account is None:
                raise SecurityProfileError(USER_NOT_FOUND, {"user_id": user_id})
            target = (target_project_id or project_id).strip()
            if not target:
                raise SecurityProfileError(PROJECT_NOT_FOUND)
            if not store.project_exists(tenant_id, target):
                raise SecurityProfileError(PROJECT_NOT_FOUND, {"project_id": target})
            changed = (
                store.remove_members(tenant_id, target, (account.user_id,))
                if remove
                else store.add_members(tenant_id, target, (account.user_id,))
            )
            return {
                "contract_version": ADMIN_API_VERSION,
                "tenant_id": tenant_id,
                "project_id": target,
                "user_id": account.user_id,
                "action": "removed" if remove else "assigned",
                "changed": changed,
                "members": list(store.member_ids(tenant_id, target)),
            }
        except Exception as exc:
            return self._security_error(exc)


    def user_free_forms(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
    ) -> dict[str, Any]:
        """The forms selected for one account, grouped by the project that owns them.

        The read uses the same Users-window gate as the write, so this is not a
        public list of a project's forms: an administrator sees which forms *this
        account* may complete.
        """

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_ADMIN
            )
            actor = self._security_actor(context)
            directory = self._users(actor)
            store = self.free_form_store
            if store is None:
                raise SecurityProfileError(FREE_FORM_STORE_UNAVAILABLE)
            account = directory.store.get_user(tenant_id, user_id)
            if account is None:
                raise SecurityProfileError(USER_NOT_FOUND, {"user_id": user_id})
            grouped: dict[str, list[str]] = {}
            for owner_project, template_id in store.keys_for_user(
                tenant_id, account.user_id
            ):
                grouped.setdefault(owner_project, []).append(template_id)
            return {
                "contract_version": ADMIN_API_VERSION,
                "tenant_id": tenant_id,
                "user_id": account.user_id,
                "account_type": account.effective_account_type,
                "forms": sorted(
                    f"{owner_project}/{template_id}"
                    for owner_project, forms in grouped.items()
                    for template_id in forms
                ),
                "forms_by_project": {
                    owner_project: sorted(forms)
                    for owner_project, forms in sorted(grouped.items())
                },
            }
        except Exception as exc:
            return self._security_error(exc)

    def set_user_free_forms(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
        template_ids: list[str],
        target_project_id: str = "",
    ) -> dict[str, Any]:
        """Replace which forms of one project this Free User account may complete.

        The account type decides *that* a Free User is limited to forms; this row
        set decides *which*. Writing it never adds a project membership, a role or a
        permission, which is why the account still cannot open the project, the
        Workbench or another form. Replacing rather than merging matches the dialog:
        the selection shown is the whole selection.
        """

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_ADMIN
            )
            actor = self._security_actor(context)
            directory = self._users(actor)
            store = self.free_form_store
            if store is None:
                raise SecurityProfileError(FREE_FORM_STORE_UNAVAILABLE)
            account = directory.store.get_user(tenant_id, user_id)
            if account is None:
                raise SecurityProfileError(USER_NOT_FOUND, {"user_id": user_id})
            if account.effective_account_type != ACCOUNT_FREE_USER:
                # A selection for another account type would be a grant nobody reads,
                # so it is refused instead of stored: the form list belongs to the
                # Free User account and to nothing else.
                raise SecurityProfileError(
                    ACCOUNT_TYPE_NOT_FREE_USER,
                    {"account_type": account.effective_account_type},
                )
            target = (target_project_id or project_id).strip()
            if not target:
                raise SecurityProfileError(PROJECT_NOT_FOUND)
            selected = store.set_forms(
                tenant_id,
                account.user_id,
                target,
                template_ids,
                granted_by=actor.user_id,
            )
            return {
                "contract_version": ADMIN_API_VERSION,
                "tenant_id": tenant_id,
                "project_id": target,
                "user_id": account.user_id,
                "account_type": account.effective_account_type,
                "forms": list(selected),
            }
        except Exception as exc:
            return self._security_error(exc)

    def _require_category_write(self, context: AuthorizationContext) -> None:
        """Enforce G57530-01 §5 pp.43-51 through the privilege it names at p.61.

        Every Admin Categories tab - the dictionaries, the nesting, the Shift
        Up/Down and Shift Left/Right moves - is editable only for a profile that
        holds Add/Edit/Delete Categories, the same way the currency dialog is
        gated on its own privilege. Reads stay on the administration scope check,
        so a viewer can still see the list.
        """

        if self.security_profiles is None:
            return
        if not self.security_write_allowed(
            self._security_actor(context), DICTIONARY_WRITE_PRIVILEGE
        ):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")

    def _require_preference_write(
        self, preferences: AdministrationPreferences, context: AuthorizationContext
    ) -> None:
        self._require_preferences_privileges(
            context=context,
            tenant_id=preferences.tenant_id,
            project_id=preferences.project_id,
            wbs_category_name=preferences.wbs_category_name,
        )

    def _require_preferences_privileges(
        self,
        *,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        wbs_category_name: str | None,
    ) -> None:
        """Enforce G57530-01 §4 p.36 through the privileges named at pp.61 and 66.

        Viewing stays on the project-read scope the service already applies, which
        is what "all users can view these settings" means here. Editing needs
        Edit Admin Preferences. A payload that renames the WBS category additionally
        needs Add/Edit/Delete Categories, because p.45 makes that rename an action on
        the Admin Categories dialog's WBS Category tab even though CUBI keeps the
        value on the preferences row. ``wbs_category_name=None`` is a write that cannot
        rename anything - the Exception Site List tab - so no category box is spent.
        """

        if self.security_profiles is None:
            return
        actor = self._security_actor(context)
        if not self.security_write_allowed(actor, PREFERENCE_WRITE_PRIVILEGE):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")
        if wbs_category_name is None:
            return
        stored = self.service.store.read_preferences(tenant_id, project_id)
        if stored.wbs_category_name != wbs_category_name:
            if not self.security_write_allowed(actor, DICTIONARY_WRITE_PRIVILEGE):
                raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")

    # ------------------------------------------------ security profiles
    #
    # G57530-01 Chapter 8 (PDF pp. 58-78). The global and project security
    # profiles are the native P6 mechanism for "what may this user do", so the
    # Administration window edits them directly instead of keeping the coarse
    # role matrix as the only answer. Reads stay inside the administration scope
    # check; writes additionally require the privilege the guide names (p. 63).

    def module_gate(
        self,
        *,
        user_id: str,
        tenant_id: str,
        roles: Any,
        module_key: str = ENGINEERING_MODULE,
    ) -> GateDecision:
        """Whether Admin > Users lets this account into the Engineering module.

        The other half of Chapter 8: the Module Access tab decides entry, the
        profile matrix decides commands. No project and no coarse role is
        consulted here — the guide makes the checkbox unconditional (p. 60), and
        an environment the account may not enter cannot be reached through a
        role either.
        """

        target = TargetUser(user_id, tenant_id, frozenset(roles))
        return evaluate_module_gate(
            module_key=module_key, target=target, service=self.security_profiles
        )

    def mutation_gate(
        self,
        auth: AuthorizationContext,
        *,
        route: RoutePrivilege,
    ) -> GateDecision:
        """Whether the session's profiles let this mutation through.

        The caller resolves ``route`` with
        :func:`construction_pm.privilege_gates.route_privilege` first, so an
        ungoverned route never reaches this method at all.
        """

        target = TargetUser(auth.user_id, auth.tenant_id, frozenset(auth.roles))
        coarse_allowed = self.service.authorization_policy.is_allowed(
            auth, BRIDGE_PERMISSION
        )
        return evaluate_gate(
            route=route,
            target=target,
            project_id=auth.project_id,
            service=self.security_profiles,
            coarse_allowed=coarse_allowed,
        )

    def project_access_gate(
        self, auth: AuthorizationContext, *, route: RoutePrivilege
    ) -> GateDecision:
        """Whether the account's profiles reach this project at all (p. 84).

        The read-side sibling of :meth:`mutation_gate`: same session, same
        profile rows, coarse answer of ``project.read`` instead of
        ``project.write`` because nothing here changes the record. The caller
        resolves ``route`` with
        :func:`construction_pm.privilege_gates.project_access_route` first, so a
        route chapter 10 does not name never reaches this method.
        """

        target = TargetUser(auth.user_id, auth.tenant_id, frozenset(auth.roles))
        coarse_allowed = self.service.authorization_policy.is_allowed(
            auth, Permission.PROJECT_READ
        )
        return evaluate_project_access_gate(
            route=route,
            target=target,
            project_id=auth.project_id,
            service=self.security_profiles,
            coarse_allowed=coarse_allowed,
        )

    def user_project_access(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        user_id: str,
    ) -> dict[str, Any]:
        """The Project Access tab of one account (G57530-01 pp. 59, 75, 77, 78).

        Read-only, and authorised like the rest of the window: p. 58 opens the
        Administration area to users at large, and the tabs of a user record are the
        same information the list already shows. Writes still need the named
        privilege through :meth:`assign_user_profile`, which is where p. 63's
        "Add/Edit/Delete Users" gate lives.
        """

        try:
            self.service.authorize(
                context, tenant_id, project_id, Permission.PROJECT_READ
            )
            directory = self.user_directory
            if directory is None:
                raise SecurityProfileError(DIRECTORY_UNAVAILABLE)
            service = self.security_profiles
            if service is None:
                raise SecurityProfileError("SECURITY_PROFILES_UNAVAILABLE")
            service.ensure_tenant(tenant_id)
            account = directory.store.get_user(tenant_id, user_id)
            if account is None:
                raise SecurityProfileError(USER_NOT_FOUND, {"user_id": user_id})
            return {
                # Same shape as ``effective_security``: the HTTP contract version wins
                # over the domain one, which travels as ``security_contract_version``.
                **service.project_access(
                    TargetUser(account.user_id, account.tenant_id, account.roles)
                ),
                "contract_version": ADMIN_API_VERSION,
                "security_contract_version": CONTRACT_VERSION,
                "user": {
                    "user_id": account.user_id,
                    "login_name": account.login_name,
                    "personal_name": account.personal_name,
                },
            }
        except Exception as exc:
            return self._security_error(exc)


__all__ = [
    "ADMIN_API_VERSION",
    "CURRENCY_WRITE_PRIVILEGE",
    "DICTIONARY_WRITE_PRIVILEGE",
    "PREFERENCE_WRITE_PRIVILEGE",
    "SECURITY_PROFILE_WRITE_PRIVILEGE",
    "USER_WRITE_PRIVILEGE",
    "AdministrationAPI",
]

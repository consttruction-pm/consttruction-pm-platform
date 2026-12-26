"""Application service for project administration preferences and dictionaries."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any
from uuid import uuid4

from .administration_persistence import (
    ADMIN_CATEGORY_TABS,
    CATEGORY_MOVE_DIRECTIONS,
    CATEGORY_TAB_BY_CODE,
    CONSENT_DECISIONS,
    CONSENT_TYPES,
    CONSENT_TYPE_LABELS,
    DETACHABLE_SOURCES,
    MAX_CATEGORY_DEPTH,
    NOTEBOOK_ENTITY_KINDS,
    REFERENCE_SOURCES,
    AdminCurrency,
    AdministrationAuditEvent,
    AdministrationPersistenceError,
    AdministrationPreferences,
    AdministrationStore,
    ConsentAcceptance,
    ConsentNotice,
    DictionaryEntry,
    NotebookNote,
    base_currency_projection,
    consent_notice_projection,
)
from .administration_scope import (
    APPLICATION_SCOPE_PROJECT_ID,
    SCOPE_APPLICATION,
    is_application_scope,
    resolve_preferences,
)
from .exception_sites import (
    ExceptionSite,
    SiteDecision,
    parse_exception_sites,
    site_decision,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.transactions import TransactionManager


class AdministrationAuthorizationError(ValueError):
    """Raised when the caller cannot perform the requested administration action.

    ``privilege`` carries the Help v26 security-profile option that the refused action costs, for the
    surfaces where Help is finer-grained than CUBI's grant vocabulary (the notebook, ADM-005d). It rides
    beside the code and never inside it - `error_dto` puts it in the refusal's ``detail`` - because the
    dialog switches on the code and prints the option.
    """

    def __init__(self, code: str, privilege: str = "") -> None:
        super().__init__(code)
        self.privilege = privilege


# Help v26's profile options that own a notebook write, keyed by the subject kind the
# notebook is opened on (administration_persistence.NOTEBOOK_ENTITY_KINDS). The strings are
# Help's option names in the dotted form the shipped refusals already use for the surfaces that
# are this granular - project.add_edit_activities_except_relationships
# (status_update.py:161) and project.publish_project_website (project_website.py:55).
NOTEBOOK_SUBJECT_PRIVILEGES: dict[str, str] = {
    # "Create, modify and remove WBS nodes and WBS data such as notebook entries..." (:818-824, p. 71).
    "wbs": "project.add_edit_delete_wbs_except_costs",
    # "Create, modify and remove EPS nodes and the EPS notebook..." (:836-841, p. 71).
    "eps": "project.add_edit_delete_eps_except_costs",
    # "Create and modify all activity information except relationships." (:860-866, p. 72).
    "activity": "project.add_edit_activities_except_relationships",
    # Named inference, not a Help enumeration: "Edit Project Details Except Costs/Financials"
    # (:595-600) lists the tabs it reaches and the notebook is not among them, so a project-level
    # entry follows the WBS sentence above. See _require_notebook_writer.
    "project": "project.add_edit_delete_wbs_except_costs",
}


def _iso_stamp(occurred_at: datetime) -> str:
    """The Modified Date the Status of User Acceptance tab shows (ch.14 p.168)."""

    return occurred_at.isoformat()


def _subtree_ids(
    entries: tuple[DictionaryEntry, ...], entry_id: str
) -> tuple[str, ...]:
    """``entry_id`` plus every descendant, deepest first, so a parent is only
    deleted once its children are gone (G57530-01 §5 p.49: deleting a risk
    category deletes all children)."""
    children: dict[str | None, list[str]] = {}
    for entry in entries:
        children.setdefault(entry.parent_entry_id, []).append(entry.entry_id)
    depth: dict[str, int] = {entry_id: 0}
    order: list[str] = [entry_id]
    stack: list[str] = [entry_id]
    while stack:
        cursor = stack.pop()
        for child in sorted(children.get(cursor, [])):
            if child in depth:
                continue
            depth[child] = depth[cursor] + 1
            order.append(child)
            stack.append(child)
    return tuple(sorted(order, key=lambda item: (-depth[item], item)))


def _category_groups(
    entries: tuple[DictionaryEntry, ...],
) -> tuple[dict[str | None, list[str]], dict[str, str | None]]:
    """Group category values under their parent in grid order.

    A value whose parent is missing (removed through another path) is treated as
    a root, so the Admin Categories grid never loses a row.
    """
    known = {entry.entry_id for entry in entries}
    order: dict[str, str | None] = {
        entry.entry_id: (
            entry.parent_entry_id
            if entry.parent_entry_id in known
            and entry.parent_entry_id != entry.entry_id
            else None
        )
        for entry in entries
    }
    groups: dict[str | None, list[str]] = {}
    for entry in sorted(entries, key=lambda item: (item.sequence, item.entry_id)):
        groups.setdefault(order[entry.entry_id], []).append(entry.entry_id)
    return groups, order


def _promote_category(
    groups: dict[str | None, list[str]],
    order: dict[str, str | None],
    entry_id: str,
) -> bool:
    """Shift Left: leave the current parent and land just after it."""
    parent = order.get(entry_id)
    if parent is None:
        return False
    if entry_id in groups.get(parent, []):
        groups[parent].remove(entry_id)
    grandparent = order.get(parent)
    landing = groups.setdefault(grandparent, [])
    try:
        index = landing.index(parent)
    except ValueError:
        index = max(len(landing) - 1, 0)
    landing.insert(index + 1, entry_id)
    order[entry_id] = grandparent
    return True


def _ordered_grid(
    entries: tuple[DictionaryEntry, ...],
    groups: dict[str | None, list[str]],
) -> tuple[DictionaryEntry, ...]:
    """Flatten the tree the way the dialog lists it: a value, then its children."""
    by_id = {entry.entry_id: entry for entry in entries}
    ordered: list[DictionaryEntry] = []
    seen: set[str] = set()

    def walk(parent: str | None) -> None:
        for child in groups.get(parent, []):
            if child in seen or child not in by_id:
                continue
            seen.add(child)
            ordered.append(by_id[child])
            walk(child)

    walk(None)
    for entry in entries:
        if entry.entry_id not in seen:
            ordered.append(entry)
            seen.add(entry.entry_id)
    return tuple(ordered)


def _resequence_categories(
    groups: dict[str | None, list[str]],
) -> dict[str, tuple[str | None, int]]:
    """Number each level 1..n in depth-first display order."""
    expected: dict[str, tuple[str | None, int]] = {}
    seen: set[str] = set()

    def walk(parent: str | None) -> None:
        for index, child in enumerate(groups.get(parent, []), start=1):
            if child in seen:
                continue
            seen.add(child)
            expected[child] = (parent, index)
            walk(child)

    walk(None)
    for parent in list(groups):
        if parent is not None and parent not in seen:
            walk(parent)
    for parent, children in groups.items():
        for offset, child in enumerate(children):
            if child not in expected:
                expected[child] = (parent, offset + 1)
    return expected


@dataclass(frozen=True)
class AdministrationApplicationService:
    store: AdministrationStore
    authorization_policy: AuthorizationPolicy
    transaction_manager: TransactionManager

    def _check(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        permission: Permission,
        privilege: str = "",
    ) -> None:
        """Refuse what the grant does not cover, naming the Help option when Help is finer.

        ``privilege`` is an attribution, not a second gate: the decision is still
        ``authorization_policy.is_allowed``, and the string only says which option of ch. 14's profile
        list the caller's profile would have to carry.
        """

        context.validate()
        if context.tenant_id != tenant_id or context.project_id != project_id:
            raise AdministrationAuthorizationError("CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED", privilege)

    def authorize(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        permission: Permission,
    ) -> None:
        """Public form of the administration guard.

        Security profiles are reached through the same administration routes and
        must not develop a second, weaker notion of "may administer".
        """

        self._check(context, tenant_id, project_id, permission)

    def preferences(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> AdministrationPreferences:
        return self.preferences_scoped(
            tenant_id=tenant_id, project_id=project_id, context=context
        )[0]

    def preferences_scoped(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[AdministrationPreferences, str]:
        """The row that answers for a project, plus the tier it came from.

        G57535-02 ch. 12 printed p. 3 of 49 (the same paragraph prints on G57530-01 §4 administration
        chunk 36, its own footer "Page 1 of 7") calls the dialog's contents "application-wide parameters
        and values that apply to all projects", and the paragraph after it says the dialog is where a user
        "check[s] the defaults that have been defined". CUBI keys the row on (tenant, project), which is
        the divergence D-711 left open, so the resolution is the printed order: the project's own row, else
        the tenant's application-wide row, else the shipped defaults. ``resolve_preferences`` is that order
        in one place, shared with the five tab policies, so the number a save is checked against is the
        number the tab shows.
        """

        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        record, scope = resolve_preferences(self.store, tenant_id, project_id)
        if scope == SCOPE_APPLICATION:
            # The values answer for the project; the lock does not. ``write_preferences``
            # compares ``expected_revision`` against the row this project owns, so a read that
            # hands back the application row's revision would leave the dialog sending a number
            # its own save must conflict on - and before this tier existed a project with no row
            # always read revision 0 from the defaults record. The DTO therefore keeps the
            # project's own revision and names the tier the values came from.
            record = replace(record, revision=self.store.read_preferences(tenant_id, project_id).revision)
        return record, scope

    def application_preferences(
        self, *, tenant_id: str, context: AuthorizationContext
    ) -> tuple[AdministrationPreferences, str]:
        """The tenant's application-wide row on its own, which is what a project without one inherits.

        The printed page opens the row to everyone - "While all users can view these settings" - and
        reserves the edit for a privilege, so viewing costs the same read the session already holds for the
        project it has open, and the tenant is compared explicitly because the row belongs to the tenant
        rather than to that project. ``_check``'s scope equality cannot be used for the row itself: the
        reserved key is deliberately not a project a session can open.
        """

        self._check(
            context, context.tenant_id, context.project_id, Permission.PROJECT_READ
        )
        if context.tenant_id != tenant_id:
            raise AdministrationAuthorizationError("CROSS_SCOPE_ACCESS")
        return resolve_preferences(
            self.store, tenant_id, APPLICATION_SCOPE_PROJECT_ID
        )

    def update_application_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        """Write the tenant's application-wide row.

        ch. 12 printed p. 3 of 49 gives the edit to an application administrator ("only a user [with]
        special security privileges [can] edit them", then "Application administrators use the Admin
        Preferences dialog box to establish default settings"). In CUBI that privilege already exists and is
        already global: ``global.edit_admin_preferences``, the same key the project row costs, spent by the
        API layer before this call. The coarse answer stays ``project.admin`` inside the session's own
        project because the platform has no account type between a project member and the platform owner -
        the mapping is recorded as a documented divergence rather than a new permission token.

        The view-currency check the project path runs is skipped here on purpose: Admin, Currencies rows are
        keyed on (tenant, project) in CUBI, so an application-wide row has no currency list to be a member
        of, and an administrator choosing a view currency is a per-project act.
        """

        if not is_application_scope(preferences.project_id):
            raise AdministrationPersistenceError("INVALID_ADMIN_PROJECT")
        self._check(
            context, context.tenant_id, context.project_id, Permission.PROJECT_ADMIN
        )
        if preferences.tenant_id != context.tenant_id:
            raise AdministrationAuthorizationError("CROSS_SCOPE_ACCESS")
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            return self.store.write_preferences(
                preferences,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        self._check(
            context,
            preferences.tenant_id,
            preferences.project_id,
            Permission.PROJECT_ADMIN,
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            # §6 p.52: the view currency is chosen from the currencies defined
            # in Admin, Currencies. Only a changed selection is checked, so a
            # project that already stores a value keeps saving its preferences
            # even if that currency was removed through another path.
            if preferences.view_currency:
                stored = self.store.read_preferences(
                    preferences.tenant_id, preferences.project_id
                )
                if stored.view_currency != preferences.view_currency:
                    known = {
                        row.currency_id
                        for row in self.store.list_currencies(
                            preferences.tenant_id, preferences.project_id
                        )
                    }
                    if not known:
                        known = {base_currency_projection(stored).currency_id}
                    if preferences.view_currency not in known:
                        raise AdministrationPersistenceError(
                            "ADMIN_CURRENCY_NOT_FOUND"
                        )
            return self.store.write_preferences(
                preferences,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    # ------------------------------------------------ the Exception Site List
    #
    # G57535-02 ch. 12 printed p. 4 ("Define Clickable Websites") and ch. 14 printed
    # p. 62 ("Exception Site List tab - Admin Preferences dialog box"). The tab is the
    # one place the list is edited, so the list has its own served surface here instead
    # of every caller rebuilding the whole preferences body the way a General-tab save
    # does. The stored field is still the preferences row's own column, so the write
    # rides the same revision guard and the same printed template rules.

    def exception_sites(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[ExceptionSite, ...]:
        """The list as the administrator typed it: ordered rows, each with its checkbox.

        Read on the same scope as the rest of Admin Preferences, because ch. 14 printed
        p. 3 keeps viewing open to every user and reserves the edit for a privilege.
        """

        return parse_exception_sites(
            self.preferences(
                tenant_id=tenant_id, project_id=project_id, context=context
            ).exception_sites
        ) or ()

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
    ) -> AdministrationPreferences:
        """Replace the Exception Site List and every other field exactly as stored.

        The tab edits one list, so its save body carries one list. Rebuilding the row
        from the stored preferences - as the WBS category rename at :meth:`rename_wbs_category`
        already does - is what keeps a list edit from clearing the Online Help URL, the
        General tab, or the document-type list beside it. A template that breaks a printed
        rule is refused by ``AdministrationPreferences.validate`` on the way to the write,
        so the whole submitted list is rejected rather than half stored.
        """

        current = self.preferences(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        return self.update_preferences(
            AdministrationPreferences(
                tenant_id=tenant_id,
                project_id=project_id,
                currency=current.currency,
                unit_of_measure=current.unit_of_measure,
                date_display=current.date_display,
                decimal_places=current.decimal_places,
                fiscal_year_start_month=current.fiscal_year_start_month,
                wbs_category_name=current.wbs_category_name,
                view_currency=current.view_currency,
                password_policy_enabled=current.password_policy_enabled,
                code_separator=current.code_separator,
                week_start_day=current.week_start_day,
                default_activity_duration=current.default_activity_duration,
                invalid_document_types=current.invalid_document_types,
                # The one field this surface exists to write. It is passed as submitted
                # so the printed refusal names the rule the row broke; every field above
                # and below it is carried from the stored row untouched.
                exception_sites=sites,
                id_lengths=current.id_lengths,
                data_limits=current.data_limits,
                time_periods=current.time_periods,
                online_help_url=current.online_help_url,
                online_help_f1_enabled=current.online_help_f1_enabled,
                industry_type=current.industry_type,
                # The two sections this rebuild had no field for. It writes the Exception
                # Site List only, so dropping them stored a row whose summarization intervals
                # and Earned Value techniques went back to the printed defaults behind the
                # administrator's back (ch. 11 printed p. 9 of 31, ch. 14 printed p. 57 of 187
                # and p. 108 of 187). Same carry rule the two rebuilds above it follow.
                summarize_periods=current.summarize_periods,
                earned_value=current.earned_value,
            ),
            expected_revision=expected_revision,
            context=context,
            actor_id=actor_id,
            occurred_at=occurred_at,
        )

    def site_launchability(
        self,
        *,
        tenant_id: str,
        project_id: str,
        urls: tuple[str, ...],
        context: AuthorizationContext,
    ) -> tuple[SiteDecision, ...]:
        """Ask the printed rule about these urls, from the stored list.

        This is the consumer the rule engine had none of until now: a record surface that
        shows a website asks whether it may offer Launch, and the answer comes from the
        same ``site_decision`` the tab's own list is judged by, so the client never holds
        a second copy of the matching rule that could disagree with the server.
        """

        stored = self.exception_sites(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        return tuple(site_decision(stored, url) for url in urls)

    # ------------------------------------------------ the Notebook
    #
    # ch. 12 printed p. 17 of 49 sets the categories up, p. 50 marks each topic
    # for the views it belongs to, and ch. 14 printed p. 67 of 68 opens the note
    # on the record itself. The dictionary half has been served here for a long
    # time; the note is served here for the first time, which is what lets the
    # Activity Details notebook tab show a colleague's entry and lets the
    # double-click gesture of printed p. 4 reach a website written on a notebook
    # row instead of only on a UDF or a project website.

    def notebook_notes(
        self,
        *,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        context: AuthorizationContext,
    ) -> tuple[NotebookNote, ...]:
        """One subject's notebook, read like every other administration surface.

        Viewing costs the same privilege ch. 14 printed p. 3 keeps for the rest of
        the read models - ``project.read`` - so a visitor can read a colleague's
        notebook without being able to add to it.
        """

        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        self._require_notebook_subject(entity_kind)
        return self.store.list_notebook_notes(
            tenant_id, project_id, entity_kind, entity_id
        )

    def add_notebook_note(
        self,
        *,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        topic_code: str,
        body: str,
        note_id: str | None = None,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> NotebookNote:
        """Write the note the tab's Add command asks for (p. 67: "Click Add").

        The id is the server's unless the caller names one: a note is quoted back
        by Modify and Delete, and an id minted here cannot collide with another
        user's click the way a client-side timestamp can.
        """

        self._require_notebook_writer(context, tenant_id, project_id, actor_id, entity_kind)
        self._require_notebook_subject(entity_kind)
        with self.transaction_manager.transaction():
            self._require_notebook_topic(
                tenant_id, project_id, topic_code, entity_kind, context
            )
            return self.store.create_notebook_note(
                NotebookNote(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    note_id=note_id or "note-%s" % uuid4().hex[:20],
                    entity_kind=entity_kind,
                    entity_id=entity_id,
                    topic_code=topic_code,
                    body=body,
                    author=actor_id,
                ),
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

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
    ) -> NotebookNote:
        """Modify one stored entry, re-asking the topic question it changes.

        The subject is not an argument: the note belongs to the record it was
        written on, and the row read back from the store supplies the kind and id
        the topic checkbox is judged against.
        """

        with self.transaction_manager.transaction():
            current = self.store.read_notebook_note(tenant_id, project_id, note_id)
            if current is None:
                raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
            # The option Help names depends on what the note is attached to, and the subject is not an
            # argument here (the row carries it). Reading it first costs nothing this gate protects:
            # a viewer may read the notebook without a write grant, so a note's existence is not a
            # secret the privilege check keeps. The refusal code a caller gets for a stale note id
            # therefore changes from ADMIN_PERMISSION_DENIED to NOTEBOOK_NOTE_NOT_FOUND, pinned by test.
            self._require_notebook_writer(
                context, tenant_id, project_id, actor_id, current.entity_kind
            )
            self._require_notebook_topic(
                tenant_id, project_id, topic_code, current.entity_kind, context
            )
            return self.store.update_notebook_note(
                replace(current, topic_code=topic_code, body=body),
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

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
    ) -> None:
        with self.transaction_manager.transaction():
            current = self.store.read_notebook_note(tenant_id, project_id, note_id)
            if current is None:
                raise AdministrationPersistenceError("NOTEBOOK_NOTE_NOT_FOUND")
            # Same reading as modify_notebook_note: the subject kind the refusal names lives on the row.
            self._require_notebook_writer(
                context, tenant_id, project_id, actor_id, current.entity_kind
            )
            self.store.delete_notebook_note(
                tenant_id,
                project_id,
                note_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def _require_notebook_writer(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        entity_kind: str,
    ) -> None:
        """Notebook writes cost the record privilege, never the administrator's.

        ch. 14 printed pp. 165-166 files notebook entries with the WBS and EPS
        update privileges rather than with Admin Preferences, so a planner edits
        a notebook without owning the dialog that defines its topics. Help prints
        the option per subject: "Add/Edit/Delete WBS Except Costs/Financials …
        other WBS level data including notebook entries" (pages.txt:26513-26517),
        "Add/Edit/Delete EPS Except Costs/Financials … edit EPS notebook"
        (:26523-26526), and "Add/Edit Activities Except Relationships … create and
        modify all activity information in projects, except activity relationships"
        (:26549-26550). "Edit Project Details Except Costs/Financials" (:26368-26370)
        enumerates the tabs it covers - General, Dates, Defaults, Resources, Settings -
        and the notebook is not among them, so a project-level entry follows the WBS
        sentence; that reading is an inference and is named as one here.

        The grant check does not change: CUBI has one write grant per project, so the
        option name rides the refusal rather than becoming a phantom Permission.
        """

        self._check(
            context,
            tenant_id,
            project_id,
            Permission.PROJECT_WRITE,
            privilege=NOTEBOOK_SUBJECT_PRIVILEGES.get(entity_kind, ""),
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")

    def _require_notebook_subject(self, entity_kind: str) -> None:
        if entity_kind not in NOTEBOOK_ENTITY_KINDS:
            raise AdministrationPersistenceError("INVALID_NOTEBOOK_ENTITY_KIND")

    def _require_notebook_topic(
        self,
        tenant_id: str,
        project_id: str,
        topic_code: str,
        entity_kind: str,
        context: AuthorizationContext,
    ) -> DictionaryEntry:
        """The printed p. 50 checkbox, read from the dictionary that stores it.

        Three separate refusals rather than one, because the tab has to say what
        to fix: a topic nobody defined, a topic switched off, and a topic that
        exists but was never marked for this view are three different answers an
        administrator gives in Admin Categories.
        """

        entries = self.store.list_dictionary(
            tenant_id, project_id, dictionary_code="notebook_topic"
        )
        for entry in entries:
            if entry.entry_id != topic_code:
                continue
            if not entry.is_active:
                raise AdministrationPersistenceError("NOTEBOOK_TOPIC_NOT_ACTIVE")
            if not entry.attributes.get(entity_kind):
                raise AdministrationPersistenceError("NOTEBOOK_TOPIC_NOT_IN_VIEW")
            return entry
        raise AdministrationPersistenceError("NOTEBOOK_TOPIC_NOT_FOUND")

    def dictionary(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        dictionary_code: str | None = None,
        search: str | None = None,
    ) -> tuple[DictionaryEntry, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_dictionary(
            tenant_id,
            project_id,
            dictionary_code=dictionary_code,
            search=search,
        )

    def dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        context: AuthorizationContext,
    ) -> DictionaryEntry:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.read_dictionary_entry(
            tenant_id, project_id, dictionary_code, entry_id
        )

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        self._check(
            context, entry.tenant_id, entry.project_id, Permission.PROJECT_ADMIN
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            return self.store.create_dictionary_entry(
                entry,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        self._check(
            context, entry.tenant_id, entry.project_id, Permission.PROJECT_ADMIN
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            return self.store.update_dictionary_entry(
                entry,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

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
        """Delete one category value the way the Admin Categories dialog does.

        G57530-01 §5 p.49 deletes a risk category together with its children, so
        ``cascade_children`` carries the subtree down. Section 5 p.51 keeps a
        unit of measure deletable while warning that it is still in use, so an
        in-use entry needs ``confirm_in_use`` before the write happens.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_ADMIN)
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        tab = CATEGORY_TAB_BY_CODE.get(dictionary_code)
        if tab is None:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")

        with self.transaction_manager.transaction():
            entries = self.store.list_dictionary(
                tenant_id, project_id, dictionary_code=dictionary_code
            )
            target = next(
                (entry for entry in entries if entry.entry_id == entry_id), None
            )
            if target is None:
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
            if target.revision != expected_revision:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_REVISION_CONFLICT"
                )
            doomed = _subtree_ids(entries, entry_id)
            if len(doomed) > 1 and not cascade_children:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_HAS_CHILDREN"
                )
            references = (
                self.store.count_entry_references(
                    tenant_id, project_id, dictionary_code, doomed
                )
                if dictionary_code in REFERENCE_SOURCES
                else {}
            )
            in_use = {
                key: value for key, value in references.items() if key in doomed and value
            }
            if in_use and not confirm_in_use:
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_IN_USE")
            for doomed_id in doomed:
                current = next(
                    entry for entry in entries if entry.entry_id == doomed_id
                )
                self.store.delete_dictionary_entry(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    dictionary_code=dictionary_code,
                    entry_id=doomed_id,
                    expected_revision=current.revision,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
            detached = (
                self.store.detach_entry_assignments(
                    tenant_id, project_id, dictionary_code, doomed
                )
                if dictionary_code in DETACHABLE_SOURCES
                else {}
            )
            return {
                "deleted": list(doomed),
                "children_removed": list(doomed[:-1]),
                "references": in_use,
                "detached": detached,
            }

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
    ) -> tuple[DictionaryEntry, ...]:
        """Apply one Shift Up / Down / Right / Left command (Help §5 pp.44-51).

        Up and Down reorder the value inside its current parent. Right nests it
        under the value above it and Left lifts it back out; those two belong to
        Risk Categories only, which is the one tab the guide describes as
        hierarchical. Sequences stay contiguous per level so the grid lists the
        values exactly in the order the commands produce.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_ADMIN)
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        if direction not in CATEGORY_MOVE_DIRECTIONS:
            raise AdministrationPersistenceError("INVALID_ADMIN_MOVE_DIRECTION")
        tab = CATEGORY_TAB_BY_CODE.get(dictionary_code)
        if tab is None:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        if not tab.get("ordering"):
            raise AdministrationPersistenceError(
                "ADMIN_DICTIONARY_ORDERING_UNSUPPORTED"
            )
        if direction in ("right", "left") and not tab.get("hierarchy"):
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_HIERARCHICAL")

        with self.transaction_manager.transaction():
            entries = self.store.list_dictionary(
                tenant_id, project_id, dictionary_code=dictionary_code
            )
            if not any(entry.entry_id == entry_id for entry in entries):
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
            groups, order = _category_groups(entries)
            siblings = groups.get(order.get(entry_id), [])
            if entry_id not in siblings:
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
            position = siblings.index(entry_id)
            moved = True
            if direction == "up":
                if position == 0:
                    return _ordered_grid(entries, groups)
                siblings[position], siblings[position - 1] = (
                    siblings[position - 1],
                    siblings[position],
                )
            elif direction == "down":
                if position + 1 >= len(siblings):
                    return _ordered_grid(entries, groups)
                siblings[position], siblings[position + 1] = (
                    siblings[position + 1],
                    siblings[position],
                )
            elif direction == "right":
                if position == 0:
                    return _ordered_grid(entries, groups)
                new_parent = siblings[position - 1]
                siblings.pop(position)
                groups.setdefault(new_parent, []).append(entry_id)
                order[entry_id] = new_parent
            else:  # left
                moved = _promote_category(groups, order, entry_id)
            if not moved:
                return _ordered_grid(entries, groups)
            expected = _resequence_categories(groups)
            refreshed: list[DictionaryEntry] = []
            for entry in entries:
                parent, sequence = expected[entry.entry_id]
                if parent == entry.parent_entry_id and sequence == entry.sequence:
                    refreshed.append(entry)
                    continue
                refreshed.append(
                    self.store.update_dictionary_entry(
                        DictionaryEntry(
                            tenant_id=entry.tenant_id,
                            project_id=entry.project_id,
                            dictionary_code=entry.dictionary_code,
                            entry_id=entry.entry_id,
                            label=entry.label,
                            sequence=sequence,
                            is_active=entry.is_active,
                            revision=entry.revision,
                            parent_entry_id=parent,
                            attributes=dict(entry.attributes),
                        ),
                        expected_revision=entry.revision,
                        actor_id=actor_id,
                        occurred_at=occurred_at,
                    )
                )
            ordered = tuple(refreshed)
            return _ordered_grid(ordered, _category_groups(ordered)[0])


    def category_tabs(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[dict[str, object], ...]:
        """The Admin Categories tabs, with the WBS tab carrying its own name.

        G57530-01 §5 p.45 describes the WBS tab as "the tab that displays the
        name of the current WBS category", so the tab title comes from the
        stored preference rather than a fixed label.
        """
        preferences = self.preferences(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        tabs: list[dict[str, object]] = []
        for tab in ADMIN_CATEGORY_TABS:
            entry = dict(tab)
            if entry.get("renameable_category"):
                entry["en"] = preferences.wbs_category_name
            entry["has_references"] = entry["code"] in REFERENCE_SOURCES
            tabs.append(entry)
        return tuple(tabs)

    def rename_wbs_category(
        self,
        *,
        tenant_id: str,
        project_id: str,
        name: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        """Rename the WBS category itself; its values stay on the same tab."""
        current = self.preferences(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        return self.update_preferences(
            AdministrationPreferences(
                tenant_id=tenant_id,
                project_id=project_id,
                currency=current.currency,
                unit_of_measure=current.unit_of_measure,
                date_display=current.date_display,
                decimal_places=current.decimal_places,
                fiscal_year_start_month=current.fiscal_year_start_month,
                wbs_category_name=name,
                view_currency=current.view_currency,
                # A rename rewrites the whole preferences row, so it has to carry
                # the password policy flag too; dropping it would silently clear
                # the checkbox the Users window follows (G57530-01 p. 59). The
                # General tab fields (G57535-02 ch. 12 p. 5) ride along for the
                # same reason.
                password_policy_enabled=current.password_policy_enabled,
                # The three JSON tabs keep riding the row on every rebuild.
                id_lengths=current.id_lengths,
                data_limits=current.data_limits,
                time_periods=current.time_periods,
                code_separator=current.code_separator,
                week_start_day=current.week_start_day,
                default_activity_duration=current.default_activity_duration,
                invalid_document_types=current.invalid_document_types,
                # The Exception Site List belongs to the Options tab, not to the WBS
                # category rename or the view-currency picker, so the whole stored list
                # rides along here too (G57535-02 ch. 12 printed p. 4).
                exception_sites=current.exception_sites,
                # The Online Help pair rides along for the same reason. A category rename
                # has no control for it, and dropping the two fields would hand the Help
                # menu back its printed default URL behind the administrator's back
                # (G57535-02 ch. 12 printed p. 8, ch. 14 printed p. 108).
                online_help_url=current.online_help_url,
                online_help_f1_enabled=current.online_help_f1_enabled,
                # The Industry tab's choice belongs to neither a WBS rename nor a
                # display-currency change, so it rides along unchanged too
                # (G57535-02 ch. 12 printed p. 9, ch. 14 printed p. 91).
                industry_type=current.industry_type,
                # The "Select summarization periods" section rides along for the same
                # reason: neither of these operations has a control for it, and dropping the
                # four fields would reset the intervals to the printed default behind the
                # administrator's back (ch. 11 printed p. 9 of 31, ch. 14 printed p. 108 of 187).
                summarize_periods=current.summarize_periods,
                # The Earned Value tab is carried for the same reason: choosing a display
                # currency or renaming a WBS category is not an answer to how earned value
                # is computed (ch. 12 printed p. 7, ch. 14 printed p. 57).
                earned_value=current.earned_value,
            ),
            expected_revision=expected_revision,
            context=context,
            actor_id=actor_id,
            occurred_at=occurred_at,
        )

    def currencies(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[AdminCurrency, ...]:
        """Admin, Currencies rows: one base currency plus its view currencies.

        G57530-01 §6 treats the base currency as always present, so a project
        that has never saved a currency still shows its base row. That row is
        projected from the stored base-currency preference and carries revision
        ``0`` ("not stored yet") instead of writing on a read path.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        rows = self.store.list_currencies(tenant_id, project_id)
        if any(row.is_base for row in rows):
            return rows
        preferences = self.store.read_preferences(tenant_id, project_id)
        return (base_currency_projection(preferences),) + rows

    def create_currency(
        self,
        currency: AdminCurrency,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        """Add a view currency (§6 p.52, steps 1-10)."""
        self._check(
            context, currency.tenant_id, currency.project_id, Permission.PROJECT_ADMIN
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            self.store.ensure_base_currency(
                currency.tenant_id,
                currency.project_id,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return self.store.create_currency(
                currency,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_currency(
        self,
        currency: AdminCurrency,
        *,
        current_currency_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdminCurrency:
        """Save a currency row, including the base row reconfigured in place.

        §6 p.53 defines changing the base currency as typing a new ID, name and
        symbol over the existing base row, so editing the projected base row
        materialises it first and then applies the edit in the same transaction.
        """
        self._check(
            context, currency.tenant_id, currency.project_id, Permission.PROJECT_ADMIN
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            if expected_revision == 0:
                base = self.store.ensure_base_currency(
                    currency.tenant_id,
                    currency.project_id,
                    actor_id=actor_id,
                    occurred_at=occurred_at,
                )
                if current_currency_id == base.currency_id:
                    expected_revision = base.revision
            return self.store.update_currency(
                currency,
                current_currency_id=current_currency_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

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
        """Delete a view currency; §6 leaves the base row only reconfigurable."""
        self._check(context, tenant_id, project_id, Permission.PROJECT_ADMIN)
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            target = self.store.read_currency(tenant_id, project_id, currency_id)
            if target.is_base:
                raise AdministrationPersistenceError("ADMIN_CURRENCY_IS_BASE")
            if target.revision != expected_revision:
                raise AdministrationPersistenceError(
                    "ADMIN_CURRENCY_REVISION_CONFLICT"
                )
            preferences = self.store.read_preferences(tenant_id, project_id)
            self.store.delete_currency(
                tenant_id=tenant_id,
                project_id=project_id,
                currency_id=currency_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
            return {
                "deleted": True,
                "currency_id": currency_id,
                # The store clears a view-currency selection that disappears.
                "cleared_view_currency": preferences.view_currency == currency_id,
            }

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
    ) -> AdministrationPreferences:
        """Choose the view currency costs are displayed in (§6 p.52)."""
        current = self.preferences(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        wanted = (currency_id or "").strip().upper()
        if wanted:
            rows = self.currencies(
                tenant_id=tenant_id, project_id=project_id, context=context
            )
            if not any(row.currency_id == wanted for row in rows):
                raise AdministrationPersistenceError("ADMIN_CURRENCY_NOT_FOUND")
        return self.update_preferences(
            AdministrationPreferences(
                tenant_id=tenant_id,
                project_id=project_id,
                currency=current.currency,
                unit_of_measure=current.unit_of_measure,
                date_display=current.date_display,
                decimal_places=current.decimal_places,
                fiscal_year_start_month=current.fiscal_year_start_month,
                wbs_category_name=current.wbs_category_name,
                view_currency=wanted,
                # Choosing a display currency must not decide the password policy:
                # the flag is carried over from the row that was just read, as are
                # the General tab fields (G57535-02 ch. 12 p. 5).
                password_policy_enabled=current.password_policy_enabled,
                # The three JSON tabs keep riding the row on every rebuild.
                id_lengths=current.id_lengths,
                data_limits=current.data_limits,
                time_periods=current.time_periods,
                code_separator=current.code_separator,
                week_start_day=current.week_start_day,
                default_activity_duration=current.default_activity_duration,
                invalid_document_types=current.invalid_document_types,
                exception_sites=current.exception_sites,
                # Choosing a display currency says nothing about where Help comes from, so
                # the Online Help pair carries over unchanged: dropping it would reset the
                # Help menu to the printed Oracle URL behind the administrator's back
                # (G57535-02 ch. 12 printed p. 8, ch. 14 printed p. 108).
                online_help_url=current.online_help_url,
                online_help_f1_enabled=current.online_help_f1_enabled,
                # Picking a display currency decides nothing about the industry the
                # project is administered for, so the choice is carried over
                # (G57535-02 ch. 12 printed p. 9, ch. 14 printed p. 91).
                industry_type=current.industry_type,
                # The "Select summarization periods" section rides along for the same
                # reason: neither of these operations has a control for it, and dropping the
                # four fields would reset the intervals to the printed default behind the
                # administrator's back (ch. 11 printed p. 9 of 31, ch. 14 printed p. 108 of 187).
                summarize_periods=current.summarize_periods,
                # The Earned Value tab is carried for the same reason: choosing a display
                # currency or renaming a WBS category is not an answer to how earned value
                # is computed (ch. 12 printed p. 7, ch. 14 printed p. 57).
                earned_value=current.earned_value,
            ),
            expected_revision=expected_revision,
            context=context,
            actor_id=actor_id,
            occurred_at=occurred_at,
        )

    def currency_conversion(
        self,
        *,
        tenant_id: str,
        project_id: str,
        amount: object,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """Convert a stored base amount into the selected view currency.

        §6 p.52 states the rule and its example: base USD, view EUR, rate
        ``0.75 = $1``, so ``10`` is displayed as ``7.5`` and entering ``7.5``
        stores ``10``. This is the same arithmetic the cost fields use.
        """
        rows = {
            row.currency_id: row
            for row in self.currencies(
                tenant_id=tenant_id, project_id=project_id, context=context
            )
        }
        preferences = self.preferences(
            tenant_id=tenant_id, project_id=project_id, context=context
        )
        display = rows.get(preferences.view_currency) or rows.get(
            preferences.currency
        )
        if display is None:
            raise AdministrationPersistenceError("ADMIN_CURRENCY_NOT_FOUND")
        try:
            viewed = display.to_view(amount)
            stored = display.to_base(amount)
            text = display.format_amount(amount)
        except AdministrationPersistenceError:
            raise
        except Exception as exc:
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY_AMOUNT") from exc
        return {
            "amount": str(amount),
            "currency_id": display.currency_id,
            "currency_name": display.name,
            "symbol": display.symbol,
            "exchange_rate": str(display.exchange_rate),
            "is_base": display.is_base,
            "decimal_places": display.decimal_places,
            # §6 p.52 gives both directions of the same rule: a stored base
            # amount is *displayed* multiplied by the rate, and an amount
            # *entered* in the view currency is stored divided by it.
            "display_amount": str(viewed),
            "display_text": text,
            "stored_amount": str(stored),
            "base_currency": preferences.currency,
            "view_currency": preferences.view_currency,
        }

    # ------------------------------------------------------------ consent notices

    def consent_notices(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[ConsentNotice, ...]:
        """The Consent Type list of the Consent Notice tab (ch.14 printed p.38).

        The dialog offers all five printed types whether or not anybody configured
        them, so an unconfigured type reads as a disabled empty draft at revision
        ``0`` rather than disappearing from the list. Reading never writes.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        rows = {
            row.consent_type: row
            for row in self.store.list_consent_notices(tenant_id, project_id)
        }
        return tuple(
            rows.get(key) or consent_notice_projection(tenant_id, project_id, key)
            for key in CONSENT_TYPES
        )

    def consent_notice(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
    ) -> ConsentNotice:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        return self.store.read_consent_notice(
            tenant_id, project_id, consent_type
        ) or consent_notice_projection(tenant_id, project_id, consent_type)

    def save_consent_notice(
        self,
        notice: ConsentNotice,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> ConsentNotice:
        """Admin, Admin Preferences, Consent Notice tab (ch.12 printed p.2).

        Step 4a writes the Consent Message area and 4b the Enable Consent Notice
        checkbox; both belong to the one type selected at step 4, so the tab saves
        them together and the audit row records which text version it stored.
        """
        self._check(
            context, notice.tenant_id, notice.project_id, Permission.PROJECT_ADMIN
        )
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        with self.transaction_manager.transaction():
            return self.store.save_consent_notice(
                notice,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def record_consent_answer(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        decision: str,
        context: AuthorizationContext,
        occurred_at: datetime,
    ) -> ConsentAcceptance:
        """The user-side answer, recorded against the text just shown (p.38).

        Only an enabled notice is ever shown - "If this is not checked, users will
        not see the consent notices you have configured for this consent notice
        type" (ch.14 printed p.38) - so an answer for a disabled or unwritten type
        has no dialog to come from and is refused.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        if decision not in CONSENT_DECISIONS:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_DECISION")
        with self.transaction_manager.transaction():
            notice = self.store.read_consent_notice(
                tenant_id, project_id, consent_type
            )
            if notice is None or not notice.is_enabled:
                raise AdministrationPersistenceError("ADMIN_CONSENT_NOTICE_DISABLED")
            return self.store.record_consent_acceptance(
                ConsentAcceptance(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=consent_type,
                    user_id=context.user_id,
                    decision=decision,
                    responded_at=_iso_stamp(occurred_at),
                    responded_by=context.user_id,
                )
            )

    def consent_acceptance_rows(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
    ) -> tuple[dict[str, str], ...]:
        """Status of User Acceptance rows: Status and Modified Date per user.

        ch.14 printed p.168 pairs those two columns with Personal Name, User Email
        Address and Office Phone, which the API layer joins from the user directory;
        the service only knows the answers.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        return tuple(
            {"user_id": user_id, "status": status, "responded_at": responded_at}
            for user_id, status, responded_at in self.store.list_user_consent_status(
                tenant_id, project_id, consent_type
            )
        )

    def consent_status(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        context: AuthorizationContext,
    ) -> dict[str, Any]:
        """What a gated action checks before it lets the user through.

        "Download data: ... before they export projects, publish project websites,
        run or schedule reports, or print" and "Login page: ... to log into P6
        Professional" (ch.14 printed p.38) name the actions this read serves. A
        disabled notice needs no answer at all, so it reports ``required`` false.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        notice = self.store.read_consent_notice(tenant_id, project_id, consent_type)
        status = self.store.consent_user_status(
            tenant_id, project_id, consent_type, context.user_id
        )
        return {
            "consent_type": consent_type,
            "label": CONSENT_TYPE_LABELS[consent_type],
            "required": bool(notice and notice.is_enabled),
            "status": status,
            "accepted": status == "accepted",
            "message": notice.message if notice else "",
            "revision": notice.revision if notice else 0,
            "text_hash": notice.text_hash if notice else "",
        }

    def email_consent_notice(
        self,
        *,
        tenant_id: str,
        project_id: str,
        consent_type: str,
        recipients: tuple[str, ...],
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> dict[str, Any]:
        """Email on the Status of User Acceptance tab.

        ch.12 printed p.3: "To email users who have rejected or not responded to
        a consent notice click Email." The audience is a read this service cannot
        do on its own - a user who never answered has no answer row, so naming
        them needs the user directory, which the API layer owns - so the names
        arrive already chosen and this owns the authority over the write: the
        admin ceiling, the actor, the type. Nothing is sent and the receipt says
        so, because CUBI has no mail transport.
        """

        self._check(context, tenant_id, project_id, Permission.PROJECT_ADMIN)
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        named = tuple(dict.fromkeys(user_id for user_id in recipients if user_id.strip()))
        with self.transaction_manager.transaction():
            recorded = self.store.record_consent_email_request(
                tenant_id=tenant_id,
                project_id=project_id,
                consent_type=consent_type,
                actor_id=actor_id,
                occurred_at=occurred_at,
                recipients=named,
            )
        return {
            "emailed": False,
            "delivered": False,
            "transport": "none",
            "consent_type": consent_type,
            "label": CONSENT_TYPE_LABELS[consent_type],
            "recipients": recorded,
            "recipient_ids": list(named),
        }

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
        """Forget All User Acceptance on the Status of User Acceptance tab.

        ch.14 printed p.168: "Sets the acceptance status for all users to Not
        Responded for this consent notice type", which is why the type is part of
        the call and why no other type loses its answers.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_ADMIN)
        if actor_id != context.user_id:
            raise AdministrationAuthorizationError("ADMIN_ACTOR_MISMATCH")
        if consent_type not in CONSENT_TYPES:
            raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        with self.transaction_manager.transaction():
            removed = self.store.forget_all_consent_acceptance(
                tenant_id=tenant_id,
                project_id=project_id,
                consent_type=consent_type,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )
        return {
            "forgotten": True,
            "consent_type": consent_type,
            "reset_users": removed,
        }

    def forget_consent_answer(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        occurred_at: datetime,
        consent_type: str | None = None,
    ) -> dict[str, Any]:
        """Forget User Acceptance on the Personal Information tab (p.112).

        "Click this button if you want to withdraw your previous agreements to
        consent notices" is written in the plural and the button sits on the users
        own tab, so withdrawing without a type clears every consent type the user
        answered. Only their own answers are reachable: the actor is the session
        user, never somebody else.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        targets = (
            CONSENT_TYPES if consent_type is None else (consent_type,)
        )
        for key in targets:
            if key not in CONSENT_TYPES:
                raise AdministrationPersistenceError("INVALID_ADMIN_CONSENT_TYPE")
        with self.transaction_manager.transaction():
            forgotten = tuple(
                key
                for key in targets
                if self.store.forget_consent_acceptance(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    consent_type=key,
                    user_id=context.user_id,
                    actor_id=context.user_id,
                    occurred_at=occurred_at,
                )
            )
        return {
            "withdrawn": bool(forgotten),
            "consent_types": forgotten,
            "scope": "all" if consent_type is None else consent_type,
        }

    def dictionary_grid(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        context: AuthorizationContext,
        search: str | None = None,
    ) -> dict[str, Any]:
        """One Admin Categories tab: rows in grid order with what the dialog
        needs to enable its commands (children, live assignments)."""
        tab = CATEGORY_TAB_BY_CODE.get(dictionary_code)
        if tab is None:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        entries = self.store.list_dictionary(
            tenant_id, project_id, dictionary_code=dictionary_code, search=search
        )
        groups, order = _category_groups(entries)
        children = {key: len(value) for key, value in groups.items()}
        known = {entry.entry_id for entry in entries}
        tracked = dictionary_code in REFERENCE_SOURCES
        references = (
            self.store.count_entry_references(
                tenant_id, project_id, dictionary_code, tuple(known)
            )
            if tracked
            else {}
        )
        def depth_of(entry_id: str | None) -> int:
            """Indentation level of a value in the nested grid."""
            depth = 0
            cursor = order.get(entry_id)
            guard = 0
            while cursor is not None and guard < MAX_CATEGORY_DEPTH:
                depth += 1
                cursor = order.get(cursor)
                guard += 1
            return depth

        rows = [
            {
                **entry.as_dict(),
                "depth": depth_of(entry.entry_id),
                "child_count": children.get(entry.entry_id, 0),
                "reference_count": references.get(entry.entry_id, 0)
                if tracked
                else None,
                "references_known": tracked,
            }
            for entry in _ordered_grid(entries, groups)
        ]
        return {
            # The grid's tab descriptor has to carry the same reference fact the tabs route
            # publishes (:945), because the panel prefers the tab inside this reply over the
            # strip's own entry (workspace-administration.ts:6252) and switches both the
            # "In use" header and its cell on tab.hasReferences (:6261, :6289). Answering the
            # static catalogue here left every reference-tracked tab counting its assignments
            # into a column that was never painted.
            "tab": {**tab, "has_references": tracked},
            "dictionary_code": dictionary_code,
            "rows": rows,
            "movable": bool(tab.get("ordering")),
            "nestable": bool(tab.get("hierarchy")),
        }

    def history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
    ) -> tuple[AdministrationAuditEvent, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.audit_history(tenant_id, project_id)

    def error_dto(self, error: Exception) -> dict[str, Any]:
        code = str(error)
        if isinstance(error, AdministrationAuthorizationError):
            category = "authorization"
        elif isinstance(error, AdministrationPersistenceError):
            if code.endswith("_NOT_FOUND"):
                category = "not_found"
            elif code.endswith("_CONFLICT") or code.endswith("_ALREADY_EXISTS"):
                category = "conflict"
            elif code.endswith("_REUSE"):
                category = "conflict"
            elif code.endswith("_HAS_CHILDREN") or code.endswith("_IN_USE"):
                # Both are the dialog's "this value is still used" prompts, so
                # the client renders them as a confirmable conflict.
                category = "conflict"
            elif code.endswith("_IS_BASE"):
                # §6 p.53: the base currency is reconfigured, never deleted, so
                # the dialog reports it as a refusal rather than a form error.
                category = "conflict"
            elif code.endswith("_CYCLE"):
                category = "validation"
            else:
                category = "validation"
        else:
            category = "validation"
            code = "ADMIN_REQUEST_INVALID"
        payload: dict[str, Any] = {
            "contract_version": "p6-administration-api.v1",
            "code": code,
            "category": category,
            "message": code,
        }
        # An attribution only where the refusal carries one, so a dialog that already renders the code
        # keeps rendering exactly what it did before. It goes in `detail` because that is the one key of
        # this payload the route forwards: `_admin_reply` rebuilds the envelope from `code`, `category`
        # and `detail`, and `_error` publishes the dict as the wire's `details` (client.ts:17,257).
        privilege = getattr(error, "privilege", "")
        if privilege:
            payload["detail"] = {"privilege": privilege}
        return payload

"""Application service for project administration preferences and dictionaries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .administration_persistence import (
    ADMIN_CATEGORY_TABS,
    CATEGORY_MOVE_DIRECTIONS,
    CATEGORY_TAB_BY_CODE,
    DETACHABLE_SOURCES,
    MAX_CATEGORY_DEPTH,
    REFERENCE_SOURCES,
    AdminCurrency,
    AdministrationAuditEvent,
    AdministrationPersistenceError,
    AdministrationPreferences,
    AdministrationStore,
    DictionaryEntry,
    base_currency_projection,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.transactions import TransactionManager
from .p6_data_limits import P6DataLimitError
from .p6_general_settings import P6GeneralSettingError
from .p6_id_lengths import P6IdLengthError
from .p6_time_periods import P6TimePeriodError


class AdministrationAuthorizationError(ValueError):
    """Raised when the caller cannot perform the requested administration action."""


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
    ) -> None:
        context.validate()
        if context.tenant_id != tenant_id or context.project_id != project_id:
            raise AdministrationAuthorizationError("CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise AdministrationAuthorizationError("ADMIN_PERMISSION_DENIED")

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
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.read_preferences(tenant_id, project_id)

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
                # the checkbox the Users window follows (G57530-01 p. 59).
                password_policy_enabled=current.password_policy_enabled,
                # Same reason as the flag above: a rebuild of the row has to
                # carry the ID Lengths tab, or a rename would quietly widen it
                # back to 40 (G57530-01 p. 39).
                id_lengths=current.id_lengths,
                # And the Data Limits tab: a re-key or a view-currency change rewrites
                # the whole row, so it carries the ceilings with it rather than
                # silently widening them back (G57530-01 §4 pp. 38-39).
                data_limits=current.data_limits,
                # And the Time Periods tab, for the same reason: a row rebuilt by a
                # category rename or a view-currency choice carries its conversion factors
                # and its checkbox instead of resetting them (G57530-01 §4 p. 39).
                time_periods=current.time_periods,
                # And the General tab, for the same reason: a row rebuilt by a category
                # rename or a view-currency choice keeps its separator, its starting day and
                # its default duration instead of resetting them (G57530-01 §4 pp. 37-38).
                general_settings=current.general_settings,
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
                # the flag is carried over from the row that was just read.
                password_policy_enabled=current.password_policy_enabled,
                # Same reason as the flag above: a rebuild of the row has to
                # carry the ID Lengths tab, or a rename would quietly widen it
                # back to 40 (G57530-01 p. 39).
                id_lengths=current.id_lengths,
                # And the Data Limits tab: a re-key or a view-currency change rewrites
                # the whole row, so it carries the ceilings with it rather than
                # silently widening them back (G57530-01 §4 pp. 38-39).
                data_limits=current.data_limits,
                # And the Time Periods tab, for the same reason: a row rebuilt by a
                # category rename or a view-currency choice carries its conversion factors
                # and its checkbox instead of resetting them (G57530-01 §4 p. 39).
                time_periods=current.time_periods,
                # And the General tab, for the same reason: a row rebuilt by a category
                # rename or a view-currency choice keeps its separator, its starting day and
                # its default duration instead of resetting them (G57530-01 §4 pp. 37-38).
                general_settings=current.general_settings,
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
            "tab": dict(tab),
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
        elif isinstance(error, P6DataLimitError):
            # G57530-01 §4 pp. 38-39 put a stated range on each field of the Data
            # Limits tab, so a refused ceiling names its field instead of answering
            # with a form-level request error.
            category = "validation"
            code = error.code
        elif isinstance(error, P6IdLengthError):
            # G57530-01 §4 p. 39 gives the range (1-40) and G57535-02 p. 608
            # the six fields, so the dialog can mark the box it refused rather
            # than answer with a form-level request error.
            category = "validation"
            code = error.code
        elif isinstance(error, P6TimePeriodError):
            # G57530-01 §4 p. 39 puts the Hours per Time Period section on the
            # Time Periods tab and G57535-02 p. 607 ranges each field, so a refused
            # factor names its field instead of a form-level request error.
            category = "validation"
            code = error.code
        elif isinstance(error, P6GeneralSettingError):
            # G57530-01 §4 pp. 37-38 puts the Code Separator, Starting Day of Week and
            # Activity Duration sections on the General tab, and G57535-02 p. 593 lists
            # them, so a refusal names its field instead of a form-level error.
            category = "validation"
            code = error.code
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
        return {
            "contract_version": "p6-administration-api.v1",
            "code": code,
            "category": category,
            "message": code,
        }

"""Administrative code lengths from the Admin Preferences ID Lengths tab.

G57530-01 ch. 4 chunk 39 ("Define maximum ID lengths (P6 Professional Only)") puts the
control on Admin, Admin Preferences, ID Lengths tab, and it gives the range in one
sentence: "specify the number of characters each code may have. Valid values are
1-40." The tab's own field list - G57535-02 chunk 608, "ID Lengths tab - Admin
Preferences dialog box" - names exactly six codes: Project ID, WBS Code, Resource
ID, Activity ID, Cost Account ID and Role ID.

A number written "chunk NNN" in this file is the index of a chunk of the archived
corpus (docs/reference/help/<guide>/pages.txt), the same column the parity ledger
carries; the page the administrator sees is that chunk's own footer, and
tests/test_admin_preferences_limit_pages_v26.py reads one back from the other -
chunk 39 of the administration guide prints "Page 4 of 7" and chunk 608 of the
engineering guide prints "Page 87 of 187".

The guide's Note decides when a saved change takes effect: "If you change the
maximum number of characters in a code length, your change only applies when you
add new codes or edit existing codes." So a smaller maximum never rewrites,
shortens or deletes what is already stored; it refuses the next add or edit until
the code fits. That is the behaviour measured here rather than a claim: reads stay
open, writes are checked against the value stored on the preferences row at the
moment of the write.

Two of the six fields needed a mapping decision, because CUBI's records are not
shaped exactly like the dialog. The WBS row carries both an id and a code, so
the single "WBS Code" maximum bounds both. And administration chunk 36 - its own
footer "Page 1 of 7", the engineering repeat on ch. 12's third printed page -
introduces the tab as "application-wide parameters and values that apply to all
projects", while CUBI first keyed Admin Preferences on (tenant, project), so a
project that did not exist yet had no tab to read. Both halves are enforced now.
Where a stored row exists the ceiling is read from it directly - the reflection
create, the one documented project copy, reads the source's tab and refuses a new
project ID longer than it before anything is written
(ScenarioService._check_project_id_ceiling, src/construction_pm/scenario_api.py;
measured by tests/test_admin_preferences_limit_pages_v26.py and the three legs of
tests/test_scenario_service.py that name the ceiling). For a project typed into
the register there is no project row yet, so create_project reads the
application-wide row instead: one more preferences row under the reserved project
id of administration_scope, written from the same dialog and read through the same
policy, which is why the ceiling is a value rather than 40 by construction.

The Help gives no shipped number for the six fields, so an unset tab keeps the
widest length the dialog accepts (40). CUBI's master records checked only that an
identifier is present, never how long it is, so that default is today's behaviour
written down rather than a restriction invented for it.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, FrozenSet

from .administration_scope import resolve_preferences

# p. 39: "Valid values are 1-40."
ID_LENGTH_MIN = 1
ID_LENGTH_MAX = 40

# G57535-02 p. 608: the six fields of the tab, in the order the dialog lists them.
ID_LENGTH_FIELDS: tuple[tuple[str, str], ...] = (
    ("project_id", "Project ID maximum characters"),
    ("wbs_code", "WBS Code maximum characters"),
    ("resource_id", "Resource ID maximum characters"),
    ("activity_id", "Activity ID maximum characters"),
    ("cost_account_id", "Cost Account ID maximum characters"),
    ("role_id", "Role ID maximum characters"),
)

ID_LENGTH_KINDS: tuple[str, ...] = tuple(key for key, _ in ID_LENGTH_FIELDS)

ID_LENGTH_LABELS: dict[str, str] = {key: label for key, label in ID_LENGTH_FIELDS}

DEFAULT_ID_LENGTH = ID_LENGTH_MAX


class P6IdLengthError(ValueError):
    """A code length outside the tab's range, or a code longer than the maximum."""

    def __init__(
        self, code: str, *, kind: str = "", limit: int = 0, length: int = 0
    ) -> None:
        super().__init__(code)
        self.code = code
        self.kind = kind
        self.limit = limit
        self.length = length


def _length_value(value: object, kind: str) -> int:
    """One field of the tab: an integer between 1 and 40, nothing else."""

    if isinstance(value, bool) or not isinstance(value, int):
        raise P6IdLengthError("INVALID_ADMIN_ID_LENGTH", kind=kind)
    if not ID_LENGTH_MIN <= value <= ID_LENGTH_MAX:
        raise P6IdLengthError("ADMIN_ID_LENGTH_OUT_OF_RANGE", kind=kind)
    return value


@dataclass(frozen=True)
class IdLengths:
    """The ID Lengths tab: the maximum characters allowed for each code kind."""

    project_id: int = DEFAULT_ID_LENGTH
    wbs_code: int = DEFAULT_ID_LENGTH
    resource_id: int = DEFAULT_ID_LENGTH
    activity_id: int = DEFAULT_ID_LENGTH
    cost_account_id: int = DEFAULT_ID_LENGTH
    role_id: int = DEFAULT_ID_LENGTH
    # Not a tab field. The actor view sets it for the platform-owner account only,
    # which the owner's 2026-12-06 instruction keeps unrestricted. It stays out of
    # as_dict()/to_json(), so a stored row never claims a maximum is missing.
    owner_exempt: bool = False

    @classmethod
    def defaults(cls) -> "IdLengths":
        """An unset tab: every code may use the widest length the dialog allows."""

        return cls()

    @classmethod
    def merged(cls, current: "IdLengths", payload: object) -> "IdLengths":
        """Apply a payload over the stored tab, field by field.

        A payload that omits a field leaves it alone - the same rule the password
        policy flag follows on this record - and a field the tab does not have is
        refused rather than dropped.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6IdLengthError("INVALID_ADMIN_ID_LENGTHS")
        values = current.as_dict()
        for key, raw in payload.items():
            kind = str(key)
            if kind not in ID_LENGTH_KINDS:
                raise P6IdLengthError("UNKNOWN_ADMIN_ID_LENGTH_FIELD", kind=kind)
            values[kind] = _length_value(raw, kind)
        return cls(**values)

    @classmethod
    def from_payload(cls, payload: object) -> "IdLengths":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "IdLengths":
        """Read the stored blob. A blank or damaged row means an unset tab.

        Damaged values are skipped rather than raised so that one bad cell cannot
        make the preferences record unreadable; every field that survives is still
        range-checked, and the write path validates the whole tab again.
        """

        if not isinstance(raw, str) or not raw.strip():
            return cls.defaults()
        try:
            parsed = json.loads(raw)
        except ValueError:
            return cls.defaults()
        if not isinstance(parsed, Mapping):
            return cls.defaults()
        values = cls.defaults().as_dict()
        for key, raw_value in parsed.items():
            kind = str(key)
            if kind not in ID_LENGTH_KINDS:
                continue
            try:
                values[kind] = _length_value(raw_value, kind)
            except P6IdLengthError:
                continue
        return cls(**values)

    def validate(self) -> None:
        for kind in ID_LENGTH_KINDS:
            _length_value(getattr(self, kind), kind)

    def as_dict(self) -> dict[str, int]:
        return {kind: getattr(self, kind) for kind in ID_LENGTH_KINDS}

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    def maximum_for(self, kind: str) -> int:
        if kind not in ID_LENGTH_KINDS:
            raise P6IdLengthError("UNKNOWN_ADMIN_ID_LENGTH_FIELD", kind=kind)
        return getattr(self, kind)

    def check(self, kind: str, value: object) -> None:
        """Refuse a code longer than the tab's maximum for that kind.

        The limit is on length only. Whether a code is present, unique or shaped
        the way its own record requires stays with that record's validation.

        The platform-owner account is exempt: the owner's 2026-12-06 instruction
        keeps it unrestricted, and `for_actor` is what sets the flag.
        """

        if self.owner_exempt:
            return
        limit = self.maximum_for(kind)
        if not isinstance(value, str):
            raise P6IdLengthError(f"INVALID_{kind.upper()}", kind=kind)
        if len(value) > limit:
            raise P6IdLengthError(
                f"{kind.upper()}_TOO_LONG",
                kind=kind,
                limit=limit,
                length=len(value),
            )

    def replaced(self, **changes: object) -> "IdLengths":
        values = self.as_dict()
        for kind, raw in changes.items():
            if kind not in ID_LENGTH_KINDS:
                raise P6IdLengthError("UNKNOWN_ADMIN_ID_LENGTH_FIELD", kind=kind)
            values[kind] = _length_value(raw, kind)
        return IdLengths(**values)


@dataclass(frozen=True)
class P6IdLengthPolicy:
    """Live view of the tab, so a saved change applies to the next write."""

    read_lengths: Callable[[str, str], IdLengths]

    def limits(
        self,
        tenant_id: str,
        project_id: str,
        *,
        actor_roles: FrozenSet[str] = frozenset(),
    ) -> IdLengths:
        value = self.read_lengths(tenant_id, project_id)
        if not isinstance(value, IdLengths):
            raise P6IdLengthError("INVALID_ADMIN_ID_LENGTHS")
        return for_actor(value, actor_roles)

    def check(
        self,
        kind: str,
        *,
        tenant_id: str,
        project_id: str,
        value: object,
        actor_roles: FrozenSet[str] = frozenset(),
    ) -> None:
        self.limits(tenant_id, project_id, actor_roles=actor_roles).check(kind, value)


def for_actor(lengths: IdLengths, actor_roles: FrozenSet[str]) -> IdLengths:
    """The actor's view of the tab.

    The platform-owner account is the single exception the owner's 2026-12-06
    instruction allows, and this reuses the same `is_platform_owner` predicate that
    `privilege_gates.py:541,593` short-circuits on, so a role means one thing across
    gates and ID limits. No documented P6 role is changed by it: every other session
    keeps the stored maximums.
    """

    from .application.authorization import is_platform_owner

    if lengths.owner_exempt or not is_platform_owner(frozenset(actor_roles)):
        return lengths
    return replace(lengths, owner_exempt=True)


def policy_from_administration_store(store: Any) -> P6IdLengthPolicy:
    """Bind the policy to the preferences store the administration screen writes.

    The tab is read through ``resolve_preferences``, so a project that never saved follows the tenant's
    application-wide row - "application-wide parameters and values that apply to all projects" (ch. 12
    printed p. 3 of 49, administration chunk 36 printed p. 1 of 7) - and the value the dialog shows is the
    same value a write is checked against.
    """

    return P6IdLengthPolicy(
        lambda tenant_id, project_id: resolve_preferences(
            store, tenant_id, project_id
        )[0].id_lengths
    )


def limits_or_defaults(
    policy: P6IdLengthPolicy | None,
    tenant_id: str,
    project_id: str,
    *,
    actor_roles: FrozenSet[str] = frozenset(),
) -> IdLengths:
    """A surface wired without the policy follows the tab's widest length."""

    if policy is None:
        return for_actor(IdLengths.defaults(), actor_roles)
    return policy.limits(tenant_id, project_id, actor_roles=actor_roles)


__all__ = [
    "DEFAULT_ID_LENGTH",
    "ID_LENGTH_FIELDS",
    "ID_LENGTH_KINDS",
    "ID_LENGTH_LABELS",
    "ID_LENGTH_MAX",
    "ID_LENGTH_MIN",
    "IdLengths",
    "P6IdLengthError",
    "P6IdLengthPolicy",
    "for_actor",
    "limits_or_defaults",
    "policy_from_administration_store",
]

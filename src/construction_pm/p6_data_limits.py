"""Administrative data limits from the Admin Preferences Data Limits tab.

G57530-01 §4 p. 38 ("Define maximum hierarchy levels (P6 Professional Only)") and
p. 39 ("Define maximum project activity codes", "Define maximum baselines") put
these controls on Admin, Admin Preferences, Data Limits tab. The tab's own field
list - G57535-02 p. 565-566, "Data Limits tab - Admin Preferences dialog box" -
opens with what the tab is for: "The Data Limits tab enables you to specify the
maximum number of levels for hierarchical structures. You can also specify the
maximum number of baselines and activity codes a project may have."

Each field carries its own range in the same sentence, so the ranges below are
transcribed rather than chosen: "EPS/WBS tree maximum levels: ... Valid values are
1-50", then "OBS tree maximum levels", "Resources tree maximum levels", "Role tree
maximum levels", "Cost Account tree maximum levels", "Activity Code tree maximum
levels", "Resource Code tree maximum levels", "Project Code tree maximum levels",
"Assignment Code tree maximum levels" and "Role Code tree maximum levels" each read
"Valid values are 1-25"; "Maximum activity codes per project: ... Valid values are
0-500"; "Maximum baselines copied with project: ... You can enter a number between 1
and 50 in this field."

One field deliberately has no upper bound. "Maximum baselines per project: Specify
the maximum number of baselines for projects. There is no limit to the number of
baselines per project, so you can enter any number in this field." The Help names a
minimum for no other field on the tab and refuses to bound this one, so
`baselines_per_project` accepts any non-negative number and `None` (unset) means the
unlimited behaviour the guide states. It is the one field where a ceiling cannot be
range-checked, and it is recorded as such instead of being given an invented maximum.

The Note on G57530-01 p. 38 decides when a saved ceiling takes effect: "If you change
the maximum number of levels ... your change only applies when you add new elements or
edit existing elements." So a smaller ceiling never restructures, truncates or deletes
what is already stored; it refuses the next add or edit. That is the behaviour measured
here: reads stay open, and every write is checked against the value stored on the
preferences row at the moment of the write.

The owner's 2026-12-06 instruction is implemented in this module's actor view: the
platform-owner account is the single exception to every ceiling and gate - "هیچ security
profile، سقف دسترسی، viewer restriction یا permission gate نباید او را بلاک کند". No
documented P6 role is redefined for it (the roles stay native to the Help, and
`is_platform_owner` is the same predicate `privilege_gates.py` already short-circuits
on); `limits_for(..., actor_roles=...)` simply returns a view whose checks are inert
for that one account, and the flag cannot be set from a payload.

Seven fields bound a structure CUBI does not hold the way the tab words it, so each one
records where it actually bites. The five *Code tree maximum levels* fields bound a
hierarchy of code values, and `P6CodeValue` (src/construction_pm/p6_code_repository.py:15-27)
is flat - a value has no parent - so the tree comes from the General tab's Code Separator:
`P6GeneralSettingsPolicy` splits the value (`src/construction_pm/p6_general_settings.py:419-442`)
and `P6CodeApplicationService` refuses the definition whose depth passes the ceiling
(`src/construction_pm/p6_code_api.py:144-148`), which tests/test_p6_code_separator_v26.py
proves over HTTP; with no separator stored every value is one level and no ceiling binds,
which is the tab's own meaning rather than a gap. "Maximum activity codes per project" is
enforced in the same service, the only write path the store has; the Administration area
exposes no HTTP route for creating a code. And "Maximum baselines copied with project"
belongs to a project-copy operation, which CUBI does not implement at all - its ceiling is
obeyed on the copy-baselines step of creating a reflection
(`ScenarioService._check_copy_ceiling`, src/construction_pm/scenario_api.py) instead.
Each substitution is an open item
in the closure record, not a green check.

The Help gives no shipped number for the remaining fields, so an unset tab keeps the
widest value each documented range allows - which is CUBI's today behaviour written
down, since none of these structures carried a ceiling before.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any, FrozenSet

from .administration_scope import resolve_preferences

# G57535-02 p. 565-566: field name, the label the tab uses, and the range the
# Help states in that field's own sentence. `limit_max` of None means the Help
# gives no upper bound (see the module docstring for baselines per project).
DATA_LIMIT_FIELDS: tuple[tuple[str, str, int, int | None], ...] = (
    ("eps_wbs_levels", "EPS/WBS tree maximum levels", 1, 50),
    ("obs_levels", "OBS tree maximum levels", 1, 25),
    ("resource_levels", "Resources tree maximum levels", 1, 25),
    ("role_levels", "Role tree maximum levels", 1, 25),
    ("cost_account_levels", "Cost Account tree maximum levels", 1, 25),
    ("activity_code_levels", "Activity Code tree maximum levels", 1, 25),
    ("resource_code_levels", "Resource Code tree maximum levels", 1, 25),
    ("project_code_levels", "Project Code tree maximum levels", 1, 25),
    ("assignment_code_levels", "Assignment Code tree maximum levels", 1, 25),
    ("role_code_levels", "Role Code tree maximum levels", 1, 25),
    ("activity_codes_per_project", "Maximum activity codes per project", 0, 500),
    ("baselines_per_project", "Maximum baselines per project", 0, None),
    (
        "baselines_copied_with_project",
        "Maximum baselines copied with project",
        1,
        50,
    ),
)

DATA_LIMIT_KINDS: tuple[str, ...] = tuple(key for key, _, _, _ in DATA_LIMIT_FIELDS)

DATA_LIMIT_LABELS: dict[str, str] = {
    key: label for key, label, _, _ in DATA_LIMIT_FIELDS
}

DATA_LIMIT_RANGES: dict[str, tuple[int, int | None]] = {
    key: (minimum, maximum) for key, _, minimum, maximum in DATA_LIMIT_FIELDS
}

# The fields that bound a hierarchy, and the ones that bound a count. A ceiling
# is compared with a level (1-based) in the first case and with a total in the
# second, so an administrator's 0 on "Maximum activity codes per project" means
# "no activity codes", which a level field can never say.
DATA_LIMIT_DEPTH_KINDS: frozenset[str] = frozenset(
    {
        "eps_wbs_levels",
        "obs_levels",
        "resource_levels",
        "role_levels",
        "cost_account_levels",
        "activity_code_levels",
        "resource_code_levels",
        "project_code_levels",
        "assignment_code_levels",
        "role_code_levels",
    }
)

DATA_LIMIT_COUNT_KINDS: frozenset[str] = frozenset(
    {
        "activity_codes_per_project",
        "baselines_per_project",
        "baselines_copied_with_project",
    }
)

# Which tab field governs which CUBI structure. The dialog names a structure, the
# code writes one, and the two are not always spelled the same: the WBS ceiling is
# the EPS/WBS field, because G57535-02 p. 565 puts "the enterprise project
# structure (EPS) and work breakdown structures (WBS)" in one field and CUBI has no
# separate EPS write path.
DATA_LIMIT_FOR_STRUCTURE: dict[str, str] = {
    "wbs": "eps_wbs_levels",
    "eps": "eps_wbs_levels",
    "obs": "obs_levels",
    "resource": "resource_levels",
    "role": "role_levels",
    "cost_account": "cost_account_levels",
    "activity_code": "activity_codes_per_project",
}


# Which tab field answers with which client code. The dialog names a structure, so
# the code names the structure rather than repeating the field's "_levels" suffix
# back to the caller, and every code is an opaque upper-snake segment the route
# layer's `_stable_error_code` passes through untouched.
DATA_LIMIT_DEPTH_ERROR_CODES: dict[str, str] = {
    "eps_wbs_levels": "WBS_LEVEL_LIMIT_REACHED",
    "obs_levels": "OBS_LEVEL_LIMIT_REACHED",
    "resource_levels": "RESOURCE_LEVEL_LIMIT_REACHED",
    "role_levels": "ROLE_LEVEL_LIMIT_REACHED",
    "cost_account_levels": "COST_ACCOUNT_LEVEL_LIMIT_REACHED",
    "activity_code_levels": "ACTIVITY_CODE_LEVEL_LIMIT_REACHED",
    "resource_code_levels": "RESOURCE_CODE_LEVEL_LIMIT_REACHED",
    "project_code_levels": "PROJECT_CODE_LEVEL_LIMIT_REACHED",
    "assignment_code_levels": "ASSIGNMENT_CODE_LEVEL_LIMIT_REACHED",
    "role_code_levels": "ROLE_CODE_LEVEL_LIMIT_REACHED",
}

DATA_LIMIT_COUNT_ERROR_CODES: dict[str, str] = {
    "activity_codes_per_project": "ACTIVITY_CODE_COUNT_LIMIT_REACHED",
    "baselines_per_project": "BASELINE_COUNT_LIMIT_REACHED",
    "baselines_copied_with_project": "BASELINE_COPY_COUNT_LIMIT_REACHED",
}


class P6DataLimitError(ValueError):
    """A ceiling outside the tab's range, or a write past the stored ceiling."""

    def __init__(
        self,
        code: str,
        *,
        kind: str = "",
        limit: int | None = None,
        value: object = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.kind = kind
        self.limit = limit
        self.value = value


def _limit_value(value: object, kind: str) -> int | None:
    """One field of the tab: an integer inside the range the Help states.

    The refusal carries the bound that was broken and the value that broke it, so
    the dialog can mark its own box; a stored ceiling is a number the operator has
    to read, not a form-level error.
    """

    minimum, maximum = DATA_LIMIT_RANGES[kind]
    if value is None:
        # Only an unbounded field may be left unset; every ranged field keeps the
        # widest value its documented range allows instead of a null ceiling.
        if maximum is not None:
            raise P6DataLimitError(
                "INVALID_ADMIN_DATA_LIMIT", kind=kind, limit=maximum, value=None
            )
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise P6DataLimitError(
            "INVALID_ADMIN_DATA_LIMIT", kind=kind, limit=maximum, value=value
        )
    if value < minimum:
        raise P6DataLimitError(
            "ADMIN_DATA_LIMIT_OUT_OF_RANGE", kind=kind, limit=minimum, value=value
        )
    if maximum is not None and value > maximum:
        raise P6DataLimitError(
            "ADMIN_DATA_LIMIT_OUT_OF_RANGE", kind=kind, limit=maximum, value=value
        )
    return value


@dataclass(frozen=True)
class DataLimits:
    """The Data Limits tab: the ceiling recorded for each structure and count."""

    eps_wbs_levels: int = 50
    obs_levels: int = 25
    resource_levels: int = 25
    role_levels: int = 25
    cost_account_levels: int = 25
    activity_code_levels: int = 25
    resource_code_levels: int = 25
    project_code_levels: int = 25
    assignment_code_levels: int = 25
    role_code_levels: int = 25
    activity_codes_per_project: int = 500
    # G57535-02 p. 566: "There is no limit to the number of baselines per project,
    # so you can enter any number in this field." None keeps that unlimited
    # behaviour; a stored number caps the next add.
    baselines_per_project: int | None = None
    baselines_copied_with_project: int = 50
    # Not a tab field. The actor view sets it for the platform-owner account only,
    # which the owner's 2026-12-06 instruction keeps unrestricted. It stays out of
    # as_dict()/to_json(), so a stored row never claims the ceiling is missing.
    owner_exempt: bool = False

    @classmethod
    def defaults(cls) -> "DataLimits":
        """An unset tab: every field keeps the widest value the Help allows."""

        return cls()

    @classmethod
    def merged(cls, current: "DataLimits", payload: object) -> "DataLimits":
        """Apply a payload over the stored tab, field by field.

        A payload that omits a field leaves it alone - the rule the ID Lengths tab
        and the password-policy flag already follow on this record - and a field the
        tab does not have is refused rather than dropped.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6DataLimitError("INVALID_ADMIN_DATA_LIMITS")
        values: dict[str, Any] = {
            kind: getattr(current, kind) for kind in DATA_LIMIT_KINDS
        }
        for key, raw in payload.items():
            kind = str(key)
            if kind not in DATA_LIMIT_KINDS:
                raise P6DataLimitError("UNKNOWN_ADMIN_DATA_LIMIT_FIELD", kind=kind)
            values[kind] = _limit_value(raw, kind)
        return cls(**values)

    @classmethod
    def from_payload(cls, payload: object) -> "DataLimits":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "DataLimits":
        """Read the stored blob. A blank or damaged row means an unset tab.

        Damaged values are skipped rather than raised so one bad cell cannot make the
        preferences record unreadable; every field that survives is still range-checked,
        and the write path validates the whole tab again.
        """

        if not isinstance(raw, str) or not raw.strip():
            return cls.defaults()
        try:
            parsed = json.loads(raw)
        except ValueError:
            return cls.defaults()
        if not isinstance(parsed, Mapping):
            return cls.defaults()
        values: dict[str, Any] = {
            kind: getattr(cls.defaults(), kind) for kind in DATA_LIMIT_KINDS
        }
        for key, raw_value in parsed.items():
            kind = str(key)
            if kind not in DATA_LIMIT_KINDS:
                continue
            try:
                values[kind] = _limit_value(raw_value, kind)
            except P6DataLimitError:
                continue
        return cls(**values)

    def validate(self) -> None:
        for kind in DATA_LIMIT_KINDS:
            _limit_value(getattr(self, kind), kind)

    def as_dict(self) -> dict[str, Any]:
        return {kind: getattr(self, kind) for kind in DATA_LIMIT_KINDS}

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    def maximum_for(self, kind: str) -> int | None:
        if kind not in DATA_LIMIT_KINDS:
            raise P6DataLimitError("UNKNOWN_ADMIN_DATA_LIMIT_FIELD", kind=kind)
        return getattr(self, kind)

    def check(self, kind: str, value: object) -> None:
        """Refuse a level or a total that passes the tab's ceiling for that field."""

        if self.owner_exempt:
            return
        limit = self.maximum_for(kind)
        if limit is None:
            # The one field the Help leaves unbounded.
            return
        if kind in DATA_LIMIT_DEPTH_KINDS:
            if not isinstance(value, int) or isinstance(value, bool):
                raise P6DataLimitError("INVALID_HIERARCHY_LEVEL", kind=kind)
            if value > limit:
                raise P6DataLimitError(
                    DATA_LIMIT_DEPTH_ERROR_CODES[kind],
                    kind=kind,
                    limit=limit,
                    value=value,
                )
            return
        if not isinstance(value, int) or isinstance(value, bool):
            raise P6DataLimitError("INVALID_DATA_COUNT", kind=kind)
        if value > limit:
            raise P6DataLimitError(
                DATA_LIMIT_COUNT_ERROR_CODES[kind],
                kind=kind,
                limit=limit,
                value=value,
            )

    def check_depth(self, kind: str, depth: int) -> None:
        self.check(kind, depth)

    def check_count(self, kind: str, count: int) -> None:
        self.check(kind, count)

    def replaced(self, **changes: object) -> "DataLimits":
        values: dict[str, Any] = {
            kind: getattr(self, kind) for kind in DATA_LIMIT_KINDS
        }
        for kind, raw in changes.items():
            if kind not in DATA_LIMIT_KINDS:
                raise P6DataLimitError("UNKNOWN_ADMIN_DATA_LIMIT_FIELD", kind=kind)
            values[kind] = _limit_value(raw, kind)
        return DataLimits(**values)


@dataclass(frozen=True)
class P6DataLimitPolicy:
    """Live view of the tab, so a saved ceiling applies to the next write."""

    read_limits: Callable[[str, str], DataLimits]

    def limits(
        self,
        tenant_id: str,
        project_id: str,
        *,
        actor_roles: FrozenSet[str] = frozenset(),
    ) -> DataLimits:
        value = self.read_limits(tenant_id, project_id)
        if not isinstance(value, DataLimits):
            raise P6DataLimitError("INVALID_ADMIN_DATA_LIMITS")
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


def policy_from_administration_store(store: Any) -> P6DataLimitPolicy:
    """Bind the policy to the preferences store the administration screen writes.

    ``resolve_preferences`` is the dialog's own order - the project's row, else the tenant's
    application-wide row, else the shipped defaults - so the limits a project inherits are the limits its
    Admin Preferences window shows.
    """

    return P6DataLimitPolicy(
        lambda tenant_id, project_id: resolve_preferences(
            store, tenant_id, project_id
        )[0].data_limits
    )


def for_actor(
    limits: DataLimits, actor_roles: FrozenSet[str]
) -> DataLimits:
    """The actor's view of the tab.

    The platform-owner account is not bound by a ceiling - the owner's 2026-12-06
    instruction makes it the single exception, and this reuses the predicate
    `privilege_gates.py:541,593` already short-circuits on, so one account means one
    thing across gates and limits. Every other role keeps the stored ceilings, and no
    documented P6 role changes meaning because of it.
    """

    from .application.authorization import is_platform_owner

    if limits.owner_exempt or not is_platform_owner(frozenset(actor_roles)):
        return limits
    return replace(limits, owner_exempt=True)


def limits_or_defaults(
    policy: P6DataLimitPolicy | None,
    tenant_id: str,
    project_id: str,
    *,
    actor_roles: FrozenSet[str] = frozenset(),
) -> DataLimits:
    """A surface wired without the policy follows the tab's widest ceiling."""

    if policy is None:
        return for_actor(DataLimits.defaults(), actor_roles)
    return policy.limits(tenant_id, project_id, actor_roles=actor_roles)


def chain_depth(
    parent_id: str | None, parent_of: Callable[[str], str | None]
) -> int:
    """The level the element being written would land on, counting from 1.

    A node with no parent is level 1, so a ceiling of 1 means "roots only". An
    ancestor cycle returns the depth reached instead of looping: the structure's own
    validation already refuses the cycle (RESOURCE_HIERARCHY_CYCLE,
    ROLE_HIERARCHY_CYCLE, OBS_SELF_PARENT), and a ceiling check must not become the
    place a broken tree hangs the request.
    """

    depth = 1
    cursor = parent_id
    seen: set[str] = set()
    while cursor is not None:
        if cursor in seen:
            break
        seen.add(cursor)
        cursor = parent_of(cursor)
        depth += 1
    return depth


__all__ = [
    "DATA_LIMIT_COUNT_KINDS",
    "DATA_LIMIT_DEPTH_KINDS",
    "DATA_LIMIT_FIELDS",
    "DATA_LIMIT_FOR_STRUCTURE",
    "DATA_LIMIT_KINDS",
    "DATA_LIMIT_LABELS",
    "DATA_LIMIT_RANGES",
    "DataLimits",
    "P6DataLimitError",
    "P6DataLimitPolicy",
    "chain_depth",
    "for_actor",
    "limits_or_defaults",
    "policy_from_administration_store",
]

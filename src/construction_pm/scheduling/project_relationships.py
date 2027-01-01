from __future__ import annotations

from dataclasses import is_dataclass, replace
from typing import Collection, Iterable, Mapping

from .relationships import Relationship


class ExternalProjectRelationshipError(ValueError):
    """Raised when multi-project relationship semantics are not safely resolvable."""


def resolve_project_relationships(
    relationships: Iterable[Relationship],
    *,
    activity_project_ids: Mapping[str, str],
    scheduled_project_id: str,
    ignore_other_project_relationships: bool,
) -> tuple[Relationship, ...]:
    """Resolve relationships at the P6 multi-project scheduling boundary.

    Cross-project relationships are ignored only when the P6 option is enabled.
    Missing endpoint project identity is rejected rather than guessed.
    """
    if not isinstance(activity_project_ids, Mapping):
        raise ExternalProjectRelationshipError("INVALID_ACTIVITY_PROJECT_MAP")
    if not isinstance(scheduled_project_id, str) or not scheduled_project_id.strip():
        raise ExternalProjectRelationshipError("INVALID_SCHEDULED_PROJECT_ID")
    if not isinstance(ignore_other_project_relationships, bool):
        raise ExternalProjectRelationshipError(
            "INVALID_IGNORE_OTHER_PROJECT_RELATIONSHIPS"
        )

    resolved: list[Relationship] = []
    for relationship in relationships:
        predecessor_project = activity_project_ids.get(relationship.predecessor_id)
        successor_project = activity_project_ids.get(relationship.successor_id)
        if predecessor_project is None or successor_project is None:
            raise ExternalProjectRelationshipError(
                "MISSING_PROJECT_ID_FOR_RELATIONSHIP_ENDPOINT"
            )
        is_external = predecessor_project != successor_project
        if is_external and ignore_other_project_relationships:
            continue
        if predecessor_project != scheduled_project_id and successor_project != scheduled_project_id:
            continue
        resolved.append(relationship)

    return tuple(resolved)


IGNORE_OTHER_PROJECT_RELATIONSHIPS_FIELD = "ignore_other_project_relationships"


def resolve_ignore_other_project_relationships(
    options: object,
    *,
    activity_ids: Collection[str],
    relationships: Iterable[Relationship],
) -> tuple[object, bool]:
    """Honour P6's "Ignore Other Project Relationships" at a single-snapshot boundary.

    Help G57535-02 ch.13 "Working with multiple projects", printed p. 4 of 18
    (`docs/reference/help/engineering-v26/pages.txt:27364-27366`) states that
    relationships between activities in different projects exist, and that scheduling
    works the same in single-project and multiproject mode. The option is the user's
    instruction not to let those other-project edges drive this project's dates, which
    is what a single project's calculation does anyway -- and the shipped write path
    cannot even store such an edge (`p6_relationship_api.py:96-98` answers
    ``ACTIVITY_NOT_FOUND_OR_SCOPE_MISMATCH``), while the batch boundary drops them
    itself (`resolve_project_relationships`, above).

    So the option is a routing instruction for the layer that knows project
    membership, never a CPM pass. ``schedule()`` keeps refusing it
    (`schedule.py:1019`) because the engine is handed ids and cannot tell a foreign
    activity from a broken one; this function is where that knowledge exists, and it
    hands the engine the same options with the flag cleared.

    Returns ``(options_for_the_engine, ignored)``. ``ignored`` is true only when the
    setting was on and was satisfied here. Raises
    :class:`ExternalProjectRelationshipError` rather than falling back silently when
    the snapshot does carry an edge that leaves its own activity set, because at that
    point "ignore" and "this relationship is broken" are different claims about the
    data and only the caller with two projects in hand can tell them apart.
    """
    if options is None:
        return None, False
    if not is_dataclass(options):
        raise ExternalProjectRelationshipError("INVALID_SCHEDULE_OPTIONS")
    flag = getattr(options, IGNORE_OTHER_PROJECT_RELATIONSHIPS_FIELD, None)
    if not isinstance(flag, bool):
        raise ExternalProjectRelationshipError(
            "INVALID_" + IGNORE_OTHER_PROJECT_RELATIONSHIPS_FIELD.upper()
        )
    if not flag:
        return options, False
    if not isinstance(activity_ids, Collection):
        raise ExternalProjectRelationshipError("INVALID_ACTIVITY_ID_SET")
    owned = set(activity_ids)
    outside: list[str] = []
    for relationship in relationships:
        predecessor_id = getattr(relationship, "predecessor_id", None)
        successor_id = getattr(relationship, "successor_id", None)
        if not isinstance(predecessor_id, str) or not isinstance(successor_id, str):
            raise ExternalProjectRelationshipError("INVALID_RELATIONSHIP_ENDPOINT")
        if predecessor_id not in owned or successor_id not in owned:
            outside.append(f"{predecessor_id}->{successor_id}")
    if outside:
        raise ExternalProjectRelationshipError(
            "OTHER_PROJECT_RELATIONSHIP_ENDPOINTS_OUTSIDE_SNAPSHOT:"
            + ",".join(sorted(outside))
        )
    return replace(options, **{IGNORE_OTHER_PROJECT_RELATIONSHIPS_FIELD: False}), True

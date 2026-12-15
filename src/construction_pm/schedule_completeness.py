from __future__ import annotations

"""SCH-006 — the population that every schedule count actually measured.

The acceptance text for this unit is the matrix's SCH-006 row ("compare stored
activity count to snapshot and output count") together with matrix §5, "High-volume
Activities and schedule inclusion tests", which requires comparing the source
project revision, the persisted schedule-eligible activity count, the input
snapshot activity count, the evaluator output activity count and the number of
returned facts, and forbids an arbitrary constant such as 180 or 200 from
truncating the stored dataset, the query scope, the snapshot or the exports.

Help v26 decides the *form* of that comparison, and it is explicit: a v26 report
names the population it divided by and names what it left out.  Schedule Checks,
printed page 52 of 187 (PDF page 573 of the committed corpus, footer rule):
"Milestones, WBS Summary activities, and Level of Effort activities are not
included in this analysis."  Printed page 124 of 187 (PDF page 645) excludes a
different set for a different analysis, so exclusions are per-analysis and this
module deliberately never claims one global "schedule-eligible" flag — it reports
the membership of *this* calculation.

Three of the numbers already existed in three places: the persisted count (only
derivable by listing rows), the snapshot count (inside
``schedule_check.population``) and the output count (implied by the size of the
served ``activity_count`` and recomputed again in the browser).  The fourth — how
many activities the evaluator actually produced — was never named, and an activity
that disappeared anywhere along the way simply made the answer smaller.  This
module names that number, reports every activity that left a population with the
id and the code that explains it, and refuses an unexplained shortfall instead of
returning a short list.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from .scheduling.activity import ActivityType

COMPLETENESS_CONTRACT = "cubi-schedule-completeness.v1"

# The stage an id disappeared between, read left to right: the persisted rows, the
# immutable snapshot input, the calculated output, the facts a projection returned.
STAGE_STORED_TO_SNAPSHOT = "stored_to_snapshot"
STAGE_SNAPSHOT_TO_OUTPUT = "snapshot_to_output"
STAGE_OUTPUT_TO_FACTS = "output_to_facts"
STAGE_OUTPUT_TO_REQUESTED = "output_to_requested"
STAGE_OUTSIDE_INPUT = "outside_snapshot_input"
# A projection asked for a row the calculation never produced. Distinct from
# ``outside_snapshot_input`` (the evaluator inventing an id) because the divergence is
# between two answers the same boundary served.
STAGE_FACTS_OUTSIDE_OUTPUT = "facts_outside_output"

# Reason codes. The first two come from the product's own pipeline, not from a
# guess: ``activity_type_out_of_cpm_network`` is the class
# scheduling/forward_pass.py::_NON_DRIVING_ACTIVITY_TYPES leaves out of the
# predecessor-driven network, and ``outside_requested_selection`` is a caller's
# filter, which is a narrower question rather than a lost activity.
REASON_TYPE_OUT_OF_CPM_NETWORK = "activity_type_out_of_cpm_network"
REASON_OUTSIDE_REQUESTED_SELECTION = "outside_requested_selection"
REASON_STATED_BY_INPUT = "stated_by_input"
REASON_UNEXPLAINED_SHORTFALL = "unexplained_shortfall"
REASON_ACTIVITY_OUTSIDE_INPUT = "activity_outside_snapshot_input"
REASON_ACTIVITY_OUTSIDE_OUTPUT = "activity_outside_calculated_output"

REFUSAL_UNEXPLAINED_SHORTFALL = "SCHEDULE_COMPLETENESS_UNEXPLAINED_SHORTFALL"
REFUSAL_UNEXPECTED_ACTIVITY = "SCHEDULE_COMPLETENESS_UNEXPECTED_ACTIVITY"

# Types the Shared Scheduling Core derives after the regular work is placed, so
# they are outside the predecessor-driven network that produces float and the
# critical path. They still receive calculated dates.
CPM_NETWORK_EXCLUDED_TYPES = frozenset(
    {ActivityType.LEVEL_OF_EFFORT, ActivityType.WBS_SUMMARY}
)


class ScheduleCompletenessError(ValueError):
    """Raised when a population loses activities that nothing accounts for."""


@dataclass(frozen=True)
class ExcludedActivity:
    """One activity id that is present in an earlier population and absent later."""

    activity_id: str
    stage: str
    reason_code: str
    reason_detail: str

    def to_payload(self) -> dict[str, object]:
        return {
            "activity_id": self.activity_id,
            "stage": self.stage,
            "reason_code": self.reason_code,
            "reason_detail": self.reason_detail,
        }


def _type_of(activity: object) -> ActivityType | None:
    raw = getattr(activity, "activity_type", None) or getattr(activity, "type", None)
    if isinstance(raw, ActivityType):
        return raw
    if isinstance(raw, str):
        try:
            return ActivityType.from_p6_value(raw)
        except Exception:  # pragma: no cover - an unknown type is no type evidence
            return None
    return None


def _index(activities: Mapping[str, object] | Sequence[object] | None) -> dict[str, object]:
    """Accept either an id-keyed mapping or a sequence of activity objects."""
    if activities is None:
        return {}
    if isinstance(activities, Mapping):
        return {str(key): value for key, value in activities.items()}
    indexed: dict[str, object] = {}
    for item in activities:
        activity_id = getattr(item, "id", None) or getattr(item, "activity_id", None)
        if activity_id is not None:
            indexed[str(activity_id)] = item
    return indexed


def _ids(values: Iterable[str] | None) -> set[str] | None:
    if values is None:
        return None
    return {str(value) for value in values}


def _reason_for(
    activity_id: str,
    *,
    stage: str,
    snapshot_side: Mapping[str, object],
    stated_exclusions: Mapping[str, str],
) -> ExcludedActivity:
    """Attribute one lost id, preferring the pipeline's own evidence over a label."""
    stated = stated_exclusions.get(activity_id)
    if stated is not None:
        return ExcludedActivity(activity_id, stage, REASON_STATED_BY_INPUT, str(stated))
    activity = snapshot_side.get(activity_id)
    activity_type = _type_of(activity) if activity is not None else None
    if activity_type is not None and activity_type in CPM_NETWORK_EXCLUDED_TYPES:
        return ExcludedActivity(
            activity_id,
            stage,
            REASON_TYPE_OUT_OF_CPM_NETWORK,
            f"activity_type={activity_type.value}: outside the predecessor-driven network",
        )
    return ExcludedActivity(
        activity_id,
        stage,
        REASON_UNEXPLAINED_SHORTFALL,
        "present in the input population and absent from the calculated output",
    )


def build_completeness_document(
    *,
    snapshot_ids: Iterable[str],
    output_ids: Iterable[str],
    stored_ids: Iterable[str] | None = None,
    stored_count: int | None = None,
    stored_count_source: str | None = None,
    facts_ids: Iterable[str] | None = None,
    requested_ids: Iterable[str] | None = None,
    activities: Mapping[str, object] | Sequence[object] | None = None,
    stated_exclusions: Mapping[str, str] | None = None,
    identity: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Compare the schedule populations and account for every activity that left one.

    ``snapshot_ids`` is the input the calculation was handed, ``output_ids`` is the
    evaluator's own output (the fourth number), and ``facts_ids`` is what a
    projection returned to a caller. ``requested_ids`` is a caller-selected subset:
    a FILTER answer is a narrower question, so it is reported apart from the
    completeness chain and never turns a correct calculation into a failure.

    A count is only trustworthy with the population it named, so the payload keeps
    the ids of everything excluded together with the code that explains it, and
    ``require_explained`` refuses any id nothing accounts for.
    """
    snapshot = _ids(snapshot_ids) or set()
    output = _ids(output_ids) or set()
    stored = _ids(stored_ids)
    facts = _ids(facts_ids)
    requested = _ids(requested_ids)
    activity_index = _index(activities)
    stated = {str(key): value for key, value in (stated_exclusions or {}).items()}
    excluded: list[ExcludedActivity] = []

    if stored is not None:
        for activity_id in sorted(stored - snapshot):
            excluded.append(
                _reason_for(
                    activity_id,
                    stage=STAGE_STORED_TO_SNAPSHOT,
                    snapshot_side=activity_index,
                    stated_exclusions=stated,
                )
            )

    for activity_id in sorted(snapshot - output):
        excluded.append(
            _reason_for(
                activity_id,
                stage=STAGE_SNAPSHOT_TO_OUTPUT,
                snapshot_side=activity_index,
                stated_exclusions=stated,
            )
        )

    if facts is not None:
        for activity_id in sorted(output - facts):
            excluded.append(
                _reason_for(
                    activity_id,
                    stage=STAGE_OUTPUT_TO_FACTS,
                    snapshot_side=activity_index,
                    stated_exclusions=stated,
                )
            )

    if requested is not None:
        for activity_id in sorted(output - requested):
            excluded.append(
                ExcludedActivity(
                    activity_id,
                    STAGE_OUTPUT_TO_REQUESTED,
                    REASON_OUTSIDE_REQUESTED_SELECTION,
                    "the request named a smaller selection than the calculation produced",
                )
            )

    unexpected = sorted(output - snapshot)
    for activity_id in unexpected:
        excluded.append(
            ExcludedActivity(
                activity_id,
                STAGE_OUTSIDE_INPUT,
                REASON_ACTIVITY_OUTSIDE_INPUT,
                "the calculated output names an activity the input snapshot did not carry",
            )
        )

    unexplained = sorted(
        {
            item.activity_id
            for item in excluded
            if item.reason_code == REASON_UNEXPLAINED_SHORTFALL
        }
    )

    # A stored count without its ids can still show a shortfall; naming the size of
    # the hole is better than letting the comparison go quiet about it.
    unnamed_stored_shortfall = 0
    if stored is None and stored_count is not None and stored_count > len(snapshot):
        unnamed_stored_shortfall = stored_count - len(snapshot)

    network_excluded = sorted(
        str(activity_id)
        for activity_id, activity in activity_index.items()
        if _type_of(activity) in CPM_NETWORK_EXCLUDED_TYPES
    )

    counts: dict[str, int | None] = {
        "stored": len(stored) if stored is not None else stored_count,
        "snapshot": len(snapshot),
        "output": len(output),
        "returned_facts": len(facts) if facts is not None else len(output),
        "requested": len(requested) if requested is not None else None,
        "cpm_network": len(snapshot) - len(network_excluded),
        "cpm_network_excluded": len(network_excluded),
    }
    equality = {
        "stored_equals_snapshot": (
            None if counts["stored"] is None else counts["stored"] == len(snapshot)
        ),
        "snapshot_equals_output": snapshot == output,
        "output_equals_facts": True if facts is None else facts == output,
    }
    anonymous_shortfall = unnamed_stored_shortfall > 0

    document: dict[str, object] = {
        "contract": COMPLETENESS_CONTRACT,
        "counts": counts,
        "equality": equality,
        # Every population that left activities, with the code that names why.
        "excluded": [item.to_payload() for item in excluded],
        "unexplained_activity_ids": unexplained,
        "unnamed_stored_shortfall": unnamed_stored_shortfall,
        "cpm_network_excluded_activity_ids": network_excluded,
        "activity_count": len(output),
        # ``activity_count`` repeats the fourth number under the name the served
        # envelopes already use, so a witness can compare the two without a
        # translation step of its own.
        "consistent": not unexplained and not unexpected and not anonymous_shortfall,
        # A stored side built from ids says where it came from even when the caller
        # did not name one; an unmeasured stored side always says so explicitly.
        "stored_count_source": (
            stored_count_source or "stored_activity_ids"
            if counts["stored"] is not None
            else "not_supplied"
        ),
        "identity": dict(identity or {}),
    }
    document["digest"] = _digest(document)
    return document


def _digest(document: Mapping[str, object]) -> str:
    """Canonical hash of the numbers and the exclusions, so a witness can cite one value."""
    canonical = json.dumps(
        {
            "contract": document["contract"],
            "counts": document["counts"],
            "equality": document["equality"],
            "excluded": document["excluded"],
            "unexplained_activity_ids": document["unexplained_activity_ids"],
            "unnamed_stored_shortfall": document["unnamed_stored_shortfall"],
            "cpm_network_excluded_activity_ids": document[
                "cpm_network_excluded_activity_ids"
            ],
            "activity_count": document["activity_count"],
            "consistent": document["consistent"],
            "stored_count_source": document["stored_count_source"],
            # Which population the returned-facts number was taken from, so a document
            # that only differs in how it measured that side still differs in digest.
            "returned_facts_measured": document.get("returned_facts_measured", False),
            "returned_facts_scope": document.get("returned_facts_scope"),
            "identity": document["identity"],
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def attach_stored_count(
    document: Mapping[str, object],
    *,
    stored_count: int | None,
    stored_count_source: str,
) -> dict[str, object]:
    """Fold the persisted population size into an already-built document.

    The evaluator reads no mutable repository while calculating, so the stored half
    of the chain can only be supplied by the layer that has the repository. A count
    without ids can show that a difference exists and how big it is, and nothing
    more: ``stored_count_source`` records that it came from ``COUNT`` rather than
    from a list, and the difference is reported as ``unnamed_stored_shortfall``
    instead of being attributed to activities nobody has named.

    The document's ``digest`` is recomputed, because the numbers changed. A document
    that already names its stored activities keeps that stronger evidence: a count
    never overwrites a set of ids.
    """
    merged = dict(document)
    counts = dict(merged.get("counts") or {})
    snapshot = int(counts.get("snapshot") or 0)
    equality = dict(merged.get("equality") or {})
    if counts.get("stored") is not None:
        # The stored side is already measured — by ids or by an earlier count — and a
        # second number for the same question would make the document self-contradict.
        return merged
    unnamed = (
        0
        if stored_count is None or stored_count <= snapshot
        else stored_count - snapshot
    )
    counts["stored"] = stored_count
    equality["stored_equals_snapshot"] = (
        None if stored_count is None else stored_count == snapshot
    )
    merged["counts"] = counts
    merged["equality"] = equality
    merged["unnamed_stored_shortfall"] = unnamed
    merged["stored_count_source"] = stored_count_source
    merged["consistent"] = not (
        (merged.get("unexplained_activity_ids") or ())
        or any(
            item.get("stage") == STAGE_OUTSIDE_INPUT
            for item in merged.get("excluded") or ()
        )
        or unnamed
    )
    merged["digest"] = _digest(merged)
    return merged


def attach_returned_facts(
    document: Mapping[str, object],
    *,
    output_ids: Iterable[str],
    facts_ids: Iterable[str],
    selection: bool = False,
) -> dict[str, object]:
    """Measure the returned-facts side against the ids a projection actually served.

    The evaluator can only speak for the calculation, so ``returned_facts`` in a
    freshly built document repeats the output count. This is what turns that into a
    measurement: the caller hands back the ids it projected, and a row the calculation
    produced but the answer dropped becomes an ``output_to_facts`` entry the read then
    refuses.

    ``selection`` is the FILTER case. An answer that names fewer activities because the
    request asked for a subset is a narrower question, so the count is recorded and
    reported as measured against a selection without turning a correct answer into a
    shortfall — the selection itself is already carried by ``requested``.
    """
    merged = dict(document)
    counts = dict(merged.get("counts") or {})
    equality = dict(merged.get("equality") or {})
    produced = {str(value) for value in output_ids or ()}
    returned = {str(value) for value in facts_ids or ()}
    counts["returned_facts"] = len(returned)
    merged["returned_facts_measured"] = True
    merged["returned_facts_scope"] = "requested_selection" if selection else "calculated_output"
    if selection:
        merged["counts"] = counts
        merged["digest"] = _digest(merged)
        return merged

    equality["output_equals_facts"] = produced == returned
    merged["counts"] = counts
    merged["equality"] = equality
    already = {
        (str(item.get("activity_id")), str(item.get("stage")))
        for item in merged.get("excluded") or ()
    }
    unexplained = {str(item) for item in merged.get("unexplained_activity_ids") or ()}
    excluded = [dict(item) for item in merged.get("excluded") or ()]
    for activity_id in sorted(produced - returned):
        if (activity_id, STAGE_OUTPUT_TO_FACTS) in already:
            continue
        excluded.append(
            ExcludedActivity(
                activity_id,
                STAGE_OUTPUT_TO_FACTS,
                REASON_UNEXPLAINED_SHORTFALL,
                "the projected answer returned fewer activities than the calculation produced",
            ).to_payload()
        )
        unexplained.add(activity_id)
    for activity_id in sorted(returned - produced):
        if (activity_id, STAGE_FACTS_OUTSIDE_OUTPUT) in already:
            continue
        excluded.append(
            ExcludedActivity(
                activity_id,
                STAGE_FACTS_OUTSIDE_OUTPUT,
                REASON_ACTIVITY_OUTSIDE_OUTPUT,
                "the projected answer names an activity the calculation did not produce",
            ).to_payload()
        )
    merged["excluded"] = excluded
    merged["unexplained_activity_ids"] = sorted(unexplained)
    merged["consistent"] = not (
        merged["unexplained_activity_ids"]
        or any(
            str(item.get("stage"))
            in {STAGE_OUTSIDE_INPUT, STAGE_FACTS_OUTSIDE_OUTPUT}
            for item in excluded
        )
        or merged.get("unnamed_stored_shortfall")
    )
    merged["digest"] = _digest(merged)
    return merged


def require_explained(document: Mapping[str, object], *, include_stored: bool = True) -> None:
    """Refuse a calculation whose populations do not line up.

    Silence is the failure mode this guards: a dropped activity otherwise leaves a
    smaller but perfectly well-formed answer, which is exactly what SCH-006 exists
    to make impossible.

    ``include_stored`` turns the persisted table off. A snapshot is immutable and the
    Activity Master is not, so rows added after capture are a difference to publish with
    the answer; what the calculation or the projection lost from its own population is
    not.
    """
    unexplained = document.get("unexplained_activity_ids") or ()
    if unexplained:
        raise ScheduleCompletenessError(
            f"{REFUSAL_UNEXPLAINED_SHORTFALL}:{len(unexplained)}:"
            + ",".join(sorted(str(item) for item in unexplained)[:20])
        )
    outside_input = [
        str(item["activity_id"])
        for item in document.get("excluded") or ()
        if item.get("stage") == STAGE_OUTSIDE_INPUT
    ]
    if outside_input:
        raise ScheduleCompletenessError(
            f"{REFUSAL_UNEXPECTED_ACTIVITY}:{len(outside_input)}:"
            + ",".join(sorted(outside_input)[:20])
        )
    outside_output = [
        str(item["activity_id"])
        for item in document.get("excluded") or ()
        if item.get("stage") == STAGE_FACTS_OUTSIDE_OUTPUT
    ]
    if outside_output:
        raise ScheduleCompletenessError(
            f"{REFUSAL_UNEXPECTED_ACTIVITY}:returned:{len(outside_output)}:"
            + ",".join(sorted(outside_output)[:20])
        )
    if include_stored and document.get("unnamed_stored_shortfall"):
        raise ScheduleCompletenessError(
            f"{REFUSAL_UNEXPLAINED_SHORTFALL}:unnamed:{document['unnamed_stored_shortfall']}"
        )


def completeness_from_evaluation(
    *,
    source_activities: Mapping[str, object] | Sequence[object],
    output_ids: Iterable[str],
    identity: Mapping[str, object] | None = None,
    stored_ids: Iterable[str] | None = None,
    stored_count: int | None = None,
    stored_count_source: str | None = None,
) -> dict[str, object]:
    """The evaluator's own half of the chain: snapshot input against calculated output.

    The persisted side is supplied only when the caller has it, because the
    evaluator reads no mutable repository while calculating; the numbers it can
    prove on its own are the snapshot it was handed and the output it produced.
    """
    indexed = _index(source_activities)
    return build_completeness_document(
        snapshot_ids=indexed.keys(),
        output_ids=output_ids,
        stored_ids=stored_ids,
        stored_count=stored_count,
        stored_count_source=stored_count_source,
        activities=indexed,
        identity=identity,
    )


__all__ = [
    "COMPLETENESS_CONTRACT",
    "CPM_NETWORK_EXCLUDED_TYPES",
    "ExcludedActivity",
    "REASON_ACTIVITY_OUTSIDE_INPUT",
    "REASON_ACTIVITY_OUTSIDE_OUTPUT",
    "REASON_OUTSIDE_REQUESTED_SELECTION",
    "REASON_STATED_BY_INPUT",
    "REASON_TYPE_OUT_OF_CPM_NETWORK",
    "REASON_UNEXPLAINED_SHORTFALL",
    "REFUSAL_UNEXPECTED_ACTIVITY",
    "REFUSAL_UNEXPLAINED_SHORTFALL",
    "STAGE_OUTPUT_TO_FACTS",
    "STAGE_OUTPUT_TO_REQUESTED",
    "STAGE_OUTSIDE_INPUT",
    "STAGE_FACTS_OUTSIDE_OUTPUT",
    "STAGE_SNAPSHOT_TO_OUTPUT",
    "STAGE_STORED_TO_SNAPSHOT",
    "ScheduleCompletenessError",
    "build_completeness_document",
    "attach_returned_facts",
    "attach_stored_count",
    "completeness_from_evaluation",
    "require_explained",
]

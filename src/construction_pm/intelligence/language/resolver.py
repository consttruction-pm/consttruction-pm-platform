"""One natural-language request in, one registered CUBI command out — or a question.

The live action registry is the only source of what can be executed: the caller hands
in the ``AIActionToolDefinition`` mapping it already has, the ``action`` of each entry
decides whether the verb of the request can be answered by it, and its
``input_schema`` decides which values are needed. A verb the registry does not carry
therefore has no candidate at all, and a tool that is not registered can never be
offered, however well its name is spelled in this module.

Nothing is invented. A slot the request did not supply stays absent and produces a
typed clarification, ``project_id`` comes from the authenticated session and never
from the text, and the tool's own ``validate_payload`` has the last word on the
result. Engineering numbers reach the payload only as values the user wrote; the
calculations themselves stay in CUBI's deterministic services behind the tool.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final, Mapping, Sequence

from ..concepts import lookup_term
from ..contracts import IntelligenceError, fold_term
from .detect import detect_language
from .entities import (
    Entity,
    change_items,
    delay_requested,
    duration_dimension,
    extract_entities,
)
from .lexicon import (
    REGISTRY_ACTIONS,
    TOOL_SUBJECTS,
    action_scores,
    clarify,
    concept_hits,
    term_matches,
    tool_signature,
)
from .text import reading_forms

STATUSES: Final[tuple[str, ...]] = ("resolved", "clarification")
AMBIGUITY_MARGIN: Final[int] = 2

# Enum spellings CUBI's own schemas use for the unit of a duration. A request that
# writes a unit the schema does not offer stays unfilled: guessing a working-hour
# duration for a week of work would change the schedule, not describe it.
_UNIT_ENUM_SPELLINGS: Final[Mapping[str, tuple[str, ...]]] = {
    "day": ("working-day", "day", "d"),
    "hour": ("working-hour", "hour", "h"),
    "week": ("working-week", "week", "w"),
    "month": ("working-month", "month", "mo"),
}

_ID_SUFFIX = "_id"
_IDS_SUFFIX = "_ids"
_DATE_NAMES: Final[frozenset[str]] = frozenset(
    {"date", "as_of", "as_of_date", "data_date", "from", "to", "start", "finish", "start_date", "end_date"}
)
_TEXT_NAMES: Final[frozenset[str]] = frozenset(
    {"name", "title", "label", "summary", "note", "notes", "comment", "description", "reason", "text", "message"}
)
_NUMBER_NAMES: Final[frozenset[str]] = frozenset(
    {"duration", "quantity", "amount", "value", "hours", "days", "percent", "percentage", "target", "lag", "float_days"}
)
_BOOLEAN_NAMES: Final[frozenset[str]] = frozenset(
    {"confirm_dependencies", "confirmed", "include_children", "recursive", "dry_run", "force", "overwrite", "reset"}
)
_CODE_NAMES: Final[frozenset[str]] = frozenset(
    {"type", "relation_type", "relationship_type", "constraint_type", "status", "status_code", "activity_type"}
)
_DATE_PAIRS: Final[tuple[tuple[str, str], ...]] = (
    ("start_date", "end_date"),
    ("from_date", "to_date"),
    ("start", "finish"),
    ("from", "to"),
)


@dataclass(frozen=True)
class ResolvedCommand:
    """A command the registry accepts and a payload its validator approved."""

    command_name: str
    payload: Mapping[str, object]
    language: str
    score: int
    basis: tuple[str, ...] = ()

    def command_text(self) -> str:
        """The structured form the deterministic parser already understands."""

        body = json.dumps(
            dict(self.payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        return f"/{self.command_name} {body}"

    def as_dict(self) -> dict[str, object]:
        return {
            "command_name": self.command_name,
            "payload": dict(self.payload),
            "language": self.language,
            "score": self.score,
            "basis": list(self.basis),
            "command": self.command_text(),
        }


@dataclass(frozen=True)
class Resolution:
    """Either a resolved command, or the reason there is not one yet."""

    status: str
    language: str
    command: ResolvedCommand | None = None
    code: str | None = None
    message: str | None = None
    options: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()

    @property
    def reply(self) -> str:
        if self.message:
            return self.message
        assert self.command is not None  # resolved turns always carry a message
        return self.command.command_text()

    def as_dict(self) -> dict[str, object]:
        return {
            "status": self.status,
            "language": self.language,
            "command": self.command.as_dict() if self.command else None,
            "code": self.code,
            "message": self.message,
            "options": list(self.options),
            "missing": list(self.missing),
        }


@dataclass(frozen=True)
class _Request:
    """Everything the language engine learned about one request."""

    text: str
    language: str
    forms: tuple[str, ...]
    verbs: Mapping[str, int]
    concepts: tuple[str, ...]
    entities: tuple[Entity, ...]
    top_verbs: frozenset[str]
    lead_verbs: frozenset[str]
    allowed_actions: frozenset[str]


def _concept_of_stem(stem: str) -> str | None:
    """The concept an English slot name names, so a value can be attributed to it."""

    key = fold_term(stem.replace("_", " "))
    entries = term_matches(key) or lookup_term(key)
    for concept_id, language, exact in sorted(
        entries, key=lambda item: (not item[2], item[1] != "en", item[0])
    ):
        if exact or language == "en":
            return concept_id
    return entries[0][0] if entries else None


def _concept_map(forms: Sequence[str]) -> dict[str, str]:
    """Folded request word -> concept, so an entity knows what it was next to."""

    mapping: dict[str, str] = {}
    for form in forms:
        folded = fold_term(form)
        for entry in term_matches(folded):
            mapping.setdefault(folded, entry[0])
    return mapping


def _slot_kind(name: str, spec: Mapping[str, object]) -> str:
    declared = str(spec.get("type") or "")
    if declared == "array" or name.endswith(_IDS_SUFFIX) or name.endswith("ids"):
        return "ids"
    if name.endswith(_ID_SUFFIX):
        return "project" if name == "project_id" else "id"
    if name.endswith("_unit") or name == "unit":
        return "unit"
    if name.endswith("_value") or name in _NUMBER_NAMES:
        return "number"
    if declared == "boolean" or name.startswith("is_") or name in _BOOLEAN_NAMES:
        return "boolean"
    if name in _TEXT_NAMES or name.endswith("_name") or name.endswith("_text"):
        return "text"
    if name.endswith("_date") or name in _DATE_NAMES or declared == "date":
        return "date"
    if name in _CODE_NAMES or name.endswith("_type") or name.endswith("_code"):
        return "code"
    if isinstance(spec.get("enum"), (list, tuple)):
        return "enum"
    return "other"


def _understood_request(text: str, *, language: str | None, today: date | None) -> _Request:
    profile = detect_language(text, default=language or "en")
    request_language = profile.language
    forms = reading_forms(text)
    verbs = action_scores(forms, language=request_language)
    hits = concept_hits(forms, language=request_language)
    if verbs:
        strongest = max(verbs.values())
        lead_verbs = frozenset(verb for verb, weight in verbs.items() if weight == strongest)
        top_verbs = frozenset(verb for verb, weight in verbs.items() if weight >= strongest - 1)
        allowed = frozenset().union(*(REGISTRY_ACTIONS.get(verb, frozenset()) for verb in top_verbs))
    else:
        # A request that names a thing and no verb ("critical path", «مسار حرج») asks
        # to see it. Only a command that reads, or plans without writing, answers that.
        lead_verbs = frozenset()
        top_verbs = frozenset()
        allowed = frozenset({"read", "write"})
    # Three reliability tiers, not two. A written word whose inflectional peel lands
    # on an indexed head word (Turkish ``giderlerini`` -> «gider») names its concept as
    # surely as the published spelling, and deleting it because another word matched
    # exactly is what made agglutinative sentences lose their noun — the gap mission
    # 84216 U1 measured here. Compound halves and fuzzy corrections are not peeled, so
    # they stay a guess that yields to the exact tier, exactly as before this rule.
    concepts = tuple(hit.concept_id for hit in hits if hit.exact or hit.peeled) or tuple(
        hit.concept_id for hit in hits
    )
    if delay_requested(text, request_language) and "schedule_delay" not in concepts:
        # Several languages state a delay only with the verb («Verschiebe A-100»,
        # «retrasa A-100»), and the request still says what it is about.
        concepts = concepts + ("schedule_delay",)
    return _Request(
        text=text,
        language=request_language,
        forms=forms,
        verbs=verbs,
        concepts=concepts,
        entities=extract_entities(
            text, language=request_language, concepts=_concept_map(forms), today=today
        ),
        top_verbs=top_verbs,
        lead_verbs=lead_verbs,
        allowed_actions=allowed,
    )


_SUBJECT_CACHE: dict[str, frozenset[str]] = {}


def _subject_concepts(tool_name: str) -> frozenset[str]:
    """The concepts a registered name itself states, e.g. ``schedule.critical_path``.

    ``TOOL_SUBJECTS`` is unioned in first, for the one mounted id whose name states a concept five
    tools share instead of its own noun: see the table for the measured tie it settles.
    """

    cached = _SUBJECT_CACHE.get(tool_name)
    if cached is not None:
        return cached
    pieces: list[str] = []
    for segment in tool_name.replace("/", ".").split("."):
        if segment:
            pieces.extend((segment, segment.replace("_", " ")))
    concepts: set[str] = set(TOOL_SUBJECTS.get(tool_name, ()))
    for piece in pieces:
        for entry in term_matches(piece) or lookup_term(piece):
            concepts.add(entry[0])
    frozen = frozenset(concepts)
    _SUBJECT_CACHE[tool_name] = frozen
    return frozen


def _score(request: _Request, signature: object) -> tuple[int, tuple[str, ...]]:
    """How well one registered tool answers the request, and why."""

    basis: list[str] = []
    score = 0
    verb_weight = 0
    for verb in sorted(request.verbs):
        if verb in signature.verbs and request.verbs[verb] > verb_weight:
            verb_weight = request.verbs[verb]
            basis.append(f"verb:{verb}")
    if verb_weight:
        score += verb_weight * 3
    if request.lead_verbs & set(signature.verbs):
        # A tool that answers the verb the user led with beats one that only lists
        # the same subject: "read the leveling report" is a read, not a level.
        score += 6
        basis.append("lead-verb")
    subject = _subject_concepts(str(signature.tool_name))
    for hit in sorted(request.concepts):
        if hit not in signature.concepts:
            continue
        score += 4
        basis.append(f"concept:{hit}")
        if hit in subject:
            # The command is literally about this thing: it answers a request that
            # names the thing, where a sibling tool only mentions it in passing.
            score += 6
            basis.append(f"subject:{hit}")
    matched_tokens = 0
    for form in request.forms:
        if len(form) > 3 and form in signature.tokens:
            matched_tokens += 1
            basis.append(f"token:{form}")
    score += min(matched_tokens, 3)
    return score, tuple(basis)


def _candidates(
    request: _Request,
    tools: Mapping[str, object],
    *,
    allow_mutations: bool,
) -> list[tuple[int, str, object, object]]:
    """Registered tools whose registry action can answer the verb of the request."""

    ranked: list[tuple[int, str, object, object]] = []
    for tool_name, definition in tools.items():
        if not allow_mutations and bool(getattr(definition, "requires_human_approval", True)):
            continue
        action = str(getattr(definition, "action", "") or "").strip().lower()
        if action not in request.allowed_actions:
            continue
        signature = tool_signature(definition)
        score, basis = _score(request, signature)
        if score <= 0:
            continue
        if not request.top_verbs and not (signature.concepts & set(request.concepts)):
            # A verbless request only reaches a tool that is about the named thing.
            continue
        if request.top_verbs and not (signature.verbs & set(request.top_verbs)):
            continue
        ranked.append((score, str(tool_name), definition, basis))
    ranked.sort(key=lambda item: (-item[0], item[1]))
    return ranked


def _entities_of(request: _Request, kinds: Sequence[str]) -> tuple[Entity, ...]:
    return tuple(entity for entity in request.entities if entity.kind in kinds)


def _pick_by_concept(
    entities: Sequence[Entity], wanted: str | None, used: set[int]
) -> Entity | None:
    """The one value of this kind that belongs to the slot, or ``None``.

    Only a concept the request actually states can decide here. Choosing a
    leftover value because it happens to be the only one would put the same
    record reference into two different fields.
    """

    fresh = [entity for entity in entities if id(entity) not in used]
    if wanted:
        for entity in fresh:
            if entity.concept == wanted:
                return entity
    return None


def _id_prefix(value: object) -> str:
    """The letters a record reference starts with: ``WBS-1`` names a WBS node."""

    letters: list[str] = []
    for character in str(value):
        if not character.isalpha():
            break
        letters.append(character)
    return fold_term("".join(letters))


def _names_reference(entity: Entity, stem: str) -> bool:
    prefix = _id_prefix(entity.value)
    if len(prefix) < 3:
        return False
    return stem == prefix or stem.startswith(prefix)


def _enum_option(options: Sequence[object], request: _Request) -> object | None:
    """The enum value the request wrote, matched without inventing a new spelling."""

    spellings = {str(option): fold_term(str(option)) for option in options}
    written = " " + fold_term(request.text) + " "
    for form in request.forms:
        folded = fold_term(form)
        if len(folded) < 2:
            continue
        for option, spelling in sorted(spellings.items()):
            words = spelling.split()
            if folded == spelling:
                return option
            # A phrase is only met by the phrase. "list the activities in the activity
            # table" contains the word "in", and letting one incidental preposition claim
            # the status "in progress" turns a request for the whole table into a
            # filtered one; "which activities are in progress" still says the phrase and
            # still filters.
            if len(words) > 1:
                if " " + spelling + " " in written:
                    return option
                continue
            if folded in words or spelling in folded.split():
                return option
    # An enum value written with a separator - ``duration_value``, ``workspace_layout`` - is a
    # phrase for matching purposes, and a request word claims it in two distinct ways. A word the
    # value is spelled with decides first; a shared prefix only decides when no other value starts
    # the same way. Without that order "show the workspace" bound ``workspace_layout`` - the
    # alphabetically first of the three values that start with the word the request did write -
    # and answered the column question instead of the page the tool shows by default, while
    # "sorted by duration" lost ``duration_value`` to ``remaining_duration``, which contains the
    # same word but spells it differently.
    def claimed_by(folded: str, *, by_word: bool) -> list[object]:
        hits: list[object] = []
        for option, spelling in sorted(spellings.items()):
            words = spelling.replace("_", " ").split()
            if by_word:
                if folded in words:
                    hits.append(option)
            elif spelling.startswith(folded) or folded.startswith(spelling):
                hits.append(option)
        return hits

    for form in request.forms:
        folded = fold_term(form)
        # Four letters, in both passes. The word pass would otherwise read the preposition of
        # "list the activities in the activity table" as the word of the status value
        # "in progress" and filter a request for the whole table.
        if len(folded) < 4:
            continue
        claimed = claimed_by(folded, by_word=True)
        if len(claimed) == 1:
            return claimed[0]
    for form in request.forms:
        folded = fold_term(form)
        if len(folded) < 4:
            continue
        claimed = claimed_by(folded, by_word=False)
        if len(claimed) == 1:
            return claimed[0]
    return None


def _number_from(entity: Entity | None, spec: Mapping[str, object]) -> object | None:
    if entity is None:
        return None
    declared = str(spec.get("type") or "")
    if declared not in {"", "number", "integer"}:
        return None
    amount = entity.value if isinstance(entity.value, Decimal) else None
    if amount is None:
        try:
            amount = Decimal(str(entity.value))
        except Exception:
            return None
    if spec.get("type") == "integer":
        if amount != amount.to_integral_value():
            return None
        return int(amount)
    return float(amount)


def _slot_stem(name: str) -> str:
    """The field's own word: ``wbs_id`` is about a ``wbs``."""

    for suffix in (_IDS_SUFFIX, _ID_SUFFIX):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _slot_value(
    request: _Request,
    name: str,
    spec: Mapping[str, object],
    *,
    session_project: str | None,
    used: set[int],
    unit_certain: bool = True,
) -> tuple[bool, object]:
    """``(supplied, value)`` for one schema slot — never a guess."""

    kind = _slot_kind(name, spec)
    stem = _slot_stem(name)
    wanted = _concept_of_stem(stem)

    if kind == "project":
        return (True, session_project) if session_project else (False, None)

    if kind == "ids":
        items = spec.get("items")
        if isinstance(items, Mapping) and isinstance(items.get("properties"), Mapping):
            # A what-if command wants structured rows, and only the request can say
            # which activity each duration belongs to.
            rows = list(change_items(request.entities, text=request.text, language=request.language))
            if rows:
                for entity in request.entities:
                    if entity.kind in {"id", "quantity"}:
                        used.add(id(entity))
            return (bool(rows), rows or None)
        if isinstance(items, Mapping) and str(items.get("type") or "") not in {"", "string"}:
            return False, None
        picked = [
            entity
            for entity in _entities_of(request, ("id",))
            if id(entity) not in used
            and (entity.concept == wanted or _names_reference(entity, stem))
        ]
        used.update(id(entity) for entity in picked)
        return (bool(picked), [str(entity.value) for entity in picked] if picked else None)

    if kind == "id":
        chosen = next(
            (
                entity
                for entity in _entities_of(request, ("id",))
                if id(entity) not in used
                and (entity.concept == wanted or _names_reference(entity, stem))
            ),
            None,
        )
        if chosen is None:
            return False, None
        used.add(id(chosen))
        return True, str(chosen.value)

    if kind == "date":
        candidates = [
            entity for entity in _entities_of(request, ("date", "relative")) if id(entity) not in used
        ]
        chosen = _pick_by_concept(candidates, wanted, used) or (candidates[0] if candidates else None)
        if chosen is None:
            return False, None
        used.add(id(chosen))
        return True, str(chosen.value)

    if kind == "boolean":
        found = [entity for entity in _entities_of(request, ("boolean",)) if id(entity) not in used]
        if not found:
            return False, None
        used.add(id(found[0]))
        return True, bool(found[0].value)

    if kind == "text":
        found = [
            entity for entity in _entities_of(request, ("text", "name")) if id(entity) not in used
        ]
        chosen = _pick_by_concept(found, wanted, used) or (found[0] if found else None)
        if chosen is None:
            return False, None
        used.add(id(chosen))
        return True, str(chosen.value)

    if kind == "code":
        if isinstance(spec.get("enum"), (list, tuple)):
            option = _enum_option(spec["enum"], request)  # type: ignore[index]
            if option is not None:
                return True, option
        found = [entity for entity in _entities_of(request, ("code",)) if id(entity) not in used]
        if not found:
            return False, None
        used.add(id(found[0]))
        return True, str(found[0].value)

    if kind == "unit":
        quantities = _entities_of(request, ("quantity",))
        for entity in quantities:
            spoken = str(entity.unit or "")
            # The unit registry already answers in CUBI's own spelling ("working-day"),
            # which is the schema's enum value itself; a table keyed only on canonical
            # units would discard the reading that is already exact.
            for spelling in (spoken, *_UNIT_ENUM_SPELLINGS.get(spoken, ())):
                if isinstance(spec.get("enum"), (list, tuple)) and spelling in [
                    str(option) for option in spec["enum"]  # type: ignore[index]
                ]:
                    return True, spelling
        option = _enum_option(spec.get("enum") or (), request)  # type: ignore[arg-type]
        return (option is not None, option)

    if kind in ("number", "other", "enum"):
        if isinstance(spec.get("enum"), (list, tuple)) and spec.get("type") == "string":
            option = _enum_option(spec["enum"], request)  # type: ignore[index]
            if option is not None:
                return True, option
        quantities = _entities_of(request, ("quantity",))
        numbers = _entities_of(request, ("number",))
        pool: list[Entity] = [entity for entity in quantities + numbers if id(entity) not in used]
        if kind == "number":
            duration_slot = name.startswith("duration") or name in {"duration", "days", "hours"}
            relevant = [
                entity
                for entity in pool
                if entity.unit
                and (
                    (duration_slot and duration_dimension(entity.unit) in {"duration", "days", "hours"})
                    or (wanted and entity.concept == wanted)
                )
            ]
            pool = relevant or [entity for entity in quantities + numbers if id(entity) not in used]
        chosen = _pick_by_concept(pool, wanted, used) or (pool[0] if pool else None)
        value = _number_from(chosen, spec) if chosen else None
        if value is None:
            return False, None
        if not unit_certain:
            # A magnitude whose unit the command cannot carry is not a value:
            # sending ``2`` for "two weeks" would be read as two working days.
            return False, None
        used.add(id(chosen))
        return True, value

    return False, None


def _unit_sibling(name: str, unit_names: set[str]) -> str | None:
    """The unit slot that gives a magnitude its meaning, when the schema has one."""

    if name in unit_names:
        return None
    if not (name.endswith("_value") or name in {"duration", "lag", "quantity", "amount"}):
        return None
    prefix = name[: -len("_value")] if name.endswith("_value") else name
    return next(
        (candidate for candidate in sorted(unit_names) if candidate.startswith(prefix)), None
    )


def _payload_for(
    request: _Request,
    definition: object,
    *,
    session_project: str | None,
) -> tuple[dict[str, object], tuple[str, ...]]:
    """Fill every schema slot the request supplied; report the required ones it did not."""

    schema = getattr(definition, "input_schema", None)
    payload: dict[str, object] = {}
    missing: list[str] = []
    used: set[int] = set()
    if not isinstance(schema, Mapping):
        return payload, ()
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return payload, ()
    required = {str(item) for item in (schema.get("required") or ())}
    names = [str(name) for name in properties]

    # A window the request named with one day is the day asked about: «is R-9 free
    # tomorrow» opens and closes on tomorrow. Two dates are the range the request
    # wrote, in the order it wrote them. A date the request attached to something
    # else (a data date, an as-of date) belongs to that slot, not to a window.
    dated = sorted(
        (entity for entity in _entities_of(request, ("date", "relative"))),
        key=lambda entity: entity.start,
    )
    for first, second in _DATE_PAIRS:
        if first not in names or second not in names:
            continue
        if len(dated) == 1 and dated[0].concept is None:
            payload[first] = payload[second] = str(dated[0].value)
            used.add(id(dated[0]))
        elif len(dated) == 2 and all(entity.concept is None for entity in dated):
            payload[first] = str(dated[0].value)
            payload[second] = str(dated[1].value)
            used.update({id(dated[0]), id(dated[1])})
        break
    # A reference that spells the field it belongs to («WBS-100» answering ``wbs_id``)
    # is claimed by that field first. Two required ids in one sentence would otherwise
    # be handed out in schema order, and a request that writes the parent before the
    # child — natural in Chinese — gets them swapped.
    for name in names:
        if name in payload or _slot_kind(name, _spec(properties, name)) != "id":
            continue
        claim = next(
            (
                entity
                for entity in _entities_of(request, ("id",))
                if id(entity) not in used and _names_reference(entity, _slot_stem(name))
            ),
            None,
        )
        if claim is not None:
            payload[name] = str(claim.value)
            used.add(id(claim))

    # A number that sits after a numeric field the request named out loud belongs to
    # that field first: «impact to 4» means impact 4, not "whichever integer slot the
    # schema walks into it". Measured before this pass (2026-12-30, probe_risk_tie4):
    # «update risk RK-CRANE impact to 4» produced expected_revision=4 with impact
    # unset — `expected_revision` carries no concept of its own, so it fell to the
    # pool's first number, and it walks before `impact` in schema order. The write
    # ended gap-free with a revision nobody stated, which is the transposition the
    # supplied-slot comment below had to defuse; the sentence answered AMBIGUOUS not
    # because the reads compete but because a mis-filled write looked runnable.
    # Only a kind-"other" numeric slot whose own stem stands as a word in the
    # request claims here, and only a number written after that word — «update risk
    # RK-CRANE to 4» keeps its old route, and every slot the request never spelled
    # out is untouched. With the field's value claimed first, a sentence that also
    # says «revision 2» still lands that 2 on expected_revision through the normal
    # fallback, and a fully-filled write that genuinely ties a runnable read stays
    # AMBIGUOUS — the mutation-refusal rule below is exercised by
    # test_a_tie_the_slots_cannot_settle_is_never_answered_with_a_mutation unchanged.
    # Known limit, measured same day: when two named fields could claim the same
    # number, schema order (unit-first, then alphabetical) decides, not proximity.
    for name in names:
        if name in payload:
            continue
        spec = _spec(properties, name)
        if _slot_kind(name, spec) != "other":
            continue
        if str(spec.get("type") or "") not in {"", "number", "integer"}:
            continue
        stem = _slot_stem(name)
        if len(stem) < 4 or stem not in request.forms:
            continue
        positions = [
            match.start()
            for match in re.finditer(rf"\b{re.escape(stem)}\b", request.text.lower())
        ]
        if not positions:
            continue
        claim = next(
            (
                entity
                for entity in sorted(
                    (
                        entity
                        for entity in _entities_of(request, ("quantity", "number"))
                        if id(entity) not in used
                    ),
                    key=lambda entity: entity.start,
                )
                if any(position < entity.start for position in positions)
            ),
            None,
        )
        if claim is None:
            continue
        value = _number_from(claim, spec)
        if value is None:
            continue
        payload[name] = value
        used.add(id(claim))

    unit_names = {name for name in names if name.endswith("_unit") or name == "unit"}
    magnitudes = bool(_entities_of(request, ("quantity", "number")))
    for name in sorted(names, key=lambda item: (item not in unit_names, item)):
        spec = properties[name]
        if not isinstance(spec, Mapping):
            continue
        if name in payload:
            continue
        sibling = _unit_sibling(name, unit_names)
        supplied, value = _slot_value(
            request,
            name,
            spec,
            session_project=session_project,
            used=used,
            unit_certain=sibling is None or sibling in payload,
        )
        if supplied and value is not None:
            payload[name] = value
        elif str(name) in required:
            missing.append(str(name))
        elif sibling is not None and magnitudes and not supplied:
            missing.append(sibling)

    # A reference the command named nothing else for is still the user's own value:
    # hand the leftover references to the fields that still need one, in the order
    # the request wrote them, and only when the counts agree exactly.
    open_ids = [name for name in names if name not in payload and _slot_kind(name, _spec(properties, name)) == "id"]
    left_ids = sorted(
        (entity for entity in _entities_of(request, ("id",)) if id(entity) not in used),
        key=lambda entity: entity.start,
    )
    if open_ids:
        # Only a slot the schema *requires* may take a reference nothing else claimed.
        # An optional one — the baseline to compare against — would otherwise be filled
        # with whatever activity id the sentence happened to mention, and the read would
        # answer for a baseline the user never named.
        targets = [name for name in open_ids if name in required]
        if targets and len(targets) == len(left_ids):
            for name, entity in zip(targets, left_ids):
                payload[name] = str(entity.value)
                used.add(id(entity))

    missing = [name for name in missing if name not in payload]
    return payload, tuple(dict.fromkeys(missing))


def _spec(properties: Mapping[str, object], name: str) -> Mapping[str, object]:
    value = properties.get(name)
    return value if isinstance(value, Mapping) else {}


def _clarify(
    request: _Request,
    code: str,
    *,
    options: Sequence[object] = (),
    missing: Sequence[object] = (),
    **values: object,
) -> Resolution:
    """A typed, in-language question about what the request could not settle."""

    return Resolution(
        status="clarification",
        language=request.language,
        code=code,
        message=clarify(
            code,
            request.language,
            options=", ".join(str(item) for item in options),
            missing=", ".join(str(item) for item in missing),
            **values,
        ),
        options=tuple(str(item) for item in options),
        missing=tuple(str(item) for item in missing),
    )


_GENERIC_READ_VERBS: Final[frozenset[str]] = frozenset({"read"})


def _is_capability_question(request: _Request) -> bool:
    """True when the sentence asks what the assistant can do, not for a project value.

    Nothing in it names something a command could act on — no engineering concept, no
    reference, no value — and its only verb evidence is the generic "show me" verb.
    There is no intent here to guess at, so the registry itself answers the question,
    which is also how a tool registered later becomes discoverable without a change
    to this file.
    """

    return (
        bool(request.verbs)
        and request.top_verbs <= _GENERIC_READ_VERBS
        and not request.concepts
        and not request.entities
    )


def resolve_request(
    text: object,
    *,
    tools: Mapping[str, object],
    language: str | None = None,
    today: date | None = None,
    allow_mutations: bool = True,
    session_project: str | None = None,
) -> Resolution:
    """Map a written request onto a registered command, or ask what was meant.

    ``tools`` is the caller's own ``AIActionRuntime.tools`` mapping; nothing here
    registers, replaces or re-lists it. ``session_project`` is the authenticated
    project of the turn, used only for a schema slot named ``project_id``.
    """

    if not isinstance(text, str) or not text.strip():
        raise IntelligenceError("INTELLIGENCE_LANGUAGE_INPUT_INVALID")
    if not isinstance(tools, Mapping):
        raise IntelligenceError("INTELLIGENCE_REGISTRY_INVALID")
    request = _understood_request(text.strip(), language=language, today=today)
    if not tools:
        return _clarify(request, "NO_REGISTERED_COMMANDS")
    if _is_capability_question(request):
        return _clarify(request, "CAPABILITIES", options=tuple(f"/{name}" for name in tools))

    ranked = _candidates(request, tools, allow_mutations=allow_mutations)
    if not ranked:
        return _clarify(request, "NO_MATCH")

    best_score, best_name, best_definition, basis = ranked[0]
    payload, missing = _payload_for(request, best_definition, session_project=session_project)

    leaders = [item for item in ranked if best_score - item[0] < AMBIGUITY_MARGIN]
    if len(leaders) > 1:
        # The intent scores cannot separate these commands. Then the request itself
        # decides, by naming the values one of them needs and the others do not; and
        # if that fails too, the user is asked rather than a coin being thrown.
        attempts: list[tuple[tuple[int, str, object, tuple[str, ...]], tuple[str, ...]]] = []
        for item in leaders:
            if item[1] == best_name:
                attempts.append((item, missing))
            else:
                attempts.append(
                    (
                        item,
                        _payload_for(request, item[2], session_project=session_project)[1],
                    )
                )
        # A tie the intent scores cannot separate is decided next by what the request itself
        # supplied. A candidate whose own required slots the sentence fills is nearer to what was
        # asked than one that merely fits: "add a new risk RK-LOFT" names the id the register's
        # write needs and nothing the analyse read needs, so the write is the command the engine
        # asks about. Only an exact, unique maximum decides, and only ever a candidate that still
        # has gaps -- a tie may be answered with a question, never with a run. That limit is
        # measured, not stylistic: before it, "update risk RK-CRANE impact to 4 revision 2" tied
        # /risk.update with /risk.identify, the supplied slots picked the runnable write, and the
        # engine resolved /risk.update with expected_revision 4 and impact 2 -- the sentence's two
        # values transposed, past the validator, into a mutation nobody was asked to confirm. A tie
        # in supplied slots, or none at all, leaves the request silent and the runnability rule
        # below stands, so the families that answer cleanly still do.
        scored: list[
            tuple[int, tuple[tuple[int, str, object, tuple[str, ...]], tuple[str, ...]]]
        ] = []
        for attempt, gaps in attempts:
            schema = getattr(attempt[2], "input_schema", None)
            required = (schema.get("required") or ()) if isinstance(schema, Mapping) else ()
            scored.append((len(required) - len(gaps), (attempt, gaps)))
        best_supplied = max(supplied for supplied, _pair in scored)
        chosen = [pair for supplied, pair in scored if supplied == best_supplied]
        if best_supplied > 0 and len(chosen) == 1 and chosen[0][1]:
            best_score, best_name, best_definition, basis = chosen[0][0]
            payload, missing = _payload_for(
                request, best_definition, session_project=session_project
            )
        else:
            runnable = [item for item, gaps in attempts if not gaps]
            if len(runnable) != 1:
                return _clarify(
                    request,
                    "AMBIGUOUS",
                    options=tuple(f"/{item[1]}" for item in leaders),
                )
            best_score, best_name, best_definition, basis = runnable[0]
            payload, missing = _payload_for(
                request, best_definition, session_project=session_project
            )

    if missing:
        return _clarify(
            request, "MISSING_PARAMETERS", command=best_name, missing=missing
        )

    validator = getattr(best_definition, "validate_payload", None)
    if callable(validator):
        try:
            accepted = validator(payload)
        except ValueError as exc:
            detail = " ".join(str(exc).split())[:160]
            offender = next((key for key in payload if key in detail), "payload")
            return _clarify(
                request,
                "INVALID_PARAMETER",
                command=best_name,
                name=offender,
                reason=detail or "the command rejected the payload",
            )
        if isinstance(accepted, Mapping):
            payload = dict(accepted)

    command = ResolvedCommand(
        command_name=best_name,
        payload=payload,
        language=request.language,
        score=best_score,
        basis=tuple(basis),
    )
    return Resolution(
        status="resolved",
        language=request.language,
        command=command,
        message=command.command_text(),
    )


def describe_resolution(resolution: Resolution) -> str:
    """A one-line, human-readable account of how a request was handled."""

    if resolution.status == "resolved" and resolution.command:
        return (
            f"{resolution.command.command_name} "
            f"score={resolution.command.score} basis={list(resolution.command.basis)} "
            f"payload={json.dumps(dict(resolution.command.payload), ensure_ascii=False, sort_keys=True)}"
        )
    return (
        f"{resolution.code} language={resolution.language} "
        f"options={list(resolution.options)} missing={list(resolution.missing)} "
        f"reply={resolution.message!r}"
    )


__all__ = [
    "AMBIGUITY_MARGIN",
    "Resolution",
    "ResolvedCommand",
    "STATUSES",
    "describe_resolution",
    "resolve_request",
]

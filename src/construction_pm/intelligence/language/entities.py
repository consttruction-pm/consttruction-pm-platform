"""Typed entity extraction from a request, in the user's own language.

Everything here is a *reader*, never a decider: it finds identifiers, dates,
quantities, durations, percentages, booleans and the few controlled codes a
registered command needs, and reports them together with the concept word they
appeared next to. Values are typed (``Decimal``, ISO ``date``, ``str``) and a
quantity whose unit is not in CUBI's own unit registry is dropped rather than
guessed — an unreadable quantity must produce a clarification, not a number.

Relative dates resolve against an injected clock so a test can pin ``today``;
nothing reads the wall clock implicitly.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Final, Sequence

from ..contracts import IntelligenceError, fold_term
from ..units import UNITS, dimension_of, scan_quantity, to_duration_contract
from .text import is_letter_run

KINDS: Final[tuple[str, ...]] = (
    "text",
    "date",
    "relative",
    "id",
    "quantity",
    "number",
    "boolean",
    "code",
    "name",
)

_TEXT_PATTERN: Final = re.compile(r"(?:[\"“”‘’])([^\"“”‘’]{1,120})(?:[\"“”‘’])")
_ID_PATTERN: Final = re.compile(
    r"(?<![0-9A-Za-z])(?P<id>[A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+|[A-Z]{1,6}[-_]?\d{2,6})(?![0-9A-Za-z])"
)
_ISO_DATE_PATTERN: Final = re.compile(r"(?P<y>\d{4})[-/.](?P<m>\d{1,2})[-/.](?P<d>\d{1,2})")
_EU_DATE_PATTERN: Final = re.compile(r"(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<y>\d{4})")
_NUMBER_PATTERN: Final = re.compile(r"(?<![\d.,])(?P<sign>[-+]?)(?P<number>\d+(?:[.,]\d+)?)(?!\d)")
_UNITED_PATTERN: Final = re.compile(
    r"(?<![\d.,])(?P<sign>[-+]?)\s*(?P<number>\d+(?:[.,]\d+)?)\s*(?P<unit>\S{1,12})"
)
_WORD_SPAN: Final = re.compile(r"\S+")

# How far from a value an engineering word may still qualify it.
_NEIGHBOUR_WORDS: Final = 3

# Codes that look like identifiers but are not records: relationship and
# constraint types are values of a slot, never the thing being addressed.
CODE_WORDS: Final[Mapping[str, str]] = {
    "fs": "FS",
    "ss": "SS",
    "ff": "FF",
    "sf": "SF",
    "snet": "SNET",
    "snft": "SNFT",
    "fnet": "FNET",
    "fnft": "FNFT",
    "mso": "MSO",
    "mfo": "MFO",
    "alaps": "ALAPS",
    "alas": "ALAS",
}

_RELATIONSHIP_CODES: Final[frozenset[str]] = frozenset({"FS", "SS", "FF", "SF"})

# The duration vocabulary is the unit registry's own, so a unit registered there —
# including CUBI's two working units — is readable here without a second table.
_DURATION_UNITS: Final[frozenset[str]] = frozenset(
    definition.unit for definition in UNITS if definition.dimension == "duration"
)

# A day offset per language. ``day`` values are approximations for a *phrase*
# only; every real duration still converts through the calendar kernel.
_RELATIVE_DAYS: Final[Mapping[str, Mapping[str, int]]] = {
    "fa": {"امروز": 0, "فردا": 1, "دیروز": -1, "هفته": 7, "ماه": 30, "سال": 365},
    "en": {"today": 0, "tomorrow": 1, "yesterday": -1, "week": 7, "month": 30, "year": 365},
    "ar": {"اليوم": 0, "غدا": 1, "الأمس": -1, "أسبوع": 7, "شهر": 30, "سنة": 365},
    "tr": {"bugün": 0, "yarın": 1, "dün": -1, "hafta": 7, "ay": 30, "yıl": 365},
    "fr": {"aujourd'hui": 0, "demain": 1, "hier": -1, "semaine": 7, "mois": 30, "année": 365},
    "de": {"heute": 0, "morgen": 1, "gestern": -1, "woche": 7, "monat": 30, "jahr": 365},
    "es": {"hoy": 0, "mañana": 1, "ayer": -1, "semana": 7, "mes": 30, "año": 365},
    "ru": {"сегодня": 0, "завтра": 1, "вчера": -1, "неделя": 7, "месяц": 30, "год": 365},
    "zh": {"今天": 0, "明天": 1, "昨天": -1, "周": 7, "星期": 7, "月": 30, "年": 365},
    "hi": {"आज": 0, "कल": 1, "बीता": -1, "सप्ताह": 7, "महीना": 30, "वर्ष": 365},
}

# A bare unit noun («3 روز») is a duration. Only a directional word turns it into
# a date, so a duration never silently becomes a calendar day.
_FORWARD_WORDS: Final[Mapping[str, tuple[str, ...]]] = {
    "fa": ("ظرف", "تا", "بعد", "آینده", "هفته", "روز", "ماه"),
    "en": ("in", "next", "within", "upcoming", "coming", "by"),
    "ar": ("خلال", "بعد", "حتى", "القادم"),
    "tr": ("sonra", "gelecek", "içinde", "kadar"),
    "fr": ("dans", "prochain", "sous", "d'ici"),
    "de": ("in", "nächste", "kommende", "binnen"),
    "es": ("en", "próximo", "dentro", "para"),
    "ru": ("через", "следующ", "течение", "до"),
    "zh": ("在", "未来", "下个", "下一个", "内"),
    "hi": ("में", "अगला", "आने", "भीतर"),
}

_BACK_WORDS: Final[Mapping[str, tuple[str, ...]]] = {
    "fa": ("گذشته", "پیش", "قبلی"),
    "en": ("ago", "last", "past", "previous"),
    "ar": ("منضي", "ماضي", "السابق"),
    "tr": ("önce", "geçen", "önceki"),
    "fr": ("passé", "dernier", "précédent"),
    "de": ("vor", "letzte", "vergangene"),
    "es": ("pasado", "último", "anterior"),
    "ru": ("назад", "прош", "предыдущ"),
    "zh": ("前", "过去", "之前"),
    "hi": ("पहले", "बीता", "पिछला"),
}

_BOOLEAN_WORDS: Final[Mapping[str, Mapping[str, bool]]] = {
    "fa": {"بله": True, "خیر": False, "آری": True, "نه": False},
    "en": {"yes": True, "no": False, "true": True, "false": False},
    "ar": {"نعم": True, "لا": False, "صحيح": True, "خطأ": False},
    "tr": {"evet": True, "hayır": False, "doğru": True, "yanlış": False},
    "fr": {"oui": True, "non": False, "vrai": True, "faux": False},
    "de": {"ja": True, "nein": False, "wahr": True, "falsch": False},
    "es": {"sí": True, "no": False, "verdadero": True, "falso": False},
    "ru": {"да": True, "нет": False, "истина": True, "ложь": False},
    "zh": {"是": True, "否": False, "对": True, "错": False},
    "hi": {"हाँ": True, "ना": False, "सत्य": True, "असत्य": False},
}

# A name slot needs the user to label it; a stray noun is never taken for a name.
_NAME_LABELS: Final[Mapping[str, tuple[str, ...]]] = {
    "fa": ("با نام", "به نام", "نام"),
    "en": ("named", "name", "called", "title"),
    "ar": ("باسم", "الاسم"),
    "tr": ("adlı", "ad", "isim"),
    "fr": ("nommé", "nom", "appelé"),
    "de": ("genannt", "name", "namens"),
    "es": ("llamado", "nombre", "denominado"),
    "ru": ("именуемый", "название", "имя"),
    "zh": ("名为", "名称", "叫"),
    "hi": ("नाम", "नामित"),
}

_DELAY_WORDS: Final[Mapping[str, tuple[str, ...]]] = {
    "fa": ("تأخیر", "تأخير", "دیر", "زود", "جلو"),
    "en": ("delay", "postpone", "push", "shift", "advance"),
    "ar": ("تأجيل", "تأخير", "إرجاء"),
    "tr": ("erteleyip", "erteleyelim", "geciktir", "kaydır"),
    "fr": ("retarde", "retarder", "décale", "décaler"),
    "de": ("verzögere", "verschiebe", "verlängere"),
    "es": ("retrasa", "retrasar", "aplaza"),
    "ru": ("задержи", "задержка", "сдвинь"),
    "zh": ("推迟", "延迟", "延后"),
    "hi": ("देरी", "स्थगन"),
}


@dataclass(frozen=True)
class Entity:
    """One extracted value, with the words that produced it."""

    kind: str
    value: object
    surface: str
    start: int = 0
    concept: str | None = None
    unit: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "value": self.value if isinstance(self.value, (str, bool, int)) else str(self.value),
            "surface": self.surface,
            "concept": self.concept,
            "unit": self.unit,
        }


_TRAILING_PUNCT: Final[str] = ".,;:!?،؟()[]{}\"“”‘’"


def fold(value: object) -> str:
    """The shared intelligence fold, so a neighbour word matches the term index."""

    return fold_term(value.strip().strip(_TRAILING_PUNCT))


def iso_date(match: re.Match[str]) -> date | None:
    """A real calendar day, or ``None``: ``2026-13-40`` is not a date."""

    try:
        return date(int(match.group("y")), int(match.group("m")), int(match.group("d")))
    except (ValueError, TypeError, IndexError):
        return None


def _decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def _is_name_shape(value: object) -> bool:
    """A person-or-object name: one letter run, or two joined by a space or hyphen.

    The letter test is :func:`~construction_pm.intelligence.language.text.is_letter_run`,
    not a ``[^\\W\\d_]+`` match, so a Devanagari or Tamil name with combining vowels
    is still recognised as one word.
    """

    if not isinstance(value, str):
        return False
    for separator in (" ", "-"):
        if separator in value:
            halves = value.split(separator)
            return len(halves) == 2 and all(is_letter_run(part) for part in halves)
    return is_letter_run(value)


class _Text:
    """The request plus the word spans needed to name a value's neighbour."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.words: list[str] = []
        self.spans: list[tuple[int, int]] = []
        for match in _WORD_SPAN.finditer(text):
            self.words.append(match.group(0))
            self.spans.append((match.start(), match.end()))

    def neighbour_concept(self, start: int, end: int, concepts: Mapping[str, str]) -> str | None:
        """Concept of the engineering word nearest this value: before it, then after it.

        The search is bounded because a request never separates a qualifier from
        the value it qualifies by more than a few words, and an unbounded scan
        attributes the first noun of a long sentence to every reference in it.
        """

        before = [index for index, (word_start, word_end) in enumerate(self.spans) if word_end <= start]
        after = [index for index, (word_start, _word_end) in enumerate(self.spans) if word_start >= end]
        for group in (before[::-1][: _NEIGHBOUR_WORDS], after[: _NEIGHBOUR_WORDS]):
            for index in group:
                word = fold(self.words[index])
                if word in CODE_WORDS:
                    # «FS» is the value of a type slot; it never names the record a
                    # reference two words away points at.
                    continue
                hit = concepts.get(word)
                if hit:
                    return hit
        return None

    def overlaps(self, start: int, end: int, kinds: tuple[str, ...], taken: Sequence["Entity"]) -> bool:
        return any(
            entity.kind in kinds and start < entity.start + len(entity.surface) and entity.start < end
            for entity in taken
        )


def relative_entities(
    text: str, language: str, *, today: date, words: Sequence[str] | None = None
) -> tuple[Entity, ...]:
    """Dates written as ``tomorrow``, ``هفته آینده`` or ``in 3 days``.

    A direction word is required for anything beyond today/tomorrow/yesterday, so
    «3 روز» stays a duration and never becomes a calendar date by accident.
    """

    table = _RELATIVE_DAYS.get(language) or _RELATIVE_DAYS["en"]
    forward = tuple(fold(word) for word in _FORWARD_WORDS.get(language, ()))
    back = tuple(fold(word) for word in _BACK_WORDS.get(language, ()))
    surface = [fold(word) for word in (words or text.split())]
    joined = " ".join(surface)
    numeric: list[Entity] = []
    for index, word in enumerate(surface):
        amount = _decimal(word)
        if amount is None or amount <= 0 or amount > 3650:
            continue
        unit_word = surface[index + 1] if index + 1 < len(surface) else ""
        days = table.get(unit_word) or table.get(next((k for k in table if fold(k) == unit_word), ""))
        if days is None or days <= 1:
            continue
        window = " ".join(surface[max(0, index - 2) : index + 3])
        if not any(step in window for step in forward):
            continue
        position = joined.find(word)
        numeric.append(
            Entity(
                "relative",
                (today + timedelta(days=int(amount) * days)).isoformat(),
                f"{word} {unit_word}",
                position,
            )
        )

    found: list[Entity] = list(numeric)
    seen: set[str] = set()

    for term, days in sorted(table.items(), key=lambda item: (-len(item[0]), item[0])):
        needle = fold(term)
        index = joined.find(needle)
        while index >= 0 and any(
            hit.start <= index < hit.start + len(hit.surface) for hit in numeric
        ):
            # ``2 hafta`` already names the date; reading ``hafta`` again would
            # report the same request value twice, once with the wrong magnitude.
            index = joined.find(needle, index + 1)
        if index < 0 or needle in seen:
            continue
        window = joined[max(0, index - 14) : index + len(needle) + 14]
        if days == 0:
            resolved = today
        elif any(step in window for step in back):
            resolved = today - timedelta(days=abs(days))
        elif days == 1:
            resolved = today + timedelta(days=1)
        elif any(step in window for step in forward):
            resolved = today + timedelta(days=abs(days))
        else:
            continue
        seen.add(needle)
        found.append(Entity("relative", resolved.isoformat(), needle, index))

    return tuple(found)


def extract_entities(
    text: object,
    *,
    language: str = "en",
    concepts: Mapping[str, str] | None = None,
    today: date | None = None,
) -> tuple[Entity, ...]:
    """Every typed value in ``text``, ordered as it appeared in the request."""

    if not isinstance(text, str):
        raise IntelligenceError("INTELLIGENCE_LANGUAGE_INPUT_INVALID")
    clock = today or date.today()
    concept_map = concepts or {}
    source = _Text(text)
    entities: list[Entity] = []

    for match in _TEXT_PATTERN.finditer(text):
        entities.append(Entity("text", match.group(1).strip(), match.group(0), match.start()))

    for pattern in (_ISO_DATE_PATTERN, _EU_DATE_PATTERN):
        for match in pattern.finditer(text):
            day = iso_date(match)
            if day is None:
                continue
            entities.append(
                Entity(
                    "date",
                    day.isoformat(),
                    match.group(0),
                    match.start(),
                    source.neighbour_concept(match.start(), match.end(), concept_map),
                )
            )

    for match in _ID_PATTERN.finditer(text):
        token = match.group("id")
        if token.lower() in CODE_WORDS:
            continue
        if source.overlaps(match.start(), match.end(), ("date",), entities):
            continue
        entities.append(
            Entity(
                "id",
                token,
                token,
                match.start(),
                source.neighbour_concept(match.start(), match.end(), concept_map),
            )
        )

    for match in _UNITED_PATTERN.finditer(text):
        # Reading from the number, not from the whole ``\S{1,12}`` guess, lets a
        # two-word unit name ("5 working days") bind when the word beside the
        # number is not a unit on its own.
        scanned = scan_quantity(text, match.start("number"))
        if scanned is None:
            continue
        # A quantity already read covers this span too: ``_UNITED_PATTERN`` can
        # hand the same "3 weeks" to two matches, and one duration is one entity.
        if source.overlaps(scanned.start, scanned.end, ("id", "quantity"), entities):
            continue
        surface = text[scanned.start : scanned.end]
        entities.append(
            Entity(
                "quantity",
                scanned.amount,
                surface,
                scanned.start,
                source.neighbour_concept(scanned.start, scanned.end, concept_map),
                scanned.unit,
            )
        )

    for match in _NUMBER_PATTERN.finditer(text):
        if source.overlaps(match.start(), match.end(), ("quantity", "date", "id"), entities):
            continue
        amount = _decimal(f"{match.group('sign')}{match.group('number')}")
        if amount is None:
            continue
        entities.append(
            Entity(
                "number",
                amount,
                match.group(0),
                match.start(),
                source.neighbour_concept(match.start(), match.end(), concept_map),
            )
        )

    lowered = [fold(word) for word in source.words]
    booleans = _BOOLEAN_WORDS.get(language) or {}
    for index, word in enumerate(lowered):
        if word in booleans:
            start, _end = source.spans[index]
            entities.append(Entity("boolean", booleans[word], source.words[index], start))
        if word in CODE_WORDS:
            start, _end = source.spans[index]
            code = CODE_WORDS[word]
            entities.append(
                Entity(
                    "code",
                    code,
                    source.words[index],
                    start,
                    "relationship_type" if code in _RELATIONSHIP_CODES else "constraint",
                )
            )

    labels = {fold(label) for label in _NAME_LABELS.get(language, ())}
    for index, word in enumerate(lowered):
        if word not in labels:
            continue
        for follow in range(index + 1, min(index + 5, len(source.words))):
            candidate = source.words[follow].strip()
            if not candidate or fold(candidate) in labels:
                continue
            if _is_name_shape(candidate):
                start, _end = source.spans[follow]
                entities.append(Entity("name", candidate, candidate, start))
            break

    entities.extend(relative_entities(text, language, today=clock, words=source.words))
    entities.sort(key=lambda item: (item.start, item.kind, str(item.value)))
    return tuple(entities)


def delay_requested(text: object, language: str) -> bool:
    """Whether the request phrases a change as a delay/shift (for ``changes``)."""

    if not isinstance(text, str):
        return False
    lowered = {fold(word) for word in text.split()}
    phrases = {fold(word) for word in _DELAY_WORDS.get(language, ())}
    phrases |= {fold(word) for word in _DELAY_WORDS.get("en", ())}
    return bool(lowered & phrases)


def change_items(
    entities: Sequence[Entity], *, text: object = None, language: str = "en"
) -> tuple[dict[str, object], ...]:
    """``changes`` rows for a what-if run: an activity plus a duration each.

    Only produced when the request names both an activity identifier and a real
    duration; otherwise the resolver asks instead of inventing a scenario. The
    duration arrives in one of CUBI's two working units: a week of work converts
    through the calendar factors instead of being forwarded in a spelling the
    command would refuse.
    """

    ids = [entity for entity in entities if entity.kind == "id"]
    durations = [
        entity
        for entity in entities
        if entity.kind == "quantity" and entity.unit in _DURATION_UNITS
    ]
    if not ids or not durations:
        return ()
    if text is not None and not delay_requested(text, language):
        return ()
    items: list[dict[str, object]] = []
    for index, identity in enumerate(ids):
        duration = durations[min(index, len(durations) - 1)]
        try:
            contract = to_duration_contract(duration.value, duration.unit or "day")
        except IntelligenceError:
            # A duration CUBI cannot express is not a scenario. Asking for one the
            # command understands beats a change set the tool would refuse.
            continue
        items.append(
            {
                "activity_id": identity.value,
                "duration_value": str(contract.value),
                # Never the phrase the user typed: a what-if command accepts the
                # ``DurationUnit`` spellings, so three weeks arrive as the
                # calendar's fifteen working days with the factors it used.
                "duration_unit": contract.target_unit,
                "basis": "request",
            }
        )
    return tuple(items)


def duration_dimension(unit: object) -> str:
    try:
        return dimension_of(unit)
    except IntelligenceError:
        return "unknown"


__all__ = [
    "CODE_WORDS",
    "KINDS",
    "Entity",
    "change_items",
    "delay_requested",
    "duration_dimension",
    "extract_entities",
    "fold",
    "iso_date",
    "relative_entities",
]

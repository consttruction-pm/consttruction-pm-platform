"""Deterministic engineering units: dimensions, exact factors, calendar durations.

Two rules make this module safe to use from an assistant answer:

1. Physical factors are exact decimal table entries — no float arithmetic.
2. Calendar durations (day/week/month/year) never get invented constants here.
   They resolve through ``CalendarTimePeriodFactors``, the same metadata the
   schedule display and the importer use, and every conversion reports the
   factors it was given. So "5 days in hours" is always answerable with its
   provenance, and a project on a 6-hour calendar does not silently get 40.

CPM, EVM, float and leveling arithmetic are not here. They live in the Shared
Scheduling Core, and this module only converts and validates quantities.
"""
from __future__ import annotations

import decimal
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Final, Mapping, Sequence

from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors
from construction_pm.scheduling.time_duration import DurationUnit

from .contracts import (
    INTELLIGENCE_VERSION,
    IntelligenceError,
    canonical_digest,
    decimal_text,
)

UNITS_VERSION: Final[int] = INTELLIGENCE_VERSION
CONVERSION_PRECISION: Final[int] = 12

DIMENSIONS: Final[tuple[str, ...]] = (
    "duration",
    "length",
    "area",
    "volume",
    "mass",
    "count",
    "ratio",
)

_CALENDAR_PERIODS: Final[Mapping[str, str]] = {
    "day": "hours_per_day",
    "week": "hours_per_week",
    "month": "hours_per_month",
    "year": "hours_per_year",
    # A working day is the calendar's working hours, not 24 clock hours, so it
    # reads the same metadata ``day`` does. CUBI spells this unit with
    # ``DurationUnit``; the table below takes the spelling from that enum.
    DurationUnit.WORKING_DAY.value: "hours_per_day",
}
_SECONDS_PER_HOUR: Final[Decimal] = Decimal("3600")

# The duration spellings CUBI's own command schemas accept. Derived from the
# scheduling enum instead of copied, so a new ``DurationUnit`` member cannot
# drift out of this registry unnoticed.
CUBI_DURATION_UNITS: Final[tuple[str, ...]] = tuple(unit.value for unit in DurationUnit)
_WORKING_DAY: Final[str] = DurationUnit.WORKING_DAY.value
_WORKING_HOUR: Final[str] = DurationUnit.WORKING_HOUR.value


@dataclass(frozen=True)
class UnitDefinition:
    unit: str
    dimension: str
    # Decimal factor to the dimension's base unit; ``None`` marks a calendar
    # duration whose factor comes from the calendar metadata at call time.
    to_base: Decimal | None
    symbol: str
    label_en: str
    aliases: tuple[str, ...] = ()
    by_language: Mapping[str, tuple[str, ...]] = ()  # type: ignore[assignment]

    def as_dict(self) -> dict[str, object]:
        return {
            "unit": self.unit,
            "dimension": self.dimension,
            "to_base": None if self.to_base is None else decimal_text(self.to_base),
            "symbol": self.symbol,
            "label_en": self.label_en,
            "aliases": list(self.aliases),
            "calendar_period": self.calendar_period,
            "languages": sorted(self.by_language or {}),
        }

    @property
    def calendar_period(self) -> str | None:
        return _CALENDAR_PERIODS.get(self.unit)


def _unit(
    unit: str,
    dimension: str,
    to_base: Decimal | None,
    symbol: str,
    label_en: str,
    aliases: tuple[str, ...] = (),
    by_language: dict[str, tuple[str, ...]] | None = None,
) -> UnitDefinition:
    return UnitDefinition(
        unit=unit,
        dimension=dimension,
        to_base=to_base,
        symbol=symbol,
        label_en=label_en,
        aliases=aliases,
        by_language=by_language or {},
    )


_D = Decimal
_DURATION_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("ساعت", "س"),
    "ar": ("ساعة",),
    "tr": ("saat",),
    "fr": ("heure", "heures"),
    "de": ("stunde", "stunden"),
    "es": ("hora", "horas"),
    "ru": ("час",),
    "zh": ("小时",),
    "hi": ("घंटा",),
}
_DAY_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("روز", "روزها", "کار"),
    "ar": ("يوم", "أيام"),
    "tr": ("gün", "gun"),
    "fr": ("jour", "jours", "ouvré"),
    "de": ("tag", "tage"),
    "es": ("día", "dias", "días"),
    "ru": ("день", "дня", "дней"),
    "zh": ("天", "日"),
    "hi": ("दिन",),
}
_WEEK_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("هفته",),
    "ar": ("أسبوع",),
    "tr": ("hafta",),
    "fr": ("semaine",),
    "de": ("woche",),
    "es": ("semana",),
    "ru": ("неделя",),
    "zh": ("周", "星期"),
    "hi": ("सप्ताह",),
}
_MONTH_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("ماه", "ماه‌ها"),
    "ar": ("شهر",),
    "tr": ("ay",),
    "fr": ("mois",),
    "de": ("monat",),
    "es": ("mes",),
    "ru": ("месяц",),
    "zh": ("月",),
    "hi": ("माह", "महीना"),
}
# The working units are phrases in most languages, and a phrase only resolves
# through a whole-token unit lookup, so it cannot disturb word-level matching.
_WORKING_DAY_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("روز کاری", "روزهای کاری"),
    "ar": ("يوم عمل", "أيام العمل"),
    "tr": ("iş günü",),
    "fr": ("jour ouvré", "jours ouvrés"),
    "de": ("Arbeitstag", "Arbeitstage"),
    "es": ("día hábil", "días hábiles"),
    "ru": ("рабочий день", "рабочих дня", "рабочих дней"),
    "zh": ("工作日",),
    "hi": ("कार्य दिवस",),
}
_WORKING_HOUR_WORDS: dict[str, tuple[str, ...]] = {
    "fa": ("ساعت کاری", "ساعات کاری"),
    "ar": ("ساعة عمل", "ساعات العمل"),
    "tr": ("iş saati",),
    "fr": ("heure ouvrée", "heures ouvrées"),
    "de": ("Arbeitsstunde", "Arbeitsstunden"),
    "es": ("hora hábil", "horas hábiles"),
    "ru": ("рабочий час", "рабочих часа", "рабочих часов"),
    "zh": ("工作小时",),
    "hi": ("कार्य घंटा", "कार्य घंटे"),
}


UNITS: Final[tuple[UnitDefinition, ...]] = (
    # duration — base: second (exact), hour (exact), calendar units via metadata
    _unit("second", "duration", Decimal("1"), "s", "second", ("sec", "s")),
    _unit("minute", "duration", Decimal("60"), "min", "minute", ("min",)),
    _unit(
        "hour",
        "duration",
        _SECONDS_PER_HOUR,
        "h",
        "hour",
        ("hr", "h"),
        _DURATION_WORDS,
    ),
    # The two spellings CUBI's duration schemas carry (``DurationUnit``). A
    # working hour is an hour of work, so it converts to seconds exactly like
    # ``hour``; a working day is the calendar's working hours, not a clock day.
    _unit(
        _WORKING_HOUR,
        "duration",
        _SECONDS_PER_HOUR,
        "wh",
        "working hour",
        ("wh", "working_hour", "workinghour", "working hour"),
        _WORKING_HOUR_WORDS,
    ),
    _unit("day", "duration", None, "d", "day", ("d", "dy"), _DAY_WORDS),
    _unit(
        _WORKING_DAY,
        "duration",
        None,
        "wd",
        "working day",
        ("wd", "working_day", "workday", "working day"),
        _WORKING_DAY_WORDS,
    ),
    _unit("week", "duration", None, "w", "week", ("w", "wk"), _WEEK_WORDS),
    _unit("month", "duration", None, "mo", "month", ("mo",), _MONTH_WORDS),
    _unit("year", "duration", None, "yr", "year", ("yr",), {}),
    # length — base: metre
    _unit("millimetre", "length", Decimal("0.001"), "mm", "millimetre", ("mm",), {"fa": ("میلی‌متر",), "de": ("millimeter",), "ru": ("миллиметр",)}),
    _unit("centimetre", "length", Decimal("0.01"), "cm", "centimetre", ("cm",), {"fa": ("سانتی‌متر",), "de": ("zentimeter",), "ru": ("сантиметр",)}),
    _unit("metre", "length", Decimal("1"), "m", "metre", ("m", "meter", "metre"), {"fa": ("متر",), "ar": ("متر",), "tr": ("metre",), "fr": ("mètre", "metre"), "de": ("meter",), "es": ("metro",), "ru": ("метр",), "zh": ("米", "公尺"), "hi": ("मीटर")}),
    _unit("kilometre", "length", Decimal("1000"), "km", "kilometre", ("km", "kilometer"), {"fa": ("کیلومتر",), "de": ("kilometer",), "ru": ("километр",), "zh": ("公里")}),
    _unit("inch", "length", Decimal("0.0254"), "in", "inch", ("in", "\"")),
    _unit("foot", "length", Decimal("0.3048"), "ft", "foot", ("ft", "'", "feet")),
    _unit("yard", "length", Decimal("0.9144"), "yd", "yard", ("yd",)),
    _unit("mile", "length", Decimal("1609.344"), "mi", "mile", ("mi",)),
    # area — base: square metre
    _unit("square_centimetre", "area", Decimal("0.0001"), "cm2", "square centimetre", ("cm2", "sq cm")),
    _unit("square_metre", "area", Decimal("1"), "m2", "square metre", ("m2", "sqm", "sq m", "square meter"), {"fa": ("متر مربع",), "de": ("quadratmeter",), "ru": ("квадратный метр",), "zh": ("平方米")}),
    _unit("hectare", "area", Decimal("10000"), "ha", "hectare", ("ha",), {"fa": ("هکتار",), "ru": ("гектар",)}),
    _unit("square_kilometre", "area", Decimal("1000000"), "km2", "square kilometre", ("km2",)),
    _unit("square_foot", "area", Decimal("0.09290304"), "ft2", "square foot", ("ft2", "sq ft")),
    _unit("acre", "area", Decimal("4046.8564224"), "ac", "acre", ("ac",)),
    # volume — base: cubic metre
    _unit("litre", "volume", Decimal("0.001"), "l", "litre", ("l", "liter", "lt"), {"fa": ("لیتر",), "ru": ("литр",)}),
    _unit("cubic_metre", "volume", Decimal("1"), "m3", "cubic metre", ("m3", "cbm", "cum"), {"fa": ("متر مکعب",), "ru": ("кубометр",)}),
    _unit("cubic_centimetre", "volume", Decimal("0.000001"), "cm3", "cubic centimetre", ("cm3", "cc")),
    _unit("us_gallon", "volume", Decimal("0.003785411784"), "gal", "US gallon", ("gal", "gallon")),
    _unit("imperial_gallon", "volume", Decimal("0.00454609"), "imp gal", "imperial gallon", ("imp gal",)),
    _unit("cubic_foot", "volume", Decimal("0.028316846592"), "ft3", "cubic foot", ("ft3", "cf")),
    # mass — base: kilogram
    _unit("gram", "mass", Decimal("0.001"), "g", "gram", ("g", "gram")),
    _unit("kilogram", "mass", Decimal("1"), "kg", "kilogram", ("kg",), {"fa": ("کیلوگرم", "کیلو"), "de": ("kilogramm",), "ru": ("килограмм",), "zh": ("公斤", "千克")}),
    _unit("tonne", "mass", Decimal("1000"), "t", "tonne", ("t", "ton", "tonne", "metric ton"), {"fa": ("تن",), "ru": ("тонна",), "zh": ("吨")}),
    _unit("pound_mass", "mass", Decimal("0.45359237"), "lb", "pound", ("lb", "lbs")),
    # count — base: each
    _unit("each", "count", Decimal("1"), "ea", "each", ("ea", "unit", "piece", "pcs")),
    # ratio — base: fraction
    _unit("fraction", "ratio", Decimal("1"), "1", "fraction", ("fraction",)),
    _unit("percent", "ratio", Decimal("0.01"), "%", "percent", ("%", "pct", "percent", "percentage"), {"fa": ("درصد", "٪"), "ar": ("٪", "بالمئة"), "tr": ("yüzde",), "fr": ("pour cent", "%"), "de": ("prozent", "%"), "es": ("por ciento", "%"), "ru": ("процент", "%"), "zh": ("百分之", "%"), "hi": ("प्रतिशत", "%")}),
    _unit("permille", "ratio", Decimal("0.001"), "‰", "permille", ("‰", "per mille")),
)


def _index() -> dict[str, UnitDefinition]:
    index: dict[str, UnitDefinition] = {}
    for definition in UNITS:
        for token in (definition.unit, definition.symbol, *definition.aliases):
            key = token.strip().lower()
            if not key:
                continue
            existing = index.get(key)
            if existing is not None and existing.unit != definition.unit:
                raise IntelligenceError("INTELLIGENCE_UNIT_ALIAS_COLLISION")
            index[key] = definition
    return index


_UNIT_INDEX: Final[Mapping[str, UnitDefinition]] = _index()


def _localized_index() -> dict[str, UnitDefinition]:
    index: dict[str, UnitDefinition] = {}
    for definition in UNITS:
        for tokens in (definition.by_language or {}).values():
            for token in tokens:
                key = token.strip().lower().rstrip(".")
                if key:
                    index.setdefault(key, definition)
    return index


_LOCALIZED_UNITS: Final[Mapping[str, UnitDefinition]] = _localized_index()


def _singular(key: str) -> str:
    """Collapse an English plural the registry spells in the singular only."""

    if len(key) > 4 and key.endswith("ies"):
        return key[:-3] + "y"
    if len(key) > 4 and key.endswith(("ses", "xes", "zes")):
        return key[:-2]
    if len(key) > 3 and key.endswith("s") and not key.endswith("ss"):
        return key[:-1]
    return key


def unit_definition(token: object) -> UnitDefinition:
    """Resolve a unit token from any registered spelling. Never a guess."""

    if not isinstance(token, str) or not token.strip():
        raise IntelligenceError("INTELLIGENCE_UNIT_REQUIRED")
    key = token.strip().lower().rstrip(".")
    definition = _UNIT_INDEX.get(key) or _LOCALIZED_UNITS.get(key)
    if definition is None:
        singular = _singular(key)
        if singular != key:
            definition = _UNIT_INDEX.get(singular) or _LOCALIZED_UNITS.get(singular)
    if definition is None:
        raise IntelligenceError("INTELLIGENCE_UNIT_UNKNOWN")
    return definition


def dimension_of(token: object) -> str:
    return unit_definition(token).dimension


def compatible(source: object, target: object) -> bool:
    try:
        return unit_definition(source).dimension == unit_definition(target).dimension
    except IntelligenceError:
        return False


def _hours_to_seconds(hours: Decimal) -> Decimal:
    return hours * _SECONDS_PER_HOUR


def _factor_to_base(definition: UnitDefinition, factors: CalendarTimePeriodFactors) -> Decimal:
    if definition.to_base is not None:
        return definition.to_base
    period = definition.calendar_period
    if period is None:
        raise IntelligenceError("INTELLIGENCE_UNIT_FACTOR_UNAVAILABLE")
    hours = getattr(factors, period)
    if not isinstance(hours, Decimal):
        hours = Decimal(str(hours))
    return _hours_to_seconds(hours)


@dataclass(frozen=True)
class QuantityConversion:
    value: Decimal
    source_unit: str
    target_unit: str
    dimension: str
    factors_used: Mapping[str, str]
    calendar_dependent: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "value": decimal_text(self.value),
            "source_unit": self.source_unit,
            "target_unit": self.target_unit,
            "dimension": self.dimension,
            "factors_used": dict(self.factors_used),
            "calendar_dependent": self.calendar_dependent,
        }


def convert_quantity(
    value: object,
    source: object,
    target: object,
    *,
    time_factors: CalendarTimePeriodFactors | None = None,
) -> QuantityConversion:
    """Convert one quantity deterministically, or refuse with a typed code."""

    from decimal import InvalidOperation, localcontext

    if isinstance(value, bool) or value is None:
        raise IntelligenceError("INTELLIGENCE_QUANTITY_INVALID")
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise IntelligenceError("INTELLIGENCE_QUANTITY_INVALID") from exc
    if not amount.is_finite():
        raise IntelligenceError("INTELLIGENCE_QUANTITY_INVALID")

    source_unit = unit_definition(source)
    target_unit = unit_definition(target)
    if source_unit.dimension != target_unit.dimension:
        raise IntelligenceError("INTELLIGENCE_UNIT_DIMENSION_MISMATCH")

    factors = time_factors or CalendarTimePeriodFactors()
    calendar_dependent = (
        source_unit.calendar_period is not None or target_unit.calendar_period is not None
    )
    with localcontext() as ctx:
        ctx.prec = CONVERSION_PRECISION + 6
        base = amount * _factor_to_base(source_unit, factors)
        result = base / _factor_to_base(target_unit, factors)
        result = +result.quantize(Decimal(1).scaleb(-CONVERSION_PRECISION), rounding="ROUND_HALF_UP")
        result = result.normalize()
    return QuantityConversion(
        value=result,
        source_unit=source_unit.unit,
        target_unit=target_unit.unit,
        dimension=source_unit.dimension,
        factors_used=(
            {
                name: decimal_text(getattr(factors, name))
                for name in ("hours_per_day", "hours_per_week", "hours_per_month", "hours_per_year")
            }
            if calendar_dependent
            else {}
        ),
        calendar_dependent=calendar_dependent,
    )


def duration_contract_unit(unit: object) -> str:
    """Which ``DurationUnit`` spelling a registered duration is expressed in.

    CUBI's duration schemas offer two units, so a week of work is answered in
    working-days and ninety minutes in working-hours. Day-shaped units are the
    ones carrying a calendar period, so a month never becomes hours the
    calendar was never asked to report.
    """

    definition = unit_definition(unit)
    if definition.unit in CUBI_DURATION_UNITS:
        return definition.unit
    if definition.dimension != "duration":
        raise IntelligenceError("INTELLIGENCE_UNIT_DIMENSION_MISMATCH")
    return _WORKING_DAY if definition.calendar_period is not None else _WORKING_HOUR


def to_duration_contract(
    value: object,
    unit: object,
    *,
    time_factors: CalendarTimePeriodFactors | None = None,
) -> QuantityConversion:
    """The same duration in the spelling CUBI's command schemas accept."""

    return convert_quantity(value, unit, duration_contract_unit(unit), time_factors=time_factors)


@dataclass(frozen=True)
class QuantityCheck:
    ok: bool
    code: str
    unit: str
    dimension: str


def validate_quantity(
    value: object,
    unit: object,
    *,
    non_negative: bool = True,
    max_digits: int = 15,
) -> QuantityCheck:
    definition = unit_definition(unit)
    if isinstance(value, bool) or value is None:
        return QuantityCheck(False, "INTELLIGENCE_QUANTITY_INVALID", definition.unit, definition.dimension)
    try:
        amount = value if isinstance(value, Decimal) else Decimal(str(value))
    except (decimal.InvalidOperation, ValueError):
        return QuantityCheck(False, "INTELLIGENCE_QUANTITY_INVALID", definition.unit, definition.dimension)
    if not amount.is_finite():
        return QuantityCheck(False, "INTELLIGENCE_QUANTITY_NOT_FINITE", definition.unit, definition.dimension)
    digits = -amount.as_tuple().exponent if amount.as_tuple().exponent < 0 else 0
    if len(amount.as_tuple().digits) - digits > max_digits:
        return QuantityCheck(False, "INTELLIGENCE_QUANTITY_OVERFLOW", definition.unit, definition.dimension)
    if non_negative and amount < 0:
        return QuantityCheck(False, "INTELLIGENCE_QUANTITY_NEGATIVE", definition.unit, definition.dimension)
    return QuantityCheck(True, "INTELLIGENCE_QUANTITY_ACCEPTED", definition.unit, definition.dimension)


_QUANTITY_TOKEN: Final[str] = r"[^\s,.+]+(?:-[^\s,.+]+)*"
_QUANTITY_PATTERN: Final = re.compile(
    rf"(?P<sign>[-+]?)\s*(?P<number>\d+(?:[.,]\d+)?)\s*"
    rf"(?P<unit>{_QUANTITY_TOKEN})(?P<next>\s+{_QUANTITY_TOKEN})?"
)


def _unit_candidates(token: str) -> tuple[str, ...]:
    """The whole hyphenated token first, then the part before its first hyphen.

    ``"5 working-day"`` needs the whole token; ``"10m-5"`` is still ten metres, so
    an unresolvable hyphenated tail is dropped rather than guessed around.
    """

    candidates = [token]
    head = token.split("-", 1)[0]
    if head and head != token:
        candidates.append(head)
    return tuple(candidates)


@dataclass(frozen=True)
class QuantitySpan:
    """A quantity read from free text, with the span its number and unit cover."""

    amount: Decimal
    unit: str
    start: int
    end: int


def scan_quantity(text: object, start: int = 0) -> QuantitySpan | None:
    """The next readable ``<number><unit>`` at or after ``start``, or ``None``.

    A duration is routinely written as two words ("5 working days") where the word
    beside the number is not a unit at all, so the following word is tried as part
    of the unit name. Only a registered spelling can bind: a quantity the registry
    cannot read stays unreadable, which is what makes the assistant ask instead of
    inventing a duration.
    """

    if not isinstance(text, str) or not text.strip():
        return None
    position = max(0, start)
    while True:
        match = _QUANTITY_PATTERN.search(text, position)
        if match is None:
            return None
        found = _read_quantity(match)
        if found is not None:
            return found
        # An unreadable number is not the end of the sentence: "A-100 3 weeks" has
        # to keep looking after the identifier's digits fail to name a unit.
        position = match.start("number") + 1


def _read_quantity(match: "re.Match[str]") -> QuantitySpan | None:
    number = match.group("number").replace(",", ".")
    try:
        amount = Decimal(f"{match.group('sign')}{number}")
    except decimal.InvalidOperation:
        return None
    token = match.group("unit").strip()
    tail = (match.group("next") or "").strip()
    candidates: list[tuple[str, int]] = []
    if tail:
        # A registered two-word spelling ("working days", "روز کاری") must win over its
        # own prefix: reading "روز" alone reports a clock day where the user said a
        # working day, which is the difference the calendar factors then multiply.
        candidates.append((f"{token} {tail}", match.end("next")))
    candidates.append((token, match.end("unit")))
    head = token.split("-", 1)[0]
    if head and head != token:
        candidates.append((head, match.start("unit") + len(head)))
    for candidate, end in candidates:
        try:
            definition = unit_definition(candidate)
        except IntelligenceError:
            continue
        return QuantitySpan(amount, definition.unit, match.start("number"), end)
    return None


def parse_quantity(text: object) -> tuple[Decimal, str] | None:
    """Extract ``<number><unit>`` from free text, including a localized unit."""

    scanned = scan_quantity(text)
    return None if scanned is None else (scanned.amount, scanned.unit)


def unit_registry() -> tuple[dict[str, object], ...]:
    return tuple(definition.as_dict() for definition in UNITS)


def units_digest() -> str:
    return canonical_digest(
        [
            {
                "unit": definition.unit,
                "dimension": definition.dimension,
                "to_base": None
                if definition.to_base is None
                else decimal_text(definition.to_base),
                "aliases": sorted(definition.aliases),
                "languages": sorted((definition.by_language or {}).keys()),
            }
            for definition in UNITS
        ]
    )


def localized_unit_terms() -> Mapping[str, tuple[str, ...]]:
    """Language -> unit spellings, so the language engine needs no second table."""

    index: dict[str, set[str]] = {}
    for definition in UNITS:
        for language, tokens in (definition.by_language or {}).items():
            bucket = index.setdefault(str(language), set())
            bucket.update(token.strip().lower() for token in tokens if token.strip())
    return {language: tuple(sorted(values)) for language, values in index.items()}


__all__ = [
    "CONVERSION_PRECISION",
    "CUBI_DURATION_UNITS",
    "DIMENSIONS",
    "QuantityCheck",
    "QuantityConversion",
    "QuantitySpan",
    "UNITS",
    "UNITS_VERSION",
    "compatible",
    "convert_quantity",
    "dimension_of",
    "duration_contract_unit",
    "localized_unit_terms",
    "parse_quantity",
    "scan_quantity",
    "to_duration_contract",
    "unit_definition",
    "unit_registry",
    "units_digest",
    "validate_quantity",
]

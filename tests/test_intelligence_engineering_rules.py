"""Component 1 of the P0 brief: the deterministic engineering rules and knowledge engine.

These tests read the registers the intelligence layer claims to index, so a count
here is never a hand-copied number: if ``project_checker`` gains a check, the
catalogue test follows it. Every assertion is about behaviour the assistant
actually depends on — that a formula names the service that computes it, that a
conversion is exact and reports its calendar factors, and that the package itself
holds no second calculation kernel.
"""
from __future__ import annotations

import ast
import importlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm import p6_code_reference, project_checker
from construction_pm.intelligence import rules, units
from construction_pm.intelligence.concepts import (
    ENGINEERING_CONCEPTS,
    LANGUAGES,
    concept,
    language_coverage,
    lookup_term,
)
from construction_pm.intelligence.contracts import (
    INTELLIGENCE_VERSION,
    RECORD_DOMAINS,
    RECORD_KINDS,
    IntelligenceError,
    canonical_digest,
    enum_value,
)
from construction_pm.scheduling import schedule_checks
from construction_pm.scheduling.calendar_periods import CalendarTimePeriodFactors
from construction_pm.scheduling.time_duration import DurationUnit

PACKAGE_ROOT = Path(rules.__file__).parent
RECORD_NAMESPACES: frozenset[str] = frozenset(
    {"checker", "fact", "formula", "schedule-check", "term"}
)

# The subject areas the brief names, each with the concept that carries it.
BRIEF_SUBJECT_AREAS: dict[str, str] = {
    "wbs": "structure",
    "activity": "structure",
    "relationship": "schedule",
    "lag": "schedule",
    "critical_path": "schedule",
    "float_total": "schedule",
    "duration": "schedule",
    "calendar": "calendar",
    "working_day": "calendar",
    "constraint": "schedule",
    "baseline": "schedule",
    "resource": "resource",
    "assignment": "resource",
    "leveling": "resource",
    "earned_value": "cost",
    "cpi": "cost",
    "spi": "cost",
    "risk": "risk",
    "issue": "risk",
    "decision": "governance",
    "approval": "governance",
    "progress": "progress",
    "report": "reporting",
    "scenario": "schedule",
    "compliance": "quality",
    "bid": "procurement",
    "change_order": "governance",
}


def _resolve_dotted(path: str):
    """A module if the dotted path is one, else the attribute it names."""

    try:
        return importlib.import_module(path)
    except ImportError:
        module_name, _, attribute = path.rpartition(".")
        return getattr(importlib.import_module(module_name), attribute)


def _catalogue_rows(kind: str | None = None, source_module: str | None = None):
    return tuple(
        row
        for row in rules.catalogue()
        if (kind is None or row.kind == kind)
        and (source_module is None or row.source_module == source_module)
    )


def _function_names(source: Path) -> set[str]:
    """Every function, method and class name defined in a file or directory."""

    files = [source] if source.is_file() else sorted(source.rglob("*.py"))
    found: set[str] = set()
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.add(node.name)
    return found


def test_catalogue_indexes_every_register_it_claims_to_read() -> None:
    """The catalogue is an index over existing registers, so its rows must equal them."""

    checker_rows = _catalogue_rows("rule", "construction_pm.project_checker")
    schedule_rows = _catalogue_rows("rule", "construction_pm.scheduling.schedule_checks")
    formula_rows = _catalogue_rows("formula", "construction_pm.p6_code_reference")
    term_rows = _catalogue_rows("term", "construction_pm.intelligence.concepts")

    assert len(checker_rows) == len(project_checker.CHECKS)
    assert len(schedule_rows) == len(schedule_checks.SCHEDULE_CHECK_RULES)
    assert len(formula_rows) == len(p6_code_reference.FORMULA_REFERENCE)
    assert len(term_rows) == len(ENGINEERING_CONCEPTS)
    assert len(rules.catalogue()) == len(checker_rows) + len(schedule_rows) + len(
        formula_rows
    ) + len(term_rows) + len(_catalogue_rows("fact"))

    # Same identity, register by register: no invented id and none dropped.
    assert {row.source_ref for row in checker_rows} == {
        check.check_id for check in project_checker.CHECKS
    }
    assert {row.source_ref for row in formula_rows} == {
        entry.id for entry in p6_code_reference.FORMULA_REFERENCE
    }


def test_facts_carry_the_domain_enums_cubi_already_stores() -> None:
    """A fact record is an enumerated platform value, quoted from its own enum."""

    from construction_pm.scheduling import relationships as relationship_enums

    row = rules.record("fact/relationship_type")
    assert row.kind == "fact"
    assert row.domain == "schedule"
    for member in relationship_enums.RelationshipType:
        assert member.value in row.statement

    calendar_row = rules.record("fact/calendar_time_periods")
    factors = CalendarTimePeriodFactors()
    assert f"hours_per_day={factors.hours_per_day}" in calendar_row.statement
    assert calendar_row.calculator.endswith("CalendarTimePeriodFactors")


def test_kinds_keep_facts_rules_formulas_and_explanations_apart() -> None:
    rows = rules.catalogue()
    assert {row.kind for row in rows} == set(RECORD_KINDS)
    assert all(row.domain in RECORD_DOMAINS for row in rows)

    for row in _catalogue_rows("rule"):
        assert row.severity, row.record_id
    for row in _catalogue_rows("formula"):
        assert row.severity is None, row.record_id
        assert "Inputs:" in row.statement, row.record_id
    for row in _catalogue_rows("term"):
        assert row.statement.strip(), row.record_id
        assert row.severity is None, row.record_id


def test_every_record_names_the_source_register_it_was_read_from() -> None:
    for row in rules.catalogue():
        row.validate()
        assert row.source_module.startswith("construction_pm"), row.record_id
        assert row.source_ref.strip(), row.record_id
        namespace, separator, local = row.record_id.partition("/")
        assert separator and namespace in RECORD_NAMESPACES, row.record_id
        # The id carries the register's own ref, so a reader can grep the row back to its source.
        assert local and local == local.strip() and local == row.source_ref, row.record_id
    ids = [row.record_id for row in rules.catalogue()]
    assert len(ids) == len(set(ids))
    assert {row.record_id.partition("/")[0] for row in rules.catalogue()} == RECORD_NAMESPACES


def test_every_schedule_check_is_described_in_prose_not_by_its_identifier() -> None:
    """A rule the assistant can search must say what triggers it, not repeat its own id.

    ``_schedule_check_records`` falls back to "schedule check <ID>" when a rule id has no note, so a
    newly declared analysis stays searchable and looks complete while its statement carries no meaning.
    Each note is written from the Help v26 paragraph that defines the analysis, which is why the control
    is per rule rather than per count: the threshold analyses were the two that slipped through.
    """

    declared = {
        enum_value(rule.rule_id) for rule in schedule_checks.SCHEDULE_CHECK_RULES
    }
    assert declared == set(rules._SCHEDULE_CHECK_NOTES), (
        sorted(declared - set(rules._SCHEDULE_CHECK_NOTES)),
        sorted(set(rules._SCHEDULE_CHECK_NOTES) - declared),
    )
    for row in _catalogue_rows("rule", "construction_pm.scheduling.schedule_checks"):
        note = rules._SCHEDULE_CHECK_NOTES[row.source_ref]
        assert note.strip(), row.record_id
        assert row.source_ref.lower() not in note.lower(), row.record_id
        assert row.statement == f"Reported when {note}.", row.record_id
        assert "schedule check" not in row.statement.lower(), row.record_id


def test_every_formula_delegates_to_a_real_canonical_callable() -> None:
    """The catalogue may name a calculator, but never become one."""

    formula_rows = _catalogue_rows("formula")
    assert formula_rows
    for row in formula_rows:
        assert row.calculator, row.record_id
        target = _resolve_dotted(row.calculator)
        assert callable(target), row.record_id
    assert {row.calculator for row in formula_rows} == {
        "construction_pm.p6_formula_engine.evaluate_formula"
    }
    # The delegated callable is the real engine, not a shim inside intelligence.
    assert _resolve_dotted("construction_pm.p6_formula_engine.evaluate_formula").__module__ == (
        "construction_pm.p6_formula_engine"
    )
    assert rules.undelegated_formula_records() == ()


def test_the_control_proves_the_calculator_check_has_teeth() -> None:
    """A negative control: the same resolution refuses a path that does not exist."""

    with pytest.raises((ImportError, AttributeError)):
        _resolve_dotted("construction_pm.intelligence.not_a_calculator")
    with pytest.raises((ImportError, AttributeError)):
        _resolve_dotted("construction_pm.not_a_module.evaluate_anything")


def test_the_package_holds_no_second_calculation_kernel() -> None:
    """No name in the intelligence package may calculate, evaluate or compute."""

    names = _function_names(PACKAGE_ROOT)
    offenders = {
        name
        for name in names
        if name.lower().startswith(("calculate", "compute", "level", "crash"))
        or name.lower().startswith("evaluate")
    }
    assert offenders == set(), offenders
    # Control: the scan would find such a name if the engine grew one, because the
    # canonical kernel it delegates to is exactly that kind of name.
    engine = importlib.import_module("construction_pm.p6_formula_engine")
    assert hasattr(engine, "evaluate_formula")
    assert engine.evaluate_formula.__module__ == "construction_pm.p6_formula_engine"
    assert "evaluate_formula" in _function_names(Path(engine.__file__).parent)


def test_the_package_never_imports_a_network_or_provider_module() -> None:
    """Component 1 is offline by construction: no provider, no socket, no key."""

    banned = {
        "socket",
        "ssl",
        "httpx",
        "requests",
        "urllib",
        "urllib3",
        "openai",
        "anthropic",
        "ollama",
        "grpc",
        "http.client",
    }
    imported: set[str] = set()
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module)
    leaked = {name for name in imported if name in banned or name.split(".")[0] in banned}
    assert leaked == set(), leaked


def test_search_is_deterministic_and_breaks_ties_by_record_id() -> None:
    first = rules.search_records("critical path float")
    second = rules.search_records("critical path float")
    assert [match.record.record_id for match in first] == [
        match.record.record_id for match in second
    ]
    ordered = sorted(first, key=lambda match: (-match.score, match.record.record_id))
    assert [match.record.record_id for match in ordered] == [
        match.record.record_id for match in first
    ]
    assert all(match.score > 0 for match in first)
    assert all(match.matched_terms for match in first)


@pytest.mark.parametrize(
    ("query", "expected_record_ids"),
    [
        ("critical path", ("term/critical_path", "formula/FRM-CRIT-001")),
        ("work breakdown structure", ("term/wbs", "formula/FRM-CAP-001")),
        ("earned value cost performance index", ("term/cpi", "formula/FRM-EVM-001")),
        ("resource leveling conflict", ("term/leveling", "checker/BR-07")),
        ("calendar working day hours", ("term/working_day", "fact/calendar_time_periods")),
        ("risk register probability impact", ("term/risk", "checker/FK-08")),
        ("baseline variance", ("checker/BR-01", "term/baseline")),
        ("float", ("formula/FRM-TF-001", "schedule-check/NEGATIVE_FLOAT")),
    ],
)
def test_search_answers_the_engineering_questions_the_brief_names(
    query: str, expected_record_ids: tuple[str, ...]
) -> None:
    hits = {match.record.record_id for match in rules.search_records(query, limit=12)}
    assert set(expected_record_ids) <= hits, (query, sorted(hits))


def test_search_refuses_an_unreadable_query_with_typed_codes() -> None:
    with pytest.raises(IntelligenceError) as exc:
        rules.search_records("   ")
    assert exc.value.code == "INTELLIGENCE_QUERY_REQUIRED"
    with pytest.raises(IntelligenceError) as exc:
        rules.search_records("---")
    assert exc.value.code == "INTELLIGENCE_QUERY_TERMS_EMPTY"
    with pytest.raises(IntelligenceError) as exc:
        rules.search_records("float", kind="not-a-kind")
    assert exc.value.code == "INTELLIGENCE_RECORD_KIND_INVALID"
    with pytest.raises(IntelligenceError) as exc:
        rules.record("term/does_not_exist")
    assert exc.value.code == "INTELLIGENCE_RECORD_UNKNOWN"


def test_filters_select_a_kind_or_a_domain_without_a_second_index() -> None:
    formulas = rules.search_records("formula float", kind="formula", limit=18)
    assert formulas
    assert all(match.record.kind == "formula" for match in formulas)
    schedule = rules.search_records("float", domain="schedule", limit=12)
    assert schedule
    assert all(match.record.domain == "schedule" for match in schedule)
    assert not rules.search_records("float", domain="procurement", limit=12)


def test_hour_and_length_conversions_are_exact_decimals() -> None:
    assert units.convert_quantity(1, "hour", "second").value == Decimal("3600")
    assert units.convert_quantity(250, "centimetre", "metre").value == Decimal("2.5")
    assert units.convert_quantity(1, "metre", "millimetre").value == Decimal("1000")
    assert units.convert_quantity(50, "percent", "fraction").value == Decimal("0.5")
    assert units.convert_quantity(1, "tonne", "kilogram").value == Decimal("1000")
    # Repeating a conversion cannot drift: same input, same text out.
    twice = units.convert_quantity(7, "square_metre", "square_centimetre")
    once = units.convert_quantity(7, "square_metre", "square_centimetre")
    assert twice.as_dict() == once.as_dict()


def test_calendar_durations_report_the_factors_they_used() -> None:
    """A day is only answerable with its calendar, and the answer says which one."""

    default = units.convert_quantity(5, "day", "hour")
    assert default.value == Decimal("40")
    assert default.calendar_dependent is True
    assert default.factors_used["hours_per_day"] == "8"

    short_calendar = CalendarTimePeriodFactors(
        hours_per_day=Decimal("6"),
        hours_per_week=Decimal("30"),
        hours_per_month=Decimal("120"),
        hours_per_year=Decimal("1560"),
    )
    measured = units.convert_quantity(5, "day", "hour", time_factors=short_calendar)
    assert measured.value == Decimal("30")
    assert measured.factors_used["hours_per_day"] == "6"
    assert measured.value != default.value

    # A physical unit never claims a calendar dependency it does not have.
    exact = units.convert_quantity(2, "working-hour", "hour")
    assert exact.value == Decimal("2")
    assert exact.calendar_dependent is False
    assert exact.factors_used == {}


def test_incompatible_or_unreadable_quantities_are_refused() -> None:
    with pytest.raises(IntelligenceError) as exc:
        units.convert_quantity(1, "metre", "working-day")
    assert exc.value.code == "INTELLIGENCE_UNIT_DIMENSION_MISMATCH"
    with pytest.raises(IntelligenceError) as exc:
        units.unit_definition("furlong-per-fortnight")
    assert exc.value.code == "INTELLIGENCE_UNIT_UNKNOWN"
    with pytest.raises(IntelligenceError) as exc:
        units.unit_definition("")
    assert exc.value.code == "INTELLIGENCE_UNIT_REQUIRED"
    with pytest.raises(IntelligenceError) as exc:
        units.convert_quantity("abc", "hour", "second")
    assert exc.value.code == "INTELLIGENCE_QUANTITY_INVALID"
    with pytest.raises(IntelligenceError) as exc:
        units.convert_quantity(True, "hour", "second")
    assert exc.value.code == "INTELLIGENCE_QUANTITY_INVALID"
    with pytest.raises(IntelligenceError) as exc:
        units.convert_quantity(Decimal("Infinity"), "hour", "second")
    assert exc.value.code == "INTELLIGENCE_QUANTITY_INVALID"

    assert units.validate_quantity(-3, "working-day", non_negative=True).code == (
        "INTELLIGENCE_QUANTITY_NEGATIVE"
    )
    assert units.validate_quantity(-3, "working-day", non_negative=False).ok is True
    assert units.validate_quantity("1" * 20, "each").code == "INTELLIGENCE_QUANTITY_OVERFLOW"
    assert units.compatible("working-day", "hour") is True
    assert units.compatible("working-day", "metre") is False
    assert units.compatible("working-day", "not-a-unit") is False


def test_cubi_duration_units_come_from_the_scheduling_enum() -> None:
    """The engine speaks CUBI's own duration contract, spelled exactly as it is."""

    assert units.CUBI_DURATION_UNITS == tuple(member.value for member in DurationUnit)
    registered = {row["unit"] for row in units.unit_registry()}
    assert set(units.CUBI_DURATION_UNITS) <= registered
    for spelling in units.CUBI_DURATION_UNITS:
        definition = units.unit_definition(spelling)
        assert definition.dimension == "duration"
        assert units.dimension_of(spelling) == "duration"
        assert units.validate_quantity("5", spelling).ok is True
    # A working day is the calendar's working hours; a working hour is 3600 seconds.
    assert units.unit_definition("working-day").calendar_period == "hours_per_day"
    assert units.unit_definition("working-hour").to_base == Decimal("3600")
    assert units.unit_definition("wd").unit == "working-day"
    assert units.unit_definition("wh").unit == "working-hour"
    assert units.unit_definition("working days").unit == "working-day"


@pytest.mark.parametrize(
    ("source", "expected_unit", "expected_value"),
    [
        ("day", "working-day", "3"),
        ("working-day", "working-day", "3"),
        ("week", "working-day", "15"),
        ("month", "working-day", "60"),
        ("year", "working-day", "780"),
        ("hour", "working-hour", "3"),
        ("working-hour", "working-hour", "3"),
        ("minute", "working-hour", "0.05"),
        ("second", "working-hour", "0.000833333333"),
    ],
)
def test_any_registered_duration_lands_in_a_cubi_unit(
    source: str, expected_unit: str, expected_value: str
) -> None:
    contract = units.to_duration_contract(3, source)
    assert contract.target_unit == expected_unit
    assert contract.target_unit in units.CUBI_DURATION_UNITS
    assert contract.value == Decimal(expected_value)
    assert contract.source_unit == units.unit_definition(source).unit


def test_duration_contract_refuses_a_unit_that_is_not_a_duration() -> None:
    with pytest.raises(IntelligenceError) as exc:
        units.duration_contract_unit("metre")
    assert exc.value.code == "INTELLIGENCE_UNIT_DIMENSION_MISMATCH"
    with pytest.raises(IntelligenceError) as exc:
        units.to_duration_contract(2, "not-a-unit")
    assert exc.value.code == "INTELLIGENCE_UNIT_UNKNOWN"


def test_a_week_converts_through_the_projects_own_calendar_factors() -> None:
    """Working days per week follow the calendar, so the answer is not a constant."""

    standard = units.to_duration_contract(2, "week")
    assert standard.value == Decimal("10")
    four_day = CalendarTimePeriodFactors(
        hours_per_day=Decimal("8"),
        hours_per_week=Decimal("32"),
        hours_per_month=Decimal("128"),
        hours_per_year=Decimal("1664"),
    )
    measured = units.to_duration_contract(2, "week", time_factors=four_day)
    assert measured.value == Decimal("8")
    assert measured.factors_used["hours_per_week"] == "32"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5 working-day", (Decimal("5"), "working-day")),
        ("5 working days", (Decimal("5"), "working-day")),
        ("4 working-hour", (Decimal("4"), "working-hour")),
        ("3 wd", (Decimal("3"), "working-day")),
        ("18 h", (Decimal("18"), "hour")),
        ("250 cm", (Decimal("250"), "centimetre")),
        ("A-100 3 weeks", (Decimal("3"), "week")),
        ("10m-5", (Decimal("10"), "metre")),
        ("5 روز کاری", (Decimal("5"), "working-day")),
        ("7 روز", (Decimal("7"), "day")),
    ],
)
def test_quantity_reading_only_binds_a_registered_spelling(
    text: str, expected: tuple[Decimal, str]
) -> None:
    assert units.parse_quantity(text) == expected


@pytest.mark.parametrize("text", ["5", "3-days", "", None, "5 blobs", "12", "delay now"])
def test_an_unreadable_unit_produces_no_number_rather_than_a_guess(
    text: object,
) -> None:
    assert units.parse_quantity(text) is None


def test_quantity_span_reports_the_text_it_actually_read() -> None:
    text = "extend A-101 by 5 working days now"
    scanned = units.scan_quantity(text)
    assert scanned is not None
    assert scanned.amount == Decimal("5")
    assert scanned.unit == "working-day"
    assert scanned.start == text.index("5 working days")
    assert text[scanned.start : scanned.end] == "5 working days"
    # An identifier's digits are not a quantity: reading resumes at the next number.
    resumed = units.scan_quantity("delay A-101 by 3 wd please")
    assert resumed is not None
    assert (resumed.amount, resumed.unit) == (Decimal("3"), "working-day")
    assert resumed.start == "delay A-101 by 3 wd please".index("3 wd")


def test_no_two_registered_units_share_a_spelling() -> None:
    seen: dict[str, str] = {}
    for definition in units.UNITS:
        for token in (definition.unit, definition.symbol, *definition.aliases):
            key = token.strip().lower()
            assert key, definition.unit
            assert seen.setdefault(key, definition.unit) == definition.unit, key
    # Control: the alias lookup cannot silently shadow another unit.
    assert units.unit_definition("d").unit == "day"
    assert units.unit_definition("dy").unit == "day"
    assert units.unit_definition("wd").unit == "working-day"


def test_digests_are_stable_and_a_planted_change_moves_them() -> None:
    assert units.units_digest() == units.units_digest()
    assert rules.catalogue_digest() == rules.catalogue_digest()
    wbs = {"record_id": "term/wbs", "kind": "term", "statement": "hierarchical scope"}
    cost = {"record_id": "term/cost", "kind": "term", "statement": "planned spend"}
    # Field order is canonicalised, so the digest keys on content, not dict shape.
    assert canonical_digest([wbs]) == canonical_digest(
        [{"statement": "hierarchical scope", "record_id": "term/wbs", "kind": "term"}]
    )
    rows = [wbs, cost]
    # Row order is part of the digest, which is why the catalogue sorts before digesting.
    assert canonical_digest(rows) != canonical_digest(list(reversed(rows)))
    mutated = [dict(wbs), dict(cost)]
    mutated[0]["statement"] = "hierarchical scope!"
    assert canonical_digest(rows) != canonical_digest(mutated)
    # The catalogue digest covers every visible field of every row.
    assert rules.catalogue_digest() == canonical_digest(
        [
            {
                "record_id": row.record_id,
                "kind": row.kind,
                "domain": row.domain,
                "severity": row.severity,
                "calculator": row.calculator,
                "source": f"{row.source_module}:{row.source_ref}",
                "statement": row.statement,
            }
            for row in sorted(rules.catalogue(), key=lambda item: item.record_id)
        ]
    )
    planted = sorted(rules.catalogue(), key=lambda item: item.record_id)
    planted[0] = replace(planted[0], statement=planted[0].statement + " (planted)")
    assert rules.catalogue_digest() != canonical_digest(
        [
            {
                "record_id": row.record_id,
                "kind": row.kind,
                "domain": row.domain,
                "severity": row.severity,
                "calculator": row.calculator,
                "source": f"{row.source_module}:{row.source_ref}",
                "statement": row.statement,
            }
            for row in planted
        ]
    )
    # Persian terminology is digested as itself, so a term edit cannot hide.
    assert canonical_digest([{"t": "مسیر بحرانی"}]) != canonical_digest([{"t": "مسیر بحرانی!"}])
    assert canonical_digest([{"a": 1}]) != canonical_digest([{"a": 2}])


def test_rule_register_rows_are_serialisable_and_versioned() -> None:
    rows = rules.rule_register()
    assert len(rows) == len(rules.catalogue())
    payload = json.dumps(rows, ensure_ascii=False, sort_keys=True)
    assert json.loads(payload) == list(rows)
    assert all("/" in row["record_id"] for row in rows)
    for row in rows:
        assert row["version"] == INTELLIGENCE_VERSION
        assert row["kind"] in RECORD_KINDS


def test_catalogue_stats_match_the_rows_they_summarise() -> None:
    stats = rules.catalogue_stats()
    rows = rules.catalogue()
    assert stats["records"] == len(rows)
    by_kind: dict[str, int] = {}
    for row in rows:
        by_kind[row.kind] = by_kind.get(row.kind, 0) + 1
    assert stats["by_kind"] == by_kind
    assert stats["delegated_to_canonical_service"] == sum(
        1 for row in rows if row.calculator
    )
    assert stats["digest"] == rules.catalogue_digest()
    assert stats["version"] == rules.CATALOGUE_VERSION


@pytest.mark.parametrize("concept_id", sorted(BRIEF_SUBJECT_AREAS))
def test_each_brief_subject_area_has_a_defined_concept(concept_id: str) -> None:
    entry = concept(concept_id)
    assert entry.domain == BRIEF_SUBJECT_AREAS[concept_id], concept_id
    assert entry.definition.strip(), concept_id
    assert entry.canonical_en.strip(), concept_id
    assert set(entry.by_language) == set(LANGUAGES), concept_id


def test_abbreviations_and_synonyms_resolve_to_the_same_concept() -> None:
    assert "critical_path" in {hit[0] for hit in lookup_term("CPM")}
    assert "wbs" in {hit[0] for hit in lookup_term("WBS")}
    assert "earned_value" in {hit[0] for hit in lookup_term("EVM")}
    # The Persian spelling of the same idea reaches the same concept id.
    assert "critical_path" in {hit[0] for hit in lookup_term("مسیر بحرانی")}
    assert lookup_term("not-an-engineering-term") == ()


def test_terminology_covers_all_ten_languages() -> None:
    coverage = language_coverage()
    assert set(coverage) == set(LANGUAGES)
    for language, report in coverage.items():
        assert report["concepts"] == report["of_total"] == len(ENGINEERING_CONCEPTS), language
        assert report["terms"] > 0, language

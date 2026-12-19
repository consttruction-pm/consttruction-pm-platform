"""CUBI engineering intelligence: deterministic rules, units, terminology, language.

Two halves, one package:

* :mod:`construction_pm.intelligence.units`, :mod:`~construction_pm.intelligence.concepts`
  and :mod:`~construction_pm.intelligence.rules` are the engineering knowledge and
  rules engine. It indexes the registers CUBI already owns (Project Checker,
  schedule checks, the P6 formula reference, the domain enums), publishes exact
  unit conversions, and carries ten-language engineering terminology.
* :mod:`construction_pm.intelligence.language` is the lightweight language engine:
  detection, normalisation, typo and mixed-language tolerance, intent
  classification, entity extraction, and resolution of a natural-language request
  into a *registered* typed command. It is offline and contains no model, no
  embedding index and no provider credential.

The invariant both halves obey: engineering values are computed by the Shared
Scheduling Core and the canonical application services. This package can explain,
convert, validate and route — it can never produce a schedule number itself.
"""
from __future__ import annotations

from .concepts import (
    ENGINEERING_CONCEPTS,
    LANGUAGES,
    EngineeringConcept,
    concept,
    concept_records,
    concepts_digest,
    language_coverage,
    lookup_term,
)
from .contracts import (
    INTELLIGENCE_VERSION,
    EngineeringRecord,
    IntelligenceError,
    RECORD_DOMAINS,
    RECORD_KINDS,
)
from .rules import (
    CATALOGUE_VERSION,
    RecordMatch,
    calculator_for,
    catalogue,
    catalogue_digest,
    catalogue_stats,
    record,
    rule_register,
    search_records,
    undelegated_formula_records,
)
from .units import (
    CUBI_DURATION_UNITS,
    DIMENSIONS,
    QuantityConversion,
    UnitDefinition,
    compatible,
    convert_quantity,
    dimension_of,
    duration_contract_unit,
    parse_quantity,
    to_duration_contract,
    unit_definition,
    unit_registry,
    units_digest,
    validate_quantity,
)

__all__ = [
    "CATALOGUE_VERSION",
    "CUBI_DURATION_UNITS",
    "DIMENSIONS",
    "ENGINEERING_CONCEPTS",
    "INTELLIGENCE_VERSION",
    "LANGUAGES",
    "EngineeringConcept",
    "EngineeringRecord",
    "IntelligenceError",
    "QuantityConversion",
    "RECORD_DOMAINS",
    "RECORD_KINDS",
    "RecordMatch",
    "UnitDefinition",
    "calculator_for",
    "catalogue",
    "catalogue_digest",
    "catalogue_stats",
    "compatible",
    "concept",
    "concept_records",
    "concepts_digest",
    "convert_quantity",
    "dimension_of",
    "duration_contract_unit",
    "language_coverage",
    "lookup_term",
    "parse_quantity",
    "record",
    "rule_register",
    "search_records",
    "to_duration_contract",
    "undelegated_formula_records",
    "unit_definition",
    "unit_registry",
    "units_digest",
    "validate_quantity",
]

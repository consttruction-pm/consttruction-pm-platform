"""Slice 8 — Round-Trip Verification Framework.

Automates source → XLSX → import → database → XLSX comparisons with field-level
evidence, checksums, and mismatch classification. Every difference is classified
as EXACT_MATCH, DOCUMENTED_SEMANTIC_TRANSFORMATION, UNSUPPORTED_WITH_EXPLICIT_WARNING,
or UNEXPLAINED_MISMATCH. Zero unexplained mismatches is the acceptance criterion.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Mapping, Sequence


class MatchClassification(Enum):
    EXACT_MATCH = "exact_match"
    DOCUMENTED_SEMANTIC_TRANSFORMATION = "documented_semantic_transformation"
    UNSUPPORTED_WITH_EXPLICIT_WARNING = "unsupported_with_explicit_warning"
    UNEXPLAINED_MISMATCH = "unexplained_mismatch"


@dataclass(frozen=True)
class FieldComparison:
    entity: str
    record_key: str
    field_name: str
    source_value: Any
    target_value: Any
    classification: MatchClassification
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "record_key": self.record_key,
            "field_name": self.field_name,
            "source_value": _safe_value(self.source_value),
            "target_value": _safe_value(self.target_value),
            "classification": self.classification.value,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class DocumentedTransformation:
    entity: str
    field_name: str
    source_type: str
    target_type: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "field_name": self.field_name,
            "source_type": self.source_type,
            "target_type": self.target_type,
            "description": self.description,
        }


@dataclass
class RoundTripReport:
    source_checksum: str = ""
    export_checksum: str = ""
    reimport_checksum: str = ""
    total_fields_compared: int = 0
    exact_matches: int = 0
    documented_transformations: int = 0
    unsupported_warnings: int = 0
    unexplained_mismatches: int = 0
    comparisons: list[FieldComparison] = field(default_factory=list)
    documented_transforms: list[DocumentedTransformation] = field(default_factory=list)
    source_format: str = ""
    target_format: str = ""
    timestamp: str = ""
    project_id: str = ""
    blocked_reason: str = ""

    @property
    def is_accepted(self) -> bool:
        return self.unexplained_mismatches == 0 and not self.is_blocked

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocked_reason)

    def summary(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "source_format": self.source_format,
            "target_format": self.target_format,
            "source_checksum": self.source_checksum,
            "export_checksum": self.export_checksum,
            "reimport_checksum": self.reimport_checksum,
            "total_fields_compared": self.total_fields_compared,
            "exact_matches": self.exact_matches,
            "documented_transformations": self.documented_transformations,
            "unsupported_warnings": self.unsupported_warnings,
            "unexplained_mismatches": self.unexplained_mismatches,
            "is_accepted": self.is_accepted,
            "is_blocked": self.is_blocked,
            "blocked_reason": self.blocked_reason,
            "timestamp": self.timestamp,
            "documented_transforms": [t.to_dict() for t in self.documented_transforms],
            "unexplained_details": [
                c.to_dict() for c in self.comparisons
                if c.classification == MatchClassification.UNEXPLAINED_MISMATCH
            ],
        }


class RoundTripVerifier:
    """Compares source data against re-exported data after an import cycle.

    The verifier does not perform the import or export itself. It receives
    the source and target data structures and produces a classification report.
    """

    def __init__(self) -> None:
        self._documented_transforms: dict[str, dict[str, DocumentedTransformation]] = {}
        self._unsupported_fields: dict[str, set[str]] = {}

    def register_documented_transformation(
        self,
        entity: str,
        field_name: str,
        *,
        source_type: str,
        target_type: str,
        description: str,
    ) -> None:
        key = f"{entity}.{field_name}"
        self._documented_transforms.setdefault(entity, {})[field_name] = (
            DocumentedTransformation(
                entity=entity,
                field_name=field_name,
                source_type=source_type,
                target_type=target_type,
                description=description,
            )
        )

    def register_unsupported_field(self, entity: str, field_name: str) -> None:
        self._unsupported_fields.setdefault(entity, set()).add(field_name)

    def verify_round_trip(
        self,
        source_data: Mapping[str, Sequence[Mapping[str, Any]]],
        target_data: Mapping[str, Sequence[Mapping[str, Any]]],
        *,
        identity_field: str = "id",
        project_id: str = "",
        source_format: str = "",
        target_format: str = "",
    ) -> RoundTripReport:
        report = RoundTripReport(
            project_id=project_id,
            source_format=source_format,
            target_format=target_format,
            timestamp=datetime.now().astimezone().isoformat(),
        )

        source_bytes = json.dumps(
            _normalize_for_hash(source_data), sort_keys=True
        ).encode("utf-8")
        report.source_checksum = hashlib.sha256(source_bytes).hexdigest()

        target_bytes = json.dumps(
            _normalize_for_hash(target_data), sort_keys=True
        ).encode("utf-8")
        report.export_checksum = hashlib.sha256(target_bytes).hexdigest()

        all_entities = set(source_data.keys()) | set(target_data.keys())

        for entity in sorted(all_entities):
            source_records = source_data.get(entity, [])
            target_records = target_data.get(entity, [])
            self._compare_entity(
                report,
                entity,
                source_records,
                target_records,
                identity_field=identity_field,
            )

        report.documented_transforms = self._collect_documented_transforms(
            all_entities
        )

        return report

    def create_blocked_report(
        self,
        *,
        project_id: str,
        reason: str,
        source_format: str = "",
    ) -> RoundTripReport:
        return RoundTripReport(
            project_id=project_id,
            source_format=source_format,
            blocked_reason=reason,
            timestamp=datetime.now().astimezone().isoformat(),
        )

    def _compare_entity(
        self,
        report: RoundTripReport,
        entity: str,
        source_records: Sequence[Mapping[str, Any]],
        target_records: Sequence[Mapping[str, Any]],
        *,
        identity_field: str,
    ) -> None:
        source_by_key: dict[str, Mapping[str, Any]] = {}
        for rec in source_records:
            key = str(rec.get(identity_field, ""))
            if key:
                source_by_key[key] = rec

        target_by_key: dict[str, Mapping[str, Any]] = {}
        for rec in target_records:
            key = str(rec.get(identity_field, ""))
            if key:
                target_by_key[key] = rec

        all_keys = set(source_by_key.keys()) | set(target_by_key.keys())

        for key in sorted(all_keys):
            source_rec = source_by_key.get(key, {})
            target_rec = target_by_key.get(key, {})
            all_fields = set(source_rec.keys()) | set(target_rec.keys())

            for field_name in sorted(all_fields):
                source_val = source_rec.get(field_name)
                target_val = target_rec.get(field_name)
                report.total_fields_compared += 1

                classification = self._classify_field(
                    entity, field_name, source_val, target_val
                )

                comparison = FieldComparison(
                    entity=entity,
                    record_key=key,
                    field_name=field_name,
                    source_value=source_val,
                    target_value=target_val,
                    classification=classification,
                )
                report.comparisons.append(comparison)

                if classification == MatchClassification.EXACT_MATCH:
                    report.exact_matches += 1
                elif classification == MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION:
                    report.documented_transformations += 1
                elif classification == MatchClassification.UNSUPPORTED_WITH_EXPLICIT_WARNING:
                    report.unsupported_warnings += 1
                elif classification == MatchClassification.UNEXPLAINED_MISMATCH:
                    report.unexplained_mismatches += 1

    def _classify_field(
        self,
        entity: str,
        field_name: str,
        source_val: Any,
        target_val: Any,
    ) -> MatchClassification:
        unsupported = self._unsupported_fields.get(entity, set())
        if field_name in unsupported:
            return MatchClassification.UNSUPPORTED_WITH_EXPLICIT_WARNING

        if _values_equivalent(source_val, target_val):
            return MatchClassification.EXACT_MATCH

        entity_transforms = self._documented_transforms.get(entity, {})
        if field_name in entity_transforms:
            return MatchClassification.DOCUMENTED_SEMANTIC_TRANSFORMATION

        return MatchClassification.UNEXPLAINED_MISMATCH

    def _collect_documented_transforms(
        self, entities: set[str]
    ) -> list[DocumentedTransformation]:
        result: list[DocumentedTransformation] = []
        for entity in sorted(entities):
            transforms = self._documented_transforms.get(entity, {})
            result.extend(transforms.values())
        return result


def _values_equivalent(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float, Decimal)) and isinstance(b, (int, float, Decimal)):
        return Decimal(str(a)) == Decimal(str(b))
    if isinstance(a, str) and isinstance(b, str):
        return a.strip() == b.strip()
    if isinstance(a, (datetime, date)) and isinstance(b, (datetime, date)):
        return a.isoformat() == b.isoformat()
    if isinstance(a, (datetime, date)) and isinstance(b, str):
        return a.isoformat() == b.strip()
    if isinstance(a, str) and isinstance(b, (datetime, date)):
        return a.strip() == b.isoformat()
    return str(a) == str(b)


def _normalize_for_hash(data: Any) -> Any:
    if data is None:
        return None
    if isinstance(data, bool):
        return data
    if isinstance(data, (int, float)):
        return str(Decimal(str(data)))
    if isinstance(data, Decimal):
        return str(data)
    if isinstance(data, (datetime, date)):
        return data.isoformat()
    if isinstance(data, str):
        return data.strip()
    if isinstance(data, Mapping):
        return {k: _normalize_for_hash(v) for k, v in sorted(data.items())}
    if isinstance(data, Sequence) and not isinstance(data, str):
        return [_normalize_for_hash(item) for item in data]
    return str(data)


def _safe_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)

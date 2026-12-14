"""Slice 7 — Reverse Mapping and Export Reconciliation.

Provides bidirectional field mapping: the forward engine maps source → target
during import; this module maps target → source during export. It also ensures
that exports are based on persisted canonical data, not the original import file,
and explicitly reports unsupported fields and lossy transformations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Mapping, Sequence

from .fidelity import CellDataType, CellCoordinate
from .mapping import EntityMapping, FieldMapping


class TransformationLossKind(Enum):
    NONE = "none"
    PRECISION = "precision"
    TYPE_COERCION = "type_coercion"
    TRUNCATION = "truncation"
    UNSUPPORTED = "unsupported"
    IDENTITY_REMAPPED = "identity_remapped"


@dataclass(frozen=True)
class ReverseFieldMapping:
    source_field: str
    target_entity: str
    target_field: str
    reverse_transformation: Callable[[Any], Any] | None = None
    loss_kind: TransformationLossKind = TransformationLossKind.NONE
    loss_detail: str = ""
    is_supported: bool = True


@dataclass(frozen=True)
class UnsupportedFieldReport:
    target_entity: str
    target_field: str
    value: Any
    reason: str
    coordinate: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_entity": self.target_entity,
            "target_field": self.target_field,
            "value": _safe_value(self.value),
            "reason": self.reason,
            "coordinate": self.coordinate,
        }


@dataclass(frozen=True)
class LossyTransformationReport:
    target_entity: str
    target_field: str
    source_field: str
    original_value: Any
    exported_value: Any
    loss_kind: TransformationLossKind
    loss_detail: str
    coordinate: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_entity": self.target_entity,
            "target_field": self.target_field,
            "source_field": self.source_field,
            "original_value": _safe_value(self.original_value),
            "exported_value": _safe_value(self.exported_value),
            "loss_kind": self.loss_kind.value,
            "loss_detail": self.loss_detail,
            "coordinate": self.coordinate,
        }


@dataclass
class ExportReconciliationReport:
    entity_name: str
    total_fields_exported: int = 0
    total_fields_unsupported: int = 0
    total_fields_lossy: int = 0
    unsupported_fields: list[UnsupportedFieldReport] = field(default_factory=list)
    lossy_transforms: list[LossyTransformationReport] = field(default_factory=list)
    source_file: str = ""
    export_timestamp: str = ""
    identity_map: dict[str, str] = field(default_factory=dict)

    @property
    def has_unsupported(self) -> bool:
        return self.total_fields_unsupported > 0

    @property
    def has_lossy(self) -> bool:
        return self.total_fields_lossy > 0

    def summary(self) -> dict[str, Any]:
        return {
            "entity_name": self.entity_name,
            "total_fields_exported": self.total_fields_exported,
            "total_fields_unsupported": self.total_fields_unsupported,
            "total_fields_lossy": self.total_fields_lossy,
            "unsupported_fields": [f.to_dict() for f in self.unsupported_fields],
            "lossy_transforms": [t.to_dict() for t in self.lossy_transforms],
            "source_file": self.source_file,
            "export_timestamp": self.export_timestamp,
            "identity_map_size": len(self.identity_map),
        }


class ReverseMappingEngine:
    """Maps target entity fields back to source export fields.

    Built from an existing forward EntityMapping, it inverts each field mapping
    and records any loss or unsupported transformations.
    """

    def __init__(self) -> None:
        self._entities: dict[str, list[ReverseFieldMapping]] = {}
        self._unsupported_target_fields: dict[str, set[str]] = {}

    def register_forward_mapping(self, entity_mapping: EntityMapping) -> None:
        reverse_mappings: list[ReverseFieldMapping] = []
        for fm in entity_mapping.field_mappings:
            loss_kind, loss_detail = _assess_transformation_loss(fm)
            reverse_mappings.append(
                ReverseFieldMapping(
                    source_field=fm.source_field,
                    target_entity=fm.target_entity,
                    target_field=fm.target_field,
                    reverse_transformation=fm.transformation,
                    loss_kind=loss_kind,
                    loss_detail=loss_detail,
                    is_supported=True,
                )
            )
        self._entities[entity_mapping.entity_name] = reverse_mappings

    def register_unsupported_field(
        self, entity_name: str, target_field: str, reason: str
    ) -> None:
        if entity_name not in self._unsupported_target_fields:
            self._unsupported_target_fields[entity_name] = set()
        self._unsupported_target_fields[entity_name].add(target_field)

    def get_reverse_mappings(self, entity_name: str) -> list[ReverseFieldMapping]:
        return list(self._entities.get(entity_name, []))

    def is_field_supported(self, entity_name: str, target_field: str) -> bool:
        unsupported = self._unsupported_target_fields.get(entity_name, set())
        return target_field not in unsupported

    def export_record(
        self,
        entity_name: str,
        persisted_data: Mapping[str, Any],
        *,
        coordinate_prefix: str | None = None,
    ) -> tuple[dict[str, Any], ExportReconciliationReport]:
        report = ExportReconciliationReport(entity_name=entity_name)
        reverse_mappings = self.get_reverse_mappings(entity_name)
        exported: dict[str, Any] = {}

        for rm in reverse_mappings:
            report.total_fields_exported += 1
            target_value = persisted_data.get(rm.target_field)

            if rm.reverse_transformation is not None:
                try:
                    source_value = rm.reverse_transformation(target_value)
                except Exception as exc:
                    source_value = target_value
                    rm_loss = TransformationLossKind.TYPE_COERCION
                    report.lossy_transforms.append(
                        LossyTransformationReport(
                            target_entity=entity_name,
                            target_field=rm.target_field,
                            source_field=rm.source_field,
                            original_value=target_value,
                            exported_value=source_value,
                            loss_kind=rm_loss,
                            loss_detail=f"Reverse transformation failed: {exc}",
                            coordinate=coordinate_prefix,
                        )
                    )
                    report.total_fields_lossy += 1
            else:
                source_value = target_value

            if rm.loss_kind != TransformationLossKind.NONE:
                report.lossy_transforms.append(
                    LossyTransformationReport(
                        target_entity=entity_name,
                        target_field=rm.target_field,
                        source_field=rm.source_field,
                        original_value=target_value,
                        exported_value=source_value,
                        loss_kind=rm.loss_kind,
                        loss_detail=rm.loss_detail,
                        coordinate=coordinate_prefix,
                    )
                )
                report.total_fields_lossy += 1

            exported[rm.source_field] = source_value

        unsupported = self._unsupported_target_fields.get(entity_name, set())
        for target_field in sorted(unsupported):
            value = persisted_data.get(target_field)
            report.unsupported_fields.append(
                UnsupportedFieldReport(
                    target_entity=entity_name,
                    target_field=target_field,
                    value=value,
                    reason="Field has no supported reverse mapping for export",
                    coordinate=coordinate_prefix,
                )
            )
            report.total_fields_unsupported += 1

        return exported, report


class ExportReconciler:
    """Ensures exports are based on persisted canonical data.

    Compares persisted records against the original import data (when available)
    and produces a reconciliation report. This prevents exports from silently
    reflecting stale import-file data rather than the actual persisted state.
    """

    def __init__(self, reverse_engine: ReverseMappingEngine) -> None:
        self._reverse_engine = reverse_engine

    def reconcile_export(
        self,
        entity_name: str,
        persisted_records: Sequence[Mapping[str, Any]],
        *,
        original_import_data: Sequence[Mapping[str, Any]] | None = None,
        identity_key: str = "id",
    ) -> ExportReconciliationReport:
        combined = ExportReconciliationReport(entity_name=entity_name)

        for record in persisted_records:
            exported, report = self._reverse_engine.export_record(
                entity_name, record
            )
            combined.total_fields_exported += report.total_fields_exported
            combined.total_fields_unsupported += report.total_fields_unsupported
            combined.total_fields_lossy += report.total_fields_lossy
            combined.unsupported_fields.extend(report.unsupported_fields)
            combined.lossy_transforms.extend(report.lossy_transforms)

            if identity_key in record:
                combined.identity_map[str(record[identity_key])] = str(
                    record[identity_key]
                )

        if original_import_data is not None:
            combined = self._cross_check_import_vs_persisted(
                combined, entity_name, persisted_records, original_import_data,
                identity_key=identity_key,
            )

        return combined

    def _cross_check_import_vs_persisted(
        self,
        report: ExportReconciliationReport,
        entity_name: str,
        persisted: Sequence[Mapping[str, Any]],
        original_import: Sequence[Mapping[str, Any]],
        *,
        identity_key: str,
    ) -> ExportReconciliationReport:
        persist_by_key: dict[str, Mapping[str, Any]] = {}
        for rec in persisted:
            key = str(rec.get(identity_key, ""))
            if key:
                persist_by_key[key] = rec

        reverse_mappings = self._reverse_engine.get_reverse_mappings(entity_name)
        source_identity_field = None
        for rm in reverse_mappings:
            if rm.target_field == identity_key:
                source_identity_field = rm.source_field
                break

        if source_identity_field is None:
            return report

        for orig in original_import:
            key = str(orig.get(source_identity_field, ""))
            if not key or key not in persist_by_key:
                continue
            persisted_rec = persist_by_key[key]
            for rm in reverse_mappings:
                orig_val = orig.get(rm.source_field)
                persist_val = persisted_rec.get(rm.target_field)
                if orig_val is not None and persist_val is not None:
                    if not _values_equivalent(orig_val, persist_val):
                        report.lossy_transforms.append(
                            LossyTransformationReport(
                                target_entity=entity_name,
                                target_field=rm.target_field,
                                source_field=rm.source_field,
                                original_value=orig_val,
                                exported_value=persist_val,
                                loss_kind=TransformationLossKind.PRECISION,
                                loss_detail="Persisted value differs from original import",
                            )
                        )
                        report.total_fields_lossy += 1

        return report


def _assess_transformation_loss(
    fm: FieldMapping,
) -> tuple[TransformationLossKind, str]:
    if fm.transformation is None:
        return TransformationLossKind.NONE, ""
    name = getattr(fm.transformation, "__name__", repr(fm.transformation))
    if "decimal" in name.lower() or "to_decimal" in name.lower():
        return (
            TransformationLossKind.PRECISION,
            f"Decimal conversion via {name} may alter precision",
        )
    if "date" in name.lower() or "parse_date" in name.lower():
        return (
            TransformationLossKind.TYPE_COERCION,
            f"Date coercion via {name}",
        )
    if "bool" in name.lower():
        return (
            TransformationLossKind.TYPE_COERCION,
            f"Boolean coercion via {name}",
        )
    return TransformationLossKind.NONE, ""


def _values_equivalent(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float, Decimal)) and isinstance(b, (int, float, Decimal)):
        return Decimal(str(a)) == Decimal(str(b))
    if isinstance(a, bool) and isinstance(b, bool):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a.strip() == b.strip()
    return str(a) == str(b)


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

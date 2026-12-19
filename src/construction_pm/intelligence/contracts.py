"""Shared contracts for the CUBI engineering intelligence layer.

The layer separates four kinds of content, and the kind is part of every record:

* ``term``       — what a concept means (vocabulary),
* ``fact``       — an enumerated domain value that CUBI already stores,
* ``rule``       — a validation the platform can report on,
* ``formula``    — an arithmetic definition with an authoritative calculator.

Nothing here computes a schedule, a cost or a risk score. A record that would
need arithmetic carries ``calculator``, the dotted path of the canonical CUBI
service that owns it, and the intelligence layer refuses to evaluate it. That is
what keeps a language model — or a future gateway answer — from silently
overriding the Shared Scheduling Core.
"""
from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Final, Mapping, Sequence

INTELLIGENCE_VERSION: Final[int] = 1

RECORD_KINDS: Final[tuple[str, ...]] = ("term", "fact", "rule", "formula")
RECORD_DOMAINS: Final[tuple[str, ...]] = (
    "general",
    "structure",
    "schedule",
    "calendar",
    "resource",
    "cost",
    "risk",
    "quality",
    "procurement",
    "progress",
    "reporting",
    "governance",
    "data",
)


class IntelligenceError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def canonical_digest(rows: Sequence[Mapping[str, object]]) -> str:
    payload = json.dumps(
        list(rows), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def enum_value(value: object) -> str:
    if isinstance(value, Enum):
        return str(value.value)
    return str(value)


# One fold, used by the terminology index and by every request that looks something
# up in it, so both sides of a comparison are written the same way. Unlike
# ``knowledge.model.normalize_terms`` this keeps combining marks: a Devanagari
# matra is part of the word, and «के» must not fold to «क».
_DIGIT_FOLD: Final = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "0123456789" * 2)
_LETTER_FOLD: Final = str.maketrans(
    {
        "ٱ": "ا",
        "آ": "ا",
        "أ": "ا",
        "إ": "ا",
        "ى": "ي",
        "ی": "ي",
        "ک": "ك",
        "ۏ": "و",
        "ݢ": "g",
    }
)


def fold_term(value: object) -> str:
    """Case-folded, script-unified spelling of a term or a request word."""

    if not isinstance(value, str):
        return ""
    folded = unicodedata.normalize("NFKC", value).lower()
    folded = folded.translate(_DIGIT_FOLD).translate(_LETTER_FOLD)
    folded = "".join(
        character
        for character in folded
        if character not in "\u200c\u200d\u0640\u0307\u00ad"
    )
    return " ".join(folded.split())


@dataclass(frozen=True)
class EngineeringRecord:
    """One searchable engineering item, whatever module it was derived from."""

    record_id: str
    kind: str
    domain: str
    title: str
    statement: str
    severity: str | None = None
    source_module: str = ""
    source_ref: str = ""
    official_sources: tuple[str, ...] = ()
    calculator: str | None = None
    terms: tuple[str, ...] = ()
    version: int = INTELLIGENCE_VERSION

    def validate(self) -> None:
        if not self.record_id.strip():
            raise IntelligenceError("INTELLIGENCE_RECORD_ID_REQUIRED")
        if self.kind not in RECORD_KINDS:
            raise IntelligenceError("INTELLIGENCE_RECORD_KIND_INVALID")
        if self.domain not in RECORD_DOMAINS:
            raise IntelligenceError("INTELLIGENCE_RECORD_DOMAIN_INVALID")
        if not self.title.strip():
            raise IntelligenceError("INTELLIGENCE_RECORD_TITLE_REQUIRED")
        if not self.statement.strip():
            raise IntelligenceError("INTELLIGENCE_RECORD_STATEMENT_REQUIRED")
        if self.version < 1:
            raise IntelligenceError("INTELLIGENCE_RECORD_VERSION_INVALID")
        for url in self.official_sources:
            if not url.startswith("https://"):
                raise IntelligenceError("INTELLIGENCE_RECORD_SOURCE_INVALID")

    def as_dict(self) -> dict[str, object]:
        return {
            "record_id": self.record_id,
            "kind": self.kind,
            "domain": self.domain,
            "title": self.title,
            "statement": self.statement,
            "severity": self.severity,
            "source_module": self.source_module,
            "source_ref": self.source_ref,
            "official_sources": list(self.official_sources),
            "calculator": self.calculator,
            "terms": list(self.terms),
            "version": self.version,
        }


@dataclass(frozen=True)
class LocalizedTerms:
    """Per-language vocabulary for one canonical engineering token."""

    canonical: str
    by_language: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def languages(self) -> tuple[str, ...]:
        return tuple(sorted(self.by_language))


def flatten_localized(entries: Sequence[LocalizedTerms]) -> dict[str, tuple[str, ...]]:
    """Language -> canonical tokens, for scoring and for response vocabulary."""

    index: dict[str, set[str]] = {}
    for entry in entries:
        for language, tokens in entry.by_language.items():
            index.setdefault(language, set()).update(tokens)
        index.setdefault("en", set()).add(entry.canonical)
    return {language: tuple(sorted(values)) for language, values in index.items()}


__all__ = [
    "EngineeringRecord",
    "INTELLIGENCE_VERSION",
    "IntelligenceError",
    "LocalizedTerms",
    "RECORD_DOMAINS",
    "RECORD_KINDS",
    "canonical_digest",
    "decimal_text",
    "enum_value",
    "flatten_localized",
    "fold_term",
]

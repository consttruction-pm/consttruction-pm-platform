"""Deterministic language detection for the ten assistant languages.

``knowledge.locales.detect_locale`` already separates Persian, Arabic, Chinese,
Russian, Japanese, Korean, German, French and English by script and function
words. This module does not restate it: it delegates to it, then adds the three
languages the publication registry has never carried — Hindi (Devanagari),
Turkish and Spanish — which the Latin branch would otherwise silently report as
English.

Turkish and Spanish are decided on letters their neighbours never use (Turkish
 dotted/dotless ``i`` with ``ğ/ş``; Spanish ``ñ`` and inverted punctuation) plus
 high-frequency function words, so a short Latin phrase with no marker still
 falls back to the product default instead of guessing a language.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Final, Mapping

from construction_pm.knowledge import locales as knowledge_locales

from ..contracts import IntelligenceError
from .text import surface_words

ASSISTANT_LANGUAGES: Final[tuple[str, ...]] = (
    "fa",
    "en",
    "ar",
    "tr",
    "fr",
    "de",
    "es",
    "ru",
    "zh",
    "hi",
)

# Engine language code -> CUBI publication locale. A language the publication
# registry does not carry is honest about it: it can be understood, and it is not
# claimed to have reviewed content.
PUBLICATION_LOCALE: Final[Mapping[str, str | None]] = {
    "fa": "fa",
    "en": "en",
    "ar": "ar",
    "tr": None,
    "fr": "fr",
    "de": "de",
    "es": None,
    "ru": "ru",
    "zh": "zh-Hans",
    "hi": None,
}

RTL_LANGUAGES: Final[frozenset[str]] = frozenset({"fa", "ar"})

_SCRIPT_RANGES: Final[Mapping[str, str]] = {
    "devanagari": "[\u0900-\u097f]",
    "hangul": "[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]",
    "kana": "[\u3040-\u30ff\u31f0-\u31ff]",
    "han": "[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]",
    "cyrillic": "[\u0400-\u04ff]",
    "arabic": "[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]",
    "latin": "[A-Za-z\u00c0-\u024f]",
}
_SCRIPT_PATTERNS: Final[Mapping[str, re.Pattern[str]]] = {
    name: re.compile(pattern) for name, pattern in _SCRIPT_RANGES.items()
}

_TRUSTED_BASE_LANGUAGES: Final[frozenset[str]] = frozenset(
    {"fa", "ar", "zh-Hans", "ru", "ja", "ko"}
)

_TURKISH_MARKERS: Final[str] = "ıİğş"
_TURKISH_WORDS: Final[frozenset[str]] = frozenset(
    {
        "bir", "bu", "şu", "için", "nasıl", "ne", "nedir", "göster", "listele",
        "proje", "projenin", "faaliyet", "kaynak", "rapor", "süre", "gecikme",
        "maliyet", "risk", "ilerleme", "onayla", "karşılaştır", "dışa", "aktar",
        "içe", "aktar", "günlük", "haftalık", "aylık", "ve", "ile", "mi", "mı",
    }
)
_SPANISH_MARKERS: Final[str] = "ñ¿¡"
_SPANISH_WORDS: Final[frozenset[str]] = frozenset(
    {
        "el", "la", "los", "las", "un", "una", "de", "del", "que", "cómo",
        "cuánto", "cuáles", "mostrar", "listar", "proyecto", "actividad",
        "recurso", "informe", "duración", "costo", "riesgo", "avance",
        "aprobar", "comparar", "exportar", "importar", "calendarización",
        "cronograma", "ruta", "crítica", "hoy", "mañana", "semana", "mes", "año",
    }
)
_GERMAN_WORDS: Final[frozenset[str]] = frozenset(
    {
        "der", "die", "das", "und", "wie", "viele", "ist", "um", "mit", "nach", "von",
        "für", "im", "am", "auf", "den", "dem", "des", "nicht", "bitte", "zeige", "zeigen",
        "tag", "tage", "tagen", "woche", "wochen", "monat", "stunde", "stunden", "dauer",
        "aktivität", "vorgang", "ressource", "bericht", "kritischem", "kritischer", "pfad",
        "verschieben", "verschiebe", "verzögern", "verzögere", "kritischen",
    }
)
_FRENCH_WORDS: Final[frozenset[str]] = frozenset(
    {"le", "la", "les", "des", "que", "qui", "comment", "est", "une", "projet", "durée", "coût",
     "du", "dans", "pour", "avec", "montre", "afficher", "semaine", "jours", "ressource",
     "rapport", "critique", "retarder", "décaler", "décale", "décalage", "avancement"}
)

# A one-letter English word is not evidence: «a» is also a German preposition and the
# prefix of an activity reference, so it must not outvote the words around it.
_ENGLISH_WORDS: Final[frozenset[str]] = frozenset(
    {"the", "of", "and", "is", "what", "show", "for", "which", "how", "many", "please", "report"}
)


@dataclass(frozen=True)
class LanguageProfile:
    language: str
    locale: str | None
    direction: str
    script: str
    confidence: float
    evidence: tuple[str, ...]
    other_scripts: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, object]:
        return {
            "language": self.language,
            "publication_locale": self.locale,
            "direction": self.direction,
            "script": self.script,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "other_scripts": list(self.other_scripts),
        }


def _script_counts(text: str) -> dict[str, int]:
    return {name: len(pattern.findall(text)) for name, pattern in _SCRIPT_PATTERNS.items()}


def _words(text: str) -> set[str]:
    """Words as written, combining marks attached (see :func:`surface_words`)."""

    return set(surface_words(text))


def _profile(
    language: str,
    script: str,
    confidence: float,
    evidence: tuple[str, ...],
    counts: Mapping[str, int],
) -> LanguageProfile:
    return LanguageProfile(
        language=language,
        locale=PUBLICATION_LOCALE.get(language),
        direction="rtl" if language in RTL_LANGUAGES else "ltr",
        script=script,
        confidence=confidence,
        evidence=evidence,
        other_scripts=tuple(
            name for name, amount in counts.items() if name != script and amount > 0
        ),
    )


def detect_language(text: object, *, default: str = "en") -> LanguageProfile:
    """Identify the language of a request, or say so with its confidence."""

    if not isinstance(text, str):
        raise IntelligenceError("INTELLIGENCE_LANGUAGE_INPUT_INVALID")
    if default not in ASSISTANT_LANGUAGES:
        raise IntelligenceError("INTELLIGENCE_LANGUAGE_UNSUPPORTED")
    stripped = text.strip()
    if not stripped:
        return _profile(default, "none", 0.0, ("empty_input",), {})

    normalized = unicodedata.normalize("NFKC", stripped)
    counts = _script_counts(normalized)
    total = sum(counts.values()) or 1

    if counts["devanagari"] and counts["devanagari"] >= counts["latin"]:
        return _profile(
            "hi",
            "Devanagari",
            0.95,
            (f"devanagari_characters={counts['devanagari']}",),
            counts,
        )

    base = knowledge_locales.detect_locale(normalized, default=default)
    if base in _TRUSTED_BASE_LANGUAGES:
        language = "zh" if base == "zh-Hans" else base
        script = {
            "fa": "Arabic",
            "ar": "Arabic",
            "zh": "Han",
            "ru": "Cyrillic",
            "ja": "Kana/Han",
            "ko": "Hangul",
        }[language]
        return _profile(language, script, 0.95, (f"knowledge_locale={base}",), counts)

    lowered = normalized.lower()
    words = _words(normalized)
    turkish = sum(1 for marker in _TURKISH_MARKERS if marker in normalized)
    turkish += len(words & _TURKISH_WORDS)
    spanish = sum(1 for marker in _SPANISH_MARKERS if marker in normalized)
    spanish += len(words & _SPANISH_WORDS)
    german = len(words & _GERMAN_WORDS)
    french = len(words & _FRENCH_WORDS)

    # A Latin-family answer from the base registry stays unless a marker set wins
    # clearly; otherwise short ambiguous text keeps the documented default.
    scored = sorted(
        (
            (-turkish, "tr", "Turkish", f"turkish_markers={turkish}"),
            (-spanish, "es", "Latin", f"spanish_markers={spanish}"),
            (
                0 if base == "de" else 1,
                base,
                "Latin",
                f"knowledge_locale={base}" if base in {"de", "fr"} else f"latin_default={base}",
            ),
        ),
        key=lambda item: item[0],
    )
    best_negative, best_language, best_script, best_evidence = scored[0]
    if best_language == "tr" and turkish >= 2:
        return _profile("tr", best_script, 0.8, (best_evidence, f"latin={counts['latin']}"), counts)
    if best_language == "es" and spanish >= 2 and spanish >= french:
        # "la" and "de" belong to French as much as to Spanish, so a sentence that carries
        # strictly more French evidence than Spanish evidence is not stolen by those two
        # shared words. A tie keeps the previous Spanish reading, which is what every
        # Spanish request in the fixtures actually relies on.
        return _profile("es", best_script, 0.8, (best_evidence, f"latin={counts['latin']}"), counts)
    if base in {"de", "fr"}:
        return _profile(base, "Latin", 0.75, (f"knowledge_locale={base}",), counts)
    if german >= 2:
        return _profile("de", "Latin", 0.7, (f"german_words={german}",), counts)
    if french >= 2:
        return _profile("fr", "Latin", 0.7, (f"french_words={french}",), counts)
    if english_hits := len(words & _ENGLISH_WORDS):
        return _profile("en", "Latin", 0.8, (f"english_function_words={english_hits}",), counts)
    if counts["latin"] == 0 and total:
        # No supported script was present: report the default honestly.
        return _profile(default, "unknown", 0.2, ("no_supported_script",), counts)
    return _profile(default, "Latin", 0.35, ("undifferentiated_latin",), counts)


def is_supported_language(value: object) -> bool:
    return isinstance(value, str) and value.strip().lower() in ASSISTANT_LANGUAGES


def publication_locale(language: object) -> str | None:
    if not is_supported_language(language):
        return None
    return PUBLICATION_LOCALE[language.strip().lower()]


def response_language(profile: LanguageProfile, requested: object = None) -> str:
    """Honour an explicit request, otherwise keep the user's own language."""

    if requested is not None and str(requested).strip():
        candidate = str(requested).strip().lower()
        if candidate in ASSISTANT_LANGUAGES:
            return candidate
        folded = knowledge_locales.canonical_locale(candidate, default=None)
        if folded is not None:
            for language, locale in PUBLICATION_LOCALE.items():
                if locale == folded:
                    return language
    return profile.language


__all__ = [
    "ASSISTANT_LANGUAGES",
    "LanguageProfile",
    "PUBLICATION_LOCALE",
    "detect_language",
    "is_supported_language",
    "publication_locale",
    "response_language",
]

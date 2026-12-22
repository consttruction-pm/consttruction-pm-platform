"""CUBI's lightweight multilingual language engine — offline, deterministic, no model.

Four layers, one direction of dependency::

    text      folding, words, fuzzy candidates          (no CUBI domain knowledge)
    detect    which language, which direction           (text)
    entities  ids, dates, quantities, units, codes       (text, units)
    lexicon   verbs, terminology, tool vocabulary        (concepts, text)
    resolver  a request -> a *registered* command        (all of the above + the live registry)

:func:`resolve_request` is the entry point the assistant orchestrator uses. It never
invents a command: the caller's action registry decides what exists, each tool's
``input_schema`` decides what is needed, and anything the request failed to supply
comes back as a typed clarification written in the language the user used.
"""
from __future__ import annotations

from .detect import (
    ASSISTANT_LANGUAGES,
    PUBLICATION_LOCALE,
    LanguageProfile,
    detect_language,
    is_supported_language,
    publication_locale,
    response_language,
)
from .entities import (
    CODE_WORDS,
    KINDS,
    Entity,
    change_items,
    delay_requested,
    duration_dimension,
    extract_entities,
    relative_entities,
)
from .lexicon import (
    ACTIONS,
    ACTION_TERMS,
    CLARIFICATION_CODES,
    REGISTRY_ACTIONS,
    TOOL_HINTS,
    TOOL_SUBJECTS,
    ToolSignature,
    action_scores,
    clarification_languages,
    clarify,
    concept_hits,
    fuzzy_term,
    indexed_terms,
    lexicon_digest,
    term_matches,
    tool_signature,
)
from .resolver import (
    AMBIGUITY_MARGIN,
    STATUSES,
    Resolution,
    ResolvedCommand,
    describe_resolution,
    resolve_request,
)
from .text import (
    FuzzyHit,
    closest,
    edit_distance,
    fold_text,
    is_letter_run,
    normalize_text,
    phrase_forms,
    reading_forms,
    surface_words,
    tokens,
    words,
)

__all__ = [
    "ACTION_TERMS",
    "ACTIONS",
    "AMBIGUITY_MARGIN",
    "ASSISTANT_LANGUAGES",
    "CLARIFICATION_CODES",
    "CODE_WORDS",
    "Entity",
    "FuzzyHit",
    "KINDS",
    "LanguageProfile",
    "PUBLICATION_LOCALE",
    "REGISTRY_ACTIONS",
    "Resolution",
    "ResolvedCommand",
    "STATUSES",
    "TOOL_HINTS",
    "TOOL_SUBJECTS",
    "ToolSignature",
    "action_scores",
    "change_items",
    "clarification_languages",
    "clarify",
    "closest",
    "concept_hits",
    "describe_resolution",
    "detect_language",
    "duration_dimension",
    "edit_distance",
    "extract_entities",
    "fold_text",
    "fuzzy_term",
    "indexed_terms",
    "is_letter_run",
    "is_supported_language",
    "lexicon_digest",
    "normalize_text",
    "phrase_forms",
    "publication_locale",
    "reading_forms",
    "relative_entities",
    "resolve_request",
    "response_language",
    "surface_words",
    "term_matches",
    "tool_signature",
    "words",
]

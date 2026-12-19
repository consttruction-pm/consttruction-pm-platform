"""Normalisation, tokenising and bounded typo tolerance for user requests.

The heavy script-aware work is already CUBI's: ``knowledge.model.normalize_terms``
folds Persian/Arabic letter forms and digits, ``knowledge.search.tokenize`` stems
Russian, splits Chinese into characters and bigrams and strips Japanese/Korean
particles. This module reuses those and adds only what they deliberately do not
do — a small, deterministic edit-distance fallback, because a user who mistypes
a term (``kritscher pfad`` for ``kritischer pfad``, ``duracion`` for
``duración``) should get an answer or a precise clarification, not a silent miss.

The distance bound is intentionally tiny (max two edits, length-scaled) and the
candidate set is the registered vocabulary, so matching stays fast, offline and
reproducible.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import Final, Sequence

from construction_pm.ai_workbench.intents import normalize_command
from construction_pm.knowledge.model import normalize_terms
from construction_pm.knowledge.search import tokenize as knowledge_tokenize

from ..contracts import fold_term

_ZWNJ: Final[str] = "\u200c"
_MAX_EDIT_DISTANCE: Final[int] = 2


def _word_runs(folded: str) -> tuple[str, ...]:
    r"""Letter runs, keeping combining marks attached to their letters.

    ``[^\W\d_]+`` cannot do this: a Devanagari matra is category Mc, which Python
    does not treat as a word character, so it would cut ``के`` in two.
    """

    runs: list[str] = []
    current: list[str] = []
    for character in folded:
        if character.isalpha() or unicodedata.category(character).startswith("M"):
            current.append(character)
        elif current:
            runs.append("".join(current))
            current = []
    if current:
        runs.append("".join(current))
    return tuple(runs)


def is_letter_run(value: object) -> bool:
    """``True`` when ``value`` is one word: letters with their combining marks.

    A regex class such as ``[^\\W\\d_]+`` reports ``False`` for a Devanagari matra or
    a Tamil vowel sign, which are category Mc/Mn and not alphanumeric, so it cannot
    recognise a written word of those scripts.
    """

    if not isinstance(value, str) or not value:
        return False
    return all(
        character.isalpha() or unicodedata.category(character).startswith("M")
        for character in value
    )


def normalize_text(value: object) -> str:
    """NFKC, Arabic-Indic digits, Persian letter forms, ZWNJ as a word break.

    The Devanagari matras stay: this is the form the tokenizer feeds to the term
    table, and a table spelled ``गतिविधि`` cannot be met by ``गत``.
    """

    if not isinstance(value, str):
        return ""
    folded = normalize_command(value)
    folded = folded.replace(_ZWNJ, " ")
    return normalize_terms(folded, keep_spacing_marks=True)


def fold_text(value: object) -> str:
    """The shared :func:`~construction_pm.intelligence.contracts.fold_term` fold.

    Kept here so the language engine has one import for folding, and deliberately
    *not* :func:`normalize_text`: that one turns punctuation into word breaks,
    which is right for tokenising a request and wrong for reading a word out of a
    written surface form that still carries its marks.
    """

    return fold_term(value)


def surface_words(value: object) -> tuple[str, ...]:
    """Words as written, so a Persian joiner does not split a term in two."""

    return tuple(dict.fromkeys(_word_runs(fold_text(value))))


def tokens(value: object, *, min_length: int = 2) -> tuple[str, ...]:
    """Script-aware tokens, with CJK bigrams already produced by the tokenizer."""

    normalized = normalize_text(value)
    if not normalized:
        return ()
    picked = [
        token
        for token in knowledge_tokenize(normalized, keep_spacing_marks=True)
        if len(token) >= min_length
    ]
    return tuple(dict.fromkeys(picked))


def words(value: object) -> tuple[str, ...]:
    """Surface words, kept next to :func:`tokens` so multi-script text stays usable."""

    return surface_words(value)


def reading_forms(value: object) -> tuple[str, ...]:
    """Every form a request should be read in: written words plus search tokens.

    Chinese and Japanese need the character bigrams the search tokenizer produces;
    Persian needs the word as typed. Neither survives the other's normalisation, so
    matching runs over both and the terminology index decides.
    """

    picked = list(surface_words(value))
    picked.extend(tokens(value, min_length=1))
    return tuple(dict.fromkeys(form for form in picked if form))


def phrase_forms(value: object, *, max_words: int = 3) -> tuple[str, ...]:
    """Contiguous word runs, longest first, for multi-word localized terms."""

    ordered = list(_word_runs(fold_text(value)))
    phrases: list[str] = []
    for size in range(max_words, 0, -1):
        phrases.extend(
            " ".join(ordered[start : start + size])
            for start in range(len(ordered) - size + 1)
        )
    return tuple(dict.fromkeys(phrase for phrase in phrases if phrase))


def edit_distance(source: str, target: str, *, limit: int = _MAX_EDIT_DISTANCE) -> int:
    """Damerau-Levenshtein, abandoned as soon as it exceeds ``limit``."""

    if source == target:
        return 0
    if abs(len(source) - len(target)) > limit:
        return limit + 1
    previous: list[int] = []
    current: list[int] = []
    for j in range(len(target) + 1):
        previous.append(j)
    for i in range(1, len(source) + 1):
        current = [i] + [0] * len(target)
        for j in range(1, len(target) + 1):
            cost = 0 if source[i - 1] == target[j - 1] else 1
            value = min(
                current[j - 1] + 1,
                previous[j] + 1,
                previous[j - 1] + cost,
            )
            if i > 1 and j > 1 and source[i - 1] == target[j - 2] and source[i - 2] == target[j - 1]:
                value = min(value, previous[j - 2] + cost)
            current[j] = value
        if min(current) > limit:
            return limit + 1
        previous = current
    return current[len(target)]


def allowed_distance(candidate: str) -> int:
    """Short tokens tolerate one edit, longer ones two. No more."""

    if len(candidate) <= 4:
        return 1
    return _MAX_EDIT_DISTANCE


@dataclass(frozen=True)
class FuzzyHit:
    candidate: str
    distance: int
    prefix: bool

    def as_dict(self) -> dict[str, object]:
        return {"candidate": self.candidate, "distance": self.distance, "prefix": self.prefix}


def closest(token: object, candidates: Sequence[str]) -> FuzzyHit | None:
    """Best typo-tolerant match for one token, or ``None`` when nothing is close.

    Exact beats prefix beats distance; equal distance breaks on the candidate
    string so the result never depends on iteration order. A prefix counts only
    when the two spellings are within two characters of each other, so ``sonra``
    is not read as the different word ``sonraki``.
    """

    if not isinstance(token, str):
        return None
    needle = token.strip().lower()
    if not needle:
        return None
    if needle in candidates:
        return FuzzyHit(needle, 0, False)
    best: FuzzyHit | None = None
    for candidate in sorted(candidates):
        if not candidate:
            continue
        near_in_length = abs(len(candidate) - len(needle)) <= _MAX_EDIT_DISTANCE
        prefix = (
            near_in_length
            and len(needle) >= 4
            and (candidate.startswith(needle) or needle.startswith(candidate))
        )
        distance = edit_distance(needle, candidate, limit=max(allowed_distance(needle), allowed_distance(candidate)))
        if distance > allowed_distance(needle) and not prefix:
            continue
        rank = FuzzyHit(candidate, 0 if prefix else distance, prefix)
        if best is None or (rank.distance, rank.candidate) < (best.distance, best.candidate):
            best = rank
    return best


__all__ = [
    "FuzzyHit",
    "allowed_distance",
    "closest",
    "edit_distance",
    "fold_text",
    "is_letter_run",
    "normalize_text",
    "phrase_forms",
    "reading_forms",
    "surface_words",
    "tokens",
    "words",
]

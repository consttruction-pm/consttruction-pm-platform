"""Component 2 of the P0 brief: the lightweight multilingual language engine.

Each of the ten supported languages is reported as its own test id, so a Persian
regression never hides behind a passing English one. No expectation in this file was
invented: every token list, concept set, entity triple, payload and clarification code
below was printed by the engine over the current tree first, then transcribed. Where the
engine is weaker than the brief asks — Han and Devanagari spelling variants, Arabic
"activity" — the measured state is pinned as it is, with the test that proves the
request still reaches its command alongside it.

The engine is a deterministic table lookup plus scoring pass: it holds no model, needs
no network, and never executes the command it names. The last three tests of this file
prove exactly that, with sockets patched out.
"""
from __future__ import annotations

import json
import re
import socket
from pathlib import Path

import pytest

from construction_pm.ai_action_runtime import AIActionToolDefinition
from construction_pm.intelligence.language import (
    ASSISTANT_LANGUAGES,
    CLARIFICATION_CODES,
    KINDS,
    STATUSES,
    action_scores,
    clarify,
    clarification_languages,
    concept_hits,
    describe_resolution,
    detect_language,
    edit_distance,
    extract_entities,
    indexed_terms,
    is_supported_language,
    lexicon_digest,
    normalize_text,
    publication_locale,
    resolve_request,
    response_language,
    term_matches,
    tokens,
)

# A Persian writer separates the parts of a compound with U+200C, not with a space.
ZWNJ = "‌"
FA_NAME = f"بتن{ZWNJ}ریزی"

# The ten requests the brief asks the engine to serve, one per language.
CREATE_SENTENCES: dict[str, str] = {
    "fa": f'فعالیت A-100 به نام "{FA_NAME}" با مدت ۵ روز کاری بساز',
    "en": 'create activity A-100 named "Erect slab" with duration 5 days',
    "ar": 'أنشئ النشاط A-100 باسم "صب الخرسانة" بمدة 5 أيام',
    "tr": '"Kalıp" adıyla A-100 etkinliğini 5 gün süreyle oluştur',
    "fr": 'crée l\'activité A-100 nommée "Dallage" avec une durée de 5 jours',
    "de": 'Erzeuge die Aktivität A-100 mit dem Namen "Betonage" und Dauer 5 Tage',
    "es": 'crea la actividad A-100 llamada "Encofrado" con duración 5 días',
    "ru": 'создай активность A-100 с именем "Бетонирование" длительностью 5 дней',
    "zh": '创建活动 A-100 名称为 "浇筑" 工期 5 天',
    "hi": '"कंक्रीटिंग" नाम से गतिविधि A-100 अवधि 5 दिन बनाएँ',
}
# The same request with the parent reference the live ``activity.create`` schema needs.
CREATE_WITH_PARENT: dict[str, str] = {
    "fa": f'فعالیت A-100 در WBS-100 به نام "{FA_NAME}" با مدت ۵ روز کاری بساز',
    "en": 'create activity A-100 in WBS-100 named "Erect slab" with duration 5 days',
    "ar": 'أنشئ النشاط A-100 في WBS-100 باسم "صب الخرسانة" بمدة 5 أيام',
    "tr": '"Kalıp" adıyla A-100 etkinliğini WBS-100 içinde 5 gün süreyle oluştur',
    "fr": 'crée l\'activité A-100 dans WBS-100 nommée "Dallage" avec une durée de 5 jours',
    "de": 'Erzeuge die Aktivität A-100 in WBS-100 mit dem Namen "Betonage" und Dauer 5 Tage',
    "es": 'crea la actividad A-100 en WBS-100 llamada "Encofrado" con duración 5 días',
    "ru": 'создай активность A-100 в WBS-100 с именем "Бетонирование" длительностью 5 дней',
    "zh": '在 WBS-100 创建活动 A-100 名称为 "浇筑" 工期 5 天',
    "hi": '"कंक्रीटिंग" नाम से गतिविधि A-100 WBS-100 में अवधि 5 दिन बनाएँ',
}
READ_SENTENCES: dict[str, str] = {
    "fa": "مسیر بحرانی چیست",
    "en": "what is the critical path",
    "ar": "ما هو المسار الحرج",
    "tr": "kritik yol hangisi",
    "fr": "quel est le chemin critique",
    "de": "wie ist der kritische pfad",
    "es": "cuál es la ruta crítica",
    "ru": "какой критический путь",
    "zh": "关键路径是什么",
    "hi": "महत्वपूर्ण पथ क्या है",
}
# One misspelling per language, of the word the request leans on. Chinese is absent
# because Han has no letter-level typo to write; its spacing variant is the nearest.
TYPO_SENTENCES: dict[str, str] = {
    "en": 'creta activty A-100 named "Erect slab" with duration 5 days',
    "fa": f'فعایت A-100 به نام "{FA_NAME}" با مدت ۵ روز کاری بساز',
    "ar": 'أنشئ النشاط A-100 باسم "صب الخرسانة" بمده 5 أيام',
    "tr": '"Kalıp" adıyla A-100 etkinligini 5 gun sureyle olustur',
    "fr": 'crée l\'activité A-100 nommée "Dallage" avec une duree de 5 jours',
    "de": 'Erzeuge die Aktivitat A-100 mit dem Namen "Betonage" und Dauer 5 Tage',
    "es": 'crea la actividad A-100 llamada "Encofrado" con duracion 5 dias',
    "ru": 'создай активност A-100 с именем "Бетонирование" длительностью 5 дней',
    "hi": '"कंक्रीटिंग" नाम से गतिविध A-100 अवधि 5 दिन बनाएँ',
}
# Misspelled engineering phrases, to separate terminology recovery from routing.
TYPO_TERMS: dict[str, tuple[str, set[str]]] = {
    "en": ("crtical path", {"critical_path"}),
    "fa": ("مسیر بحرانی", {"critical_path"}),
    "ar": ("المسار الحرق", {"critical_path", "float_free"}),
    "tr": ("kritik yoly", {"critical_path"}),
    "fr": ("chemin critiqye", {"critical_path"}),
    "de": ("kritscher pfad", {"critical_path"}),
    "es": ("ruta critika", {"critical_path"}),
    "ru": ("критическа путь", {"critical_path"}),
    "zh": ("关健路径", set()),
    "hi": ("महत्वपूर्ण पथ", set()),
}

DETECTION: dict[str, tuple[str, str, str | None]] = {
    "fa": ("Arabic", "rtl", "fa"),
    "en": ("Latin", "ltr", "en"),
    "ar": ("Arabic", "rtl", "ar"),
    "tr": ("Turkish", "ltr", None),
    "fr": ("Latin", "ltr", "fr"),
    "de": ("Latin", "ltr", "de"),
    "es": ("Latin", "ltr", None),
    "ru": ("Cyrillic", "ltr", "ru"),
    "zh": ("Han", "ltr", "zh-Hans"),
    "hi": ("Devanagari", "ltr", None),
}
NORMALIZED_CREATE: dict[str, str] = {
    "fa": "فعالیت a 100 به نام بتن ریزی با مدت 5 روز کاری بساز",
    "en": "create activity a 100 named erect slab with duration 5 days",
    "ar": "أنشی النشاط a 100 باسم صب الخرسانة بمدة 5 أیام",
    "tr": "kalıp adıyla a 100 etkinliğini 5 gün süreyle oluştur",
    "fr": "crée l activité a 100 nommée dallage avec une durée de 5 jours",
    "de": "erzeuge die aktivität a 100 mit dem namen betonage und dauer 5 tage",
    "es": "crea la actividad a 100 llamada encofrado con duración 5 días",
    "ru": "создай активность a 100 с именем бетонирование длительностью 5 дней",
    "zh": "创建活动 a 100 名称为 浇筑 工期 5 天",
    "hi": "कंकरीटिंग नाम से गतिविधि a 100 अवधि 5 दिन बनाएँ",
}
CREATE_TOKENS: dict[str, tuple[str, ...]] = {
    "fa": ("فعالیت", "100", "نام", "بتن", "ریزی", "مدت", "روز", "کاری", "بساز"),
    "en": ("create", "activity", "100", "named", "erect", "slab", "duration", "days"),
    "ar": ("انشی", "النشاط", "100", "باسم", "صب", "الخرسانه", "بمده", "ایام"),
    "tr": ("kalıp", "adıyla", "100", "etkinliğini", "gün", "süreyle", "oluştur"),
    "fr": ("crée", "activité", "100", "nommée", "dallage", "durée", "de", "jours"),
    "de": ("erzeuge", "aktivität", "100", "namen", "betonage", "dauer", "tage"),
    "es": ("crea", "actividad", "100", "llamada", "encofrado", "con", "duración", "días"),
    "ru": ("создай", "активн", "100", "имен", "бетонировани", "длительность", "дней"),
    "zh": ("创建", "建活", "活动", "100", "名称", "称为", "浇筑", "工期"),
    "hi": ("कंकरीटिंग", "नाम", "से", "गतिविधि", "100", "अवधि", "दिन", "बनाएँ"),
}
CREATE_CONCEPTS: dict[str, set[str]] = {
    "fa": {"activity", "duration", "working_day"},
    "en": {"activity", "duration", "working_day"},
    "ar": set(),
    "tr": {"activity", "duration"},
    "fr": {"activity", "duration", "working_day"},
    "de": {"activity", "duration"},
    "es": {"activity", "duration", "working_day"},
    "ru": {"duration"},
    "zh": {"activity", "duration"},
    "hi": {"activity", "duration"},
}
READ_CONCEPTS: dict[str, set[str]] = {
    "fa": {"critical_path"},
    "en": {"critical_path"},
    "ar": {"critical_path"},
    "tr": {"critical_path"},
    "fr": {"critical_path"},
    "de": {"critical_path"},
    "es": {"critical_path"},
    "ru": {"critical_path"},
    "zh": set(),
    "hi": set(),
}
CREATE_ENTITIES: dict[str, list[tuple[str, str, str | None]]] = {
    "fa": [("id", "A-100", None), ("text", FA_NAME, None), ("quantity", "5", "working-day")],
    "en": [("id", "A-100", None), ("text", "Erect slab", None), ("quantity", "5", "day")],
    "ar": [("id", "A-100", None), ("text", "صب الخرسانة", None), ("quantity", "5", "day")],
    "tr": [("text", "Kalıp", None), ("id", "A-100", None), ("quantity", "5", "day")],
    "fr": [("id", "A-100", None), ("text", "Dallage", None), ("quantity", "5", "day")],
    "de": [("id", "A-100", None), ("text", "Betonage", None), ("quantity", "5", "day")],
    "es": [("id", "A-100", None), ("text", "Encofrado", None), ("quantity", "5", "day")],
    "ru": [("id", "A-100", None), ("text", "Бетонирование", None), ("quantity", "5", "day")],
    "zh": [("id", "A-100", None), ("text", "浇筑", None), ("quantity", "5", "day")],
    "hi": [("text", "कंक्रीटिंग", None), ("name", "से", None), ("id", "A-100", None),
           ("quantity", "5", "day")],
}
CREATE_VERBS: dict[str, dict[str, int]] = {
    "fa": {"create": 3},
    "en": {"create": 3, "approve": 1},
    "ar": {"create": 1},
    "tr": {"create": 3, "delete": 1},
    "fr": {"create": 3},
    "de": {"create": 3},
    "es": {"create": 3},
    "ru": {"create": 3},
    "zh": {"create": 3},
    "hi": {"create": 3},
}
REQUEST_NAMES: dict[str, str] = {
    "fa": FA_NAME,
    "en": "Erect slab",
    "ar": "صب الخرسانة",
    "tr": "Kalıp",
    "fr": "Dallage",
    "de": "Betonage",
    "es": "Encofrado",
    "ru": "Бетонирование",
    "zh": "浇筑",
    "hi": "कंक्रीटिंग",
}
# What the live schema still asks for when the sentence names no parent WBS node.
BARE_CREATE_MISSING: dict[str, tuple[str, ...]] = {
    "fa": ("wbs_id",),
    "en": ("wbs_id",),
    "ar": ("activity_id", "wbs_id"),
    "tr": ("wbs_id",),
    "fr": ("activity_id", "wbs_id"),
    "de": ("wbs_id",),
    "es": ("wbs_id",),
    "ru": ("activity_id", "wbs_id"),
    "zh": ("wbs_id",),
    "hi": ("wbs_id",),
}
ABBREVIATIONS: dict[str, set[str]] = {
    "wbs": {"wbs"},
    "eps": {"eps"},
    "cpm": {"critical_path"},
    "evm": {"earned_value"},
    "spi": {"spi"},
    "cpi": {"cpi"},
    "cost": {"cost"},
    "total float": {"float_total"},
    "tf": {"float_total"},
}
SCRIPT_RANGES: dict[str, str] = {
    "fa": "\u0600-\u06ff",
    "ar": "\u0600-\u06ff",
    "ru": "\u0400-\u04ff",
    "zh": "\u4e00-\u9fff",
    "hi": "\u0900-\u097f",
}

DURATION_UNITS = ["working-day", "working-hour"]
ACTIVITY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["activity_id", "name", "duration_value", "duration_unit"],
    "properties": {
        "activity_id": {"type": "string", "minLength": 1},
        "name": {"type": "string", "minLength": 1},
        "duration_value": {"type": "number", "minimum": 0},
        "duration_unit": {"type": "string", "enum": DURATION_UNITS},
    },
}
READ_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [],
    "properties": {"baseline_id": {"type": "string"}, "data_date": {"type": "string"}},
}


def _never_executes(payload: dict) -> None:
    raise AssertionError("the resolver must name a command, never run one")


@pytest.fixture
def synthetic_tools() -> dict:
    """A two-command registry, so a routing answer can only come from the request."""
    return {
        name: AIActionToolDefinition(
            tool_name=name,
            action=action,
            resource_domain=domain,
            requires_human_approval=approval,
            validate_payload=lambda payload: dict(payload),
            execute=_never_executes,
            description=description,
            input_schema=schema,
        )
        for name, action, domain, approval, schema, description in [
            ("activity.create", "create", "activity", True, ACTIVITY_SCHEMA,
             "Create one activity with an explicit duration."),
            ("schedule.health_summary", "read", "schedule", False, READ_SCHEMA,
             "Read schedule health: float, delays and critical activities."),
        ]
    }


@pytest.fixture(scope="module")
def live_tools(tmp_path_factory):
    """The real tool registry — 24 ids as of this slice, counted on 2026-12-27 — built once here."""
    from test_ai_action_tool_registry import setup as registry_setup

    # ``setup`` is a fixture in the stage-1 registry test; its body is reused here so the
    # language tests route against the commands the assistant is actually given.
    build = getattr(registry_setup, "__wrapped__", registry_setup)
    box = build(tmp_path_factory.mktemp("language-live-registry"))
    tools = box["runtime"].tools
    try:
        yield tools
    finally:
        box["conn"].close()


def test_supported_language_set_is_the_ten_the_brief_names() -> None:
    assert ASSISTANT_LANGUAGES == ("fa", "en", "ar", "tr", "fr", "de", "es", "ru", "zh", "hi")
    assert all(is_supported_language(code) for code in ASSISTANT_LANGUAGES)
    # Case-folded, but never a prefix match: a regional tag is not a supported code.
    assert is_supported_language("FA") is True
    assert is_supported_language("fa-IR") is False
    assert is_supported_language("pt") is False
    assert is_supported_language("") is False
    assert STATUSES == ("resolved", "clarification")
    assert set(CLARIFICATION_CODES) == {
        "NO_MATCH", "AMBIGUOUS", "MISSING_PARAMETERS", "INVALID_PARAMETER",
        "NO_REGISTERED_COMMANDS", "CAPABILITIES",
    }
    assert set(KINDS) >= {"id", "quantity", "date", "boolean", "text", "name", "code"}


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_detection_reports_script_direction_and_publication_locale(code: str) -> None:
    script, direction, locale = DETECTION[code]
    profile = detect_language(CREATE_SENTENCES[code])
    assert profile.language == code
    assert profile.script == script
    assert profile.direction == direction
    assert publication_locale(profile.language) == locale
    # The reply follows the request, and an explicit hint from the session wins.
    assert response_language(profile) == code
    assert response_language(profile, "fa") == "fa"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_normalization_folds_casing_digits_and_spacing(code: str) -> None:
    once = normalize_text(CREATE_SENTENCES[code])
    assert once == NORMALIZED_CREATE[code]
    assert normalize_text(once) == once, "normalization must be idempotent"
    assert once == once.lower(), "no letter case survives folding"


def test_normalization_handles_the_scripts_that_need_it() -> None:
    # Persian writes five as ۵; the engine hands the schema an ASCII digit.
    assert normalize_text("فعالیت A-100 ۵ روز") == "فعالیت a 100 5 روز"
    # Han has no word separators, so only the run-together spacing collapses.
    assert normalize_text("  创建   活动 ") == "创建 活动"
    # A Devanagari matra is a letter, not a mark: without it गतिविधि is गत.
    assert normalize_text("गतिविधि") == "गतिविधि"
    assert tokens("गतिविधि") == ("गतिविधि",)
    # ZWNJ is a word break for matching, and the two Arabic-form digits agree.
    assert normalize_text(f"بتن{ZWNJ}ریزی") == "بتن ریزی"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_segmentation_keeps_the_engineering_words(code: str) -> None:
    assert tokens(CREATE_SENTENCES[code]) == CREATE_TOKENS[code]
    assert action_scores(tokens(CREATE_SENTENCES[code]), language=code) == CREATE_VERBS[code]


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_engineering_terminology_is_recognised_in_the_requests_language(code: str) -> None:
    assert {h.concept_id for h in concept_hits(tokens(CREATE_SENTENCES[code]), language=code)} \
        == CREATE_CONCEPTS[code]
    assert {h.concept_id for h in concept_hits(tokens(READ_SENTENCES[code]), language=code)} \
        == READ_CONCEPTS[code]


def test_abbreviations_and_synonyms_land_on_one_concept() -> None:
    for spelling, concepts in ABBREVIATIONS.items():
        assert {c for c, _lang, _exact in term_matches(spelling)} == concepts, spelling
    # None of these is a CUBI concept id, so the engine must say nothing rather than guess.
    assert {c for c, _l, _e in term_matches("rvn")} == set()
    assert {c for c, _l, _e in term_matches("p6")} == set()
    # Three languages, one concept: the German and French spellings are not new topics.
    for phrase in ("critical path", "kritischer pfad", "chemin critique"):
        assert {h.concept_id for h in concept_hits(tokens(phrase))} == {"critical_path"}, phrase
    assert term_matches("activity") == (("activity", "en", True),)
    assert term_matches("creat") == (), "a distance-3 verb is a different word"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_entities_are_typed_and_keep_their_unit(code: str) -> None:
    extracted = [
        (entity.kind, str(entity.value), entity.unit)
        for entity in extract_entities(CREATE_SENTENCES[code], language=code)
    ]
    assert extracted == CREATE_ENTITIES[code]
    quantities = [row for row in extracted if row[0] == "quantity"]
    assert [row[1] for row in quantities] == ["5"], "the magnitude must survive"
    assert quantities[0][2] in {"day", "working-day"}, "a duration needs its unit"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_request_maps_onto_a_typed_command_schema(code: str, synthetic_tools: dict) -> None:
    resolution = resolve_request(CREATE_SENTENCES[code], tools=synthetic_tools, language=code)
    assert resolution.status == "resolved"
    assert resolution.command.command_name == "activity.create"
    assert resolution.command.payload == {
        "activity_id": "A-100",
        "name": REQUEST_NAMES[code],
        "duration_value": 5.0,
        "duration_unit": "working-day",
    }
    assert isinstance(resolution.command.payload["duration_value"], float)
    assert resolution.command.payload["duration_unit"] in DURATION_UNITS
    assert resolution.code is None
    assert resolution.missing == ()
    # The score basis is reportable: a verb carried the request, not a lucky token.
    basis = describe_resolution(resolution)
    assert "verb:create" in basis
    assert "payload=" in basis


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_detection_alone_is_enough_to_route_a_request(code: str, synthetic_tools: dict) -> None:
    resolution = resolve_request(CREATE_SENTENCES[code], tools=synthetic_tools)
    assert resolution.language == code
    assert resolution.command.command_name == "activity.create"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_read_request_finds_the_registered_command(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        READ_SENTENCES[code], tools=live_tools, language=code, today="2026-12-19"
    )
    assert resolution.status == "resolved"
    assert resolution.command.command_name == "schedule.critical_path"
    assert resolution.language == code


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_an_incomplete_create_asks_for_the_missing_parameter(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        CREATE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-19"
    )
    assert resolution.status == "clarification"
    assert resolution.code == "MISSING_PARAMETERS"
    assert resolution.command is None
    assert resolution.missing == BARE_CREATE_MISSING[code]
    assert resolution.language == code
    # The clarification names the command and the field, in the request's language.
    assert "activity.create" in resolution.reply
    assert "wbs_id" in resolution.reply


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_complete_create_binds_both_identifiers(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        CREATE_WITH_PARENT[code], tools=live_tools, language=code, today="2026-12-19"
    )
    assert resolution.status == "resolved", resolution.reply
    assert resolution.command.command_name == "activity.create"
    payload = resolution.command.payload
    # ``WBS-100`` answers ``wbs_id`` even when the sentence writes the parent first,
    # which is the natural order in Chinese and Turkish.
    assert payload["activity_id"] == "A-100"
    assert payload["wbs_id"] == "WBS-100"
    assert payload["name"] == REQUEST_NAMES[code]
    assert payload["duration_value"] == "5.0"
    assert payload["duration_unit"] == "working-day"


@pytest.mark.parametrize("code", sorted(TYPO_SENTENCES))
def test_common_spelling_errors_still_reach_the_command(code: str, synthetic_tools: dict) -> None:
    resolution = resolve_request(TYPO_SENTENCES[code], tools=synthetic_tools, language=code)
    assert resolution.status == "resolved", resolution.reply
    assert resolution.command.command_name == "activity.create"
    assert resolution.command.payload["activity_id"] == "A-100"
    assert resolution.command.payload["name"] == REQUEST_NAMES[code]


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_misspelled_terminology_recovers_only_where_it_can(code: str) -> None:
    phrase, recovered = TYPO_TERMS[code]
    assert {h.concept_id for h in concept_hits(tokens(phrase), language=code)} == recovered
    # The measurement that matters for the gap: the request still reaches its command
    # because the words around the misspelling carry it.
    assert edit_distance("creta", "create") == 2
    assert edit_distance("активность", "активност") == 1


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_read_only_session_offers_no_mutation(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        CREATE_WITH_PARENT[code], tools=live_tools, language=code, today="2026-12-19",
        allow_mutations=False,
    )
    assert resolution.status == "clarification"
    assert resolution.code == "NO_MATCH"
    assert resolution.command is None
    assert resolution.options == ()
    assert resolution.language == code


def test_ambiguity_and_capability_are_answered_as_clarifications(live_tools: dict) -> None:
    # Two schedule reads answer a float question, and neither is clearly nearer.
    ambiguous = resolve_request(
        "wie viele tage float hat A-100", tools=live_tools, language="de", today="2026-12-19"
    )
    assert (ambiguous.status, ambiguous.code) == ("clarification", "AMBIGUOUS")
    assert set(ambiguous.options) == {"/schedule.critical_path", "/schedule.health_summary"}
    assert ambiguous.missing == ()
    assert ambiguous.language == "de"
    # A word no registered command answers gets the capability list, in German.
    unsupported = resolve_request(
        "wie ist die Terminplanungslage", tools=live_tools, language="de", today="2026-12-19"
    )
    assert (unsupported.status, unsupported.code) == ("clarification", "CAPABILITIES")
    assert "/schedule.critical_path" in unsupported.reply
    # A sentence that only asks how the schedule stands has one clear answer.
    named = resolve_request(
        "wie ist der fortschritt", tools=live_tools, language="de", today="2026-12-19"
    )
    assert (named.status, named.command.command_name) == ("resolved", "schedule.health_summary")
    counted = resolve_request(
        "wie viele aktivitäten im kritischen pfad", tools=live_tools, language="de",
        today="2026-12-19",
    )
    assert (counted.status, counted.command.command_name) == ("resolved", "schedule.critical_path")


def test_an_empty_registry_says_so(synthetic_tools: dict) -> None:
    resolution = resolve_request(CREATE_SENTENCES["en"], tools={}, language="en")
    assert resolution.status == "clarification"
    assert resolution.code == "NO_REGISTERED_COMMANDS"
    assert resolution.command is None
    assert resolution.reply == clarify("NO_REGISTERED_COMMANDS", "en")


@pytest.mark.parametrize(
    "code,text",
    [
        ("en", "sing about the weather"),
        ("fa", "قفل دشت رمل"),
        ("de", "klirr flotzen plicht"),
        ("ru", "ключ квашня прыжок"),
    ],
)
def test_nonsense_never_reaches_a_command(code: str, text: str, live_tools: dict) -> None:
    resolution = resolve_request(text, tools=live_tools, language=code, today="2026-12-19")
    assert resolution.status == "clarification"
    assert resolution.code == "NO_MATCH"
    assert resolution.command is None
    assert resolution.options == ()


def test_a_mixed_language_request_is_still_understood(live_tools: dict) -> None:
    mixed = "create activity A-100 با مدت 5 روز بساز"
    profile = detect_language(mixed)
    assert profile.language == "en"
    assert profile.script == "Latin"
    assert profile.other_scripts == ("arabic", "latin")
    resolution = resolve_request(mixed, tools=live_tools, today="2026-12-19")
    assert resolution.status == "clarification"
    assert resolution.code == "MISSING_PARAMETERS"
    assert resolution.command is None
    assert resolution.missing == ("name", "wbs_id")
    assert resolution.language == "en"


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_every_clarification_is_written_in_the_request_language(code: str) -> None:
    english = {name: clarify(name, "en", command="/x.y", missing="a", name="n",
                              reason="r", options="/a.b") for name in CLARIFICATION_CODES}
    for name in CLARIFICATION_CODES:
        assert code in clarification_languages(name), f"{name} is missing {code}"
        text = clarify(name, code, command="/x.y", missing="a", name="n", reason="r",
                       options="/a.b")
        assert text, f"{name}/{code} rendered empty"
        assert "{" not in text and "}" not in text, "a placeholder was left unrendered"
        if code != "en":
            assert text != english[name], f"{name} fell back to English in {code}"
        if name in {"MISSING_PARAMETERS", "INVALID_PARAMETER"}:
            assert "/x.y" in text
        if name in {"AMBIGUOUS", "CAPABILITIES"}:
            assert "/a.b" in text
        if name in {"NO_MATCH", "NO_REGISTERED_COMMANDS"}:
            assert "CUBI" in text
    if code in SCRIPT_RANGES:
        assert re.search(f"[{SCRIPT_RANGES[code]}]", clarify("NO_MATCH", code)), (
            f"{code} reply has no characters of its own script"
        )


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_resolving_the_same_request_twice_gives_the_same_answer(
    code: str, synthetic_tools: dict
) -> None:
    first = resolve_request(CREATE_SENTENCES[code], tools=synthetic_tools, language=code)
    second = resolve_request(CREATE_SENTENCES[code], tools=synthetic_tools, language=code)
    assert first.as_dict() == second.as_dict()
    assert first.reply == second.reply


def test_the_lexicon_is_a_local_table(
    synthetic_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = lexicon_digest()
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert lexicon_digest() == digest
    indexed = indexed_terms()
    assert len(indexed) > 500
    assert list(indexed) == sorted(indexed), "the index must be order-stable"
    # Terms from the scripts the engine had to learn late are in the table, not inferred.
    for spelling in ("aktivite", "etkinlik", "गतिविधि", "关键路径", "المسار الحرج"):
        assert spelling in indexed, spelling


def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args, **kwargs):
        raise AssertionError("the language engine reached for the network")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, blocked)


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_supported_commands_work_without_internet(
    code: str, synthetic_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    _block_network(monkeypatch)
    resolution = resolve_request(CREATE_SENTENCES[code], tools=synthetic_tools, language=code)
    assert resolution.command.command_name == "activity.create"
    assert resolution.reply.startswith("/activity.create")
    assert detect_language(CREATE_SENTENCES[code]).language == code
    assert lexicon_digest()


def test_the_engine_holds_no_model_and_no_second_runtime() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "construction_pm" / "intelligence"
    sources = sorted(root.rglob("*.py"))
    assert sources, "the intelligence package must ship as source"
    for path in sources:
        text = path.read_text(encoding="utf-8")
        for needle in ("import requests", "http.client", "urllib", "socket",
                       "openai", "anthropic", "api_key", "subprocess"):
            assert needle not in text, f"{path.name} mentions {needle!r}"
    assert not list(root.rglob("*.bin")) and not list(root.rglob("*.onnx"))
    assert not list(root.rglob("*.safetensors")) and not list(root.rglob("*.zip"))


# The ten requests for the Work Products and Documents library (#2125 §4 / G-10). One per
# language, using the read verb and the document terminology each language already owns.
DOCUMENT_LIBRARY_SENTENCES: dict[str, str] = {
    "fa": "نمایش اسناد",
    "en": "show documents",
    "ar": "اعرض قائمة المستندات",
    "tr": "dokümanları göster",
    "fr": "afficher les documents",
    "de": "dokumente anzeigen",
    "es": "mostrar documentos",
    "ru": "показать документы",
    "zh": "显示文档",
    "hi": "दस्तावेज़ दिखाएं",
}


@pytest.fixture(scope="module")
def document_tools() -> dict:
    """The three real document tools built over the canonical DocumentAPI."""

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_document_tools import (
        DocumentToolDependencies,
        build_document_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.document_api import DocumentAPI
    from construction_pm.document_application import DocumentApplicationService
    from construction_pm.document_content_repository import (
        SQLiteDocumentContentRepository,
    )
    from construction_pm.document_persistence import (
        RolePermissionDocumentLifecycleAuthorizer,
        SQLiteDocumentStore,
    )

    connection = sqlite3.connect(":memory:")
    store = SQLiteDocumentStore(connection)
    store.initialize()
    content = SQLiteDocumentContentRepository(connection)
    content.initialize()
    api = DocumentAPI(
        DocumentApplicationService(
            store,
            default_project_policy(),
            RolePermissionDocumentLifecycleAuthorizer(),
            SQLiteTransactionManager(connection),
            content_repository=content,
        )
    )
    tools = build_document_tools(
        dependencies=DocumentToolDependencies(
            document_api=api, authorization_policy=default_project_policy()
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_document_library_request_finds_its_registered_command(
    code: str, live_tools: dict, document_tools: dict
) -> None:
    registry = {**live_tools, **document_tools}
    resolution = resolve_request(
        DOCUMENT_LIBRARY_SENTENCES[code],
        tools=registry,
        language=code,
        today="2026-12-19",
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "document.search"
    assert resolution.language == code
    assert resolution.command.payload["search"] is None


def test_a_document_version_request_carries_the_named_document(
    live_tools: dict, document_tools: dict
) -> None:
    registry = {**live_tools, **document_tools}
    resolution = resolve_request(
        "list document versions of DOC-1",
        tools=registry,
        language="en",
        today="2026-12-19",
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "document.version"
    assert resolution.command.payload == {"document_id": "DOC-1"}


def test_an_ambiguous_document_request_asks_instead_of_guessing(
    live_tools: dict, document_tools: dict
) -> None:
    registry = {**live_tools, **document_tools}
    resolution = resolve_request(
        "show document DOC-1", tools=registry, language="en", today="2026-12-19"
    )
    assert resolution.status == "clarification"
    assert resolution.code == "AMBIGUOUS"
    assert "/document.read" in resolution.options
    assert resolution.command is None


# The ten requests for the central audit register (#2125 §4 ``audit.read``).
AUDIT_SENTENCES: dict[str, str] = {
    "fa": "نمایش ممیزی",
    "en": "show audit history",
    "ar": "اعرض سجل التدقيق",
    "tr": "denetim kaydı göster",
    "fr": "afficher l'audit du projet",
    "de": "prüfprotokoll zeigen",
    "es": "mostrar la auditoría",
    "ru": "показать аудит",
    "zh": "显示审计日志",
    "hi": "ऑडिट दिखाएं",
}


@pytest.fixture(scope="module")
def audit_tools() -> dict:
    """The real audit.read tool built over the canonical CentralAuditAPI."""

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_audit_tools import (
        AuditToolDependencies,
        build_audit_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.central_audit import CentralAuditAPI, SQLiteCentralAuditStore

    connection = sqlite3.connect(":memory:")
    api = CentralAuditAPI(SQLiteCentralAuditStore(connection), default_project_policy())
    tools = build_audit_tools(
        dependencies=AuditToolDependencies(
            central_audit_api=api, authorization_policy=default_project_policy()
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_an_audit_history_request_finds_its_registered_command(
    code: str, live_tools: dict, audit_tools: dict
) -> None:
    registry = {**live_tools, **audit_tools}
    resolution = resolve_request(
        AUDIT_SENTENCES[code], tools=registry, language=code, today="2026-12-19"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "audit.read"
    assert resolution.language == code
    assert resolution.command.payload == {"limit": 50}


# The ten requests for the engineering knowledge corpus (``knowledge.*``). Each names the
# knowledge base in its own language and nothing that would decide between the three ids.
KNOWLEDGE_CORPUS_SENTENCES: dict[str, str] = {
    "fa": "نمایش پایگاه دانش",
    "en": "show the knowledge base",
    "ar": "اعرض قاعدة المعرفة",
    "tr": "bilgi tabanını göster",
    "fr": "afficher les fiches de connaissances",
    "de": "wissensdatenbank anzeigen",
    "es": "mostrar la base de conocimiento",
    "ru": "показать базу знаний",
    "zh": "显示知识库",
    "hi": "ज्ञान आधार दिखाएँ",
}


@pytest.fixture(scope="module")
def knowledge_tools() -> dict:
    """The three real corpus tools built over the canonical KnowledgeAPI."""

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_knowledge_tools import (
        KnowledgeToolDependencies,
        build_knowledge_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.knowledge.runtime import compose_knowledge_services
    from construction_pm.knowledge.sqlite_store import SqliteKnowledgeStore

    connection = sqlite3.connect(":memory:")
    services = compose_knowledge_services(
        policy=default_project_policy(), store=SqliteKnowledgeStore(connection)
    )
    tools = build_knowledge_tools(
        dependencies=KnowledgeToolDependencies(
            knowledge_api=services.api, authorization_policy=default_project_policy()
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_knowledge_corpus_request_offers_the_three_registered_commands(
    code: str, live_tools: dict, knowledge_tools: dict
) -> None:
    registry = {**live_tools, **knowledge_tools}
    resolution = resolve_request(
        KNOWLEDGE_CORPUS_SENTENCES[code],
        tools=registry,
        language=code,
        today="2026-12-20",
    )
    # The family is found in every language, and the engine asks which of its three
    # commands the engineer means instead of guessing: listing the corpus, reading one
    # card and asking a question need different parameters.
    assert resolution.status == "clarification", (code, resolution.code, resolution.reply)
    assert resolution.code == "AMBIGUOUS"
    assert set(resolution.options) == {"/knowledge.search", "/knowledge.read", "/knowledge.ask"}
    assert resolution.language == code
    assert resolution.command is None


def test_the_corpus_does_not_steal_the_document_library_request(
    live_tools: dict, knowledge_tools: dict, document_tools: dict
) -> None:
    # A sentence that names the document register is answered by the document library,
    # not by the corpus: the ``knowledge`` concept deliberately shares no terminology with
    # the ``document`` one, so the two read families stay decidable against each other.
    registry = {**live_tools, **document_tools, **knowledge_tools}
    resolution = resolve_request(
        DOCUMENT_LIBRARY_SENTENCES["en"], tools=registry, language="en", today="2026-12-20"
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "document.search"


def test_the_corpus_does_not_hijack_a_request_about_a_specific_register(
    live_tools: dict, knowledge_tools: dict
) -> None:
    # ``knowledge`` deliberately owns no document, audit or activity wording, so a
    # sentence that names the critical path still reaches the schedule command even
    # though it also mentions the knowledge base.
    registry = {**live_tools, **knowledge_tools}
    resolution = resolve_request(
        "search the knowledge base for the critical path",
        tools=registry,
        language="en",
        today="2026-12-20",
    )
    assert resolution.command is not None, (resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.critical_path"


# The ten requests for each of the two progress surfaces (#2636, Help "Update Progress"
# and "Tracking"). One sentence per language, each naming only its own surface, so a
# resolved answer can only come from the concept pair and not from a shared word. Every
# sentence and every payload below was printed by the engine over this tree first; the
# Turkish and French tracking sentences in particular are the wording the detector reads
# as its own language, which ``takip görünümü göster`` and ``afficher la vue de suivi``
# are not - the engine answers those as German and Spanish, so they are not used here.
PROGRESS_STATE_SENTENCES: dict[str, str] = {
    "fa": "نمایش وضعیت پیشرفت",
    "en": "show the progress state",
    "ar": "اعرض حالة التقدم",
    "tr": "ilerleme durumu göster",
    "fr": "afficher l'état d'avancement",
    "de": "Fortschrittsstatus anzeigen",
    "es": "mostrar el estado del avance",
    "ru": "показать состояние прогресса",
    "zh": "显示进度状态",
    "hi": "प्रगति स्थिति दिखाएँ",
}

TRACKING_VIEW_SENTENCES: dict[str, str] = {
    "fa": "نمایش جدول پیگیری",
    "en": "show the tracking view",
    "ar": "اعرض لوحة المتابعة",
    "tr": "bu takip tablosunu göster",
    "fr": "afficher le tableau de suivi du projet",
    "de": "Tracking-Ansicht anzeigen",
    "es": "mostrar la vista de seguimiento",
    "ru": "показать таблицу отслеживания",
    "zh": "显示跟踪视图",
    "hi": "ट्रैकिंग दृश्य दिखाएँ",
}

# The defaults each tool's own validator fills in, printed rather than assumed.
PROGRESS_STATE_PAYLOAD = {"runs": 3}
TRACKING_VIEW_PAYLOAD = {
    "scale": "week",
    "group_by": None,
    "sort": "start",
    "direction": "asc",
    "limit": 10,
}


@pytest.fixture(scope="module")
def progress_tools() -> dict:
    """The real pair, built by the composition helpers the two runtimes call.

    Routing reads only what a family publishes - id, description, input schema - so the
    stores behind the services stay empty here. What is not stubbed is the shape: the
    ``ProgressToolDependencies`` and both tools come from ``build_progress_tools``, so a
    description or schema change moves this test's answer the same way it moves the
    assistant's.
    """

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_progress_tools import (
        ProgressToolDependencies,
        build_progress_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.http.production_composition import (
        compose_tracking_read_api,
        compose_update_progress_service,
    )

    class _ConnectionHolder:
        def __init__(self, connection: sqlite3.Connection) -> None:
            self.connection = connection

    connection = sqlite3.connect(":memory:")
    policy = default_project_policy()
    tools = build_progress_tools(
        dependencies=ProgressToolDependencies(
            authorization_policy=policy,
            update_progress_service=compose_update_progress_service(
                activities=_ConnectionHolder(connection),
                settings_repository=object(),
                assignments=None,
                progress_api=None,
                schedule_facts_provider=lambda *_: {},
                calendar_registry_factory=None,
                authorization_policy=policy,
            ),
            tracking_read_api=compose_tracking_read_api(
                activity_master_repository=_ConnectionHolder(connection),
                schedule_facts_provider=lambda *_: {"activities": {}},
                authorization_policy=policy,
            ),
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_progress_state_request_finds_its_registered_command(
    code: str, live_tools: dict, progress_tools: dict
) -> None:
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(
        PROGRESS_STATE_SENTENCES[code], tools=registry, language=code, today="2026-12-21"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "progress.read"
    assert resolution.language == code
    assert dict(resolution.command.payload) == PROGRESS_STATE_PAYLOAD
    # The structured form the deterministic parser understands has to survive a JSON round
    # trip, which is what a validated payload full of live service objects would not do.
    assert resolution.command.command_text() == '/progress.read {"runs":3}'


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_tracking_view_request_finds_its_registered_command(
    code: str, live_tools: dict, progress_tools: dict
) -> None:
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(
        TRACKING_VIEW_SENTENCES[code], tools=registry, language=code, today="2026-12-21"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "tracking.read"
    assert resolution.language == code
    assert dict(resolution.command.payload) == TRACKING_VIEW_PAYLOAD
    assert json.loads(resolution.command.command_text().split(" ", 1)[1]) == TRACKING_VIEW_PAYLOAD


def test_the_progress_pair_leaves_the_other_read_families_their_own_requests(
    live_tools: dict, progress_tools: dict, document_tools: dict, audit_tools: dict
) -> None:
    # The pair is the largest addition to the read side this line has made, so the claim that
    # matters is the negative one: with both ids registered, a document and an audit sentence
    # still reach the commands that already answered them.
    registry = {**live_tools, **document_tools, **audit_tools, **progress_tools}
    for name, sentence in (
        ("document.search", DOCUMENT_LIBRARY_SENTENCES["en"]),
        ("audit.read", AUDIT_SENTENCES["en"]),
    ):
        resolution = resolve_request(sentence, tools=registry, language="en", today="2026-12-21")
        assert resolution.status == "resolved", (name, resolution.code, resolution.reply)
        assert resolution.command.command_name == name, resolution.reply


def test_the_progress_pair_leaves_a_critical_path_request_with_the_schedule(
    live_tools: dict, progress_tools: dict
) -> None:
    # ``tracking_view`` sits in the ``schedule`` domain and shares no float or critical wording
    # with the schedule tools, so a sentence that names only the critical path is unaffected by
    # the pair being present.
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(
        "which activities are on the critical path",
        tools=registry,
        language="en",
        today="2026-12-21",
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.critical_path"


def test_a_sentence_that_names_both_surfaces_is_answered_by_the_one_it_names(
    live_tools: dict, progress_tools: dict
) -> None:
    # Deliberate, and pinned so the next wording change is a decision rather than a surprise:
    # an engineer who asks for the tracking view *about* the critical path gets the tracking
    # page's own float column, because the sentence named the window. The reverse sentence -
    # no window named - stays with ``schedule.critical_path`` above.
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(
        "search the tracking view for the critical path",
        tools=registry,
        language="en",
        today="2026-12-21",
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "tracking.read"


@pytest.mark.parametrize(
    "code,text,wanted",
    [
        ("en", "progress", "progress.read"),
        ("en", "progress runs", "progress.read"),
        ("en", "what does the tracking table say", "tracking.read"),
        ("en", "tracking", "tracking.read"),
        ("fa", "پیشرفت", "progress.read"),
        ("fa", "پیگیری", "tracking.read"),
    ],
)
def test_a_bare_surface_word_reaches_the_tool_that_reads_it(
    code: str, text: str, wanted: str, live_tools: dict, progress_tools: dict
) -> None:
    # The shortest requests an engineer types are the window's own name with no verb at all.
    # On the 17-tool registry these words went elsewhere or nowhere: "progress" answered
    # ``schedule.health_summary`` and the Persian پیگیری was NO_MATCH, so the sentence had no
    # command to offer. Measured here, with the pair registered.
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(text, tools=registry, language=code, today="2026-12-21")
    assert resolution.status == "resolved", (code, text, resolution.code, resolution.reply)
    assert resolution.command.command_name == wanted


def test_the_pair_are_annotated_on_their_own_subject_words(progress_tools: dict) -> None:
    # Where the routing above comes from: the lexicon has to hand each tool its concept, and the
    # concepts are what the ten-language tables carry. Deleting the two ``_concept`` entries from
    # ``intelligence/concepts.py`` turns twelve of these routing tests red - the count the next
    # reader should expect if this assertion is ever edited to "the hints do this".
    from construction_pm.intelligence.language import tool_signature

    signatures = {name: tool_signature(tool) for name, tool in progress_tools.items()}
    assert signatures["progress.read"].concepts >= {"progress_state", "progress"}
    assert signatures["tracking.read"].concepts >= {"tracking_view"}
    # Neither tool borrows a write verb from its annotation: ``action`` is what the capability
    # grant and the approval path read, and a drift to "update" would make a read look like one.
    for name, signature in signatures.items():
        assert signature.action == "read", name


def test_an_ambiguously_verbed_request_keeps_the_answer_it_had_before_the_pair(
    live_tools: dict, progress_tools: dict
) -> None:
    # Pre-existing, and pinned so it stays visible: "update progress" is decided by the verb, so
    # the engine offers the two write commands - identically with and without the pair
    # registered, measured on the 17-tool registry alone. The phrase is the dialog's own name, so
    # the honest remedy is an exact-phrase priority in the engine, not a new alias here; the gap
    # is recorded in the registry document rather than quietly answered by renaming the concept.
    registry = {**live_tools, **progress_tools}
    resolution = resolve_request(
        "update progress", tools=registry, language="en", today="2026-12-21"
    )
    assert resolution.status == "clarification", (resolution.code, resolution.reply)
    assert resolution.code == "AMBIGUOUS"
    assert set(resolution.options) == {"/activity.update", "/relationship.update"}, resolution.options


# --------------------------------------------------------------------------- #
# The Activity Table: the third activity-shaped surface, and the first read of it.
# --------------------------------------------------------------------------- #


ACTIVITY_TABLE_SENTENCES = {
    "fa": "جدول فعالیت‌ها را نشان بده",
    "en": "show the activity table",
    "ar": "اعرض جدول الأنشطة",
    "tr": "aktivite tablosundaki satırları göster",
    "fr": "affiche le tableau des activités",
    "de": "die Vorgangsliste anzeigen",
    "es": "muestrar la tabla de actividades",
    "ru": "показать таблицу мероприятий",
    "zh": "显示活动表",
    "hi": "गतिविधि तालिका दिखाएँ",
}

# Transcribed from the engine over the tree that registers ``activity.read``, not designed here:
# the tool publishes its defaults, so an unfiltered request asks for the first page in the
# table's own order.
ACTIVITY_TABLE_PAYLOAD = {
    "activity_id": None,
    "wbs_id": None,
    "status": None,
    "status_code": None,
    "search": None,
    "sort": "activity_id",
    "direction": "asc",
    "limit": 25,
    "offset": 0,
}


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_an_activity_table_request_finds_its_registered_command(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        ACTIVITY_TABLE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "activity.read"
    assert resolution.language == code
    assert dict(resolution.command.payload) == ACTIVITY_TABLE_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_activity_table_answer_survives_the_parsers_json_round_trip(
    code: str, live_tools: dict
) -> None:
    # The command text is handed to the deterministic parser as text, so the payload the
    # engine built has to be the payload the parser reads back.
    resolution = resolve_request(
        ACTIVITY_TABLE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    text = resolution.command.command_text()
    assert text.startswith("/activity.read ")
    assert json.loads(text.split(" ", 1)[1]) == ACTIVITY_TABLE_PAYLOAD


@pytest.mark.parametrize(
    "text,wanted_status",
    [
        # The status enum is a phrase, and the resolver meets a phrase only with the phrase: an
        # incidental English preposition inside an unfiltered request must not claim it.
        ("which activities are in progress", "in progress"),
        ("list the activities in the activity table", None),
        ("show the activities table sorted by duration", None),
    ],
)
def test_a_status_phrase_filters_the_table_and_a_bare_word_does_not(
    text: str, wanted_status: str | None, live_tools: dict
) -> None:
    resolution = resolve_request(text, tools=live_tools, language="en", today="2026-12-21")
    assert resolution.status == "resolved", (text, resolution.code, resolution.reply)
    assert resolution.command.command_name == "activity.read"
    payload = dict(resolution.command.payload)
    assert payload["status"] == wanted_status, text
    if wanted_status is None and text.startswith("show the activities table sorted"):
        assert payload["sort"] == "duration_value"


def test_a_named_activity_reaches_the_single_row_form(live_tools: dict) -> None:
    resolution = resolve_request(
        "activity A-1000", tools=live_tools, language="en", today="2026-12-21"
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "activity.read"
    # The trimmed payload, not the defaults padded back on: the tool states its own defaults
    # when it reads, and the engine does not invent knobs the engineer did not ask for.
    assert dict(resolution.command.payload) == {"activity_id": "A-1000"}


def test_the_activity_table_read_leaves_a_critical_path_question_with_the_schedule(
    live_tools: dict
) -> None:
    # End-to-end half of the same guard: on today's scoring the fuzzy ``ليست`` hit does not win a
    # command, so the question stays with the schedule tool. Pinned so a scoring change that lets
    # it through is a decision someone made, not a surprise. The alias-level control below this
    # test is the one that fails when ``لیست فعالیت‌ها`` is added back.
    for language, sentence in (
        ("fa", "مسیر بحرانی چیست"),
        ("en", "which activities are on the critical path"),
    ):
        resolution = resolve_request(
            sentence, tools=live_tools, language=language, today="2026-12-21"
        )
        assert resolution.status == "resolved", (language, resolution.code, resolution.reply)
        assert resolution.command.command_name == "schedule.critical_path", (
            language,
            resolution.command.command_name,
        )


def test_the_copula_does_not_reach_the_activity_table_through_a_fuzzy_alias() -> None:
    # The layer where the hazard is measurable. ``لیست فعالیت‌ها`` is kept out of the concept
    # because a multi-word alias is indexed whole *and* by its parts, and the folded part ``ليست``
    # is one edit from the folded copula ``چيست``. With that alias present this same call returns
    # a second hit - ``activity_table``, inexact - which is what makes the omission testable
    # without waiting on the resolver's scoring. Verified as a mutant: re-adding the alias turns
    # this test red and leaves the two routing tests above green.
    hits = concept_hits(tokens("مسیر بحرانی چیست"), language="fa")
    assert [(hit.concept_id, hit.matched_term, hit.exact) for hit in hits] == [
        ("critical_path", "مسير بحراني", True)
    ]
    assert "activity_table" not in {hit.concept_id for hit in hits}


def test_a_persian_status_phrase_is_not_bound_yet(live_tools: dict) -> None:
    # Measured, not hoped for: the enum values the tool publishes are the API's English tokens, and
    # the resolver has no per-language spelling of them, so a Persian filter sentence reads the
    # whole first page instead of the filtered one. The answer is still a correct unfiltered read;
    # the gap costs the filter. Recorded in the registry document as the engine-side item.
    resolution = resolve_request(
        "فعالیت‌های در حال انجام را نشان بده", tools=live_tools, language="fa", today="2026-12-21"
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "activity.read"
    assert dict(resolution.command.payload)["status"] is None


def test_the_activity_table_is_annotated_on_its_own_subject_words(live_tools: dict) -> None:
    # Where the routing above comes from. Dropping the ``activity_table`` concept from
    # ``intelligence/concepts.py`` turns the ten language ids of the first test above red; dropping
    # only the hint leaves them green, because the concept alone still reaches the tool - so the
    # hint is tested as a signature, not as the reason a sentence resolves.
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["activity.read"])
    assert "activity_table" in signature.concepts, signature.concepts
    assert signature.action == "read", "a read must not look like a write to the grant layer"


# --------------------------------------------------------------------------
# The Workspace control room read (``workspace.read``)
# --------------------------------------------------------------------------

WORKSPACE_SENTENCES: dict[str, str] = {
    "fa": "فضای کاری را نشان بده",
    "en": "show the workspace",
    "ar": "اعرض مساحة العمل",
    "tr": "çalışma alanını göster",
    "fr": "afficher l'espace de travail",
    "de": "zeige den arbeitsbereich",
    "es": "mostrar el espacio de trabajo",
    "ru": "показать рабочую область",
    "zh": "显示工作区",
    "hi": "कार्यस्थान दिखाएँ",
}

# Transcribed from the engine over the tree that registers ``workspace.read``. The request names
# no selector, so the page the tool itself defaults to is what binds - the layout columns are a
# different question, and the resolver may not answer one with the other.
WORKSPACE_PAGE_PAYLOAD = {
    "mode": "workspace_view",
    "activity_id": None,
    "wbs_id": None,
    "search": None,
    "critical": None,
    "columns": None,
    "sort": "activity.id",
    "direction": "asc",
    "limit": 25,
    "offset": 0,
}


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_workspace_request_finds_its_registered_command(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        WORKSPACE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "workspace.read"
    assert resolution.language == code
    assert dict(resolution.command.payload) == WORKSPACE_PAGE_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_workspace_answer_survives_the_parsers_json_round_trip(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        WORKSPACE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    text = resolution.command.command_text()
    assert text.startswith("/workspace.read ")
    assert json.loads(text.split(" ", 1)[1]) == WORKSPACE_PAGE_PAYLOAD


def test_a_shared_prefix_does_not_choose_the_workspace_selector(live_tools: dict) -> None:
    # "workspace" is the first word of all three selector values. The old scoring returned the
    # alphabetically first of them, so a request that named the screen got the column layout
    # instead of the page it asked for; only a word that distinguishes one value may bind it.
    bare = resolve_request(
        "show the workspace", tools=live_tools, language="en", today="2026-12-21"
    )
    assert dict(bare.command.payload)["mode"] == "workspace_view"
    named = resolve_request(
        "show the workspace layout", tools=live_tools, language="en", today="2026-12-21"
    )
    assert dict(named.command.payload)["mode"] == "workspace_layout"
    # The same rule holds where the distinguishing word is the one the request leads with.
    rows = resolve_request(
        "the workspace row of activity A-1000", tools=live_tools, language="en", today="2026-12-21"
    )
    assert rows.status == "resolved", (rows.code, rows.reply)
    assert dict(rows.command.payload) == {"mode": "workspace_row", "activity_id": "A-1000"}


@pytest.mark.parametrize(
    "code,text",
    [
        ("en", "the workspace row of activity A-1000"),
        ("fa", "فعالیت A-1000 را در فضای کاری نشان بده"),
        ("de", "die Workspace-Zeile von Aktivität A-1000"),
    ],
)
def test_naming_one_activity_in_the_workspace_reads_its_row(
    code: str, text: str, live_tools: dict
) -> None:
    # The row selector is stated by the activity reference, not only by the word "row": a
    # Persian engineer writes «در فضای کاری» and one id, and the tool's own contract turns that
    # into the single row rather than a refusal or a page that drops the reference.
    resolution = resolve_request(text, tools=live_tools, language=code, today="2026-12-21")
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "workspace.read"
    assert dict(resolution.command.payload) == {"mode": "workspace_row", "activity_id": "A-1000"}


def test_the_workspace_read_leaves_other_questions_with_their_own_tools(
    live_tools: dict,
) -> None:
    # Three sentences the workspace vocabulary sits next to, each measured before and after the
    # concept was published. The progress question used to become AMBIGUOUS because the tool's
    # description named the field register and "field" folds onto the progress concept.
    for language, sentence, wanted in (
        ("de", "wie ist der fortschritt", "schedule.health_summary"),
        ("fa", "مسیر بحرانی چیست", "schedule.critical_path"),
        ("en", "activity A-1000", "activity.read"),
    ):
        resolution = resolve_request(
            sentence, tools=live_tools, language=language, today="2026-12-21"
        )
        assert resolution.status == "resolved", (language, resolution.code, resolution.reply)
        assert resolution.command.command_name == wanted, (
            language,
            resolution.command.command_name,
        )


def test_the_workspace_alias_does_not_claim_the_persian_working_day() -> None:
    # The layer where the alias hazard is measurable, and the control for publishing a head word
    # instead of the phrase: «فضای کاری» is indexed whole and by its parts, and the part «كاري»
    # already belongs to ``working_day``. With the phrase published, this same call returns a
    # second, inexact hit for a request that never mentions the workspace.
    hits = concept_hits(tokens("فعالیت A-1000 به نام بتن‌ریزی با مدت ۵ روز کاری بساز"), language="fa")
    assert "workspace_view" not in {hit.concept_id for hit in hits}
    assert {hit.concept_id for hit in hits if hit.concept_id == "working_day"} == {"working_day"}
    # And the head word still reaches the concept, which is why the routing above works. «کاری»
    # goes on naming ``working_day`` and nothing else: the leak ran only one way.
    assert {h.concept_id for h in concept_hits(tokens("فضای کاری"), language="fa")} == {
        "workspace_view",
        "working_day",
    }
    assert {h.concept_id for h in concept_hits(tokens("کاری"), language="fa")} == {"working_day"}


def test_the_workspace_is_annotated_on_its_own_subject_words(live_tools: dict) -> None:
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["workspace.read"])
    assert "workspace_view" in signature.concepts, signature.concepts
    assert signature.action == "read", "a read must not look like a write to the grant layer"
    # A read that disclaims the other registers must not claim them either: each of these
    # concepts belongs to a tool that answers them, and this one refuses them as placeholders.
    for stolen in ("progress", "change_order", "document", "report"):
        assert stolen not in signature.concepts, stolen


# --------------------------------------------------------------------------- #
# The Comparisons window: the fourth schedule-shaped surface, and the read of it.
# --------------------------------------------------------------------------- #

# One sentence per language, each naming only the difference grid and the reflection it is
# keyed by. Transcribed off the engine over the shipped registry, not translated by hand —
# which is why the Arabic answer arrives in Persian: the detector reads «اعرض جدول الفرق لـ»
# as Persian (its own measured profile), and the reply language follows the detector rather
# than the caller. The routing is what this unit publishes; the mislabel is the engine's
# known behaviour, pinned here so a change to it is a decision someone made.
DIFFERENCE_SENTENCES: dict[str, str] = {
    "fa": "جدول اختلاف بازتاب RPS-01 را نشان بده",
    "en": "show the schedule difference grid for RPS-01",
    "ar": "اعرض جدول الفرق لـ RPS-01",
    "tr": "RPS-01 plan farkını göster",
    "fr": "afficher le tableau de différence de RPS-01",
    "de": "die Differenztabelle von RPS-01 anzeigen",
    "es": "mostrar la tabla de diferencia de RPS-01",
    "ru": "таблица различий RPS-01",
    "zh": "显示 RPS-01 的差异表",
    "hi": "RPS-01 का अंतर तालिका दिखाएँ",
}

DIFFERENCE_ANSWER_LANGUAGE = {"ar": "fa"}

# The tool states its own default mode, so a request that names no mode asks for the live
# look and nothing else. No ``group_by`` — the phrase test below shows the resolver does not
# bind that knob yet — and no run id, which only ``mode=run`` takes and the tool refuses
# without.
DIFFERENCE_PAYLOAD = {"mode": "current", "reflection_project_id": "RPS-01"}


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_schedule_difference_request_finds_its_registered_command(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        DIFFERENCE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.compare"
    assert resolution.language == DIFFERENCE_ANSWER_LANGUAGE.get(code, code), (
        code,
        resolution.language,
    )
    assert dict(resolution.command.payload) == DIFFERENCE_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_difference_answer_survives_the_parsers_json_round_trip(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        DIFFERENCE_SENTENCES[code], tools=live_tools, language=code, today="2026-12-21"
    )
    text = resolution.command.command_text()
    assert text.startswith("/schedule.compare ")
    assert json.loads(text.split(" ", 1)[1]) == DIFFERENCE_PAYLOAD


@pytest.mark.parametrize(
    "code,text",
    [
        ("en", "show the schedule difference grid"),
        ("en", "difference grid"),
        ("fa", "جدول اختلاف را نشان بده"),
        ("zh", "显示差异表"),
        ("de", "die Differenztabelle anzeigen"),
    ],
)
def test_a_difference_request_without_a_reflection_names_the_slot_it_needs(
    code: str, text: str, live_tools: dict
) -> None:
    # Every mode of this read is keyed by one reflection, and the request did not say which.
    # Naming the command and the single missing slot is the honest answer; picking a reflection
    # would turn a question into a finding the engineer never asked about.
    resolution = resolve_request(text, tools=live_tools, language=code, today="2026-12-21")
    assert resolution.status == "clarification", (text, resolution.status, resolution.reply)
    assert resolution.code == "MISSING_PARAMETERS", (text, resolution.code, resolution.reply)
    assert "schedule.compare" in resolution.reply, text
    assert "reflection_project_id" in resolution.reply, text


def test_the_history_word_binds_the_history_mode(live_tools: dict) -> None:
    # The one enum value the engine can bind from prose in English: the window's own History
    # label, and the recorded runs are what that mode reads.
    resolution = resolve_request(
        "difference history of RPS-01", tools=live_tools, language="en", today="2026-12-21"
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.compare"
    assert dict(resolution.command.payload) == {
        "mode": "history",
        "reflection_project_id": "RPS-01",
    }


def test_a_run_named_without_an_id_refuses_by_code_instead_of_guessing(
    live_tools: dict
) -> None:
    # "run 7" is a row the engineer counts on screen, not the id the run was banked under. The
    # resolver binds the mode the sentence names and leaves the id alone; the validator then
    # refuses by name, so the refusal says which slot is missing instead of reading out an
    # arbitrary banked run. The code is the tool's own, reached through the tool's validator.
    resolution = resolve_request(
        "the difference rows of run 7 for RPS-01", tools=live_tools, language="en",
        today="2026-12-21",
    )
    assert resolution.status == "clarification", (resolution.status, resolution.reply)
    assert resolution.code == "INVALID_PARAMETER", (resolution.code, resolution.reply)
    assert "AI_ACTION_SCHEDULE_COMPARE_RUN_ID_REQUIRED" in resolution.reply, resolution.reply
    assert "schedule.compare" in resolution.reply, resolution.reply


def test_the_group_by_knob_is_not_bound_by_a_phrase(live_tools: dict) -> None:
    # Measured, not assumed: the grouping values come from the engine's own catalogue at read
    # time, and the intent engine holds no per-language spelling of them, so a sentence that
    # asks for the grid "grouped by WBS" still gets the ungrouped grid. The answer is correct;
    # the gap costs the grouping, and it is recorded as a registry gap rather than papered over
    # by binding ``group_by`` from a word that also names the WBS tree command.
    resolution = resolve_request(
        "show the difference grid of RPS-01 grouped by WBS", tools=live_tools, language="en",
        today="2026-12-21",
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.compare"
    payload = dict(resolution.command.payload)
    assert "group_by" not in payload, payload
    assert payload == DIFFERENCE_PAYLOAD


def _difference_winners(live_tools: dict) -> dict[str, str]:
    """What each of the ten languages reaches, by command name or by refusal code."""
    winners = {}
    for code, sentence in DIFFERENCE_SENTENCES.items():
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-21"
        )
        winners[code] = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
    return winners


def _rebuild_lexicon_caches(monkeypatch: pytest.MonkeyPatch) -> None:
    """Re-derive every index the lexicon builds from the concept table at import time.

    ``lexicon._TERM_ENTRIES`` (:648), ``_TERM_PARTS`` (:669), ``_HAN_TERMS`` (:675),
    ``_FUZZY_ALPHABET`` (:701) and ``_ALPHABET_BY_LANGUAGE`` (:722) are module-level and
    frozen: patching the concept table without them changes nothing the resolver reads, and
    a mutant that changes nothing is a mutant that lies.

    ``resolver._SUBJECT_CACHE`` (:251) is the sixth derived table, and it is keyed by tool name
    alone. The first request that scores a tool freezes what ``_subject_concepts`` learned from
    the lexicon *at that moment*, so a mutant that runs after any earlier test has scored the
    same tool reads the pre-patch concept set. Re-measured by the ``schedule.calculate`` slice:
    with the cache left warm, the difference mutant legs report fewer red ids than the patched
    table actually produces. Clearing it here is what makes every mutant in this file a
    measurement of the patch and not of test order.
    """

    from construction_pm.intelligence.language import lexicon
    from construction_pm.intelligence.language import resolver

    monkeypatch.setattr(resolver, "_SUBJECT_CACHE", {})
    monkeypatch.setattr(lexicon, "_TERM_ENTRIES", lexicon._build_term_index())
    monkeypatch.setattr(lexicon, "_TERM_PARTS", lexicon._build_part_index())
    monkeypatch.setattr(
        lexicon,
        "_HAN_TERMS",
        tuple(
            sorted(
                (
                    (spelling, entries)
                    for spelling, entries in lexicon._TERM_ENTRIES.items()
                    if " " not in spelling
                    and len(spelling) >= 2
                    and lexicon._HAN_PATTERN.search(spelling)
                ),
                key=lambda item: (-len(item[0]), item[0]),
            )
        ),
    )
    monkeypatch.setattr(
        lexicon,
        "_FUZZY_ALPHABET",
        tuple(
            sorted(
                {
                    *lexicon._TERM_ENTRIES,
                    *lexicon._TERM_PARTS,
                    *lexicon._ALL_ACTION_TERMS,
                }
            )
        ),
    )
    monkeypatch.setattr(lexicon, "_ALPHABET_BY_LANGUAGE", lexicon._alphabet_by_language())


def _unpublish_difference(
    monkeypatch: pytest.MonkeyPatch, *, concept: bool, hint: bool
) -> None:
    """Take the two annotations this unit publishes off the built lexicon."""

    from construction_pm.intelligence import concepts as concept_table
    from construction_pm.intelligence.language import lexicon

    if concept:
        table = {
            spelling: tuple(e for e in entries if e[0] != "schedule_difference")
            for spelling, entries in concept_table._TERM_INDEX.items()
        }
        monkeypatch.setattr(concept_table, "_TERM_INDEX", {k: v for k, v in table.items() if v})
        monkeypatch.setattr(
            concept_table,
            "ENGINEERING_CONCEPTS",
            tuple(
                c for c in concept_table.ENGINEERING_CONCEPTS
                if c.concept_id != "schedule_difference"
            ),
        )
        monkeypatch.setattr(
            concept_table,
            "_CONCEPTS_BY_ID",
            {
                k: v for k, v in concept_table._CONCEPTS_BY_ID.items()
                if k != "schedule_difference"
            },
        )
    if hint:
        monkeypatch.setattr(
            lexicon,
            "TOOL_HINTS",
            {k: v for k, v in lexicon.TOOL_HINTS.items() if k != "schedule.compare"},
        )
    _rebuild_lexicon_caches(monkeypatch)


def test_both_annotations_carry_the_difference_routing(
    live_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Neither half of the annotation is decoration here, and the counts differ per language,
    # which is why both mutants are run rather than one. Measured on this fixture (24 ids, the job
    # reads mounted 2026-12-27 changed none of the figures below):
    #   * hint row gone  -> 9 ids red: eight AMBIGUOUS, Russian NO_MATCH (its phrase is a part
    #     hit only, so the row is what carries it);
    #   * concept gone   -> the same 9 ids red. Three answer a *different family* outright — es/fr/ru
    #     resolve activity.read from the shared window noun — and three ask a different family for a
    #     field (fa/ar/en, pinned on the line below; en since the 2026-12-30 re-measurement); the
    #     remaining three ask which command. A silently
    #     wrong answer is the reason the spellings are exact. (The comment is reprinted 2026-12-23; it
    #     said eight ids answered a different family, which was a count of the ids off target rather
    #     than of the ones that answered.) English went AMBIGUOUS when ``schedule_run`` was published,
    #     and that is the better of the two outcomes: «the schedule» now names the run as well as the
    #     health of it, so the grid is no longer the only candidate left to guess.
    #   * both gone      -> identical to the concept alone, and only then does the tool
    #     signature stop claiming the concept (the hint row names it).
    # Hindi survives all three: its phrase is exact and its verb sits in the id segment, so the
    # joint mutant is 9 ids, not 10. Every figure below is printed, none is quoted from a
    # previous unit. The one line the supplied-slot tie-break moved is marked where it sits.
    published = _difference_winners(live_tools)
    assert set(published.values()) == {"schedule.compare"}, published

    _unpublish_difference(monkeypatch, concept=False, hint=True)
    without_hint = _difference_winners(live_tools)
    assert [c for c, w in without_hint.items() if w == "schedule.compare"] == ["hi"], without_hint
    assert without_hint["ru"] == "NO_MATCH", without_hint
    assert {without_hint[c] for c in ("fa", "en", "ar", "tr", "fr", "de", "es", "zh")} == {
        "AMBIGUOUS"
    }, without_hint
    monkeypatch.undo()

    _unpublish_difference(monkeypatch, concept=True, hint=False)
    without_concept = _difference_winners(live_tools)
    assert [c for c, w in without_concept.items() if w == "schedule.compare"] == ["hi"], (
        without_concept
    )
    # Was ``schedule.health_summary`` for both, until the tie-break unit: ``evm.summary`` ties the
    # read at 25/22 and holds the one required slot these two phrases fill (a date), so the engine now
    # asks for ``currency`` and ``data_date`` instead of answering a wrong command. Same mutant, same
    # redness count, and the shape the rule is allowed to take: a question, never a run.
    # Re-measured 2026-12-30 with the write-verb lean (approval-gated tools no longer lend verbs
    # from their own descriptions): the English sentence joined the pair here too, asking
    # ``evm.summary`` for the same ``currency``/``data_date`` pair. The ask is what this leg has
    # always recorded — a named command with its own slots, never a run — so the set, not a
    # per-language quote, is what the line below pins.
    assert [without_concept[c] for c in ("fa", "ar", "en")] == ["MISSING_PARAMETERS"] * 3, (
        without_concept
    )
    assert [without_concept[c] for c in ("fr", "es", "ru")] == ["activity.read"] * 3, (
        without_concept
    )
    monkeypatch.undo()

    _unpublish_difference(monkeypatch, concept=True, hint=True)
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["schedule.compare"])
    assert "schedule_difference" not in signature.concepts, signature.concepts
    assert _difference_winners(live_tools) == without_concept
    monkeypatch.undo()

    # The restore is part of the proof: a module-level cache that outlived the patch would
    # leave this test reading a lexicon no later test can trust.
    assert _difference_winners(live_tools) == published
    assert "schedule_difference" in tool_signature(live_tools["schedule.compare"]).concepts


def test_the_difference_concept_shares_no_phrase_with_another_concept() -> None:
    # The parts index is where an alias reaches sentences nobody wrote: every word of a
    # multi-word spelling is indexed beside the phrase (``lexicon._build_part_index``, :644).
    # So a *phrase* of this concept must belong to this concept alone, and the words it shares
    # have to be the generic window nouns the other table-shaped concepts already live on — the
    # set is named, not counted, so the next shared word is a decision and not a surprise.
    from construction_pm.intelligence.language import lexicon

    claimed: dict[str, set[str]] = {}
    for index in (lexicon._TERM_ENTRIES, lexicon._TERM_PARTS):
        for spelling, entries in index.items():
            for concept_id, _language, _exact in entries:
                claimed.setdefault(spelling, set()).add(concept_id)
    mine = {spelling for spelling, owners in claimed.items() if "schedule_difference" in owners}
    assert mine, "the concept publishes nothing, which is why the routing above would be red"
    shared = sorted(spelling for spelling in mine if claimed[spelling] != {"schedule_difference"})
    assert not [spelling for spelling in shared if " " in spelling], shared
    assert set(shared) == {
        "schedule", "tabla", "tableau", "tablosu", "таблица", "तालिका", "جدول",
        # The five that ``schedule_run`` added: each one is the plain schedule or plan noun, held
        # by a spelling of the difference grid that needs it («إعادة حساب الجدولة», «пересчёт
        # плана», «recálculo del plan», «recalcul de planning», «دوباره‌محاسبه زمان‌بندی»). Both
        # concepts are schedule-shaped, so sharing the head noun is the taxonomy working as
        # designed; sharing a *phrase* would not be, and the line above is what forbids it.
        "plan", "planning", "плана", "الجدولة", "جدولة", "زمانبندي",
    }, shared
    assert claimed["schedule"] == {
        "schedule_difference", "schedule_run", "spi",
    }, claimed["schedule"]


def test_the_shared_window_noun_reaches_the_grid_only_as_a_second_word() -> None:
    # The behavioural half of the same fact: «جدول» alone is an inexact hit for this concept
    # and for three others, so it cannot decide between them; «جدول اختلاف» is exact, and the
    # two tokens are what the resolver's AMBIGUITY_MARGIN needs. Without that margin this
    # assertion is the only thing that keeps a bare window word off the grid.
    bare = concept_hits(tokens("جدول"), language="fa")
    assert [h for h in bare if h.concept_id == "schedule_difference" and h.exact] == []
    assert {h.concept_id for h in bare} == {
        "activity_table", "schedule_difference", "spi", "tracking_view"
    }, [(h.concept_id, h.exact) for h in bare]
    phrase = concept_hits(tokens("جدول اختلاف"), language="fa")
    assert [
        (h.concept_id, h.matched_term, h.exact) for h in phrase if h.concept_id == "schedule_difference"
    ] == [("schedule_difference", "جدول اختلاف", True)], [(h.concept_id, h.exact) for h in phrase]


def test_the_dropped_persian_comparison_alias_does_not_claim_the_grid(
    live_tools: dict,
) -> None:
    # ``جدول مقایسه`` was published on this concept first and is deliberately gone. A multi-word
    # alias publishes ``مقایسه`` ("comparison", the generic verb noun) to the whole lexicon, and
    # with it present the Persian bid question «مقایسه پیشنهادهای خرید» reached schedule.compare
    # and asked for a reflection id where the booted catalog offered procurement.bid_compare.
    # Re-adding the spelling turns this red; the request that names the grid's own subject word
    # still resolves, which is what the alias was for.
    resolution = resolve_request(
        "جدول مقایسه را نشان بده", tools=live_tools, language="fa", today="2026-12-21"
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.health_summary", resolution.command
    named = resolve_request(
        "جدول مقایسه بازتاب RPS-01", tools=live_tools, language="fa", today="2026-12-21"
    )
    assert named.status == "resolved", (named.code, named.reply)
    assert named.command.command_name == "schedule.compare", named.command
    assert dict(named.command.payload) == DIFFERENCE_PAYLOAD


def test_the_difference_read_leaves_other_questions_with_their_own_tools(
    live_tools: dict,
) -> None:
    # Six sentences the difference vocabulary sits next to, each measured before and after the
    # concept was published. None of them moved: the concept is exact-phrase shaped, and the
    # grid does not claim the schedule, the table, the workspace or the critical path.
    for language, sentence, wanted in (
        ("en", "what is the critical path", "schedule.critical_path"),
        ("en", "show the schedule", "schedule.health_summary"),
        ("de", "wie ist der fortschritt", "schedule.health_summary"),
        ("en", "activity A-1000", "activity.read"),
        ("en", "read the activity table", "activity.read"),
        ("en", "show the workspace", "workspace.read"),
    ):
        resolution = resolve_request(
            sentence, tools=live_tools, language=language, today="2026-12-21"
        )
        assert resolution.status == "resolved", (language, resolution.code, resolution.reply)
        assert resolution.command.command_name == wanted, (
            language,
            resolution.command.command_name,
        )


def test_the_difference_is_annotated_on_its_own_subject_words(live_tools: dict) -> None:
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["schedule.compare"])
    assert "schedule_difference" in signature.concepts, signature.concepts
    assert signature.action == "read", "a read must not look like a write to the grant layer"


# --------------------------------------------------------------------------- #
# The recalculate control: the fifth schedule-shaped surface, and the first write of it.
# --------------------------------------------------------------------------- #

# One sentence per language naming a run over a snapshot, transcribed off the engine over the
# shipped registry. Unlike the difference grid, the request has to carry a creating verb: strip it
# and the same vocabulary is a bare noun, which the engine will not start a write from — pinned by
# the bare-noun test below. The Arabic answer arrives in Persian for the same measured reason as in
# the difference block above: «أنشئ صف الحساب لـ» carries no Arabic-only mark, so the detector
# falls back to the shared script and the reply language follows the detector, not the caller.
CALC_SENTENCES: dict[str, str] = {
    "fa": f"یک صف دوباره{ZWNJ}محاسبه زمان{ZWNJ}بندی برای S-PROD بساز",
    "en": "create a recalculation run for snapshot S-PROD",
    "ar": "أنشئ صف الحساب لـ S-PROD",
    "tr": "S-PROD için yeniden hesaplama kuyruğu oluştur",
    "fr": "crée une file de calcul pour S-PROD",
    "de": "Berechnungswarteschlange für S-PROD anlegen",
    "es": "crea una cola de recálculo para S-PROD",
    "ru": "создать очередь расчёта для S-PROD",
    "zh": "为 S-PROD 创建计算队列",
    "hi": "S-PROD के लिए गणना कतार बनाएं",
}
CALC_ANSWER_LANGUAGE = {"ar": "fa"}

# The second published spelling of the same request, in every language. Measured on the single
# spelling this row replaced, the alternate form routes only when it is contiguous (Persian without
# the queue word) and the verb is the canonical one, so this leg proves the concept is not carrying
# one accidental phrase.
CALC_SENTENCES_ALT: dict[str, str] = {
    "fa": f"یک دوباره{ZWNJ}محاسبه زمان{ZWNJ}بندی برای S-PROD بساز",
    "en": "create the recalculate schedule for S-PROD",
    "ar": "أنشئ إعادة حساب الجدولة لـ S-PROD",
    "tr": "S-PROD için yeniden hesaplama koşusu oluştur",
    "fr": "crée un recalcul de planning pour S-PROD",
    "de": "Neuberechnungslauf für S-PROD anlegen",
    "es": "crea un recálculo del plan para S-PROD",
    "ru": "создать пересчёт плана для S-PROD",
    "zh": "为 S-PROD 创建重新计算任务",
    "hi": "S-PROD के लिए पुनर्गणना रन चलाएँ",
}
CALC_ANSWER_LANGUAGE_ALT = {"fr": "es"}

# One field, because the tool takes one field: the snapshot carries its own calculation identity,
# workload counts, engine version and scope, and a caller-supplied copy would be a second
# authority. The schema is ``additionalProperties: False`` (ai_action_schedule_tools.py:820), so a
# second bound key is refused by the tool rather than quietly ignored.
CALC_PAYLOAD = {"snapshot_id": "S-PROD"}


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_recalculation_request_finds_its_registered_command(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        CALC_SENTENCES[code], tools=live_tools, language=code, today="2026-12-22"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.calculate"
    assert resolution.language == CALC_ANSWER_LANGUAGE.get(code, code), (
        code,
        resolution.language,
    )
    assert dict(resolution.command.payload) == CALC_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_second_spelling_routes_the_same_request(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        CALC_SENTENCES_ALT[code], tools=live_tools, language=code, today="2026-12-22"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "schedule.calculate"
    assert resolution.language == CALC_ANSWER_LANGUAGE_ALT.get(code, code), (
        code,
        resolution.language,
    )
    assert dict(resolution.command.payload) == CALC_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_calculate_answer_survives_the_parsers_json_round_trip(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        CALC_SENTENCES[code], tools=live_tools, language=code, today="2026-12-22"
    )
    text = resolution.command.command_text()
    assert text.startswith("/schedule.calculate ")
    assert json.loads(text.split(" ", 1)[1]) == CALC_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_a_recalculation_request_without_a_snapshot_names_the_slot_it_needs(
    code: str, live_tools: dict
) -> None:
    # The run cannot be narrowed to a snapshot the engineer did not name, and it must not take the
    # one it happens to be able to see: guessing would calculate a schedule nobody chose. All ten
    # refuse by code and name both the command and the single missing field — measured with the
    # create verb intact and the id stripped from each sentence above.
    sentence = " ".join(
        word for word in CALC_SENTENCES[code].split() if word not in {"S-PROD", "لـ"}
    )
    resolution = resolve_request(
        sentence, tools=live_tools, language=code, today="2026-12-22"
    )
    assert resolution.status == "clarification", (code, resolution.status, resolution.reply)
    assert resolution.code == "MISSING_PARAMETERS", (code, resolution.code, resolution.reply)
    assert "schedule.calculate" in resolution.reply, (code, resolution.reply)
    assert "snapshot_id" in resolution.reply, (code, resolution.reply)


def _calculate_winners(live_tools: dict) -> dict[str, str]:
    """What each of the ten languages reaches from the primary sentence, by name or by refusal."""
    winners = {}
    for code, sentence in CALC_SENTENCES.items():
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-22"
        )
        winners[code] = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
    return winners


def _unpublish_run(monkeypatch: pytest.MonkeyPatch, *, concept: bool, hint: bool) -> None:
    """Take the two annotations this unit publishes off the built lexicon."""

    from construction_pm.intelligence import concepts as concept_table
    from construction_pm.intelligence.language import lexicon

    if concept:
        table = {
            spelling: tuple(e for e in entries if e[0] != "schedule_run")
            for spelling, entries in concept_table._TERM_INDEX.items()
        }
        monkeypatch.setattr(concept_table, "_TERM_INDEX", {k: v for k, v in table.items() if v})
        monkeypatch.setattr(
            concept_table,
            "ENGINEERING_CONCEPTS",
            tuple(
                c for c in concept_table.ENGINEERING_CONCEPTS if c.concept_id != "schedule_run"
            ),
        )
        monkeypatch.setattr(
            concept_table,
            "_CONCEPTS_BY_ID",
            {
                k: v
                for k, v in concept_table._CONCEPTS_BY_ID.items()
                if k != "schedule_run"
            },
        )
    if hint:
        monkeypatch.setattr(
            lexicon,
            "TOOL_HINTS",
            {k: v for k, v in lexicon.TOOL_HINTS.items() if k != "schedule.calculate"},
        )
    _rebuild_lexicon_caches(monkeypatch)


def test_both_annotations_carry_the_run_routing(
    live_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Both halves of the annotation are load-bearing, and which language each one carries is
    # measured rather than reasoned about. On the shipped 20-id registry:
    #   * hint row gone  -> 3 ids red (fa, hi, zh), all AMBIGUOUS: those three reach the tool only
    #     through the hint row's verbs, because their phrase is a part hit the score cannot win on
    #     its own;
    #   * concept gone   -> 4 ids red (fa, hi, tr, zh): Turkish loses its only exact spelling, and
    #     the tool signature still claims ``schedule_run`` because the hint row is what names it;
    #   * both gone      -> identical to the concept alone, and only then does the signature stop
    #     claiming it.
    # Every red id is a clarification and never a different command, which is the difference
    # between this unit and the grid above: taking the run vocabulary away makes the engine ask
    # instead of quietly starting something else.
    published = _calculate_winners(live_tools)
    assert set(published.values()) == {"schedule.calculate"}, published

    from construction_pm.intelligence.language import tool_signature

    _unpublish_run(monkeypatch, concept=False, hint=True)
    without_hint = _calculate_winners(live_tools)
    assert sorted(c for c, w in without_hint.items() if w == "schedule.calculate") == [
        "ar", "de", "en", "es", "fr", "ru", "tr",
    ], without_hint
    assert [without_hint[c] for c in ("fa", "hi", "zh")] == ["AMBIGUOUS"] * 3, without_hint
    assert "schedule_run" not in tool_signature(live_tools["schedule.calculate"]).concepts
    monkeypatch.undo()

    _unpublish_run(monkeypatch, concept=True, hint=False)
    without_concept = _calculate_winners(live_tools)
    assert sorted(c for c, w in without_concept.items() if w == "schedule.calculate") == [
        "ar", "de", "en", "es", "fr", "ru",
    ], without_concept
    assert [without_concept[c] for c in ("fa", "hi", "tr", "zh")] == ["AMBIGUOUS"] * 4, (
        without_concept
    )
    assert "schedule_run" in tool_signature(live_tools["schedule.calculate"]).concepts, (
        "the hint row is what claims the concept once the concept row is gone"
    )
    monkeypatch.undo()

    _unpublish_run(monkeypatch, concept=True, hint=True)
    assert "schedule_run" not in tool_signature(live_tools["schedule.calculate"]).concepts
    assert _calculate_winners(live_tools) == without_concept
    monkeypatch.undo()

    # The restore is part of the proof: a derived cache that outlived the patch would leave this
    # test reading a lexicon that no later test can trust.
    assert _calculate_winners(live_tools) == published
    assert "schedule_run" in tool_signature(live_tools["schedule.calculate"]).concepts


def test_the_run_concept_shares_no_phrase_with_another_concept() -> None:
    # The same rule as the grid, for the same reason: every word of a multi-word alias goes into
    # the parts index, so an alias reaches sentences nobody wrote. What this concept shares is the
    # schedule noun in five languages and one Spanish preposition — generic words the neighbouring
    # concepts already live on — and deliberately nothing from the calculation side, which is the
    # reason the published spellings are the compound «دوباره‌محاسبه» rather than the plain
    # «محاسبه». A new shared word here is a decision about a generic noun, not a silent hijack.
    from construction_pm.intelligence.language import lexicon

    claimed: dict[str, set[str]] = {}
    for index in (lexicon._TERM_ENTRIES, lexicon._TERM_PARTS):
        for spelling, entries in index.items():
            for concept_id, _language, _exact in entries:
                claimed.setdefault(spelling, set()).add(concept_id)
    mine = {spelling for spelling, owners in claimed.items() if "schedule_run" in owners}
    assert mine, "the concept publishes nothing, which is why the routing above would be red"
    shared = sorted(spelling for spelling in mine if claimed[spelling] != {"schedule_run"})
    assert not [spelling for spelling in shared if " " in spelling], shared
    assert set(shared) == {
        "del", "plan", "planning", "schedule", "плана", "الجدولة", "جدولة", "زمانبندي",
    }, shared
    assert claimed["زمانبندي"] == {"schedule_difference", "schedule_run"}, claimed["زمانبندي"]


def test_english_routes_without_claiming_the_word_run(live_tools: dict) -> None:
    # The alias shape, proven from both ends. The word «run» stays unclaimed by this concept, which
    # is what keeps the grid's row-number request (CALC_GRID_LEGS above) inside the grid; and the
    # English request still reaches the tool in the three measured wordings that a user produces,
    # including the one that says «run», because the compound and the creating verb carry the route.
    # The fourth form is a measured miss: «start a recalculation run over S-PROD» answers NO_MATCH,
    # since neither "start" nor "over" is in the cue set this tool's verbs reach through.
    from construction_pm.intelligence.language import lexicon

    for index in (lexicon._TERM_ENTRIES, lexicon._TERM_PARTS):
        assert all(
            concept_id != "schedule_run"
            for concept_id, _language, _exact in index.get("run", ())
        ), index.get("run")
    for sentence in (
        "create a recalculation run for snapshot S-PROD",
        "create a recalculation queue for snapshot S-PROD",
        "create a run for snapshot S-PROD",
        "add recalculation queue for S-PROD",
    ):
        resolution = resolve_request(
            sentence, tools=live_tools, language="en", today="2026-12-22"
        )
        assert resolution.status == "resolved", (sentence, resolution.code, resolution.reply)
        assert resolution.command.command_name == "schedule.calculate", sentence
        assert dict(resolution.command.payload) == CALC_PAYLOAD, sentence
    missed = resolve_request(
        "start a recalculation run over S-PROD", tools=live_tools, language="en",
        today="2026-12-22",
    )
    assert missed.status == "clarification", (missed.status, missed.reply)
    assert missed.command is None, missed.command


# Sentences that ask about a calculation without asking to start one: the derivation question, the
# queue as a thing to look at, and the bare noun. Twenty-seven of them across the ten languages,
# each measured before and after this concept was published.
CALC_READ_SENTENCES: list[tuple[str, str]] = [
    ("en", "what is the calculation"),
    ("en", "show the queue"),
    ("en", "how was this number calculated"),
    ("en", "list the runs"),
    ("fa", "محاسبه را نشان بده"),
    ("fa", "صف محاسبه چیست"),
    ("fa", "چطور حساب می‌شود"),
    ("fa", "عدد محاسبه چگونه به دست می‌آید"),
    ("ar", "اعرض الحساب"),
    ("ar", "ما هو صف الحساب"),
    ("ar", "كيف يتم حساب الجدولة"),
    ("tr", "hesap nasıl yapılır"),
    ("tr", "hesabı göster"),
    ("tr", "kuyruk nedir"),
    ("fr", "montre le calcul"),
    ("fr", "comment est calculé ce chiffre"),
    ("de", "wie wird das berechnet"),
    ("de", "die Berechnung anzeigen"),
    ("es", "mostrar la cola"),
    ("es", "cómo se calcula"),
    ("es", "muestra el cálculo"),
    ("ru", "покажи расчёт"),
    ("ru", "как считается это число"),
    ("zh", "查看计算"),
    ("zh", "计算是怎么来的"),
    ("hi", "गणना दिखाएँ"),
    ("hi", "कतार दिखाएँ"),
]

# The published spellings on their own, with no verb and no snapshot anywhere.
CALC_BARE_NOUNS: list[tuple[str, str]] = [
    ("en", "recalculation run"),
    ("en", "recalculation queue"),
    ("fa", f"صف دوباره{ZWNJ}محاسبه زمان{ZWNJ}بندی"),
    ("de", "Berechnungswarteschlange"),
    ("zh", "计算队列"),
]

# Sentences this concept sits next to, and the prose imperative that names no queue at all. Both
# lists carry the winner the engine reports today, so a move is visible as a diff instead of a
# silent change of answer.
CALC_NEIGHBOURS: list[tuple[str, str, str]] = [
    ("en", "what is the critical path", "schedule.critical_path"),
    ("en", "show the schedule", "schedule.health_summary"),
    ("de", "wie ist der fortschritt", "schedule.health_summary"),
    ("en", "activity A-1000", "activity.read"),
    ("en", "read the activity table", "activity.read"),
    ("en", "show the workspace", "workspace.read"),
    ("ru", "покажи критический путь", "schedule.critical_path"),
    ("fa", "جدول مقایسه بازتاب RPS-01", "schedule.compare"),
    ("fr", "afficher le planning", "MISSING_PARAMETERS"),
    ("fa", f"چطور float محاسبه می{ZWNJ}شود", "AMBIGUOUS"),
]
CALC_PROSE: list[tuple[str, str, str]] = [
    ("de", "Berechne den Plan neu", "MISSING_PARAMETERS"),
    ("tr", "planı yeniden hesapla", "MISSING_PARAMETERS"),
    ("fr", "recalcule le planning", "MISSING_PARAMETERS"),
    ("es", "recalcula el plan", "MISSING_PARAMETERS"),
    ("en", "recalculate the schedule now", "AMBIGUOUS"),
    ("en", "queue a calculation for S-PROD", "NO_MATCH"),
    # The bare verb stays an analysis — «محاسبه» asks to see the number the grid already has,
    # «بازمحاسبه» asks for a new one — and the two recompute imperatives below joined the write
    # side on 2026-12-30 with the cue plus concept-token pair mission 83419 U1 cycle 3 measured.
    ("fa", f"زمان{ZWNJ}بندی را محاسبه کن", "schedule.health_summary"),
    ("fa", f"زمان{ZWNJ}بندی را بازمحاسبه کن", "MISSING_PARAMETERS"),
    ("ru", "пересчитай расписание", "MISSING_PARAMETERS"),
    ("zh", "重新计算进度", "MISSING_PARAMETERS"),
    ("hi", "शेड्यूल की पुनर्गणना करें", "NO_MATCH"),
]

# The grid's own row-number refusal, which this concept's English alias nearly took: publishing
# «recalculation run» indexes the bare word «run» beside the run, and measured with it the first
# sentence below stopped binding RPS-01 and asked for an id the engineer had already written. The
# aliases are «recalculation queue» and «recalculate schedule» instead, and these three legs are
# what that choice protects.
CALC_GRID_LEGS: list[tuple[str, str, str]] = [
    ("en", "the difference rows of run 7 for RPS-01", "INVALID_PARAMETER"),
    ("en", "difference history of RPS-01", "schedule.compare"),
    ("en", "the difference rows for RPS-01", "schedule.compare"),
]


@pytest.mark.parametrize("code,sentence", CALC_READ_SENTENCES)
def test_a_question_about_a_calculation_never_starts_one(
    code: str, sentence: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        sentence, tools=live_tools, language=code, today="2026-12-22"
    )
    if resolution.status == "resolved":
        assert resolution.command.command_name != "schedule.calculate", (
            code,
            sentence,
            dict(resolution.command.payload),
        )


def test_the_run_vocabulary_moves_only_clarifications_onto_read_questions(
    live_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Publishing the calculation nouns costs the read side some of its vagueness and takes it no
    # answers. Six of the twenty-seven questions above stop being a capability list and start naming
    # the run as a candidate or refusing, and the one that resolves lands on a read of another
    # family: Arabic «اعرض الحساب» answers activity.read, the measured price of «حساب» having no
    # single-word Arabic equivalent for recomputation (recorded on the concept row). Persian is
    # untouched on every leg — «محاسبه را نشان بده» was measured hijacking toward this write surface
    # before «دوباره‌محاسبه» replaced «صف محاسبه», which is the whole reason for the compound.
    # Unpublishing both annotations returns all six to what they were, and nothing on either side of
    # the comparison resolves to the write.
    from construction_pm.intelligence.language.resolver import Resolution

    def winners() -> dict[tuple[str, str], Resolution]:
        return {
            (code, sentence): resolve_request(
                sentence, tools=live_tools, language=code, today="2026-12-22"
            )
            for code, sentence in CALC_READ_SENTENCES
        }

    published = winners()
    _unpublish_run(monkeypatch, concept=True, hint=True)
    without = winners()
    moved = sorted(
        key
        for key, resolution in published.items()
        if (resolution.status, resolution.code)
        != (without[key].status, without[key].code)
    )
    assert [key[0] for key in moved] == ["ar", "ar", "es", "es", "fr", "ru"], moved
    hijacked = [key for key in moved if published[key].status == "resolved"]
    assert [key[0] for key in hijacked] == ["ar"], moved
    assert published[hijacked[0]].command.command_name == "activity.read", moved
    assert all(published[key].code in {"AMBIGUOUS", "NO_MATCH"} for key in moved
               if published[key].status != "resolved"), moved
    assert [key for key in moved if key[0] == "fa"] == [], moved
    assert all(
        r.status != "resolved" or r.command.command_name != "schedule.calculate"
        for r in (*published.values(), *without.values())
    )


def test_a_bare_calculation_noun_does_not_start_a_run(live_tools: dict) -> None:
    # The vocabulary without a verb: English and German say NO_MATCH, Persian and Chinese answer
    # AMBIGUOUS. Neither state is a write, and that is the property worth pinning — the phrase is
    # indexed, so the only thing standing between a noun and a queued job is the resolver's need for
    # an action cue. Measured, and the reason the missing-snapshot leg above is a clarification
    # rather than a refusal.
    for code, sentence in CALC_BARE_NOUNS:
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-22"
        )
        assert resolution.status == "clarification", (code, sentence, resolution.status)
        assert resolution.code in {"NO_MATCH", "AMBIGUOUS"}, (code, sentence, resolution.code)


def test_a_read_only_session_offers_the_run_no_way_in(live_tools: dict) -> None:
    # The grant layer's job, exercised at the resolver: with mutations closed, the same sentence
    # that resolves above cannot even name the command. ``REGISTRY_ACTIONS["schedule.calculate"]``
    # is a create, and creates are not in the read-only candidate set.
    for code in ("en", "fa"):
        resolution = resolve_request(
            CALC_SENTENCES[code], tools=live_tools, language=code, today="2026-12-22",
            allow_mutations=False,
        )
        assert resolution.command is None, (code, resolution.command)
        assert resolution.status == "clarification", (code, resolution.status)


def test_the_run_leaves_other_questions_with_their_own_tools(live_tools: dict) -> None:
    # Ten sentences this concept sits next to, each measured before and after it was published and
    # re-measured with both annotations gone. None of them moved, and none of them should: the run
    # is a queue over a snapshot, not the critical path, the health of a schedule, a table, a
    # workspace, or the grid that shows a calculation that already happened.
    for language, sentence, wanted in CALC_NEIGHBOURS:
        resolution = resolve_request(
            sentence, tools=live_tools, language=language, today="2026-12-22"
        )
        winner = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
        assert winner == wanted, (language, sentence, winner, resolution.reply)


def test_the_run_leaves_the_grids_own_row_number_with_the_grid(live_tools: dict) -> None:
    # The neighbour the vocabulary change actually threatened: a request for «the difference rows of
    # run 7 for RPS-01» names the grid, a row the engineer counts on screen, and the reflection. The
    # English alias that carries this concept was chosen so the word «run» never reaches the parts
    # index, because measured with it there, the request stopped binding RPS-01 at all and the
    # answer asked the engineer for an id already in the sentence. That is the shape this test
    # forbids: the grid keeps its own refusal code, and the two clean reads keep their payload.
    for code, sentence, wanted in CALC_GRID_LEGS:
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-22"
        )
        winner = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
        assert winner == wanted, (sentence, winner, resolution.reply)
        if wanted == "schedule.compare":
            assert resolution.command.payload["reflection_project_id"] == "RPS-01", sentence


def test_the_prose_recompute_imperatives_reach_the_write_where_served(
    live_tools: dict,
) -> None:
    # Released from gap-pinning by mission 83419 U1 cycle 3 on 2026-12-30. What this test used to
    # pin — that an imperative built from the plain verb still answered a read in fa, ru and zh —
    # measured as three different problems, and the fix is three different shapes: Persian
    # «زمان‌بندی را بازمحاسبه کن» needed only the create cue «بازمحاسبه», because its subject word
    # already singles the schedule family out; Russian «пересчитай расписание» with the cue alone
    # tied all five create tools, since no word of the sentence names the run, and needed the verb
    # «пересчитай» itself claimed by the run row — the plausible noun phrase «пересчёт
    # расписания» was measured and rejected, because its parts index pulled «сохрани расписание
    # как новую базу» off its own ambiguity and onto the run; Chinese fuses verb and object into
    # one token that the bigram index cannot bridge to a four-character term, so «重新计算进度» as
    # typed is indexed in both tables. The legs this cycle released ask the run itself for the
    # snapshot the sentence never names (``snapshot_id``); the four legs that always passed reach
    # the comparison grid's clarification for ``reflection_project_id`` through their phrase
    # aliases, which is the measured shape, not a smoothing. The bare Persian «محاسبه» stays a
    # read on purpose — to compute is to be shown, to re-compute is to start the job — English
    # stays two answers (the near-synonym pair that asks which command, the queue phrase that
    # refuses), and Hindi's NO_MATCH stands until its locale work in A-04.
    for code, sentence, wanted in CALC_PROSE:
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-22"
        )
        winner = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
        assert winner == wanted, (code, sentence, winner, resolution.reply)
        if sentence in {
            f"زمان{ZWNJ}بندی را بازمحاسبه کن", "пересчитай расписание", "重新计算进度"
        }:
            assert resolution.missing == ("snapshot_id",), (code, sentence, resolution.missing)


def test_the_run_is_annotated_as_a_write_on_its_own_subject_words(live_tools: dict) -> None:
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["schedule.calculate"])
    assert "schedule_run" in signature.concepts, signature.concepts
    assert signature.action == "create", (
        "a write that looks like a read reaches a session with no approval path"
    )
    assert "create" in signature.verbs, signature.verbs


# ----------------------------------------------------------- cost.read (the Expenses surface)

# One ask per language, each printed by the engine over the shipped 22-id registry before it was
# written here, and each answering ``/cost.read {"mode":"expenses"}``. The Turkish row is the report
# phrasing kept from the pre-peel-rule days, when the bare accusative was a pinned gap
# (``test_the_turkish_accusative_of_the_head_word_routes``; released by mission 83419 U1 once
# ``ConceptHit.peeled`` landed -- both phrasings now answer the same read).
COST_SENTENCES: dict[str, str] = {
    "en": "what are the project expenses?",
    "fa": "مصروفات پروژه را نشان بده",
    "ar": "اعرض مصروفات المشروع",
    "tr": "proje gider raporunu göster",
    "fr": "affiche les dépenses du projet",
    "de": "zeige die Auslagen des Projekts",
    "es": "muestra los gastos del proyecto",
    "ru": "покажи расходы проекта",
    "zh": "显示项目费用",
    "hi": "परियोजना व्यय दिखाएँ",
}
# The tool's own default mode, stated by the tool rather than invented by the request: Help
# G57529-01 page 32 describes the expense list, so a sentence that names no mode reads that list.
COST_PAYLOAD = {"mode": "expenses"}
# Re-measured on this slice: the Arabic ask is answered in Persian, the same engine behaviour the
# difference family pins above, because both sentences sit in the shared Arabic-Persian script.
COST_ANSWER_LANGUAGE = {"ar": "fa"}

# Second spellings, each measured to reach the same command: the other noun the Expenses page uses
# («开支» beside «费用»), the report phrasing, the two-suffix accusative that does resolve, and the
# generic money word a user reaches for when they mean cost rather than expense.
COST_SECOND_SPELLING = [
    ("fa", "گزارش مصروفات پروژه را بده"),
    ("tr", "giderleri göster"),
    ("zh", "项目开支有哪些"),
    ("ar", "كم بلغت المصروفات الفعلية؟"),
    ("de", "Zeige die Kosten im Projekt"),
    ("fa", "هزینه پروژه را نشان بده"),
]

# The remaining modes, bound from prose where the engine can bind them.
COST_MODE_SENTENCES = [
    ("en", "show expense EX-12", {"mode": "expense", "expense_id": "EX-12"}),
    ("en", "what is the cost summary?", {"mode": "summary"}),
    ("en", "which cost accounts exist?", {"mode": "accounts"}),
]

# Sentences this family sits next to, each measured before ``cost.read`` was mounted and after. The
# first thirteen did not move. The last two did, and moved correctly: a bare "show the costs" used to
# ask ``schedule.compare`` for a reflection id nobody mentioned.
#
# One of the first thirteen moved on 2026-12-30 (mission 83419 U1 cycle 5, defect 4). "which
# resources are overallocated?" was pinned here as the record of a misroute: the sentence stated no
# vocabulary spelling, the trio ``resource.capacity``/``resource.check_availability``/
# ``resource.leveling`` tied at 25, and the runnable-unique rule let the gap-free capacity profile
# answer silently. Adding the ``overallocated`` spellings to the ``resource_availability`` concept
# released the sentence but kept the silent winner -- both availability reads scored 29 -- until
# ``TOOL_SUBJECTS`` named ``resource_availability`` as ``resource.check_availability``'s own subject
# (lexicon.py:374-385), the read whose output is the only one that carries the ``overallocated``
# field. It now leads alone at 35 and asks for its own two dates. Deleting that row is the mutant
# this leg asserts against: measured, the sentence goes back to ``resolved resource.capacity``.
COST_NEIGHBOURS = [
    ("en", "what is the critical path?", "schedule.critical_path", None),
    ("en", "show the activity table", "activity.read", None),
    ("en", "show the schedule health", "schedule.health_summary", None),
    ("fa", "وضعیت زمان‌بندی چطور است؟", "schedule.health_summary", None),
    ("en", "how is the project doing?", "AMBIGUOUS", None),
    ("en", "show the audit history", "AMBIGUOUS", None),
    ("en", "which resources are overallocated?", "MISSING_PARAMETERS", "resource.check_availability"),
    ("en", "list the resources", "AMBIGUOUS", None),
    ("en", "what is the budget vs actual?", "AMBIGUOUS", None),
    ("en", "show the cash flow", "AMBIGUOUS", None),
    ("en", "show the earned value summary", "MISSING_PARAMETERS", "evm.summary"),
    ("en", "capture a baseline", "MISSING_PARAMETERS", "baseline.variance"),
    ("en", "compare this project to the baseline", "MISSING_PARAMETERS", "schedule.compare"),
    ("de", "Zeige die Kosten im Projekt", "cost.read", None),
    ("fa", "هزینه پروژه را نشان بده", "cost.read", None),
]


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_an_expense_request_finds_the_registered_read(code: str, live_tools: dict) -> None:
    resolution = resolve_request(
        COST_SENTENCES[code], tools=live_tools, language=code, today="2026-12-22"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "cost.read"
    assert resolution.language == COST_ANSWER_LANGUAGE.get(code, code), (
        code,
        resolution.language,
    )
    assert dict(resolution.command.payload) == COST_PAYLOAD


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_expense_answer_survives_the_parsers_json_round_trip(
    code: str, live_tools: dict
) -> None:
    resolution = resolve_request(
        COST_SENTENCES[code], tools=live_tools, language=code, today="2026-12-22"
    )
    text = resolution.command.command_text()
    assert text.startswith("/cost.read ")
    assert json.loads(text.split(" ", 1)[1]) == COST_PAYLOAD


@pytest.mark.parametrize(("code", "sentence"), COST_SECOND_SPELLING)
def test_a_second_spelling_of_the_expense_noun_routes_the_same(
    code: str, sentence: str, live_tools: dict
) -> None:
    resolution = resolve_request(sentence, tools=live_tools, language=code, today="2026-12-22")
    assert resolution.status == "resolved", (code, sentence, resolution.code, resolution.reply)
    assert resolution.command.command_name == "cost.read", (code, sentence, resolution.command)


@pytest.mark.parametrize(("code", "sentence", "payload"), COST_MODE_SENTENCES)
def test_the_other_expense_modes_are_bound_from_prose(
    code: str, sentence: str, payload: dict, live_tools: dict
) -> None:
    resolution = resolve_request(sentence, tools=live_tools, language=code, today="2026-12-22")
    assert resolution.status == "resolved", (sentence, resolution.code, resolution.reply)
    assert resolution.command.command_name == "cost.read", sentence
    assert dict(resolution.command.payload) == payload, sentence


def test_a_category_named_in_prose_is_not_bound_as_a_filter(live_tools: dict) -> None:
    # Measured, not smoothed over. «list the expenses in the material category» reaches the read and
    # binds ``mode``, but no ``category``: the store's vocabulary (material, subcontract, labor,
    # travel, overhead, other) has no per-language spelling in the intent lexicon, and binding the
    # slot from a word that also names a resource category would be a guess the engineer cannot see.
    # The unfiltered page is the right answer; the gap costs the narrowing, nothing more.
    resolution = resolve_request(
        "list the expenses in the material category", tools=live_tools, language="en",
        today="2026-12-22",
    )
    assert resolution.status == "resolved", (resolution.code, resolution.reply)
    assert resolution.command.command_name == "cost.read"
    payload = dict(resolution.command.payload)
    assert "category" not in payload, payload
    assert payload == COST_PAYLOAD, payload


def test_the_turkish_accusative_of_the_head_word_routes(live_tools: dict) -> None:
    # Released on 2026-12-30 (mission 83419 U1). This sentence used to end AMBIGUOUS with
    # seven options and ``cost.read`` among the losers: «giderlerini» is two suffixes past
    # the published head word, ``concept_hits`` reached the concept from it as an inexact
    # hit, and resolver.py:223 kept the exact hits whenever there were any -- «proje» is
    # exact, so the expense noun was deleted before any tool was scored. The fix is the
    # peel rule it asked for: ``ConceptHit.peeled`` marks a hit whose written word lands
    # on an indexed head word once real inflectional suffixes are removed, and the
    # resolver keeps that tier beside the exact one. Compound halves (the German stopword
    # «des» naming half a term is NOT a peel) and fuzzy edits keep yielding, which is why
    # de/es/fa in test_all_three_annotations_carry_the_expense_routing measure unchanged.
    # Measured after the rule, all three phrasings answer the expense read: the accusative
    # alone, the accusative beside «proje», and the compound with «raporunu».
    for sentence in ("proje giderlerini göster", "giderlerini göster", "proje giderleri raporunu göster"):
        outcome = resolve_request(sentence, tools=live_tools, language="tr", today="2026-12-22")
        assert outcome.status == "resolved", (sentence, outcome.code, outcome.reply)
        assert outcome.command.command_name == "cost.read", (sentence, outcome.command)
    hits = concept_hits(tokens("proje giderlerini"), language="tr")
    assert [
        (hit.concept_id, hit.exact, hit.peeled) for hit in hits if hit.concept_id == "expense"
    ] == [("expense", False, True)], [(hit.concept_id, hit.exact, hit.peeled) for hit in hits]


def test_the_expense_read_is_annotated_on_its_own_subject_words(live_tools: dict) -> None:
    from construction_pm.intelligence.language import TOOL_SUBJECTS, tool_signature
    from construction_pm.intelligence.language.lexicon import TOOL_HINTS

    signature = tool_signature(live_tools["cost.read"])
    assert "expense" in signature.concepts, signature.concepts
    assert "cost" in signature.concepts, "the segment fallback is what answers a bare money word"
    assert signature.action == "read", signature.action
    assert "read" in signature.verbs, signature.verbs
    assert TOOL_HINTS["cost.read"] == ("read", ("expense",)), TOOL_HINTS["cost.read"]
    assert TOOL_SUBJECTS["cost.read"] == ("expense",), TOOL_SUBJECTS


def _expense_winners(live_tools: dict) -> dict[str, str]:
    """What each of the ten languages reaches, by command name or by refusal code."""

    winners = {}
    for code, sentence in COST_SENTENCES.items():
        resolution = resolve_request(
            sentence, tools=live_tools, language=code, today="2026-12-22"
        )
        winners[code] = (
            resolution.command.command_name
            if resolution.command is not None
            else resolution.code
        )
    return winners


def _unpublish_expense(
    monkeypatch: pytest.MonkeyPatch, *, concept: bool, hint: bool, subject: bool
) -> None:
    """Take the three annotations this unit publishes off the built lexicon."""

    from construction_pm.intelligence import concepts as concept_table
    from construction_pm.intelligence.language import lexicon

    if concept:
        table = {
            spelling: tuple(e for e in entries if e[0] != "expense")
            for spelling, entries in concept_table._TERM_INDEX.items()
        }
        monkeypatch.setattr(
            concept_table, "_TERM_INDEX", {k: v for k, v in table.items() if v}
        )
        monkeypatch.setattr(
            concept_table,
            "ENGINEERING_CONCEPTS",
            tuple(
                c for c in concept_table.ENGINEERING_CONCEPTS if c.concept_id != "expense"
            ),
        )
        monkeypatch.setattr(
            concept_table,
            "_CONCEPTS_BY_ID",
            {
                k: v
                for k, v in concept_table._CONCEPTS_BY_ID.items()
                if k != "expense"
            },
        )
    if hint:
        monkeypatch.setattr(
            lexicon,
            "TOOL_HINTS",
            {k: v for k, v in lexicon.TOOL_HINTS.items() if k != "cost.read"},
        )
    if subject:
        # ``resolver.py:37`` names this table in its ``from .lexicon import`` block, so the resolver
        # reads its own module-level binding and not the attribute on ``lexicon``. Patching only the
        # lexicon here is a mutant that changes nothing, and a mutant that changes nothing is a mutant
        # that lies -- which is the exact trap ``_rebuild_lexicon_caches`` documents for the derived
        # indices. Both bindings go, and ``_SUBJECT_CACHE`` is cleared with them below.
        from construction_pm.intelligence.language import resolver

        stripped = {k: v for k, v in lexicon.TOOL_SUBJECTS.items() if k != "cost.read"}
        monkeypatch.setattr(lexicon, "TOOL_SUBJECTS", stripped)
        monkeypatch.setattr(resolver, "TOOL_SUBJECTS", stripped)
    _rebuild_lexicon_caches(monkeypatch)


def test_all_three_annotations_carry_the_expense_routing(
    live_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Each of the three rows was added for a reason, and the reason is measured here rather than
    # claimed. Printed over this fixture (the shipped 22-id registry), and re-measured on
    # 2026-12-30 after the mission 83419 U1 peel rule moved the Turkish row off the tie line:
    #   * the TOOL_HINTS row gone  -> all ten still resolve. The tool's own description names the
    #     surface, and a description word reaches the same alias index by another path. The row is
    #     redundancy kept for the day that description is shortened, exactly as the progress pair
    #     documents it. No id goes red.
    #   * the TOOL_SUBJECTS row gone -> seven ids red: en/fa/fr/es/ru/zh/hi answer AMBIGUOUS,
    #     because ``activity.read``, ``resource.capacity``, ``schedule.compare`` and
    #     ``schedule.health_summary`` each reach cost.read's score from the near-universal word
    #     "project" plus the read verb. Arabic and German survive: their sentences state no concept
    #     those rivals claim, so the plain +4 for the concept already decided them. Turkish goes
    #     red differently -- a strict wrong answer -- for the reason pinned on the leg below.
    #   * the concept gone -> the same seven AMBIGUOUS, Arabic becomes CAPABILITIES (nothing left in
    #     the sentence names any concept, so the registry lists itself), Turkish answers
    #     ``schedule.health_summary`` (only the peeled «rapor» concept survives), and German answers
    #     ``evm.summary`` -- asking for a ``baseline_id``, a ``currency`` and a ``data_date`` nobody
    #     mentioned. A wrong command, which is the outcome the alias set exists to prevent.
    #   * concept plus either row, or all three -> identical to the concept alone. The concept is the
    #     alias source, so a hint or a subject naming it decides nothing once the spellings are gone.
    published = _expense_winners(live_tools)
    assert set(published.values()) == {"cost.read"}, published

    _unpublish_expense(monkeypatch, concept=False, hint=True, subject=False)
    assert _expense_winners(live_tools) == published
    monkeypatch.undo()

    _unpublish_expense(monkeypatch, concept=False, hint=False, subject=True)
    without_subject = _expense_winners(live_tools)
    assert [c for c, w in without_subject.items() if w == "cost.read"] == ["ar", "de"], (
        without_subject
    )
    assert {without_subject[c] for c in ("en", "fa", "fr", "es", "ru", "zh", "hi")} == {
        "AMBIGUOUS"
    }, without_subject
    # Re-measured on 2026-12-30 (mission 83419 U1): the peel rule moved tr from this tie
    # to a wrong command in the hypothetical. «gider» is exact and «raporunu» now peels
    # to the indexed head word «rapor», so the report concept survives beside the project
    # concept even without TOOL_SUBJECTS -- and ``schedule.health_summary`` claims
    # ``report`` from its description while the subject-less cost.read cannot. An eight-red
    # mutation became a seven-red plus one misroute; it stays loud in this table because
    # the annotation removal is what makes the wrong command strict. Nothing ships changed:
    # the published leg above still answers cost.read in all ten.
    assert without_subject["tr"] == "schedule.health_summary", without_subject
    monkeypatch.undo()

    _unpublish_expense(monkeypatch, concept=True, hint=False, subject=False)
    without_concept = _expense_winners(live_tools)
    assert without_concept["ar"] == "CAPABILITIES", without_concept
    german = resolve_request(
        COST_SENTENCES["de"], tools=live_tools, language="de", today="2026-12-22"
    )
    assert german.code == "MISSING_PARAMETERS", german.code
    assert "evm.summary" in german.reply, german.reply
    # tr left this set with the peel rule too (same mechanism as the subject mutant above,
    # and stronger here: «gider» loses its concept with the spellings, but «raporunu» still
    # peels to «rapor», so the report concept alone lifts ``schedule.health_summary``).
    assert without_concept["tr"] == "schedule.health_summary", without_concept
    assert {without_concept[c] for c in ("en", "fa", "fr", "es", "ru", "zh", "hi")} == {
        "AMBIGUOUS"
    }, without_concept
    monkeypatch.undo()

    _unpublish_expense(monkeypatch, concept=True, hint=True, subject=False)
    assert _expense_winners(live_tools) == without_concept
    monkeypatch.undo()

    _unpublish_expense(monkeypatch, concept=True, hint=True, subject=True)
    from construction_pm.intelligence.language import tool_signature

    signature = tool_signature(live_tools["cost.read"])
    assert "expense" not in signature.concepts, signature.concepts
    assert _expense_winners(live_tools) == without_concept
    monkeypatch.undo()

    # The restore is part of the proof, as it is for every mutant in this file.
    assert _expense_winners(live_tools) == published
    assert "expense" in tool_signature(live_tools["cost.read"]).concepts


def test_the_expense_concept_claims_twenty_three_words_and_one_named_share() -> None:
    # Every spelling this concept publishes is a single word in one of the ten supported languages.
    # The second clause used to be "and none of them belongs to another concept"; mission 83419 U1
    # turned it into a named list, because the everyday Persian noun «هزینه» genuinely names both the
    # shared money concept and the Expenses surface, and the family's own writes proved it: without
    # the share, a Persian create sentence tied ``expense.create`` with ``baseline.capture`` on the
    # ``cost`` concept alone. The cpi entry on the folded form is the part-index mechanism this
    # concept's own header warns about: «شاخص عملکرد هزینه» is a multi-word cpi alias, and
    # ``_build_part_index`` publishes its «هزینه» part to every concept that owns the whole. The set
    # is named rather than counted so the next alias is a decision: a new word moves the literal, and
    # a word another concept owns moves the share.
    from construction_pm.intelligence.language import lexicon

    claimed: dict[str, set[str]] = {}
    for index in (lexicon._TERM_ENTRIES, lexicon._TERM_PARTS):
        for spelling, entries in index.items():
            for concept_id, _language, _exact in entries:
                claimed.setdefault(spelling, set()).add(concept_id)
    mine = {spelling for spelling, owners in claimed.items() if "expense" in owners}
    # Measured, and the German row reads folded because it is: ``_build_term_index`` keys every
    # spelling through ``normalize_text``, so «Auslagen» and «Fremdkosten» are published to the
    # lexicon and indexed as their lowercase forms. The literal states the index, not the alias.
    assert mine == {
        "expense", "expenses",                                              # en
        "مصروفات", "مصروف", "هزينه", "هزينهها",                              # fa
        "المصروفات", "مصروفات", "المصروف",                                  # ar
        "gider", "masraf",                                                  # tr
        "frais", "dépenses",                                                # fr
        "auslagen", "fremdkosten",                                          # de
        "gastos", "gasto", "viáticos",                                      # es
        "расходы", "затраты",                                               # ru
        "费用", "开支",                                                      # zh
        "व्यय", "खर्च",                                                     # hi
    }, sorted(mine)
    assert len(mine) == 23, len(mine)
    assert not [spelling for spelling in mine if " " in spelling], sorted(mine)
    shared = {spelling: sorted(claimed[spelling]) for spelling in mine if claimed[spelling] != {"expense"}}
    assert shared == {
        "هزينه": ["cost", "cpi", "expense"],
        "هزينهها": ["cost", "expense"],
    }, shared


@pytest.mark.parametrize(
    ("code", "sentence", "wanted", "named"), COST_NEIGHBOURS, ids=lambda value: str(value)[:34]
)
def test_the_expense_read_leaves_other_questions_with_their_own_tools(
    code: str, sentence: str, wanted: str, named: str | None, live_tools: dict
) -> None:
    resolution = resolve_request(sentence, tools=live_tools, language=code, today="2026-12-22")
    winner = (
        resolution.command.command_name if resolution.command is not None else resolution.code
    )
    assert winner == wanted, (code, sentence, winner, resolution.reply)
    if named:
        # A clarification that names its command has to name the right one.
        assert named in resolution.reply, (sentence, resolution.reply)
        assert "cost.read" not in resolution.reply, (sentence, resolution.reply)
    elif wanted != "cost.read":
        assert "cost.read" not in (resolution.options or ()), (sentence, resolution.options)


def test_the_cpi_question_keeps_the_read_that_computes_the_index(live_tools: dict) -> None:
    # The one neighbour this slice did move, and moved back. Mounting ``cost.read`` gave the shared
    # ``cost`` concept a subject owner for the first time, which beat ``evm.summary`` by two points on
    # "what is the cost performance index?" -- the money read answering for the index. ``TOOL_SUBJECTS``
    # now names ``cpi`` and ``spi`` as ``evm.summary``'s own subjects, because that read's envelope is
    # what carries them. The answer below is the earned-value tool asking for the slots its own schema
    # requires: what it said before this slice, measured again after it.
    resolution = resolve_request(
        "what is the cost performance index?", tools=live_tools, language="en", today="2026-12-22"
    )
    assert resolution.status == "clarification", (resolution.status, resolution.reply)
    assert resolution.code == "MISSING_PARAMETERS", resolution.code
    assert "evm.summary" in resolution.reply, resolution.reply
    assert "cost.read" not in (resolution.options or ()), resolution.options
    abbreviated = resolve_request(
        "what is the CPI?", tools=live_tools, language="en", today="2026-12-22"
    )
    assert abbreviated.code == "MISSING_PARAMETERS", abbreviated.code
    assert "evm.summary" in abbreviated.reply, abbreviated.reply


# ---------------------------------------------------------------------------
# The write half of the Expenses surface. ``build_expense_tools`` composes the three ids over the
# deployment's own cost register, and the preview composition already mounts them -- but no sentence
# in this file reached them until mission 83419 U1 mounted the family here. Measuring the mount
# exposed the defect the same cycle fixed: each write describes itself with the words "reads back",
# and ``tool_signature`` let description tokens lend verbs to every tool, so with the writes in the
# pool a Persian ``نشان بده`` sentence about showing the register answered ``expense.create`` (29)
# instead of ``cost.read`` (25) -- a documentation word had turned a read verb into a durable run.
# ``lends_verbs_from_prose`` in lexicon.py closes that door for approval-gated tools: a write keeps
# the verbs of its hint row, its own id segments and its registry action, never its prose. The other
# half of the mount is vocabulary: Persian «هزینه» and Spanish «gasto» now belong to the expense
# concept beside ``cost``/``gastos`` (named in the concept test above), because a sentence that names
# the noun the write is ``about`` has to reach the write that owns it, and not a money tool sharing
# the generic word. Every figure below was printed over the merged registry (24 stage-1 ids + 3).
# ---------------------------------------------------------------------------

EXPENSE_WRITE_SENTENCES: dict[str, tuple[str, str, str]] = {
    # (create, update, delete), each sentence in the language it is pinned for.
    "en": ("create an expense", "update the expense", "delete the expense"),
    "fa": (
        "یک هزینه جدید ثبت کن",
        f"هزینه را به{ZWNJ}روزرسانی کن",
        "هزینه را حذف کن",
    ),
    "ar": ("إنشاء مصروف", "تعديل المصروف", "حذف المصروف"),
    "tr": ("gider oluştur", "gideri güncelle", "gideri sil"),
    "fr": ("créer une dépense", "modifier la dépense", "supprimer la dépense"),
    "de": ("eine Auslage anlegen", "die Auslage aktualisieren", "die Auslage löschen"),
    "es": ("crear un gasto", "actualizar el gasto", "eliminar el gasto"),
    "ru": ("создать расход", "изменить расход", "удалить расход"),
    "zh": ("创建一笔费用", "更新费用", "删除费用"),
    "hi": ("व्यय बनाएँ", "व्यय बदलें", "व्यय हटाएँ"),
}

# What each write asks for when the sentence names no row: the create demands its whole ledger row,
# the update and the delete share the two demands that make a mutation addressable. Printed from the
# tools' own schemas, not from the resolver.
EXPENSE_WRITE_SLOTS: dict[str, tuple[str, ...]] = {
    "create": ("activity_id", "category", "currency", "expense_id", "name"),
    "update": ("expected_revision", "expense_id"),
    "delete": ("expected_revision", "expense_id"),
}


def _expense_write_winners(live_tools: dict, expense_write_tools: dict) -> dict[str, str]:
    """What each family sentence reaches over the merged pool: a command, or what it was asked for."""

    registry = {**live_tools, **expense_write_tools}
    winners: dict[str, str] = {}
    for code, sentences in EXPENSE_WRITE_SENTENCES.items():
        for verb, sentence in zip(("create", "update", "delete"), sentences):
            resolution = resolve_request(
                sentence, tools=registry, language=code, today="2026-12-22"
            )
            named = next(
                (
                    f"expense.{other}"
                    for other in ("create", "update", "delete")
                    if f"expense.{other}" in (resolution.reply or "")
                ),
                "-",
            )
            winners[f"{code}/{verb}"] = f"{resolution.code}|{named}|{','.join(resolution.missing)}"
    return winners


@pytest.fixture(scope="module")
def expense_write_tools() -> dict:
    """The three real writes, composed over the same SQLite cost stack the contract suite uses."""

    import sqlite3
    from datetime import datetime, timezone

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_expense_tools import (
        build_expense_dependencies,
        build_expense_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.cost_api import CostAPI
    from construction_pm.cost_application import CostApplicationService
    from construction_pm.cost_persistence import SQLiteCostStore

    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    transaction_manager = SQLiteTransactionManager(connection)
    tools = build_expense_tools(
        dependencies=build_expense_dependencies(
            cost_api=CostAPI(
                CostApplicationService(store, default_project_policy(), transaction_manager)
            ),
            authorization_policy=default_project_policy(),
            clock=lambda: datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc),
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=transaction_manager,
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


def test_the_expense_writes_are_invisible_until_the_one_call_composes_it(
    live_tools: dict, expense_write_tools: dict
) -> None:
    assert [name for name in live_tools if name.startswith("expense.")] == [], sorted(live_tools)
    assert sorted(expense_write_tools) == ["expense.create", "expense.delete", "expense.update"]
    assert len({**live_tools, **expense_write_tools}) == len(live_tools) + 3
    for name in ("expense.create", "expense.delete", "expense.update"):
        assert expense_write_tools[name].requires_human_approval is True, name
    # The verbs a write keeps are the contract's own -- hint row, id segment, registry action -- and
    # the leak this cycle closed is visible from the other side: none of them answers a read verb.
    from construction_pm.intelligence.language import tool_signature

    for verb in ("create", "update", "delete"):
        signature = tool_signature(expense_write_tools[f"expense.{verb}"])
        assert signature.verbs == {verb}, (verb, sorted(signature.verbs))
        assert "expense" in signature.concepts, signature.concepts
    assert expense_write_tools["expense.create"].input_schema["required"] == [
        "expense_id", "name", "category", "currency", "activity_id",
    ], expense_write_tools["expense.create"].input_schema["required"]
    assert expense_write_tools["expense.update"].input_schema["required"] == [
        "expense_id", "expected_revision",
    ], expense_write_tools["expense.update"].input_schema["required"]
    assert expense_write_tools["expense.delete"].input_schema["required"] == [
        "expense_id", "expected_revision",
    ], expense_write_tools["expense.delete"].input_schema["required"]


@pytest.mark.parametrize(
    ("code", "verb"),
    [
        (code, verb)
        for code in EXPENSE_WRITE_SENTENCES
        for verb in ("create", "update", "delete")
    ],
    ids=lambda value: str(value)[:34],
)
def test_an_expense_write_sentence_names_the_write_and_asks_for_its_own_slots(
    code: str, verb: str, live_tools: dict, expense_write_tools: dict
) -> None:
    sentence = EXPENSE_WRITE_SENTENCES[code][("create", "update", "delete").index(verb)]
    resolution = resolve_request(
        sentence, tools={**live_tools, **expense_write_tools}, language=code, today="2026-12-22"
    )
    assert resolution.status == "clarification", (code, sentence, resolution.status)
    # A durable write is never resolved silently: the engine names the command it would propose and
    # asks for the slots the row needs. Naming the right command is the whole parity claim -- the
    # reply line is what an engineer reads to correct a misroute.
    assert resolution.code == "MISSING_PARAMETERS", (code, sentence, resolution.code)
    assert resolution.missing == EXPENSE_WRITE_SLOTS[verb], (code, sentence, resolution.missing)
    assert f"expense.{verb}" in resolution.reply, (code, sentence, resolution.reply)
    for other in ("create", "update", "delete"):
        if other != verb:
            assert f"expense.{other}" not in resolution.reply, (code, sentence, other)
    assert "cost.read" not in resolution.reply, (code, sentence, resolution.reply)


def test_mounting_the_writes_leaves_every_expense_read_on_the_read(
    live_tools: dict, expense_write_tools: dict
) -> None:
    # The mutant in the other direction: if a write could borrow a read verb again, the first leg
    # below is the Persian ``نشان بده`` sentence that measured at 29 for ``expense.create`` against
    # 25 for ``cost.read`` before lexicon.py closed the door -- with the required slots missing, the
    # engine would have asked to run a mutation nobody proposed. Every published read sentence, the
    # second spellings this family pins, and the share words all stay on ``cost.read``.
    registry = {**live_tools, **expense_write_tools}
    for code, sentence in COST_SENTENCES.items():
        resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
        assert resolution.status == "resolved", (code, sentence, resolution.code, resolution.reply)
        assert resolution.command.command_name == "cost.read", (
            code,
            sentence,
            resolution.command.command_name,
        )
    for code, sentence in COST_SECOND_SPELLING:
        resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
        winner = (
            resolution.command.command_name if resolution.command is not None else resolution.code
        )
        assert winner == "cost.read", (code, sentence, winner, resolution.reply)


def test_a_mixed_cue_sentence_resolves_to_the_read_and_never_proposes_the_write(
    live_tools: dict, expense_write_tools: dict
) -> None:
    # The other side of the door this cycle closed, measured rather than assumed. A sentence that
    # carries both a write cue and a read cue still reaches the tie-break, and the tie-break keeps
    # its shipped asymmetry: the write demands its whole row, the read demands nothing, so the
    # runnable candidate answers. Before the lean-verb rule the same sentence could land on
    # ``expense.create`` asking for five parameters (29 against 25, printed on the merged pool
    # during mission 83419 U1) -- the engine naming a durable mutation nobody led with. Both the
    # tied-cue leg and the pure-read leg answer the read, and no write is even offered.
    registry = {**live_tools, **expense_write_tools}
    for code, sentence in (
        ("fa", "یک هزینه جدید ثبت کن و نشان بده"),
        ("fa", f"هزینه را به{ZWNJ}روزرسانی کن و نشان بده"),
        ("en", "show the expenses"),
    ):
        resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
        assert resolution.status == "resolved", (code, sentence, resolution.status, resolution.reply)
        assert resolution.command.command_name == "cost.read", (
            code,
            sentence,
            resolution.command.command_name,
        )
        assert not [option for option in resolution.options or () if option.startswith("/expense.")], (
            code,
            sentence,
            resolution.options,
        )


def test_the_expense_write_hint_rows_are_declarative_not_load_bearing(
    live_tools: dict, expense_write_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The mutant this section owes its own rule, and the inverse claim of the cost.read row above:
    # the three hint rows state what the ids already are -- their verb is the registry action, their
    # noun is the segment their names spell -- so deleting them must move no figure. That is a
    # measurement, not a style note: it is what separates this family's rows from ``cost.read``'s
    # (mounted by ``test_all_three_annotations_carry_the_expense_routing``) and it tells a future
    # reader the hints may be pruned without a vocabulary decision. ``_rebuild_lexicon_caches`` runs
    # for the same hygiene reason the risk mutant gives: no figure below may be a warm cache.
    from construction_pm.intelligence.language import lexicon

    assert all(f"expense.{verb}" in lexicon.TOOL_HINTS for verb in ("create", "update", "delete"))
    published = _expense_write_winners(live_tools, expense_write_tools)
    assert len(published) == 30, published
    assert all(winner.startswith("MISSING_PARAMETERS|expense.") for winner in published.values()), published

    monkeypatch.setattr(
        lexicon,
        "TOOL_HINTS",
        {name: row for name, row in lexicon.TOOL_HINTS.items() if not name.startswith("expense.")},
    )
    _rebuild_lexicon_caches(monkeypatch)
    without_hints = _expense_write_winners(live_tools, expense_write_tools)
    monkeypatch.undo()
    _rebuild_lexicon_caches(monkeypatch)
    assert without_hints == published
    assert _expense_write_winners(live_tools, expense_write_tools) == published


# ---------------------------------------------------------------------------
# The risk register's two writes. ``live_tools`` is the shipped 22-id registry, which carries no risk
# id at all: the family is composed by one call, ``build_risk_tools``, and both of its reads were
# mounted by an earlier slice that never reached this file. So the four ids are built here over a
# live ``SQLiteRiskStore`` and merged over that fixture -- the shape the document, audit, knowledge
# and progress sections already use -- and every figure below is printed over the merged registry.
# ---------------------------------------------------------------------------

RISK_CREATE_SENTENCES: dict[str, str] = {
    "fa": "ریسک جدید RK-LOFT را ثبت کن",
    "en": "add a new risk RK-LOFT to the register",
    "ar": "أضف خطراً جديداً إلى السجل",
    "tr": "yeni bir risk ekle",
    "fr": "ajoute un risque au registre",
    "de": "neues Risiko im Register anlegen",
    "es": "registra un nuevo riesgo",
    "ru": "добавь новый риск в реестر",
    "zh": "添加一个新风险",
    "hi": "एक नया जोखिम जोड़ें",
}

# (what the engine answers, what a clarification names). Printed 2026-12-22 over the merged registry:
# five languages reach the write, four answer the analyze read, Arabic asks. Amended 2026-12-23 by the
# tie-break unit and reprinted over this tree's merged registry (22 live ids + 5 risk = 27): six
# reach the write, three answer the analyze read, Arabic still asks. English moved out of the read
# column because its sentence names the id only the write wants.
RISK_CREATE_OUTCOMES: dict[str, tuple[str, str | None]] = {
    "fa": ("MISSING_PARAMETERS", "risk.create"),
    "en": ("MISSING_PARAMETERS", "risk.create"),
    "de": ("MISSING_PARAMETERS", "risk.create"),
    "es": ("MISSING_PARAMETERS", "risk.create"),
    "ru": ("MISSING_PARAMETERS", "risk.create"),
    "zh": ("MISSING_PARAMETERS", "risk.create"),
    "ar": ("AMBIGUOUS", None),
    "tr": ("risk.identify", None),
    "fr": ("risk.identify", None),
    "hi": ("risk.identify", None),
}

RISK_UPDATE_SENTENCES: dict[str, str] = {
    "fa": "ریسک RK-CRANE را ببند",
    "en": "update risk RK-CRANE impact to 4",
    "ar": "أغلق الخطر RK-CRANE",
    "tr": "RK-CRANE riskini kapat",
    "fr": "clôture le risque RK-CRANE",
    "de": "Risiko RK-CRANE schließen",
    "es": "cierra el riesgo RK-CRANE",
    "ru": "закрой риск RK-CRANE",
    "zh": "关闭风险 RK-CRANE",
    "hi": "जोखिम RK-CRANE को बंद करें",
}

# (code, sentence, status, code-or-command, the options it is offered, in that language or not).
# Since the close-cue mount (cycle 6, 2026-12-30) every update phrase but Arabic reaches the write's
# own ``MISSING_PARAMETERS`` question: the six that state the verb alone lead ``risk.update`` past the
# reads, French and Hindi tie it with ``risk.identify`` and the supplied-slot rule points the question
# at the write, and English got there first -- the named-field claim (cycle 4) lands its «4» on the
# ``impact`` it names, leaving ``expected_revision`` the one gap the sentence never filled. Options
# stay empty throughout: the write asks for the slot nobody stated instead of offering commands.
RISK_UPDATE_OUTCOMES: list[tuple[str, str, str, str, tuple[str, ...]]] = [
    ("en", "update risk RK-CRANE impact to 4", "clarification", "MISSING_PARAMETERS", ()),
    ("fa", RISK_UPDATE_SENTENCES["fa"], "clarification", "MISSING_PARAMETERS", ()),
    ("tr", RISK_UPDATE_SENTENCES["tr"], "clarification", "MISSING_PARAMETERS", ()),
    ("de", RISK_UPDATE_SENTENCES["de"], "clarification", "MISSING_PARAMETERS", ()),
    ("es", RISK_UPDATE_SENTENCES["es"], "clarification", "MISSING_PARAMETERS", ()),
    ("ru", RISK_UPDATE_SENTENCES["ru"], "clarification", "MISSING_PARAMETERS", ()),
    ("zh", RISK_UPDATE_SENTENCES["zh"], "clarification", "MISSING_PARAMETERS", ()),
    ("fr", RISK_UPDATE_SENTENCES["fr"], "clarification", "MISSING_PARAMETERS", ()),
    ("hi", RISK_UPDATE_SENTENCES["hi"], "clarification", "MISSING_PARAMETERS", ()),
    # The Arabic phrase is not read as Arabic: the request comes back tagged ``fa`` and nothing in it
    # matched any registered command before this cycle, and it still does not -- Arabic is the one
    # language the release left out. Mounting «أغلق» on the update row was measured (cycle 6) to turn
    # this honest NO_MATCH into a four-way ambiguity among the writes that never settles on
    # ``risk.update``, so the cue stays off the table and ``ar`` keeps a single routing assertion.
    ("ar", RISK_UPDATE_SENTENCES["ar"], "clarification", "NO_MATCH", ()),
]

# Neighbours: what each sentence answered before the writes were mounted, and after.
RISK_NEIGHBOURS: list[tuple[str, str, str, str | None]] = [
    ("en", "show the project expenses", "cost.read", None),
    ("en", "create an activity called concrete pour", "MISSING_PARAMETERS", "activity.create"),
    ("en", "what risks could delay the project?", "MISSING_PARAMETERS", "activity.update"),
]


@pytest.fixture(scope="module")
def risk_tools() -> dict:
    """The four real risk tools, composed by the one call every surface uses."""

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_risk_tools import (
        build_risk_dependencies,
        build_risk_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    from construction_pm.risk_persistence import SQLiteRiskStore

    connection = sqlite3.connect(":memory:")
    store = SQLiteRiskStore(connection)
    store.initialize()
    tools = build_risk_tools(
        dependencies=build_risk_dependencies(
            risk_store=store,
            transaction_manager=SQLiteTransactionManager(connection),
            authorization_policy=default_project_policy(),
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


def _risk_winners(risk_tools: dict, live_tools: dict) -> dict[str, str]:
    """What each family sentence reaches: a command name, or the clarification code."""

    registry = {**live_tools, **risk_tools}
    winners: dict[str, str] = {}
    for family, table in (("create", RISK_CREATE_SENTENCES), ("update", RISK_UPDATE_SENTENCES)):
        for code, sentence in table.items():
            resolution = resolve_request(
                sentence, tools=registry, language=code, today="2026-12-22"
            )
            winners[f"{family}/{code}"] = (
                resolution.command.command_name
                if resolution.command is not None
                else resolution.code
            )
    return winners


def test_the_family_is_invisible_until_the_one_call_composes_it(
    live_tools: dict, risk_tools: dict
) -> None:
    assert [name for name in live_tools if name.startswith("risk.")] == [], sorted(live_tools)
    assert sorted(risk_tools) == [
        "risk.create",
        "risk.delete",
        "risk.identify",
        "risk.register_read",
        "risk.update",
    ], sorted(risk_tools)
    assert len({**live_tools, **risk_tools}) == len(live_tools) + 5


def test_the_writes_carry_their_verbs_from_the_registry_action(
    risk_tools: dict,
) -> None:
    # Measured, and it is the reason no vocabulary row was added for this slice: ``tool_signature``
    # appends ``_VERB_OF_REGISTRY_ACTION[action]`` to every signature (lexicon.py:1006), and the risk
    # tools' own registry actions are ``create``, ``update`` and ``delete``. The ``risk`` concept
    # arrives twice over as well -- through ``SEGMENT_CONCEPTS`` on the id segment (:1001) and through
    # the subject bonus, which ``_subject_concepts`` derives from the tool NAME (resolver.py:259-265),
    # not from ``TOOL_HINTS`` or ``TOOL_SUBJECTS`` at all.
    #
    # The delete member is the one worth reading this rule against. ``update`` shares its verb with a
    # dozen other tools, so a missing row would hide; ``delete`` enters the engine through
    # ``_VERB_OF_REGISTRY_ACTION`` alone (:1006), which is the same door ``approve`` and ``reject``
    # will use for the decision family. If that mapping stops carrying ``delete``, this leg goes red
    # before any sentence table needs a new expectation.
    from construction_pm.intelligence.language import tool_signature

    create = tool_signature(risk_tools["risk.create"])
    update = tool_signature(risk_tools["risk.update"])
    delete = tool_signature(risk_tools["risk.delete"])
    assert create.action == "create" and "create" in create.verbs, create
    assert update.action == "update" and "update" in update.verbs, update
    assert delete.action == "delete" and "delete" in delete.verbs, delete
    assert "risk" in delete.concepts, delete.concepts
    assert "risk" in create.concepts and "risk" in update.concepts, (create.concepts, update.concepts)
    for name in ("risk.create", "risk.update", "risk.delete"):
        assert risk_tools[name].requires_human_approval is True, name
    # The asymmetry that decides four of the ten create sentences: a write demands its whole row and
    # a read demands nothing, so a tie is broken toward the read by the runnable rule.
    assert risk_tools["risk.create"].input_schema["required"] == [
        "risk_id", "title", "category", "probability", "impact", "response_strategy", "owner",
        "date_identified",
    ], risk_tools["risk.create"].input_schema["required"]
    assert risk_tools["risk.update"].input_schema["required"] == [
        "risk_id", "expected_revision"
    ], risk_tools["risk.update"].input_schema["required"]
    # Same two demands as the update, and that is the whole reason a delete can be a command: the
    # sentence that names the row also names the revision it thinks the row is at.
    assert risk_tools["risk.delete"].input_schema["required"] == [
        "risk_id", "expected_revision"
    ], risk_tools["risk.delete"].input_schema["required"]
    assert risk_tools["risk.identify"].input_schema.get("required") is None
    assert risk_tools["risk.register_read"].input_schema.get("required") is None


def test_a_hint_row_for_the_writes_would_change_nothing(
    live_tools: dict, risk_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The mutant this file owes its own rule. A ``TOOL_HINTS`` row for each write was drafted for this
    # slice and removed, because over all twenty family sentences it changed no score outcome: the
    # verbs and the concept are already derived, as the test above measures. Running the mutant here
    # is what turns "we think the row is redundant" into a claim a later reader can re-run -- and it
    # is deliberately the *inverse* of ``test_all_three_annotations_carry_the_expense_routing``, which
    # exists because that slice's rows are not redundant.
    #
    # ``TOOL_HINTS`` needs no double patch: the resolver's import block (resolver.py:35-43) binds
    # ``TOOL_SUBJECTS`` but not the hints, so ``tool_signature`` is the only reader and the lexicon
    # attribute is the live binding. ``_rebuild_lexicon_caches`` is still called for the sixth table,
    # ``resolver._SUBJECT_CACHE``, so no figure below can be a warm cache rather than a measurement.
    from construction_pm.intelligence.language import lexicon

    published = _risk_winners(risk_tools, live_tools)
    assert set(published) == {
        f"{family}/{code}" for family, table in (
            ("create", RISK_CREATE_SENTENCES), ("update", RISK_UPDATE_SENTENCES)) for code in table
    }, published

    monkeypatch.setattr(
        lexicon,
        "TOOL_HINTS",
        {
            **lexicon.TOOL_HINTS,
            "risk.create": ("create", ("risk",)),
            "risk.update": ("update", ("risk",)),
            "risk.delete": ("delete", ("risk",)),
        },
    )
    _rebuild_lexicon_caches(monkeypatch)
    # 56 = the table's 50 original rows, the three expense-write rows mounted 2026-12-30, and the
    # three risk rows this mutant adds. The invariant is the delta and the identical grid, not
    # either number alone.
    assert len(lexicon.TOOL_HINTS) == 56, len(lexicon.TOOL_HINTS)
    assert _risk_winners(risk_tools, live_tools) == published
    monkeypatch.undo()
    assert len(lexicon.TOOL_HINTS) == 53, len(lexicon.TOOL_HINTS)
    assert _risk_winners(risk_tools, live_tools) == published


@pytest.mark.parametrize("code", sorted(RISK_CREATE_SENTENCES))
def test_the_create_write_is_the_command_the_register_asks_for(
    code: str, live_tools: dict, risk_tools: dict
) -> None:
    wanted, named = RISK_CREATE_OUTCOMES[code]
    registry = {**live_tools, **risk_tools}
    resolution = resolve_request(
        RISK_CREATE_SENTENCES[code], tools=registry, language=code, today="2026-12-22"
    )
    winner = (
        resolution.command.command_name if resolution.command is not None else resolution.code
    )
    assert winner == wanted, (code, winner, resolution.reply, resolution.options)
    if named is None:
        return
    # Six languages get the write far enough to be asked for its fields, in their own language, and
    # the fields named are the register's own required list -- not a paraphrase of it.
    assert resolution.status == "clarification", (code, resolution.status)
    assert named in resolution.reply, (code, resolution.reply)
    assert resolution.missing is not None
    stated = set(resolution.missing)
    assert stated <= set(risk_tools["risk.create"].input_schema["required"]), (code, stated)
    if code in ("en", "fa"):
        # «RK-LOFT» is in the sentence, so the id is not asked for. Everything else is.
        assert "risk_id" not in stated, (code, stated)
        assert stated == {"category", "date_identified", "impact", "owner", "probability",
                          "response_strategy", "title"}, (code, stated)
    else:
        assert stated == set(risk_tools["risk.create"].input_schema["required"]), (code, stated)


@pytest.mark.parametrize("code", ["tr", "fr", "hi"])
def test_a_create_sentence_that_names_no_id_still_answers_the_analyze_read(
    code: str, live_tools: dict, risk_tools: dict
) -> None:
    # The half of the gap the slot rule cannot reach, kept as a witness. ``risk`` is itself an
    # ``analyze`` cue in ``ACTION_TERMS``, so ``risk.identify`` scores the same 27 as ``risk.create``
    # on these three sentences. They name no row, so the write is not filled a single slot and the
    # supplied-slot rule stays silent (best_supplied is zero), and the runnability rule then hands
    # the tie to the read, which requires nothing: ``runnable`` holds exactly it
    # (resolver.py:915-925). The remedy is not another slot count -- there is nothing supplied to
    # count -- it is the ``risk``-as-``analyze`` cue itself, and that belongs to a vocabulary slice.
    # English left this set on 2026-12-23; it is pinned by
    # ``test_the_id_the_sentence_names_is_the_command_it_is_asked_about``.
    registry = {**live_tools, **risk_tools}
    resolution = resolve_request(
        RISK_CREATE_SENTENCES[code], tools=registry, language=code, today="2026-12-22"
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == "risk.identify", resolution.command
    assert resolution.command.payload["domains"] == ("schedule", "cost", "resource", "quality")
    assert not [option for option in (resolution.options or ()) if "risk.create" in option]


def test_the_id_the_sentence_names_is_the_command_it_is_asked_about(
    live_tools: dict, risk_tools: dict
) -> None:
    # The repaired half of gap 13, on the sentence the gap was filed for. ``risk.create`` and
    # ``risk.identify`` tie at 27 on "add a new risk RK-LOFT to the register"; the write holds the
    # one required slot the sentence fills (``risk_id``) and the read holds none, so the tie is no
    # longer settled by which candidate can run -- the engine asks about the command the request
    # supplied a value for. Asking, not running: the turn is a clarification and ``command`` is
    # ``None``, so the write is still not executed on a tie the intent scores could not separate.
    registry = {**live_tools, **risk_tools}
    resolution = resolve_request(
        RISK_CREATE_SENTENCES["en"], tools=registry, language="en", today="2026-12-22"
    )
    assert resolution.status == "clarification", (resolution.code, resolution.reply)
    assert resolution.code == "MISSING_PARAMETERS", resolution.code
    assert resolution.command is None, resolution.command
    assert "risk.create" in resolution.reply, resolution.reply
    asked = set(risk_tools["risk.create"].input_schema["required"])
    assert set(resolution.missing) == asked - {"risk_id"}, resolution.missing
    assert resolution.options == (), resolution.options


def test_it_is_the_slot_rule_that_moves_english_and_not_the_wording(
    live_tools: dict, risk_tools: dict
) -> None:
    # The mutant for the line above, run rather than asserted about. Over the same sentence and the
    # same registry, the rule this unit replaced -- one runnable leader decides the tie -- still names
    # ``risk.identify`` as the only candidate it can run. So what moved English was the tie-break, not
    # a re-worded probe, and the two rules genuinely disagree on this sentence.
    from construction_pm.intelligence.language.resolver import (
        AMBIGUITY_MARGIN,
        _candidates,
        _payload_for,
        _understood_request,
    )

    registry = {**live_tools, **risk_tools}
    sentence = RISK_CREATE_SENTENCES["en"]
    request = _understood_request(sentence, language="en", today="2026-12-22")
    ranked = _candidates(request, registry, allow_mutations=True)
    top = ranked[0][0]
    leaders = [item for item in ranked if top - item[0] < AMBIGUITY_MARGIN]
    assert len(leaders) > 1, "no tie, and the rule below has nothing to decide"
    assert sorted(name for _score, name, _defn, _basis in leaders) == [
        "risk.create",
        "risk.identify",
    ], leaders
    runnable = [
        name
        for _score, name, defn, _basis in leaders
        if not _payload_for(request, defn, session_project=None)[1]
    ]
    assert runnable == ["risk.identify"], runnable
    filled = {
        name: len((getattr(defn, "input_schema", {}) or {}).get("required") or ())
        - len(_payload_for(request, defn, session_project=None)[1])
        for _score, name, defn, _basis in leaders
    }
    assert filled == {"risk.create": 1, "risk.identify": 0}, filled


def test_a_tie_the_slots_cannot_settle_is_never_answered_with_a_mutation(
    live_tools: dict, risk_tools: dict
) -> None:
    # Two shapes of the same sentence, both measured 2026-12-30: "update risk RK-CRANE impact to
    # 4 revision 2" fills both slots with the numbers where the sentence put them, and "set risk
    # RK-CRANE probability to 3, expected revision 2" fills its pair. Both writes are complete,
    # and all their ``validate_payload`` can see is that a patch exists, so both tie with
    # ``risk.identify`` inside ``AMBIGUITY_MARGIN`` as runnable candidates. A rule that let
    # supplied slots pick among runnable candidates would issue the mutation. The rule does not:
    # it only ever re-points the *question*, so each sentence is still an ``AMBIGUOUS`` ask, and
    # the option order is the score order, which is why the two lines differ. The single-number
    # sentence left this loop the day the named-field claim landed — it now fills ``impact`` and
    # keeps a gap, which is a ``MISSING_PARAMETERS`` ask, not a tie (see
    # test_the_english_field_sentence_reaches_the_writes_own_question) — but the extraction that
    # moved it is pinned directly here, because a tie-break rule should not be the only witness
    # of which field a number landed on.
    from construction_pm.intelligence.language.resolver import _payload_for, _understood_request

    registry = {**live_tools, **risk_tools}
    request = _understood_request(
        "update risk RK-CRANE impact to 4", language="en", today="2026-12-22"
    )
    payload, missing = _payload_for(request, registry["risk.update"], session_project=None)
    assert payload == {"risk_id": "RK-CRANE", "impact": 4}, payload
    assert missing == ("expected_revision",), missing
    filled = _understood_request(
        "update risk RK-CRANE impact to 4 revision 2", language="en", today="2026-12-22"
    )
    payload2, missing2 = _payload_for(filled, registry["risk.update"], session_project=None)
    assert payload2 == {"risk_id": "RK-CRANE", "impact": 4, "expected_revision": 2}, payload2
    assert missing2 == (), missing2
    for sentence, options in (
        ("update risk RK-CRANE impact to 4 revision 2", ("/risk.update", "/risk.identify")),
        ("set risk RK-CRANE probability to 3, expected revision 2",
         ("/risk.identify", "/risk.update")),
    ):
        resolution = resolve_request(sentence, tools=registry, language="en", today="2026-12-22")
        assert resolution.status == "clarification", (sentence, resolution.reply)
        assert resolution.code == "AMBIGUOUS", (sentence, resolution.code, resolution.reply)
        assert resolution.command is None, (sentence, resolution.command)
        assert tuple(resolution.options) == options, (sentence, resolution.options)
    # The unique-maximum half of the same limit: three updates tie at 20 on
    # "change the response owner of RK-CRANE" and each of them fills exactly one slot with the same
    # token, so the maximum is shared and the rule says nothing.
    owner = resolve_request(
        "change the response owner of RK-CRANE", tools=registry, language="en", today="2026-12-22"
    )
    assert owner.code == "AMBIGUOUS", owner.code
    assert tuple(owner.options) == ("/activity.update", "/relationship.update", "/risk.update"), (
        owner.options
    )


@pytest.mark.parametrize(
    ("code", "sentence", "status", "winner", "options"),
    RISK_UPDATE_OUTCOMES,
    ids=lambda value: str(value)[:34],
)
def test_the_update_family_reaches_the_write_own_question(
    code: str, sentence: str, status: str, winner: str, options: tuple[str, ...],
    live_tools: dict, risk_tools: dict,
) -> None:
    registry = {**live_tools, **risk_tools}
    resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
    assert resolution.status == status, (code, resolution.status, resolution.reply)
    got = (
        resolution.command.command_name if resolution.command is not None else resolution.code
    )
    assert got == winner, (code, got, resolution.options, resolution.reply)
    assert tuple(resolution.options or ()) == options, (code, resolution.options)


def test_the_word_close_now_opens_the_update_write(live_tools: dict, risk_tools: dict) -> None:
    # The gap this file used to pin. Nine of the ten update phrases said "close" and no lexicon row
    # mapped *close* to ``update``, so the write was unreachable; cycle 6 (2026-12-30) mounted the
    # typed cue on the update row for nine languages and each now reaches ``risk.update``'s own
    # ``MISSING_PARAMETERS`` question. The write asks for ``expected_revision`` and offers no options,
    # so ``/risk.update`` is still absent from ``options`` even as the sentence lands on it. The count
    # is stated so a later vocabulary move has to answer for it, and Arabic is the one language left
    # out -- mounting «أغلق» turns its NO_MATCH into an unsettled write ambiguity (see the table).
    registry = {**live_tools, **risk_tools}
    answered = {}
    for code, sentence in RISK_UPDATE_SENTENCES.items():
        if code == "en":
            continue
        resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
        answered[code] = (
            resolution.command.command_name if resolution.command is not None else resolution.code
        )
        assert "/risk.update" not in (resolution.options or ()), (code, resolution.options)
    assert answered == {
        "fa": "MISSING_PARAMETERS", "ar": "NO_MATCH", "tr": "MISSING_PARAMETERS",
        "fr": "MISSING_PARAMETERS", "de": "MISSING_PARAMETERS", "es": "MISSING_PARAMETERS",
        "ru": "MISSING_PARAMETERS", "zh": "MISSING_PARAMETERS", "hi": "MISSING_PARAMETERS",
    }, answered
    # English is the flip the release turns on the family's own fieldless wording: the plain phrase,
    # which used to resolve to ``risk.identify``, now reaches the write's question too.
    plain = resolve_request(
        "close risk RK-CRANE", tools=registry, language="en", today="2026-12-22"
    )
    assert plain.command is None and plain.code == "MISSING_PARAMETERS", plain.reply
    assert tuple(plain.missing or ()) == ("expected_revision",), plain.missing
    assert tuple(plain.options or ()) == (), plain.options


def test_the_written_cue_is_what_moves_the_persian_leg(
    live_tools: dict, risk_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The released legs are cue-dependent, not a wording accident. Strip the single fa imperative from
    # ``ACTION_TERMS["update"]`` and «ریسک ... را ببند» falls back to the read tie it pinned before
    # cycle 6. The verb vocabulary is rebuilt by hand because ``_rebuild_lexicon_caches`` refreshes the
    # concept tables only -- ``_ACTION_VOCABULARY`` and its two derived views are built from
    # ``ACTION_TERMS`` at import (lexicon.py:686-703) and no cache clear touches them.
    from construction_pm.intelligence.language import lexicon
    from construction_pm.intelligence.language import resolver

    registry = {**live_tools, **risk_tools}
    sentence = RISK_UPDATE_SENTENCES["fa"]
    reached = resolve_request(sentence, tools=registry, language="fa", today="2026-12-22")
    assert reached.code == "MISSING_PARAMETERS", (reached.code, reached.reply)

    fa_without_close = tuple(t for t in lexicon.ACTION_TERMS["update"]["fa"] if t != "ببند")
    patched = {
        **lexicon.ACTION_TERMS,
        "update": {**lexicon.ACTION_TERMS["update"], "fa": fa_without_close},
    }
    monkeypatch.setattr(lexicon, "ACTION_TERMS", patched, raising=False)
    monkeypatch.setattr(
        lexicon,
        "_ACTION_VOCABULARY",
        {
            action: {
                language: frozenset(t for t in lexicon._folded_terms(terms) if " " not in t)
                for language, terms in by_language.items()
            }
            for action, by_language in patched.items()
        },
        raising=False,
    )
    monkeypatch.setattr(
        lexicon,
        "_ALL_ACTION_TERMS",
        frozenset(
            t
            for by_language in lexicon._ACTION_VOCABULARY.values()
            for terms in by_language.values()
            for t in terms
        ),
        raising=False,
    )
    monkeypatch.setattr(
        lexicon,
        "_FUZZY_ALPHABET",
        tuple(sorted({*lexicon._TERM_ENTRIES, *lexicon._TERM_PARTS, *lexicon._ALL_ACTION_TERMS})),
        raising=False,
    )
    monkeypatch.setattr(resolver, "_SUBJECT_CACHE", {}, raising=False)
    _rebuild_lexicon_caches(monkeypatch)

    regressed = resolve_request(sentence, tools=registry, language="fa", today="2026-12-22")
    assert regressed.code == "AMBIGUOUS", (regressed.code, regressed.reply)
    assert tuple(regressed.options) == ("/risk.identify", "/risk.register_read"), regressed.options


def test_a_caller_that_refuses_mutations_is_never_offered_the_write(
    live_tools: dict, risk_tools: dict
) -> None:
    # ``allow_mutations`` is the engine's own gate over ``requires_human_approval``: the filter sits in
    # ``_candidates`` and drops the two write ids outright, before any tie-break runs, so the
    # supplied-slot rule has nothing to name either. Measured consequence -- the five languages
    # whose only candidate was the write now answer NO_MATCH instead of inventing a read, and the four
    # that were already tied with ``risk.identify`` keep answering it.
    registry = {**live_tools, **risk_tools}
    for code, sentence in RISK_CREATE_SENTENCES.items():
        resolution = resolve_request(
            sentence, tools=registry, language=code, today="2026-12-22", allow_mutations=False
        )
        named = {
            resolution.command.command_name if resolution.command is not None else resolution.code
        } | set(resolution.options or ())
        assert not {"risk.create", "risk.update"} & {n.lstrip("/") for n in named}, (
            code, resolution.reply, resolution.options
        )
        assert "risk.create" not in resolution.reply, (code, resolution.reply)
    refused = resolve_request(
        RISK_CREATE_SENTENCES["fa"], tools=registry, language="fa", today="2026-12-22",
        allow_mutations=False,
    )
    assert refused.code == "NO_MATCH", (refused.code, refused.reply)
    kept = resolve_request(
        RISK_CREATE_SENTENCES["en"], tools=registry, language="en", today="2026-12-22",
        allow_mutations=False,
    )
    assert kept.command.command_name == "risk.identify", kept.reply


def test_the_english_field_sentence_reaches_the_writes_own_question(
    live_tools: dict, risk_tools: dict
) -> None:
    # Both halves of one measurement. English is the one language whose update sentence states a
    # field ("impact to 4"), and ``risk.update`` needs only ``risk_id`` and ``expected_revision``.
    # Since the named-field claim (2026-12-30) the stated number lands on ``impact``, which leaves
    # the write exactly one gap the sentence never filled, so the sentence reaches the write's own
    # ``MISSING_PARAMETERS`` question instead of the tie it pinned before. Refusing mutations
    # removes the question and the same sentence resolves to the read -- which proves the write,
    # not a wording accident, moved it. The supplied-slot rule reaches neither candidate now: the
    # write has a gap and the read is the only runnable one, so asking is the whole outcome.
    registry = {**live_tools, **risk_tools}
    sentence = "update risk RK-CRANE impact to 4"
    offered = resolve_request(sentence, tools=registry, language="en", today="2026-12-22")
    assert offered.status == "clarification", offered.reply
    assert offered.code == "MISSING_PARAMETERS", offered.code
    assert tuple(offered.options or ()) == (), offered.options
    assert tuple(offered.missing or ()) == ("expected_revision",), offered.missing
    assert "risk.update" in offered.reply, offered.reply
    without = resolve_request(
        sentence, tools=registry, language="en", today="2026-12-22", allow_mutations=False
    )
    assert without.status == "resolved", (without.code, without.reply)
    assert without.command.command_name == "risk.identify", without.command


@pytest.mark.parametrize(
    ("code", "sentence", "wanted", "named"), RISK_NEIGHBOURS, ids=lambda value: str(value)[:34]
)
def test_the_risk_writes_leave_other_questions_with_their_own_tools(
    code: str, sentence: str, wanted: str, named: str | None, live_tools: dict, risk_tools: dict
) -> None:
    registry = {**live_tools, **risk_tools}
    resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
    winner = (
        resolution.command.command_name if resolution.command is not None else resolution.code
    )
    assert winner == wanted, (code, sentence, winner, resolution.reply)
    # Every one of the three answers the 22-id registry gave as well, so the writes moved nothing
    # here; the third line is the sentence this family would like to own and does not.
    alone = resolve_request(sentence, tools=live_tools, language=code, today="2026-12-22")
    assert (
        alone.command.command_name if alone.command is not None else alone.code
    ) == wanted, (code, sentence, alone.reply)
    if named:
        assert named in resolution.reply, (sentence, resolution.reply)
    for idling in ("risk.create", "risk.update", "risk.delete"):
        assert f"/{idling}" not in (resolution.options or ()), (sentence, resolution.options)
        assert idling not in resolution.reply, (sentence, resolution.reply)


def test_the_two_read_sentences_the_writes_do_move(live_tools: dict, risk_tools: dict) -> None:
    # Honest accounting for the family's side effects, both printed live over this fixture.
    #
    # "change the response owner of RK-CRANE" was a three-way tie between the registry's own updates
    # before the slice and is a three-way tie with one of them now: ``/risk.update`` joins the list.
    # That is the write doing its job -- a field of the register named in words the register owns.
    #
    # "show the risk register" is the cost. Before the family it answered ``schedule.health_summary``,
    # which is wrong twice over; after it, three risk ids tie at 27 and the engine asks the user to
    # choose. Asking is better than a wrong command, and neither is the read: ``risk.register_read``
    # requires nothing, so the runnable rule cannot separate it from ``risk.identify``, and the
    # write's presence makes the question wider rather than answering it. The same tie-break the
    # create gap needs, and it is filed as one follow-up unit for both.
    registry = {**live_tools, **risk_tools}
    owner = resolve_request(
        "change the response owner of RK-CRANE", tools=registry, language="en", today="2026-12-22"
    )
    assert owner.code == "AMBIGUOUS", owner.code
    assert tuple(owner.options) == ("/activity.update", "/relationship.update", "/risk.update"), (
        owner.options
    )
    before = resolve_request(
        "change the response owner of RK-CRANE", tools=live_tools, language="en", today="2026-12-22"
    )
    assert tuple(before.options) == ("/activity.update", "/relationship.update"), before.options

    show = resolve_request(
        "show the risk register", tools=registry, language="en", today="2026-12-22"
    )
    assert show.code == "AMBIGUOUS", show.code
    assert tuple(show.options) == ("/risk.create", "/risk.identify", "/risk.register_read"), (
        show.options
    )
    earlier = resolve_request(
        "show the risk register", tools=live_tools, language="en", today="2026-12-22"
    )
    assert earlier.status == "resolved" and earlier.command.command_name == (
        "schedule.health_summary"
    ), earlier.reply


ISSUE_COMMENT_SENTENCES: dict[str, str] = {
    "fa": "روی مسئله ENG-12 کامنت بگذار که درست شد",
    "en": "comment on issue ENG-12 that it is fixed",
    "ar": "أضف تعليق على المشكلة ENG-12",
    "tr": "sorun ENG-12 için yorum ekle",
    "fr": "ajouter un commentaire au problème ENG-12",
    "de": "Kommentar zu Problem ENG-12 hinzufügen",
    "es": "agrega un comentario al problema ENG-12",
    "ru": "добавь комментарий к проблеме ENG-12",
    "zh": "给问题 ENG-12 添加评论说已修复",
    "hi": "समस्या ENG-12 पर टिप्पणी जोड़ें कि यह ठीक हो गई",
}

# (code, sentence, status, code-or-command, options). Since the comment mount (cycle 7, 2026-12-30) every
# one of the ten phrases reaches ``issue.comment``'s own ``MISSING_PARAMETERS`` question -- the write asks
# for ``comment`` and ``expected_revision`` and offers no options, so ``/issue.comment`` never appears in
# ``options`` even as the sentence lands on it. Unlike the close row, Arabic releases too: the ``comment``
# concept this write alone carries (its ``comment`` id segment; ``issue.update``/``issue.read``/
# ``issue.history`` fold to their own segments and ``lookup_term`` is exact), so it beats the
# ``create`` cue "add" also lends and the four-way write ambiguity that kept ``ar`` off the close table
# never forms here. Deleting the fa cue is the mutant the leg asserts against.
ISSUE_COMMENT_OUTCOMES: list[tuple[str, str, str, str, tuple[str, ...]]] = [
    (code, ISSUE_COMMENT_SENTENCES[code], "clarification", "MISSING_PARAMETERS", ())
    for code in ("en", "fa", "ar", "tr", "fr", "de", "es", "ru", "zh", "hi")
]


@pytest.fixture(scope="module")
def issue_tools() -> dict:
    """The seven real issue tools, composed by the same call every issue surface uses."""

    import sqlite3

    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_issue_tools import (
        IssueApiHolder,
        build_issue_dependencies,
        build_issue_tools,
    )
    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager

    connection = sqlite3.connect(":memory:")
    tools = build_issue_tools(
        dependencies=build_issue_dependencies(
            issue_api=IssueApiHolder(),
            authorization_policy=default_project_policy(),
        ),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    try:
        yield {tool.tool_name: tool for tool in tools}
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("code", "sentence", "status", "winner", "options"),
    ISSUE_COMMENT_OUTCOMES,
    ids=lambda value: str(value)[:34],
)
def test_the_comment_family_reaches_the_write_own_question(
    code: str, sentence: str, status: str, winner: str, options: tuple[str, ...],
    live_tools: dict, issue_tools: dict,
) -> None:
    registry = {**live_tools, **issue_tools}
    resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
    assert resolution.status == status, (code, resolution.status, resolution.reply)
    got = (
        resolution.command.command_name if resolution.command is not None else resolution.code
    )
    assert got == winner, (code, got, resolution.options, resolution.reply)
    assert tuple(resolution.options or ()) == options, (code, resolution.options)
    # The single-winner proof: the write is asked for its own ``comment`` text slot.
    assert "comment" in (resolution.missing or ()), (code, resolution.missing)


def test_the_word_comment_now_opens_the_issue_write(live_tools: dict, issue_tools: dict) -> None:
    # The gap this cycle closed. Every phrase named "comment" in its own language and no lexicon row
    # mapped *comment* to ``update``, so the write was unreachable and each sentence fell into the
    # three-way issue read tie; cycle 7 (2026-12-30) mounted the cue on the update row for ten languages
    # and each now reaches ``issue.comment``'s own ``MISSING_PARAMETERS`` question. The write asks for
    # ``comment`` and ``expected_revision`` and offers no options, so ``/issue.comment`` stays out of
    # ``options`` even as the sentence lands on it. All ten answered -- Arabic included, because the
    # ``comment`` concept this write alone carries resolves the write ambiguity that kept ``ar`` off the
    # close table. The count is stated so a later vocabulary move has to answer for it.
    registry = {**live_tools, **issue_tools}
    reached: dict[str, str] = {}
    for code, sentence in ISSUE_COMMENT_SENTENCES.items():
        resolution = resolve_request(sentence, tools=registry, language=code, today="2026-12-22")
        reached[code] = (
            resolution.command.command_name if resolution.command is not None else resolution.code
        )
        assert "/issue.comment" not in (resolution.options or ()), (code, resolution.options)
        assert "comment" in (resolution.missing or ()), (code, resolution.missing)
    assert all(win == "MISSING_PARAMETERS" for win in reached.values()), reached
    assert len(reached) == 10, reached


def test_the_comment_cue_is_what_moves_the_persian_leg(
    live_tools: dict, issue_tools: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The released leg is cue-dependent, not a wording accident. Strip the fa ``کامنت`` imperative from
    # ``ACTION_TERMS["update"]`` and «روی مسئله ... کامنت بگذار» stops reaching ``issue.comment``: the
    # ``comment`` slot it had asked for vanishes and the sentence's one stray ``delete`` cue sends it to
    # ``issue.delete``, a write that needs no comment text. The verb vocabulary is rebuilt by hand because
    # ``_rebuild_lexicon_caches`` refreshes the concept tables only -- ``_ACTION_VOCABULARY`` and its two
    # derived views come from ``ACTION_TERMS`` at import (lexicon.py:686-703) and no cache clear touches
    # them.
    from construction_pm.intelligence.language import lexicon as lx
    from construction_pm.intelligence.language import resolver as rs

    registry = {**live_tools, **issue_tools}
    sentence = ISSUE_COMMENT_SENTENCES["fa"]
    reached = resolve_request(sentence, tools=registry, language="fa", today="2026-12-22")
    assert "comment" in (reached.missing or ()), (reached.code, reached.missing)

    fa_without_comment = tuple(t for t in lx.ACTION_TERMS["update"]["fa"] if t != "کامنت")
    patched = {
        **lx.ACTION_TERMS,
        "update": {**lx.ACTION_TERMS["update"], "fa": fa_without_comment},
    }
    monkeypatch.setattr(lx, "ACTION_TERMS", patched, raising=False)
    monkeypatch.setattr(
        lx,
        "_ACTION_VOCABULARY",
        {
            action: {
                language: frozenset(t for t in lx._folded_terms(terms) if " " not in t)
                for language, terms in by_language.items()
            }
            for action, by_language in patched.items()
        },
        raising=False,
    )
    monkeypatch.setattr(
        lx,
        "_ALL_ACTION_TERMS",
        frozenset(
            t
            for by_language in lx._ACTION_VOCABULARY.values()
            for terms in by_language.values()
            for t in terms
        ),
        raising=False,
    )
    monkeypatch.setattr(
        lx,
        "_FUZZY_ALPHABET",
        tuple(sorted({*lx._TERM_ENTRIES, *lx._TERM_PARTS, *lx._ALL_ACTION_TERMS})),
        raising=False,
    )
    monkeypatch.setattr(rs, "_SUBJECT_CACHE", {}, raising=False)
    _rebuild_lexicon_caches(monkeypatch)

    regressed = resolve_request(sentence, tools=registry, language="fa", today="2026-12-22")
    assert regressed.code == "MISSING_PARAMETERS", (regressed.code, regressed.reply)
    assert "comment" not in (regressed.missing or ()), regressed.missing
    assert tuple(regressed.missing or ()) == ("expected_revision",), regressed.missing


def test_the_job_reads_are_offered_long_before_they_are_speakable(live_tools: dict) -> None:
    # The pair is on the connection and the assistant can be told it exists. What it cannot do yet is
    # answer a plain question about a run, and this leg is the record of that rather than a passing
    # grade. Measured on 2026-12-27 against the live
    # registry: neither id has a ``TOOL_HINTS`` row or a ``TOOL_SUBJECTS`` row, so the only door a
    # sentence can use is the fallback -- ``tool_signature`` scanning the description and the id
    # segment (lexicon.py:976, :979). That is why the status read reaches a project sentence at all,
    # carrying ``project`` out of prose written for the audit and ``critical_path`` out of the
    # ``schedule`` segment, with nothing verb-like beyond the generic ``read`` and ``analyze``.
    #
    # No row was added for this slice on purpose. ``schedule_run`` is the concept a run answer needs,
    # and it is pinned to ``schedule.calculate`` by measurement above (:1999, :2036, :2376), including
    # the mutant legs that go red when the exclusivity moves. Hinting the two reads on it is a change
    # to that routing, with its own sentence tables to re-measure, so it is the next unit of this
    # line rather than a footnote in this one.
    from construction_pm.intelligence.language import resolve_request, tool_signature
    from construction_pm.intelligence.language.lexicon import TOOL_HINTS, TOOL_SUBJECTS

    for name in ("schedule.job_status", "schedule.job_result"):
        assert name not in TOOL_HINTS, name
        assert name not in TOOL_SUBJECTS, name

    status = tool_signature(live_tools["schedule.job_status"])
    result = tool_signature(live_tools["schedule.job_result"])
    assert status.action == "read" and result.action == "read", (status.action, result.action)
    assert set(status.concepts) == {"critical_path", "project"}, status.concepts
    assert set(result.concepts) == {"critical_path", "document"}, result.concepts
    assert "run" not in " ".join(status.verbs | result.verbs), (status.verbs, result.verbs)

    # A question about whether the work is still going ranks the read first and still refuses to
    # commit: fourteen candidates, the read at the head, ``AMBIGUITY_MARGIN`` too narrow to call it.
    running = resolve_request(
        "is the recalculation still running", tools=live_tools, language="en", today="2026-12-27"
    )
    assert running.status == "clarification", running.status
    assert running.code == "AMBIGUOUS", running.code
    assert running.options[0] == "/schedule.job_status", running.options
    assert len(running.options) == 14, running.options

    # A question phrased in job words with no project or schedule noun reaches no candidate at all,
    # and the honest fallback lists the whole catalog -- both reads included, which is the part that
    # works today.
    offered = resolve_request(
        "what happened to my job", tools=live_tools, language="en", today="2026-12-27"
    )
    assert offered.code == "CAPABILITIES", offered.code
    assert len(offered.options) == len(live_tools) == 24, (offered.options, len(live_tools))
    assert "/schedule.job_status" in offered.options, offered.options
    assert "/schedule.job_result" in offered.options, offered.options

    # Typing the id is not a door either: the two appointment tools win that scoring, so the read an
    # engineer named by name is not among the answers.
    bare = resolve_request(
        "schedule.job_status", tools=live_tools, language="en", today="2026-12-27"
    )
    assert bare.code == "AMBIGUOUS", bare.code
    assert set(bare.options) == {"/activity.calendar.assign", "/resource.assignment.create"}, (
        bare.options
    )

    # Same story in Turkish, which is where the family will actually be asked about. The ASCII
    # spelling is what the probe measured; the dotted-i input reaches the same fallback.
    turkish = resolve_request(
        "hesapleme isinin durumunu goster", tools=live_tools, language="tr", today="2026-12-27"
    )
    assert turkish.code == "AMBIGUOUS", turkish.code
    assert "/schedule.job_status" in turkish.options, turkish.options
    assert "/schedule.job_result" in turkish.options, turkish.options
    assert turkish.status == "clarification", turkish.status

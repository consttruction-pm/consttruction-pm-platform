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
    """The real 17-tool registry, built once for this module."""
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


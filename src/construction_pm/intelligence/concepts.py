"""CUBI-owned engineering terminology across the ten assistant languages.

One table serves both halves of the intelligence layer: the knowledge engine
publishes it as versioned ``term`` records, and the language engine indexes it to
recognise engineering vocabulary in user text. It is deliberately not a second
glossary beside ``knowledge.glossary`` — that module maps product UI vocabulary
to the official English source terms for documentation retrieval, while this
table carries the *domain concept* (definition, abbreviations, the canonical
calculator, and the catalogue records it relates to).

Languages: Persian, English, Arabic, Turkish, French, German, Spanish, Russian,
Chinese, Hindi. A concept lists the spellings its users actually type, including
the English loanword where that is the professional usage. No entry is a machine
translation of a sentence, so nothing here depends on a remote service.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Mapping, Sequence

from .contracts import (
    INTELLIGENCE_VERSION,
    IntelligenceError,
    canonical_digest,
    fold_term,
)

LANGUAGES: Final[tuple[str, ...]] = (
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

CONCEPTS_VERSION: Final[int] = INTELLIGENCE_VERSION


@dataclass(frozen=True)
class EngineeringConcept:
    concept_id: str
    domain: str
    canonical_en: str
    definition: str
    abbreviations: tuple[str, ...] = ()
    by_language: Mapping[str, tuple[str, ...]] = ()  # type: ignore[assignment]
    related_records: tuple[str, ...] = ()
    calculator: str | None = None

    def validate(self) -> None:
        if not self.concept_id.strip():
            raise IntelligenceError("INTELLIGENCE_CONCEPT_ID_REQUIRED")
        if not self.definition.strip():
            raise IntelligenceError("INTELLIGENCE_CONCEPT_DEFINITION_REQUIRED")
        missing = [language for language in LANGUAGES if not (self.by_language or {}).get(language)]
        if missing:
            raise IntelligenceError("INTELLIGENCE_CONCEPT_LANGUAGE_GAP")

    def as_dict(self) -> dict[str, object]:
        return {
            "concept_id": self.concept_id,
            "domain": self.domain,
            "canonical_en": self.canonical_en,
            "definition": self.definition,
            "abbreviations": list(self.abbreviations),
            "languages": dict(self.by_language or {}),
            "related_records": list(self.related_records),
            "calculator": self.calculator,
            "version": CONCEPTS_VERSION,
        }


def _concept(
    concept_id: str,
    domain: str,
    canonical_en: str,
    definition: str,
    fa: tuple[str, ...],
    ar: tuple[str, ...],
    tr: tuple[str, ...],
    fr: tuple[str, ...],
    de: tuple[str, ...],
    es: tuple[str, ...],
    ru: tuple[str, ...],
    zh: tuple[str, ...],
    hi: tuple[str, ...],
    *,
    en: tuple[str, ...] = (),
    abbreviations: tuple[str, ...] = (),
    related_records: tuple[str, ...] = (),
    calculator: str | None = None,
) -> EngineeringConcept:
    return EngineeringConcept(
        concept_id=concept_id,
        domain=domain,
        canonical_en=canonical_en,
        definition=definition,
        abbreviations=abbreviations,
        by_language={
            "en": tuple(en) or (canonical_en.lower(),),
            "fa": fa,
            "ar": ar,
            "tr": tr,
            "fr": fr,
            "de": de,
            "es": es,
            "ru": ru,
            "zh": zh,
            "hi": hi,
        },
        related_records=related_records,
        calculator=calculator,
    )


ENGINEERING_CONCEPTS: Final[tuple[EngineeringConcept, ...]] = (
    _concept(
        "project",
        "general",
        "project",
        "A bounded set of activities organised under one WBS root, calendars and data date.",
        ("پروژه", "پروژه‌ها"),
        ("مشروع", "مشروع"),
        ("proje",),
        ("projet",),
        ("projekt",),
        ("proyecto",),
        ("проект",),
        ("项目",),
        ("परियोजना",),
        en=("project", "projects"),
        related_records=("term/eps", "term/wbs"),
    ),
    _concept(
        "eps",
        "structure",
        "enterprise project structure",
        "The organisation-level tree that groups projects; CUBI stores it above the WBS.",
        ("ساختار سازمانی پروژه",),
        ("هيكل المشاريع المؤسسية",),
        ("kurumsal proje yapısı",),
        ("structure du portefeuille",),
        ("unternehmensprojektstruktur",),
        ("estructura organizativa",),
        ("корпоративная структура",),
        ("企业项目结构",),
        ("उद्यम परियोजना संरचना",),
        abbreviations=("EPS",),
        related_records=("term/project",),
    ),
    _concept(
        "wbs",
        "structure",
        "work breakdown structure",
        "The hierarchical decomposition of project scope into WBS elements; activities attach to them.",
        ("ساختار شکست کار", "WBS"),
        ("هيكل تجزئة العمل",),
        ("iş kırılım yapısı",),
        ("découpage du travail",),
        ("projektstrukturplan",),
        ("estructura de descomposición del trabajo",),
        ("иерархическая структура работ",),
        ("工作分解结构",),
        ("कार्य विघटन संरचना",),
        abbreviations=("WBS",),
        related_records=("term/activity", "fact/relationship_type"),
    ),
    _concept(
        "activity",
        "structure",
        "activity",
        "The scheduled unit of work with a duration, calendar, relationships and costs.",
        ("فعالیت", "فعالیت‌ها", "کار"),
        ("نشاط", "أنشطة"),
        ("aktivite", "faaliyet", "etkinlik"),
        ("activité",),
        ("vorgang", "aktivität"),
        ("actividad",),
        ("операция", "мероприятие"),
        ("活动", "作业"),
        ("गतिविधि", "कार्य"),
        en=("activity", "activities"),
        related_records=("fact/activity_type", "fact/activity_status", "term/wbs"),
    ),
    _concept(
        "milestone",
        "structure",
        "milestone",
        "A zero-duration event marking a decision point or a finished deliverable.",
        ("نقطهٔ عطف", "مایل‌ستون"),
        ("معلم", "نقطة عبور"),
        ("kilometre taşı",),
        ("jalon",),
        ("meilenstein",),
        ("hito",),
        ("веха",),
        ("里程碑",),
        ("मील का पत्थर",),
        related_records=("fact/activity_type",),
    ),
    _concept(
        "relationship",
        "schedule",
        "relationship",
        "A logic link between two activities with a type and a lag: FS, SS, FF or SF.",
        ("رابطه", "روابط", "لینک"),
        ("علاقة", "روابط"),
        ("ilişki", "bağ"),
        ("relation", "liaison"),
        ("abhängigkeit", "beziehung"),
        ("relación",),
        ("связь", "зависимость"),
        ("逻辑关系", "关系"),
        ("संबंध",),
        en=("relationship", "relationships", "link"),
        abbreviations=("FS", "SS", "FF", "SF"),
        related_records=("fact/relationship_type", "schedule-check/NEGATIVE_LAG", "term/predecessor", "term/successor"),
    ),
    _concept(
        "predecessor",
        "schedule",
        "predecessor",
        "The activity whose logic controls the start or finish of the activity that follows it.",
        ("تقدم", "فعالیت تقدم"),
        ("نشاط سابق",),
        ("önceki faaliyet",),
        ("activité prédécesseur",),
        ("vorgelagender vorgang",),
        ("actividad predecesora",),
        ("предшественник",),
        ("紧前活动",),
        ("पूर्ववर्ती गतिविधि",),
        related_records=("fact/relationship_type", "term/relationship"),
    ),
    _concept(
        "successor",
        "schedule",
        "successor",
        "The activity whose dates depend on the activity that precedes it.",
        ("جانشین", "فعالیت جانشین"),
        ("نشاط لاحق",),
        ("sonraki faaliyet",),
        ("activité successeur",),
        ("nachfolgender vorgang",),
        ("actividad sucesora",),
        ("преемник",),
        ("后续活动",),
        ("उत्तरवर्ती गतिविधि",),
    ),
    _concept(
        "lag",
        "schedule",
        "lag",
        "The offset applied to a relationship, expressed in the relationship's time unit.",
        ("تأخیر", "lag"),
        ("تأخير",),
        ("gecikme",),
        ("décalage",),
        ("abstand", "lag"),
        ("margen", "retraso"),
        ("запаздывание",),
        ("延迟",),
        ("विलंब", "लैग"),
        related_records=("schedule-check/NEGATIVE_LAG",),
    ),
    _concept(
        "schedule_delay",
        "schedule",
        "delay",
        "An activity finishing after the date it was planned for, asked as \"delay A-100 by "
        "two weeks\". A lag is the offset inside a relationship; a delay belongs to an activity.",
        # Nouns only. An inflected verb written here would enter the term index and
        # take the word away from the verb repair that routes a request to an action.
        # "Verzug" is the word a German progress report uses for a slipped activity.
        ("تأخیر", "تاخیر", "عقب", "دیروقت"),
        ("تأخير", "تأجيل", "إرجاء"),
        ("gecikme", "erteleme"),
        ("retard", "retardement"),
        ("verzögerung", "verschiebung", "verzug", "terminverzug"),
        ("retraso", "demora"),
        ("задержка", "перенос"),
        ("延期", "推迟", "延后"),
        ("देरी", "विलंब", "स्थगन"),
        en=("delay", "postpone"),
        related_records=("term/lag", "term/float_total", "term/progress"),
    ),
    _concept(
        "duration",
        "schedule",
        "duration",
        "The working time an activity consumes, in hours/days/weeks/months by calendar factors.",
        ("مدت", "مدت زمان"),
        ("المدة",),
        ("süre",),
        ("durée",),
        ("dauer",),
        ("duración",),
        ("длительность",),
        ("工期", "持续时间"),
        ("अवधि",),
        calculator="construction_pm.intelligence.units.convert_quantity",
    ),
    _concept(
        "float_total",
        "schedule",
        "total float",
        "How long an activity can slip without delaying the project finish; zero float marks the critical path.",
        ("شناور کل", "float کل"),
        ("العوّم الكلي",),
        ("toplam float",),
        ("marge totale",),
        ("gesamtspielraum",),
        ("holgura total",),
        ("общий резерв",),
        ("总浮动时间",),
        ("कुल शिथिलता",),
        abbreviations=("TF",),
        related_records=("schedule-check/NEGATIVE_FLOAT", "term/critical_path"),
        calculator="construction_pm.scheduling.forward_pass",
    ),
    _concept(
        "float_free",
        "schedule",
        "free float",
        "How long an activity can slip without delaying any successor.",
        ("شناور آزاد",),
        ("العوّم الحر",),
        ("serbest float",),
        ("marge libre",),
        ("freier spielraum",),
        ("holgura libre",),
        ("частный резерв",),
        ("自由浮动时间",),
        ("नि:शुल्क शिथिलता",),
        calculator="construction_pm.scheduling.forward_pass",
    ),
    _concept(
        "critical_path",
        "schedule",
        "critical path",
        "The driving chain of activities whose float is at or below the critical threshold.",
        ("مسیر بحرانی", "مسیربحرانی"),
        ("المسار الحرج",),
        ("kritik yol",),
        ("chemin critique",),
        ("kritischer pfad",),
        ("ruta crítica", "camino critico"),
        ("критический путь",),
        ("关键路径",),
        ("महत्वपूर्ण पथ",),
        abbreviations=("CPM",),
        related_records=("schedule-check/NEGATIVE_FLOAT", "term/float_total"),
        calculator="construction_pm.scheduling.forward_pass",
    ),
    _concept(
        "constraint",
        "schedule",
        "constraint",
        "A forced start or finish condition on an activity, such as start-no-earlier-than.",
        ("قید", "محدودیت"),
        ("قيد",),
        ("kısıt", "kısıtlama"),
        ("contrainte",),
        ("nebenbedingung", "zwang"),
        ("restricción",),
        ("ограничение",),
        ("约束",),
        ("बाधा",),
        related_records=("schedule-check/ACTIVITY_CONSTRAINT", "schedule-check/MANDATORY_CONSTRAINT"),
    ),
    _concept(
        "data_date",
        "schedule",
        "data date",
        "The as-of date that separates actuals from forecast in every calculation.",
        ("تاریخ داده", "دامنه"),
        ("تاريخ البيانات",),
        ("veri tarihi",),
        ("date des données",),
        ("datenstichtag",),
        ("fecha de datos",),
        ("дата данных",),
        ("数据日期",),
        ("डेटा तिथि",),
        related_records=("term/progress", "term/baseline"),
    ),
    _concept(
        "baseline",
        "schedule",
        "baseline",
        "An immutable snapshot of planned dates and costs used as the measurement reference.",
        ("خط مبنا", "مبنا"),
        ("الخط الأساسي",),
        ("baz çizgi", "referans"),
        ("référence de base",),
        ("referenz", "baseline"),
        ("línea base",),
        ("базовый план",),
        ("基准",),
        ("आधार रेखा",),
        related_records=("term/earned_value", "term/cost"),
    ),
    _concept(
        "calendar",
        "calendar",
        "calendar",
        "Working and non-working time rules that decide how durations consume real time.",
        ("تقویم",),
        ("تقويم",),
        ("takvim",),
        ("calendrier",),
        ("kalender",),
        ("calendario",),
        ("календарь",),
        ("日历",),
        ("कैलेंडर",),
        related_records=("fact/calendar_time_periods", "term/working_day"),
    ),
    _concept(
        "working_day",
        "calendar",
        "working day",
        "A day on which an activity is allowed to progress, with its hours-per-day factor.",
        ("روز کاری",),
        ("يوم عمل",),
        ("iş günü",),
        ("jour ouvré",),
        ("arbeitstag",),
        ("día laborable",),
        ("рабочий день",),
        ("工作日",),
        ("कार्य दिवस",),
        calculator="construction_pm.scheduling.calendar_periods.CalendarTimePeriodFactors",
    ),
    _concept(
        "resource",
        "resource",
        "resource",
        "Labour, plant or material that is assigned to activities and consumed over time.",
        ("منبع", "منابع", "نیرو"),
        ("مورد", "موارد"),
        ("kaynak",),
        ("ressource",),
        ("ressource",),
        ("recurso",),
        ("ресурс",),
        ("资源",),
        ("संसाधन",),
        en=("resource", "resources"),
        related_records=("term/assignment", "term/leveling"),
    ),
    _concept(
        "role",
        "resource",
        "role",
        "A capacity definition that resources are hired against and assigned by.",
        ("نقش",),
        ("دور",),
        ("rol",),
        ("rôle", "role"),
        ("rolle",),
        ("rol",),
        ("роль",),
        ("角色",),
        ("भूमिका",),
    ),
    _concept(
        "assignment",
        "resource",
        "assignment",
        "The link that puts a resource or role on an activity with units and a time spread.",
        ("تخصیص",),
        ("إسناد",),
        ("atama", "görevlendirme"),
        ("affectation",),
        ("zuordnung",),
        ("asignación",),
        ("назначение",),
        ("资源分配",),
        ("आवंटन",),
        related_records=("term/resource", "term/resource_units"),
    ),
    _concept(
        "resource_units",
        "resource",
        "resource units",
        "How much of a resource an activity consumes per time period; availability is the same idea for capacity.",
        ("ضریب در دسترس", "میزان تخصیص"),
        ("عدد الوحدات",),
        ("birim",),
        ("nombre d'unités",),
        ("einheiten",),
        ("unidades",),
        ("количество единиц",),
        ("单位",),
        ("इकाइयाँ",),
    ),
    _concept(
        "leveling",
        "resource",
        "resource leveling",
        "Resolving over-allocation by moving work within float, using the shared leveling engine.",
        ("سطح‌بندی منابع", "تنظیم منابع"),
        ("تسوية الموارد",),
        ("kaynak dengelleme",),
        ("nivellement des ressources",),
        ("ressourcenausgleich",),
        ("nivelación de recursos",),
        ("выравнивание ресурсов",),
        ("资源平衡",),
        ("संसाधन संतुलन",),
        calculator="construction_pm.scheduling.resource_leveling",
    ),
    _concept(
        "resource_availability",
        "resource",
        "resource availability",
        "Whether a resource has unconsumed capacity in a period, asked as \"is this resource "
        "free?\" or \"which resources are overallocated?\" — the overallocation spelling belongs "
        "to this concept because the availability read is the only registered tool that "
        "computes it.",
        ("آزاد", "خالی", "در دسترس"),
        ("متاح", "فارغ"),
        ("müsait", "boş", "uygun"),
        ("disponible", "libre"),
        ("verfügbar", "frei"),
        ("disponible", "libre"),
        ("доступен", "свободен"),
        ("可用", "空闲"),
        ("उपलब्ध", "खाली"),
        en=("free", "available", "availability", "overallocated", "overallocation"),
        related_records=("term/resource", "term/resource_units", "term/leveling"),
    ),
    _concept(
        "cost",
        "cost",
        "cost",
        "Planned, actual and remaining money on activities, resources and expenses.",
        ("هزینه", "هزینه‌ها"),
        ("تكلفة",),
        ("maliyet",),
        ("coût", "cout"),
        ("kosten",),
        ("costo",),
        ("стоимость",),
        ("成本",),
        ("लागत",),
        en=("cost", "costs"),
        related_records=("term/earned_value", "term/cpi", "term/spi"),
    ),
    # The Expenses surface, kept apart from the shared ``cost`` concept above.
    #
    # Help G57529-01 page 32 names the surface and its triple ("Each expense has a budgeted or
    # planned cost, actual cost, and estimated remaining cost"), and it is the same page that says an
    # expense is not a resource ("P6 Professional does not include expenses when leveling resources"),
    # which is why this concept is a sibling of ``cost`` and not a part of it.
    #
    # No multi-word alias appears here. A multi-word alias is indexed whole *and* by every part of
    # three characters or more, so an English "nonresource cost" would publish the bare word ``cost``
    # -- the whole alias of the concept above -- into the fuzzy alphabet for this one, which is the
    # shape of the collision that moved a Comparisons leg last slice. The single-word heads are the
    # P6 noun in each language; the corpus this line cites is English, so the non-English spellings
    # are authored here and their routing effect is what the language tests pin.
    #
    # Two spellings are shared, and both are facts of the language rather than aliases: the everyday
    # Persian «هزینه» names the shared money concept and the Expenses surface at once (the formal
    # «مصروفات» is the surface's own word, and the concept test now lists the share), and the Spanish
    # singular «gasto» is the same noun as the plural head a user actually writes. Their measured job
    # is the expense-write family: a Persian create or update sentence that names «هزینه» has to land
    # on the write that owns the noun, not tie with the money tools that share it.
    _concept(
        "expense",
        "cost",
        "expense",
        "A project's nonresource expenditures: materials, facilities, travel, overhead and training, "
        "each with a budgeted or planned cost, an actual cost and an estimated remaining cost.",
        ("مصروفات", "مصروف", "هزینه", "هزینه‌ها"),
        ("المصروفات", "مصروفات", "المصروف"),
        ("gider", "masraf"),
        ("frais", "dépenses"),
        ("Auslagen", "Fremdkosten"),
        ("gastos", "gasto", "viáticos"),
        ("расходы", "затраты"),
        ("费用", "开支"),
        ("व्यय", "खर्च"),
        en=("expense", "expenses"),
        related_records=("term/cost", "term/earned_value"),
    ),
    _concept(
        "earned_value",
        "cost",
        "earned value",
        "The budgeted value of work actually performed, measured against PV and AC.",
        ("ارزش کسب‌شده",),
        ("القيمة المكتسبة",),
        ("kazanılan değer",),
        ("valeur acquise",),
        ("fertigstellungswert",),
        ("valor ganado",),
        ("освоенный объём",),
        ("挣值",),
        ("अर्जित मूल्य",),
        abbreviations=("EVM",),
        calculator="construction_pm.scheduling.earned_value.calculate_earned_value",
    ),
    _concept(
        "cpi",
        "cost",
        "cost performance index",
        "Earned value divided by actual cost; above 1 means the work is cheaper than planned.",
        ("شاخص عملکرد هزینه",),
        ("مؤشر أداء التكلفة",),
        ("maliyet performans endeksi",),
        ("indice de performance des coûts",),
        ("kostenperformanceindex",),
        ("índice de desempeño del costo",),
        ("индекс эффективности затрат",),
        ("成本绩效指数",),
        ("लागत प्रदर्शन सूचकांक",),
        abbreviations=("CPI",),
        calculator="construction_pm.scheduling.earned_value.calculate_earned_value",
    ),
    _concept(
        "spi",
        "cost",
        "schedule performance index",
        "Earned value divided by planned value; below 1 means the project is behind its plan.",
        ("شاخص عملکرد زمان",),
        ("مؤشر أداء الجدول",),
        ("zaman performans endeksi",),
        ("indice de performance des délais",),
        ("terminperformanceindex",),
        ("índice de desempeño del cronograma",),
        ("индекс эффективности расписания",),
        ("进度绩效指数",),
        ("समय प्रदर्शन सूचकांक",),
        abbreviations=("SPI",),
        calculator="construction_pm.scheduling.earned_value.calculate_earned_value",
    ),
    _concept(
        "risk",
        "risk",
        "risk",
        "An uncertain event with a probability and an impact on scope, time or cost.",
        ("ریسک", "خطرات", "خطر"),
        ("مخاطرة", "مخاطر"),
        ("risk",),
        ("risque",),
        ("risiko",),
        ("riesgo",),
        ("риск",),
        ("风险",),
        ("जोखिम",),
        related_records=("term/issue", "term/approval"),
        calculator="construction_pm.control_intelligence.risk_engine.assess_predictive_schedule_risk",
    ),
    _concept(
        "issue",
        "risk",
        "issue",
        "A condition that is already happening, as distinct from a risk that may happen.",
        ("مسئله", "مشکل"),
        ("مشكلة",),
        ("sorun",),
        ("problème", "probleme"),
        ("problem",),
        ("problema",),
        ("проблема",),
        ("问题",),
        ("मुद्दा", "समस्या"),
    ),
    # Cycle 7 (mission 83419 U1): the issue register keeps a journal of ``issue.comment`` notes, and
    # prose that says "comment on issue ENG-12" had no cue the write could answer -- the bare word
    # fell into the three-way read tie. This concept gives ``issue.comment`` the one subject its
    # siblings lack, so the sentence lands on the write's own MISSING_PARAMETERS question rather than
    # a guessed command. The non-English spellings are deliberately specific (``کامنت``/``تعليق``/
    # ``yorum``/``commentaire``) because a generic multi-word alias would publish its component words
    # into the fuzzy alphabet and move other families -- the leak the catalogue documents. The English
    # pair is the bare word plus its plural. Whole mount is probe-checked against the stability grid.
    _concept(
        "comment",
        "risk",
        "comment",
        "A note appended to an issue's journal, kept on record beside its status changes.",
        ("کامنت", "یادداشت"),
        ("تعليق",),
        ("yorum",),
        ("commentaire",),
        ("kommentar",),
        ("comentario",),
        ("комментарий",),
        ("评论",),
        ("टिप्पणी",),
        en=("comment", "comments"),
        related_records=("term/issue", "term/approval"),
    ),
    _concept(
        "decision",
        "governance",
        "decision",
        "A recorded choice that a proposal or change requires before execution.",
        ("تصمیم",),
        ("قرار",),
        ("karar",),
        ("décision",),
        ("entscheidung",),
        ("decisión",),
        ("решение",),
        ("决策",),
        ("निर्णय",),
    ),
    _concept(
        "approval",
        "governance",
        "approval",
        "The explicit human decision that binds a proposal to its exact base revision.",
        ("تأیید", "تصویب"),
        ("موافقة", "اعتماد"),
        ("onay",),
        ("approbation", "validation"),
        ("genehmigung",),
        ("aprobación",),
        ("утверждение",),
        ("审批",),
        ("स्वीकृति", "अनुमोदन"),
    ),
    _concept(
        "progress",
        "progress",
        "progress",
        "Actuals recorded against activities: physical percent, remaining duration and actual dates.",
        ("پیشرفت", "عملکرد"),
        ("تقدم", "إنجاز"),
        ("ilerleme",),
        ("avancement",),
        # A German site report writes the compound, not the head word alone, and a
        # four-edit compound is beyond what typo repair may claim.
        ("fortschritt", "baufortschritt"),
        ("avance",),
        ("прогресс",),
        ("进度",),
        ("प्रगति",),
    ),
    _concept(
        "report",
        "reporting",
        "report",
        "A persisted definition plus a run over project data, exportable to a file.",
        ("گزارش", "گزارش‌ها"),
        ("تقرير",),
        ("rapor",),
        ("rapport",),
        ("bericht",),
        ("informe",),
        ("отчёт", "report"),
        ("报告",),
        ("रिपोर्ट",),
        en=("report", "reports"),
    ),
    _concept(
        "scenario",
        "schedule",
        "scenario",
        "An isolated, revision-bound copy of a schedule that can be recalculated without touching the source.",
        ("سناریو", "فرضیه"),
        ("سيناريو",),
        ("senaryo",),
        ("scénario",),
        ("szenario",),
        ("escenario",),
        ("сценарий",),
        ("情景",),
        ("परिदृश्य",),
        related_records=("term/baseline", "term/data_date"),
    ),
    _concept(
        "import_data",
        "data",
        "import",
        "Bringing an external P6/Excel/XER dataset into CUBI through staging and validation.",
        ("درون‌ریزی", "وارد کردن", "ایمپورت"),
        ("استيراد", "استيراد البيانات"),
        ("içe aktarma",),
        ("importation",),
        ("import",),
        ("importación",),
        ("импорт",),
        ("导入",),
        ("आयात",),
    ),
    _concept(
        "export_data",
        "data",
        "export",
        "Producing a file or exchange package from persisted CUBI data.",
        ("برون‌ریزی", "خروجی گرفتن"),
        ("تصدير",),
        ("dışa aktarma",),
        ("exportation",),
        ("export",),
        ("exportación",),
        ("экспорт",),
        ("导出",),
        ("निर्यात",),
    ),
    _concept(
        "compliance",
        "quality",
        "compliance",
        "Whether a schedule satisfies the Project Checker rules, with per-rule evidence.",
        ("انطباق", "کنترل"),
        ("مطابقة",),
        ("uyumluluk", "kontrol"),
        ("conformité",),
        ("konformität",),
        ("cumplimiento",),
        ("соответствие",),
        ("合规",),
        ("अनुपालन",),
    ),
    _concept(
        "bid",
        "procurement",
        "contractor bid",
        "A supplier's priced offer that can be compared against the others under a policy.",
        ("پیشنهاد پیمانکار", "پیشنهاد"),
        ("عرض سعر", "عروض"),
        ("teklif",),
        ("offre",),
        ("angebot",),
        ("oferta",),
        ("коммерческое предложение",),
        ("投标",),
        ("बोली", "दरप्रस्ताव"),
    ),
    _concept(
        "change_order",
        "governance",
        "change request",
        "A drafted, reviewed alteration to scope, dates or cost, tracked through its history.",
        ("دستور تغییر", "درخواست تغییر"),
        ("أمر التغيير",),
        ("değişiklik talebi",),
        ("demande de modification",),
        ("änderungsantrag",),
        ("solicitud de cambio",),
        ("запрос на изменение",),
        ("变更申请",),
        ("परिवर्तन अनुरोध",),
    ),
    _concept(
        "document",
        "general",
        "document",
        "A stored Work Product or Document record in the project library, with its status, "
        "content reference and immutable content versions (Help v26, Work Products and Documents).",
        ("سند", "اسناد", "مدرک", "مدارک"),
        ("مستند", "مستندات", "المستندات", "وثيقة", "وثائق", "الوثائق"),
        ("belge", "belgeler", "doküman"),
        ("document", "documents"),
        ("dokument", "dokumente", "unterlage"),
        ("documento", "documentos"),
        ("документ", "документы"),
        ("文档", "文件"),
        ("दस्तावेज़", "दस्तावेज"),
        en=("document", "documents"),
    ),
    _concept(
        "audit",
        "governance",
        "audit history",
        "The append-only register of who changed what in the project, with the entity, detail "
        "and time of each recorded event (the central audit register).",
        ("ممیزی", "حسابرسی", "تاریخچه حسابرسی"),
        ("تدقيق", "التدقيق", "سجل التدقيق"),
        ("denetim", "denetim kaydı"),
        ("audit", "piste d'audit", "journal d'audit"),
        ("prüfprotokoll", "prüfung", "audit"),
        ("auditoría", "auditoria", "registro de auditoría"),
        ("аудит", "журнал аудита"),
        ("审计", "审计日志"),
        ("ऑडिट", "लेखा परीक्षण"),
        en=("audit", "audits", "audit log", "audit history"),
    ),
    # The knowledge corpus is its own subject: the published help cards, the project's
    # knowledge entries and the assistant's learning memory. The terminology stays clear of
    # the ``document`` concept's words ("document"/"سند"/"文档"), because the Work Products
    # and Documents library is a different register the same reader can ask for, and a
    # sentence that names both must stay decidable rather than become a coin toss.
    _concept(
        "knowledge",
        "general",
        "knowledge base",
        "The published engineering help cards, this project's own knowledge entries and the "
        "assistant's learning memory that the deterministic assistant answers from.",
        ("دانش", "پایگاه دانش", "راهنما", "آموزش"),
        ("معرفة", "قاعدة المعرفة", "الدليل"),
        ("bilgi", "bilgi tabanı", "yardım"),
        ("connaissance", "base de connaissances", "aide"),
        ("wissen", "wissensdatenbank", "hilfe"),
        ("conocimiento", "base de conocimiento", "ayuda"),
        ("знание", "база знаний", "справка"),
        ("知识", "知识库", "帮助"),
        ("ज्ञान", "ज्ञान आधार", "सहायता"),
        en=("knowledge", "knowledge base", "help", "how to"),
    ),
    # The two progress surfaces need their own subject words. The ``progress`` concept
    # above is what an engineer *records* — actuals, percent complete, dates — and it
    # already belongs to the tools that write or journal it (``field.log_event``,
    # ``coaching.*``), so a sentence that asks for the dialog's state must not be
    # decided by which of those two verbs the classifier prefers. These concepts name
    # the read side: the Update Progress row and its run register, and the tracking
    # table the Tracking window projects.
    _concept(
        "progress_state",
        "progress",
        "Update Progress state",
        "The Update Progress dialog's own row: the project's data date, the schedule "
        "settings revision, how many activities exist, and the progress runs already "
        "recorded against them.",
        ("وضعیت پیشرفت", "به‌روزرسانی پیشرفت", "ثبت پیشرفت", "آخرین پیشرفت ثبت‌شده"),
        ("حالة التقدم", "تحديث التقدم", "تسجيلات التقدم"),
        ("ilerleme durumu", "ilerlemeyi güncelle", "ilerleme kayıtları"),
        ("état d'avancement", "avancement enregistré", "pointages enregistrés"),
        ("fortschrittsstatus", "fortschritt aktualisieren", "fortschrittsläufe"),
        ("estado del avance", "actualizar avance", "registros de avance"),
        ("состояние прогресса", "обновление прогресса", "записи прогресса"),
        ("进度状态", "更新进度", "进度记录"),
        ("प्रगति स्थिति", "प्रगति अद्यतन", "प्रगति अभिलेख"),
        en=("update progress", "progress state", "progress status", "progress runs"),
    ),
    _concept(
        "tracking_view",
        "schedule",
        "Tracking view",
        "The read-only tracking table the Tracking window projects: one row per activity "
        "with its status, percent complete, dates and total float, optionally grouped by "
        "WBS, reported beside the projection's own totals.",
        ("نمای پیگیری", "جدول پیگیری", "پیگیری فعالیت", "گزارش پیگیری"),
        ("لوحة المتابعة", "جدول المتابعة", "متابعة الأنشطة"),
        ("takip görünümü", "takip tablosu", "aktivite takibi"),
        ("vue de suivi", "tableau de suivi", "suivi des activités"),
        ("tracking-ansicht", "folgetabelle", "aktivitätsverfolgung"),
        ("vista de seguimiento", "tabla de seguimiento", "seguimiento de actividades"),
        ("представление отслеживания", "таблица отслеживания", "контроль выполнения"),
        ("跟踪视图", "跟踪表", "活动跟踪"),
        ("ट्रैकिंग दृश्य", "ट्रैकिंग तालिका", "गतिविधि ट्रैकिंग"),
        en=("tracking view", "tracking table", "activity tracking", "tracking overview"),
    ),
    # The Comparisons window is the fourth schedule-shaped surface, and it needs its own subject
    # word for two reasons. ``project.comparison`` is already the id an engineer reaches when the
    # question is how two projects or a baseline differ, and ``scenario.read_reflection`` owns the
    # word for the reflection itself. What this concept names is the grid between them: the rows
    # the window labels Added, Updated, Not in Reflection and Duplicate, and the recorded runs that
    # bank one observation of them. No alias here repeats the Persian ``بازتاب`` or the English
    # "reflection" on purpose -- that word is the link read's head word, and publishing it as a
    # part of an alias here would turn a clean "what is this reflection" sentence into a two-way
    # ambiguity, which is the same exposure the ``activity_table`` note above refuses.
    #
    # Two further spellings are refused for the identical parts-index reason, and both were
    # measured rather than guessed. Persian ``جدول مقایسه`` published the bare ``مقایسه``
    # ("comparison"), and with it present a bid question -- ``مقایسه پیشنهادهای خرید`` -- reached
    # ``schedule.compare`` and asked for a reflection id instead of ``procurement.bid_compare`` over
    # the booted preview catalog. English "comparison grid" published "comparison", which
    # ``project.comparison`` already owns, and did the same to the Latin sentence. What is left says
    # the same thing through words no other concept claims, and
    # ``tests/test_intelligence_language_engine.py`` pins both bid sentences on both catalogs.
    _concept(
        "schedule_difference",
        "schedule",
        "Schedule difference",
        "The difference set the Comparisons window shows between a project and one of its "
        "reflections: added, updated, not-in-reflection and duplicate rows over the project, "
        "WBS, milestones, activities and relationships, with the recorded runs that bank one "
        "observation of that grid.",
        ("اختلاف زمان‌بندی", "جدول اختلاف"),
        ("فرق الجدولة", "جدول الفرق"),
        ("plan farkı", "fark tablosu"),
        ("différence de planning", "tableau de différence"),
        ("Plandifferenz", "Differenztabelle"),
        ("diferencia de plan", "tabla de diferencia"),
        ("различие плана", "таблица различий"),
        ("进度差异", "差异表"),
        ("योजना अंतर", "अंतर तालिका"),
        en=("schedule difference", "difference grid", "difference rows"),
    ),
    # The durable run is the one schedule-shaped thing an engineer asks the assistant to *start*,
    # and until ``schedule.calculate`` existed no concept named it: the vocabulary reached the grid
    # that shows the result of a calculation (``schedule_difference``), the path that the
    # calculation produces (``critical_path``) and the health of the answer
    # (``schedule_health_summary``), but never the queueing of a new one. Measured on the shipped
    # lexicon before this row, a recalculation request in four languages resolved to
    # ``schedule.compare`` -- a read -- in three it came back AMBIGUOUS, Russian landed on
    # ``baseline.variance`` and Hindi on NO_MATCH.
    #
    # Every spelling names the run or its queue rather than the schedule, and each language was
    # measured for what its alias publishes to the parts index, because every word of a multi-word
    # alias is indexed on its own (``lexicon._build_part_index``). Measured, not assumed: with
    # ``صف محاسبه زمان‌بندی`` published, the Persian question «محاسبه را نشان بده» ("show the
    # calculation") stopped being an ``AMBIGUOUS`` clarification and started asking for a
    # ``snapshot_id`` on this write surface, because ``محاسبه`` — the plain word for
    # ``calculation`` — had become a hit for this concept. It is already the "analyze" cue in
    # ``lexicon.ACTION_TERMS``, and ``REGISTRY_ACTIONS["analyze"]`` admits only ``read``, so the
    # compound ``دوباره‌محاسبه`` ("re-computation") is what is published instead. The same reason
    # moved Turkish to ``yeniden hesaplama`` (not ``hesap``, "account") and Spanish to ``recálculo``
    # (not ``cálculo``).
    #
    # English was rewritten for a cost the same measurement found in the *other* direction. The
    # natural spelling here is ``recalculation run``, and publishing it puts the bare word ``run``
    # beside this concept; measured with it, the grid's own request «the difference rows of run 7
    # for RPS-01» stopped binding RPS-01 and answered ``MISSING_PARAMETERS`` for a slot the sentence
    # had already filled. So the English aliases are ``recalculation queue`` and ``recalculate
    # schedule``: the sentence above still reaches this tool in every one of its measured forms
    # (``create a recalculation run for snapshot S-PROD``, ``create the calculation queue for
    # S-PROD``, even ``create a run for snapshot S-PROD``), because it is the compound and the
    # creating verb that carry the route, not the queue noun.
    #
    # Arabic keeps one generic noun it cannot be separated from: «إعادة حساب الجدولة» has no
    # single-word form for recomputation, so ``حساب`` ("calculation", and the "analyze" cue) is a
    # hit for this concept whatever the alias. Measured cost: «اعرض الحساب» answers
    # ``activity.read`` instead of the capability list it used to fall back to. Nothing on either
    # side of that resolves to a write, and dropping the alias does not remove the part, so the
    # Arabic coverage stays and the cost is named here rather than left for the next reader.
    _concept(
        "schedule_run",
        "schedule",
        "Schedule recalculation run",
        "The durable run the recalculate control queues: one job over a published schedule "
        "snapshot, held in the job register through queued, leased, succeeded, failed and "
        "cancelled, and calculated by a worker rather than inside the request. Mission 83419 U1 "
        "cycle 3 added one full token each to the Russian and Chinese rows — «пересчитай» and "
        "«重新计算进度» — after measuring that the ACTION_TERMS create cue alone could not land "
        "these sentences: Russian tied the run with every other create tool because no word of "
        "«пересчитай расписание» names this concept, and Chinese never reaches a four-character "
        "term through the bigram index, so the compound as typed is the only spelling that can "
        "hit. The noun phrase «пересчёт расписания» was measured and rejected here, because its "
        "parts would publish the generic schedule noun onto this concept and pull a baseline "
        "request off its own command.",
        ("صف دوباره‌محاسبه زمان‌بندی", "دوباره‌محاسبه زمان‌بندی"),
        ("صف الحساب", "إعادة حساب الجدولة"),
        ("yeniden hesaplama kuyruğu", "yeniden hesaplama koşusu"),
        ("file de calcul", "recalcul de planning"),
        ("Berechnungswarteschlange", "Neuberechnungslauf"),
        ("cola de recálculo", "recálculo del plan"),
        ("очередь расчёта", "пересчёт плана", "пересчитай"),
        # The third zh token is the recalculate-progress compound users type as one word;
        # «重新计算任务» is the published alias the UI states, and the bigram index cannot
        # bridge a four-character term to the fused token, so the compound itself is indexed.
        ("计算队列", "重新计算任务", "重新计算进度"),
        ("गणना कतार", "पुनर्गणना रन"),
        en=("recalculation queue", "recalculate schedule"),
    ),
    # The Activity Table is the third activity-shaped surface, and the generic ``activity``
    # concept above already belongs to the tools that write a row, assign it a calendar or
    # bind it to a resource. A sentence that asks to *see* the table therefore needs its own
    # subject words, the same way the two progress surfaces got theirs.
    #
    # One natural Persian spelling is deliberately absent: ``لیست فعالیت‌ها``. A multi-word alias is
    # indexed whole *and* by its parts, so that alias publishes the bare word ``لیست`` to the fuzzy
    # alphabet, and the folded copula ``چیست`` ("is") is **one** edit from the folded ``لیست``
    # (U+0686 against U+0644, the rest identical). Measured on this tree: with the alias present,
    # ``concept_hits(tokens("مسیر بحرانی چیست"), language="fa")`` answers
    # ``critical_path`` exact *and* ``activity_table`` inexact, where the kept spellings answer only
    # ``critical_path``. ``tests/test_intelligence_language_engine.py`` pins that pair. Whether the
    # extra hit reaches a command is the resolver's scoring, and today it does not; the alias stays
    # out because ``فهرست فعالیت‌ها`` carries the same meaning with a head word no question
    # particle comes near, so nothing is lost by refusing the exposure.
    _concept(
        "activity_table",
        "schedule",
        "Activity Table",
        "The Activity Table's own rows: the project's activities with their stored values, "
        "read as a filtered, sorted, bounded list, or one activity read whole.",
        ("جدول فعالیت‌ها", "فهرست فعالیت‌ها", "اکتیویتی‌ها"),
        ("جدول الأنشطة", "قائمة الأنشطة", "عرض الأنشطة"),
        ("aktivite tablosu", "aktivite listesi", "aktiviteleri listele"),
        ("tableau des activités", "liste des activités", "afficher les activités"),
        ("vorgangstabelle", "aktivitätstabelle", "vorgangsliste"),
        ("tabla de actividades", "lista de actividades", "ver actividades"),
        ("таблица мероприятий", "список мероприятий", "показать мероприятия"),
        ("活动表", "活动列表", "显示活动"),
        ("गतिविधि तालिका", "गतिविधियों की सूची", "गतिविधियाँ दिखाएँ"),
        en=("activity table", "activities table", "activity list", "list activities"),
    ),
    # The Workspace is the screen an engineer is looking at when they ask about a *column* or
    # about what the grid calculated, and neither belongs to ``activity_table``: the stored row
    # and the applied layout are different objects, and the early/late dates, float and
    # criticality exist only in the published snapshot the grid projects. The Persian words are
    # the ones the product's own Persian pages already use for this screen (110 occurrences
    # across ``apps/web/public/fa``), not a new coinage.
    #
    # Each language publishes its head word, not the full phrase. ``_build_part_index`` indexes
    # every word of a multi-word spelling, so the measured cost of writing «فضای کاری»,
    # «espace de travail» or «कार्य स्थान» is that «كاري», «travail» and «कार्य» start naming this
    # concept too: the request «با مدت ۵ روز کاری بساز» reported a workspace it never mentioned,
    # because «كاري» already belongs to ``working_day``. A sweep of the built index over these
    # spellings shows each published word claimed by no other concept, and a request that writes
    # the full phrase still reaches the concept through its head word.
    _concept(
        "workspace_view",
        "schedule",
        "Workspace",
        "The Workspace control room as it renders: the activity layout with its applied columns "
        "and formula columns, the page of rows that layout shows, and the cells the published "
        "schedule snapshot calculates for an activity - early and late dates, total and free "
        "float, and the critical flag.",
        ("فضای", "چیدمان"),
        ("مساحة",),
        ("çalışma alanı",),
        ("espace",),
        ("arbeitsbereich", "arbeitsbereichsansicht"),
        ("espacio",),
        ("рабочая область",),
        ("工作区",),
        ("कार्यस्थान",),
        en=("workspace",),
    ),
)


@dataclass(frozen=True)
class ConceptHit:
    concept_id: str
    language: str
    matched_term: str
    exact: bool
    # True when the written word is not itself an indexed spelling but a real
    # inflectional suffix peel recovers one (Turkish ``giderlerini`` -> ``gider``).
    # Mission 83419 U1: the resolver keeps these beside the exact tier, because an
    # agglutinative sentence names its noun that way. Compound halves (a stopword
    # matching half a multi-word term) and fuzzy corrections are NOT peeled.
    peeled: bool = False


def _concept_by_id() -> dict[str, EngineeringConcept]:
    mapping: dict[str, EngineeringConcept] = {}
    for concept in ENGINEERING_CONCEPTS:
        concept.validate()
        if concept.concept_id in mapping:
            raise IntelligenceError("INTELLIGENCE_CONCEPT_DUPLICATE")
        mapping[concept.concept_id] = concept
    return mapping


_CONCEPTS_BY_ID: Final[Mapping[str, EngineeringConcept]] = _concept_by_id()


def _fold_key(value: str) -> str:
    """Index key: the shared :func:`fold_term` spelling of a term.

    One fold for the table and for every request keeps ``شبیه‌سازی`` and
    ``شبیهسازی`` the same key, and keeps Arabic/Persian letter variants from
    creating artificial misses.
    """

    return fold_term(value)


def _term_index() -> dict[str, list[tuple[str, str, bool]]]:
    index: dict[str, list[tuple[str, str, bool]]] = {}
    for concept in ENGINEERING_CONCEPTS:
        for language, tokens in concept.by_language.items():
            for token in tokens:
                key = _fold_key(token)
                if key:
                    entry = (concept.concept_id, language, True)
                    if entry not in index.setdefault(key, []):
                        index[key].append(entry)
        for abbreviation in concept.abbreviations:
            key = _fold_key(abbreviation)
            entry = (concept.concept_id, "en", True)
            if key and entry not in index.setdefault(key, []):
                index[key].append(entry)
    return index


_TERM_INDEX: Final[Mapping[str, tuple[tuple[str, str, bool], ...]]] = {
    key: tuple(values) for key, values in _term_index().items()
}


def concept(concept_id: object) -> EngineeringConcept:
    if not isinstance(concept_id, str):
        raise IntelligenceError("INTELLIGENCE_CONCEPT_ID_REQUIRED")
    found = _CONCEPTS_BY_ID.get(concept_id.strip().lower())
    if found is None:
        raise IntelligenceError("INTELLIGENCE_CONCEPT_UNKNOWN")
    return found


def lookup_term(token: object) -> tuple[tuple[str, str, bool], ...]:
    """Every concept a single token names, with the language it was written in."""

    if not isinstance(token, str):
        return ()
    return _TERM_INDEX.get(_fold_key(token), ())


def term_spellings() -> tuple[str, ...]:
    """Every indexed spelling, folded the way :func:`lookup_term` folds.

    The language engine feeds this to its typo-tolerant matcher so the candidate
    alphabet stays in this table instead of being copied next to it.
    """

    return tuple(sorted(_TERM_INDEX))


def concepts_in_domains(domains: Sequence[str]) -> tuple[str, ...]:
    wanted = {domain.strip().lower() for domain in domains}
    return tuple(
        concept.concept_id
        for concept in ENGINEERING_CONCEPTS
        if concept.domain in wanted
    )


def concept_records() -> tuple[dict[str, object], ...]:
    return tuple(entry.as_dict() for entry in ENGINEERING_CONCEPTS)


def concepts_digest() -> str:
    return canonical_digest(
        [
            {
                "concept_id": entry.concept_id,
                "domain": entry.domain,
                "canonical_en": entry.canonical_en,
                "abbreviations": sorted(entry.abbreviations),
                "by_language": {
                    language: sorted(tokens)
                    for language, tokens in sorted(entry.by_language.items())
                },
            }
            for entry in ENGINEERING_CONCEPTS
        ]
    )


def language_coverage() -> dict[str, dict[str, object]]:
    """Per-language concept coverage, so a gap is a number and not a claim."""

    report: dict[str, dict[str, object]] = {}
    for language in LANGUAGES:
        covered = [
            entry.concept_id
            for entry in ENGINEERING_CONCEPTS
            if (entry.by_language or {}).get(language)
        ]
        report[language] = {
            "concepts": len(covered),
            "of_total": len(ENGINEERING_CONCEPTS),
            "terms": sum(len(entry.by_language[language]) for entry in ENGINEERING_CONCEPTS),
        }
    return report


__all__ = [
    "CONCEPTS_VERSION",
    "ENGINEERING_CONCEPTS",
    "LANGUAGES",
    "ConceptHit",
    "concept",
    "concept_records",
    "concepts_digest",
    "concepts_in_domains",
    "language_coverage",
    "lookup_term",
    "term_spellings",
]

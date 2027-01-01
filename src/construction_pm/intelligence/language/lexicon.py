"""Verbs, tool annotations and localized clarifications for the language engine.

The engineering *nouns* live in :mod:`construction_pm.intelligence.concepts` —
one ten-language table, not a copy of it. This module carries the three things
that table deliberately does not:

* the verbs a user conjugates around those nouns, in the same ten languages;
* an annotation per *registered* tool id: the verb it usually answers and the
  concepts it is about. It is only an annotation — the resolver scores the live
  ``AIActionToolDefinition`` registry it is handed, so a tool that is not
  registered can never be offered, and a tool registered later still resolves
  through the derivation fallback in :func:`tool_signature`;
* the wording of a clarification request, in the language the user wrote in.

``REGISTRY_ACTIONS`` ties a user verb to the ``action`` values CUBI's registry
already uses (``create/read/update/delete/write/execute``). Nothing here defines
a command, a permission or an approval policy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Final, Mapping, Sequence

from ..concepts import ConceptHit, lookup_term, term_spellings
from ..contracts import canonical_digest, fold_term
from .text import closest

ACTIONS: Final[tuple[str, ...]] = (
    "create",
    "read",
    "update",
    "delete",
    "compare",
    "simulate",
    "export",
    "approve",
    "assign",
    "analyze",
)

# Which registry ``action`` values can honestly answer a user verb. Derived from
# the ``action=`` strings actually present in ai_action_*tools.py, so an
# unregistered combination scores low instead of being invented.
REGISTRY_ACTIONS: Final[Mapping[str, frozenset[str]]] = {
    "create": frozenset({"create"}),
    "read": frozenset({"read"}),
    "update": frozenset({"update", "write"}),
    "delete": frozenset({"delete"}),
    "compare": frozenset({"read", "create"}),
    "simulate": frozenset({"create", "read", "write"}),
    "export": frozenset({"read", "create", "execute"}),
    "approve": frozenset({"execute", "update", "create", "write"}),
    "assign": frozenset({"create", "update", "write"}),
    "analyze": frozenset({"read"}),
}

ACTION_TERMS: Final[Mapping[str, Mapping[str, tuple[str, ...]]]] = {
    "create": {
        # «بازمحاسبه» (recompute) is the imperative mission 83419 U1 cycle 3 measured landing
        # «زمان‌بندی را بازمحاسبه کن» on the run's own missing-slot clarification. The bare
        # «محاسبه» stays on the analyze row on purpose: asking to *calculate* is asking to see,
        # asking to *re-calculate* is starting the job.
        "fa": ("بساز", "ساخت", "ایجاد", "ثبت", "اضافه", "افزودن", "بگیر", "بازمحاسبه"),
        "en": ("create", "add", "new", "register", "make", "insert"),
        "ar": ("أنشئ", "انشاء", "أضف", "تسجيل", "اعمل"),
        "tr": ("oluştur", "olustur", "ekle", "yarat"),
        # A request gives an order, it does not cite the dictionary form: "crée",
        # "crea" and "Erzeuge" are what users type, and an infinitive alone never
        # scores them — the request then loses its mutation verb entirely.
        "fr": ("créer", "creer", "crée", "cree", "ajouter", "ajoute", "nouveau"),
        "de": ("anlegen", "erstellen", "erzeuge", "erzeugen", "hinzufügen", "neue", "neuen"),
        "es": ("crear", "crea", "añadir", "añade", "agregar", "agrega", "nuevo"),
        # The recompute imperatives join as the typed verb forms (Russian) and the typed
        # compound (Chinese): measured on this table alone, «пересчитай расписание» tied
        # every create tool within the margin, and «计算» is already this language's analyze
        # word, so the release needed these cues *and* the concept tokens cycle 3 published.
        "ru": ("создать", "создай", "добавить", "новый", "пересчитай"),
        "zh": ("创建", "建立", "新增", "添加", "重新计算进度"),
        "hi": ("बनाएं", "बनाओ", "बनाएँ", "जोड़ें", "नया"),
    },
    "read": {
        "fa": ("نشان", "نمایش", "بده", "فهرست", "لیست", "چه", "کدام", "چند",
               "بخوان", "خواندن", "ببین", "چگونه", "وضعیت"),
        "en": ("show", "list", "what", "which", "how", "many", "much", "read",
               "get", "display", "tell", "describe", "find", "where", "is", "are"),
        "ar": ("اعرض", "عرض", "قائمة", "ما", "أي", "كم", "اقرأ", "أظهر"),
        "tr": ("göster", "listele", "nedir", "hangi", "kaç", "oku", "rapor"),
        "fr": ("afficher", "montre", "liste", "quel", "combien", "lire", "donner"),
        "de": ("zeigen", "anzeigen", "liste", "welche", "wie", "viele", "lesen", "berichtet"),
        "es": ("mostrar", "muestra", "lista", "cuál", "cuánto", "leer", "indicar"),
        "ru": ("показать", "покажи", "список", "какой", "сколько", "прочитать", "открыть"),
        "zh": ("显示", "列出", "查看", "哪些", "多少", "读", "查询"),
        "hi": ("दिखाएं", "दिखाओ", "सूची", "क्या", "कितना", "पढ़ें"),
    },
    "update": {
        # A delay is the single most common schedule edit, and in every one of these
        # languages it is stated with the same word used as a verb ("delay A-100").
        # "close" is the risk lifecycle edit verb. Mission 83419 U1 cycle 6 measured the family's
        # ten update phrases: nine reach ``risk.update``'s own MISSING_PARAMETERS question once the
        # cue is present -- the six that state the verb alone lead past the reads, French and Hindi
        # tie it with ``risk.identify`` and the supplied-slot rule points the question at the write,
        # and English was already there. Arabic «أغلق» stays absent on purpose: mounting it turns the
        # clean NO_MATCH into a four-way ambiguity among the writes that never settles on risk.update,
        # so it remains the one documented miss. Deleting a single cue is the mutant the released
        # RISK_UPDATE_OUTCOMES legs assert against.
        # "comment" is the issue register append verb. Cycle 6 opened the close family with a bare cue;
        # comment takes two levers -- this ACTION_TERMS cue plus a fresh concept (concepts.py) -- because
        # unlike risk, issue.comment had no subject edge to score on. The cue opens the update gate at
        # _understood_request and the concept rides issue.comment own id segment alone (issue.update,
        # issue.read, issue.history fold elsewhere; lookup_term is exact) so the concept edge points it
        # at the write rather than the three-way read tie. The per-language spelling matches the concept,
        # so one typed word both opens the gate and scores; deleting it is the mutant the new leg asserts.
        "fa": ("ویرایش", "تغییر", "به‌روزرسانی", "بروزرسانی", "اصلاح", "تنظیم", "جابجا", "تأخیر", "تعویق", "ببند", "کامنت"),
        "en": (
            "update", "change", "modify", "edit", "set", "adjust", "shift", "reschedule",
            "delay", "postpone", "close", "comment",
        ),
        "ar": ("حدّث", "تحديث", "عدّل", "تعديل", "غيّر", "ضبط", "تأجيل", "أخر", "تأخير", "تعليق"),
        "tr": ("güncelle", "değiştir", "düzenle", "ayarla", "ertele", "kaydır", "kapat", "yorum"),
        "fr": ("modifier", "mettre", "actualiser", "changer", "régler", "retarder", "décaler", "clôture", "commentaire"),
        "de": ("ändern", "aktualisieren", "bearbeiten", "einstellen", "verschieben", "verzögern", "schließen", "kommentar"),
        "es": ("actualizar", "modificar", "cambiar", "ajustar", "editar", "retrasar", "aplazar", "cierra", "comentario"),
        "ru": ("обновить", "обнови", "изменить", "измени", "поправить", "настроить", "отложить", "задать", "задай", "закрой", "комментарий"),
        "zh": ("更新", "修改", "更改", "调整", "延期", "推迟", "设置", "设定", "关闭", "评论"),
        "hi": ("अद्यतन", "बदलें", "संशोधित", "अपडेट", "टालें", "स्थगित", "देरी", "देर", "बंद", "टिप्पणी"),
    },
    "delete": {
        "fa": ("حذف", "پاک", "بردار", "لغو", "بردن"),
        "en": ("delete", "remove", "drop", "cancel", "discard"),
        "ar": ("احذف", "حذف", "أزل", "إلغاء"),
        "tr": ("sil", "kaldır", "iptal"),
        "fr": ("supprimer", "retirer", "enlever", "annuler"),
        "de": ("löschen", "entfernen", "streichen", "abbrechen"),
        "es": ("eliminar", "borrar", "quitar", "cancelar"),
        "ru": ("удалить", "удали", "убрать", "отменить"),
        "zh": ("删除", "移除", "去掉", "取消"),
        "hi": ("हटाएं", "मिटाएं", "निकालें", "रद्द"),
    },
    "compare": {
        # No language lists its word for "between" here. A dependency is routinely
        # written "lag 3 days FS between A-100 and A-101", and a preposition that
        # carries the same verb weight as "compare" turns that schedule edit into a
        # bid comparison. Each language keeps a real comparative cue instead:
        # a verb ("compare"), or the noun the comparison is named by ("difference").
        "fa": ("مقایسه", "تطبیق", "فرق", "تفاوت", "بهتر", "ارزان"),
        "en": ("compare", "versus", "vs", "difference", "better", "cheaper"),
        "ar": ("قارن", "مقارنة", "الفرق"),
        "tr": ("karşılaştır", "fark"),
        "fr": ("comparer", "différence", "meilleur"),
        "de": ("vergleichen", "unterschied", "besser"),
        "es": ("comparar", "diferencia", "mejor"),
        "ru": ("сравнить", "сравни", "отличие"),
        "zh": ("比较", "对比", "差别"),
        "hi": ("तुलना", "अंतर"),
    },
    "simulate": {
        "fa": ("شبیه", "شبیه‌سازی", "سناریو", "اگر", "فرض", "چه‌می‌شود"),
        "en": ("simulate", "scenario", "what-if", "suppose", "assume", "impact", "if"),
        "ar": ("محاكاة", "سيناريو", "لو", "افترض"),
        "tr": ("simüle", "senaryo", "olsa", "varsay"),
        "fr": ("simuler", "scénario", "si", "supposer"),
        "de": ("simulieren", "szenario", "was", "passiert", "annehmen"),
        "es": ("simular", "escenario", "suponer", "qué", "pasaría"),
        "ru": ("смоделировать", "сценарий", "допустим", "если"),
        "zh": ("模拟", "情景", "假设", "如果"),
        "hi": ("अनुकरण", "परिदृश्य", "मान", "यदि"),
    },
    "export": {
        "fa": ("خروجی", "دانلود", "اکسل", "ذخیره", "صفحه", "جای‌گذاری"),
        "en": ("export", "download", "save", "xlsx", "excel", "csv", "pdf"),
        "ar": ("تصدير", "تنزيل", "حفظ", "إكسل"),
        "tr": ("dışa", "aktar", "indir", "kaydet", "excel"),
        "fr": ("exporter", "télécharger", "enregistrer", "excel"),
        "de": ("exportieren", "herunterladen", "speichern", "excel"),
        "es": ("exportar", "descargar", "guardar", "excel"),
        "ru": ("экспортировать", "выгрузить", "скачать", "сохранить"),
        "zh": ("导出", "下载", "保存"),
        "hi": ("निर्यात", "डाउनलोड", "सहेजें"),
    },
    "approve": {
        "fa": ("تایید", "تصویب", "تأیید", "موافقت", "رد", "امضا"),
        "en": ("approve", "accept", "reject", "authorize", "sign-off", "veto"),
        "ar": ("اعتمد", "موافقة", "رفض", "أقر"),
        "tr": ("onayla", "kabul", "ret"),
        "fr": ("approuver", "valider", "rejeter", "autoriser"),
        "de": ("genehmigen", "freigeben", "ablehnen", "bestätigen"),
        "es": ("aprobar", "aceptar", "rechazar", "autorizar"),
        "ru": ("утвердить", "согласовать", "отклонить", "одобрить"),
        "zh": ("批准", "审批", "确认", "拒绝"),
        "hi": ("स्वीकृति", "अनुमोदित", "स्वीकार", "अस्वीकार"),
    },
    "assign": {
        "fa": ("تخصیص", "واگذار", "انتساب", "اختصاص", "بده", "گمارش"),
        "en": ("assign", "allocate", "delegate", "schedule", "attach", "detach"),
        "ar": ("خصّص", "تخصيص", "أسند", "إسناد", "عيّن"),
        "tr": ("ata", "görevlendir", "tahsis"),
        "fr": ("affecter", "attribuer", "assigner", "allouer"),
        "de": ("zuweisen", "zuteilen", "planen", "vergeben"),
        "es": ("asignar", "destinar", "atribuir"),
        "ru": ("назначить", "назначь", "распределить", "закрепить"),
        "zh": ("分配", "指派", "分派"),
        "hi": ("असाइन", "सौंपें", "आवंटित", "नियुक्त"),
    },
    "analyze": {
        # Availability questions ("is this resource free?") are the most common
        # short request after a report, and they are answered by an analysis tool.
        "fa": ("تحلیل", "بررسی", "محاسبه", "چرا", "چطور", "چگونگی", "گزارش", "دلیل", "آسیب",
               "خالی", "آزاد", "ظرفیت"),
        "en": ("analyze", "analyse", "calculate", "compute", "check", "evaluate",
               "why", "critical", "health", "late", "risk", "float", "variance",
               "free", "available", "capacity"),
        "ar": ("حلّل", "تحليل", "احسب", "حساب", "تحقق", "لماذا", "حالة", "متاح", "فارغ"),
        "tr": ("hesapla", "analiz", "kontrol", "neden", "durum", "risk", "boş", "uygun", "müsait"),
        "fr": ("calculer", "analyser", "vérifier", "pourquoi", "état", "risque", "libre", "disponible"),
        "de": ("berechnen", "prüfen", "analysieren", "warum", "zustand", "kritisch", "frei", "verfügbar"),
        "es": ("calcular", "analizar", "revisar", "por qué", "estado", "crítica", "libre", "disponible"),
        "ru": ("рассчитать", "проверить", "анализ", "почему", "состояние", "критический",
               "свободен", "доступен"),
        "zh": ("计算", "分析", "检查", "为什么", "状态", "关键", "空闲", "可用"),
        "hi": ("गणना", "जांच", "विश्लेषण", "क्यों", "स्थिति", "जोखिम", "खाली", "उपलब्ध"),
    },
}

# Registered tool id -> (the verb it usually answers, the concepts it is about).
TOOL_HINTS: Final[Mapping[str, tuple[str, tuple[str, ...]]]] = {
    "activity.calendar.assign": ("assign", ("activity", "calendar", "resource")),
    "activity.create": ("create", ("activity", "duration", "wbs")),
    "activity.delete": ("delete", ("activity",)),
    "activity.read": ("read", ("activity", "activity_table")),
    "activity.update": ("update", ("activity", "duration", "constraint", "wbs", "schedule_delay")),
    "baseline.capture": ("create", ("baseline", "earned_value", "cost")),
    "baseline.variance": ("analyze", ("baseline", "earned_value", "cost", "progress")),
    "audit.read": ("read", ("audit",)),
    "change.draft_request": ("create", ("change_order", "approval", "issue")),
    "coaching.progress_record": ("create", ("progress",)),
    "coaching.session_read": ("read", ("progress",)),
    "coaching.session_start": ("create", ("progress",)),
    "compliance.rule_set": ("read", ("compliance",)),
    "compliance.run_checks": ("analyze", ("compliance", "rule")),
    # ``cost.read`` is hinted on its own ``expense`` subject word rather than on ``cost``, even though
    # ``SEGMENT_CONCEPTS`` already maps that id's ``cost`` segment there. The reason is who else lives
    # on ``cost``: ``baseline.capture``, ``baseline.variance``, ``evm.summary``,
    # ``procurement.bid_compare`` and ``project.comparison`` all hint it, so a hint on the shared
    # concept would put a fifth competitor on any sentence that merely says "cost" and decide nothing.
    # The Expenses surface has its own noun in every one of the ten languages, which is what
    # ``activity_table`` and ``tracking_view`` were added for too. The segment fallback stays: a
    # sentence that says only "cost" still reaches the five money tools it meant.
    "cost.read": ("read", ("expense",)),
    "document.read": ("read", ("document",)),
    "document.search": ("read", ("document",)),
    "document.version": ("read", ("document",)),
    "evm.summary": ("analyze", ("earned_value", "cpi", "spi", "cost", "data_date")),
    # The write half of the Expenses surface, beside ``cost.read``'s read half. The verb is each
    # tool's own registry action, so the hint cannot promise a sentence the approval layer would
    # refuse -- the same rule ``schedule.calculate`` states. The noun is ``expense``, the subject
    # the ids already spell in their names, stated here so the family reads as annotated rather
    # than as an accident of the segment fallback. What a sentence still has to survive is the
    # required slots: these ids answer with a clarification that names the command and asks for
    # ``expense_id``/``expected_revision`` (create also ``name``/``category``/``currency``), which
    # is the honest durable-write route, and the family's routing test pins exactly that.
    "expense.create": ("create", ("expense",)),
    "expense.delete": ("delete", ("expense",)),
    "expense.update": ("update", ("expense",)),
    "field.log_event": ("create", ("progress", "issue")),
    # Three siblings on one subject, exactly the document library above: a sentence that
    # only names the knowledge base is answered with the deliberate three-way clarification
    # rather than a guessed command, because a card id in prose is not a slot the engine
    # fills (``_slot_kind`` treats query and question as free text). An engineer who wants
    # one command types it: the ``/knowledge.ask {...}`` form goes through the command
    # path, not through this table, and reaches the tool the turn proves.
    "knowledge.ask": ("read", ("knowledge",)),
    "knowledge.read": ("read", ("knowledge",)),
    "knowledge.search": ("read", ("knowledge",)),
    "procurement.bid_compare": ("compare", ("bid", "cost")),
    "procurement.bid_policy_read": ("read", ("bid", "approval")),
    "procurement.bid_read": ("read", ("bid",)),
    # The progress tools are the read halves of two surfaces that already exist in the
    # windows, each on its own subject word. ``progress`` stays the actuals an engineer
    # records - what ``field.log_event`` and the coaching tools write or journal - so an
    # engineer who asks what the dialog currently says lands on ``progress_state`` and
    # one who asks for the table lands on ``tracking_view``. How much each half of the
    # annotation carries was measured, not assumed: deleting the two ``_concept`` entries
    # turns twelve of the family's routing tests red, while deleting both hints changes
    # only the Arabic and German progress sentences, because the description words reach
    # the same alias index by another path. The hint stays off ``data_date`` on purpose:
    # that day is one field of this row, and the project already has
    # ``project.data_date.read`` for the sentence that asks for it alone.
    "progress.read": ("read", ("progress_state",)),
    "project.comparison": ("compare", ("scenario", "baseline", "cost", "project")),
    "project.plan.create": ("create", ("project", "wbs", "calendar")),
    "relationship.create": ("create", ("relationship", "predecessor", "successor", "lag")),
    "relationship.delete": ("delete", ("relationship",)),
    "relationship.update": ("update", ("relationship", "lag", "predecessor", "successor")),
    "resource.assignment.create": ("assign", ("assignment", "resource", "activity", "role")),
    "resource.capacity": ("read", ("resource", "resource_units", "resource_availability")),
    "resource.check_availability": (
        "analyze",
        ("resource", "resource_units", "working_day", "resource_availability"),
    ),
    "resource.leveling": ("analyze", ("leveling", "resource")),
    "risk.identify": ("analyze", ("risk",)),
    "risk.register_read": ("read", ("risk",)),
    # Only the noun the reflection flow is named by: the assistant never merges, so a
    # "merge this" request must not be routed to a tool that can only read the blockers.
    "scenario.read_reflection": ("read", ("reflection",)),
    "scenario.simulate_impact": ("simulate", ("scenario", "duration", "critical_path")),
    "schedule.critical_path": ("analyze", ("critical_path", "float_total")),
    # The comparison reads answer from the Comparisons window's service, so their subject word is
    # the grid rather than the link: ``scenario.read_reflection`` keeps any sentence that asks what
    # a reflection *is*, and ``project.comparison`` keeps one that asks how two projects or a
    # baseline differ. The verb is the existing ``compare`` cue, and no id-segment fallback is
    # added for it: ``compare`` is also the last segment of ``procurement.bid_compare``, so a
    # segment mapping would hand a bid sentence the schedule grid for free.
    "schedule.compare": ("compare", ("schedule_difference",)),
    # The write half of the same family, annotated with the verb its own registry action answers
    # with: ``_VERB_OF_REGISTRY_ACTION`` maps ``create`` to ``create``, so the hint cannot promise
    # a sentence a grant layer would refuse. No calculation verb is hinted here -- the subject word
    # does the work, because every calculation word in this table belongs to ``analyze``, which is
    # the read-side cue the durable run must not borrow.
    "schedule.calculate": ("create", ("schedule_run",)),
    "schedule.health_summary": ("analyze", ("critical_path", "progress", "risk", "float_total")),
    "team.briefing_prepare": ("read", ("progress", "role", "activity")),
    "team.collaboration_roster": ("read", ("role", "resource")),
    "team.task_read": ("read", ("activity", "assignment", "role")),
    # The tracking view's own subject word comes from two places at once - this hint and the
    # ``tracking`` segment fallback below - which is why deleting either one alone leaves every
    # sentence where it was. Deleting both is the measured control: a bare "tracking" then answers
    # NO_MATCH and "what does the tracking table say" turns into an ambiguity between the pair. The
    # float and percent columns deliberately are not hinted here: ``schedule.critical_path`` and
    # ``schedule.health_summary`` already answer a float question, and a third hint on the same
    # concept would turn two honest clarifications into three without deciding anything.
    "tracking.read": ("read", ("tracking_view",)),
    "wbs.tree": ("read", ("wbs", "project")),
    # One subject word, not two. ``activity.read`` owns ``activity_table`` because that
    # sentence asks for stored rows; this one asks what the grid is configured to show and what
    # it calculated, which is the ``workspace_view`` concept. The word is also reachable through
    # the description fallback, so the measured control for this row is the joint mutant - hint
    # removed *and* concept removed - which is what the routing suite asserts.
    "workspace.read": ("read", ("workspace_view",)),
}

# Concepts a registered id is *about* although its own name does not spell them.
#
# The scorer has one weight that separates "this command is the thing" from "this command mentions
# the thing": :func:`_subject_concepts` grants +6 on top of a concept's +4 when the concept is what
# the id's name states. For nearly every id the name is the noun (``wbs.tree``, ``resource.capacity``,
# ``activity.create``), and this table is empty for them. ``cost.read`` is the mounted exception:
# Help G57529-01 page 32 calls the surface Expenses and its id segment is ``cost`` -- the concept
# ``baseline.capture``, ``baseline.variance``, ``evm.summary``, ``procurement.bid_compare`` and
# ``project.comparison`` share. So the id's name points at the shared concept while the family's own
# noun (``expense``, the one TOOL_HINTS above hands it) sat outside the subject set.
#
# Measured on the live 22-id registry on 2026-12-22, with the hint and concept in place and this row
# absent, "what are the project expenses?" scored 20 for ``cost.read`` and 20 for ``activity.read``,
# ``resource.capacity``, ``schedule.compare`` and ``schedule.health_summary`` -- every one of those
# four reaching 20 from the near-universal word "project" plus the read verb, with no noun of their
# own in the sentence. AMBIGUITY_MARGIN is 2, so eight of the ten languages asked for a clarification
# and only Arabic and German, whose word for "project" the declension left unmatched, resolved. With
# this row ``cost.read`` scores 26 on the strength of the noun the user actually typed, and no rival
# loses a point: the table only ever adds a subject, and only for the ids it names.
#
# Deleting this entry is the mutant the family's routing test asserts against.
TOOL_SUBJECTS: Final[Mapping[str, tuple[str, ...]]] = {
    "cost.read": ("expense",),
    # The same rule in the other direction, and it is a repair rather than an extension: mounting
    # ``cost.read`` gives the shared ``cost`` concept a subject owner for the first time, which took
    # "what is the cost performance index?" off ``evm.summary`` (26 to 24) - the read that computes
    # the index, cites it as ``cpi`` in its own envelope, and had answered that sentence since the
    # earned-value slice. ``cpi`` and ``spi`` are what that service returns, so naming either is
    # naming what this command is about; the abbreviations go to the same concept through
    # ``concepts.py`` and are not repeated here.
    "evm.summary": ("cpi", "spi"),
    # The availability read is the only registered tool whose output carries the
    # ``overallocated`` field, so naming overallocation is naming what this command answers.
    # Measured on the live registry on 2026-12-30: with the ``overallocated`` spelling in the
    # ``resource_availability`` vocabulary and this row absent, "which resources are
    # overallocated?" scored 29 for ``resource.capacity`` -- whose own TOOL_HINTS row lends it
    # the concept -- and 29 for ``resource.check_availability``, and the runnable-unique rule
    # then silently ran the gap-free capacity profile instead of asking the availability read
    # its start/end-date question. With this row the availability read scores 35 alone and the
    # sentence reaches its own MISSING_PARAMETERS question.
    #
    # Deleting this entry is the mutant the released leg's routing test asserts against.
    "resource.check_availability": ("resource_availability",),
}

# Fallback for a registered tool that carries no hint above: a tool-id segment or
# a description word, mapped to the vocabulary this engine already owns.
SEGMENT_VERBS: Final[Mapping[str, str]] = {
    "add": "create",
    "assign": "assign",
    "attach": "assign",
    "cancel": "delete",
    "capture": "create",
    "check": "analyze",
    "checks": "analyze",
    "compare": "compare",
    "create": "create",
    "delete": "delete",
    "detach": "assign",
    "draft": "create",
    "export": "export",
    "get": "read",
    "health": "analyze",
    "identify": "analyze",
    "leveling": "analyze",
    "list": "read",
    "log": "create",
    "plan": "create",
    "prepare": "create",
    "read": "read",
    "record": "create",
    "remove": "delete",
    "run": "analyze",
    "set": "update",
    "show": "read",
    "sim": "simulate",
    "simulate": "simulate",
    "start": "create",
    "summary": "analyze",
    "tree": "read",
    "update": "update",
    "variance": "analyze",
}

SEGMENT_CONCEPTS: Final[Mapping[str, str]] = {
    "activity": "activity",
    "activities": "activity",
    "assignment": "assignment",
    "baseline": "baseline",
    "bid": "bid",
    "bids": "bid",
    "briefing": "progress",
    "calendar": "calendar",
    "change": "change_order",
    "coaching": "progress",
    "collaboration": "role",
    "comparison": "scenario",
    "compliance": "compliance",
    "cost": "cost",
    "critical": "critical_path",
    "data": "data_date",
    "date": "data_date",
    "dependency": "relationship",
    "duration": "duration",
    "eps": "eps",
    "evm": "earned_value",
    "export": "export_data",
    "field": "progress",
    "global": "activity",
    "import": "import_data",
    "lag": "lag",
    "leveling": "leveling",
    "management": "report",
    "milestone": "milestone",
    "plan": "project",
    "progress": "progress",
    "project": "project",
    "procurement": "bid",
    "relationship": "relationship",
    "report": "report",
    "resource": "resource",
    "risk": "risk",
    "roster": "role",
    "scenario": "scenario",
    "schedule": "critical_path",
    "session": "progress",
    "slack": "float_total",
    "task": "activity",
    "team": "role",
    "training": "progress",
    # Only ``tracking.read`` carries this segment. It repeats the hint above on purpose: the two
    # cover each other, so removing one leaves the family's sentences untouched and removing both
    # is what makes a bare "tracking" unanswerable - which ``test_a_bare_surface_word_reaches_the_tool_that_reads_it``
    # then pins. No other command's signature moves, because no other tool is named tracking.
    "tracking": "tracking_view",
    "wbs": "wbs",
    "working": "working_day",
}

CLARIFICATION_CODES: Final[tuple[str, ...]] = (
    "NO_MATCH",
    "AMBIGUOUS",
    "MISSING_PARAMETERS",
    "INVALID_PARAMETER",
    "NO_REGISTERED_COMMANDS",
    "CAPABILITIES",
)

_CLARIFICATION_TEXT: Final[Mapping[str, Mapping[str, str]]] = {
    "NO_MATCH": {
        "fa": "نتوانستم این درخواست را به هیچ فرمان ثبت‌شدهٔ CUBI نگاشت کنم. "
              "لطفاً با واژه‌های دیگری بنویسید یا یکی از فرمان‌های موجود را نام ببرید.",
        "en": "I could not match this request to any registered CUBI command. "
              "Please rephrase it, or name one of the available commands.",
        "ar": "لم أستطع مطابقة هذا الطلب مع أي أمر مسجّل في CUBI. "
              "يرجى إعادة صياغته أو ذكر أحد الأوامر المتاحة.",
        "tr": "Bu isteği kayıtlı hiçbir CUBI komutuyla eşleştiremedim. "
              "Lütfen farklı kelimelerle yazın ya da kullanılabilir bir komutu adlandırın.",
        "fr": "Je n'ai pu associer cette demande à aucune commande CUBI enregistrée. "
              "Veuillez la reformuler ou nommer une commande disponible.",
        "de": "Ich konnte diese Anfrage keiner registrierten CUBI-Anweisung zuordnen. "
              "Bitte formulieren Sie sie um oder nennen Sie eine verfügbare Anweisung.",
        "es": "No pude asociar esta solicitud con ningún comando registrado de CUBI. "
              "Vuelva a redactarla o nombre un comando disponible.",
        "ru": "Не удалось сопоставить этот запрос ни с одной зарегистрированной командой CUBI. "
              "Переформулируйте запрос или назовите доступную команду.",
        "zh": "无法把这条请求对应到任何已登记的 CUBI 命令。请换一种说法，或指出一条可用命令。",
        "hi": "इस अनुरोध को किसी पंजीकृत CUBI कमांड से मिलाया नहीं जा सका। "
              "कृपया इसे दूसरे शब्दों में लिखें या उपलब्ध कमांड में से एक बताएं।",
    },
    "AMBIGUOUS": {
        "fa": "این درخواست با چند فرمان هم‌معنا بود. لطفاً بگویید کدام‌یک مدنظر شماست: {options}.",
        "en": "This request matches several commands. Please tell me which one you want: {options}.",
        "ar": "هذا الطلب يتوافق مع عدة أوامر. يرجى تحديد أيها تقصد: {options}.",
        "tr": "Bu istek birden fazla komutla eşleşiyor. Hangisini istediğinizi belirtin: {options}.",
        "fr": "Cette demande correspond à plusieurs commandes. Précisez laquelle vous voulez : {options}.",
        "de": "Diese Anfrage passt zu mehreren Anweisungen. Bitte sagen Sie, welche Sie meinen: {options}.",
        "es": "Esta solicitud coincide con varios comandos. Indique cuál quiere usar: {options}.",
        "ru": "Этот запрос подходит к нескольким командам. Уточните, какая вам нужна: {options}.",
        "zh": "这条请求匹配到多个命令。请说明您要用哪一个：{options}。",
        "hi": "यह अनुरोध कई कमांडों से मेल खाता है। कृपया बताएं कि आपको कौन-सा चाहिए: {options}।",
    },
    "MISSING_PARAMETERS": {
        "fa": "برای اجرای فرمان {command} به اطلاعات بیشتری نیاز دارم. "
              "لطفاً مقدار این پارامترها را بفرمایید: {missing}.",
        "en": "I need more information to run {command}. Please provide these parameters: {missing}.",
        "ar": "أحتاج إلى معلومات إضافية لتنفيذ الأمر {command}. يرجى توفير هذه المعلمات: {missing}.",
        "tr": "{command} komutunu çalıştırmak için ek bilgiye ihtiyacım var. "
             "Şu parametreleri verin: {missing}.",
        "fr": "J'ai besoin d'informations supplémentaires pour exécuter {command}. "
             "Veuillez fournir ces paramètres : {missing}.",
        "de": "Für die Anweisung {command} brauche ich weitere Angaben. "
             "Bitte nennen Sie diese Parameter: {missing}.",
        "es": "Necesito más información para ejecutar {command}. "
             "Proporcione estos parámetros: {missing}.",
        "ru": "Для выполнения команды {command} нужна дополнительная информация. "
             "Укажите эти параметры: {missing}.",
        "zh": "执行 {command} 还需要更多信息。请提供这些参数：{missing}。",
        "hi": "{command} चलाने के लिए अतिरिक्त जानकारी चाहिए। "
             "कृपया ये प्राचल दीजिए: {missing}।",
    },
    "INVALID_PARAMETER": {
        "fa": "مقدار «{name}» برای فرمان {command} معتبر نیست: {reason}. "
              "لطفاً مقدار دیگری وارد کنید.",
        "en": "The value for {name} is not valid for {command}: {reason}. "
             "Please enter a different value.",
        "ar": "القيمة «{name}» غير صالحة للأمر {command}: {reason}. يرجى إدخال قيمة أخرى.",
        "tr": "«{name}» değeri {command} komutu için geçerli değil: {reason}. "
             "Lütfen başka bir değer girin.",
        "fr": "La valeur de « {name} » n'est pas valide pour {command} : {reason}. "
             "Veuillez saisir une autre valeur.",
        "de": "Der Wert für {name} ist für die Anweisung {command} nicht gültig: {reason}. "
             "Bitte geben Sie einen anderen Wert ein.",
        "es": "El valor de {name} no es válido para {command}: {reason}. "
             "Introduzca otro valor.",
        "ru": "Значение {name} недопустимо для команды {command}: {reason}. "
             "Введите другое значение.",
        "zh": "{name} 的值对命令 {command} 无效：{reason}。请输入其他值。",
        "hi": "{name} का मान कमांड {command} के लिए मान्य नहीं है: {reason}. "
             "कृपया दूसरा मान दर्ज करें।",
    },
    "NO_REGISTERED_COMMANDS": {
        "fa": "هیچ فرمانی در CUBI ثبت نشده است، بنابراین نمی‌توانم درخواستی را اجرا کنم.",
        "en": "No commands are registered in CUBI, so there is nothing I can run.",
        "ar": "لا توجد أوامر مسجّلة في CUBI، لذلك لا يوجد ما يمكنني تنفيذه.",
        "tr": "CUBI'de kayıtlı komut yok, bu yüzden çalıştırabileceğim bir şey yok.",
        "fr": "Aucune commande n'est enregistrée dans CUBI, je ne peux donc rien exécuter.",
        "de": "In CUBI ist keine Anweisung registriert, daher kann ich nichts ausführen.",
        "es": "No hay comandos registrados en CUBI, así que no puedo ejecutar nada.",
        "ru": "В CUBI не зарегистрировано ни одной команды, поэтому мне нечего выполнять.",
        "zh": "CUBI 中没有登记任何命令，因此我没有可执行的操作。",
        "hi": "CUBI में कोई कमांड पंजीकृत नहीं है, इसलिए मैं कुछ भी नहीं चला सकता।",
    },
    # «What can you do?» is answered from the live registry, so this sentence is the
    # assistant's honest account of its own reach: every command registered right now,
    # which is also what a newly added tool becomes discoverable through.
    "CAPABILITIES": {
        "fa": "من می‌توانم این فرمان‌های ثبت‌شدهٔ CUBI را اجرا کنم: {options}.",
        "en": "I can work with these registered CUBI commands: {options}.",
        "ar": "أستطيع العمل مع هذه الأوامر المسجّلة في CUBI: {options}.",
        "tr": "Bu kayıtlı CUBI komutlarıyla çalışabilirim: {options}.",
        "fr": "Je peux traiter ces commandes CUBI enregistrées : {options}.",
        "de": "Ich kann mit diesen registrierten CUBI-Anweisungen arbeiten: {options}.",
        "es": "Puedo trabajar con estos comandos registrados de CUBI: {options}.",
        "ru": "Я могу работать с этими зарегистрированными командами CUBI: {options}.",
        "zh": "我可以处理这些已登记的 CUBI 命令：{options}。",
        "hi": "मैं इन पंजीकृत CUBI कमांडों के साथ काम कर सकता हूँ: {options}।",
    },
}


@dataclass(frozen=True)
class ToolSignature:
    """What a registered tool is about, as far as this engine can tell."""

    tool_name: str
    action: str
    verbs: frozenset[str]
    concepts: frozenset[str]
    tokens: frozenset[str] = field(default_factory=frozenset)


def _folded_terms(terms: Sequence[str]) -> set[str]:
    return {fold_term(term) for term in terms if isinstance(term, str) and term.strip()}


_ARABIC_ARTICLE: Final[str] = "ال"


def _dearticoled(spelling: str) -> str:
    """``المسار الحرج`` with the definite article dropped from each word.

    A terse request writes the concept without the article a glossary spells it
    with; the remainder must stay long enough to be a word on its own.
    """

    parts: list[str] = []
    for word in spelling.split():
        if not word.startswith(_ARABIC_ARTICLE):
            parts.append(word)
            continue
        rest = word[len(_ARABIC_ARTICLE) :]
        parts.append(rest if len(rest) >= 3 else word)
    return " ".join(parts)


def _build_term_index() -> dict[str, tuple[tuple[str, str, bool], ...]]:
    """Every indexed spelling, with a second key for the article-less Arabic form.

    The terminology table remains the only source: this adds keys, never terms.
    """

    index: dict[str, set[tuple[str, str, bool]]] = {}
    for spelling in term_spellings():
        entries = lookup_term(spelling)
        keys = {spelling}
        if any(language == "ar" for _concept, language, _exact in entries):
            keys.add(_dearticoled(spelling))
        for key in keys:
            index.setdefault(key, set()).update(entries)
    return {key: tuple(sorted(values)) for key, values in sorted(index.items())}


# The terminology table is folded once, here, so a request word and an indexed
# spelling are always compared in the same writing system.
_TERM_ENTRIES: Final[Mapping[str, tuple[tuple[str, str, bool], ...]]] = _build_term_index()


def _build_part_index() -> dict[str, tuple[tuple[str, str, bool], ...]]:
    """Index the words of multi-word spellings.

    ``característica crítica`` and ``kritischer pfad`` are two words in the table
    and one concept in a sentence: a request that uses an inflected form of one
    half must still find the concept.
    """

    parts: dict[str, set[tuple[str, str, bool]]] = {}
    for spelling, entries in _TERM_ENTRIES.items():
        if " " not in spelling:
            continue
        for part in spelling.split():
            if len(part) >= 3:
                parts.setdefault(part, set()).update(entries)
    return {part: tuple(sorted(entries)) for part, entries in parts.items()}


_TERM_PARTS: Final[Mapping[str, tuple[tuple[str, str, bool], ...]]] = _build_part_index()

# Han script is written without spaces, so «关键路径是什么» is one token and never
# equals the indexed spelling «关键路径». These spellings are looked for *inside* a
# token instead, longest first so the specific concept wins over its own parts.
_HAN_PATTERN: Final[re.Pattern[str]] = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_HAN_TERMS: Final[tuple[tuple[str, tuple[tuple[str, str, bool], ...]], ...]] = tuple(
    sorted(
        (
            (spelling, entries)
            for spelling, entries in _TERM_ENTRIES.items()
            if " " not in spelling and len(spelling) >= 2 and _HAN_PATTERN.search(spelling)
        ),
        key=lambda item: (-len(item[0]), item[0]),
    )
)

_ACTION_VOCABULARY: Final[Mapping[str, Mapping[str, frozenset[str]]]] = {
    action: {
        language: frozenset(term for term in _folded_terms(terms) if " " not in term)
        for language, terms in terms_by_language.items()
    }
    for action, terms_by_language in ACTION_TERMS.items()
}

_ALL_ACTION_TERMS: Final[frozenset[str]] = frozenset(
    term
    for by_language in _ACTION_VOCABULARY.values()
    for terms in by_language.values()
    for term in terms
)

_FUZZY_ALPHABET: Final[tuple[str, ...]] = tuple(
    sorted({*_TERM_ENTRIES, *_TERM_PARTS, *_ALL_ACTION_TERMS})
)


def _alphabet_by_language() -> dict[str, tuple[str, ...]]:
    """The indexed spellings of one language, for typo tolerance inside that language.

    ``morgen`` sits one edit away from the Spanish ``margen`` while meaning
    tomorrow: repairing a German request into a Spanish term invents a concept the
    user never named, so a language-scoped request is only corrected inside itself.
    """

    pools: dict[str, set[str]] = {}
    for index in (_TERM_ENTRIES, _TERM_PARTS):
        for spelling, entries in index.items():
            for _concept_id, language, _exact in entries:
                pools.setdefault(language, set()).add(spelling)
    return {language: tuple(sorted(values)) for language, values in pools.items()}


_ALPHABET_BY_LANGUAGE: Final[Mapping[str, tuple[str, ...]]] = _alphabet_by_language()

_PERSIAN_SUFFIXES: Final[tuple[str, ...]] = ("هاي", "ها", "ترين", "تر")

# Agglutinative endings a request puts on a noun it names: Turkish writes
# ``etkinliğini`` for the activity the table spells ``etkinlik``. The peel only
# produces candidates; a candidate still has to be an indexed spelling, so this can
# recover a stem but can never invent a concept.
_AGGLUTINATIVE_SUFFIXES: Final[tuple[str, ...]] = (
    "ların",
    "lerin",
    "lar",
    "ler",
    "nın",
    "nin",
    "nun",
    "nün",
    "nı",
    "ni",
    "nu",
    "nü",
    "ın",
    "in",
    "un",
    "ün",
    "yla",
    "yle",
    "nden",
    "ndan",
    "ten",
    "tan",
    "den",
    "dan",
    "nde",
    "nda",
    "cı",
    "ci",
    "cu",
    "cü",
    "lı",
    "li",
    "lu",
    "lü",
    "sı",
    "si",
    "su",
    "sü",
    "yı",
    "yi",
    "yu",
    "yü",
    "ı",
    "i",
    "u",
    "ü",
    "a",
    "e",
)
_MAX_SUFFIX_PEELS: Final[int] = 3


def _suffix_forms(word: str) -> tuple[str, ...]:
    """Spellings ``word`` may stand for once inflectional endings are removed.

    The table lists «پروژه‌ها» and a user writes «پروژه»; both directions need to
    meet. Only a real suffix is removed, and only when the remainder is long enough
    to be a term on its own, so a peel proposes candidates and never a concept.
    """

    stripped: list[str] = []
    for suffix in _PERSIAN_SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            stripped.append(word[: -len(suffix)])
    current = word
    for _ in range(_MAX_SUFFIX_PEELS):
        tail = next(
            (
                suffix
                for suffix in _AGGLUTINATIVE_SUFFIXES
                if current.endswith(suffix) and len(current) - len(suffix) >= 4
            ),
            None,
        )
        if tail is None:
            break
        current = current[: -len(tail)]
        stripped.append(current)
    # Turkish consonant alternation: a stem ending in k is written with ğ once a
    # suffix attaches, so ``etkinlik`` survives in ``etkinliği`` only as ``etkinliğ``.
    # The hard form is offered back so the peel can reach the spelling in the table.
    for form in tuple(stripped):
        if form.endswith("ğ"):
            stripped.append(form[:-1] + "k")
    return tuple(dict.fromkeys(stripped))


def term_matches(word: object) -> tuple[tuple[str, str, bool], ...]:
    """Concepts named by one folded word: whole term first, then term halves."""

    if not isinstance(word, str):
        return ()
    folded = fold_term(word)
    found = list(_TERM_ENTRIES.get(folded, ()))
    if not found:
        for suffix_form in _suffix_forms(folded):
            found.extend(_TERM_ENTRIES.get(suffix_form, ()))
            found.extend(_TERM_PARTS.get(suffix_form, ()))
    if not found:
        found.extend(_TERM_PARTS.get(folded, ()))
    if not found and _HAN_PATTERN.search(folded):
        found.extend(
            entry
            for spelling, entries in _HAN_TERMS
            if len(spelling) <= len(folded) and spelling in folded
            for entry in entries
        )
    return tuple(dict.fromkeys(found))


def fuzzy_term(word: object, *, alphabet: Sequence[str] | None = None) -> tuple[str, int] | None:
    """The closest indexed spelling to ``word``, and how far away it is."""

    if not isinstance(word, str):
        return None
    folded = fold_term(word)
    if len(folded) < 4 or folded in _TERM_ENTRIES:
        return None
    hit = closest(folded, _FUZZY_ALPHABET if alphabet is None else alphabet)
    if hit is None or hit.candidate == folded:
        return None
    return hit.candidate, 0 if hit.prefix else hit.distance


def action_scores(words: Sequence[str], *, language: str | None = None) -> dict[str, int]:
    """How strongly each user verb is present in ``words``.

    A verb word written in the language of the request is worth three, one written
    in another of the ten is worth two (mixed-language requests are normal here),
    and a near miss is worth at most two — so a mistyped verb still routes but
    never outranks a correct one.
    """

    forms = [fold_term(word) for word in words if isinstance(word, str)]
    forms = [form for form in forms if form and " " not in form]
    if not forms:
        return {}
    vocabulary = next(iter(_ACTION_VOCABULARY.values()))
    primary = language if language in vocabulary else "en"
    scores: dict[str, int] = {}
    for action, by_language in _ACTION_VOCABULARY.items():
        own = by_language.get(primary, frozenset())
        others = frozenset().union(*(terms for name, terms in by_language.items() if name != primary))
        hits = 0
        for form in forms:
            if form in own:
                hits = max(hits, 3)
                continue
            if form in others:
                hits = max(hits, 2)
                continue
            if len(form) < 5:
                continue
            near = fuzzy_term(form)
            if near is None:
                continue
            candidate, distance = near
            if candidate in own:
                hits = max(hits, 2 if distance <= 1 else 1)
            elif candidate in others and distance <= 1:
                # A near miss in *another* language counts only as a typo would: two
                # edits away is a different word, and English "about" is not the French
                # verb "ajoute" — scoring it as one turns a nonsense request into a
                # mutation candidate.
                hits = max(hits, 1)
        if hits:
            scores[action] = hits
    return scores


def concept_hits(
    words: Sequence[str], *, fuzzy: bool = True, language: str | None = None
) -> tuple[ConceptHit, ...]:
    """Concepts named by ``words``, trying phrases before single words.

    Multi-word localized terms (``critical path``, ``متر مربع``) only match as a
    phrase, so bigrams and trigrams are looked up first; a single word is fuzzied
    only when nothing matched it exactly, and — when a language is given — only
    against that language's own spellings.
    """

    ordered = [fold_term(word) for word in words if isinstance(word, str)]
    ordered = [word for word in ordered if word and " " not in word]
    phrases = list(ordered)
    for size in (2, 3):
        phrases.extend(
            " ".join(ordered[start : start + size])
            for start in range(len(ordered) - size + 1)
        )
    hits: dict[str, ConceptHit] = {}
    for phrase in phrases:
        whole = phrase in _TERM_ENTRIES
        found = _TERM_ENTRIES.get(phrase, ()) if whole else term_matches(phrase)
        forms = () if whole else _suffix_forms(phrase)
        for concept_id, language, _exact in found:
            previous = hits.get(concept_id)
            if previous is not None and previous.exact:
                continue
            # A peel only counts when it lands on a whole indexed spelling — the
            # recovered head word — never on a compound half or a fuzzy edit.
            peeled = any(
                entry[0] == concept_id
                for form in forms
                for entry in _TERM_ENTRIES.get(form, ())
            )
            if previous is not None and previous.peeled and not peeled:
                continue
            hits[concept_id] = ConceptHit(concept_id, language, phrase, whole, peeled)
    if not fuzzy:
        return tuple(hits.values())
    alphabet = _ALPHABET_BY_LANGUAGE.get(language or "") or _FUZZY_ALPHABET
    for word in ordered:
        if term_matches(word):
            continue
        near = fuzzy_term(word, alphabet=alphabet)
        if near is None:
            continue
        candidate, distance = near
        if distance > 1:
            # Two edits is a different word, not a misspelling: ``under`` is close
            # to ``index`` on paper and unrelated in a request.
            continue
        for concept_id, language, _exact in term_matches(candidate):
            hits.setdefault(concept_id, ConceptHit(concept_id, language, candidate, False))
    return tuple(hits.values())


_VERB_OF_REGISTRY_ACTION: Final[Mapping[str, str]] = {
    "create": "create",
    "read": "read",
    "update": "update",
    "delete": "delete",
    "write": "update",
    "execute": "approve",
}


def tool_signature(definition: object) -> ToolSignature:
    """Annotate one registered tool from the live registry entry it came with."""

    tool_name = str(getattr(definition, "tool_name", "") or "").strip().lower()
    action = str(getattr(definition, "action", "") or "").strip().lower()
    domain = str(getattr(definition, "resource_domain", "") or "").strip().lower()
    description = str(getattr(definition, "description", "") or "")
    hint = TOOL_HINTS.get(tool_name)
    segments = [part for part in tool_name.replace("/", ".").split(".") if part]
    tokens = {part.lower() for part in segments}
    tokens.update(domain.replace("_", " ").split())
    for word in description.replace("/", " ").replace(",", " ").split():
        folded = word.strip(".;:()").lower()
        if len(folded) > 2:
            tokens.add(folded)
    concepts: set[str] = set()
    verbs: set[str] = set()
    if hint is not None:
        verbs.add(hint[0])
        concepts.update(hint[1])
    # A sentence the assistant proposes as a durable run must answer a verb the tool actually
    # performs, not one its documentation happens to use. ``expense.create`` describes itself as
    # writing a row ``and reading it back``; those words were lending the write a ``read`` verb, so
    # a Persian ``نشان بده`` sentence that only asks to show the register reached the write tool
    # anyway -- measured on the preview composition, where the expense writes are mounted, on
    # 2026-12-30. Description and domain words still lend concepts and scoring tokens to every
    # tool; for a tool behind human approval they no longer lend verbs. The id's own segments and
    # the registry action remain, because both are the contract, not the prose.
    lends_verbs_from_prose = not bool(getattr(definition, "requires_human_approval", False))
    for segment in segments + sorted(tokens):
        verb = SEGMENT_VERBS.get(segment)
        if verb and (lends_verbs_from_prose or segment in segments):
            verbs.add(verb)
        concept = SEGMENT_CONCEPTS.get(segment)
        if concept:
            concepts.add(concept)
        for entry in lookup_term(segment):
            concepts.add(entry[0])
    verbs.add(_VERB_OF_REGISTRY_ACTION.get(action, "read"))
    return ToolSignature(
        tool_name=tool_name,
        action=action,
        verbs=frozenset(verbs),
        concepts=frozenset(concepts),
        tokens=frozenset(tokens),
    )


def clarify(code: object, language: object, **values: object) -> str:
    """A clarification in the language the user wrote, or English when unknown."""

    key = str(code or "").strip().upper()
    template = _CLARIFICATION_TEXT.get(key)
    if template is None:
        raise KeyError(f"INTELLIGENCE_CLARIFICATION_UNKNOWN:{key}")
    tag = str(language or "").strip().lower()
    text = template.get(tag) or template["en"]
    for name, value in values.items():
        text = text.replace("{" + name + "}", "" if value is None else str(value))
    return text


def clarification_languages(code: object) -> tuple[str, ...]:
    key = str(code or "").strip().upper()
    return tuple(_CLARIFICATION_TEXT.get(key, {}))


def indexed_terms() -> tuple[str, ...]:
    """Every folded spelling the vocabulary can match, for footprint reporting."""

    return tuple(sorted(_TERM_ENTRIES))


def lexicon_digest() -> str:
    """Digest of the verb/tool vocabulary, so a wording change is visible."""

    return canonical_digest(
        {
            "actions": {
                action: {lang: sorted(terms) for lang, terms in sorted(verbs.items())}
                for action, verbs in sorted(ACTION_TERMS.items())
            },
            "registry_actions": {k: sorted(v) for k, v in sorted(REGISTRY_ACTIONS.items())},
            "tool_hints": {k: [v[0], sorted(v[1])] for k, v in sorted(TOOL_HINTS.items())},
            # A subject row routes as strongly as a hint row (+6 on top of the concept's +4), so a
            # change here is a wording change of exactly the kind this digest exists to make visible.
            "tool_subjects": {k: sorted(v) for k, v in sorted(TOOL_SUBJECTS.items())},
            "clarifications": {
                code: {lang: text for lang, text in sorted(rows.items())}
                for code, rows in sorted(_CLARIFICATION_TEXT.items())
            },
        }
    )


__all__ = [
    "ACTIONS",
    "ACTION_TERMS",
    "CLARIFICATION_CODES",
    "REGISTRY_ACTIONS",
    "SEGMENT_CONCEPTS",
    "SEGMENT_VERBS",
    "TOOL_HINTS",
    "TOOL_SUBJECTS",
    "ToolSignature",
    "action_scores",
    "clarification_languages",
    "clarify",
    "concept_hits",
    "fuzzy_term",
    "indexed_terms",
    "lexicon_digest",
    "term_matches",
    "tool_signature",
]

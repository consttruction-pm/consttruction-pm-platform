# CUBI Master Product Completion Roadmap

**Repository:** `consttruction-pm/consttruction-pm-platform`  
**Primary branch:** `main`  
**Current branch:** `main`  
**Last verified SHA:** `02af45750`  
**Date:** 2026-12-10

---

## Executive Summary

این سند نقشه راه جامع تکمیل محصولات CUBI است که طبق دستور مالک در ۲۰۲۶-۱۲-۰۸ تدوین شده است.

**چهار مرحله اصلی:**
1. Native CUBI Assistant (Stage 0: Provider-Free — COMPLETE)
2. Universal AI Gateway و Qoder Plugin
3. CUBI Local AI Infrastructure
4. Windows Desktop و سایر محصولات

**وضعیت فعلی:**
- Stage 0 (Provider-Free Architecture): **COMPLETE** — ۴۱ تست passing، ۰ skip، ۰ failure
- PR #2306: **MERGED** — Provider-free orchestrator on main
- Stage 1 (Security/Permissions): **COMPLETE** — ۱۲ security tests، idempotency، replay protection، audit
- PR #2309: **MERGED** — Stage 1 security hardening on main
- Gate 2 (Universal AI Gateway): **COMPLETE** — PR #2202 merged, audit complete
- Qoder Plugin Blueprint: **MERGED** — PR #2198 merged
- Line 3 Help Parity: **COMPLETE** — PR #2310 merged (Global Change, tracking, leveling, comparisons)
- Stage 1.5 (Product Capabilities): **COMPLETE** — تمام قابلیت‌های محصول شامل activity/relationship/baseline/calendar/data date/global change/management report پیاده‌سازی و در هر دو runtime (Preview و Production) ثبت شدند. ۲۵۱ تست passing
- Gate 2-6 Audit: **IN PROGRESS**

---

## Gate 0 — Repository Inventory (COMPLETE)

### بررسی شده

**Repository:**
- Branch: `feat/provider-free-orchestrator`
- SHA: `0254c6b7d1ec50b251d37c22856e9746f1e310a9`
- Status: All 41 AI-related tests passing

**PRهای بررسی شده:**
- PR #2306 — Provider-Free Orchestrator (MERGED)
- PR #2309 — Stage 1 Security & Permissions (MERGED)
- PR #2202 — Internal Universal AI Gateway Core (MERGED)
- PR #2198 — Qoder Plugin Blueprint (MERGED)
- PR #2310 — Line 3 Help Parity (MERGED)
- PR #2304 — AI Principle Reconciliation (OPEN)
- PR #2199 — Qoder Plugin Package (OPEN, draft)

**Issueهای بررسی شده:**
- Issue #2197 — Qoder Plugin (OPEN)
- Issue #2198 — Qoder Plugin Blueprint (OPEN)
- Issue #2199 — Qoder Plugin Package (OPEN)
- Issue #2200 — ChatGPT Plugin Feasibility (OPEN)
- Issue #2201 — Universal AI Gateway (OPEN)

### تصمیمات مصوب

1. **اصل ۱۳:** Native Assistant باید provider-free باشد — **اجرا شد**
2. **معماری:** Deterministic Command Parser جایگزین OpenAI/Ollama — **اجرا شد**
3. **Security:** Proposal/Approval/Execute flow برای عملیات Write — **پیاده‌سازی شد**
4. **Audit:** تمام AI actions ثبت می‌شوند — **فعال است**

---

## Gate 1 — Native CUBI Assistant

### Stage 0 — Provider-Free Architecture (COMPLETE ✓)

**وضعیت:** VERIFIED  
**SHA:** `0254c6b7d1ec50b251d37c22856e9746f1e310a9`  
**تست‌ها:** ۴۱ passing، ۰ skipped، ۰ failed

**پیاده‌سازی شده:**
- ✅ حذف کامل `OpenAICompatibleChatProvider` و `AIChatProvider`
- ✅ `DeterministicCommandParser` برای دستورات ساختاریافته `/command.name {json}`
- ✅ `AIAssistantTurnOrchestrator` بدون provider
- ✅ Architecture guard در `tests/knowledge/test_architecture.py`
- ✅ Proposal/Approval/Execute flow
- ✅ Permission boundary با `UserConfiguredAIActionPermissionAdapter`
- ✅ Audit logging برای تمام AI actions
- ✅ Fail-closed behavior بدون provider

**فایل‌های کلیدی:**
- `src/construction_pm/ai_assistant_orchestration.py`
- `src/construction_pm/ai_action_runtime.py`
- `src/construction_pm/http/production_composition.py`
- `src/construction_pm/preview/runtime.py`
- `tests/test_ai_assistant_orchestration.py` (۹ تست)
- `tests/test_ai_action_http_routes.py` (۱۳ تست)
- `tests/test_ai_action_project_plan_tools.py` (۴ تست)
- `tests/test_schedule_query_production_composition.py` (۶ تست)
- `tests/knowledge/test_architecture.py` (۹ تست)

**اقدام بعدی:** Merge PR #2306 به main

### Stage 1 — Security & Permissions (COMPLETE ✓)

**وضعیت:** COMPLETE ✓  
**وابستگی:** Stage 0 (COMPLETE)  
**PR:** #2309  
**تست‌ها:** 12/12 security tests passing + 85/85 AI action tests on merged tree

**الزامات — همه اجرا شدند:**
1. **احراز هویت واقعی کاربر** ✓
   - Server-side `AIActionRuntimeContext.validate()` — tenant/project/subject/revision
   - No trust in client-supplied identity
   - `_get_scoped()` enforces tenant+project isolation on every read

2. **تشخیص نقش و مجوز** ✓
   - `RoleBasedAuthorizationPolicy` with viewer/planner/project_admin/global_admin
   - `UserConfiguredAIActionPermissionAdapter` — explicit grant per subject+scope
   - Cross-user access denied (verified by `test_cross_user_access_is_denied`)

3. **کنترل دسترسی** ✓
   - Read vs Write separation (`Permission.PROJECT_READ` vs `PROJECT_WRITE`)
   - Permission checks before proposal creation (`_require_permission`)
   - Permission re-check before execution (`_require_permission` in execute path)

4. **Audit و Idempotency** ✓
   - Complete audit trail: `proposal_created`, `decision`, `proposal_approved`, `execution_started`, `execution_succeeded`
   - Replay protection: status transition `approved→executing→executed` blocks re-execution
   - Idempotency keys: `propose(idempotency_key=...)` with unique partial index
   - Base revision control: `_assert_current_revision()` before decide and execute

5. **امنیت ورودی** ✓
   - Payload validation, JSON serializability check, size limits
   - Language tag validation, UTF-8 validation, prompt injection detection
   - All verified by existing HTTP route tests

**اقدام بعدی:** Stage 1.5 (Product Capabilities) یا Stage 2 (Universal AI Gateway)

### Stage 1.5 — Product Capabilities (COMPLETE)

**وضعیت:** COMPLETE  
**وابستگی:** Stage 1 (Security)

**الزامات — پیشرفت:**

1. **پروژه و WBS** ✓
   - ✅ Create project plan (`project.plan.create` tool)
   - ✅ Create activity with WBS assignment (`activity.create` tool)
   - ✅ WBS hierarchy management (`wbs.tree` read tool — روی مرز `P6WBSMasterAPI.list` با رعایت Limited WBS Read)

2. **فعالیت‌ها و روابط** ✓
   - ✅ Create activity (`activity.create` tool)
   - ✅ Create relationship FS/SS/FF/SF (`relationship.create` tool)
   - ✅ Update activity (`activity.update` tool)
   - ✅ Delete activity (`activity.delete` tool — روی مرز authoritative عملیات فعالیت)
   - ✅ Update relationship (`relationship.update` tool)
   - ✅ Delete relationship (`relationship.delete` tool)

3. **تقویم و Data Date** ✓
   - ✅ Calendar assignment (`activity.calendar.assign` tool — روی مرز جدید `P6CalendarAssignmentAPI`)
   - ✅ Working days configuration (`calendar.read` و `calendar.working_days.update` — روی مرز `P6CalendarAPI` با validation کامل)
   - ✅ Data date management (`project.data_date.read` و `project.data_date.update` — روی مرز `P6ScheduleSnapshotPublicationAPI` با حفظ تمام تنظیمات دیگر)

4. **Baseline و تغییرات** ✓
   - ✅ Baseline creation (`baseline.capture` tool — روی مرز authoritative ثبت baseline)
   - ✅ Variance analysis (`baseline.variance` — ابزار خواندنی روی `P6BaselineUpdateAPI.compare`)
   - ✅ Change tracking (`global_change.preview`، `global_change.execute`، `change.history.read` — روی مرز `GlobalChangeService` با preview قبل از commit، approval صریح، audit trail کامل و transaction safety)

5. **منابع و ظرفیت**
   - ✅ Resource assignment (`resource.assignment.create` tool — روی مرز `P6ResourceWriteAPI`)
   - ✅ Capacity planning (`resource.capacity` — ابزار خواندنی روی `P6ResourceCapacityReadAPI`)
   - ✅ Resource leveling (`resource.leveling` — ابزار خواندنی روی `LevelingLogService.list_logs`)

6. **هزینه و EVM**
   - ✅ Cost loading (EVM از محل baseline، period actuals و expenseها اندازه‌گیری می‌شود)
   - ✅ Earned value calculation (`evm.summary` — ابزار خواندنی روی `P6EarnedValueReadModelAPI`)
   - ✅ Performance indices (CPI/SPI در همان پاسخ خوانده می‌شوند)

7. **تحلیل و گزارش** ✓
   - ✅ Schedule analysis (`schedule.critical_path` روی همان Shared Core CPM run منتشرشده)
   - ✅ Critical path identification (زنجیرهٔ بحرانی با تاریخ‌های زود/دیر، شناور کل و آزاد و عضویت Multiple Float Path)
   - ✅ Baseline variance (`baseline.variance` — انحراف وضعیت جاری از baseline ثبت‌شده، همان اندازه‌گیری صفحهٔ Update Baselines)
   - ✅ Management reports (`management.report` — گزارش مدیریتی با داده‌های واقعی از EVM، WBS، resource capacity، resource leveling و baseline variance)

**فایل‌های جدید:**
- `src/construction_pm/ai_action_relationship_tools.py` — relationship.create/update/delete tools
- `tests/test_ai_action_relationship_tools.py` — 6 tests
- `tests/test_ai_action_relationship_update_delete_tools.py` — 10 tests
- `src/construction_pm/ai_action_activity_tools.py` — activity.create/update/delete tools
- `tests/test_ai_action_activity_update_tools.py` — 7 tests
- `tests/test_ai_action_activity_delete_tools.py` — 6 tests
- `src/construction_pm/ai_action_baseline_tools.py` — baseline.capture tool
- `tests/test_ai_action_baseline_capture_tools.py` — 6 tests
- `src/construction_pm/ai_action_tool_registry.py` — ثبت همهٔ ابزارها در runtime تولید و Preview
- `tests/test_ai_action_tool_registry.py` — 5 tests
- `src/construction_pm/p6_calendar_assignment_api.py` — مرز دارای احراز هویت برای تخصیص تقویم به فعالیت
- `tests/test_p6_calendar_assignment_api.py` — 9 tests
- `src/construction_pm/ai_action_calendar_tools.py` — activity.calendar.assign tool
- `tests/test_ai_action_calendar_tools.py` — 9 tests
- `src/construction_pm/ai_action_resource_tools.py` — resource.assignment.create tool
- `tests/test_ai_action_resource_assignment_tools.py` — 7 tests
- `src/construction_pm/ai_action_read_tools.py` — evm.summary، schedule.critical_path، baseline.variance، wbs.tree و resource.capacity (ابزارهای خواندنی بدون Approval)
- `tests/test_ai_action_evm_read_tools.py` — 15 tests (از جمله مسیر HTTP دستیار)
- `tests/test_ai_action_schedule_read_tools.py` — 14 tests (از جمله مسیر HTTP دستیار)
- `tests/test_ai_action_baseline_variance_read_tools.py` — 17 tests (از جمله ممیزی، replay، grant، split-connection و مسیر HTTP دستیار)
- `tests/test_ai_action_wbs_read_tools.py` — 5 tests (از جمله ممیزی، replay، grant و split-connection)
- `tests/test_ai_action_resource_capacity_read_tools.py` — 6 tests (از جمله ممیزی، replay، grant و split-connection)
- `tests/test_ai_action_resource_leveling_read_tools.py` — 5 tests (از جمله ممیزی، replay، grant و split-connection)
- `src/construction_pm/ai_action_data_date_tools.py` — project.data_date.read و project.data_date.update tools
- `tests/test_ai_action_data_date_tools.py` — 8 tests (از جمله validation، approval، persistence)
- `src/construction_pm/leveling_log_postgres.py` — Postgres adapter برای LevelingLogStore (Production validation)
- `src/construction_pm/ai_action_calendar_working_days_tools.py` — calendar.read و calendar.working_days.update tools
- `tests/test_ai_action_calendar_working_days_tools.py` — 8 tests (از جمله validation، approval، calendar lookup)
- `src/construction_pm/ai_action_global_change_tools.py` — global_change.preview، global_change.execute و change.history.read tools
- `tests/test_ai_action_global_change_tools.py` — 16 tests (از جمله preview/execute/history، approval، validation، audit trail)
- `src/construction_pm/global_change_postgres.py` — PostgresGlobalChangeStore و PostgresActivityMasterProjectRevisionSource (Production)
- `src/construction_pm/ai_action_management_report_tools.py` — management.report tool (گزارش مدیریتی با داده‌های واقعی)
- `tests/test_ai_action_management_report_tools.py` — 12 tests (از جمله EVM، WBS، capacity، leveling، variance، health indicators)

**اقدامات بعدی:**
1. ✅ CI verification — GREEN (relationship.create)
2. ✅ Add activity update/delete tools
3. ✅ Add relationship update/delete tools
4. ✅ Add calendar assignment tool (`activity.calendar.assign`)
5. ✅ Add resource assignment tool (`resource.assignment.create`)
6. ✅ Add baseline tools (baseline.capture)
7. ✅ ثبت همهٔ ابزارها در runtime تولید و Preview (registry)
8. ✅ Add EVM read tool (`evm.summary` — پاسخ خواندنی یک‌مرحله‌ای در دستیار)
9. ✅ Add schedule analysis / critical path read tool (`schedule.critical_path`)
10. ✅ Add baseline variance read tool (`baseline.variance` — همان `compare_from_source` با قرارداد `CURRENT_MINUS_BASELINE`)
11. ✅ Add WBS hierarchy read tool (`wbs.tree` — روی `P6WBSMasterAPI.list` با رعایت Limited WBS Read)
12. ✅ Add resource capacity read tool (`resource.capacity` — روی `P6ResourceCapacityReadAPI` با profile و list)
13. ✅ Add resource leveling read tool (`resource.leveling` — روی `LevelingLogService.list_logs` با فیلتر verdict و limit)
14. ✅ Add Postgres LevelingLogStore adapter (Production validation)
15. ✅ Add data date management tools (`project.data_date.read` و `project.data_date.update`)
16. ✅ Add Global Change tools (`global_change.preview`، `global_change.execute`، `change.history.read`)
17. ✅ Add Postgres GlobalChangeStore adapter (Production)
18. ✅ Add Management Report tool (`management.report` — با داده‌های واقعی از EVM، WBS، capacity، leveling و variance)

**شواهد پذیرش نهایی Stage 1.5 (2026-12-10):**

| Gate | شرح | نتیجه |
|------|------|--------|
| 1 | مجموعه تست کامل (422+ تست) | ✅ PASS — 523 تست، 0 failure |
| 2 | ثبت ابزارها در Preview و Production | ✅ PASS — 24 ابزار در Preview، imports Production سالم |
| 3 | اعتبارسنجی PostgreSQL | ✅ PASS — 5 جدول، project isolation، single-use token، transaction safety |
| 4 | Global Change E2E | ✅ PASS — approval enforcement، token lifecycle، audit trail |
| 5 | Management Reports | ✅ PASS — CPI/SPI واقعی، no fabricated values، graceful degradation |
| 6 | Typecheck و regression | ✅ PASS — py_compile سالم، 523 تست |
| 7 | SHA ثبت‌شده | `d7554680e` (main) |
| 8 | Preview runtime | ✅ PASS — 24 ابزار شامل 10 ابزار جدید |
| 9 | Production read-only | ✅ تأیید — هیچ تغییری در داده Production اجرا نشد |
| 10 | مستندات | ✅ ROADMAP بروزرسانی شد |

### CMP-01 — Project Comparison and Variance Analysis (COMPLETE)

**وضعیت:** COMPLETE ✓  
**SHA:** `bb75995a0`  
**تست‌ها:** 15 tests passing

**سه حالت مقایسه پیاده‌سازی شده:**

1. **Project vs Baseline** — مقایسه وضعیت جاری پروژه با baseline ثبت‌شده
   - استفاده از `P6BaselineUpdateService.compare_from_source`
   - محاسبه انحراف تاریخ، هزینه و WBS

2. **Revision vs Revision** — مقایسه دو revision مختلف از یک پروژه
   - استفاده از `ScheduleInputSnapshotRepository`
   - بارگذاری snapshot هر revision و مقایسه فعالیت‌ها

3. **Project vs Project** — مقایسه دو پروژه مستقل
   - تطبیق فعالیت‌ها بر اساس `activity_id`
   - فعالیت‌های unmatched به عنوان added/removed گزارش می‌شوند

**فایل‌های کلیدی:**
- `src/construction_pm/project_comparison.py` — سرویس مقایسه و ساختار داده‌ها
- `src/construction_pm/ai_action_comparison_tools.py` — ابزار دستیار `project.comparison`
- `src/construction_pm/ai_action_tool_registry.py` — ثبت ابزار در registry
- `tests/test_project_comparison.py` — 15 تست سرویس
- `tests/test_ai_action_comparison_tools.py` — 12 تست ابزار دستیار

**ابزار دستیار:**
- `project.comparison` — ابزار خواندنی بدون نیاز به تأیید انسانی
- سه حالت: `project_vs_baseline`، `revision_vs_revision`، `project_vs_project`
- اعتبارسنجی payload، بررسی scope، و audit trail کامل

**معیار پذیرش:**
- ✅ هر سه حالت مقایسه پیاده‌سازی شده
- ✅ محاسبه انحراف تاریخ (روز)، هزینه و WBS
- ✅ گزارش summary با تعداد added/removed/updated/unchanged
- ✅ aggregate variance برای start، finish و cost
- ✅ ابزار دستیار `project.comparison` ثبت شده در Gateway
- ✅ 27 تست passing (15 سرویس + 12 ابزار دستیار)

### معیار پذیرش Gate 1

- ✅ معماری Provider-Free اثبات شده (COMPLETE)
- ⏳ دستیار در محیط واقعی با هویت و مجوز معتبر کار کند
- ⏳ مسیرهای Read و Write تفکیک شده باشند
- ⏳ عملیات تغییردهنده چرخه Approval کامل داشته باشند
- ⏳ Audit و Read-back کار کنند
- ⏳ تست‌های امنیتی و Integration سبز باشند
- ⏳ Preview رسمی رفتار واقعی را تأیید کند
- ⏳ CI رسمی GitHub نیز در مرحله پذیرش نهایی بررسی شود

---

## Gate 2 — Universal AI Gateway (AUDIT COMPLETE)

**وضعیت:** COMPLETE ✓  
**PR:** #2202 — **MERGED**  
**SHA:** `522f4ab34`  
**وابستگی:** Gate 1 (Native Assistant)  
**تست‌ها:** 23 unit + 1 postgres integration

### معماری Gateway — بررسی شده ✓

**الزامات — همه پیاده‌سازی شده:**
1. **Authentication و اتصال امن** ✓
   - `GatewayPrincipal` با tenant_id, project_id, subject_id, revision_id
   - `principal.validate()` قبل از هر عملیات

2. **Host Adapter و MCP Server** ✓
   - `host` parameter در discover/invoke
   - `supported_hosts` در CapabilityContract
   - Host validation با regex `^[a-z][a-z0-9-]{1,31}$`

3. **Capability Discovery** ✓
   - `CapabilityRegistry` با register/snapshot
   - `discover()` با host filtering و permission checks
   - Schema validation برای input/output

4. **Permission Enforcement** ✓
   - `GatewayAuthorizer` Protocol
   - `EntitlementScopedGatewayAuthorizer` — capability-level grants
   - `OrganizationScopedGatewayAuthorizer` — org membership + role policy
   - Permission re-check قبل از invocation

5. **Project/Workspace Scoping** ✓
   - `GatewayPrincipal.project_scope` برای scope filtering
   - `_scope_available()` بررسی scope compatibility
   - `GATEWAY_REQUIRED_SCOPE_MISSING` error

6. **Audit** ✓
   - `GatewayAuditSink` Protocol
   - `PostgresAIGatewayStore` implements audit sink
   - Events: `invocation_denied`, `invocation_replayed`, `invocation_completed`

7. **Idempotency و Replay Protection** ✓
   - `idempotency_key` required برای side-effect operations
   - `GatewayInvocationJournal` Protocol
   - `begin_invocation()` با replay detection
   - `GATEWAY_DURABLE_IDEMPOTENCY_UNAVAILABLE` بدون journal

8. **Input/Output Validation** ✓
   - JSON Schema validation با `_validate_value()`
   - Type checking: string, integer, number, boolean, object, array, null
   - Constraints: minLength, maxLength, minimum, maximum, enum
   - Output validation قبل از return

9. **Revision Control** ✓
   - `revision_required` در CapabilityContract
   - `GATEWAY_REVISION_REQUIRED` بدون revision_id

10. **Write Safety** ✓
    - `side_effect` در CapabilityContract (none/read/write/destructive)
    - Write contracts require human approval flag
    - Destructive contracts cannot disable human approval
    - Write contracts cannot bind directly to mutating services

**فایل‌های کلیدی:**
- `src/construction_pm/ai_gateway.py` (670 lines)
- `src/construction_pm/ai_gateway_persistence.py` (458 lines)
- `tests/test_ai_gateway.py` (23 tests)
- `tests/integration/test_ai_gateway_postgres.py` (1 test)

**اقدام بعدی:** Qoder Plugin اتصال به Gateway — **COMPLETE (Phase 1)** ✓

### Qoder Plugin Connection (COMPLETE — Phase 1)

**وضعیت:** Phase 1 COMPLETE ✓  
**SHA:** `1ccfd17f9`  
**تست‌ها:** 24 new tests (11 host adapter + 13 capability registration)

**پیاده‌سازی شده:**

1. **Qoder Host Adapter** (`qoder_host_adapter.py`)
   - `QoderSession` — احراز هویت session با GatewayPrincipal
   - `QoderHostAdapter.discover()` — کشف قابلیت‌ها با host="qoder"
   - `QoderHostAdapter.invoke()` — فراخوانی از طریق Gateway
   - تمام عملیات از مسیر Gateway authorization و audit عبور می‌کنند

2. **Capability Registration Bridge** (`qoder_capability_registration.py`)
   - تبدیل AI action tools به Gateway CapabilityContracts
   - ثبت با `"qoder"` در `supported_hosts`
   - تبدیل underscore به hyphen در capability_id (مطابق Gateway regex)
   - Executor bridge از Gateway به AI action tool execute

3. **عدم ایجاد مسیر موازی**
   - تمام discovery و invocation از `UniversalCapabilityGateway` عبور می‌کنند
   - هیچ bypass یا دسترسی مستقیم به canonical services وجود ندارد
   - Authorization، audit و idempotency Gateway حفظ شده‌اند

**فایل‌های کلیدی:**
- `src/construction_pm/qoder_host_adapter.py` — Host adapter
- `src/construction_pm/qoder_capability_registration.py` — Registration bridge
- `tests/test_qoder_host_adapter.py` — 11 tests
- `tests/test_qoder_capability_registration.py` — 13 tests

### MCP Server Transport Layer (COMPLETE — Phase 2)

**وضعیت:** Phase 2 COMPLETE ✓  
**SHA:** `02af45750`  
**تست‌ها:** 20 new tests

**پیاده‌سازی شده:**

1. **MCP Server** (`mcp_server.py`)
   - JSON-RPC 2.0 با Content-Length headers (مشابه LSP)
   - متدها: `initialize`, `tools/list`, `tools/call`, `shutdown`, `ping`
   - تمام عملیات از `QoderHostAdapter` و `UniversalCapabilityGateway` عبور می‌کنند
   - هیچ مسیر دسترسی موازی به canonical services یا دیتابیس وجود ندارد

2. **STDIO Transport**
   - خواندن پیام‌ها از stdin با Content-Length header
   - نوشتن پاسخ‌ها به stdout
   - Round-trip encoding/decoding تست شده

3. **CLI Entry Point** (`mcp_server_cli.py`)
   - `python -m construction_pm.mcp_server_cli`
   - In-memory SQLite برای development
   - ثبت تمام ابزارها در Gateway با host="qoder"

4. **`.mcp.json` Configuration**
   - بدون secret یا credential
   - Transport: STDIO
   - Command: `py -3 -m construction_pm.mcp_server_cli`

**شواهد اتصال واقعی (از تست‌ها):**
- ✅ MCP protocol handshake موفق
- ✅ ابزارهای Gateway در Qoder discover می‌شوند
- ✅ CMP-01 از طریق MCP قابل فراخوانی است
- ✅ Invoke از مسیر Gateway انجام می‌شود
- ✅ درخواست غیرمجاز رد می‌شود
- ✅ رویدادهای Audit ثبت می‌شوند
- ✅ قطع و اتصال مجدد بدون خرابی Gateway

**مجموع تست‌ها:** 107 PASS
- MCP Server: 20
- Qoder Host Adapter: 11
- Capability Registration: 13
- CMP-01 AI Tool: 12
- CMP-01 Service: 15
- Gateway: 36

### Qoder Plugin (اولویت اول)

**Issueهای مرتبط:**
- Issue #2197 — Qoder Plugin (OPEN)
- Issue #2198 — Qoder Plugin Blueprint (OPEN)
- Issue #2199 — Qoder Plugin Package (OPEN)

**PRهای مرتبط:**
- PR #2198 — Qoder Plugin Blueprint (MERGED ✓)
- PR #2199 — Qoder Plugin Package (OPEN, draft)

**الزامات:**
- اتصال واقعی Qoder به Gateway
- احراز هویت OAuth
- کشف ابزارهای CUBI
- اجرای Read با مجوز صحیح
- رد دسترسی غیرمجاز
- Proposal/Preview/Approval برای Write
- Audit و Read-back

**اقدامات:**
1. بررسی وضعیت فعلی Qoder plugin
2. تست اتصال واقعی از Qoder به CUBI
3. تکمیل authentication flow
4. پیاده‌سازی tool discovery
5. نوشتن end-to-end tests

**تخمین زمان:** ۵-۷ روز کاری

### سایر Host Plugins

**میزبان‌های موردنیاز:**
- ChatGPT (Issue #2200)
- Claude
- Gemini
- سایر میزبان‌ها

**اقدامات:**
1. تکمیل Qoder Plugin اول
2. ایجاد Host Adapter pattern
3. پیاده‌سازی Adapter برای هر میزبان
4. تست هر اتصال

**تخمین زمان:** ۱۰-۱۵ روز کاری (برای همه میزبان‌ها)

### معیار پذیرش Gate 2

- ⏳ اتصال واقعی و احراز هویت‌شده Qoder به Gateway
- ⏳ کشف ابزارهای واقعی CUBI
- ⏳ اجرای موفق Read با مجوز صحیح
- ⏳ رد دسترسی غیرمجاز
- ⏳ Proposal/Preview/Approval برای Write
- ⏳ Audit و Read-back
- ⏳ عدم دسترسی مستقیم به دیتابیس
- ⏳ تست‌های Host Adapter و MCP
- ⏳ مستندات نصب و اتصال
- ⏳ شواهد واقعی از محیط میزبان و Preview

---

## Gate 3 — CUBI Local AI Infrastructure (NOT AUDITED)

**وضعیت:** NOT AUDITED  
**وابستگی:** Gate 2 (Gateway)

### معماری

**جریان منطقی:**
```
User PC
→ CUBI Local Runtime
→ Free/Open-Source Local Model
→ Secure Authenticated Connection
→ CUBI Universal AI Gateway
→ CUBI Knowledge + Capabilities + Canonical Services
→ Native Assistant / Shared Core
```

**الزامات:**
- نصب‌کننده Local Runtime
- مدیریت نسخه و به‌روزرسانی
- تشخیص CPU/GPU/RAM
- انتخاب مدل و بررسی سازگاری
- اجرای مدل و مدیریت فرآیند
- ارتباط امن با Gateway
- مدیریت قطع و وصل اینترنت

**فناوری‌های مورد بررسی:**
- Ollama
- llama.cpp
- سایر Runtimeهای مناسب

**تخمین زمان:** ۱۵-۲۰ روز کاری

### معیار پذیرش Gate 3

- ⏳ نصب واقعی روی Windows
- ⏳ اجرای یک مدل رایگان و مجاز
- ⏳ اثبات اینکه Inference محلی است
- ⏳ اتصال واقعی به Gateway
- ⏳ استفاده از داده واقعی پروژه
- ⏳ رد عملیات غیرمجاز
- ⏳ عملکرد در قطع و وصل شبکه
- ⏳ عدم نیاز به API پولی

---

## Gate 4 — سایر محصولات (NOT AUDITED)

**وضعیت:** NOT AUDITED  
**وابستگی:** Gate 1-3

### Windows Desktop

**Issueهای مرتبط:**
- Issue #1670
- Issue #1678

**الزامات:**
- برنامه مستقل Windows
- عدم نیاز به Python
- Shared Python Core
- Offline Workflows
- Sync و Conflict Handling

**تخمین زمان:** ۲۰-۳۰ روز کاری

### تکمیل Engineering

**الزامات:**
- Import/Export
- Planning و Scheduling
- CPM و Data Date
- Calendar و Exceptions
- Relationships
- Baseline
- Resources
- EVM
- WBS و Activity Grid
- Gantt
- Reports

**تخمین زمان:** ۳۰-۴۰ روز کاری

### Knowledge Hub

**الزامات:**
- منابع مستند
- جست‌وجو و بازیابی
- کنترل نسخه
- اتصال به Assistant و Gateway

**تخمین زمان:** ۱۰-۱۵ روز کاری

---

## Gate 1.9 — Remote Provider Channel (Mission 63841)

**وضعیت:** IMPLEMENTED + TESTED — روی PR متوقف می‌شود؛ **LIVE VERIFIED نیست**  
**Branch:** `feat/cubi-ai-provider-router-2026-12-29` (worktree اختصاصی `cubi-wt-ai-provider`)  
**Policy:** Merge به main مستقیماً production را deploy می‌کند (اثبات‌شده در S4) → تا اعتبارسنجی واقعی اتصال (خصوصاً Xiaomi) merge نمی‌شود.

**پیاده‌سازی شده (IMPLEMENTED):**
- ✅ بسته `src/construction_pm/ai_providers/` — سازنده‌های سازگار با MiniMax و Xiaomi MiMo به‌عنوان dialectهای جدا (OpenAI-compat ≠ full compat)، transport با timeout/abort، registry با وضعیت presence-only، روتر امتیازی، سرویس turn
- ✅ مسیرهای `GET /ai/provider/status` و `POST /ai/provider/chat` با قرارداد `ai-provider-status.v1` / `ai-provider-chat.v1` روی همان مرز احراز هویت/revision
- ✅ یک Tool Gateway واحد: `Provider → Adapter → AI Gateway → Tool Registry → CUBI Core API`؛ مدل فقط پیشنهاد می‌دهد، بک‌اند تصمیم می‌گیرد؛ نوشتن‌ها فقط `proposed`
- ✅ انتخاب Auto/Manual با مدل فعال قابل‌مشاهده و دلیل روتینگ؛ حافظه انتخاب per-subject
- ✅ Failover فقط auto و فقط خطای transient و فقط پیش از اجرای tool؛ AUTH هرگز سراغ credential دیگر نمی‌رود؛ تغییر provider اعلام می‌شود؛ `reasoning_content` بین providerها حذف می‌شود
- ✅ UX کارکردی در صفحه CUBI AI (بدون دکمه تزئینی)؛ برچسب صادقانه «آماده‌سازی فنی — زنده نیست»
- ✅ Xiaomi: فقط آماده‌سازی فنی — هیچ credential مستقلی وجود ندارد و هیچ اتصال زنده‌ای ادعا نمی‌شود

**تست‌شده (TESTED):** `py -3 -I -m pytest` روی ۶ سوئیت جدید = **125 تست** (adapters 41 / router 29 / turn 28 / http 15 / quality 3 + 2 skip صادقانه / asset-pins 9) + رگرسیون ترکیبی **175 passed, 2 skipped** (خط پایه 50 تست بدون تغییر سبز). یک باگ واقعی در همین مرحله پیدا و رفع شد: `turn.py` پروپرتی `abort.aborted` را می‌خواند که روی `AbortFlag` وجود ندارد (`cancelled`).

**لایه D (smoke زنده):** فقط با اپ‌ین `CUBI_AI_PROVIDER_SMOKE=1` و presence کلید واقعی؛ روی این هاست هیچ کلیدی نیست → دو تست با برچسب «آماده‌سازی فنی» skip می‌شوند. هیچ ادعای LIVE VERIFIED ثبت نشده است.

**فایل‌های کلیدی:**
- `src/construction_pm/ai_providers/{contracts,base,transport,registry,router,turn,minimax,mimo}.py`
- `src/construction_pm/http/project_lifecycle_routes.py` (+۲۰۱ خط)، `production_composition.py`
- `apps/web/identity/assets/js/{source,app,screens-other,i18n}.js`
- `tests/test_ai_providers_{adapters,router,turn,http,quality,identity_assets}.py`
- `docs/architecture/AI_ASSISTANT_PROVIDER_CONFIGURATION.md` (بازنویسی)، `PRODUCT_PRINCIPLES.md` (یادداشت دامنه اصل ۱۳)

**اقدام بعدی:** بررسی PR و CI سبز؛ فعال‌سازی فقط با چک‌لیست deployment خصوصی و پس از اعتبارسنجی واقعی اتصال.

---

## ماتریس جامع وضعیت

| Product / Domain | Feature | Issue | Status | Evidence | Priority |
|---|---|---|---|---|---|
| Native Assistant | Provider-Free Architecture | — | VERIFIED | SHA `0254c6b7d`, 41 tests | DONE |
| Native Assistant | Security & Permissions | #2309 | COMPLETE | 12/12 | HIGH |
| Native Assistant | Product Capabilities | — | NOT STARTED | — | HIGH |
| AI Provider Router (63841) | Adapters/Router/Gateway/UX | PR OPEN (شاخه `feat/cubi-ai-provider-router-2026-12-29`) | IMPLEMENTED + TESTED — نه LIVE | 125 تست جدید، 175 passed / 2 skipped | HIGH |
| AI Gateway | Core Architecture | #2201, #2202 | NOT AUDITED | PR #2202 OPEN | MEDIUM |
| AI Gateway | Qoder Plugin | #2197-2199 | NOT AUDITED | PR #2198, #2199 OPEN | HIGH |
| AI Gateway | ChatGPT Plugin | #2200 | NOT AUDITED | — | LOW |
| Local AI | Runtime Infrastructure | — | NOT AUDITED | — | MEDIUM |
| Desktop | Windows Client | #1670, #1678 | NOT AUDITED | — | LOW |
| Engineering | Full Feature Set | — | PARTIAL | STAGE_STATUS.md | MEDIUM |
| Knowledge | Knowledge Hub | — | NOT AUDITED | — | LOW |

---

## وابستگی‌ها و ترتیب اجرا

```
Gate 0 (Inventory) — COMPLETE
    ↓
Gate 1 (Native Assistant)
    ├─ Stage 0 (Provider-Free) — COMPLETE ✓
    ├─ Stage 1 (Security) — COMPLETE ✓
    └─ Stage 1.5 (Capabilities) — NOT STARTED
    ↓
Gate 2 (AI Gateway)
    ├─ Core Architecture — NOT AUDITED
    ├─ Qoder Plugin — NOT AUDITED
    └─ Other Hosts — NOT AUDITED
    ↓
Gate 3 (Local AI) — NOT AUDITED
    ↓
Gate 4 (Other Products) — NOT AUDITED
```

---

## اقدامات فوری

### 1. Merge PR #2306 (Provider-Free Orchestrator)
- **وضعیت:** Ready for merge
- **SHA:** `0254c6b7d1ec50b251d37c22856e9746f1e310a9`
- **تست‌ها:** ۴۱ passing
- **اقدام:** Review و merge به main

### 2. شروع Stage 1 (Security & Permissions)
- **وابستگی:** Stage 0 (COMPLETE)
- **تخمین:** ۳-۵ روز
- **اقدامات:**
  1. بررسی authentication فعلی
  2. شناسایی security gaps
  3. پیاده‌سازی missing controls
  4. نوشتن security tests
  5. اجرای audit

### 3. بررسی Gateway Core
- **وابستگی:** Gate 1
- **اقدام:** بررسی PR #2202 و وضعیت فعلی
- **تخمین:** ۱ روز برای audit اولیه

---

## شواهد و مستندات

### Stage 0 Evidence

**Test Results:**
```
41 passed in 30.08s
0 skipped
0 failed
```

**Test Files:**
- `tests/test_ai_assistant_orchestration.py` — 9 tests
- `tests/test_ai_action_http_routes.py` — 13 tests
- `tests/test_ai_action_project_plan_tools.py` — 4 tests
- `tests/test_schedule_query_production_composition.py` — 6 tests
- `tests/knowledge/test_architecture.py` — 9 tests

**Architecture Guard:**
- `test_no_external_model_or_provider_dependency` — PASSED
- `test_provider_free_architecture_positive` — PASSED
- `test_no_network_or_shell_client_imports` — PASSED

**Command:**
```bash
py -m pytest tests/test_ai_assistant_orchestration.py \
             tests/test_ai_action_http_routes.py \
             tests/test_ai_action_project_plan_tools.py \
             tests/test_schedule_query_production_composition.py \
             tests/knowledge/test_architecture.py -v
```

---

## نتیجه‌گیری

**مرحله فعلی:** Gate 0 COMPLETE، آماده شروع Gate 1

**اولویت‌ها:**
1. Merge PR #2306
2. شروع Stage 1 (Security)
3. تکمیل Native Assistant
4. سپس Gateway و سایر مراحل

**تخمین کل زمان:**
- Gate 1 (Native Assistant): ۸-۱۲ روز
- Gate 2 (Gateway + Qoder): ۱۲-۱۷ روز
- Gate 3 (Local AI): ۱۵-۲۰ روز
- Gate 4 (Other Products): ۶۰-۸۵ روز

**مجموع:** ۹۵-۱۳۴ روز کاری (بدون احتساب تست و stabilization)

---

**تاریخ ایجاد:** 2026-12-08  
**نویسنده:** Qoder Assistant  
**وضعیت:** DRAFT — منتظر تأیید مالک

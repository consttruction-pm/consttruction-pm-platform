# گزارش تجمیعی فاز D — دفتر کار یکپارچه (Import/Export) — ۲۰۲۶-۱۲-۱۵

دامنه: واحد «E2E مرورگری دفتر کار یکپارچه» و نقص‌های اثبات‌شدهٔ آن (R-01، R-03، R-06، R-08)،
به‌همراه Phase C و ممیزی رگرسیون. هر عدد از خروجی اجرا روی همان درخت آمده است؛ هیچ عددی
بدون مرجع اجرا نیامده است.

## ۱. تفکیک چهارگانهٔ وضعیت

### پیاده‌سازی‌شده

| واحد | فایل | تغییر |
| --- | --- | --- |
| Import واقعی Risks (R-01، گزینهٔ A) | `src/construction_pm/exchange_application.py` | `risks` در `WORKBOOK_IMPORT_ORDER`، ۱۶ ستون بدون اتلاف، `_validate_risk_row`، `_check_risks`، شاخهٔ `_apply_rows` با نوشتن از طریق `SQLiteRiskStore.create_risk` و کلید idempotency به ازای هر ریسک |
| ردِ صادقانهٔ شیت‌های فقط‌خواندنی | همان فایل | فقط `project` و `manifest` read-only ماندند؛ manifest دلیلشان را می‌نویسد |
| رفع ۲۰۰ غیرقابل‌parse (R-06) | `apps/web/src/client.ts` | `API_RESPONSE_UNPARSEABLE`ِ retryable؛ قرارداد ۲۰۴ خالی حفظ شد؛ `schedule-cycle.ts` مصرف‌کننده null-safe شد |
| ریشهٔ helperها (R-08) | `apps/web/e2e/stage-*.py` (۳ فایل) | کشف ریشه با پیمایش به‌جای `parents[2]` که به کلون دیگر می‌رسید |
| هارنس witness | `apps/web/e2e/workbook-integrated-roundtrip.mjs` | evaluator واحد با await واقعی، ردِ Promise/خروجی خالی، کانال diagnostics جدا، pre-check های register/پروژهٔ فعال، مقایسهٔ ساختاری workbook، تمایز `ENVIRONMENT_FAILURE` |
| ابزار شواهد | `apps/web/e2e/witness-support.py` | منشأ ماژول‌ها، اثر انگشت ساختاری xlsx، کد و علت ردِ preview سمت سرور |

### تست‌شده

| مجموعه | نتیجه | مرجع |
| --- | --- | --- |
| تست‌های هدفمند Risks (۳) | ۳/۳ | `tests/test_exchange_workbook.py` |
| قراردادهای به‌روزشده (۳) | ۳/۳ | `test_exchange_workbook.py`، `test_exchange_api.py` |
| exchange + registers + api + roundtrip + excel-fidelity + risk ها | **۷۱/۷۱** | pytest |
| کدک‌های xlsx و تقویم/روابط | **۱۸/۱۸** | pytest |
| مسیرهای HTTP چرخهٔ حیات پروژه | **۱۲۱/۱۲۱** | pytest |
| fidelity واردات + سیاست ریشهٔ WBS + interchange + DAM | **۶۰/۶۰** | pytest |
| XER و MS-Project fidelity | **۲۴/۲۴** | pytest |
| تست‌های client (شامل ۲ تست جدید) | **۶/۶** | `tsx --test` |
| typecheck کلاینت | سبز (exit 0) | `tsc --noEmit` |
| suite کل پایتون | در حال اجرا — عدد نهایی در گزارش نهایی | pytest tests/ |

### اثبات‌شده در Runtime

| ادعا | مدرک |
| --- | --- |
| Import بدون اتلاف داده | truth-p1/p2/p3: اختلاف داده‌ای workbook بین مبدأ و مقصد **صفر** در هر ۱۸ شیت؛ ریسک **15/15**؛ فعالیت‌ها 180/180، روابط 238/238، WBS 145/145 |
| پذیرش/رد صادقانه | مقصد خالی: 1315/1315 پذیرفته، 0 ردشده؛ import به خودِ پروژه: 181 پذیرفته / 1134 ردشده با کدهای `*_ALREADY_EXISTS` (۳×۶/۶) |
| Idempotency (R-03) | replay همان workbook: اعتبارسنجی دوباره (181/1134)، Apply غیرفعال، فهرست مقصد **بدون تغییر** (سناریوی ۰۹ در هر سه truth) |
| کنترل فایل خراب | سرور `400` با `EXCHANGE_XLSX_INVALID` + پیام متنی UI در `[data-exchange-notice][data-state="error"]` + مقصد دست‌نخورده (۳×۶/۶ + CONTROL_OK) |
| رفع خطای `calendars` | روی بستلِ rebuildشده: `truth-runtime-proof` 9/9 با **۰** خطای صفحه و **۰** rejection (قبلاً ۵–۶ در هر اجرا) |
| هویت ماژول‌ها | `witness-support.py modules`: هر ۷ ماژول از همین checkout |

### تأییدشده روی Preview (مرورگر واقعی)

| سناریو | truth | inplace | corrupt |
| --- | --- | --- | --- |
| ۰۱ baseline برون‌باند + خالی‌بودن مقصد | 3/3 | 3/3 | 3/3 |
| ۰۲ بستهٔ واقعی workbook با digest تأییدشده | 3/3 | 3/3 | 3/3 |
| ۰۳ بازشدن صفحهٔ exchange | 3/3 | 3/3 | 3/3 |
| ۰۴ digest صفحه == بایت‌های صفحه | 3/3 | 3/3 | 3/3 |
| ۰۵ انتخاب/بازکردن مقصد + بارگذاری فایل از input واقعی | 3/3 | 3/3 | 3/3 |
| ۰۶ جمع‌بندی تصمیم سرور | 3/3 | 3/3 | 3/3 |
| ۰۷ Apply + برابری ساختاری مبدأ/مقصد | 3/3 | — | — |
| ۰۸ تاریخچهٔ import | 3/3 | — | — |
| ۰۹ replay بدون تغییر (Idempotency) | 3/3 | — | — |
| مجموع | **27/27** | **18/18** | **18/18** |

شواهد: `docs/workspace/evidence/workbook-browser-witness-2026-12-14/` (JSON هر اجرا،
diagnostics جدا، PNG ها) و `docs/workspace/evidence/scenario-register-mount-2026-12-08/`
(Phase C: 16/16 روی head `a933d6746`).

## ۲. شش حکم مستقل

| حکم | وضعیت | مبنا |
| --- | --- | --- |
| Harness Validity | **VERIFIED** | await واقعی؛ ردِ Promise/خروجی خالی؛ تطبیق API↔register؛ پروژهٔ فعال؛ تمایز `ENVIRONMENT_FAILURE`؛ کنترلِ non-vacuous |
| Product Behavior | **VERIFIED** | پذیرش 1315/1315 روی مقصد خالی؛ ردِ in-place با ۱۳ کد؛ ردِ فایل خراب با کد + کلام UI |
| Import Fidelity | **VERIFIED** | اختلاف داده‌ای صفر در ۱۸ شیت در سه مقصد مستقل؛ فیلد-به-فیلد در تست‌های persisted |
| Idempotency | **VERIFIED** | replay بدون رکورد تکراری/تغییر ناخواسته؛ کلیدهای idempotency به ازای هر ریسک |
| Negative Controls | **VERIFIED** | in-place 3×6/6؛ corrupt 3×6/6؛ کنترلِ سرور و UI هر دو با کلام |
| Isolation | **VERIFIED** | مقاصد تازه به ازای هر اجرا؛ خالی‌بودن اثبات‌شده در ۰۱؛ سرور روی کپی `sqlite3.backup()`؛ پورت‌های ۴۲۱۶/۴۲۲۶/۴۲۹۹ دست‌نخورده |

## ۳. نقص‌های پیداشده و سرنوشتشان

| نقص | نوع | سرنوشت |
| --- | --- | --- |
| حذف ۱۵ ردیف ریسک بین export و apply | محصول | **رفع شد** + ۳ تست هدفمند + ۳ بار اثبات |
| کنترل فایل خراب واده بود (نبودِ summary = رد) | هارنس | **رفع شد**؛ کنترل‌ها با assertion واقعی بازگرفته شدند |
| `client.ts` برای ۲۰۰ غیرقابل‌parse دادهٔ null می‌داد | محصول | **رفع شد** + ۲ تست؛ اثبات Runtime صفرشدن خطاها |
| `parents[2]` در helperهای stage به کلون دیگر می‌رسید | هارنس/ابزار | **رفع شد** در ۳ فایل |
| `DEVTOOLS_CLOSED` زیر فشار همزمان | محیط | طبقه‌بندی شد؛ انتظار ۲۴۰ ثانیه‌ای حذف شد؛ اجراها به‌تنهانی تکرار شدند |
| ادعای غلط «digest دو export باید برابر باشد» | هارنس | حذف شد (`generated_at` در بسته است)؛ جای آن digest بایت‌هایِ صفحه نشست |

## ۴. موارد باقی و موانع خارجی

- `Vercel – cubi-web-preview`: سهمیهٔ build حساب — مانع خارجی؛ هیچ کدی برایش تغییر نکرده است.
- حساب واقعی production: همچنان BLOCKED (دسترسی موجود نیست).
- شیت‌های UDF و کدها در fixture مرورگر ۰ ردیف دارند؛ fidelity فیلدی آن‌ها فقط با تست‌های persisted اثبات شده است.
- حلقهٔ re-render مداوم صفحهٔ workspace (مشاهده‌شده) هزینهٔ میزبان را بالا می‌برد؛ مستقل ثبت شده، خارج از این واحد.

## ۵. وضعیت Git

- درخت: `perf/calendar-exception-overlay-cache`، head `a933d6746` + تغییرات این واحد (commit نشده تا لحظهٔ این گزارش).
- main: `de97d2fff` شامل #2454 (شاهد گانت) و اصلاح memoization.
- این واحد: commit/push/PR پس از ممیزی نهایی؛ **Merge طبق دستور جداگانه مجوز می‌گیرد**.

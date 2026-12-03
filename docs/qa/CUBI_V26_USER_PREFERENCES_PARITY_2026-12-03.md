# موج ۳ — ممیزی و تکمیل «Setting User Preferences» بر پایه Help v26

تاریخ: ۲۰۲۶-۱۲-۰۳ · مرجع: P6 Professional Help v26 (G57535-02) بخش *Setting User Preferences* — صفحات PDF 108–111 (`define_user_preferences.htm`, «Define how to display time information»، «Specify a format for dates»، «Select a view currency»، «Specify a format for currency») · شاخه: `audit/v26-keyboard-parity-2026-12-01` · PR: #2215 (باز) · Issue چک‌پوینت: #2212

## ۱) دامنه و روش

این موج فقط «درستی عملکردی» ترجیحات نمایش را می‌سنجد: هر کلید/گزینه‌ای که Help در سه تب Time Units، Dates و Currency توصیف می‌کند باید (الف) در CUBI User Preferences وجود داشته باشد، (ب) واقعاً ذخیره شود، و (ج) روی سطح canonical که آن مقدار را نمایش می‌دهد اثر بگذارد. طبق §7، هیچ موردی فقط با خواندن کد VERIFIED نشده؛ هر سطر یا آزمون واحد روی تابع واقعی رندر دارد، یا صحنهٔ E2E روی زمان‌اجرای Chrome + سرور preview.

مسیر canonical که همهٔ سطوح از آن تغذیه می‌کنند:

`workspace-dialogs.ts` (فرم) → `onLayoutOptions` در `workspace-desktop-shell.ts:2460` → `applyLayoutOptions` در `main.ts:3012` → `rememberVisualPreferences` + ذخیرهٔ layout → `renderApp` در `main.ts:3065` → `updateWorkspace…Page` در `main.ts:4512` / `4529` → توابع مشترک در `apps/web/src/workspace-formats.ts` که هر سطح (grid، register، profile، Details) دقیقاً از همان‌جا قالب می‌گیرد.

## ۲) جدول یافته‌ها (انتظار از Help → BEFORE → ریشه → اصلاح → AFTER → وضعیت)

| # | قابلیت (Help) | BEFORE (شاهد واقعی) | ریشهٔ نقص | اصلاح (file:line) | AFTER (شاهد) | وضعیت |
|---|---|---|---|---|---|---|
| ۱ | سه تب Time Units / Dates / Currency در `Edit > User Preferences` | در `HEAD` ۴۲fda74 هیچ کنترل `formats.*` در دیالوگ وجود نداشت (`git show HEAD:apps/web/src/workspace-dialogs.ts \| grep -c "formats.unitsTime"` → 0) و فایل `workspace-formats.ts` اصلاً در HEAD نبود | ترجیحات نمایش در Engineering ساخته نشده بود؛ فقط بلوک جدول/سطر ذخیره می‌شد | `workspace-dialogs.ts:858` (بلوک واحد/مدت)، `:906/:927/:960` (فیلدست‌های تب‌ها)، `:826` `formatsFromFormData`، `:988` `syncPreferenceSamples` | صحنهٔ ۰۷ E2E: `tabs = ["time-units","dates","currency"]` در `docs/workspace/evidence/table-layout-line-numbers-prefs-v26-audit-2026-12-02-qoder-v3prefs4/` | VERIFIED |
| ۲ | Units Format و Durations Format: واحد، Sub-unit، Decimals، Show Label، Example (p.109–110) | نمونه زنده وجود نداشت؛ `formats.units/durations` هیچ مصرف‌کننده‌ای نداشت | فرم‌دهندهٔ مشترک نبود؛ هر سطح عدد خام سرویس را چاپ می‌کرد | `workspace-formats.ts` (`formatTimeQuantity`) + `workspace-dialogs.ts:805` پیش‌نمایش زنده | آزمون واحد `workspace-formats.test.ts` (decimals سقف است، برچسب، sub-unit) + پیش‌نمایش دیالوگ در صحنهٔ ۰۷ (`durations: "10 d"`) | VERIFIED |
| ۳ | Units/Time Format: درصد یا واحد بر مدت (p.110 مرحلهٔ ۱۳) | `formatUnitsTime` فقط روی مقادیر عددی خالص کار می‌کرد و هیچ سطحی از آن استفاده نمی‌کرد؛ ستون `Units / Time` در ثبت تخصیص‌ها عدد خام و `Time Basis` نام انکام (`WORKING_DAY`) چاپ می‌کرد | تنظیم وجود داشت ولی «هیچ سطحی مصرفش نمی‌کرد» — نقص اتصال، نه نقص داده | `workspace-formats.ts:239` `formatStoredRate` (سه‌گانهٔ ذخیره‌شده) → مصرف در `workspace-assignments.ts:592` و `:1114`، `workspace-resources.ts:1078`، `workspace-activity-details.ts:728` | آزمون واحد `workspace-assignments.test.ts:291`، `workspace-activity-details.test.ts:259` (`>8h/d<`، `>100%<`) + E2E صحنهٔ ۱۶ `assignments-v26` (برچسب v3final، exit 0) که همان سلول زندهٔ register را قبل/بعد از اعمال ترجیح می‌خواند | VERIFIED |
| ۴ | درصد فقط وقتی مبنای ساعت دارد که تقویم اعلام کرده باشد (p.109 و راهنمای Units/Time) | در HEAD اصلاً مسیر درصد وجود نداشت؛ ریسک واقعی «ساختن ظرفیت» بود | نبودِ پایهٔ تقویمی باید باعث حذف نمایش شود، نه حدس ۸ ساعت | `workspace-formats.ts:212` (`hoursPerPeriod === null → null`) + `workspace-dialogs.ts:920` یادداشت توضیحی | صحنهٔ ۰۷ با دادهٔ واقعی پروژه: `calendarBase.factors.hours_per_day = "8"` (از تقویم تخصیص‌یافته) و `percentage = "100%"`، یادداشت مخفی. آزمون واحد حالت «بدون مبنا» را با `"—"` و یادداشت پوشش می‌دهد (`workspace-formats.test.ts:209-217`) | VERIFIED |
| ۵ | Dates tab: ترتیب تاریخ (p.110 مرحلهٔ ۳) | پیش‌نمایش و سلول grid مستقل از ترجیح بودند | `formatDisplayDate` وجود نداشت/به کار نمی‌رفت | `workspace-formats.ts:348` + مصرف در `workspace-view.ts:5369` | آزمون واحد جدید `workspace-view.test.ts:1576` (همان رکورد با `day-first + month name + "/"` سلول را به `07/Oct/2026` تغییر می‌دهد و با بازگشت به پیش‌فرض به `2026-10-07` برمی‌گردد) | VERIFIED |
| ۶ | Dates tab: Time — نمایش ساعت (p.110 مرحلهٔ ۴) | رادیو در دیالوگ بود اما نه پیش‌نمایشی نشان می‌داد و در HEAD کل دیالوگ نبود؛ اگر کاربر «No time» را انتخاب می‌کرد، هیچ بازخوردی نداشت | نمونهٔ دیالوگ از `formatDisplayDate` (بدون ساعت) ساخته می‌شد، در حالی‌که سلول‌های datetime از `formatDisplayDateTime` خوانده می‌شوند | `workspace-dialogs.ts:820` (نمونه حالا `formatDisplayDateTime`) + متن یادداشت به‌روز | صحنهٔ ۰۷: `h24 = "05-Mar-2026 14:07"`، `amPm = "05-Mar-2026 02:07 PM"`، `off = "05-Mar-2026"` — هر سه در گزارش JSON | VERIFIED |
| ۷ | Options: سال ۴رقمی، نام ماه، صفر پیش از رقم، جداکننده (p.110 مرحلهٔ ۵) | هیچ‌کدام در HEAD موجود نبود؛ جداکنندهٔ نامعتبر می‌توانست تزریق شود | نرمال‌ساز نداشتیم | `workspace-presentation.ts:643` (`oneOf`) + `workspace-formats.ts:360-371` | آزمون واحد `workspace-formats.test.ts:133-151` (شامل رد جداکنندهٔ `<`) | VERIFIED |
| ۸ | نقص واقعی کشف‌شده در همین موج: `formatDisplayDate` با فرمت پیش‌فرض، رشتهٔ کامل ISO را برمی‌گرداند | اجرای واقعی صحنهٔ ۰۷ (برچسب v3prefs): `default date sample is 2026-03-05T14:07:00` — یعنی مسیر «فرمت canonical» ورودی را بدون برش به `formatWorkspaceCalendarDate` می‌داد و در Gregorian دقیقاً همان ورودی خام را چاپ می‌کرد؛ هر فرمت دیگر تاریخ تمیز می‌داد | مسیر میان‌بر (canonical) شرط `slice(0,10)` مسیر عمومی را نداشت؛ دو مسیر یک تابع با هم disagree بودند | `workspace-formats.ts:348-357` — برش `value.slice(0, 10)` پیش از هر دو مسیر | آزمون واحد جدید `workspace-formats.test.ts:153` (تطابق خروجی datetime و date-only در هر دو حالت تقویم و دو مجموعه فرمت) + اجرای مجدد صحنهٔ ۰۷ با exit 0 (v3prefs3 و v3prefs4) | VERIFIED |
| ۹ | Currency tab: انتخاب ارز نمایش (p.110) | `formats.currency` در HEAD هیچ مصرف‌کننده‌ای نداشت؛ مبالغ ثبت تخصیص خام (`1200.5`) چاپ می‌شدند | نبودِ یک تابع پول مشترک | `workspace-formats.ts:473` `formatCostValue` + `CURRENCY_SYMBOLS:406` → مصرف در `workspace-assignments.ts:949-952` (سلول و فوتر گروه)، `workspace-resources.ts:1079`، `workspace-activity-details.ts:734` | آزمون واحد `workspace-activity-details.test.ts:259` (`"$ 1,200.00"` با نماد، `"1,200"` بدون اعشار، و بدون نماد وقتی ارز انتخاب نشده) + E2E صحنهٔ ۱۶ `assignments-v26` روی سلول زنده (`"$ 1,900.75"`) | VERIFIED |
| ۱۰ | Currency tab: Show Currency Symbol / Show Decimal Digits (p.111 مراحل ۳–۴) | کنترل وجود نداشت (HEAD) | — | `workspace-dialogs.ts:969-972` + همان `formatCostValue` | صحنهٔ ۰۷: `symbol = "$ 1,234,567.89"`، `rounded = "$ 1,234,568"`؛ ذخیرهٔ هر دو در layout تأیید شد | VERIFIED |
| ۱۱ | ذخیرهٔ ترجیح و ماندگاری آن (p.108 مراحل ۱–۴ + راهنمای Preview) | در HEAD هیچ `presentation.formats` در layout ذخیره نمی‌شد | مسیر apply فقط بلوک جدول را می‌خواند | `readLayoutPatch` در `workspace-dialogs.ts` (شاخهٔ `formats.`) → `main.ts:3012` | صحنهٔ ۰۷ پس از OK، layout خوانده‌شده از سرویس: `savedFormats.dateOrder = "day-first"`، `unitsTime = "percent"`، `currency = "USD"`، `showCurrencyDecimals = false`؛ و پس از Reset، `dateOrder` دوباره `"year-first"` | VERIFIED |
| ۱۲ | ورود Units/Time برای تخصیص (زیربنای لازم برای سطر ۳ و ۴) | `buildAssignmentPayload` در HEAD سه‌گانهٔ نرخ را هرگز نمی‌فرستاد (خروجی `git show HEAD:...` شامل `units_per_time` نیست) و هیچ `input[name="units-per-time"]` وجود نداشت (شمارش ۰) — یعنی ستون/تب نمایش، داده‌ای برای نمایش نداشت مگر از مسیر دیگر نوشته شود | مسیر نوشتن ناقص بود | `workspace-assignments.ts:1080-1082` (فرم) + `:386-426` (سه‌گانهٔ all-or-none در payload) | آزمون واحد `workspace-assignments.test.ts:291` + E2E صحنهٔ ۱۶: ایجاد `AS-D2B-…-D` با ۸/day/8، خواندن همان سه فیلد از سرویس، و اثبات اینکه تغییر فرمت نمایش، سه‌گانهٔ ذخیره‌شده را تغییر نمی‌دهد | VERIFIED |
| ۱۳ | اعتبارسنجی نرخ: سرویس مقدار نامثبت/صفر را رد می‌کند | `POSITIVE_DECIMAL` قبلی `"0"` را می‌پذیرفت؛ کاربر ۰ را تایپ می‌کرد و سرویس خطا می‌داد | regex فقط شکل عدد را چک می‌کرد، نه علامت/قدر | `workspace-assignments.ts:377-381` (`DECIMAL_SHAPE` + `positiveDecimal`) | آزمون واحد: `rejected({unitsPerTime:"0"…}, "INVALID_ASSIGNMENT_UNITS_PER_TIME")` و همین برای `-8` و مبنای ناشناخته و `hours=0` | VERIFIED |
| ۱۴ | برچسب واحد زمان به‌جای نام انکام | HEAD در `workspace-assignments.ts:967` مقدار خام `units_per_time_period` (مثل `WORKING_DAY`) را چاپ می‌کرد | نبودِ نگاشت برچسب | `unitLabel` در `workspace-formats.ts` + `RATE_BASIS_LABELS` در فرم | آزمون واحد `workspace-formats.test.ts:209-211` (`WORKING_DAY` → `d`) و خروجی زندهٔ register در صحنهٔ ۱۶ | VERIFIED |
| ۱۵ | ثبات فرمت پول در کل پنجرهٔ Resources | پس از سطر ۹، پنجرهٔ Resources در تب Usage مبلغ را قالب‌یافته و در ستون‌های Planned/Actual Cost ثبت و تب Rates عدد خام چاپ می‌کرد — دو فرمت در یک پنجره (شاهد: اجرای v3resreg با `["2026-09-30","16","1,280.00","2","16h/d","day","8","8","Overallocated"]` در برابر انتظار قبلی `1280`/`16`) | `formatCostValue` فقط به تب Usage وصل شده بود | `workspace-resources.ts:700-705` (`money()`) → `:769` (ستون‌های ثبت)، `:913` (تب Assignments)، `:937` (تب Rates) | اجرای مجدد `resources-v26` با برچسب v3resreg2: `Scenarios: 14 passed, 0 failed`، `SPEC_EXIT=0`؛ صحنهٔ ۰۴ حالا هر سلول نرخ را از رکورد API مشتق می‌کند (`displayCost(item.rate)`) پس عدد ساختگی نیست | VERIFIED |
| ۱۶ | از دست رفتن انتخاب/سطرها هنگام اعمال ترجیح | صحنهٔ ۱۶ (برچسب v3rate3) نشان داد پس از OK، سلول هدف `NO_TABLE` می‌شود و snapshot می‌گفت `"Reading resource assignments…"` با ۰ سطر | `renderApp` بدنهٔ پنجره را بازسازی می‌کند (`workspace-view.ts:3213` و `workspace-desktop-shell.ts:1624`)؛ سطرهای بارگذاری‌شده و selection در حافظه نمی‌مانند | اصلاح نشده — در `apps/web/e2e/assignments-v26.mjs` به‌عنوان `knownGaps.preferences-remount-window` ثبت شد (منتظر تصمیم شما برای یک موج جداگانه) | صحنهٔ ۱۶ با `waitForRegister` عبور می‌کند و فرمت را در پنجرهٔ زنده اثبات می‌کند؛ ادعای «بدون بارگذاری مجدد» از عنوان حذف شد | RECORDED GAP (رفع نشده) |

## ۳) باقیِ سرریز Help برای همین دیالوگ (تکمیل‌نشده‌های دانسته)

Help در p.108–109 دوازده تب را نام می‌برد؛ Engineering سه تب نمایشی را دارد و نه تب دیگری. تکلیف هر کدام، طبق §1 (هیچ موردی به‌دلیل سختی تست حذف نمی‌شود):

| تب Help | وضعیت در CUBI | تکلیف |
|---|---|---|
| Time Units | پیاده و اتصال‌داده‌شده (سطرهای ۲–۴) | VERIFIED |
| Dates | پیاده (سطرهای ۵–۸) | VERIFIED |
| Currency | پیاده (سطرهای ۹–۱۰) | VERIFIED |
| Email | تب وجود ندارد | DOCUMENTED DIVERGENCE — مرورگر کلاینت SMTP نیست و معماری CUBI ایمیل را سمت سرویس می‌فرستد؛ نیازمند تصمیم محصول، نه نقص اتصال |
| Assistance (wizardها) | تب وجود ندارد؛ هیچ New Activity/New Resource wizard در Engineering نیست | FAILED-AS-GAP — فرمان‌های معادل در CUBI فرم‌های واقعی‌اند؛ باید مشخص شود wizard لازم است یا این دو کلید در Help→CUBI نگاشت نشوند |
| Application (startup، Define how to display codes، band labels، financial periods، job-alert polling) | تب وجود ندارد | NOT TESTED / باز — مهم‌ترین سطر آن «نمایش مقدار کد یا توضیح کد» است که روی ستون‌های کد اثر دارد و باید در موج بعد تعیین تکلیف شود |
| Password | در دیالوگ نیست؛ تغییر رمز در `apps/web/src/personal-workbench.ts` مسیر جدا دارد | DOCUMENTED DIVERGENCE — معادل Help: تب وقتی ظاهر نمی‌شود که مدیریت رمز بیرون از ماژول باشد |
| Resource Analysis | تب نیست؛ پروفایل Resource Usage پارامترهای پیش‌فرض خود را دارد | باز — نیازمند تصمیم اینکه کدام پارامترها user-level شوند |
| Calculations | تب نیست؛ ریاضی افزودن/حذف تخصیص چندتایی در سرویس ثابت است | باز — اگر محصول بخواهد، تغییر در منطق Shared Core لازم است (خارج از §9 بدون تأیید شما) |
| Startup Filters | تب نیست | OUT OF SCOPE — خود Help آن را فقط برای Oracle/SQL Server می‌داند |
| Personal Information | تب نیست | باز — مسیر پروفایل حساب وجود دارد؛ یکپارچه‌سازی با دیالوگ انجام نشده |

## ۴) مواردی که آگاهانه تغییر نکردند

- ستون‌های `Budgeted Units` و `Latest Max Units` در ثبت Resources عدد ذخیره‌شده را چاپ می‌کنند؛ «Unit of Time» برای این دو در Help محل دیگری تعریف شده و وصل‌کردنشان به `formats.units` بدون تصمیم محصول، داده را جابه‌جا نشان می‌دهد. ثبت به‌عنوان باز.
- `label` انکام مبنای نرخ (`per_day`) در تب Rates ترجمه نشده است؛ این یک نقص برچسب/زبانی است، نه نقص اتصال ترجیح، و در صف جدا نگه داشته شد تا با §5 (خارج از حوزهٔ ظاهری) قاطی نشود.
- پروفایل خلاصهٔ منبع (`resource-usage.ts`) عمداً قالب پول نگرفت؛ مقادیر آن «ساعت ظرفیت» است نه مبلغ.

## ۵) بازگشت‌پذیری (Regression)

- مجموعهٔ آزمون‌های واحد: `npx tsx --test src/*.test.ts` → 1445 آزمون، 1445 pass، 0 fail (پس از آخرین تغییرات).
- تایپ‌چک: `npx tsc -p tsconfig.test.json --noEmit` و `npm run build` بدون خطا؛ باندل‌ها از منابع جدیدترند.
- سه آزمون واحد که انتظار «عدد خام» داشتند به‌دلیل همین اصلاحات به‌روزرسانی شدند و دلیلشان در کامنت کنار آزمون نوشته شده است (`workspace-activity-details.test.ts:251` با `1,200.00`)؛ هیچ شکست محصولی با تغییر انتظار سبز نشده — هر تغییر انتظار با یک آزمون جدید که «فرمت از ترجیح می‌آید» را ثابت می‌کند جبران شده است.

## ۶) شاخص شواهد

- `logs/v3final-assignments-v26.log` — 16/16 scenario، `SPEC_EXIT=0` (head `42fda74`).
- `logs/v3prefs3-table-layout-line-numbers-prefs-v26.log` و `logs/v3prefs4-…` — 8/8 scenario، `SPEC_EXIT=0`؛ گزارش JSON صحنهٔ ۰۷ شامل `tabs`, `defaults`, `dayFirst`, `timePreviews`, `currencyPreviews`, `calendarBase`, `percentage`, `savedFormats`.
- `logs/v3prefs-table-layout-line-numbers-prefs-v26.log` (برچسب v3prefs، exit 1) — شاهد نقص محصول سطر ۸ (`default date sample is 2026-03-05T14:07:00`).
- `logs/v3prefs2-…` (exit 1) — شاهد اینکه انتظار قبلی من دربارهٔ «تقویم بدون مبنا» با دادهٔ واقعی ناسازگار بود؛ طبق §6 این خطای Harness تشخیص داده شد و آزمون داده‌محور جای آن گرفت (نه سبز کردن با تغییر بی‌دلیل).
- `logs/v3resreg-resources-v26.log` (برچسب v3resreg، exit 1) — شاهد BEFORE سطر ۱۵: دو فرمت پول در یک پنجره.
- `logs/v3resreg2-resources-v26.log` (exit 0) — «Scenarios: 14 passed, 0 failed» پس از `money()`.
- پوشه‌های شواهد: `docs/workspace/evidence/<spec>-audit-2026-12-02-qoder-<label>/` با اسکرین‌شات‌های هر صحنه.

## ۷) وضعیت در Preview رسمی

طبق §2 تنها Preview رسمی مرجع پذیرش است؛ تا زمانی که این شاخه Merge/Deploy نشده (ممنوع بدون تأیید صریح شما، §9)، پذیرش روی Preview رسمی **BLOCKED** است و همهٔ شواهد بالا روی زمان‌اجرای محلی (`construction_pm.preview` با پرت‌های 4735–4737) تولید شده‌اند.

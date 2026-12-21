# چک‌لیست شاهد Preview — Admin › Currencies (G57530-01 §6، چاپ‌شدهٔ pp. 52-53)

تاریخ: ۲۰۲۶-۱۲-۰۵ · واحد: AD-03 (Currencies) · مرجع: `G57530-01` §6 «Admin, Currencies» و p. 59 (Enable Password Policy) · PR: #2280 · کلید راهنما: `ENG-WS-ADMIN` · مسیر کد: `apps/web/src/workspace-administration.ts` (تب `currencies`) — `administration_api.py` — `admin_currencies` در migration step 34

این برگه برای یک نشست ۱۰ دقیقه‌ای است: مالک محصول در پنل Browser نشست معتبر خودش را دارد، فقط کلیک می‌کند؛ هر مرحله یک درخواست شبکه و یک پیام UI دارد که باید دیده و ثبت شود. هیچ مقداری از گذرواژه یا کوکی در هیچ مرحله‌ای ثبت نمی‌شود.

## ۰) مرزها (بدون استثنا)

- رمز/توکن خوانده، چاپ یا ذخیره نمی‌شود؛ ابزار فقط کلیک روی کنترل‌های صفحه و خواندن پاسخ‌های `/administration/…` است.
- حساب `GLOBAL_ADMIN` دست‌نخورده می‌ماند (نه به‌عنوان حساب آزمایشی، نه در جدول ارز).
- حساب آزمایشی که برای چرخه ساخته می‌شود در پایان حذف می‌شود.
- Issue #2254، محیط Production و دسترسی مستقیم به DB انجام نمی‌شود. مهاجرت step 34 را خودِ boot اعمال می‌کند؛ اگر اعمال نشده، شاهد «خطای جدول ارز» ثبت و گزارش می‌شود — نه دستی اصلاح.

## ۱) پیش‌نیاز (۳ دقیقه)

1. PR #2280 merged به `main` باشد (Checkها سبز).
2. Deployment جدید preview از همان commit merge ساخته شده باشد: `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`.
3. نشانهٔ اعمال step 34: تب **Currencies** با جدول باز می‌شود، نه با `data-admin-currency-error`.
4. نشست مدیریتی (نه `GLOBAL_ADMIN`) معتبر باشد: آدرس `/workbench` باز باشد و به `/login` ریدایرکت نشود. اگر صفحهٔ ورود آمد، چرخه انجام نمی‌شود و فقط همین گزارش می‌گردد.

## ۲) مسیر تا سطح

سازمان (Organization) منوی دسکتاپ → **Administration** → تب **Currencies / ارزها**.
همان سطح از فرمان `admin.currencies` در `workspace-toolbar-registry.ts` (admin-only، آیکون `money`) و از `main.ts` (`pendingAdminTab = "currencies"`) هم باز می‌شود.

## ۳) ثبت خودکار شاهد (یک‌بار، در Console همان تب)

این قطعه هیچ داده‌ای از حساب برنمی‌دارد؛ فقط درخواست‌های `/administration/` و پیام‌های console را در یک آرایهٔ صفحه ثبت می‌کند تا در پایان با یک `copy(...)` تحویل داده شود.

```js
window.__cubiLog = [];
window.__cubiConsole = [];
if (!window.__cubiPatched) {
  const originalFetch = window.fetch.bind(window);
  window.fetch = async (...args) => {
    const url = typeof args[0] === "string" ? args[0] : args[0]?.url ?? "";
    const method = (args[1]?.method ?? "GET").toUpperCase();
    const started = Date.now();
    const response = await originalFetch(...args);
    if (url.includes("/administration/")) {
      let text = "";
      try { text = (await response.clone().text()).slice(0, 400); } catch {}
      window.__cubiLog.push({
        at: new Date().toISOString(),
        ms: Date.now() - started,
        method,
        url,
        status: response.status,
        body: text,
      });
    }
    return response;
  };
  for (const level of ["error", "warn"]) {
    const original = console[level].bind(console);
    console[level] = (...parts) => {
      window.__cubiConsole.push(level + ": " + parts.map(String).join(" ").slice(0, 300));
      original(...parts);
    };
  }
  window.__cubiPatched = true;
}
window.__cubiDump = () =>
  JSON.stringify(
    { recordedAt: new Date().toISOString(), network: window.__cubiLog, console: window.__cubiConsole },
    null,
    2,
  );
"recorder installed";
```

برای دیدن فقط درخواست‌های ارز: `__cubiLog.filter(r => r.url.includes("currencies"))` — و در پایان `copy(__cubiDump())`.

## ۴) چرخهٔ create / edit / re-key / delete

`BASE` = `/api/projects/<project_id>/administration` (همان که در ردیف‌های `__cubiLog` دیده می‌شود).

| # | اقدام (کلیک) | درخواست مورد انتظار | پیام/نشانهٔ مورد انتظار روی صفحه | نتیجه |
|---|---|---|---|---|
| M1 | تب Currencies را باز کن | `GET BASE/currencies` → 200 | یک ردیف پایه با `data-admin-currency-row data-currency="USD" data-base="1"`، دکمهٔ **Reconfigure** و **هیچ** `data-admin-currency-delete="USD"` (p. 53: پایه فقط بازپیکربندی می‌شود)؛ `revision` پایه 0 تا اولین نوشتن | |
| M2 | **Add** → شناسهٔ آزمایشی (مثلاً `TST`)، نام، نماد، نرخ `0.5`، اعشار `0`، جداکنندهٔ هزارگان «فاصله»، قالب منفی `parentheses` → ذخیره | `POST BASE/currencies` با هدر `Idempotency-Key` → 200 | `TST (…) saved.` / «… ذخیره شد.» + ردیف تازه با `data-base=""` و `revision=1`؛ preview مبلغ بلافاصله قالب جدید را نشان می‌دهد | |
| M3 | روی همان ردیف **Edit** → نرخ را `0.4` و جداکنندهٔ اعشار را `,` کن → ذخیره | `PATCH BASE/currencies/TST` با بدنهٔ `expected_revision` → 200 | پیام «ذخیره شد» و در جدول همان `TST` با نرخ و اعشار تازه؛ `revision` یکی بالا رفته | |
| M4 | **Re-key**: **Edit** روی `TST` → فیلد شناسه را به `TST2` عوض کن → ذخیره | `PATCH BASE/currencies/TST` (آدرس با شناسهٔ **قبلی**) و `currency_id: "TST2"` در بدنه → 200 | در جدول فقط `TST2` هست و `TST` رفته؛ اگر `TST` ارز نمایش بود، انتخاب نمایش هم به `TST2` مانده باشد (§6: re-key انتخاب را گم نمی‌کند) | |
| M5 | **Display amounts in** → `TST2` | `PUT BASE/preferences/view-currency` با `currency_id` و `expected_revision` → 200 | `Amounts display in TST2.` / «مبالغ به TST2 نمایش داده می‌شوند.» + جملهٔ تبدیل: `10 USD displays as …` که هر دو جهت (نمایش و ذخیره‌سازی) را می‌گوید | |
| M6 | در فیلد مبلغ پیش‌نمایش `250` را تایپ کن | `GET BASE/currencies/convert?amount=250` → 200 | جملهٔ تبدیل با همان عدد بازمحاسبه می‌شود (`display_amount` و `stored_amount` پر، نه خالی) | |
| M7 | **Delete** روی `TST2` | `DELETE BASE/currencies/TST2?expected_revision=<n>` → 200 | اگر ارز حذف‌شده ارز نمایش بود: `Currency deleted; amounts display in the base currency again.` وگرنه `Currency deleted.`؛ ردیف از جدول می‌رود و انتخاب نمایش به «ارز پایه» برمی‌گردد | |
| M8 | تب **Audit History** | `GET /api/projects/<id>/audit?limit=200` → 200 | رویدادهای `currency` برای create / update / delete با همان شناسه‌ها دیده می‌شود (نه فقط پیام سبز) | |
| M9 | **F5** و دوباره تب Currencies | `GET BASE/currencies` → 200 | پس از بازخوانی، جدول به حالت پاکِ پایان M7 است (پایه `USD`، بدون `TST*`) — شاهد اینکه نوشتن‌ها واقعاً ذخیره شده‌اند نه state محلی | |
| M10 | تب **Users** → چک‌باکس **Enable Password Policy** | `GET BASE/users` → 200 | حالت چک‌باکس همان چیزی است که قبل از چرخه بود. این سطر، گارد هم‌زمانی step 33 (Users) و step 34 (Currencies) روی یک ردیف preferences است | |

دو شاهد اختیاری که نقص‌های رایج را می‌گیرند:

- **M-gate**: با یک حساب viewer وارد همان صفحه شو → هیچ کنترل نوشتنی (`data-admin-currency-form`, Delete) رندر نشود و جدول فقط‌خواندنی باشد.
- **M-conflict**: دو تب هم‌زمان باز کن، در یکی `TST` را ویرایش و ذخیره کن، در دیگری هم با `revision` کهنه ذخیره کن → پیام `Currency was not saved (ADMIN_CURRENCY_REVISION_CONFLICT)` و برگشت به جدول بدون نوشتن دوباره.

## ۵) پاک‌سازی (همان نشست)

1. هر ارز آزمایشی که باقی مانده (مثل `TST2`) با **Delete** حذف شود؛ `USD` باید ردیف پایهٔ تنها باقی‌مانده باشد.
2. اگر `Reconfigure` روی پایه آزمایش شد، `currency` / `name` / `symbol` پایه به `USD` برگردد و `GET BASE/preferences` همان `USD` را نشان دهد.
3. اگر حساب آزمایشی ساخته شد، از همان تب Users حذف شود (`GLOBAL_ADMIN` هرگز).
4. `copy(__cubiDump())` را در گفت‌وگو بفرست — خروجی فقط مسیر، متد، کد وضعیت و تکه‌ای از بدنهٔ پاسخ‌های `/administration/…` است.

## ۶) قالب گزارش نهایی

```
Preview: <deployment url> @ <commit> · migration ledger: step 34 applied <بله/خیر>
M1 … M10: هر سطر = (زمان، کلیک، `METHOD path`، status، پیام UI، خطای console/network یا «none»)
نتیجه: PASS / PASS با نکته / BLOCKED (<دلیل: نشست نامعتبر، step اعمال‌نشده، …>)
پیوست: خروجی __cubiDump()
```

## ۷) وضعیت اجرا — ۲۰۲۶-۱۲-۰۵: «معلق تا اتصال تب»

تب مالک در پنل Browser همین نشست دیده شد و نشست معتبر است: `…/app?project=67d1ccd9-a4ff-40c7-8947-19f8f642db35&view=live` با عنوان «فضای کاری کوبی» (نه `/login`). پیش‌نیازهای ۱، ۲ و ۴ از همان تب، فقط‌خواندنی تأیید شد:

| بررسی | نتیجهٔ واقعی |
|---|---|
| `GET /api/session` | 200 · `global_admin` · انقضا `2026-12-06T00:49:23Z` (هیچ کوکی/رمزی خوانده یا ذخیره نشد) |
| `GET /api/health/ready` | 200 · `components.database.healthy: true` · بدنهٔ `schema` با سابقهٔ مهاجرت |
| `GET BASE/currencies` | 200 · `contract_version: p6-administration-api.v1` · ردیف پایه `USD` |
| `GET BASE/preferences` | 200 · کلیدهای `view_currency` و `password_policy_enabled` هر دو در پاسخ‌اند (step 33 + 34 اعمال‌شده) |
| DOM نوار ابزار | فرمان `admin.currencies` رندر شده: یک نمونهٔ enabled و یک نمونهٔ disabled با دلیل `cp-tool-reason-administrator-enterprise.currencies` |
| console صفحه | ۰ پیام error/warn |

**M1 تا M10 اجرا نشد (معلق تا اتصال تب).** هر تلاش برای عمل pointer روی همان تب با این خطای SDK برگشت:

```
NATIVE_BROWSER_VIEWPORT_UNAVAILABLE: In-app Browser did not provide an attached surface with a
positive viewport within 1000ms (operation=click, viewport=458x323, visible=false, attached=false,
cdpAttached=true, visibilityState=hidden).
```

و `tab.activate()` نیز «The selected Browser tab did not become visible. Open this conversation's Browser and retry activation.» را برمی‌گرداند. طبق قرارداد ابزار، به‌جای کلیک واقعی از کلیک ساختگی (`evaluateScript`) استفاده نشد؛ بنابراین **هیچ نوشتنی روی Preview انجام نشده** و بخش پاک‌سازی (۵) چیزی برای پاک کردن ندارد — فقط تب مالک باز مانده است.

**نکتهٔ واحد که از همین بازبینی read-only درآمد:** مسیر `PUT …/preferences` کلیدِ غایب `view_currency` را مثل مقدار خالی تفسیر می‌کرد و انتخاب ارز نمایش را پاک می‌کرد، درحالی‌که کلاینت وب (`workspace-administration.ts`) وقتی کنترلِ انتخاب ارز نمایش ندارد آن کلید را اصلاً نمی‌فرستد. با همان قرارداد «غایب = بدون تغییر» که برای چک‌باکس p.59 اعمال شده اصلاح شد و تست `test_preferences_put_without_the_key_keeps_the_view_currency` در `tests/test_admin_currencies_v26.py` اضافه شد (قبل از اصلاح قرمز: `'' == 'EUR'`، بعد از اصلاح سبز).

## ۸) واحد ۴ — Financial Periods و تقویم دورهٔ مالی — ۲۰۲۶-۱۲-۰۶: «معلق تا اتصال تب»

دامنهٔ واحد (G57535-02، صفحات چاپی) در کد بسته شد؛ شاهد Preview بسته نمی‌ماند چون عمل pointer هنوز ممکن نیست. کامیت‌های محلی (بدون push و بدون merge):

| گام | Help | کامیت |
|---|---|---|
| Delete یک گروه دوره (اگر حتی یک دوره actual گذشته دارد، هیچ‌کدام حذف نمی‌شود) | p.24 | `ae7ebbe4f` |
| ثبت تقویم‌های دورهٔ مالی، انتساب به پروژه، دروازهٔ امتیاز سراسری | p.21، p.22، p.24، فصل 14 | `2f8ac87d0` |
| تب Calendars در پنجرهٔ Administration + بستن API به composition پروداکشن + step مهاجرت ۳۵ | pp.21-24 | `dbac35ec1` |
| اصلاح تست peak RSS (خطای جمع‌آوری روی ویندوز) | — | `790b61a03` |

وضعیت واقعی:

- وب: تب «تقویم‌های دورهٔ مالی» ثبت سازمان را با یک ردیف Default نشان می‌دهد؛ Add و Modify (ID ثابت، طبق p.22)، جابه‌جایی Default به ردیف دیگر، انتساب و برداشتن انتساب (فصل 14) و Delete را انجام می‌دهد و متن رد را با ارجاع صفحه بازمی‌گرداند. پارسر fail-closed است: دو Default، یا Default اعلام‌شده‌ای که هیچ ردیفی حمل نمی‌کند، رد می‌شود.
- پروداکشن: تا پیش از `dbac35ec1` مسیرهای `/p6/financial-period-calendar*` در اپ مستقر `ROUTE_NOT_FOUND` می‌دادند (فقط در preview بسته می‌شدند) و هیچ step مهاجرتی جدول‌های `p6_financial_period`، `p6_financial_period_calendar` و `p6_financial_period_calendar_assignment` را نمی‌ساخت. step 35 با نام `project-administration-financial-periods` این را جبران می‌کند؛ **روی Preview هنوز اعمال نشده** (دفترچهٔ مهاجرت در آخرین بررسی فقط‌خواندنی روی step 34 بود) و تا اتصال تب، اعمال و شاهدش معلق است.
- مرزهای صادق: رد `has_periods` coarse است — می‌پرسد «آیا این پروژه هیچ دوره‌ای دارد؟»، چون دوره‌ها کلید تقویم ذخیره نمی‌کنند و متن چاپی تقویم را «the financial period calendar containing the period you want to delete» معرفی می‌کند. دو کد `FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS` و `FINANCIAL_PERIOD_CALENDAR_IN_USE` استنباط از متن چاپی‌اند، نه نقل‌قول.
- تست: `apps/web` — ۱۶۲۱ PASS / ۰ FAIL و `tsc --noEmit` تمیز (۲۲ تست جدید همین واحد در `workspace-administration.test.ts`). پایتون — ۴۷ PASS / ۵ SKIP در معماری + مهاجرت + مخازن تقویم و ۳۹ PASS در API/مخزن تقویم. سه تست جدید live PostgreSQL در `tests/integration/test_production_financial_periods_postgres_live.py` بدون `CONSTRUCTION_PM_POSTGRES_DSN` اسکپ می‌شوند، یعنی شاهد route واقعی روی دیتابیس مستقر هنوز ثبت نشده است.
- چرخهٔ M1…M10 برای واحدهای ۱، ۲، ۳ و ۴ همچنان «معلق تا اتصال تب» است؛ هیچ نوشتنی روی Preview انجام نشده و تب مالک بسته نشده.

## ۹) واحد ۵ — Consent Notices — ۲۰۲۶-۱۲-۰۶: «معلق تا اتصال تب»

دامنهٔ واحد (G57535-02، صفحات چاپی) در کد بسته شد؛ شاهد Preview بسته نمی‌ماند چون عمل pointer هنوز ممکن نیست. کامیت‌های محلی (بدون push و بدون merge):

| گام | Help | کامیت |
|---|---|---|
| پنج نوع consent، متن و hash آن، Enable و جدول پاسخ‌ها در مخزن (SQLite + دوقلوی Postgres) | ch.14 p.38-39، ch.12 p.2 | `8b42c6146` |
| سرویس + API: ذخیرهٔ هر نوع، ضبط پاسخ، Forget All یک نوع، و جدول پذیرش با سه حالت چاپی | ch.14 p.168، ch.12 p.3 | `468e19aec` |
| تب «Consent Notices» و تب «Status of User Acceptance» در پنجرهٔ Administration (Modify/Preview/Copy/Print، Email، Forget All) + step مهاجرت ۳۶ | ch.12 pp.2-4، ch.14 pp.38-39، p.168 | `376ba07c2` |
| سمت کاربر: نمایش notice، Accept/Reject و Forget User Acceptance در User Preferences | ch.14 p.112، Getting Started pp.1 و 80 | `9afc65522` |

وضعیت واقعی:

- پنج نوع دقیقاً همان لیست چاپی p.38 است (`add_resources, add_users, download_data, login_page, visualizer_login`)؛ حدس قبلی «پنج دستهٔ حریم خصوصی» حذف شد و تست `test_the_consent_type_list_is_the_one_the_dialog_prints` همان لیست را میخکوب می‌کند.
- یک پاسخ با ویرایش متن بی‌اعتبار می‌شود: هر ردیف پذیرش `accepted_text_hash` حمل می‌کند و `ConsentAcceptance.status_for` با mismatch همان «Not Responded» چاپی را برمی‌گرداند — نه حذف تاریخچه.
- دکمهٔ Email مخاطب را از همان خوانش وضعیت محاسبه می‌کند (rejected و not_responded طبق ch.12 p.3) و **هیچ ایمیلی نمی‌فرستد**؛ هیچ endpoint ارسال از سطح مدیریت ساخته نشد.
- مرزهای صادق: رد متن خالی (`ADMIN_CONSENT_MESSAGE_REQUIRED`) استنباط از دو جملهٔ چاپی است، نه نقل‌قول (D-508). ردیف جدول از register کاربران ساخته می‌شود و پاسخی که ردیف register ندارد با user id در ستون نام و ایمیل/تلفن خالی فهرست می‌شود — fallback ثبت‌شده، نه هویت ساخته‌شده (D-509).
- تست: `tests/test_admin_consent_notices_v26.py` — ۳۰ PASS. وب: تست‌های تب مدیریت + سمت کاربر در `workspace-administration.test.ts` (بخش کامل در ۱۰).
- چرخهٔ M1…M10 برای واحدهای ۱ تا ۵ همچنان «معلق تا اتصال تب»؛ هیچ نوشتنی روی Preview انجام نشده و تب مالک بسته نشده.

## ۱۰) واحد ۶ — Options › General tab — ۲۰۲۶-۱۲-۰۶: «معلق تا اتصال تب»

کامیت محلی: `7e8516092` (backend + وب + تست‌ها + Decision Register D-601…D-605).

- سه فیلد، دقیقاً همان سه رویهٔ ch.12 چاپی p.5 و همان سه تعریف ch.14 چاپی p.72 (اصلاح شد: این تعریف‌ها بعد از فوتر «Page 71 of 187» و پیش از «Page 72 of 187» می‌آیند؛ صص. ۱–۴ همین فایل قبلاً درست بود): Code Separator («The character that separates cost account and activity codes to indicate hierarchy levels»)، Starting Day of Week، و Activity Duration. p.4 چاپی می‌گوید separator سراسری فقط زمانی صرف WBS می‌شود که پروژه separator خودش را نداشته باشد، و p.3 چاپی «all users can view… special security privileges to edit» — همان دروازهٔ GET/PUT که تست `test_every_role_can_view_the_general_tab_and_only_admins_edit_it` تثبیت می‌کند.
- مقدار پیش‌فرض اختراعی وجود ندارد: هیچ صفحه‌ای مقدار شروع چاپ نمی‌کند، پس فیلد تنظیم‌نشده رشتهٔ خالی است، رشتهٔ خالی مقدار ذخیره‌شدهٔ مجاز و به‌معنای «پاک شد» است (D-601). دو نکتهٔ چاپی p.5 هم پیاده شده: تغییر week start روی «all global, project, and resource calendars» می‌نشیند و duration جدید فقط روی فعالیت‌هایی که بعد از تغییر ساخته می‌شوند.
- ردیف باز (در همین Dها ثبت شده، نه انجام‌شده): بند اول بسته شد - از 2026-12-21 ستون‌های هفته از `week_start_day` می‌خوانند (D-602، واحد ADM-004e: پنجرهٔ تقویم، نمودار میله‌ای و نمای فعالیت تب Tracking، بازه‌های دورهٔ ذخیره‌شدهٔ کاوشگر منبع و سطل‌های مصرف منابع، هر دو ترکیب و بدون راه‌اندازی مجدد؛ شاهدش `tests/test_p6_week_start_day_v26.py`). بند دوم هنوز باز است: مسیر ساخت فعالیت هنوز `default_activity_duration` را اعمال نمی‌کند (D-603). دو مورد p.72 که عمداً دست نخورد (جزئیات و نقل‌قول کامل در D-605): چک‌باکس «Finish date filters…» و تعارض «Password Policy … marked by default» با G57530-01 چاپی p.59 (D-605).
- پروداکشن: step 37 با نام `project-administration-general-options` سه ستون `code_separator`، `week_start_day`، `default_activity_duration` را اضافه می‌کند؛ **روی Preview steps 35، 36 و 37 هنوز اعمال نشده‌اند** (دفترچهٔ مهاجرت در آخرین بررسی فقط‌خواندنی روی step 34 بود) و تا اتصال تب، اعمال و شاهدشان معلق است.
- تست: پایتون — `tests/test_admin_general_options_v26.py` ۳۸ PASS (مجموع با فایل consent: ۶۸ collected، ۰ fail). وب — `npx tsx --test src/*.test.ts`: **۱۶۴۳ PASS / ۰ FAIL** و هر دو typecheck تمیز (`tsc -p tsconfig.test.json` و `tsc --noEmit -p tsconfig.json`)؛ `workspace-administration.test.ts` در این حالت ۱۱۶ تست دارد (۶ تست جدید همین گام: parity ثابت‌ها، parse/legacy، PUT با و بدون کلیدها، composition و ذخیره، پیام رد، و حالت viewer).
- رگرسیون صادق: تست قبلیِ WBS rename به‌دلیل قاعدهٔ «ردیف کامل را برگردان» حالا سه کلید General را هم در بدنهٔ PUT می‌برد؛ انتظارش با همان سه مقدار خالی به‌روزرسانی شد و نه اینکه شل شود.
- چرخهٔ M1…M10 برای واحدهای ۱ تا ۶ همچنان «معلق تا اتصال تب»؛ هیچ نوشتنی روی Preview انجام نشده، حساب آزمایشی‌ای ساخته نشده که لازم باشد پاک شود، و تب مالک بسته نشده.

### گام ۱۰-ب — مصرف‌کننده‌های همان سه فیلد (D-602 و D-603 بسته شد)

- backend: `split_activity_duration` در `administration_persistence.py` (همان‌جا که `validate()` هم استفاده می‌کند) و `administration_default_duration()` در هندلر `POST /api/projects/{p}/p6/activities`. پیش‌فرض فقط وقتی اعمال می‌شود که بدنه هیچ‌کدام از `duration_value` و `duration_unit` را نداشته باشد و رکورد از قبل وجود نداشته باشد — همان قید چاپی p.5 که فعالیت‌های قبلی دست‌نخورده می‌مانند. `null` صریح همچنان رد می‌شود (معنای PATCH تغییر نکرد).
- تنگ‌سازی عمدی: `src/construction_pm/scheduling/time_duration.py` برای فعالیت فقط `working-day` و `working-hour` را می‌شناسد (شش حرف `m h d w mo y` که در RATE_UNITS هستند به نرخ منبع مربوط‌اند، نه duration فعالیت). پس `d`/`h` اعمال می‌شوند و `w`/`mo`/`y`/`m` عملاً اعمال نمی‌شوند؛ تبدیل آن‌ها به ضرایب Hours per Time Period نیاز دارد که تب Time Periods هنوز پیاده نشده — هیچ ضرایبی اختراع نشد، فقط در D-603 و تست ثبت شد.
- web: صفحهٔ تقویم در mount از `resolveWeekStartDay` می‌خواند و `weekOrder` هم سرستون‌های هفته و هم خانه‌های خالی ابتدای ماه (`buildCalendarMonth(..., weekStartDay)`) را می‌چرخاند؛ برچسب هر ستون به weekday واقعی‌اش چسبیده می‌ماند. مقدار خالی/ناشناخته/ردشده layout دوشنبه‌محور قبلی را نگه می‌دارد. فرم «افزودن فعالیت» از `activityDurationDefault` پیش‌پر می‌شود و `onPreferencesSaved` در main.ts کش پروژه را باطل و دوباره از سرور می‌خواند.
- تست: پایتون — ۵ تست جدید در `tests/test_admin_general_options_v26.py`؛ اجرای `test_admin_general_options_v26.py` + `test_p6_activity_master_routes.py` = **۵۶ PASS / ۰ FAIL (۱۶۷.۶۲s)**. وب — **۱۶۵۱ PASS / ۰ FAIL** در `npx tsx --test src/*.test.ts` و هر دو typecheck تمیز؛ `workspace-view.test.ts` ۱۲۷ تست و `workspace-calendars.test.ts` ۲۶ تست (۵ جدید) با ۰ fail.
- still open: بقیهٔ واحد ۶ — invalid file types و site allow list (ch.12 چاپی pp.3-4)، Data Limits، تب Time Periods/default workhours، abbreviations، Online Help، Industry Type، و تب‌های Reports/Options.

### گام ۱۰-پ — تب Options: Invalid document types (D-606 بسته شد، D-607 باز ماند)

- source: `src/construction_pm/administration_persistence.py` — ثابت `RECOMMENDED_INVALID_DOCUMENT_TYPES` (همان هفت نوع چاپی ch.12 p.3)، `parse_invalid_document_types` و ستون `invalid_document_types` در `PREFERENCE_DEFAULTS`، دیتاکلاس، `validate()`، `as_dict()`، هر دو DDL، حلقهٔ همگرایی SQLite، هر دو SELECT و هر دو INSERT.
- مصرف‌کننده: `administration_invalid_document_types()` در `http/project_lifecycle_routes.py` فهرست ذخیره‌شده را در همان لحظهٔ بارگذاری می‌خواند و به `validate_document_content(..., invalid_extensions=...)` در `document_storage.py` می‌دهد؛ تطبیق با پسوندی است که سرور از content type می‌سازد نه اسمی که کاربر تایپ کرده، پس بایت CSV با نام `ledger.pdf` هم رد می‌شود (`INVALID_DOCUMENT_TYPE`). `.jpeg` به `.jpg` خوانده می‌شود چون همان چیزی است که لایهٔ ذخیره برای `image/jpeg` نگه می‌دارد.
- صادق‌بودن دربارهٔ حد field: این فهرست فقط accept-list موجود را تنگ می‌کند؛ نوعی که محصول هرگز نمی‌پذیرد با فهرست هم باز نمی‌شود، و درواژهٔ ضدویروس (`document_scan`) جدا می‌ماند — همان جملهٔ چاپی p.3 که «This is not intended to replace robust virus checking software and procedures». هیچ‌یک از تست‌ها این field را جای اسکن معرفی نمی‌کند.
- پروداکشن: step 38 با نام `project-administration-document-security`؛ مثل steps 35-37 **روی Preview اعمال نشده** (دفترچهٔ مهاجرت در آخرین بررسی فقط‌خواندنی روی step 34 بود) و چرخهٔ Preview همچنان معلق است.
- وب: فیلد `admin-invalid-document-types` در فرم ترجیحات، placeholder همان هفت نوع، یادداشت زندهٔ `data-admin-document-types-hint` (چه چیزی رد می‌شود + محدودیت چاپی ضدویروس) و دکمهٔ «فهرست پیشنهادی» که فقط تایپ می‌کند و نمی‌نویسد. `savePreferences` کلید را وقتی caller آن را ندارد حذف می‌کند تا PUTهای داخلی (rename و view-currency) فهرست را پاک نکنند.
- تست: پایتون — ۶ تست جدید در `tests/test_admin_general_options_v26.py` (پارس/توصیه، round-trip، شش شکل غلط مردود، حذف‌نشدن کلید در PUT بدون کلید، رد در مسیر بارگذاری، و خالی‌بودن = بی‌اثر). وب — ۵ تست جدید در `workspace-administration.test.ts` + دو تست قبلی که سفت شدند (parse و بدنهٔ PUT).
- هم‌زمانی (طبق دستور مالک، قبل از commit بررسی شد): خط موازی Administration در clone دوم (`Documents/GitHub/cubi-eng-admin`، شاخهٔ `feat/eng-admin-module-access-enterprise`) همین حالا `administration_persistence.py` (+۵۰)، `administration_application.py` (+۱۵) و `http/project_lifecycle_routes.py` (+۵) را uncommitted دارد و commitهای `4a674bcb9` (Data Limits) و `030a443d5` (Time Periods) را زده است. تداخل فیزیکی نیست (do clone جدا، بدون push/merge) اما **تعارض متنی در سه فایل مشترک و شمارهٔ migration هنگام merge قطعی است** (سرتاسر PRODUCTION_STEPS آن شاخه روی step 34 تمام می‌شود). به همین دلیل site allow list در این گام پیاده نشد و فقط با نقل‌قول‌ها و قاعدهٔ wildcard در D-607 ثبت شد؛ گام بعد یا در فایل‌های جدید انجام می‌شود یا بعد از آزادشدن آن فایل‌ها.

### گام ۱۰-ت — Exception Site List: قواعد در فایل جدید، تب به گام بعد موکول (D-607)

- `src/construction_pm/exception_sites.py` (فایل جدید، بی‌ضرر برای خط موازی): شش پیشوند چاپی p.4، `normalize_site_template` (قاعدهٔ «paths cannot contain spaces، %20 جای فاصله» و الزام پیشوند پروتکل)، `site_template_matches`، دیتاکلاس `ExceptionSite` برای چک‌باکس «Marked websites are launchable by users»، و `resolve_site_launchable` که قاعدهٔ چاپی «A selected item with a wildcard … overrides an unselected item» را می‌دهد.
- تست: `tests/test_exception_sites_v26.py` — **۲۳ PASS**؛ هر دو مثال چاپی با هر دو منفزش (`http://` و `.../projectnano/document`؛ و «something between https:// and magnacorp.com» برای `https://magnacorp.com`)، باز بودن `https://*`/`http://*`، و دو حالت override/بدون override.
- دو انتخاب که p.4 درباره‌شان چیزی چاپ نمی‌کند و به‌همین‌دلیل در D-607 ثبت شده‌اند نه به‌عنوان نقل‌قول: `*` از `/` رد نمی‌شود (وگرنه منفیِ چاپی `/projectnano/document` حفظ نمی‌شد)، و آدرسی که فاصلهٔ خام دارد با هیچ الگویی launchable نمی‌شود.
- دست‌نخورده در این گام: جدول/ستون ذخیره، endpoint و چک‌باکس/Add/Delete در تب مدیریت — همه در سه فایل مشترکی که خط موازی الان uncommitted دارد. به‌محض آزادشدن آن فایل‌ها، همان ماژول پشت route و UI می‌نشیند.

### گام ۱۰-ث — کامیت محلی ۱۰-پ/۱۰-ت و شاهد درواژهٔ کامل

- پایتون (دروازهٔ کامل، ۲۲ فایل): **۲۶۳ PASS / ۲ SKIP / ۰ FAIL در ۶۳۶.۵۲s** — یعنی همان ۲۴۰ تست قبلی (که چهار تای آن به‌خاطر step 38 و ستون جدید قرمز شده بود و فقط انتظاراتشان اصلاح شد، نه حذف) به‌علاوهٔ ۲۳ تست `test_exception_sites_v26.py`. چهار اصلاح: سه فهرست hardcoded مراحل عقب‌مانده (`[32,33,34,35,36,37,38]`، `[36,37,38]`، `[35,36,37,38]`) و شاخص‌های re-key در `test_postgres_administration_store.py` (`rekey_params[13] == ""` و `[17] == 0`).
- وب: **۱۶۵۶ PASS / ۰ FAIL** (`npx tsx --test src/*.test.ts`) و هر دو typecheck تمیز (`tsconfig.json`، `tsconfig.test.json`).
- commit محلی روی `main` (بدون push/merge/reset/deploy، بدون شاخهٔ جدید): `ca3473cb4` = ۱۸ فایل و ۱۰۶۲ خط افزوده (کد + تست + D-606/D-607 + این چک‌لیست) و `0baddd1a5` = خط branch در `CUBI_V26_EXECUTION_CHECKPOINT.md`؛ اکنون ۲۵ commit جلوتر از `origin/main`.
- خط موازی بعد از commit دوباره دیده شد: clone دوم از `f4f574c72` به `58ca30aeb` رسیده (`030a443d5` Time Periods، `0334845ae` Project Profile، `58ca30aeb` OBS) و `http/project_lifecycle_routes.py` را آزاد کرده، ولی **`administration_persistence.py` و `administration_application.py` همچنان uncommitted** هستند؛ پس hold ذخیره/endpoint/UI سایت‌لیست (D-607) برجا می‌ماند. هیچ فایل uncommitted آن clone دست نخورد (کامیت‌ها فقط در `Documents/consttruction-pm-eng-admin` هستند).
- Preview: بدون نوشتن؛ چرخه همچنان «معلق تا اتصال تب» و stepهای ۳۵–۳۸ روی Preview اعمال نشده‌اند.

### گام ۱۰-ج — D-605: قاعده از Help بسته شد، پیاده‌سازی hold (کد دست نخورد)

- بررسی شرط مالک پیش از شروع: خط موازی در clone دوم به `80fd73c83` رسیده (`80fd73c83` تب Project Access، `58ca30aeb` OBS) و همچنان `src/construction_pm/administration_persistence.py` و `src/construction_pm/administration_application.py` را uncommitted دارد. هر دو ردیف D-605 به همان دو فایل می‌خورند (ستون چهارم General / تغییر مقدار پیش‌فرض `password_policy_enabled`) → طبق دستور، پیاده‌سازی hold و فقط آنچه به آن فایل‌ها نیاز نداشت انجام شد.
- اصلاح شاهد (مهم‌تر از متن): تعریف‌های General tab در ch.14 **چاپی p.72** هستند نه p.71 — صفحه از بعد فوتر «Page 71 of 187» (خط 31725 `pages.txt`) تا فوتر «Page 72 of 187» (خط 31778) می‌آید و خود p.71 دربارهٔ Function Point Estimation است. استناد D-601 تا D-605 و دو ردیف همین چک‌لیست اصلاح شد؛ نقل‌قول‌ها ثابت‌اند و فقط شمارهٔ صفحه درست شد. صص. ۱–۵ ch.12 (file types، site list، General) همان‌طور که قبلاً راستی‌آزمایی شده بودند می‌مانند.
- ردیف ۲ از نقل‌قول کامل p.72 کوچک شد: کل پاراگراف در D-605 آمده و سه عدد چاپی از قبل در `src/construction_pm/security_privileges.py` پیاده‌اند — `POLICY_ON_PASSWORD_MIN_LENGTH = 8`، یک alpha و یک digit (`PASSWORD_POLICY_NEEDS_ALPHA`/`NEEDS_DIGIT`) و `POLICY_OFF_PASSWORD_MAX_LENGTH = 20` برای حالت «up to 20 characters … original password policy». پس اختلاف فقط **مقدار پیش‌فرض چک‌باکس** است (p.72: marked by default در برابر G57530-01 چاپی p.59 و تست‌های واحدهای ۱–۵: خاموش تا مدیر علامت بزند) و یک مقدار در `PREFERENCE_DEFAULTS` است، نه تغییر رفتار → در گام خودش.
- ردیف ۱ دو بلاکر دارد و به همین دلیل فقط به‌صورت قاعدهٔ ثبت‌شده ماند، نه کد یتیم: (الف) ستون ذخیره در همان فایل بلاک‌شده، (ب) محصول هیچ فیلتر Current Day/Week/Month با تاریخ پایان ندارد — grep در `src/construction_pm` و `apps/web/src` برای `timeframe`، `this_week`، `current_week`، `current_month`، `month_start`، `period_bounds` هیچ سطح فیلتری برنمی‌گرداند. برخلاف D-607 که محل مصرف چاپی دارد (`enterprise/pages/projects.ts:706`، `portfolio.ts:171`)، اینجا هلپر خالص یعنی کد بدون مصرف‌کننده.
- تست: تنها تغییر کد در `tests/test_security_profiles_v26.py` است (همان فایل، نه فایل موازی): دو assertion که سقف ۲۰ را طبق p.72 در شاخهٔ «policy روشن» هم تثبیت می‌کنند (`PASSWORD_POLICY_TOO_LONG` برای ۲۱ کاراکتر و `POLICY_ON_PASSWORD_MAX_LENGTH == POLICY_OFF_PASSWORD_MAX_LENGTH == 20`) → **۲۷ PASS / ۰ FAIL در ۱.۴۳s**. بقیهٔ گام فقط docs است، پس درواژهٔ ۱۰-ث پابرجاست: پایتون **۲۶۳ PASS / ۲ SKIP / ۰ FAIL**، وب **۱۶۵۶ PASS / ۰ FAIL**، هر دو typecheck تمیز.

### گام ۱۰-چ — توپولوژی، آزادشدن hold، و قاعدهٔ داوری V-1

- توپولوژی: این خط = `Documents/consttruction-pm-eng-admin`، شاخهٔ `main`، HEAD `b53c192fc`، ۲۷ جلوتر از `origin/main`، tree تمیز. خط فعال Administration = `Documents/GitHub/cubi-eng-admin`، شاخهٔ `feat/eng-admin-module-access-enterprise`، `79353b4a2`، ۱۳ جلوتر از origin. ** دو clone مستقل با دو object store** (`--git-common-dir`: یکی `…/Documents/GitHub/consttruction-pm-platform/.git`، دیگری `…/Documents/consttruction-pm-platform/.git`)؛ فقط از طریق origin هم‌تاریخ‌اند، پس working tree این خط با آن خط یکی نیست.
- hold برداشته شد: دو فایل معلق در clone دوم کامیت شدند → **`4b24e8f85`** (محتوا ویرایش نشد، فقط `git add/commit`). `p6_general_settings.py` هم در همان کامیت آمد چون هر دو فایل آن را import می‌کنند و بدون آن، tree کامیت‌شده unimportable می‌شد. `p6_code_api.py`، `p6_data_limits.py`، `tracking_read_model.py` و تستش در همان clone دست‌نخورده dirty ماندند.
- suite امنیتی/کاربری روی آن کامیت (۱۵ فایل، ۲۶۳.۲۲s): **۲ FAIL / ۱۶۲ PASS / ۲ SKIP**. هر دو قرمزی همان جابه‌جایی ایندکس `general_settings` است (`tests/test_postgres_administration_store.py::test_write_preferences_sends_the_tab_as_one_json_cell` و `::test_update_currency_rekeys_the_preferences_alongside_the_row` که `params[16]` را revision می‌خواهند و حالا JSON cell است) → طبق دستور مالک دست نخورد و فقط گزارش شد.
- واگرایی که merge باید تصمیم بگیرد (نه فقط conflict متنی): آن خط General tab را در **یک سلول JSON** به نام `general_settings` می‌ریزد و `finish_date_filters_use_start` را هم همان‌جا ذخیره می‌کند؛ این خط با step 37/38 **ستون‌های جدا** (`code_separator`، `week_start_day`، `default_activity_duration`، `invalid_document_types`) و duration را رشتهٔ چاپی `"5d"` ساخته. سه فیلد چاپی یکی، دو شکل → merge باید تک‌تک فیلد را انتخاب کند.
- **V-1 (قاعدهٔ داوری جدید)** در سرباز «Standing verdict rules» همین register ثبت شد: استثنای اکانت مالک (`GLOBAL_ADMIN` بدون هیچ فیلتر) عدم‌تطابق با Help شمرده نمی‌شود و هیچ ردیفی به این دلیل PARTIAL/GAP نمی‌شود؛ ملاک، رفتار برای حساب محدود با تست واحد/HTTP است. اعمالش امروز هیچ ردیفی را تغییر نداد: در دلایل PARTIAL/GAP همان inventory (بخش ۱۲)، ماتریس parity ترجیحات و این چک‌لیست، هیچ ارجاعی به حساب مالک/GLOBAL_ADMIN/اجرای فیلترنشده نیست (با grep بررسی شد) — دلایل، رفتار ناقص، نبود سند، یا نبود دادهٔ زنده‌اند.
- ردیف ۳ صف (Help v26 ص. ۸۴) **سبقت گرفته شده است**: `79353b4a2` همان «EPS-level activity codes … based on their project access» را با `privilege_gates.py`، `security_profiles.py`، `administration_api.py` و سه فایل تست پیاده کرده و خودش نوشتهٔ «Secure checkbox/EPS dictionary surface ندارد، ثبت شد نه ساختگی». برای تکرار نشدن، این خط به ردیف بعدی ناهمپوشان می‌رود: **ذخیره + endpoint سایت‌لیست (D-607)** در فایل‌هایی که آن خط الان dirty ندارد؛ UI تب مدیریت چون `workspace-administration.ts` محافظت‌شده است می‌ماند.

### گام ۱۰-۵ — سایت‌لیست D-607: ذخیره + endpoint (step 39) و ثبت ص. ۸۴ به‌صورت ارجاع (D-608)

- صف طبق دستور جلو رفت: **D-607 ذخیره/HTTP روی این خط کامیت شد** و ردیف ص. ۸۴ **بدون پیاده‌سازی موازی** فقط از Help خوانده و در D-608 ثبت شد (متن از `be65569c2:docs/reference/help/administration-v26/pages.txt` با `git show` — corpus آن راهنما در این خط وجود ندارد و چیزی checkout نشد).
- step 39 = `project-administration-exception-sites`: یک ستون `exception_sites TEXT NOT NULL DEFAULT '[]'` روی `project_administration_preferences`؛ در DDL هر دو store، در converge جداگانهٔ SQLite (دیفالتش `[]` است نه `''`)، در SELECT/INSERT هر دو، دو keep-current (`rename_wbs_category`، `set_view_currency`) و pass-through `_kept("exception_sites", …)` در PUT ترجیحات. ترتیب ردیف‌ها همان ترتیب تب (چون «sortable» است) و شکل ذخیره `[{"template": …, "is_launchable": …}]`.
- رد کردن نه نوشتن ناقص: هر ردیفی که قانون چاپی ص. ۴ را بشکند (بدون یکی از شش پروتکل، فاصلهٔ واقعی، خالی، یا payload که لیستِ ردیف نیست) → `INVALID_ADMIN_SITE_TEMPLATE` با ۴۰۰. دلیلش در D-607 ثبت شد: ص. ۴ هیچ رفتار «پذیرش قسمتی» چاپ نمی‌کند و حذف بی‌صدای یک ردیف یعنی «مدیر آن را اضافه نکرده».
- دو نقص همان ماژول در همین لا به‌عنوان باگ رفع شد: `__all__` نام `SiteTemplateError` را export می‌کرد که هیچ‌جا تعریف نشده بود (star-import می‌شکست) و `parse_exception_sites` همان نام تعریف‌نشده را catch می‌کرد به‌جای احترام به `None` مستندات `normalize_site_template` — یعنی قالب مردود به‌صورت `ExceptionSite(template=None)` ذخیره می‌شد.
- شواهد: **۷۰ PASS** گروه سریع (`test_exception_sites_v26.py` = ۴۲؛ `test_postgres_administration_store.py`؛ سه تست registry با دنباله‌های `[32…39]` / `[35…39]` / `[36…39]`) و **۱۱۴ PASS در ۶۶۷.۵۸s** گروه HTTP (`test_admin_general_options_v26.py` = ۶۶، `test_security_profiles_v26.py` = ۲۷، `test_administration_api.py`، `test_admin_currencies_v26.py`)؛ هیچ FAIL. یعنی ردیف‌های سایت‌لیست از همان سطح HTTP که dialog استفاده می‌کند رفت‌وبرگشت می‌کنند. **۱۳۲ PASS در ۲۹۱.۰۵s** گروه مجاور (`route_wiring` معماری، `test_administration_production_composition`، `test_admin_categories_v26`، `test_enterprise_dashboard*`، `test_user_directory_http`، `tests/knowledge/test_assistant`، `test_corpus_retrieval`، `test_database_migration_parity`) تا این مطمئن شویم ستون جدید هیچ چیزی بیرون Unit 6 را جابه‌جا نکرده.
- چیزی که هنوز نیست و چرا: UI Add/Delete (فایل محافظت‌شدهٔ خط دیگر) و affordance دو‌کلیک Launch در UDF/project websites/Notebook topics → `resolve_site_launchable` هنوز consumer محصولی ندارد و فقط تست واحد دارد؛ به‌جای ساخت کنترل تزئینی، در D-607 ثبت شد.
- V-1 روی D-608 هم اعمال شد: تقدم «account بدون assignment» در `evaluate_project_access_gate` همان استثنای اکانت مالک است، پس عدم‌تطابق شمرده نمی‌شود و داوری از تست‌های حساب محدود است.
- Preview: همچنان «معلق تا اتصال تب»، بدون نوشتن؛ stepهای ۳۵–۳۹ آنجا اعمال نشده‌اند. اکانت تستی ساخته نشد که حذف شود.

### گام ۱۰-۶ — D-605 ردیف ۲: پیش‌فرض علامت‌خوردهٔ Password Policy (step 40) و باگ savepoint که ۴۰۰ جعل می‌کرد

- صف ادامه یافت (بدون سؤال برگشتی): **D-605 ردیف ۲ با step مهاجرت خودش کامیت شد**؛ ردیف ۱ همچنان فقط قاعده است چون سطح فیلتر Current Day/Week/Month با تاریخ پایان وجود ندارد و جعل نشد.
- اصلاح مهم Help-خوانی (نه تصمیم محصول): بازخوانی فصل ۸ `be65569c2:docs/reference/help/administration-v26/pages.txt` (چاپی p. 59) نشان داد آن صفحه **هیچ حالت شروعی چاپ نمی‌کند** — فقط قاعدهٔ مشروط: «اگر چک‌باکس Enable Password Policy cleared باشد، رمز ۱ تا ۲۰ کاراکتر؛ اگر selected باشد، حداقل ۸ کاراکتر با یک alpha و یک numeric». پس «تعارض» ثبت‌شده در نسخهٔ اول این ردیف خوانش اشتباه من بود و `False` پیش‌فرض یک انتخاب محصولی بود نه برداشت از Help. تنها صفحه‌ای در هر دو corpus که پیش‌فرض چاپ می‌کند G57535-02 ch.14 چاپی **p. 72** است: «The Enable password policy checkbox is marked by default». متن D-605 با همین نقل‌قول اصلاح شد.
- چه چیزی عوض شد: `PREFERENCE_DEFAULTS["password_policy_enabled"] = True`، هر دو `CREATE TABLE` و ALTER همگرا با `DEFAULT 1`، route ترجیحات در نبود فیلد `True` را نگه می‌دارد، و fallback در `administration_api._password_policy_enabled()` به `True` (fail-toward-the-doc) تغییر کرد. `UserDirectoryService.create_user(password_policy_enabled=False)` عمداً دست نخورد: آن پارامتر راحتیِ لایهٔ پایین است، نه مقدار چاپی dialog.
- **step 40** = `project-administration-password-policy-default`: فقط `ALTER TABLE project_administration_preferences ALTER COLUMN password_policy_enabled SET DEFAULT 1` و **هیچ `UPDATE`**. دلیل در D-605 و در تست ثبت شد: step 33 ستون را با `DEFAULT 0` ساخته، پس یک ردیفِ `0` دقیقاً همان چیزی است که مدیری که باکس را برداشته پشت سر می‌گذارد و p. 72 هیچ قاعده‌ای برای بازنوشتن آن تصمیم چاپ نکرده. `test_a_stored_cleared_row_is_not_retro_fitted` همین را تثبیت می‌کند؛ `test_the_password_policy_checkbox_starts_marked` (پروژهٔ تازه → `password_policy_enabled: true`، در حالی که چهار فیلد بی‌پیش‌فرضِ چاپی طبق D-601 خالی می‌مانند) و `test_an_unrelated_write_keeps_a_cleared_checkbox_cleared` (ذخیرهٔ بعدی که فیلد را ذکر نمی‌کند، پاک‌شدن را برنمی‌گرداند) شهود سطح HTTP‌اند.
- **باگ واقعی که سر راه پیدا شد (لایهٔ تراکنش، نه Unit 6):** PUT ترجیحات بعد از یک ۴۰۹ در همان session، **۴۰۰ `ADMIN_REQUEST_INVALID`** برمی‌گرداند در حالی که ردیف واقعاً نوشته شده بود. علت: چند store برای نوشتن مردود `connection.rollback()`/`commit()` روی connection مشترک می‌زنند که تراکنش request و همهٔ savepointهای داخلش را از بین می‌برد؛ frame‌ای که فقط `SAVEPOINT` باز کرده بود سپس `OperationalError: no such savepoint: backend_p0_sp_1` می‌داد و route آن را به ۴۰۰ عمومی نگاشت. بازتولید قطعی: create → edit → PUT با revision قدیمی (۴۰۹) → PUT ترجیحات. رفع در `backend_p0/transactions.py`: savepoint ازبین‌رفته «تمام‌شده» حساب می‌شود — در مسیر موفقیت خاموش، در مسیر خطا rollback کل تراکنش (تا کار نصفه نماند)، و `OperationalError` بی‌ربط همچنان بالا می‌آید. **۶ تست تازه** در `tests/backend_p0/test_sqlite_transactions.py` این چهار مسیر را به‌علاوهٔ ایزولاسیون savepoint تودرتو (که دست‌نخورده مانده) پین می‌کنند.
- شواهد روی همین head: **۷۰ PASS در ۱.۵۷s** گروه سریع، **۱۴۳ PASS در ۷۰۳.۷۰s** گروه HTTP (`test_admin_general_options_v26`، `test_security_profiles_v26`، `test_administration_api`، `test_admin_currencies_v26`، `test_user_directory_http`، `test_user_directory_v26`)، **۱۲۲ PASS در ۱۲۳.۱۳s** گروه wiring (`tests/backend_p0/**` شامل تست‌های تازه، `architecture/test_production_runtime_route_wiring`، `test_administration_production_composition`، `test_database_migration_parity`، `test_admin_categories_v26`) — صفر FAIL، صفر SKIP. سه قرمزیِ اجرای قبلی همان expectationهای پیش‌فرض جدید بودند (نه رگرسیون) و با نقل‌قول p. 72 به‌روز شدند؛ تست‌های ۷-کاراکتری حالا صریحاً چک‌باکس را برمی‌دارند چون p. 72 حالت «clear» را ۱–۲۰ می‌کند.
- **صف قبل از کدنویسی با خط موازی چک شد و سه ردیف از پنج ردیف آنجا رفته است:** `9dc5fed84` تب ID Lengths (`p6_id_lengths.py` + ۶۰۵ خط تست، enforce در APIهای activity/cost-account/resource/role/WBS)، `030a443d5` تب Time Periods (`p6_time_periods.py`، شامل پنج Time Period Abbreviation و `resolve_hours_per_day`)، و `4a674bcb9` تب Data Limits. طبق قاعدهٔ «کد موازی نساز» هیچ‌کدام دوباره نوشته نشدند و فقط با ارجاع و با شماره‌صفحهٔ راستی‌آزمایی‌شده در این corpus ثبت می‌شوند (ID Lengths: ch. 12 چاپی p. 6 «Valid values are 1-40» + ch. 14 چاپی p. 87 برای شش فیلد؛ Time Periods و مخفف‌ها: ch. 12 چاپی p. 7 + ch. 14 چاپی p. 173 — آن کامیت p. 607/p. 694 را نقل می‌کند که شماره‌چاپیِ این corpus برای همان تعریف‌ها نیست). **باقی‌ماندهٔ این خط: Online Help URL** (ch. 12 چاپی p. 8، ch. 14 چاپی p. 108) و **Industry Type** (ch. 12 چاپی pp. 9-10).
- ثبت در سند: **D-609** (سه ردیفِ گرفته‌شدهٔ خط موازی، با ارجاع و شماره‌چاپیِ راستی‌آزمایی‌شده و ذکر تفاوت p. 607/p. 694) و **D-610** (عیب savepoint، صریحاً غیر Help-based با نقل خطای مشاهده‌شده و شش تستش) به Decision Register اضافه شد؛ بند «Row 2 status (2026-12-06): implemented, with its own migration step» هم جای D-605 نشست.
- کامیت‌ها (فقط `main` لوکال، بدون push/merge): `e61636cc7` = رفع باگ savepoint + ۶ تستش (تا یکپارچه‌ساز بتواند آن را جدا به خط دیگر ببرد)، `ae4031987` = ردیف ۲ با step 40 و تست‌ها، و یک کامیت `docs(qa)` برای register + ledger + همین checklist.
- Preview: بدون نوشتن؛ چرخه همچنان «معلق تا اتصال تب» و stepهای ۳۵–۴۰ آنجا اعمال نشده‌اند. اکانت تستی ساخته نشد که حذف شود. `apps/web/src/workspace-administration.ts` در این لا لازم نشد و اصلاً باز نشد.


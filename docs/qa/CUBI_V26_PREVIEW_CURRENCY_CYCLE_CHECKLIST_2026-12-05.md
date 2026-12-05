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

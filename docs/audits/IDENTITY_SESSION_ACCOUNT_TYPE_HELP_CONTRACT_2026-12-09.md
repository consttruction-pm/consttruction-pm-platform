# نوع حساب در نشست: الزام Help، نیاز فنی، و قدم ۴۷ مهاجرت

**تاریخ:** 2026-12-09
**کار:** افزودن قدم مهاجرت ۴۷ (`identity-account-type-columns`) که ستون‌های `account_type` را به دیتابیسِ مستقر می‌دهد
**برنچ:** `fix/identity-account-type-migration`
**PR:** #2316 → `main`
**مسیر انتخاب‌شده توسط مالک:** «طبق هلپ عمل کن» + migration واقعی + دیپلوی (بدون کاهش قابلیت)
**شاهد عینی ۵۰۰:** `C:\Users\SAAM FF\cubi-probe-evidence\cb15-503-fix-verification.md` بخش ۱۲

---

## ۱. مسئله به‌طور دقیق

Production روی `cubi-web-preview` (deployment `dpl_2T54zCfPU1R7L99VVNiuueYmVUpk`) به هر درخواست احرازشده پاسخ ۵۰۰ می‌داد:

```
GET /api/session   → 500  Internal Server Error
GET /api/projects  → 500  Internal Server Error
GET /api/health/ready → 200  {"status":"ready","runtime_version":46,"tables":141}
```

علت در traceback لاگ همان deployment بود:

```
psycopg.errors.UndefinedColumn: column "account_type" does not exist
```

خوانش در `PostgresIdentityStore.load_session` است؛ یعنی هر مسیری که نشست را بازخوانی می‌کند می‌شکند. نکتهٔ مهم: **نوشتنِ نشست هم می‌شکند** (`save_session` همان ستون را در INSERT دارد)، پس ورود تازه هم ممکن نبود — و جدول در آن تاریخ هیچ رکورد جدیدی نداشت.

---

## ۲. آنچه Help نسخهٔ ۲۶ الزام می‌کند (بخش/صفحه)

| الزام رفتاری | ارجاع دقیق Help v26 | پیامد برای مدل داده |
|---|---|---|
| حساب کاربر برای ورود ساخته می‌شود، ولی «خود حساب کاربر کافی نیست» — نیاز به دسترسی ماژول و Security Profile دارد | G57530-01، فصل 8 «Managing User Security (P6 Professional Only)»، صفحات چاپی ۱–۳ از ۲۱ | نشست باید هم حساب و هم نقش/دسترسی را با خود حمل کند تا گیت ماژول در هر درخواست قابل تصمیم باشد |
| نام کاربری و رمز در هر ورود وارد می‌شود و case-sensitive است (تا ۲۵۵ نویسه) | G57535-02، فصل 12 «Setting up user security»، صفحهٔ چاپی ۲۵ از ۴۹؛ فصل 14 «Login to Primavera P6 Professional dialog box»، صفحهٔ چاپی ۹۷ از ۱۸۷ | شناسهٔ نشست باید به یک کاربر مشخص گره بخورد و در طول زمان پایدار بماند (`user_id`, `token_hash`, `created_at`, `last_seen_at`) |
| فقط Admin Superuser می‌تواند Admin Superuser اضافه/ویرایش/حذف کند | G57530-01، فصل 8، صفحات چاپی ۱–۳ از ۲۱ | سطح حساب (Admin Superuser در برابر بقیه) باید در تصمیم هر درخواست موجود باشد — همان چیزی که در CUBI به `account_type` ترجمه شده |
| هویت/مجوز پلتفرم موضوع دفترچۀ مجوز است | G57533-01، صفحهٔ چاپی ۱ از ۱ | «کیه» و «در چه سطحی» دو پرسش جدا از «چه کاری» اند |

**مرز صریح Help:** هیچ سند v26 نام ستونِ دیتابیس، توکنِ نشست، یا انقضای نشست را نمی‌آورد. واژۀ `Admin Superuser` هم واژۀ خود Help است، نه `global_admin`. پس:

- **الزام Help** = رفتار: ورود با نام کاربری حساس‌به‌حرف، نشستی که آن رفتار را پایدار نگه دارد، و تصمیم‌گیری بر پایهٔ سطح حساب در هر درخواست.
- **نیاز فنی** = شکلِ آن رفتار در این محصول: نام ستون‌ها، نوع داده، و قواعد backfill.

منبع «نیاز فنی» سند تصمیم خود محصول است، نه حدس من:

1. `docs/audits/ACCOUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md` بند «Session و احراز هویت»: `SessionUser.account_type` + ستون `identity_sessions.account_type`؛ و بند ۳ قدم ۴۴: «اگر جدول هویت قدیمی‌تر از ستون `account_type` باشد، قدم ۴۴ fail نمی‌کند؛ طبقه‌بندی به قدمی واگذار می‌شود که خود ستون را اضافه می‌کند.»
2. `docs/architecture/CUBI_CANONICAL_DATABASE.md`: «registry نسخه‌دار در `src/construction_pm/deployment/migrations.py` مرجع طرح application است.»
3. قرارداد runtime: `application/authorization.py:309`، `http/project_lifecycle.py:45`، `http/identity_session.py:233`، `http/user_directory.py:272` — همه `self.account_type or account_type_for_roles(self.roles)`.

---

## ۳. چرا این یک قدم **جدید** است نه ترمیم قدم ثبت‌شده

`apply_migrations` نسخه‌های ثبت‌شده را هرگز دوباره اجرا نمی‌کند. `identity_users` و `identity_sessions` پیش از وجود registry توسط `PostgresIdentityStore.initialize()` ساخته شده بودند، و آن initialize در مسیر PostgreSQL هرگز صدا زده نمی‌شود (تمام `store.initialize()`های زمان composition با `isinstance(connection, sqlite3.Connection)` گیت شده‌اند — قاعدهٔ CB-15: «DDL در زمان build نه»). قدم ۴۴ طبقه‌بندی را پشت `if {"account_type", "roles_json"} <= columns:` گذاشته بود، پس روی دیتابیسی که ستون نداشت **موفق ثبت شد و هیچ کاری نکرد**.

نتیجه: دیتابیس مستقر ledger را تا ۴۶ پر داشت و جدول را بدون ستون. تنها راه هم‌گرایی، یک نسخهٔ جدید است — همان الگویی که برای ستون‌های Admin Categories (قدم ۳۲) و جدول گزارش‌ها (قدم ۴۳) قبلاً پیش آمد و اصلاح شد.

---

## ۴. کاری که قدم ۴۷ می‌کند

`_initialize_identity_account_columns`، دقیقاً ستون‌به‌ستون هم‌شکل با `PostgresIdentityStore.initialize()`:

1. `ALTER TABLE IF EXISTS identity_users ADD COLUMN IF NOT EXISTS account_type TEXT NOT NULL DEFAULT ''`
2. `CREATE TABLE IF NOT EXISTS identity_sessions (...)` با همان هشت ستون + `account_type` — برای دیتابیسی که جدول را اصلاً ندارد؛ بدون حذف/بازنویسی.
3. `ALTER TABLE IF EXISTS identity_sessions ADD COLUMN IF NOT EXISTS account_type TEXT NOT NULL DEFAULT ''` — برای دیتابیسی که جدول را دارد و ستون را ندارد (حالت Production).
4. دو ایندکس `IF NOT EXISTS` روی `user_id` و `expires_at` (همان‌هایی که initialize می‌سازد).
5. `_harden_tables(connection, ("identity_sessions",))` — همان مسیر GRANT/RLS خود registry.
6. طبقه‌بندی فقط ردیف‌های **بدون** نوع حساب، با همان نگاشتِ `account_type_for_roles`:

```sql
UPDATE identity_sessions  -- و likewise identity_users
   SET account_type = CASE
         WHEN roles_json LIKE '%"global_admin%' THEN 'global_admin'
         WHEN roles_json LIKE '%"free_user%'   THEN 'free_user'
         ELSE 'pro_user'
       END
 WHERE (account_type IS NULL OR account_type = '')
   AND left(btrim(coalesce(roles_json, '')), 1) = '['
   AND length(btrim(coalesce(roles_json, ''))) > 2;
```

دو قید که عمداً اضافه شدند:

- `roles_json = '[]'` (یا NULL/خالی) **باید خالی بماند**: `account_type_for_roles` برای حسابی با هیچ توکن نقش `""` برمی‌گرداند، پس `pro_user` ساختن در آنجا ادعایی است که کد نمی‌کند. شرط `left(...) = '['` همچنین مقدار بدشکل را از sweep بیرون می‌گیرد.
- شرط `account_type = ''` یعنی طبقه‌بندی اعلام‌شدهٔ مالک هیچ‌وقت بازنویسی نمی‌شود؛ در تست live ثابت شده که یک ردیف `free_user` پس از اجرای دوبارهٔ قدم همان‌جا می‌ماند.

**هیچ `DROP`، `TRUNCATE`، `DELETE` یا `INSERT` در این قدم نیست** — و این خود در تست قفل شده است.

---

## ۵. جایی که Help ساکت بود و تصمیمی که گرفتم

| نکته | وضعیت Help | تصمیم + دلیل |
|---|---|---|
| نام ستون | ساکت | `account_type`، چون قرارداد تصمیم محصول و کد موجود (`load_session`، `AuthenticatedSession`) همین نام را می‌خوانند؛ تغییر نام یعنی شکستن همان کد |
| مقدار پیش‌فرض برای ردیف قدیمیِ بی‌نقش | ساکت | رشتهٔ خالی `''` و رها کردنش؛ چون fallback کد به `account_type_for_roles(roles)` می‌رود، خالی‌بودن رفتار را غلط نمی‌کند و حدس زدن هم نمی‌کند |
| نگاشت نقش→نوع حساب | Help `Admin Superuser` را می‌شناسد نه `global_admin` | از `account_type_for_roles` + `LEGACY_ACCOUNT_ROLE_TOKENS` همان CASE ساخته شد تا SQL و Python یک تابع باشند، نه دو روایت |
| `expires_at`/`last_seen_at` | هیچ سندی نشست را تعریف نمی‌کند | از DDL موجود در `PostgresIdentityStore.initialize()` کپی شد؛ قدم ۴۷ چیزی را که Product در SQLite ساخته تغییر نمی‌دهد، فقط در PostgreSQL هم به‌وجود می‌آورد |
| ریسک غیرقابل‌برگشت | — | ندارد: همه `ADD COLUMN ... NOT NULL DEFAULT ''` است و دو UPDATE فقط ردیف‌های خالی را پر می‌کند. بدترین حالت بازگشت = همان ledger قبلی + یک ستون بی‌استفاده |

هیچ کدام از این تصمیم‌ها قابلیت مستند Help را کاهش نمی‌دهد؛ فقط شکاف «طرح روی دیتابیس مستقر» را پر می‌کند تا همان رفتار Help واقعاً کار کند.

---

## ۶. تست

`tests/test_migrations_identity_account_columns.py` (۷ تست):

1. قدم فقط ستون‌های `account_type` را می‌اندازد (هیچ چیز دیگری در دو جدول هویت).
2. افزاینده است و طبقه‌بندی موجود را بازنویسی نمی‌کند (عدم DROP/TRUNCATE/DELETE/INSERT + قیدهای sweep).
3. اگر جداول هویت نباشند، قدم skip می‌شود نه اینکه بشکند (`_table_present`).
4. قدم آخر registry است و نسخه‌ها پیوسته‌اند (`PRODUCTION_STEPS[-1].version == 47`).
5. دیتابیسی که تا قدم ۴۶ ثبت شده، فقط `[47]` را اعمال می‌کند.
6. دیتابیس همگرا در بوت بعدی چیزی replay نمی‌کند.
7. **live روی PostgreSQL واقعی** با شکلِ دقیقِ Production: جدول‌ها به طرح قدیمی (۱۸ و ۸ ستون، بدون `account_type`) برمی‌گردند، `load_session` با `psycopg.errors.UndefinedColumn` می‌شکند، سپس `apply_migrations()` اجرا می‌شود و: `[47]` اعمال می‌شود، ستون‌ها هستند، نشست‌ها به‌درستی طبقه‌بندی می‌شوند (`global_admin` / خالی)، `load_session` جواب می‌دهد، `save_session` کار می‌کند، یک `free_user` دستی پس از replay سالم می‌ماند، و `apply_migrations()` دوباره `applied == ()` می‌دهد.

تست‌های شمارۀ registry که به قدم وابسته بودند به همان شکلِ قبلی به‌روز شدند: `test_migrations_baseline_registers.py` (اعمال `[46, 47]`)، `test_migrations_report_organizations.py` (`[43..47]`)، `test_migrations_consent_notices.py`، `test_migrations_financial_periods.py`، `test_migrations_admin_categories.py`.

---

## ۷. گیت‌ها و دیپلوی

درخت ترکیبی (merge با `origin/main` که به #2314 رسیده بود؛ آن PR `migrations.py` را دست نزده بود، پس تصادم شمارهٔ قدم نیست و درخت merge‌شده دقیقاً ۴۷ قدم دارد):

| گیت | نتیجه |
|---|---|
| سوئیت کامل محلی `python -m pytest -q` با PostgreSQL زنده | **7224 passed, 33 skipped, 17 subtests passed in 5330.06s (1:28:50)** — بدون هیچ FAILED/ERROR |
| زیرمجموعۀ هدفمند روی درخت merge‌شده (۹ فایل migration/identity/runtime + route wiring) | 66 passed in 73.99s |
| CI: ConstructionPM CI (3.11 / 3.12 / 3.13) | هر سه success |
| CI: PostgreSQL Integration · Client Typecheck | success |
| `gh pr checks 2316` | ده check، همه pass · `mergeStateStatus = CLEAN` |

**نکتۀ زیست‌محیطی که در طول کار واقعی شد:** اجرای هم‌زمان دو سوئیت روی یک دیتابیس PostgreSQL باعث `psycopg.errors.DeadlockDetected` در تست live شد (تست انباشته، نه کد محصول). با دیتابیس جدا برای هر اجرا برطرف شد. روی این میزبان سوئیت‌های موازی خط‌های دیگر هم اجرا می‌شوند، پس مدت سوئیت (۱:۲۸:۵۰) با حالت تکی (~۴۰ دقیقه) قابل‌مقایسه نیست.

دیپلوی: پس از merge، Vercel یک deployment production جدید ساخت و در نخستین درخواست، `apply_migrations()` همان قدم ۴۷ را روی دیتابیس مستقر اجرا کرد (تأیید از ledger همان دیتابیس، نه از حدس).

## ۸. شواهد production (بدون هیچ مقدار secret)

| شاهد | مقدار |
|---|---|
| `/api/health/ready` | 200 · `schema.version = 47` (پیش از آن ۴۶) · `tables = 141` · `structural = []` · drift checksum همان موردِ از قبل موجودِ version 5 (`project-lifecycle`) · `policy = report` |
| `GET /api/session` با توکن نامعتبر | **401** `{"code":"SESSION_NOT_FOUND"}` — پیش از رفع: 500 با `UndefinedColumn` |
| `GET /api/projects` با توکن نامعتبر | **401** `SESSION_NOT_FOUND` — پیش از رفع: 500 |
| خط لاگ همان deployment | `cubi: schema drift {… "current_hash": "3033b2e33fef22cd" …}` در زمان بوت، و `"GET /api/session… HTTP/1.1" 401` / `"GET /api/projects… HTTP/1.1" 401` — هیچ `UndefinedColumn` و هیچ ۵xx در لاگ نیست |
| تطبیق خواندنی `identity_sessions` | ۹ ستون، شامل `account_type` (پیش از رفع: ۸ ستون) · توزیع: `84/84 = global_admin` · `0` نشست بدون نوع حساب |
| تطبیق خواندنی `identity_users` | ۱۹ ستون، شامل `account_type` · `total_users = 1` · کاربر مالک: `account_type = global_admin` |
| ledger همان دیتابیس | ردیف ۴۷ با `applied_at = 2026-12-09T04:37:09Z` و همان checksum محاسبه‌شده در registry · `ledger_max_version = 47` · `ledger_rows = 47` |

### ۸-۱) نشستِ واقعیِ مالک، با ۲۰۰ (۲۰۲۶-۱۲-۰۹ ساعت ۰۸:۳۰ و ۰۸:۴۸ UTC)

پس از انقضای نشستِ پیشین در `2026-12-09T06:56:41Z`، مالک یک بار در همان تبِ مرورگر دسکتاپ وارد شد و همان نشست فقط‌خوانده شد (هیچ لاگ‌اوت/تغییر صفحه‌ای از طرف من انجام نشد):

```
POST /api/session  08:30:49Z → 200    (خط لاگ deployment dpl_CP6F2UmiA2WV96DUxvVVRtqVmzE7، main @ b16400972f)
GET  /api/session  08:48:04Z → 200
{"user_id":"user-foroughichamshir","tenant_id":"platform-owner","roles":["global_admin"],
 "expires_at":"2026-12-09T20:30:49.377968+00:00"}
GET  /api/projects 08:48:30Z → 200    (سه پروژه، همه با tenant = platform-owner)
expires_at − زمانِ ورود = ۱۲ ساعت → همان رکوردِ تازه، نه میراث دیروز
کوکی: نام‌ها فقط — cp_session (HttpOnly) و cubi_csrf (طول ۴۳)؛ هیچ مقداری چاپ نشده
```

### ۸-۲) اکانت تستِ اختصاصی از مسیر Admin خودِ محصول (به مجوز صریح مالک)

`POST /api/admin/users` در `2026-12-09T08:56:32.956Z` → **201**:

| فیلد | مقدار |
|---|---|
| user_id | `usr-61d0068c347d6097` |
| شناسهٔ ورود | `cubi-e2e-20261209@cubi.test` |
| tenant_id | `test-e2e-20261209` (قید سرویس: اکانت تست باید با پیشوند `test-` باشد) |
| role_keys | `engineering_planner` + `test_user` → توکن‌های `planner/test_user/viewer` |
| نوع حساب مؤثر | `pro_user` (`account_type_for_roles` در `authorization.py:108`) |
| is_test_user / expires_at | `true` / `2026-12-16T12:00:00Z` (قید سرویس: اکانت تست باید انقضا داشته باشد) |
| must_change_password | `true` — رمزِ موقت را خودِ `global_administration._temporary_password()` می‌سازد |

رمز فقط در یک فایل بیرون از ریپو نگهداری می‌شود (`cubi-e2e-secrets` کنار home)؛ در این سند، در لاگ‌ها و در هیچ خروجی ابزاری مقدار رمز/توکن/کوکی چاپ نشده است. تصمیم نقش: `global_admin` لازم و ممکن نبود — D-59 در کد ساختِ دومین global_admin را رد می‌کند؛ نقش `engineering_planner` (توکن `planner`) برای چک‌های نوشتنیِ E2E و `test_user` برای دامنهٔ test انتخاب شد.

```
POST /api/session (همان اکانت، از بیرون مرورگر تا نشستِ مالک جابه‌جا نشود) → 200  08:57:15Z
GET  /api/session  → 200 {"user_id":"usr-61d0068c347d6097","tenant_id":"test-e2e-20261209",
                          "roles":["planner","test_user","viewer"],
                          "expires_at":"2026-12-09T20:57:15.157119+00:00"}
GET  /api/projects → 200 {"projects": []}   (پروژه‌های platform-owner به این tenant دیده نشد)
GET  /api/admin/users/usr-61d0068c347d6097/sessions → 200
     [{"session_ref":"f16e90078e0a","created_at":"2026-12-09T08:57:15.157119+00:00",
       "last_seen_at":"2026-12-09T08:57:15.157119+00:00",
       "expires_at":"2026-12-09T20:57:15.157119+00:00","revoked":false}]
GET  /api/admin/audit?target_user_id=… → 200  audit_id=1 · action=user.create ·
       actor = user-foroughichamshir / platform-owner
خط لاگ همان deployment (dpl_Dk8TyX4WRKX3L2jpp2ASdSwRFyyz، main @ c93c213bf1):
08:57:15 POST /api/session 200 · 08:57:16 GET /api/session 200 · 08:57:17 GET /api/projects 200 ·
08:58:04 GET /api/admin/users/… 200 · 08:58:05 GET …/sessions 200 · 08:58:05 GET /api/admin/audit 200
هیچ «cubi: request failed» و هیچ ۵xx در این پنجره نیست.
```

این شاهدها هر دو مسیرِ ستون را روی production باز نشان می‌دهند: `save_session` (همان INSERT با `account_type` که پیش‌تر ۵۰۰ `UndefinedColumn` می‌داد) رکورد نشست ساخت، و `load_session` (SELECT همان ستون) با ۲۰۰ پاسخ داد. `create_user` هم موفق شد، چون قدم ۴۷ ستون را با `DEFAULT ''` افزوده و نوع مؤثر از نقش‌ها مشتق می‌شود. مقدارِ خامِ `account_type` برای این رکورد تازه از هیچ‌یک از این پاسخ‌ها بیرون نمی‌آید، پس عددِ ذخیره‌شده‌اش در این سند ادعا نشده است.

### ۸-۳) نکته‌ای که در همان پنجره واقعی شد (مورد باز، جدا از این رفع)

بین `08:32:11Z` و `08:37:27Z` بیست‌وشش درخواست روی آلیاس production با **503** `{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}` پاسخ دادند و به ازای هر کدام یک خط `cubi: request failed (OperationalError)` در لاگ همان deploymentها (`…RtqVmzE7` و `…yETynLyg`) ثبت است. این همان catch-all مرز درخواست است (`production_runtime.py:1693-1708`)؛ خطا از نوع اتصال (OperationalError) است نه `UndefinedColumn`، و هیچ «database initialization failed» در لاگ نیست. پنجره خودبه‌خود بسته شد: از ۰۸:۳۷:۲۷Z تا ۰۹:۰۰Z هیچ ۵۰۳/OperationalError نیست، و `/api/health/ready` در هر دو خوانش (۰۸:۴۷:۲۲Z و ۰۹:۰۰:۳۲Z) همان `version = 47 · tables = 141 · structural = [] · database healthy` را داد. در ۲۵ دقیقه آلیاس سه بار جابه‌جا شد (`b16400972f` → `64785c4228` → `c93c213bf1`)، پس هر شاهدی id deployment و commit خودش را ثبت می‌کند. تشخیص علتِ نوسان اتصال (سقف اتصال/pooler در cold-start) کار باقی‌مانده است و به این مهاجرت ربط داده نمی‌شود.

**هیچ الزامی از Help نسخهٔ ۲۶ در این مسیر فدا نشد:** رفتار نشست/ورود همان است که فصل ۸ (چاپی ص۱-۳ از ۲۱) می‌خواهد، شاهد ۲۰۰ با کاربر/tenant/نقش‌ها/انقضا گرفته شد، رکورد نشستِ تازه در `identity_sessions` تطبیق داده شد، و DDL همچنان فقط در `apply_migrations()` (مسیر درخواست) است، نه در build.

## ۹) دو واحد باقی‌ماندهٔ همان خط: ریشهٔ پنجرهٔ `OperationalError` و مسیر «تغییر اجباری رمز»

### ۹-۱) پنجرهٔ ۰۸:۳۲–۰۸:۳۷Z دقیقاً چه بود (اعداد از لاگ‌های نگه‌داشته‌شده، نه حدس)

تحلیل روی `cubi-probe-evidence/logs-window.ndjson` و `logs-35m.ndjson` (۳۰۱ رکورد یکتا، بازهٔ ۰۸:۱۸:۲۰ تا ۰۸:۵۸:۰۵Z):

| شمارش | مقدار |
|---|---|
| خطای `OperationalError` در بازه | ۲۶ (هر ۲۶ با درخواست ۵۰۳ متناظر؛ ۰ خطای بی‌درخواست) |
| توزیع دقیقه‌ای | ۰۸:۳۲ = ۱۵ · ۰۸:۳۵ = ۴ · ۰۸:۳۶ = ۳ · ۰۸:۳۷ = ۴ |
| deploymentها | ۱۵ روی `…RtqVmzE7` (۰۸:۳۲:۱۱.۴۱۴ تا ۰۸:۳۲:۱۹.۳۵۸) · ۱۱ روی `…yETynLyg` (۰۸:۳۵:۱۱.۹۰۸ تا ۰۸:۳۷:۲۷.۹۶۵) |
| موفق‌های همان لحظه | روی `…RtqVmzE7`: ۲۱۰ پاسخ ۲۰۰ پیش از نخستین ۵۰۳ و ۷ پاسخ ۲۰۰ در همان ثانیه‌های ۵۰۳ · روی `…yETynLyg`: صفر پاسخ ۲۰۰ پیش از ۵۰۳ و ۴ پاسخ ۲۰۰ پس از آخرین ۵۰۳ |
| مسیرهای شکست | `/api/session` ۶ · `budget/funding` ۴ · `/api/health` ۳ · `budget/summary` ۳ · `budget/lines` ۲ · `p6/schedule/settings` ۲ · `p6/resource-capacities` ۲ · و `/api/ready`، `/api/projects`، `p6/calendars`، `p6/baselines` هر کدام ۱ |
| فاصلهٔ خطاها در موج | ۰.۰۰ تا ۱.۵۴ ثانیه (cadence تلاش دوبارهٔ مرورگر)، بدون هیچ شکاف ۱۰ ثانیه‌ای |
| خط «database initialization failed» | صفر در کل بازه |

نتیجه‌گیری از همین داده، بدون حدسِ اضافه:

۱) نقصِ رفع‌شده در #2243 (آزمونِ زنده‌بودنِ کانکشن در `acquire`) از ۲۰۲۶-۱۲-۰۳T۲۱:۳۴:۵۶+۰۳:۳۰ روی main است و در آن deploymentها در جریان بود؛ پس «استفادهٔ مجدد از سوکتِ مُردهٔ pooled» توضیح این پنجره نیست. شاهدش همان ۷ پاسخ ۲۰۰ میان ۱۵ خطاست: درخواست‌هایی که کانکشنِ باز داشتند موفق و درخواست‌هایی که باید کانکشنِ **نو** می‌گشودند ناموفق بودند.

۲) `…yETynLyg` از **نخستین درخواست عمرش** تا ۲.۵ دقیقه بعد فقط شکست و سپس سالم شد؛ یعنی «ناتوانی در گشودن کانکشنِ جدید» برای یک instance تازه، نه قطعیِ کامل دیتابیس — چون کانکشن‌های بازِ instance دیگر هم‌زمان کار می‌کردند و `/api/health/ready` در ۰۸:۴۷:۲۲Z همان روز `ready` داد.

۳) کد، فشار را توضیح می‌دهد: `max_pool_size` پیش‌فرض ۲ (سقف env = ۸) و مسیرِ سرریز در `PostgresConnectionPool.acquire()` برای هر درخواستِ هم‌زمان یک کانکشن **بدون شمارش** می‌گشود؛ fan-out پس از بازکردن پروژه (۸ تا ۱۵ درخواست در یک ثانیه، جدول بالا) به‌طور لحظه‌ای ده‌ها کانکشن مستقیم (DSN = `POSTGRES_URL_NON_POOLING`) به Supabase می‌فرستد. الگوی سقف اتصال (SQLSTATE 53300/08004) دقیقاً همین شکل را تولید می‌کند: جدید رد، قدیمی سالم، و خود-ترمیم پس از بازنشسته شدن instanceها.

۴) آنچه **اثبات نشد و دیگر قابل اثبات نبود**: SQLSTATE واقعی همان لحظه. مرزِ نگه‌داری لاگ در طرح hobby: بازهٔ ۳۰/۳۵/۴۰ دقیقه قبول و ۱/۴/۱۲ ساعت رد با پیام سرور `The hobby plan does not retain runtime logs for the requested time range` — یعنی در ۱۲:۳۳Z (چهار ساعت بعد) آن پنجره بازیابی‌شدنی نبود. خطای مرز هم فقط نام کلاس را چاپ می‌کرد (`cubi: request failed (OperationalError)`)، پس هیچ منبع دیگری پیام psycopg را نگه نداشته بود.

رفع در کد (PR #2339، همان خط، بدون دست‌زدن به هیچ متغیر Production):

- خط شکست حالا قابل انتساب است: `signature=` زنجیرهٔ نام کلاس‌ها + SQLSTATE (پیام هرگز، چون host/user در آن است)، به‌همراه `method`، `path` (بدون query string)، شمارنده‌های `live/pooled/idle/max` استخر و شمارهٔ تلاش. readiness هم همان امضا را چاپ می‌کند (پیش‌تر بی‌صدا `not_ready` می‌داد).
- درخواست idempotent که کانکشنش را از دست می‌دهد **یک بار** و فقط تا زمانی که هیچ بایتی از پاسخ نرفته، دوباره اجرا می‌شود؛ نوشتن‌ها و خطاهای قید (SQLSTATE خارج از خانوادهٔ اتصال) هرگز تکرار نمی‌شوند.
- سرریزِ استخر حالا شمرده و مقید است: کانکشنِ burst با پایان درخواستش بسته می‌شود (نه پارک‌شدن در استخر)، `stats()` شمارندهٔ درست می‌دهد، و وقتی استخر و سرریز پر هستند درخواست تا ۰.۴ ثانیه منتظر آزاد شدن یک کانکشن می‌ماند پیش از آنکه فشار تازه به دیتابیس برسد (و اگر باز هم نشد، کانکشنِ آخرین‌تلاش می‌گشاید تا درخواست هرگز صرفاً به‌خاطر سقف شکست نخورد).

- پنجرهٔ بعدیِ همان رفع: خطای **زمان اتصال** هیچ SQLSTATE‌ای ندارد (psycopg آن را از `PQerrorMessage` می‌سازد، بدون `PGresult`)، پس «نام کلاس + SQLSTATE، اگر باشد» هنوز به همان `OperationalError`ی بی‌اطلاعه برمی‌گشت. امضا حالا SQLSTATE و یک توکن دلیل را از عبارات ثابتِ پیامِ سرور برمی‌گرداند و متن پیام هرگز چاپ نمی‌شود. بازتولید محلی (خوشهٔ PostgreSQL 16.2 با role دارای `CONNECTION LIMIT 2`، بدون هیچ تماس با دیتابیس ابر): ردِ واقعی `FATAL: too many connections for role` است و خطِ مرز حالا `signature=OperationalError:53300:role-connection-limit … live=/pooled=/idle=/max=` را می‌دهد؛ با ۲۴ درخواست هم‌زمان روی همان سقف، رفتارِ پیش از رفع ۳ تا ۱۱ خطای ۵۰۳ تولید کرد (با `live` تا ۲۱ کانکشنِ بی‌شمارش) و کد منتشرشده در هر دو اجرای همان سناریو **۰ خطای ۵۰۳** داد.
- تخمیر، نه کاپِ سخت: هر درخواست حداکثر ۰.۴ ثانیه منتظر کانکشنِ آزاد می‌ماند و بعد کانکشنِ آخرین‌تلاش می‌گشاید، تا درخواست هرگز فقط به‌خاطر شلوغیِ استخر ۵۰۳ نگیرد؛ یعنی زیر fan-out طولانی‌تر از ۰.۴ ثانیه تعداد کانکشن‌ها می‌تواند دوباره از `max + overflow_budget` عبور کند. سخت‌کردنِ همان نقطه یعنی صف‌کردن درخواست و latency بیشتر، که بدون شاهدِ جدید انتخاب نشد.

بلوکی که عمداً دست‌نخورده ماند: راه‌حلِ افزایش سقف اتصال، یعنی هدایت Production به Supabase session pooler با `CUBI_DATABASE_POOLER_HOST` (کد پشتیبانی‌اش را دارد و `_connect` با `prepare_threshold=None` با حالت transaction سازگار است) یک تغییر **محیط** روی Production است و دستور مالک «متغیرهای Production مطلقاً دست نخورند» بود؛ پس فقط گزارش می‌شود، نه اعمال.

### ۹-۲) مسیر اولین ورودِ اکانت تست روی `must_change_password` (روی Production، عملاً)

اکانت جایگزین از همان مسیر Adminِ خودِ محصول ساخته شد: `usr-b2f8488a1dbf6b36` / `cubi-e2e-20261209b@cubi.test` / tenant `test-e2e-20261209b` / role_keys = `engineering_planner` و `test_user` → توکن‌های `planner,test_user,viewer` / `is_test_user=true` / `expires_at=2026-12-16T12:00:00Z` / `must_change_password=true` — پاسخ ۲۰۱ در ۱۳:۱۰:۱۱Z، رمزِ موقت فقط در `C:\Users\SAAM FF\cubi-e2e-secrets\prod-test-account-b.json` (طول ۲۱، sha256[0:8] = `973039df`).

| گام | نتیجه |
|---|---|
| ورود با رمز موقت، درحالی‌که پرچم true است | `POST /api/session` → **۲۰۰** با `user_id/tenant_id/roles/expires_at` در ۱۳:۱۱:۳۵Z |
| سطحِ دیدِ خودِ حساب | `GET /api/session` → ۲۰۰ با فیلدهای `expires_at, roles, tenant_id, user_id` — نه API و نه SPA پرچمی به کاربر نشان نمی‌دهند |
| تغییر رمز | `POST /api/account/password` (با Origin + `X-CSRF-Token` + رمز جاری) → **۲۰۰** `{"changed":true,"user_id":"usr-b2f8488a1dbf6b36","expires_at":"2026-12-10T01:11:38.616362+00:00"}` |
| ابطال نشست‌های پیشین | توکنِ قبل از تغییر → **۴۰۱ `SESSION_NOT_FOUND`**؛ API ادمین (فقط‌خواندنی، از تبِ نشست مالک): `42dad3927d43 revoked=true`، `f62fb2afd0ca revoked=false`، `50bbdf302837 revoked=false` |
| وضعیتِ ذخیره‌شده | `GET /api/admin/users/<id>` → `must_change_password=false` و `last_login_at=2026-12-09T13:11:46.462554+00:00` |
| رمزِ کهنه و نو | ورود با رمز قبلی → **۴۰۱ `AUTHENTICATION_FAILED`** · ورود با رمز جدید → **۲۰۰** |

یافتهٔ اصلی: **`must_change_password` در ورود تحمیل نمی‌شود.** `IdentityService.login` (`identity_session.py:343`) هرگز این ستون را نمی‌خواند، `_login` در `production_web.py:519` پرچمی برنمی‌گرداند، و تنها مصرف‌کنندهٔ آن در کل برنامه پنل ادمین است (`global_administration.py:183`)؛ پس امروزه فقط خودِ «تغییر رمز» اثر دارد (`set_password` آن را false می‌کند) و نه پیش از آن. برای اجرای E2E یعنی اکانت بلافاصله قابل استفاده است؛ برای الزام واقعی یک واحد جدا لازم است: گیت در `login`/`_login` با کد `PASSWORD_CHANGE_REQUIRED` به‌همراه صفحهٔ اجباری در `apps/web/src/login.html`.

ادامهٔ مسیر E2E (همین حالا قابل استفاده): ورود با `cubi-e2e-20261209b@cubi.test` و رمزِ داخل `prod-test-account-b.json` → tenant تستی با صفر پروژه (`GET /api/projects` → `{"projects":[]}`، که جداسازی tenant را دوباره تأیید می‌کند) → ساخت پروژه در همان tenant برای چک‌های نوشتنی.

دو نکتهٔ صادقانهٔ فرآیندی: (الف) اجرای نخستِ همین شاهد، فایل secret را **پیش از بررسی کد HTTP** بازنویسی کرد؛ چون آن `POST /api/account/password` با ۴۰۱ رد شده بود، رمزِ موقتِ اکانت `usr-61d0068c347d6097` (sha `c99374d7`) از دست رفت و آن رکورد دیگر قابل استفاده نیست — وضعیت باقی‌مانده‌اش: active، `must_change_password=true`، انقضا ۲۰۲۶-۱۲-۱۶. حذف یا غیرفعال‌کردن رکورد Production بدون اجازهٔ صریح مالک انجام نشد. (ب) تاریخچهٔ رمز بررسی نمی‌شود (`password_policy_error` تنها طول را می‌سنجد)؛ این از کد خوانده شد، نه با برگرداندن رمزِ اکانت تست آزموده شد، چون آزمودنش رکورد را به رمزِ بی‌ثبت برمی‌گرداند.

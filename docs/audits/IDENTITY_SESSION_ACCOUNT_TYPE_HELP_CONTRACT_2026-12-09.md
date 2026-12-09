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

مانده: شاهدِ «۲۰۰ با نشستِ واقعیِ مالک». نشستِ浏览器‌ِ مالک در `2026-12-09T06:56:41Z` منقضی شد (پس از دیپلوی، و مستقل از آن)، و در `identity_sessions` هیچ رکورد تازه‌ای از زمان رفع ساخته نشده است؛ بنابراین یک ورود دوباره لازم است تا `/api/session` با ۲۰۰ و کاربر/tenant/نقش‌های واقعی ثبت شود. مسیرِ نوشتنِ نشست (`save_session`، همان INSERT با `account_type`) در تست live پوشش داده شده است.

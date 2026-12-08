# گزارش ممیزی و نقشهٔ مهاجرت — انواع حساب و همکاری در سطح پروژه

**تاریخ:** 2026-12-08
**برنچ:** `feat/account-types-project-collaboration`
**پایه:** `origin/main` = `c828d6acd` هنگام ساخت برنچ (دارای #2300 و #2302). `main` حین کار به `13a97d350` رسید (#2303 و #2306) و در `45f7fd9eb` به این برنچ merge شد — جزئیات در بخش ۹.۳
**کامیت‌های این کار:** `1e45ac5ea` + `c7e2135e7` + `8c5267082` (لایهٔ هویت/تصویب، اجرای Free User، grantهای انحصاری مالک، دامنهٔ WBS) → `87741297f` + `970fb6345` (سند) → `4a0c04417` (چهار رگرسیون CI) → `45f7fd9eb` (merge از main) → `8449d22b6` تا headِ برنچ (فقط همین سند)
**ریپازیتوری:** `https://github.com/consttruction-pm/consttruction-pm-platform.git`
**PR:** #2307 → `main` (برنچ پاش‌شده: `feat/account-types-project-collaboration`)
**گیت‌ها:** سوئیت کامل محلی و live روی درخت `45f7fd9eb`؛ پس از آن فقط همین سند تغییر کرد و CI روی headِ نهایی برنچ دوباره سبز شد (عددها در بخش ۵)
**مرجع تصمیم:** متن تصمیم مالک (سه نوع حساب + مجوزهای همکاری پروژه + قواعد + دامنهٔ ممیزی + فهرست پذیرش + سقف‌های اجرا). هیچ بندی از متن حذف یا ساده نشده است.

---

## ۱. خلاصهٔ آنچه اجرا شد

سه نوع حساب از «مخففِ نقش» به «مرزِ اعتبارسنجی» تبدیل شد:

| نوع حساب | کد | معنا در کد |
|---|---|---|
| Pro User | `pro_user` | تنها نوعِ حسابِ ثبت‌نام‌شده؛ فضای شخصی را مالکانه دارد، پروژه می‌سازد، Pro User دیگر را دعوت می‌کند |
| Global Admin | `global_admin` | فقط مالک سامانه؛ از مسیر دعوت/عضویت پروژه قابل‌کسب نیست |
| Free User | `free_user` | فقط فرم(های) انتخاب‌شده؛ بدون ورود به محیط Engineering، بدون ساخت پروژه، بدون Workbench |

سطح دسترسی پروژه از نوع حساب جدا شد و روی رکورد عضویت می‌نشیند: `read` / `write` / `limited_wbs_read` + دو پرچم مستقل `can_manage_members` و `can_manage_settings`. Permission Matrix پیچیده‌تر نشد؛ تنها دو توکن جدید و پروژه‌ای به کاتالوگ اضافه شد (`project.members.manage`، `project.settings.manage`) که در نقش‌های سازمانی قدیمی (`viewer`/`planner`) وارد نشدند.

نکتهٔ کلیدی امنیتی: همهٔ این‌ها در Backend اِعمال می‌شوند. فیلد `account_type` روی session و `AuthorizationContext` می‌آید و `RoleBasedAuthorizationPolicy.is_allowed` ترازوی مرکزی بررسی permission است (گیت ماژول، سرویس همکاری و API فرم همه بر همان context تصمیم می‌گیرند)؛ مسیرهای HTTP فقط مصرف‌کنندهٔ همان تصمیم‌اند.

---

## ۲. ممیزی دامنه‌ها (بند ۴ تصمیم)

| دامنه | وضعیت پیش از تغییر | آنچه شد | شاهد |
|---|---|---|---|
| هویت و ثبت‌نام | نوع حساب وجود نداشت؛ `viewer/planner/project_admin` عملاً نوع حساب بودند | ستون `identity_users.account_type`؛ ثبت‌نام همیشه `pro_user`؛ `effective_account_type` برای رکوردهای قدیمی از توکن نقش مشتق می‌شود | `identity_session.py` |
| Identity Store (SQLite و PostgreSQL) | یک طرح، بدون فیلد نوع حساب | `ensure_schema` هر دو dialect ستون را اضافه می‌کند؛ DDL افزاینده و idempotent | `test_database_migration_parity.py` (سبز) |
| Session و احراز هویت | session فقط نقش‌ها را حمل می‌کرد | `SessionUser.account_type` + ستون `identity_sessions.account_type`؛ نوع حساب یک‌بار در هر درخواست از کاربر به context منتقل می‌شود، grant هر بار از رکورد عضویت خوانده می‌شود | `identity_session.py` |
| Workbench شخصی و Environment Resolver | بدون تفکیک نوع حساب | ریسالوِر همان context را می‌دهد؛ Free User در گیت ماژول رد می‌شود (`MODULE_ACCESS_DENIED` + `details.reason = "account_type_free_user"`)؛ persona جدید `preview-free` | `preview/runtime.py`, `http/project_lifecycle_routes.py` |
| ساخت پروژه و مالکیت | مالکیت ضمنی از نقش بود | `ProjectLifecycleService.create_project` → `ensure_owner()` که `projects.owner_user_id` و grant سطح مالک (با هر دو پرچم مدیریت) را می‌نویسد؛ WBS ریشهٔ `WBS-{project_id}` خودکار ساخته می‌شود | `project_collaboration.py`, تست «اولین پروژه بدون عضویت سازمانی» |
| عضویت و دعوت | مسیر HTTP نداشت | قرارداد `project-collaboration-http.v1`: `GET/POST /collaboration/members`، `PATCH|DELETE /collaboration/members/{user}`، `PUT /collaboration/members/{user}/wbs-scope` + audit (`project.member.grant|update|revoke|wbs_scope`, `project.collaboration.denied`) | `http/project_lifecycle_routes.py` |
| APIها و routeهای محافظت‌شده | ترازوی single-source داشت اما بدون دامنهٔ WBS | `p6_wbs_master_api`، `p6_activity_master_api`، `backend_p0/workspace_read.py` همگی از `visible_wbs_ids`/`_narrow_to_wbs_scope` عبور می‌کنند؛ گرهٔ پنهان = `404` نه فهرست خالی | تست‌های Limited WBS Read روی سه سطح مستقل |
| Permission Matrix و کنترل دسترسی | ۱۹ توکن، نقش‌محور | ۲۱ توکن (دو توکن پروژه‌ای مستقل)؛ Matrix همان نقش‌های سازمانی را نشان می‌دهد و توکن‌های جدید در هیچ‌کدام نیستند؛ مالکیت این دو فقط به `owner_user_id` | `test_administration_api.py` (بروزرسانی‌شده) |
| فرم‌های عمومی و Free User | Free User فقط در policy محدود بود؛ کتابخانهٔ فرم باز بود | فروشگاه انتخاب فرم (`free_user_form_access`) + باریک‌سازی `list_templates`/`list_submissions` + رد در `get_template/get_version/diff_versions/formula preview/create_submission` + گیت شکلِ مسیر در HTTP (`FREE_USER_LIBRARY_DENIED`, `FREE_USER_FORM_SURFACE_DENIED`) + fail-closed وقتی جدول نیست | `free_user_forms.py`, `form_builder_api.py`, `http/form_builder_routes.py` |
| Enterprise در برابر Engineering | توکن‌های `enterprise_*` نوع حساب به نظر می‌رسیدند | همه به `pro_user` طبقه‌بندی شدند (تصویر کامل در `LEGACY_ACCOUNT_ROLE_TOKENS`); نقش‌ها به‌عنوان «نقش» باقی ماندند و به permission پروژه‌ای ترجمه شدند | `application/authorization.py` |
| تست‌های موجود و دادهٔ کاربر | — | هیچ تستی حذف/اسکیپ نشد؛ تنها انتظاری که عوض شد شمارۀ توکن‌های Matrix بود (۱۹ → ۲۱). دادهٔ موجود با مهاجرت افزاینده دست‌نخورده می‌ماند | بخش ۴ و ۶ |

---

## ۳. نقشهٔ مهاجرت

**قدم:** `MigrationStep(44, "account-types-and-project-collaboration", 1, _apply_account_types_and_collaboration)` — روی SQLite (preview/تست) و PostgreSQL (تولید) یک متن DDL.

ترتیب و قاعده:

1. `SqlProjectAccessStore.ensure_schema()` — روی جدول عضویت پروژه: `access_level TEXT DEFAULT ''`، `can_manage_members`، `can_manage_settings`، `wbs_roots TEXT DEFAULT ''`، `granted_by`، `granted_at`؛ روی جدول پروژه: `owner_user_id TEXT DEFAULT ''`. همه `ADD COLUMN` افزاینده؛ SQLite بدون `IF NOT EXISTS` است، پس تکراری‌بودن ستون به‌عنوان «قبلاً انجام شده» خورده می‌شود.
2. `SqlFreeUserFormStore.ensure_schema()` — جدول خالی `free_user_form_access` (+ `hardening` index/GRANT) ساخته می‌شود. **خالی** ساخته می‌شود، یعنی Free User بدون انتخاب، هیچ فرمی نمی‌بیند (خوانش ایمن تصمیم).
3. `identity_users.account_type` — فقط جاهایی که خالی است:

```sql
UPDATE identity_users
   SET account_type = CASE
         WHEN roles_json LIKE '%"global_admin%' THEN 'global_admin'
         WHEN roles_json LIKE '%"free_user%'   THEN 'free_user'
         ELSE 'pro_user'
       END
 WHERE account_type IS NULL OR account_type = '';
```

4. **`access_level` عمداً backfill نمی‌شود.** مقدار خالی = رکورد طبقه‌بندی‌نشده، و policy تا مالک در پنجرۀ اعضا سطح را اعلام نکند، همان اختیارِ توکن‌های قدیمی را برای آن پروژه محترم می‌شمارد (`legacy_unclassified`). حدس‌زدن سطح، تنها راهِ بی‌سروصدا قطع کردن دسترسی یک همکار فعال است؛ پس مهاجرت سطحی ثبت نمی‌کند و تصمیم به مالک برمی‌گردد.
5. هیچ `DELETE`، `DROP` یا بازنویسی داده در این قدم نیست. حسابی که پیش از این قدم به پروژه‌ای دسترسی داشت، بعد از آن هم دارد.
6. اگر جدول هویت قدیمی‌تر از ستون `account_type` باشد، قدم ۴۴ fail نمی‌کند؛ طبقه‌بندی به قدمی واگذار می‌شود که خود ستون را اضافه می‌کند.

**Parity:** `tests/test_database_migration_parity.py` سبز است (طرح SQLite و PostgreSQL هم‌ارز).

---

## ۴. فایل‌های تغییریافته (در مقایسه با `origin/main`)

```
...COUNT_TYPES_PROJECT_COLLABORATION_2026-12-08.md | 333 ++++++++
 src/construction_pm/administration_api.py          | 128 +++
 src/construction_pm/application/authorization.py   | 395 ++++++++-
 .../application/project_lifecycle.py               | 436 ++++++++--
 .../application/project_lifecycle_api.py           |  61 ++
 src/construction_pm/backend_p0/workspace_read.py   |  66 ++
 src/construction_pm/deployment/migrations.py       |  81 ++
 .../deployment/production_runtime.py               |  24 +
 src/construction_pm/form_builder_api.py            |  82 ++
 src/construction_pm/free_user_forms.py             | 269 ++++++
 src/construction_pm/http/form_builder_routes.py    |  54 +-
 src/construction_pm/http/production_composition.py |   3 +
 .../http/project_lifecycle_routes.py               | 368 ++++++++-
 src/construction_pm/identity_session.py            | 115 ++-
 src/construction_pm/p6_activity_master_api.py      |  46 +-
 src/construction_pm/p6_wbs_master_api.py           |  29 +
 src/construction_pm/preview/runtime.py             |  32 +
 src/construction_pm/preview/server.py              |   1 +
 src/construction_pm/preview/storage.py             |  34 +-
 src/construction_pm/project_collaboration.py       | 909 +++++++++++++++++++++
 src/construction_pm/user_directory.py              |  53 +-
 .../test_production_login_postgres_live.py         |  11 +
 tests/test_account_types_project_collaboration.py  | 800 ++++++++++++++++++
 tests/test_administration_api.py                   |  12 +-
 tests/test_migrations_admin_categories.py          |   8 +-
 tests/test_migrations_consent_notices.py           |   6 +-
 tests/test_migrations_financial_periods.py         |   6 +-
 tests/test_migrations_report_organizations.py      |   7 +-
28 files changed, 4233 insertions(+), 136 deletions(-)
```

این جدول خروجی مستقیم `git diff --stat origin/main...HEAD` است و خودِ این گزارش هم در همان diff می‌آید. سمت Frontend عمداً تغییر نکرد: تصمیم می‌گوید Backend مرجع نهایی اعتبارسنجی است و «امنیت = مخفی‌کردن دکمه/صفحه» نیست؛ یک تغییر ظاهری در UI جای اِعمالِ تصمیم در API را نمی‌گیرد.

---

## ۵. نتایج تست محلی (روی همین ماشین)

| اجرا | نتیجه |
|---|---|
| `tests/test_account_types_project_collaboration.py` | **۱۱ passed** در ۱۱.۰۷s |
| `tests/test_account_types_project_collaboration.py tests/test_administration_api.py` | **۱۵ passed** در ۳۰.۸۳s |
| دستهٔ همسایه: `test_administration_api.py test_privilege_gates_v26.py test_database_migration_parity.py test_platform_owner_project_access.py test_preview_platform_owner_writes.py test_form_builder_operational.py` | ۱۲۴ passed / ۱ failed — تک خطا همان شمارۀ توکن‌های Matrix بود (انتظار ۱۹، واقعیت ۲۱) که با ارجاع به تصمیم اصلاح شد؛ پس از اصلاح، اجرای مجدد این دو فایل ۱۵/۱۵ سبز |
| `python -m pytest -q` — کل سوئیت، **پس از اصلاحات / پیش از merge** | **۶۷۵۰ passed / ۳۵۴ skipped / ۰ failed** و ۱۷ subtests در **۴۸:۱۰** (گیت merge) |
| سوئیت کاملِ پیش از اصلاح (baseline محلی) | در ~۹۶٪ متوقف شد؛ میزبان ۲C/4T بود و دو سوئیت هم‌زمان به‌همراه PostgreSQL اجرا می‌شد. عدد مرجع همان اجرای CI است: 139 failed / 7007 passed / 17 skipped در 686.96s (بخش ۹) |
| اجرای مجدد فایل‌های قرمزِ CI: `test_scenario_service.py` + `test_account_types_project_collaboration.py` + `test_preview_runtime.py` | **۷۴ passed در ۲۷۸.۹۷s** |
| `test_scenario_diff.py` + `test_scenario_merge.py` + `test_scenario_merge_concurrency.py` + `test_comparisons_api.py` + `test_comparisons_routes.py` + `test_reference_api.py` | **۱۵۷ passed در ۳۸.۷۳s** |
| چهار تست شمارش مهاجرت + سوئیت پذیرش این تصمیم | **۲۷ passed در ۲۵.۷۷s** |
| سه ماژول live روی PostgreSQL واقعی (`pgserver`) | **۵۰ passed در ۱۳۰.۸۰s** — جزئیات و ردپای خطای race در بخش ۹.۲ |
| تست race (`test_two_cold_starts_apply_every_step_exactly_once`) سه بار متوالی | **pass** در 9.06s / 10.83s / 9.63s |
| **درخت merge‌شدهٔ `45f7fd9eb`** — ۱۳ فایلِ ناحیۀ تداخل با #2303/#2306: `test_account_types_project_collaboration.py`، `test_administration_api.py`، `test_privilege_gates_http.py`، `test_privilege_gates_v26.py`، `test_production_web_app.py`، `test_preview_runtime.py`، چهار تست شمارش مهاجرت، `test_platform_owner_project_access.py`، `test_database_migration_parity.py`، `test_level_resources.py` | **۲۲۹ passed در ۳۴۸.۰۵s** |
| **درخت merge‌شدهٔ `45f7fd9eb`** — `python -m pytest -q` (کل سوئیت؛ گیت merge) | **۶۷۵۸ passed / ۳۵۴ skipped / ۰ failed** و ۱۷ subtests در **۳۸:۳۴** (۸ تست بیشتر از پیش از merge، افزودۀ خود #2303/#2306) |
| **درخت merge‌شدهٔ `45f7fd9eb`** — سه ماژول live با PostgreSQL واقعی (`pgserver`) | **۵۰ passed در ۱۰۴.۱۹s** — همان مجموعه‌ای که قبل از merge ۱۳۰.۸۰s بود |

---

## ۶. شواهد API-level

### ۶.۱ دامنهٔ واقعی Limited WBS Read (نه فقط UI)

پروژهٔ `acct-scope` با دو شاخه: `SCOPE-A (SCOPE-A-1)` و `SCOPE-B (SCOPE-B-1)`. به `PEER` فقط `SCOPE-A` داده می‌شود:

```
POST /collaboration/members  {level: "limited_wbs_read", wbs_roots: ["SCOPE-A"]}
  -> grant: wbs_scope_limited = true, wbs_roots = ["SCOPE-A"]

GET  /api/projects/acct-scope/p6/wbs            -> {"SCOPE-A", "SCOPE-A-1"} فقط
GET  /api/projects/acct-scope/p6/wbs/SCOPE-B    -> 404 P6_WBS_MASTER_NOT_FOUND
GET  .../p6/wbs/WBS-acct-scope  (ریشۀ خودِ پروژه)          -> 404 (بیرون دامنه، حتی ریشه)
GET  /api/v2/workspace/control-room/read        -> {"SCOPE-A", "SCOPE-A-1"}
GET  همان endpoint برای مالک                     -> {"SCOPE-B", "SCOPE-B-1"} هم دارد
PUT  .../members/PEER/wbs-scope {roots:["SCOPE-B"]} -> level به limited_wbs_read حرکت می‌کند
                                                    و حالا {"SCOPE-B","SCOPE-B-1"} دیده می‌شود، SCOPE-A نه
```

دو نکته که در اجرا اصلاح شد: (الف) `PUT /wbs-scope` روی عضوی با سطح `write` بی‌اثر می‌ماند چون دامنه از سطح مشتق می‌شود — پس اعلام شاخه‌ها خودش سطح را به `limited_wbs_read` می‌برد؛ (ب) گرهٔ پنهان باید `404` بدهد نه «۲۰۰ با فهرست خالی»، وگرنه API وجودِ داده را لو می‌دهد.

### ۶.۲ قطع فوری دسترسی

```
POST /collaboration/members {user: PEER, level: "read"}   -> 201 (level read, is_owner false,
                                                                 هر دو پرچم مدیریت false,
                                                                 granted_by = OWNER)
POST /api/projects/acct-first/p6/wbs  (نوشتن با سطح read) -> 403 AUTHORIZATION_PERMISSION_DENIED
PATCH /collaboration/members/PEER {level: "write"}        -> 200، و حالا PEER گره می‌سازد (201)
DELETE /collaboration/members/acct-peer                   -> 200 {"revocation": {"revoked": true}}
GET  /api/projects/acct-first/p6/wbs   (همان درخواست بعدی) -> 403  (کش/_grant_ ذخیره‌ای نیست)
GET  /api/projects/acct-first                             -> 403
POST /collaboration/members {PEER, level: "read"} توسط مالک -> 201 (دعوت مجدد ممکن است)
GET  /api/projects/acct-scope/p6/wbs   (پس از revoke در پروژهٔ دامنه‌دار) -> 403
```

Cross-tenant: Pro User عضوِ یک پروژه، همان مسیر پروژهٔ دیگر را با `403 PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`
می‌گیرد؛ پروژه‌ای که هرگز به آن دعوت نشده (`acct-locked`) در فهرست پروژه‌هایش نیست و خواندنش همان ۴۰۳ است.

### ۶.۳ Free User فقط فرم خودش

```
# مالک سامانه دو فرم در acct-forms می‌سازد؛ برای FREE فقط free-form-a انتخاب می‌شود
GET  /api/projects/acct-forms/forms/templates              -> مالک: [a, b] / FREE: ["free-form-a"]
GET  .../forms/templates/free-form-b                       -> 403 FORM_NOT_AUTHORIZED_FOR_ACCOUNT
POST .../forms/submissions {template_id: free-form-a}      -> 200 (author = FREE)
POST .../forms/submissions {template_id: free-form-b}      -> 403 FORM_NOT_AUTHORIZED_FOR_ACCOUNT
GET  .../forms/submissions                                 -> فقط submission خودش
GET  /api/projects/acct-forms/forms                        -> 403 FREE_USER_* (طراحی/نمای کلی)
GET  .../forms/templates/free-form-a/versions              -> 403 FREE_USER_FORM_SURFACE_DENIED
GET  .../forms/templates/free-form-a/diff                  -> 403 FREE_USER_*
POST .../forms/templates  (ساخت فرم)                        -> 403 FREE_USER_*
# Free User بدون هیچ انتخابی:
GET  .../forms/templates -> [] ، GET یک فرم -> 403 ، POST submission -> 403  (fail-closed)
```

ورود به محیط Engineering و ساخت پروژه:

```
GET  /api/projects/<engineering scope>                     -> 403 MODULE_ACCESS_DENIED
                                                            details.reason = "account_type_free_user"
POST /api/projects                                         -> 403 MODULE_ACCESS_DENIED
Workbench/Resolver                                        -> 403 MODULE_ACCESS_DENIED
```

### ۶.۴ Global Admin از مسیر دعوت قابل‌ساخت نیست

```
POST /collaboration/members {level: L}   برای L در {global_admin, project_admin, owner, admin, planner, viewer}
      -> 400 PROJECT_ACCESS_LEVEL_INVALID           (شش سطحِ جعلی، همه رد)
POST .../administration/users {account_type: "global_admin"} توسط مالک سامانه
      -> 409 ACCOUNT_TYPE_NOT_ASSIGNABLE
دعوتِ PEER به acct-scope با سطح read -> 201، و همان حساب هم‌زمان در acct-alpha read و
      در acct-beta write است؛ نوع حساب هیچ‌جا عوض نمی‌شود
POST .../administration/users {account_type: "free_user"} -> 200 با roles = []
      (نوع حساب از نقش جداست: حساب Free بدون هیچ role‌ای ساخته می‌شود)
```

### ۶.۵ مالکیتِ دو مجوز مستقل

```
POST /collaboration/members {SECOND, level: "read", can_manage_members: true} -> grant = true
PATCH .../members/THIRD {can_manage_members: true} توسط SECOND (غیرمالک)
      -> 403 PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY
PATCH .../members/THIRD {can_manage_settings: true} توسط مالک -> 200، level همان "read" می‌ماند
PATCH .../members/THIRD {can_manage_members: true} توسط THIRD (خودش)
      -> 403 PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY
```

### ۶.۶ پنجرۀ Admin > Users همان چیزی را می‌نویسد که Backend می‌خواند

```
POST .../administration/users {account_type: "free_user", password: "Acceptance-2026"}
      -> 200، user.account_type = "free_user"، user.roles = []
PUT  .../administration/users/{id}/free-forms {project_id, template_ids: [a, b]}
      -> 200 {account_type: "free_user", forms: ["free-form-a", "free-form-b"]}
GET  .../users/{id}/free-forms -> forms_by_project = {"acct-forms": [a, b]}
GET  /api/projects/acct-forms/collaboration/members
      -> هیچ ردیفی برای این کاربر نیست (انتخاب فرم = عضویت نیست)
PUT  .../users/{id}/free-forms {template_ids: []} -> 200 forms = [] (جایگزینی، نه الحاق)
PUT  .../users/{pro_id}/free-forms برای حساب Pro    -> 400 ACCOUNT_TYPE_NOT_FREE_USER
GET  .../administration/users/{x}/free-forms توسط یک read-member
      -> 403 (فهرست دیدنی است، نوشتن نه)
POST .../administration/users توسط عضو write (نه مالک، نه admin) -> 403
```

### ۶.۷ بقا پس از مهاجرت (دادهٔ موجود حذف نمی‌شود)

همان فایل دیتابیس با `open_preview_runtime(..., reset=False)` باز می‌شود:

```
پروژه‌ها: acct-first و acct-scope در فهرست OWNER باقی
WBS: هر چهار گره SCOPE-* سر جایشان
grantها: سطح write روی acct-delta و can_manage_members=true روی acct-gamma بدون دعوت مجدد
انتخاب فرم: FREE همچنان فقط free-form-a را می‌بیند
نوع حساب: acceptance.free = free_user و acceptance.pro = pro_user در Admin > Users
```

### ۶.۸ استقلال سطح در هر پروژه و ممنوعیت سرایت

```
acct-alpha (متعلق به SECOND): invite read  -> POST .../p6/wbs = 403
acct-beta  (متعلق به THIRD) : invite write -> POST .../p6/wbs = 201
acct-locked (مالک SECOND، بدون دعوت)       -> POST .../p6/wbs = 403
GET /api/projects برای PEER -> acct-alpha و acct-beta در فهرست، acct-locked نیست
GET /api/projects/acct-locked               -> 403 PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED
```

یعنی عضویت در یک پروژه، هیچ دسترسی‌ای به پروژهٔ دیگرِ همان مالک نمی‌دهد (بند ۳ تصمیم).

---

## ۷. تصمیم‌هایی که خارج از متن تصمیم گرفته شد (اعلام، نه اعمالِ خاموش)
1. **جدول `free_user_form_access`** سازوکاری است که در متن تصمیم نام برده نشده؛ برای «فقط فرم منتخب» لازم بود و خالی شروع می‌شود (fail-closed).
2. **کدهای خطای جدید**: `PROJECT_MANAGEMENT_PERMISSION_OWNER_ONLY`، `FORM_NOT_AUTHORIZED_FOR_ACCOUNT`، `FREE_USER_LIBRARY_DENIED`، `FREE_USER_FORM_SURFACE_DENIED`، `ACCOUNT_TYPE_NOT_ASSIGNABLE`، `ACCOUNT_TYPE_INVALID`، `PROJECT_OWNER_ACCESS_IMMUTABLE`، `PROJECT_MEMBERS_MANAGE_DENIED`، `FREE_FORM_STORE_UNAVAILABLE`. متن تصمیم کدها را نام نگرفته بود.
3. **`limited_wbs_read` به‌عنوان سطحِ مجزا** (سه سطح: read/write/limited_wbs_read) — خوانش مستقیم «Read / Write / Limited WBS Read» در بند ۲ تصمیم.
4. **عدم backfill سطح دسترسی** — انتخاب آگاهانه برای پایبندی به «داده و دسترسی موجود حذف نشود» (بخش ۳، بند ۴).
5. **`legacy_unclassified`** پلی است که تا اعلام سطح توسط مالک، رفتار قدیمی را می‌شکند نه حذف.

---

## ۸. آیتم‌های باز / مسدود (با دلیل)

| # | مورد | وضعیت | دلیل |
|---|---|---|---|
| 1 | `ai_action_activity_tools.py:184` و `scenario_merge.py:295` بدون `wbs_repository` به `P6ActivityMasterAPI` می‌روند | باز | این دو مصرف‌کنندۀ آفلاین/داخلی‌اند، نه مسیر HTTP؛ فقط narrow روی ریشهٔ دقیق انجام می‌شود. سیم‌کشی نیاز به repository در آن دو composition دارد و رفتار غیر-HTTP را تغییر می‌دهد |
| 2 | پاسخ‌های هویت هنوز `account_type` را در body برنمی‌گردانند: `deployment/production_web.py` (مسیرهای `POST /api/session` و `POST /api/signup`) هیچ ارجاعی به `account_type` ندارد و `GET /api/session` در `http/project_lifecycle_routes.py:855` فقط `user_id/tenant_id/roles/expires_at` را می‌دهد | باز | سمت client است و روی تصمیم اثر ندارد، چون Backend نوع حساب را از session خودش می‌خواند نه از بدنهٔ درخواست. افزودنش یعنی تغییر قرارداد پاسخ؛ روی ده‌ها تست client می‌افتد و شایستهٔ یک PR مستقل است |
| 3 | `ROLE_CATALOG` (در `global_administration.py:67`) هنوز ۱۱ نقش را فهرست می‌کند و هر ۱۱ به همان سه توکن قدیم (`project_admin`/`planner`/`viewer`) نقشه می‌شوند | باز (عمدی) | این‌ها نقش‌اند نه نوع حساب؛ تصمیم می‌گوید «باید بررسی و به permission پروژه‌ای تبدیل شوند» — ترجمه در `LEGACY_ACCOUNT_ROLE_TOKENS` انجام شد، حذف کاتالوگ با «حذف بدون بررسی» در تضاد است |
| 4 | پنجرۀ *خواندن* Admin > Users همچنان با `PROJECT_READ` (مسیر `administration_api.users_view`) سنجیده می‌شود | باز | سفت‌کردنش به سطح مالک، از مرز این تصمیم بیرون است و در ده‌ها تست موجود موج برمی‌دارد |
| 5 | مدیریت اعضا توسط مالکِ سامانه (نه سازندۀ پروژه) هنوز به مسیر legacy در `_require_manager` تکیه دارد | باز | رفتار درست است اما رمزِ «فقط مالک پروژه» را از مسیر legacy می‌گیرد؛ نیاز به تست مستقل دارد |
| 6 | خطای Runtime و اتصال PostgreSQL در Preview | خارج از این کار | طبق بند ۵ تصمیم: مستقل از این کار بررسی شود |
| 7 | شمارۀ PR و SHA نهایی `main` | انجام شد: PR #2307 | گیت merge روی درخت ترکیبی `45f7fd9eb` گرفته شد: سوئیت کامل محلی ۶۷۵۸ passed / ۳۵۴ skipped / ۰ failed، سوئیت هدفمندِ ناحیۀ تداخل ۲۲۹ passed، سه ماژول live با PostgreSQL واقعی ۵۰ passed، و هر ۱۰ چک CI روی همان head که merge شد (`99a40b814`) سبز. SHA نهایی `main`: `aa6570af3` (`Merge pull request #2307 from consttruction-pm/feat/account-types-project-collaboration`) |
| 8 | `_flush()` در `SqlProjectAccessStore` بیرون مسیر مهاجرت همچنان به‌صورت پیش‌فرض connection را commit می‌کند | باز (عمدی) | همان رفتار، ریشۀ خطای CI بود و در گام ۴۴ با `commit=_keep_transaction_open` بی‌خطر شد. پیش‌فرض را تغییر نمی‌دهم چون مسیرهای runtime (Preview و composition تولید) به commit خودش اتکا دارند و آن‌ها در مرز این تصمیم نیستند |
| 9 | `ensure_schema()` در هر دو store خطای «از قبل موجود است» را می‌بخشد، و در PostgreSQL یک statement شکست‌خورده کل تراکنش را می‌کشد | باز (نیازمند savepoint) | بعد از اصلاح، دو cold-start هم‌زمان قفل bootstrap را نمی‌شکنند، پس این مسیر دیگر در تست‌ها باز نمی‌شود؛ اگر دو فرآیند بدون قفل هم‌زمان bootstrap کنند باید هر attempt داخل `SAVEPOINT` اجرا شود — شایستۀ یک کار مستقل |

---

## ۹. وضعیت گیت‌ها: خطای CI، ریشهٔ هر سطل، و شاهد محلی

### ۹.۱ آنچه CI گزارش کرد (روی `970fb6345`)

`gh pr checks 2307`: `test (3.11)` = **139 failed / 7007 passed / 17 skipped در 686.96s**؛ `test (3.12)`, `test (3.13)` و `postgres` هم fail. این‌ها رگرسیون همین برنچ‌اند، نه نویز زیرساختی: baseline گرفته شد — #2305 روی گیت `postgres` سبز بود و #2303 روی تست‌ها. فقط دو چک Vercel از پیش خراب‌اند (روی #2306/#2305/#2303 دقیقاً همان fail، و روی HEADِ main اصلاً وجود ندارند)؛ طبق بند ۵ تصمیم، خطای Runtime/اتصال PostgreSQL در Preview مستقل از این کار بررسی می‌شود.

| # | سطل (از لاگ CI) | تعداد | ریشهٔ تأییدشده | اصلاح |
|---|---|---|---|---|
| 1 | `AuthorizationError: authorization denied for permission=project.read` در `test_scenario_*` / `test_comparisons_*` | 124 | هر Pro User بدون row عضویت در همه‌چیز رد می‌شد؛ harnessهای واحد (مانند `tests/test_scenario_service.py`) هیچ access store‌ای به سرویس نمی‌دهند و پروژه‌های seed‌شده row مالکیت ندارند، پس `grant=None` و `account_type=pro_user` مرگ قطعی بود | `_unclassified_project()` + `_standing()` در `application/project_lifecycle.py`: پروژه‌ای که مالکش ثبت نشده بیرون این تصمیم است و اختیارات token های نقش قدیمی را تا اعلام سطحِ مالک نگه می‌دارد |
| 2 | سه پروژهٔ shared reference در فهرست نبود (`test_every_authenticated_role_sees_the_three_shared_projects`, `test_newcomer_sees_the_three_shared_projects_without_memberships`) | 6 | فیلتر `list_projects` فلگ `shared_reference` را به context نمی‌داد، برخلاف `_context_for_project` | `_shared_reference()` تنها منبع این فلگ شد و هر دو مسیر از آن می‌خوانند |
| 3 | `assert 201 == 403` (`test_preview_project_creation_initializes_real_workspace_and_persists`, `test_planner_can_write_project_but_not_administer`) | 2 | `can_create_project` ساخت پروژه را به هر حساب pro_user می‌داد؛ پس viewer/planner قدیمی هم مجاز می‌شد — یعنی تصمیم جدید یک دسترسی را **اضافه** می‌کرد | مسیر legacy در `can_create_project`: اگر session توکن نقش دارد، همان `Permission.PROJECT_ADMIN` لازم است (`planner` ندارد → 403؛ `project_admin` دارد → مجاز). حساب خالصِ `pro_user` که از ثبت‌نام جدید می‌آید آزاد است |
| 4 | شمارش گام‌های مهاجرت در چهار تست | 5 | افزودن ثبت ۴۴ به `PRODUCTION_STEPS`، طول رجیستری و فهرست گام‌های pending را یکتا تغییر داد | چهار تست مکانیکی به‌روز شد (`len(PRODUCTION_STEPS) == 44`، افزودن ۴۴ به فهرست applied) |
| 5 | `InFailedSqlTransaction` در `test_two_cold_starts_apply_every_step_exactly_once` | 1 | ریشهٔ واقعی با reproduction روی PostgreSQL واقعی گرفته شد: `_flush()` در `SqlProjectAccessStore` به‌صورت پیش‌فرض `connection.commit()` را صدا می‌زند، پس گام ۴۴ **وسط bootstrap تراکنش را commit می‌کرد** و قفل advisory که دو cold start را serialize می‌کند (transaction-scoped) آزاد می‌شد؛ thread دوم هم‌زمان همان DDL را اجرا می‌کرد. ردپا: `migrations.py:504 _harden_tables` و thread دوم با `applied=1, ledger=44` | (الف) در گام ۴۴ هر دو store با `commit=_keep_transaction_open` ساخته می‌شوند تا تراکنش در hand caller بماند؛ (ب) UPDATE طبقه‌بندی به‌جای بلعیدن خطا، شکل جدول را پیش از اجرا از `information_schema` می‌خواند — هیچ statement ای که بتواند تراکنش را بکشد، بی‌محافظ اجرا نمی‌شود |
| 6 | `AssertionError` روی شکل پاسخ `POST /api/projects/<id>/open` | 1 | قرارداد پاسخ از ۵ کلید به ۱۳ کلید رسید (مجوزهای این حساب در همین پروژه) | تست integration به قرارداد جدید به‌روز شد؛ پنج کلید قدیمی دست‌نخورده‌اند |

### ۹.۲ شاهد محلی روی PostgreSQL واقعی (همین ماشین، `pgserver`)

- **تک‌boot روی schema تازه: ۴۴ گام، بدون خطا** (`BOOT OK applied 44 ledger 44`) — پس خودِ گام ۴۴ روی PostgreSQL سالم است و `identity_users.account_type` و `roles_json` هر دو پیش از آن وجود دارند؛ خطا از race می‌آمد، نه از DDL.
- **reproduction مسابقه با traceback کامل** (دو thread، schema تازه): thread 1 در `migrations.py:504` داخل `_harden_tables` با `InFailedSqlTransaction` می‌افتد و thread 2 فقط **یک** گام اعمال می‌کند — دقیقاً همان عددی که اگر قفل bootstrap وسط کار آزاد شود انتظار داریم.
- **پس از اصلاح**: همان تست سه بار متوالی سبز شد (`9.06s`, `10.83s`, `9.63s`).
- **سه ماژول live** (`test_cubi_database_operationalization_postgres_live.py`, `test_production_login_postgres_live.py`, `test_postgres_reference_projects_live.py`): **۵۰ passed در ۱۳۰.۸۰s** — همان مجموعه‌ای که در CI هشت خطا داشت (race، شکل پاسخ open، planner→403 و پنج تست پروژه‌های shared reference).



### ۹.۳ `main` بعد از ساختنِ برنچ حرکت کرد — تداخل بررسی شد

این برنچ از `c828d6acd` ساخته شد (همان `main` که #2300 و #2302 در آن بودند). حین کار، `main` به `13a97d350` رسید: **#2306** (معماری بدون provider) و **#2303** («۴ اصلاح مدل نقش — دسترسی پروفایل‌ها به Workspace»). #2303 با این کار فایل مشترک دارد: `administration_api.py`، `http/project_lifecycle_routes.py` و `privilege_gates.py`.

- **تداخل مکانی**: `git merge-tree --write-tree origin/main HEAD` بدون هیچ conflict تمام شد؛ merge محلی = `45f7fd9eb`. هر ۲۸ فایل این برنچ سرِ جایشان هستند و تغییرات هر دو طرف مانده (مثلاً `preview/runtime.py`: ۳۲ سطرِ این برنچ کنار ۲۵ افزوده/۷ حذفِ #2303).
- **تداخل معنایی** با پلِ جدید `ProjectLifecycleHttpRoutes._matrix_authorized_context` در #2303 (چند token نقش قدیمی را از پروفایل امنیتی به session اضافه می‌کند): آن context از `ProjectContext.authorization_context()` ساخته می‌شود و **همۀ فیلدهای تصمیم را منتقل می‌کند** (`account_type`, `project_level`, `is_project_owner`, `can_manage_members`, `can_manage_settings`, `wbs_scope_limited`, `wbs_roots`, `legacy_unclassified`). سه حالت در `RoleBasedAuthorizationPolicy.is_allowed`:
  ۱) اگر row عضویت باشد (`project_level` یا مالکیت)، پاسخ فقط از همان سطحِ پروژه می‌آید و token های تزریق‌شده اصلاً وارد محاسبه نمی‌شوند؛
  ۲) اگر عضو نباشد و پروژه مالکِ شناخته‌شده داشته باشد، شاخۀ `ACCOUNT_PRO_USER` قبل از هر token ای `False` می‌دهد — پس این پل نمی‌تواند دسترسی‌ای را که تصمیم بسته برگرداند؛
  ۳) فقط پروژه‌های `legacy_unclassified` (بدون row مالک) رفتار قبل از تصمیم را نگه می‌دارند، که خودِ بند «حفظ داده و دسترسی موجود» است، نه ساختن نقش جدید.
- **انحصار Global Admin بعد از merge هم برجاست**: نگهبان `user_directory.py:843` (پنجرۀ Users) و `project_collaboration.py:887` (دعوت پروژه) در درخت ترکیبی موجودند و #2303 پایین‌تر از آن‌ها تصمیم می‌گیرد. تست ۶.۴ همین را روی درخت merge‌شده دوباره می‌خواند.
- **احراز رفتار ترکیبی**: اول سوئیت هدفمندِ فایل‌های مشترک، بعد سوئیت کامل محلی روی `45f7fd9eb` (عددها در بخش ۵) و CI روی همین commit.

## ۱۰. چه چیزی تأیید نشده است

- **PostgreSQL تولیدی**: سه ماژول live و مهاجرت روی یک PostgreSQL واقعی اما محلی (`pgserver`) اجرا شدند، نه روی سرویس تولیدی و نه روی دادهٔ زندهٔ CUBI. طرح افزاینده است و parity ساختار سنجیده شده، اما boot تولیدی هنوز شاهد خودش را می‌خواهد.
- **مقیاس داده**: زمان `UPDATE identity_users` در گام ۴۴ روی میلیون رکورد اندازه‌گیری نشده؛ روی جداول خالی/کوچک تست شده و چون فقط رکوردهای بدون `account_type` را لمس می‌کند، در بدترین حالت یک sweep تک‌بار است.
- **مسیرهای غیر-HTTP** (آیتم ۱ بخش ۸) و **نمایش `account_type` در پاسخ‌های هویت** (آیتم ۲) عمداً تغییر نکردند؛ رفتار Backend در هر دو مسیر درست است ولی قرارداد پاسخ دست‌نخورده مانده.
- **کلاینت**: هیچ فایل frontend تغییر نکرد، پس تست‌های UI برای این سه نوع حساب و پنجرۀ اعضا نوشته نشده‌اند — تصمیم Backend را لازم می‌دانست، نه بازطراحی UI را.
- **خطای Runtime/اتصال PostgreSQL در Preview**: طبق بند ۵ تصمیم، بیرون از این کار است و در این PR دست‌نخورده باقی مانده.

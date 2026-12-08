# گزارش ممیزی و نقشهٔ مهاجرت — انواع حساب و همکاری در سطح پروژه

**تاریخ:** 2026-12-08
**برنچ:** `feat/account-types-project-collaboration`
**پایه:** `origin/main` شامل `d6f193b88` (PR #2302) و `0b3884ff8` (PR #2300)
**کامیت‌های این کار:** `1e45ac5ea` (لایهٔ هویت/تصویب) + `c7e2135e7` (merge از main) + `8c5267082` (اجرای Free User، grantهای انحصاری مالک، دامنهٔ WBS)
**ریپازیتوری:** `https://github.com/consttruction-pm/consttruction-pm-platform.git`
**PR:** #2307 (برنچ پاش‌شده: `feat/account-types-project-collaboration`)
**کامیت گزارش:** `8c5267082` کار + این سند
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
 src/construction_pm/administration_api.py          | 128 +++
 src/construction_pm/application/authorization.py   | 383 ++++++++-
 .../application/project_lifecycle.py               | 362 ++++++--
 .../application/project_lifecycle_api.py           |  61 ++
 src/construction_pm/backend_p0/workspace_read.py   |  66 ++
 src/construction_pm/deployment/migrations.py       |  59 ++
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
 tests/test_account_types_project_collaboration.py  | 800 ++++++++++++++++++
 tests/test_administration_api.py                   |  12 +-
 22 files changed, 3773 insertions(+), 117 deletions(-)
 22 files changed, 3773 insertions(+), 117 deletions(-)
```

این جدول خروجی مستقیم `git diff --stat origin/main...HEAD` است (فایل گزارش هم به‌عنوان سند اضافه‌شده در همان diff می‌آید). سمت Frontend تغییر نکرد — عمداً.  — عمداً. تصمیم می‌گوید Backend مرجع نهایی اعتبارسنجی است و «امنیت = مخفی‌کردن دکمه» نیست؛ یک تغییر ظاهری در UI جای اِعمالِ تصمیم در API را نمی‌گیرد.

---

## ۵. نتایج تست محلی (روی همین ماشین)

| اجرا | نتیجه |
|---|---|
| `tests/test_account_types_project_collaboration.py` | **۱۱ passed** در ۱۱.۰۷s |
| `tests/test_account_types_project_collaboration.py tests/test_administration_api.py` | **۱۵ passed** در ۳۰.۸۳s |
| دستهٔ همسایه: `test_administration_api.py test_privilege_gates_v26.py test_database_migration_parity.py test_platform_owner_project_access.py test_preview_platform_owner_writes.py test_form_builder_operational.py` | ۱۲۴ passed / ۱ failed — تک خطا همان شمارۀ توکن‌های Matrix بود (انتظار ۱۹، واقعیت ۲۱) که با ارجاع به تصمیم اصلاح شد؛ پس از اصلاح، اجرای مجدد این دو فایل ۱۵/۱۵ سبز |
| `python -m pytest -q` (کل سوئیت) | در حال اجرا — عدد نهایی در همین فایل پس از پایان نوشته می‌شود |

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
| 7 | شمارۀ PR و SHA نهایی `main` | در انتظار پایان سوئیت کامل محلی | تصمیم: «پس از تست به main منتقل شود» — تا سبز شدن محلی merge نمی‌شود |

---

## ۹. وضعیت گیت‌ها (baseline)

`gh pr checks 2307`:

| گیت | وضعیت | تفسیر |
|---|---|---|
| `test (3.11)` / `test (3.12)` / `test (3.13)` / `postgres` | در انتظار/در حال اجرا | همان سوئتی که محلی در حال اجراست؛ تصمیم مالک «merge پس از سبز شدن محلی» است، نه منتظر CI ماندن |
| `typecheck (apps/web, desktop, mobile, client-sync)` | روی main سبز است؛ این برنچ هیچ فایل frontend تغییر نداده | بی‌خطر |
| `Vercel – consttruction-pm-platform-public` و `Vercel – consttruction-pm-platform-web` | fail — «Deployment failed» با صفر ثانیه و بدون URL | **از پیش موجود**: روی #2306، #2305 و #2303 دقیقاً همان دو چک همان‌طور fail‌اند، و روی HEADِ main اصلاً وجود ندارند. نویز زیرساختی Vercel است، نه رگرسیون این کار |
| `Vercel – cubi-web-preview` | pending | روی PRهای دیگر pass شده |

---

## ۱۰. چه چیزی تأیید نشده است

- عدد نهایی سوئیت کامل محلی (در حال اجرا روی همین ماشین؛ میزبان ۲C/4T است و اجرای کامل ساعت‌ها طول می‌کشد).
- اجرای واقعی روی PostgreSQL در production: فقط هم‌ارزی طرح (parity) و مسیر `for_postgres` تست شده؛ اتصال زنده به همان ردیفی است که در بخش ۸ (آیتم ۶) مستقل بررسی می‌شود.
- مهاجرت روی دادهٔ تولیدیِ بزرگ: قدم ۴۴ افزاینده است و روی جداول خالی/کوچک تست شده؛ زمان `UPDATE identity_users` روی میلیون رکورد اندازه‌گیری نشده است.

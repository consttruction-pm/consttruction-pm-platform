# خط ۱ — چارتر دائمی و ژورنال واحدها

**وضعیت:** معتبر تا اعلام تغییر (چارتر مالک، ۲۰۲۶-۱۲-۰۹)
**مأموریت:** تکمیل Enterprise تا پاریتی کامل با Help نسخه ۲۶
**ماهیت این فایل:** فقط داک است؛ شاهد جدیدی نمی‌خواهد و هیچ کدی را تغییر نمی‌دهد.

## ۱. چارتر (متن مالک، بدون تغییر)

چارتر دائمی خط ۱ (تا پایان کامل Engineering؛ تا اعلام تغییر معتبر است). از این پس فقط با
کلمهٔ «ادامه» جلو می‌روی و منتظر دستور جدید نمی‌مانی.

■ مأموریت: تکمیل Enterprise تا پاریتی کامل با Help نسخه ۲۶.

■ دامنه: هر بند Help در Enterprise/Administration — SCH-005/006، TRK-002، WS-009/010،
CUBI-001/002/003، UTIL-001، Baselines، Users، Security Profiles، interchange و مسیر /app.

■ قید قطعی مالک: read-only روی پروژه‌های production؛ نوشتن فقط در Test/Preview با اثبات
جداسازی؛ بلاکر production فقط با شاهد read-only؛ ممنوعیت ساخت پروژه یا درج داده در production.

■ صف واحدها: ۱) بستن SCH-006 (پنج تست Postgres + شاهد جداسازی جدا برای هر سه پروژه + ترکیب
گزارش SQLite/Postgres) ۲) UTIL-001 (interchange) ۳) TRK-002 ۴) WS-009 و WS-010
۵) CUBI-001/002/003 ۶) رفع ۴۰۴ /app و مسیرهای Enterprise ۷) ممیزی پایانی: هر بند Help یک
ردیف با وضعیت نهایی + گزارش نهایی Enterprise با SHAها، اعداد و بلاکرها.

■ واحد جاری را اول تا نقطهٔ نتیجه ببند، بعد صف را از شمارهٔ بعد ادامه بده؛ هیچ‌گاه idle نمان.

□ قواعد مشترک پنج خط:

۱) مرجع رفتار و پذیرش فقط Help نسخه ۲۶؛ هیچ قابلیت مستند حذف/ساده/ناقص نمی‌شود؛ انحراف فقط
با استناد بند Help و ثبت DOCUMENTED DIVERGENCE.

۲) چرخهٔ هر واحد: تحلیل از Help → پیاده‌سازی شاخه → شاهد عملکردی واقعی روی هد (UI/HTTP/DB،
نه ادعا) → merge main فقط یک‌بار → گیت محلی روی هد نهایی → merge PR → شاهد post-deploy
(خط ۴) → fix-log + سند شاهد + ردیف رجیستر با PR مستقل.

۳) گیت: full pytest یک‌بار روی هد نهایی؛ اگر تقاطع فایل با main صفر بود تست هدفی + شاهد
قبلی با هش تقاطع؛ سقف دو suite هم‌زمان و RAM آزاد ≥۲.۵GB؛ بستن پروسه‌های یتیم؛ doc-only =
شاهد قبلی.

۴) هیچ تأیید تکراری از مالک برای merge/گیت/شاهد/تصمیم فنی گرفته نمی‌شود؛ تصمیم را با Help
نهایی کن و برو. فقط نوشتن روی production، حذف/تغییر داده و تغییر تنظیمات محیط غیر Engineering
escalate می‌شود و همان هم با شاهد read-only به‌عنوان بلاکر ثبت می‌شود.

۵) حالت اجرا اقتصادی و صریح (Effect)، نه Auto. موازی‌سازی حداکثری درون خط، بدون دو suite
سنگین هم‌زمان.

۶) مالکیت فایل: خط ۱ مالک enterprise/* است. قبل از merge تقاطع را چک کن؛ اگر >۰ بود با خط
مالک هماهنگ کن و کار را در یک PR جمع کن.

۷) ترتیب merge بین‌خطی: خط ۲ → خط ۵ → خط ۳ → خط ۱ → شاهد production خط ۴.

۸) «ادامه» = واحد جاری را تا نقطهٔ نتیجه ببند و بی‌درنگ واحد بعدی صف را شروع کن.

۹) گزارش فقط در نقطهٔ نتیجه (merge/SHA/شاهد/بلاکر)، کوتاه و با عدد.

## ۲. تفسیر اجرایی که این خط از چارتر اعمال می‌کند

- **مرجع، نه حدس.** هر تصمیم رفتاری با بند Help نسخه ۲۶ بسته می‌شود و شمارهٔ سند/فصل/ایندکس
  در سند همان واحد نوشته می‌شود (rule 1). جایی که Help صریح است، اجازهٔ پرسش از مالک لازم
  نیست؛ جایی که Help ساکت است، رفتار موجود حفظ و به‌عنوان DOCUMENTED DIVERGENCE ثبت می‌شود.
- **توالی واقعی صف.** SCH-006 نصف راه است (پیاده‌سازی + شاهد SQLite + شاهد client سبز؛
  پنج تست PostgreSQL در صف منابع). تا بستن آن، واحد جدید شروع نمی‌شود، اما کارهای مستقل
  (تحلیل Help، probeهای read-only، طراحی) متوقف نمی‌شوند (rule 8 + «idle نمان»).
- **یک PR برای هر واحد** (rule 2): fix-log، سند شاهد و ردیف رجیستر در همان PR واحد.
- **ترکیب کار هم‌ناحیه.** سه register SQLite-only (leveling-log، tracking-layouts،
  global-changes) یک ریشهٔ مشترک دارند، پس store Postgres‌شان یک واحد است نه سه تا؛ این کار
  با TRK-002 (شمارهٔ ۳ صف) جمع می‌شود تا یک دور گیت مصرف کند.
- **نقطهٔ توقف تولید.** هر نیاز به نوشتن روی production به‌جای انجام، به‌عنوان بلاکر با شاهد
  read-only ثبت و از آن عبور می‌شود.

## ۳. صف و وضعیت لحظه‌ای

| # | واحد | وضعیت | شواهد/اعداد ثبت‌شده |
|---|---|---|---|
| 1 | SCH-006 Activity Count parity | باز — در انتظار دور نهایی PostgreSQL | SQLite witness ۸ تست (دور قبلی ۷/۷ سبز، `7 passed in 596.77s` و `7 passed in 403.67s`)؛ client ۱۰/۱۰ + typecheck exit 0؛ PostgreSQL دور اول: ۱۶ collect، ۱۳ pass / ۳ fail که هر سه «تست اشتباه» بود و بازنویسی شد؛ دور دوم روی هد merge `01cff66e7` در صف |
| 2 | UTIL-001 (interchange) | در صف | تحلیل Help و probe آماده؛ شاهد ۴۰۴ قبلی در خط ۴۰۴ها بسته شد (PR #2326/#2327) |
| 3 | TRK-002 + store Postgres سه register | در صف | بلاکر/محدودیت ثبت‌شده؛ probe today: `/p6/tracking-layouts` → `404 ROUTE_NOT_FOUND` روی main `057d443cb` |
| 4 | WS-009 / WS-010 | در صف | — |
| 5 | CUBI-001 / 002 / 003 | در صف | — |
| 6 | رفع ۴۰۴ /app و مسیرهای Enterprise | در صف | — |
| 7 | ممیزی پایانی + گزارش Enterprise | در صف | — |

## ۴. شواهد read-only که این چارتر به آن‌ها تکیه می‌کند (۲۰۲۶-۱۲-۰۹)

probe: `cubi-park/pg-e2e-2026-12-09/prod_mount_probe.py` (فقط GET + یک POST برای session؛
بدون ساخت پروژه، بدون نوشتن، بدون تغییر تنظیم). deploy alias:
`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app` روی `main = 057d443cb`.

| path | status | code |
|---|---|---|
| `/p6/schedule/snapshots/latest` (GET) | 405 | `P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED` |
| `/p6/baselines` | 403 | `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` |
| `/definitely-not-a-namespace` (control) | 404 | `ROUTE_NOT_FOUND` |
| `/p6/leveling-log` | 404 | `ROUTE_NOT_FOUND` |
| `/p6/tracking-layouts` | 404 | `ROUTE_NOT_FOUND` |
| `/p6/global-changes` | 404 | `ROUTE_NOT_FOUND` |

نتیجه: سطح «کدام input پشت این count است» روی production وجود ندارد (خط اول جدول) — همان
چیزی که SCH-006 اضافه می‌کند. سه register هم روی deployment سوار نیستند (خط‌های آخر) — همان
حدودی که در `sch-005-leveling-log-register.md:182-186` به‌عنوان تصمیم ثبت شده بود و حالا عدد
deployed دارد.

### ۴.۱ موجودی کامل mount روی deployment (همان روش، فقط GET)

probe: `cubi-park/pg-e2e-2026-12-09/prod_inventory_probe.py`، main `057d443cb`، با
`PROBE_PROJECT` که پروژهٔ واقعی نیست و بدون هیچ نوشتن:

| path (project-scoped) | status | code | تفسیر |
|---|---|---|---|
| `/p6/global-changes` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/global-change-definitions` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/leveling-log` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/tracking-layouts` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/apply-actuals` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/comparisons` | 404 | `ROUTE_NOT_FOUND` | family سوار نیست |
| `/p6/interchange` | 404 | `ROUTE_NOT_FOUND` | **نامشخص** — این family فقط `POST …/p6/interchange/<…>/import|export` را دارد (`http/project_lifecycle_routes.py:1614,1642`)، پس یک GET هرگز mount را ثابت نمی‌کند؛ برای UTIL-002 جدا سنجیده می‌شود |
| `/p6/baselines` | 403 | `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` | mounted (کنترل مثبت) |
| `/definitely-not-a-namespace` | 404 | `ROUTE_NOT_FOUND` | کنترل منفی |

`GET /app`، `GET /app/` و `GET /` هر سه `200 text/html` برمی‌گردانند (اپ shell)، و
`GET /api/projects` با همان account `{"projects": []}` — یعنی بلاکر production از نوع
دسترسی/داده است نه routing.

مکانیزم مشترک، یک‌جا: `http/production_composition.py` برای این شش family قبل از ساخت
service می‌پرسد connection از نوع `sqlite3.Connection` هست یا نه
(`:185-187`, `:224-226`, `:257-259`, `:287-289`؛ و `:348-349`, `:411-412`)؛ deployment
Postgres-backed این شرط را ندارد، پس `extra_routes` آن‌ها را بی‌صدا حذف می‌کند
(`:903-914`). بنابراین:

- ردیف‌های صف ۲ (UTIL-001) و ۳ (TRK-002) و کار Postgres register (#15) یک ریشه دارند و با
  apply-actuals/comparisons هم یک خانواده‌اند؛ هر کدام در نوبت خود PR مستقل می‌گیرند.
- ادعای «۰ عدد ۴۰۴ مستند در production» باید تصحیح شود: آن ممیزی مسیرهای فراخوانی‌شده توسط
  UI مستقر را سنجیده بود، نه این namespaceها. تصحیح در رجیستر با همین جدول ثبت می‌شود.

## ۵. بلاکرهای ثبت‌شده (بدون نوشتن روی production)

| بلاکر | شاهد read-only | وضعیت |
|---|---|---|
| پروژه‌ای در tenant تولیدی نیست ⇒ deployed-app E2E ممکن نیست | `GET /api/projects` → `{"projects": []}` با account `test-e2e-20261209b`؛ ساخت پروژه در production ممنوع | باز، منتظر تصمیم مالک |
| میزبان budget را ندارد ⇒ دور نهایی PostgreSQL/SQLite صف شده | `queue-check` در `sch006_pg_rerun.log` (free ۰.۶–۱.۷GB، pytest ۲–۴ هم‌زمان) | صف فعال؛ CI همان فایل را روی runner اجرا می‌کند |
| محاسبهٔ همگام بزرگ‌تر از budget خودش | `FATAL: terminating connection due to idle-in-transaction timeout` + `503 SERVICE_UNAVAILABLE` | ثبت به‌عنوان finding؛ تغییر تنظیم محیط ممنوع |

## ۶. ادامه‌دادن

کلمهٔ «ادامه» از هر نقطه یعنی: همان واحد را تا نقطهٔ نتیجه (merge/SHA/شاهد/بلاکر) ببند و
بی‌درنگ شمارهٔ بعدی صف را شروع کن. هیچ کارت تأییدی برای تصمیم فنی باز نمی‌شود؛ تنها
escalation مجاز، نوشتن روی production / حذف یا تغییر داده / تغییر تنظیم محیط غیر Engineering
است که آن هم با شاهد read-only به‌عنوان بلاکر ثبت می‌شود و کار عبور می‌کند.

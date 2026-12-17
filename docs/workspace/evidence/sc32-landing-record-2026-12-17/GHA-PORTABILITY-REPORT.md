# گزارش مأموریت: انتقال تست‌های صف ۲۴۸۰ به GitHub Actions

تاریخ اندازه‌گیری: ۲۰۲۶-۱۲-۱۷، بازهٔ ۱۰:۲۵ تا ۱۳:۵۴ به وقت UTC.
مخزن بررسی‌شده: `consttruction-pm/consttruction-pm-platform` (فقط خواندنی).
هیچ Stage، Commit، Merge، PR Comment یا تغییری در بدنهٔ PR انجام نشد. هیچ پردازش محلی یا خواهری متوقف نشد. هیچ شرط فرودی، و هیچ یک از اعداد `FLOOR_GB` / `STREAK` / `CEILING_S` تغییر نکرد.

## ۱) شناسه‌ها: مبنای درخواستی در برابر HEAD واقعی شاخه

| مورد | مقدار | از کجا خوانده شد |
|---|---|---|
| HEAD زندهٔ شاخهٔ #2480 | `4b20a2f0ad8809470ba8898894a0880a28a7963a` | `gh api .../git/ref/heads/line2/sc32-manual-deletion-record-list-2026-12-15` و `gh pr view 2480 --json headRefOid`؛ با HEAD کاری worktree یکی است |
| TIP زندهٔ `main` | `92ad02a0358bb370a9e17a60aabdbd151691c526` | `gh api .../git/ref/heads/main` |
| مبنای درخواستی مأموریت | `1f05c0cb2f764e8c537917f266e2ea4cb40009eb` | `git log -1` روی همان شیء در clone |
| توضیح آن کامیت | `docs(tools005): cite the whole witness series and fix the census instrument`، نویسنده `hasanforoughi`، ۲۰۲۶-۱۲-۱۷ ساعت ۱۳:۲۷:۳۵ به وقت +۰۳:۳۰ | همان `git log -1` |
| نسبت دو sha | `1f05c0cb2` جدِ انباشتی HEAD شاخهٔ #2480 **نیست**؛ `merge-base` دو شاخه `10936dc0b` است و `git diff --name-only` میان آن‌ها ۱۷۱ مسیر می‌دهد | `git merge-base --is-ancestor`، `git merge-base`، `git diff --name-only` |
| شاخه‌هایی که `1f05c0cb2` را دارند | فقط `docs/tools005-landing-record-v2` و `origin/docs/tools005-landing-record-v2` | `git for-each-ref --contains` |

پس عدد `1f05c0cb2` که مأموریت به‌عنوان مبنای ترجیحی نامید، نوک یک شاخهٔ مستندات است، نه HEAD واقعی #2480. هر دو ثبت شدند و رابطه‌شان اندازه گرفته شد؛ چیزی که در ادامه تست می‌شود همین HEAD واقعی (`4b20a2f0a`) و ابزارهای کنار آن است.

صفِ فعال روی همین head ساعت ۰۸:۵۰:۱۲Z شروع شد و تا ۱۱:۱۷:۴۸Z با ۱۴۷ خط WAIT در صف ماند: کمینهٔ خواندن ۰٫۴۴ گیگ و بیشینهٔ آن ۲٫۸۴ گیگ. سه خواندن از کف رد شدند ولی فقط دو تای آن‌ها پیاپی بود (`WAIT free=3.01GB … streak=0`، سپس `WAIT free=3.25GB … streak=1`) و آزادسازی همان‌جا که `STREAK = 2` دو خواندنِ پیاپی می‌خواهد انجامید، نه در اولین ردِ تنها: خط `2026-12-17T11:18:55Z WINDOW_OPEN free=3.25GB` و بی‌درنگ `head-at-fire 4b20a2f0ad88…` با `dirty=no`. هیچ خط STALE نوشته نشد. پنج دقیقه بعد هر هفت نشانک نوشته شد: `legA_exit=0` تا `legG_exit=0`، با `rollup F: tests 81 fail 0` و `rollup G: tests 2443,16,3 fail 0,0,0`، و دو خط آخر لاگ `VERDICT: CARRIED GATES PASS` و `EXIT rc=0` است (پا G ساعت ۱۱:۳۴:۱۷Z بسته شد). یعنی هفت نشانک با verdictِ خودِ زنجیره، نه با verdictِ درونیِ یک پا.

یک یافتهٔ ابزارِ مرتبط، چون مستقیماً به همان قاعدهٔ «هفت نشانک» برمی‌گردد: نگهبان `watch-carried-lane.py` با دیدنِ خط `VERDICT: FINAL GATES PASS` خارج شد و گفت DONE، در حالی که آن خط، verdictِ درونیِ *خودِ پا A* بود نه verdictِ زنجیره. جای تعجب ندارد: همین تله را قبلاً در `arm-sc33.ps1` و `run-gates-sc33.py` دیده و اصلاح کرده بودم (آزادسازی باید هم verdictِ زنجیره یعنی `CARRIED GATES` و هم هر هفت نشانک `legX_exit=` را بخواهد)، اما نگهبانِ صفِ ۲۴۸۰ آن قاعده را نگرفته بود. جایش یک منتظرِ موقت گذاشتم که دقیقاً همان شرط را می‌خواهد: حداقل ۷ نشانک و یک خط از `VERDICT: CARRIED GATES` / `EXIT rc=`.

رابطهٔ main با این head در لحظهٔ باز شدن پنجره، از دو خط اولِ همان لاگ: `origin/main 10936dc0b inside this head: yes (main commits this head lacks: 0)` و `main above this head: 0 path(s) since the merge base, of which non-docs 0 []`؛ آمار ۷۰ مسیرِ فقط-مستندات که در ژورنالِ دورِ قبل نوشته بودم مربوط به headِ پیش از carryِ `4b20a2f0a` بود و حالا همان carry آن فاصله را صفر کرده است. پس نه STALE وجود دارد و نه نیاز به carry تازه؛ صف روی همین head معتبر است.

## ۲) بخش اول — امکان‌سنجی

### ۲-۱) سه وابستگی ویندوزی، هر کدام با خطِ خودش

ابزارِ `spike/platform_probe.py` همین‌ها را به‌جای حدس، روی میزبان خواند:

1. سطر ۲۰ فایل `run-gates-2480-carried4.py` فرمان `import ctypes.wintypes` را در سطح ماژول دارد. فایل `wintypes.py` در خط ۲۱ خود مقدار `_type_ = "v"` می‌سازد و خودِ `ctypes/__init__.py` تنها داخل شاخه‌ای قرار می‌دهد که با گارد `_os.name == "nt"` محافظت می‌شود. نتیجه: روی یک سیستم عامل غیر ویندوزی، صف حتی *import* نمی‌شود؛ یعنی خطای پایداری که در آن همهٔ هفت پا هنوز شروع نشده‌اند.
2. سطر ۵۶ در تابع `free_gb()` از `ctypes.windll.kernel32.GlobalMemoryStatusEx` می‌پرسد «چقدر رم آزاد است». این همان چیزی است که کف ۲٫۶۶ گیگ رویش حساب می‌شود.
3. سطر ۱۹۴ در تابع `other_lane()` از `powershell` و `Get-CimInstance Win32_Process` فهرست پردازش‌ها را می‌گیرد، و `main()` در سطر ۲۳۴ این را **قبل از هر بررسی git** صدا می‌زند. روی لینوکس این فراخوان `FileNotFoundError` می‌دهد، چون هیچ try/except ندارد.

لاولچر هم جدا از این سه است: سطر ۷۴ فایل `launch-carried.ps1` پردازش صف را با `Win32_Process Create` (همان `CreateProcess` بدون شل) detached می‌کند تا وقتی تسکِ والد توقف می‌کند، صف نکشته شود؛ این ساختار ویندوزی است.

### ۲-۲) منطقِ صف از نظر سیستم‌عامل خنثی است

شکاف میان «پنجرهٔ رم» و «منطقِ تصمیم» را با یک آزمون واقعی سنجیدم، نه با استدلال. فایل `spike/logic_only_test.py` از روی runner یک کپی می‌سازد که فقط دو فراخوانِ ویندوزی‌اش جایگزین شده (سطر import و سطر `windll`)، و همان fixture واقعیِ git را رویش اجرا می‌کند: مخزن bare، مخزن seed و یک clone روی شاخهٔ gate. نتیجه روی این میزبان: `checked 18 states, problems 0` و `VERDICT: QUEUE LOGIC IS OS NEUTRAL`.

آن ۱۸ حالت این‌هاین: refresh یک remote بی‌تغییر را ساکت رد می‌کند؛ یک کامیت زیر `src/` باعث می‌شود `wait_window()` با `STALE` بمیرد و هیچ پنجره‌ای باز نشود؛ شمار مسیر در همان خط STALE نوشته می‌شود؛ fetch با refspec صریحِ tracking واقعاً `refs/remotes/origin/main` را جابه‌جا می‌کند؛ یک کامیت فقط-مستندات صف را نمی‌کشد و حلقه تا ۱۳ خواندن ادامه می‌دهد؛ و remote دست‌نیافتافتنی با `MAIN-REFRESH-SKIP` و حرف‌های خودِ transport یک skip است نه یک verdict.

یک تصحیح مهم که همین fixture از آب درآورد: پیش‌تر در runbook نوشته بودم که فرمِ شاخه‌ای `git fetch origin main` ممکن است فقط `FETCH_HEAD` را تکان بدهد. روی این کلاینت (`git version 2.55.0.windows.5`) هر دو فرم `origin/main` را جابه‌جا کردند. فرمِ refspec را نگه داشته‌ام چون نتیجه‌اش به نسخهٔ git و تنظیمات remote وابسته نیست، اما دیگر آن جمله را به‌عنوان یک خطرِ تأییدشده نقل نمی‌کنم؛ در لاگ به‌عنوان مشاهده ثبت شده (`A conclusion | branch form moved the tracking ref: True | explicit refspec moved it: True`).

### ۲-۳) هفت پا در برابر چیزی که CIِ همین مخزن امروز اجرا می‌کند

هشت workflow در `origin/main` هست و هیچ‌کدام واژهٔ `windows` را ندارد (جست‌وجوی متن همهٔ فایل‌ها: صفر تطابق). نگاشت پاها:

| پا | فرمان در runner | معادلِ موجود در CI | وضعیت انتقال |
|---|---|---|---|
| A | `sc32-final-gates.py <ROOT>` (gates ایستا روی متون/شاهدان؛ ROOT از argv) | ندارد | ابزار خنثی است (فقط `re`، `subprocess`، `pathlib`) |
| B | `pytest -q` روی glob فایل‌های `tests/test_scenario_*.py` | دارد: `ci.yml` کل `python -m pytest -q` را با سرویس postgres روی ۳.۱۱/۳.۱۲/۳.۱۳ اجرا می‌کند | زیرمجموعهٔ CI |
| C | `pytest -q tests/test_help_quote_pairing.py` | دارد (همان suite) | زیرمجموعهٔ CI |
| D | `pytest -q` روی دو تست `test_scenario_manual_deletion_*` | دارد (همان suite) | زیرمجموعهٔ CI |
| E | `npm run typecheck` در `apps/web` | دارد: `client-typecheck.yml` و `web.yml` | تکراری |
| F | `npx tsx --test` روی چهار فایل `src/scenario-*.test.ts` | `client-typecheck.yml` با `npm test`؛ چهار فایل به‌طور اسمی انتخاب نمی‌شوند | تقریباً پوشش‌داده‌شده، نه دقیقاً |
| G | `npm test` در `apps/web` | دارد: `web.yml` همین را با node 22 اجرا می‌کند | تکراری |

نکته‌ای که باید صادقانه گفته شود: `web.yml` دو گامِ E2E مرورگری (`npm run test:e2e:preview` و `npm run test:e2e:forms`) را با python 3.12 اجرا می‌کند، اما شاهدِ صفحه‌ای که paژهای SC-33 به آن نیاز دارند در CI تولید نمی‌شود؛ پس «CI همه‌چیز را پوشش می‌دهد» نتیجه‌گیری نمی‌کنم، فقط همان چهار ردیف بالا را پوشش‌داده‌شده می‌دانم.

### ۲-۴) نتیجهٔ امکان‌سنجی

کف ۲٫۶۶ گیگ یک شرطِ محیطیِ مربوط به یک میزبان ۷٫۹ گیگابایتیِ دو‌هسته‌ای است که با اپ‌های دسکتاپ و یک lane خواهری شریک است؛ این عدد بخشی از معنای هیچ تستی نیست. روی یک runner تک‌مستأجر، همان قاعده در دومین خواندن برآورده می‌شود و صف چیزی را تضمین نمی‌کند — یعنی انتقال پاها به Actions *به‌جای* صف، از نظر فنی شدنی و ساده‌تر است. اما دو چیز منتقل نمی‌شود: خودِ `free_gb()` (و با آن، همان چیزی که صف برای آن ساخته شده) و سازوکار detached launch لاولچر. و یک چیز باید تصمیمِ شما باشد، نه نتیجهٔ من: امروز شاهدِ فرود، لاگ‌های محلیِ گِیر‌کردهٔ به sha (همان هفت نشانک در `gates-2480-carried18.log`) است؛ اگر پاها روی Actions اجرا شوند، دروازه باید نوع جدیدی از شاهد را استناد کند (run id + artifact) و این تغییر در شروط فرود است، نه در کد.

## ۳) بخش دوم — اجرای GitHub Actions: چه ساخته شد و کجا متوقف شد

ساخته‌شده: ریپوی خصوصی `farmj22002-droid/gate-portability-spike` (هیچ ابزاری در این ریپو به مخزن پلتفرم وصل نیست؛ هیچ checkout از source پلتفرم ندارد، پس هیچ سبزی که اینجا به دست بیاید نتیجهٔ تست پلتفرم نیست). کپی‌های `lane/` فقط یک نوع تغییر دارند: مسیر مطلق lane یا مفسر به `os.environ.get("CARRIED_LANE"/"CARRIED_PY", <همان literal قبلی>)` تبدیل شده؛ با محیط خالی، دقیقاً همان رشته را می‌دهند. کنترلِ این ادعا `spike/parity_control.py` است و خروجی‌اش: دو خروجی، هر دو `bytes equal: True` — یعنی ترانسکریتِ بازمهاجمانی با ترانسکریتِ میزبان بایت‌به‌بایت یکی است.

workflow پیشنهادی برای اجرای همین مجموعه روی دو سیستم‌عامل (`ubuntu-latest` و `windows-latest`) در فایل `.github/workflows/gate-portability.yml` نوشته شده و با PyYAML پارس شده: دو job، هر کدام ۷ گام. طبقه‌بندیِ اجرا در `spike/run_queue_suite.py` چهار کلمه است: `PASS` (ابزار با کد ۰ و خط verdict خودش)، `OS_BOUND` (مرگ در همان importِ ویندوزی؛ این یافته است، سبز نه)، `RED` (هر چیز دیگر، با چاپ انتهای خروجی) و `MISSING`. ردهٔ `OS_BOUND` از روی متن traceback تشخیص داده می‌شود نه از روی نام پلتفرم، پس اگر همان import روی ویندوز به دلیلِ تازه‌ای بمیرد، `RED` خوانده می‌شود. هیچ تستی با skip یا mock سبز اعلام نشده؛ آنچه اجرا نمی‌شود با واژهٔ `NOT-RUN` یا `LOCAL_ONLY` ثبت می‌شود.

متوقف‌شده: push فایل workflow رد شد. پیام خود GitHub:

```
! [remote rejected] main -> main (refusing to allow an OAuth App to create
  or update workflow `.github/workflows/gate-portability.yml` without `workflow` scope)
```

وضعیت دسترسی که اندازه گرفتم: توکن `gh` این حساب فقط `gist, read:org, repo` دارد (`X-OAuth-Scopes` در پاسخ `gh api -i user`)؛ روی این ماشین هیچ کلید SSH ثبت‌شده نیست (`~/.ssh` وجود ندارد و `ssh -T git@github.com` می‌گوید `Permission denied (publickey)`)؛ و نه Docker هست نه WSL، پس یک ستون لینوکس را نمی‌توان جایگزین کرد. flow را با `gh auth refresh --hostname github.com --scopes workflow` شروع کردم؛ کد `15A9-A734` برای `https://github.com/login/device` صادر شد ولی چون وارد نشد پس از ۱۵ دقیقه با `expired_token` بازنشست. تنها چیزی که در ریپو بالا نرفته همین یک فایل است: شاخهٔ `instruments-only` دو بار push شد (`df454c7`، سپس `dde9aab` که ترانسکریت‌های نهایی و `.gitignore` را آورد) و همهٔ ابزارها، فایل‌های lane، و کنترل‌های محلی داخلش هستند. شاخهٔ `main` در همین ریپوی محلی روی `560046c` است و فقط فایل workflow را اضافه دارد؛ یعنی تفاوت دو شاخه دقیقاً یک مسیر است (`diff` فهرست two trees فقط `< .github/workflows/gate-portability.yml` را چاپ می‌کند، ۲۱ فایل تحتِ ردیاب، کاری بجز همان یک فایل باقی نمانده است). پس به‌محض گرفتنِ scope، قدم بعدی یک push است نه یک کار دوباره.

بنابراین: جدول بخش بعدی دو ستون دارد که پر شده‌اند (میزبان محلی) و دو ستون که **هنوز هیچ عددی از GitHub Actions ندارم**. تا وقتی آن فایل push نشود، هیچ رقمی از runner را نقل نمی‌کنم.

## ۴) بخش سوم — گزارش per-test

ستون «میزبان» همه‌جا همین ماشین است: `win32`، Python 3.13.9، `git version 2.55.0.windows.5`، ۴ پردازندهٔ منطقی، ۷٫۹۱ گیگ رم کل. SHA اجرا: `baade430508f2df38cc849b93b75015fcbb94a02` (کامیت ابزارها) و به‌روزرسانی `4d737eb`؛ آنچه روی GitHub است `df454c7` (بدون workflow). همهٔ فرمان‌ها با `-X utf8 -u` اجرا شده‌اند.

| تست | فرمان | Passed / Failed / Skipped | خروج واقعی (خط پایانی) | وضعیت |
|---|---|---|---|---|
| compile gate روی کپی‌ها | `python spike/compile_gate.py` | ۱۲ فایل OK / ۱۲ قرمز / ۰ رد شده | `VERDICT: COMPILE GATE PASS` | PASS (محلی) |
| prove-refresh: تمام Failure Pathها | `python lane/prove-refresh-main-carried4.py` | ۲۶ / ۰ / ۰ | `VERDICT: REFRESH PROVEN` — شامل `rc=128`, `timeout: skipped, queue survives`, `OSError: skipped, queue survives`, `unreadable ref: skipped rather than reported as unchanged` | PASS (محلی) / **BLOCKED روی Actions** |
| کنترلِ جهش (mutant) | `python lane/mutant-refresh-carried4.py` | ۳ جهش کاشته‌شده / ۳ محکوم / ۰ خطا؛ `restored byte-identically: runner True | driver True` | `VERDICT: MUTANTS CONVICTED` | PASS (محلی) / **BLOCKED** |
| تست RefSpec و تغییر واقعی `origin/main` | `python spike/real_origin_test.py` | ۱۸ / ۰ / ۰ | `VERDICT: REAL-GIT REFRESH PROVEN` + خط مشاهدهٔ A | PASS (محلی) / **BLOCKED** |
| همان ۱۸ حالت روی scaffold | `python spike/logic_only_test.py` | ۱۸ / ۰ / ۰ | `VERDICT: QUEUE LOGIC IS OS NEUTRAL` | PASS (محلی) / **BLOCKED** (انتظار: روی ubuntu همین باید سبز شود چون اصلاً فایل اصلی را import نمی‌کند) |
| launcher guards | `python spike/launcher_guards.py` | ۱۹ / ۰ / ۰ (۱۶ ایستا + ۳ زنده) | `VERDICT: LAUNCHER GUARDS PROVEN HERE`؛ سه ردیف زنده: `ABORT no runner at ...`, `ABORT ... already exists`, و «هیچ batch/stdout نوشته نشد» | PASS (محلی)؛ روی ubuntu فقط ایستا، زنده‌ها `NOT-RUN` |
| parity با ترانسکریت میزبان | `python spike/parity_control.py` | ۲ جفت / ۰ / ۰ | `VERDICT: PORTED DRIVERS REPRODUCE THE LANE TRANSCRIPTS`، `bytes equal: True` برای هر دو | PASS (محلی) |
| مجموعهٔ کامل | `python spike/run_queue_suite.py` | ۶ ابزار PASS / ۰ OS_BOUND / ۰ RED | `VERDICT: SUITE GREEN ON THIS HOST` | PASS (محلی) |
| platform probe | `python spike/platform_probe.py` | گزارش، نه شمارش: `runner module imports yes`, `free_gb() 2.14 GB, 72%`, `other_lane() yes: 1 rival(s)` | `VERDICT: RUNNER IMPORTS HERE` (این probe عمداً کد ۰ می‌دهد؛ یافته در خط verdict است) | LOCAL (ویندوز) |
| پا A تا G | همان فرمان‌های جدول ۲-۳ | **صفر اجرا** | هیچ | BLOCKED — در sandbox هیچ source پلتفرمی نیست؛ این پاها فقط در مخزن واقعی و با یک workflow آنجا سنجیده می‌شوند |
| پنجرهٔ رم روی runner | — | **صفر اجرا** | هیچ | BLOCKED |

تفکیکِ عمدی، چون مأموریت هشدار داد این دو را با هم اشتباه نگیرم: «رم محلی» یک واقعیتِ محیطی است (امروز روی این ماشین بین ۰٫۴۴ و ۲٫۸۴ گیگ خوانده شد و صف به زیر کف بود) و هیچ ربطی به نتیجهٔ تست‌های GitHub ندارد؛ و بالعکس، سبز شدن پاها روی Actions هیچ‌وقت معنی «پنجره باز شد» نمی‌دهد، چون روی runner تک‌مستأجر اصلاً پنجره‌ای معنا ندارد.

## ۵) چهار پرسش پایانی

متنِ واژه‌به‌واژهٔ پرسش‌های پایانی مأموریت در فشرده‌سازیِ گفت‌وگو از بین رفت؛ آنچه در continuation-evidence مانده خلاصه‌اش است. پس پرسش‌ها را با کلمات خودم بازسازی می‌کنم و جواب می‌دهم؛ اگر چهار پرسشِ اصلی چیز دیگری بود، بفرمایید تا همان‌ها را جواب بدهم.

1) **آیا اجرای تست‌های صف ۲۴۸۰ روی GitHub Actions شدنی است؟** پاها بله — و بیشترشان امروز هم در CI اجرا می‌شوند (جدول ۲-۳). خودِ صفِ RAM: فایل shipped روی لینوکس import نمی‌شود و روی ویندوزِ host شده هم صف‌زدنش بی‌معناست، چون رقیبی که کف برای مهار آن ساخته شده وجود ندارد. منطقِ staleness/refresh خنثی است (۱۸ حالت روی scaffold سبز).
2) **کدام‌ها فقط محلی می‌مانند و چرا؟** `free_gb()` (وابسته به kernel32)، سرشماری lane خواهری (وابسته به PowerShell/CIM)، و detached launch (`Win32_Process Create`). این سه شرطِ اصلی‌شان همان ویندوزِ مشترک است؛ mock کردنشان یعنی سبز کردن با نقض شرط، که مأموریت ممنوع کرده.
3) **هزینه و ریسک مهاجرت چیست؟** فنی: یک commit برای shim کردن مسیرها (همان کاری که spike کرد) و یک workflow؛ ملاحظه: در مستندات GitHub مالتی‌پلایر زمان برای runner ویندوزی روی پلن رایگان بیشتر از لینوکس است (این را اندازه نگرفته‌ام، فقط نقل می‌کنم). اصلی‌ترین ریسک، فنی نیست: شروط فرود امروز به لاگ محلیِ head-bound استناد می‌کنند و عوض کردن منبعِ شاهد، تغییر در داور است.
4) **قدم بعدی چیست؟** یک اقدامِ دسترسی از طرف شما (پایین‌تر)، بعد push همان یک فایل، اجرای workflow، و جایگزین‌کردن ستون‌های BLOCKED با اعداد واقعی run.

## ۶) پیشنهاد Workflow نهایی (بدون اجرا، در انتظار دستور)

دو فایل، هر دو آماده و پارس‌شده:

- `gate-portability-spike/.github/workflows/gate-portability.yml` — همان چیزی که باید در ریپوی sandbox push شود: دو job (`ubuntu-latest`, `windows-latest`)، گام‌ها: host facts، platform probe، compile gate، suite. فقط `contents: read`.
- `gate-portability-spike/PROPOSAL-gate-queue-portability.yml` — پیشنهاد برای مخزن پلتفرم: job اول پاها را روی `ubuntu-latest` با سرویس postgres و node 22 و python 3.13 اجرا می‌کند (A–G، با همان نام فایل‌هایی که queue می‌شمارد و با چاپ تعداد فایل‌های glob تا انتخاب واقعی ثابت شود)؛ job دوم منطقِ صف را روی هر دو سیستم‌عامل می‌سنجد. در پیش‌نیازهایش صریح نوشته‌ام که این workflow ابزارها را نمی‌سازد: باید نسخهٔ shim شده در پوشهٔ evidence کامیت شود. هیچ گامی برای merge یا نظر گذاشتن ندارد.

## ۷) شکافهای باقی‌مانده (آنچه تأیید نشده است)

هیچ عددی از GitHub Actions ندارم؛ علت و راه‌حل در بالا. همچنین: پلن حسابتان و دقایق مصرف‌شده را نخوانده‌ام (نیاز به صفحهٔ billing دارد)؛ پوشش دقیق F در CI را با اجرای واقعی مقایسه نکرده‌ام، فقط از روی متن workflow خوانده‌ام؛ و ستون لینوکسِ `launcher_guards` عمداً `NOT-RUN` مانده چون گاردهای زنده‌اش به PowerShell/CIM وابسته‌اند.

یک موردِ بهداشتِ مخزن که باید گفته شود چون اگر در ریپو می‌ماند می‌توانست شاهدِ جعلی تولید کند: در کامیت اول، پوشهٔ `lane/__pycache__` هم بالا رفت، و داخلش بایت‌کدِ نسخهٔ MUTANTِ runner هم بود؛ یعنی روی یک runner که فایل منبع را import می‌کند، Python می‌توانست از روی آن `.pyc` بخواند نه از runner اصلی. از index هر دو شاخه بیرون آوردم، `.gitignore` با `__pycache__/` و `*.pyc` اضافه شد، و درخت دو شاخه با `diff` فهرست فایل‌ها مقایسه شد تا مطمئن شوم فقط همان یک فایل workflow فرق دارد (۰ فایل کامپایل‌شده در لیست ۲۱ فایل تحت ردیاب).

---

فایل‌های این گزارش: [README.md](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-sandbox/gate-portability-spike/README.md>)، [gate-portability.yml](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-sandbox/gate-portability-spike/.github/workflows/gate-portability.yml>)، [PROPOSAL-gate-queue-portability.yml](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-sandbox/gate-portability-spike/PROPOSAL-gate-queue-portability.yml>)، [کنترل محلی مجموعه](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-gate-spike/spike/local-suite-control.txt>)، [کنترل محلی تست واقعی](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-gate-spike/spike/real-origin-local-control.txt>)، [ترانسکریت‌های میزبان](</C:/Users/SAAM FF/AppData/Local/cubi-gates/gha-gate-spike/spike/local-transcripts>)، [لاگ صف زنده](</C:/Users/SAAM FF/AppData/Local/cubi-gates/merge-seq/gates-2480-carried18.log>).

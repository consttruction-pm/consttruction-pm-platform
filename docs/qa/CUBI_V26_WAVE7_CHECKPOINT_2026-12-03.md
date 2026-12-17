# Checkpoint موج ۷ — Remove activity codes

شاخه: `audit/v26-keyboard-parity-2026-12-01`
آخرین commit شاخه: `526f34d1decfb433981c2e6c9431b7620b3aa9c2` — 2026-12-03 14:30:21 +0330 —
«docs(v26): index the full reference set so page citations stay durable»
(نویسنده: jalalforoughi)

این سند فقط وضعیت موج ۷ را ثبت می‌کند و جای `CUBI_V26_EXECUTION_CHECKPOINT.md`
(که بر مبنای `main @66e106a` است و به موج‌های v26 نمی‌رسد) را نمی‌گیرد.

## به‌روزرسانی ۲۰۲۶-۱۲-۰۳ (ادامهٔ ممیزی روی `main @ 9a1e2f6`)

- **کار این شاخه روی main land شده است** (‎#2219 تا #2231، از جمله #2220 دفترها، #2221
  شواهد، #2222 کد موج‌ها). PR #2215 دیگر لازم نیست و نباید به‌صورت as-is merge شود:
  شاخه ۲۶ commit از main عقب است و diff آن شامل نسخه‌های قدیمی ۳۳ فایل و ۸۷۴ فایل
  باینری/PDF است. شاخه و main هر دو حفظ می‌شوند؛ کار جدید روی main پایه می‌گیرد.
- **GAP ۱ (فقدان log موج ۷) بسته شد** با اجرای مجدد همان spec روی `main @ 9a1e2f6`:
  `logs/mainv7-table-layout-line-numbers-prefs-v26.log`، ۹/۹ صحنه، exit 0، ۱۴ اسکرین‌شات،
  شاهد در `docs/workspace/evidence/table-layout-line-numbers-prefs-v26-audit-2026-12-03-qoder-mainv7/`
  (صحنهٔ ۰۸ شامل assign و remove: `ACTIVITY_STATUS::IP`، `08-code-removed-en-1440.png`).
- **آمار bookmark دوباره اندازه‌گیری شد** از outlineهای commit‌شده و با رجیستری یکی است:
  988/988، 558/558، 99/99، 49/49، 15/15؛ تعداد صفحه‌ها هم 815/266/47/77/16. اختلافی باقی نیست.
- **دفتر parity اصلاح شد**: دو سطر Activity Codes که کهنه بودند (GAP) به MATCH (Assign) و
  PARTIAL (Dictionaries) تغییر کردند؛ `build-toolbar-parity.mjs --check` سبز است و
  ماتریس پوشش بازتولید شد (AUDITED_ROW ۵۹، NOT_AUDITED ۱۵۱ بدون تغییر).
- **GAP ۳ (Administration Guide G57530-01)** در سند مستقل مستند شد:
  [`CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md`](CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md)
  با فهرست بستهٔ قابلیت‌های وابسته و روش بستن. فایل در `D:/کنترل پروژه` هم نیست (فقط پنج PDF).

## مرحلهٔ کامل‌شده

- **موج ۷ (Remove activity codes، Help p.145)** — کد در `1ab87fa95ce435dfc0292c248882ece5a228c1db`
  («feat(v26): implement Remove activity codes on canonical path (Help p.145)»)
  و شاهد/دفتر آن در `b60ac4e60122735bf4b165cc03afe2b162078d73`
  («docs(v26): record wave-7 Remove activity codes evidence and refresh ledgers»).
- **پس از آن** — `526f34d1decfb433981c2e6c9431b7620b3aa9c2`
  («docs(v26): index the full reference set so page citations stay durable»):
  پنج سند مرجع v26 + index در `docs/reference/help/` ثبت شد.
- هر سه commit با `git merge-base --is-ancestor` تأیید شدند که ancestor همین شاخه‌اند.

## مرحلهٔ در جریان

- هیچ تغییر کدی در جریان نیست.
- **پذیرش روی Preview رسمی BLOCKED است** تا این شاخه merge/deploy نشود
  (بند ۷ سند `docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md`).
- بازتولید شاهد موج ۷ در همین شاخه ممکن نیست، چون فایل log آن commit نشده است
  (پایین را ببینید).

## فایل‌های تغییرکرده

`1ab87fa` — ۱۳ فایل، +۴۸۴/−۷:

- `apps/web/e2e/table-layout-line-numbers-prefs-v26.mjs`
- `apps/web/src/workspace-activity-details.ts`
- `apps/web/src/workspace-codes.test.ts`
- `apps/web/src/workspace-codes.ts`
- `docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md`
- `docs/qa/tools/v26-help-parity-audit/logs/spec-reruns.tsv`
- `src/construction_pm/http/project_lifecycle_routes.py`
- `src/construction_pm/p6_code_api.py`
- `src/construction_pm/p6_code_assignment_repository.py`
- `tests/test_p6_code_api.py`
- `tests/test_p6_code_assignment_postgres.py`
- `tests/test_p6_code_assignment_repository.py`
- `tests/test_project_lifecycle_http_routes.py`

`b60ac4e` — ۱ فایل، +۱: `docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md`
(سطر جدول SHA: «۲۶ + ۲۸ (Remove activity codes) = `1ab87fa` (موج ۷)»).

`526f34d` — ۱۶ فایل، +۲۵٬۵۲۷/−۳۷: `docs/reference/help/README.md`، چهار سند
(`licensing-v26`، `reporting-guide-v26`، `user-guide-v26`، `visualizer-help-v26`)
با pdf/pages.txt/outline.json، `docs/workspace/reference/v26-source-register.md`،
`tools/help_pdf_lookup.py`، `tools/index_v26_references.py`.

## تست‌های اجراشده و نتایج

اعداد زیر همان چیزی است که سند موج ۳–۷ ثبت کرده؛ این checkpoint آن‌ها را بازاجرا
نکرده و به‌عنوان «نقل از سند» می‌آورد:

| تست | نتیجهٔ ثبت‌شده | منبع |
|---|---|---|
| `npx tsx --test src/*.test.ts` پس از موج ۷ | ۱۴۶۱/۱۴۶۱ pass، ۰ fail | §۵ سند prefs |
| `npx tsc -p tsconfig.test.json --noEmit` | بدون خطا | §۵ سند prefs |
| `pytest` سه فایل HTTP/API/assignment + postgres | ۱۲۷ passed | §۵ سند prefs |
| E2E `table-layout-line-numbers-prefs-v26` (v6prefs4) | ۹/۹ scenario، exit 0 | `logs/spec-reruns.tsv` |
| E2E همان spec با برچسب `v7remove` | ۹/۹ scenario، exit 0 (ثبت در TSV) | `logs/spec-reruns.tsv` سطر 2026-12-03T10:53:12+03:30 |

**محدودیت صریح:** فایل `docs/qa/tools/v26-help-parity-audit/logs/v7remove-table-layout-line-numbers-prefs-v26.log`
و پوشهٔ `docs/workspace/evidence/table-layout-line-numbers-prefs-v26-audit-2026-12-02-qoder-v7remove/`
که سند prefs و `spec-reruns.tsv` به آن‌ها استناد می‌کنند **در درخت این شاخه نیستند**
(`git ls-tree -r` هیچ مسیری با `v7remove` ندارد؛ پوشه‌های موجود فقط v6prefs2/3/4 هستند).
پس «۹/۹ و exit 0» موج ۷ فقط از TSV و متن سند قابل نقل است، نه از log.

بازتولید indexer (اجرای این نشست، خارج از repo با `--out`):

| سند | pages.txt | outline.json | index.json |
|---|---|---|---|
| `engineering-v26` | یکسان بایت‌به‌بایت (`6977137f…`) | یکسان (`ff212a88…`) | یکسان (`a8ff5f3d…`) |
| `user-guide-v26` | متفاوت (`7b032690…` vs `e7ad994e…`) | یکسان (`6acf8c9c…`) | – |
| `reporting-guide-v26` | متفاوت (`8a3c38e6…` vs `fc61e0ba…`) | یکسان (`7495b69b…`) | – |
| `visualizer-help-v26` | متفاوت (`a7dd8824…` vs `194985b7…`) | یکسان (`7812f465…`) | – |
| `licensing-v26` | متفاوت (`9ce3af22…` vs `da035375…`) | یکسان (`7b021d99…`) | – |

علت اختلاف pages.txt سندهای همراه: سازندهٔ فایل‌های commit‌شده **xpdf 4.06** است
(`-layout`، `-enc Latin1`، CRLF→LF)، نه poppler. با xpdf 4.06 روی ماشین محلی هر
پنج سند بایت‌به‌بایت بازتولید شد (شاهد، ۲۰۲۶-۱۲-۰۳). poppler 22.02 همان flagها را
می‌پذیرد ولی فقط `engineering-v26` را بایت‌به‌بایت می‌سازد و چهار سند همراه را با
indentation و بازچینش TOC متفاوت برمی‌گرداند؛ این یک **محدودیت محیط** است، نه شکست
بازتولید. تست `tests/test_v26_reference_reproduction.py` همین را اجرا می‌کند: با
xpdf 4.06 عدم تطابق fail است و با build دیگر warning.

## GAPها

1. **فقدان شاهد فایل موج ۷** — **بسته شد** با اجرای مجدد `mainv7` روی `main @ 9a1e2f6`
   (بالا، بخش به‌روزرسانی). استناد به log ناموجود v7remove با شاهد تازه جایگزین شد.
2. **`dict.resource-codes` / `dict.project-codes`** — دو سطر `GAP` در
   `help-toolbar-parity.tsv:28-29`؛ ریشه: `DICTIONARY_CODES` در
   `src/construction_pm/administration_persistence.py` هیچ نوع کد منبعی ندارد.
   **باز** — نیازمند قرارداد ذخیره (تصمیم محصول) و متن G57530-01.
3. **Administration Guide `G57530-01`** (۸۴ صفحه) در مخزن نیست؛ رجیستری آن را
   authoritative می‌داند ولی کپی محلی ندارد. **مستند شد** در
   [`CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md`](CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md)؛
   خود فایل هنوز نیست.
4. **`pages.txt` چهار سند همراه فقط با xpdf 4.06 بازتولید می‌شود** — **بسته شد** با
   پین‌کردن سازنده در `f4597d5` و `tests/test_v26_reference_reproduction.py` (محدودیت
   محیط مستند است، شکست بازتولید نه).
5. **`index.json` مهندسی** پیش از این هیچ سازنده‌ای در مخزن نداشت؛ **بسته شد** —
   `tools/index_v26_references.py` آن را می‌سازد و تست بازتولید دارد.
6. **اعداد bookmark رجیستری** — **بسته شد**؛ در `f9682f3` به 558/558، 99/99، 49/49، 15/15
   اصلاح شد و در ۲۰۲۶-۱۲-۰۳ مستقل از outlineهای commit‌شده دوباره اندازه‌گیری و تأیید شد.

## اقدامات بعدی (به ترتیب)

1. ~~افزودن `logs/v7remove-…` یا حذف استناد~~ — **انجام شد**: شاهد `mainv7` اضافه شد.
2. ~~commit patch رجیستری/ابزار/checkpoint~~ — **انجام شد** (`f9682f3`، `f4597d5`).
3. ~~اجرای indexer و مقایسهٔ SHA~~ — **انجام شد**؛ تست بازتولید commit شده است.
4. ~~تصمیم `pages.txt`~~ — **انجام شد**: xpdf 4.06 پین شد.
5. افزودن `G57530-01` به `docs/reference/help/` و اجرای دوبارهٔ indexer — **باز** (فایل منبع نیست؛ مالک باید تأمین کند).
6. بستن قرارداد ذخیرهٔ فرهنگ کد منبع/پروژه و سپس رفع دو سطر `GAP` دیکشنری — **باز** (تصمیم/تأیید محصول).
7. Merge کردن PR #2215 و پذیرش روی Preview رسمی — **منسوخ**: محتوای شاخه با #2219-#2231
   روی main است؛ #2215 به‌صورت as-is نباید merge شود. پذیرش Preview رسمی همچنان باز است.

## روش بازتولید

```bash
git clone --depth 1 --single-branch \
  --branch audit/v26-keyboard-parity-2026-12-01 \
  https://github.com/consttruction-pm/consttruction-pm-platform.git
mkdir -p /tmp/v26-pdfs
cp docs/reference/help/*/*.pdf /tmp/v26-pdfs/
python tools/index_v26_references.py --source /tmp/v26-pdfs --out /tmp/v26-repro
sha256sum docs/reference/help/*/{pages.txt,outline.json,index.json} \
        /tmp/v26-repro/*/{pages.txt,outline.json,index.json}
python3 tests/test_v26_reference_reproduction.py
```

محیط مرجع بازتولید: Python 3.12.16 و **xpdf pdftotext 4.06** با `-layout`،
`-enc Latin1` برای چهار سند همراه و `-enc UTF-8` برای Help، و CRLF→LF. `pdfinfo` در
آن محیط نصب نیست؛ تعداد صفحه از شمارش form-feed در `pages.txt` و تعداد bookmark از
outline خود PDF (و `qpdf` برای بررسی page tree) گرفته می‌شود. `--text-encoding`،
`--json-indent`، `--no-layout` و `--line-endings` را می‌توان از خط فرمان override کرد.
تست بازتولید: `python3 tests/test_v26_reference_reproduction.py`.

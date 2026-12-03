# Checkpoint موج ۷ — Remove activity codes

شاخه: `audit/v26-keyboard-parity-2026-12-01`
آخرین commit شاخه: `526f34d1decfb433981c2e6c9431b7620b3aa9c2` — 2026-12-03 14:30:21 +0330 —
«docs(v26): index the full reference set so page citations stay durable»
(نویسنده: jalalforoughi)

این سند فقط وضعیت موج ۷ را ثبت می‌کند و جای `CUBI_V26_EXECUTION_CHECKPOINT.md`
(که بر مبنای `main @66e106a` است و به موج‌های v26 نمی‌رسد) را نمی‌گیرد.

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

1. **فقدان شاهد فایل موج ۷** — log و پوشهٔ evidence در شاخه نیست (بالا).
2. **`dict.resource-codes` / `dict.project-codes`** — دو سطر `GAP` در
   `help-toolbar-parity.tsv:28-29`؛ ریشه: `DICTIONARY_CODES` در
   `src/construction_pm/administration_persistence.py` هیچ نوع کد منبعی ندارد.
3. **Administration Guide `G57530-01`** (۸۴ صفحه) در مخزن نیست؛ رجیستری آن را
   authoritative می‌داند ولی کپی محلی ندارد.
4. **`pages.txt` چهار سند همراه فقط با xpdf 4.06 بازتولید می‌شود** — با poppler
   22.02 بایت‌به‌بایت نیست (محدودیت محیط؛ تست بازتولید آن را warning می‌کند و فقط
   با xpdf 4.06 نامطابق را fail می‌داند).
5. **`index.json` مهندسی** پیش از این هیچ سازنده‌ای در مخزن نداشت؛ اکنون
   `tools/index_v26_references.py` آن را می‌سازد (این patch).
6. **اعداد bookmark رجیستری** (555/558، 94/99، 44/49، 10/15) با فایل‌های
   commit‌شده نمی‌خواند؛ در همین patch به 558/558، 99/99، 49/49، 15/15 اصلاح شد.

## اقدامات بعدی (به ترتیب)

1. افزودن `logs/v7remove-table-layout-line-numbers-prefs-v26.log` و پوشهٔ evidence
   `…-qoder-v7remove` به شاخه (یا حذف استناد به آن‌ها از سند و TSV).
2. commit همین patch (رجیستری، ابزار، عنوان سند، این checkpoint) روی شاخهٔ کاری.
3. اجرای `python tools/index_v26_references.py --source <pdf-dir> --out <tmp>` و
   مقایسهٔ SHA256ها با فایل‌های commit‌شده به‌عنوان گیت بازتولید.
4. تصمیم دربارهٔ `pages.txt` سندهای همراه: یا پذیرش خروجی UTF-8 به‌عنوان نسخهٔ
   متعارف جدید (و به‌روزرسانی SHA در رجیستری)، یا پین‌کردن نسخهٔ pdftotext سازنده.
5. افزودن `G57530-01` به `docs/reference/help/` و اجرای دوبارهٔ indexer.
6. بستن قرارداد ذخیرهٔ فرهنگ کد منبع/پروژه و سپس رفع دو سطر `GAP` دیکشنری.
7. Merge کردن PR #2215 و پذیرش روی Preview رسمی.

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

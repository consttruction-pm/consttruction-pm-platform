#!/usr/bin/env node
/**
 * Builds docs/qa/CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.{tsv,md}.
 *
 * Why this file exists: the search matrix used to be written by hand, so it kept the
 * numbers of the stage it was first typed from while the probe moved on. stage31 (the
 * index before the widening in apps/web/src/workspace-desktop-shell.ts) recorded
 * en "چیدمان" -> 0 rows; stage34 measured the same query at 3 rows in every locale.
 * Generating the matrix from the newest search-*.json per pass makes that impossible:
 * a verdict cannot be read without the stage that produced it.
 *
 * Inputs : repo/apps/web/e2e/artifacts/stageNN/search-<pass>-c<chunk>.json
 *          (probe-v2.mjs PHASES=search, one file per locale pass x chunk)
 * Output : docs/qa/CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv + .md
 *
 * Usage: node docs/qa/tools/v26-help-parity-audit/build-search-matrix.mjs [DRY=1]
 */

import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const TAB = "\t";

function findRepoRoot(start) {
  for (let dir = start, depth = 0; depth < 10; depth += 1) {
    if (existsSync(join(dir, "apps", "web", "e2e", "preview-e2e.mjs"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error(`REPO_ROOT_MISSING from ${start}`);
}

const REPO_ROOT = findRepoRoot(HERE);
const ARTIFACT_ROOT = join(REPO_ROOT, "apps", "web", "e2e", "artifacts");
const OUT_TSV = join(REPO_ROOT, "docs", "qa", "CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv");
const OUT_MD = OUT_TSV.replace(/\.tsv$/, ".md");
const DRY = process.env.DRY === "1";

/** Every query the phase types, and the form it must agree with. */
const TRANSLATES = new Map([
  ["save", "ذخیره"], ["ذخیره", "save"],
  ["layout", "چیدمان"], ["چیدمان", "layout"],
  ["print", "چاپ"], ["چاپ", "print"],
  ["find", "یافتن"], ["یافتن", "find"],
  ["schedule", "زمان"], ["زمان", "schedule"],
]);
const CASE_PAIRS = new Map([["ctrl+s", "Ctrl+S"], ["Ctrl+S", "ctrl+s"]]);
const CONCEPT_OF = new Map([
  ["save", "save"], ["ذخیره", "save"],
  ["layout", "layout"], ["چیدمان", "layout"],
  ["print", "print"], ["چاپ", "print"],
  ["find", "find"], ["یافتن", "find"],
  ["schedule", "schedule"], ["زمان", "schedule"],
  ["ctrl+s", "chord"], ["Ctrl+S", "chord"], ["f9", "chord"],
]);

function newestFilesPerTag() {
  if (!existsSync(ARTIFACT_ROOT)) return [];
  const byTag = new Map();
  for (const entry of readdirSync(ARTIFACT_ROOT, { withFileTypes: true })) {
    if (!entry.isDirectory() || !/^stage/i.test(entry.name)) continue;
    if (/invalid|quarantine/i.test(entry.name)) continue;
    const dir = join(ARTIFACT_ROOT, entry.name);
    for (const file of readdirSync(dir)) {
      if (!/^search-.*\.json$/.test(file)) continue;
      const full = join(dir, file);
      let doc;
      try { doc = JSON.parse(readFileSync(full, "utf8")); } catch { continue; }
      const tag = doc?.passes?.[0]?.tag;
      if (!tag) continue;
      const mtime = statSync(full).mtimeMs;
      const prior = byTag.get(tag);
      if (!prior || prior.mtime < mtime) byTag.set(tag, { mtime, path: full, dir: entry.name, doc });
    }
  }
  return [...byTag.values()].sort((a, b) => a.dir.localeCompare(b.dir, undefined, { numeric: true }));
}

const files = newestFilesPerTag();
if (!files.length) {
  console.error("NO_SEARCH_ARTIFACTS under " + ARTIFACT_ROOT);
  process.exit(1);
}

/** tag -> query -> { ids, count, locale, stage } */
const measured = new Map();
const passMeta = new Map();
for (const file of files) {
  for (const pass of file.doc.passes ?? []) {
    const tag = pass.tag ?? `${pass.locale}-c${file.doc.chunk}`;
    passMeta.set(tag, {
      locale: pass.locale,
      stage: file.dir,
      file: `${file.dir}/search-${tag}.json`,
      dialog_open: pass.dialog_open ?? null,
      dialog_via: pass.dialog_via ?? null,
      row_count: pass.row_count ?? (pass.default_rows ?? []).length,
      reloaded_rows: pass.restored_rows ?? null,
      reload_kept_locale: file.doc.reload_kept_locale ?? null,
      doc_lang: (file.doc.doc_after_switch?.lang ?? file.doc.doc_before?.lang) ?? null,
      doc_dir: (file.doc.doc_after_switch?.dir ?? file.doc.doc_before?.dir) ?? null,
    });
    const perQuery = measured.get(tag) ?? new Map();
    for (const q of pass.queries ?? []) {
      perQuery.set(q.query, {
        ids: (q.ids ?? []).slice().sort(),
        count: q.visible_count ?? (q.ids ?? []).length,
        sample: (q.sample ?? []).map((s) => `${s.id}${s.unavailable ? "(unavailable)" : ""}`).join(" "),
        labels: Object.fromEntries((q.sample ?? []).map((s) => [s.id, String(s.label ?? "")])),
      });
    }
    measured.set(tag, perQuery);
  }
}

const tags = [...measured.keys()].sort();
const rows = [];
for (const tag of tags) {
  const meta = passMeta.get(tag);
  const perQuery = measured.get(tag);
  for (const [query, hit] of perQuery) {
    const pairKey = TRANSLATES.get(query) ?? CASE_PAIRS.get(query) ?? null;
    const pair = pairKey ? perQuery.get(pairKey) ?? null : null;
    const otherLocaleTags = tags.filter((t) => t !== tag && passMeta.get(t)?.locale !== meta.locale
      && measured.get(t)?.has(query));
    const cross = otherLocaleTags.map((t) => {
      const other = measured.get(t).get(query);
      return { tag: t, same: other && other.ids.join(",") === hit.ids.join(",") };
    });
    let status = "NOT TESTED";
    let reason = "the pass typed this query without a comparison form";
    if (pair) {
      const equal = pair.ids.join(",") === hit.ids.join(",");
      if (hit.count === 0 && pair.count === 0) {
        status = "FAILED";
        reason = "neither this query nor its comparison form matched any command row";
      } else if (equal && hit.count > 0) {
        status = "VERIFIED";
        reason = pairKey === TRANSLATES.get(query)
          ? "the Persian and English spellings of the command return the same rows"
          : "the chord matches case-insensitively";
      } else if (equal) {
        status = "FAILED";
        reason = "both forms returned nothing";
      } else {
        const extra = [...hit.ids.filter((id) => !pair.ids.includes(id)), ...pair.ids.filter((id) => !hit.ids.includes(id))];
        /* An extra row is only acceptable when the query reaches it through the command
           identifier while the row's own caption holds neither language's form of it - the
           index is deliberately built from labels, identifiers and chords
           (apps/web/src/workspace-desktop-shell.ts, shortcutSearchText). Anything else means
           one language can reach a command the other cannot, which is a product defect. */
        const labelOf = (id) => hit.labels[id] ?? pair.labels[id] ?? "";
        const tokens = (id) => id.toLowerCase().split(/[.\s/-]+/).filter((t) => t.length > 2);
        const idOnly = extra.length > 0 && extra.every((id) => {
          const label = labelOf(id).toLowerCase();
          const inLabel = [query, pairKey].some((q) => label.includes(String(q).toLowerCase()));
          const inId = [query, pairKey].some((q) => {
            const needle = String(q).toLowerCase();
            return tokens(id).some((t) => t.includes(needle) || needle.includes(t));
          });
          return inId && !inLabel;
        });
        if (idOnly) {
          status = "DOCUMENTED DIVERGENCE";
          reason = `the extra row ${extra.join(", ")} is reached through its command identifier, its caption is "${extra.map(labelOf).join('", "')}" and holds neither form of the query; the index includes identifiers and chords by design`;
        } else {
          status = "FAILED";
          reason = `"${pairKey}" returns [${pair.ids.join(" ")}] but "${query}" returns [${hit.ids.join(" ")}] - the two spellings of the same command do not reach the same rows`;
        }
      }
    } else if (hit.count > 0) {
      status = "VERIFIED";
      reason = "query returns command rows (no translation pair defined for this query)";
    } else {
      status = "FAILED";
      reason = "query returned no rows and has no comparison form";
    }
    rows.push([
      tag, meta.locale, String(meta.doc_lang ?? ""), String(meta.doc_dir ?? ""), query,
      CONCEPT_OF.get(query) ?? "other", String(hit.count), hit.ids.join(" "),
      pairKey ?? "-", pair ? String(pair.count) : "-", pair ? pair.ids.join(" ") : "-",
      cross.length ? cross.map((c) => `${c.tag}:${c.same ? "same" : "DIFFERENT"}`).join(" ") : "-",
      status, reason, meta.file,
    ]);
  }
}

const header = [
  "pass_tag", "locale_measured", "doc_lang", "doc_dir", "query", "concept", "visible_rows",
  "matched_command_ids", "comparison_form", "comparison_rows", "comparison_ids",
  "cross_locale", "status", "basis", "evidence_file",
];

const tally = rows.reduce((acc, r) => { acc[r[12]] = (acc[r[12]] ?? 0) + 1; return acc; }, {});
console.log(`search passes: ${tags.length} (${tags.join(", ")})`);
console.log(`rows: ${rows.length}`);
console.log("status:", tally);

if (DRY) {
  console.log("DRY=1, nothing written");
  process.exit(0);
}

writeFileSync(OUT_TSV, [header, ...rows].map((r) => r.join(TAB)).join("\n") + "\n");

const verified = tally.VERIFIED ?? 0;
const failed = tally.FAILED ?? 0;
const partial = tally.PARTIAL ?? 0;
const divergence = tally["DOCUMENTED DIVERGENCE"] ?? 0;
const notTested = tally["NOT TESTED"] ?? 0;

const conceptTable = [...new Set(rows.map((r) => r[5]))].map((concept) => {
  const subset = rows.filter((r) => r[5] === concept);
  const worst = subset.some((r) => r[12] === "FAILED") ? "FAILED"
    : subset.some((r) => r[12] === "PARTIAL") ? "PARTIAL"
      : subset.some((r) => r[12] === "NOT TESTED") ? "NOT TESTED"
        : subset.some((r) => r[12] === "DOCUMENTED DIVERGENCE") ? "DOCUMENTED DIVERGENCE" : "VERIFIED";
  const queries = [...new Set(subset.map((r) => r[4]))].join(" / ");
  const stages = [...new Set(subset.map((r) => passMeta.get(r[0]).stage))].join(", ");
  return `| ${concept} | ${queries} | ${[...new Set(subset.map((r) => r[6]))].join(", ")} | ${worst} | ${stages} |`;
});

writeFileSync(OUT_MD, [
  "# V26 shortcut search matrix (Engineering)",
  "",
  "Generated by `docs/qa/tools/v26-help-parity-audit/build-search-matrix.mjs` from the newest",
  "`search-<pass>-c<chunk>.json` per pass under `apps/web/e2e/artifacts/stage*/` (probe-v2.mjs,",
  "`PHASES=search`). The typed query is a string in the Shortcut Search dialog; `visible_rows` is",
  "the number of command rows the dialog left displayed, and `matched_command_ids` names them",
  "(`data-shortcut-id`). Rows are the runtime measurement, not a code reading.",
  "",
  "Authority note, stated honestly: P6 Professional v26 Help has no Shortcut Search dialog. It",
  "documents 'Use shortcut menus' (printed p.9) for right-click and 'Using Shortcut Keys'",
  "(printed p.14-16, PDF p.43-45) as a hot-key table, and the audit's requirement that commands be",
  "findable in the user's own language comes from the mission directive, not from Help. So this",
  "matrix measures CUBI's own feature against CUBI's own captions, using the Help hot-key table",
  "only as the source of the command names the rows must expose.",
  "",
  "What is checked: a Persian user must find a command by its Persian caption and an English user",
  "by the English caption, and the same command must be reachable from either locale. Before the",
  "index widening in `apps/web/src/workspace-desktop-shell.ts` (`normalizeShortcutSearchText`,",
  "`shortcutSearchText`) the index held only the caption of the active locale, which is why the",
  "earlier stage recorded `en / چیدمان -> 0 rows`. The register of queries and their comparison",
  "forms lives in this tool, not in the product.",
  "",
  `Status tally: VERIFIED ${verified}, PARTIAL ${partial}, FAILED ${failed}, DOCUMENTED DIVERGENCE ${divergence}, NOT TESTED ${notTested}.`,
  `Passes: ${tags.join(", ")}.`,
  "",
  "| concept | queries typed | visible rows | status | stage |",
  "| --- | --- | --- | --- | --- |",
  ...conceptTable,
  "",
  "Per-row detail (one line per query per pass) is in",
  "[`CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv`](CUBI_V26_SHORTCUT_SEARCH_MATRIX_2026-12-01.tsv).",
  "",
  "Reading the `cross_locale` column: `same` means the identical query string returned the",
  "identical command set while the workspace was in the other locale; `DIFFERENT` would make the",
  "result locale-dependent, which the audit treats as a product finding.",
  "",
].join("\n") + "\n");

console.log(`wrote ${OUT_TSV}`);
console.log(`wrote ${OUT_MD}`);

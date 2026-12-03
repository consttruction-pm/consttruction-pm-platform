#!/usr/bin/env node
/*
 * Extract the Help-documented toolbar inventory from the P6 Professional v26 text layer.
 *
 * Chapter 2 "Working with Toolbars and Menus" documents 17 toolbars, each with an icon table whose
 * columns vary per table (Icon / Function / Displays by default? / Enabled when / Shortcut keys /
 * Corresponding menu command). The extractor that produced docs/reference/help/engineering-v26/pages.txt
 * preserves x-positions but not cell boundaries, so a full cell-accurate parse is not reliable here:
 * row-start detection is ambiguous whenever a row's Function text wraps into the same column, and line
 * 4722 ("Adds a data item Yes") shows two columns already merged on one line.
 *
 * This script therefore extracts what IS reliable from those tables - the "Corresponding menu command"
 * path per icon, which is the column that decides whether CUBI's rail has a target for it - plus the
 * shortcut-key cell, and records the printed page. Ambiguity is carried in the row rather than hidden:
 * `parse=menu-path-scan` says the row came from a menu-path scan of the section, not from a cell grid.
 *
 * Output: help-toolbar-register.tsv, one row per documented menu path per toolbar, in document order.
 * Run: node docs/qa/tools/v26-help-parity-audit/extract-help-toolbars.mjs
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const PAGES = join(HERE, "../../../reference/help/engineering-v26/pages.txt");
const OUT = join(HERE, "help-toolbar-register.tsv");

/* Section headers are a lone "Xyz Toolbar" line; the list is the 17 documented in Chapter 2. */
const SECTION = /^ {0,30}([A-Z][A-Za-z ()&/.'-]{2,38} Toolbar) {0,10}$/;
const FOOTER = /Page (\d+) of \d+/;
const TOP_MENU = "(?:File|Edit|View|Project|Organization|Tools|Administration|Admin|Help|Enterprise|Window|Format)";
/* "Edit > Add", "Tools > Administration > Categories", "Enterprise > Resource Curves". */
const MENU_PATH = new RegExp(`${TOP_MENU}(?: > [A-Z][A-Za-z0-9()/.,'&% -]{1,40}?){1,3}(?=\\s{2,}|$|\\.)`, "g");
/* Shortcut cells: "Ctrl+X", "Del or Delete", "Ins or Insert", "F9", "None". */
const SHORTCUT = /(Ctrl|Alt|Shift|Ins|Del|Delete|F\d+)\b[^\n]{0,20}/;
const STOP = /^ {0,30}([A-Z][A-Za-z ()&/.'-]{2,38} Toolbar|[A-Z][A-Za-z ]{2,30} Windows?)\s*$/;

const lines = readFileSync(PAGES, "utf8").split(/\r?\n/);

/*
 * The extractor wraps a cell across lines, which cuts a menu path in half in two ways: after a
 * trailing ">" (Bottom Layout's "View > Show on Bottom >" / "Details") and inside a hyphenated word
 * (Tools' "Disable Auto-" / "Complete"). Join those continuations before scanning, and remember how
 * many physical lines each scanned line absorbed so the reported line number still resolves.
 */
const merged = [];
/* A wrapped cell keeps its column in this text layer: pages.txt:4247 ends with "View > Show on Bottom >"
   at column 70 and :4248 carries "Details" at the same column, while the description column underneath it
   starts at column 38. Taking the next line's whole trimmed text instead would splice the neighbouring
   description cell into the command - the committed register shipped "Tools > Disable Auto- disables"
   from exactly that mistake (pages.txt:5823 ends with "Tools > Disable Auto-" at column 66, :5824 starts
   with "disables" at column 24 and only has "Reorganization" at the path column). So absorb a continuation
   only when it sits in the column the wrapped token started in. */
const columnOfLastCell = (value) => {
  const trimmed = value.trimEnd();
  const parts = trimmed.split(/\s{2,}/);
  const last = parts[parts.length - 1] ?? "";
  return last ? trimmed.lastIndexOf(last) : -1;
};
for (let i = 0; i < lines.length; i += 1) {
  let text = lines[i];
  let absorbed = 1;
  while (/[>\-]$/.test(text.trimEnd()) && i + absorbed < lines.length) {
    const next = lines[i + absorbed];
    if (!next.trim() || FOOTER.test(next) || SECTION.test(next)) break;
    const pathColumn = columnOfLastCell(text);
    if (pathColumn < 0) break;
    const continuation = next.slice(pathColumn).trim().split(/\s{2,}/)[0] ?? "";
    if (!continuation) break;
    /* Hyphenated command names ("Disable Auto-" / "Reorganization") wrap inside one word, so they join
       without a space; a path that broke after ">" keeps its separator ("…Show on Bottom >" / "Details"). */
    text = text.trimEnd().endsWith("-") ? `${text.trimEnd()}${continuation}` : `${text.trimEnd()} ${continuation}`;
    absorbed += 1;
  }
  merged.push({ text, absorbed, at: i + 1 });
  i += absorbed - 1;
}

const rows = [];
let toolbar = null;
let sectionLine = 0;
let printedPage = 0;
let skippedPages = 0;

const pageAt = [];
{
  let p = 0;
  for (const l of lines) {
    const f = FOOTER.exec(l);
    if (f) p = Number(f[1]);
    pageAt.push(p);
  }
}

const toolbarsSeen = new Map();
/*
 * A menu-path cell wraps inside the phrase, not only after ">" or "-": line 5181 of pages.txt prints
 * "…View > Group and" with "Sort By" on line 5182, and line 5213 prints "…Edit > User" with
 * "Preferences" on line 5214. The merge step above cannot catch those (the row line does not end in a
 * continuation marker) and a truncated leaf makes the Chapter 2 join claim a command Help never named.
 * The cells are positional in this text layer, so the continuation is read from the SAME column the
 * path started in: line 4039 "Import wizard to import projects," is the Function column of the next
 * wrapped description line and is empty at column 87, which is what keeps it out of the path.
 */
const PATH_CELL_WORD = /^[A-Z][A-Za-z0-9()/.,'&%-]{1,28}(?: [A-Za-z0-9()/.,'&%-]{1,28}){0,3}$/;
function continuePath(path, startIndex, pathColumn, separator = " ") {
  let joined = path;
  let index = startIndex;
  for (let step = 0; step < 3; step += 1) {
    const next = lines[index];
    if (next === undefined || FOOTER.test(next) || SECTION.test(next)) break;
    const candidate = next.slice(pathColumn).trim();
    if (!PATH_CELL_WORD.test(candidate)) break;
    const attempt = `${joined}${separator}${candidate}`;
    const joined2 = attempt.replace(/\s+/g, " ");
    const recheck = new RegExp(MENU_PATH.source, "g");
    const found = recheck.exec(joined2);
    if (!found || found[0].replace(/\s+/g, " ").trim() !== joined2) break;
    joined = joined2;
    index += 1;
  }
  return { joined, absorbed: index - startIndex };
}

for (const item of merged) {
  const i = item.at - 1;
  const raw = item.text;
  const printedPage = pageAt[i] || 0;
  if (SECTION.test(raw)) {
    toolbar = SECTION.exec(raw)[1].trim();
    sectionLine = item.at;
    if (!toolbarsSeen.has(toolbar)) toolbarsSeen.set(toolbar, { section_line: sectionLine, rows: 0 });
    continue;
  }
  if (!toolbar) continue;
  const text = raw.replace(/\s+$/, "");
  if (!text.trim()) continue;
  MENU_PATH.lastIndex = 0;
  const seen = new Set();
  const rest0 = text.slice(0, text.replace(/^\s+/, "").length);
  let m;
  while ((m = MENU_PATH.exec(text.replace(/^\s+/, "").padStart(text.length)))) {
    const path = m[0].trim().replace(/\s+/g, " ");
    if (seen.has(path)) continue;
    seen.add(path);
    /* leading indentation of the match approximates the column the cell was rendered in */
    const indent = m.index;
    const rest = text.slice(0, indent);
    const keys = SHORTCUT.exec(text.slice(0, indent));
    /* A cell that wrapped right after a ">" continues on the next line of the same column, and the
       separator has to come back: pages.txt:4247 "View > Show on Bottom >" + :4248 "Details" is the
       command "View > Show on Bottom > Details", not "View > Show on Bottom Details". */
    const afterMatch = text.slice(m.index + m[0].length).trimStart();
    const separator = afterMatch.startsWith(">") ? " > " : " ";
    const continuation = continuePath(path, item.at - 1 + item.absorbed, indent, separator);
    rows.push({
      toolbar,
      section_line: sectionLine,
      printed_page: printedPage,
      line: item.at,
      menu_path: continuation.joined,
      wrapped_lines: String(item.absorbed - 1 + continuation.absorbed),
      shortcut_keys: keys ? keys[0].trim().replace(/\s+/g, " ") : "",
      cell_column: indent > 70 ? "corresponding_menu" : indent > 40 ? "enabled_or_menu" : "early_column",
      parse: "menu-path-scan",
    });
    const t = toolbarsSeen.get(toolbar);
    if (t) t.rows += 1;
  }
}

/* A toolbar whose table has no menu column is a documented fact, not a parse failure: Move Toolbar's
   own Help text says its icons "do not have corresponding shortcut keys or menu options". Record it. */
for (const [name, meta] of toolbarsSeen) {
  if (meta.rows > 0) continue;
  rows.push({
    toolbar: name,
    section_line: meta.section_line,
    printed_page: pageAt[meta.section_line - 1] || 0,
    line: meta.section_line,
    menu_path: "(no menu command documented for this toolbar)",
    wrapped_lines: "0",
    shortcut_keys: "",
    cell_column: "none",
    parse: "section-scan-no-menu-column",
  });
}

/* Collapse: Help repeats the same path across wrapped lines; keep first occurrence per toolbar+path. */
const collapsed = [];
const key = (r) => `${r.toolbar}|${r.menu_path}`;
const byKey = new Map();
for (const r of rows) {
  const k = key(r);
  const prev = byKey.get(k);
  if (prev) {
    if (!prev.shortcut_keys && r.shortcut_keys) prev.shortcut_keys = r.shortcut_keys;
    prev.repeat_lines += 1;
    continue;
  }
  const rec = { ...r, repeat_lines: 1 };
  byKey.set(k, rec);
  collapsed.push(rec);
}

let index = 0;
let last = "";
for (const r of collapsed) {
  if (r.toolbar !== last) {
    last = r.toolbar;
    index = 0;
  }
  index += 1;
  r.row_index = index;
}

const header = ["toolbar", "section_line", "printed_page", "menu_path", "wrapped_lines", "shortcut_keys", "first_line", "repeat_lines", "row_index", "parse"];
const out = [header.join("\t")]
  .concat(collapsed.map((r) => [
    r.toolbar, r.section_line, r.printed_page, r.menu_path, r.wrapped_lines, r.shortcut_keys, r.line, r.repeat_lines, r.row_index, r.parse,
  ].map((v) => String(v).replace(/\t/g, " ")).join("\t")))
  .join("\n") + "\n";

writeFileSync(OUT, out, "utf8");

const per = {};
for (const r of collapsed) per[r.toolbar] = (per[r.toolbar] || 0) + 1;
process.stdout.write(`help-toolbar-register.tsv: ${collapsed.length} rows over ${Object.keys(per).length} toolbars\n`);
for (const [t, n] of Object.entries(per)) process.stdout.write(`  ${String(n).padStart(3)}  ${t}\n`);
const missing = ["Action Toolbar", "Assign Toolbar", "Bottom Layout Toolbar", "Dictionaries Toolbar", "Display Toolbar", "Edit Toolbar", "Enterprise Toolbar", "Find Toolbar", "Layout Toolbar", "Move Toolbar", "Print Toolbar", "Project Toolbar", "Publish Toolbar", "Reports Toolbar", "Standard Toolbar", "Tools Toolbar", "Top Layout Toolbar"].filter((t) => !per[t]);
if (missing.length) process.stdout.write(`  NO ROWS PARSED: ${missing.join(", ")}\n`);

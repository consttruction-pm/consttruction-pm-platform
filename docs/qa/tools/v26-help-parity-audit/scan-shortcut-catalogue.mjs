#!/usr/bin/env node
/**
 * Regenerate `cubi-shortcut-catalogue.tsv` - the static side of the keyboard
 * parity matrix - from the one place the bindings exist: the DESKTOP_SHORTCUTS
 * array in apps/web/src/workspace-desktop-shell.ts.
 *
 * Why this script exists: the matrix joins Help's chord rows against this TSV,
 * and the copy in the evidence folder was cut by hand during stage 2. It still
 * described the pre-batch-B shell - no Ctrl+F1 Local Help row and Shift+F12 bound
 * to About - so rows the runtime had already executed (K135) were judged
 * "KEY_NOT_BOUND" against a stale list. A hand-maintained copy of a source table
 * drifts silently; this generator cannot, and `--check` fails the build when the
 * committed file no longer matches the source.
 *
 * Usage:
 *   node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs          # write the evidence file
 *   node docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs --check   # verify, write nothing
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
// HERE = docs/qa/tools/v26-help-parity-audit -> up four is the repository root.
const REPO_ROOT = resolve(HERE, "../../../..");
const SHELL = join(REPO_ROOT, "apps/web/src/workspace-desktop-shell.ts");
const OUT = process.argv.includes("--out")
  ? resolve(process.argv[process.argv.indexOf("--out") + 1])
  : join(REPO_ROOT, "docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv");
const CHECK = process.argv.includes("--check");

const COLS = ["id", "line", "keys", "en", "fa", "command", "window", "unavailable_reason", "gating"];

function field(line, name) {
  const match = new RegExp(`${name}:\\s*(?:"([^"]*)"|\\[?[^,}\\]]*)`).exec(line);
  return match?.[1] ?? "";
}

/** Reads the DESKTOP_SHORTCUTS array; each entry is one physical source line. */
function scan() {
  if (!existsSync(SHELL)) throw new Error(`SHELL_SOURCE_MISSING: ${SHELL}`);
  const lines = readFileSync(SHELL, "utf8").split(/\r?\n/);
  const start = lines.findIndex((line) => line.includes("const DESKTOP_SHORTCUTS"));
  if (start < 0) throw new Error("DESKTOP_SHORTCUTS_NOT_FOUND");
  const rows = [];
  for (let index = start + 1; index < lines.length; index += 1) {
    const line = lines[index];
    if (/^\];/.test(line)) break;
    const id = /id:\s*"([^"]+)"/.exec(line)?.[1];
    if (!id) continue;
    const requires = /requires:\s*\{\s*test:\s*\(caps\)\s*=>\s*([^,]+?)\s*,\s*reason:\s*REASONS\.([A-Za-z]+)/.exec(line);
    /* KB-03 item 2: an entry that is inert in every state is written `unavailable: REASONS.<name>` - a bare
       token, not the `{ en: "..." }` object the regex below reads. Both forms are a stated reason, and the
       matrix row has to be able to name it: without this clause shortcut.refresh-ctrl-r and shortcut.commit
       reached the generator with an empty unavailable_reason, which is the cell the dump was filling in. */
    const token = requires ? null : /unavailable:\s*REASONS\.([A-Za-z]+)/.exec(line);
    const gating = requires
      ? requires[1].replace(/\s+/g, "").replace(/&&/g, ",")
      : /unavailable:/.test(line) ? "always-unavailable" : "";
    const reason = requires?.[2] ?? token?.[1] ?? (/unavailable:\s*\{\s*en:\s*"([^"]+)"/.exec(line)?.[1] ?? "");
    rows.push({
      id,
      line: String(index + 1),
      keys: /keys:\s*"([^"]+)"/.exec(line)?.[1] ?? "",
      en: /label:\s*\{\s*en:\s*"([^"]+)"/.exec(line)?.[1] ?? "",
      fa: /fa:\s*"([^"]+)"/.exec(line) ? /label:\s*\{\s*en:\s*"[^"]+"\s*,\s*fa:\s*"([^"]+)"/.exec(line)?.[1] ?? "" : "",
      command: /command:\s*"([^"]+)"/.exec(line)?.[1] ?? "",
      window: /window:\s*"([^"]+)"/.exec(line)?.[1] ?? "",
      unavailable_reason: reason ? ((requires || token) ? `REASONS.${reason}` : reason) : "",
      gating,
    });
  }
  if (!rows.length) throw new Error("NO_SHORTCUT_ROWS_PARSED");
  return rows;
}

function render(rows) {
  const flat = (value) => String(value ?? "").replace(/[\t\r\n]+/g, " ").trim();
  return [COLS.join("\t"), ...rows.map((row) => COLS.map((col) => flat(row[col])).join("\t")), ""].join("\n");
}

const rows = scan();
const text = render(rows);

if (CHECK) {
  if (!existsSync(OUT)) {
    console.error(`CHECK FAILED: ${OUT} does not exist`);
    process.exit(1);
  }
  const committed = readFileSync(OUT, "utf8").replace(/\r\n/g, "\n");
  if (committed !== text) {
    console.error(`CHECK FAILED: ${OUT} no longer matches DESKTOP_SHORTCUTS.`);
    const want = text.split("\n"), have = committed.split("\n");
    for (let i = 0; i < Math.max(want.length, have.length); i += 1) {
      if (want[i] !== have[i]) console.error(`  line ${i + 1}:\n    source: ${want[i] ?? "-" }\n    file:   ${have[i] ?? "-"}`);
    }
    process.exit(1);
  }
  console.log(`CHECK OK: ${rows.length} shortcut rows match DESKTOP_SHORTCUTS.`);
  process.exit(0);
}

writeFileSync(OUT, text, "utf8");
console.log(`wrote ${OUT}: ${rows.length} rows, keys ${rows.map((r) => r.keys).join(" ")}`);

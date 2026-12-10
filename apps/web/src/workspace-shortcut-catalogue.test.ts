import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { fileURLToPath } from "node:url";

/**
 * The shortcut catalogue is generated, so the register can only be trusted while the generator and
 * the committed answer agree (CB-19). `scan-shortcut-catalogue.mjs --check` is that comparison;
 * these tests make it a build gate instead of something a person remembers to run before editing
 * `DESKTOP_SHORTCUTS`, and they keep the check from passing vacuously on an empty or truncated file.
 */

const REPO_ROOT = fileURLToPath(new URL("../../../", import.meta.url));
const SCANNER = `${REPO_ROOT}docs/qa/tools/v26-help-parity-audit/scan-shortcut-catalogue.mjs`;
const CATALOGUE = `${REPO_ROOT}docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv`;
const SHELL = `${REPO_ROOT}apps/web/src/workspace-desktop-shell.ts`;

function catalogueRows(): Map<string, string[]> {
  const [head, ...body] = readFileSync(CATALOGUE, "utf8").replace(/\r\n/g, "\n").trim().split("\n");
  assert.match(head, /^id\s/, `unexpected catalogue header: ${head}`);
  return new Map(body.map((line) => {
    const columns = line.split("\t");
    return [columns[0] ?? "", columns];
  }));
}

test("the catalogue generator is present and its --check gate is runnable", () => {
  assert.ok(existsSync(SCANNER), `missing generator: ${SCANNER}`);
  const output = execFileSync(process.execPath, [SCANNER, "--check"], {
    cwd: REPO_ROOT,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  assert.match(output, /CHECK OK: \d+ shortcut rows match DESKTOP_SHORTCUTS\./, output);
});

test("the committed catalogue covers every DESKTOP_SHORTCUTS row, in source order", () => {
  const source = readFileSync(SHELL, "utf8");
  const declared = [...source.matchAll(/^\s*\{ id: "(shortcut\.[a-z0-9-]+)",/gm)].map((match) => match[1]);
  assert.ok(declared.length >= 20, `the shell declares only ${declared.length} shortcut rows`);
  const rows = catalogueRows();
  assert.equal(rows.size, declared.length, `${declared.length} rows in the shell, ${rows.size} in the catalogue`);
  assert.deepEqual([...rows.keys()], declared, "the catalogue rows drifted from the order of DESKTOP_SHORTCUTS");
});

test("the catalogue's keys column repeats the chord the row itself declares", () => {
  // The audit compares this column against a real key press, so a row whose key text disagrees with
  // its own chord is a wrong register, not a missing binding. Deriving both from the same source
  // line is what keeps the two honest with each other.
  const source = readFileSync(SHELL, "utf8");
  const rows = catalogueRows();
  for (const [id, columns] of rows) {
    const line = source.split("\n").find((entry) => entry.trimStart().startsWith(`{ id: "${id}",`));
    assert.ok(line, `${id} is no longer declared in the shell`);
    const keys = /keys:\s*"([^"]+)"/.exec(line)?.[1] ?? "";
    assert.equal(columns[2], keys, `${id}: catalogue says ${JSON.stringify(columns[2])}, the shell says ${JSON.stringify(keys)}`);
    const modifiers = [
      /ctrlOrMeta:\s*true/.test(line) ? "ctrl" : "",
      /alt:\s*true/.test(line) ? "alt" : "",
      /shift:\s*true/.test(line) ? "shift" : "",
    ].filter(Boolean);
    const stated = keys.toLowerCase();
    for (const modifier of modifiers) assert.ok(stated.includes(modifier), `${id}: chord carries ${modifier} but the keys column says ${JSON.stringify(keys)}`);
  }
});

test("the two documented help chords stay distinct rows with dispatchable commands", () => {
  // Help v26 gives F1, Ctrl+F1 and Ctrl+Alt+F1 to three different things (the window's topic, the
  // local documentation and the online help), and the audit flagged the online-help row as the one
  // that had no partner in the register. Each row must therefore exist, carry its own chord, and
  // name a command the shell can actually route.
  const rows = catalogueRows();
  const commands = readFileSync(SHELL, "utf8");
  const expected: Record<string, string> = {
    "shortcut.help": "F1",
    "shortcut.documentation": "Ctrl+F1",
    "shortcut.online-help": "Ctrl+Alt+F1",
  };
  for (const [id, keys] of Object.entries(expected)) {
    const row = rows.get(id);
    assert.ok(row, `${id} is missing from the catalogue`);
    assert.equal(row[2], keys, `${id} keys column`);
    const command = row[5];
    assert.ok(command, `${id} names no command`);
    assert.ok(
      commands.includes(`"${command}"`) || new RegExp(`command === "${command}"`).test(commands),
      `${id} routes to ${command}, which the shell does not dispatch`,
    );
  }
  assert.notEqual(rows.get("shortcut.documentation")?.[5], rows.get("shortcut.help")?.[5],
    "the local documentation chord collapsed onto the window-topic command");
});

#!/usr/bin/env node
/*
 * Dump the CUBI-side command vocabulary that the Chapter 2 toolbar parity is judged against.
 *
 * The rail/toolbar surface is defined once in apps/web/src/workspace-toolbar-registry.ts, so this
 * script reads that table instead of restating it: one row per registry command, with the toolbar
 * family it is placed in, the kind of target it reaches and the target itself. A command that only
 * exists in the registry but is never placed in a family, or whose target is a disabled reason, is a
 * documentation fact the parity table has to carry, not a match.
 *
 * Output: cubi-command-register.tsv (audit-local evidence, regenerable).
 * Run: node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs          # rewrite the register
 * Run: node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs --check   # verify, write nothing
 *
 * `--check` exists because five passages in two ledger files report reviewers running it -
 * docs/governance/PROJECT_STATE_LEDGER.md:2374, 2386, 2389 and
 * docs/workspace/evidence/activity-suspend-resume-v26-2026-12-12/summary.md:246, 285, each quoting "125 commands
 * in 23 families" as a gate they ran. The script read no arguments at all: the command regenerated the file,
 * overwrote the committed copy, and printed the write-path line, so every one of those reported checks was a
 * write. Unknown flags now exit 2 instead of being ignored, so the next invented gate name is refused rather
 * than silently accepted. Comparison is done over newline-normalised bytes, because the checkout is CRLF and
 * this script emits LF; raw-byte equality would report drift on every run for the wrong reason.
 */
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { TOOLBAR_COMMANDS, TOOLBAR_FAMILIES } from "../../../../apps/web/src/workspace-toolbar-registry.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, "cubi-command-register.tsv");
const CHECK = process.argv.includes("--check");
const UNKNOWN = process.argv.slice(2).filter((arg) => arg !== "--check");
if (UNKNOWN.length) {
  process.stderr.write(
    `usage: node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs [--check]\r\n` +
      `refusing unknown argument(s): ${UNKNOWN.join(" ")}\r\n`,
  );
  process.exit(2);
}

const targetOf = (command) => {
  const target = command.target ?? {};
  if (target.kind === "command") return `${target.kind}:${target.command}`;
  if (target.kind === "window") return `${target.kind}:${target.window}`;
  if (target.kind === "rail") return `${target.kind}:${target.action}`;
  return target.kind ?? "none";
};

const header = ["id", "label_en", "label_fa", "families", "target", "windows", "admin_only", "default_visible", "has_disabled_reason"];
const rows = TOOLBAR_COMMANDS.map((command) => [
  command.id,
  command.label?.en ?? "",
  command.label?.fa ?? "",
  (command.families ?? []).join("+"),
  targetOf(command),
  (command.windows ?? []).join("+"),
  command.adminOnly ? "yes" : "no",
  command.defaultVisible === false ? "no" : "yes",
  command.disabledReason || command.active ? "yes" : "no",
].join("\t"));

const families = TOOLBAR_FAMILIES.map((family) => ["#family", family.id, family.label.en, family.rail].join("\t"));
const text = [header.join("\t"), ...rows, ...families].join("\n") + "\n";

if (CHECK) {
  if (!existsSync(OUT)) {
    process.stderr.write(`CHECK FAILED: ${OUT} does not exist - run the tool without --check first\n`);
    process.exit(1);
  }
  const committed = readFileSync(OUT, "utf8").replace(/\r\n/g, "\n");
  if (committed !== text) {
    process.stderr.write(`CHECK FAILED: ${OUT} no longer matches apps/web/src/workspace-toolbar-registry.ts\n`);
    const want = text.split("\n");
    const have = committed.split("\n");
    let shown = 0;
    for (let i = 0; i < Math.max(want.length, have.length) && shown < 10; i += 1) {
      if (want[i] === have[i]) continue;
      shown += 1;
      process.stderr.write(`  line ${i + 1}:\n    registry: ${want[i] ?? "-"}\n    file:     ${have[i] ?? "-"}\n`);
    }
    process.stderr.write(`re-run without --check to regenerate ${rows.length} commands / ${TOOLBAR_FAMILIES.length} families\n`);
    process.exit(1);
  }
  process.stdout.write(`CHECK OK: ${OUT} matches the registry - ${rows.length} commands, ${TOOLBAR_FAMILIES.length} families\n`);
  process.exit(0);
}

writeFileSync(OUT, text, "utf8");
process.stdout.write(`cubi-command-register.tsv: ${rows.length} commands, ${TOOLBAR_FAMILIES.length} families\n`);

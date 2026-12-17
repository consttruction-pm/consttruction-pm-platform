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
 * Run: node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs
 */
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { TOOLBAR_COMMANDS, TOOLBAR_FAMILIES } from "../../../../apps/web/src/workspace-toolbar-registry.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, "cubi-command-register.tsv");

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
writeFileSync(OUT, [header.join("\t"), ...rows, ...families].join("\n") + "\n", "utf8");
process.stdout.write(`cubi-command-register.tsv: ${rows.length} commands, ${TOOLBAR_FAMILIES.length} families\n`);

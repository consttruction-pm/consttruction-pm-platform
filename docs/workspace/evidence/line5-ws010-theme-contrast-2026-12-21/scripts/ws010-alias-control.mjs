/* Negative control for the premise the fifth repair's painted read rests on.

Scenario 07 grades a token twice: once from the characters the sheet types, once from the value the browser
paints, and it requires the two to agree. That is only a real check while the sheet authors a literal colour.
An aliased token (`--cp-ui-bar: var(--cp-blue)`) splits the two readings somewhere no live browser in this
unit looks, and a colour keyword (`slate`) is a value this walk cannot name at all. This script plants each one
in the real stylesheet, proves the arithmetic gate goes red for it, and puts the sheet back byte-for-byte.

Run it alone: it edits apps/web/styles.css for the length of one run, exactly like ws010-ink-mutants.mjs.
*/
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "..", "..", "..", "..", "..");
const sheet = path.join(repo, "apps/web/styles.css");
const gate = path.join(here, "ws010-colour-check.mjs");
const orig = fs.readFileSync(sheet);
const sha = (bytes) => crypto.createHash("sha256").update(bytes).digest("hex");
const want = sha(orig);

// Named, not assumed: a control that silently runs against the wrong checkout proves nothing about this one.
process.stdout.write(`checkout ${repo}\nsheet ${sha(orig).slice(0, 16)} ${orig.length} bytes\n`);

function run(label) {
  let out = "";
  let code = 0;
  try {
    out = execFileSync(process.execPath, [gate], { cwd: repo, encoding: "utf8" });
  } catch (error) {
    out = (error.stdout || "") + (error.stderr || "");
    code = error.status ?? 1;
  }
  const fails = out.split(/\r?\n/).filter((line) => line.startsWith("FAIL"));
  const arith = (out.match(/ARITH [^\n]*/) || ["no ARITH line"])[0];
  process.stdout.write(`\n[${label}] exit=${code} ${arith}\n`);
  fails.slice(0, 6).forEach((line) => process.stdout.write(`   ${line}\n`));
  if (fails.length > 6) process.stdout.write(`   ...${fails.length - 6} more\n`);
  return { code, fails: fails.length };
}

const clean = run("as shipped");
if (clean.code !== 0 || clean.fails !== 0) {
  process.stdout.write("CONTROL REFUSED: the gate is not green as shipped\n");
  fs.writeFileSync(sheet, orig);
  process.exit(1);
}

/** Replace one unique declaration, prove the bytes moved, grade, restore. */
function plant(needle, replacement, label) {
  const text = orig.toString("utf8");
  const hits = text.split(needle).length - 1;
  if (hits !== 1) {
    process.stdout.write(`CONTROL REFUSED: ${JSON.stringify(needle)} found ${hits} times, not once\n`);
    fs.writeFileSync(sheet, orig);
    process.exit(1);
  }
  fs.writeFileSync(sheet, Buffer.from(text.replace(needle, replacement), "utf8"));
  if (sha(fs.readFileSync(sheet)) === want) {
    process.stdout.write(`CONTROL REFUSED: the ${label} plant never landed\n`);
    process.exit(1);
  }
  const verdict = run(`PLANT ${label}`);
  fs.writeFileSync(sheet, orig);
  return verdict;
}

// The two needles are lifted out of the shipped bytes, not retyped, so a re-worded comment cannot make this
// report a defect the sheet does not carry.
const bar = /(^|\n)(\s*--cp-ui-bar:\s*#[0-9a-f]{3,8};)/.exec(orig.toString("utf8"));
const keyword = /(^|\n)(\s*--cp-ui-milestone:\s*#[0-9a-f]{3,8};)/.exec(orig.toString("utf8"));
if (!bar || !keyword) {
  process.stdout.write("CONTROL REFUSED: neither needle is a hex literal in the shipped sheet\n");
  process.exit(1);
}
const alias = plant(bar[2], bar[2].replace(/#[0-9a-f]{3,8};/, "var(--cp-blue);"), "an aliased bar token");
const named = plant(keyword[2], keyword[2].replace(/#[0-9a-f]{3,8};/, "slate;"), "a colour keyword instead of a hash");

const final = sha(fs.readFileSync(sheet));
process.stdout.write(`\nRESTORED sha-equal=${final === want} (${final.slice(0, 12)})\n`);
if (final !== want) {
  process.stdout.write("REFUSE: sheet not restored byte-identically\n");
  process.exit(1);
}
const fired = alias.fails > 0 && named.fails > 0;
process.stdout.write(
  `alias fails=${alias.fails} keyword fails=${named.fails} -> ${fired ? "NEGATIVE CONTROLS FIRED" : "CONTROL FAILED"}\n`,
);
process.exit(fired ? 0 : 1);

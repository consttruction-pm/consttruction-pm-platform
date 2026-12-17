// Stages the post-landing records and instruments into the evidence bundle so the #2512 landing lives on GitHub and
// not only on this disk. It copies the files, makes each one locate its own repository instead of hardcoding this
// clone's absolute path (a committed instrument that only runs from one checkout is a liability), and refuses if a
// source is missing or a ROOT line was not found to rewrite.
//
// usage: node stage-post-landing.mjs
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";

// git answers only when the caller is inside a working tree, so the module's own location is the fallback: this
// bundle sits five directories under the checkout root, which makes the tools runnable from anywhere.
const ROOT = (() => {
  try { return execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim(); }
  catch { return import.meta.filename.replace(/\\/g, "/").split("/").slice(0, -5).join("/"); }
})();
const BUNDLE = "docs/workspace/evidence/tools005-summary-periods-2026-12-16";
const ABS = '"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"';
const SELF_LOCATING = 'execFileSync("git", ["rev-parse", "--show-toplevel"], { encoding: "utf8" }).trim()';

const copies = [
  ["e2e-tmp/land-proof-2512.json", `${BUNDLE}/land-proof-2512.json`, false],
  ["e2e-tmp/gates/ci-watch-2512d.log", `${BUNDLE}/gates/ci-watch-2512d.log`, false],
  ["e2e-tmp/tools005-post-landing-comment-2512.mjs", `${BUNDLE}/tools/tools005-post-landing-comment.mjs`, true],
  ["e2e-tmp/pr-body-2512-landed.mjs", `${BUNDLE}/tools/tools005-pr-body-landed.mjs`, true],
  ["e2e-tmp/fix-2486-comment-merged.mjs", `${BUNDLE}/tools/tools005-fix-2486-comment-merged.mjs`, false],
  ["e2e-tmp/fix-2512-comment-proof-path.mjs", `${BUNDLE}/tools/tools005-fix-2512-comment-proof-path.mjs`, true],
  ["e2e-tmp/tools005-final-crosscheck.mjs", `${BUNDLE}/tools/tools005-final-crosscheck.mjs`, true],
  ["e2e-tmp/check-shared-file-merge.cjs", `${BUNDLE}/tools/tools005-check-shared-file-merge.cjs`, true],
];

let rewritten = 0;
for (const [src, dst, rewrite] of copies) {
  const from = `${ROOT}/${src}`;
  if (!existsSync(from)) throw new Error(`missing source ${src}`);
  let text = readFileSync(from, "utf8").replace(/\r\n/g, "\n");
  if (rewrite) {
    const hits = text.split(`const ROOT = ${ABS};`).length - 1;
    if (hits !== 1) throw new Error(`${src}: expected exactly one hardcoded ROOT, found ${hits}`);
    text = text.replace(`const ROOT = ${ABS};`, `// The repository is this checkout, not one absolute path baked in at authoring time.\nconst ROOT = ${SELF_LOCATING};`);
    rewritten++;
  }
  const to = `${ROOT}/${dst}`;
  mkdirSync(dirname(to), { recursive: true });
  writeFileSync(to, text, "utf8");
  console.log(`copied ${src} -> ${dst} self_locating=${rewrite}`);
}
console.log(`staged=${copies.length} rewritten=${rewritten}`);

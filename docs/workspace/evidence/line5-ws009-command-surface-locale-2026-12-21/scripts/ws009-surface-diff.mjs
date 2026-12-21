#!/usr/bin/env node
/**
 * ws009-surface-diff.mjs — is the tree a reviewer merges still the tree the witness measured?
 *
 *   node ws009-surface-diff.mjs <witnessed-ref> [ref-to-compare-against, default HEAD]
 *
 * A register row that cites a head has to say something about every commit after it. "apps/web moved zero files" is
 * the cheap version of that sentence and it stops being true the moment main is merged in, which is when it matters.
 * So this script names the surface instead of a directory: the files whose bytes the harness reads or asserts on, and
 * the server that produces the DOM it asserts against. The first group must be identical or the attestation is stale.
 * The second group may move — and when it does, the answer is not an argument, it is the run: the two witnesses'
 * screenshots and recorded scenario payloads either agree or they do not (verdicts.txt section 5).
 *
 * Exit 1 if a MEASURED file differs or if the BUILT tree differs. Exit 0 otherwise, with the SERVED movement printed
 * for the record.
 *
 * The BUILT tier exists because of #2635: it changed apps/web/src/main.ts, which is neither imported by the harness nor
 * named above, and the workflow runs `npm run build` before it boots the preview, so that commit is in the DOM the
 * witness walks. A list of the files someone thought about is not a surface; this tier is the directory the page is
 * composed from.
 */
import { execFileSync } from "node:child_process";

const HARNESS = "command-surface-locale-v26";

/** Files the harness reads, imports, or asserts on through the served DOM. Their bytes are the claim. */
const MEASURED = [
  `apps/web/e2e/${HARNESS}.mjs`,
  "apps/web/e2e/preview-e2e.mjs", // launchChrome / Page / artifactsDir / pinWorkspaceLanguage
  "apps/web/e2e/witness-boot.mjs", // ensurePreview / stampWitnessReport — the report's own shape
  "apps/web/src/workspace-desktop-shell.ts", // menu bar and command surface the scenarios walk
  "apps/web/src/workspace-toolbars.ts", // the toolbar command registry the rail bands are read from
  "apps/web/src/bootstrap-labels.ts", // defect A: the launch dialog's 122 labels
  "apps/web/src/workspace-localization.ts", // the declared locale list
  "apps/web/src/workspace-ui-translations.ts", // the shared sentence table (de, zh route here)
  "apps/web/src/workspace-locale-catalogs.ts", // the six baseline interface catalogs (defect A's source)
  "apps/web/src/workspace-turkish-catalog.ts", // defect B: the Turkish rail-family fallback
  "apps/web/src/workspace-language-switch.ts", // picker, persistence, reload
  "apps/web/src/workspace-model.ts", // WorkspaceLocale and the persona the preview is served as
  "apps/web/src/command-surface-locale-coverage.test.ts", // the counting half of the same claim
  "apps/web/src/bootstrap-labels.test.ts",
  "apps/web/public/styles.css", // direction and skin rules the mirrored frames show
];

/** The server side. Not asserted byte-for-byte, because the witness is what measures it. */
const SERVED = [
  "src/construction_pm/preview/runtime.py", // the process that serves the page the harness drives
  "apps/web/site", // the locale catalog files the resolver loads, whole directory
];

/** What `npm run build` composes into the page the browser renders. Any change here is a different DOM. */
const BUILT = ["apps/web/src", "apps/web/public"];

const [base = "", other = "HEAD"] = process.argv.slice(2);
if (!base) {
  console.log("usage: node ws009-surface-diff.mjs <witnessed-ref> [ref, default HEAD]");
  process.exit(2);
}

const blob = (ref, path) => {
  try {
    return execFileSync("git", ["rev-parse", "--verify", "--quiet", `${ref}:${path}`], { encoding: "utf8" }).trim();
  } catch {
    return null;
  }
};
const cat = (ref, path) => {
  try {
    return execFileSync("git", ["ls-tree", "-r", ref, "--", path], { encoding: "utf8" })
      .split("\n").filter(Boolean).map((l) => l.split("\t")[0].split(/\s+/)[2] + " " + l.split("\t")[1]).sort().join("\n");
  } catch {
    return "";
  }
};

let differ = 0;
const moved = [];
for (const path of MEASURED) {
  const a = blob(base, path), b = blob(other, path);
  if (a === null || b === null) { console.log(`MISSING ${path} (present in ${a ? other : base} only)`); differ += 1; continue; }
  if (a !== b) { console.log(`DIFFERS  ${path}`); differ += 1; } else moved.push(path);
}
console.log(`measured surface: ${moved.length} of ${MEASURED.length} files identical between ${base.slice(0, 9)} and ${other}`);

for (const path of SERVED) {
  const a = cat(base, path), b = cat(other, path);
  console.log(`served ${path}: ${a === b ? "identical" : "MOVED (the run, not this list, is the evidence)"}`);
}

const built = [];
for (const path of BUILT) {
  const out = execFileSync("git", ["diff", "--name-only", base, other, "--", path], { encoding: "utf8" })
    .split("\n").filter(Boolean);
  built.push(...out);
}
console.log(`built surface: ${built.length} file(s) under ${BUILT.join(", ")} differ between ${base.slice(0, 9)} and ${other}`);
for (const f of built.slice(0, 12)) console.log(`  built  ${f}`);
if (built.length > 12) console.log(`  built  … ${built.length - 12} more`);

if (differ || built.length) {
  const why = [differ ? `${differ} measured file(s) are not the bytes the witness exercised` : null,
    built.length ? `${built.length} built module(s) changed what the page is composed from` : null].filter(Boolean).join("; ");
  console.log(`SURFACE REFUSED: ${why} — re-dispatch, do not re-word.`);
  process.exit(1);
}
console.log("SURFACE OK: every file the harness reads or asserts on, and every module the served page is built from, is unchanged since the witnessed head.");

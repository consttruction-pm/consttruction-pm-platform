// Merge-5 leftover: two test comments that name steps which moved.
//
// The renumber pass rewrote `step 55` and `steps 55/56`; it could not see this shape, because the digit sits
// inside an enumeration and its closing parenthesis is on the next comment line:
//
//   # Steps 53 (the external-application dictionary), 54 (the summarization-periods
//   # cell) and 55 (the summary register) also follow.
//
// After merge 5, 54 is the AI coaching-session store, 55 is #2481's summarize-store registers, and this unit's two
// steps are 56 and 57 — so the sentence pointed at the wrong steps, which is the exact defect class
// tools005-step-prose-audit.mjs now gates. Both files were already in this merge's conflict set and already carry
// the pass's digit edits; nothing but this comment changes, and the assertion lists below it are untouched.
//
// usage: node fix-stale-step-prose-merge5.mjs [--check]
import { readFileSync, writeFileSync } from "node:fs";

const FILES = [
  {
    path: "tests/test_migrations_identity_account_columns.py",
    from:
      "            # Steps 53 (the external-application dictionary), 54 (the summarization-periods\n" +
      "            # cell) and 55 (the summary register) also follow.",
    to:
      "            # Steps 53 (the external-application dictionary), 54 (the AI coaching-session\n" +
      "            # store), 55 (the summarize-store registers), 56 (the summarization-periods cell)\n" +
      "            # and 57 (the summary register) also follow.",
  },
  {
    path: "tests/test_migrations_tracking_registers.py",
    from:
      "        # Steps 53 (the external-application dictionary), 54 (the Admin Preferences summarization-periods\n" +
      "        # cell) and 55 (the summary register) also follow.",
    to:
      "        # Steps 53 (the external-application dictionary), 54 (the AI coaching-session store),\n" +
      "        # 55 (the summarize-store registers), 56 (the Admin Preferences summarization-periods\n" +
      "        # cell) and 57 (the summary register) also follow.",
  },
];

let patched = 0;
for (const { path, from, to } of FILES) {
  const raw = readFileSync(path, "utf8");
  const nl = raw.includes("\r\n") ? "\r\n" : "\n";
  const text = raw.replace(/\r\n/g, "\n");
  const n = text.split(from).length - 1;
  if (n !== 1) {
    console.error(`REFUSED ${path}: anchor found ${n}x, expected 1`);
    process.exit(1);
  }
  if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error(`${path}: a conflict marker is present`);
  if (text.includes("the summarize-store registers), 56")) {
    console.log(`${path}: already repaired`);
    continue;
  }
  if (!process.argv.includes("--check")) writeFileSync(path, text.replace(from, to).replace(/\n/g, nl));
  patched += 1;
  console.log(`${process.argv.includes("--check") ? "would patch" : "patched"} ${path} eol=${nl === "\r\n" ? "CRLF" : "LF"}`);
}
console.log(`files_patched=${patched}`);

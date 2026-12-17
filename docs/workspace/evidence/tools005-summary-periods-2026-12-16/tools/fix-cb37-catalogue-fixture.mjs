// Merge-5 repair for a client fixture main landed under this branch.
//
// CB-37 (#2484, eb71f9b38) added apps/web/src/workspace-dialog-open-state.test.ts, whose SUMMARIZE_CATALOGUE
// literal is typed as this unit's SummarizeCatalogue. TOOLS-005 made three fields of that contract required -
// periods (the stored 'Select summarization periods' section), spreads and spreadsTruncated (the bounded spread
// rows the catalogue reads back) - so on the merged tree the fixture no longer satisfies the type and both
// tsc passes go red:
//   src/workspace-dialog-open-state.test.ts(231,7): error TS2739: ... is missing the following properties from
//   type 'SummarizeCatalogue': periods, spreads, spreadsTruncated
//
// Nothing about CB-37's assertion is wrong; the test is about whether a reopened dialog keeps its open state,
// and it never reads these fields. So the repair is additive: the fixture gains an empty view of the register,
// which is exactly what a deployment with no stored periods answers (workspace-summarize.ts:235 makes null the
// honest "no section" case, and the client's tolerant read at workspace-administration.ts:474 says the same).
// The alternative - relaxing this unit's type to optional - would remove a guarantee this unit's own parse and
// render tests assert against, to fix a file that is not this line's to soften.
//
// usage: node fix-cb37-catalogue-fixture.mjs [--check]
import { readFileSync, writeFileSync } from "node:fs";

const P = "apps/web/src/workspace-dialog-open-state.test.ts";
const ANCHOR = `  fields: [],
  unsupported: [],
};
const SUMMARIZE_RESULT: SummarizeRunResult = {`;
const REPAIR = `  fields: [],
  unsupported: [],
  // TOOLS-005 made these three required on SummarizeCatalogue. The fixture is about the dialog's open
  // state and reads none of them, so it carries the empty answer a deployment with no stored periods
  // gives: no section, no spreads, nothing cut off.
  periods: null,
  spreads: [],
  spreadsTruncated: false,
};
const SUMMARIZE_RESULT: SummarizeRunResult = {`;

const raw = readFileSync(P, "utf8");
const nl = raw.includes("\r\n") ? "\r\n" : "\n";
let text = raw.replace(/\r\n/g, "\n");
const n = text.split(ANCHOR).length - 1;
if (n !== 1) {
  console.error(`REFUSED: anchor found ${n}x, expected 1`);
  process.exit(1);
}
if (/^(<<<<<<<|=======|>>>>>>>)/m.test(text)) throw new Error("a marker is present in the file");
console.log(`anchor_unique=yes already_repaired=${text.includes("spreadsTruncated: false")}`);
if (process.argv.includes("--check")) process.exit(0);
text = text.replace(ANCHOR, REPAIR);
writeFileSync(P, text.replace(/\n/g, nl));
console.log(`patched ${P} eol=${nl === "\r\n" ? "CRLF" : "LF"}`);

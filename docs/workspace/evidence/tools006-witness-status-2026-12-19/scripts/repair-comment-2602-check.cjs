// Repairs mk-comment-2602.cjs: its body-encoding check held a literal that the editor mangled into a
// stray 0x1B byte. Replaces that single line with an explicit code-point scan and validates the scan
// against a planted mutant, so the "no U+FFFD" claim in the printed line is a real measurement.
const fs = require("fs");
const p = "C:/Users/SAAM FF/AppData/Roaming/com.qoder.app.stable/remote-control/sessions/ab035c3893eaa42ed689ffd7eed8f502/10aea2de1b73362993a64764/mk-comment-2602.cjs";
const src = fs.readFileSync(p, "utf8");
const nl = src.includes("\r\n") ? "\r\n" : "\n";
const lines = src.split(/\r?\n/);
const idx = lines.findIndex((l) => l.startsWith("const bad = body.includes("));
if (idx === -1) throw new Error("anchor line not found");
console.log("replacing_line=" + (idx + 1));
console.log("old=" + JSON.stringify(lines[idx]));
lines.splice(idx, 1,
  "let replacements = 0;",
  "for (let i = 0; i < body.length; i++) if (body.codePointAt(i) === 0xfffd) replacements++;",
  "const bad = replacements > 0;");
fs.writeFileSync(p, lines.join(nl), "utf8");

// Same scan, exercised: planted mutant must count 1, clean text must count 0.
function countReplacements(s) {
  let n = 0;
  for (let i = 0; i < s.length; i++) if (s.codePointAt(i) === 0xfffd) n++;
  return n;
}
const RECH = String.fromCharCode(0xfffd);
console.log("selftest_planted_counts_one=" + (countReplacements("ok" + RECH + "tail") === 1) +
  " selftest_clean_counts_zero=" + (countReplacements("plain ascii only") === 0));

const after = fs.readFileSync(p, "utf8");
let esc = 0, nul = 0, other = 0;
for (let i = 0; i < after.length; i++) {
  const c = after.codePointAt(i);
  if (c === 27) esc++;
  else if (c === 0) nul++;
  else if (c < 9 || (c > 13 && c < 32)) other++;
}
console.log("repaired_esc=" + esc + " repaired_nul=" + nul + " repaired_other_control=" + other);
console.log("has_scan=" + after.includes("body.codePointAt(i) === 0xfffd"));

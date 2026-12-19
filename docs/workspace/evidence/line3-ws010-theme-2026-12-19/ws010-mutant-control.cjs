// Same control, but keeps the mutant transcript so the failure names can be read instead of guessed.
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const crypto = require("node:crypto");
const SHELL = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003/apps/web/src/workspace-desktop-shell.ts";
const OUT = "C:/Users/SAAM FF/AppData/Roaming/com.qoder.app.stable/remote-control/sessions/ab035c3893eaa42ed689ffd7eed8f502/10aea2de1b73362993a64764/ws010-mutant-run.txt";
const cwd = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003/apps/web";
const sha = (p) => crypto.createHash("sha256").update(fs.readFileSync(p)).digest("hex").slice(0, 16);
const before = sha(SHELL);
const src = fs.readFileSync(SHELL, "utf8");
const needle = 'checked: (state.theme ?? "classic") === "classic"';
if (src.split(needle).length - 1 !== 1) throw new Error("anchor not unique");
fs.writeFileSync(SHELL, src.split(needle).join('checked: true'));
let code = -1, text = "";
try {
  const r = execFileSync(process.execPath, ["./node_modules/tsx/dist/cli.mjs", "--test", "--test-reporter=tap", "src/workspace-desktop-shell.test.ts"], { cwd, encoding: "utf8", maxBuffer: 1 << 24 });
  code = 0; text = r;
} catch (e) { code = e.status === undefined ? -1 : e.status; text = (e.stdout || "") + (e.stderr || ""); }
fs.writeFileSync(SHELL, src);
fs.writeFileSync(OUT, "exit=" + code + "\n" + text);
console.log("exit=" + code + " restored_identical=" + (sha(SHELL) === before));
console.log("not_ok_lines:");
console.log(text.split(/\r?\n/).filter((l) => /^not ok/.test(l)).slice(0, 8).map((l) => "  " + l).join("\n"));
console.log("plan/tally: " + text.split(/\r?\n/).filter((l) => /^# (tests|pass|fail)/.test(l)).join(" | "));

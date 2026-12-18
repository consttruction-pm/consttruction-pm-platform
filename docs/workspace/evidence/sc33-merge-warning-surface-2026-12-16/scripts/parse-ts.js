// SC-33 rehearsal support: parse-only syntax check through the TypeScript the manifest pins.
// argv: node parse-ts.js <path-to-typescript.js> <file...>  ->  JSON [{file, diagnostics:[...]}]
const ts = require(process.argv[2]);
const fs = require("fs");
const out = [];
for (const f of process.argv.slice(3)) {
  const r = ts.transpileModule(fs.readFileSync(f, "utf8"), {
    reportDiagnostics: true,
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
    fileName: f,
  });
  const d = (r.diagnostics || []).map((x) => {
    const pos = x.file && x.start != null ? x.file.getLineAndCharacterOfPosition(x.start) : null;
    return (pos ? "line " + (pos.line + 1) + ": " : "") + ts.flattenDiagnosticMessageText(x.messageText, " ");
  });
  out.push({ file: f, diagnostics: d });
}
process.stdout.write(JSON.stringify(out));

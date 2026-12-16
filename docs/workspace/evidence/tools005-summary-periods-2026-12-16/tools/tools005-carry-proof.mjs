// Decides, by measurement, whether a leg that ran on head A still speaks for head B.
//
// The full python suite is a multi-hour job on this host, and main can move while it runs. Re-running it for
// a documentation-only merge would burn the RAM window for nothing; pretending the result carries without a
// proof would break the attribution rule every other transcript in this bundle follows. So this instrument
// states the condition under which a carry is valid and checks it: every path that differs between the two
// heads must not be opened by anything the leg could load — here, the pytest rootdir's conftest chain and
// every file under tests/ — and the client tree the witness ran must hash identically.
//
// It is run against a planted mismatch first (`--selftest`), because a carry checker that cannot say "no"
// would let any stale number through.
//
// usage: node tools005-carry-proof.mjs <head-before> <head-after> <out-txt> [--selftest]
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";
import { tmpdir } from "node:os";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" });
const CLIENT_ROOTS = ["apps/web/src", "apps/web/styles.css", "apps/web/public", "apps/web/e2e"];
const SUITE_INPUT_ROOTS = ["tests", "conftest.py", "pyproject.toml", "setup.cfg", "pytest.ini", "src"];

function* walk(dir) {
  let entries = [];
  try {
    entries = readdirSync(dir, { withFileTypes: true });
  } catch {
    return;
  }
  for (const e of entries) {
    const p = join(dir, e.name);
    if (e.isDirectory()) {
      if (/(node_modules|\.git|dist|__pycache__|artifacts)/.test(e.name)) continue;
      yield* walk(p);
    } else if (/\.(py|pyi|toml|cfg|ini|md|txt|json)$/.test(e.name)) {
      yield p;
    }
  }
}

/** Does any suite input name this path in a way that would make it read the file? A bare prose mention in a
 *  doc is not a read; the primitives below are the ones that actually open something. */
const OPEN = /(open\(|Path\(["']|read_text|read_bytes|\.exists\(\)|is_file\(|glob\(|rglob\(|os\.path\.join|joinpath|getcwd|abspath|realpath)/;
function readersOf(target, inputs) {
  const hits = [];
  const parts = target.split("/");
  const needle = parts.slice(-2).join("/").toLowerCase();
  const base = parts.slice(-1)[0].toLowerCase();
  for (const f of inputs) {
    let text;
    try {
      text = readFileSync(f, "utf8");
    } catch {
      continue;
    }
    for (const raw of text.split(/\r?\n/)) {
      const line = raw.toLowerCase();
      if (!line.includes(needle) && !(needle.length > 12 && line.includes(base))) continue;
      hits.push({ where: relative(ROOT, f).replace(/\\/g, "/"), line: raw.trim().slice(0, 160), opens: OPEN.test(raw) });
    }
  }
  return hits;
}

const selftest = process.argv.includes("--selftest");
if (selftest) {
  const dir = mkdtempSync(join(tmpdir(), "carry-selftest-"));
  const fake = join(dir, "docs", "deploy", "PRODUCTION_VERCEL.md");
  mkdirSync(join(dir, "docs", "deploy"), { recursive: true });
  writeFileSync(fake, "X");
  const reader = join(dir, "reads_test.py");
  writeFileSync(reader, `DOC = Path("docs/deploy/PRODUCTION_VERCEL.md")\nprint(DOC.read_text())\n`);
  const mentioner = join(dir, "mentions_test.py");
  writeFileSync(mentioner, `# the /login no-store HIT is recorded in docs/deploy/PRODUCTION_VERCEL.md by hand\n`);
  const r = readersOf("docs/deploy/PRODUCTION_VERCEL.md", [reader]);
  const m = readersOf("docs/deploy/PRODUCTION_VERCEL.md", [mentioner]);
  const rOpen = r.filter((h) => h.opens).length;
  const mOpen = m.filter((h) => h.opens).length;
  console.log(`selftest: real_read_opens=${rOpen} prose_mention_opens=${mOpen}`);
  if (rOpen === 0 || mOpen !== 0) {
    console.error("SELFTEST RED: the classifier cannot tell a read from a mention, so a carry verdict means nothing");
    process.exit(1);
  }
  console.log("SELFTEST GREEN: planted read caught, planted prose mention not");
  process.exit(0);
}

const suiteInputs = [];
for (const r of SUITE_INPUT_ROOTS) {
  const p = join(ROOT, r);
  if (statSync(p, { throwIfNoEntry: false })?.isDirectory()) suiteInputs.push(...walk(p));
  else if (statSync(p, { throwIfNoEntry: false })?.isFile()) suiteInputs.push(p);
}
const clientInputs = [...walk(join(ROOT, "apps/web/src")), ...walk(join(ROOT, "apps/web/e2e"))];

const [before, after, outPath] = process.argv.slice(2).filter((a) => a !== "--selftest");
if (!before || !after || !outPath) throw new Error("need <head-before> <head-after> <out-txt>");

const changed = git(["diff", "--name-only", before, after]).split(/\r?\n/).filter(Boolean);
const rows = [];
let blocking = 0;
for (const p of changed) {
  const sHits = readersOf(p, suiteInputs);
  const sOpens = sHits.filter((h) => h.opens);
  const cHits = readersOf(p, clientInputs);
  const cOpens = cHits.filter((h) => h.opens);
  if (sOpens.length || cOpens.length) blocking += 1;
  rows.push({
    path: p,
    suite_reads: sOpens.length,
    suite_mentions: sHits.length - sOpens.length,
    client_reads: cOpens.length,
    client_mentions: cHits.length - cOpens.length,
    read_evidence: [...sOpens, ...cOpens].slice(0, 4).map((h) => `${h.where}: ${h.line}`),
  });
}

const clientTree = (ref) =>
  git(["rev-parse", `${ref}:${CLIENT_ROOTS[0]}`]).trim();
const clientSame = CLIENT_ROOTS.every((p) => {
  try {
    return git(["rev-parse", `${before}:${p}`]).trim() === git(["rev-parse", `${after}:${p}`]).trim();
  } catch {
    return false;
  }
});
const codeSame =
  git(["diff", "--name-only", before, after, "--", "apps", "src", "tests", "tools", "package.json", "tsconfig.json"]).split(/\r?\n/).filter(Boolean).length === 0;

const verdict = blocking === 0 && codeSame ? "CARRY_ALLOWED" : "CARRY_REFUSED";
const lines = [
  `=== carry proof ${before.slice(0, 9)} -> ${after.slice(0, 9)} measured ${new Date().toISOString()} ===`,
  `before_full=${git(["rev-parse", before]).trim()}`,
  `after_full=${git(["rev-parse", after]).trim()}`,
  `after_tree=${git(["rev-parse", `${after}^{tree}`]).trim()}`,
  `paths_changed=${changed.length}`,
  changed.map((p) => `  changed ${p}`).join("\r\n"),
  rows.map((r) => `  ${r.path}: suite_reads=${r.suite_reads} suite_mentions=${r.suite_mentions} client_reads=${r.client_reads} client_mentions=${r.client_reads ? r.client_mentions : 0}`).join("\r\n"),
  ...rows.flatMap((r) => r.read_evidence.map((e) => `    READ ${e}`)),
  `code_or_test_paths_changed=${changed.filter((p) => /^(apps|src|tests|tools)\//.test(p) || /^(package\.json|tsconfig\.json)$/.test(p)).length}`,
  "classifier_scope=the read test matches path literals, so it is decisive for data files a leg would open by" +
    " name; a python module reached by `import` is caught by code_or_test_paths_changed, not by the literal" +
    " match, and a CARRY_ALLOWED verdict therefore rests on no code, test or client path having changed at all",
  `client_tree_before=${clientTree(before)} client_tree_after=${clientTree(after)} client_identical=${clientSame}`,
  `verdict=${verdict}`,
  verdict === "CARRY_ALLOWED"
    ? "why: nothing the leg's runner could load opens any path that differs between the two heads, and no" +
      " code, test, or client path changed at all — the leg's numbers describe the later tree as exactly as" +
      " they describe the earlier one"
    : "why refused: at least one changed path is opened by a leg input, so the leg must be re-run",
  "",
].join("\r\n");
writeFileSync(join(ROOT, outPath), lines);
console.log(`paths=${changed.length} blocking=${blocking} code_same=${codeSame} client_identical=${clientSame} verdict=${verdict} -> ${outPath}`);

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
import { isAbsolute, join, relative, resolve } from "node:path";
import { tmpdir } from "node:os";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
// The legs pass an absolute $GATES path, so joining it onto ROOT wrote the transcript to a doubled path and the
// first merge-5 run died with ENOENT at the last line, after its scan. Absolute arguments are used as given.
const outTarget = (p) => (isAbsolute(p) ? p : resolve(ROOT, p));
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
 *  doc is not a read; the primitives below are the ones that actually open something.
 *
 *  The corpus is loaded and lower-cased ONCE per input set, not once per changed path. The first two merge-4
 *  runs of this instrument were stopped by the tool harness at its wall-clock cap (25 and 28 minutes) with the
 *  transcript unwritten, and the cost was not the verdict: the old readersOf re-opened every input file for
 *  every changed path, so a merge that moved 61 paths asked for 61 x 2,068 = 126k file opens on a 2-core host.
 *  The predicate tested here is byte-for-byte the same one (`line.includes(needle)`, plus the base-name catch
 *  for needles longer than 12 characters); only the I/O moved out of the inner loop. */
const OPEN = /(open\(|Path\(["']|read_text|read_bytes|\.exists\(\)|is_file\(|glob\(|rglob\(|os\.path\.join|joinpath|getcwd|abspath|realpath)/;
function loadCorpus(files) {
  const corpus = [];
  for (const f of files) {
    let text;
    try {
      text = readFileSync(f, "utf8");
    } catch {
      continue;
    }
    const lines = text.split(/\r?\n/);
    corpus.push({ where: relative(ROOT, f).replace(/\\/g, "/"), lines, lower: lines.map((l) => l.toLowerCase()) });
  }
  return corpus;
}
function readersOf(target, corpus) {
  const hits = [];
  const parts = target.split("/");
  const needle = parts.slice(-2).join("/").toLowerCase();
  const base = parts.slice(-1)[0].toLowerCase();
  for (const entry of corpus) {
    const { lines, lower } = entry;
    for (let i = 0; i < lower.length; i += 1) {
      const line = lower[i];
      if (!line.includes(needle) && !(needle.length > 12 && line.includes(base))) continue;
      hits.push({ where: entry.where, line: lines[i].trim().slice(0, 160), opens: OPEN.test(lines[i]) });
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
  const r = readersOf("docs/deploy/PRODUCTION_VERCEL.md", loadCorpus([reader]));
  const m = readersOf("docs/deploy/PRODUCTION_VERCEL.md", loadCorpus([mentioner]));
  const rOpen = r.filter((h) => h.opens).length;
  const mOpen = m.filter((h) => h.opens).length;
  console.log(`selftest: real_read_opens=${rOpen} prose_mention_opens=${mOpen}`);
  if (rOpen === 0 || mOpen !== 0) {
    console.error("SELFTEST RED: the classifier cannot tell a read from a mention, so a carry verdict means nothing");
    process.exit(1);
  }
  // The second half is the crash the merge-5 leg hit: a leg passes an absolute $GATES path, and the writer used to
  // join that onto ROOT, so the scan ran to completion and then died with ENOENT on a doubled path. The guard plants
  // both shapes and refuses a run where either lands anywhere but exactly where the caller asked.
  const abs = join(dir, "sub", "abs-carry.txt");
  const relFromRoot = relative(ROOT, join(dir, "sub", "rel-carry.txt")).replace(/\\/g, "/");
  const gotAbs = outTarget(abs);
  const gotRel = outTarget(relFromRoot);
  console.log(`selftest_paths: absolute_kept=${gotAbs === abs} relative_resolved_to_root=${gotRel === resolve(ROOT, relFromRoot)}`);
  if (gotAbs !== abs || gotRel !== resolve(ROOT, relFromRoot)) {
    console.error(`SELFTEST RED: outTarget moved the transcript (asked ${abs}, got ${gotAbs})`);
    process.exit(1);
  }
  console.log("SELFTEST GREEN: planted read caught, planted prose mention not, both path shapes land where asked");
  process.exit(0);
}

const t0 = Date.now();
const suiteFiles = [];
for (const r of SUITE_INPUT_ROOTS) {
  const p = join(ROOT, r);
  if (statSync(p, { throwIfNoEntry: false })?.isDirectory()) suiteFiles.push(...walk(p));
  else if (statSync(p, { throwIfNoEntry: false })?.isFile()) suiteFiles.push(p);
}
const clientFiles = [...walk(join(ROOT, "apps/web/src")), ...walk(join(ROOT, "apps/web/e2e"))];
const suiteCorpus = loadCorpus(suiteFiles);
const clientCorpus = loadCorpus(clientFiles);
const corpusSeconds = ((Date.now() - t0) / 1000).toFixed(1);

const [before, after, outPath] = process.argv.slice(2).filter((a) => a !== "--selftest");
if (!before || !after || !outPath) throw new Error("need <head-before> <head-after> <out-txt>");

const tScan = Date.now();
const changed = git(["diff", "--name-only", before, after]).split(/\r?\n/).filter(Boolean);
const rows = [];
let blocking = 0;
for (const p of changed) {
  const sHits = readersOf(p, suiteCorpus);
  const sOpens = sHits.filter((h) => h.opens);
  const cHits = readersOf(p, clientCorpus);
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
  `instrument=revision 3, corpus read once instead of once per changed path and an absolute output path honoured`,
  `corpus_files=${suiteCorpus.length}+${clientCorpus.length} corpus_load_seconds=${corpusSeconds} scan_seconds=${((Date.now() - tScan) / 1000).toFixed(1)}`,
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
writeFileSync(outTarget(outPath), lines);
console.log(`paths=${changed.length} blocking=${blocking} code_same=${codeSame} client_identical=${clientSame} verdict=${verdict} -> ${outPath}`);

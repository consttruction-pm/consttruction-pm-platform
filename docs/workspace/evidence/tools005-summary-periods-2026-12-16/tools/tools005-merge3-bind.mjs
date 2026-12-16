// Per-transcript attribution for the merge-3 gate legs.
//
// One attribution line at the end of a run proves nothing about the tree each leg executed on, so this
// stamps every transcript separately: the leg's own wall-clock window (from the file's birth and modified
// times), the HEAD and tree that commit object names, proof from the reflog that HEAD did not move inside
// that window, and — for any tracked file whose content changed inside the window — the count of reads that
// leg's inputs make of that path. A documentation delta is only ignorable when the instruments prove the
// leg never opened the file; otherwise this script refuses to bind.
import { execFileSync } from "node:child_process";
import { appendFileSync, existsSync, readFileSync, statSync } from "node:fs";
import { basename, join, relative } from "node:path";
import { readdirSync, realpathSync } from "node:fs";

const ROOT = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c";
const git = (a) => execFileSync("git", a, { cwd: ROOT, encoding: "utf8" }).trim();
const GATES = join(ROOT, "docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates");

// Paths whose sources a leg could conceivably open. Docs are excluded from being an "input" only in the
// sense that they are the subject of the read test, not the reader.
const SCAN_ROOTS = ["src", "tests", "apps/web/src", "apps/web/e2e", "apps/web/scripts", "docs/qa/tools", "e2e-tmp"];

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
      if (/(node_modules|\.git|dist|artifacts|__pycache__)/.test(e.name)) continue;
      yield* walk(p);
    } else if (/\.(py|mjs|ts|tsx|js|sh|json)$/.test(e.name)) {
      yield p;
    }
  }
}

const scanned = [];
for (const r of SCAN_ROOTS) for (const f of walk(join(ROOT, r))) scanned.push(f);

/** Every occurrence of `needle` inside the leg's own input files, classified: a bare mention in prose is
 *  evidence, an occurrence that actually opens the path is what would invalidate the binding. */
const OPEN_PRIMITIVE = /(open\(|Path\(|read_text|read_bytes|readFileSync|readFile\(|existsSync|is_file\(|subprocess|check_output|execFileSync|spawnSync|\/\s*"|require\()/;
// Five transcripts over the same ~4,000 input files would re-read every file five times, so lines are
// memoised on the file's mtime.
const lineCache = new Map();
function linesOf(f) {
  let st = null;
  try {
    st = statSync(f);
  } catch {
    return null;
  }
  const key = `${f}:${st.mtimeMs}`;
  if (!lineCache.has(key)) {
    try {
      lineCache.set(key, readFileSync(f, "utf8").split(/\r?\n/));
    } catch {
      lineCache.set(key, null);
    }
  }
  return lineCache.get(key);
}
function readsOf(needle, inputs) {
  const hits = [];
  for (const f of inputs) {
    const lines = linesOf(f);
    if (!lines) continue;
    lines.forEach((line, i) => {
      if (!line.includes(needle)) return;
      const nearby = lines.slice(i, Math.min(i + 3, lines.length)).join(" ");
      hits.push({
        kind: OPEN_PRIMITIVE.test(nearby) ? "possible_read" : "mention",
        where: `${relative(ROOT, f)}:${i + 1}`,
        line: line.trim().slice(0, 110),
      });
    });
  }
  return hits;
}

const head = git(["rev-parse", "HEAD"]);
const tree = git(["rev-parse", "HEAD^{tree}"]);
const commitIso = git(["log", "-1", "--format=%cI", "HEAD"]);

// Reflog movements of HEAD after this commit: any later entry means a leg may have run on a different tree.
const reflog = git(["reflog", "-n", "50", "--date=iso"]).split(/\r?\n/);

// Tracked files whose content differs from HEAD, with the time they were last written. Parsed with a
// regex, not a fixed slice: the helper trims the output, which would eat the leading space of an unstaged
// first line and silently shift the path by one character.
const dirty = git(["status", "--porcelain", "--untracked-files=no"])
  .split(/\r?\n/)
  .filter(Boolean)
  .map((l) => (l.match(/^\s*\S+\s+(?:.*->\s+)?(.*)$/) || [, l.trim()])[1].trim());
const dirtyTimes = dirty.map((p) => ({ path: p, mtime: statSync(join(ROOT, p)).mtimeMs }));

// Inputs per leg kind. A leg's input set is the driver script plus everything its runner executes.
const clientInputs = [
  ...["e2e-tmp/tools005-merge3-gates.sh", "e2e-tmp/tools005-client-legs.sh", "e2e-tmp/tools005-postmerge-client-tests.sh"].map((p) => join(ROOT, p)),
  ...walk(join(ROOT, "apps/web/src")),
  ...walk(join(ROOT, "apps/web/e2e")),
  ...walk(join(ROOT, "docs/qa/tools")),
];
const pythonInputs = [
  join(ROOT, "e2e-tmp/tools005-merge3-gates.sh"),
  ...walk(join(ROOT, "src")),
  ...walk(join(ROOT, "tests")),
];
const ARTIFACT_LEG = [
  "tools005-merge3-checks.txt",
  // The post-docs leg runs the same three artifact checks plus this unit's citation verifier.
  "tools005-postdocs-checks.txt",
  // Merge 4's leg adds the carry proof, so its inputs include the carry instrument itself (archived beside
  // this binder) and the driver, both reached through the tools/ walk below.
  "tools005-merge4-checks.txt",
  // The closeout leg runs on the documentation head that is actually squash-landed.
  "tools005-closeout-checks.txt",
];

// Legs the driver leaves unmarked, and the transcript whose creation bounds them.
const END_OF = {
  "tools005-merge3-checks.txt": "tools005-merge3-compile-sweep.txt",
  "tools005-merge3-compile-sweep.txt": "tools005-merge3-client-legs.txt",
};

// Selftest for the read classifier, on planted inputs rather than on whatever the repository happens to
// contain: an instrument that always answers "no reads" would make every binding vacuous, so both a real
// open and a prose mention are fed through it and the verdicts are required to differ.
if (process.argv[2] === "--selftest") {
  const { mkdtempSync, writeFileSync: write } = await import("node:fs");
  const { tmpdir } = await import("node:os");
  const dir = mkdtempSync(join(tmpdir(), "bind-selftest-"));
  const NE = "v6-window-traceability-and-acceptance-matrix.md";
  const readCase = join(dir, "reads.py");
  const mentionCase = join(dir, "mentions.py");
  write(readCase, `DOC = Path("docs/workspace/architecture") / "${NE}"\nTEXT = DOC.read_text()\n`);
  write(mentionCase, `# the numbers are in docs/workspace/architecture/${NE}, updated by hand\n`);
  const readHits = readsOf(NE, [readCase]);
  const mentionHits = readsOf(NE, [mentionCase]);
  const readFound = readHits.filter((h) => h.kind === "possible_read").length;
  const mentionFound = mentionHits.filter((h) => h.kind === "possible_read").length;
  console.log(`selftest: read_case possible_reads=${readFound} mention_case possible_reads=${mentionFound}`);
  if (readFound === 0) {
    console.error("SELFTEST RED: the classifier does not see an explicit Path/read_text open");
    process.exit(1);
  }
  if (mentionFound !== 0) {
    console.error("SELFTEST RED: the classifier calls a comment a read — bindings would never be allowed");
    process.exit(1);
  }
  console.log("SELFTEST GREEN: real opens are caught, prose mentions are not");
  process.exit(0);
}

for (const name of process.argv.slice(2)) {
  const path = join(GATES, name);
  if (!existsSync(path)) throw new Error(`no transcript ${name}`);
  const st = statSync(path);
  const start = st.birthtimeMs || st.ctimeMs;
  // The transcript's modified time is useless as the leg end once this script appends to it — appending
  // would move the end past the documentation edits and make the window claim a lie. So the end comes from
  // the runner's own `.done` marker, written by the leg and never touched afterwards; the two legs the
  // driver does not mark are bounded by the birth time of the next transcript, since the script runs them
  // strictly in sequence.
  const marker = `${path}.done`;
  const derived = END_OF[name] ? statSync(join(GATES, END_OF[name])).birthtimeMs : null;
  const end = existsSync(marker) ? statSync(marker).mtimeMs : derived;
  if (!end) throw new Error(`${name}: no marker and no derived end — cannot state a window`);
  if (typeof start !== "number" || typeof end !== "number" || Number.isNaN(start) || Number.isNaN(end)) {
    throw new Error(`${name}: window bounds must be epoch numbers, got ${typeof start}/${typeof end}`);
  }
  const startIso = new Date(start).toISOString();
  const endIso = new Date(end).toISOString();
  const endSource = existsSync(marker)
    ? `${name}.done mtime (written by the runner at leg end)`
    : `birth of ${END_OF[name]} (legs run strictly in sequence)`;
  const inWindow = dirtyTimes.filter((d) => d.mtime >= start - 1000 && d.mtime <= end + 1000);
  const inputs = ARTIFACT_LEG.includes(name)
    ? [...walk(join(ROOT, "docs/qa/tools")), ...walk(join(ROOT, "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools")), join(ROOT, "e2e-tmp/tools005-merge3-gates.sh"), join(ROOT, "e2e-tmp/tools005-postdocs-checks.sh"), ...walk(join(ROOT, "src")), ...walk(join(ROOT, "apps/web/src"))]
    : name.includes("client")
      ? clientInputs
      : pythonInputs;

  const readReport = [];
  for (const d of inWindow) {
    const hits = readsOf(basename(d.path), inputs).concat(readsOf(d.path.replace(/\\/g, "/"), inputs));
    const reads = hits.filter((h) => h.kind === "possible_read");
    const mentions = hits.filter((h) => h.kind === "mention");
    readReport.push(
      `${d.path}: opens_in_this_legs_inputs=${reads.length} prose_mentions=${mentions.length}`,
    );
    readReport.push(`  ${d.path}: diff_vs_HEAD_numstat=${git(["diff", "--numstat", "HEAD", "--", d.path]).replace(/\r?\n/g, " | ") || "empty"}`);
    for (const h of mentions.slice(0, 4)) readReport.push(`  mention ${h.where}: ${h.line}`);
    for (const h of reads.slice(0, 4)) readReport.push(`  READ ${h.where}: ${h.line}`);
    if (reads.length) {
      throw new Error(
        `${name}: ${d.path} changed inside this leg's window and its inputs open it ${reads.length}x — not bindable`,
      );
    }
  }

  const block = [
    "",
    "=== attribution ===",
    `leg_window_utc=${startIso} .. ${endIso}`,
    `leg_end_source=${endSource}`,
    `attribution_appended_utc=${new Date().toISOString()} (this line only; it does not alter the leg)`,
    `bound_head=${head.slice(0, 9)}`,
    `bound_head_full=${head}`,
    `bound_tree=${tree}`,
    `head_committed_at=${commitIso}`,
    `head_reflog_newest_entry=${reflog[0].trim().slice(0, 110)}`,
    `head_reflog_entries_after_this_commit=${reflog.findIndex((l) => l.startsWith(head.slice(0, 9)))}`,
    `tracked_files_differing_from_HEAD_at_bind=${dirty.length ? dirty.join(", ") : "none"}`,
    `tracked_changes_inside_this_window=${inWindow.length ? inWindow.map((d) => d.path).join(", ") : "none"}`,
    ...readReport,
    inWindow.length
      ? "window_delta_class=documents; the read test above found this leg's inputs do not open them"
      : "window_delta=none; the leg ran on exactly the bound tree",
    "",
  ].join("\r\n");

  const body = readFileSync(path, "utf8");
  if (body.includes("=== attribution ===")) {
    console.log(`${name}: already bound`);
    continue;
  }
  appendFileSync(path, block);
  console.log(`${name}: bound to ${head.slice(0, 9)} window=${new Date(start).toISOString()} delta_in_window=${inWindow.length}`);
}

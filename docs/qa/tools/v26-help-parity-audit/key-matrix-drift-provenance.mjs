#!/usr/bin/env node
/*
 * key-matrix-drift-provenance.mjs - CB-65b
 *
 * Derives `key-matrix-overrides.tsv` from git history instead of from someone's notes.
 *
 * The keyboard register and the generator that is supposed to emit it drifted apart in both directions: units
 * corrected the committed `.tsv` by hand after their witness (newer than any stage JSON), and units edited
 * `ROW_DISPOSITIONS` without regenerating the artefact (`3cbc94f79` marked ENG-KEY-K037 VERIFIED in the tool on
 * 2026-12-18 while the register still said BLOCKED). Deciding which side wins per cell needs three facts, all of
 * them in history: which commit wrote the committed row, which commit last wrote that row's disposition in the
 * tool, and whether the difference is only a source line number the tool reads live. This tool collects the facts,
 * prints the decision table, and with `--emit` writes the override file. `--verify` fails when the tracked file is
 * not what the history implies, so the carried prose stays derived from evidence instead of becoming a fourth
 * hand-maintained copy of the register.
 *
 * KB-07 made the attribution per cell, because the row was the wrong unit. A register row is one TSV line, so
 * blaming the line credits every cell on it to whichever commit last rewrote any of them: repairing one sentence
 * in ENG-KEY-K037's `divergence` re-labelled that row's five never-edited cells from `057f49c20` to the branch
 * head, and `--verify` called the file correct. That false attribution is why every register landing on this line
 * since `#2775` needed a follow-up re-emit (CB-66d, KB-04b, CB-69g, KB-06f): a squash-merge rewrites the branch
 * commit, and thirty-odd cells end up naming a commit main never received through no fault of their own. So
 * `source_commit` now answers "which commit put this text here" - the oldest writer of the newest run that still
 * carries it - while the carry/refresh decision keeps asking "which commit last rewrote this line", because it
 * weighs the artefact against the tool's disposition for that row. Those were always different questions; only
 * the second was ever row-shaped. `--verify` checks the first one too, as PROVENANCE_NOT_INTRODUCED.
 *
 * ADM-004q found the case where the row-shaped question has no answer at all. A branch that carries main's register
 * by merging it column-wise leaves rows no single patch prints - main wrote some of their columns, the branch others,
 * and the merge commit shows no patch under `git show`. "Which commit last rewrote this line" then returns nothing,
 * and the old rule read that silence as the generator's own text, so `--emit` dropped two of ENG-KEY-K134's cells and
 * the register would have landed with main's adjudication replaced by an older reading of the same row. Where the row
 * has no writer the decision now asks the cell question instead, and carries the artefact: the newer-side rule that
 * still governs a row with a writer cannot be run here, because the only row-shaped evidence a merge leaves is the
 * disposition block, and a block is not a cell - the edit that re-dated K134's block rewrote its `cite:` line while
 * the cell the rule dropped was main's 794-character `actual` witness, so one cell's staleness was being read as
 * seven cells' re-earning. A cell no patch wrote either still refreshes, which is what the clause replaced.
 *
 *   node key-matrix-drift-provenance.mjs            # the decision table on stdout
 *   node key-matrix-drift-provenance.mjs --emit     # rewrite key-matrix-overrides.tsv from history
 *   node key-matrix-drift-provenance.mjs --verify   # exit 1 when the tracked file disagrees
 */
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";

const HERE = dirname(fileURLToPath(import.meta.url));
// HERE is docs/qa/tools/v26-help-parity-audit, four levels below the repository root.
const REPO = resolve(HERE, "..", "..", "..", "..");
const TOOL = "docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs";
const MATRIX = "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv";
const OUT = "docs/qa/tools/v26-help-parity-audit/key-matrix-overrides.tsv";
const ARGS = process.argv.slice(2);
const UNKNOWN = ARGS.find((a) => a !== "--emit" && a !== "--verify");
if (UNKNOWN) {
  console.error("PROVENANCE_ERROR unknown_argument " + UNKNOWN + " - accepts --emit or --verify, or nothing");
  process.exit(2);
}
if (ARGS.includes("--emit") && ARGS.includes("--verify")) {
  console.error("PROVENANCE_ERROR emit_and_verify - pick one");
  process.exit(2);
}

const git = (args) => execFileSync("git", ["-C", REPO, ...args],
  { encoding: "utf8", maxBuffer: 64 << 20 });
// A probe that asks whether something is true must not print the reason it is false. `execFileSync` sends a child's
// stderr to this process unless told otherwise, so a plain `git cat-file -e` on a planted sha leaks
// `fatal: Not a valid object name …` into the audit's own report, where a reader cannot tell it from the tool failing.
const gitQuiet = (args) => {
  try {
    execFileSync("git", ["-C", REPO, ...args], { stdio: ["ignore", "ignore", "ignore"], maxBuffer: 64 << 20 });
    return true;
  } catch { return false; }
};
const plain = (p) => readFileSync(p, "utf8").replace(/\r\n/g, "\n");
const short = (s) => createHash("sha1").update(s).digest("hex").slice(0, 12);
const fail = (msg) => { console.error(msg); process.exit(1); };

// outside the repository: an instrument that dirties the tree it inspects is the mistake CB-65a was filed for.
const tmp = mkdtempSync(join(tmpdir(), "key-matrix-provenance-"));
try {
  // 1. regenerate into a throwaway directory - the same clean-checkout read the CI leg performs.
  execFileSync(process.execPath, [join(REPO, TOOL)], { cwd: REPO, encoding: "utf8", maxBuffer: 64 << 20,
    env: { ...process.env, KEY_MATRIX_OUT_DIR: tmp, KEY_MATRIX_NO_OVERRIDES: "1" } });
  console.log("HEAD " + git(["rev-parse", "--short", "HEAD"]).trim() + " regenerated into a temporary directory");

  // HEAD's artefact, not the worktree's: the carry commit itself rewrites rows, so blaming against a dirty
  // tree would credit this unit with prose it only moved.
  const TAB = "\t";
  const atHead = git(["show", "HEAD:" + MATRIX]);
  const table = (t) => {
    const map = new Map();
    for (const line of t.split("\n")) if (line.startsWith("ENG-KEY-")) { const f = line.split("\t"); map.set(f[0], f); }
    return map;
  };
  const cols = atHead.split("\n").find((l) => l.startsWith("row_id")).split("\t");
  const committed = table(atHead);
  // The patch lines are whole rows, so a row must round-trip through split/join for that comparison to mean
  // anything: true only while no cell carries a tab, which is what the generator's own sanitizer guarantees.
  for (const [id, f] of committed) if (f.length !== cols.length) {
    fail("PROVENANCE_ERROR ragged_row " + id + " has " + f.length + " cells, the header has " + cols.length);
  }
  const generated = table(plain(join(tmp, "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv")));
  if (committed.size !== generated.size) fail("PROVENANCE_ERROR row_count committed=" + committed.size + " generated=" + generated.size);

  const drift = [];
  for (const [id, row] of committed) {
    const g = generated.get(id);
    if (!g) fail("PROVENANCE_ERROR missing_in_generated " + id);
    for (let j = 0; j < cols.length; j += 1) {
      const x = row[j] ?? "";
      const y = g[j] ?? "";
      if (x !== y) drift.push({ id, col: cols[j], committed: x, generated: y });
    }
  }

  // 2. Two questions over one walk. `rowTouched` is the newest commit whose patch rewrote the whole committed line
  // - the row-level fact the carry/refresh decision needs, unchanged from CB-65b. `cellIntro` is per cell: the
  // oldest writer in the newest run that still carries the committed text, which is the commit that introduced it.
  // A commit that touches the row with different text ends that cell's walk, so the cell is credited to a commit
  // whose own patch proves it wrote that text, and not to a neighbour's edit on the same line.
  const rowTouched = new Map();
  const cellIntro = new Map();
  const states = drift.map((d) => ({ ...d, j: cols.indexOf(d.col), candidate: null, done: false }));
  const undecided = new Map();
  for (const st of states) undecided.set(st.id, (undecided.get(st.id) ?? 0) + 1);
  for (const c of git(["log", "--format=%H%x09%ad%x09%s", "--date=short", "--", MATRIX]).trim().split("\n")) {
    if (!undecided.size) break;
    const [sha, date, subject] = c.split("\t");
    const rec = { sha: sha.slice(0, 9), date, subject };
    for (const line of git(["show", "-m", "--first-parent", "--pretty=format:", "--unified=0", sha, "--", MATRIX])
      .split("\n")) {
      if (!line.startsWith("+")) continue;
      const body = line.slice(1).replace(/\r$/, "");
      const f = body.split("\t");
      const id = f[0];
      const cells = committed.get(id);
      if (!cells || f.length !== cols.length || !undecided.has(id)) continue;
      if (!rowTouched.has(id) && body === cells.join(TAB)) rowTouched.set(id, rec);
      for (const st of states) {
        if (st.id !== id || st.done) continue;
        if (f[st.j] === st.committed) st.candidate = rec;
        else {
          st.done = true;
          undecided.set(id, undecided.get(id) - 1);
          if (!undecided.get(id)) undecided.delete(id);
        }
      }
    }
  }
  for (const st of states) cellIntro.set(st.id + "|" + st.col, st.candidate ?? rowTouched.get(st.id) ?? null);
  for (const id of new Set(drift.map((d) => d.id))) if (!rowTouched.has(id)) {
    console.log("note: " + id + " is not in any patch line as committed - its columns arrived from different sides "
      + "of a merge, so the row-level walk has no writer to name; the per-cell introducer decides those cells");
  }

  // 3. when was that row's disposition last written in the committed tool blob?
  // HEAD's blob, not the worktree's: the spans below index into `git blame HEAD`, and the two files differ by
  // everything this unit added to the generator.
  const blob = git(["show", "HEAD:" + TOOL]).replace(/\r\n/g, "\n").split("\n");
  const starts = [];
  blob.forEach((l, i) => { const m = /^\s*\["(K\d+)", \{/.exec(l); if (m) starts.push({ key: m[1], line: i + 1 }); });
  const timeBySha = new Map();
  const shaAt = new Map();
  let cur = "";
  for (const l of git(["blame", "--line-porcelain", "HEAD", "--", TOOL]).split("\n")) {
    const h = /^([0-9a-f]{40}) (\d+) (\d+) (\d+)$/.exec(l);
    if (h) {
      cur = h[1].slice(0, 9);
      shaAt.set(Number(h[3]), cur);
      continue;
    }
    const t = /^committer-time (\d+)$/.exec(l);
    if (t && cur && !timeBySha.has(cur)) timeBySha.set(cur, Number(t[1]));
  }
  const toolSide = new Map();
  starts.forEach((e, n) => {
    const end = n + 1 < starts.length ? starts[n + 1].line - 1 : e.line + 40;
    let best = 0;
    let bestSha = "";
    for (let i = e.line; i <= end; i += 1) {
      const sha = shaAt.get(i);
      const ts = sha ? timeBySha.get(sha) : 0;
      if (ts && ts > best) { best = ts; bestSha = sha; }
    }
    if (best) toolSide.set(e.key, { sha: bestSha, date: new Date(best * 1000).toISOString().slice(0, 10) });
  });

  // 4. per cell, the newer side is the record.
  const LINE_RE = /(?:\.ts|\.tsx|\.mjs|\.json|\.md|pages\.txt):\d+|:\d+(?=[),\s]|$)/g;
  const canon = (s) => s.replace(LINE_RE, ":N");
  const rows = drift.map((d) => {
    const key = d.id.replace(/^ENG-KEY-/, "");
    const b = rowTouched.get(d.id);
    const ic = cellIntro.get(d.id + "|" + d.col);
    const t = toolSide.get(key);
    let decision;
    let why;
    if (canon(d.committed) === canon(d.generated)) {
      decision = "refresh";
      why = "only a source line number differs, which " + TOOL + " reads out of the current tree";
    } else if (!b && !ic) {
      decision = "refresh";
      why = "no patch wrote this row, so the committed text is the generator's own and the tree moved since";
    } else if (!b) {
      /* ADM-004q measured the shape this clause exists for, twice. A branch that carries main's register by merging
         it column-wise leaves rows whose committed line no single patch prints - main wrote some of its columns, the
         branch others, and `git show` on a merge prints a combined diff whose added lines start "++", which no row
         of the artefact ever equals. Row-level blame then finds nothing. That absence is the merge destroying the
         evidence, not the evidence being negative, and a refresh is a positive claim: it says the generator has
         since re-earned the cell. Nothing on a merge-shaped row proves that. `t` is the newest commit blamed for
         any line of the row's disposition block, and measuring it proved the block is not a cell: K134's block
         spans status/code/cite/why/ask/basis, and the commit that set its date (4974122b9, 2026-12-30) rewrote
         only the `cite:` line - while the cell the old rule then dropped, `actual`, is main's 794-character CDP
         witness from 341cc0896 (2026-12-18), which no edit since has contradicted. A carry is the conservative
         reading and it is still an audited one: `--verify` below refuses a source_commit that is unreachable, that
         never touched the artefact, whose note date is not its own, whose tree lacks the text, or whose first
         parent already holds it (KB-07). A refresh is the claim with nothing behind it, so on this shape the
         artefact stands. The clause above (`!b && !ic`) still refreshes, because there no patch ever printed the
         committed cell text at all, which does prove it is the generator's own. */
      decision = "carry";
      why = "the row is merge-shaped and no patch prints it; the cell's own writer is " + ic.sha + " " + ic.date
        + ", and the disposition block's newest edit " + (t ? t.sha + " " + t.date : "none")
        + " is not evidence about this cell";
    } else if (!t) {
      decision = "carry";
      why = "the tool has no disposition for " + key + "; hand correction " + b.sha + " " + b.date;
    } else if (t.date > b.date) {
      decision = "refresh";
      why = "the tool's disposition " + t.sha + " " + t.date + " postdates the artefact's " + b.sha + " " + b.date;
    } else {
      decision = "carry";
      why = "hand correction " + b.sha + " " + b.date + " is not older than the tool's " + t.sha + " " + t.date;
    }
    return { ...d, blame: b, intro: cellIntro.get(d.id + "|" + d.col), tool: t, decision, why };
  });
  const carry = rows.filter((r) => r.decision === "carry");
  const refresh = rows.filter((r) => r.decision === "refresh");
  const byCol = {};
  for (const r of rows) byCol[r.col] = (byCol[r.col] ?? 0) + 1;
  console.log("drifted cells: " + rows.length + " across " + new Set(rows.map((r) => r.id)).size
    + " rows; carried " + carry.length + ", refreshed " + refresh.length + " " + JSON.stringify(byCol));
  for (const r of refresh) console.log("  refresh " + r.id + "." + r.col + " - " + r.why);
  const commits = new Map();
  for (const r of carry) {
    const src = r.intro ?? r.blame;
    if (!commits.has(src.sha)) commits.set(src.sha, src.date + " " + src.subject.slice(0, 66));
  }
  console.log("carried prose comes from " + commits.size + " commits:");
  for (const [sha, what] of [...commits].sort((a, b) => (a[1] < b[1] ? -1 : 1))) console.log("  " + sha + " " + what);

  // 5. emit, or compare.
  const order = new Map(rows.map((r) => [r.id + "." + r.col, cols.indexOf(r.col)]));
  const lines = ["row_id\tfield\ttext\tsource_commit\tsource_note\tprior_hash"];
  for (const r of [...carry].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1
    : order.get(a.id + "." + a.col) - order.get(b.id + "." + b.col)))) {
    const src = r.intro ?? r.blame;
    const note = (src.date + " " + src.subject.replace(/\s+/g, " ").trim()).slice(0, 88);
    lines.push([r.id, r.col, r.committed, src.sha, note, "sha1:" + short(r.generated)].join("\t"));
  }
  const derived = lines.join("\n") + "\n";
  if (ARGS.includes("--emit")) {
    writeFileSync(join(REPO, OUT), derived, "utf8");
    console.log("EMITTED " + OUT + " with " + (lines.length - 1) + " cells");
  } else if (ARGS.includes("--verify")) {
    // The audits below run against the file the reader actually has, not against the derivation, so a cell that
    // cites a commit main never received is named for what it is. KEY_PROV_OVERRIDES points at a copy outside the
    // checkout; it exists for the planted control at the bottom of this block.
    const carryPath = process.env.KEY_PROV_OVERRIDES ? resolve(process.env.KEY_PROV_OVERRIDES) : join(REPO, OUT);
    if (!existsSync(carryPath)) fail("PROVENANCE_ERROR missing " + carryPath);
    const tracked = plain(carryPath);
    const cells = tracked.split("\n").slice(1).filter((l) => l.startsWith("ENG-KEY-"));

    // A carried cell is only as honest as the commit it names, and the first property a named commit has to have
    // is that a reader can reach it from this head. KB-04 is why this is checked separately: the carry file was
    // emitted on the branch, 36 of its cells named `31c3a145e`, and the squash-merge that landed the register as
    // `a405608dd` left that commit on no branch. `--verify` saw only "line 2 is not what the history implies",
    // which is true and unhelpful - it reads like drifted prose when the drift is the whole story.
    const shallow = git(["rev-parse", "--is-shallow-repository"]).trim() === "true";
    const named = new Map();
    for (const l of cells) {
      const f = l.split("\t");
      const sha = (f[3] ?? "").trim();
      const note = (f[4] ?? "").trim();
      if (sha && !named.has(sha)) named.set(sha, { n: 0, keys: new Set(), date: (/^(\d{4}-\d{2}-\d{2})/.exec(note) ?? [])[1] ?? "" });
      if (sha) { named.get(sha).n += 1; named.get(sha).keys.add((f[0] ?? "") + "|" + (f[1] ?? "")); }
    }
    /* The register as each named commit holds it, read once per commit and cached: the introduction check below
       needs both the commit and its parent, and a cell's claim is only true of one of them. Rows are keyed by
       row_id so a re-added row still compares on its own text. */
    const cellCache = new Map();
    const cellsOf = (rev) => {
      if (!cellCache.has(rev)) {
        const map = new Map();
        let text = null;
        try { text = git(["show", rev + ":" + MATRIX]); } catch { text = null; }
        if (text !== null) {
          for (const line of text.replace(/\r\n/g, "\n").split("\n")) {
            if (line.startsWith("ENG-KEY-")) { const f = line.split("\t"); map.set(f[0], f); }
          }
        }
        cellCache.set(rev, map);
      }
      return cellCache.get(rev);
    };
    const trackedText = new Map();
    for (const l of cells) { const f = l.split("\t"); trackedText.set((f[0] ?? "") + "|" + (f[1] ?? ""), f[2] ?? ""); }
    if (shallow) {
      console.log("PROVENANCE NOTE shallow clone (" + git(["rev-list", "--count", "HEAD"]).trim()
        + " commits on disk) - reachability of the " + named.size + " named commits is not checkable here");
    } else {
      for (const [sha, info] of named) {
        let exists = true;
        try { git(["cat-file", "-e", sha + "^{commit}"]); } catch { exists = false; }
        if (!exists) {
          fail("PROVENANCE_ABSENT_COMMIT " + OUT + " names " + sha + " in " + info.n
            + " cells and this clone has no such object, so no reader can open the measurement the cell cites");
        }
        let ancestor = true;
        try { git(["merge-base", "--is-ancestor", sha, "HEAD"]); } catch { ancestor = false; }
        if (!ancestor) {
          fail("PROVENANCE_UNREACHABLE_COMMIT " + OUT + " names " + sha + " in " + info.n
            + " cells and HEAD cannot reach it - the signature of a squash-merge, where the branch commit the"
            + " cell was emitted against was rewritten on main. Re-run --emit on main so every cell names a"
            + " commit the register's own history contains.");
        }
        // Existence and ancestry are not enough: the commit has to be one that actually touched the register, and
        // the date its note states has to be its own. Eleven commits today, so one git call each is cheap.
        const real = git(["log", "-1", "--format=%H%x09%ad", "--date=short", sha, "--", MATRIX]).trim();
        if (!real) fail("PROVENANCE_ERROR source_not_a_matrix_commit " + sha + " - no such commit touched " + MATRIX);
        const when = real.split("\t")[1];
        if (info.date && when !== info.date) {
          fail("PROVENANCE_ERROR note_date_mismatch " + sha + " is " + when + ", the note says " + info.date);
        }
        /* Reachable, real, and correctly dated still does not make the claim true. The column says this commit is
           where the cell's text came from, so the commit's own register has to carry that text and its parent must
           not already have carried it. Row-level blame broke this silently: one edited cell attributed its whole
           row, which is the false provenance KB-07 removes. */
        for (const key of info.keys) {
          const [id, col] = key.split("|");
          const j = cols.indexOf(col);
          const at = cellsOf(sha).get(id)?.[j] ?? "";
          const before = cellsOf(sha + "^1").get(id)?.[j] ?? "";
          const want = trackedText.get(key) ?? "";
          if (at !== want) {
            fail("PROVENANCE_NOT_INTRODUCED " + OUT + " attributes " + id + "." + col + " to " + sha
              + ", but that commit's register does not hold the cell text the carry file stores there");
          }
          if (before === at) {
            fail("PROVENANCE_NOT_INTRODUCED " + OUT + " attributes " + id + "." + col + " to " + sha
              + ", whose parent already carries the same text - the cell was written earlier, and naming a later"
              + " commit that only rewrote a neighbour on the same row is the false attribution that made a re-emit"
              + " necessary after every squash");
          }
        }
      }
      console.log("PROVENANCE REACHABLE " + named.size + " named commits, each an ancestor of HEAD, each touching "
        + MATRIX + " on the date its note states");
    }
    if (tracked !== derived) {
      const ta = tracked.split("\n");
      const tb = derived.split("\n");
      let i = 0;
      while (i < Math.min(ta.length, tb.length) && ta[i] === tb[i]) i += 1;
      fail("PROVENANCE_DRIFT " + OUT + " line " + (i + 1) + " is not what the history implies (tracked "
        + ta.length + " lines vs derived " + tb.length + "): " + JSON.stringify((ta[i] ?? "").slice(0, 70)));
    }
    console.log("PROVENANCE VERIFIED " + OUT + " - " + (lines.length - 1) + " carried cells across " + named.size
      + " commits, each named to a commit that touched the register on the date its note states");

    // The new refusals have to be shown to bite, in the same shape LINE5_CENSUS_CONTROL and KEY_GUARD_CONTROL
    // prove for the census and the chord guard: a guard nobody planted against is a guard nobody has read.
    if (process.env.KEY_PROV_CONTROL === "1") {
      const trackedLines = tracked.split("\n");
      // One unreferenced object, no ref and no worktree change: `commit-tree` with no parent is the cheapest way
      // to build a commit that exists in this clone yet is not an ancestor of HEAD, which is the exact shape of
      // a branch commit that a squash-merge rewrote. `git gc` prunes it again.
      const orphan = git(["commit-tree", git(["rev-parse", "HEAD^{tree}"]).trim(),
        "-m", "provenance control plant: a carry commit no branch holds"]).trim();
      const plant = (tag, sha, note) => {
        const at = trackedLines.findIndex((l) => l.startsWith("ENG-KEY-"));
        const f = trackedLines[at].split("\t");
        f[3] = sha;
        if (note) f[4] = note;
        const copy = trackedLines.slice();
        copy[at] = f.join("\t");
        const p = join(tmp, "plant-" + tag + ".tsv");
        writeFileSync(p, copy.join("\n"), "utf8");
        return p;
      };
      const run = (p) => {
        let out = "";
        let code = 0;
        try {
          // `pipe` on both streams, not the default: a child that inherits stderr writes its own report into the
          // middle of this one, and an operator reading `CONTROL absent_commit caught=true` two lines below a
          // `PROVENANCE VERIFIED` cannot tell which run said what. The verdict line is what is quoted below.
          out = execFileSync(process.execPath, [fileURLToPath(import.meta.url), "--verify"],
            { cwd: REPO, encoding: "utf8", maxBuffer: 64 << 20, stdio: ["ignore", "pipe", "pipe"],
              env: { ...process.env, KEY_PROV_CONTROL: "", KEY_PROV_OVERRIDES: p } });
        } catch (e) {
          out = (e.stdout ?? "") + (e.stderr ?? "");
          code = e.status ?? 1;
        }
        return { out, code };
      };
      const first = trackedLines.find((l) => l.startsWith("ENG-KEY-")).split("\t");
      /* A commit that rewrote a cell's NEIGHBOUR while its own text sat unchanged is the false attribution KB-07
         removed, and this clone's history is full of them: every squash-merged register landing credits the whole
         row to one commit. So the plant is found rather than invented - a commit where the first tracked cell reads
         the same in the commit and in its parent, which means that commit did not introduce it. */
      const j0 = cols.indexOf(first[1]);
      let late = "";
      let lateNote = "";
      for (const c of git(["log", "--format=%H%x09%ad%x09%s", "--date=short", "--", MATRIX]).trim().split("\n")) {
        const [sha, date, subject] = c.split("\t");
        const at = cellsOf(sha).get(first[0])?.[j0] ?? "";
        const before = cellsOf(sha + "^1").get(first[0])?.[j0] ?? "";
        if (at && at === first[2] && before === at) {
          late = sha.slice(0, 9);
          lateNote = (date + " " + subject.replace(/\s+/g, " ").trim()).slice(0, 88);
          break;
        }
      }
      const plants = [
        // Nine characters, the shape every real cell carries: an abbreviation of an object this clone holds has to
        // be classified the same way its full sha is, or the audit is only reading length.
        ["unreachable_commit", plant("unreachable", orphan.slice(0, 9)), "PROVENANCE_UNREACHABLE_COMMIT"],
        ["absent_commit", plant("absent", "000000000"), "PROVENANCE_ABSENT_COMMIT"],
      ];
      if (late) plants.push(["not_the_introducer", plant("late", late, lateNote), "PROVENANCE_NOT_INTRODUCED"]);
      else console.log("CONTROL note not_the_introducer skipped - no commit in this history leaves the first tracked cell unchanged");
      let escaped = 0;
      for (const [tag, p, want] of plants) {
        const r = run(p);
        const caught = r.code !== 0 && r.out.includes(want);
        if (!caught) escaped += 1;
        // Which clause of a shared code fired matters: PROVENANCE_NOT_INTRODUCED has two shapes, and a plant that
        // tripped "that commit does not hold the text" would not show the parent rule - the one row blame violated
        // - to be load-bearing.
        const clause = r.out.includes("parent already carries") ? " parent-carries"
          : r.out.includes("does not hold the cell text") ? " text-absent" : "";
        console.log("CONTROL " + tag + " caught=" + caught + " "
          + (r.out.match(/PROVENANCE_[A-Z_]+/) ?? ["-"])[0] + clause);
      }
      // The negative plant: a cell holding the attribution the derivation just chose must draw none of the three
      // complaints, even though its text still disagrees with the regeneration. Without this the refusals above
      // could be firing on any drift. Before this unit the value below was the row-level blame commit, which is
      // precisely what PROVENANCE_NOT_INTRODUCED now rejects; the plant only passes because the column changed
      // meaning from "who touched this line" to "who wrote this cell".
      const neg = run(plant("reachable", first[3], first[4]));
      const stillFine = !neg.out.includes("PROVENANCE_UNREACHABLE_COMMIT") && !neg.out.includes("PROVENANCE_ABSENT_COMMIT")
        && !neg.out.includes("PROVENANCE_NOT_INTRODUCED");
      if (!stillFine) escaped += 1;
      console.log("CONTROL tracked_introducer_not_accused caught=" + stillFine);
      if (escaped) fail("PROVENANCE CONTROL FAIL " + escaped + " of " + (plants.length + 1)
        + " planted carries did not produce the named refusal");
      console.log("PROVENANCE CONTROL PASS: all " + (plants.length + 1) + " planted carries were classified correctly");
    }
  }
} finally {
  rmSync(tmp, { recursive: true, force: true });
}

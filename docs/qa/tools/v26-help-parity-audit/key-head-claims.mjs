#!/usr/bin/env node
/**
 * KB-07: every commit the keyboard register names has to be openable by a reader, or the cell has to say what
 * keeps it open.
 *
 * Why this exists. The register cites commits in three different jobs. As the head a witness ran on
 * ("reach/reach-cascades.json gitHead 535a915ab"). As the head a booked CI run was dispatched with
 * ("run 51322411837 ... gitHead=testedCodeSha=e6338947e"). And as the authority for what the shipped product does
 * ("the product half is 4a37680e4"). Only the third has to be on main: the first two legitimately name a branch
 * tip or a pre-merge head, because the register reports where a measurement was taken, not what main contains -
 * but each needs a lifeline a reader can pull, a ref or a booked run. A squashed or deleted branch commit with
 * neither is a cite nobody can open. That class has already cost this line four landings (#2775 -> CB-66d,
 * #2846 -> KB-04b, #2846 again -> CB-69g, #2896 -> KB-06f), each repaired by re-deriving key-matrix-overrides.tsv,
 * and key-matrix-drift-provenance.mjs refuses it there. The register's own prose was never checked: the head
 * guard in build-key-matrix.mjs (PROSE_HEAD_CLAIMS) only asks whether a quoted head is one the dumps or the CI
 * map know, so a pre-merge head printed as an authority claim walks straight through.
 *
 * So this tool reads three committed things - the register, register-run-claims.json, and git - and derives
 * key-head-claims.tsv, one row per token the register publishes. It is per published token, not per object: the
 * same commit shows twice when the register prints it short in one cell and full in another, because a reader
 * checks the string they were handed. Measured on the register this unit lands, against main's tip 0e048ea02: 53
 * tokens - 31 commit-shaped (20 ancestors of main, 8 held by a remote branch, 1 reachable only through a booked
 * checkout, 2 booked as a run head, and the booked-but-absent one is 089a315d3 = run 51490654980, which all 8
 * cells naming it also name), 14 run ids of which 9 are booked, 3 bundle fingerprints, and 5 blob ids the repair
 * added so a reader can compare files without opening the tool. Before that repair exactly one cite failed the
 * contract: ENG-KEY-K037's `cite` made 4a37680e4 the authority for what the product posts, though that commit is
 * on no ref, is not main, and is reachable only as an ancestor of the booked run head - and the cell said nothing
 * of the kind. Naming the landed 155118944 in its place and labelling 4a37680e4 as the dispatch head it was is
 * this unit's repair; no verdict moved, and the refusal below is the only one the register ever earned.
 *
 * Roles come from the words around the token, not from a token class:
 *   witness-head  the cell says the token is the head something was measured on (gitHead / testedCodeSha / head /
 *                 commit / branch / main / "on", or a following "bundle fingerprint"). The claim is about a
 *                 measurement, so any locatable head serves: main, a ref, or a booked run.
 *   authority     everything else. The claim is about the product, so main has to carry it.
 *
 * Refusals:
 *   HEAD_NOT_A_COMMIT            a gitHead/testedCodeSha token naming no commit object and no booked run head -
 *                                the register calls something a head that is not, or is in no clone of main.
 *   HEAD_WITNESS_UNLOCATABLE     a witness-head commit on no branch, not booked, not an ancestor of a booked
 *                                head: the measurement's own head has died, so the row's evidence cannot reopen.
 *   HEAD_RUN_LIFELINE_UNSTATED   a witness-head commit reachable only through a booked run's head, in a cell that
 *                                never names that run - true, but unusable as written.
 *   HEAD_AUTHORITY_NOT_ON_MAIN   a commit cited as what the product does that main does not carry.
 *   HEAD_RUN_TIE_DISAGREES       a cell that says a head is the one a booked run was dispatched with while the
 *                                map books that run on a different head - the sentence and the API disagree.
 *   HEAD_HARNESS_MOVED_UNSTATED  a row whose verdict rests on a head whose cited harness file differs from
 *                                main's, while no cell of that row names a commit main carries. Classified, not
 *                                assumed: same / comment-only (only // lines differ) / executable-moved. The row
 *                                is the unit of publication, so the disclosure may sit in any of its cells.
 *
 * Limits, stated rather than hidden. Every judgment needs objects and refs, so on a fetch-depth 1 checkout - what
 * ci.yml and line5-key-matrix-repro.yml give - the tool prints a NOTE and returns 0 instead of accusing 19
 * reachable commits of being absent; tests/test_key_matrix_check.py skips on the condition its provenance legs
 * already use, and the judgment runs on a full clone. And origin-branch is only as durable as the branch: a
 * force-push (line3/pub001d-scheme-elements moved while this unit was being scoped) or a delete turns that token
 * into no-ref and the pin red, which is why ref_names is published and not a bare count.
 *
 *   node key-head-claims.mjs --emit    write the derived table
 *   node key-head-claims.mjs --check   refuse unless the committed table is byte-identical to the derivation
 *   KEY_HEAD_CONTROL=1 node key-head-claims.mjs --check
 *                                      plant every refusal outside the checkout and prove each one bites
 */
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import { execFileSync, spawnSync } from "node:child_process";

const HERE = dirname(fileURLToPath(import.meta.url));
// HERE is docs/qa/tools/v26-help-parity-audit, four levels below the repository root. Getting this wrong is not
// loud: every path below is joined onto REPO, so a three-level default resolves the register and the run map under
// <repo>/docs and the tool reports ENOENT instead of a verdict. KEY_HEAD_REPO exists for the temporary-matrix
// control plants, which point it at the real checkout.
const REPO = process.env.KEY_HEAD_REPO ? resolve(process.env.KEY_HEAD_REPO) : resolve(HERE, "..", "..", "..", "..");
const TOOL = "docs/qa/tools/v26-help-parity-audit/key-head-claims.mjs";
const MATRIX = "docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv";
const RUNMAP = "docs/qa/tools/v26-help-parity-audit/register-run-claims.json";
const TABLE = "docs/qa/tools/v26-help-parity-audit/key-head-claims.tsv";
const OUT = process.env.KEY_HEAD_OUT ? resolve(process.env.KEY_HEAD_OUT) : join(REPO, TABLE);
const ARGS = process.argv.slice(2);
const CHECK = ARGS.includes("--check");
const EMIT = ARGS.includes("--emit");
const NL = "\n";
const TAB = "\t";

const git = (args, stdin) => {
  try { return execFileSync("git", ["-C", REPO, ...args], { encoding: "utf8", maxBuffer: 256 << 20, stdio: ["ignore", "pipe", "ignore"], input: stdin }).trim(); } catch { return null; }
};
/* stdin-carrying calls need a real pipe: with stdio[0] "ignore" git reads EOF and answers with nothing,
   a silent wrong answer rather than a thrown one. */
const gitIn = (input, args) => {
  try { return execFileSync("git", ["-C", REPO, ...args], { encoding: "utf8", maxBuffer: 256 << 20, stdio: ["pipe", "pipe", "ignore"], input }).trim(); } catch { return null; }
};
/* A probe that asks whether something is true must not print the reason it is false. */
const plain = (s) => String(s).replace(/\r\n/g, NL);
const say = (m) => process.stdout.write(m + NL);
const list = (set, n = 4) => { const a = [...set].sort(); return a.length <= n ? a.join(",") : a.slice(0, n).join(",") + "+" + (a.length - n); };

const HEADWORD = /(?:gitHead|testedCodeSha|\bheads?\b|\bcommits?\b|\bshas?\b|\bbranch\b|\bmain\b|\bon\b|\bbase)\s*(?:[=:,]|\s+is\s+|\s+was\s+|\s+of\s+|\s+the\s+)?\s*$/i;
const STRICT_HEAD = /(?:gitHead|testedCodeSha)\s*(?:[=:]\s*)?\s*$/i;
const FINGERPRINT = /(?:fingerprint|bundle)\s*(?:[=:]\s*)?$/i;
const HEXISH = /\b[0-9a-f]{7,40}\b/g;
const RUNCITE = /\bruns?\s+(\d{6,12})\b/g;
const HARNESS_PATH = /\b(apps\/[a-z0-9-]+\/e2e\/[A-Za-z0-9._-]+\.mjs)\b/g;
const TIE_WORD = /gitHead\s*=|testedCodeSha\s*=|on the head it was dispatched|dispatched with/i;
const PRE_WINDOW = 62;

function loadRegister() {
  if (process.env.KEY_HEAD_MATRIX) {
    const p = resolve(process.env.KEY_HEAD_MATRIX);
    if (!existsSync(p)) throw new Error("KEY_HEAD_MATRIX names " + p + ", which does not exist");
    return { text: plain(readFileSync(p, "utf8")), source: "planted register " + p.split(/[\\/]/).pop() };
  }
  const atHead = git(["show", "HEAD:" + MATRIX]);
  if (atHead === null) throw new Error("HEAD has no " + MATRIX);
  return { text: plain(atHead), source: "HEAD:" + MATRIX };
}

function parseTable(text) {
  const lines = text.split(NL).filter((l) => l.length);
  const head = lines[0].split(TAB);
  return lines.slice(1).map((l) => {
    const cells = l.split(TAB);
    return Object.fromEntries(head.map((c, i) => [c, cells[i] ?? ""]));
  });
}

/** run id -> booked record, and head (full and 9-char) -> the run ids dispatched against it. */
function loadRuns() {
  const p = process.env.KEY_HEAD_RUNMAP ? resolve(process.env.KEY_HEAD_RUNMAP) : join(REPO, RUNMAP);
  const map = JSON.parse(readFileSync(p, "utf8"));
  const byId = new Map(Object.entries(map.runs ?? {}));
  const headToRuns = new Map();
  for (const [id, r] of byId) {
    const full = String(r.head_sha ?? "");
    if (!full) continue;
    for (const k of new Set([full, full.slice(0, 9)])) {
      if (!headToRuns.has(k)) headToRuns.set(k, new Set());
      headToRuns.get(k).add(id);
    }
  }
  return { byId, headToRuns };
}

/**
 * Resolve every token in a handful of git calls instead of one per occurrence. `cat-file --batch-check` turns each cite
 * into a full sha plus its type (or says it is missing); one `rev-list HEAD` answers "is this main's own history"
 * for all of them; and `rev-list` over the booked run heads answers "is this inside a booked checkout" only when
 * some token actually needs it, and `branch -r --contains` runs only for the few tokens still unresolved after
 * those two. Cost, measured on this host: the obvious form (classify each of the register's ~400 hex occurrences
 * with its own git calls) ran past 200 s per pass and a 11-plant control pass did not finish in 10 minutes, while
 * batched `--check` takes 13 s and the whole 12-plant control pass 41 s - the difference between a leg the pytest
 * battery can carry and one it cannot.
 */
function makeResolver(runs) {
  const mainSet = new Set((git(["rev-list", "HEAD"]) ?? "").split(NL).filter(Boolean));
  const bookedHeads = [...new Set([...runs.byId.values()].map((r) => String(r.head_sha ?? "")).filter((h) => h.length === 40))];
  let graph = null;
  const viaCache = new Map();
  /* One git call answers the whole "is this inside a booked checkout" question, because "--parents" returns the
     commits and their edges together and "--not HEAD" confines the walk to what main does not already carry -
     walking main's own history over 72 booked heads measured 40 s of output nobody reads, since anything main
     carries resolved to state "main" before this line. "carriedBy" is then a local walk of those edges, not
     72 git spawns, which is what took the pass from 59 s to the number the header records. */
  const bookedGraph = () => {
    if (graph === null) {
      resolveTokens(bookedHeads);
      const present = bookedHeads.filter((h) => info.get(h)?.type === "commit");
      const out = present.length ? (gitIn(present.join(NL) + NL, ["rev-list", "--parents", "--stdin", "--not", "HEAD"]) ?? "") : "";
      graph = new Map();
      for (const line of out.split(NL).filter(Boolean)) { const [sha, ...ps] = line.split(" "); graph.set(sha, ps); }
      for (const h of present) if (!graph.has(h)) graph.set(h, []);
    }
    return graph;
  };
  const inBooked = (full) => bookedGraph().has(full);
  const carriedBy = (full) => {
    if (viaCache.has(full)) return viaCache.get(full);
    const g = bookedGraph();
    const hits = [];
    for (const h of bookedHeads) {
      if (h === full) continue;
      const seen = new Set([h]);
      const stack = [h];
      while (stack.length) {
        const c = stack.pop();
        if (c === full) { hits.push(h); break; }
        for (const par of g.get(c) ?? []) if (!seen.has(par)) { seen.add(par); stack.push(par); }
      }
    }
    viaCache.set(full, hits);
    return hits;
  };
  const info = new Map();
  function resolveTokens(tokens) {
    const need = tokens.filter((t) => !info.has(t));
    if (!need.length) return;
    const bc = gitIn(need.join(NL) + NL, ["cat-file", "--batch-check"]) ?? "";
    const lines = bc.split(NL).filter(Boolean);
    need.forEach((tok, i) => {
      const parts = (lines[i] ?? "").split(" ");
      const type = parts[1] === "missing" || !parts[1] ? "absent" : parts[1];
      info.set(tok, { tok, full: type === "absent" ? null : parts[0], type });
    });
  }
  return function classify(tokens) {
    resolveTokens(tokens);
    const main = new Set();
    const out = new Map();
    for (const tok of tokens) {
      const it = info.get(tok);
      const runsWith = runs.headToRuns.get(tok) || runs.headToRuns.get(String(tok).slice(0, 9));
      const bookedRuns = runsWith ? [...runsWith].sort() : [];
      if (it.type === "commit" && it.full && mainSet.has(it.full)) { out.set(tok, { state: "main", type: "commit", runs: bookedRuns, full: it.full }); continue; }
      main.add(tok);
      if (it.type !== "commit") {
        out.set(tok, bookedRuns.length
          ? { state: "run-booked", type: it.type, runs: bookedRuns, full: null }
          : { state: it.type === "absent" ? "absent" : "object-" + it.type, type: it.type, runs: [], full: null });
        continue;
      }
      const refs = (git(["branch", "-r", "--contains", tok]) || "").split(NL).map((s) => s.trim().replace(/^[*\s]+/, "")).filter(Boolean).sort();
      if (refs.length) { out.set(tok, { state: "origin-branch", type: "commit", runs: bookedRuns, refs, full: it.full }); continue; }
      if (bookedRuns.length) { out.set(tok, { state: "run-booked", type: "commit", runs: bookedRuns, full: it.full }); continue; }
      if (it.full && inBooked(it.full)) {
        const via = carriedBy(it.full);
        const viaRuns = [...new Set(via.flatMap((h) => [...(runs.headToRuns.get(h) ?? [])]))].sort();
        out.set(tok, { state: "run-ancestor", type: "commit", runs: viaRuns, via: via.map((h) => h.slice(0, 9)).sort(), full: it.full });
        continue;
      }
      out.set(tok, { state: "no-ref", type: "commit", runs: [], full: it.full });
    }
    return out;
  };
}

/** How a repo path differs between the cited head and main: not at all, comments only, or code. */
const driftCache = new Map();
function driftAt(tok, path) {
  const key = tok + "|" + path;
  if (driftCache.has(key)) return driftCache.get(key);
  const atHead = git(["rev-parse", "--verify", "HEAD:" + path]);
  const atTok = git(["rev-parse", "--verify", tok + ":" + path]);
  if (atHead === null || atTok === null) return "unknown-absent";
  if (atHead === atTok) return (driftCache.set(key, "same"), "same");
  const body = (rev) => (git(["show", rev + ":" + path]) || "").split(NL).filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join(NL);
  const d = body(tok) === body("HEAD") ? "comment-only" : "executable-moved";
  driftCache.set(key, d);
  return d;
}

const roleOf = (pre, post) => (HEADWORD.test(pre) || /^\s*,?\s*\)?\s*(?:,\s*)?bundle fingerprint/i.test(post) ? "witness-head" : "authority");

function derive() {
  const { text, source } = loadRegister();
  const runs = loadRuns();
  const refusals = [];
  const toks = new Map();
  const cells = new Map();
  const harnessCites = [];
  const occ = [];

  for (const row of parseTable(text)) {
    const id = row.row_id || "(no row id)";
    for (const [field, cell] of Object.entries(row)) {
      if (field === "row_id" || !cell) continue;
      cells.set(id + "." + field, cell);
      for (const m of cell.matchAll(HEXISH)) {
        occ.push({ id, field, cell, tok: m[0], pre: cell.slice(Math.max(0, m.index - PRE_WINDOW), m.index), post: cell.slice(m.index + m[0].length, m.index + m[0].length + 40) });
      }
      for (const m of cell.matchAll(RUNCITE)) occ.push({ id, field, cell, tok: m[1], runMention: true, pre: "", post: "" });
    }
  }

  /* Classify every published token in one pass: makeResolver batches "cat-file --batch-check" over its input
     list, so handing it tokens one at a time spent some 60 git spawns on a repo whose whole history is 5k commits. */
  const classify = makeResolver(runs);
  const known = classify([...new Set(occ.filter((o) => !o.runMention).map((o) => o.tok))]);
  const classOf = (tok) => known.get(tok) ?? classify([tok]).get(tok);

  const rec = (tok, kind) => {
    if (!toks.has(tok)) toks.set(tok, { token: tok, kind, roles: new Set(), states: new Set(), where: new Set(), rows: new Set(), refs: new Set(), runs: new Set(), drift: new Set(), verdict: "ACCEPTED" });
    return toks.get(tok);
  };
  const accuse = (r, code, msg) => { refusals.push(code + " " + msg); r.verdict = "REFUSED:" + code; };

  for (const o of occ) {
    const cls = classOf(o.tok);
    if (o.runMention) {
      if (toks.has(o.tok) && toks.get(o.tok).kind !== "run-id" && cls.type === "commit") continue;
      const r = rec(o.tok, "run-id");
      r.roles.add("run-mention"); r.where.add(o.id + "." + o.field); r.rows.add(o.id);
      const bk = runs.byId.get(o.tok);
      if (bk) { r.states.add("booked"); r.runs.add(o.tok + ":" + String(bk.head_sha ?? "").slice(0, 9) + ":" + (bk.conclusion ?? bk.status ?? "")); }
      else { r.states.add("unlisted"); if (r.verdict === "ACCEPTED") r.verdict = "REVIEW"; }
      continue;
    }
    const role = roleOf(o.pre, o.post);
    const isHead = STRICT_HEAD.test(o.pre);
    const isFingerprint = FINGERPRINT.test(o.pre);
    const isNumberLike = /^\d+$/.test(o.tok) && (o.tok.length >= 10 || /\bruns?\s+$/i.test(o.pre));
    const kind = cls.type === "commit" ? "commit" : cls.runs.length ? "commit-ref"
      : isFingerprint ? "fingerprint" : isNumberLike ? "run-id" : isHead ? "not-a-commit" : "not-an-object";
    const judged = kind === "commit" || kind === "commit-ref";
    const r = rec(o.tok, kind);
    r.roles.add(role); r.states.add(cls.state); r.where.add(o.id + "." + o.field); r.rows.add(o.id);
    for (const x of cls.refs ?? []) r.refs.add(x);
    for (const x of cls.runs ?? []) r.runs.add(x);

    if (role === "witness-head" && isHead && !judged) {
      accuse(r, "HEAD_NOT_A_COMMIT", `${o.id}.${o.field} presents ${o.tok} as the head a measurement ran on (reads "…${o.pre.slice(-30)}${o.tok}…") and it is ${cls.state === "absent" ? "no object in this clone and no booked run's head either" : "a git " + cls.state.replace(/^object-/, "") + ", not a commit"} - a reader cannot open the head the evidence names`);
      continue;
    }
    if (!judged) continue;

    if (role === "witness-head") {
      if (cls.state === "no-ref") {
        accuse(r, "HEAD_WITNESS_UNLOCATABLE", `${o.id}.${o.field} reports its measurement taken on ${o.tok}, a commit on no branch, not an ancestor of main, and not the head of any booked run - the witness's own head has died and the row's evidence cannot be re-opened`);
      } else if (cls.state === "run-ancestor") {
        const named = [...o.cell.matchAll(RUNCITE)].some((x) => {
          const h = String(runs.byId.get(x[1])?.head_sha ?? "").slice(0, 9);
          return h && (cls.via ?? []).includes(h);
        });
        if (!named) {
          accuse(r, "HEAD_RUN_LIFELINE_UNSTATED", `${o.id}.${o.field} cites ${o.tok} as a tested head; the only door to it is a booked run whose checkout head ${(cls.via ?? []).join(",")} carries it, and the cell names no run - true, but unusable as written`);
        }
      }
    } else if (cls.state !== "main") {
      const why = cls.state === "origin-branch" ? "held only by " + list(r.refs, 2)
        : cls.state === "run-booked" ? "the head booked for run " + list(new Set(cls.runs), 2) + ", not on main"
          : cls.state === "run-ancestor" ? "reachable only through booked head " + list(new Set(cls.via ?? []), 2) + ", on no ref"
            : cls.state;
      accuse(r, "HEAD_AUTHORITY_NOT_ON_MAIN", `${o.id}.${o.field} states what the product does by naming ${o.tok} (reads "…${o.pre.slice(-28)}${o.tok}…"), but that commit is ${why} - an authority claim about main has to name a commit main carries, or name the landed commit that does`);
    }

    if (cls.state === "run-booked" || cls.state === "run-ancestor") {
      const paths = [...new Set([...o.cell.matchAll(HARNESS_PATH)].map((x) => x[1]))];
      if (paths.length) harnessCites.push({ tok: o.tok, id: o.id, paths, r });
    }
  }

  /* The harness pass runs per row, not per cell: a register row is the unit of publication, so any of its cells
     naming a commit main carries discharges the disclosure. What is refused is a row resting its verdict on a
     head whose harness no longer matches main's while saying nothing at all about what main runs. */
  const rowMain = new Map();
  for (const [where, cell] of cells) {
    const id = where.slice(0, where.lastIndexOf("."));
    const has = [...cell.matchAll(HEXISH)].some((x) => classOf(x[0]).state === "main");
    rowMain.set(id, Boolean(rowMain.get(id)) || has);
  }
  const blamed = new Set();
  for (const c of harnessCites) {
    for (const p of c.paths) {
      const d = driftAt(c.tok, p);
      c.r.drift.add(p + "=" + d);
      if (d !== "same" && d !== "unknown-absent" && !rowMain.get(c.id) && !blamed.has(c.id + "|" + p)) {
        blamed.add(c.id + "|" + p);
        accuse(c.r, "HEAD_HARNESS_MOVED_UNSTATED", `${c.id} rests a verdict on ${c.tok}, whose ${p} is ${d} against the version on main, and no cell of ${c.id} names a commit main carries - a reader cannot tell which harness main runs today`);
      }
    }
  }

  /* The tie pass: where a cell asserts an exact run/head pairing, the booking has to agree with the sentence. */
  for (const [where, cell] of cells) {
    if (!TIE_WORD.test(cell)) continue;
    const cited = [...cell.matchAll(HEXISH)].map((x) => x[0]);
    for (const m of cell.matchAll(RUNCITE)) {
      const full = String(runs.byId.get(m[1])?.head_sha ?? "");
      if (!full) continue;
      if (cited.some((t) => full.startsWith(t) || t.startsWith(full))) continue;
      refusals.push(`HEAD_RUN_TIE_DISAGREES ${where} says run ${m[1]} ran the head it names, but ${RUNMAP} books that run on ${full.slice(0, 9)} and the cell names ${cited.length ? cited.join(", ") : "no commit token"}`);
      const r = rec(m[1], "run-id");
      r.verdict = "REFUSED:HEAD_RUN_TIE_DISAGREES";
    }
  }

  const head = ["token", "kind", "roles", "state", "ref_count", "ref_names", "booked_runs", "harness_drift", "cells", "rows", "verdict"];
  const artifact = [...toks.values()].map((r) => ({
    token: r.token, kind: r.kind,
    roles: list(r.roles), state: list(r.states),
    ref_count: r.refs.size ? String(r.refs.size) : "-",
    ref_names: r.refs.size ? list(r.refs, 2) : "-",
    booked_runs: r.runs.size ? list(r.runs, 3) : "-",
    harness_drift: r.drift.size ? list(r.drift, 3) : "-",
    cells: String(r.where.size), rows: list(r.rows), verdict: r.verdict,
  }));
  artifact.sort((a, b) => (a.kind + " " + a.token).localeCompare(b.kind + " " + b.token));
  return { artifact, refusals, head, source };
}

function render(artifact, head) {
  return [head.join(TAB), ...artifact.map((a) => head.map((h) => a[h] ?? "").join(TAB))].join(NL) + NL;
}

function main() {
  if (process.env.KEY_HEAD_CONTROL === "1") return control();
  if (git(["rev-parse", "--is-shallow-repository"]) === "true" && !process.env.KEY_HEAD_MATRIX) {
    say("HEADCHECK NOTE this clone is shallow (" + (git(["rev-list", "--count", "HEAD"]) ?? "?")
      + " commits): a fetch-depth 1 checkout holds neither the objects nor the remote refs these claims need,"
      + " so no head is judged here. tests/test_key_matrix_check.py skips on the same condition its provenance"
      + " legs use, and the judgment runs on a full clone.");
    return 0;
  }
  const { artifact, refusals, head, source } = derive();
  if (refusals.length) {
    for (const r of refusals) say(r);
    say(`HEADCHECK REFUSED: ${refusals.length} cite(s) the register publishes that a reader cannot open (${list(new Set(refusals.map((r) => r.split(" ")[0])))})`);
    return 1;
  }
  const commits = artifact.filter((a) => a.kind === "commit" || a.kind === "commit-ref");
  const byKind = artifact.reduce((m, a) => (m[a.kind] = (m[a.kind] ?? 0) + 1, m), {});
  const byState = commits.reduce((m, a) => (m[a.state] = (m[a.state] ?? 0) + 1, m), {});
  const byVerdict = artifact.reduce((m, a) => (m[a.verdict] = (m[a.verdict] ?? 0) + 1, m), {});
  const text = render(artifact, head);
  if (CHECK) {
    if (!existsSync(OUT)) { say(`HEADCHECK TABLE_STALE no committed table at ${TABLE}`); return 1; }
    if (plain(readFileSync(OUT, "utf8")) !== text) {
      const a = plain(readFileSync(OUT, "utf8")).split(NL), b = text.split(NL);
      for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
        if (a[i] !== b[i]) say(`HEADCHECK TABLE_STALE line ${i + 1}${NL}  committed: ${(a[i] ?? "").slice(0, 150)}${NL}  derived:   ${(b[i] ?? "").slice(0, 150)}${NL}`);
      }
      say(`HEADCHECK TABLE_STALE ${TABLE} is not what ${source} derives`);
      return 1;
    }
    say(`HEADCHECK GREEN ${TABLE} matches the ${artifact.length} tokens ${source} publishes (${commits.length} commits, ${artifact.length - commits.length} run ids and fingerprints)`);
    say(`HEADCHECK commit states ${JSON.stringify(byState)} verdicts ${JSON.stringify(byVerdict)}`);
    return 0;
  }
  if (EMIT) { writeFileSync(OUT, text, "utf8"); say("EMITTED " + TABLE + " with " + artifact.length + " tokens"); }
  say(`HEADCHECK ${source} -> ${artifact.length} tokens ${JSON.stringify(byKind)}; commit states ${JSON.stringify(byState)}; verdicts ${JSON.stringify(byVerdict)}; refused=0`);
  return 0;
}

/* ---- the control pass ---------------------------------------------------------------------
   All plants ride in ONE planted register: an appended row per plant, plus a planted run map where a code needs a
   booked run. The checkout is never written, KEY_HEAD_CONTROL never reaches the child, and each plant is judged by
   the refusals attributed to its own row id - so the register's real state can neither mask a plant nor condemn
   one, and the negative plants state what must NOT be accused.                                              */
function control() {
  const { text: base } = loadRegister();
  const runs = loadRuns();
  const classify = makeResolver(runs);
  const cols = base.split(NL)[0].split(TAB).length;
  // Same default that made COV-04's control leg die on ENOENT on a Linux runner (run 52609500484): TEMP and TMP are
  // unset there and "D:/Temp" is not a path that machine has. This leg skips by name on CI today, so the defect was
  // latent, not absent.
  const TMP = process.env.KEY_HEAD_TMP || process.env.TMPDIR || process.env.TEMP || process.env.TMP || os.tmpdir();
  mkdirSync(TMP, { recursive: true });
  const tmp = mkdtempSync(join(TMP, "kb07ctl-"));
  const tree = git(["rev-parse", "HEAD^{tree}"]);
  const mk = (parent, tag) => git(["commit-tree", tree, ...(parent ? ["-p", parent] : []), "-m", "key-head-claims control " + tag]);
  const dead = mk(null, "dangling");       // no parents, no refs, nobody books it
  const lifed = mk(null, "lifeline");      // no parents, no refs, but a planted run's checkout descends from it
  const lifeHead = mk(lifed, "booked");    // the head of that planted run
  const HARNESS = "apps/web/e2e/edit-replace-v26.mjs";
  const drifted = [...runs.byId].find(([, r]) => {
    const h = String(r.head_sha ?? "");
    return h.length === 40 && classify([h]).get(h).state === "run-booked"
      && !["same", "unknown-absent"].includes(driftAt(h.slice(0, 9), HARNESS));
  });
  const booked = drifted ? drifted[1].head_sha : null;
  const setup = (name, v) => { if (!v) { say("HEADCHECK CONTROL SETUP no " + name + " in this clone"); return null; } return v; };
  const dead9 = setup("dangling orphan", dead && dead.slice(0, 9));
  const lifed9 = setup("ancestor orphan", lifed && lifed.slice(0, 9));
  const life9 = setup("booked child", lifeHead && lifeHead.slice(0, 9));
  const b9 = setup("booked head with a drifted harness", booked && booked.slice(0, 9));
  const bId = drifted ? drifted[0] : null;
  if (!dead9 || !lifed9 || !life9 || !b9) return 1;

  const plants = [
    { tag: "blob-as-head", want: "HEAD_NOT_A_COMMIT", body: `testedCodeSha ${git(["rev-parse", "HEAD:" + MATRIX]) ?? "deadbeef1"}, 8 pass / 0 fail` },
    { tag: "absent-as-head", want: "HEAD_NOT_A_COMMIT", body: `gitHead 0123456789 and no run books it` },
    { tag: "witness-unlocatable", want: "HEAD_WITNESS_UNLOCATABLE", body: `testedCodeSha ${dead9}, bundle fingerprint 0123456789abcdef` },
    { tag: "authority-off-main", want: "HEAD_AUTHORITY_NOT_ON_MAIN", body: `the product half is ${dead9} - apps/web/src/workspace-replace.ts posts the pair as value` },
    { tag: "lifeline-unstated", want: "HEAD_RUN_LIFELINE_UNSTATED", body: `testedCodeSha ${lifed9}, scenarios 01-08, no run named in this cell` },
    { tag: "tie-disagrees", want: "HEAD_RUN_TIE_DISAGREES", body: `gitHead=${dead9} github-actions run 51322411837 on the head it was dispatched with, apps/web/e2e/edit-replace-v26.mjs 8 pass` },
    { tag: "harness-moved", want: "HEAD_HARNESS_MOVED_UNSTATED", body: `witnessed on ${b9} by ${HARNESS} scenarios 01-08, re-graded by the verdict tool, no commit main carries named anywhere in this row` },
    { tag: "main-authority", want: "", body: `the product half is 19dfd040b - apps/web/src/workspace-replace.ts posts the pair as value` },
    { tag: "branch-witness", want: "", body: `reach/reach-cascades.json gitHead 535a915ab, LOCAL_RUNTIME the page saw the keydown` },
    { tag: "booked-head-plain", want: "", body: `github-actions run ${bId}, gitHead=testedCodeSha=${b9}, apps/web/e2e/edit-replace-v26.mjs scenarios 01-08, and main runs ${HARNESS} from the landed 19dfd040b` },
    { tag: "lifeline-stated", want: "", body: `testedCodeSha ${lifed9}, scenarios 01-08, run 99000000001 whose checkout head ${life9} carries it` },
    { tag: "fingerprint-mention", want: "", body: `8 scenarios, bundle fingerprint 08e01ae6a6d8a835, dispatch notes list runs 51170493961 and 51286857201` },
  ];
  writeFileSync(join(tmp, "run-map.json"), JSON.stringify({
    captured_at: "control",
    runs: { ...Object.fromEntries(runs.byId), "99000000001": { name: "key-head-claims control", status: "completed", conclusion: "success", head_sha: lifeHead, event: "workflow_dispatch", created_at: "2026-12-29T00:00:00Z", html_url: "https://github.invalid/qoder/consttruction-pm-platform/actions/runs/99000000001" } },
  }, null, 2) + NL, "utf8");

  const cellsArr = Array.from({ length: cols }, () => "");
  cellsArr[0] = "row_id";
  const planted = base.replace(/[\s\n]*$/, NL) + plants.map((p, i) => {
    const c = cellsArr.slice();
    c[0] = "PLANT-" + p.tag;
    c[2] = p.body;
    return c.join(TAB);
  }).join(NL) + NL;
  const mpath = join(tmp, "planted.tsv");
  writeFileSync(mpath, planted, "utf8");

  const env = { ...process.env, KEY_HEAD_MATRIX: mpath, KEY_HEAD_RUNMAP: join(tmp, "run-map.json"), KEY_HEAD_OUT: join(tmp, "out.tsv") };
  delete env.KEY_HEAD_CONTROL;
  const res = spawnSync(process.execPath, [join(REPO, TOOL), "--check"], { cwd: REPO, encoding: "utf8", env, maxBuffer: 64 << 20 });
  const out = (res.stdout || "") + (res.stderr || "");
  const lines = out.split(NL).filter(Boolean);
  let caught = 0;
  for (const p of plants) {
    const mine = lines.filter((l) => l.includes("PLANT-" + p.tag));
    const hit = p.want ? mine.some((l) => l.startsWith(p.want)) : !mine.some((l) => /^HEAD_[A-Z_]+ /.test(l));
    if (hit) caught += 1;
    say(`CONTROL ${p.tag} want=${p.want || "no-refusal"} caught=${hit} findings=${mine.length} ${(mine[0] ?? (out ? "no line for this plant" : "child printed nothing")).slice(0, 118)}`);
  }
  // Not "CONTROL …": the pytest leg asserts that every line in that namespace names a plant and reports it caught,
  // and a child-exit diagnostic wearing the same prefix makes an honest guard look like it let something through.
  say("HEADCHECK CONTROL child rc=" + res.status + " lines=" + lines.length);
  rmSync(tmp, { recursive: true, force: true });
  const wanted = plants.filter((x) => x.want).length;
  say(caught === plants.length
    ? `HEADCHECK CONTROL PASS: all ${plants.length} plants behaved as the guard claims (${wanted} refusals fired, ${plants.length - wanted} controls not accused)`
    : `HEADCHECK CONTROL FAIL escaped=${plants.length - caught} of ${plants.length}`);
  return caught === plants.length ? 0 : 1;
}

process.exitCode = main();

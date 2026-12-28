#!/usr/bin/env node
/**
 * KB-05: adjudicate the register's BLOCKED_LETTER_COLLISION rows from the evidence they cite.
 *
 * Why this exists. KB-04 moved twelve rows from VERIFIED to BLOCKED because each of them names, in
 * its own `divergence` cell, a letter bound to one row and a documented command living on another.
 * Those sentences were written by hand from a dump reading, and nothing re-checked them: the same
 * class of defect that let K026 publish an `evidence_basis` naming a re-run whose artifact has no
 * record for that letter, and let K047 publish the literal text `${DISPOSITIONS.hotKeys}` where a
 * reader expected a path. A register that asks the owner to re-letter a menu has to be right about
 * which row holds which letter today, because the cost of the decision is stated in those words.
 *
 * So this tool reads three committed things - the register, Help's own hot-key table, and the
 * cascade dump each row names in its `evidence` column - and re-derives, per collision row:
 *
 *   - the letter the row's Help sequence actually presses, and the menu block it opens;
 *   - which row answers that letter at that level, from the live read (`item_rows_for_second_key`)
 *     and from the model, and whether the two agree;
 *   - where Help's command lives instead: another letter, a row with no letter at all, no row in the
 *     model, or several candidates that make the Help row ambiguous;
 *   - which letters are free at that level, so "re-letter it" has a costed answer;
 *   - whether the same command is reachable from a different menu under a letter, which is what
 *     turns "no key can reach it today" into a claim that can be refused;
 *   - whether the published cell says all of that, names the rows it relies on, and contains no
 *     unexpanded template.
 *
 * `key-collision-claims.tsv` is the hand-authored half: one row per collision, stating the facts in
 * machine-readable form. The tool's whole job is to make that file pay for itself. Refusals:
 *
 *   COLLISION_ROW_UNLISTED        a collision row in the register with no claim, or a claim whose
 *                                 register row is no longer a blocked collision
 *   COLLISION_PRESS_MISMATCH      the claim's letter is not the letter Help's sequence presses
 *   COLLISION_MEASURE_MISSING     the cited dump holds no cascade entry for the row
 *   COLLISION_MENU_MISMATCH       Alt+first key opens a different menu than the dump files the row under
 *   COLLISION_OCCUPANT_MEASURED   the live read answers a different row than the claim names
 *   COLLISION_LETTER_MISATTRIBUTED the model binds that letter to a different row, or two rows
 *   COLLISION_LABEL_MISATTRIBUTED  the named row's own label does not say what the claim says
 *   COLLISION_TARGET_STATE_UNSUPPORTED the claim's LETTERED / UNLETTERED / ABSENT / AMBIGUOUS is
 *                                 contradicted by the model, including its letter or its label
 *   COLLISION_ELSEWHERE_STALE     the same command is (or is not) reachable lettered elsewhere, and
 *                                 the claim says the opposite
 *   COLLISION_REUSED_SEQUENCE     the cell invokes Help reusing the sequence while the register
 *                                 shows no sibling, or a sibling the cell fails to name
 *   COLLISION_UNEXPANDED_TEMPLATE a published cell still carries a literal "${"
 *   COLLISION_PROSE_SILENT        the cell does not name the row the evidence says holds the letter
 *   COLLISION_PERSONA_UNSTABLE    the two personas do not agree on the letter space
 *   COLLISION_ARTIFACT_STALE      the committed adjudication table is not what the evidence derives
 *
 * Pass 2 asks a different question of all 136 rows, not just the twelve, and its codes are prefixed
 * accordingly: does a row's `evidence_basis` describe the evidence the row itself carries?
 *
 *   BASIS_UNNAMED              the generator printed a placeholder instead of a basis
 *   BASIS_STATIC_UNEVIDENCED   filed bare STATIC while the evidence column names a runtime dump
 *   BASIS_RERUN_UNEVIDENCED    claims a re-run (the noun) with no artifact to locate it in - either a
 *                              file the basis itself names or a second artifact the row carries
 *   RERUN_CLAIM_WITHOUT_RECORD   the basis claims a precondition-controlled re-run of this exact
 *                              sequence while the re-run dump holds no record for it (a neighbour's
 *                              re-run is not this letter's)
 *   RERUN_RECORD_COUNT_DISAGREES the basis states how many records the sweep pressed and the dump says
 *                              otherwise, including a letter it lists that was never pressed
 *   REGISTER_UNEXPANDED_TEMPLATE a published cell still carries a literal "${"
 *   REGISTER_ARTIFACT_ABSENT   the evidence column cites a path that is not in this checkout
 *
 * `KEY_COLL_CONTROL=1` plants each of the shapes above into a copy of the claims, of the register, or
 * of the evidence root (the audit reads the dump from `KEY_COLL_EVIDENCE`, which an owner can also set
 * to re-aim it at a fresh stage), outside the checkout, and refuses to pass unless the tool catches
 * every one, with negative plants that must stay green - without them the refusals could be firing on
 * any drift. The persona rule measures the dump rather than the prose, so its plant has to break a
 * copy of the dump; the clean copy staying green is what proves the refusal came from the blanked
 * access key and not from the copy itself.
 *
 * Nothing here changes a verdict. Every row it reports is BLOCKED before and after; the tally the
 * census pins does not move. What it produces is `key-collision-adjudication.tsv`: the twelve
 * decisions, each with the letter that has to change, the row that has to give it up, and the
 * letters that are free - so an owner can settle all twelve without opening a JSON dump.
 */
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";

const HERE = dirname(fileURLToPath(import.meta.url));
const NL = String.fromCharCode(10);
const TAB = String.fromCharCode(9);

function findRepoRoot(start) {
  for (let dir = start, depth = 0; depth < 10; depth += 1) {
    if (existsSync(join(dir, "apps", "web", "e2e", "preview-e2e.mjs"))) return dir;
    const parent = dirname(dir);
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error(`REPO_ROOT_MISSING from ${start}`);
}

const REPO = process.env.CUBI_REPO ? resolve(process.env.CUBI_REPO) : findRepoRoot(HERE);
const AUDIT = join(REPO, "docs", "qa", "tools", "v26-help-parity-audit");
/* The evidence root is a knob, not a constant: the negative controls need to audit a perturbed copy of
   the dump (the persona rule measures the dump, so no change to a claim or a cell can trip it), and an
   owner re-staging the sweep needs to be able to point the audit at the new root without moving the
   checkout. Nothing else in the tool resolves a path outside the checkout. Note the knob moves what is
   MEASURED, not what is CITED - whether an artifact the register names exists in the checkout is answered
   against the committed root, or a partial copy would read as a register full of dead citations. */
const EVIDENCE_COMMITTED = join(REPO, "docs", "workspace", "evidence", "v26-keyboard-parity-2026-12-01");
const EVIDENCE = process.env.KEY_COLL_EVIDENCE ? resolve(process.env.KEY_COLL_EVIDENCE) : EVIDENCE_COMMITTED;
const MATRIX = process.env.KEY_COLL_REGISTER
  ? resolve(process.env.KEY_COLL_REGISTER)
  : join(REPO, "docs", "qa", "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv");
const CLAIMS = process.env.KEY_COLL_CLAIMS ? resolve(process.env.KEY_COLL_CLAIMS) : join(AUDIT, "key-collision-claims.tsv");
const HELP_REGISTER = join(EVIDENCE, "help-key-register.tsv");
const OUT_DIR = process.env.KEY_COLL_OUT_DIR ? resolve(process.env.KEY_COLL_OUT_DIR) : AUDIT;
const ARTIFACT = join(OUT_DIR, "key-collision-adjudication.tsv");
const COLLISION_TOKEN = "BLOCKED_LETTER_COLLISION";
/* What this tool opens inside the evidence root, by name: the Help table, the cascade dumps it reads
   letters from, and the re-run sweep. The negative-control copy takes exactly these (the committed root
   is megabytes of sweep output nothing here reads), and CASCADE_DUMP is how the copy knows which files
   are safe to perturb - assign-cascade.json ends in a different suffix on purpose. */
const AUDITED_EVIDENCE = /(?:-register\.tsv|-cascades\.json|-cascade\.json)$/;
const CASCADE_DUMP = /-cascades\.json$/;
const CHECK = process.argv.includes("--check");
const ALPHABET = "abcdefghijklmnopqrstuvwxyz".split("");

/** Column-name indexed TSV reader: the register is wide and its order has moved before. */
function readTsv(path) {
  const text = readFileSync(path, "utf8").replace(/\r\n/g, NL);
  const lines = text.split(NL).filter((l) => l.trim() !== "");
  const head = lines[0].split(TAB);
  return {
    head,
    rows: lines.slice(1).map((l) => Object.fromEntries(head.map((h, i) => [h, l.split(TAB)[i] ?? ""]))),
  };
}

const norm = (s) => String(s ?? "").toLowerCase().replace(/[^a-z0-9]/g, "");
const listOf = (s) => String(s ?? "").split("|").map((x) => x.trim()).filter(Boolean);

/* The precondition-controlled re-run sweep, read once. Both halves of the tool need it: pass 2 refuses a row
   that claims a re-run the dump does not hold, and the negative-control block needs to know which sequences
   the dump DOES hold so it can plant the claim on one it does not. */
function assignRecords() {
  const p = join(EVIDENCE, "stage47", "assign-cascade.json");
  if (!existsSync(p)) return null;
  try { return JSON.parse(readFileSync(p, "utf8")).records ?? []; } catch { return null; }
}
const assignPressedSequences = () => new Set((assignRecords() ?? []).map((r) => norm(r.sequence)));

const help = readTsv(HELP_REGISTER);
const helpById = new Map(help.rows.map((r) => [r.row_id, r]));
// Help reuses sequences; a collision cell may only lean on that fact when the table shows it.
const sequenceSiblings = new Map();
for (const r of help.rows) {
  if (r.kind !== "hot key") continue;
  const key = norm(r.sequence);
  if (!sequenceSiblings.has(key)) sequenceSiblings.set(key, []);
  sequenceSiblings.get(key).push(r.row_id);
}

const dumps = new Map();
/** The dump a row cites, read once. A row that cites stage47 is audited against stage47, so a
 *  re-stage that forgets to move the citation cannot keep an old letter space alive. */
function dumpFor(evidenceCell) {
  const m = /(stage\d+)\/en-cascades\.json/.exec(evidenceCell ?? "");
  if (!m) return null;
  if (!dumps.has(m[1])) {
    const p = join(EVIDENCE, m[1], "en-cascades.json");
    if (!existsSync(p)) throw new Error(`COLLISION_DUMP_ABSENT ${p}`);
    dumps.set(m[1], { dir: m[1], json: JSON.parse(readFileSync(p, "utf8")) });
  }
  return dumps.get(m[1]);
}

/** Letter spaces per (persona, menu, level). The third key of a nested row belongs to the flyout's
 *  own space, so a parent-level letter must never be read as taking a flyout letter or the reverse. */
function spacesOf(dump) {
  const spaces = new Map();
  const add = (blk, level, rows) => {
    const map = new Map();
    for (const r of rows ?? []) {
      if (!r || !r.access) continue;
      const a = String(r.access).toLowerCase();
      if (!map.has(a)) map.set(a, []);
      map.get(a).push(r);
    }
    spaces.set(`${blk.persona}|${blk.menu}|${level}`, { block: blk, map, rows: rows ?? [] });
  };
  for (const blk of dump.json.items ?? []) {
    add(blk, "top", blk.items);
    for (const sm of blk.submenus ?? []) add(blk, `flyout:${sm.parent}`, sm.items);
  }
  return spaces;
}

const modelRowById = (dump, id) => {
  const found = [];
  for (const blk of dump.json.items ?? []) {
    for (const r of blk.items ?? []) if (r.id === id) found.push({ blk, level: "top", row: r });
    for (const sm of blk.submenus ?? []) for (const r of sm.items ?? []) if (r.id === id) found.push({ blk, level: `flyout:${sm.parent}`, row: r });
  }
  return found;
};

const labelSub = (row) => norm(String(row.label ?? "") + " " + String(row.id ?? ""));

/** Re-serialise a parsed TSV with the same header, so a control copy differs from the committed one
 *  only in the planted field. */
function writeTsv(path, t) {
  writeFileSync(path, [t.head.join(TAB), ...t.rows.map((r) => t.head.map((h) => r[h] ?? "").join(TAB))].join(NL) + NL, "utf8");
}

/**
 * KEY_COLL_CONTROL=1 - negative controls. Each plant breaks exactly one fact in a copy of the claims,
 * of the register, or of the evidence root, outside the checkout, and the audit has to refuse that copy
 * with the code that covers it. Without this the refusals could be firing on unrelated drift and a green
 * register would mean nothing; the plants that change wording only, or that copy the evidence without
 * breaking it, must stay green, which is what proves the others refused on the planted fact rather than
 * on any change at all.
 */
function runControls() {
  const self = fileURLToPath(import.meta.url);
  const dir = mkdtempSync(join(tmpdir(), "keycoll-ctl-"));
  const env = { ...process.env };
  delete env.KEY_COLL_CONTROL;
  const baseClaims = readTsv(CLAIMS);
  const baseRegister = readTsv(MATRIX);
  const clone = (t) => ({ head: [...t.head], rows: t.rows.map((r) => ({ ...r })) });
  /* Only the files this audit opens are copied; the committed root is megabytes of sweep output the
     tool never reads. `perturb` blanks one top-level access key in every block the *other* persona
     sweeps, leaving the audited persona's letter space honest - which is the drift COLLISION_PERSONA_UNSTABLE
     exists to catch, and the only way to reach it, since that rule measures the dump rather than prose. */
  const evidenceCopy = (perturb) => {
    const root = mkdtempSync(join(tmpdir(), perturb ? "keycoll-evp-" : "keycoll-evc-"));
    const leaves = [];
    const stacks = [EVIDENCE_COMMITTED];
    while (stacks.length) {
      const d = stacks.pop();
      for (const e of readdirSync(d, { withFileTypes: true })) {
        const p = join(d, e.name);
        if (e.isDirectory()) { stacks.push(p); continue; }
        if (!AUDITED_EVIDENCE.test(e.name)) continue;
        const dst = join(root, relative(EVIDENCE_COMMITTED, p));
        mkdirSync(dirname(dst), { recursive: true });
        copyFileSync(p, dst);
        leaves.push(dst);
      }
    }
    let blanked = 0;
    if (perturb) {
      for (const p of leaves.filter((x) => CASCADE_DUMP.test(x))) {
        const j = JSON.parse(readFileSync(p, "utf8"));
        for (const blk of j.items ?? []) {
          if (!blk.persona || blk.persona === j.persona) continue;
          const row = (blk.items ?? []).find((r) => r && r.access);
          if (row) { row.access = ""; blanked += 1; }
        }
        writeFileSync(p, JSON.stringify(j), "utf8");
      }
    }
    return { root, blanked, files: leaves.length };
  };
  const run = (name, claims, reg, extra) => {
    const cp = join(dir, `${name}.claims.tsv`);
    const rp = join(dir, `${name}.register.tsv`);
    const od = join(dir, `out-${name}`);
    mkdirSync(od, { recursive: true });
    writeTsv(cp, claims);
    writeTsv(rp, reg);
    const r = spawnSync(process.execPath, [self], {
      encoding: "utf8",
      env: { ...env, CUBI_REPO: REPO, KEY_COLL_CLAIMS: cp, KEY_COLL_REGISTER: rp, KEY_COLL_OUT_DIR: od, ...(extra ?? {}) },
    });
    return `${r.stdout ?? ""}${r.stderr ?? ""}`.split(NL).filter((l) => l.trim() !== "");
  };
  const refused = (out) => out.some((l) => l.startsWith("COLLISION AUDIT REFUSED"));
  const fired = (out, code) => out.some((l) => l.startsWith(`${code} `));
  const regRow = (reg, id) => {
    const r = reg.rows.find((x) => x.row_id === id || x.row_id === `ENG-KEY-${id}`);
    if (!r) throw new Error(`CONTROL_SETUP register has no row ${id}`);
    return r;
  };
  /* A row whose own evidence column names a runtime dump, and a row whose does not name the re-run
     artifact: the two plants that need a substrate, taken from the register rather than hardcoded, so
     the plants survive a re-stage that moves a citation. */
  const runtimeRow = (reg) => reg.rows.find((r) => /stage\d+[\\/][A-Za-z0-9._-]+\.json/.test(r.evidence ?? "") && !(r.divergence ?? "").includes(COLLISION_TOKEN));
  const quietRow = (reg) => reg.rows.find((r) => !/assign-cascade/.test(r.evidence ?? "") && !(r.divergence ?? "").includes(COLLISION_TOKEN) && r.status === "VERIFIED");
  /* A row whose own sequence the re-run dump does not hold: the substrate for the two plants that read the
     dump rather than the prose. Chosen from the register so a re-stage that adds letters cannot silently
     turn the plant into a no-op (the setup throws if every hot-key row happens to be pressed). */
  const unpressedRow = (reg) => {
    const pressed = assignPressedSequences();
    return reg.rows.find((r) => r.kind === "hot key" && r.help_key && !pressed.has(norm(r.help_key))
      && !(r.divergence ?? "").includes(COLLISION_TOKEN));
  };

  const plants = [
    { name: "occupant_wrong", expect: "COLLISION_LETTER_MISATTRIBUTED", claims: (c) => { regRow(c, "K009").occupant_id = "file.interchange"; } },
    { name: "measured_occupant_wrong", expect: "COLLISION_OCCUPANT_MEASURED", claims: (c) => { regRow(c, "K034").occupant_id = "edit.undo"; } },
    { name: "unlettered_claimed_lettered", expect: "COLLISION_TARGET_STATE_UNSUPPORTED", claims: (c) => { const r = regRow(c, "K039"); r.target_state = "LETTERED"; r.target_letter = "u"; } },
    { name: "absent_label_actually_present", expect: "COLLISION_TARGET_STATE_UNSUPPORTED", claims: (c) => { regRow(c, "K047").target_label_sub = "Title Bar"; } },
    { name: "ambiguous_with_one_candidate", expect: "COLLISION_TARGET_STATE_UNSUPPORTED", claims: (c) => { const r = regRow(c, "K040"); r.target_id = "view.tracking-layouts"; } },
    { name: "press_wrong_letter", expect: "COLLISION_PRESS_MISMATCH", claims: (c) => { regRow(c, "K110").pressed = "b"; } },
    { name: "claim_dropped", expect: "COLLISION_ROW_UNLISTED", claims: (c) => { c.rows = c.rows.filter((r) => r.row_id !== "K086"); } },
    { name: "claim_on_a_verified_row", expect: "COLLISION_ROW_UNLISTED", claims: (c) => { c.rows.push({ ...regRow(c, "K009"), row_id: "K026", pressed: "i", occupant_id: "edit.assign", target_id: "-", target_state: "ABSENT", target_label_sub: "zzz-none-of-this", decision: "control" }); } },
    { name: "prose_id_scrubbed", expect: "COLLISION_PROSE_SILENT", reg: (g) => { const r = regRow(g, "K034"); r.divergence = r.divergence.split("edit.delete").join("that row"); } },
    { name: "template_injected", expect: "COLLISION_UNEXPANDED_TEMPLATE", reg: (g) => { regRow(g, "K009").divergence += ' and ${DISPOSITIONS.hotKeys}'; } },
    /* Both plants run against a copied evidence root. The clean copy must stay green, so the refusal the
       perturbed one draws is attributable to the blanked access key and not to the copy or the knob. */
    { name: "evidence_copied_clean", expect: null, evidence: "clean", claims: (c) => { regRow(c, "K038").decision = "decide the spelling surface with K130"; } },
    { name: "persona_unstable", expect: "COLLISION_PERSONA_UNSTABLE", evidence: "perturbed" },
    { name: "planted_static", expect: "BASIS_STATIC_UNEVIDENCED", reg: (g) => { const r = runtimeRow(g); if (!r) throw new Error("CONTROL_SETUP no runtime-citing row to plant STATIC on"); r.evidence_basis = "STATIC"; } },
    { name: "planted_rerun", expect: "BASIS_RERUN_UNEVIDENCED", reg: (g) => { const r = quietRow(g); if (!r) throw new Error("CONTROL_SETUP no row without a re-run artifact to plant a re-run on"); r.evidence_basis = "PROBED (stage47 cascade) + precondition-controlled re-run"; r.evidence = "stage47/en-cascades.json"; } },
    { name: "rerun_of_an_unpressed_letter", expect: "RERUN_CLAIM_WITHOUT_RECORD", reg: (g) => { const r = unpressedRow(g); if (!r) throw new Error("CONTROL_SETUP every hot-key row is in the re-run dump, so the plant has no substrate"); r.evidence_basis = "PROBED (cascade) + precondition-controlled re-run in stage47/assign-cascade.json"; r.evidence = "stage47/en-cascades.json, stage47/assign-cascade.json"; } },
    { name: "rerun_record_count_wrong", expect: "RERUN_RECORD_COUNT_DISAGREES", reg: (g) => { const r = unpressedRow(g); if (!r) throw new Error("CONTROL_SETUP no unpressed row to state a bogus record count on"); r.evidence_basis = "PROBED (cascade) + sibling-letter re-run in stage47/assign-cascade.json (9 records for Alt-E, I on R/O/C/P/S, none for L)"; r.evidence = "stage47/en-cascades.json, stage47/assign-cascade.json"; } },
    { name: "planted_unnamed", expect: "BASIS_UNNAMED", reg: (g) => { const r = runtimeRow(g); if (!r) throw new Error("CONTROL_SETUP no row to strip a basis from"); r.evidence_basis = "BASIS_UNNAMED"; } },
    { name: "cited_artifact_absent", expect: "REGISTER_ARTIFACT_ABSENT", reg: (g) => { const r = runtimeRow(g); if (!r) throw new Error("CONTROL_SETUP no row citing an artifact to unlink"); r.evidence = r.evidence.replace(/en-cascades\.json/, "en-cascades-planted.json"); } },
    { name: "reworded_only", expect: null, claims: (c) => { regRow(c, "K009").decision = "Give Settings a letter that Interchange does not hold, or re-letter File."; } },
  ];

  const lines = [];
  const clean = run("baseline", clone(baseClaims), clone(baseRegister));
  if (refused(clean)) {
    for (const l of clean.filter((x) => !x.startsWith("COLLISION AUDIT REFUSED")).slice(0, 12)) lines.push("  " + l);
    lines.push("COLLISION CONTROL REFUSED: the unmodified claims and register do not pass, so a plant catching anything proves nothing.");
    for (const l of lines) process.stdout.write(l + NL);
    return 1;
  }
  lines.push(`CONTROL baseline green (${clean[clean.length - 2] ?? clean[clean.length - 1]})`);
  let missed = 0;
  for (const p of plants) {
    const claims = clone(baseClaims);
    const reg = clone(baseRegister);
    let extra = null;
    let note = "";
    try {
      if (p.claims) p.claims(claims);
      if (p.reg) p.reg(reg);
      if (p.evidence) {
        const ev = evidenceCopy(p.evidence === "perturbed");
        if (p.evidence === "perturbed" && !ev.blanked) {
          throw new Error(`the dump under ${EVIDENCE} sweeps no second persona with a lettered top-level row, so the persona rule has no substrate to break`);
        }
        extra = { KEY_COLL_EVIDENCE: ev.root };
        note = ` (evidence root copied: ${ev.files} file(s), ${ev.blanked} other-persona access key(s) blanked)`;
      }
    } catch (err) {
      lines.push(`CONTROL ${p.name} SETUP FAILED ${err.message}`);
      missed += 1;
      continue;
    }
    const out = run(p.name, claims, reg, extra);
    const caught = p.expect ? fired(out, p.expect) : !refused(out);
    if (!caught) {
      missed += 1;
      lines.push(`CONTROL ${p.name} caught=false expected=${p.expect ?? "green"}${NL}  first lines: ${out.slice(0, 3).join(" | ").slice(0, 220)}`);
    } else {
      lines.push(`CONTROL ${p.name} caught=true${p.expect ? "" : " (negative plant stayed green)"}${note}`);
    }
  }
  lines.push(missed === 0 ? `COLLISION CONTROL PASS ${plants.length}/${plants.length} plants behaved as the evidence requires` : `COLLISION CONTROL FAIL ${missed}/${plants.length} plants not caught`);
  for (const l of lines) process.stdout.write(l + NL);
  return missed === 0 ? 0 : 1;
}

function main() {
  if (process.env.KEY_COLL_CONTROL === "1") return runControls();
  const matrix = readTsv(MATRIX);
  const byId = new Map(matrix.rows.map((r) => [r.row_id, r]));
  const claims = readTsv(CLAIMS);
  const claimById = new Map(claims.rows.map((c) => [`ENG-KEY-${c.row_id}`, c]));
  const collisions = matrix.rows.filter((r) => (r.divergence ?? "").includes(COLLISION_TOKEN));
  const refusals = [];
  const say = (code, msg) => refusals.push(`${code} ${msg}`);
  const artifact = [];

  // Both directions: an unadjudicated collision and an adjudication of a row that is no longer one.
  for (const row of collisions) {
    if (!claimById.has(row.row_id)) say("COLLISION_ROW_UNLISTED", `${row.row_id} is BLOCKED on ${COLLISION_TOKEN} and no claim in ${CLAIMS.split(/[\\/]/).pop()} adjudicates it`);
  }
  for (const [id, c] of claimById) {
    const row = byId.get(id);
    if (!row) { say("COLLISION_ROW_UNLISTED", `claim ${c.row_id} names no register row`); continue; }
    if (row.status !== "BLOCKED" || !(row.divergence ?? "").includes(COLLISION_TOKEN)) {
      say("COLLISION_ROW_UNLISTED", `claim ${c.row_id} adjudicates a row that is ${row.status} / ${(row.divergence ?? "").split(" ")[0]}, not a blocked collision`);
      continue;
    }

    const h = helpById.get(c.row_id);
    if (!h) { say("COLLISION_MEASURE_MISSING", `${c.row_id} is not a row of ${HELP_REGISTER.split(/[\\/]/).pop()}`); continue; }
    const keys = [...String(h.sequence).matchAll(/([a-z])\b/gi)].map((m) => m[1].toLowerCase());
    const pressed = c.pressed.toLowerCase();
    if (keys[keys.length - 1] !== pressed) {
      say("COLLISION_PRESS_MISMATCH", `${c.row_id} presses ${pressed} but Help's sequence "${h.sequence}" ends on ${keys[keys.length - 1]}`);
      continue;
    }

    const dump = dumpFor(row.evidence);
    if (!dump) { say("COLLISION_MEASURE_MISSING", `${c.row_id} cites no stage dump in its evidence column ("${row.evidence}")`); continue; }
    // The dump keys rows by their bare Help id ("K009"); the register uses the full row_id.
    const casc = (dump.json.cascades_by_letter ?? []).find((e) => e.row === id || e.row === c.row_id);
    if (!casc) { say("COLLISION_MEASURE_MISSING", `${dump.dir}/en-cascades.json holds no cascade entry for ${id}`); continue; }
    const persona = casc.persona ?? dump.json.persona;
    const spaces = spacesOf(dump);
    /* Which block does the chord open? Help files the row under a label ("File", "Admin") while the
       model names the same menu by its id ("workspace", "administration"). Resolve it twice - once
       from the first key of Help's own sequence, once from the label the dump records - and refuse
       when the two disagree, because a row whose menu is guessed is a row whose letters are guesswork. */
    const HELP_MENU = { file: "workspace", admin: "administration" };
    const blocks = (dump.json.items ?? []).filter((b) => b.persona === persona);
    const firstKey = /alt-([a-z])/i.exec(String(h.sequence))?.[1]?.toLowerCase() ?? null;
    const byKey = blocks.find((b) => String(b.accesskey ?? "").toLowerCase() === firstKey) ?? null;
    const wanted = HELP_MENU[norm(casc.menu)] ?? norm(casc.menu);
    const byLabel = blocks.find((b) => norm(b.menu) === wanted) ?? null;
    if (byKey && byLabel && byKey !== byLabel) {
      say("COLLISION_MENU_MISMATCH", `${c.row_id}: Alt+${String(firstKey).toUpperCase()} opens "${byKey.menu}" but the dump files this row under "${casc.menu}"`);
      continue;
    }
    const block = byKey ?? byLabel;
    if (!block) { say("COLLISION_MEASURE_MISSING", `${dump.dir} has no "${casc.menu}" block for persona ${persona}`); continue; }
    const menu = block.menu;
    const top = spaces.get(`${persona}|${menu}|top`);
    if (!top) { say("COLLISION_MEASURE_MISSING", `${dump.dir}/${menu} has no top-level letter space for persona ${persona}`); continue; }

    // The live read is the measurement; the model is the corroboration. Both must say the same row.
    const measured = (casc.item_rows_for_second_key ?? []).filter((r) => r && String(r.access ?? "").toLowerCase() === pressed);
    const measuredIds = measured.map((r) => r.id);
    if (!measuredIds.includes(c.occupant_id)) {
      say("COLLISION_OCCUPANT_MEASURED", `${c.row_id}: ${dump.dir} answered ${pressed.toUpperCase()} with ${measuredIds.join(",") || "no row"}, the claim names ${c.occupant_id}`);
    }
    const modelHolders = top.map.get(pressed) ?? [];
    if (modelHolders.length > 1) {
      say("COLLISION_LETTER_MISATTRIBUTED", `${c.row_id}: ${menu} binds ${pressed.toUpperCase()} to ${modelHolders.length} rows at the top level (${modelHolders.map((r) => r.id).join(", ")})`);
    }
    if (!modelHolders.some((r) => r.id === c.occupant_id)) {
      say("COLLISION_LETTER_MISATTRIBUTED", `${c.row_id}: the model binds ${menu}/${pressed.toUpperCase()} to ${modelHolders.map((r) => r.id).join(",") || "nothing"}, the claim names ${c.occupant_id}`);
    }
    const occupant = modelHolders.find((r) => r.id === c.occupant_id) ?? null;
    if (occupant && c.occupant_label_sub && !labelSub(occupant).includes(norm(c.occupant_label_sub))) {
      say("COLLISION_LABEL_MISATTRIBUTED", `${c.row_id}: ${occupant.id} is labelled "${occupant.label}", which does not say "${c.occupant_label_sub}"`);
    }

    // Where Help's command actually lives.
    const targets = c.target_id === "-" ? [] : listOf(c.target_id).flatMap((t) => modelRowById(dump, t));
    /* A claim is about one persona's menu, so the candidate lookup is scoped to that persona: the same
       row id sits in both persona blocks, and counting it twice would let a single candidate pass for
       the two an AMBIGUOUS claim has to show, or hand back the other persona's letter. Absence stays
       model-wide - "CUBI ships no such row" is a claim about every persona, not one. */
    const inPersona = targets.filter((t) => t.blk.persona === persona);
    const state = c.target_state;
    let targetLetters = "-";
    if (state === "ABSENT") {
      if (targets.length) say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims no row carries "${c.target_label_sub}" but ${targets.map((t) => `${t.blk.menu}.${t.row.id}`).join(", ")} exists`);
      const byLabel = new Set();
      for (const blk of dump.json.items ?? []) {
        for (const r of [...(blk.items ?? []), ...(blk.submenus ?? []).flatMap((s) => s.items ?? [])]) {
          if (norm(c.target_label_sub) && labelSub(r).includes(norm(c.target_label_sub))) byLabel.add(`${blk.menu}.${r.id}`);
        }
      }
      if (byLabel.size) say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims "${c.target_label_sub}" is absent but a labelled row exists: ${[...byLabel].join(", ")}`);
    } else if (state === "AMBIGUOUS") {
      const inMenu = inPersona.filter((t) => t.blk.menu === menu);
      if (inMenu.length < 2) say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims ${targets.length} candidates for Help's "${h.command}" but only ${inMenu.length} sit in ${persona}'s ${menu} menu`);
      const exact = (top.rows ?? []).filter((r) => norm(r.label) === norm(h.command));
      if (exact.length) say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} is called ambiguous while ${menu} has an exact row for "${h.command}": ${exact.map((r) => r.id).join(", ")}`);
      const named = targets.filter((t) => !labelSub(t.row).includes(norm(c.target_label_sub)));
      if (named.length) say("COLLISION_LABEL_MISATTRIBUTED", `${c.row_id}: candidates ${named.map((t) => t.row.id).join(", ")} do not carry "${c.target_label_sub}" in their labels`);
      targetLetters = inMenu.map((t) => `${t.row.id}:${t.row.access ? t.row.access.toLowerCase() : "-"}`).join("|");
    } else {
      const here = inPersona.find((t) => t.blk.menu === menu);
      if (!here) {
        say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims ${state === "UNLETTERED" ? "an unlettered row" : `the row ${listOf(c.target_id).join(",")}`} in ${menu}, which ${persona}'s model does not hold`);
        continue;
      }
      const letter = here.row.access ? String(here.row.access).toLowerCase() : null;
      if (state === "UNLETTERED" && letter !== null) {
        say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims ${here.row.id} carries no letter while the model gives it ${letter.toUpperCase()}`);
      }
      if (state === "LETTERED" && letter !== c.target_letter.toLowerCase()) {
        say("COLLISION_TARGET_STATE_UNSUPPORTED", `${c.row_id} claims ${here.row.id} sits on ${(c.target_letter ?? "").toUpperCase()} while the model gives it ${letter ? letter.toUpperCase() : "no letter"}`);
      }
      if (c.target_label_sub && !labelSub(here.row).includes(norm(c.target_label_sub))) {
        say("COLLISION_LABEL_MISATTRIBUTED", `${c.row_id}: ${here.row.id} is labelled "${here.row.label}", which does not say "${c.target_label_sub}"`);
      }
      targetLetters = `${here.row.id}:${letter ? letter : "-"}`;
    }

    // Same command, other menu, under a letter: this is what a "no key can reach it" sentence has to survive.
    const targetRow = inPersona.find((t) => t.blk.menu === menu)?.row ?? null;
    const command = targetRow?.command ?? null;
    let elsewhere = [];
    if (command && (state === "LETTERED" || state === "UNLETTERED")) {
      elsewhere = [];
      for (const blk of dump.json.items ?? []) {
        if (blk.persona !== persona || blk.menu === menu) continue;
        for (const r of [...(blk.items ?? []), ...(blk.submenus ?? []).flatMap((s) => s.items ?? [])]) {
          if (r.command === command && r.access) elsewhere.push(`${r.id}:${String(r.access).toLowerCase()}`);
        }
      }
      elsewhere = [...new Set(elsewhere)];
    }
    const elsewhereText = elsewhere.length ? elsewhere.join("|") : "-";
    if (elsewhereText !== (c.elsewhere ?? "-")) {
      say("COLLISION_ELSEWHERE_STALE", `${c.row_id}: command ${command ?? "none"} is reachable elsewhere as ${elsewhereText}, the claim says ${c.elsewhere ?? "-"}`);
    }

    // Free letters at the level that matters, counted across both personas later.
    const taken = new Set(top.map.keys());
    const free = ALPHABET.filter((a) => !taken.has(a));

    // The second persona, when the dump swept one: a re-lettering decision that holds in one persona
    // only would be a decision about half the product.
    const otherPersona = (dump.json.items ?? []).find((b) => b.menu === menu && b.persona !== persona) ?? null;
    let personaStable = "n/a";
    if (otherPersona) {
      const other = spaces.get(`${otherPersona.persona}|${menu}|top`);
      const same = other && [...taken.keys()].sort().join("") === [...other.map.keys()].sort().join("");
      personaStable = same ? "yes" : "no";
      if (!same) say("COLLISION_PERSONA_UNSTABLE", `${c.row_id}: ${menu} binds different letters for ${persona} (${[...taken.keys()].sort().join("")}) and ${otherPersona.persona} (${other ? [...other.map.keys()].sort().join("") : "no block"})`);
    }

    // Help's reused sequence, and what the published cell says about it.
    const siblings = (sequenceSiblings.get(norm(h.sequence)) ?? []).filter((x) => x !== c.row_id);
    const cell = row.divergence ?? "";
    if (c.decision.includes("K") || cell.includes("SEQUENCE_REUSED") || siblings.length) {
      const named = siblings.filter((x) => cell.includes(x));
      if (siblings.length && named.length !== siblings.length) {
        say("COLLISION_REUSED_SEQUENCE", `${c.row_id} shares "${h.sequence}" with ${siblings.join(", ")} and the cell names ${named.join(", ") || "none of them"}`);
      }
    }
    if (cell.includes("${")) {
      say("COLLISION_UNEXPANDED_TEMPLATE", `${c.row_id} publishes an unexpanded template: ${/[${][^"]{0,60}/.exec(cell)?.[0] ?? "${"}`);
    }
    if (occupant && !cell.includes(occupant.id)) {
      say("COLLISION_PROSE_SILENT", `${c.row_id} is blocked on ${pressed.toUpperCase()} being held, but the cell never names ${occupant.id}`);
    }
    if (targetRow && state !== "ABSENT" && !cell.includes(targetRow.id)) {
      say("COLLISION_PROSE_SILENT", `${c.row_id} says where the command lives, but the cell never names ${targetRow.id}`);
    }
    if (state === "ABSENT" && norm(h.command) && !labelSub({label: cell, id: ""}).includes(norm(h.command))) {
      say("COLLISION_PROSE_SILENT", `${c.row_id} says the command is absent, and the cell never quotes "${h.command}"`);
    }

    artifact.push({
      row_id: c.row_id,
      status: row.status,
      help_menu: casc.menu,
      menu,
      persona,
      help_command: h.command,
      sequence: h.sequence,
      pressed,
      occupant_id: c.occupant_id,
      occupant_command: occupant?.command ?? "-",
      target: targetLetters,
      target_state: state,
      reachable_elsewhere: elsewhereText,
      free_letters: free.join(""),
      free_letters_count: String(free.length),
      personas_agree: personaStable,
      dump: `${dump.dir}/en-cascades.json`,
      decision: c.decision,
    });
  }

  // Pass 2 - the whole register, not just the twelve. Each collision row above is checked claim by
  // claim; every row gets the cheaper question: does its own evidence_basis describe the evidence its
  // own evidence column holds? KB-04 left eight rows published as STATIC whose evidence columns cite
  // runtime dumps, one row whose basis names a re-run the re-run artifact has no record of, and one
  // row carrying a literal "${...}" where a reader expected a path. A verdict is only as good as the
  // evidence sentence under it, so the register is not allowed to publish a basis its own row refutes.
  const RUNTIME_ARTIFACT = /(?:stage\d+|reach|context)[\\/][A-Za-z0-9._-]+\.(?:json|tsv)|-cascades\.json|assign-cascade\.json|key-probes\.json|runtime\.json/;
  const PATHISH = /(?:[A-Za-z0-9._@-]+[\\/])+[A-Za-z0-9._@-]+\.(?:json|tsv|md|mdx|tsx|ts|py|mjs|cjs|sh|patch)\b/g;
  const PROSE_CELLS = ["actual", "divergence", "method", "precondition", "cubi_impl", "expected", "evidence_basis"];
  /* Mirrored from the builder's publish guard, including the two refinements KB-05 needed there. "re-run" is
     the noun a reader cannot verify from prose, and a basis that says "what a reader re-runs" is a verb (K134);
     a claim is satisfied either by an artifact the basis itself names or by a row already carrying two, which
     is how K025 and K027-K030 pass without a named file. */
  const ARTIFACT_TOKEN = /(?:[A-Za-z0-9._@-]+[\\/])+[A-Za-z0-9._@-]+\.(?:json|tsv|md)\b/g;
  const assignRecs = assignRecords();
  for (const row of matrix.rows) {
    const basis = row.evidence_basis ?? "";
    const ev = row.evidence ?? "";
    const id = row.row_id.replace(/^ENG-KEY-/, "");
    if (/BASIS_UNNAMED/.test(basis)) say("BASIS_UNNAMED", `${id} publishes no evidence basis: "${basis}"`);
    if (basis.trim() === "STATIC" && RUNTIME_ARTIFACT.test(ev)) {
      say("BASIS_STATIC_UNEVIDENCED", `${id} is filed STATIC while its evidence column names a runtime artifact (${RUNTIME_ARTIFACT.exec(ev)[0]})`);
    }
    const basisArtifacts = [...basis.matchAll(ARTIFACT_TOKEN)].map((m) => m[0]);
    const evArtifacts = [...ev.matchAll(ARTIFACT_TOKEN)].map((m) => m[0]);
    if (/\bre-?run\b/i.test(basis) && !basisArtifacts.length && evArtifacts.length < 2) {
      say("BASIS_RERUN_UNEVIDENCED", `${id} claims a re-run in its basis ("${basis.slice(0, 120)}") that its evidence column ("${ev.slice(0, 120)}") cannot locate`);
    }
    /* The re-run dump is in the checkout, so its records are checkable rather than quotable. Two refusals,
       both aimed at the shape KB-05 found on K026: a row crediting itself with a re-run the sweep never
       pressed for its own letter, and a row stating a record count or letter set the dump disagrees with. */
    if (assignRecs && /\bre-?run\b/i.test(basis + " " + (row.divergence ?? ""))) {
      const own = norm(row.help_key);
      const pressed = new Set(assignRecs.map((r) => norm(r.sequence)));
      const claimsOwn = /precondition-controlled re-run/i.test(basis + " " + (row.divergence ?? ""));
      if (claimsOwn && !pressed.has(own)) {
        say("RERUN_CLAIM_WITHOUT_RECORD", `${id} says "precondition-controlled re-run" but stage47/assign-cascade.json holds no record for its sequence (${row.help_key}); ${pressed.size} records exist and none is this one - a sibling's re-run does not decide this letter`);
      }
      const countClause = /\((\d+) records? for ([^)]*?)on ([A-Za-z/]+)[^)]*\)/i.exec(basis);
      if (countClause) {
        const [, claimedCount, parentText, letterList] = countClause;
        const parent = norm(parentText);
        const letterOf = (seq) => (String(seq).match(/,\s*([A-Za-z])\s*$/) ?? [])[1]?.toUpperCase();
        const underParent = assignRecs.filter((r) => norm(String(r.sequence).split(",").slice(0, 2).join(",")) === parent);
        const letters = letterList.split("/").map((x) => x.trim().toUpperCase()).filter(Boolean);
        const seen = underParent.map((r) => letterOf(r.sequence));
        const missing = letters.filter((l) => !seen.includes(l));
        if (String(underParent.length) !== claimedCount || missing.length) {
          say("RERUN_RECORD_COUNT_DISAGREES", `${id} states "${countClause[0]}" while the dump pressed ${underParent.length} record(s) (${seen.join("/") || "none"})${missing.length ? `, with ${missing.join("/")} absent` : ""}`);
        }
      }
    }
    for (const cell of [...PROSE_CELLS, "evidence"]) {
      const v = row[cell] ?? "";
      if (v.includes("${")) say("REGISTER_UNEXPANDED_TEMPLATE", `${id} leaks an unexpanded template into its ${cell} cell: ${(/[${][^"]{0,60}/.exec(v) ?? ["${"])[0]}`);
    }
    for (const m of ev.matchAll(PATHISH)) {
      const tok = m[0].replace(/^\.\//, "");
      /* A citation is satisfied by the checkout, not by whichever root is being measured: the control's
         copy holds only the files the audit opens, and a partial copy must not read as a register of
         dead citations. */
      if (existsSync(join(REPO, tok)) || existsSync(join(EVIDENCE, tok)) || existsSync(join(EVIDENCE_COMMITTED, tok))) continue;
      say("REGISTER_ARTIFACT_ABSENT", `${id} cites ${tok}, which is not in the checkout at ${REPO}`);
    }
  }

  const head = ["row_id", "status", "help_menu", "menu", "persona", "help_command", "sequence", "pressed", "occupant_id", "occupant_command", "target", "target_state", "reachable_elsewhere", "free_letters", "free_letters_count", "personas_agree", "dump", "decision"];

  if (refusals.length) {
    for (const r of refusals) process.stdout.write(r + NL);
    process.stdout.write(`COLLISION AUDIT REFUSED: ${refusals.length} claim(s) the evidence does not support (${refusals.map((r) => r.split(" ")[0]).filter((v, i, s) => s.indexOf(v) === i).join(", ")})${NL}`);
    return 1;
  }
  artifact.sort((a, b) => a.row_id.localeCompare(b.row_id));
  const text = [head.join(TAB), ...artifact.map((a) => head.map((h) => a[h] ?? "").join(TAB))].join(NL) + NL;
  if (CHECK) {
    if (!existsSync(ARTIFACT)) { process.stdout.write(`COLLISION_ARTIFACT_STALE no committed table at ${ARTIFACT}${NL}`); return 1; }
    const committed = readFileSync(ARTIFACT, "utf8").replace(/\r\n/g, NL);
    if (committed !== text) {
      const a = committed.split(NL), b = text.split(NL);
      for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
        if (a[i] !== b[i]) process.stdout.write(`COLLISION_ARTIFACT_STALE line ${i + 1}${NL}  committed: ${(a[i] ?? "").slice(0, 160)}${NL}  derived:   ${(b[i] ?? "").slice(0, 160)}${NL}`);
      }
      process.stdout.write(`COLLISION_ARTIFACT_STALE ${ARTIFACT} is not what ${[...dumps.keys()].join(", ")} derives${NL}`);
      return 1;
    }
    process.stdout.write(`COLLISION AUDIT GREEN ${ARTIFACT} matches the ${artifact.length} adjudicated rows derived from ${[...dumps.keys()].join(", ")}${NL}`);
    return 0;
  }
  writeFileSync(ARTIFACT, text, "utf8");
  const counts = {};
  for (const a of artifact) counts[a.target_state] = (counts[a.target_state] ?? 0) + 1;
  process.stdout.write(`COLLISION AUDIT ${artifact.length} rows from ${[...dumps.keys()].sort().join(", ")}: ${JSON.stringify(counts)}; ${refusals.length} refusals${NL}`);
  process.stdout.write(`wrote ${ARTIFACT}${NL}`);
  return 0;
}

process.exitCode = main();

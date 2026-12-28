#!/usr/bin/env node
/**
 * KB-06: adjudicate the register's MENU_ABSENT_BY_PRODUCT_DECISION rows from the evidence they cite, and
 * hold every row in the register to the citation standard that family showed was missing.
 *
 * Why this exists. Seventeen rows (K068-K084) carry one shared sentence: Help's Enterprise menu "has no
 * CUBI counterpart on Alt+N" because commit 8235b8a removed that menu by design. Two things are wrong
 * with that, and both are measurable rather than editorial. First, the same rows' own `cubi_impl` cell
 * lists `organization=Alt+O` as a live runtime menu - the menu id was dropped at 8235b8af2 (#2138/#2168,
 * 2026-11-26) and re-shipped two days later at ee90abf89 (#2175, 2026-11-28) on Alt+O, and the blueprint
 * the register cites elsewhere says so directly (p6-to-cubi-mapping-matrix.md:14, "| Enterprise |
 * Organization |"). Six of the seventeen commands therefore DO have a measured successor - Resources,
 * Roles, Calendars and OBS inside that block, plus two candidates in other menus - and a row that hides
 * them tells the owner to build something the product already ships. Second, the basis for all seventeen
 * is the bare class label "PROBED menu model per persona + STATIC menu definition": it names no artifact,
 * no head, and no document, while the evidence column cites `reach/reach-cascades.json`, a six-record
 * dump that holds exactly one of these seventeen sequences. That is the same defect KB-05 found on K026,
 * so it is fixed in the instrument and regenerated, not relabelled - and because the instrument now
 * refuses it, pass 2 asks the question of all 136 rows rather than of the seventeen.
 *
 * What gets re-derived per Enterprise row, from the committed dumps:
 *
 *   - that Alt+N opens nothing: every stage47 Alt-N record has menu_opened_by_first_key=false and
 *     item_rows_for_second_key=[], and neither persona's model block carries access key "n"
 *     (planner efhoptv, project_administrator aefhoptv);
 *   - what the chord degenerates into instead: with Alt held into the second key the shell reads that
 *     letter as its own accelerator, so Alt-N, P switches to the Project menu, Alt-N, O to Organization,
 *     Alt-N, V to View - taken from the record's own activation channels, per row;
 *   - where the command lives today, by comparing Help's command text to every measured menu label
 *     (EQUAL / PREFIX / ALL-STEM match, per persona, with the row's letter and disabled state);
 *   - whether the cited product decision is reachable and is the commit the cell names, from git itself;
 *   - whether each cited blueprint line still says what the cell quotes, including the five rows that
 *     claim the blueprint says nothing at all.
 *
 * `key-enterprise-claims.tsv` is the hand-authored half (one row per Enterprise row: the probe facts, the
 * successor class and reference, the blueprint citation, and the decision asked of the owner). Refusals:
 *
 *   ENTERPRISE_ROW_UNLISTED            a MENU_ABSENT row with no claim, or a claim no longer in that class
 *   ENTERPRISE_MENU_LETTER_MISMATCH    the claim's letter or command is not the sequence Help's row carries
 *   ENTERPRISE_PROBE_RECORD_ABSENT     the dump holds no record for the sequence the claim says it holds
 *   ENTERPRISE_MENU_OPENED_CLAIMED     the claim says the menu opened (or the letter is exposed) against
 *                                      what the record and both persona models say
 *   ENTERPRISE_SECOND_KEY_UNSUNG       the claim's second-key effect is not a channel that record measured
 *   ENTERPRISE_SUCCESSOR_CLASS_WRONG   the ALT_O_LETTERED / ALT_O_BLOCKED / OTHER_MENU_CANDIDATE /
 *                                      NOT_MODELLED split is contradicted by the measured labels
 *   ENTERPRISE_SUCCESSOR_UNSUPPORTED   the named successor is not a label match the model holds
 *   ENTERPRISE_SUCCESSOR_MISLETTERED   the model binds a different letter than the claim says
 *   ENTERPRISE_PERSONA_SPLIT           the personas named do not both reach the successor claimed
 *   ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED  a cited mapping-matrix line does not carry the quoted fields, or
 *                                      a "none" cite is contradicted by the phrase appearing in the matrix
 *   ENTERPRISE_DECISION_COMMIT_UNREACHABLE the commit the cell leans on cannot be resolved, or is not an
 *                                      ancestor of this checkout
 *   ENTERPRISE_REMOVED_CLAIM_CONTRADICTED  the cell says the family was removed while the model renders it
 *                                      live and no cell names the live menu
 *   ENTERPRISE_PROSE_SILENT            the published cells do not name the successor the evidence finds
 *   ENTERPRISE_SEQUENCE_REUSED_UNSUNG  two rows share one probe record and the cell names neither
 *
 * Pass 2, all 136 rows, each with its own code:
 *
 *   REGISTER_REACH_CITE_WITHOUT_RECORD the evidence column cites reach/reach-cascades.json, a dump with
 *                                      six records, for a sequence that dump never pressed
 *   BASIS_PROBED_WITHOUT_ARTIFACT      a PROBED leg that names no artifact, harness, or CI run anywhere on
 *                                      the row (basis or evidence)
 *   BASIS_PROBED_WITHOUT_HEAD          a PROBED leg whose artifact is named but never tied to the head it
 *                                      was taken on
 *   BASIS_STATIC_WITHOUT_DOCUMENT      a STATIC leg that names no document, table, or scan target
 *   BASIS_HEAD_NOT_RECORDED            a head the row names that no dump under the evidence root records
 *                                      and git cannot resolve
 *   REGISTER_ARTIFACT_ABSENT           the row cites a file that is not tracked in this checkout
 *   ENTERPRISE_UNEXPANDED_TEMPLATE     a published cell still carries a literal "${"
 *   ENTERPRISE_AUDIT_STALE             the committed adjudication table is not what the evidence derives
 *
 * `KEY_ENT_CONTROL=1` plants every shape above into a copy of the claims, of the register, or of the
 * evidence root outside the checkout (`KEY_ENT_EVIDENCE` moves what is MEASURED, never what is CITED) and
 * refuses to pass unless each one is caught, with two plants that must stay green: the untouched copy, and
 * a NOT_MODELLED row whose absence the model really does support. Without the green plants a refusal could
 * be firing on any drift at all.
 *
 * Nothing here moves a verdict. All seventeen rows are DOCUMENTED DIVERGENCE before and after, and the
 * tally the census pins (91 / 21 / 24) does not move. What it produces is `key-enterprise-adjudication.tsv`
 * - seventeen decisions, each with the successor the model holds or the absence the model proves, which the
 * builder then reads so the published cells and the evidence cannot drift apart.
 */
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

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
const AUDIT_DIR = join(REPO, "docs", "qa", "tools", "v26-help-parity-audit");
const EVIDENCE_COMMITTED = join(REPO, "docs", "workspace", "evidence", "v26-keyboard-parity-2026-12-01");
/* Every input path is resolved when it is USED, not when this file is imported. `key-enterprise-controls.mjs`
   runs the audit dozens of times inside one process against different copies, and a module-level constant
   would freeze the first register it saw: the plants would all be judging the same file. The knobs stay the
   same ones a shell run passes (KEY_ENT_EVIDENCE moves what is MEASURED, never what is CITED). */
const evidenceRoot = () => (process.env.KEY_ENT_EVIDENCE ? resolve(process.env.KEY_ENT_EVIDENCE) : EVIDENCE_COMMITTED);
const matrixPath = () => (process.env.KEY_ENT_REGISTER ? resolve(process.env.KEY_ENT_REGISTER) : join(REPO, "docs", "qa", "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv"));
const claimsPath = () => (process.env.KEY_ENT_CLAIMS ? resolve(process.env.KEY_ENT_CLAIMS) : join(AUDIT_DIR, "key-enterprise-claims.tsv"));
const outDirPath = () => (process.env.KEY_ENT_OUT_DIR ? resolve(process.env.KEY_ENT_OUT_DIR) : AUDIT_DIR);
const artifactPath = () => join(outDirPath(), "key-enterprise-adjudication.tsv");
const MATRIX_DOC = join(REPO, "docs", "workspace", "architecture", "p6-to-cubi-mapping-matrix.md");
const SHELL_FILE = "apps/web/src/workspace-desktop-shell.ts";
const CLASS_TOKEN = "MENU_ABSENT_BY_PRODUCT_DECISION";
const REACH_CITE = /reach\/reach-cascades\.json/;
const ARTIFACT_NAME = /[A-Za-z0-9_./-]+\.(?:json|tsv|md|py|mjs|ts)\b/i;
const RUN_REF = /github-actions run \d|apps\/web\/e2e\/[a-z0-9._-]+|e2e S\d|LOCAL_RUNTIME|CI leg run \d|run \d{8,}/i;
const HEAD_REF = /(?:(?:gitHead|testedCodeSha|evidenceCommitSha|commit|head|sha|main)\s+(?:main\s+)?[0-9a-f]{7,40}\b|\bon\s+(?:main\s+)?[0-9a-f]{7,40}\b|\brun\s+\d{8,}\b)/i;
const HEAD_VALUE = /(?:(?:gitHead|testedCodeSha|evidenceCommitSha|commit|head|sha|main)\s+(?:main\s+)?([0-9a-f]{7,40})|\bon\s+(?:main\s+)?([0-9a-f]{7,40}))\b/gi;
const STATIC_DOC = /(docs\/|apps\/|engineering-v26|pages\.txt|cubi-shortcut-catalogue|catalogue|scan|table|inventory|:[0-9]|row \d|lines? [0-9])/i;

const read = (p) => readFileSync(p, "utf8").replace(/\r\n/g, NL);
const git = (args) => spawnSync("git", args, { cwd: REPO, encoding: "utf8" });
/* Labels and cites are compared on what a reader sees: the ellipsis both locales end with, the shortcut
   hint some labels carry ("Level Resources… Shift+F9"), the quotes and backticks the matrix wraps its terms
   in, and Persian script are all folded away before matching. Codepoints, not ASCII - the KB-05 lesson was
   that an ASCII compare calls every truncated label a mismatch. */
function norm(s) {
  return String(s ?? "")
    .replace(/[⋯]/g, " ")
    .replace(/(?:shift|ctrl|alt|win|cmd)\+[a-z0-9]+/gi, " ")
    .replace(/[",':;!?()·›‹`|>]/g, " ")
    .replace(/[؀-ۿݍ-ݏﲍﻼ-]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}
const normSeq = (s) => String(s ?? "").toUpperCase().replace(/[^A-Z0-9]/g, "");
const stem = (w) => (/(?:ies)$/.test(w) ? w.replace(/ies$/, "y") : w.replace(/(?:es|s)$/, ""));

function readTable(p) {
  const lines = read(p).trimEnd().split(NL);
  const head = lines[0].split(TAB);
  return { head, rows: lines.slice(1).filter((l) => l.trim()).map((l) => l.split(TAB)), at: (n) => head.indexOf(n) };
}

/* ---------------------------------------------------------------- evidence */

/* Two scans cost more than the whole rest of an audit and do not depend on which copy is under it: the head
   sweep over the committed evidence root and `git ls-files`. Both are memoized for the process, which is what
   lets the controls run thirty audits in one process instead of thirty children. The committed root is tracked
   content, so a value cannot go stale inside a single run. */
const SCAN = { heads: null, tracked: null };

function loadEvidence() {
  const EV = evidenceRoot();
  const stage = JSON.parse(read(join(EV, "stage47", "en-cascades.json")));
  const reach = JSON.parse(read(join(EV, "reach", "reach-cascades.json")));
  let runtime = null;
  try { runtime = JSON.parse(read(join(EV, "stage47", "runtime.json"))); } catch { runtime = null; }
  const blocksFor = (persona) => (persona === "planner" ? stage.menu_model : stage.menu_model_admin) ?? [];
  const items = [];
  for (const blk of stage.items ?? []) {
    for (const it of blk.items ?? []) {
      if (!it || !it.id) continue;
      items.push({ id: it.id, menu: blk.menu, persona: blk.persona === "planner" ? "planner" : "admin", label: it.label, access: it.access ?? null, disabled: !!it.disabled, window: it.window ?? null, command: it.command ?? null });
    }
  }
  const cascades = (stage.cascades ?? []).filter((c) => normSeq(String(c.sequence ?? "")).startsWith("ALTN"));
  /* every head any dump under the evidence root records - a row may only name a head an artifact carries */
  if (!SCAN.heads) {
    SCAN.heads = new Set();
    for (const f of readdirSync(EVIDENCE_COMMITTED, { recursive: true, encoding: "utf8" })) {
      if (!f.endsWith(".json")) continue;
      for (const m of read(join(EVIDENCE_COMMITTED, f)).matchAll(/"(?:gitHead|testedCodeSha|evidenceCommitSha|head_sha|codeHead)"\s*:\s*"([0-9a-f]{7,40})"/g)) SCAN.heads.add(m[1].slice(0, 7));
    }
  }
  const heads = SCAN.heads;
  if (!SCAN.tracked) {
    SCAN.tracked = new Map();
    for (const f of (git(["ls-files"])?.stdout ?? "").split(NL)) {
      if (!f) continue;
      const b = f.split("/").pop();
      if (!SCAN.tracked.has(b)) SCAN.tracked.set(b, []);
      SCAN.tracked.get(b).push(f);
    }
  }
  const trackedBase = SCAN.tracked;
  const orgBlock = blocksFor("planner").find((m) => m.id === "organization") ?? blocksFor("project_administrator").find((m) => m.id === "organization") ?? null;
  /* which chord reaches a measured row: the menu's own access key plus the row's letter */
  const menuLetter = new Map();
  for (const persona of ["planner", "project_administrator"]) {
    for (const m of blocksFor(persona)) if (m.id && m.accesskey) if (!menuLetter.has(m.id)) menuLetter.set(m.id, String(m.accesskey).toLowerCase());
  }
  return {
    stage,
    items,
    menuLetter,
    reachRecords: reach.cascades ?? [],
    menuLetters: { planner: blocksFor("planner").map((m) => String(m.accesskey ?? "")).sort().join(""), admin: blocksFor("project_administrator").map((m) => String(m.accesskey ?? "")).sort().join("") },
    orgBlock,
    cascadeHead: String(runtime?.gitHead ?? ""),
    heads,
    trackedBase,
    cascades,
  };
}

/** The channel the shell reported while the second key was held with Alt, as the register words it. */
function secondKeyEffect(rec) {
  const acts = [...(rec?.second_key_order_B_alt_held?.activation ?? []), ...(rec?.activation ?? [])];
  const sw = acts.find((a) => String(a).startsWith("menu-switch:"));
  return sw ? String(sw) : "no-switch";
}

/** Help's command text against every measured label. Three strengths, and only these make a successor. */
function matchItems(items, command) {
  const target = norm(command);
  const words = target.split(" ").filter((w) => w.length >= 5).map(stem).filter((w) => w.length >= 4);
  const out = { equal: [], prefix: [], allstem: [], token: [] };
  for (const it of items) {
    const label = norm(it.label);
    if (!label) continue;
    if (target && label === target) out.equal.push(it);
    else if (target && label.startsWith(target)) out.prefix.push(it);
    else if (words.length >= 2 && words.every((w) => label.includes(w))) out.allstem.push(it);
    else if (words.some((w) => label.includes(w))) out.token.push(it);
  }
  return out;
}

function groupRef(list) {
  const byId = new Map();
  for (const it of list) {
    const key = `${it.menu}.${it.id}`;
    const g = byId.get(key) ?? { ref: key, access: new Set(), personas: new Set(), disabled: new Set(), labels: new Set(), windows: new Set(), commands: new Set() };
    g.access.add(it.access ?? "-");
    g.personas.add(it.persona);
    g.disabled.add(it.disabled ? "Y" : "N");
    g.labels.add(String(it.label ?? "").replace(/\s+/g, " ").trim());
    if (it.window) g.windows.add(it.window);
    if (it.command) g.commands.add(it.command);
    byId.set(key, g);
  }
  return [...byId.values()];
}

/**
 * The class the evidence supports. Inside the organization block a lettered, enabled row is a successor the
 * owner only has to record (ALT_O_LETTERED); an unlettered or disabled row is blocked behind that gap
 * (ALT_O_BLOCKED). Outside it, or without a strong match, the row is a candidate or nothing (NOT_MODELLED) -
 * "Projects" matching sixteen rows on the word "project" is not a successor, which is why a single-word
 * command only counts at EQUAL or PREFIX strength. Which personas reach the row is a separate question, so
 * it is reported rather than folded into the class: a claim that says "planner+admin" about a row only one
 * persona gets is a persona split, not a different class.
 */
function deriveClass(matched) {
  const strong = [...groupRef(matched.equal), ...groupRef(matched.prefix), ...groupRef(matched.allstem)];
  const lettered = (g) => [...g.access].some((a) => a !== "-") && g.disabled.has("N");
  const org = strong.filter((g) => g.ref.startsWith("organization."));
  const ok = org.find(lettered);
  if (ok) return { cls: "ALT_O_LETTERED", group: ok, letter: [...ok.access].find((a) => a !== "-") };
  const blocked = org.find((g) => !lettered(g));
  if (blocked) return { cls: "ALT_O_BLOCKED", group: blocked, letter: "-" };
  const other = strong.find((g) => !g.ref.startsWith("organization.") && lettered(g));
  if (other) return { cls: "OTHER_MENU_CANDIDATE", group: other, letter: [...other.access].find((a) => a !== "-") };
  const near = groupRef(matched.token)[0] ?? groupRef(matched.equal)[0] ?? groupRef(matched.prefix)[0] ?? null;
  return { cls: "NOT_MODELLED", group: null, letter: "-", near };
}

/**
 * The chord that reaches the measured successor: the menu's own access key from the same model the probe
 * read, then the row's letter. Recorded rather than typed so a row answered from View says ALT+V and one
 * answered from Organization says ALT+O, and so a letter the model stops carrying drops out of the table.
 */
function successorChord(ev, d) {
  if (!d.group || d.letter === "-") return "-";
  const key = ev.menuLetter.get(d.group.ref.split(".")[0]);
  return key ? `ALT+${key.toUpperCase()}, ${String(d.letter).toUpperCase()}` : "-";
}

/* ------------------------------------------------------------------- git */

const commitCache = new Map();
function commitInfo(ref) {
  if (commitCache.has(ref)) return commitCache.get(ref);
  const info = { sha: null, subject: "", date: "", ancestor: false, diffText: "" };
  const probe = git(["rev-parse", "--verify", "--quiet", `${ref}^{commit}`]);
  if (probe.status === 0 && probe.stdout.trim()) {
    info.sha = probe.stdout.trim();
    const show = git(["show", "-s", "--date=short", "--format=%ad%x09%s", info.sha]);
    if (show.status === 0) {
      const [date, subject] = show.stdout.trim().split("\t");
      info.date = date ?? "";
      info.subject = subject ?? "";
    }
    info.ancestor = git(["merge-base", "--is-ancestor", info.sha, "HEAD"]).status === 0;
    const diff = git(["show", "--format=", info.sha, "--", SHELL_FILE]);
    info.diffText = diff.status === 0 ? diff.stdout : "";
  }
  commitCache.set(ref, info);
  return info;
}

/* The product-decision half of the Enterprise story, read from git instead of retyped into a template.

   Seventeen cells have carried "commit 8235b8a removed the organization menu by design" since that template
   was written, and a template notices nothing when the tree moves: the same id came back two days later on
   another key, and the block's line number drifts with every edit to a 5,000-line file. So both halves are
   measured here - which commit turned the block off and which turned it back on, found by asking git which
   commits changed how often `id: "organization",` appears, rather than by trusting a sha someone pasted -
   and an unavailable history is a named state, not an empty string: CI legs check out at fetch-depth 1,
   where `git log -S` answers with an empty success (KB-02 measured that on run 51929614526). */
const prRefs = (subject) => [...String(subject ?? "").matchAll(/#(\d+)/g)].map((m) => `#${m[1]}`).slice(0, 3);

const HISTORY = new Map();
function decisionHistory(menuId) {
  if (HISTORY.has(menuId)) return HISTORY.get(menuId);
  const usable = git(["rev-parse", "--git-dir"]).status === 0;
  const shallow = usable && git(["rev-parse", "--is-shallow-repository"]).stdout.trim() === "true";
  const needle = `id: "${menuId}",`;
  const carries = (rev) => git(["grep", "-c", "-F", needle, rev, "--", SHELL_FILE]).status === 0;
  const out = usable ? git(["log", "--format=%h%x09%ad%x09%s", "--date=short", "-S", needle, "--", SHELL_FILE]).stdout.replace(/\r\n/g, NL).trim() : "";
  const touched = out.split(NL).filter(Boolean).map((line) => {
    const [sha, date, subject] = line.split(TAB);
    return { sha, date, subject: subject ?? "", now: carries(sha), before: carries(`${sha}^`) };
  });
  const mark = (t) => (t ? `${t.sha.slice(0, 9)} (${t.date}${prRefs(t.subject).length ? ", " + prRefs(t.subject).join(" ") : ""})` : null);
  const res = {
    state: !usable ? "no-git" : shallow ? "shallow" : touched.length ? "ok" : "not-in-history",
    removal: mark(touched.find((t) => t.before && !t.now) ?? null),
    restore: mark(touched.find((t) => !t.before && t.now) ?? null),
    commits: touched.length,
    touched: touched.map((t) => t.sha),
    bySha: new Map(touched.map((t) => [t.sha, t])),
  };
  HISTORY.set(menuId, res);
  return res;
}

/** Where the block, the menu function and each measured row actually sit in the file today. */
function shellLines(menuId) {
  let src;
  try { src = read(join(REPO, SHELL_FILE)).split(NL); } catch { return { state: "unreadable", block: 0, menus: 0, line: () => 0 }; }
  const at = (needle) => { const i = src.findIndex((l) => l.includes(needle)); return i < 0 ? 0 : i + 1; };
  return {
    state: "ok",
    block: at(`id: "${menuId}",`),
    menus: at("export function getDesktopMenus(") || at("function getDesktopMenus(") || at("getDesktopMenus"),
    line: (itemId) => at(`id: "${itemId}"`),
  };
}

/* --------------------------------------------------------------- the audit */

function audit() {
  const ev = loadEvidence();
  const MATRIX = matrixPath();
  const CLAIMS = claimsPath();
  const orgId = ev.orgBlock?.id ?? "organization";
  const history = decisionHistory(orgId);
  const lines = shellLines(orgId);
  const matrix = readTable(MATRIX);
  const claims = readTable(CLAIMS);
  const docLines = read(MATRIX_DOC).split(NL);
  const refusals = [];
  const ref = (code, detail) => refusals.push(`${code}: ${detail}`);
  const col = (n) => matrix.at(n);
  const cAt = (n) => claims.at(n);
  const missing = ["row_id", "capability", "help_key", "evidence_basis", "divergence", "evidence", "actual", "cubi_impl"].filter((c) => col(c) < 0);
  const missingClaims = ["row_id", "help_command", "help_sequence", "menu_letter", "probe_record", "menu_opened", "second_key_effect", "successor_class", "successor_ref", "successor_letter", "successor_personas", "blueprint_cite", "decision_asked"].filter((c) => cAt(c) < 0);
  if (missing.length || missingClaims.length) {
    return { fatal: [`READ_FAILURE: ${relative(REPO, MATRIX)} missing [${missing.join(",")}] or ${relative(REPO, CLAIMS)} missing [${missingClaims.join(",")}]`], derived: [] };
  }

  const entRows = matrix.rows.filter((r) => String(r[col("divergence")] ?? "").includes(CLASS_TOKEN));
  const claimRows = claims.rows.filter((r) => String(r[cAt("row_id")] ?? "").trim());
  const claimById = new Map(claimRows.map((r) => [r[cAt("row_id")], r]));
  const rowById = new Map(matrix.rows.map((r) => [String(r[col("row_id")]).replace("ENG-KEY-", ""), r]));

  /* 1 - the family and the claims cover each other exactly. */
  for (const r of entRows) {
    const id = String(r[col("row_id")]).replace("ENG-KEY-", "");
    if (!claimById.has(id)) ref("ENTERPRISE_ROW_UNLISTED", `${id} is ${CLASS_TOKEN} in the register with no claim row`);
  }
  for (const c of claimRows) {
    const id = c[cAt("row_id")];
    const row = rowById.get(id);
    if (!row || !String(row[col("divergence")] ?? "").includes(CLASS_TOKEN)) ref("ENTERPRISE_ROW_UNLISTED", `claim ${id} has no ${CLASS_TOKEN} row in the register`);
  }

  const byNormSeq = new Map(ev.cascades.map((c) => [normSeq(c.sequence), c]));
  const seqUsers = new Map();
  const derived = [];

  for (const c of claimRows) {
    const id = c[cAt("row_id")];
    const row = rowById.get(id);
    if (!row) continue;
    const seq = String(c[cAt("help_sequence")] ?? "").trim();
    const m = seq.match(/^Alt-([A-Za-z]),\s*([A-Za-z])$/);
    const menuLetter = m ? m[1].toLowerCase() : "?";
    /* 2 - the letter and the command have to be the ones Help's row carries. */
    if (!m || row[col("help_key")] !== seq) {
      ref("ENTERPRISE_MENU_LETTER_MISMATCH", `${id} claim says "${seq}" but the register carries "${row[col("help_key")]}"`);
    }
    if (String(row[col("capability")] ?? "").replace(/^.*?:\s*/, "") !== c[cAt("help_command")]) {
      ref("ENTERPRISE_MENU_LETTER_MISMATCH", `${id} claim command "${c[cAt("help_command")]}" is not the register's "${row[col("capability")]}"`);
    }
    if (c[cAt("menu_letter")] !== menuLetter) ref("ENTERPRISE_MENU_LETTER_MISMATCH", `${id} menu_letter ${c[cAt("menu_letter")]} is not the ${menuLetter} its sequence presses`);
    /* The negative itself: neither persona's model may expose the letter Help's menu sits on. */
    for (const [persona, letters] of [["planner", ev.menuLetters.planner], ["admin", ev.menuLetters.admin]]) {
      if (letters.includes(menuLetter)) ref("ENTERPRISE_MENU_OPENED_CLAIMED", `${id} claims Alt+${menuLetter.toUpperCase()} is unexposed, but the ${persona} model carries it (${letters})`);
    }
    /* 3/4/5 - the probe record. */
    const rec = byNormSeq.get(normSeq(seq)) ?? null;
    const saysRecord = String(c[cAt("probe_record")]).toUpperCase() === "YES";
    if (!rec && saysRecord) ref("ENTERPRISE_PROBE_RECORD_ABSENT", `${id} cites a stage47 record for "${seq}"; the dump holds ${ev.cascades.length} Alt-N records and none matches`);
    if (rec && !saysRecord) ref("ENTERPRISE_PROBE_RECORD_ABSENT", `${id} denies a probe record the dump holds for "${seq}"`);
    if (rec) {
      const opened = rec.menu_opened_by_first_key === true;
      if (opened !== (String(c[cAt("menu_opened")]).toUpperCase() === "TRUE")) ref("ENTERPRISE_MENU_OPENED_CLAIMED", `${id} says menu_opened=${c[cAt("menu_opened")]}, the record measured ${opened}`);
      if ((rec.item_rows_for_second_key ?? []).length) ref("ENTERPRISE_MENU_OPENED_CLAIMED", `${id} claims nothing answers the second key, but the record read ${rec.item_rows_for_second_key.length} row(s)`);
      if (secondKeyEffect(rec) !== c[cAt("second_key_effect")]) ref("ENTERPRISE_SECOND_KEY_UNSUNG", `${id} says ${c[cAt("second_key_effect")]}, the record's channels say ${secondKeyEffect(rec)}`);
      seqUsers.set(normSeq(seq), [...(seqUsers.get(normSeq(seq)) ?? []), id]);
    }
    /* 6/7/8/9 - the successor, matched against every measured label. */
    const matched = matchItems(ev.items, c[cAt("help_command")]);
    const personas = String(c[cAt("successor_personas")] ?? "").trim();
    const d = deriveClass(matched);
    if (d.cls !== c[cAt("successor_class")]) {
      ref("ENTERPRISE_SUCCESSOR_CLASS_WRONG", `${id} claims ${c[cAt("successor_class")]}; the measured labels support ${d.cls}${d.group ? ` (${d.group.ref})` : d.near ? ` [near: ${d.near.ref}]` : ""}`);
    }
    if (d.cls === "NOT_MODELLED") {
      if (c[cAt("successor_ref")] !== "-" || c[cAt("successor_letter")] !== "-") ref("ENTERPRISE_SUCCESSOR_UNSUPPORTED", `${id} is NOT_MODELLED yet names successor ${c[cAt("successor_ref")]} on "${c[cAt("successor_letter")]}"; no measured label answers "${c[cAt("help_command")]}"`);
    } else {
      const groups = [...groupRef(matched.equal), ...groupRef(matched.prefix), ...groupRef(matched.allstem)];
      const g = groups.find((x) => x.ref === c[cAt("successor_ref")]);
      if (!g) ref("ENTERPRISE_SUCCESSOR_UNSUPPORTED", `${id} names ${c[cAt("successor_ref")]}, which the measured model does not hold as a successor of "${c[cAt("help_command")]}"`);
      else {
        const letters = [...g.access];
        const claimLetter = String(c[cAt("successor_letter")]);
        if (claimLetter === "-" ? letters.some((a) => a !== "-") : !letters.includes(claimLetter)) {
          ref("ENTERPRISE_SUCCESSOR_MISLETTERED", `${id} says the successor letter is "${claimLetter}", the model binds ${letters.map((a) => `"${a}"`).join("/")}`);
        }
        const want = personas === "planner+admin" ? ["planner", "admin"] : [personas];
        if (!want.every((p) => g.personas.has(p))) ref("ENTERPRISE_PERSONA_SPLIT", `${id} says ${personas} reach ${g.ref}; measured personas are ${[...g.personas].join("+")}`);
        if (d.cls === "ALT_O_BLOCKED" && letters.some((a) => a !== "-") && g.disabled.has("N")) ref("ENTERPRISE_SUCCESSOR_CLASS_WRONG", `${id} is ALT_O_BLOCKED but ${g.ref} is lettered and enabled in the model`);
      }
    }
    /* 10 - each cited blueprint field has to sit on the cited line, and a "none" has to be a none. */
    const cite = String(c[cAt("blueprint_cite")] ?? "");
    const cites = [...cite.matchAll(/(?:p6-to-cubi-mapping-matrix\.md)?:(\d+)\s*\(([^)]*)\)/g)];
    if (!cites.length && /^none\b/i.test(cite)) {
      const phrase = norm(c[cAt("help_command")]);
      const hits = docLines.map((l, i) => [i + 1, l]).filter(([, l]) => norm(l).includes(phrase));
      if (hits.length) ref("ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED", `${id} claims the matrix names no counterpart, but "${c[cAt("help_command")]}" appears at :${hits[0][0]} "${hits[0][1].trim().slice(0, 80)}"`);
    }
    for (const ct of cites) {
      const lineNo = Number(ct[1]);
      const docLine = norm(docLines[lineNo - 1] ?? "");
      /* A cite is "Section: field | field | status". The section tag names the table, not the row, so it is
         dropped before matching; a trailing " - annotation" is the claim's own comment, not the matrix's. */
      const fields = ct[2].split("|").map((f) => norm(f.trim().replace(/^[A-Za-z][A-Za-z ]*:\s*/, "").split(/\s+-\s+/)[0])).filter((f) => f.length > 2);
      const absent = fields.filter((f) => !docLine.includes(f));
      if (absent.length) ref("ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED", `${id} cites :${lineNo} for ${absent.map((f) => `"${f}"`).join(", ")}; that line reads "${(docLines[lineNo - 1] ?? "").trim().slice(0, 90)}"`);
    }
    /* 11 - the decision the cell leans on, read from git rather than from prose. */
    const cellText = [row[col("divergence")], row[col("cubi_impl")], row[col("evidence_basis")]].join(" ");
    const commits = [...new Set([...cellText.matchAll(/commit\s+([0-9a-f]{7,40})/g)].map((x) => x[1]))];
    if (!commits.length) ref("ENTERPRISE_DECISION_COMMIT_UNREACHABLE", `${id} leans on a product decision with no commit hash in its cells`);
    for (const cm of commits) {
      const info = commitInfo(cm);
      if (!info.sha) ref("ENTERPRISE_DECISION_COMMIT_UNREACHABLE", `${id} cites commit ${cm}, which this checkout cannot resolve`);
      else if (!info.ancestor) ref("ENTERPRISE_DECISION_COMMIT_UNREACHABLE", `${id} cites ${info.sha.slice(0, 7)}, which is not an ancestor of HEAD`);
      else if (history.state === "ok" && !history.touched.some((s) => s.startsWith(cm) || cm.startsWith(s))) {
        ref("ENTERPRISE_DECISION_COMMIT_UNRELATED", `${id} cites commit ${cm} as this family's product decision, but it is not a commit that changes ${orgId} in ${SHELL_FILE} (those are ${history.touched.join(", ")})`);
      }
    }
    /* 12 - "removed" cannot mean "gone" while the model renders that family. */
    const liveOrg = ev.orgBlock;
    const saysRemoved = /removed/i.test(`${row[col("cubi_impl")]} ${row[col("divergence")]}`);
    const namesLive = liveOrg ? new RegExp(`Alt\\+${String(liveOrg.accesskey ?? "#").toUpperCase()}`).test(`${row[col("divergence")]} ${row[col("cubi_impl")]}`) : false;
    if (saysRemoved && liveOrg && !namesLive) {
      ref("ENTERPRISE_REMOVED_CLAIM_CONTRADICTED", `${id} says the family was removed, but the model renders ${liveOrg.id} on Alt+${String(liveOrg.accesskey).toUpperCase()} and no cell names it`);
    }
    /* 13 - a successor the evidence finds has to appear in the cells a reader reads. */
    if (d.group) {
      const leaf = d.group.ref.split(".").pop();
      if (![row[col("divergence")], row[col("actual")], row[col("cubi_impl")]].join(" ").includes(leaf)) {
        ref("ENTERPRISE_PROSE_SILENT", `${id} has a measured successor ${d.group.ref} that none of its published cells names`);
      }
    }
    derived.push({
      row_id: id,
      help_command: c[cAt("help_command")],
      help_sequence: seq,
      probe_record: rec ? `${rec.sequence} (${rec.persona})` : "-",
      menu_opened_by_first_key: rec ? String(rec.menu_opened_by_first_key) : "-",
      probe_verdict: rec?.verdict ?? "-",
      second_key_consumed: rec ? String(rec.second_key_consumed) : "-",
      second_key_effect: rec ? secondKeyEffect(rec) : "-",
      successor_class: d.cls,
      successor_ref: d.group ? d.group.ref : "-",
      successor_chord: successorChord(ev, d),
      successor_line: d.group ? (lines.line(d.group.ref.split(".").slice(1).join(".")) || 0 ? `${SHELL_FILE}:${lines.line(d.group.ref.split(".").slice(1).join("."))}` : `${SHELL_FILE}:row-id-not-found`) : "-",
      decision_removal: history.removal ?? `history-unavailable (${history.state})`,
      decision_restore: history.restore ?? `history-unavailable (${history.state})`,
      shell_block_line: lines.block ? `${SHELL_FILE}:${lines.block}` : `${SHELL_FILE}:block-id-not-found`,
      shell_menus_line: lines.menus ? `${SHELL_FILE}:${lines.menus}` : `${SHELL_FILE}:function-not-found`,
      successor_label: d.group ? [...d.group.labels][0].slice(0, 64) : "-",
      successor_state: d.group ? `${d.group.disabled.has("Y") ? "disabled" : "enabled"}; window ${[...d.group.windows][0] ?? "-"}` : "-",
      near_miss: d.near ? d.near.ref : "-",
      measured_personas: d.group ? [...d.group.personas].sort().join("+") : "-",
      claimed_personas: personas,
      blueprint_cite: cite,
      decision_asked: c[cAt("decision_asked")],
    });
  }

  /* 14 - rows that share one probe record have to say so, the way KB-05 pins reused sequences. */
  for (const [, ids] of seqUsers) {
    if (ids.length < 2) continue;
    for (const id of ids) {
      const row = rowById.get(id);
      const cellText = `${row[col("divergence")]} ${row[col("actual")]}`;
      const unstated = ids.filter((o) => o !== id && !cellText.includes(o));
      if (unstated.length) ref("ENTERPRISE_SEQUENCE_REUSED_UNSUNG", `${id} is judged on one ${row[col("help_key")]} record also used by ${unstated.join(",")}; the cell names none of them`);
    }
  }

  /* ---------------- pass 2: the citation questions every row has to answer. */
  const reachBySeq = new Map(ev.reachRecords.map((c) => [normSeq(c.sequence), c]));
  const reachByRow = new Map(ev.reachRecords.map((c) => [String(c.row ?? "").replace(/^ENG-KEY-/, ""), c]));
  const reachOrphan = [];
  const probedNoArtifact = [];
  const probedNoHead = [];
  const staticNoDoc = [];
  const borrowedHead = [];
  for (const r of matrix.rows) {
    const id = String(r[col("row_id")]).replace("ENG-KEY-", "");
    const basis = String(r[col("evidence_basis")] ?? "");
    const evidence = String(r[col("evidence")] ?? "");
    const seq = String(r[col("help_key")] ?? "");
    const all = basis + TAB + evidence;
    if (all.includes("${")) ref("ENTERPRISE_UNEXPANDED_TEMPLATE", `${id} publishes a literal \${ template`);
    /* a re-run dump cited for a sequence the sweep never pressed */
    if (REACH_CITE.test(evidence) && !reachBySeq.get(normSeq(seq)) && !reachByRow.get(id)) reachOrphan.push(id);
    /* every artifact the row names has to exist in this checkout */
    for (const p of new Set([...all.matchAll(/[A-Za-z0-9_./-]+\.(?:json|tsv|md|py|mjs|ts)\b/g)].map((x) => x[0]))) {
      const base = p.split("/").pop();
      if (p.startsWith("docs/") || p.startsWith("apps/")) { if (!existsSync(join(REPO, p))) ref("REGISTER_ARTIFACT_ABSENT", `${id} cites ${p}, which is not in this checkout`); continue; }
      const underEvidence = existsSync(join(EVIDENCE_COMMITTED, p));
      const tracked = (trackedBaseSafe(ev, base) ?? []).some((f) => f === p || f.endsWith("/" + p) || base === p);
      if (!underEvidence && !tracked) ref("REGISTER_ARTIFACT_ABSENT", `${id} cites ${p}, which is not tracked in this checkout`);
    }
    if (/PROBED/i.test(basis)) {
      if (!ARTIFACT_NAME.test(all) && !RUN_REF.test(all)) probedNoArtifact.push(id);
      if (!HEAD_REF.test(all)) probedNoHead.push(id);
      for (const h of new Set([...all.matchAll(HEAD_VALUE)].map((x) => (x[1] ?? x[2] ?? "").slice(0, 7)))) {
        if (h && !ev.heads.has(h) && !commitInfo(h).sha) borrowedHead.push(`${id}:${h}`);
      }
    }
    if (/STATIC/i.test(basis) && !STATIC_DOC.test(basis)) staticNoDoc.push(id);
  }
  const list = (a) => `${a.slice(0, 8).join(",")}${a.length > 8 ? ",..." : ""} (${a.length})`;
  if (reachOrphan.length) ref("REGISTER_REACH_CITE_WITHOUT_RECORD", `rows cite reach/reach-cascades.json for a sequence its ${ev.reachRecords.length} records never pressed: ${list(reachOrphan)}`);
  if (probedNoArtifact.length) ref("BASIS_PROBED_WITHOUT_ARTIFACT", `PROBED leg names no artifact, harness, or CI run anywhere on the row: ${list(probedNoArtifact)}`);
  if (probedNoHead.length) ref("BASIS_PROBED_WITHOUT_HEAD", `PROBED leg never ties its artifact to the head it was taken on: ${list(probedNoHead)}`);
  if (staticNoDoc.length) ref("BASIS_STATIC_WITHOUT_DOCUMENT", `STATIC leg names no document, table, or scan target: ${list(staticNoDoc)}`);
  if (borrowedHead.length) ref("BASIS_HEAD_NOT_RECORDED", `head named by a row that no evidence dump records and git cannot resolve: ${borrowedHead.slice(0, 8).join(" ")}${borrowedHead.length > 8 ? ",..." : ""} (${borrowedHead.length})`);

  derived.sort((a, b) => (a.row_id < b.row_id ? -1 : 1));
  return { refusals, derived, ev, matrix, entRows: entRows.length, history, lines, reachOrphan, probedNoArtifact, probedNoHead, staticNoDoc };
}

function trackedBaseSafe(ev, base) {
  return ev.trackedBase.get(base);
}

/* --------------------------------------------------------------- writing */

const HEADER = ["row_id", "help_command", "help_sequence", "probe_record", "menu_opened_by_first_key", "probe_verdict", "second_key_consumed", "second_key_effect", "successor_class", "successor_ref", "successor_chord", "successor_line", "successor_label", "successor_state", "near_miss", "measured_personas", "claimed_personas", "blueprint_cite", "decision_removal", "decision_restore", "shell_block_line", "shell_menus_line", "decision_asked"];
/* Columns whose value git answers rather than the dumps: on a fetch-depth 1 checkout they can only be
   carried, never re-derived, so --check compares the rest and says which half it could not read. */
const HISTORY_COLS = ["decision_removal", "decision_restore"];

const cellText = (v) => String(v ?? "").replace(/[\t\n\r]/g, " ").trim();

function renderTable(derived) {
  return [HEADER.join(TAB), ...derived.map((d) => HEADER.map((k) => cellText(d[k])).join(TAB))].join(NL) + NL;
}

/**
 * Committed table against derived: true, false, or "missing". On a checkout whose history git cannot
 * answer (fetch-depth 1, no repository) the two decision columns are carried rather than re-derived, so
 * --check tests every column it can actually observe here instead of failing the leg for the shape of the
 * checkout - the same split KB-02 measured and KB-03 wrote down for the head relation.
 */
function committedStale(result) {
  if (!existsSync(ARTIFACT)) return "missing";
  const committed = read(ARTIFACT);
  const mine = renderTable(result.derived);
  if (committed === mine) return false;
  if (result.history.state === "ok") return true;
  const drop = (text) => {
    const [head, ...body] = text.split(NL).filter((l) => l !== "");
    const cols = head.split(TAB);
    const gone = new Set(HISTORY_COLS.map((c) => cols.indexOf(c)).filter((i) => i >= 0));
    return body.map((l) => l.split(TAB).filter((_, i) => !gone.has(i)).join(TAB)).join(NL);
  };
  return drop(committed) !== drop(mine);
}

const MODE = process.argv.includes("--check") ? "check" : "derive";
const ARTIFACT = artifactPath();
const OUT_DIR = outDirPath();
const result = audit();

if (result.fatal) {
  for (const f of result.fatal) console.log(f);
  process.exit(1);
}

/* The controls drive this instrument the way a compiler test drives a diagnostic: by the code it prints,
   not the sentence. One line per distinct refusal code, then what was derived, so a plant can be checked
   for adding exactly the code it targets instead of whatever else happens to be firing. */
if (process.env.KEY_ENT_CODES === "1") {
  const codes = [...new Set(result.refusals.map((f) => f.split(":")[0]))].sort();
  if (result.fatal) codes.push("READ_FAILURE");
  for (const c of codes) console.log(`CODE ${c}`);
  console.log(`DERIVED ${result.derived.length}`);
  const byClass = {};
  for (const d of result.derived) byClass[d.successor_class] = (byClass[d.successor_class] ?? 0) + 1;
  console.log(`CLASSES ${Object.entries(byClass).map(([k, v]) => `${k}=${v}`).join(" ")}`);
  console.log(`STALE ${committedStale(result)}`);
  process.exit(0);
}

if (process.env.KEY_ENT_CONTROL === "1") {
  const plant = (await import(pathToFileURL(join(HERE, "key-enterprise-controls.mjs")).href)).default;
  process.exit(plant({ audit, renderTable, HEADER, REPO, EVIDENCE_COMMITTED, read, norm, normSeq, secondKeyEffect, deriveClass, matchItems, commitInfo, CLAIMS: claimsPath(), MATRIX: matrixPath(), ARTIFACT }));
}

const text = renderTable(result.derived);
const tally = {};
for (const d of result.derived) tally[d.successor_class] = (tally[d.successor_class] ?? 0) + 1;
const counts = Object.entries(tally).map(([k, v]) => `${k}=${v}`).join(" ");

if (MODE === "check") {
  const committed = existsSync(ARTIFACT) ? read(ARTIFACT) : "";
  const stale = committedStale(result) === true;
  if (result.history.state !== "ok") {
    console.log(`ENTERPRISE_DECISION_CARRIED: ${HISTORY_COLS.join(", ")} left as committed - git answered "${result.history.state}" here, so the table's history half could be carried and not re-derived`);
  }
  if (stale) {
    const a = committed.split(NL);
    const b = text.split(NL);
    let first = -1;
    for (let i = 0; i < Math.max(a.length, b.length); i += 1) if (a[i] !== b[i]) { first = i; break; }
    console.log(`ENTERPRISE_AUDIT_STALE: committed ${relative(REPO, ARTIFACT)} differs from the derivation at line ${first + 1}`);
    if (first >= 0) {
      console.log(`  committed: ${(a[first] ?? "(missing)").slice(0, 200)}`);
      console.log(`  derived:   ${(b[first] ?? "(missing)").slice(0, 200)}`);
    }
  }
  if (result.refusals.length) {
    console.log(`ENTERPRISE_AUDIT_REFUSES (${result.refusals.length}):`);
    for (const f of result.refusals) console.log("  " + f);
  }
  if (stale || result.refusals.length) process.exit(1);
  console.log(`ENTERPRISE_AUDIT_GREEN: ${relative(REPO, ARTIFACT)} (${result.derived.length} rows: ${counts}) is what ${result.ev.cascades.length} stage47 Alt-N records on gitHead ${result.ev.cascadeHead.slice(0, 7)}, ${result.ev.items.length} measured menu labels, ${result.ev.reachRecords.length} reach records and ${result.matrix.rows.length} register rows derive; ${result.history.commits} commits move ${result.ev.orgBlock?.id ?? "organization"} in ${SHELL_FILE} (${result.history.removal ?? result.history.state} removed, ${result.history.restore ?? "no re-add found"} restored), block at ${result.lines.block ? `${SHELL_FILE}:${result.lines.block}` : "not found"}, getDesktopMenus at ${result.lines.menus ? `${SHELL_FILE}:${result.lines.menus}` : "not found"}; 0 refusals`);
  process.exit(0);
}

if (result.refusals.length) {
  console.log(`ENTERPRISE_AUDIT_REFUSES (${result.refusals.length}):`);
  for (const f of result.refusals) console.log("  " + f);
}
console.log(`derived ${result.derived.length} adjudication rows (${counts}) from stage47 gitHead ${result.ev.cascadeHead.slice(0, 7)}; ${result.refusals.length} refusals`);
if (process.env.KEY_ENT_OUT) {
  if (!existsSync(OUT_DIR)) mkdirSync(OUT_DIR, { recursive: true });
  writeFileSync(ARTIFACT, text, "utf8");
  console.log(`wrote ${relative(REPO, ARTIFACT)}`);
}
process.exit(result.refusals.length ? 1 : 0);

#!/usr/bin/env node
/**
 * KB-06d: the controls for `key-enterprise-absence-audit.mjs`.
 *
 * An auditor that prints 0 refusals proves nothing until each of its refusal codes has been made to fire on
 * demand. Every code below is planted the way a compiler test plants a diagnostic: copy the input the code
 * reads (the claims table, the register, or the evidence root the dumps are measured on), break exactly one
 * thing in that copy, run the auditor's own `audit()` against the copy, and require that the run adds the code
 * it targets and nothing it did not declare. `KEY_ENT_EVIDENCE` moves what is MEASURED, never what is CITED, so
 * two plants tamper the dumps themselves instead of the prose about them.
 *
 * The plants run in this process, not as children. An audit costs about a minute, and thirty of them cost half
 * an hour, most of it `git log -S` and `git grep` over history that cannot change between plants; the auditor
 * therefore resolves its input paths per call and memoizes those scans, so a plant is a path swap and a call.
 * One leg stays a child on purpose: `--check` on the composed register, which is what CI actually runs, and
 * proving the CLI wiring works is not something an in-process call can show.
 *
 * Four things keep this from being a list of triggers that flatters the auditor:
 *   - a baseline run on the untouched copies, and a rule that a plant whose code is ALREADY firing on the
 *     baseline proves nothing. Point KEY_ENT_CONTROL_REGISTER at a register that passes (after KB-06c that is
 *     what the builder emits), so each plant stands alone.
 *   - green controls: the untouched copies, a copy whose evidence root only moved, and an unrelated prose edit
 *     on a non-Enterprise row. Without them a refusal could be firing on any drift at all.
 *   - a count control: each run reports how many rows derive (17, or 16 when the claim row is deleted), so a
 *     plant cannot pass by making the audit bail out early.
 *   - a coverage control: the code list at the bottom of this file is the auditor's documented surface. Every
 *     code needs a plant and every plant must name a code from that list, so a refusal added to the auditor
 *     fails here until it is planted.
 *
 * `KEY_ENT_CONTROL=1 node key-enterprise-absence-audit.mjs` runs this file in-process so the plants can call the
 * auditor's own `audit()`. Two legs are not plants: `--check` on the composed register, as the child described
 * above, and the committed `key-enterprise-adjudication.tsv` against `renderTable(audit().derived)` byte for
 * byte, which is the ENTERPRISE_AUDIT_STALE condition that same leg reports.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { dirname, join, relative, resolve } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const AUDITOR = join(HERE, "key-enterprise-absence-audit.mjs");
const NL = String.fromCharCode(10);
const TAB = String.fromCharCode(9);
const SCRATCH = resolve(process.env.KEY_ENT_CONTROL_TMP || join(tmpdir(), "cubi-kb06-ent-controls"));
/* audit() arrives with the import: the plants call the auditor's own function rather than a child, so a plant
   costs the register read instead of a git history walk. */
let AUDIT = null;

/* Same walk the auditor does, so the children run from the checkout this file sits in. */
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

/* Every refusal the auditor documents, so coverage is checked rather than assumed. */
const CODES = [
  "READ_FAILURE",
  "ENTERPRISE_ROW_UNLISTED",
  "ENTERPRISE_MENU_LETTER_MISMATCH",
  "ENTERPRISE_MENU_OPENED_CLAIMED",
  "ENTERPRISE_PROBE_RECORD_ABSENT",
  "ENTERPRISE_SECOND_KEY_UNSUNG",
  "ENTERPRISE_SUCCESSOR_CLASS_WRONG",
  "ENTERPRISE_SUCCESSOR_UNSUPPORTED",
  "ENTERPRISE_SUCCESSOR_MISLETTERED",
  "ENTERPRISE_PERSONA_SPLIT",
  "ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED",
  "ENTERPRISE_DECISION_COMMIT_UNREACHABLE",
  "ENTERPRISE_DECISION_COMMIT_UNRELATED",
  "ENTERPRISE_REMOVED_CLAIM_CONTRADICTED",
  "ENTERPRISE_PROSE_SILENT",
  "ENTERPRISE_SEQUENCE_REUSED_UNSUNG",
  "ENTERPRISE_UNEXPANDED_TEMPLATE",
  "REGISTER_REACH_CITE_WITHOUT_RECORD",
  "BASIS_PROBED_WITHOUT_ARTIFACT",
  "BASIS_PROBED_WITHOUT_HEAD",
  "BASIS_STATIC_WITHOUT_DOCUMENT",
  "BASIS_HEAD_NOT_RECORDED",
  "REGISTER_ARTIFACT_ABSENT",
];

/**
 * Each plant names the code it targets, what it breaks, and any code the break legitimately drags along
 * (declared, so a plant that starts firing an undeclared second code fails). `derived` is how many rows the
 * run should still adjudicate.
 */
const PLANTS = [
  {
    name: "claims file unreadable",
    code: "READ_FAILURE",
    derived: -1,
    notes: "the claims half of the audit is not there at all",
    claims: (lines) => lines.splice(0, lines.length, "row_id" + TAB + "help_command"),
  },
  {
    name: "K072 claim deleted",
    code: "ENTERPRISE_ROW_UNLISTED",
    derived: 16,
    notes: "a MENU_ABSENT row with no claim, in both directions of the join",
    claims: (lines, head) => {
      const i = rowIndexOf(lines, head, "K072");
      if (i > 0) lines.splice(i, 1);
    },
  },
  {
    name: "K068 menu_letter says o",
    code: "ENTERPRISE_MENU_LETTER_MISMATCH",
    derived: 17,
    notes: "the letter column must be the letter the sequence presses",
    claims: (lines, head) => setClaim(lines, head, "K068", "menu_letter", "o"),
  },
  {
    name: "K068 sequence retyped to Alt-N, Q",
    code: "ENTERPRISE_MENU_LETTER_MISMATCH",
    also: ["ENTERPRISE_PROBE_RECORD_ABSENT"],
    derived: 17,
    notes: "a sequence the register does not carry is also a record the dump does not hold",
    claims: (lines, head) => setClaim(lines, head, "K068", "help_sequence", "Alt-N, Q"),
  },
  {
    name: "K068 claims the menu opened",
    code: "ENTERPRISE_MENU_OPENED_CLAIMED",
    derived: 17,
    notes: "the record measured menu_opened_by_first_key=false",
    claims: (lines, head) => setClaim(lines, head, "K068", "menu_opened", "TRUE"),
  },
  {
    name: "stage47 record edited to opened=true",
    code: "ENTERPRISE_MENU_OPENED_CLAIMED",
    derived: 17,
    notes: "the same refusal from the measured side, through KEY_ENT_EVIDENCE",
    evidence: (ev) => {
      const f = join(ev, "stage47", "en-cascades.json");
      const j = JSON.parse(readFileSync(f, "utf8"));
      const hit = (j.cascades ?? []).find((c) => /^Alt-N,\s*P$/.test(String(c.sequence ?? "")));
      if (hit) hit.menu_opened_by_first_key = true;
      writeFileSync(f, JSON.stringify(j), "utf8");
    },
  },
  {
    name: "K068 denies a record the dump holds",
    code: "ENTERPRISE_PROBE_RECORD_ABSENT",
    derived: 17,
    notes: "probe_record NO against a sequence the sweep pressed",
    claims: (lines, head) => setClaim(lines, head, "K068", "probe_record", "NO"),
  },
  {
    name: "K068 second-key effect retyped",
    code: "ENTERPRISE_SECOND_KEY_UNSUNG",
    derived: 17,
    notes: "the record's activation channels say menu-switch:project",
    claims: (lines, head) => setClaim(lines, head, "K068", "second_key_effect", "menu-switch:view"),
  },
  {
    name: "K072 class hidden as NOT_MODELLED",
    code: "ENTERPRISE_SUCCESSOR_CLASS_WRONG",
    derived: 17,
    notes: "the measured labels put Resources on Alt+O, R, so the old label is a claim the evidence refuses",
    claims: (lines, head) => setClaim(lines, head, "K072", "successor_class", "NOT_MODELLED"),
  },
  {
    name: "K075 class invented as ALT_O_LETTERED",
    code: "ENTERPRISE_SUCCESSOR_CLASS_WRONG",
    derived: 17,
    notes: "no measured label answers Resource Codes, so the class falls on its own: the reference column still says"
      + " a dash, and a claim that names nothing has no successor for the model to refuse (the next two plants do that)",
    claims: (lines, head) => setClaim(lines, head, "K075", "successor_class", "ALT_O_LETTERED"),
  },
  {
    name: "K072 successor moved to another menu",
    code: "ENTERPRISE_SUCCESSOR_UNSUPPORTED",
    derived: 17,
    notes: "view.view.fields is a measured row, just not a match for Help's Resources",
    claims: (lines, head) => setClaim(lines, head, "K072", "successor_ref", "view.view.fields"),
  },
  {
    name: "K075 names a successor while NOT_MODELLED",
    code: "ENTERPRISE_SUCCESSOR_UNSUPPORTED",
    derived: 17,
    notes: "the class says nothing answers the row, the reference column says otherwise",
    claims: (lines, head) => setClaim(lines, head, "K075", "successor_ref", "organization.org.resources"),
  },
  {
    name: "K072 successor letter becomes z",
    code: "ENTERPRISE_SUCCESSOR_MISLETTERED",
    derived: 17,
    notes: "the model binds r to organization.org.resources",
    claims: (lines, head) => setClaim(lines, head, "K072", "successor_letter", "z"),
  },
  {
    name: "K072 personas claimed as administrator only",
    code: "ENTERPRISE_PERSONA_SPLIT",
    derived: 17,
    notes: "the measured row is exposed to planner and admin, and the token has to be one of the model's names",
    claims: (lines, head) => setClaim(lines, head, "K072", "successor_personas", "administrator"),
  },
  {
    name: "K072 blueprint cite moved to line 12",
    code: "ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED",
    derived: 17,
    notes: "the quoted fields have to sit on the quoted line",
    claims: (lines, head) => setClaim(lines, head, "K072", "blueprint_cite", "p6-to-cubi-mapping-matrix.md:12 (Resources | resources | Partial)"),
  },
  {
    name: "K083 cites a line for the thing it claims is absent",
    code: "ENTERPRISE_BLUEPRINT_CITE_UNCONFIRMED",
    derived: 17,
    notes: "a none-claim that the mapping matrix contradicts",
    claims: (lines, head) => setClaim(lines, head, "K083", "blueprint_cite", "p6-to-cubi-mapping-matrix.md:83 (Curves | no counterpart)"),
  },
  {
    name: "K072 loses its commit hash",
    code: "ENTERPRISE_DECISION_COMMIT_UNREACHABLE",
    derived: 17,
    notes: "a product decision with no commit in the published cells is an unevidenced decision",
    register: (lines, head) => mapRegister(lines, head, ["K072"], "divergence", (v) => v.replace(/commit\s+[0-9a-f]{7,40}/g, "the product decision")),
  },
  {
    name: "K072 cites an unresolvable commit",
    code: "ENTERPRISE_DECISION_COMMIT_UNREACHABLE",
    derived: 17,
    notes: "git cannot resolve the hash the cell leans on",
    register: (lines, head) => mapRegister(lines, head, ["K072"], "divergence", (v) => `${v} (see also commit deadbeef1234567)`),
  },
  {
    name: "K072 cites a commit that never touched the block",
    code: "ENTERPRISE_DECISION_COMMIT_UNRELATED",
    derived: 17,
    notes: "45d2c2b05 is an ancestor of HEAD and changes no organization block in the shell",
    register: (lines, head) => mapRegister(lines, head, ["K072"], "divergence", (v) => `${v} (also commit 45d2c2b05)`),
  },
  {
    name: "K075 says removed and names no live menu",
    code: "ENTERPRISE_REMOVED_CLAIM_CONTRADICTED",
    derived: 17,
    notes: "the pre-KB-06 prose shape: the model renders the family on Alt+O while the cells hide it",
    register: (lines, head) => mapRegister(lines, head, ["K075"], ["divergence", "cubi_impl"], (v) => `${v} - the menu was removed by design`.replace(/Alt\+O/g, "Alt+Q")),
  },
  {
    name: "K072 stops naming its successor",
    code: "ENTERPRISE_PROSE_SILENT",
    derived: 17,
    notes: "a row the evidence answers must say so in the cells a reader reads",
    register: (lines, head) => mapRegister(lines, head, ["K072"], ["divergence", "actual", "cubi_impl"], (v) => v.split("resources").join("rosters")),
  },
  {
    name: "K073 stops naming the row it shares a record with",
    code: "ENTERPRISE_SEQUENCE_REUSED_UNSUNG",
    derived: 17,
    notes: "K073 and K074 are judged on the same Alt-N, O record",
    register: (lines, head) => mapRegister(lines, head, ["K073"], ["divergence", "actual"], (v) => v.split("K074").join("the sibling row")),
  },
  {
    name: "K068 basis leaks a template",
    code: "ENTERPRISE_UNEXPANDED_TEMPLATE",
    derived: 17,
    notes: "a published cell with a literal dollar-brace is a template, not a finding",
    register: (lines, head) => mapRegister(lines, head, ["K068"], "evidence_basis", (v) => v + " and " + "$" + "{probe.verdict}"),
  },
  {
    name: "K002 cites the reach dump for a sequence it never pressed",
    code: "REGISTER_REACH_CITE_WITHOUT_RECORD",
    derived: 17,
    notes: "reach/reach-cascades.json holds six records; Alt-F, O is not one of them",
    register: (lines, head) => mapRegister(lines, head, ["K002"], "evidence", (v) => `${v}, reach/reach-cascades.json`),
  },
  {
    name: "K001 basis says PROBED and names nothing",
    code: "BASIS_PROBED_WITHOUT_ARTIFACT",
    also: ["BASIS_PROBED_WITHOUT_HEAD"],
    derived: 17,
    notes: "the shape every hot-key row carried before KB-06c; with no artifact there is no head either",
    register: (lines, head) => {
      mapRegister(lines, head, ["K001"], "evidence_basis", () => "PROBED on the live shell, read by hand");
      mapRegister(lines, head, ["K001"], "evidence", () => "a hand read, nothing filed");
    },
  },
  {
    name: "K001 names an artifact but no head",
    code: "BASIS_PROBED_WITHOUT_HEAD",
    derived: 17,
    notes: "the other half of the same hole: an unlocated dump is not evidence",
    register: (lines, head) => mapRegister(lines, head, ["K001"], "evidence_basis", () => "PROBED (stage47/en-cascades.json: this exact letter pair, activated in the runtime)"),
  },
  {
    name: "K053 basis has a STATIC leg with no document",
    code: "BASIS_STATIC_WITHOUT_DOCUMENT",
    derived: 17,
    notes: "a STATIC read has to name what was read",
    register: (lines, head) => mapRegister(lines, head, ["K053"], "evidence_basis", () => "STATIC - the decision is carried from an owner note only"),
  },
  {
    name: "K068 basis names a head no dump records",
    code: "BASIS_HEAD_NOT_RECORDED",
    derived: 17,
    notes: "git cannot resolve it either, so the row measures a head this checkout does not have",
    register: (lines, head) => mapRegister(lines, head, ["K068"], "evidence_basis", (v) => `${v} (gitHead 0b0b0b0b0b0b)`),
  },
  {
    name: "K068 basis cites a file that is not tracked",
    code: "REGISTER_ARTIFACT_ABSENT",
    derived: 17,
    notes: "every artifact token on the row has to exist in this checkout",
    register: (lines, head) => mapRegister(lines, head, ["K068"], "evidence_basis", (v) => `${v} and stage47/zz-absent-dump.json`),
  },
];

const GREEN = [
  { name: "untouched copies", notes: "the committed claims, and copies of the register and evidence root" },
  { name: "evidence root only relocated", notes: "KEY_ENT_EVIDENCE points at a byte copy - what is measured did not change", evidence: true },
  { name: "unrelated prose edit on K001", notes: "a non-Enterprise row's divergence gains a sentence", register: (lines, head) => mapRegister(lines, head, ["K001"], "divergence", (v) => `${v} - and the row stays where the verdict column puts it`) },
];

export default function plant(ctx) {
  const { REPO, EVIDENCE_COMMITTED, CLAIMS, MATRIX, ARTIFACT, audit, renderTable, read } = ctx;
  AUDIT = audit;
  const REGISTER = process.env.KEY_ENT_CONTROL_REGISTER ? resolve(process.env.KEY_ENT_CONTROL_REGISTER) : MATRIX;
  rmSync(SCRATCH, { recursive: true, force: true });
  mkdirSync(SCRATCH, { recursive: true });
  const claimsHead = splitTable(read(CLAIMS));
  const matrixHead = splitTable(read(REGISTER));
  const failures = [];
  const covered = new Set();
  const base = runCodes({ KEY_ENT_REGISTER: REGISTER });
  const baseline = new Set(base.codes);
  if (!base.codes.length && base.derived === 17) {
    console.log(`baseline: the register under test is refusal-free (${relative(REPO, REGISTER) || REGISTER}) - every plant below stands on its own`);
  } else {
    failures.push(`baseline not green: refusals [${base.codes.join(" ")}] derived ${base.derived} on ${relative(REPO, REGISTER) || REGISTER} - point KEY_ENT_CONTROL_REGISTER at the composed register`);
    console.log(`FAIL baseline - the register under test already refuses [${base.codes.join(" ")}]`);
  }

  for (const [n, p] of PLANTS.entries()) {
    const dir = join(SCRATCH, `plant-${n}`);
    mkdirSync(dir, { recursive: true });
    const env = { KEY_ENT_REGISTER: REGISTER };
    if (p.claims) {
      const lines = [...claimsHead.lines];
      p.claims(lines, claimsHead.head);
      const f = join(dir, "key-enterprise-claims.tsv");
      writeFileSync(f, lines.join(NL) + NL, "utf8");
      env.KEY_ENT_CLAIMS = f;
    }
    if (p.register) {
      const lines = [...matrixHead.lines];
      p.register(lines, matrixHead.head);
      const f = join(dir, "register.tsv");
      writeFileSync(f, lines.join(NL) + NL, "utf8");
      env.KEY_ENT_REGISTER = f;
    }
    if (p.evidence) {
      const root = join(dir, "evidence");
      copyEvidence(EVIDENCE_COMMITTED, root);
      p.evidence(root);
      env.KEY_ENT_EVIDENCE = root;
    }
    const run = runCodes(env);
    const got = new Set(run.codes);
    const want = new Set([p.code, ...(p.also ?? [])]);
    covered.add(p.code);
    const extra = [...got].filter((c) => !want.has(c) && !baseline.has(c));
    const missed = [...want].filter((c) => !got.has(c));
    const countOff = run.derived !== p.derived;
    if (extra.length || missed.length || countOff || run.rc === null) {
      failures.push(`${p.code} / ${p.name}: got [${[...got].join(" ")}] want [${[...want].join(" ")}] derived ${run.derived}/${p.derived}${run.rc === null ? " (child stopped: " + run.tail + ")" : ""}`);
      console.log(`FAIL ${p.name} - ${p.code}${extra.length ? ` extra ${extra.join(",")}` : ""}${missed.length ? ` missing ${missed.join(",")}` : ""}${countOff ? ` derived ${run.derived} != ${p.derived}` : ""}`);
    } else {
      console.log(`ok   ${p.name} - ${p.code}${p.also ? ` (+${p.also.join(",")})` : ""} on ${run.derived} rows`);
    }
  }

  for (const [n, g] of GREEN.entries()) {
    const dir = join(SCRATCH, `green-${n}`);
    mkdirSync(dir, { recursive: true });
    const env = { KEY_ENT_REGISTER: REGISTER };
    const lines = [...claimsHead.lines];
    writeFileSync(join(dir, "key-enterprise-claims.tsv"), lines.join(NL) + NL, "utf8");
    env.KEY_ENT_CLAIMS = join(dir, "key-enterprise-claims.tsv");
    if (g.evidence) { copyEvidence(EVIDENCE_COMMITTED, join(dir, "evidence")); env.KEY_ENT_EVIDENCE = join(dir, "evidence"); }
    if (g.register) {
      const rl = [...matrixHead.lines];
      g.register(rl, matrixHead.head);
      writeFileSync(join(dir, "register.tsv"), rl.join(NL) + NL, "utf8");
      env.KEY_ENT_REGISTER = join(dir, "register.tsv");
    }
    const run = runCodes(env);
    if (run.codes.length || run.derived !== 17) {
      failures.push(`green / ${g.name}: refused [${run.codes.join(" ")}] derived ${run.derived}`);
      console.log(`FAIL ${g.name} - expected 0 refusals, got ${run.codes.join(",") || "none"} on ${run.derived} rows`);
    } else {
      console.log(`ok   ${g.name} - 0 refusals on ${run.derived} rows (${g.notes})`);
    }
  }

  /* The whole check leg, in the shape CI runs it: green, and the table is not stale. A child, so the CLI wiring
     is what gets proved, with every control knob stripped from its environment - KEY_ENT_CONTROL inherited by a
     child makes it plant again instead of checking. */
  const childEnv = { ...process.env };
  for (const k of KNOBS) delete childEnv[k];
  childEnv.KEY_ENT_REGISTER = REGISTER;
  const check = spawnSync(process.execPath, [AUDITOR, "--check"], { cwd: REPO, encoding: "utf8", timeout: 240000, env: childEnv });
  const checkOut = String(check.stdout ?? "");
  if (check.status !== 0 || !checkOut.includes("ENTERPRISE_AUDIT_GREEN") || !checkOut.includes("0 refusals")) {
    failures.push(`--check leg on the composed register: rc ${check.status} - ${checkOut.split(NL).filter(Boolean)[0] ?? "no output"}`);
    console.log("FAIL --check leg - the auditor does not pass the register it is being handed");
  } else {
    console.log(`ok   --check leg - ${checkOut.match(/ENTERPRISE_AUDIT_GREEN: (\S+)/)?.[1] ?? "adjudication table"} is green and not stale`);
  }

  /* The published table has to be what the evidence derives, byte for byte, not just non-stale by column. */
  const res = audit();
  const derivedText = renderTable(res.derived);
  const committedText = existsSync(ARTIFACT) ? read(ARTIFACT) : "";
  if (derivedText !== committedText) {
    const a = committedText.split(NL);
    const b = derivedText.split(NL);
    let first = 0;
    while (first < Math.max(a.length, b.length) && a[first] === b[first]) first += 1;
    failures.push(`ENTERPRISE_AUDIT_STALE: committed ${relative(REPO, ARTIFACT)} differs from the derivation at line ${first + 1}`);
    console.log(`FAIL adjudication table vs derivation - first difference at line ${first + 1}`);
  } else {
    console.log(`ok   adjudication table is the derivation - ${res.derived.length} rows, byte for byte`);
  }
  if (res.refusals.length) {
    console.log(`note the register inside this checkout is the pre-KB-06c one (${res.refusals.length} refusal group(s)); the legs above run against ${relative(REPO, REGISTER) || REGISTER}`);
  }

  const orphans = CODES.filter((c) => !covered.has(c));
  const unknown = [...covered].filter((c) => !CODES.includes(c));
  if (orphans.length) failures.push(`unplanted codes: ${orphans.join(", ")}`);
  if (unknown.length) failures.push(`codes no longer in the auditor's list: ${unknown.join(", ")}`);
  console.log(`controls: ${PLANTS.length} plants cover ${covered.size} of ${CODES.length} codes, ${GREEN.length} green shapes, 1 check leg, 1 derivation leg`);
  if (orphans.length) console.log(`  unplanted: ${orphans.join(", ")}`);
  if (failures.length) {
    console.log(`ENTERPRISE CONTROLS FAIL (${failures.length}):`);
    for (const f of failures) console.log("  " + f);
    return 1;
  }
  console.log(`ENTERPRISE CONTROLS PASS: ${PLANTS.length} plants fired exactly the code each claims, ${GREEN.length} green shapes stayed silent, and ${relative(REPO, ARTIFACT)} matches its derivation`);
  return 0;
}

/* ------------------------------------------------------------------ helpers */

function splitTable(text) {
  const lines = text.replace(/\r\n/g, NL).trimEnd().split(NL);
  return { head: lines[0].split(TAB), lines };
}

function rowIndexOf(lines, head, id) {
  for (let i = 1; i < lines.length; i += 1) {
    const first = String(lines[i]).split(TAB)[0];
    if (first === id || first === `ENG-KEY-${id}`) return i;
  }
  return -1;
}

function setClaim(lines, head, id, field, value) {
  const i = rowIndexOf(lines, head, id);
  if (i < 0) throw new Error(`plant target ${id} is not in the claims table`);
  const cells = lines[i].split(TAB);
  cells[head.indexOf(field)] = value;
  lines[i] = cells.join(TAB);
}

function mapRegister(lines, head, ids, fields, fn) {
  const cols = (Array.isArray(fields) ? fields : [fields]).map((f) => head.indexOf(f));
  if (cols.some((c) => c < 0)) throw new Error("plant asked for a register column that is not there");
  for (let i = 1; i < lines.length; i += 1) {
    const cells = lines[i].split(TAB);
    if (!ids.includes(String(cells[0]).replace("ENG-KEY-", ""))) continue;
    for (const c of cols) cells[c] = fn(cells[c] ?? "");
    lines[i] = cells.join(TAB);
  }
}

function copyEvidence(from, to) {
  for (const f of [join("stage47", "en-cascades.json"), join("stage47", "runtime.json"), join("reach", "reach-cascades.json")]) {
    mkdirSync(dirname(join(to, f)), { recursive: true });
    copyFileSync(join(from, f), join(to, f));
  }
}

function runCodes(env) {
  const res = withEnv(env, () => AUDIT());
  if (res.fatal) return { codes: ["READ_FAILURE"], derived: -1, rc: 1, tail: String(res.fatal[0]) };
  return {
    codes: [...new Set(res.refusals.map((f) => String(f).split(":")[0]))].sort(),
    derived: res.derived.length,
    rc: 0,
    tail: "",
  };
}

/* The auditor reads its inputs from the environment at call time, so a plant is a path swap around one call.
   Every knob is restored afterwards, including the two that would make a leg re-enter this file: a child that
   inherits KEY_ENT_CONTROL starts planting again instead of checking, which is how the first run of this leg
   spent thirty minutes proving nothing. */
const KNOBS = ["KEY_ENT_REGISTER", "KEY_ENT_CLAIMS", "KEY_ENT_EVIDENCE", "KEY_ENT_OUT_DIR", "KEY_ENT_OUT", "KEY_ENT_CODES", "KEY_ENT_CONTROL"];

function withEnv(extra, fn) {
  const saved = new Map(KNOBS.map((k) => [k, process.env[k]]));
  try {
    for (const k of KNOBS) delete process.env[k];
    for (const [k, v] of Object.entries(extra)) process.env[k] = String(v);
    return fn();
  } finally {
    for (const [k, v] of saved) {
      if (v === undefined) delete process.env[k];
      else process.env[k] = v;
    }
  }
}


// Split the false archive paragraph out of the attempt-4 gate log.
// The paragraph was written by me at 19:05Z while the shell still held the file open, so it sits inside the
// transcript between leg B's header and its first progress row. The claim in it is also wrong: the leg was not
// killed, it completed green. This script removes that line, writes the corrected transcript under an honest
// name, and files the explanation beside it. It refuses to run if the paragraph is not found exactly once.
import { readFileSync, writeFileSync, existsSync } from "node:fs";

const DIR = "C:/Users/SAAM FF/Documents/GitHub/cubi-util002c/docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates";
const FROM = `${DIR}/tools005-merge5-python.attempt4-killed-at-tool-cap.txt`;
const TO = `${DIR}/tools005-merge5-python.attempt4-green-on-c146e3cba.txt`;
const NOTE = `${DIR}/tools005-merge5-python.attempt4-renaming-incident.txt`;

const raw = readFileSync(FROM, "utf8");
const lines = raw.split(/\r?\n/);
const hits = lines.filter((l) => l.startsWith("ARCHIVED 2026-12-16T19:05Z"));
if (hits.length !== 1) throw new Error(`expected exactly one ARCHIVED paragraph, found ${hits.length}`);
for (const marker of ["LEG_A_EXIT=0", "LEG_B_EXIT=0", "181 passed in 877.72s", "174 passed, 7 skipped in 851.73s"]) {
  if (!raw.includes(marker)) throw new Error(`refusing to rename a log that lacks ${marker}`);
}
const kept = lines.filter((l) => !l.startsWith("ARCHIVED 2026-12-16T19:05Z")).join("\n");
if (existsSync(TO)) throw new Error(`${TO} already exists; refusing to overwrite a gate log`);
writeFileSync(TO, kept, "utf8");
console.log(`attempt4_lines_in=${lines.length} lines_out=${kept.split("\n").length} removed=1`);
console.log(`attempt4_written=${TO.split("/").pop()}`);

writeFileSync(
  NOTE,
  [
    "# attempt 4 — what actually happened to this gate log (corrected 2026-12-16T19:20Z)",
    "",
    "`tools005-merge5-python.attempt4-green-on-c146e3cba.txt` is a complete, green run of the merge-5 python legs",
    "on head `c146e3cbaea1e0d044153c12a5df3fa77a3609bf`, tree `2aededf38a8168ec92fd15f5e3db54781efebc29`, main tip",
    "`59a3d1a29`, against the throw-away cluster on 5432 (probe: 5433 dead, 5432 alive as cubi_e2e_test@cubi_e2e_test,",
    "zero leftover cubi_* schemas):",
    "",
    "    leg A  live DSN     181 passed in 877.72s            LEG_A_EXIT=0   started 18:47:53Z",
    "    leg B  no DSN       174 passed, 7 skipped in 851.73s LEG_B_EXIT=0   started 19:02:38Z",
    "",
    "With -rs on leg B the seven skips are named and all seven read `CONSTRUCTION_PM_POSTGRES_DSN is not",
    "configured`, at test_migrations_summary_register.py:229, test_migrations_summarize_store.py:342 and :376,",
    "test_migrations_identity_account_columns.py:272, and three in test_summarize_postgres.py:520. Leg A names the",
    "same 181 tests with zero skips, so the live half executed there. 181 = 174 + 7.",
    "",
    "Why the file had the wrong name. At 19:05Z I sampled the log, saw it stop mid-leg A, and concluded the",
    "harness had cut the background shell at its ten-minute limit. It had not: the shell was still running, and I",
    "renamed a file that the shell held open. The leg therefore kept appending to the renamed inode, and the run",
    "finished green inside the file labelled as having no verdict. Two side effects of that mistake are recorded",
    "here rather than quietly repaired:",
    "",
    "1. The paragraph I appended at 19:05Z landed inside the transcript, between leg B's header and its first",
    "   progress row, because the shell's handle wrote past it by byte offset. It is removed from the log by this",
    "   incident's own script (`tools/tools005-attempt4-relabel.mjs`) and lives here instead.",
    "2. When the old shell ended at 19:17Z it ran `echo ... >> tools005-merge5-python.txt` by name, which by then",
    "   was attempt 5's fresh log. Attempt 5's file therefore carries a `python_done=0` line written by attempt 4",
    "   while attempt 5 was still in leg A. Attempt 5's own `LEG_A_EXIT`/`LEG_B_EXIT` markers, written through its",
    "   open block redirect, are the lines to read; the stray `python_done=0` is not a completion marker for it.",
    "",
    "The two runs overlapped from 19:03:34Z to 19:17Z. They did not contend for the database: attempt 4 was in leg",
    "B during that window, and leg B is the control that strips every DSN variable and skips the live tests.",
    "",
  ].join("\n"),
  "utf8",
);
console.log(`note_written=${NOTE.split("/").pop()}`);

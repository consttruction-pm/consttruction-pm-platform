#!/usr/bin/env bash
# Client legs on the merge-8 tree, in one transcript: the six CI legs, the client unit suite, and the bundle identity
# chain that decides whether a new witness run is owed.
#
# Merge 8 moved 11 paths under apps/ (main's monitor-thresholds work) with nothing in src/ or tests/, so the client is
# the half that has to be measured again. Two numbers are decided here rather than assumed:
#
#   * the bundle digest — if the rebuilt bytes equal run 09's served bundle, the witness carries; if not, run 10 is
#     owed. A changed source tree makes identity *unlikely*, but the only honest answer is the one sha256 prints.
#   * the client test count — main added apps/web/src/workspace-monitor-thresholds.test.ts and
#     workspace-dialog-open-state.test.ts is already in, so the denominator moves and the count is re-measured.
#
# Invoked directly (node ./node_modules/...) because `npm run` exits 126 on this host.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge8-client-legs.txt"
CT="$BUNDLE/gates/tools005-merge8-client-tests.txt"
PRE="de9f81e53"
cd "$ROOT/apps/web" || exit 70
: > "$OUT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "main_tip=$(git -C "$ROOT" rev-parse --short origin/main)"
  echo "pre_merge_head=$PRE"
  echo "=== pre-build bundle as it sits in dist (the run-09 witnessed bytes) ==="
  sha256sum dist/web/src/main.bundle.js
  stat -c "prebuild_bytes=%s" dist/web/src/main.bundle.js
  echo ""
  echo "=== leg 1 typecheck (tsc --noEmit) ==="
  node node_modules/typescript/bin/tsc --noEmit
  echo "TYPECHECK_EXIT=$?"
  echo "=== leg 2 tsconfig.test.json ==="
  node node_modules/typescript/bin/tsc -p tsconfig.test.json
  echo "TESTTSC_EXIT=$?"
  echo "=== leg 3 tsconfig.build.json ==="
  node node_modules/typescript/bin/tsc -p tsconfig.build.json
  echo "BUILDTSC_EXIT=$?"
  echo "=== leg 4 bundle ==="
  ./node_modules/.bin/esbuild src/main.ts src/landing-entry.ts src/global-assistant-launcher.ts src/enterprise-entry.ts src/ai-workbench-entry.ts --bundle --format=esm --target=es2022 --outdir=dist/web/src --entry-names='[name].bundle'
  echo "ESBUILD_EXIT=$?"
  sha256sum dist/web/src/main.bundle.js
  stat -c "%s bytes" dist/web/src/main.bundle.js
  echo "=== leg 5 preview-server tests ==="
  node --test preview-server.test.mjs
  echo "PREVIEWTEST_EXIT=$?"
  echo "=== leg 6 harness selector tests ==="
  node --test e2e/harness-selectors.test.mjs
  echo "HARNESS_EXIT=$?"
  echo ""
  echo "=== bundle comparison against every recorded gate build and witness ==="
  node -e '
  const {execSync} = require("child_process");
  const out = execSync("sha256sum dist/web/src/main.bundle.js", {encoding:"utf8"}).trim().split(/\s+/)[0];
  const size = Number(execSync("stat -c %s dist/web/src/main.bundle.js", {encoding:"utf8"}).trim());
  const read = (f, label) => {
    try {
      const t = require("fs").readFileSync(f, "utf8");
      const m = [...t.matchAll(/([0-9a-f]{64})\s+\*?dist[\/\\]web[\/\\]src[\/\\]main\.bundle\.js/g)];
      const s = [...t.matchAll(/(\d+) bytes/g)];
      console.log(`${label}_sha256=${m.length ? m[m.length - 1][1] : "none"} ${label}_bytes=${s.length ? s[s.length - 1][1] : "none"}`);
      return m.length ? m[m.length - 1][1] : "";
    } catch (e) { console.log(`${label}_sha256=file_missing (${e.code || e.message})`); return ""; }
  };
  const served = (f, label) => {
    try {
      const t = require("fs").readFileSync(f, "utf8");
      const m = t.match(/(?:^| )served_sha256=([0-9a-f]{64})/);
      console.log(`${label}_sha256=${m ? m[1] : "none"}`);
      return m ? m[1] : "";
    } catch (e) { console.log(`${label}_sha256=file_missing (${e.code || e.message})`); return ""; }
  };
  const G = "../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/";
  const b3 = read(G + "tools005-merge3-client-legs.txt", "merge3_build");
  const b4 = read(G + "tools005-merge4-client-legs.txt", "merge4_build");
  const b5 = read(G + "tools005-merge5-client-legs.txt", "merge5_build");
  const r8 = served(G + "tools005-run08-serving.txt", "run08_served");
  const r9 = served(G + "tools005-run09-serving.txt", "run09_served");
  console.log(`merge8_build_sha256=${out} merge8_build_bytes=${size}`);
  console.log(`same_as_merge5_build=${b5 === out ? "yes" : "no"} same_as_merge4_build=${b4 === out ? "yes" : "no"} same_as_merge3_build=${b3 === out ? "yes" : "no"}`);
  console.log(`same_as_run09_served=${r9 === out ? "yes" : "no"} same_as_run08_served=${r8 === out ? "yes" : "no"}`);
  console.log(out === r9 ? "WITNESS_DECISION=run09_carries (the merged tree builds the bytes the browser already served)"
                          : "WITNESS_DECISION=run10_owed (the merged tree builds different bytes than run 09 served)");
  '
  echo ""
  echo "=== why the client tree moved: main's apps paths, none of them this unit's ==="
  git -C "$ROOT" diff --name-only "$PRE" HEAD -- apps | sed 's/^/  /'
  git -C "$ROOT" diff --numstat "$PRE" HEAD -- apps | awk '{a+=$1; d+=$2; n++} END {print "  apps_files="n " added="a " deleted="d}'
} >> "$OUT" 2>&1
LEGS_RC=$?
echo "legs_done=$LEGS_RC" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge8-client-legs.done"

: > "$CT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "test_files=$(ls src/*.test.ts | wc -l)"
  echo "test_files_pre_merge=$(git -C "$ROOT" ls-tree --name-only -r "$PRE" apps/web/src | grep -c 'test\.ts$')"
  echo "=== tsx --test src/*.test.ts on the merge-8 tree ==="
  node node_modules/tsx/dist/cli.mjs --test src/*.test.ts
  echo "CLIENT_SUITE_EXIT=$?"
} >> "$CT" 2>&1
{
  echo "client_suite_grep=$(grep -E '^ℹ (tests|pass|fail|cancelled|skipped|todo|duration_ms)' "$CT" | tr '\n' ' ')"
  echo "exit_line=$(grep -oE "CLIENT_SUITE_EXIT=[0-9]+" "$CT")"
  echo "subtests=$(grep -c '^# Subtest:' "$CT")"
} >> "$CT"
echo "suite_done=0" >> "$CT"
echo done > "$BUNDLE/gates/tools005-merge8-client-tests.done"
tail -30 "$OUT"
grep -E "^ℹ (tests|pass|fail)" "$CT"

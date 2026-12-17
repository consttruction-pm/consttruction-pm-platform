#!/usr/bin/env bash
# Client legs on the merge-9 tree, in one transcript: the six CI legs, the client unit suite, and the bundle identity
# chain that decides whether a new witness run is owed.
#
# Merge 9 is merge 8 seen from the other side: main's 17 paths contain no .ts, no .tsx and nothing under apps/, so the
# apps tree hashes identically across the merge (49dbeda15af9 on both sides). That is a reason to expect the bundle to
# carry, not a licence to claim it — the bundle is built from the tree and hashed here, and compared against the exact
# bytes witness run 10 served (gates/tools005-run10-serving.txt). Equal bytes means run 10 speaks for the landing tree;
# different bytes means a run 11 window is owed before anything lands.
#
# The client suite is still re-counted rather than quoted: the denominator is stamped on this tree so the number in the
# record is the one this tree produced, whatever the tree-identity argument would have predicted.
#
# Invoked directly (node ./node_modules/...) because `npm run` exits 126 on this host.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge9-client-legs.txt"
CT="$BUNDLE/gates/tools005-merge9-client-tests.txt"
PRE="5ab4d5891"
cd "$ROOT/apps/web" || exit 70
: > "$OUT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "main_tip=$(git -C "$ROOT" rev-parse --short origin/main)"
  echo "pre_merge_head=$PRE"
  echo "apps_tree_pre=$(git -C "$ROOT" rev-parse "$PRE:apps")"
  echo "apps_tree_head=$(git -C "$ROOT" rev-parse HEAD:apps)"
  echo "changed_paths_under_apps=$(git -C "$ROOT" diff --name-only c8e4f76e0 903894718 -- apps | wc -l)"
  echo "changed_ts_or_tsx=$(git -C "$ROOT" diff --name-only c8e4f76e0 903894718 -- '*.ts' '*.tsx' | wc -l)"
  echo "=== pre-build bundle as it sits in dist (the run-10 witnessed bytes) ==="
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
      const b = t.match(/served_bytes=(\d+)/);
      console.log(`${label}_sha256=${m ? m[1] : "none"} ${label}_bytes=${b ? b[1] : "none"}`);
      return m ? m[1] : "";
    } catch (e) { console.log(`${label}_sha256=file_missing (${e.code || e.message})`); return ""; }
  };
  const G = "../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/";
  const b5 = read(G + "tools005-merge5-client-legs.txt", "merge5_build");
  const b8 = read(G + "tools005-merge8-client-legs.txt", "merge8_build");
  const r9 = served(G + "tools005-run09-serving.txt", "run09_served");
  const r10 = served(G + "tools005-run10-serving.txt", "run10_served");
  console.log(`merge9_build_sha256=${out} merge9_build_bytes=${size}`);
  console.log(`same_as_merge8_build=${b8 === out ? "yes" : "no"} same_as_merge5_build=${b5 === out ? "yes" : "no"}`);
  console.log(`same_as_run10_served=${r10 === out ? "yes" : "no"} same_as_run09_served=${r9 === out ? "yes" : "no"}`);
  console.log(out === r10 ? "WITNESS_DECISION=run10_carries (the merged tree builds the bytes the browser already served)"
                          : "WITNESS_DECISION=run11_owed (the merged tree builds different bytes than run 10 served)");
  // control: the comparison must be able to say no. A digest that is not this build must not read as equal.
  console.log(`identity_control: mutated_digest_match=${(out.slice(0, 63) + (out[63] === "a" ? "b" : "a")) === out ? "equal_IS_BROKEN" : "refused_as_expected"}`);
  '
  echo ""
  echo "=== what merge 9 did to the client, stated as a count ==="
  git -C "$ROOT" diff --name-only "$PRE" HEAD -- apps | sed 's/^/  /'
  echo "  apps_files=$(git -C "$ROOT" diff --name-only "$PRE" HEAD -- apps | wc -l)"
} >> "$OUT" 2>&1
LEGS_RC=$?
echo "legs_done=$LEGS_RC" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge9-client-legs.done"

: > "$CT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "test_files=$(ls src/*.test.ts | wc -l)"
  echo "test_files_pre_merge=$(git -C "$ROOT" ls-tree --name-only -r "$PRE" apps/web/src | grep -c 'test\.ts$')"
  echo "=== tsx --test src/*.test.ts on the merge-9 tree ==="
  node node_modules/tsx/dist/cli.mjs --test src/*.test.ts
  echo "CLIENT_SUITE_EXIT=$?"
} >> "$CT" 2>&1
{
  echo "client_suite_grep=$(grep -E '^ℹ (tests|pass|fail|cancelled|skipped|todo|duration_ms)' "$CT" | tr '\n' ' ')"
  echo "exit_line=$(grep -oE "CLIENT_SUITE_EXIT=[0-9]+" "$CT")"
  echo "subtests=$(grep -c '^# Subtest:' "$CT")"
} >> "$CT"
echo "suite_done=0" >> "$CT"
echo done > "$BUNDLE/gates/tools005-merge9-client-tests.done"
tail -30 "$OUT"
grep -E "^ℹ (tests|pass|fail)" "$CT"

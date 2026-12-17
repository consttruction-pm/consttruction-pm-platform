#!/usr/bin/env bash
# Client legs on the merge-5 tree. The same six legs the CI runs (typecheck, the two project tsc passes, the
# esbuild bundle, preview-server tests, harness-selector tests), invoked directly because `npm run` exits 126
# on this host.
#
# Run 08 cannot carry to this head for two independent reasons, and this transcript is where the second one is
# measured rather than asserted. First, main's CB-37 (eb71f9b38, PR #2484) rewrote dialog-open paths under
# apps/web/src, so the client tree the browser ran is gone. Second, this unit's own renumbering moved two
# comments in apps/web/src/workspace-administration.ts and its test. The bundle digest below decides what gets
# reported; the comparison runs against both recorded gate builds (merge 3's b1322c8b and merge 4's 370134c4).
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge5-client-legs.txt"
cd "$ROOT/apps/web" || exit 70
: > "$OUT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "main_tip=$(git -C "$ROOT" rev-parse --short origin/main)"
  echo "=== pre-build bundle as it sits in dist (the run-08 witnessed bytes) ==="
  sha256sum dist/web/src/main.bundle.js
  stat -c "prebuild_bytes=%s" dist/web/src/main.bundle.js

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

  echo "=== bundle comparison against the recorded gate builds ==="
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
  const g = (n) => `../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-${n}-client-legs.txt`;
  const b3 = read(g("merge3"), "merge3_build");
  const b4 = read(g("merge4"), "merge4_build");
  console.log(`merge5_build_sha256=${out} merge5_build_bytes=${size}`);
  console.log(`bundle_same_as_merge3_build=${b3 === out ? "yes" : "no"} bundle_same_as_merge4_build=${b4 === out ? "yes" : "no"}`);
  '
  echo "=== why the client tree moved: CB-37 paths this unit did not write ==="
  git -C "$ROOT" diff --name-only 15431cb6a HEAD -- apps/web/src | head -20
  git -C "$ROOT" diff --numstat 15431cb6a HEAD -- apps/web/src | awk '{a+=$1; d+=$2; n++} END {print "  apps_web_src_files="n " added="a " deleted="d}'
} >> "$OUT" 2>&1
echo "legs_done=$?" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge5-client-legs.done"
tail -26 "$OUT"

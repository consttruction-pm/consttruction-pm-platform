#!/usr/bin/env bash
# Client legs on the merge-4 tree. Same six legs the CI runs (typecheck, the two project tsc passes, the
# esbuild bundle, preview-server tests, harness-selector tests), invoked directly because `npm run` exits 126
# on this host. The transcript also records the bundle digest before and after the rebuild: merge 4 changed
# two apps/web comments (step 54 -> 55), so the byte-level question "did the witnessed bundle actually move"
# has to be answered here rather than assumed, because it decides whether witness run 07 carries or run 08 is
# required.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
BUNDLE="$ROOT/docs/workspace/evidence/tools005-summary-periods-2026-12-16"
OUT="$BUNDLE/gates/tools005-merge4-client-legs.txt"
cd "$ROOT/apps/web" || exit 70
: > "$OUT"
{
  echo "head=$(git -C "$ROOT" rev-parse HEAD)"
  echo "tree=$(git -C "$ROOT" rev-parse HEAD^{tree})"
  echo "main_tip=$(git -C "$ROOT" rev-parse --short origin/main)"
  echo "=== pre-build bundle as it sits in dist (the run-07 witnessed bytes) ==="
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
  const b3 = read("../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-merge3-client-legs.txt", "merge3_build");
  const pm = read("../../docs/workspace/evidence/tools005-summary-periods-2026-12-16/gates/tools005-postmerge-client-legs.txt", "postmerge_build");
  console.log(`merge4_build_sha256=${out} merge4_build_bytes=${size}`);
  console.log(`bundle_same_as_merge3_build=${b3 === out ? "yes" : "no"} bundle_same_as_postmerge_build=${pm === out ? "yes" : "no"}`);
  '
} >> "$OUT" 2>&1
echo "legs_done=$?" >> "$OUT"
echo done > "$BUNDLE/gates/tools005-merge4-client-legs.done"
cat "$OUT" | tail -24

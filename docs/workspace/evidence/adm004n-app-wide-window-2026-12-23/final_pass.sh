set -u
cd "D:/CUBI/Documents/GitHub/cubi-line1-pub001/apps/web"
O=/d/Temp/adm004n
echo "start $(date -Is) head=$(git -C /d/CUBI/Documents/GitHub/cubi-line1-pub001 rev-parse --short HEAD)"
npm run build > "$O/build_final.log" 2>&1; echo "build exit=$?"
node e2e/adm004n-application-wide-prefs-v26.mjs > "$O/witness_final.log" 2>&1; echo "witness exit=$?"
cp e2e/artifacts/adm004n-application-wide-prefs-v26/witness.json "$O/witness_final.json" && echo "artifact copied: $(wc -c < "$O/witness_final.json") bytes"
npm run typecheck > "$O/typecheck_final.log" 2>&1; echo "typecheck exit=$?"
npx tsx --test src/workspace-administration.test.ts > "$O/legs_final.log" 2>&1; echo "legs exit=$?"
node --test e2e/harness-selectors.test.mjs > "$O/selectors_final.log" 2>&1; echo "selectors exit=$?"
PYTHONIOENCODING=utf-8 py -3 "$O/mutate_dialog.py" > "$O/plants_final.log" 2>&1; echo "plants exit=$?"
tail -3 "$O/plants_final.log"
echo "done $(date -Is)"

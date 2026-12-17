#!/usr/bin/env bash
# Mutation control for the repaint-paint property pinned in CI.
#
# The witness before/after pair proves the property in a browser; this proves the *CI* test would also go
# red if the product fix were removed, so the green row in `npm test` is evidence rather than decoration.
# The mutation rewrites one line of apps/web/src/ai-assistant-chat.ts to the pre-fix behaviour, runs the
# single test file, restores the file byte-identically and re-runs it. Both runs must collect the same
# number of tests; a red that also breaks collection proves nothing about the property.
set -u
ROOT="C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation"
LOGS="$ROOT/logs"
FILE="apps/web/src/ai-assistant-chat.ts"
cd "$ROOT" || exit 70
BEFORE=$(py -3.13 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$FILE")
echo "control_head=$(git rev-parse HEAD)"
echo "sha_before=$BEFORE"
cp "$FILE" "$LOGS/ai-assistant-chat.ts.control-backup"

py -3.13 -c "
import pathlib,sys
p=pathlib.Path(sys.argv[1]); t=p.read_text(encoding='utf8')
anchor='const target = session!.paint ?? paint;'
if t.count(anchor)!=1:
    print('ANCHOR_MATCHES=%d'%t.count(anchor)); sys.exit(66)
p.write_text(t.replace(anchor,'const target = paint; // MUTANT: ignore the mounted panel'),encoding='utf8')
print('mutated=1')
" "$FILE" || { echo "PAINT_CONTROL_refused=anchor"; exit 66; }

cd apps/web || exit 70
npx tsx --test src/ai-assistant-chat.test.ts > "$LOGS/chat-paint-control-mutant.log" 2>&1
MUT=$?
cd "$ROOT" || exit 70
cp "$LOGS/ai-assistant-chat.ts.control-backup" "$FILE"
AFTER=$(py -3.13 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "$FILE")
echo "sha_after=$AFTER"
if [ "$AFTER" != "$BEFORE" ]; then echo "PAINT_CONTROL_refused=restore_differs"; exit 67; fi
git status --porcelain -- "$FILE" | sed 's/^/dirty: /'

cd apps/web || exit 70
npx tsx --test src/ai-assistant-chat.test.ts > "$LOGS/chat-paint-control-restored.log" 2>&1
RES=$?
cd "$ROOT" || exit 70

count() { py -3.13 -c "import re,sys;t=open(sys.argv[1],encoding='utf8',errors='replace').read();print(len(re.findall(r'^ok [0-9]+|^not ok [0-9]+|^\s*[✔✖] ',t,re.M)))" "$1"; }
field() { py -3.13 -c "import re,sys;t=open(sys.argv[1],encoding='utf8',errors='replace').read();m=re.findall(sys.argv[2],t);print(m[-1] if m else '?')" "$1" "$2"; }
mut_tests=$(field "$LOGS/chat-paint-control-mutant.log" 'ℹ tests (\d+)')
mut_pass=$(field "$LOGS/chat-paint-control-mutant.log" 'ℹ pass (\d+)')
mut_fail=$(field "$LOGS/chat-paint-control-mutant.log" 'ℹ fail (\d+)')
res_tests=$(field "$LOGS/chat-paint-control-restored.log" 'ℹ tests (\d+)')
res_pass=$(field "$LOGS/chat-paint-control-restored.log" 'ℹ pass (\d+)')
res_fail=$(field "$LOGS/chat-paint-control-restored.log" 'ℹ fail (\d+)')
# The name of the row the mutant turned red. Without it, "the file went red" would also be satisfied by the
# mutation breaking collection, an unrelated assertion, or the harness itself.
EXPECTED_RED="an answer that arrives after the panel is re-mounted is painted into the mounted panel"
RED_NAME=$(py -3.13 -c "
import re, sys
t = open(sys.argv[1], encoding='utf8', errors='replace').read()
names = [m.group(1).strip() for m in re.finditer(r'^[^\x00]*?✖ (.+?) \(', t, re.M)]
names = [n for n in names if n != 'failing tests:']
print(names[0] if names else 'NONE')
" "$LOGS/chat-paint-control-mutant.log")
echo "PAINT_CONTROL mutant_exit=$MUT mutant_collected=$mut_tests mutant_pass=$mut_pass mutant_fail=$mut_fail restored_exit=$RES restored_collected=$res_tests restored_pass=$res_pass restored_fail=$res_fail red_test=\"$RED_NAME\" restore=byte-identical"
rm -f "$LOGS/ai-assistant-chat.ts.control-backup"
# Collected counts are what must match; pass counts cannot, because the whole point of the mutant is to move
# one test from pass to fail. An earlier draft of this check compared the pass totals and so refused a control
# that had in fact fired exactly as designed (8 collected / 7 pass / 1 red, then 8 / 8 / 0 restored).
if [ "$MUT" != "0" ] && [ "$RES" = "0" ] && [ "$mut_tests" = "$res_tests" ] && [ "$mut_tests" != "?" ] \
   && [ "$mut_fail" != "0" ] && [ "$mut_fail" != "?" ] && [ "$res_fail" = "0" ] && [ "$RED_NAME" = "$EXPECTED_RED" ]; then
  echo "PAINT_CONTROL_VERDICT=PASS red_test_matches=$EXPECTED_RED"
  exit 0
fi
echo "PAINT_CONTROL_VERDICT=REFUSED (mutant red on the named property, restored green, same collected count)"
exit 68

set -u
OUT="$LOCALAPPDATA/cubi-gates/sc37-plan/watch-2584.txt"
: > "$OUT"
i=0
while [ $i -lt 60 ]; do
  i=$((i+1))
  line=$(cd "C:/Users/SAAM FF/Documents/GitHub/cubi-line2-sc37" && gh pr checks 2584 --json name,bucket 2>/dev/null | py -3 -c "import sys,json
try:
 rs=json.load(sys.stdin)
except Exception:
 print('read-fail'); raise SystemExit(0)
import collections
c=collections.Counter(r['bucket'] for r in rs)
print('pending=%d pass=%d fail=%d other=%d | ' % (c['pending'],c['pass'],c['fail'],len(rs)-c['pending']-c['pass']-c['fail']) + ', '.join(sorted(r['name']+':'+r['bucket'] for r in rs if r['bucket']!='pass')))")
  printf '%s %s\n' "$(date -u +%H:%M:%SZ)" "$line" >> "$OUT"
  case "$line" in *pending=0*) echo "ALL SETTLED" >> "$OUT"; break;; esac
  sleep 45
done
echo "WATCH_END i=$i" >> "$OUT"

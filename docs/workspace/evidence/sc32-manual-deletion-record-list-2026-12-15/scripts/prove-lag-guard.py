"""Prove the runner's new lag rule: documentation above a gated head is allowed, code above it is refused before queueing.

Why this instrument exists: `launch-carried.ps1` used to refuse any nonzero `lacks-main`, which is correct for product
moves and paralyising on this repository, where main lands documentation several times an hour. The lane that refused
would have to be re-carried and re-queued for a commit no leg reads. So the runner now classifies the lag instead of
counting it, and a classifier has to be shown to judge both directions: a planted code path must stop the chain before
it queues, and a planted docs-only lag must let it through to the queue.

It imports the shipped runner (whose top level is side-effect free apart from module constants) with `sys.argv` pointed
at a scratch log, then replaces `lag_classify` and `wait_window` in the module's own namespace. Nothing is queued, no
memory is read for a window, and no process is started: the only real calls are read-only git queries in wt-2480.

Run: py -X utf8 prove-lag-guard-2480.py
"""
import pathlib
import sys

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SCRATCH = LANE / "scratch-lag-guard.log"
sys.argv = ["run-gates-2480-carried3.py", str(SCRATCH)]
sys.path.insert(0, str(LANE))
import importlib

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")   # the parked record is staged as evidence and must be LF

R = importlib.import_module("run-gates-2480-carried3")
fails = []
if SCRATCH.exists():
    SCRATCH.unlink()

# The census and the memory read are not what this proves, and a live lane would stop the mutant before it reached the
# rule under test. Both are stubbed, and the stub for the queue *records* whether the chain got there.
R.other_lane = lambda: []
queue_calls = []


def never_queue():
    queue_calls.append(1)
    return None


real_lag = R.lag_classify
real_wait = R.wait_window
prod, total = real_lag()
print("live reading of wt-2480: %d path(s) above the head, %d of them not under docs/" % (total, len(prod)))
if not isinstance(prod, list) or not isinstance(total, int):
    fails.append("lag_classify did not return (list, int): %r" % (type(prod), type(total)))
if any(p.startswith("docs/") for p in prod):
    fails.append("lag_classify reported a docs path as product: %s" % prod[:3])

CASES = [
    ("product lag refused before queueing", (["apps/web/src/x.ts", "src/y.py"], 5), 2, 0,
     "ABORT main moved with product paths"),
    ("docs-only lag accepted into the queue", ([], 3), 3, 1,
     "NOTE docs-only lag accepted"),
    ("no lag at all is silent about the tier", ([], 0), 3, 1, None),
]
for label, planted, want_rc, want_queue, want_line in CASES:
    if SCRATCH.exists():
        SCRATCH.unlink()
    # emit() rewrites the whole module-level buffer, so a case that forgets to clear it inherits the previous case's
    # lines and its "silent" check reads the neighbour's NOTE.
    del R.log_lines[:]
    queue_calls.clear()
    R.lag_classify = lambda p=planted: (list(p[0]), p[1])
    R.wait_window = never_queue
    rc = R.main()
    text = SCRATCH.read_text(encoding="utf-8") if SCRATCH.exists() else ""
    ok_rc = rc == want_rc
    ok_q = len(queue_calls) == want_queue
    ok_line = (want_line is None) or (want_line in text)
    silent = "docs-only lag accepted" not in text
    ok_silent = silent if planted == ([], 0) else True
    print("%-40s rc=%s(want %d) queue calls=%d/%d wanted line present: %s silence for no-lag: %s  %s"
          % (label, rc, want_rc, len(queue_calls), want_queue,
             "n/a" if want_line is None else ("yes" if ok_line else "NO"),
             "yes" if silent else "NO", "OK" if (ok_rc and ok_q and ok_line and ok_silent) else "FAIL"))
    if not (ok_rc and ok_q and ok_line and ok_silent):
        fails.append(label)
    if want_rc == 2 and "WAIT " in text:
        fails.append(label + ": the refused chain wrote a WAIT line, so it queued anyway")

R.lag_classify = real_lag
R.wait_window = real_wait

# The in-queue half: main can move *while* the chain waits, which is exactly the carried10 shape. Memory is stubbed to
# stay under the floor so only the staleness path can end the loop, and the classifier returns a product path on the
# third poll. A chain that notices that must leave without a WINDOW_OPEN and without leg markers.
del R.log_lines[:]
if SCRATCH.exists():
    SCRATCH.unlink()
polls = {"n": 0}
seq = iter([([], 2), ([], 2), (["src/app.py"], 3)])
R.free_gb = lambda: (1.0, 50)
R.lag_classify = lambda: next(seq)
R.POLL_S = 0
rc = R.main()
text = SCRATCH.read_text(encoding="utf-8") if SCRATCH.exists() else ""
checks = [("rc is 5 (stale, not ceiling)", rc == 5, str(rc)),
          ("STALE line names the product path", "STALE" in text and "src/app.py" in text, ""),
          ("chain declares itself incomplete", "VERDICT: CARRIED GATES INCOMPLETE" in text, ""),
          ("no window was opened", "WINDOW_OPEN" not in text, ""),
          ("no leg marker was invented", "legA_exit=" not in text, "")]
print("\nin-queue staleness (memory pinned below the floor, product path on poll 3):")
for label, cond, detail in checks:
    print("  %-40s %s  %s" % (label, "OK" if cond else "FAIL", detail))
    if not cond:
        fails.append("in-queue: " + label)

print("\nfailures: %d %s" % (len(fails), fails if fails else ""))
print("VERDICT: %s" % ("LAG RULE JUDGES BOTH DIRECTIONS" if not fails else "LAG RULE UNPROVEN"))
if SCRATCH.exists():
    SCRATCH.unlink()
sys.exit(0 if not fails else 1)

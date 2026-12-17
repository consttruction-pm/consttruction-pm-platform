"""Smoke the carried-2480 runner's post-window path without spending a window or launching a suite.

The lane lost its window to `sys.environ` on the line that builds the child environment — an attribute error that only
fires after the window opens, which is the worst possible moment to discover it. Stubs for the wait and for `leg` make
the rest of `main()` execute for real: the git precondition, the env dict, the leg call list, the rollups, the verdict.
"""
import importlib.util
import pathlib
import tempfile

spec = importlib.util.spec_from_file_location("rgc", pathlib.Path(__file__).with_name("run-gates-2480-carried3.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

mod.OUT = pathlib.Path(tempfile.gettempdir()) / "smoke-carried-out.txt"
mod.wait_window = lambda: 2.70
calls = []
STUB = {"F": "tests 69\nfail 0\n", "G": "tests 2289\nfail 0\n"}


def fake_leg(name, cmd, cwd, env=None, timeout=None):
    calls.append((name, [str(c) for c in cmd], str(cwd), dict(env or {}), timeout))
    return 0, STUB.get(name, "stub output\n")


mod.leg = fake_leg
rc = mod.main()
log = mod.OUT.read_text(encoding="utf-8")
names = [c[0] for c in calls]
print("rc %d | legs called %s" % (rc, names))
for n, cmd, cwd, env, to in calls:
    print("  %s cwd=%s timeout=%s env_keys=%s cmd=%s"
          % (n, pathlib.Path(cwd).name, to, ",".join(sorted(env)) or "-", " ".join(cmd)[:70]))
bad = []
if rc != 0:
    bad.append("main returned %d (2 = missing/dirty worktree, 1 = a red leg)" % rc)
if names != list("ABCDEFG"):
    bad.append("the seven legs were not called in order: %s" % names)
for n, cmd, cwd, env, to in calls:
    if n in "ABCD":
        if "PYTHONPATH" not in env or not env["PYTHONPATH"].endswith("src"):
            bad.append("leg %s has no src PYTHONPATH" % n)
        if "PATH" not in env or len(env["PATH"]) < 20:
            bad.append("leg %s got an empty PATH, which is how npm and git go missing silently" % n)
        if not env.get("SYSTEMROOT"):
            bad.append("leg %s has no SYSTEMROOT" % n)
if "WINDOW_OPEN" not in log:
    bad.append("no WINDOW_OPEN line reached")
if "VERDICT: CARRIED GATES PASS" not in log:
    bad.append("the stub run did not reach the passing verdict")
if "rollup F: tests 69 fail 0" not in log or "rollup G: tests 2289 fail 0" not in log:
    bad.append("the rollup regex did not read the stub tallies")
print("head/tree lines: %s" % [l for l in log.split("\n") if l.startswith(("start ", "head "))])
print("SMOKE %s" % ("PASS — the post-window path executes" if not bad else "FAIL: " + "; ".join(bad)))

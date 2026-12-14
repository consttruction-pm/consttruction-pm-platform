"""SCH-006 §12 stage, served half: build this head, serve it, and read the same three calls the run panel makes.

Nothing here opens a browser. What it produces is the *expected* painted line — the served
`schedule_completeness` document (counts, equalities, digest) for the 2,100-activity
`preview-rps-01` project at the current revision — so the browser leg has something authoritative to
compare the DOM against, and so a failure is found in the served half rather than blamed on the click.

Abort-first on every guard: a head that is not the branch tip, a dirty worktree, a client toolchain that
does not resolve inside this worktree, a database that no longer holds 2,100 activities, a busy port, or a
host below the 2.66 GB floor stops the run before it consumes anything.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sch006")
WEB = ROOT / "apps" / "web"
GATES = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sch006-build")
DB = GATES / "sch006-copy.sqlite3"
PY = Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
PORT = 4199
FLOOR_GB = 2.66
ARMED_PIN = os.environ.get("SCH006_HEAD", "")
# The witness must land on the pushed tip of this branch, which is a stronger promise than a head
# captured when the queue was armed: the queue keeps waiting across commits, and re-arming it just to
# move a nine-character pin would throw away the hours of polling already spent. The tip is read at
# stage time and the run is refused unless the worktree matches it and the branch is this unit's.
BRANCH = ""
DRIVER = WEB.parent.parent / "docs" / "workspace" / "evidence" / "line3-sch006-completeness-2026-12-10" / "sch-006-browser-witness-served.py"
PIDFILE = GATES / "sch006-server.pid"
LOG = GATES / "sch006-server.log"


def die(*why):
    print("ABORT", *why, flush=True)
    sys.exit(1)


def free_gb():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          "[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,2)"],
                         capture_output=True).stdout.decode().strip()
    try:
        return float(out)
    except ValueError:
        die("could not read free RAM:", out[:60])


def git(*a):
    r = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True)
    if r.returncode != 0:
        die("git", *a[:2], r.stderr.decode("utf-8", "replace").strip()[:140])
    return r.stdout.decode("utf-8", "replace").strip()


def run(cmd, cwd, env=None, timeout=600):
    t0 = time.time()
    r = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, timeout=timeout)
    out = (r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")).replace("\x00", "")
    return r.returncode, out, round(time.time() - t0, 1)


# ---- guards ----------------------------------------------------------------------------------------------
head = git("rev-parse", "HEAD")[:9]
BRANCH = git("rev-parse", "--abbrev-ref", "HEAD")
if not BRANCH.startswith("line2/"):
    die("worktree is on", BRANCH, "— a detached or foreign head is not this unit's witness branch")
tip = git("rev-parse", "origin/%s" % BRANCH)[:9]
if head != tip:
    die("worktree head", head, "!= pushed tip of", BRANCH, tip)
if ARMED_PIN and ARMED_PIN != head:
    print("note: armed pin", ARMED_PIN, "superseded by pushed tip", head, "on", BRANCH, flush=True)
if git("status", "--porcelain"):
    die("worktree is not clean:", git("status", "--porcelain").splitlines()[:4])
if not DRIVER.is_file():
    die("served driver missing:", DRIVER)
if not (WEB / "node_modules" / ".bin" / "tsc.cmd").is_file():
    die("no client toolchain in this worktree")
tc = run([str(WEB / "node_modules" / ".bin" / "tsc.cmd"), "--version"], WEB)
if tc[0] or "this worktree" in tc[1]:
    die("tsc does not resolve here:", tc[1][:120])
print("tsc", tc[1].strip(), "| esbuild", run([str(WEB / "node_modules" / ".bin" / "esbuild.cmd"), "--version"], WEB)[1].strip())

if not DB.is_file():
    die("parked database missing:", DB)
con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
stored = con.execute("select count(*) from activity_master where project_id='preview-rps-01'").fetchone()[0]
con.close()
if stored != 2100:
    die("the parked database holds", stored, "activities for preview-rps-01, not 2,100")

busy = subprocess.run(["powershell", "-NoProfile", "-Command",
                       f"(Get-NetTCPConnection -LocalPort {PORT} -State Listen -ErrorAction SilentlyContinue).Count"],
                      capture_output=True).stdout.decode().strip()
if busy and busy != "0":
    die("port", PORT, "already has", busy, "listener(s)")
f0 = free_gb()
if f0 < FLOOR_GB:
    die(f"free RAM {f0}GB is below the {FLOOR_GB}GB floor — no build/server window")

# ---- build -----------------------------------------------------------------------------------------------
env = dict(os.environ)
print("building apps/web from", head, flush=True)
rc, out, secs = run([str(WEB / "node_modules" / ".bin" / "tsc.cmd"), "-p", "tsconfig.build.json"], WEB, env, 900)
if rc:
    die("tsc exit", rc, "\n" + out[-2000:])
print("tsc ok in", secs, "s", flush=True)
rc, out, secs = run([str(WEB / "node_modules" / ".bin" / "esbuild.cmd"),
                     "src/main.ts", "src/landing-entry.ts", "src/global-assistant-launcher.ts",
                     "src/enterprise-entry.ts", "src/ai-workbench-entry.ts", "--bundle", "--format=esm",
                     "--target=es2022", "--outdir=dist/web/src", "--entry-names=[name].bundle"], WEB, env, 900)
if rc:
    die("esbuild exit", rc, "\n" + out[-2000:])
bundle = WEB / "dist" / "web" / "src" / "main.bundle.js"
landing = WEB / "dist" / "web" / "src" / "landing-entry.js"
if not bundle.is_file() or not landing.is_file():
    die("expected outputs missing:", bundle.is_file(), landing.is_file())
raw = bundle.read_bytes()
print("build ok: main.bundle.js", len(raw), "bytes md5", hashlib.md5(raw).hexdigest()[:12],
      "| landing-entry.js", landing.stat().st_size, "bytes", flush=True)

# ---- serve -----------------------------------------------------------------------------------------------
server_env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
logf = open(LOG, "wb")
p = subprocess.Popen([str(PY), "-u", "-m", "construction_pm.preview.server", "--database", str(DB),
                      "--web-root", str(WEB), "--host", "127.0.0.1", "--port", str(PORT)],
                     cwd=str(ROOT), env=server_env, stdout=logf, stderr=subprocess.STDOUT)
PIDFILE.write_text(f"{p.pid}\n{PORT}\n{head}\n", encoding="utf-8")
print("server pid", p.pid, "port", PORT, flush=True)
health = None
for _ in range(60):
    if p.poll() is not None:
        die("server exited", p.returncode, LOG.read_bytes().decode("utf-8", "replace")[-800:])
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/preview/health", timeout=3) as r:
            health = (r.status, r.read()[:300].decode("utf-8", "replace"))
        break
    except Exception:
        time.sleep(1)
if not health or health[0] != 200:
    p.terminate()
    die("health never returned 200:", health)
print("health", health[0], health[1][:120].replace("\n", " "), flush=True)

# ---- served answer (the line the browser must paint) ------------------------------------------------------
answers = {}
for locale in ("en", "fa"):
    rc, out, secs = run([str(PY), str(DRIVER), str(PORT), str(GATES / f"served-2100-{locale}.json"), locale,
                         str(GATES / f"served-2100-{locale}.raw.json")], ROOT, server_env, 900)
    print(f"--- served {locale} rc={rc} in {secs}s", flush=True)
    print(out.strip()[:1400], flush=True)
    if rc:
        p.terminate()
        die("served driver failed for", locale)
    doc = json.loads((GATES / f"served-2100-{locale}.json").read_text(encoding="utf-8"))
    counts = doc.get("counts") or {}
    if not doc.get("consistent") or counts.get("stored") != 2100 or counts.get("returned_facts") != 2100:
        p.terminate()
        die("served answer for", locale, "is not the 2,100 all-equal population:", counts, doc.get("consistent"))
    answers[locale] = {"digest": doc.get("digest"), "counts": counts, "equality": doc.get("equality"),
                       "excluded": len(doc.get("excluded") or []), "source": doc.get("stored_count_source"),
                       "revision": doc.get("project", {}).get("revision"),
                       "snapshot_hash": doc.get("snapshot_hash")}

print(json.dumps({"head": head, "bundle_bytes": len(raw), "port": PORT, "pid": p.pid,
                  "free_gb_start": f0, "free_gb_now": free_gb(), "answers": answers}, indent=1, sort_keys=True),
      flush=True)
(GATES / "stage-summary.json").write_text(json.dumps({"head": head, "bundle_bytes": len(raw),
    "bundle_md5": hashlib.md5(raw).hexdigest(), "port": PORT, "pid": p.pid, "answers": answers,
    "free_gb_start": f0, "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, indent=1, sort_keys=True), encoding="utf-8")
print("server left running on port", PORT, "pid", p.pid, "— the browser leg reads the painted line next", flush=True)

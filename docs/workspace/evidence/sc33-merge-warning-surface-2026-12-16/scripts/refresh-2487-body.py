"""SC-33 — refresh every head-bound number in #2487's body from its own instrument, then hand the prose paragraphs to patch-pr-body-21.py.

Two sentences besides the gate paragraphs age the same way: the leg-floor row quotes `scripts/count-leg-floors.py`, and the
Known-red paragraph quotes `scripts/ci-census-sc33.py`. Both were written when the tip was `b06f2087a`, and the floor counter
moved with main's client sources, so the row now contradicts the tool it names. This script runs both tools, parses their own
output, and refuses rather than restate:

* the census must be parked on the current tip (`CENSUS rc=0`), and any job with steps would mean CI actually ran this branch,
  which is the one claim the paragraph must not carry forward blindly;
* the floor row is rebuilt from the tool's `TOTAL B/F` lines and its G decomposition, and the printed sum must equal the parts;
* each replacement is anchored with count==1 and must match its own anchor afterwards, so the next run finds the text it wrote.

Run: py -X utf8 refresh-2487-body.py            # patch the two spots, then run patch-pr-body-21.py
     py -X utf8 refresh-2487-body.py --check     # measure only, exit 1 if the body disagrees with the tools
"""
import datetime
import hashlib
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
PARK = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
WT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
UNIT = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
LOGS = WT / UNIT / "logs"
SCRIPTS = WT / UNIT / "scripts"


def _body_path():
    """The body lives parked, never in the checkout: an evidence commit must not be able to rewrite a PR description file.

    The committed copy of this script is invoked from scripts/, so __file__'s folder is not where pr-body-live.md sits.
    """
    if "--body" in sys.argv:
        p = pathlib.Path(sys.argv[sys.argv.index("--body") + 1]).resolve()
    else:
        p = next((d / "pr-body-live.md") for d in (HERE, PARK) if (d / "pr-body-live.md").is_file())
    try:
        if p.relative_to(WT):
            raise SystemExit("ABORT: refusing to write the body inside the checkout (%s)" % p)
    except ValueError:
        pass
    if not p.is_file():
        raise SystemExit("ABORT: no pr-body-live.md to refresh at %s" % p)
    return p


BODY = _body_path()
BRANCH = "line2/sc33-merge-warning-surface-2026-12-16"
CHECK = "--check" in sys.argv


def sh(cmd, cwd):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(cwd), timeout=900)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def git(*a):
    rc, out = sh(["git", "-C", str(WT)] + list(a), WT)
    if rc:
        raise SystemExit("git %s failed: %s" % (" ".join(a), out.strip()[:200]))
    return out.strip()


def wrap(body, width=118):
    out, cur = [], ""
    for tok in body.split(" "):
        if len(cur) + len(tok) + 1 > width and cur:
            out.append(cur)
            cur = tok
        else:
            cur = (cur + " " + tok).strip()
    if cur:
        out.append(cur)
    return "\n".join(out)


def pl(n, word, plural=None):
    return "%d %s" % (n, word if n == 1 else (plural or word + "s"))


tip = git("rev-parse", "--short=9", "HEAD")
remote = git("rev-parse", "--short=9", "origin/%s" % BRANCH)
if tip != remote:
    raise SystemExit("ABORT: origin carries %s, not the tip %s — push before measuring" % (remote, tip))

# --- the tally floors, from the tool that counts them --------------------------------
rc, floors = sh([sys.executable, "-X", "utf-8", str(SCRIPTS / "count-leg-floors.py"), "."], WT)
if rc:
    raise SystemExit("ABORT: count-leg-floors.py exited %d\n%s" % (rc, floors[-400:]))
b = re.search(r"TOTAL B = (\d+) over (\d+) files", floors)
c = re.search(r"test_help_quote_pairing\.py = (\d+) tests", floors)
d = re.search(r"test_scenario_merge\.py = (\d+) tests", floors)
f = re.search(r"TOTAL F = (\d+)", floors)
g = re.search(r"TOTAL G floor = src (\d+) \+ preview-server (\d+) \+ harness-selectors (\d+) = (\d+)", floors)
if not all((b, c, d, f, g)):
    raise SystemExit("ABORT: the floor tool's output no longer has the shape this patch parses:\n%s" % floors[-500:])
if int(g.group(1)) + int(g.group(2)) + int(g.group(3)) != int(g.group(4)):
    raise SystemExit("ABORT: the floor tool's G decomposition does not add up: %s" % g.group(0))
floor_row = ("| `scripts/count-leg-floors.py` | the queued legs' tally floors, counted from declarations on `%s`: "
             "B %s over %s files, C %s, D %s, F %s, G %s+%s+%s = %s |"
             % (tip, b.group(1), b.group(2), c.group(1), d.group(1), f.group(1),
                g.group(1), g.group(2), g.group(3), g.group(4)))
print("floors: B %s/%s files, C %s, D %s, F %s, G %s (src %s + preview-server %s + selectors %s)"
      % (b.group(1), b.group(2), c.group(1), d.group(1), f.group(1), g.group(4), g.group(1), g.group(2), g.group(3)))

# --- the CI census, from the log parked on this tip ----------------------------------
# The four earlier records sit at the unit root and the newer instruments under logs/, so both are searched and the
# sentence names whichever path actually holds the file.
def find_census_logs():
    hits = []
    for pat in ("ci-head-*.txt", "logs/ci-head-*.txt"):
        hits += list((WT / UNIT).glob(pat))
    return sorted(hits, key=lambda p: p.name)


cands = []
for p in find_census_logs():
    head = p.stem.split("-", 2)[-1]
    if not p.is_file() or not re.fullmatch(r"[0-9a-f]{7,40}", head):
        continue
    text = p.read_text(encoding="utf-8", errors="replace")
    if "CENSUS rc=0" not in text:
        print("  skip %s: %s" % (p.name, "no CENSUS line" if "CENSUS rc=" not in text
                                 else "its CENSUS line is not a passing rc"))
        continue
    if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", head, "HEAD"]).returncode:
        print("  skip %s: it measures %s, which is not in this branch" % (p.name, head))
        continue
    cands.append((int(git("show", "-s", "--format=%ct", head)), p, text))
if not cands:
    raise SystemExit("ABORT: no `ci-head-<ancestor>.txt` with a passing CENSUS line — run scripts/ci-census-sc33.py on a "
                     "pushed head before refreshing the body")
cands.sort()
clog = cands[-1][1]
crel = clog.relative_to(WT / UNIT).as_posix()
ctext = cands[-1][2]
runs = re.search(r"== (\d+) check-runs on this head", ctext)
head_sha = re.search(r"SC-33 CI census on the pushed head ([0-9a-f]{7,40}),", ctext)
if not head_sha:
    raise SystemExit("ABORT: %s does not name the head it measured" % clog.name)
head_sha = head_sha.group(1)
if head_sha != clog.stem.split("-", 2)[-1]:
    raise SystemExit("ABORT: %s is filed for %s but its own header says %s"
                     % (clog.name, clog.stem.split("-", 2)[-1], head_sha))
final = re.search(r"CENSUS rc=(\d+) jobs_zero_steps=(\d+) jobs_with_steps=(\d+)", ctext)
verc = re.search(r"Vercel – cubi-web-preview: (\w+) — ([^\n]+)", ctext)
started = sorted(re.findall(r"started=(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)", ctext))
completed = sorted(re.findall(r"completed=(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)", ctext))
if not (runs and final and verc and started and completed):
    raise SystemExit("ABORT: %s does not carry the sections this patch parses" % clog.name)
if final.group(3) != "0":
    raise SystemExit("ABORT: %s reports %s jobs WITH steps, so CI did run this branch and the infrastructure sentence is "
                     "no longer the right one to write" % (clog.name, final.group(3)))


def hm(z):
    return z[11:19] + "Z"


others = sorted(p.stem.split("-", 2)[-1] for p in find_census_logs() if p != clog)
# The census is measured on a pushed head; an evidence commit can legitimately sit above it afterwards, in which case the
# sentence has to say so rather than imply the reading covers the tip.
if head_sha != tip:
    if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", head_sha, "HEAD"]).returncode:
        raise SystemExit("ABORT: %s is not an ancestor of HEAD, so its census does not describe this branch" % head_sha)
    above = git("diff", "--name-only", "%s..HEAD" % head_sha).split("\n")
    above = [x for x in above if x.strip()]
    if any(not x.startswith(UNIT + "/") for x in above):
        raise SystemExit("ABORT: %d path(s) above the census head are outside the unit, so CI may have run something new: %s"
                         % (len([x for x in above if not x.startswith(UNIT + "/")]),
                            [x for x in above if not x.startswith(UNIT + "/")][:3]))
    where = ("`%s` (%s above it, all of them under this unit's folder)" % (head_sha, pl(len(above), "path")))
else:
    where = "the pushed tip `%s`" % head_sha
ci_clause = ("Re-measured on %s by `scripts/ci-census-sc33.py`, which counts %s check-runs and reads each "
             "run's job list: %s jobs with `steps=0`, %s with any step, first started %s and last completed %s, alongside the "
             "same lone commit status — `Vercel – cubi-web-preview: %s`. The parked record is `%s`%s. The step count comes "
             "from the run's job list rather than from the job id in a check-run's `details_url`, because that id is a "
             "check-run id and the jobs API answers 404 for it."
             % (where, runs.group(1), final.group(2), final.group(3), hm(started[0]), hm(completed[-1]),
                verc.group(2).strip(), crel,
                "" if not others else " (the readings on %s are parked beside it)" % ", ".join("`%s`" % o for o in others)))
print("census: %s check-runs, %s jobs with steps=0, window %s-%s, %d earlier records, parked %s, measured on %s"
      % (runs.group(1), final.group(2), hm(started[0]), hm(completed[-1]), len(others), crel, where))

# --- splice both, then let 21 rewrite the prose paragraphs ---------------------------
txt = BODY.read_text(encoding="utf-8")
heads_before = len(re.findall(r"^#{1,3} ", txt, re.M))

m = re.search(r"^\| `scripts/count-leg-floors\.py` \|[^\n]*\|$", txt, re.M)
if not m or txt.count("| `scripts/count-leg-floors.py` |") != 1:
    raise SystemExit("ABORT: the floor row is not found exactly once")
if not floor_row.startswith("| `scripts/count-leg-floors.py` |") or not floor_row.endswith("|"):
    raise SystemExit("ABORT: the regenerated floor row no longer answers its own anchor")
txt = txt[:m.start()] + floor_row + txt[m.end():]

m = re.search(r"Re-measured on .*?answers 404 for it\.", txt, re.S)
if not m or len(re.findall(r"Re-measured on ", txt)) != 1:
    raise SystemExit("ABORT: the CI sentence is not found exactly once")
new_ci = wrap(ci_clause)
if not re.search(r"^Re-measured on .*answers 404 for it\.$", new_ci, re.S):
    raise SystemExit("ABORT: the regenerated CI sentence no longer answers its own anchor")
txt = txt[:m.start()] + new_ci + txt[m.end():]

if len(re.findall(r"^#{1,3} ", txt, re.M)) != heads_before:
    raise SystemExit("ABORT: a heading was lost")
for stale in ("G 2271", "Re-measured on `%s`" % "b06f2087a"):
    if stale in txt:
        raise SystemExit("ABORT: the aged text %r survived" % stale)

if CHECK:
    on_disk = BODY.read_text(encoding="utf-8")
    row_ok = (re.search(r"^\| `scripts/count-leg-floors\.py` \|[^\n]*\|$", on_disk, re.M) or "").group(0) == floor_row
    old_ci = re.search(r"Re-measured on .*?answers 404 for it\.", on_disk, re.S)
    ci_ok = bool(old_ci) and wrap(re.sub(r"\s+", " ", old_ci.group(0))) == new_ci
    print("check mode: floors row %s | CI sentence %s" % ("current" if row_ok else "AGED", "current" if ci_ok else "AGED"))
    sys.exit(0 if (row_ok and ci_ok) else 1)

b_before = len(txt.encode("utf-8"))
BODY.write_text(txt, encoding="utf-8", newline="\n")
back = BODY.read_text(encoding="utf-8")
if back != txt:
    d = next((k for k in range(min(len(back), len(txt))) if back[k] != txt[k]), min(len(back), len(txt)))
    raise SystemExit("ABORT: the file does not read back as written — first difference at %d: wrote %r, read %r "
                     "(lengths %d vs %d)" % (d, txt[d:d + 40], back[d:d + 40], len(txt), len(back)))
print("spliced %d -> %d B, now running patch-pr-body-21.py" % (b_before, len(BODY.read_bytes())))
tool21 = SCRIPTS / "patch-pr-body-21.py"
if not tool21.is_file():
    tool21 = HERE / "patch-pr-body-21.py"
rc21, out21 = sh([sys.executable, "-X", "utf-8", str(tool21), "--body", str(BODY)], HERE)
print("ran %s" % tool21)
print(out21[-1200:])
if rc21:
    raise SystemExit("ABORT: patch-pr-body-21.py exited %d — the prose paragraphs were not refreshed" % rc21)
fin = BODY.read_text(encoding="utf-8")
if re.search(r"\|\s*$", fin, re.M) and not re.search(re.escape(floor_row), fin):
    raise SystemExit("ABORT: the floor row vanished under the second patch")
print("VERDICT: BODY REFRESHED | %d B | CR %d | headings %d | sha256 %s | tip %s | run %s"
      % (len(fin.encode("utf-8")), fin.count("\r"), len(re.findall(r"^#{1,3} ", fin, re.M)),
         hashlib.sha256(fin.encode("utf-8")).hexdigest()[:16], tip,
         datetime.datetime.now(datetime.timezone.utc).strftime("%H:%MZ")))

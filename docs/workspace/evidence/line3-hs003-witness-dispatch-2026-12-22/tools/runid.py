r"""HS-003: audit every run id the acceptance matrix cites, against the API and the artifact name.

This is the instrument that wrote `runid.tsv` and `claims.tsv` in the directory above, committed so the verdicts in
`register.md` can be re-read rather than trusted. Nothing here re-scores a witness; it only checks that the pointer
points.

The matrix is the document line 3 owns, and a run id in it is a claim of the form "this witness run backs this
row". Two failure modes are worth measuring rather than trusting: a run id that does not resolve at all (or whose
artifacts GitHub has already dropped, so nobody can re-read the evidence), and a run id whose artifacts belong to
a different harness than the sentence around it cites. The pairing is read from the artifact name
(`<harness>.mjs-witness-ci-<run>`), which is the shape HS-002 established as authoritative.

Output (in this file's parent directory, i.e. the evidence directory): runid.tsv (per run id: existence, workflow,
head sha, conclusion, artifact harness names, the first matrix line that cites it) plus claims.tsv (per citing
line: the harness names the sentence mentions vs the harnesses the run actually produced, and a match verdict).

Needs `gh` auth. Paths come from the repository, not from a scratch directory: `RUNID_MATRIX` overrides the file
that is parsed (used to re-run the audit against an earlier revision) and `RUNID_OUT` overrides where the tables
are written.
"""
import json, os, pathlib, re, subprocess, collections

HERE = pathlib.Path(__file__).resolve().parent
REPO = pathlib.Path(os.environ.get("RUNID_REPO") or HERE.parents[4]).resolve()
MATRIX = pathlib.Path(os.environ.get("RUNID_MATRIX")
                      or REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md")
OUTDIR = pathlib.Path(os.environ.get("RUNID_OUT") or HERE.parent)
R = os.environ.get("RUNID_REMOTE") or "consttruction-pm/consttruction-pm-platform"
HARNESS_RE = re.compile(r"\b([a-z0-9][a-z0-9-]{3,}-v26|launcher-reference-project|activities-v26-scenarios)\b")
RUN_RE = re.compile(r"run (\d{8,})")

lines = MATRIX.read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")
cites = collections.defaultdict(list)   # run id -> [(line no, harness names in that line)]
for n, l in enumerate(lines, 1):
    for rid in RUN_RE.findall(l):
        cites[rid].append((n, sorted(set(HARNESS_RE.findall(l)))))
print("matrix:", MATRIX)
print("distinct run ids cited:", len(cites), "citing lines:", sum(len(v) for v in cites.values()))


def gh(*args):
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


runs, claims = [], []
for rid in sorted(cites):
    got = gh("repos/%s/actions/runs/%s" % (R, rid))
    if got.returncode:
        runs.append((rid, "MISSING", "", "", "", "", cites[rid][0][0]))
        for n, hs in cites[rid]:
            claims.append((rid, n, ",".join(hs), "", "RUN_NOT_FOUND"))
        continue
    d = json.loads(got.stdout)
    arts = gh("repos/%s/actions/runs/%s/artifacts" % (R, rid))
    names = []
    if arts.returncode == 0:
        names = [a["name"] for a in json.loads(arts.stdout).get("artifacts", [])]
    hs = sorted({x.split(".mjs-witness-ci-")[0] for x in names if "-witness-ci-" in x})
    runs.append((rid, "OK", d["head_branch"], d["head_sha"][:9], "%s/%s" % (d["status"], d["conclusion"]),
                 ",".join(hs) or ("no-artifact" if not names else ",".join(names)[:60]), cites[rid][0][0]))
    for n, mentioned in cites[rid]:
        if not hs:
            claims.append((rid, n, ",".join(mentioned), "", "NO_ARTIFACT_RETAINED"))
        elif not mentioned:
            claims.append((rid, n, "", ",".join(hs), "LINE_NAMES_NO_HARNESS"))
        elif set(mentioned) & set(hs):
            claims.append((rid, n, ",".join(mentioned), ",".join(hs), "MATCH"))
        else:
            claims.append((rid, n, ",".join(mentioned), ",".join(hs), "MISMATCH"))

OUTDIR.mkdir(parents=True, exist_ok=True)
with open(OUTDIR / "runid.tsv", "w", encoding="utf-8", newline="\n") as f:
    f.write("run\texists\tbranch\thead\tstatus\twitnessedHarnesses\tfirstMatrixLine\n")
    for r_ in runs:
        f.write("\t".join(str(x) for x in r_) + "\n")
with open(OUTDIR / "claims.tsv", "w", encoding="utf-8", newline="\n") as f:
    f.write("run\tmatrixLine\tmentionedInSentence\tartifactsSay\tverdict\n")
    for c in claims:
        f.write("\t".join(str(x) for x in c) + "\n")

for r_ in runs:
    print("%-12s %-8s %-10s %-6s %-18s %s" % (r_[0], r_[1], r_[3], r_[2][:6], r_[4], r_[5][:60]))
print("--- claims (non-MATCH) ---")
tally = collections.Counter(c[4] for c in claims)
for c in claims:
    if c[4] != "MATCH":
        print("%-12s L%-5s %-34s -> %-30s %s" % (c[0], c[1], c[2][:34], c[3][:30], c[4]))
print(dict(tally))

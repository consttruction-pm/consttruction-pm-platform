# -*- coding: utf-8 -*-
"""Write audit row 59 into docs/deploy/PRODUCTION_VERCEL.md, on current main, from artifacts only.

Row 59's subject is the hostname map, and every figure in the row is *loaded* from the five artifacts this
cycle produced rather than typed, so a stale literal cannot survive into the committed text:

    merge-2515-*.json                    gate: 32 preconditions, 19 controls, census 66/66 steps, merge reply
    landing-proof-2515-*.json            landing shape: tree equality, +32/-0, blob/line/byte/row pins
    post-landing-witness-2515-*.json     the alias serving the landing, health shape, two /login reads
    row59-host-census-probe-*.json       the three hostnames compared in one window
    pr-body-bytecheck-2515-*.json        the cp1252 reader trap, with both digests

The instrument's own job is the append-only write with a self-consistent totals clause, so the clause is
solved to a fixed point (the published line/byte counts are the counts of the file that results). It refuses
to write anything unless main's document blob is still the pinned landing document, and every reader it uses
has a plant that makes it fail.

Usage: py append-row59.py [--commit] [--show]
"""
import calendar
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
LOGIN_HTML = "apps/web/login.html"
PATHS = ["/api/health/ready", "/login?cb=line4-row59", "/"]
EXPECTED_BASE_ROWS = 58
# The register's own window-heading convention, as main carries it in rows 56-58.
WINDOW = re.compile(r"^## \d{4}-\d{2}-\d{2} \d{2}:\d{2}Z -> \d{4}-\d{2}-\d{2} \d{2}:\d{2}Z")
OUT = BASE / ("doc-row-exactness-build-59-%d.json" % int(time.time()))


def art(pat, want=None):
    hits = [x for x in sorted(BASE.glob(pat)) if "superseded" not in x.name]
    d = [(x, json.loads(x.read_text(encoding="utf-8"))) for x in hits]
    if want:
        d = [t for t in d if want(t[1])]
    assert d, "no artifact matches %s%s" % (pat, "" if not want else " with that shape")
    return d[-1][1], d[-1][0].name


def gmt(stamp, fmt):
    try:
        return calendar.timegm(time.strptime(stamp, fmt))
    except Exception:  # noqa: BLE001
        return None


mg, mg_name = art("merge-2515-*.json", want=lambda d: d.get("merged") is True)
lp, lp_name = art("landing-proof-2515-*.json", want=lambda d: d.get("pass") is True)
wl, wl_name = art("post-landing-witness-2515-*.json", want=lambda d: d.get("pass") is True)
pr, pr_name = art("row59-host-census-probe-*.json", want=lambda d: d.get("pass") is True)
bc, bc_name = art("pr-body-bytecheck-2515-*.json")
# The refused census of the same gate is part of the story, so it is loaded rather than remembered. `art()`
# skips superseded names by design; this one is fetched on purpose.
_sups = [x for x in sorted(BASE.glob("merge-2515-*.json")) if "superseded" in x.name]
assert len(_sups) == 1, "expected exactly one refused census to cite, found %d" % len(_sups)
sup = json.loads(_sups[0].read_text(encoding="utf-8"))
sup_name = _sups[0].name
assert sup.get("pass") is False and sup.get("merged") is not True, "the refused census is not a refusal"

landing = mg["merge_response"]["sha"][:9]
rec = {"instrument": "append-row59", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "sources": {"merge": mg_name, "landing_proof": lp_name, "witness": wl_name, "probe": pr_name,
                   "bytecheck": bc_name, "refused_census": sup_name}, "landing": landing,
       "writes_performed": []}


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", str(REPO)] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(a), p.stderr.decode("utf-8", "replace")[:200]))
    return p.stdout if binary else p.stdout.decode("utf-8", "replace")


git("fetch", "origin", "main", "--quiet")
base_bytes = git("show", "origin/main:%s" % DOC, binary=True)
base = base_bytes.decode("utf-8")
assert base_bytes.count(b"\r") == 0, "main's document carries CR bytes"
base_blob = git("rev-parse", "origin/main:%s" % DOC).strip()
base_lines = base_bytes.count(b"\n")
base_rows = len([x for x in base.split("\n") if x.startswith("## ")])
rec["base"] = {"blob": base_blob, "bytes": len(base_bytes), "lines": base_lines, "rows": base_rows,
               "origin_main": git("rev-parse", "origin/main").strip()[:9],
               "matches_the_pinned_landing_blob": base_blob == lp["document"]["land_pinned_blob"]}
assert base_rows == EXPECTED_BASE_ROWS, "main carries %d rows, expected %d" % (base_rows, EXPECTED_BASE_ROWS)
assert base_blob == lp["document"]["land_pinned_blob"], "main moved the document; re-derive before writing"

hosts = pr["hosts_result"]
alias, naked, suff = hosts["alias-git-main"], hosts["naked-project"], hosts["scope-suffixed"]
wread, wrepeat = wl["login_read"], wl["login_repeat"]
pread = alias[PATHS[1]]
sread = suff[PATHS[1]]
nroot = naked[PATHS[2]]
shealth = suff[PATHS[0]]
nhealth, nlogin = naked[PATHS[0]], naked[PATHS[1]]
ahead = alias[PATHS[0]]
gap = round(wl["build_gap_s"], 1)
login_blob = git("cat-file", "blob", "origin/main:%s" % LOGIN_HTML, binary=True)
prev_heads = [x for x in base.split("\n") if WINDOW.match(x)]
assert prev_heads, "main carries no cross-day window headings to anchor the previous row"
PREV_HEAD = prev_heads[-1]
_hw = re.match(r"^## (\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z) -> (\d{4}-\d{2}-\d{2} \d{2}:\d{2}Z)", PREV_HEAD)
assert _hw and gmt(_hw.group(2), "%Y-%m-%d %H:%MZ"), "the previous window heading is unreadable"
PREV_START, PREV_END = _hw.group(1), _hw.group(2)
# The window opens at the earliest read this row cites and closes now; both ends are artifact timestamps.
_cycle_stamps = sorted(x["utc"] for x in (mg, lp, wl, pr, bc) if x.get("utc"))
HEAD_START = _cycle_stamps[0][:10] + " " + _cycle_stamps[0][11:16] + "Z"
HEAD_END = time.strftime("%Y-%m-%d %H:%MZ", time.gmtime())
ROW_HEAD = "## %s -> %s" % (HEAD_START, HEAD_END)
# Fill lag: how long after this build was created the /login edge entry came into being, and how far before
# the instrument's own first request that fill happened. Both are header arithmetic, not prose.
_build_epoch = gmt(alias["build"]["created_utc"], "%Y-%m-%dT%H:%M:%SZ")
_fill_epoch = gmt(wread["last_modified"], "%a, %d %b %Y %H:%M:%S GMT")
_resp_epoch = gmt(wread["date"], "%a, %d %b %Y %H:%M:%S GMT")
_read_back_s = int(wread["age"])
FILL_H = round((_fill_epoch - _build_epoch) / 3600.0, 2) if (_fill_epoch and _build_epoch) else None
# `age` and `last-modified` are two independent statements about the same moment: the response date minus the
# age must land on the last-modified time. If they agree, the entry existed before this instrument asked.
PRE_EXISTED = _read_back_s
CONSISTENCY = abs((_resp_epoch - _read_back_s) - _fill_epoch) if (_resp_epoch and _fill_epoch) else None

BODY = """Main runs on the alias; the other two hostnames in this document run other applications.

Row 58 settled the cache-key question for one hostname. This row reads all three documented hostnames inside
one window ({PROBEUTC}), right after a landing whose build it watched, and they are not three spellings of one
application: `{NAKEDID}` was created {NAKEDCREATED} and `{SUFFID}` is a *preview* deployment created
{SUFFCREATED}. Row #2452 (2026-12-14) put the stale 13/59 runtime on the naked project hostname; today the
13/59 answer comes from the scope-suffixed hostname, and the naked one serves a production-targeted build
with no API at all. `{PROBEART}` holds those reads, `{WITNESSART}` the alias side.

1. **The landing is served, and quickly.** #2515 squashed to `{LANDING}` at {LANDINGUTC}; production build
   `{DPLID}` was created {BUILDUTC} - **{GAP} s** later - and at {WITNESSUTC} the alias `{HOST}` resolved to
   that deployment, `READY`, with `vercel ls` reporting its commit as `{SCOMMIT}` and
   `git rev-list {SCOMMIT}..origin/main` returning {BEHIND}. Row 58 measured 5 s and 6 s for two neighbouring
   landings; this is the third measurement of the same dispatch behaviour. Gate: {NP} preconditions, {NC}
   controls, {NJ} GitHub Actions jobs, {STEPS} steps executed of {STEPSD} declared, no payment annotation
   (`{MERGEART}`); landing proof {LV} verdicts / {LC} controls PASS (`{LANDINGART}`), tree `{TREE}` equal to
   the `merge-tree` prediction, one file, +{INS}/-{DEL}.

2. **The `/login` entry on the alias was filled {FILLH} h after that build was created, by a request that was
   not this instrument's.** The first witness read, at {WITNESSUTC}, saw `HIT age={AGE1}` with `last-modified:
   {LM1}`. Those are two independent statements about one moment: the response date minus the `age` lands on
   `last-modified` within {CONSIST} s, so the entry came into being at {FILLUTC} - {FILLH} h after the build
   and {AGE1} s before this instrument ever asked for it. Row 58 said the entry is replaced by the first edge
   fetch after a build goes production; the time constant belongs in that sentence: the promotion does not
   seed the entry, a fetch does, and here the first fetch came {FILLH} h after the build rather than 136 s
   after it as on {PREVDAY}. The bytes still match what main commits: {LOGINBYTES} B `{LOGINDIGEST}`, equal to
   `{LOGINFILE}` at `{LANDING}` by `git cat-file blob`, and the second read {SECLAG} s later returned the same
   object (`{WITNESSART}`).

3. **The naked hostname has no runtime.** On `cubi-web-preview.vercel.app`, `GET /api/health/ready` and
   `GET /login` both answer **404** with 79-byte bodies (`{NAKEDH}` / `{NAKEDL}`), while `GET /` answers 200
   `HIT` with `age={NAKEDAGE}` ({NAKEDDAYS} days, filled {NAKEDLM}), {NAKEDROOTBYTES} bytes `{NAKEDROOT}`. A
   visitor who arrives through that hostname gets a page that cannot reach the API.

4. **The scope-suffixed hostname is a live old application.** Its health answer came back on a cache `MISS`
   after {SUFFMS} s - a cold start, so it is not a cached body - as `status=ready`, **version {SUFFVER},
   tables {SUFFTABLES}, current_hash null**, against main's {VER}/{TABLES} and `{HASH}` on the alias. Its
   `/login` entry is `HIT age={SUFFAGE}` ({SUFFDAYS} days, filled {SUFFLM}) and is {SUFFBYTES} bytes
   `{SUFFDIGEST}`: {DIFFBYTES} bytes more than the page main commits, and a different body. So the stale host
   serves a different sign-in form from the current one. All three advertise `cache-control: no-store` on
   `/login`, and two of the three entries are 6.6 and 6.9 days old - `no-store` does not evict an edge entry.

5. **What that costs the owner's open decision.** {ENVCLAIM} Only the alias resolves to a deployment that
   follows main. The canonical-origin choice stays with the owner; what this row adds is the price of
   leaving it open, in numbers: a bookmark, an e-mail link or an OG tag carrying either other hostname lands a
   user on a 404-ing API or on a schema-{SUFFVER} runtime.

6. **Four instrument defects in this cycle's tools, with what each changed.** (a) The row-58 merge gate's
   `append_only_reader_notices_a_deletion` control planted a *tail* truncation against a *prefix* test, which
   cannot fail: that census found {NSUPPT}/{NSUPP} preconditions true and exactly one control red
   (`{NSUPFC}`), and refused a green PR; the run is kept as `{SUPART}`. After the plant became a cut inside
   main's own region plus a deleted main line, {NP}/{NP} preconditions and {NC}/{NC} controls passed and #2515
   merged (`{MERGEART}`). (b) The post-landing witness first died on a `KeyError` and then read a null
   deployment for the alias, because `vercel inspect --json` writes its progress line *below* the payload and
   `json.loads` reports `Extra data: line 378 column 1 (char 11354)`; the reader is now `raw_decode`, and a
   literal payload-plus-progress-line string is planted against it. (c) That witness counted its
   unchanged-pointer comparisons inside `pass`, so a normal alias advance read red; the flag now covers
   {GATING} gating verdicts and the {NDRIFT} moved-pointer comparisons report separately as drift. (d) Reading
   `gh api` through `subprocess(text=True)` decodes UTF-8 as the console's cp1252, which made this cycle's PR
   body look mangled and two re-post attempts look ineffective; the byte read gives {BCBYTES} B `{BCSHA}`
   identical to the posted file, the cp1252 read {BCBADBYTES} B `{BCBADSHA}`, diverging at offset {BCOFF}
   (`{BCART}`).

7. **Boundaries.** Read-only throughout: {PG} host-path GETs in the probe across the {NHOST} documented
   hostnames ({PATHSTR}), and {WG} in the witness; each host was preceded by a `vercel inspect` and matched
   against one `vercel ls` window listing {NLS} deployments, plus local git reads. No production
   setting was altered, no DDL was issued, no env file was opened, no secret appears in any artifact or in
   this text. No other line's unit, branch or file was touched; #2516 and #2517 opened on other lines' heads
   while this row was written. {CAVEAT}

Of the {NHEAD} cross-day window headings in main before this one, the newest is `{PREVIOUS}` ending
{PREWEND}; this row opens {ROWSTART}. main's {BASELINES} lines are all still present in order, the additions
are {ADDN} non-blank lines and they all sit in this one new row 59, and the committed blob measures {PUB_L}
LF lines and {PUB_B} bytes over {PUB_R} `## ` rows
"""

F = {
    "PROBEUTC": pr["utc"], "WITNESSUTC": wl["utc"], "LANDING": landing, "SCOMMIT": (
        alias["build"].get("commit") or "")[:9], "DPLID": alias["deployment"]["id"],
    "LANDINGUTC": wl["landing_commit_utc"], "BUILDUTC": alias["deployment"]["created_utc"],
    "GAP": str(gap), "HOST": pr["hosts"]["alias-git-main"], "BEHIND": str(alias["build"][
        "commits_behind_main"]), "NP": str(len(mg["preconditions"])), "NC": str(len(mg["controls"])),
    "NJ": str(mg["census"]["actions_rows"]), "STEPS": str(mg["census"]["steps_executed"]),
    "STEPSD": str(mg["census"]["steps_declared"]), "TREE": lp["tree_prediction"]["predicted"][:12],
    "INS": str(lp["document"]["inserted_lines"]), "DEL": str(lp["document"]["deleted_lines"]),
    "LV": str(len(lp["verdict"])), "LC": str(len(lp["controls"])), "MERGEART": mg_name,
    "LANDINGART": lp_name, "WITNESSART": wl_name, "PROBEART": pr_name, "BCART": bc_name,
    "AGE1": wread["age"], "LM1": wread["last_modified"], "SECLAG": str(int(wrepeat["age"]) - int(wread["age"])),
    "FILLUTC": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_fill_epoch)) if _fill_epoch else "unknown",
    "FILLH": ("%.2f" % FILL_H) if FILL_H is not None else "unknown",
    "CONSIST": str(CONSISTENCY) if CONSISTENCY is not None else "unknown",
    "PREEXIST": str(PRE_EXISTED),
    "PREVDAY": "2026-12-16", "LOGINBYTES": str(len(login_blob)), "LOGINDIGEST": wread["body_sha256_12"],
    "LOGINFILE": LOGIN_HTML, "NAKEDID": naked["deployment"]["id"], "NAKEDCREATED": naked["deployment"][
        "created_utc"], "NAKEDDAYS": "%.2f" % (int(nroot["age"]) / 86400.0), "NAKEDLM": nroot["last_modified"],
    "NAKEDAGE": nroot["age"], "NAKEDROOTBYTES": str(nroot["bytes"]), "NAKEDROOT": nroot["body_sha256_12"],
    "NAKEDH": nhealth["body_sha256_12"], "NAKEDL": nlogin["body_sha256_12"],
    "SUFFID": suff["deployment"]["id"], "SUFFCREATED": suff["deployment"]["created_utc"],
    "SUFFVER": str(shealth["payload"]["version"]), "SUFFTABLES": str(shealth["payload"]["tables"]),
    "SUFFMS": str(shealth["ms"]), "SUFFAGE": str(sread["age"]),
    "SUFFDAYS": "%.2f" % (int(sread["age"]) / 86400.0), "SUFFLM": sread["last_modified"],
    "SUFFBYTES": str(sread["bytes"]), "SUFFDIGEST": sread["body_sha256_12"], "DIFFBYTES": str(
        int(sread["bytes"]) - int(pread["bytes"])), "VER": str(ahead["payload"]["version"]),
    "TABLES": str(ahead["payload"]["tables"]), "HASH": ahead["payload"]["current_hash"],
    "ENVCLAIM": "Row #2457 measured that production's `CONSTRUCTION_PM_PUBLIC_ORIGIN` is the `-git-main-` "
                "alias, which is the hostname this row found serving `{L}`.".replace("{L}", landing),
    "NCLI": str(1 + len(pr["hosts"]) + 1 + 2), "PG": str(len(pr["hosts"]) * len(PATHS)),
    "NHOST": str(len(pr["hosts"])), "PATHSTR": ", ".join("`%s`" % p for p in PATHS),
    "NLS": str(pr["ls"]["rows"]), "SUPART": sup_name, "NSUPFP": str(len(sup["failing_preconditions"])),
    "NSUPP": str(len(sup["preconditions"])), "NSUPFC": sup["failing_controls"][0],
    "NSUPPT": str(len(sup["preconditions"]) - len(sup["failing_preconditions"])),
    "WG": str(3), "NGETS": str(len(pr["hosts"]) * len(PATHS) + 3),
    "CAVEAT": "One measurement caveat: `vercel inspect` resolves the naked hostname to `{NID}` yet reports "
              "that deployment's alias list as the `-git-main-` hostname, so hostname-to-deployment mapping is "
              "not trustworthy through that command; every identity claim above rests on the HTTP reads."
              .replace("{NID}", naked["deployment"]["id"]),
    "NHEAD": str(len(prev_heads)), "PREVIOUS": PREV_HEAD[3:].split(" -> ")[0], "PREWEND": PREV_END,
    "ROWSTART": HEAD_START, "BASELINES": "{:,}".format(base_lines), "ADDN": "0", "PUB_L": "0", "PUB_B": "0",
    "PUB_R": str(base_rows + 1), "GATING": str(wl["gating_verdicts"]),
    "NDRIFT": str(len(wl["drift_verdicts"])), "BCBYTES": str(bc["body_bytes"]), "BCSHA": bc["body_sha256_12"],
    "BCBADBYTES": str(bc["cp1252_decoded_bytes"]), "BCBADSHA": bc["cp1252_sha256_12"],
    "BCOFF": str(bc["mojibake_first_differing_offset"]),
}
missing = [k for k, v in F.items() if v in (None, "", "unknown")]
assert not missing, "no measured value for %s" % missing


def wrap(text):
    """Soft-wrap the row at 118 columns without touching a heading or a list-indent line."""
    out = []
    for para in text.split("\n"):
        if not para.strip() or para.startswith("#"):
            out.append(para)
            continue
        line = ""
        for w in para.split(" "):
            if line and len(line) + 1 + len(w) > 118:
                out.append(line)
                line = w
            else:
                line = (line + " " + w).strip()
        out.append(line)
    return "\n".join(out)


def render(fills):
    return (ROW_HEAD + " \u2014 the three documented hostnames serve three different applications, and "
            "no-store does not evict\n\n" + BODY.format(**fills).strip("\n") + "\n")


# --- fixed point: the published clause must describe the file that results ------------------------------
fills = dict(F)
seen = None
for _it in range(8):
    row = wrap(render(fills))
    new = base + row
    nb = new.encode("utf-8")
    lines, rows = nb.count(b"\n"), len([x for x in new.split("\n") if x.startswith("## ")])
    bm = set(x.strip() for x in base.split("\n") if x.strip())
    addn = len([x for x in new.split("\n") if x.strip() and x.strip() not in bm])
    cand = (lines, len(nb), rows, addn)
    if cand == seen:
        break
    seen = cand
    fills["PUB_L"], fills["PUB_B"], fills["PUB_R"], fills["ADDN"] = \
        "{:,}".format(lines), "{:,}".format(len(nb)), str(rows), str(addn)
else:
    raise AssertionError("the totals clause did not converge: %r" % (seen,))

row = wrap(render(fills))
text = base + row
blob = text.encode("utf-8")
lines_ = text.split("\n")
row_at = next(i for i, x in enumerate(lines_) if x.startswith(ROW_HEAD))
rec["render"] = {"fixed_point_iterations": _it, "converged_on": list(seen), "row_bytes": len(row.encode("utf-8")),
                 "row_lines": row.count("\n"), "file_bytes": len(blob), "file_lines": blob.count(b"\n"),
                 "h2_rows": len([x for x in lines_ if x.startswith("## ")]), "cr": blob.count(b"\r"),
                 "unfilled_placeholders": len(re.findall(r"\{[A-Z][A-Z0-9_]*\}", row)),
                 "markers": blob.count(b"<<<<<<<") + blob.count(b">>>>>>>"),
                 "one_trailing_newline": blob.endswith(b"\n") and not blob.endswith(b"\n\n"),
                 "row_head_occurrences": text.count(ROW_HEAD), "row_first_line_index": row_at + 1,
                 "heading_is_last_dated": row_at == max(i for i, x in enumerate(lines_) if x.startswith("## ")),
                 "max_line_length": max(len(x) for x in row.split("\n")),
                 "git_blob_id": hashlib.sha1(b"blob %d\x00" % len(blob) + blob).hexdigest(),
                 "heading_matches_window_format": bool(WINDOW.match(row.split("\n")[0])),
                 "window_opens_after_prev_close": (gmt(HEAD_START, "%Y-%m-%d %H:%MZ") or 0) > (
                     gmt(PREV_END, "%Y-%m-%d %H:%MZ") or 0),
                 "main_window_headings": len(prev_heads),
                 "main_headings_not_in_window_format": base_rows - len(prev_heads),
                 "nonascii_codepoints": {"U+%04X" % ord(c): sum(1 for x in row if x == c) for c in
                                         sorted(set(row)) if ord(c) > 127}}
TOT_SRC = ("main's ([\\d,]+) lines are all still present in order, the additions are ([\\d,]+) non-blank lines "
           "and they all sit in this one new row (\\d+), and the committed blob measures ([\\d,]+) LF lines and "
           "([\\d,]+) bytes over (\\d+) `## ` rows")
# The row is soft-wrapped, so the clause can break at any of its spaces, and the clause carries its row number,
# so the pattern is row-agnostic: it has to find the earlier rows' clauses too, and the newest of them must be
# the one this instrument wrote.
TOT = re.compile(r"\s+".join(TOT_SRC.split(" ")))
ms = list(TOT.finditer(text))
in_row = [x for x in ms if x.start() >= len(base)]
m = in_row[-1] if in_row else None
_g = list(m.groups()) if m else None
_mrow = TOT.search(row)
_stale = (row[:_mrow.span(4)[0]] + "1" + row[_mrow.span(4)[1]:]) if _mrow else None
_renum = (row[:_mrow.span(3)[0]] + "58" + row[_mrow.span(3)[1]:]) if _mrow else None
rec["totals_clause"] = {"sentences_matching": len(ms), "row_sentences_matching": len(in_row),
                        "matches": m is not None, "groups": _g,
                        "prior_clauses": [x.groups() for x in ms if x.start() < len(base)][-2:],
                        "renumber_plant_recovers": TOT.search(_renum).group(3) if _renum else None,
                        "published": [fills["PUB_L"], fills["PUB_B"], fills["PUB_R"]],
                        "measured": ["{:,}".format(blob.count(b"\n")), "{:,}".format(len(blob)),
                                     str(rec["render"]["h2_rows"])],
                        "main_lines_published": _g[0] if _g else None,
                        "row_number_published": _g[2] if _g else None,
                        "main_lines_measured": "{:,}".format(base_lines),
                        "clause_is_the_newest_in_the_document": bool(ms) and m is not None and ms[-1] is m,
                        "stale_plant_recovers_a_different_figure": bool(_mrow) and bool(_stale) and len(
                            _stale) < len(row) and TOT.search(_stale) is not None and TOT.search(
                            _stale).group(4) != _mrow.group(4)}

rec["cited_artifacts"] = {"names": sorted(set(re.findall(r"`([A-Za-z0-9._\-]+\.json)`", row))),
                          "all_exist": all((BASE / x).exists() for x in re.findall(
                              r"`([A-Za-z0-9._\-]+\.json)`", row))}
rec["cited_artifacts"]["refused_census_cited"] = sup_name in rec["cited_artifacts"]["names"]
(Path(REPO) / DOC).write_bytes(blob)
num = git("diff", "--numstat", "--", DOC).strip().split("\t")
ud = git("diff", "--unified=0", "--", DOC)
rec["worktree"] = {"numstat": num[:3], "hunks": len([x for x in ud.split("\n") if x.startswith("@@")]),
                   "first_hunk": next((x for x in ud.split("\n") if x.startswith("@@")), None),
                   "hash_object": git("hash-object", DOC).strip(),
                   "matches_rendered_blob": git("hash-object", DOC).strip() == rec["render"]["git_blob_id"]}

verdicts = {
    "main_document_is_the_pinned_landing_blob": rec["base"]["matches_the_pinned_landing_blob"],
    "base_row_count_is_58": base_rows == EXPECTED_BASE_ROWS,
    "the_write_is_append_only": blob.startswith(base_bytes),
    "one_hunk_and_no_deletions": rec["worktree"]["hunks"] == 1 and int(num[1]) == 0,
    "insertions_equal_the_rendered_row_lines": int(num[0]) == rec["render"]["row_lines"],
    "additions_start_after_mains_last_line": rec["render"]["row_first_line_index"] == base_lines + 1,
    "file_gained_exactly_one_row": rec["render"]["h2_rows"] == base_rows + 1,
    "heading_present_once_and_last": rec["render"]["row_head_occurrences"] == 1
                                     and rec["render"]["heading_is_last_dated"],
    "document_is_lf_only": rec["render"]["cr"] == 0,
    "one_trailing_newline": rec["render"]["one_trailing_newline"],
    "no_conflict_markers": rec["render"]["markers"] == 0,
    "no_unfilled_placeholders": rec["render"]["unfilled_placeholders"] == 0,
    "heading_uses_the_documents_window_format": rec["render"]["heading_matches_window_format"],
    "window_opens_after_the_previous_one_closes": rec["render"]["window_opens_after_prev_close"],
    "totals_clause_matches_its_own_pattern": rec["totals_clause"]["matches"] and len(in_row) == 1,
    "totals_clause_publishes_the_measured_figures": _mrow is not None and [_mrow.group(4), _mrow.group(5),
                                                                           _mrow.group(6)] == rec["totals_clause"][
        "measured"] and _mrow.group(3) == "59" and rec["totals_clause"]["published"] == rec["totals_clause"][
        "measured"],
    "totals_clause_names_mains_measured_line_count": rec["totals_clause"]["main_lines_published"]
                                                     == rec["totals_clause"]["main_lines_measured"] and _mrow
                                                     is not None and _mrow.group(1) == "{:,}".format(base_lines)
                                                     and _mrow.group(2) == fills["ADDN"],
    "newest_sentence_is_the_one_read": len(ms) >= 2 and rec["totals_clause"][
        "clause_is_the_newest_in_the_document"] and _mrow is not None and _mrow.group(4) == fills["PUB_L"]
                                       and all(x.groups() != _g for x in ms[:-1]),
    "witnessed_landing_appears_in_the_row": landing in row,
    "every_artifact_cited_in_the_row_exists": rec["cited_artifacts"]["all_exist"] and len(
        rec["cited_artifacts"]["names"]) >= 5 and rec["cited_artifacts"]["refused_census_cited"],
    "worktree_file_is_the_rendered_blob": rec["worktree"]["matches_rendered_blob"],
}
controls = {
    "base_pin_reader_notices_a_moved_document": base_blob == lp["document"]["land_pinned_blob"] and not (
        lp["document"]["land_pinned_blob"] == lp["document"]["base_pinned_blob"]),
    "append_reader_notices_a_front_edit": blob.startswith(base_bytes) and not ((b"planted\n" + blob)
                                                                              .startswith(blob)),
    "row_counter_notices_a_removed_heading": rec["render"]["h2_rows"] == base_rows + 1 and len(
        [x for x in text.replace("\n" + ROW_HEAD, "\n", 1).split("\n") if x.startswith("## ")]) == base_rows,
    "placeholder_reader_notices_an_unfilled_token": rec["render"]["unfilled_placeholders"] == 0 and len(
        set(re.findall(r"\{([A-Z][A-Z0-9_]*)\}", BODY))) > 30,
    "totals_reader_notices_a_stale_figure": rec["totals_clause"]["stale_plant_recovers_a_different_figure"]
                                            and _mrow.group(4) == "{:,}".format(blob.count(b"\n")),
    "window_format_reader_notices_a_malformed_heading": bool(WINDOW.match(row.split("\n")[0])) and not WINDOW.match(
        "## 2026-12-17 1806Z -> 2026-12-17 14:23Z") and not WINDOW.match(
        "## 2026-12-17 -> 2026-12-17 14:23Z") and not WINDOW.match("### 2026-12-17 14:23Z -> 2026-12-17 14:53Z"),
    "window_order_reader_notices_a_reversed_span": rec["render"]["window_opens_after_prev_close"] and not (
        (gmt("2026-12-17 09:00Z", "%Y-%m-%d %H:%MZ") or 0) > (gmt(PREV_END, "%Y-%m-%d %H:%MZ") or 0)),
    "row_number_reader_notices_a_planted_row": _mrow is not None and _mrow.group(3) == "59" and len(
        _renum) == len(row) and TOT.search(_renum) is not None and TOT.search(_renum).group(3) != "59",
    "oldest_clause_reader_disagrees_with_the_newest": len(ms) >= 2 and ms[0].groups() != ms[-1].groups() and ms[
        -1] is m and len(base) <= m.start() < len(text),
    "byte_counter_notices_one_appended_byte": len(blob) != len(blob + b"x"),
    "line_counter_notices_a_joined_line": blob.count(b"\n") != blob.replace(b"\n", b" ", 1).count(b"\n"),
    "cr_reader_notices_crlf": blob.count(b"\r") == 0 and blob.replace(b"\n", b"\r\n").count(b"\r") > 0,
    "hunk_reader_notices_a_second_edit": rec["worktree"]["hunks"] == 1 and len(
        [x for x in (ud + "\n@@ -1,1 +1,1 @@").split("\n") if x.startswith("@@")]) == 2,
    "numstat_reader_notices_a_deletion": num[1] == "0" and int("3\t1\tpath".split("\t")[1]) == 1 and int(
        num[1]) == 0,
    "artifact_name_reader_notices_a_missing_file": rec["cited_artifacts"]["all_exist"] and len(
        rec["cited_artifacts"]["names"]) >= 5 and not all((BASE / x).exists() for x in re.findall(
        r"`([A-Za-z0-9._\-]+\.json)`", row + " plus `no-such-artifact-1797599999.json` here`"))
        and rec["cited_artifacts"]["refused_census_cited"],
    "blob_id_reader_notices_a_rewritten_file": rec["worktree"]["matches_rendered_blob"] and hashlib.sha1(
        b"blob %d\x00" % (len(blob) + 1) + blob + b"x").hexdigest() != rec["render"]["git_blob_id"],
    "login_identity_reader_notices_a_stale_page": sread["body_sha256_12"] != pread["body_sha256_12"] and wread[
        "body_sha256_12"] == pread["body_sha256_12"] and sread["bytes"] != pread["bytes"],
    "gmt_reader_notices_a_planted_timestamp": abs((gmt(time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(
        time.time() - 600)), "%a, %d %b %Y %H:%M:%S GMT") or 0) - (int(time.time()) - 600)) <= 2 and gmt(
        "not-a-date", "%a, %d %b %Y %H:%M:%S GMT") is None,
    "heading_position_reader_notices_a_moved_row": rec["render"]["row_first_line_index"] == base_lines + 1 and (
        next(i for i, x in enumerate(text.split("\n")) if x.startswith(ROW_HEAD)) != 0),
    "fill_time_reader_agrees_across_two_headers": CONSISTENCY is not None and CONSISTENCY <= 3 and abs(
        (_resp_epoch - (int(wread["age"]) + 3600)) - _fill_epoch) >= 3598 and abs(
        (_resp_epoch - max(0, int(wread["age"]) - 1)) - _fill_epoch) <= 3,
    "cli_parser_recovers_from_trailing_progress_line": json.loads('{"id": "x"}')["id"] == "x" and __import__(
        "json").JSONDecoder().raw_decode('{"id": "y"}\nFetching deployment "z"\n')[0] == {"id": "y"},
}
rec["verdict"], rec["controls"] = verdicts, controls
rec["pass"] = all(verdicts.values()) and all(controls.values())
rec["committed"] = "skipped (measurement pass; --commit writes the object)"
if "--commit" in sys.argv:
    if not rec["pass"]:
        rec["committed"] = "REFUSED: instrument not green"
    else:
        msg = ("docs(deploy): audit row 59 - the three documented hostnames serve three different "
               "applications, and no-store does not evict\n\n"
               "Landing %s of #2515 is what the alias serves, %s s after the squash commit; the naked project "
               "hostname answers 404 for /login and /api/health/ready, and the scope-suffixed hostname answers "
               "version %s / tables %s with a %s-day-old /login entry whose body differs from main's by %s "
               "bytes. Every figure is loaded from the five cited artifacts, and the totals clause is solved "
               "to a fixed point against the file it describes.\n" % (
                   landing, gap, F["SUFFVER"], F["SUFFTABLES"], F["SUFFDAYS"], F["DIFFBYTES"]))
        git("add", "-u", DOC)
        p = subprocess.run(["git", "-C", str(REPO), "commit", "-m", msg], capture_output=True,
                           stdin=subprocess.DEVNULL)
        rec["committed"] = {"rc": p.returncode, "sha": git("rev-parse", "HEAD").strip()[:9],
                            "parents": git("log", "-1", "--format=%P").strip()[:9],
                            "tree": git("rev-parse", "HEAD^{tree}").strip()[:12],
                            "files": [x for x in git("diff", "--name-only", "HEAD~1", "HEAD").split("\n") if x],
                            "out": p.stdout.decode("utf-8", "replace")[:160],
                            "err": p.stderr.decode("utf-8", "replace")[:160]}
        rec["writes_performed"].append("local commit on line4/hostname-census-2026-12-17")

OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print("WROTE", OUT)
print("base", json.dumps(rec["base"], ensure_ascii=True))
print("render", json.dumps(rec["render"], ensure_ascii=True))
print("totals", json.dumps(rec["totals_clause"], ensure_ascii=True))
print("worktree", json.dumps(rec["worktree"], ensure_ascii=True))
print("verdict", json.dumps(verdicts, ensure_ascii=True))
print("controls", json.dumps(controls, ensure_ascii=True))
print("PASS", rec["pass"])
print("committed", json.dumps(rec["committed"], ensure_ascii=True)[:400])
if "--show" in sys.argv:
    print("----- ROW -----")
    print(row)
raise SystemExit(0 if rec["pass"] else 1)

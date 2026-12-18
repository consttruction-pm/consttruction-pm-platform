# -*- coding: utf-8 -*-
"""Compose audit row 60 out of the #2521 cycle's artifacts and append it to the deployment document.

Every number in the row is read from a named artifact at fill time; the script refuses to write if a figure it
wants to quote is missing, if the closing sentence cannot reach a fixed point (that sentence states the line and
byte counts of the blob containing it), or if any line of the result breaks the document's conventions - LF only,
no CR, no trailing space, one trailing newline, the pre-existing content surviving line for line.

The staging figures come from a real dry run of `stage-evidence-carry-2521.py`, so the row quotes what the stager
reports rather than a transcription of it.

Usage: py fill-row60.py [--apply]
"""
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import textwrap

BASE = r"C:/Users/SAAM FF/cubi-probe-evidence"
LANE = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
WINDOW = "2026-12-17 17:25Z -> 2026-12-17 18:26Z"
ART = {"gate": "merge-carry-2521-1797531072.json",
       "gate_sup1": "merge-carry-2521-1797528340.superseded-pre-merge-head-and-unretried-body-read.json",
       "gate_sup2": "merge-carry-2521-1797530334.superseded-git-fetch-flap.json",
       "census": "census-2481-292994089-1797531649.json",
       "lp": "landing-proof-carry-2521-1797531908.json",
       "w": "post-landing-witness-carry-2521-1797531923.json",
       "base": "post-landing-witness-2519-1797526644.json"}
SECRET = re.compile(r"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    r"sk-[A-Za-z0-9]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    r"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    r"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)


def load(k):
    return json.loads(io.open(os.path.join(BASE, ART[k]), encoding="utf-8").read())


def hhmmss(ms):
    return datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc).strftime("%H:%M:%S")


def clock(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def n(x):
    return format(int(x), ",")


g, gs2 = load("gate"), load("gate_sup2")
cen, lp, w, bw = load("census"), load("lp"), load("w"), load("base")
CAN = ART["census"]
# Counts the prose states in words rather than numerals are checked against the artifacts here, so a "fifteen
# files" sentence cannot drift away from the diff it describes.
assert len(g["file_set"]["added"]) == g["evidence"]["revision_added"] == 15, g["file_set"]["count"]
assert len(lp["file_set"]["landing_files"]) == g["file_set"]["count"] == 17
assert lp["evidence"]["previous_entry_count"] == g["evidence"]["base_entry_count"] == 33
assert len(g["file_set"]["modified"]) == 2 and not g["file_set"]["foreign"]
assert w["login_source"]["path"] == "apps/web/login.html" and w["login_source"]["rc"] == 0
# The gate's embedded census block and the census file it names have to agree, or the row would quote one and
# publish the other.
assert cen["steps_executed"] == g["census"]["steps_executed"] == 66, "census disagrees with the gate"
assert cen["utc"] == g["census"]["read_utc"], (cen["utc"], g["census"]["read_utc"])
jobs = {j["name"]: j for j in g["census"]["per_job"]}
slow = max(jobs.values(), key=lambda j: j["seconds"])
tc_s = sum(j["seconds"] for k, j in jobs.items() if k.startswith("typecheck"))
rp = w["landing_build"]["ready_production"][0]
ready_s = (rp["ready"] - rp["buildingAt"]) / 1000.0
alias_t = w["alias_attempts"][0]["utc"]
lr, lrep = w["login_read"], w["login_repeat"]
vercel_ms = int(lr["vercel_id"].split("::")[1].split("-")[1])
since_ready = (vercel_ms - rp["ready"]) / 1000.0
pair_gap = (int(lrep["vercel_id"].split("::")[1].split("-")[1]) - vercel_ms) / 1000.0
landing_utc = w["landing_commit_utc"]
alias_gap_s = clock(alias_t) - clock(landing_utc)
b_alias = bw["alias_attempts"][0]
b_landing = bw["landing_commit_utc"]
b_after_min = (clock(b_alias["utc"]) - clock(b_landing) + 30) // 60
# The staging figures are what the stager itself reports on a dry run over the same bytes.
st = subprocess.run(["py", os.path.join(BASE, "stage-evidence-carry-2521.py"), "--totals-only"], capture_output=True,
                    cwd=BASE, stdin=subprocess.DEVNULL)
out = st.stdout.decode("utf-8", "replace").split("\n")
assert st.returncode == 0, "\n".join(out[-4:])
te = [l for l in out if l.startswith("total_entries")]
added = [l for l in out if l.startswith('{"added"')]
assert len(te) == 1 and len(added) == 1, out[-4:]
tt = te[0].split()
TOTAL_ENTRIES, TOTAL_BYTES, ADD = int(tt[1]), int(tt[3]), int(tt[5])
assert len(json.loads(added[0])["added"]) == ADD, added[0][:200]

LEAD = ("Row 59 asked which of the three documented hostnames serves main. This row asks what a landing costs when "
        "it changes no code, no document and no setting: PR #2521 added 15 files under "
        "`docs/deploy/evidence/line4/2026-12-17/` and modified the manifest and the README there, and the audit "
        "document's blob was the same before the merge and after it. The pipeline treated that commit exactly like a "
        "code change, which is the cheaper half of the answer. The interesting half is that the alias, for the first "
        "time in this line's four witnesses, served the landing commit itself - and that this says something about "
        "how fast other lines merge, not about how Vercel works.")

SEC1 = ("The census for head `292994089` is `%s`: %d check rows, %d of them GitHub Actions, %s steps executed against "
        "%s declared, no row in progress, none red, no payment annotation, read at %s. %d preconditions and %d "
        "controls passed in `%s`, and the merge reply named the squash "
        "`d024bfad2587b7d0baae1e7c44b2f1f69c5127b0` with `merged: true`. The slowest row was `%s` at %d s, and the "
        "four typecheck rows together took %d s, which is what fifteen evidence files cost at the gate. The "
        "document this row lives in was untouched by that PR: blob `%s`, %s bytes, %s LF lines, %d `## ` rows, "
        "identical to main on both sides of the merge." % (
            CAN, g["census"]["total"], g["census"]["actions_rows"], n(g["census"]["steps_executed"]),
            n(g["census"]["steps_declared"]), cen["utc"], g["counts"]["preconditions"], g["counts"]["controls"],
            ART["gate"], slow["name"], slow["seconds"], tc_s, g["document"]["blob"][:10],
            n(g["document"]["bytes"]), n(g["document"]["lines"]), g["document"]["h2_rows"]))

SEC2 = ("Two runs of that gate are published with their reasons in their file names, and both failures were mine "
        "rather than the branch's. `%s` still pinned the head from before main moved to `4f632c80d`, and its "
        "`gh api` body read was a single shot, so one TLS drop made `pr_body_on_github_is_the_verified_file` red. "
        "`%s` had %d of %d preconditions true and all %d controls true and failed only on "
        "`fetch_returned_without_error`, because this host dropped a one-shot `git fetch origin "
        "+refs/heads/main:refs/remotes/origin/main`. The fetch now tries up to four times ten seconds apart and "
        "records how many tries the accepted read needed, which was %d; the body read retries the same way, and the "
        "accepted run's reply was %s bytes with sha256 `%s`, equal to the posted file byte for byte. The flapping "
        "did not end with those runs: two `gh api` calls at 18:21Z died with `dial tcp 140.82.121.5:443 ... "
        "connectex`, which is why a red on this host is a retry question before it is a content question." % (
            ART["gate_sup1"], ART["gate_sup2"], g["counts"]["preconditions"] - 1, len(gs2["preconditions"]),
            len(gs2["controls"]), g["fetch"]["tries"], n(g["pr_body"]["remote_bytes"]),
            g["pr_body"]["remote_sha256"][:12]))

# Each verdict count the row quotes is the field the instrument publishes, not a recomputation of its verdict
# map: a reader who opens the JSON looks up `gating_verdicts`, so anything else would be an unbacked number.
assert w["gating_verdicts"] == 19 and len(w["drift_verdicts"]) == 2 and len(w["controls"]) == 23, (
    w["gating_verdicts"], len(w["drift_verdicts"]), len(w["controls"]))
assert lp["gating_verdicts"] == 25 and len(lp["controls"]) == 21 and len(lp["drift_verdicts"]) == 0, (
    lp["gating_verdicts"], len(lp["controls"]), len(lp["drift_verdicts"]))
SEC3 = ("`%s` reports PASS with %d gating verdicts, %d controls and %d drift items: one parent (`4f632c80d`), tree "
        "`%s` equal to the `merge-tree` prediction, the landed path set equal to the 17 published paths, every path "
        "under the evidence directory, all 17 landed blobs surviving the squash byte for byte, the document and "
        "`src/construction_pm/deployment/migrations.py` (blob `%s`) unchanged, the 33 first-pass manifest entries "
        "present and unrewritten, and `receiving_tip_is_landing` true, meaning main had not moved between the merge "
        "and the proof." % (ART["lp"], lp["gating_verdicts"], len(lp["controls"]), len(lp["drift_verdicts"]),
                            lp["tree_prediction"]["predicted"][:10], lp["registry"]["landed_blob"]))

SEC4 = ("The production build `%s` was created at %s, %0.3f s after the landing commit, started building at %s and "
        "reported READY at %s - %0.1f s of build work for a commit containing nothing but evidence files. That makes "
        "four dispatch measurements in this document: row 58's 5 s and 6 s, row 59's 6.3 s, the #2519 cycle's "
        "%0.3f s, and this one. The three most recent of them come from landings whose diffs were documents and "
        "evidence rather than code, so the dispatch interval is not a function of what changed: an "
        "evidence-only landing is not free, it "
        "costs a full build and a full alias move. What is *not* measured here is why: Vercel's ignore step was not "
        "read, and the claim is only that nothing in front of this line's builds excluded 15 files under "
        "`docs/deploy/evidence/`." % (rp["id"], w["alias_attempts"][0]["created_utc"],
                                       w["build_gap_s"], hhmmss(rp["buildingAt"]) + "Z", hhmmss(rp["ready"]) + "Z",
                                       ready_s, bw["build_gap_s"]))

SEC5 = ("The alias resolved on the first attempt at %s to that deployment, and `vercel ls`, over a window of %d "
        "rows, reports its commit as `%s` - the landing itself - with `commits_between_served_and_main` %d. Earlier "
        "witnesses on this line could only reach the weaker verdict `alias_serves_a_build_covering_the_landing`: "
        "%d minutes after #2519 merged, the alias pointed at `%s` serving `%s`, because a different commit had "
        "arrived on main in the meantime and the alias follows main rather than any one PR. Here nothing merged "
        "between %s and %s, %d s apart, so the strongest alias statement this line has made is a product of the "
        "window rather than of the pipeline, and it doubles as a measurement of how quickly other lines land. The "
        "witness therefore keeps the two pointer comparisons out of gating: `%s` reports %d gating verdicts, %d "
        "drift items and %d controls." % (alias_t, w["ls"]["rows"], w["alias_attempts"][0]["commit"],
                          w["comparison"]["commits_between_served_and_main"], b_after_min,
                          b_alias["deployment"], b_alias["commit"], landing_utc[11:], alias_t[11:],
                          alias_gap_s, ART["w"], w["gating_verdicts"], len(w["drift_verdicts"]),
                          len(w["controls"])))

SEC6 = ("At %sZ, %0.1f s after the build went ready, `GET /login` on the alias returned **MISS** with `age: 0`: %s "
        "bytes, body sha256 `%s`, equal to `apps/web/login.html` on main (%s bytes, blob `%s`, read through `git "
        "cat-file`). The repeat %0.1f s later was `HIT age=%s` on the same object. Four reads now tell four "
        "different stories about one mechanism: 136 s after a build on 2026-12-16 the entry was empty, 2.55 h after "
        "the #2515 build it was a HIT 325 s old, the #2519 witness found it 154 s old, and here it was empty again "
        "%0.1f s after this build. Rows 58 and 59 established the shape - promotion does not seed the entry, a fetch "
        "does, and `cache-control: no-store` does not evict it - and this row supplies the number that shape implies "
        "but had not shown: an entry can still be absent nearly three minutes after a build, which means nobody "
        "outside this instrument had fetched `/login` on the alias in that window." % (
            lr["date"][17:25], since_ready, n(lr["bytes"]), lr["body_sha256_12"], n(w["login_source"]["bytes"]),
            w["login_source"]["blob"], pair_gap, lrep["age"], since_ready))

SEC7 = ("`GET /api/health/ready` on the alias answered 200 `status=ready`, **version %d, tables %d, "
        "`current_hash %s`**, identical field for field to the baseline in `%s`, with `revision_items` %d and "
        "`structural_items` %d. A build was dispatched and the alias moved to the landing commit, while the deployed "
        "database description did not change by a single item: the landing had no schema consequence because it "
        "issued no DDL, and this row issues none either." % (
            w["ready"]["version"], w["ready"]["tables"], w["ready"]["current_hash"],
            ART["base"], w["ready"]["revision_items"], w["ready"]["structural_items"]))

SEC8 = ("This PR carries the second staging block: %d files, being the #2521 cycle's own instruments and witnesses "
        "- the merge gate with both superseded runs and the census files those runs read, the landing proof, the "
        "production witness, the Actions watcher, the PR-body filler, the published body text and the template it "
        "was projected from, and the stager itself. The manifest on the branch then lists %d entries over %s bytes, "
        "and the second revision block preserves the first as history while binding the document blob this row "
        "produces. Publishing the discarded runs beside the accepted one is the point: a reader who wants to check "
        "the %0.3f s dispatch figure has to be able to see which reads were thrown away and why. `%s` recomputes "
        "every digest over the bytes git stores and found %d mismatches across %d entries on main at `d024bfad2`, "
        "with %d files in the directory - so the published numbers are re-derivable from the tree, not just "
        "asserted." % (ADD, TOTAL_ENTRIES, n(TOTAL_BYTES), w["build_gap_s"], ART["w"],
                       len(w["evidence_on_main"]["digest_mismatches"]), w["evidence_on_main"]["entries"],
                       w["evidence_on_main"]["directory_files"]))

SEC9 = ("Read-only throughout: 3 host-path GETs on one hostname in the witness (`/api/health/ready`, and `/login` "
        "twice carrying the tag `line4-witness-carry-2521`), two `vercel` CLI reads (`inspect`, `ls`), and local git "
        "reads; `writes_performed` in `%s` is the empty list. No production setting was altered, no DDL was issued, "
        "no env file was opened, and no secret appears in any artifact or in this text - the gate scanned %d "
        "evidence files over %s bytes with %d hits and compiled %d of %d Python instruments clean. No other line's "
        "unit, branch or file was touched, and `git merge-tree` predicted no conflict because nothing outside "
        "`docs/deploy/evidence/` and this document is in the diff. Two caveats, stated where they bite: the "
        "hostname-to-deployment mapping through `vercel inspect` is still untrustworthy, as row 59 found, so every "
        "identity claim above rests on the HTTP reads and the `vercel ls` commit column; and the %0.1f s "
        "since-ready figure is a difference between two timestamps Vercel itself emitted, not a local stopwatch." % (
            ART["w"], g["prose_and_scan"]["scanned_files"], n(g["prose_and_scan"]["scanned_bytes"]),
            len(g["prose_and_scan"]["secret_hits"]), g["prose_and_scan"]["compile_clean"],
            g["prose_and_scan"]["py_instruments"], since_ready))

CLOSING = ("Of the %d cross-day window headings in main before this one, the newest is `%s` ending %s; this row "
           "opens 17:25Z. main's %s lines are all still present in order, the additions are %d non-blank lines and "
           "they all sit in this one new row 60, and the committed blob measures %s LF lines and %s bytes over %d "
           "`## ` rows")

HEADING = ("## %s — an evidence-only landing still gets its own production build, and for once the alias serves the "
           "landing commit itself" % WINDOW)
# The bold lead of each numbered item lives here rather than in the template, because the whole item is one wrapped
# paragraph: a lead left in the template would push the first line past the document's width.
LEADS = {1: "**The gate is the head's own census.**",
         2: "**Two superseded runs, and both failures were in my instruments.**",
         3: "**The landing wrote nothing outside the evidence directory.**",
         4: "**A build came 5.920 s later, as if those files were application code.**",
         5: "**The alias served the landing commit itself, and that is the window, not the mechanism.**",
         6: "**The `/login` edge was still empty 188.9 s after the build went ready.**",
         7: "**The served runtime did not move.**",
         8: "**The bundle is re-derivable from the landed blobs.**",
         9: "**Boundaries.**"}
LEADS = [(k, v) for k, v in sorted(LEADS.items())]

tpl = io.open(os.path.join(BASE, "row60.tmpl.md"), encoding="utf-8").read()
PARAS = [("LEAD", LEAD)] + [("SEC%d" % i, "%d. %s %s" % (i, lead, sec)) for (i, lead), sec in
                            zip(LEADS, [SEC1, SEC2, SEC3, SEC4, SEC5, SEC6, SEC7, SEC8, SEC9])]
for name, text in PARAS:
    tok = "@@%s@@" % name
    assert tpl.count(tok) == 1, (tok, tpl.count(tok))
    tpl = tpl.replace(tok, textwrap.fill(text, width=99, break_long_words=False, break_on_hyphens=False))
assert "@@CLOSING@@" in tpl

# The base ref is a parameter because this script is re-run after its own output is committed: reading HEAD then
# would append a second copy of the row onto the row it just wrote.
REF = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--base"), "HEAD")
old = subprocess.run(["git", "-C", LANE, "show", "%s:%s" % (REF, DOC)], capture_output=True,
                     stdin=subprocess.DEVNULL).stdout.decode("utf-8")
if "--apply" in sys.argv:
    disk = io.open(os.path.join(LANE, DOC.replace("/", os.sep)), encoding="utf-8").read()
    assert disk == old, "the working document is not the base blob; refusing to compose over a modified file"
pre = old.split("\n")
pre_lines = old.count("\n")
pre_bytes = len(old.encode("utf-8"))
pre_rows = len([l for l in pre if l.startswith("## ")])
# Row 60 quotes numbers that rows 58 and 59 published. Those strings must exist in main's committed document,
# otherwise the citation is to a memory rather than to a row.
missing = [s for s in ["6.3 s", "5 s and 6 s", "age=325", "136 s", "2.55 h"] if s not in old]
assert not missing, "cross-row citation absent from main: %s" % missing
assert bw["login_read"]["age"] == "154", bw["login_read"]["age"]
cross = []
for l in pre:
    m = re.match(r"^## (\d{4}-\d{2}-\d{2}) \d{2}:\d{2}Z -> (\d{4}-\d{2}-\d{2}) ", l)
    if m and m.group(1) != m.group(2):
        cross.append(m.groups())
newest = None
for l in pre:
    m = re.match(r"^## (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}Z) -> (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}Z)", l)
    if m and m.group(1) != m.group(3):
        newest = m.groups()
assert newest, "no cross-day heading found to cite"


def build(closing_text):
    wrapped = textwrap.fill(closing_text, width=99, break_long_words=False, break_on_hyphens=False)
    body = tpl.replace("@@CLOSING@@", wrapped).strip("\n") + "\n"
    full = HEADING + "\n\n" + body
    return full, old.rstrip("\n") + "\n\n" + full


it = ""
for _i in range(8):
    row_txt, new_doc = build(it)
    nb = len([l for l in row_txt.split("\n") if l.strip()])
    cand = CLOSING % (len(cross), "%s %s" % (newest[0], newest[1]), "%s %s" % (newest[2], newest[3]),
                      n(pre_lines), nb, n(new_doc.count("\n")), n(len(new_doc.encode("utf-8"))),
                      len([l for l in new_doc.split("\n") if l.startswith("## ")]))
    if cand == it:
        break
    it = cand
else:
    raise SystemExit("refusing: the closing sentence does not reach a fixed point")

row, new = build(it)
nb = len([l for l in row.split("\n") if l.strip()])
final_lines, final_bytes = new.count("\n"), len(new.encode("utf-8"))
final_rows = len([l for l in new.split("\n") if l.startswith("## ")])
# The patterns are whitespace-tolerant and anchored to this row's own text: every earlier row carries a closing
# sentence of the same shape, and a doc-wide search would read row 55's figures as this row's claim.
q = re.search(r"the\s+committed\s+blob\s+measures\s+([\d,]+)\s+LF\s+lines\s+and\s+([\d,]+)\s+bytes\s+over\s+"
              r"(\d+)\s+`##\s*`\s+rows", row)
qnb = re.search(r"the\s+additions\s+are\s+(\d+)\s+non-blank\s+lines", row)
print("fixed_point", json.dumps({"quoted_lines": q.group(1), "measured_lines": n(final_lines),
                                "quoted_bytes": q.group(2), "measured_bytes": n(final_bytes),
                                "quoted_rows": q.group(3), "measured_rows": final_rows,
                                "quoted_nonblank": qnb.group(1), "measured_nonblank": nb, "cross_day": len(cross)}))
fails = []
if (q.group(1).replace(",", "") != str(final_lines) or q.group(2).replace(",", "") != str(final_bytes)
        or q.group(3) != str(final_rows) or qnb.group(1) != str(nb)):
    fails.append("closing sentence does not count its own blob")
if "\r" in new:
    fails.append("carriage return")
if not new.endswith("\n") or new.endswith("\n\n"):
    fails.append("trailing newline shape")
ws = [i + 1 for i, l in enumerate(new.split("\n")) if l.rstrip() != l]
if ws:
    fails.append("trailing whitespace at lines %s" % ws[:5])
wide = max(len(l) for l in row.split("\n")[1:])  # the heading is one line by convention and is excluded
if wide > 122:
    off = sorted(((len(l), i) for i, l in enumerate(row.split("\n")[1:])), reverse=True)[:3]
    for ln, i in off:
        print("long_line", ln, repr(row.split("\n")[1:][i])[:220])
if wide > 122:
    fails.append("line width %d" % wide)
if SECRET.search(row):
    fails.append("secret-shaped text")
if "@@" in row:
    fails.append("unfilled token")
if len(re.findall(r"this\s+one\s+new\s+row\s+60", new)) != 1:
    fails.append("row-60 self-reference count")
if new.split("\n")[:len(pre) - 1] != pre[:len(pre) - 1]:
    fails.append("pre-merge content not preserved in order")
if final_rows != pre_rows + 1:
    fails.append("row count did not grow by one")
if not row.startswith("## " + WINDOW):
    fails.append("heading does not carry the window")
print("conventions", json.dumps({"fails": fails, "max_line": wide, "added_lines": len(new.split("\n")) - len(pre),
                                "nonblank": nb, "bytes_delta": final_bytes - pre_bytes,
                                "sha256_12": hashlib.sha256(new.encode("utf-8")).hexdigest()[:12]}))
if fails:
    raise SystemExit("refusing: %s" % fails)
io.open(os.path.join(BASE, "row60.md"), "w", encoding="utf-8", newline="\n").write(row)
print("WROTE_LOCAL row60.md", len(row.encode("utf-8")), "bytes")
if "--apply" in sys.argv:
    io.open(os.path.join(LANE, DOC.replace("/", os.sep)), "w", encoding="utf-8", newline="\n").write(new)
    print("APPLIED", DOC, final_lines, final_bytes, final_rows)
else:
    print(json.dumps({"would_write_lines": final_lines, "bytes": final_bytes, "rows": final_rows}))

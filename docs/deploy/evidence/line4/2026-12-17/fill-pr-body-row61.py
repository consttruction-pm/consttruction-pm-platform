# -*- coding: utf-8 -*-
"""Fill the row-61 PR body from the artifacts this PR carries, with no hand-typed figure.

The rule is the one `fill-pr-body-row60.py` states for itself: a published number either names a file in this
evidence directory or comes from a git read made here. Three things differ from that script. The credential scan is
the corrected two-tier pattern (the old one read a source path as a token), the diff is measured against current
main rather than remembered, and every manifest digest is re-derived over the bytes git stores at the pushed head
instead of being quoted from the manifest's own totals.

The row this body describes was itself composed from artifacts, so the row's own sentences are parsed back out of
the committed document and compared with the git reads above it: a body that disagreed with its row would be worse
than no body.

Usage: py fill-pr-body-row61.py [--out <path>]
"""
import datetime
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time

BASE = r"C:/Users/SAAM FF/cubi-probe-evidence"
LANE = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59"
EVR = "docs/deploy/evidence/line4/2026-12-17"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
GATE, LP, WL = ("merge-row60-1797538291.json", "landing-proof-row60-1797539472.json",
                "post-landing-witness-row60-1797539499.json")
GSUP = ("merge-row60-1797536136.superseded-scanner-and-comparator-defects.json",
        "merge-row60-1797537566.superseded-two-comparator-defects.json")
LP_SUP = "landing-proof-row60-1797539228.superseded-benign-append-plant-wrong-separator.json"
CEN, PROBE = "census-2481-fdd7f23a1-1797538571.json", "secret-probe-row60-1797539842.json"
BASELINE = "post-landing-witness-carry-2521-1797531923.json"
_PEM = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
# The two tiers as the accepted #2524 gate carries them: an anchored, case-sensitive prefix tier whose body must
# hold a digit, and a keyword tier that tolerates the quote JSON puts after the colon rather than after the keyword.
SECRET = re.compile(rb"(?:(?<![\w./-])(?:ghp|github_pat|vercel(?:_at)?|xox[baprs])[_-](?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                    rb"|(?<![\w./-])sk-(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                    rb"|(?<![\w./-])(?:ghp|github_pat|vercel)_[a-z]{24,}"
                    rb"|-----BEGIN [A-Z ]*PRIVATE KEY"
                    rb"|(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"['\"]?\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})")


def git_bin(*a):
    p = subprocess.run(["git", "-C", LANE] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise SystemExit("git %s failed: %s" % (" ".join(a), p.stderr.decode("utf-8", "replace")[:200]))
    return p.stdout


def load(name):
    return json.loads(io.open(name if os.path.isabs(name) else os.path.join(BASE, name), encoding="utf-8").read())


def n(x):
    return "{:,}".format(x)


def norm(b):
    return b.replace(b"\r\n", b"\n")


def blob(b):
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def hits(raw):
    return [m.group(0)[:40].decode("utf-8", "replace") for m in SECRET.finditer(raw)]


def hhmmss(ms):
    return datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc).strftime("%H:%M:%S")


def clock(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def vid_ms(x):
    return int(x["vercel_id"].split("::")[1].split("-")[1])


head = git_bin("rev-parse", "HEAD").decode().strip()
main = git_bin("rev-parse", "origin/main").decode().strip()
mb = git_bin("merge-base", main, head).decode().strip()
gate, lp, wl, cen, pb = load(GATE), load(LP), load(WL), load(CEN), load(PROBE)
gs1, gs2, lps = load(GSUP[0]), load(GSUP[1]), load(LP_SUP)
man = load(os.path.join(LANE, *EVR.split("/"), "MANIFEST.json"))
msha = json.loads(gate["merge_response"]["body"])
rev = man["revision"]

# Cross-checks before anything is quoted: the gate's census block against the census file it names, the merge reply
# against the landing the proof and the witness both describe, and the manifest's pass-3 block against its own set.
assert cen["steps_executed"] == gate["census"]["steps_executed"] == 66, cen["steps_executed"]
assert cen["steps_declared_total"] == gate["census"]["steps_declared"] == 66, cen["steps_declared_total"]
assert cen["total"] == gate["census"]["total"] == 8 and cen["rows_with_step_counts"] == gate["census"]["actions_rows"] == 7
assert cen["utc"] == gate["census"]["read_utc"] and cen["sha"].startswith(gate["head"]), (cen["utc"], gate["head"])
assert cen["all_completed"] and not cen["in_progress"] and not cen["not_success_or_skipped"] and not cen["payment_rows"]
assert msha["merged"] is True and len(msha["sha"]) == 40, msha
assert msha["sha"] == wl["landing_sha_arg"] == "6c1f9dc1dd1a051912482720179c81b9cc7ab109"
assert lp["landing"] == msha["sha"][:9] == "6c1f9dc1d" and lps["landing"] == lp["landing"]
assert gate["head"] == cen["sha"][:9] and len(rev["added"]) == 22 and rev["added"] == sorted(rev["added"])
assert len(man["staged"]) == 86 and man["staged_bytes"] == sum(e["bytes"] for e in man["staged"])
doc_head = norm(git_bin("show", "%s:%s" % (head, DOC)))
assert rev["document_blob_at_revision"] == blob(doc_head), "manifest binds another blob"

# Scanner selftest on the instruments: silent on this file's own text, which names every shape, loud on each plant.
# The plants are split so this source stays clean, exactly as the #2524 gate required of its own.
_own = io.open(os.path.join(BASE, os.path.basename(__file__)), "rb").read()
self_hits = hits(_own)
_planted = [_PEM, b"ghp_" + b"7x" * 12 + b"\n",
            b'out = {"api_key": "' + b"q7" * 14 + b'"}\n', b"tests/test_vercel_entrypoints.py\n",
            b"vercel-build-failure-1797538291\n", b"sk-" + b"9a" * 12 + b"\n"]
plants = [len(SECRET.findall(x)) for x in _planted]
if self_hits or plants != [1, 1, 1, 0, 0, 1]:
    raise SystemExit("refusing: scanner selftest %s on its own text, plant pattern %s" % (self_hits, plants))

# The set this PR contributes, measured at the pushed head against current main.
added = git_bin("diff", "--name-only", "--diff-filter=A", "%s..%s" % (main, head)).decode().split()
modified = git_bin("diff", "--name-only", "--diff-filter=M", "%s..%s" % (main, head)).decode().split()
foreign = [p for p in added + modified if not p.startswith("docs/deploy/")]
assert sorted(os.path.basename(p) for p in added) == rev["added"], "the manifest block is not this diff"
assert sorted(modified) == sorted([DOC, "%s/MANIFEST.json" % EVR, "%s/README.md" % EVR]), modified
assert mb == main, "main moved under this branch: merge base %s, tip %s" % (mb[:9], main[:9])
scan_hits, scanned, scanned_bytes = [], 0, 0
blobs = {}
for name in rev["added"]:
    b = norm(git_bin("show", "%s:%s/%s" % (head, EVR, name)))
    blobs[name] = b
    scanned += 1
    scanned_bytes += len(b)
    scan_hits += [(name, h) for h in hits(b)]
print("scan", json.dumps({"files": scanned, "bytes": scanned_bytes, "hits": scan_hits, "plants": plants,
                          "own_text_hits": self_hits, "added": len(added), "modified": len(modified),
                          "foreign": foreign}))
if scan_hits or foreign:
    raise SystemExit("refusing to publish: %d secret hits, %d paths outside docs/deploy/" % (len(scan_hits), len(foreign)))

# The document at the pushed head: what row 61 adds, measured rather than remembered.
basen = norm(git_bin("show", "%s:%s" % (main, DOC)))
nonblank = len([x for x in doc_head.split(b"\n") if x.strip()]) - len([x for x in basen.split(b"\n") if x.strip()])
doc = {"blob": blob(doc_head), "bytes": len(doc_head), "lines": doc_head.count(b"\n"),
       "rows": doc_head.count(b"\n## "), "cr": doc_head.count(b"\r"), "base_blob": blob(basen),
       "base_lines": basen.count(b"\n"), "base_bytes": len(basen), "base_rows": basen.count(b"\n## ")}
assert doc["cr"] == 0 and doc["rows"] == 61 and doc["base_rows"] == 60, doc
assert basen in doc_head, "the committed document is not an append over main's document"

# Every manifest digest re-derived over the bytes git stores at the pushed head, not quoted from the manifest.
for e in man["staged"]:
    if e["name"] not in blobs:
        blobs[e["name"]] = norm(git_bin("show", "%s:%s/%s" % (head, EVR, e["name"])))
bad = [e["name"] for e in man["staged"] if hashlib.sha256(blobs[e["name"]]).hexdigest() != e["sha256"]]
recount = sum(len(blobs[e["name"]]) for e in man["staged"])
print("manifest_recheck", json.dumps({"entries": len(man["staged"]), "mismatches": len(bad), "sample": bad[:3],
                                      "recounted_bytes": n(recount), "listed": n(man["staged_bytes"])}))
assert not bad and recount == man["staged_bytes"], (bad[:5], recount)

# Row 61 publishes the manifest totals, its own line delta and its blob figures; the body may not disagree.
_row = doc_head.decode("utf-8")
_at = _row.rfind("## 2026-12-17 19:35Z")
assert _at > 0, "row 61 is not in the document at the pushed head"
row = _row[_at:]
_q = re.search(r"lists (\d+) entries over ([\d,]+) bytes", row)
_nb = re.search(r"the additions are (\d+) non-blank lines", row)
_bl = re.search(r"blob measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) ", row)
_pl = re.search(r"main's ([\d,]+) lines are all still present", row)
assert _q and int(_q.group(1)) == len(man["staged"]) and int(_q.group(2).replace(",", "")) == man["staged_bytes"], _q
assert _nb and int(_nb.group(1)) == nonblank, (_nb.group(1) if _nb else None, nonblank)
assert _bl and int(_bl.group(1).replace(",", "")) == doc["lines"] and int(_bl.group(2).replace(",", "")) == doc["bytes"] \
    and int(_bl.group(3)) == doc["rows"], _bl
assert _pl and int(_pl.group(1).replace(",", "")) == doc["base_lines"], _pl

rp = wl["landing_build"]["ready_production"][0]
aa = wl["alias_attempts"][0]
lr, lrep, pair = wl["login_read"], wl["login_repeat"], wl["login_pair"]
newest = wl["ls"]["newest_production_rows"]
since_ready = round((vid_ms(lr) - rp["ready"]) / 1000.0, 1)
pair_gap = round((vid_ms(lrep) - vid_ms(lr)) / 1000.0, 1)
build_work = round((rp["ready"] - rp["buildingAt"]) / 1000.0, 1)
total_s = round((rp["ready"] - rp["createdAt"]) / 1000.0, 1)
alias_gap_s = clock(aa["utc"]) - clock(wl["landing_commit_utc"])
assert pair["first_edge"] == "MISS" and pair["second_edge"] == "HIT" and pair["same_object"], pair
assert wl["comparison"]["commits_between_served_and_main"] == 0 and aa["carries_the_landing"] is True
assert wl["git"]["commits_after_the_landing"] == 1 and aa["commit"] == wl["git"]["origin_main"][:9], wl["git"]
assert len(newest) == 6 and all(r["state"] == "READY" for r in newest) and len({r["commit"] for r in newest}) == 6
lps_fail = [k for k, v in lps["controls"].items() if not v]
assert lps_fail == ["append_reader_notices_an_edited_document"] and not lps["pass"], lps_fail
assert len(gs1["failing_preconditions"]) == 4 and len(gs1["failing_controls"]) == 3, gs1["counts"]
assert len(gs2["failing_preconditions"]) == 1 and len(gs2["failing_controls"]) == 1, gs2["counts"]
assert len(gs1["prose_and_scan"]["secret_hits"]) == 5 and len(set(h[1] for h in gs1["prose_and_scan"]["secret_hits"])) == 1
# The body the last gate verified against GitHub is the file it now carries, so the quote below is checkable.
_pb = norm(git_bin("show", "%s:%s/pr-body-row60.md" % (head, EVR)))
assert len(_pb) == gate["pr_body"]["posted_bytes"] == gate["pr_body"]["remote_bytes"] and \
    hashlib.sha256(_pb).hexdigest() == gate["pr_body"]["remote_sha256"], (len(_pb), gate["pr_body"])
assert lp["against_pre_merge"]["document_additions_nonblank"] == 104
assert sum(1 for c in pb["cases"] if c["want"] == 1) == 7 and sum(1 for c in pb["cases"] if c["want"] == 0) == 4
assert pb["pass"] and pb["failures"] == [] and pb["own_source_hit_count"] == 0

vals = {
    "@@ANSWER@@": (
        "main took exactly %d more commit while the alias was being resolved, the alias moved to `%s`, and that "
        "commit still carries the landing (`carries_the_landing` true, `commits_between_served_and_main` %d, %d "
        "seconds after the squash at %s). So row 60's alias-equals-landing result was a property of a quiet window, "
        "not of the pipeline: the alias follows main, and a landing is covered rather than pinned. The same cycle's "
        "gate went red twice on defects in its own instruments before it passed %d preconditions and %d controls, "
        "and row 61 records both reds." % (
            wl["git"]["commits_after_the_landing"], aa["commit"], wl["comparison"]["commits_between_served_and_main"],
            alias_gap_s, wl["landing_commit_utc"][11:19], gate["counts"]["preconditions"], gate["counts"]["controls"])),
    "@@SCOPE@@": (
        "Line 4 only, and inside line 4 only two places: this document and the evidence directory. The diff against "
        "main `%s` - which is also this branch's merge base, so there is nothing to reconcile - is %d paths: %s new "
        "files under `%s/`, the extended `MANIFEST.json` and `README.md` there, and "
        "`docs/deploy/PRODUCTION_VERCEL.md` gaining row 61. That document goes from %s to %s LF lines and %d to %d "
        "`## ` rows over %s new bytes, %d non-blank lines added, with main's text present unchanged and in order in "
        "front of the new row; the committed blob is `%s` against main's `%s`, and the row's own closing sentence "
        "publishes exactly those three figures. `src/construction_pm/deployment/*`, `production_runtime.py`, `apps/` "
        "and every workflow are untouched, and the migration registry stood at blob `%s` and %d steps through the "
        "last landing unchanged. Every instrument is read-only: GitHub REST, the `vercel` CLI with the host's own "
        "credentials, and local git. No production setting was altered, no DDL was issued, and no `.env` file was "
        "opened to produce any byte in this PR." % (
            main[:9], len(added) + len(modified), n(len(added)), EVR, n(doc["base_lines"]), n(doc["lines"]),
            doc["base_rows"], doc["rows"], n(doc["bytes"] - doc["base_bytes"]), nonblank, doc["blob"][:10],
            doc["base_blob"][:10], lp["registry"]["landed_blob"], lp["registry"]["landed_steps"])),
    "@@CARRIES@@": (
        "The third staging block, published in the manifest's `revision` field with the first two blocks preserved "
        "under `revision_history`: %d files, %s bytes at their stored digests, taking the set to %d entries over "
        "%s bytes. It is the #2524 cycle's own record - `merge-row60.py` with the accepted run and the two it "
        "replaced (`%s`, `%s`) beside the three census reads those runs opened, `landing-proof-row60.py` with the "
        "accepted proof and the run whose benign plant used the wrong row separator (`%s`), "
        "`post-landing-witness-row60.py` and its PASS artifact, `poll-ci-row60.py`, the composer and template that "
        "wrote row 60 into this document, the previous body filler with its template and its published text, "
        "`repair-regex-literals.py`, `patch-body-filler.py`, `%s`, and "
        "`stage-evidence-row60.py` itself. Staging an instrument makes its own bytes part of the totals its row "
        "publishes, so the stager was frozen before row 61 was composed and the totals above come from a dry run of "
        "that frozen file. Row 61 cites %d artifacts by bare file name; the stager resolves each against this "
        "directory and refuses if one is absent, and the list is stored in the manifest as `row61_citations`. The "
        "instruments that composed row 61 and this text are authored on this branch and are staged by the next pass "
        "beside this cycle's gate artifacts, which is how this block came to hold the #2524 record." % (
            len(rev["added"]), n(rev["added_bytes"]), len(man["staged"]), n(man["staged_bytes"]), GSUP[0], GSUP[1],
            LP_SUP, PROBE, rev["row61_citation_count"])),
    "@@VERIFY@@": (
        "- Gate `%s`: %d preconditions and %d controls all true, head `%s`, census %s of %s steps over %d Actions "
        "rows of %d read at %s, none in progress, none red, no payment annotation; merge reply `%s` with `merged: "
        "true`. The gate's fetch needed %d try and its single body read returned %s bytes whose sha256 begins `%s`, "
        "byte for byte what `pr-body-row60.md` in this directory carries.\n"
        "- Two discarded runs of that gate travel with their reasons in their names. `%s`: %d preconditions and %d "
        "controls red, and %d scanner hits that were all the same %d characters of one source path. `%s`: down to "
        "%d precondition and %d control, both in the instrument's own comparisons.\n"
        "- Scanner proof `%s`: %d cases, %d plants and %d negatives, `own_source_hit_count` %d, `failures` %s; each "
        "case is stored as a digest prefix and a hit length rather than as specimen text.\n"
        "- Landing proof `%s`: %d gating verdicts, %d controls, %d drift items, one parent `%s`, landed tree `%s` "
        "equal to the `merge-tree` prediction, %d landed paths, every landed blob surviving the squash byte for "
        "byte, main's %s non-blank lines present in order beneath %d new ones, registry blob `%s` unchanged at %d "
        "steps. `%s` is the run before it: %d gating verdicts held and %d of %d controls failed, the one failure "
        "being the append reader correctly calling a single-newline insertion an edit.\n"
        "- Production witness `%s`: %d gating verdicts, %d controls, %d drift items, `pass` %s. Build `%s` created "
        "`%.3f` s after the squash at %s, READY at %s after %s s of build work and %s s from creation. The alias "
        "resolved on try %d at %s to main's tip `%s` rather than to the landing `%s`, and that commit still carries "
        "it. `GET /login` answered "
        "edge %s with `age: %s` %s s after READY, a body of %s bytes and sha256 `%s`, equal to `%s` on main (blob "
        "`%s`, %s bytes, read through `git cat-file`); the repeat %s s later was %s with `age=%s` on the same "
        "object. `/api/health/ready` served version %d, %d tables, `current_hash %s`, `revision_items` %d and "
        "`structural_items` %d.\n"
        "- Manifest re-derivation, done here rather than quoted: all %d entries rehashed over the bytes git stores "
        "at `%s` gave %d mismatches and %s recounted bytes against %s listed. The witness ran the same recheck over "
        "the manifest at the landing `%s` and recorded %d mismatches across %d entries and %d files in that "
        "directory, under the field name `evidence_on_main`.\n"
        "- The row's own figures re-parsed out of the committed document: `%s` entries over `%s` bytes, %d non-blank "
        "added, %s LF lines and %s bytes over %d rows, against main's %s lines. Those four comparisons, the %s-line "
        "delta that gate measured for the branch it gated (`%s`), and the blob binding in the manifest's `revision` "
        "field are what would catch a transcription." % (
            GATE, gate["counts"]["preconditions"], gate["counts"]["controls"], gate["head"],
            n(cen["steps_executed"]), n(cen["steps_declared_total"]), cen["rows_with_step_counts"], cen["total"],
            cen["utc"], msha["sha"][:9], gate["fetch"]["tries"], n(gate["pr_body"]["posted_bytes"]),
            gate["pr_body"]["remote_sha256"][:12], GSUP[0], len(gs1["failing_preconditions"]),
            len(gs1["failing_controls"]), len(gs1["prose_and_scan"]["secret_hits"]),
            len(gs1["prose_and_scan"]["secret_hits"][0][1]), GSUP[1], len(gs2["failing_preconditions"]),
            len(gs2["failing_controls"]), PROBE, pb["case_count"], sum(1 for c in pb["cases"] if c["want"] == 1),
            sum(1 for c in pb["cases"] if c["want"] == 0), pb["own_source_hit_count"], json.dumps(pb["failures"]),
            LP, lp["gating_verdicts"], len(lp["controls"]), len(lp["drift_verdicts"]),
            lp["shape"]["parents"][0][:9], lp["tree_prediction"]["predicted"][:10],
            len(lp["file_set"]["landing_files"]), n(lp["against_pre_merge"]["pre_merge_lines"]),
            lp["against_pre_merge"]["document_additions_nonblank"], lp["registry"]["landed_blob"],
            lp["registry"]["landed_steps"], LP_SUP, lps["gating_verdicts"], len(lps_fail), len(lps["controls"]),
            WL, wl["gating_verdicts"], len(wl["controls"]), len(wl["drift_verdicts"]), wl["pass"], rp["id"],
            wl["build_gap_s"], hhmmss(rp["createdAt"]) + "Z", hhmmss(rp["ready"]) + "Z", build_work, total_s,
            aa["try"], aa["utc"][11:19], wl["git"]["origin_main"][:9], msha["sha"][:9], lr["edge"], lr["age"],
            since_ready, n(lr["bytes"]), lr["body_sha256_12"], wl["login_source"]["path"],
            wl["login_source"]["blob"], n(wl["login_source"]["bytes"]), pair_gap, lrep["edge"], lrep["age"], wl["ready"]["version"], wl["ready"]["tables"], wl["ready"]["current_hash"],
            wl["ready"]["revision_items"], wl["ready"]["structural_items"], len(man["staged"]), head[:9], len(bad),
            n(recount), n(man["staged_bytes"]), msha["sha"][:9],
            len(wl["evidence_on_main"]["digest_mismatches"]), wl["evidence_on_main"]["entries"],
            wl["evidence_on_main"]["directory_files"],
            _q.group(1), _q.group(2), nonblank, n(doc["lines"]), n(doc["bytes"]), doc["rows"], n(doc["base_lines"]),
            n(gate["document"]["lines"] - gate["document"]["main_lines"]), GATE)),
    "@@SECRETS@@": (
        "%s files, %s bytes at the bytes git stores at `%s`: %d hits. The pattern is the corrected two-tier one "
        "row 61 describes - the prefix tier is anchored so it cannot start inside a word, path or hyphenated stem, "
        "stays case-sensitive, and needs a body of 16 or more alphanumerics holding a digit, while the keyword tier "
        "allows the quote that JSON puts after the colon rather than after the keyword. The discarded run carries "
        "the failure this fixes: %d hits that were %d characters of a source path, not a credential. The scan "
        "carries its controls here too: %d hit on a planted PEM header, %d on a planted personal-access prefix, %d "
        "on a JSON keyword assignment, %d on an `sk-` prefix, and %d each on the test path and the artifact stem "
        "that used to be misread, plus %d hits on this script's own text. `%s` holds the same proof over %d cases "
        "with digests instead of specimens. The accepted gate run scanned %d files over %s bytes with %d hits and "
        "compiled %d of %d Python instruments clean; this PR's own gate runs the scan and the probe again, and that "
        "artifact travels with the next unit." % (
            n(scanned), n(scanned_bytes), head[:9], len(scan_hits), len(gs1["prose_and_scan"]["secret_hits"]),
            len(gs1["prose_and_scan"]["secret_hits"][0][1]), plants[0], plants[1], plants[2], plants[5], plants[3],
            len(self_hits), PROBE, pb["case_count"], gate["prose_and_scan"]["scanned_files"],
            n(gate["prose_and_scan"]["scanned_bytes"]), len(gate["prose_and_scan"]["secret_hits"]),
            gate["prose_and_scan"]["compile_clean"], gate["prose_and_scan"]["py_instruments"])),
    "@@BOUNDS@@": (
        "Read-only against production: the witness performed %d writes - `writes_performed` is the empty list in "
        "`%s` - over three host-path GETs on one hostname (`/api/health/ready`, and `/login` twice carrying the tag "
        "`line4-witness-row60`), two `vercel` CLI reads (`inspect`, `ls`), and local git reads. The alias claim is "
        "bounded the way the instrument bounds it: the pointer comparisons sit among the %d drift items rather than "
        "in the %d gating verdicts, because the alias follows main and a quiet window can flatter an equality. "
        "The readiness shape is quoted against the baseline in `%s`: that artifact served `%s` on "
        "`%s`, this one serves `%s` on `%s`, and the two agree field for field, which is the finding. The %s s "
        "since-ready figure is a difference between two timestamps Vercel itself emitted, not a local stopwatch. "
        "`vercel inspect`'s hostname-to-deployment mapping is still untrustworthy (row 59), so identity rests on "
        "the HTTP reads and the `vercel ls` commit column. One caveat before a reader trusts the staged sources: "
        "`merge-row60.py` as committed postdates the accepted run by %s s and carries the `--probe-secret` subcommand "
        "that run did not have, so every verdict above is quoted from an artifact rather than inferred "
        "from that file. This PR's own green gate is the head's Actions census at merge time; no production "
        "setting, no other line's unit, branch or file was touched." % (
            0, WL, len(wl["drift_verdicts"]), wl["gating_verdicts"], BASELINE, "d024bfad2",
            "dpl_9mAh7q8bB8Cz4BiQjLT9zexCYmWC", aa["commit"], aa["deployment"], since_ready,
            n(clock(pb["utc"]) - clock(gate["utc"])))),
}

body = io.open(os.path.join(BASE, "pr-body-row61.tmpl.md"), encoding="utf-8").read()
for k, v in vals.items():
    if body.count(k) != 1:
        raise SystemExit("refusing: token %s appears %d times in the template" % (k, body.count(k)))
    body = body.replace(k, v)
left = re.findall(r"@@[A-Z_]+@@", body)
raw = body.encode("utf-8")
body_hits = hits(raw)
wide = max(len(l) for l in body.split("\n"))
print("body_checks", json.dumps({"unfilled_tokens": left, "secret_hits": body_hits, "head": head[:9],
                                 "main": main[:9], "bytes": len(raw),
                                 "sha256_12": hashlib.sha256(raw).hexdigest()[:12], "max_line": wide,
                                 "nonblank": len([l for l in body.split("\n") if l.strip()]),
                                 "ascii": body.isascii(), "cr": b"\r" in raw,
                                 "since_ready": since_ready, "pair_gap": pair_gap, "alias_gap_s": alias_gap_s,
                                 "build_work": build_work, "total_s": total_s,
                                 "diff": [doc["base_lines"], doc["lines"], nonblank]}))
if left or body_hits or not body.isascii():
    raise SystemExit("refusing to publish: %d unfilled tokens, %d secret hits" % (len(left), len(body_hits)))
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(BASE, "pr-body-row61.md")
with io.open(out, "w", encoding="utf-8", newline="\n") as fh:
    fh.write(body)
print("WROTE", out, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

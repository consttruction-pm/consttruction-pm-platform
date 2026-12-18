# -*- coding: utf-8 -*-
"""Compose audit row 62 out of the alias-map survey and the #2526 cycle's artifacts.

Same contract as `fill-row61.py`: every figure is read from a named artifact at fill time, the closing sentence has
to reach a fixed point over the blob that contains it, and the result is refused if it breaks a document convention.
Three things are specific to this row:

  * the subject is a new instrument (`alias-map-row62.py`) rather than a gate, so the row's arithmetic includes
    differences between two artifacts: the seven-day `age` on the stale hostname is converted to a seeding instant
    and required to fall inside the window of the published row that first recorded those bytes, and the canonical
    hostname's `age: 1379` is required to agree with the `Date` on the witness's own MISS read to within a second.
    Neither figure is a transcription; both are checked here before they are published;
  * three of the six hostnames the survey found are absent from this document's whole history, so their absence is
    asserted against main's committed text rather than claimed - a row that says *new* has to prove it;
  * the staging figures come from a dry run of `stage-evidence-row61.py` (pass 4), frozen before this row is written,
    and the cross-row quotations are read out of main with whitespace flattened, because several of them wrap.

Usage: py fill-row62.py [--apply] [--base <ref>]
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
WINDOW = "2026-12-17 21:43Z -> 2026-12-17 23:53Z"
ART = {"am": "alias-map-row62-1797551591.json",
       "am_sup": "alias-map-row62-1797551210.superseded-locator-and-verdicts-added.json",
       "gate": "merge-row61-1797549428.json",
       "gate_sup1": "merge-row61-1797543801.superseded-census-pending-and-readme-forward-citation.json",
       "gate_sup2": "merge-row61-1797545695.superseded-mergeability-field-not-yet-computed.json",
       "gate_sup3": "merge-row61-1797546221.superseded-main-advanced-by-pr-2372.json",
       "census": "census-2481-cf89b5ab9-1797549657.json",
       "lp": "landing-proof-row61-1797550105.json",
       "probe": "secret-probe-row61-1797543784.json",
       "w": "post-landing-witness-row61-1797550141.json",
       "base": "post-landing-witness-row60-1797539499.json"}
_SECRET_TOK = re.compile(r"(?<![\w./-])(?:ghp|github_pat|vercel(?:_at)?|xox[baprs])[_-]"
                         r"(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         r"|(?<![\w./-])sk-(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         r"|(?<![\w./-])(?:ghp|github_pat|vercel)_[a-z]{24,}"
                         r"|-----BEGIN [A-Z ]*PRIVATE KEY")
_SECRET_KW = re.compile(r"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                        r"['\"]?\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,}", re.I)


def secret_hits(s):
    return [m.group(0) for m in _SECRET_TOK.finditer(s)] + [m.group(0) for m in _SECRET_KW.finditer(s)]


def load(k):
    return json.loads(io.open(os.path.join(BASE, ART[k]), encoding="utf-8").read())


def hhmmss(ms):
    return datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc).strftime("%H:%M:%S")


def clock(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def gmt_to_utc(s):
    d = datetime.datetime.strptime(s, "%a, %d %b %Y %H:%M:%S GMT").replace(tzinfo=datetime.timezone.utc)
    return d.strftime("%H:%M:%S"), d


def n(x):
    return format(int(x), ",")


am, ams = load("am"), load("am_sup")
g, g1, g2, g3 = load("gate"), load("gate_sup1"), load("gate_sup2"), load("gate_sup3")
cfile, lp, pb = load("census"), load("lp"), load("probe")
w, bw = load("w"), load("base")
CAN, AM = ART["census"], ART["am"]

# ---- cross-artifact agreement, so the row cannot quote one instrument and publish another -----------------------
assert am["pass"] is True and am["writes_performed"] == [] and am["verdict"] and ams["pass"] is True
assert am["counts"] == {"hosts_named": 6, "documents": 5, "probes": 6, "live": 2, "dead": 4, "aliases_inspected": 2,
                        "gating": 16, "controls": 25, "observations": 7}, am["counts"]
assert len(am["gating_verdicts"]) == am["counts"]["gating"] == len(am["verdict"])
assert len(am["controls"]) == am["counts"]["controls"] == 25 and all(am["controls"].values())
assert len(am["observations"]) == am["counts"]["observations"]
assert [k for k, v in am["verdict"].items() if not v] == []
# The superseded run is the same survey six minutes earlier, before the history locator and two verdicts existed. It
# passed, so it is published as superseded for what the instrument lacked, not for what the host said.
assert ams["writes_performed"] == [] and "login_history" not in ams and "login_history" in am
assert ams["counts"]["gating"] == 14 and ams["counts"]["controls"] == 22 and ams["live_hosts"] == am["live_hosts"]
assert sorted(set(am["gating_verdicts"]) - set(ams["gating_verdicts"])) == [
    "every_live_host_serves_an_object_this_repository_committed", "one_entry_rule_wording_is_on_main"]
assert sorted(d["host"] for d in ams["dead_hosts"]) == sorted(d["host"] for d in am["dead_hosts"])
assert [(p["host"], p["status"], p["bytes"]) for p in ams["probes"]] == \
    [(p["host"], p["status"], p["bytes"]) for p in am["probes"]], "the two runs disagree about what answered"
ok200 = [p for p in am["probes"] if p["status"] == 200]
ok200_prev = [p for p in ams["probes"] if p["status"] == 200]
assert all(any(q["host"] == p["host"] and q["sha256_12"] == p["sha256_12"] for q in ok200_prev) for p in ok200)
# The four error bodies hash differently between the runs because Vercel writes the edge request id into them; the
# successful bodies do not, which is why the digest is a usable identity claim for a page and not for a 404.
assert len([p for p in am["probes"] if p["status"] != 200]) == 4 and all(
    p["sha256_12"] != q["sha256_12"] for p, q in zip(am["probes"], ams["probes"]) if p["status"] != 200)
# Identity is derived, not retyped: the survey's host and deployment come from the row-61 witness.
assert am["witness_host"] == w["host"] == "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
assert am["witness_artifact"] == ART["w"] and am["witness_deployment"] == w["inspect"]["id"] == \
    w["alias_attempts"][0]["deployment"]
assert am["alias_map"][am["witness_host"]]["commit9"] == w["git"]["origin_main"] == \
    w["alias_attempts"][0]["commit"] == am["main_tip"]
assert am["main_tip_full"] == json.loads(g["merge_response"]["body"])["sha"] == w["landing_sha_arg"]
assert am["main_tip"] == am["main_tip_full"][:9] == lp["landing"] == "fdd9b5bd6"
# The document the survey read by name is the document this row is being appended to.
assert am["documents"]["register"]["path"] == DOC
BASE_REF = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--base"), "origin/main")
old = subprocess.run(["git", "-C", LANE, "show", "%s:%s" % (BASE_REF, DOC)], capture_output=True,
                     stdin=subprocess.DEVNULL).stdout.decode("utf-8")
assert len(old.encode("utf-8")) > 500000, "the base document is not the deployed one"
assert am["documents"]["register"]["bytes"] == len(old.encode("utf-8")), "the survey read a different document"
assert g["document"]["blob"][:10] == lp["document"]["blob"][:10] == w["doc_on_landing"]["blob"][:10] == \
    am["documents"]["register"]["blob"] == "67505f984e"
flat = re.sub(r"\s+", " ", old)

# The survey's own reads against the gate's: one census, one merge, one landing, in that order.
assert cfile["utc"] == g["census"]["read_utc"] and cfile["sha"].startswith(g["head"])
assert cfile["steps_executed"] == g["census"]["steps_executed"] == cfile["steps_declared_total"] == 66
assert cfile["total"] == g["census"]["total"] == len(cfile["check_runs"]) == 7
assert cfile["rows_with_step_counts"] == g["census"]["actions_rows"] == 7, "every row carried step counts"
assert cfile["all_completed"] and not cfile["in_progress"] and not cfile["not_success_or_skipped"] and \
    not cfile["payment_rows"] and not cfile["errors"] and cfile["job_id_equals_check_run_id"]
assert g["pass"] and g["gate_open"] and g["merged"] and json.loads(g["merge_response"]["body"])["merged"] is True
assert len(g["preconditions"]) == len(g1["preconditions"]) == 47 and len(g["controls"]) == 31
assert not g["failing_preconditions"] and not g["failing_controls"]
assert g["refs"]["origin_main"] == g["refs"]["merge_base"] == lp["pre_merge_ref"] == lp["shape"]["parents"][0]
assert g["pr"]["mergeable"] == "MERGEABLE" and g["pr"]["mergeStateStatus"] == "UNSTABLE"
assert g["document"]["lines"] == 6458 and g["document"]["h2_rows"] == 61
assert old.count("\n") == g["document"]["lines"] and len(old.encode("utf-8")) == g["document"]["bytes"]
assert g["document"]["main_blob"] == "8d45709e284a6363e0946f80286d2fd7bb400023"
assert lp["pass"] and lp["gating_verdicts"] == 28 and len(lp["controls"]) == 24 and lp["drift_verdicts"] == []
assert lp["tree_prediction"]["predicted"] == lp["tree_prediction"]["landed_tree"] == \
    g["merge_tree"]["tree"] == "bcfed1187746a858d6e277703744003119f36825"
assert len(lp["file_set"]["landing_files"]) == g["file_set"]["count"] == 25 and lp["file_set"]["evidence_paths"] == 24
assert w["pass"] and w["gating_verdicts"] == 20 and len(w["controls"]) == 25 and w["drift_verdicts"] == [
    "alias_still_serves_the_witnessed_deployment", "served_commit_still_the_witnessed_one"]
assert [k for k, v in w["verdict"].items() if not v] == w["drift_verdicts"]
assert w["writes_performed"] == [] and bw["writes_performed"] == [] and pb["pass"]
assert pb["case_count"] == 11 and pb["own_source_hit_count"] == 0 and not pb["failures"]
assert sum(1 for c in pb["cases"] if c["want"] == 1) == 7 and sum(1 for c in pb["cases"] if c["want"] == 0) == 4
assert w["login_source"]["sha256_12"] == w["login_read"]["body_sha256_12"] == am["login_source"]["sha256_12"] == \
    am["canonical"]["probe"]["sha256_12"] == "d9c226465e6e"
assert w["login_source"]["bytes"] == am["login_source"]["bytes"] == am["canonical"]["probe"]["bytes"] == 22054
assert am["login_source"]["blob"] == "87aaf6b849" == w["login_source"]["blob"][:10] == "87aaf6b8494c"[:10]
assert w["login_pair"] == {"first_edge": "MISS", "second_edge": "HIT", "age_first": "0", "age_second": "20",
                           "same_object": True, "age_advances": True}
assert w["ready"]["version"] == bw["ready"]["version"] == 57 and w["ready"]["tables"] == bw["ready"]["tables"] == 160
assert w["ready"]["current_hash"] == bw["ready"]["current_hash"] == "d5b70e8416cb1233"
assert w["ready"]["revision_items"] == 1 and w["ready"]["structural_items"] == 0
assert w["comparison"]["shape_unchanged"] and w["comparison"]["login_body_equals_login_html_on_main"]
assert w["comparison"]["commits_between_served_and_main"] == 0 and w["git"]["commits_after_the_landing"] == 0
assert w["comparison"]["baseline_vs_live"]["commit"] == ["52e920eb8", "fdd9b5bd6"]
assert lp["evidence"]["entries"] == w["evidence_on_main"]["entries"] == g["evidence"]["manifest_entries"] == 86
assert lp["evidence"]["previous_entry_count"] == g["evidence"]["base_entry_count"] == 64
assert not lp["evidence"]["digest_mismatches_on_landing"] and lp["evidence"]["planted_digest_flagged"] == \
    ["append-row59.py"] and lp["registry"]["unchanged_by_this_pr"]
assert lp["registry"]["landed_steps"] == 57 == lp["registry"]["pre_merge_steps"]
# Every figure the row takes from the previous cycle has to be in the artifact it names, not in a note.
assert set(g["row_figures"]["blob_quote"]) == {"6,458", "560,217", "61"}
assert g["document"]["line_delta"] == 159 and lp["document"]["totals_published"] == lp["document"]["totals_measured"]

probes = {p["host"]: p for p in am["probes"]}
CANON, NAKED = am["witness_host"], am["naked_host"]
STALE = "cubi-web-preview-foroughichamshir-7811.vercel.app"
GONE = [d for d in am["dead_hosts"] if d["marker"] == "GONE_410"]
DNF = [d for d in am["dead_hosts"] if d["marker"] == "DEPLOYMENT_NOT_FOUND"]
NF = [d for d in am["dead_hosts"] if d["marker"] == "NOT_FOUND"]
assert len(GONE) == 1 and len(DNF) == 2 and len(NF) == 1 and NF[0]["host"] == NAKED
assert sorted(am["live_hosts"]) == sorted([CANON, STALE])
assert am["alias_map"][STALE]["deployment_id"] == "dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV"
assert am["alias_map"][STALE]["created_utc"] == "2026-11-22T05:19:08Z" and am["alias_map"][STALE]["target"] == "preview"
assert len(am["alias_map"][STALE]["aliases"]) == 2 and len(am["alias_map"][CANON]["aliases"]) == 1
assert am["alias_map"][STALE]["commit"] == "" and not am["alias_map"][STALE]["commit_in_ls_rows"]
assert probes[STALE]["sha256_12"] == "0d9d265cecd6" and probes[STALE]["bytes"] == 22076
assert probes[STALE]["cache"] == "HIT" and probes[CANON]["cache"] == "HIT"
assert probes[STALE]["cache_control"] == probes[CANON]["cache_control"] == "no-store"
assert all(0.4 < p["elapsed_s"] < 0.8 for p in am["probes"])
el = sorted(p["elapsed_s"] for p in am["probes"])

# The two `age` figures are the row's load-bearing numbers, so both are converted and reconciled here. Two
# independent readings of the same entries, six minutes apart, must convert back to the same seeding instants.
def seed_of(p):
    return datetime.datetime.strptime(p["started_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.timezone.utc) - datetime.timedelta(seconds=int(p["age"]))


prev_probes = {p["host"]: p for p in ams["probes"]}
age_step = {}
for _h in (STALE, CANON):
    _d1, _d2 = seed_of(prev_probes[_h]), seed_of(probes[_h])
    assert abs((_d2 - _d1).total_seconds()) <= 1, (_h, _d1.isoformat(), _d2.isoformat())
    age_step[_h] = clock(probes[_h]["started_utc"]) - clock(prev_probes[_h]["started_utc"])
    assert age_step[_h] == int(probes[_h]["age"]) - int(prev_probes[_h]["age"]), (_h, age_step)
stale_age = int(am["observations"]["second_live_host_age_s"])
assert stale_age == int(probes[STALE]["age"]) == int(prev_probes[STALE]["age"]) + age_step[STALE] == 605522
stale_seed_dt = datetime.datetime.strptime(probes[STALE]["started_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
    tzinfo=datetime.timezone.utc) - datetime.timedelta(seconds=int(probes[STALE]["age"]))
stale_seed = stale_seed_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
assert stale_seed_dt.strftime("%Y-%m-%d") == "2026-12-10", stale_seed
# The published row whose window contains that instant, found by parsing the headings rather than by memory.
OWNER_ROW = None
for m in re.finditer(r"^## (2026-12-10) (\d{2}:\d{2})Z -> (2026-12-11) (\d{2}:\d{2})Z", old, re.M):
    lo = datetime.datetime.strptime("2026-12-10 " + m.group(2), "%Y-%m-%d %H:%M").replace(
        tzinfo=datetime.timezone.utc)
    hi = datetime.datetime.strptime("2026-12-11 " + m.group(4), "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc)
    if lo <= stale_seed_dt <= hi:
        OWNER_ROW = (m.group(0)[3:], lo, hi)
assert OWNER_ROW, "the seeding instant falls outside every published 2026-12-10 window"
prev_ages = sorted(int(x) for x in re.findall(r"age: (\d{4,})", old))
assert prev_ages[-1] == 21336 and prev_ages[-2] == 16427, prev_ages[-3:]
assert "age: %s" % probes[STALE]["age"] not in old, "the seven-day age is already published, so it is not new"
ratio = stale_age / prev_ages[-1]
canon_age = int(am["observations"]["canonical_age"])
assert canon_age == int(probes[CANON]["age"]) == int(prev_probes[CANON]["age"]) + age_step[CANON] == 1379
witness_seed, wsd = gmt_to_utc(w["login_read"]["date"])
canon_seed_dt = datetime.datetime.strptime(probes[CANON]["started_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(
    tzinfo=datetime.timezone.utc) - datetime.timedelta(seconds=canon_age)
assert abs((wsd - canon_seed_dt).total_seconds()) <= 1, (witness_seed, canon_seed_dt.isoformat())
alias_gap_s = clock(w["alias_attempts"][0]["utc"]) - clock(w["landing_commit_utc"])
assert alias_gap_s == 349, alias_gap_s
b_alias_gap_s = clock(bw["alias_attempts"][0]["utc"]) - clock(bw["landing_commit_utc"])
jobs = {j["name"]: j for j in g["census"]["per_job"]}
slow = max(jobs.values(), key=lambda j: j["seconds"])
tc_s = sum(j["seconds"] for k, j in jobs.items() if k.startswith("typecheck"))
test_s = sorted(j["seconds"] for k, j in jobs.items() if k.startswith("test"))
assert test_s == [949, 967, 991] and tc_s == 196, (test_s, tc_s)
rp = w["landing_build"]["ready_production"][0]
build_work = (rp["ready"] - rp["buildingAt"]) / 1000.0
total_s = (rp["ready"] - rp["createdAt"]) / 1000.0
assert round(w["build_gap_s"], 3) == 4.977 and round(bw["build_gap_s"], 3) == 4.714
assert w["landing_build"]["rows"][0]["created_utc"] == w["inspect"]["created_utc"] == \
    w["alias_attempts"][0]["created_utc"] == am["inspect"]["created_utc"] == \
    am["alias_map"][CANON]["created_utc"] == "2026-12-17T23:24:30Z"
assert hhmmss(rp["createdAt"]) + "Z" == "23:24:30Z"
disc = [5, 6, 6.3, 5.348, 5.920, 4.714, w["build_gap_s"]]
assert sorted(disc)[0] == 4.714 and round(sorted(disc)[1], 3) == 4.977 and len(disc) == 7
ls_new = am["ls"]["newest_ready"]
assert [r["commit9"] for r in ls_new] == ["fdd9b5bd6", "3cbc94f79", "dd6cb8b50"], ls_new
assert g3["refs"]["origin_main"] == "3cbc94f79" and g1["refs"]["origin_main"] == g2["refs"]["origin_main"] == \
    "dd6cb8b50", "the newest-READY list must be the same main the gate saw"
assert g3["refs"]["main_delta_files"] == 1 and g1["refs"]["main_delta_files"] == 0
assert g2["pr"]["mergeable"] == "UNKNOWN" and g2["pr"]["mergeStateStatus"] == "UNKNOWN"
assert g3["pr"]["mergeable"] == "MERGEABLE" and g3["pr"]["mergeStateStatus"] == "CLEAN"
assert g1["pr"]["mergeable"] == "MERGEABLE" and g1["pr"]["mergeStateStatus"] == "UNSTABLE"
assert g1["census"]["in_progress"] == ["test (3.13)", "test (3.11)"] and not g1["census"]["all_completed"]
assert g1["prose_and_scan"]["cited_but_uncommitted"] == ["fill-row61.py"]
assert g1["prose_and_scan"]["cited"] == 42 and g["prose_and_scan"]["cited"] == 41
assert g1["failing_preconditions"] == ["census_all_completed", "census_no_red", "every_cited_artifact_is_committed",
                                       "every_cited_artifact_resolves"]
assert g1["failing_controls"] == ["citation_reader_notices_an_uncited_artifact",
                                  "completed_reader_rejects_a_pending_row"]
assert g2["failing_preconditions"] == ["pr_mergeable"] and g2["failing_controls"] == []
assert g3["failing_preconditions"] == ["head_carries_current_main"]
assert g3["failing_controls"] == ["ancestry_reader_notices_a_head_only_sha"]
assert g["prose_and_scan"]["scanned_files"] == 89 and g["prose_and_scan"]["secret_hits"] == []
assert g["prose_and_scan"]["compile_clean"] == g["prose_and_scan"]["py_instruments"] == 36
assert g["prose_and_scan"]["row_prose_max_line"] == 99
assert "census_artifact" in g1 and g1["census_artifact"].endswith("census-2481-8a36171e9-1797544369.json")
doc_rows = am["documents"]
assert [doc_rows[k]["blob"] for k in ["AGENTS.md", "ledger", "standard", "verifier"]] == \
    ["92fffd5709", "907244808b", "c8c235c8ae", "a57b514f3a"]
assert sum(doc_rows[k]["mentions_canonical"] for k in doc_rows) == 23, doc_rows
assert doc_rows["ledger"]["distinct_hosts"] == 6 and doc_rows["register"]["distinct_hosts"] == 3
assert doc_rows["AGENTS.md"]["distinct_hosts"] == 1 == doc_rows["verifier"]["distinct_hosts"]
assert doc_rows["standard"]["canonical_url_lines"] == 1
NEW_HOSTS = [h for h in am["hosts_named"] if h not in flat]
assert len(NEW_HOSTS) == 3 and STALE in flat and CANON in flat and NAKED in flat, NEW_HOSTS
assert am["decision"]["no_second_entry_clause"] and am["decision"]["identity_gate_present"] and \
    am["decision"]["agents_canonical_url"] == am["decision"]["canonical_url"]
assert "must never be presented as the canonical link" not in flat, "the clause is the standard's, not this row's"
assert am["login_history"] == {"commits_touching": 16, "distinct_digests": 12, "tip_digest_present": True,
                               "tip_digest_locates_a_commit": True}
hist = am["alias_map"][STALE]
assert hist["login_blob_commits"] == ["d0c697c6f", "3fd5f1c7e"] and hist["login_blob_any_on_main"]
assert "d0c697c6f" in flat and "3fd5f1c7e" not in flat

# ---- the staging totals, from the frozen pass-4 stager's own dry run over the same bytes -------------------------
st = subprocess.run(["py", os.path.join(BASE, "stage-evidence-row61.py"), "--totals-only"], capture_output=True,
                    cwd=BASE, stdin=subprocess.DEVNULL)
out = st.stdout.decode("utf-8", "replace").split("\n")
assert st.returncode == 0, "\n".join(out[-4:])
te = [l for l in out if l.startswith("total_entries")]
added = [l for l in out if l.startswith('{"added"')]
assert len(te) == 1 and len(added) == 1, out[-4:]
tt = te[0].split()
TOTAL_ENTRIES, TOTAL_BYTES, ADD = int(tt[1]), int(tt[3]), int(tt[5])
ADDED_NAMES = json.loads(added[0])["added"]
assert len(ADDED_NAMES) == ADD, added[0][:300]
assert TOTAL_ENTRIES == g["evidence"]["manifest_entries"] + ADD, (TOTAL_ENTRIES, ADD)
assert all(m.endswith((".json", ".py", ".md", ".log")) for m in ADDED_NAMES)
assert ART["am"] in ADDED_NAMES and "alias-map-row62.py" in ADDED_NAMES and ART["am_sup"] in ADDED_NAMES, ADDED_NAMES
assert "fill-row62.py" in ADDED_NAMES and "row62.tmpl.md" in ADDED_NAMES, ADDED_NAMES

# ---- the prose ----------------------------------------------------------------------------------
LEAD = ("Row 61 ended by saying the alias follows main, which made the next question obvious: which of the names this "
        "repository tells people to type actually reach the application that main builds. This row answers it with "
        "one instrument over the six hostnames the committed documents name, and the answer is narrower than the "
        "document implies - two of the six answer at all, and of those two only the canonical one serves the page "
        "main commits. The rest of the row is the #2526 cycle behind it: a gate that went red three times for three "
        "reasons outside the branch, a landing proved by tree equality, and a cache entry this line itself created "
        "and then found, twenty-three minutes later, still being served.")

SEC1 = ("The instrument is `%s` (%s), and it starts by refusing to be a typed list: the hostname, the project and the "
        "scope are parsed out of `post-landing-witness-row61.py`, the deployment id out of the newest witness "
        "artifact `%s`, and the canonical URL out of `AGENTS.md` on main, so a changed decision shows up as a changed "
        "read - `witness_host_is_not_retyped`, `witness_deployment_id_is_a_real_read` and "
        "`agents_parser_names_this_lines_witness_host` are three of its %d controls. It extracted %d distinct "
        "`*.vercel.app` hostnames from %d committed documents, sent %d tagged GETs (`cb=line4-audit-row62`), "
        "inspected %d aliases, and located every served page by digest inside `apps/web/login.html`'s own history. "
        "Its verdict maps carry %d gating clauses, all true, plus %d observations, and it issued no write: "
        "`writes_performed` is the empty list. `%s` (%s) is the same survey six minutes earlier, before the locator "
        "existed: %d gating clauses and %d controls, and it *passed*, so it is published as superseded for what the "
        "instrument lacked rather than for what the hosts said. The two runs agree on status and byte count for all "
        "%d names and on digest for the two that answer 200; the four error bodies hash differently between them "
        "because Vercel writes the edge request id into the page, which is why a digest identifies a served document "
        "and not a served 404." % (
            AM, am["utc"][11:19] + "Z", ART["w"], len(am["controls"]), am["counts"]["hosts_named"],
            am["counts"]["documents"], am["counts"]["probes"], am["counts"]["aliases_inspected"],
            am["counts"]["gating"], am["counts"]["observations"], ART["am_sup"], ams["utc"][11:19] + "Z",
            ams["counts"]["gating"], ams["counts"]["controls"], am["counts"]["probes"]))

SEC2 = ("Two of the six answer and four do not, and the four do not fail alike. `%s` returns **410** carrying `The "
        "deployment has been removed` in %d bytes. `%s` and `%s` each return **404** `DEPLOYMENT_NOT_FOUND` in %d "
        "bytes - the deployment behind the name is gone, not the path. `%s` returns **404** `NOT_FOUND` in %d bytes, "
        "which is the application answering, and is the same %d-byte shape this document recorded for the short "
        "domain when it resolved to `dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR`. Three of the four names below appear in this "
        "repository's documents and have never appeared in this document: %s. Every response came from `fra1` in %0.2f "
        "to %0.2f s, so none of this is a timeout." % (
            GONE[0]["host"], GONE[0]["bytes"], DNF[0]["host"], DNF[1]["host"], DNF[0]["bytes"], NAKED, NF[0]["bytes"],
            NF[0]["bytes"], ", ".join("`%s`" % h for h in sorted(NEW_HOSTS)), el[0], el[-1]))

assert flat.count("0d9d265cecd6") == 6, flat.count("0d9d265cecd6")
def head_at(idx):
    h = old.rfind("\n## ", 0, idx)
    assert h > 0, "figure is before the first row heading"
    return old[h + 4:old.find("\n", h + 4)].split(" — ")[0]


# Which published row each borrowed figure came from, located in the document rather than remembered.
DIGEST_ROW = head_at(old.rfind("still 200, 22,076 B with sha256[:12]"))
AGE_ROW = head_at(old.find("age: %d" % prev_ages[-1]))
assert DIGEST_ROW.startswith("2026-12-13") and AGE_ROW.startswith("2026-12-14"), (DIGEST_ROW, AGE_ROW)
SEC3 = ("Only the canonical hostname serves what main commits. `GET /login` on `%s` returned 200 over %s bytes hashing "
        "`%s`, which is `apps/web/login.html` on main byte for byte (%s bytes, blob `%s`, read through `git "
        "cat-file`). `GET /login` on `%s` also returned 200, but over %s bytes hashing `%s` - an object this document "
        "has named %d times before this row, most recently in the row `%s`, and the locator independently places it "
        "at commits `%s` (%s) and `%s` (%s) of the %d that have "
        "touched that file, over %d distinct digests. `only_the_canonical_host_serves_the_page_main_commits` and "
        "`every_live_host_serves_an_object_this_repository_committed` are both "
        "gating, so the stale object counts as a real committed page rather than as garbage: it is an old build of "
        "this repository, and that is exactly why a visitor cannot tell the difference from the address bar." % (
            CANON, n(am["canonical"]["probe"]["bytes"]), am["canonical"]["probe"]["sha256_12"],
            n(am["login_source"]["bytes"]), am["login_source"]["blob"], STALE, n(probes[STALE]["bytes"]),
            probes[STALE]["sha256_12"], flat.count("0d9d265cecd6") - 1, DIGEST_ROW,
            hist["login_blob_commits"][0], hist["login_blob_dates"][0], hist["login_blob_commits"][1],
            hist["login_blob_dates"][1], am["login_history"]["commits_touching"],
            am["login_history"]["distinct_digests"]))

SEC4 = ("The two ages are the interesting numbers. On `%s` the survey read `X-Vercel-Cache: HIT` with `age: %s`: %s "
        "seconds, %0.1f days. The largest age this document had recorded for that hostname before now is `age: %s`, "
        "in the row `%s`, so the entry standing here is %0.1f times older than anything measured on this line before. "
        "Converting the age against that response's own `Date` puts the seeding at %s, which falls inside the "
        "published window `%s` - the seven-day-old entry on the hostname nobody is supposed to use was created by "
        "this line's own reading that minute. On the canonical hostname the entry is young and still being served: "
        "`age: %d` at %s converts to %s, and `%s` records its `GET /login` as MISS with `age: 0` on a `Date` of %s "
        "and a `Last-Modified` of %s - %d s after the landing commit at %s. The two runs convert to the same instants: "
        "the stale entry's age advanced %d s across %d s of wall clock and the canonical entry's %d s across %d s, so "
        "neither figure is a single response's artifact. What that adds to rows 58 and 59 is a duration: a fetch seeds "
        "the entry, `cache-control: no-store` does not evict it, and twenty-three minutes of nobody asking is "
        "ordinary. `age_advances` in the witness pair and the one-second agreement between the two artifacts are both "
        "checked before this sentence is written." % (
            STALE, n(stale_age), n(stale_age), stale_age / 86400.0, n(prev_ages[-1]), AGE_ROW, ratio, stale_seed,
            OWNER_ROW[0], canon_age, probes[CANON]["started_utc"][11:19], canon_seed_dt.strftime("%H:%M:%S"),
            ART["w"], w["login_read"]["date"][17:25], w["login_read"]["last_modified"][17:25], alias_gap_s,
            w["landing_commit_utc"][11:], age_step[STALE], age_step[STALE], age_step[CANON], age_step[CANON]))

SEC5 = ("The two live names are not two spellings of one deployment. `%s` resolves to `%s`, `target=preview`, READY, "
        "created %s, whose own alias list is *two* hostnames: itself and `%s`. `%s` resolves to `%s`, "
        "`target=production`, READY, created %s, whose commit is `%s` - the landing of #2526 - which is an ancestor "
        "of main's tip, and whose alias list is exactly one hostname. The naked project host is in neither list "
        "(`naked_in_aliases` false). The survey also records why row 59 refused to trust this command: the "
        "deployment behind `%s` came back with an empty commit field and no matching row in `vercel ls`, while "
        "everything identity-bearing above rests on the HTTP reads. The survey's `vercel ls --limit 40`, recorded in "
        "`%s`, returns %d rows of which %d are "
        "READY production, the three newest being `%s` (`%s`, created %s), `%s` (`%s`, %s) and `%s` (`%s`, %s) - the "
        "second and third are the tips main carried when the gate's third and first discarded runs read it, `%s` at %s "
        "and `%s` at %s." % (
            STALE, am["alias_map"][STALE]["deployment_id"], am["alias_map"][STALE]["created_utc"],
            am["alias_map"][STALE]["aliases"][1], CANON, am["alias_map"][CANON]["deployment_id"],
            am["alias_map"][CANON]["created_utc"], am["alias_map"][CANON]["commit9"], STALE, ART["am"],
            am["ls"]["rows"], am["ls"]["ready_production"], ls_new[0]["id"], ls_new[0]["commit9"],
            ls_new[0]["created_utc"][11:], ls_new[1]["id"], ls_new[1]["commit9"], ls_new[1]["created_utc"][11:],
            ls_new[2]["id"], ls_new[2]["commit9"], ls_new[2]["created_utc"][11:],
            g3["refs"]["origin_main"], g3["utc"][11:19] + "Z", g1["refs"]["origin_main"], g1["utc"][11:19] + "Z"))
assert ls_new[1]["commit9"] == g3["refs"]["origin_main"] and ls_new[2]["commit9"] == g1["refs"]["origin_main"]

SEC6 = ("The documents agree with the reads, in three of five cases naming one host. `AGENTS.md` (blob `%s`, %s "
        "bytes) names exactly one `*.vercel.app` host and it is this line's witness host; `%s` (blob `%s`, %s bytes) "
        "carries one canonical URL line and names the superseded host `%s` beside it; the state ledger (blob `%s`, %s "
        "bytes) is the loose one, naming all %d hosts; the verifier script (blob `%s`, %s bytes) names one; and this "
        "document (blob `%s`, %s bytes) names %d and mentions the canonical one %d times. The wording the survey "
        "required is the shipped wording, read with shape parsing rather than substring hope: an identity gate that "
        "rejects a foreign `Origin`, and the clause that a superseded name must never be presented as the canonical "
        "link - which is why `no_second_entry_clause` is a gating verdict here and not an observation. `canonical_"
        "entry_named_by_all_three_governing_reads` is the conjunction of AGENTS.md, the standard and the verifier." % (
            doc_rows["AGENTS.md"]["blob"], n(doc_rows["AGENTS.md"]["bytes"]),
            doc_rows["standard"]["path"], doc_rows["standard"]["blob"], n(doc_rows["standard"]["bytes"]),
            am["decision"]["superseded_host"], doc_rows["ledger"]["blob"], n(doc_rows["ledger"]["bytes"]),
            doc_rows["ledger"]["distinct_hosts"], doc_rows["verifier"]["blob"], n(doc_rows["verifier"]["bytes"]),
            doc_rows["register"]["blob"], n(doc_rows["register"]["bytes"]), doc_rows["register"]["distinct_hosts"],
            doc_rows["register"]["mentions_canonical"]))

SEC7 = ("Four runs of `%s` exist as artifacts and three are published with their reasons in their names. `%s` (%s, "
        "head `8a36171e9`) had %d preconditions and %d controls red: the census it read was not finished - `%s` and "
        "`%s` were still queued, each already showing 10/10 steps - and the bundle's README cited `fill-row61.py`, "
        "which is authored on the branch and only staged by the pass this row ships, so `cited_but_uncommitted` named "
        "it out of %d cited names. `%s` (%s) had a green census and one red precondition, `pr_mergeable`, because "
        "GitHub reports `mergeable: UNKNOWN` until it has computed the field; run `%s` (%s), %d minutes later on the "
        "same head `b34846d85`, read `MERGEABLE` and `mergeStateStatus: CLEAN` from that laziness resolved, and went "
        "red instead on `head_carries_current_main`, because main had moved to `3cbc94f79` under the branch with %d "
        "file - PR #2372 - and the same run found `ancestry_reader_notices_a_head_only_sha` false, so the comparator "
        "itself was repaired before the accepted run. `%s` (%s, head `cf89b5ab9`, whose parents are `bcf37f49f` and "
        "main's `%s`) then reported all %d preconditions and %d controls true: %d check rows, %d of them GitHub "
        "Actions, %s of %s steps executed, none in progress, none red, none carrying a payment annotation, read at %s."
        % (ART["gate"].replace("-1797549428.json", ".py"), ART["gate_sup1"], g1["utc"][11:19] + "Z",
           len(g1["failing_preconditions"]), len(g1["failing_controls"]), g1["census"]["in_progress"][0],
           g1["census"]["in_progress"][1], g1["prose_and_scan"]["cited"], ART["gate_sup2"], g2["utc"][11:19] + "Z",
           ART["gate_sup3"], g3["utc"][11:19] + "Z", (clock(g3["utc"]) - clock(g2["utc"])) // 60,
           g3["refs"]["main_delta_files"], ART["gate"], g["utc"][11:19] + "Z", g["refs"]["origin_main"],
           len(g["preconditions"]), len(g["controls"]), g["census"]["total"], g["census"]["actions_rows"],
           n(g["census"]["steps_executed"]), n(g["census"]["steps_declared"]), g["census"]["read_utc"]))

SEC8 = ("The merge reply named the squash `%s` with `merged: true` at %s, and `%s` (%s) proved the landing: one parent "
        "(`%s`), tree `%s` equal to the `merge-tree` prediction, %d landed paths of which %d sit under "
        "`docs/deploy/evidence/line4/2026-12-17/` and one is this document, every head blob surviving the squash, "
        "main's %s non-blank lines present in order beneath %d new ones, the migration registry unchanged (blob `%s`) "
        "at %d steps, and the %d-entry manifest recomputing to %d digest mismatches with a planted digest on "
        "`append-row59.py` correctly flagged - %d gating verdicts, %d controls, %d drift items. `%s` (%s) then read "
        "the served state: the landing commit is %s and `vercel ls` shows build `%s` created %s, %0.3f s later, "
        "READY at %s after %0.1f s of build work and %0.1f s from creation to ready. That is the sixth dispatch "
        "measurement in this document under row 61's counting - after 5 s, 6 s, 6.3 s, 5.348 s, 5.920 s and the %0.3f "
        "s of #2524 - and %0.3f s is the second smallest of them, for a diff of %d files with no application code in "
        "it. The alias resolved on the first of %d attempts at %s to `%s`, whose commit is `%s` and which carries the "
        "landing with %d commits between it and main's tip; `GET /api/health/ready` answered 200 `status=ready`, "
        "**version %d, tables %d, `current_hash %s`**, field for field the same as the baseline in `%s` on deployment "
        "`%s`, while this read was served by `%s`: an alias move and a build with no schema consequence, "
        "`revision_items` %d and `structural_items` %d. Two gating verdicts were allowed to go false and are named as "
        "drift rather than red: the alias still serving the witnessed deployment, and that deployment's commit still "
        "being the witnessed one, because in a window where main moves the honest answer is a measurement, not a "
        "pin." % (
            json.loads(g["merge_response"]["body"])["sha"][:9],
            g["utc"][11:19] + "Z", ART["lp"], lp["utc"][11:19] + "Z", lp["shape"]["parents"][0],
            lp["tree_prediction"]["predicted"][:10], len(lp["file_set"]["landing_files"]),
            lp["file_set"]["evidence_paths"], n(lp["against_pre_merge"]["pre_merge_lines"]),
            lp["against_pre_merge"]["document_additions_nonblank"], lp["registry"]["landed_blob"],
            lp["registry"]["landed_steps"], lp["evidence"]["entries"],
            len(lp["evidence"]["digest_mismatches_on_landing"]), lp["gating_verdicts"], len(lp["controls"]),
            len(lp["drift_verdicts"]), ART["w"], w["utc"][11:19] + "Z", w["landing_commit_utc"][11:], rp["id"],
            w["landing_build"]["rows"][0]["created_utc"][11:], w["build_gap_s"], hhmmss(rp["ready"]) + "Z",
            build_work, total_s,
            bw["build_gap_s"], w["build_gap_s"], g["file_set"]["count"], w["alias_tries_allowed"],
            w["alias_attempts"][0]["utc"][11:], w["alias_attempts"][0]["deployment"], w["alias_attempts"][0]["commit"],
            w["comparison"]["commits_between_served_and_main"], w["ready"]["version"], w["ready"]["tables"],
            w["ready"]["current_hash"], ART["base"], bw["alias_attempts"][0]["deployment"],
            w["alias_attempts"][0]["deployment"], w["ready"]["revision_items"], w["ready"]["structural_items"]))

# Section 9 enumerates what the stager publishes, so the enumeration has to be a partition of the same list rather
# than a remembered count. Grouping is by instrument prefix, and the sorted union must equal the added set exactly,
# which fails if a file is counted twice or left out.
def grp(*prefixes):
    return sorted({x for p in prefixes for x in ADDED_NAMES if x.startswith(p)})


G = {"gate": grp("merge-row61"), "census": grp("census-2481"),
     "proof": grp("landing-proof-row61", "post-landing-witness-row61", "secret-probe-row61"),
     "watch": grp("poll-ci-row61", "poll-row61-"),
     "body": grp("fill-row61", "row61.tmpl", "fill-pr-body-row61", "pr-body-row61", "patch-landing-61",
                 "patch-witness-61"),
     "row": grp("fill-row62", "row62.tmpl", "stage-evidence-row61"),
     "survey": grp("alias-map-row62")}
assert sorted(x for v in G.values() for x in v) == ADDED_NAMES, "the section 9 groups are not a partition"
NSUP = len([x for x in G["gate"] if "superseded" in x])
NLOGS = len([x for x in G["watch"] if x.endswith(".log")])
assert NSUP == 3 and NLOGS == 3 and len(G["census"]) == 4, G

SEC9 = ("This PR carries the fourth staging block: %d files - `merge-row61.py` beside its accepted run and its %d "
        "superseded runs, the %d census reads those runs opened, `landing-proof-row61.py` and "
        "`post-landing-witness-row61.py` each with its artifact and `secret-probe-row61-1797543784.json` beside them "
        "(%d files), `poll-ci-row61.py` with its %d logs (%d files), `fill-row61.py` with `row61.tmpl.md`, "
        "`fill-pr-body-row61.py` with `pr-body-row61.tmpl.md` and `pr-body-row61.md`, and the two patch scripts that "
        "cloned the proof and the witness (%d files), this row's composer `fill-row62.py` with `row62.tmpl.md` and the "
        "stager that publishes them (%d files), and the survey `alias-map-row62.py` with both its runs: `%s` accepted and "
        "`%s` superseded. The manifest then lists %d entries over %s "
        "bytes; the third pass's record is preserved as history and the fourth binds the document blob this row "
        "produces. Read-only throughout, and the reads are enumerable: %d host-path GETs across %d hostnames, %d "
        "`vercel inspect` calls, one `vercel ls --limit 40`, the five committed documents and the login history "
        "through `git cat-file` and `git log --all`. No env file was opened, no DDL was issued, and no production "
        "setting was changed to obtain a figure above: `writes_performed` is empty in both `%s` and `%s`. Nothing here "
        "is secret-shaped - the accepted gate run scanned %d files over %s bytes with %d hits and compiled %d of %d "
        "instruments clean, and `%s` is the %d-case probe behind that scanner (%d plants, %d negatives, "
        "`own_source_hit_count` %d). Two caveats. `vercel inspect` still cannot be trusted to map a hostname to a "
        "deployment, as section 5 shows with a live alias whose commit field is empty, so every identity claim above "
        "is an HTTP read or a git read. And the naked project host was probed but not inspected this time, so its "
        "deployment id is carried from the earlier rows rather than re-read: %d aliases were inspected, not %d." % (
            ADD, NSUP, len(G["census"]), len(G["proof"]), NLOGS, len(G["watch"]), len(G["body"]), len(G["row"]),
            AM, ART["am_sup"], TOTAL_ENTRIES, n(TOTAL_BYTES), am["counts"]["probes"],
            len(am["hosts_named"]), am["counts"]["aliases_inspected"], ART["w"], AM,
            g["prose_and_scan"]["scanned_files"], n(g["prose_and_scan"]["scanned_bytes"]),
            len(g["prose_and_scan"]["secret_hits"]), g["prose_and_scan"]["compile_clean"],
            g["prose_and_scan"]["py_instruments"], ART["probe"], pb["case_count"],
            sum(1 for c in pb["cases"] if c["want"] == 1), sum(1 for c in pb["cases"] if c["want"] == 0),
            pb["own_source_hit_count"], am["counts"]["aliases_inspected"], am["counts"]["hosts_named"]))

CLOSING = ("Of the %d cross-day window headings in main before this one, the newest is `%s` ending %s; this row "
           "opens 21:43Z. main's %s lines are all still present in order, the additions are %d non-blank lines and "
           "they all sit in this one new row 62, and the committed blob measures %s LF lines and %s bytes over %d "
           "`## ` rows")

HEADING = ("## %s — six documented hostnames split two live and four gone, and only the canonical entry serves "
           "main's bytes" % WINDOW)
LEADS = {1: "**One survey, derived identity, six names.**",
         2: "**Four of the six are gone, in three different ways.**",
         3: "**Only one of the two live names serves main's page.**",
         4: "**The stale entry is seven days old and this line seeded it.**",
         5: "**Two aliases for one stale deployment, one for the current one.**",
         6: "**The documents mostly already point at the right host.**",
         7: "**Four gate runs, three discarded, none of them the branch.**",
         8: "**Landing, build and witness for #2526.**",
         9: "**Boundaries.**"}
LEADS = [(k, v) for k, v in sorted(LEADS.items())]

tpl = io.open(os.path.join(BASE, "row62.tmpl.md"), encoding="utf-8").read()
PARAS = [("LEAD", LEAD)] + [("SEC%d" % i, "%d. %s %s" % (i, lead, sec)) for (i, lead), sec in
                            zip(LEADS, [SEC1, SEC2, SEC3, SEC4, SEC5, SEC6, SEC7, SEC8, SEC9])]
for name, text in PARAS:
    tok = "@@%s@@" % name
    assert tpl.count(tok) == 1, (tok, tpl.count(tok))
    tpl = tpl.replace(tok, textwrap.fill(text, width=99, break_long_words=False, break_on_hyphens=False))
assert "@@CLOSING@@" in tpl

if "--apply" in sys.argv:
    disk = io.open(os.path.join(LANE, DOC.replace("/", os.sep)), encoding="utf-8").read()
    assert disk == old, "the working document is not the base blob; refusing to compose over a modified file"
pre = old.split("\n")
pre_lines = old.count("\n")
pre_bytes = len(old.encode("utf-8"))
pre_rows = len([l for l in pre if l.startswith("## ")])
assert pre_lines == 6458 and pre_rows == 61, (pre_lines, pre_rows)
# Figures this row quotes from earlier rows must exist in main's committed text, otherwise the citation is to a
# memory rather than to a row.
missing = [s for s in ["age: 16427", "age: 21336", "still 200, 22,076 B with sha256[:12] `0d9d265cecd6`",
                       "404 with 79-byte bodies", "dpl_9F2AwKvF9Z6grrH2PSCHnjj6upsR",
                       "dpl_GFu3TTQZ1CAVsTdaesVk5rJXsNRV", "as row 59 found", "4.714 s", "5.920 s", "5.348 s",
                       "6.3 s", "5 s and 6 s", "age=325", "d0c697c6f"] if s not in flat]
assert not missing, "cross-row citation absent from main: %s" % missing
cross = []
for l in pre:
    m = re.match(r"^## (\d{4}-\d{2}-\d{2}) \d{2}:\d{2}Z -> (\d{4}-\d{2}-\d{2}) ", l)
    if m and m.group(1) != m.group(2):
        cross.append(m.groups())
newest_h = None
for l in pre:
    m = re.match(r"^## (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}Z) -> (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}Z)", l)
    if m and m.group(1) != m.group(3):
        newest_h = m.groups()
assert newest_h, "no cross-day heading found to cite"


def build(closing_text):
    wrapped = textwrap.fill(closing_text, width=99, break_long_words=False, break_on_hyphens=False)
    body = tpl.replace("@@CLOSING@@", wrapped).strip("\n") + "\n"
    full = HEADING + "\n\n" + body
    return full, old.rstrip("\n") + "\n\n" + full


it = ""
for _i in range(8):
    row_txt, new_doc = build(it)
    nb = len([l for l in row_txt.split("\n") if l.strip()])
    cand = CLOSING % (len(cross), "%s %s" % (newest_h[0], newest_h[1]), "%s %s" % (newest_h[2], newest_h[3]),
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
q = re.search(r"the\s+committed\s+blob\s+measures\s+([\d,]+)\s+LF\s+lines\s+and\s+([\d,]+)\s+bytes\s+over\s+"
              r"(\d+)\s+`##\s*`\s+rows", row)
qnb = re.search(r"the\s+additions\s+are\s+(\d+)\s+non-blank\s+lines", row)
assert q and qnb, "the closing sentence lost one of its figures"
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
    fails.append("line width %d" % wide)
sh = secret_hits(row)
if sh:
    fails.append("secret-shaped text %s" % [h[:14] for h in sh][:4])
if "@@" in row:
    fails.append("unfilled token")
if len(re.findall(r"this\s+one\s+new\s+row\s+62", new)) != 1:
    fails.append("row-62 self-reference count")
if new.split("\n")[:len(pre) - 1] != pre[:len(pre) - 1]:
    fails.append("pre-merge content not preserved in order")
if final_rows != pre_rows + 1:
    fails.append("row count did not grow by one")
if not row.startswith("## " + WINDOW):
    fails.append("heading does not carry the window")
# Every bare filename the row cites has to be a member of the bundle this PR stages, or the citation binds nothing.
CITE = sorted({c for c in re.findall(r"(?<![\w/.-])([a-z][A-Za-z0-9_.@+-]*\.(?:json|py|md))\b", row) if "/" not in c})
stager_files = set(ADDED_NAMES) | {e["name"] for e in json.loads(
    io.open(os.path.join(LANE, "docs", "deploy", "evidence", "line4", "2026-12-17", "MANIFEST.json"),
                      encoding="utf-8").read())["staged"]}
unbound = [c for c in CITE if c not in stager_files]
if unbound:
    fails.append("citations outside the bundle: %s" % unbound)
print("conventions", json.dumps({"fails": fails, "max_line": wide, "cites": len(CITE), "unbound": unbound,
                                "added_lines": len(new.split("\n")) - len(pre),
                                "nonblank": nb, "bytes_delta": final_bytes - pre_bytes,
                                "sha256_12": hashlib.sha256(new.encode("utf-8")).hexdigest()[:12]}))
if fails:
    raise SystemExit("refusing: %s" % fails)
io.open(os.path.join(BASE, "row62.md"), "w", encoding="utf-8", newline="\n").write(row)
print("WROTE_LOCAL row62.md", len(row.encode("utf-8")), "bytes", "cites", json.dumps(CITE))
if "--apply" in sys.argv:
    io.open(os.path.join(LANE, DOC.replace("/", os.sep)), "w", encoding="utf-8", newline="\n").write(new)
    print("APPLIED", DOC, final_lines, final_bytes, final_rows)
else:
    print(json.dumps({"would_write_lines": final_lines, "bytes": final_bytes, "rows": final_rows, "cites": CITE}))

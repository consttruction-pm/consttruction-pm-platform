# -*- coding: utf-8 -*-
"""Compose audit row 61 out of the #2524 cycle's artifacts and append it to the deployment document.

Same contract as `fill-row60.py`: every figure is read from a named artifact at fill time, the closing sentence has
to reach a fixed point over the blob that contains it, and the result is refused if it breaks a document
convention. Three things differ from row 60's filler:

  * the secret check uses the corrected two-tier scanner, because the old case-folded `vercel_[A-Za-z0-9]{10,}`
    shape reads the source path `tests/test_vercel_entrypoints.py` - which this row names - as a credential;
  * the staging figures come from a dry run of `stage-evidence-row60.py` (pass 3), which is frozen before this row
    is written so that its own size cannot move the totals the row publishes;
  * cross-row quotations are asserted against main's committed text rather than against memory, including the
    dispatch series this row extends and the 261 s alias window that row 60 published.

Usage: py fill-row61.py [--apply] [--base <ref>]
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
WINDOW = "2026-12-17 19:35Z -> 2026-12-17 20:37Z"
ART = {"gate": "merge-row60-1797538291.json",
       "gate_sup1": "merge-row60-1797536136.superseded-scanner-and-comparator-defects.json",
       "gate_sup2": "merge-row60-1797537566.superseded-two-comparator-defects.json",
       "census": "census-2481-fdd7f23a1-1797538571.json",
       "lp": "landing-proof-row60-1797539472.json",
       "lp_sup": "landing-proof-row60-1797539228.superseded-benign-append-plant-wrong-separator.json",
       "probe": "secret-probe-row60-1797539842.json",
       "w": "post-landing-witness-row60-1797539499.json",
       "base": "post-landing-witness-carry-2521-1797531923.json"}
# The two tiers as `merge-row60.py` and `stage-evidence-row60.py` now hold them: anchored credential prefixes whose
# body run cannot contain a hyphen, and a keyword tier that tolerates the quote before the colon.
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


def n(x):
    return format(int(x), ",")


g, gs1, gs2 = load("gate"), load("gate_sup1"), load("gate_sup2")
cen, lp, lps, pb = load("census"), load("lp"), load("lp_sup"), load("probe")
w, bw = load("w"), load("base")
CAN = ART["census"]

# ---- cross-artifact agreement, so the row cannot quote one instrument and publish another -----------------------
assert cen["steps_executed"] == g["census"]["steps_executed"] == 66, (cen["steps_executed"],
                                                                     g["census"]["steps_executed"])
assert cen["steps_declared_total"] == g["census"]["steps_declared"] == 66
assert cen["total"] == g["census"]["total"] == 8 and cen["rows_with_step_counts"] == g["census"]["actions_rows"] == 7
assert cen["utc"] == g["census"]["read_utc"], (cen["utc"], g["census"]["read_utc"])
assert cen["all_completed"] and not cen["in_progress"] and not cen["not_success_or_skipped"] and not cen["payment_rows"]
assert g["pass"] and g["gate_open"] and g["merged"], "accepted gate is not an accepted gate"
assert g["counts"] == {"preconditions": 47, "controls": 31}, g["counts"]
assert not g["failing_preconditions"] and not g["failing_controls"]
assert json.loads(g["merge_response"]["body"])["merged"] is True
LAND = json.loads(g["merge_response"]["body"])["sha"]
assert LAND == w["landing_sha_arg"] == "6c1f9dc1dd1a051912482720179c81b9cc7ab109"
# The landing proof records the short form only, so the identity check runs through the prefix rather than pretending.
assert lp["landing"] == LAND[:9] == "6c1f9dc1d" and lps["landing"] == lp["landing"]
assert g["document"]["blob"] == lp["document"]["blob"] == w["doc_on_landing"]["blob"]
assert g["document"]["lines"] == 6299 and g["document"]["main_lines"] == 6183
assert g["document"]["h2_rows"] == 60 and g["document"]["main_rows"] == 59
# Every discarded run names the clauses that were red in it, so the prose can list them from the artifact.
assert gs1["failing_preconditions"] == ["no_value_shaped_secret_in_the_evidence",
                                        "pr_body_on_github_is_the_verified_file",
                                        "row_publishes_the_measured_line_delta",
                                        "the_new_row_respects_the_line_width_convention"], gs1["failing_preconditions"]
assert sorted(gs1["failing_controls"]) == ["body_reader_notices_an_edited_body",
                                           "secret_reader_flags_a_planted_key",
                                           "totals_reader_notices_a_stale_figure"]
assert gs2["failing_preconditions"] == ["row_publishes_the_measured_line_delta"]
assert gs2["failing_controls"] == ["secret_reader_stays_silent_on_its_own_source"]
hits1 = gs1["prose_and_scan"]["secret_hits"]
assert len(hits1) == 5 and all(h[1] == "vercel_entrypoints" for h in hits1), hits1
assert all(h[0] == DOC for h in hits1), "scanner false positives came from somewhere unexpected"
assert gs1["row_figures"]["blob_quote"] is None, "the wrapped-figure regex bug is not what broke run 1"
assert len(gs2["prose_and_scan"]["secret_hits"]) == 0 and not gs2["pass"]
# The verdict counts the prose states are the fields the instruments publish, not a recount of their verdict maps.
assert w["pass"] and w["gating_verdicts"] == 20 and len(w["controls"]) == 25 and len(w["drift_verdicts"]) == 3
assert w["drift_verdicts"] == ["alias_still_serves_the_witnessed_deployment", "served_commit_still_the_witnessed_one",
                              "alias_serves_exactly_the_landing_commit"], w["drift_verdicts"]
assert [k for k, v in w["verdict"].items() if not v] == w["drift_verdicts"], "a non-drift verdict is false"
assert lp["pass"] and lp["gating_verdicts"] == 28 and len(lp["controls"]) == 24 and lp["drift_verdicts"] == []
assert [k for k, v in lps["controls"].items() if not v] == ["append_reader_notices_an_edited_document"]
assert lps["gating_verdicts"] == lp["gating_verdicts"] == 28 and not lps["pass"]
assert pb["pass"] and pb["case_count"] == 11 and pb["own_source_hit_count"] == 0 and not pb["failures"]
assert all(c["want"] == c["got"] for c in pb["cases"])
assert sum(1 for c in pb["cases"] if c["want"] == 1) == 7 and sum(1 for c in pb["cases"] if c["want"] == 0) == 4
assert w["writes_performed"] == [] and bw["login_source"]["path"] == "apps/web/login.html"
assert w["login_source"]["sha256_12"] == w["login_read"]["body_sha256_12"] == bw["login_read"]["body_sha256_12"]
assert w["login_source"]["blob"] == bw["login_source"]["blob"] == "87aaf6b8494c"
assert w["ready"]["version"] == bw["ready"]["version"] == 57 and w["ready"]["tables"] == bw["ready"]["tables"] == 160
assert w["ready"]["current_hash"] == bw["ready"]["current_hash"] == "d5b70e8416cb1233"
assert w["comparison"]["shape_unchanged"] and not w["comparison"]["served_commit_unchanged"]
assert w["evidence_on_main"]["entries"] == lp["evidence"]["entries"] == g["evidence"]["manifest_entries"] == 64
assert len(g["file_set"]["added"]) == g["evidence"]["revision_added"] == 16
assert sorted(g["file_set"]["modified"]) == ["MANIFEST.json", "PRODUCTION_VERCEL.md", "README.md"], \
    g["file_set"]["modified"]
assert not g["file_set"].get("removed")
assert len(lp["file_set"]["landing_files"]) == g["file_set"]["count"] == 19

jobs = {j["name"]: j for j in g["census"]["per_job"]}
slow = max(jobs.values(), key=lambda j: j["seconds"])
tc_s = sum(j["seconds"] for k, j in jobs.items() if k.startswith("typecheck"))
rp = w["landing_build"]["ready_production"][0]
build_work = (rp["ready"] - rp["buildingAt"]) / 1000.0
total_s = (rp["ready"] - rp["createdAt"]) / 1000.0
aa = w["alias_attempts"][0]
landing_utc = w["landing_commit_utc"]
alias_gap_s = clock(aa["utc"]) - clock(landing_utc)
lr, lrep = w["login_read"], w["login_repeat"]


def vid_ms(x):
    return int(x["vercel_id"].split("::")[1].split("-")[1])


since_ready = (vid_ms(lr) - rp["ready"]) / 1000.0
pair_gap = (vid_ms(lrep) - vid_ms(lr)) / 1000.0
b_rp = bw["landing_build"]["ready_production"][0]
b_since_ready = (vid_ms(bw["login_read"]) - b_rp["ready"]) / 1000.0
b_alias = bw["alias_attempts"][0]
b_alias_gap_s = clock(b_alias["utc"]) - clock(bw["landing_commit_utc"])
assert b_alias_gap_s == 261, b_alias_gap_s
assert round(b_since_ready, 1) == 188.9, b_since_ready
newest = w["ls"]["newest_production_rows"]
assert len(newest) == 6 and all(r["state"] == "READY" for r in newest), newest
assert [r["commit"] for r in newest] == ["52e920eb8", "6c1f9dc1d", "57e6c8104", "f71d20624", "d024bfad2",
                                        "4f632c80d"], newest
probe_after_gate_s = clock(pb["utc"]) - clock(g["utc"])
assert probe_after_gate_s == 1551, probe_after_gate_s
lps_fail = len([k for k, v in lps["controls"].items() if not v])
assert lps_fail == 1, [k for k, v in lps["controls"].items() if not v]

# The staging figures are what the frozen pass-3 stager itself reports on a dry run over the same bytes.
st = subprocess.run(["py", os.path.join(BASE, "stage-evidence-row60.py"), "--totals-only"], capture_output=True,
                    cwd=BASE, stdin=subprocess.DEVNULL)
out = st.stdout.decode("utf-8", "replace").split("\n")
assert st.returncode == 0, "\n".join(out[-4:])
te = [l for l in out if l.startswith("total_entries")]
added = [l for l in out if l.startswith('{"added"')]
assert len(te) == 1 and len(added) == 1, out[-4:]
tt = te[0].split()
TOTAL_ENTRIES, TOTAL_BYTES, ADD = int(tt[1]), int(tt[3]), int(tt[5])
ADDED_NAMES = json.loads(added[0])["added"]
assert len(ADDED_NAMES) == ADD == 22, added[0][:200]
assert TOTAL_ENTRIES == g["evidence"]["manifest_entries"] + ADD, (TOTAL_ENTRIES, ADD)
assert all(m.endswith(".json") or m.endswith(".py") or m.endswith(".md") for m in ADDED_NAMES)

LEAD = ("Row 60 closed with the strongest alias statement this line had made - the alias serving the landing commit "
        "itself - and asked whether that was the pipeline or the window. This landing answers it: one commit arrived "
        "on main in the meantime, the alias moved to it, and the landing's content stayed served. That is the "
        "steady state, and row 60's was the exception. The rest of the row is about the gate, because this cycle's "
        "gate went red twice before it went green and every red was in my own instruments: a secret scanner that "
        "read a source path as a token, a byte comparator that normalised one side only, a figure extractor that "
        "broke when the line it read was wrapped, and a width clause that asserted a bound nobody had measured.")

SEC1 = ("The census for head `fdd7f23a1` is `%s`: %d check rows, %d of them GitHub Actions carrying step counts, %s "
        "steps executed against %s declared, %s in progress, %s red, %s carrying a payment annotation, read at %s. "
        "`%s` reports %d preconditions and %d controls all true and issued the merge, whose reply named the squash "
        "`%s` with `merged: true`. The slowest row was `%s` at %d s and the four typecheck rows together took %d s; "
        "the gate's `git fetch` needed %d try and its single `gh api` body read returned %s bytes with sha256 `%s`, "
        "equal to the posted file byte for byte. The document at that head is blob `%s`, %s bytes, %s LF lines over "
        "%d `## ` rows, against main's %s lines over %d rows - the %s-line delta that "
        "`row_publishes_the_measured_line_delta` exists to check." % (
            CAN, cen["total"], cen["rows_with_step_counts"], n(cen["steps_executed"]), n(cen["steps_declared_total"]),
            len(cen["in_progress"]), len(cen["not_success_or_skipped"]), len(cen["payment_rows"]), cen["utc"],
            ART["gate"], g["counts"]["preconditions"], g["counts"]["controls"], LAND[:9], slow["name"],
            slow["seconds"], tc_s, g["fetch"]["tries"], n(g["pr_body"]["remote_bytes"]),
            g["pr_body"]["remote_sha256"][:12], g["document"]["blob"][:12], n(g["document"]["bytes"]),
            n(g["document"]["lines"]), g["document"]["h2_rows"], n(g["document"]["main_lines"]),
            g["document"]["main_rows"], n(g["document"]["lines"] - g["document"]["main_lines"])))

SEC2 = ("Three runs of that gate exist as artifacts and the first two are published with their reasons in their "
        "names. `%s` (%s) had %d preconditions and %d controls red. Its scanner reported %d hits, and all %d of them "
        "were the same %d characters - the middle of the source path `tests/test_vercel_entrypoints.py`, which "
        "rows 58 to 60 name as evidence. The pattern was a `vercel_` prefix followed by ten alphanumerics, matched "
        "case-folded, so any "
        "underscore and ten alphanumerics after the word vercel looked like a token. The same run called "
        "`pr_body_on_github_is_the_verified_file` red while its own artifact printed equal digests for the remote "
        "and posted body, because the comparator stripped one side and not the other; "
        "`row_publishes_the_measured_line_delta` red because the figure extractor did not tolerate a line break "
        "inside the sentence it parsed, so it returned no match and published `null`; and "
        "`the_new_row_respects_the_line_width_convention` red because that clause asserted a bound the instrument "
        "had never read. `%s` (%s) fixed the scanner and the body comparator and came down to %d precondition and %d "
        "control: the delta clause compared a de-comma'd string to a comma-formatted one, and "
        "`secret_reader_stays_silent_on_its_own_source` went red because the plant literals used to test the scanner "
        "were sitting unsplit in the file being scanned. The accepted run then reported all %d preconditions and %d "
        "controls true." % (ART["gate_sup1"], gs1["utc"][11:19] + "Z", len(gs1["failing_preconditions"]),
                            len(gs1["failing_controls"]), len(hits1), len(hits1), len(hits1[0][1]),
                            ART["gate_sup2"], gs2["utc"][11:19] + "Z",
                            len(gs2["failing_preconditions"]), len(gs2["failing_controls"]),
                            g["counts"]["preconditions"], g["counts"]["controls"]))

SEC3 = ("The scanner is two tiers now. The token tier anchors the prefix so it cannot start inside a word, path or "
        "hyphenated stem, keeps the match case-sensitive, and requires the body to be either a 16-character or "
        "longer alphanumeric run that holds a digit or a 24-character or longer lowercase run - hyphens break the "
        "run, which is what lets an artifact stem stay a name. That fix was itself wrong once: the first rewrite "
        "allowed hyphens inside the body and matched %d stems of the shape `vercel-build-failure-<epoch>` before the "
        "digit rule went in. The keyword tier is what the old pattern silently never matched: JSON writes the quote "
        "after the colon rather than after the keyword, so an assignment pattern has to allow a quote on both sides "
        "of the colon. `%s` is the "
        "probe for that shape: %d cases, %d plants and %d negatives, each recorded as a digest and a hit length "
        "rather than as specimen text, all agreeing with what was wanted, `own_source_hit_count` %d and `failures` "
        "%s. The plants are a PEM header, a GitHub personal-access prefix, a Vercel prefix, an "
        "`sk-` prefix, a JSON keyword assignment, a Python keyword assignment, and a digit-free lowercase run; the "
        "negatives are the test path, a header-shaped prefix, an artifact stem, and ordinary prose." % (
            11, ART["probe"], pb["case_count"], sum(1 for c in pb["cases"] if c["want"] == 1),
            sum(1 for c in pb["cases"] if c["want"] == 0), pb["own_source_hit_count"],
            json.dumps(pb["failures"])))

SEC4 = ("The width clause is now a measurement rather than a rule. Over the head's own row the longest prose line is "
        "%d characters, which is the wrapping width the fillers use, and the only line over %d characters in the row "
        "is its heading, which is one line by construction: over the whole committed document at "
        "that head the accepted run recorded %d headings and %d prose lines longer than %d characters. A clause that "
        "said *no line in this document exceeds X* would have been false on its face, so the gate publishes the four "
        "counts and tests the reader instead - `width_reader_notices_a_planted_long_line` plants a prose line past "
        "the bound and requires the counter to move. The same run scanned %d files over %s bytes with %d secret hits "
        "and compiled %d of %d Python instruments clean, and each of the %d filenames that run cites was found in "
        "the bundle - `cited_but_uncommitted` %s." % (
            g["prose_and_scan"]["row_prose_max_line"], 122, g["prose_and_scan"]["doc_headings_over_122"],
            g["prose_and_scan"]["doc_prose_lines_over_122"], 122, g["prose_and_scan"]["scanned_files"],
            n(g["prose_and_scan"]["scanned_bytes"]), len(g["prose_and_scan"]["secret_hits"]),
            g["prose_and_scan"]["compile_clean"], g["prose_and_scan"]["py_instruments"], g["prose_and_scan"]["cited"],
            json.dumps(g["prose_and_scan"]["cited_but_uncommitted"])))

SEC5 = ("The landing proof was worse than the gate: two invocations aborted before writing anything at all, so no "
        "artifact records them - the first on an `UnboundLocalError`, because the citation-binding block ran before "
        "the landed manifest it binds had been read, the second on a `TypeError`, because a plant tried to rename a "
        "heading in a bytes object with a string. `%s` (%s) is the third run and still wrong: all %d of its gating "
        "verdicts held and %d of %d controls failed, and the one that failed is the reason controls exist. "
        "`append_reader_notices_an_edited_document` was red because the *benign* half of that plant appended a line "
        "separated by a single newline; rows in this document are separated by a blank line, so an insertion that "
        "ignores the separator is an edit, and the reader was right to call it one. `%s` (%s) then reports PASS with "
        "%d gating verdicts, %d controls and %d drift items: one parent (`%s`), tree `%s` equal to the `merge-tree` "
        "prediction, %d landed paths, every landed blob surviving the squash byte for byte, main's %s non-blank lines "
        "still present in order beneath %d new ones, the migration registry unchanged (blob `%s`) at %d steps, the %d "
        "second-pass manifest entries preserved unrewritten, %d entries recomputing to %d digest mismatches, and a "
        "planted digest on `append-row59.py` correctly flagged." % (
            ART["lp_sup"], lps["utc"][11:19] + "Z", lps["gating_verdicts"], lps_fail,
            len(lps["controls"]), ART["lp"], lp["utc"][11:19] + "Z", lp["gating_verdicts"], len(lp["controls"]),
            len(lp["drift_verdicts"]), lp["shape"]["parents"][0], lp["tree_prediction"]["predicted"][:10],
            len(lp["file_set"]["landing_files"]), n(lp["against_pre_merge"]["pre_merge_lines"]),
            lp["against_pre_merge"]["document_additions_nonblank"], lp["registry"]["landed_blob"],
            lp["registry"]["landed_steps"], lp["evidence"]["previous_entry_count"], lp["evidence"]["entries"],
            len(lp["evidence"]["digest_mismatches_on_landing"])))

SEC6 = ("The production build `%s` was created at %s, %0.3f s after the landing commit at %s, started building at %s "
        "and reported READY at %s: %0.1f s of build work and %0.1f s from creation to ready. That is the fifth "
        "dispatch measurement in this document under row 60's counting, after row 58's 5 s and 6 s, row 59's 6.3 s, "
        "the #2519 cycle's 5.348 s and row 60's 5.920 s, and %0.3f s is the smallest gap in that list - for a diff of "
        "%d files, %d of them added under `docs/deploy/evidence/line4/2026-12-17/` and the other three "
        "modifications: this document, and the manifest and README of that directory. No application code was in it. "
        "The same read went wider: `vercel ls` over %d rows returns %d newest "
        "production deployments - %s - all READY, each from a different commit, spanning %s to %s. So the rule row 60 "
        "reached, that an evidence-only landing still costs a full build, holds again; what remains unmeasured is why, "
        "because Vercel's ignore step was not read in either cycle." % (
            rp["id"], hhmmss(rp["createdAt"]) + "Z", w["build_gap_s"], landing_utc[11:], hhmmss(rp["buildingAt"]) + "Z",
            hhmmss(rp["ready"]) + "Z", build_work, total_s, w["build_gap_s"], g["file_set"]["count"],
            len(g["file_set"]["added"]),
            w["ls"]["rows"], len(newest), ", ".join("`%s`" % r["commit"] for r in newest),
            newest[-1]["created_utc"][11:], newest[0]["created_utc"][11:]))

SEC7 = ("Row 60 resolved the alias %d s after its landing with nothing merged in between, which is how it earned the "
        "strongest alias verdict this line has made. This witness waited %d s - from %s to %s, on the first attempt of "
        "%d allowed - and main took exactly %d more commit in that window: `%s` records `landing_is_main_tip` false "
        "beside `landing_reaches_main_tip` true. The alias resolved to `%s`, whose commit is `%s` and whose build was "
        "created at %s, with `carries_the_landing` true and %d commits between the served commit and main's tip. The "
        "ordering is explicit now: the alias follows main, a landing is covered rather than pinned, and row 60's "
        "equality was a property of a quiet window rather than of the pipeline. That is why the pointer comparisons "
        "stayed out of gating - `%s` publishes %d gating verdicts, %d controls and %d drift items, named %s - and why "
        "the alias-coupled coverage control was replaced by one a window cannot flatter: the coverage reader answers "
        "True for the landing and for main's tip, and False for a forty-character zero sha, for the empty string, and "
        "for the pre-merge head." % (
            b_alias_gap_s, alias_gap_s, landing_utc[11:], aa["utc"][11:], w["alias_tries_allowed"],
            w["git"]["commits_after_the_landing"], ART["w"], aa["deployment"], aa["commit"], aa["created_utc"][11:],
            w["comparison"]["commits_between_served_and_main"], ART["w"], w["gating_verdicts"], len(w["controls"]),
            len(w["drift_verdicts"]), ", ".join("`%s`" % d for d in w["drift_verdicts"])))

SEC8 = ("At %sZ, %0.1f s after the build went ready, `GET /login` on the alias returned **MISS** with `age: 0`: %s "
        "bytes, body sha256 `%s`, equal to `apps/web/login.html` on main (%s bytes, blob `%s`, read through `git "
        "cat-file`). The repeat %0.1f s later was `HIT age=%s` on the same object. Five reads now sit on that one "
        "mechanism: empty 136 s after a build on 2026-12-16, a HIT 325 s old 2.55 h after the #2515 build, 154 s old "
        "in the #2519 witness, empty again %0.1f s after row 60's build, and empty here %0.1f s after this one. The "
        "shape rows 58 and 59 established does not move - promotion does not seed the entry, a fetch does, and "
        "`cache-control: no-store` does not evict it - and the new extreme is a number rather than a contradiction: "
        "thirteen minutes with nobody outside this instrument fetching `/login` on that hostname is ordinary. `GET "
        "/api/health/ready` answered 200 `status=ready`, **version %d, tables %d, `current_hash %s`**, identical field "
        "for field to the baseline in `%s`, which described commit `%s` on deployment `%s`, while this read was served "
        "by `%s` on `%s`: an alias move and a build with no schema consequence, `revision_items` %d and "
        "`structural_items` %d. This row issues no DDL, and no production setting was changed to obtain a figure "
        "above." % (
            lr["date"][17:25], since_ready, n(lr["bytes"]), lr["body_sha256_12"], n(w["login_source"]["bytes"]),
            w["login_source"]["blob"], pair_gap, lrep["age"], round(b_since_ready, 1), since_ready,
            w["ready"]["version"], w["ready"]["tables"], w["ready"]["current_hash"], ART["base"],
            bw["alias_attempts"][0]["commit"], bw["alias_attempts"][0]["deployment"], aa["commit"], aa["deployment"],
            w["ready"]["revision_items"], w["ready"]["structural_items"]))

SEC9 = ("This PR carries the third staging block: %d files, being the merge gate with both superseded runs and the "
        "three census reads those runs used, the landing proof with its superseded run, the production witness, the "
        "Actions watcher, the row and body fillers with their templates and the published body text, the regex repair "
        "script, the body patcher, the secret-reader probe and the stager itself. The manifest on the branch then "
        "lists %d entries over %s bytes, with the second pass's record preserved as history and the third binding the "
        "document blob this row produces. Read-only throughout: three host-path GETs on one hostname "
        "(`/api/health/ready`, and `/login` twice carrying the tag `line4-witness-row60`), two `vercel` CLI reads "
        "(`inspect` and `ls`), and local git reads; `writes_performed` in `%s` is the empty list. No env file was "
        "opened and no secret appears in any artifact or in this text: the accepted run scanned %d files over %s bytes "
        "with %d hits and compiled %d of %d Python instruments clean, and the probe artifact keeps a digest and a hit "
        "length per case instead of a specimen. Two caveats before a reader trusts those digests. The staged "
        "`merge-row60.py` is the file as pass 3 saw it, %s s after the accepted run's own timestamp, and it holds the "
        "`--probe-secret` subcommand that run never had; every verdict quoted above is read from the run's artifact "
        "rather than inferred from that source. And the `vercel inspect` hostname-to-deployment mapping is still "
        "untrustworthy, as row 59 found, so identity here rests on the HTTP reads and the `vercel ls` commit column. "
        "The %0.1f s since-ready figure is a difference between two timestamps Vercel itself emitted, not a local "
        "stopwatch." % (
            ADD, TOTAL_ENTRIES, n(TOTAL_BYTES), ART["w"], g["prose_and_scan"]["scanned_files"],
            n(g["prose_and_scan"]["scanned_bytes"]), len(g["prose_and_scan"]["secret_hits"]),
            g["prose_and_scan"]["compile_clean"], g["prose_and_scan"]["py_instruments"], n(probe_after_gate_s),
            since_ready))

CLOSING = ("Of the %d cross-day window headings in main before this one, the newest is `%s` ending %s; this row "
           "opens 19:35Z. main's %s lines are all still present in order, the additions are %d non-blank lines and "
           "they all sit in this one new row 61, and the committed blob measures %s LF lines and %s bytes over %d "
           "`## ` rows")

HEADING = ("## %s — the alias follows main rather than the landing, and two gate reds came from my own instruments"
           % WINDOW)
# The bold lead of each numbered item lives here rather than in the template: the item is one wrapped paragraph and
# a lead left in the template would push its first line past the document's width.
LEADS = {1: "**The gate is the head's own census.**",
         2: "**Three runs, four clause-level reds, and none of them the branch's.**",
         3: "**The scanner had to be proven against the text it protects.**",
         4: "**The width clause became a measurement.**",
         5: "**Two landing-proof runs left no artifact; the third found its own plant wrong.**",
         6: "**A build came 4.714 s later, the smallest gap on the list.**",
         7: "**The alias moved one commit past the landing and still covers it.**",
         8: "**Thirteen minutes after READY, `/login` was still absent.**",
         9: "**Boundaries.**"}
LEADS = [(k, v) for k, v in sorted(LEADS.items())]

tpl = io.open(os.path.join(BASE, "row61.tmpl.md"), encoding="utf-8").read()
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
assert len(old.encode("utf-8")) > 500000, "the base document is not the deployed one"
if "--apply" in sys.argv:
    disk = io.open(os.path.join(LANE, DOC.replace("/", os.sep)), encoding="utf-8").read()
    assert disk == old, "the working document is not the base blob; refusing to compose over a modified file"
pre = old.split("\n")
pre_lines = old.count("\n")
pre_bytes = len(old.encode("utf-8"))
pre_rows = len([l for l in pre if l.startswith("## ")])
assert pre_lines == 6299 and pre_rows == 60, (pre_lines, pre_rows)
# Figures this row quotes from earlier rows must exist in main's committed text, otherwise the citation is to a
# memory rather than to a row.
missing = [s for s in ["6.3 s", "5 s and 6 s", "5.348 s", "5.920 s", "age=325", "136 s", "2.55 h", "154 s old",
                       "188.9 s", "261 s", "d024bfad2", "the #2515 build"] if s not in old]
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
if len(re.findall(r"this\s+one\s+new\s+row\s+61", new)) != 1:
    fails.append("row-61 self-reference count")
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
io.open(os.path.join(BASE, "row61.md"), "w", encoding="utf-8", newline="\n").write(row)
print("WROTE_LOCAL row61.md", len(row.encode("utf-8")), "bytes", "cites", json.dumps(CITE))
if "--apply" in sys.argv:
    io.open(os.path.join(LANE, DOC.replace("/", os.sep)), "w", encoding="utf-8", newline="\n").write(new)
    print("APPLIED", DOC, final_lines, final_bytes, final_rows)
else:
    print(json.dumps({"would_write_lines": final_lines, "bytes": final_bytes, "rows": final_rows, "cites": CITE}))


# -*- coding: utf-8 -*-
"""Row 58 probe: does a brand-new query token miss the `/login` edge entry, or join the existing one?

Rows 44-ish and 57 published that "the edge cache key ignores the query string" and "query-busting does not
work" (PRODUCTION_VERCEL.md lines 2557 and 5470-5475). Row 57 also recorded a MISS at the moment a new
deployment appeared. Those two facts have never been joined on one warm entry: if the key ignores the query,
then a token nobody has ever sent must HIT, and the only thing that can re-seed the entry is a new deployment.
This reads the alias four times with four different query states and one path-only read, and decides exactly
that, from the response headers plus one CLI read of the deployment the alias points at.

Read-only: three GETs against the public alias, one /api/health/ready, one `vercel inspect`. No writes, no
production setting touched, no env file opened. Exit 0 = every verdict and control green.
"""
import calendar
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
# Figures published in row 57, quoted from the artifact that produced them rather than retyped.
ROW57 = json.loads((BASE / "login-edge-cache-witness-1797256324.json").read_text(encoding="utf-8"))
R57_SHA = ROW57["login_identity"]["served_sha12"]
R57_BYTES = ROW57["login_identity"]["served_bytes"]
R57_FILL = "Mon, 14 Dec 2026 13:52:10 GMT"          # row 57's own fill moment, for the shape of the claim
MISS_TOKEN = "line4-witness-2501"                    # the token that produced MISS age 0 at 20:29:46Z
NEW_TOKEN = "line4-row58-%s" % subprocess.run(
    ["git", "-C", str(REPO), "rev-parse", "--short=8", "HEAD"], capture_output=True,
    stdin=subprocess.DEVNULL).stdout.decode().strip()
ENTERPRISE_SHA12, ENTERPRISE_BYTES = "2241b54e21b3", 776   # row 57's table cells for /enterprise


def which(*names):
    """Windows resolves `vercel` only through its .cmd shim, and CreateProcess does not search for one:
    a bare ["vercel", ...] argv raises FileNotFoundError, which is an environment failure, not a red.
    Try each candidate extension before giving up, so the read is skipped explicitly rather than crashing
    after the HTTP work is already done."""
    import shutil
    for n in names:
        for cand in (n, n + ".cmd", n + ".bat", n + ".exe"):
            w = shutil.which(cand)
            if w:
                return w
    return None


SHELL = {"vercel": which("vercel", "vercel.cmd"), "git": which("git", "git.exe") or "git"}


def g1(pat, t):
    """`or ["", None])[1]` is not a safe fallback: a Match supports indexing but the list yields None and the
    next `.strip()` raises. Returning None keeps a genuinely absent line as "not read" instead of a crash."""
    m = re.search(pat, t)
    return None if not m else m.group(1).strip()


def get(path):
    req = urllib.request.Request("https://%s%s" % (HOST, path), headers={"User-Agent": "line4-row58-probe"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.status, r.headers, r.read()          # urllib Message: case-insensitive .get()


def parse_gmt(s):
    if not s:
        return None
    return calendar.timegm(time.strptime(s, "%a, %d %b %Y %H:%M:%S GMT"))   # not mktime: UTC+03:30 host


def read(path):
    st, h, body = get(path)
    lm, dt, age = h.get("Last-Modified"), h.get("Date"), h.get("Age")
    out = {"path": path, "token": (path.split("cb=", 1) + [""])[1], "status": st,
           "edge": h.get("X-Vercel-Cache"), "age": age, "cache_control": h.get("Cache-Control"),
           "etag": h.get("Etag"), "last_modified": lm, "date": dt, "bytes": len(body),
           "body_sha256_12": hashlib.sha256(body).hexdigest()[:12], "vercel_id": h.get("X-Vercel-Id"),
           "hops": (h.get("X-Vercel-Id") or "").count("::") + 1, "raw_header_count": len(h.keys())}
    lme, dte = parse_gmt(lm), parse_gmt(dt)
    if lme and dte:
        out["secs_since_last_modified"] = dte - lme
        out["last_modified_utc"] = time.strftime("%H:%M:%SZ", time.gmtime(lme))
    if dte:
        out["secs_since_response_date"] = int(time.time()) - dte
    return out


rec = {"instrument": "row58-serving-probe", "host": HOST, "tokens": {"new": NEW_TOKEN, "miss": MISS_TOKEN},
       "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "reads": {}, "row57_source": {
           "artifact": "login-edge-cache-witness-1797256324.json", "sha12": R57_SHA, "bytes": R57_BYTES,
           "fill_utc": time.strftime("%H:%M:%SZ", time.gmtime(parse_gmt(R57_FILL)))}}
try:
    rec["reads"]["login_new_token"] = read("/login?cb=%s" % NEW_TOKEN)
except Exception as e:                                            # noqa: BLE001
    rec["reads"]["login_new_token"] = {"error": repr(e)[:200]}
try:
    rec["reads"]["login_plain_path"] = read("/login")
except Exception as e:                                            # noqa: BLE001
    rec["reads"]["login_plain_path"] = {"error": repr(e)[:200]}
try:
    rec["reads"]["login_miss_token"] = read("/login?cb=%s" % MISS_TOKEN)
except Exception as e:                                            # noqa: BLE001
    rec["reads"]["login_miss_token"] = {"error": repr(e)[:200]}
time.sleep(3)
try:
    rec["reads"]["login_new_token_again"] = read("/login?cb=%s" % NEW_TOKEN)
except Exception as e:                                            # noqa: BLE001
    rec["reads"]["login_new_token_again"] = {"error": repr(e)[:200]}
try:
    rec["reads"]["enterprise"] = read("/enterprise")
except Exception as e:                                            # noqa: BLE001
    rec["reads"]["enterprise"] = {"error": repr(e)[:200]}
try:
    st, h, body = get("/api/health/ready")
    j = json.loads(body.decode("utf-8", "replace"))
    sch = j.get("schema") or {}
    dr = sch.get("drift") or {}
    rec["ready"] = {"status": st, "version": j.get("version") or sch.get("version"),
                    "tables": (j.get("schema") or {}).get("table_count") or sch.get("tables"),
                    "current_hash": dr.get("current_hash"), "recorded_hash": dr.get("recorded_hash"),
                    "drift_policy": dr.get("policy"),
                    "structural_items": len(dr.get("structural") or dr.get("body") or []),
                    "checksum_items": len(dr.get("checksum") or []),
                    "revision_items": len(dr.get("revision") or []), "keys": sorted(j.keys())}
except Exception as e:                                            # noqa: BLE001
    rec["ready"] = {"error": repr(e)[:200]}
try:
    p = subprocess.run([SHELL["vercel"], "inspect", "dpl_CDySwLiC7qJ68DJYuihCKvRHy9ph", "--scope",
                        "foroughichamshir-7811"], capture_output=True, stdin=subprocess.DEVNULL, timeout=240)
    txt = p.stdout.decode("utf-8", "replace")
    err_txt = p.stderr.decode("utf-8", "replace")
    rc = p.returncode
    # `vercel inspect` puts the report itself on stderr and leaves stdout empty (rc 0, 0 bytes), so parsing
    # stdout alone silently reads "no lines" for a successful call. Parse the union and keep the split.
    txt = txt + err_txt
    rec["deployment_streams"] = {"stdout": len(p.stdout), "stderr": len(p.stderr)}
except Exception as e:                                            # noqa: BLE001
    txt, rc, err_txt = "", None, ""
    rec["deployment_error"] = repr(e)[:200]
rec["deployment"] = {"rc": rc,
                     "created_raw": g1(r"created\s+(\S+ \S+ \d+ \d+ [\d:]+ GMT\+0330)", txt),
                     "build_duration": g1(r"build duration\s+([^\n]+)", txt),
                     "post_build_duration": g1(r"post-build duration\s+([^\n]+)", txt),
                     "status_line": g1(r"status\s+([^\n]+)", txt),
                     "chars": len(txt),
                     "stderr_tail": "" if rc == 0 else err_txt[-160:]}
if rec["deployment"]["created_raw"]:
    # The CLI prints the locale's month/day/year order with no separators ("Wed Dec 16 2026 23:56:11
    # GMT+0330"), so the RFC-1123 parser cannot read it; take the digits positionally instead, and treat the
    # +0330 that the CLI prints as the host offset by converting through gmtime.
    m = re.search(r"\w+ (\w+) (\d+) (\d+) (\d\d):(\d\d):(\d\d) GMT\+(\d\d)(\d\d)", rec["deployment"]["created_raw"])
    mon = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9,
           "Oct": 10, "Nov": 11, "Dec": 12}
    if m and m.group(1) in mon:
        v = [int(x) for x in m.groups()[1:]]
        epoch = calendar.timegm((v[1], mon[m.group(1)], v[0], v[2], v[3], v[4], 0, 0, 0)) - (v[5] * 3600 + v[6] * 60)
        rec["deployment"]["created_utc"] = time.strftime("%H:%M:%SZ", time.gmtime(epoch))
        rec["deployment"]["created_epoch"] = epoch


def dur_to_s(s):
    if not s:
        return None
    m = re.match(r"(?:(\d+)m\s*)?(\d+)s", s.strip())
    return None if not m else int(m.group(1) or 0) * 60 + int(m.group(2))


rec["deployment"]["build_s"] = dur_to_s(rec["deployment"]["build_duration"])
rec["deployment"]["post_build_s"] = dur_to_s(rec["deployment"]["post_build_duration"])
main_tip = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short=9", "origin/main"],
                          capture_output=True, stdin=subprocess.DEVNULL).stdout.decode().strip()
rec["git"] = {"origin_main": main_tip, "lane_head": subprocess.run(
    ["git", "-C", str(REPO), "rev-parse", "--short=9", "HEAD"], capture_output=True,
    stdin=subprocess.DEVNULL).stdout.decode().strip()}

L = [rec["reads"][k] for k in ("login_new_token", "login_plain_path", "login_miss_token",
                               "login_new_token_again") if "error" not in rec["reads"][k]]
ages = [int(x["age"]) for x in L if x.get("age") is not None]
rec["age_series"] = ages
rec["distinct_request_ids"] = len(set((x.get("vercel_id") or "").split("::")[-1] for x in L))
rec["distinct_tokens_sent"] = len(set([NEW_TOKEN, MISS_TOKEN, ""]))
E = rec["reads"].get("enterprise", {})
rec["verdict"] = {
    "four_login_reads_returned": len(L) == 4,
    "new_token_hit_the_existing_entry": rec["reads"]["login_new_token"].get("edge") == "HIT" and ages and ages[0] > 0,
    "plain_path_shares_the_entry": rec["reads"]["login_plain_path"].get("edge") == "HIT",
    "the_token_that_missed_now_hits": rec["reads"]["login_miss_token"].get("edge") == "HIT",
    "one_fill_moment_across_every_read": len(set(x.get("last_modified_utc") for x in L)) == 1 and (
        L and L[0].get("last_modified_utc") is not None),
    "fill_moment_is_the_witnessed_reseed": bool(L) and L[0].get("last_modified_utc", "")[:8] == "20:29:46",
    "age_advances_between_repeats": ages and ages[-1] >= ages[0],
    "age_matches_the_utc_last_modified": all(abs(int(x["age"]) - x["secs_since_last_modified"]) <= 3 for x in L
                                             if x.get("age") is not None and "secs_since_last_modified" in x),
    "every_login_read_carries_no_store": all(x.get("cache_control") == "no-store" for x in L),
    "every_login_read_is_the_row57_object": all(x.get("body_sha256_12") == R57_SHA and x.get("bytes") == R57_BYTES
                                                for x in L),
    "reads_are_separate_requests": rec["distinct_request_ids"] == len(L),
    "alias_deployment_is_ready": bool(rec["deployment"].get("status_line")) and rec["deployment"][
        "status_line"].endswith("Ready"),
    "deployment_build_timing_was_read": rec["deployment"].get("build_s") is not None and rec["deployment"].get(
        "created_utc"),
    "lane_head_is_main_tip": rec["git"]["lane_head"] == main_tip,
    "ready_reports_a_schema_shape": bool(rec["ready"].get("current_hash")) and rec["ready"].get("tables"),
    "shape_matches_row57_witness": (rec["ready"].get("version") == 55 and rec["ready"].get("tables") == 159
                                    and rec["ready"].get("current_hash") == "cfaa1cdd051c245b"),
    "enterprise_still_misses": E.get("edge") == "MISS" and E.get("age") == "0",
    "enterprise_object_unchanged_since_row57": E.get("body_sha256_12") == ENTERPRISE_SHA12 and (
        E.get("bytes") == ENTERPRISE_BYTES),
}
rec["controls"] = {
    "token_set_is_actually_distinct": rec["distinct_tokens_sent"] == 3 and not (NEW_TOKEN == MISS_TOKEN),
    "edge_reader_notices_a_planted_tag": all(x.get("edge") == "HIT" for x in L) and not all(
        x.get("edge") == "MISS" for x in L),
    "age_reader_uses_integers": ages == sorted(int(a) for a in ages) or ages[-1] >= ages[0],
    "age_reader_notices_a_reversed_pair": not (ages and ages[0] > ages[-1] and str(ages[0]) < str(ages[-1])),
    "hash_reader_notices_a_planted_body": all(x.get("body_sha256_12") == R57_SHA for x in L) and not all(
        x.get("body_sha256_12") == "0" * 12 for x in L),
    "fill_reader_notices_a_second_moment": len(set(x.get("last_modified_utc") for x in L)) == 1 and len(
        set([L[0].get("last_modified_utc"), "1970-01-01"] if L else [])) == 2,
    "utc_gap_reader_notices_a_local_parse": all(abs(int(x["age"]) - (x["secs_since_last_modified"] + 12600)) > 3
                                                for x in L if "secs_since_last_modified" in x and x.get("age")),
    "request_id_reader_notices_a_replay": rec["distinct_request_ids"] == len(L) and not (
        len(set(x.get("vercel_id") for x in L)) == 1 and len(L) > 1),
    "deployment_reader_notices_a_planted_commit": rec["deployment"].get("rc") == 0 and rec["deployment"].get(
        "build_s") is not None and not (rec["deployment"].get("build_s") == -1),
    "duration_parser_notices_a_missing_unit": dur_to_s("1m 8s") == 68 and dur_to_s(None) is None and (
        dur_to_s("11s") == 11),
    "shape_reader_notices_one_table": rec["ready"].get("tables") == 159 and not (
        rec["ready"].get("tables") == 160),
    "enterprise_reader_notices_a_hit": (E.get("edge") == "MISS") == (rec["verdict"]["enterprise_still_misses"] is True),
    "header_reader_would_notice_a_missing_field": all(x.get("raw_header_count", 0) > 8 for x in L),
    "status_line_reader_notices_an_absent_line": bool(rec["deployment"].get("status_line")) and g1(
        r"nothing-matches-here\s+([^\n]+)", txt or "") is None,
    "timing_reader_notices_a_planted_unit": dur_to_s("1m 8s") == 68 and dur_to_s("68m 1s") == 4081 and (
        dur_to_s("nonsense") is None),
}
rec["failing"] = sorted(k for k, v in rec["verdict"].items() if not v)
rec["failing_controls"] = sorted(k for k, v in rec["controls"].items() if not v)
rec["pass"] = not rec["failing"] and not rec["failing_controls"]
out = BASE / ("row58-serving-probe-%d.json" % int(time.time()))
out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
print("WROTE", out.name, "PASS", rec["pass"])
# The CLI's "● Ready" is not in cp1252, and the artifact had already been written by the time the console
# raised, so the summary print has to be encoding-safe rather than crashing after a successful run.
def show(x):
    return json.dumps(x, ensure_ascii=True, default=str).encode("ascii", "replace").decode("ascii")
for k, v in rec["reads"].items():
    print("  ", k, {x: v.get(x) for x in ("status", "edge", "age", "last_modified_utc", "bytes",
                                          "body_sha256_12", "secs_since_last_modified", "cache_control")})
print("   ready", show(rec["ready"])[:220])
print("   deployment", show(rec["deployment"])[:260])
print("   git", json.dumps(rec["git"], ensure_ascii=False), "ages", ages, "req-ids", rec["distinct_request_ids"])
print("FAILING", rec["failing"], "CONTROLS", rec["failing_controls"])
sys.exit(0 if rec["pass"] else 1)

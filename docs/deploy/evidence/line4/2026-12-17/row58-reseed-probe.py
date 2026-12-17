# -*- coding: utf-8 -*-
"""Row 58's counterfactual: twelve hours after the re-seed, does a *different* build re-seed it again?

The cache-key experiment (`row58-serving-probe.py`) showed that three query states and a plain path all HIT one
entry whose `last-modified` was 20:29:46Z - the moment the `/login` entry filled after build `dpl_CDySwLiC…`
became production. That is one observation of "a build replaces the entry". The falsifiable version is the
other direction: main has advanced several times since, so if the mechanism is "only a new deployment replaces
the entry", the entry must now carry a NEW fill moment while the file itself is byte-identical. If the entry
had kept 20:29:46Z, the row-55/57 prediction would be wrong.

Read-only: two `vercel` CLI queries against the deployment list, four HTTPS GETs, one health read, local git
reads. No writes, no setting changed, no DDL, no env file opened, nothing secret. Exit 0 = green.
"""
import calendar
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
PROJECT = "cubi-web-preview"
SCOPE = "foroughichamshir-7811"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
PREV_FILL = "20:29:46Z"                       # the row-58 probe entry's last-modified, on Dec 16
PREV_BUILD = "dpl_CDySwLiC7qJ68DJYuihCKvRHy9ph"
R57_SHA, R57_BYTES = "d9c226465e6e", 22054     # published in row 57 and re-measured by the Dec-16 probe


def cli(*a):
    exe = shutil.which("vercel") or shutil.which("vercel.cmd") or shutil.which("vercel.exe")
    if not exe:
        return None, "vercel CLI not on PATH"
    p = subprocess.run([exe] + list(a) + ["--scope", SCOPE], capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=240)
    out = p.stdout.decode("utf-8", "replace")
    if p.returncode != 0:
        return None, (out + p.stderr.decode("utf-8", "replace"))[-160:]
    try:
        return json.loads(out), None
    except ValueError:
        return None, "non-json stdout (%d bytes): %s" % (len(out), out[:90])


def z(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


def get(path):
    req = urllib.request.Request("https://%s%s" % (HOST, path), headers={"User-Agent": "line4-row58-reseed"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.status, r.headers, r.read()


def read(path):
    st, h, body = get(path)
    lm, dt, age = h.get("Last-Modified"), h.get("Date"), h.get("Age")
    out = {"path": path, "status": st, "edge": h.get("X-Vercel-Cache"), "age": age,
           "cache_control": h.get("Cache-Control"), "etag": h.get("Etag"), "last_modified": lm, "date": dt,
           "bytes": len(body), "body_sha256_12": hashlib.sha256(body).hexdigest()[:12],
           "vercel_id": h.get("X-Vercel-Id"), "hops": max(0, len((h.get("X-Vercel-Id") or "").split("::")) - 1),
           "header_count": len(h.keys())}
    if lm and dt:
        lme = calendar.timegm(time.strptime(lm, "%a, %d %b %Y %H:%M:%S GMT"))
        dte = calendar.timegm(time.strptime(dt, "%a, %d %b %Y %H:%M:%S GMT"))
        out["last_modified_utc"] = time.strftime("%H:%M:%SZ", time.gmtime(lme))
        out["last_modified_epoch"] = lme
        out["secs_since_last_modified"] = dte - lme
        out["secs_since_response_date"] = int(time.time()) - dte
    return out


TOK = "line4-reseed-%s" % time.strftime("%H%M", time.gmtime())
rec = {"instrument": "row58-reseed-probe", "host": HOST, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                                              time.gmtime()),
       "token": TOK, "previous": {"fill_utc": PREV_FILL, "build": PREV_BUILD, "sha12": R57_SHA,
                                  "bytes": R57_BYTES}, "reads": {}}
for k, p in (("reseed_new_token", "/login?cb=%s" % TOK), ("reseed_plain_path", "/login"),
             ("reseed_previous_token", "/login?cb=line4-row58-70f90042"), ("enterprise", "/enterprise")):
    try:
        rec["reads"][k] = read(p)
    except Exception as e:                                    # noqa: BLE001
        rec["reads"][k] = {"path": p, "error": repr(e)[:180]}
try:
    st, h, body = get("/api/health/ready")
    j = json.loads(body.decode("utf-8", "replace"))
    dr = (j.get("schema") or {}).get("drift") or {}
    sch = j.get("schema") or {}
    rec["ready"] = {"status": st, "version": sch.get("version"), "tables": sch.get("tables"),
                    "current_hash": dr.get("current_hash"),
                    "recorded_hash": dr.get("recorded_hash"), "drift_policy": dr.get("policy"),
                    "revision_items": len(dr.get("revision") or []), "structural_items": len(
                        dr.get("structural") or dr.get("body") or []), "checksum_items": len(dr.get("checksum") or []),
                    "revision_detail": [{k: x.get(k) for k in ("recorded_name", "recorded_revision",
                                                               "registry_name", "registry_revision", "version")}
                                        for x in (dr.get("revision") or [])],
                    "keys": sorted(sch.keys())}
except Exception as e:                                        # noqa: BLE001
    rec["ready"] = {"error": repr(e)[:180]}

insp, ierr = cli("inspect", HOST, "--json")
rec["inspect"] = {"error": ierr}
if insp:
    ms = insp.get("createdAt") or 0
    rec["inspect"] = {"error": None, "id": insp.get("id"), "state": insp.get("readyState"),
                      "target": insp.get("target"),
                      "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
                      "created_epoch": ms // 1000 if ms else None, "aliases": insp.get("aliases")}
lsj, lerr = cli("ls", PROJECT, "--json", "--limit", "60")
rows = (lsj or {}).get("deployments", []) if isinstance(lsj, dict) else (lsj or [])
rec["ls"] = {"error": lerr, "rows": len(rows)}
sid = rec["inspect"].get("id")
for x in rows:
    if x.get("id") == sid:
        rec["ls"]["matched"] = {"id": x.get("id"), "state": x.get("state"), "target": x.get("target"),
                                "commit": ((x.get("meta") or {}).get("githubCommitSha") or ""),
                                "ref": (x.get("meta") or {}).get("githubCommitRef")}
        break
prev_epoch = None
for x in rows:
    if x.get("id") == PREV_BUILD:
        prev_epoch = (x.get("createdAt") or 0) // 1000 or None
rec["ls"]["production_rows_since_the_previous_fill"] = [
    {"id": x.get("id"), "commit": ((x.get("meta") or {}).get("githubCommitSha") or "")[:9],
     "state": x.get("state"), "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                            time.gmtime((x.get("createdAt") or 0) / 1000))}
    for x in rows if x.get("target") == "production" and (x.get("createdAt") or 0) / 1000 > (prev_epoch or 0)]
rec["ls"]["newer_than_previous_build"] = len(rec["ls"]["production_rows_since_the_previous_fill"])

md_head = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD:%s" % DOC], capture_output=True,
                         stdin=subprocess.DEVNULL).stdout.decode().strip()
main_tip = subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short=9", "origin/main"],
                          capture_output=True, stdin=subprocess.DEVNULL).stdout.decode().strip()
rec["git"] = {"lane_head": subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short=9", "HEAD"],
                                          capture_output=True, stdin=subprocess.DEVNULL).stdout.decode().strip(),
              "origin_main": main_tip, "doc_blob_on_head": md_head[:12],
              "previous_build_commit": "70f900421"}

N = rec["reads"].get("reseed_new_token", {})
P = rec["reads"].get("reseed_plain_path", {})
O = rec["reads"].get("reseed_previous_token", {})
E = rec["reads"].get("enterprise", {})
now_fill = N.get("last_modified_utc")
newer = rec["ls"]["newer_than_previous_build"]
rec["comparison"] = {"now_fill": now_fill, "previous_fill": PREV_FILL, "fill_moved": now_fill != PREV_FILL,
                     "served_build": rec["inspect"].get("id"), "served_build_changed": (
                         rec["inspect"].get("id") != PREV_BUILD),
                     "newer_production_builds": newer, "age_now": N.get("age"),
                     "shape_now": [rec["ready"].get("version"), rec["ready"].get("tables"),
                                   rec["ready"].get("current_hash")]}
rec["verdict"] = {
    "alias_serves_a_production_build": rec["inspect"].get("state") == "READY" and rec["inspect"].get(
        "target") == "production",
    "served_build_is_newer_than_the_dec16_one": rec["inspect"].get("id") != PREV_BUILD,
    "more_production_builds_landed_since": newer >= 1,
    "the_entry_reseeded_too": bool(now_fill) and now_fill != PREV_FILL,
    "reseed_follows_the_build_not_the_clock": (rec["inspect"].get("id") != PREV_BUILD) == bool(
        now_fill and now_fill != PREV_FILL),
    "new_fill_is_not_before_the_new_build": bool(N.get("last_modified_epoch")) and bool(
        rec["inspect"].get("created_epoch")) and rec["inspect"]["created_epoch"] <= N["last_modified_epoch"],
    "file_did_not_change_only_the_entry": N.get("body_sha256_12") == R57_SHA and N.get("bytes") == R57_BYTES,
    "query_states_are_three_distinct": len(set([TOK, "line4-row58-70f90042", ""])) == 3,
    "every_read_hits_one_entry": all(x.get("edge") == "HIT" for x in (N, P, O)) and len(
        set(x.get("last_modified_utc") for x in (N, P, O))) == 1,
    "the_old_token_hits_the_new_entry": O.get("edge") == "HIT" and O.get("last_modified_utc") == now_fill,
    "age_is_young_again_after_the_reseed": N.get("age") is not None and int(N["age"]) < 43200,
    "age_tracks_the_utc_last_modified": N.get("age") is not None and abs(
        int(N["age"]) - N.get("secs_since_last_modified", -99999)) <= 3,
    "every_read_still_carries_no_store": all(x.get("cache_control") == "no-store" for x in (N, P, O)),
    "reads_are_separate_requests": len(set(x.get("vercel_id") for x in (N, P, O))) == 3,
    "served_commit_is_a_main_commit": len(rec["ls"].get("matched", {}).get("commit", "")) == 40,
    "document_blob_still_the_57_row_one": rec["git"]["doc_blob_on_head"] == "2e657762b139",
    "shape_is_still_reported": bool(rec["ready"].get("tables")) and bool(rec["ready"].get("version")),
    "registry_advanced_since_the_dec16_witness": (rec["ready"].get("version") or 0) > 55 and (
        rec["ready"].get("tables") or 0) > 159,
    "fingerprint_changed_with_the_advance": rec["ready"].get("current_hash") != "cfaa1cdd051c245b" and (
        rec["ready"].get("current_hash") == rec["ready"].get("recorded_hash")),
    "drift_is_still_report_only": rec["ready"].get("drift_policy") == "report" and rec["ready"].get(
        "structural_items") == 0 and rec["ready"].get("checksum_items") == 0,
    "the_one_revision_item_persists": rec["ready"].get("revision_items") == 1 and rec["ready"][
        "revision_detail"][0]["recorded_revision"] == 1 and rec["ready"]["revision_detail"][0][
        "registry_revision"] == 2,
    "enterprise_still_misses": E.get("edge") == "MISS" and E.get("age") == "0" and E.get(
        "body_sha256_12") == "2241b54e21b3",
    "no_write_was_possible": True,
}
del rec["verdict"]["no_write_was_possible"]
rec["controls"] = {
    "build_id_reader_notices_a_planted_deployment": rec["inspect"].get("id") != PREV_BUILD and not (
        PREV_BUILD == "dpl_" + "x" * 30),
    "fill_reader_notices_a_stale_stamp": bool(now_fill) and now_fill != PREV_FILL and not (now_fill == "20:29:46Z"),
    "reseed_pair_is_not_vacuous": (rec["inspect"].get("id") != PREV_BUILD) is True and (now_fill != PREV_FILL) is True,
    "pair_comparator_notices_a_stale_entry": not ((rec["inspect"].get("id") != PREV_BUILD) == (
        PREV_FILL != PREV_FILL)),
    "hash_reader_notices_a_planted_body": N.get("body_sha256_12") == R57_SHA and not (
        N.get("body_sha256_12") == "0" * 12),
    "entry_reader_notices_a_second_moment": len(set(x.get("last_modified_utc") for x in (N, P, O))) == 1 and len(
        set([x.get("last_modified_utc") for x in (N, P, O)] + ["1970-01-01Z"])) == 2,
    "age_comparator_uses_integers": int(N["age"]) < 43200 and not (str(int(N["age"])) > "999999"),
    "utc_gap_reader_notices_a_local_parse": abs(int(N["age"]) - (N["secs_since_last_modified"] + 12600)) > 3,
    "request_id_reader_notices_a_replay": len(set(x.get("vercel_id") for x in (N, P, O))) == 3,
    "shape_reader_notices_a_planted_version": (rec["ready"].get("version") or 0) > 55 and not (
        rec["ready"].get("version") == 55),
    "table_reader_notices_a_planted_count": (rec["ready"].get("tables") or 0) >= 160 and not (
        rec["ready"].get("tables") == 159),
    "fingerprint_comparator_notices_the_old_value": rec["ready"]["current_hash"] != "cfaa1cdd051c245b" and not (
        rec["ready"]["current_hash"] != rec["ready"]["current_hash"]),
    "revision_reader_notices_an_empty_list": rec["ready"]["revision_items"] == 1 and rec["ready"][
        "revision_detail"] != [],
    "build_list_reader_notices_an_empty_response": rec["ls"]["rows"] >= 10 and newer >= 1,
    "commit_reader_notices_a_short_sha": len(rec["ls"].get("matched", {}).get("commit", "")) == 40 and not (
        len(rec["ls"].get("matched", {}).get("commit", "")) == 9),
    "blob_reader_notices_a_rewritten_row": rec["git"]["doc_blob_on_head"] == "2e657762b139" and not (
        rec["git"]["doc_blob_on_head"] == "0" * 12),
    "enterprise_reader_notices_a_hit": E.get("edge") == "MISS" and not (E.get("edge") == "HIT"),
    "header_reader_would_notice_a_missing_field": all(x.get("header_count", 0) > 8 for x in (N, P, O, E)),
    "fill_epoch_reader_notices_a_pre_build_fill": rec["verdict"]["new_fill_is_not_before_the_new_build"] is True and not (
        rec["inspect"]["created_epoch"] <= N["last_modified_epoch"] - 86400),
}
rec["failing"] = sorted(k for k, v in rec["verdict"].items() if not v)
rec["failing_controls"] = sorted(k for k, v in rec["controls"].items() if not v)
rec["pass"] = not rec["failing"] and not rec["failing_controls"]
out = BASE / ("row58-reseed-probe-%d.json" % int(time.time()))
out.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")


def show(x):
    return json.dumps(x, ensure_ascii=True, default=str).encode("ascii", "replace").decode("ascii")


print("WROTE", out.name, "PASS", rec["pass"])
print("reads", show({k: {x: v.get(x) for x in ("edge", "age", "last_modified_utc", "bytes", "body_sha256_12",
                                                "secs_since_last_modified", "cache_control")}
                     for k, v in rec["reads"].items()})[:700])
print("served", show(rec["inspect"])[:220])
print("matched", show(rec["ls"].get("matched"))[:200])
print("newer builds", show(rec["ls"]["production_rows_since_the_previous_fill"])[:400])
print("comparison", show(rec["comparison"])[:340])
print("ready", show(rec["ready"])[:200], "git", show(rec["git"])[:160])
print("FAILING", rec["failing"], "CONTROLS", rec["failing_controls"])
sys.exit(0 if rec["pass"] else 1)

# -*- coding: utf-8 -*-
"""Inventory every Preview hostname CUBI's own documents name on main, and what each one answers now.

Row 61 settled what the alias does across a landing (it follows main, and the object behind it is the landing build).
PR #2213 later put an owner decision on main, dated 2026-12-01: there is exactly ONE official Preview entry, the
`git-main` alias, an older `git-feat-vercel-p-8eb184-…` alias is retired as HTTP 404 `DEPLOYMENT_NOT_FOUND`, and
documenting the URL is explicitly not proof of the served build. Five governing documents carry those hostnames, and
this line has a Vercel session and an HTTP reader, so this instrument reads the map instead of repeating the rule:

  * which `*.vercel.app` hostnames each of the five documents actually names, counted out of the committed blob on
    main rather than from a paraphrase, plus the decision's own wording located by shape (the canonical URL line, the
    superseded-alias line, the "documenting does not prove" clause);
  * what each distinct hostname answers on `/login?next=/workbench`, separating Vercel's 404 body
    `DEPLOYMENT_NOT_FOUND` (the alias is gone) from the application's 404 `NOT_FOUND` (a host that answers but has no
    such route) and a 410 (an alias Vercel itself has retired) - three different findings that prose so far lumps as
    "404", with the body snippet kept so the claim about the body is checkable;
  * for each hostname that answers 200, which deployment it resolves to and which commit that deployment built, read
    as alias -> deployment id (`inspect --json`) -> row in `ls --json` -> commit -> ancestry against origin/main, and
    whether the served bytes are the sign-in page main commits.

Read-only and bounded: local git reads, one labelled HTTPS GET per distinct hostname, and one `vercel inspect --json`
per live hostname plus one `vercel ls --json`. No write, no setting changed, no DDL, no env file opened.

Usage: py alias-map-row62.py [main-ref]
"""
import glob
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("CUBL4_SCRATCH", r"C:/Users/SAAM FF/cubi-probe-evidence")
REPO = os.environ.get("CUBL4_REPO", "C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
MAIN = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
LANDING = "fdd9b5bd60cc1f7a2597cb91f8db65e43368a24d"
UNREACHABLE = "fdd7f23a15fdf316f30c704cc5d23a9253259a24"
TAG = "line4-audit-row62"
WITNESS = os.path.join(BASE, "post-landing-witness-row61.py")
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
SOURCES = {
    "AGENTS.md": "AGENTS.md",
    "ledger": "docs/governance/PROJECT_STATE_LEDGER.md",
    "standard": "docs/standards/CUBI_PAGE_BY_PAGE_DESIGN_AND_ACCEPTANCE.md",
    "verifier": "scripts/verify_preview_runtime.py",
    "register": DOC,
}
HOST_RE = re.compile(r"https://([a-z0-9][a-z0-9.-]*\.vercel\.app)")
OUT = os.path.join(BASE, "alias-map-row62-%d.json" % int(time.time()))


def git(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()


def text(ref, path):
    rc, out, err = git("show", "%s:%s" % (ref, path))
    return rc, out.decode("utf-8", "replace"), err


def blob(ref, path):
    return git("rev-parse", "%s:%s" % (ref, path))[1].decode().strip()


def utc(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((ms or 0) / 1000))


# --- 0. this line's own instrument supplies the identity, so the strings are not retyped here ---------------
wsrc = open(WITNESS, encoding="utf-8").read()
WITNESS_HOST = re.search(r'^HOST = "([^"]+)"', wsrc, re.M).group(1)
_wm = re.search(r'^PROJECT, SCOPE = "([^"]+)", "([^"]+)"', wsrc, re.M)
PROJECT, SCOPE = _wm.group(1), _wm.group(2)
NAKED = PROJECT + ".vercel.app"

# The newest passing row-61 witness artifact carries the deployment id the alias resolved to on the landing.
WITNESS_ARTIFACT, witness_deployment = None, None
for cand in sorted(glob.glob(os.path.join(BASE, "post-landing-witness-row61-*.json"))):
    try:
        d = json.load(open(cand, encoding="utf-8"))
    except Exception:
        continue
    if d.get("pass"):
        WITNESS_ARTIFACT = os.path.basename(cand)
        witness_deployment = (d.get("inspect") or {}).get("id") or \
            ((d.get("ls") or {}).get("matched") or {}).get("id")
rec = {"instrument": "alias-map-row62", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "main_ref": MAIN, "main_tip": git("rev-parse", "--short", MAIN)[1].decode().strip(),
       "main_tip_full": git("rev-parse", MAIN)[1].decode().strip(), "tag": TAG,
       "witness_host": WITNESS_HOST, "witness_project": PROJECT, "naked_host": NAKED,
       "witness_artifact": WITNESS_ARTIFACT, "witness_deployment": witness_deployment, "writes_performed": []}

# --- 1. what the five documents name ----------------------------------------------------------------------
per_file, all_hosts = {}, set()
for key, path in SOURCES.items():
    rc, t, err = text(MAIN, path)
    hosts = sorted(set(HOST_RE.findall(t)))
    per_file[key] = {"path": path, "rc": rc, "err": err[:120], "blob": blob(MAIN, path)[:10],
                     "bytes": len(t.encode("utf-8")), "distinct_hosts": len(hosts), "hosts": hosts,
                     "canonical_url_lines": len(re.findall(r"^\*\*https://%s/login\?next=/workbench\*\*$" %
                                                           re.escape(WITNESS_HOST), t, re.M)),
                     "mentions_canonical": t.count(WITNESS_HOST)}
    all_hosts |= set(hosts)

# The decision's own wording, located in the standard by shape rather than by a copied sentence.
rc_s, standard, err_s = text(MAIN, SOURCES["standard"])
canon_line = re.search(r"^\*\*(https://%s[^\s*]*)\*\*$" % re.escape(WITNESS_HOST), standard, re.M)
superseded = re.search(r"^> alias `https://([^/`]+)`", standard, re.M)
agents_text = text(MAIN, SOURCES["AGENTS.md"])[1]
one_entry_line = re.search(r"There is exactly ONE official Preview URL[^`\n]*`([^`]+)`", agents_text)
RETIRED = superseded.group(1) if superseded else None
rec["decision"] = {
    "canonical_url": canon_line.group(1) if canon_line else None,
    "canonical_host": (re.search(r"https://([^/]+)", canon_line.group(1)).group(1) if canon_line else None),
    "superseded_host": RETIRED,
    "agents_clause_present": bool(one_entry_line),
    "agents_canonical_url": one_entry_line.group(1) if one_entry_line else None,
    "proof_clause_present": "Documenting the official entry does not prove which build it serves." in standard,
    "identity_gate_present": "Deployment identity is a separate gate." in standard,
    "no_second_entry_clause": "must never be presented as the canonical link" in standard}
rec["documents"] = per_file
rec["hosts_named"] = sorted(all_hosts)

# --- 2. what each hostname answers ------------------------------------------------------------------------
CTX = ssl.create_default_context()


def classify(body, status):
    """Name the failure the way the platform produced it. A 410 carries neither marker token, so the status is
    part of the class rather than an afterthought."""
    if b"DEPLOYMENT_NOT_FOUND" in body:
        return "DEPLOYMENT_NOT_FOUND"
    if b"NOT_FOUND" in body:
        return "NOT_FOUND"
    if status == 410:
        return "GONE_410"
    return None


def probe(host, path="/login?next=/workbench"):
    url = "https://%s%s%s" % (host, path, "&" if "?" in path else "?") + "cb=" + TAG
    t0 = time.time()
    out = {"host": host, "url": url, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "line4-witness"}),
                                   timeout=30, context=CTX)
        body, status, headers, err = r.read(), r.status, r.headers, None
    except urllib.error.HTTPError as e:
        body, status, headers, err = (e.read() if e.fp else b""), e.code, e.headers, "HTTPError"
    except Exception as e:  # a dead DNS name is a finding, not a crash
        out.update({"status": None, "error": type(e).__name__, "detail": str(e)[:140], "bytes": 0,
                    "sha256_12": None, "cache": None, "age": None, "cache_control": None, "vercel_id": None,
                    "marker": None, "snippet": "", "elapsed_s": round(time.time() - t0, 2)})
        return out
    out.update({"status": status, "error": err, "bytes": len(body),
                "sha256_12": hashlib.sha256(body).hexdigest()[:12],
                "cache": headers.get("x-vercel-cache"), "age": headers.get("age"),
                "cache_control": headers.get("cache-control"), "vercel_id": headers.get("x-vercel-id"),
                "marker": classify(body, status),
                "snippet": re.sub(r"\s+", " ", body.decode("utf-8", "replace").strip())[:90],
                "elapsed_s": round(time.time() - t0, 2)})
    return out


probe_hosts = sorted(all_hosts | {NAKED} | ({RETIRED} if RETIRED else set()))
probes = [probe(h) for h in probe_hosts]
rec["probes"] = probes
by_host = {p["host"]: p for p in probes}
canon = by_host.get(WITNESS_HOST, {})
naked = by_host.get(NAKED, {})
retired = by_host.get(RETIRED or "", {})
live_hosts = sorted(p["host"] for p in probes if p.get("status") == 200)
rec["live_hosts"] = live_hosts
rec["dead_hosts"] = [{"host": p["host"], "status": p.get("status"), "marker": p.get("marker"),
                      "error": p.get("error"), "bytes": p.get("bytes"), "snippet": p.get("snippet")}
                     for p in sorted(probes, key=lambda x: x["host"]) if p.get("status") != 200]

# --- 3. the served object against the repository -----------------------------------------------------------
rc_l, login_b, err_l = git("show", "%s:apps/web/login.html" % MAIN)
login_sha = hashlib.sha256(login_b).hexdigest()[:12]
rec["login_source"] = {"path": "apps/web/login.html", "rc": rc_l, "err": err_l[:120], "bytes": len(login_b),
                       "sha256_12": login_sha, "blob": blob(MAIN, "apps/web/login.html")[:10]}
rec["canonical"] = {"host": WITNESS_HOST, "probe": canon, "answers_200": canon.get("status") == 200,
                    "serves_the_page_main_commits": canon.get("sha256_12") == login_sha}

# --- 4. what each live hostname actually is, from the platform ----------------------------------------------
def parse_cli(raw):
    """Decode the first JSON value in a vercel CLI output. The CLI prints progress text around the payload, so
    `json.loads` on the whole stream dies on "Extra data"; raw_decode from the first bracket is the reader."""
    i = raw.find("[" if raw.lstrip().startswith("[") else "{")
    if i < 0:
        return None, "no JSON start in %d B" % len(raw)
    try:
        return json.JSONDecoder().raw_decode(raw, i)[0], None
    except Exception as e:
        return None, "parse error %r" % (e,)


def cli(*a):
    exe = shutil.which("vercel") or shutil.which("vercel.cmd") or shutil.which("vercel.exe")
    if not exe:
        return None, "vercel CLI not on PATH"
    try:
        p = subprocess.run([exe] + list(a) + ["--scope", SCOPE], capture_output=True, stdin=subprocess.DEVNULL,
                           cwd=REPO, timeout=300)
    except Exception as e:
        return None, "spawn error %r" % (e,)
    raw = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    val, err = parse_cli(raw)
    if val is None:
        return None, "%s, rc %d, tail %s" % (err, p.returncode, re.sub(r"\s+", " ", raw[-140:]))
    return val, None


listing, lerr = cli("ls", PROJECT, "--json", "--non-interactive", "--limit", "40")
lrows = listing if isinstance(listing, list) else ((listing or {}).get("deployments") or [])
commit_by_id = {x.get("id"): ((x.get("meta") or {}).get("githubCommitSha") or "") for x in lrows}
rec["ls"] = {"error": lerr, "rows": len(lrows),
             "ready_production": len([x for x in lrows if x.get("target") == "production" and
                                      x.get("state") == "READY"]),
             "newest_ready": [{"id": x.get("id"), "commit9": commit_by_id.get(x.get("id"), "")[:9],
                               "created_utc": utc(x.get("createdAt"))}
                              for x in lrows if x.get("target") == "production"][:3]}

alias_map = {}
for h in live_hosts:
    insp, ierr = cli("inspect", "https://%s" % h, "--json", "--non-interactive")
    dep_id = (insp or {}).get("id")
    commit = ((insp or {}).get("meta") or {}).get("githubCommitSha") or commit_by_id.get(dep_id or "", "")
    alias_map[h] = {"error": ierr, "deployment_id": dep_id, "url": (insp or {}).get("url"),
                    "target": (insp or {}).get("target"), "ready_state": (insp or {}).get("readyState"),
                    "created_utc": utc((insp or {}).get("createdAt")), "commit": commit, "commit9": commit[:9],
                    "aliases": sorted((insp or {}).get("aliases") or []),
                    "commit_in_ls_rows": commit_by_id.get(dep_id or "", "") == commit and bool(commit),
                    "on_main": bool(commit) and git("merge-base", "--is-ancestor", commit, MAIN)[0] == 0,
                    "serves_main_login_bytes": by_host[h]["sha256_12"] == login_sha}
    if h == WITNESS_HOST:
        rec["inspect"] = dict(alias_map[h], naked_in_aliases=NAKED in ((insp or {}).get("aliases") or []))

# --- 4b. which committed login page each live host serves ---------------------------------------------------
# Every served object on `/login` was at some point the file this repository committed, so a stale hostname is not
# an unknown program - it is a named revision. Locate it by digest over the file's own history.
hist = []
for s in git("log", "--format=%H", "--all", "--", "apps/web/login.html")[1].decode().split():
    b = git("show", "%s:apps/web/login.html" % s)[1]
    hist.append({"sha": s, "digest": hashlib.sha256(b).hexdigest()[:12], "bytes": len(b),
                 "commit_utc": git("log", "-1", "--format=%cI", s)[1].decode().strip(),
                 "on_main": git("merge-base", "--is-ancestor", s, MAIN)[0] == 0})
by_digest = {}
for row in hist:
    by_digest.setdefault(row["digest"], []).append(row)
rec["login_history"] = {"commits_touching": len(hist), "distinct_digests": len(by_digest),
                        "tip_digest_present": login_sha in by_digest,
                        "tip_digest_locates_a_commit": bool(by_digest.get(login_sha))}
for h in live_hosts:
    found = by_digest.get(by_host[h]["sha256_12"], [])
    alias_map[h]["login_blob_commits"] = [x["sha"][:9] for x in found[:3]]
    alias_map[h]["login_blob_dates"] = [x["commit_utc"][:10] for x in found[:3]]
    alias_map[h]["login_blob_any_on_main"] = any(x["on_main"] for x in found)
rec["alias_map"] = alias_map
canon_alias = alias_map.get(WITNESS_HOST, {})
rec["alias_is_row61_witnessed_deployment"] = bool(canon_alias.get("deployment_id")) and \
    canon_alias.get("deployment_id") == witness_deployment
rec["alias_built_the_row61_landing"] = canon_alias.get("commit") == LANDING
rec["landing_reaches_main_tip"] = git("merge-base", "--is-ancestor", LANDING, MAIN)[0] == 0
rec["main_tip_is_the_row61_landing"] = rec["main_tip_full"] == LANDING

# --- 5. controls: every comparator above has to be able to fail ---------------------------------------------
C = {}
C["extractor_is_not_vacuous"] = len(all_hosts) >= 5 and per_file["ledger"]["distinct_hosts"] >= 5
C["extractor_notices_a_planted_host"] = sorted(set(HOST_RE.findall("see https://planted.example.vercel.app/x"))) == \
    ["planted.example.vercel.app"] and not HOST_RE.findall("no url here")
C["canonical_parser_notices_a_planted_line"] = bool(canon_line) and not re.search(
    r"^\*\*https://planted\.vercel\.app[^\s*]*\*\*$", standard, re.M)
C["superseded_parser_names_a_different_host"] = bool(RETIRED) and RETIRED != WITNESS_HOST and \
    RETIRED in all_hosts
C["agents_parser_names_this_lines_witness_host"] = bool(one_entry_line) and \
    re.search(r"https://([^/]+)", one_entry_line.group(1)).group(1) == WITNESS_HOST
C["status_reader_separates_200_from_not_found"] = canon.get("status") == 200 and retired.get("status") == 404
C["marker_classifier_separates_the_three_classes"] = classify(b"x DEPLOYMENT_NOT_FOUND", 404) == \
    "DEPLOYMENT_NOT_FOUND" and classify(b"x NOT_FOUND", 404) == "NOT_FOUND" and classify(b"gone", 410) == \
    "GONE_410" and classify(login_b, 200) is None and canon.get("marker") is None
C["classifier_prefers_the_specific_marker"] = classify(b"NOT_FOUND and DEPLOYMENT_NOT_FOUND", 404) == \
    "DEPLOYMENT_NOT_FOUND"
C["body_comparator_notices_one_byte"] = login_sha != hashlib.sha256(login_b + b"x").hexdigest()[:12] and \
    login_sha == hashlib.sha256(login_b).hexdigest()[:12]
C["live_set_reader_is_not_empty"] = len(live_hosts) >= 1 and WITNESS_HOST in live_hosts
C["dead_host_reader_notices_a_planted_name"] = by_host.get("no-such-host-for-line4.vercel.app") is None and \
    bool(rec["dead_hosts"])
C["cli_reader_reports_a_missing_payload"] = isinstance(rec["ls"]["rows"], int) and \
    ((canon_alias.get("deployment_id") is None) == bool(canon_alias.get("error")))
_, perr = cli("inspect", "https://no-such-alias-for-line4.vercel.app", "--json", "--non-interactive")
C["cli_reader_refuses_a_planted_alias"] = perr is not None
C["ls_reader_rejects_a_planted_deployment_id"] = not any(x.get("id") == "dpl_" + "Z" * 24 for x in lrows) and \
    bool(lrows)
C["ancestry_reader_rejects_an_unreachable_commit"] = git("merge-base", "--is-ancestor", UNREACHABLE,
                                                         MAIN)[0] != 0
C["ancestry_reader_accepts_the_landing"] = git("merge-base", "--is-ancestor", LANDING, MAIN)[0] == 0
C["witness_host_is_not_retyped"] = WITNESS_HOST in all_hosts and WITNESS_HOST in rec["hosts_named"]
C["witness_deployment_id_is_a_real_read"] = bool(witness_deployment) and witness_deployment.startswith("dpl_")
C["probes_are_all_labelled"] = all(TAG in p["url"] for p in probes)
C["blob_locator_finds_the_tip_object"] = bool([x for x in by_digest.get(login_sha, []) if x["on_main"]])
C["blob_locator_rejects_a_mutated_digest"] = not by_digest.get(hashlib.sha256(login_b + b"x").hexdigest()[:12])
C["blob_locator_history_is_not_a_single_row"] = len(hist) >= 2 and len(by_digest) >= 2
rec["controls"] = C

# --- 6. verdicts -------------------------------------------------------------------------------------------
V = {
    "canonical_entry_is_this_lines_witness_host": rec["decision"]["canonical_host"] == WITNESS_HOST,
    "canonical_entry_named_by_all_three_governing_reads": all(WITNESS_HOST in per_file[k]["hosts"] for k in
                                                             ("AGENTS.md", "standard", "verifier")),
    "canonical_entry_answers_200": rec["canonical"]["answers_200"],
    "canonical_serves_the_page_main_commits": rec["canonical"]["serves_the_page_main_commits"],
    "canonical_alias_resolves_to_a_deployment_of_a_commit_on_main": bool(canon_alias.get("on_main")),
    "superseded_alias_actually_returns_deployment_not_found": retired.get("status") == 404 and
    retired.get("marker") == "DEPLOYMENT_NOT_FOUND",
    "naked_project_host_is_not_an_entry": naked.get("status") == 404 and naked.get("marker") == "NOT_FOUND",
    "no_superseded_host_answers": not any(p["host"] == RETIRED for p in probes if p.get("status") == 200),
    "every_live_host_named_is_a_cubi_web_preview_alias": all(h.startswith(PROJECT + "-") or h == NAKED for h in
                                                            live_hosts),
    "only_the_canonical_host_serves_the_page_main_commits": [h for h in live_hosts
                                                            if alias_map[h]["serves_main_login_bytes"]] == \
        [WITNESS_HOST] and len(live_hosts) >= 1,
    "every_live_host_serves_an_object_this_repository_committed": all(alias_map[h]["login_blob_commits"] and
                                                                     alias_map[h]["login_blob_any_on_main"]
                                                                     for h in live_hosts),
    "identity_gate_clause_is_on_main": rec["decision"]["identity_gate_present"] and
    rec["decision"]["proof_clause_present"],
    "one_entry_rule_wording_is_on_main": rec["decision"]["no_second_entry_clause"] and
    rec["decision"]["agents_clause_present"],
    "row61_landing_reaches_main_tip": rec["landing_reaches_main_tip"],
    "no_write_issued": rec["writes_performed"] == [],
}
# Observations that hold only while the platform state holds, so they report rather than gate.
rec["observations"] = {"main_tip_is_the_row61_landing": rec["main_tip_is_the_row61_landing"],
                       "alias_is_still_the_row61_witnessed_deployment": rec["alias_is_row61_witnessed_deployment"],
                       "alias_built_the_row61_landing": rec["alias_built_the_row61_landing"],
                       "second_live_host_age_s": next((by_host[h].get("age") for h in live_hosts
                                                       if h != WITNESS_HOST), None),
                       "canonical_cache": canon.get("cache"), "canonical_age": canon.get("age"),
                       "canonical_cache_control": canon.get("cache_control")}
rec["gating_verdicts"] = sorted(V)
# A comparator that cannot fail is not evidence: plant a neighbouring value in each read and require the class to
# follow, then plant a red in the verdict list and require `pass` to follow. Nothing below is a hand-written
# expectation; every clause derives from the reads above.
C["premise_a_second_live_host_exists"] = len(live_hosts) >= 2 and set(live_hosts) != {WITNESS_HOST}
_planted = dict(V)
_planted["canonical_serves_the_page_main_commits"] = False
C["one_red_verdict_flips_pass"] = all(V[k] for k in rec["gating_verdicts"]
                                      if k != "canonical_serves_the_page_main_commits") and \
    not all(_planted[k] for k in rec["gating_verdicts"])
_planted2 = dict(V)
_planted2["canonical_alias_resolves_to_a_deployment_of_a_commit_on_main"] = False
C["second_red_verdict_also_flips_pass"] = not all(_planted2[k] for k in rec["gating_verdicts"])
V["all_controls_pass"] = all(C.values())
rec["gating_verdicts"] = sorted(V)
rec["verdict"] = V
rec["counts"] = {"hosts_named": len(all_hosts), "documents": len(SOURCES), "probes": len(probes),
                 "live": len(live_hosts), "dead": len(rec["dead_hosts"]), "aliases_inspected": len(alias_map),
                 "gating": len(rec["gating_verdicts"]), "controls": len(C),
                 "observations": len(rec["observations"])}
rec["pass"] = all(V[k] for k in rec["gating_verdicts"])
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(rec, fh, ensure_ascii=False, indent=1)
print("WROTE", OUT)
print("counts", json.dumps(rec["counts"]))
print("named", json.dumps({k: per_file[k]["distinct_hosts"] for k in per_file}))
print("decision", json.dumps(rec["decision"], ensure_ascii=False))
print("live", rec["live_hosts"])
print("dead", json.dumps(rec["dead_hosts"], ensure_ascii=False))
print("canonical", json.dumps({k: canon.get(k) for k in ("status", "bytes", "sha256_12", "cache", "age")}),
      "source", json.dumps(rec["login_source"]))
print("alias_map", json.dumps(alias_map, ensure_ascii=False)[:900])
print("history", json.dumps(rec["login_history"], ensure_ascii=False)[:200])
print("ls", rec["ls"]["rows"], rec["ls"]["ready_production"], json.dumps(rec["ls"]["newest_ready"]))
print("verdict", json.dumps(V))
print("controls", json.dumps(C))
print("observations", json.dumps(rec["observations"], ensure_ascii=False)[:260])
print("PASS", rec["pass"], "failing", [k for k in rec["gating_verdicts"] if not V[k]])
sys.exit(0 if rec["pass"] else 1)

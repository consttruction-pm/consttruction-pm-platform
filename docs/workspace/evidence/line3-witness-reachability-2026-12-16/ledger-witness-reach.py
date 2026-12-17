"""Witness-pointer reachability census for the v26 acceptance matrix.

The requirement table's status column and the section 2.1 status-update rows cite commits -
"Code `7c4b5a5b`", "evidence commit `490c6464`", "matrix blob `b1220a79a56c...`". This tool asks one
question of each such citation: can an auditor who clones `main` resolve it, and is it on `main`'s
history? The repository squash-merges, so a commit made on a pull-request branch is a real object
that GitHub keeps behind the pull-request ref and that lands in `main` under a different sha. Such a
pointer is true but unreachable from a clone.

Usage:
    py -3 ledger-witness-reach.py                       # census of section 2.1, prints to stdout
    py -3 ledger-witness-reach.py --ref <git-ref>       # measure the matrix as it exists at a ref
    py -3 ledger-witness-reach.py --emit <file>         # write the markdown table for the audit note
    py -3 ledger-witness-reach.py --scope VERIFIED      # restrict the census to the VERIFIED rows

Read-only: it runs `git show`, `git rev-parse`, `git cat-file` and `git merge-base`, and writes only
the optional --emit file.  Exit 0 when the census completes, 1 when it cannot read its inputs.
"""
import argparse
import collections
import io
import json
import os
import re
import subprocess
import sys

CELL = re.compile(r"(?<!\\)\|")
HEX = re.compile(r"\b(?=[0-9a-f]{7,40}\b)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
PRNUM = re.compile(r"#(\d{3,5})")
IDTOK = re.compile(r"^[A-Z][A-Z0-9]*-\d{3}$")
EVPATH = re.compile(r"docs/workspace/evidence/[A-Za-z0-9._-]+")
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
SELF_BUNDLE = "line3-witness-reachability-2026-12-16"

# A hex-shaped token in a status-update row is not automatically a commit.  The matrix also cites
# painted content digests (data-population-digest), sha256 prefixes and blob object ids.  The word
# nearest in front of the token says which, so the census reports the citation kind beside the
# reachability class instead of silently treating every token as a commit pointer.
COMMIT_WORDS = ("code", "commit", "head", "revision", "merge", "squash", "landed", "branch",
                "pushed", "build", "fix", "patch")
NONCOMMIT_WORDS = ("digest", "sha256", "sha-256", "hash", "blob", "tree", "signature", "checksum",
                   "population", "fingerprint", "etag")


def citation_kind(hay, tok):
    """The nearest cue word in front of the first occurrence of tok, or 'bare'."""
    m = re.search(r"(?<![0-9a-f])" + re.escape(tok) + r"(?![0-9a-f])", hay)
    if not m:
        return "bare", ""
    before = hay[max(0, m.start() - 90):m.start()].lower()
    def nearest(words):
        best = -1
        for w in words:
            i = before.rfind(w)
            if i > best:
                best = i
        return best
    c, n = nearest(COMMIT_WORDS), nearest(NONCOMMIT_WORDS)
    if n > c:
        return "identifier", before[max(0, n - 12):].strip()
    if c >= 0:
        return "commit", before[max(0, c - 12):].strip()
    return "bare", ""

CLASS_ORDER = ["on main", "branch commit off main", "not a commit object", "absent from this clone"]


def find_root():
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("not inside a git work tree")
    return r.stdout.strip()


def make_git(root):
    def git(*a):
        r = subprocess.run(["git"] + list(a), cwd=root, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    return git


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip("|"))]


def status_token(row):
    if len(row) < 6:
        return ""
    return row[5].split()[0].strip("`(").upper() if row[5].split() else ""


def parse(text):
    lines = text.split("\n")
    i_hdr = next((i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |")), None)
    j_hdr = next((i for i, l in enumerate(lines) if l.startswith("| Date | ID |")), None)
    if i_hdr is None or j_hdr is None:
        raise SystemExit("matrix headers not found; the file shape changed")
    req, hist = [], []
    for i in range(i_hdr + 2, len(lines)):
        if not lines[i].startswith("|"):
            break
        c = cells(lines[i])
        if len(c) == 6:
            req.append((i + 1, c))
    for i in range(j_hdr + 2, len(lines)):
        if not lines[i].startswith("|"):
            break
        c = cells(lines[i])
        if len(c) == 4:
            hist.append((i + 1, c))
    return req, hist


def row_ids(idcell):
    return [t for t in (x.strip().strip("`") for x in idcell.split("(")[0].split(",")) if IDTOK.match(t)]


def classify(git, tok, ref, cache):
    if tok in cache:
        return cache[tok]
    rc, full, _ = git("rev-parse", "--verify", tok + "^{commit}")
    if rc == 0:
        rc2, _, _ = git("merge-base", "--is-ancestor", full, ref)
        val = ("on main" if rc2 == 0 else "branch commit off main", full)
        cache[tok] = val
        return val
    rc3, obj, _ = git("cat-file", "-t", tok)
    if rc3 == 0:
        val = ("not a commit object", obj)
        cache[tok] = val
        return val
    val = ("absent from this clone", "")
    cache[tok] = val
    return val


def census(git, ref, req, hist, scope_ids=None):
    cache = {}
    tally = collections.Counter()
    per_row = {}
    matched = 0
    for n, c in hist:
        hay = " ".join(c[1:3]) + " " + c[3]
        ids = row_ids(c[1])
        if scope_ids is not None and not (set(ids) & scope_ids):
            continue
        toks = sorted(set(HEX.findall(hay)))
        if scope_ids is not None and not toks:
            continue
        matched += 1
        for tok in toks:
            kind, info = classify(git, tok, ref, cache)
            cite, cue = citation_kind(hay, tok)
            tally[kind] += 1
            for rid in ids:
                per_row.setdefault(rid, []).append({
                    "token": tok, "class": kind, "info": info, "line": n, "cite": cite, "cue": cue,
                    "prs": sorted(set(PRNUM.findall(hay))),
                    "bundles": sorted(set(EVPATH.findall(hay))),
                })
    bundle_ok = {}
    for rid, hits in per_row.items():
        for h in hits:
            for b in h["bundles"]:
                if b not in bundle_ok:
                    rc4, _, _ = git("cat-file", "-e", "%s:%s" % (ref, b))
                    bundle_ok[b] = (rc4 == 0)
    return tally, per_row, bundle_ok, matched


def group_tokens(hits):
    """Merge citation tokens that are prefixes of one another (the 8-hex and 40-hex of one object)."""
    groups = []
    for h in sorted(hits, key=lambda x: (len(x["token"]), x["token"])):
        for g in groups:
            rep = g["token"]
            if rep.startswith(h["token"]) or h["token"].startswith(rep):
                g["tokens"].append(h["token"])
                g["prs"] = sorted(set(g["prs"]) | set(h["prs"]))
                g["bundles"] = sorted(set(g["bundles"]) | set(h["bundles"]))
                g["lines"].add(h["line"])
                if g["class"] != h["class"]:
                    g["mixed_class"] = True
                if h.get("cite") == "commit":
                    g["cite"] = "commit"
                break
        else:
            groups.append({"token": h["token"], "tokens": [h["token"]], "class": h["class"],
                           "info": h["info"], "prs": list(h["prs"]), "bundles": list(h["bundles"]),
                           "lines": {h["line"]}, "mixed_class": False,
                           "cite": h.get("cite", "bare"), "cue": h.get("cue", "")})
    return groups


def build_table(req, per_row, bundle_ok, ref):
    ver = [(n, c[0]) for n, c in req if status_token(c) == "VERIFIED"]
    out = ["| Witness pointer cited for | Cited in section 2.1 as | Cited as | Class against `%s` | Section 2.1 lines | PR numbers in that row | Evidence bundles resolve |" % ref,
           "|---|---|---|---|---|---|---|"]
    for _, rid in ver:
        for g in group_tokens(per_row.get(rid, [])):
            bundles = "; ".join("`%s` %s" % (b.split("/")[-1], "yes" if bundle_ok.get(b) else "NO")
                                for b in g["bundles"]) or "-"
            cited = " / ".join("`%s`" % t for t in sorted(g["tokens"], key=len))
            out.append("| %s | %s | %s: %s | %s | %s | %s | %s |" % (
                rid, cited, g.get("cite", "bare"), (g.get("cue") or "-")[:26], g["class"],
                ", ".join(str(x) for x in sorted(g["lines"])),
                ", ".join("#" + p for p in g["prs"]) or "none", bundles))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--emit")
    ap.add_argument("--scope", default="VERIFIED",
                    help="VERIFIED, all, or a comma list of row ids")
    ap.add_argument("--json")
    args = ap.parse_args()
    root = find_root()
    git = make_git(root)
    rc, out, err = git("show", "%s:%s" % (args.ref, MATRIX_REL))
    if rc != 0:
        print("cannot read the matrix at %s: %s" % (args.ref, err[:160]))
        return 1
    req, hist = parse(out.replace("\r\n", "\n"))
    if args.scope == "all":
        scope = None
        label = "all section 2.1 rows"
    elif args.scope == "VERIFIED":
        scope = {c[0] for _, c in req if status_token(c) == "VERIFIED"}
        label = "VERIFIED rows"
    else:
        scope = {x.strip() for x in args.scope.split(",")}
        label = ",".join(sorted(scope))
    tally, per_row, bundle_ok, matched = census(git, args.ref, req, hist, scope)
    print("ref=%s scope=%s" % (args.ref, label))
    print("requirement_rows=%d history_rows=%d history_rows_matched=%d" % (len(req), len(hist), matched))
    ver_ids = sorted(c[0] for _, c in req if status_token(c) == "VERIFIED")
    print("VERIFIED_rows=%d ids=%s" % (len(ver_ids), ver_ids))
    groups = [g for rid in per_row for g in group_tokens(per_row[rid])]
    commit_groups = [g for g in groups if g.get("cite") in ("commit", "bare")]
    id_groups = [g for g in groups if g.get("cite") == "identifier"]
    off = [g for g in commit_groups if g["class"] != "on main"]
    cite_tally = collections.Counter(g.get("cite", "bare") for g in groups)
    print("pointers=%d " % sum(tally.values()) + " ".join(
        "%s=%d" % (k, tally[k]) for k in CLASS_ORDER if tally[k]))
    print("citations_by_nearest_cue_word=" + " ".join(
        "%s=%d" % kv for kv in sorted(cite_tally.items())))
    print("distinct_objects_cited=%d commit_citations=%d identifier_citations=%d" % (
        len(groups), len(commit_groups), len(id_groups)))
    print("commit_citations_not_on_%s=%d (branch commit off main=%d, not a commit object=%d, "
          "absent from this clone=%d)" % (
        args.ref, len(off),
        sum(1 for g in off if g["class"] == "branch commit off main"),
        sum(1 for g in off if g["class"] == "not a commit object"),
        sum(1 for g in off if g["class"] == "absent from this clone")))
    print("mixed_class_groups=%d" % sum(1 for g in groups if g["mixed_class"]))
    print("distinct_cited_bundles=%d missing_on_ref=%d" % (
        len(bundle_ok), sum(1 for v in bundle_ok.values() if not v)))
    print("rows_in_scope_holding_an_off_main_commit_pointer=%d of %d matched" % (
        len({ln for g in off for ln in g["lines"]}), matched))
    print("")
    for k in CLASS_ORDER:
        if not tally[k]:
            continue
        print("--- %s ---" % k)
        for rid in sorted(per_row):
            for h in per_row[rid]:
                if h["class"] == k:
                    print("  %-9s line=%-4d %s cite=%-10s prs=%s" % (
                        rid, h["line"], h["token"][:12], h.get("cite", "bare"),
                        ",".join(h["prs"]) or "-"))
    if args.emit:
        table = build_table(req, per_row, bundle_ok, args.ref)
        io.open(args.emit, "w", encoding="utf-8", newline="").write("\r\n".join(table) + "\r\n")
        print("\nemitted=%s rows=%d" % (args.emit, len(table) - 2))
        if not args.json:
            print("VERDICT=EMITTED")
    if args.json:
        payload = {"ref": args.ref, "scope": label, "tally": dict(tally), "per_row": per_row,
                   "bundles": bundle_ok, "verified_ids": ver_ids,
                   "history_rows_scanned": len(hist)}
        io.open(args.json, "w", encoding="utf-8", newline="").write(
            json.dumps(payload, indent=1, sort_keys=True) + "\n")
        print("json=%s" % args.json)
    print("VERDICT=MEASURED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

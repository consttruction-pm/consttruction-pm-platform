#!/usr/bin/env python3
"""Static fit of the merge-9 suite's skips, with no pytest process.

The union over the chunk transcripts proves the arithmetic (collected ids + module-level placeholders = executed) but
is silent about *why* an item skipped, because the partition runner used -q. The merge-8 record closed that gap by
fitting each chunk statically and re-running only the mechanism-carrying files of the chunks the fit could not
explain (tools/tools005-suite-skip-close.py over gates/tools005-suite-skip-attribution.txt). This is the first half of
the same contract for merge 9: it derives the residual chunks from THIS union instead of inheriting merge 8's chunk
indices, because two test files were inserted into the sorted list and every chunk boundary after them moved.

Outputs:
  suite-merge9/skip-fit.json      per-chunk fit, the residual set, and the file list for the -rs leg
  suite-merge9/lists/rs-files.txt the mechanism-carrying files to re-run

Every number in the JSON is read from transcripts or from the repository's own test files on this tree; nothing here
runs a test, so it costs no RAM window.
"""

import json
import pathlib
import re
import sys

ROOT = pathlib.Path("C:/Users/SAAM FF/Documents/GitHub/cubi-util002c")
BUNDLE = ROOT / "docs/workspace/evidence/tools005-summary-periods-2026-12-16"
WORK = BUNDLE / "suite-merge9"

DSN = re.compile(r"POSTGRES_DSN|P6_TEST_POSTGRES_DSN|CONSTRUCTION_PM_POSTGRES_DSN")
MECH = re.compile(r"skipif\(|pytest\.skip\(|importorskip\(|xfail\(")


def refuse(msg, code):
    print(f"SKIP_FIT_REFUSED {msg}")
    sys.exit(code)


union_path = WORK / "union-merge9.json"
if not union_path.exists():
    refuse(f"missing {union_path.name} — the suite has not closed yet", 66)

union = json.loads(union_path.read_text(encoding="utf8", errors="replace").split("SUITE_SUM_VERDICT")[0].strip())
if union.get("partition_ok") is not True:
    refuse(f"the union itself did not prove a partition (partition_ok={union.get('partition_ok')})", 65)
if union.get("failed") or union.get("errors"):
    refuse(f"refusing to attribute skips on a red suite (failed={union.get('failed')} errors={union.get('errors')})", 65)

norm = lambda p: p.replace("\\", "/").strip()

ids_file = WORK / "lists" / "ids-from-tree.txt"
if not ids_file.exists():
    refuse("lists/ids-from-tree.txt is missing, so per-file item counts cannot be derived", 66)
per_file = {}
for line in ids_file.read_text(encoding="utf8", errors="replace").splitlines():
    if "::" not in line:
        continue
    per_file.setdefault(norm(line.split("::")[0]), []).append(line)

if len(per_file) == 0:
    refuse("the collected id file names no files at all", 67)

tally = {r["chunk"]: r for r in union["per_chunk"]}
for name, row in tally.items():
    if row.get("tally") == "NO SUMMARY LINE":
        refuse(f"{name} has no summary line, so its skip count is unknown", 67)

lists_dir = WORK / "lists"
chunks = sorted(p for p in lists_dir.iterdir() if re.fullmatch(r"chunk-\d+", p.name))
if len(chunks) != union["chunks"]:
    refuse(f"{len(chunks)} chunk lists on disk but the union unioned {union['chunks']} transcripts", 67)

rows = []
residual_chunks = []
rs_files = []
module_detail = []
for c in chunks:
    idx = c.name.split("-")[1]
    files = [norm(l) for l in c.read_text(encoding="utf8", errors="replace").splitlines() if norm(l)]
    row = tally.get(f"chunk-{idx}.txt")
    if row is None:
        refuse(f"chunk-{idx} has a list but no transcript", 67)
    mod = [f for f in files if f not in per_file]
    for f in mod:
        src = (ROOT / f).read_text(encoding="utf8", errors="replace")
        imp = re.findall(r"importorskip\(\s*[\"']([A-Za-z0-9_.\-]+)[\"']", src)
        if DSN.search(src):
            kind = "dsn-gated"
        elif imp:
            kind = "importorskip:" + ",".join(sorted(set(imp)))
        elif re.search(r"allow_module_level\s*=\s*True", src):
            kind = "module-level skip (no DSN literal, no importorskip)"
        else:
            kind = "UNCLASSIFIED"
        module_detail.append({"file": f, "chunk": f"chunk-{idx}", "kind": kind})
    unknown = [m for m in module_detail if m["chunk"] == f"chunk-{idx}" and m["kind"] == "UNCLASSIFIED"]
    if unknown:
        refuse(f"{unknown[0]['file']} yields no node id and carries no module-level skip marker", 67)
    dsn_items = 0
    dsn_files = 0
    for f in files:
        if f not in per_file:
            continue
        p = ROOT / f
        if not p.exists():
            refuse(f"chunk-{idx} lists {f}, which is not on disk", 67)
        if DSN.search(p.read_text(encoding="utf8", errors="replace")):
            dsn_files += 1
            dsn_items += len(per_file[f])
    reported = row["skipped"]
    residual = reported - len(mod) - dsn_items
    rows.append(
        {
            "chunk": f"chunk-{idx}",
            "files": len(files),
            "reported_skipped": reported,
            "module_placeholders": len(mod),
            "dsn_carrying_files": dsn_files,
            "dsn_carrying_items": dsn_items,
            "residual": residual,
        }
    )
    if residual != 0:
        residual_chunks.append(f"chunk-{idx}")
        for f in files:
            p = ROOT / f
            if p.exists() and MECH.search(p.read_text(encoding="utf8", errors="replace")):
                rs_files.append(f)

fitted = [r["chunk"] for r in rows if r["residual"] == 0]
residual_sum = sum(r["reported_skipped"] for r in rows if r["chunk"] in residual_chunks)
mod_total = sum(r["module_placeholders"] for r in rows)
dsn_items_total = sum(r["dsn_carrying_items"] for r in rows)
if mod_total != union["module_skip_files"]:
    # The union counts no-id files over the same lists; a disagreement means the two read different data.
    refuse(f"module placeholders differ from the union's census: fit={mod_total} union={union['module_skip_files']}", 67)
if union["skipped"] != sum(r["reported_skipped"] for r in rows):
    refuse(f"the per-chunk skip counts do not sum to the union's {union['skipped']}", 67)

rs_files = list(dict.fromkeys(rs_files))
kinds = {}
for m in module_detail:
    kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
if sum(kinds.values()) != mod_total:
    refuse(f"the module placeholder classification covers {sum(kinds.values())} files, the fit found {mod_total}", 67)
(WORK / "lists").mkdir(exist_ok=True)
(WORK / "lists" / "rs-files.txt").write_text("\n".join(rs_files) + ("\n" if rs_files else ""), encoding="utf8", newline="\n")

out = {
    "union_skipped": union["skipped"],
    "module_placeholders": mod_total,
    "module_kinds": kinds,
    "module_detail": module_detail,
    "dsn_items_fitted_globally": dsn_items_total,
    "chunks": len(rows),
    "fitted_chunks": fitted,
    "residual_chunks": residual_chunks,
    "residual_chunks_reported_skips": residual_sum,
    "per_chunk": rows,
    "rs_file_count": len(rs_files),
    "rs_files": rs_files,
}
(WORK / "skip-fit.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf8", newline="\n")

print(f"skip_fit chunks={len(rows)} fitted={len(fitted)} residual={len(residual_chunks)} "
      f"module={mod_total} dsn_items={dsn_items_total} union_skipped={union['skipped']} "
      f"residual_reported_skips={residual_sum} rs_files={len(rs_files)}")
print("module_kinds=" + ", ".join(f"{k}={v}" for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])))
print("residual_chunks=" + " ".join(residual_chunks))
for r in rows:
    if r["residual"] != 0:
        print(f"  {r['chunk']} reported={r['reported_skipped']} module={r['module_placeholders']} "
              f"dsn_items={r['dsn_carrying_items']} residual={r['residual']}")
print("SKIP_FIT_EXIT=0")

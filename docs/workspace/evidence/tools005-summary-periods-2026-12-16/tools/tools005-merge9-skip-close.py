#!/usr/bin/env python3
"""Close the merge-9 skip count with measured reasons and append the block to suite-merge9/suite.log.

Merge 8's record (tools/tools005-suite-skip-close.py) set the standard this reproduces: the union proves the
arithmetic, the static fit (tools/tools005-merge9-skip-fit.py) explains the chunks whose skips are all DSN-shaped, and
a -rs re-run of the mechanism-carrying files names the rest one by one. Nothing here is inherited from merge 8's
numbers: the residual chunk set, the module-placeholder classification, and the reason families all come from this
tree's transcripts, and every sentence written into the log has to add up on its own.

Writes suite-merge9/skip-attribution.json so the summary, matrix and PR body instruments quote a measured field
instead of retyping a constant.
"""

import json
import pathlib
import re
import sys
import datetime

ROOT = pathlib.Path("C:/Users/SAAM FF/Documents/GitHub/cubi-util002c")
BUNDLE = ROOT / "docs/workspace/evidence/tools005-summary-periods-2026-12-16"
WORK = BUNDLE / "suite-merge9"
LOG = WORK / "suite.log"
LEG = BUNDLE / "gates/tools005-merge9-skip-attribution.txt"


def refuse(msg, code=65):
    print(f"SKIP_CLOSE_REFUSED {msg}")
    sys.exit(code)


if not (WORK / "union-merge9.json").exists():
    refuse("the union transcript is missing", 66)
if not (WORK / "skip-fit.json").exists():
    refuse("run tools/tools005-merge9-skip-fit.py first — the residual chunks are not derived yet", 66)

union = json.loads((WORK / "union-merge9.json").read_text(encoding="utf8", errors="replace").split("SUITE_SUM_VERDICT")[0].strip())
fit = json.loads((WORK / "skip-fit.json").read_text(encoding="utf8", errors="replace"))

total = union["skipped"]
module = fit["module_placeholders"]
residual_chunks = fit["residual_chunks"]
residual_reported = fit["residual_chunks_reported_skips"]
kinds = fit["module_kinds"]
if module + residual_reported > total:
    refuse(f"module placeholders + residual chunks ({module}+{residual_reported}) exceed the union's {total}")

fitted_items = total - residual_reported - module
if fitted_items < 0:
    refuse(f"the fit leaves a negative residual for the fitted chunks: {fitted_items}")

grouped = 0
families = {}
leg_tally = None
leg_exit = None
if residual_chunks:
    if not LEG.exists():
        refuse(f"residual chunks {residual_chunks} need a -rs pass; {LEG.name} is missing", 66)
    leg = LEG.read_text(encoding="utf8", errors="replace")
    for n, reason in re.findall(r"^SKIPPED \[(\d+)\] .+?:\d+: (.*)$", leg, re.M):
        reason = reason.strip()
        families[reason] = families.get(reason, 0) + int(n)
    grouped = sum(families.values())
    if grouped != residual_reported:
        refuse(f"the -rs pass names {grouped} skips but the residual chunks reported {residual_reported} — widen the re-run set")
    m = re.search(r"^(\d+) passed, (\d+) skipped[^\n]*$", leg, re.M)
    if not m or int(m.group(2)) != grouped:
        refuse("the attribution leg's own tally does not match its grouped SKIPPED lines")
    leg_tally = m.group(0).strip()
    e = re.search(r"^SKIP_ATTRIBUTION_EXIT=(\d+)$", leg, re.M)
    if not e:
        refuse("the attribution leg transcript has no SKIP_ATTRIBUTION_EXIT line")
    leg_exit = e.group(1)
    if leg_exit != "0":
        refuse(f"the attribution leg exited {leg_exit}")
elif fitted_items != 0:
    refuse(f"no residual chunks were found yet {fitted_items} item-level skips are outside the module placeholders")

dsn_named = sum(c for r, c in families.items() if "DSN" in r)
fork_named = sum(c for r, c in families.items() if "fork" in r.lower() or "inherit" in r.lower())
other_named = grouped - dsn_named - fork_named
if dsn_named + fork_named + other_named != grouped:
    refuse(f"reason families do not close: dsn={dsn_named} fork={fork_named} other={other_named} grouped={grouped}")

module_dsn = kinds.get("dsn-gated", 0)
module_other = module - module_dsn
dsn_family_total = module_dsn + fitted_items + dsn_named
other_reasons = sum(c for r, c in families.items() if "DSN" not in r and "fork" not in r.lower() and "inherit" not in r.lower())
if dsn_family_total + fork_named + other_reasons + module_other != total:
    refuse(
        "the family sentence does not self-count: "
        f"{dsn_family_total} + {fork_named} + {other_reasons} + {module_other} != {total}"
    )

stamp = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
note = [""]
note.append(f"SKIP ATTRIBUTION, appended {stamp}")
note.append(f"{total} skips close as {module} + {fitted_items} + {grouped}.")
note.append(
    f"  {module} module-level collection placeholders: files handed to pytest that yield no :: node id, each worth "
    f"exactly one skipped item. Classified from this tree's sources by tools/tools005-merge9-skip-fit.py: "
    + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]))
    + "."
)
note.append(
    f"  {fitted_items} item-level skips across the {len(fit['fitted_chunks'])} chunks whose static fit closes at residual "
    f"zero ({', '.join(fit['fitted_chunks'])}): for each, module placeholders + collected items in files that read a "
    "POSTGRES_DSN literal equals the chunk's reported skip count exactly, file list by file list."
)
if grouped:
    per_chunk_by_name = {x["chunk"]: x["reported_skipped"] for x in fit["per_chunk"]}
    residual_labels = ", ".join(c + "=" + str(per_chunk_by_name[c]) for c in residual_chunks)
    note.append(
        f"  {grouped} skips in the {len(residual_chunks)} chunks the static fit could not explain "
        f"({residual_labels}). "
        f"Only the {fit['rs_file_count']} mechanism-carrying files of those chunks were re-run with -rs (transcript "
        f"gates/tools005-merge9-skip-attribution.txt): `{leg_tally}`, SKIP_ATTRIBUTION_EXIT={leg_exit}, and the grouped "
        f"SKIPPED lines sum to {grouped} — the same quantity the chunks reported. Named reasons: "
        + "; ".join(f"{c} x {r}" for r, c in sorted(families.items(), key=lambda kv: -kv[1]))
        + "."
    )
else:
    note.append(
        "  0 skips left unexplained by the static fit, so no -rs re-run was needed on this tree; the leg transcript is "
        "absent by that measurement rather than by omission."
    )
note.append(
    f"family totals over the whole {total}: {dsn_family_total} are DSN-shaped ({module_dsn} module placeholders + "
    f"{fitted_items} statically fitted items + {dsn_named} named in the re-run), {fork_named} are fork-start-method "
    f"gates that only pass on a POSIX host, {other_reasons} carry another named reason, and {module_other} are module "
    f"placeholders that are not DSN gates: {dsn_family_total} + {fork_named} + {other_reasons} + {module_other} = "
    f"{dsn_family_total + fork_named + other_reasons + module_other}. No skip is left unattributed, and no skip is "
    "treated as a pass."
)

body = LOG.read_text(encoding="utf8", errors="replace")
if "SKIP ATTRIBUTION, appended" in body:
    print("attribution_already=1 (a block is in suite-merge9/suite.log; not appending twice)")
else:
    with LOG.open("a", encoding="utf8", newline="\n") as fh:
        fh.write("\n".join(note) + "\n")
    print("attribution_appended=1")

out = {
    "measured_utc": stamp,
    "union_skipped": total,
    "module_placeholders": module,
    "module_kinds": kinds,
    "fitted_items": fitted_items,
    "fitted_chunks": fit["fitted_chunks"],
    "residual_chunks": residual_chunks,
    "residual_chunks_reported_skips": residual_reported,
    "named_by_rs_pass": grouped,
    "rs_file_count": fit["rs_file_count"],
    "leg_tally": leg_tally,
    "leg_exit": leg_exit,
    "families": families,
    "family_totals": {
        "dsn": dsn_family_total,
        "fork": fork_named,
        "other_named": other_reasons,
        "module_non_dsn": module_other,
    },
    "self_count": f"{dsn_family_total} + {fork_named} + {other_reasons} + {module_other} = {total}",
}
(WORK / "skip-attribution.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf8", newline="\n")

print(
    f"SKIP9_CLOSE total={total} module={module} fitted_items={fitted_items} named={grouped} "
    f"dsn={dsn_family_total} fork={fork_named} other={other_reasons} module_non_dsn={module_other} "
    f"residual_chunks={len(residual_chunks)}"
)
print("SKIP_ATTR_CLOSE_EXIT=0")

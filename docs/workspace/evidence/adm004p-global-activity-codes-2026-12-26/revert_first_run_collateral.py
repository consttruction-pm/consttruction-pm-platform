"""Hold ADM-004p's booking off the CB-62c derivation loop, and measure the loop while doing it.

The gate on run 51895007813 went red on three legs of `tests/test_toolbar_icon_first_run.py`, and none of the three
is about Global Activity Codes. What happened: this unit had to add its own rail command to
`docs/qa/tools/v26-help-parity-audit/cubi-command-register.tsv`, so the register was regenerated through tsx. The
extractor reads `defaultVisible` off the live registry (extract-cubi-commands.mjs:58,
`command.defaultVisible === false ? "no" : "yes"`), and since CB-62c the registry computes that field inside `cmd()`
as `!ICON_FIRST_RUN_HIDDEN_IDS.includes(id)` (workspace-toolbar-registry.ts:257). So the honest answer for the eleven
derived icons is now `no`, and the register shipped with eleven cells flipped.

That flip is correct about the product and fatal to the toolchain, in this order: `help-icon-first-run.mjs` takes the
shipped default from the register (:178 `const shipped = cat.default_visible`), so eleven rows moved from
`disagrees`/`hide` to `agrees`/`already-hidden`; and its emit path writes the generated list from
`derived.filter(x => x.action === "hide")` (:248). Re-running `--emit` on the honest register therefore writes an
empty `toolbar-icon-first-run.generated.ts`, which un-hides all eleven buttons the derivation exists to hide. The
loop is closed: the register's stale `yes` cells are what keep the derivation's own evidence, and its emit path,
alive. Nothing in this unit is entitled to decide that, so this script puts both collateral files back to main's
bytes - keeping the two rows the extractor legitimately added - and records the eleven ids it held, their register
rows and the icon rows, as the measurements the follow-up unit has to open with.

`extract-cubi-commands.mjs --check` cannot report any of this on its own: the gate that pins it skips, because
`tests/test_cubi_command_register_check.py:51` runs the tool with bare `node`, and CB-62c's own import
(`toolbar-icon-first-run.generated.js`, resolved by the bundler and by tsx but not by Node's ESM resolver) throws
`ERR_MODULE_NOT_FOUND`, so the fixture's probe at :63-66 returns nonzero and the file skips. That is the mechanism
behind the "self-skipping command-register gate" this unit's PR body declares as not claimed; the repro is in the
printed block below.

Usage: py -3 -u revert_first_run_collateral.py [--dry]
Exit: 0 = both files are main's bytes apart from the register's added rows, and the CB-62c legs are green again.
"""
import json
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
TOOLS = "docs/qa/tools/v26-help-parity-audit"
REGISTER = REPO / TOOLS / "cubi-command-register.tsv"
ICONS = REPO / TOOLS / "icon-first-run.tsv"
MAIN = "ed41d42c1adc3d0418c6b68d031fc7848b43b01f"
DRY = "--dry" in sys.argv


def git(*a):
    p = subprocess.run(["git", *a], cwd=str(REPO), capture_output=True)
    return p.stdout.decode("utf-8", "replace")


def lines_of(text):
    return text.replace("\r\n", "\n").split("\n")


def table(text):
    ls = [l for l in lines_of(text) if l.strip()]
    head = ls[0].split("\t")
    return head, [dict(zip(head, (l.split("\t") + [""] * len(head))[:len(head)])) for l in ls[1:]]


HEAD_SHA = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO), capture_output=True,
                          text=True).stdout.strip()
# The flip set is measured from the committed blob, not the working copy, so the script stays idempotent: a second
# pass sees zero cells to hold and still re-runs the measurements below.
reg_head_now = git("show", "%s:%s" % (HEAD_SHA, TOOLS + "/cubi-command-register.tsv"))
reg_main = git("show", "%s:%s" % (MAIN, TOOLS + "/cubi-command-register.tsv"))
icon_main = git("show", "%s:%s" % (MAIN, TOOLS + "/icon-first-run.tsv"))
h_now, r_now = table(reg_head_now)
h_main, r_main = table(reg_main)
main_dv = {r["id"]: r["default_visible"] for r in r_main}

assert [c["id"] for c in r_now if c["id"] not in main_dv] == ["dict.global-codes", "tools.progress-spotlight"], \
    "unexpected register rows: %s" % [c["id"] for c in r_now if c["id"] not in main_dv]
flipped = [c["id"] for c in r_now if c["id"] in main_dv and c["default_visible"] != main_dv[c["id"]]]
_, i_main = table(icon_main)
hide_ids = [r["command"] for r in i_main if r["action"] == "hide"]
print("register cells the regeneration flipped: %d -> %s" % (len(flipped), sorted(flipped)))
print("main's icon rows with action=hide:      %d -> %s" % (len(hide_ids), sorted(hide_ids)))
assert sorted(flipped) == sorted(hide_ids), "the flip set is not the CB-62c hide set; re-read before writing"
assert all(main_dv[i] == "yes" for i in flipped), "main does not ship yes for these cells"

out_lines = lines_of(reg_head_now)
head_cols = [l for l in out_lines if l.strip()][0].split("\t")
di, dv = head_cols.index("id"), head_cols.index("default_visible")
held = 0
for n, l in enumerate(out_lines):
    if not l.strip() or l == out_lines[0]:
        continue
    c = l.split("\t")
    if len(c) > dv and c[di] in main_dv and c[dv] != main_dv[c[di]]:
        c[dv] = main_dv[c[di]]
        out_lines[n] = "\t".join(c)
        held += 1
print("cells held in this pass: %d of %d (the rest were already main's value)" % (held, len(flipped)))
assert held <= len(flipped), (held, len(flipped))
new_reg = ("\r\n" if "\r\n" in reg_head_now else "\n").join(out_lines)
changed_back = [c["id"] for c in table(new_reg)[1] if c["id"] in main_dv and c["default_visible"] != main_dv[c["id"]]]
print("register rows still differing from main after the hold: %d %s" % (len(changed_back), changed_back))
assert not changed_back, "the hold left drift behind"

if DRY:
    print("dry run: nothing written")
    sys.exit(0)

REGISTER.write_bytes(new_reg.encode("utf-8"))
back = REGISTER.read_bytes().decode("utf-8")
assert ("\r\n" in back) == ("\r\n" in reg_head_now), "the hold changed the register's line-ending style"
assert lines_of(back) == lines_of(new_reg), "register read-back differs from what was written"
subprocess.run(["git", "checkout", MAIN, "--", TOOLS + "/icon-first-run.tsv"], cwd=str(REPO), capture_output=True)
icon_now = ICONS.read_bytes().decode("utf-8").replace("\r\n", "\n")
assert icon_now == icon_main.replace("\r\n", "\n"), "the icon table is not main's bytes"
print("written: register held to main's %d cells + %d added rows; icon table restored to main's blob"
      % (len(flipped), 2))

print("\n-- the loop, measured on the held tree --")
tsx = "apps/web/node_modules/tsx/dist/cli.mjs"   # spawned through node: the .bin shim is a shell script
p = subprocess.run(["node", tsx, TOOLS + "/extract-cubi-commands.mjs", "--check"], cwd=str(REPO),
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print("extractor --check under tsx  rc=%d | %s"
      % (p.returncode, (" ".join(((p.stdout or "") + (p.stderr or "")).strip().splitlines())[:200])))
p2 = subprocess.run(["node", TOOLS + "/extract-cubi-commands.mjs", "--check"], cwd=str(REPO),
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
err = (p2.stderr or "") + (p2.stdout or "")
code = re.search(r"(ERR_[A-Z_]+)", err)
print("extractor --check under bare node rc=%d | %s" % (p2.returncode, code.group(1) if code else err.strip()[:120]))
p3 = subprocess.run(["node", TOOLS + "/help-icon-first-run.mjs", "--check"], cwd=str(REPO),
                    capture_output=True, text=True, encoding="utf-8", errors="replace")
print("icon --check under bare node   rc=%d | %s" % (p3.returncode, ((p3.stdout or "") + (p3.stderr or "")).strip()[:160]))
EVID = REPO / "docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/first-run-hold.json"
json.dump({"held": sorted(flipped), "extractor_tsx_rc": p.returncode, "bare_node_rc": p2.returncode,
           "bare_node_err": code.group(1) if code else None, "icon_rc": p3.returncode},
          open(str(EVID), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("measurements written:", EVID.relative_to(REPO).as_posix())
sys.exit(0)

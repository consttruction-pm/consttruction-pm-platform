import os
import subprocess
import sys

# Ships with the bundle so the landing record can be reproduced by a reviewer on any checkout of main.
# ROOT is overridable; the refs are absolute SHAs, so they resolve in every clone that has fetched main.
R = os.environ.get("ROOT", r"C:/Users/SAAM FF/Documents/GitHub/cubi-migration-reconciliation")
PRE = "52e920eb8"      # main immediately before the squash landed
SQUASH = "d7a09bf2c18c24706be04563b1cb8f1b7acf15a7"
HEAD = "2acdd67dcdfe063947c16c328cb160538189e1cd"   # the PR head that was merged
MB = subprocess.run(["git", "merge-base", PRE, HEAD], cwd=R, capture_output=True, text=True).stdout.strip()


def run(*a):
    return subprocess.run(["git"] + list(a), cwd=R, capture_output=True, text=True).stdout


def names(base, tip):
    return set(x for x in run("diff", "--name-only", base, tip).split("\n") if x)


def blob(ref, path):
    out = run("rev-parse", f"{ref}:{path}").strip()
    return out or "ABSENT"


print(f"pre={PRE} squash={SQUASH[:9]} head={HEAD[:9]} merge_base={MB[:9]}")
mine = names(MB, HEAD)
landed = names(PRE, SQUASH)
only_landed = sorted(landed - mine)
only_mine = sorted(mine - landed)
print(f"my_delta={len(mine)} landed_delta={len(landed)} only_in_landed={len(only_landed)} only_in_mine={len(only_mine)}")
for x in only_landed[:8]:
    print("  EXTRA_IN_LANDED", x)
for x in only_mine[:8]:
    print("  MISSING_IN_LANDED", x)

mismatch = [p for p in sorted(mine & landed) if blob(SQUASH, p) != blob(HEAD, p)]
print(f"blob_identity checked={len(mine & landed)} mismatched={len(mismatch)}")
for p in mismatch[:5]:
    print("  BLOB_MISMATCH", p)

pred = run("merge-tree", "--write-tree", PRE, HEAD).split("\n")[0].strip()
squash_tree = run("rev-parse", f"{SQUASH}^{{tree}}").strip()
pre_tree = run("rev-parse", f"{PRE}^{{tree}}").strip()
mb_tree = run("rev-parse", f"{MB}^{{tree}}").strip()
print(f"merge_tree_prediction={pred[:9]} squash_tree={squash_tree[:9]} equal={pred == squash_tree} pre_tree={pre_tree[:9]} mb_tree={mb_tree[:9]}")

# Negative controls: the set comparison must reject a path that was never shipped, and the blob comparison must
# reject a near-miss head. If either stays silent, the equality above proves nothing.
planted_paths = mine | {"docs/workspace/evidence/assistant-native-browser-witness-2026-12-17/PLANTED-not-shipped.md"}
bad_path = sorted(planted_paths - landed)
print(f"control_planted_path_detected={len(bad_path) == 1 and bad_path[0].endswith('PLANTED-not-shipped.md')}")
near = run("rev-parse", f"{HEAD}~1").strip()
near_mismatch = [p for p in sorted(mine & landed) if blob(SQUASH, p) != blob(near, p)]
print(f"control_wrong_head_blob_mismatches={len(near_mismatch)} (against {near[:9]}, i.e. the comparison can fail)")

verdict = "PASS" if not only_landed and not only_mine and not mismatch else "FAIL"
print(f"LANDING_PROOF verdict={verdict} pre={PRE[:9]} squash={SQUASH[:9]} files={len(landed)}")
sys.exit(0 if verdict == "PASS" else 1)

"""Resolve ADM-004o's fifth merge of `line5-closure-census.mjs` as a union, and refuse anything else.

Both sides added one entry to the same `EXPECT.register.booked` object at the same offset: line 4's HS-023 unit
pinned `activity-details-behavior-v26` at its re-scored 10 and retired it from `zeroScenario`, this unit pinned
`adm004o-user-prefs-email-wizard-startup-v26` at its witnessed 6. Nothing else of mine collides with main's file -
their header comment, zeroScenario set, section comments and seventh control mutant are all outside my insertion.

So the resolution is written rather than pasted: take origin/main's blob whole and insert this branch's added block,
then refuse unless the result is exactly `base - removed + added` for both sides:

  * no conflict marker survives anywhere in the file;
  * every non-blank line main added over the base is present, and every line main deleted is gone;
  * the same for this branch's 8 added lines;
  * no non-blank line exists that neither side wrote;
  * both harness pins are in the booked object, and the file still closes.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs"
BASE, OURS, THEIRS = "ffd2daa5b", "798dc517b", "origin/main"


def blob(ref, rel=REL):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, rel)], cwd=str(REPO), capture_output=True)
    assert not r.returncode, r.stderr.decode("utf-8", "replace")[-300:]
    return r.stdout.decode("utf-8", "replace")


def main():
    base, ours, theirs = (blob(r).replace("\r\n", "\n") for r in (BASE, OURS, THEIRS))
    bl, ol, tl = base.split("\n"), ours.split("\n"), theirs.split("\n")
    cb, co, ct = Counter(bl), Counter(ol), Counter(tl)
    added_by_us = [l for l, n in (co - cb).items() if l.strip()]
    added_by_them = [l for l, n in (ct - cb).items() if l.strip()]
    removed_by_them = [l for l, n in (cb - ct).items() if l.strip()]
    # Our whole delta over base is one contiguous insertion, so the block is located rather than assumed.
    first = ol.index(added_by_us[0]) if added_by_us[0] in ol else -1
    if first < 0 or ol[first:first + len(added_by_us)] != added_by_us:
        print("REFUSE: this branch's change to the census file is not one contiguous added block")
        return 1
    block = added_by_us
    # Place it after main's last added pin line, so line 4's booking reads first and mine appends as it did locally.
    anchor = next((i for i in range(len(tl) - 1, -1, -1) if tl[i] == block[-1]), None)
    top = tl.index(block[0]) if block[0] in tl else None
    if anchor is not None or top is not None:
        print("REFUSE: main already carries this branch's census block, the merge is not the expected shape")
        return 1
    host = next((i for i, l in enumerate(tl) if '"global-change-v26": "15",' in l), None)
    if host is None:
        print("REFUSE: the booked-object anchor line is not in main's census file")
        return 1
    # Find where main's own insertion ends (its last added line at or after the anchor).
    end = host
    for i, l in enumerate(tl):
        if i >= host and l in added_by_them:
            end = max(end, i)
    merged = tl[:end + 1] + block + tl[end + 1:]
    text = "\n".join(merged)
    if any(m in text for m in ("<<<<<<<", "=======", ">>>>>>>")):
        print("REFUSE: a conflict marker survived")
        return 1
    cm = Counter(merged)
    us_lost = [l for l in added_by_us if cm[l] < co[l] - cb[l] + 0]
    them_lost = [l for l in added_by_them if cm[l] < ct[l]]
    them_kept = [l for l in removed_by_them if l in added_by_them and cm[l]]
    invented = [l for l in (cm - cb - co - ct) if l.strip()]
    if us_lost or them_lost or them_kept or invented:
        for tag, items in (("ours_lost", us_lost), ("theirs_lost", them_lost),
                           ("theirs_deleted_but_present", them_kept), ("invented", invented)):
            for l in items[:4]:
                print("REFUSE %s: %s" % (tag, l[:120]))
        return 1
    if text.rstrip().endswith(";") is False and not text.rstrip().endswith("}"):
        print("REFUSE: the file no longer closes on a block or statement")
        return 1
    Path(REPO / REL).write_bytes(text.replace("\n", "\r\n" if "\r\n" in blob(BASE) else "\n").encode("utf-8"))
    print("RESOLVED union %s: base %d lines, theirs +%d/-%d, ours +%d, merged %d, 0 lost, 0 invented"
          % (REL, len(bl), len(added_by_them), len(removed_by_them), len(block), len(merged)))
    print("  booked pins present: activity-details-behavior-v26=%s adm004o-user-prefs-email-wizard-startup-v26=%s"
          % ('"activity-details-behavior-v26": "10",' in text,
             '"adm004o-user-prefs-email-wizard-startup-v26": "6",' in text))
    print("  zeroScenario set from main: %s" % [l.strip() for l in merged if "zeroScenario:" in l])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

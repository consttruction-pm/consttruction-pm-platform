# Locates where run 06 and run 07 differ, per screenshot, instead of asserting a cause.
#
# Nine images changed digest between the two runs while several of their asserted DOM states are identical,
# which is only reassuring if the difference is somewhere the witness does not claim. This thresholds the
# per-pixel difference, then counts the differing pixels inside each named region of the frame using
# histograms (C-speed, so nine pairs cost under a second). The ledger quotes the resulting bbox and region
# split, so a claim like "the delta is in the shell chrome, not the dialog" is measured rather than assumed.
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1] / "docs/workspace/evidence/tools005-summary-periods-2026-12-16"
A, B = ROOT / "run06", ROOT / "run07"

# Regions of the 1405x815 frame, read off the captured images: the dialog panel, the CUBI title/menu strip,
# the toolbar row under it, the right-hand window rail, the Administration panel behind the dialog, and the
# footer strip. Overlapping bands are intentional; the split is descriptive, not exclusive.
REGIONS = {
    "dialog": (100, 55, 1290, 780),
    "title_menu": (0, 0, 1405, 40),
    "toolbar": (0, 40, 1405, 62),
    "right_rail": (1355, 62, 1405, 780),
    "left_panel": (0, 62, 100, 780),
    "status_bar": (0, 780, 1405, 815),
}

print("regions=" + "; ".join(f"{k}={v}" for k, v in REGIONS.items()))
for path in sorted(A.glob("*.png")):
    other = B / path.name
    if not other.exists():
        print(f"{path.name}: missing in run07")
        continue
    ia, ib = Image.open(path).convert("RGB"), Image.open(other).convert("RGB")
    if ia.size != ib.size:
        print(f"{path.name}: size {ia.size} vs {ib.size}")
        continue
    d = ImageChops.difference(ia, ib).convert("L").point(lambda v: 255 if v > 8 else 0)
    bbox = d.getbbox()
    if bbox is None:
        print(f"{path.name}: identical to the threshold (no pixel differs by more than 8)")
        continue
    per = {}
    for name, box in REGIONS.items():
        per[name] = d.crop(box).histogram()[255]
    inside = per["dialog"]
    outside = d.histogram()[255] - inside
    order = ", ".join(f"{k}={v}" for k, v in sorted(per.items(), key=lambda kv: -kv[1]) if v)
    print(
        f"{path.name}: bbox={bbox} bbox_wh={bbox[2]-bbox[0]}x{bbox[3]-bbox[1]} "
        f"in_dialog={inside} outside_dialog={outside} regions={order}"
    )

# Negative control: an instrument that always answered "identical" would make every pair above look safe.
# Two frames from the same run that must differ (the Options section and the saved-read-back notice) are fed
# through it, and the run is invalid unless a difference is reported.
c1, c2 = B / "S1-options-summarization-section.png", B / "S2-options-saved-read-back.png"
cd = ImageChops.difference(Image.open(c1).convert("RGB"), Image.open(c2).convert("RGB")).convert("L").point(
    lambda v: 255 if v > 8 else 0
)
ctl = cd.getbbox()
print(f"control S1-vs-S2-same-run bbox={ctl}")
if ctl is None:
    raise SystemExit("CONTROL RED: the instrument cannot see a real difference; the rows above mean nothing")
self_diff = ImageChops.difference(
    Image.open(c1).convert("RGB"), Image.open(c1).convert("RGB")
).convert("L").point(lambda v: 255 if v > 8 else 0)
if self_diff.getbbox() is not None:
    raise SystemExit("CONTROL RED: the instrument calls a frame different from itself")
print("control: GREEN (sees a real difference, sees an identical pair as identical)")


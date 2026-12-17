"""Builds the three planted-leg fixtures the readback is tested against, in separate dirs per control."""
import json
import pathlib
import shutil
import sys

real = pathlib.Path(sys.argv[1]) / "verdict-plant.json"
root = pathlib.Path(sys.argv[2])
base = json.loads(real.read_text(encoding="utf8"))

gap = dict(base)
gap["planted_checks"] = [c for c in base["planted_checks"] if c["scenario"] != "S1-UNKNOWN"]

leak = dict(base)
leak["red_rows"] = sorted(set(base["red_rows"]) | {"S2-PROPOSALS"})

for name, verdict, clean_reds in (
    ("c2-measurement-gap", gap, []),
    ("c3-unexplained-red", leak, []),
    ("c4-red-in-clean-history", leak, ["S2-PROPOSALS"]),
):
    d = root / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    (d / "verdict-plant.json").write_text(json.dumps(verdict), encoding="utf8")
    (d / "verdict-enabled.json").write_text(
        json.dumps({"label": "enabled", "red_rows": clean_reds}), encoding="utf8")
    print(f"{name} measurements={len(verdict['planted_checks'])} reds={verdict['red_rows']} clean_reds={clean_reds}")

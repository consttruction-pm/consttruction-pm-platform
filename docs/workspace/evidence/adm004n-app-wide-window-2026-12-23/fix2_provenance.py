from pathlib import Path

p = Path("D:/Temp/adm004n/patch_provenance.py")
t = p.read_text(encoding="utf-8")
OLD = (
    '    \'"the same commit, because the bundle was rebuilt before the walk: the reserved "\',\n'
    '    \'"the same commit, because $build_reason: the reserved "\',\n'
)
NEW = '    "the same commit, because the bundle was rebuilt before the walk:",\n    "the same commit, because $build_reason:",\n'
assert t.count(OLD) == 1, t.count(OLD)
p.write_text(t.replace(OLD, NEW), encoding="utf-8", newline="")
compile(p.read_text(encoding="utf-8"), str(p), "exec")
print("note-lane fragment narrowed")

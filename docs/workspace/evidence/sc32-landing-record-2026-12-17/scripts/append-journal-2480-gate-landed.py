"""Append the 15:54Z round (carried18's green gate, the two instrument repairs, the evidence bundle, the carry,
the published body, and the squash landing of #2480) to the Line 2 journal.

Same guards as the previous rounds, nothing loosened: the journal is pinned to the byte size measured before this round,
so a concurrent writer is caught rather than woven in; the round passes the Persian scans before append and again as read
back; one heading, at least five bullets, a strictly later timestamp, no CR, and delta == round bytes.

Pin 389017 B is the journal exactly as measured before this round, last heading at 2026-12-17 09:30Z.
"""
import pathlib
import re
import sys

J = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\line2-journal.md")
R = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\journal-round-2480-gate-landed.md")
PIN = 389017
CHECK_ONLY = "--check" in sys.argv

txt = J.read_text(encoding="utf-8")
if len(txt.encode("utf-8")) != PIN:
    print("ABORT journal is %d B, pinned %d - something else wrote it" % (len(txt.encode("utf-8")), PIN))
    sys.exit(1)
round_text = R.read_text(encoding="utf-8")


def scan(body, label):
    bad = []
    stripped = re.sub(r"`[^`]*`", "", body)
    if re.search(r"[一-鿿぀-ヿ]", stripped):
        bad.append("CJK characters outside code spans: %s" % re.findall(r"[一-鿿]+", stripped)[:4])
    if re.search(r"[A-Za-z]{3,}", stripped):
        bad.append("bare Latin outside backticks: %s" % re.findall(r"[A-Za-z]{3,}", stripped)[:6])
    AIDIG = re.compile("[" + "".join(chr(c) for c in range(0x660, 0x66A)) + "]")  # Arabic-Indic digits only
    if AIDIG.search(body):
        bad.append("Arabic-Indic digits: %r" % AIDIG.findall(body)[:6])
    if chr(0x6C0) in body:
        bad.append("U+06C0")
    if chr(0x649) in body:
        bad.append("U+0649")
    if "\r" in body:
        bad.append("carriage return")
    heads = re.findall(r"^## دور", body, re.M)
    if len(heads) != 1:
        bad.append("the round must carry exactly one heading, found %d" % len(heads))
    if len(re.findall(r"^- ", body, re.M)) < 5:
        bad.append("the round has fewer than five bullets, so it is not a full round")
    for m in re.finditer(r"[۰-۹]+[0-9]|[0-9]+[۰-۹]", stripped):
        bad.append("mixed Persian/Latin digits: %r" % m.group(0))
    print("%s: %d lines, longest %d, bullets %d, latin-clean=%s"
          % (label, len(body.split("\n")), max(len(l) for l in body.split("\n")),
             len(re.findall(r"^- ", body, re.M)), not bad))
    for b in bad:
        print("  ! %s" % b)
    return bad


bad = scan(round_text, "new round")
if bad:
    print("ABORT the round text fails its own scans")
    sys.exit(1)
if CHECK_ONLY:
    print("VERDICT: ROUND TEXT CLEAN (not appended, --check)")
    sys.exit(0)
if not round_text.startswith("\n"):
    print("ABORT the round must start with a blank line")
    sys.exit(1)

new_head = [l for l in round_text.split("\n") if l.startswith("## دور")][0]
old_head = [l for l in txt.split("\n") if l.startswith("## دور")][-1]
stamp = lambda h: (re.search(r"(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})Z", h) or re.search("$^", h)).groups()
if stamp(new_head) <= stamp(old_head):
    print("ABORT the new round (%s) is not later than the last one in the journal (%s)" % (new_head[:46], old_head[:46]))
    sys.exit(1)
print("order ok: %s comes after %s" % (new_head[:46], old_head[:46]))

before = len(J.read_bytes())
J.write_text(txt + round_text, encoding="utf-8", newline="\n")
data = J.read_bytes()
after = data.decode("utf-8")
print("appended | %d B -> %d B (delta %d, round is %d B) | CR %d | rounds now %d | lines now %d"
      % (before, len(data), len(data) - before, len(round_text.encode("utf-8")), data.count(b"\r"),
         len(re.findall(r"^## دور", after, re.M)), len(after.split("\n"))))
print("tail heading: %s" % [l for l in after.split("\n") if l.startswith("## دور")][-1][:74])
if len(data) - before != len(round_text.encode("utf-8")):
    print("ABORT the delta does not equal the round size")
    sys.exit(1)
if scan(after[after.rfind("\n## دور"):], "appended tail as read back"):
    print("ABORT the text that landed fails a scan the source passed")
    sys.exit(1)
print("VERDICT: JOURNAL APPEND OK")

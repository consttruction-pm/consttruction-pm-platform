"""Non-ASCII inventory and leak scan for the ledger reconcile files.

Flags anything in the CJK, Hiragana/Katakana, Arabic or Arabic-Indic-digit blocks
and any literal backslash-uXXXX escape. The ledger legitimately uses typographic
glyphs (arrow, section sign, curly quotes, em dash, check marks); an Arabic-block
or CJK codepoint in an English ledger file is a leak. U+0686 (peh) is Persian and
is reported but not flagged when the file is a Persian deliverable — none here are.

Usage: py -3 ledger-glyph-scan.py <file> [...]
"""
import io
import re
import sys
import unicodedata

def scan(path):
    t = io.open(path, encoding="utf-8").read()
    esc = re.findall(r"\\u[0-9a-fA-F]{4}", t)
    bad, inv = [], {}
    for ch in sorted(set(t)):
        o = ord(ch)
        if o < 128:
            continue
        inv["%04X %s" % (o, unicodedata.name(ch, "UNNAMED"))] = t.count(ch)
        if (0x4E00 <= o <= 0x9FFF or 0x3040 <= o <= 0x30FF
                or 0x0600 <= o <= 0x06FF or 0x0FB0 <= o <= 0x0FFF):
            bad.append(("arabic-or-cjk", o, unicodedata.name(ch, "UNNAMED"), t.count(ch)))
    print("== %s ==" % path)
    print("literal_backslash_u_escapes=%d" % len(esc))
    print("non_ascii_inventory=%s" % ", ".join("%s x%d" % (k, v) for k, v in sorted(inv.items())))
    for kind, o, name, n in bad:
        print("LEAK %s U+%04X %s count=%d" % (kind, o, name, n))
    print("verdict=%s" % ("RED" if bad or esc else "CLEAN"))
    return 1 if (bad or esc) else 0


if __name__ == "__main__":
    raise SystemExit(max(scan(p) for p in sys.argv[1:]))

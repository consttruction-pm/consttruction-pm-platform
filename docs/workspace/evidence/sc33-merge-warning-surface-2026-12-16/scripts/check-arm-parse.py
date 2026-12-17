"""Ask PowerShell itself whether a copy of arm-sc33.ps1 parses, and print the token and error counts it reports.

Why: the bundle carries `scripts/arm-sc33.ps1`, and the live lane runs a copy of it. A reader cannot tell from a diff
which one PowerShell 5.1 accepts — the difference is one continuation line, and the failure mode (a leading `+` on a
wrapped string) is exactly the kind of thing a text diff shows but nobody notices. This tool does not run the script, so
it cannot touch the armed queue: it only calls `PSParser::Tokenize`, which reports syntax without executing anything.

Usage:
  python check-arm-parse.py --file <path> [--file <path> ...]
Exits 0 when every named file parses; 1 when any of them has a parse error.

The `B` column is the on-disk file size (ReadAllBytes) and the text is read explicitly as UTF-8. The first version used
`Get-Content -Raw` and recounted the string as UTF-8, which reported a CRLF working copy as ~130 B larger than the LF
blob it came from — a byte column that could not be read next to check-arm-identity.py's `raw B`. Reading UTF-8 also
means the verdict no longer depends on the machine's ANSI codepage.
"""
import argparse
import json
import os
import subprocess
import sys

PS = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
SNIPPET = r"""
$ErrorActionPreference = 'Stop'
$out = @()
foreach ($f in ($env:ARM_FILES -split ';')) {
    $err = $null
    $text = [IO.File]::ReadAllText($f, [Text.Encoding]::UTF8)
    $t = [System.Management.Automation.PSParser]::Tokenize($text, [ref]$err)
    $msgs = @()
    foreach ($e in $err) { $msgs += ('line ' + $e.Token.StartLine + ': ' + $e.Message) }
    $out += [pscustomobject]@{ file = $f; bytes = ([IO.File]::ReadAllBytes($f)).Length; tokens = $t.Count; errors = $err.Count; messages = ($msgs -join ' | ') }
}
$out | ConvertTo-Json -Compress
"""


sys.stdout.reconfigure(encoding='utf-8', newline=chr(10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", action="append", default=[])
    a = ap.parse_args()
    if not a.file:
        raise SystemExit("ABORT name at least one --file")
    for f in a.file:
        if not os.path.isfile(f):
            raise SystemExit("ABORT no such file to parse: %s" % f)
    env = dict(os.environ, ARM_FILES=";".join(os.path.abspath(f) for f in a.file))
    run = subprocess.run([PS, "-NoProfile", "-Command", SNIPPET],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if run.returncode != 0:
        raise SystemExit("ABORT powershell itself failed (%d): %s" % (run.returncode, (run.stderr or run.stdout).strip()[:400]))
    raw = json.loads(run.stdout.strip())
    rows = raw if isinstance(raw, list) else [raw]
    bad = 0
    print("PowerShell %s syntax census (PSParser::Tokenize only — nothing was executed, so no lane was disturbed):"
          % subprocess.run([PS, "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"],
                           capture_output=True, text=True).stdout.strip())
    for r in rows:
        ok = int(r.get("errors", 1)) == 0
        bad += 0 if ok else 1
        print("  %-100s %6d B | %4d tokens | %d parse error(s)%s"
              % (r["file"], r["bytes"], r["tokens"], r["errors"], "" if ok else " -> " + r.get("messages", "")))
    print("VERDICT: %s" % ("ALL NAMED COPIES PARSE" if not bad else "%d COPY(IES) DO NOT PARSE" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

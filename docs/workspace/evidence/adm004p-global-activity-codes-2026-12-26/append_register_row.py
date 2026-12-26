"""Append ADM-004p's witness row to the scenario register as an empty 11-column line.

The register (docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv) is a CRLF TSV whose every line carries exactly
the header's 11 columns, and scenario-register-row-sync.mjs refuses a line whose column count differs. Under the
WS-009/WS-010 rule a new harness arrives with an empty row: status, the counters, the evidence string and the
root cause are all left blank here, and only the sync run over the downloaded CI artifact may write them. That is
what keeps VERIFIED the report's claim instead of a typed one.

The row is built from a field list, never from literal tabs, and the script reads the file back to prove the line
it appended has 11 columns and is the last one.
"""
import pathlib
import sys

REG = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv")
SPEC = "adm004p-global-activity-codes-v26"
NOTE = (
    "New line-1 harness for ADM-004p's tenant-wide Global Activity Codes window (Help v26 ch. 3, printed pp."
    " 145-148, register rows 127-135). Six `await scenario(...)` bodies writing to the harness stem's own artifact"
    " directory so the shared verdict step can find them: the first-run rail and its Customize, one planted"
    " PROJECT-scope activity code proving the window's empty state is a scope filter rather than an unread"
    " dictionary, one POST whose body names the tenant and whose answer names the catalogue sentinel at revision"
    " 0, the same row listed by the tenant's other project with zero writes sent from there, the five controls this"
    " contract cannot store counted against a planted set of the same five, and the viewer press the served"
    " privilege gate refuses with its own code rendered in the window. Sentinel, fixed revision, contract version,"
    " rail rule and the window's three sentences are read out of the shipped modules rather than typed here, so a"
    " rename or a rewrite reddens the walk instead of passing it. The row is created empty under the WS-009/WS-010"
    " rule and this unit scores it from the downloaded CI artifact, so VERIFIED will be the report's claim."
)

raw = REG.read_bytes().decode("utf-8")
assert "\r\n" in raw, "the register is a CRLF file; appending an LF line would mix terminators"
lines = raw.split("\r\n")
header = lines[0].split("\t")
assert len(header) == 11, header
assert not any(l.split("\t")[0] == SPEC for l in lines[1:] if l), "row already exists"
assert "\t" not in NOTE and "\n" not in NOTE
row = [SPEC, "", "", "", "", "", "", "", "", NOTE, ""]
assert len(row) == 11
body = "\r\n".join([l for l in lines if l])
REG.write_bytes((body + "\r\n" + "\t".join(row) + "\r\n").encode("utf-8"))
back = REG.read_bytes().decode("utf-8").split("\r\n")
data = [l for l in back[1:] if l]
print("data rows:", len(data))
print("appended columns:", data[-1].count("\t") + 1)
print("spec:", data[-1].split("\t")[0])
print("filled columns on arrival:", sum(1 for c in data[-1].split("\t")[1:] if c.strip()) - 1)
if data[-1].split("\t")[0] != SPEC:
    sys.exit("the appended row is not the one this script wrote")
sys.exit(0)

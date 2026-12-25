"""Append ADM-004o's register row to the witness register as an empty 11-column line.

The register is a TSV whose every row carries exactly the header's 11 columns; the sync tool refuses a line
whose column count differs, so the row is built from a field list rather than typed with literal tabs.
"""
import pathlib
import sys

REG = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001/docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv")
SPEC = "adm004o-user-prefs-email-wizard-startup-v26"
NOTE = (
    "New line-1 harness for ADM-004o's user tier of the same dialog: the E-mail tab's three groups with their"
    " protocol/port rules, the two Assistance wizard boxes, and the Application Startup options, plus the guided"
    " New Activity and New Resource forms over the flat ones. Six `await scenario(...)` bodies, each writing to its"
    " own artifact directory so the shared verdict step can find it. A mail password is proved absent three ways -"
    " the control is not in the DOM, its name is not in the submitted FormData, and no credential-shaped key lands"
    " in the stored register - and non-vacuously, by planting a `userPrefs.mail.password` input the product does not"
    " ship and showing the same instrument sees it while the register refuses the write and the stored bytes do not"
    " move. The row is created empty under the WS-009/WS-010 rule and this unit scores it from the downloaded CI"
    " artifact, so VERIFIED will be the report's claim."
)

raw = REG.read_bytes().decode("utf-8")
lines = raw.split("\n")
header = lines[0].split("\t")
assert len(header) == 11, header
assert not any(l.split("\t")[0] == SPEC for l in lines[1:] if l), "row already exists"
row = [SPEC, "", "", "", "", "", "", "", "", NOTE, ""]
assert len(row) == 11
assert "\t" not in NOTE and "\n" not in NOTE
assert raw.endswith("\n"), "register must end with a newline before appending"
REG.write_bytes((raw + "\t".join(row) + "\n").encode("utf-8"))
out = REG.read_bytes().decode("utf-8").split("\n")
print("lines", len([l for l in out if l]))
print("appended", out[-2].count("\t") + 1, "columns")
print(out[-2].split("\t")[0])
sys.exit(0)

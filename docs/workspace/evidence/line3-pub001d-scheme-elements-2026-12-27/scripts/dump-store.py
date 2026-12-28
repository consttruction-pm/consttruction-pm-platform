import json
import sqlite3
import sys

sys.path[:0] = [
    "D:/Temp/line3-pub001d-wt/src",
    "D:/Temp/line3-pub001d-wt/tests",
]

from construction_pm.project_website import WebsiteScheme, normalize_scheme_elements  # noqa: E402
from construction_pm.project_website_persistence import (  # noqa: E402
    SqliteProjectWebsiteRegister,
    _scheme_elements_from_row,
)

connection = sqlite3.connect(":memory:")
register = SqliteProjectWebsiteRegister(connection)
elements = normalize_scheme_elements(
    {
        "site-name": {"color": "#1b3a5c", "size": 28, "bold": True},
        "page-heading": {"format_color": "#fff3e0", "x": 12, "y": -4, "font": "serif"},
    }
)
register.save_scheme(
    WebsiteScheme(
        tenant_id="T1",
        scheme_id="ocean",
        name="Ocean",
        elements=elements,
    )
)
stored = connection.execute(
    "SELECT elements_json FROM p6_project_website_scheme WHERE scheme_id='ocean'"
).fetchone()[0]
print("== stored column text:", stored)
back = register.get_scheme("T1", "ocean")
print("== read back:", json.dumps({k: v.as_dict() for k, v in back.elements.items()}, sort_keys=True))

for label, value in [
    ("what step 74 leaves behind", "{}"),
    ("unreadable json", "{not json"),
    ("unknown element", json.dumps({"ghost": {"color": "#fff"}})),
    ("element with no field set", json.dumps({"site-name": {}})),
    ("not an object", json.dumps(["site-name"])),
    ("NULL, defensive", None),
]:
    if value is None:
        print(f"== {label}: reader={_scheme_elements_from_row(value)}")
        continue
    connection.execute(
        "UPDATE p6_project_website_scheme SET elements_json=? WHERE scheme_id='ocean'",
        (value,),
    )
    answered = register.get_scheme("T1", "ocean").elements
    print(f"== {label}: reader={_scheme_elements_from_row(value)} get_scheme={answered}")
print("== scheme columns:", end=" ")
print([row[1] for row in connection.execute("PRAGMA table_info(p6_project_website_scheme)")])

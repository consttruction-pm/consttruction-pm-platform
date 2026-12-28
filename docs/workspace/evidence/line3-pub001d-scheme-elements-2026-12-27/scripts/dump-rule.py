import sys

sys.path[:0] = [
    "D:/Temp/line3-pub001d-wt/tests",
    "D:/Temp/line3-pub001d-wt/src",
    "D:/Temp/line3-pub001d-wt",
]

from test_pub001d_scheme_elements import published_files, rule, service  # noqa: E402

from construction_pm.project_website import ProjectWebsiteError  # noqa: E402

ELEMENTS = {
    "site-name": {"color": "#1b3a5c", "size": 28, "bold": True},
    "page-heading": {"color": "#7a2e12", "format_color": "#fff3e0", "x": 12, "y": -4, "font": "serif", "size": 16, "italic": True},
}

files = published_files(**ELEMENTS)
index = files["index.html"]
print("== files served:", ", ".join(sorted(files)))
print("== site-name rule:", rule(index, "site-name"))
print("== page-heading rule:", rule(index, "page-heading"))
print("== untouched item painted?", "/* scheme-element splash-text */" in index)
activities = files["activities.html"]
print("== page-heading rule on activities.html:", rule(activities, "page-heading"))
print("== page-heading appears once on activities.html:", activities.count("/* scheme-element page-heading */"))

cat = service().catalogue("T1")
print("== catalogue scheme_tabs:", cat["scheme_tabs"])
print("== catalogue element_limits:", cat["element_limits"])
for entry in cat["scheme_elements"]:
    print("   element", entry["value"], "|", entry["tab"], "|", entry["label"], "|", entry["selectors"])

for bad, label in [
    ({"site-name": {"size": 120}}, "size out of range"),
    ({"site-name": {"x": 5000}}, "x out of range"),
    ({"site-name": {"font": "comic"}}, "font outside the vocabulary"),
    ({"site-name": {"shade": "#fff"}}, "unknown field"),
    ({"site-name": {"bold": "yes"}}, "non-boolean flag"),
    ({"ghost": {"color": "#fff"}}, "unknown element"),
]:
    try:
        published_files(**bad)
        print("== refusal", label, "-> NOT REFUSED")
    except ProjectWebsiteError as error:
        print("== refusal", label, "->", error.code, error.detail)

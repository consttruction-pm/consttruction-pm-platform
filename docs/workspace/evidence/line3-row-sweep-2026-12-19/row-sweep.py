"""Line 3 unit ROW-SWEEP: re-measure the six rows the matrix still carries as MISSING/SHELL_ONLY.

Rows: REF-001 (108), REF-002 (109), TOOLS-007 (118), TRK-003 (126), WS-011 (127), PUB-001 (129).

Every number the re-scored cells will claim is produced here, on the ref given as argv[1]
(default origin/main), through `git show` so an uncommitted edit cannot be read as fact. Two kinds
of claim:

  PRESENT  - a coordinate whose line must contain a needle (the cell cites it);
  ABSENT   - a token that must NOT be found anywhere in the swept paths (the gap claims).

An ABSENT claim is only meaningful if the same search machinery can find something that is there,
so each absent sweep is paired with a control token that must come back non-empty. Without the
control, a broken path list would print "no tiling command exists" vacuously.
"""
import io
import re
import subprocess
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REF = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
PAGES = "docs/reference/help/engineering-v26/pages.txt"

_CACHE = {}


def blob(path):
    if path not in _CACHE:
        raw = subprocess.run(["git", "show", "%s:%s" % (REF, path)], capture_output=True)
        if raw.returncode != 0:
            raise SystemExit("no such path at %s: %s" % (REF, path))
        _CACHE[path] = raw.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    return _CACHE[path]


def line_at(path, line, needle, label):
    b = blob(path)
    if line > len(b):
        print("RED %-34s %s:%d past EOF (%d lines)" % (label, path, line, len(b)))
        return 1
    text = b[line - 1]
    ok = needle.lower() in text.lower()
    print("%s %-34s %s:%d -> %s" % ("ok " if ok else "RED", label, path, line, text.strip()[:74]))
    return 0 if ok else 1


def not_at(path, line, needle, label):
    """A coordinate a cell cites as no longer holding: the line must print and must NOT carry the needle.

    Cells that say "the comment moved from :616 to :833" cite a coordinate precisely to disown it, so
    the instrument has to read that line too; otherwise a stale pair of numbers would pass unnoticed.
    """
    b = blob(path)
    if line > len(b):
        print("RED %-34s %s:%d past EOF (%d lines)" % (label, path, line, len(b)))
        return 1
    text = b[line - 1]
    ok = needle.lower() not in text.lower()
    print("%s %-34s %s:%d -> %s" % ("ok " if ok else "RED", label, path, line, text.strip()[:74]))
    return 0 if ok else 1


def grep(pattern, paths, label, want=None, control=None, control_pattern=None, only_files=None):
    """Extended-regex sweep over the given path prefixes; prints count and first hits."""
    out = subprocess.run(["git", "grep", "-inE", "-e", pattern, REF, "--"] + paths,
                         capture_output=True).stdout.decode("utf-8", "replace")
    hits = [l.replace(REF + ":", "") for l in out.split("\n") if l.strip()]
    print("    %-46s hits=%d  pattern=%s" % (label, len(hits), pattern[:46]))
    for h in hits[:3]:
        print("        %s" % h[:140])
    bad = 0
    if want is not None:
        if want == "zero" and hits:
            print("RED %-46s expected none, got %d" % (label, len(hits)))
            bad = 1
        if want == "many" and not hits:
            print("RED %-46s expected hits, got none" % (label))
            bad = 1
    if only_files is not None:
        owners = sorted({h.split(":", 1)[0] for h in hits})
        if not owners or owners != sorted(only_files):
            print("RED %-46s hits confined to %s, expected %s" % (label, owners or "none", sorted(only_files)))
            bad = 1
        else:
            print("ok  %-46s all %d hits confined to the named file(s)" % (label + " owners", len(hits)))
    if control is not None:
        cout = subprocess.run(["git", "grep", "-inE", "-e", control_pattern, REF, "--"] + control,
                              capture_output=True).stdout.decode("utf-8", "replace")
        chits = [l for l in cout.split("\n") if l.strip()]
        print("    %-46s control=%d (%s)" % (label + " control", len(chits), control_pattern[:28]))
        if not chits:
            print("RED %-46s control found nothing - the sweep is vacuous" % label)
            bad = 1
    return bad


red = 0
print("ROW SWEEP on %s" % REF)
print("=" * 96)

print("\n[REF-001] Projects register Source Project field (Help p.24 of 61)")
red += line_at("apps/web/src/scenario-api.ts", 213, "One register row's Source Project answer", "contract docstring")
red += line_at("apps/web/src/scenario-api.ts", 750, "getSourceLinks", "batch read method")
red += line_at("apps/web/src/scenario-api.ts", 761, "/api/scenario/source-links", "route asked")
red += line_at("apps/web/src/main.ts", 473, "Source Project column", "prefetch header")
red += line_at("apps/web/src/main.ts", 6352, "scenarioSourceLink:", "view handover")
red += line_at("apps/web/src/workspace-view.ts", 4177, "Source Project", "register header cell")
red += line_at("apps/web/src/workspace-view.ts", 3260, "scenarioSourceLink?", "view option type")
red += line_at("apps/web/src/workspace-view.test.ts", 4083, "read-only label", "client test")
red += line_at("apps/web/src/workspace-view.test.ts", 4110, "contenteditable", "no-editor control")
red += grep(r"data-project-source-link", ["apps/web/src/workspace-view.ts"], "painted cell marker", want="many")
# The Customize half of the Help procedure: no register column chooser exists, so the column is
# unconditional. Control token proves the same machinery sees the columns dialog elsewhere.
red += grep(r"Available Options", ["apps/web/src/workspace-view.ts"], "no Available Options in the register",
            want="zero", control=["apps/web/src/p6-columns-dialog.ts"], control_pattern=r"Selected Options")

print("\n[REF-002] Contributor module access (Help p.24 of 61, note)")
red += line_at("src/construction_pm/security_privileges.py", 1036, "MODULES", "module catalogue")
red += line_at("src/construction_pm/security_privileges.py", 1038, "engineering", "module 1")
red += line_at("src/construction_pm/security_privileges.py", 1046, "enterprise", "module 2")
red += line_at("src/construction_pm/security_privileges.py", 1055, "MODULE_KEYS", "keys derived")
red += line_at("src/construction_pm/security_profiles.py", 464, "user_module_access", "storage table")
red += line_at("src/construction_pm/security_profiles.py", 1755, "def effective_module_access", "resolver")
red += line_at("src/construction_pm/privilege_gates.py", 110, "MODULE_ACCESS_DENIED", "gate code")
red += grep(r'"granted": |granted: bool|module_key: str', ["src/construction_pm/security_profiles.py"],
            "boolean grant shape", want="many")
# What the row needs and the product lacks: a Contributor *level* and privilege-overriding refusals.
# The token does exist in the tree, but only as translation prose in the knowledge module, so the
# claim is scoped: zero inside the security plane, and every tree hit confined to that one file.
red += grep(r"contributor", ["src/construction_pm/security_privileges.py",
                             "src/construction_pm/security_profiles.py",
                             "src/construction_pm/privilege_gates.py",
                             "src/construction_pm/user_directory.py"],
            "no contributor level in the security plane", want="zero",
            control=["src/construction_pm/security_profiles.py"], control_pattern=r"module_access")
red += grep(r"contributor", ["src/construction_pm"], "tree hits confined to translation prose",
            only_files=["src/construction_pm/knowledge/translations.py"])

print("\n[TOOLS-007] Tools > Visualizer launch (Help Ch.14 pp.3-4 of 31)")
red += line_at("src/construction_pm/administration_persistence.py", 1007, "visualizer_login", "consent token")
red += line_at("src/construction_pm/administration_persistence.py", 1015, "Visualizer login", "consent label")
red += grep(r"visualizer", ["src/construction_pm"], "server-side traces", want="many")
red += grep(r"launch.{0,24}visualizer|visualizer.{0,24}launch", ["src", "apps/web/src"],
            "no launch command anywhere", want="zero",
            control=["apps/web/src/workspace-desktop-shell.ts"], control_pattern=r'id: "tools\.')

print("\n[TRK-003] Resource Explorer window (Help Ch.8 p.12 of 31)")
red += line_at("src/construction_pm/resource_explorer.py", 66, "RESOURCE_EXPLORER_VERSION", "module version")
red += line_at("src/construction_pm/resource_explorer.py", 538, "class ResourceExplorerService", "service")
red += line_at("src/construction_pm/resource_explorer.py", 1186, "class ResourceExplorerAPI", "api facade")
red += line_at("src/construction_pm/http/project_lifecycle_routes.py", 5123, "_resource_explorer_api is not None", "route guard")
red += line_at("src/construction_pm/http/project_lifecycle_routes.py", 5164, "self._resource_explorer_api.read(", "route read")
red += line_at("src/construction_pm/http/production_composition.py", 1140, "ResourceExplorerAPI(", "composition")
red += line_at("src/construction_pm/http/production_composition.py", 1400, "resource_explorer_api=resource_explorer_api", "handover")
red += line_at("apps/web/src/workspace-tracking.ts", 796, "loadResourceExplorer(", "client read")
red += line_at("apps/web/src/resource-explorer.ts", 1, "", "client module exists")
red += grep(r"^def test_", ["tests/test_resource_explorer.py"], "python tests", want="many")
red += grep(r"^test\(", ["apps/web/src/resource-explorer.test.ts"], "client tests", want="many")

print("\n[WS-011] Tile windows horizontally / vertically (Help Ch.1 p.7 of 93)")
red += grep(r"tile", ["apps/web/src/workspace-desktop-shell.ts", "apps/web/src/main.ts"],
            "no tile word in the window menus", want="zero",
            control=["apps/web/src/workspace-desktop-shell.ts"], control_pattern=r'"view\.')
red += grep(r"tile", ["apps/web/src", "src/construction_pm"], "every tile hit in the product",
            want="many")
red += grep(r"cascade", ["apps/web/src/workspace-desktop-shell.ts"], "no window cascade either",
            want="zero", control=["apps/web/src/workspace-desktop-shell.ts"], control_pattern=r'command: "dialog\.')

print("\n[PUB-001] Project Web Site publisher (Help Ch.15 pp.1-5 of 5)")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 1806, "Project Web Site", "Tools menu row")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 1800, "no web tier", "divergence comment")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 833, "layout snapshots", "not-exposed comment")
red += line_at("src/construction_pm/security_privileges.py", 790, "publish_project_website", "privilege verb")
red += line_at("src/construction_pm/application/project_lifecycle.py", 251, "normalize_project_website_url", "url validator")
red += grep(r"publish_project_website", ["src/construction_pm"], "privilege verb, its only server use",
            only_files=["src/construction_pm/security_privileges.py"])
# The publisher half Help pp.1-5 of 5 describes: no route writes a project web site, and the only
# "scheme list" phrase in the server belongs to ADM-005's Exception Site List copy, not a publisher.
red += grep(r"published scheme|scheme list", ["src/construction_pm"],
            "scheme-list phrase belongs to ADM-005 only",
            only_files=["src/construction_pm/exception_sites.py"])
red += grep(r"publish.{0,24}(web ?site)|(web ?site).{0,24}publish", ["src/construction_pm/http"],
            "no publisher service, scheme list or delete", want="zero",
            control=["src/construction_pm/http"], control_pattern=r"resource.explorer")

print("\n[Help anchors cited by the re-scored cells]")
pages = blob(PAGES)
for anchor, needle in [(15626, "Contributor module access"), (15642, "displaying the name of the Project ID")]:
    text = pages[anchor - 1] if anchor <= len(pages) else ""
    ok = needle in text
    print("%s pages.txt:%d -> %r" % ("ok " if ok else "RED", anchor, text.strip()[:74]))
    red += 0 if ok else 1

print("\n[cell shape: the six rows the unit rewrites]")
mx = blob(MATRIX)
for i, l in enumerate(mx, 1):
    c = [x.strip() for x in l.split("|")]
    if len(c) > 2 and c[1] in ("REF-001", "REF-002", "TOOLS-007", "TRK-003", "WS-011", "PUB-001"):
        print("    %s line %d  %-10s cell=%d bytes, %d raw pieces, leads %s"
              % (MATRIX, i, c[1], len(c[6].encode("utf-8")), len(c), c[6][:22]))

print("\n[extra coordinates and counts the re-scored cells cite]")
for p in ["src/construction_pm/resource_explorer.py", "tests/test_resource_explorer.py",
          "tests/test_resource_explorer_production_composition.py",
          "apps/web/src/resource-explorer.test.ts", "apps/web/src/workspace-desktop-shell.ts",
          "apps/web/src/workspace-tracking.ts"]:
    print("    %-62s lines=%d" % (p, len(blob(p))))
red += line_at("src/construction_pm/resource_explorer.py", 69, "EXPLORER_VIEWS", "the two views")
red += line_at("src/construction_pm/resource_explorer.py", 118, "EXPLORER_SCALES", "time-phased scales")
red += line_at("src/construction_pm/http/project_lifecycle_routes.py", 5171, "from_query", "query contract")
red += line_at("src/construction_pm/security_profiles.py", 1132, "def set_module_access", "grant writer")
red += line_at("src/construction_pm/security_profiles.py", 1138, "granted: bool", "boolean grant")
red += line_at("src/construction_pm/privilege_gates.py", 1002, "stored_module_access", "gate read")
red += line_at("src/construction_pm/p6_code_reference.py", 1362, "DOC-PRO-VISUALIZER-V26", "visualizer doc entry")
red += line_at("apps/web/src/scheduling-reference-catalog.generated.ts", 1898, "DOC-PRO-VISUALIZER-V26", "generated copy")
red += line_at("src/construction_pm/exception_sites.py", 61, "scheme list", "ADM-005 copy owns the phrase")
red += line_at("apps/web/src/workspace-view.ts", 4121, "data-project-source-link", "the painted cell")
red += line_at("apps/web/src/workspace-view.test.ts", 4113, "both register languages", "bilingual header test")
red += line_at("apps/web/src/scenario-api.ts", 222, "ScenarioSourceLink = Readonly", "read-only link type")
red += line_at("apps/web/src/main.ts", 2701, "prefetchScenarioSourceLinks", "refresh after create")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 1420, "view.fields", "first view menu id")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 1498, "view.bottom-details", "a late view menu id")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 3198, "dialog.publish-announcement", "command dispatch")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 4177, "publish-announcement", "dialog mount")
red += grep(r'id: "(view|window|tools)\.', ["apps/web/src/workspace-desktop-shell.ts"],
            "menu ids in the view/window/tools families", want="many")
red += grep(r"^def test_", ["tests/test_resource_explorer_production_composition.py"],
            "composition tests counted for the trk003 inventory", want="many")
red += grep(r"publish_project_website", ["src/construction_pm/http", "src/construction_pm/application",
                                        "apps/web/src"], "verb never reached by a route, service or client",
            want="zero",
            control=["src/construction_pm/http"], control_pattern=r"resource.explorer")

print("\n[coordinates the re-scored cells cite that the blocks above do not print]")
red += line_at("apps/web/src/workspace-view.ts", 4122, "data-project-source-link-empty", "the empty-state half of the cell")
red += line_at("apps/web/src/scenario-api.test.ts", 590, "one contract-checked batch read", "batch-read test")
red += line_at("apps/web/src/p6-columns-dialog.ts", 364, "Selected Options", "the dialog that owns the chooser label")
red += line_at("docs/reference/help/engineering-v26/pages.txt", 15635, "Enterprise menu, select Projects", "Help procedure step 1")
red += line_at("docs/reference/help/engineering-v26/pages.txt", 15636, "Columns, then select Customize", "Help procedure step 2")
red += line_at("docs/reference/help/engineering-v26/pages.txt", 15643, "read-only", "Help procedure step 5")
red += line_at("apps/web/src/enterprise/pages/home.ts", 47, "cubi-hero-grid", "tile word: hero grid host")
red += line_at("apps/web/src/enterprise/pages/home.ts", 101, "function tile", "tile word: hero card helper")
red += line_at("apps/web/src/enterprise/pages/home.ts", 102, "cubi-hero-tile", "tile word: the hero card class")
red += line_at("apps/web/src/enterprise/styles.ts", 311, "cubi-hero-grid", "tile word: hero grid CSS")
red += line_at("apps/web/src/enterprise/styles.ts", 312, "cubi-hero-tile", "tile word: hero tile CSS")
red += line_at("apps/web/src/enterprise/styles.ts", 314, "cubi-hero-tile span", "tile word: hero tile label CSS")
red += line_at("apps/web/src/enterprise/icons.ts", 34, "generic tile", "tile word: icon comment")

print("\n[range endpoints and moved-away coordinates the cells cite]")
# Range endpoints count as citations: a cell writing "security_privileges.py:1036-1053" claims the tuple
# closes at 1053, and "security_profiles.py:464-471" claims the grant table's key line at 471.
red += line_at("docs/reference/help/engineering-v26/pages.txt", 15628, "delete resource assignments",
               "Contributor note, last line of the range")
red += line_at("src/construction_pm/security_privileges.py", 1053, ")", "MODULES tuple closes here")
red += line_at("src/construction_pm/security_profiles.py", 471, "PRIMARY KEY", "user_module_access key line")
red += line_at("src/construction_pm/http/production_composition.py", 1137, "persisted",
               "composition comment names the persisted rows")
red += line_at("apps/web/src/workspace-tracking.ts", 915, "printed p. 13", "clicked-element page citation")
red += line_at("apps/web/src/workspace-tracking.ts", 1106, "printed p. 13", "second clicked-element citation")
# pub001 re-pinned three coordinates: the two cited as left behind must print without the web-site words,
# and the Help p.16 comment plus the URL validator's refusal lines must print with them.
red += not_at("apps/web/src/workspace-desktop-shell.ts", 616, "web site", "old not-exposed coordinate moved")
red += not_at("apps/web/src/workspace-desktop-shell.ts", 1403, "web tier", "old not-exposed coordinate moved")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 1794, "Help p.16", "Tools > Publish comment")
red += not_at("src/construction_pm/administration_persistence.py", 987, "visualizer_login",
              "consent coordinate no longer here")
for n in (133, 251, 261, 266, 270, 272, 274):
    needle = "MAX_PROJECT_WEBSITE_URL" if n == 133 else (
        "normalize_project_website_url" if n == 251 else "PROJECT_WEBSITE_URL_INVALID")
    red += line_at("src/construction_pm/application/project_lifecycle.py", n, needle,
                   "website url validator line %d" % n)

print("\n[WS-011 the surface Help actually names: tab groups, not a tile word]")
# Help p.7 of 93 tiles windows through View > Tab Groups, so the honest absence claim is about the
# tab-group plane. The control token is the tab strip the product does have, proving the same search
# machinery sees window tabs when they exist.
red += grep(r"tab ?groups?", ["apps/web/src", "src/construction_pm"],
            "no tab group anywhere in the product", want="zero",
            control=["apps/web/src/workspace-desktop-shell.ts"], control_pattern=r"data-window-tab")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 2150, "data-window-tab", "one tab strip, no groups")
red += line_at("apps/web/src/workspace-desktop-shell.ts", 4554, "Pointer reordering",
               "drag reorders tabs, it does not split them")
for n, needle in [(1719, "by opening multiple tab groups"), (1725, "same window tab in more"),
                  (1726, "maximum of one tab group"), (1739, "New Horizontal Tab Group"),
                  (1754, "New Vertical Tab Group"), (1763, "Merge all Tab Groups"),
                  (1767, "horizontal splitter bar")]:
    red += line_at(PAGES, n, needle, "Help tiling procedure line %d" % n)

print("\n[negative controls: the sweep must be able to say no]")
planted = line_at("apps/web/src/workspace-view.ts", 5, "Source Project", "control planted wrong line")
if planted != 1:
    print("RED control failed: a planted wrong coordinate came back clean")
    red += 1
else:
    print("ok  control: planted wrong line reported RED")
bogus = grep(r"data-project-source-link", ["apps/web/src/workspace-view.ts"],
             "control token that is present", want="zero")
if bogus != 1:
    print("RED control failed: a present token satisfied an absence claim")
    red += 1
else:
    print("ok  control: present token refused by the same absence claim")
# The not_at predicate needs its own refusal: a needle that really is on the line must come back RED,
# otherwise every "the coordinate moved away from :N" claim in a cell would pass on an empty read.
moved = not_at("apps/web/src/workspace-desktop-shell.ts", 1806, "Project Web Site", "control needle present")
if moved != 1:
    print("RED control failed: a needle on the cited line satisfied a moved-away claim")
    red += 1
else:
    print("ok  control: needle on the cited line refused by the moved-away claim")
misowned = grep(r"data-project-source-link", ["apps/web/src/workspace-view.ts"],
                "control owners of a present token", only_files=["apps/web/src/main.ts"])
if misowned != 1:
    print("RED control failed: a planted owner file passed the confinement claim")
    red += 1
else:
    print("ok  control: planted owner file refused by the same confinement claim")

print("\nSWEEP VERDICT red=%d" % red)
sys.exit(1 if red else 0)

# ADM-005 — Define Clickable Websites (Admin Preferences > Exception Site List)

Matrix row 130, line 3, unit branch `feat/line3-adm005-clickable-websites`, branched from landed main
`2491fb788` (the commit after TOOLS-003's own landing `8029bf5d5` plus its docs record `#2488`).

Authority: *P6 Professional Help* G57535-02, two printed pages of one capability —

* Ch. 12 "Defining Administrative Preferences (P6 Professional Only)", section **Define Clickable
  Websites**, corpus **24734-24788**, footer `Page 4 of 49` at corpus 24777.
* Ch. 14 dialog-box reference, **Exception Site List tab - Admin Preferences dialog box (P6 Professional
  Only)**, corpus **31243-31297**, footer `Page 62 of 187` at corpus 31273.

Every phrase below was read out of the committed corpus text by
`adm005-help-citations-verify.py` (`CITATION_VERIFY quotes=26 problems=0 controls_fired=4/4
controls_ok=True`), which splits the corpus on `\n` only — the file holds 815 control breaks that
`str.splitlines()` would count as line ends and every citation would move by hundreds. The verifier caught
one wrapped sentence of its own: "You can edit a website in this list by double clicking on it" spans
31251-31252, not 31252 alone. That is the same class of defect the TOOLS-003 citation sweep fixed, found
here before any code was written against it.

## 1. What the two printed pages actually require

Read as one specification, p. 4 gives the procedure and the template rules, p. 62 gives the tab's controls.

| Requirement | Corpus | Words |
| --- | --- | --- |
| The list is defined in Admin Preferences, on a tab named Exception Site List | 24742-24743 | "Choose Admin, Admin Preferences." / "Click the Exception Site List tab." |
| A row is added with Add and typed | 24744 | "Click Add and enter the website." |
| Each row carries a checkbox that decides whether users can use it | 24745, 31250 | "Mark the checkbox next to a website to make it clickable by users." / "Checkbox: Marked websites are launchable by users." |
| The list is sortable, and a row is edited by double-clicking it | 31251-31252 | "Site list: Displays a sortable list of sites you want to allow users to be able to launch. You can edit a website in this list by double clicking on it." |
| Add and Delete are the list's other two controls | 31253-31254 | "Add: Select to add a website to the list." / "Delete: Removes the selected website." |
| A user reaches a site from three record surfaces, by double-clicking and choosing Launch | 24735-24737 | "you can launch from user defined fields (UDFs), projects websites, and Notebook topics, by double clicking on the website and selecting Launch" |
| In an editable text field, right-click offers launch **or copy** | 24738-24739 | "For any text field in edit mode, users can right click on the website, then choose to either launch or copy the site." |
| Paths hold no literal space; `%20` stands for one | 24747-24748 | "Website paths cannot contain spaces. You can include %20 in a path to represent a space." |
| Wildcards are allowed, including whole-scheme entries | 24749-24750 | "Wildcards are allowed. For example, you can add https://* and http://*" |
| A template must begin with one of six schemes | 24752-24753 | "https:// http:// ftps:// ftp:// mailto: telnet://" |
| A plain template covers itself and anything below its path, not another scheme, not another path | 24754-24762 | the `https://www.magnacorp.com/document` example and its two refusals |
| A wildcarded host needs something between the scheme and the host | 24768-24771 | "because the template requires there to be something between https:// and magnacorp.com." |
| A **selected** wildcard beats an **unselected** exact entry that matches it | 24782-24787 | "A selected item with a wildcard in the site allow list overrides an unselected item if it matches the template specified with the wildcard." with the `https://*.magnacorp.com` / `https://apps.magnacorp.com` worked pair |

## 2. Code as found on main (the reason this row must not be re-scored MISSING)

The rule engine exists and is tested. `src/construction_pm/exception_sites.py` (216 lines) holds
`normalize_site_template` (58-77: scheme list, no-space rule, non-empty), `site_template_matches` (80-102:
`*` = `[^/?#]+`, prefix-plus-below semantics, case-insensitive, a url holding a space matches nothing),
`ExceptionSite` (105-113: `template`, `is_launchable`), `parse_exception_sites` (116-151: a row is the pair
or a bare string, and one rule-breaking entry refuses the whole list), `sites_to_json` /
`sites_from_json` (154-185: the stored array, and an unreadable cell meaning "no list"), and
`resolve_site_launchable` (188-204: a matching marked entry makes a site launchable; the wildcard override
falls out of that single rule). Its module docstring already quotes the printed pages.

Persistence and the write path are wired: `administration_persistence.py` stores the column
(`sites_to_json` at 2002 and 3412, read back with `sites_from_json` at 1914 and 3333), and the administrative
options payload carries the field — `project_lifecycle_routes.py:7583` keeps `exception_sites` inside the
`AdministrationPreferences` construction, beside the other Options-tab fields, with the printed rules cited
in the comment at 7576-7582. `tests/test_exception_sites_v26.py` and
`tests/test_admin_general_options_v26.py` cover the schemes, `%20`, both worked examples, the
wildcard-stops-at-`/` decision, marked-only launchability, the override, the round-trip, and a malformed
payload refusing the list.

What does not exist, verified on `2491fb788` rather than assumed:

* **No consumer of the decision.** `grep -rn "resolve_site_launchable" src --include="*.py"` returns two
  lines only — the definition at `exception_sites.py:188` and its own `__all__` entry at `:212` — so the rule
  is never asked about a real record. The tests call it 11 times; the product never does.
* **No client surface at all.** `grep -rn "exception_sites|exceptionSites|Exception Site" apps/web/src
  apps/web/e2e` returns zero hits, and the Admin Preferences dialog in `workspace-administration.ts`, which
  does read and write `/preferences` (GET at 568, PUT at 585, `invalid_document_types` at 450/613), has no
  Exception Site List tab in its `AdminPreferences` shape.
* **No launch or copy gesture over the three record surfaces.** The project-website input exists
  (`main.ts:1296-1303` `website_url`, `dataset.projectWebsite`), so at least one of Help's three surfaces is
  present in this deployment; nothing on it is clickable in Help's sense.

## 3. Scope this unit builds (no reduction from row 130's capability)

Row 130's capability is "Website dictionary and its use from records", and its proof is "A defined website
is stored, listed, and a record referencing it opens the right URL". Stored is done. So the unit is:

1. **Served list, served decision.** A route family under the administration preferences path that reads the
   ordered rows with their revision, writes the tab's rows through the same revision-guarded preferences
   write that already keeps `exception_sites`, and answers `is this url launchable` from
   `resolve_site_launchable` — the product's own rule, so the browser never re-implements matching and
   cannot disagree with the server. Privilege-gated the way the rest of Admin Preferences is.
2. **The tab itself**, with exactly the four printed controls: sortable list, per-row checkbox, Add, Delete,
   plus double-click to edit a row (31251-31252), and the six-scheme / no-space rules surfaced as the reason
   a typed template is refused rather than as a silent rejection.
3. **The gesture**: double-click a website shown from a record to get Launch, and right-click in an editable
   text field to get Launch or Copy, offered only when the served decision says the site is launchable.
   Where a record surface in this deployment has no website field, that is recorded as a divergence with the
   Help line named, not silently dropped.

Decisions to leave to the owner (recorded, not decided here) will be numbered D1.. in §5 once the design is
in place — the first is already visible: Help's list is a *Windows* exception-site list whose launch means
starting the desktop browser, while this deployment is a browser application, so "launch" here means the
product opening the URL, and no process is spawned. That is the same D1 shape TOOLS-003 left open.

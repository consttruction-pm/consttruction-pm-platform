"""The Exception Site List rule of Admin Preferences > Options (P6 Professional).

Every sentence quoted below was read off the page that prints it, and each page is named
by its own printed footer. ADM-004k re-measured these addresses on 2026-12-22
(``tests/test_admin_preferences_limit_pages_v26.py``) because this module's first draft
quoted paraphrases inside quotation marks and gave the procedure page for rules the
field page prints: no guide contains "The site templates must begin with one of the
following", "Site list paths cannot contain spaces. Use %20 in place of a space." or
"Displays a sortable list of websites", and the two state rules are not on the procedure
page at all.

The tab's field page is G57535-02 ch. 14 printed p. 62 of 187: "The Exception Site List
tab enables you to specify a list of websites that users can launch when displayed in user
defined fields (UDFs), projects websites, or Notebook topics, by double clicking on the
website and selecting Launch.", "Checkbox: Marked websites are launchable by users." and
"Site list: Displays a sortable list of sites you want to allow users to be able to
launch. You can edit a website in this list by double clicking on it." The procedure -
"Mark the checkbox next to a website to make it clickable by users." - is G57535-02 ch. 12
printed p. 4 of 49, repeated as G57530-01 ch. 4 printed p. 2 of 7, and both of those pages
carry the same rules block quoted below.

Everything in this module is read off those printed pages, and nothing else:

* A path has to name a scheme. p. 4 of 49, p. 62 of 187, p. 2 of 7: "Website paths must
  begin with any of the following: https:// http:// ftps:// ftp:// mailto: telnet://"
* A path cannot hold a literal space, on the same three pages: "Website paths cannot
  contain spaces. You can include %20 in a path to represent a space."
* Wildcards are allowed, on the same three: "Wildcards are allowed. For example, you can
  add https://* and http://* to allow all sites that begin with these roots to be
  launchable."
* The override rule, printed as its own paragraph on G57535-02 ch. 12 printed p. 5 of 49,
  on ch. 14 printed p. 63 of 187 and on G57530-01 ch. 4 printed p. 2 of 7 - and nowhere on
  the field page that defines the checkbox: "A selected item with a wildcard in the site
  allow list overrides an unselected item if it matches the template specified with the
  wildcard."

The worked examples printed beside those rules are the tests of this module rather than
paraphrases of it: ``https://www.magnacorp.com/document`` covers itself and
``https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ`` but not ``http://`` (a different
scheme) and not ``https://www.magnacorp.com/projectnano/document`` (a different path);
``https://*.magnacorp.com`` covers ``https://www.magnacorp.com``,
``https://server.magnacorp.com/user/942374/my-drive`` and
``https://apps.magnacorp.com/development/projectnano`` but not ``https://magnacorp.com``,
"because the template requires there to be something between https:// and magnacorp.com".
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# Printed on ch. 12 p. 4 in exactly this order.
SITE_TEMPLATE_SCHEMES: tuple[str, ...] = (
    "https://",
    "http://",
    "ftps://",
    "ftp://",
    "mailto:",
    "telnet:",
)

# A wildcard covers one run of characters inside one path segment: the printed example
# refuses https://magnacorp.com for the template https://*.magnacorp.com because "the
# template requires there to be something between https:// and magnacorp.com", and a
# wildcard that crossed "/" would make the printed prefix examples meaningless.
_WILDCARD = "[^/?#]+"


def normalize_site_template(value: object) -> str | None:
    """Return the stored form of a typed template, or None when p. 4 rejects it.

    Only the three printed rules are enforced here: the scheme list, "paths cannot
    contain spaces", and non-emptiness. The list keeps the template exactly as typed
    apart from the surrounding blanks, because the printed examples compare prefixes
    literally.
    """

    if not isinstance(value, str):
        return None
    template = value.strip()
    if not template:
        return None
    if " " in template:
        # "%20 in place of a space" - the space itself is not a template.
        return None
    if not template.lower().startswith(SITE_TEMPLATE_SCHEMES):
        return None
    return template


def site_template_matches(template: str, url: str) -> bool:
    """Does the printed template cover this url?

    ``*`` stands for one run of characters that stops at a path separator, and a
    template without a wildcard covers the url itself plus anything below it, which is
    what "https://www.magnacorp.com/document" covering
    "https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ" requires without letting it
    cover ".../documentations".
    """

    candidate = (url or "").strip()
    if not template or not candidate:
        return False
    if " " in candidate:
        # A url holding a space is not the kind of value the list can name (p. 4), so
        # no template - wildcard or not - covers it.
        return False
    chunks = template.split("*")
    pattern = "".join(
        f"{re.escape(chunk)}{_WILDCARD}" if index < len(chunks) - 1 else re.escape(chunk)
        for index, chunk in enumerate(chunks)
    )
    return re.match(rf"^{pattern}(?:[/?#].*)?$", candidate, flags=re.IGNORECASE) is not None


@dataclass(frozen=True)
class ExceptionSite:
    """One row of the list: a template and the checkbox printed beside it."""

    template: str
    is_launchable: bool

    def as_dict(self) -> dict[str, Any]:
        return {"template": self.template, "is_launchable": bool(self.is_launchable)}


def parse_exception_sites(value: object) -> tuple[ExceptionSite, ...] | None:
    """Normalise a submitted site list, or return None when an entry is not one.

    The printed tab takes one template per row plus its checkbox (ch. 12 printed p. 4),
    so a payload entry is either that pair or a bare template string - which is an
    unmarked row, since only a marked website is launchable. p. 4 prints no rule about a
    template appearing twice, so the order and the count are kept as the administrator
    typed them.
    """

    if value is None:
        return ()
    if not isinstance(value, (list, tuple)):
        return None
    sites: list[ExceptionSite] = []
    for entry in value:
        if isinstance(entry, ExceptionSite):
            template, marked = entry.template, entry.is_launchable
        elif isinstance(entry, str):
            template, marked = entry, False
        elif isinstance(entry, Mapping):
            template = entry.get("template")
            marked = entry.get("is_launchable", False)
            if not isinstance(marked, bool):
                return None
        else:
            return None
        normalized = normalize_site_template(template)
        if normalized is None:
            # p. 4 prints no accepted form for a template that is blank, holds a space,
            # or names none of the six schemes, and normalize_site_template returns None
            # for exactly those, so the whole submitted list is refused rather than
            # silently losing a row.
            return None
        sites.append(ExceptionSite(template=normalized, is_launchable=bool(marked)))
    return tuple(sites)


def sites_to_json(sites: object) -> str:
    """The stored form of the list: one JSON array, ordered as the tab shows it.

    The rows are normalized on the way in, so a caller that built its list from the
    submitted JSON (a bare template string, a ``{"template", "is_launchable"}`` pair)
    stores exactly the shape that ``sites_from_json`` reads back. A payload that is not
    a list at all stores as the empty list; refusing it is the job of
    ``AdministrationPreferences.validate`` on the way to the write.
    """

    return json.dumps(
        [site.as_dict() for site in (parse_exception_sites(sites) or ())],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def sites_from_json(value: object) -> tuple[ExceptionSite, ...]:
    """Read the stored array back; anything unreadable is an empty list.

    A cell written by an older build, or left at its column default, means the
    administrator has no site list, which is the state that launches nothing.
    """

    if isinstance(value, str):
        try:
            payload = json.loads(value)
        except ValueError:
            return ()
    else:
        payload = value
    return parse_exception_sites(payload) or ()


@dataclass(frozen=True)
class SiteDecision:
    """The answer the printed rule gives for one url, plus the row that gave it.

    A client that renders a website from a record needs more than a boolean: ch. 12
    printed p. 4 makes an unmarked row *listed but not launchable*, and the override
    paragraph makes a marked wildcard win over an unmarked exact row that also matches.
    Carrying the deciding template and the overridden one means the dialog, the menu and
    the audit can each name the row they acted on instead of re-deriving the rule - which
    is the only way the surface and the server can be shown to agree.
    """

    url: str
    launchable: bool
    decided_by: str | None = None
    override_of: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "launchable": self.launchable,
            "decided_by": self.decided_by,
            "override_of": self.override_of,
        }


def site_decision(
    sites: tuple[ExceptionSite, ...] | list[ExceptionSite],
    url: str,
) -> SiteDecision:
    """Apply the printed rule once, and say which row answered.

    "Marked websites are launchable by users" (ch. 14 printed p. 62 of 187) plus "A selected
    item with a wildcard in the site allow list overrides an unselected item if it
    matches the template specified with the wildcard" (ch. 12 printed p. 5 of 49, repeated on
    ch. 14 printed p. 63 of 187 and on G57530-01 ch. 4 printed p. 2 of 7). A marked
    match wins whatever else the list holds; an unmarked match is reported as
    ``decided_by`` with ``launchable`` False, which is the listed-but-greyed state the tab
    shows; and a marked match that sits beside an unmarked match reports the latter as
    ``override_of``, which is the printed worked example.
    """

    marked: ExceptionSite | None = None
    unmarked: ExceptionSite | None = None
    for site in sites:
        if not site_template_matches(site.template, url):
            continue
        if site.is_launchable:
            if marked is None:
                marked = site
        elif unmarked is None:
            unmarked = site
    if marked is not None:
        return SiteDecision(
            url=url,
            launchable=True,
            decided_by=marked.template,
            override_of=unmarked.template if unmarked is not None else None,
        )
    if unmarked is not None:
        return SiteDecision(url=url, launchable=False, decided_by=unmarked.template)
    return SiteDecision(url=url, launchable=False)


def resolve_site_launchable(
    sites: tuple[ExceptionSite, ...] | list[ExceptionSite],
    url: str,
) -> bool:
    """Is this url launchable for a user, per ch. 12 printed p. 4?

    "Marked websites are launchable by users", and "A selected item with a wildcard in
    the site allow list overrides an unselected item if it matches the template
    specified with the wildcard." Both readings come out of one rule: a matching marked
    entry makes the site launchable, and an unmarked entry - whether or not it matches -
    never does. So a selected ``https://*.magnacorp.com`` overrides an unselected
    ``https://apps.magnacorp.com`` exactly as the printed example says it should.

    The boolean is ``site_decision``'s verdict and nothing more, so the consumer that
    needs to name the row asks :func:`site_decision` instead of re-deriving it here.
    """

    return site_decision(sites, url).launchable


__all__ = [
    "ExceptionSite",
    "SITE_TEMPLATE_SCHEMES",
    "SiteDecision",
    "normalize_site_template",
    "parse_exception_sites",
    "resolve_site_launchable",
    "site_decision",
    "site_template_matches",
    "sites_from_json",
    "sites_to_json",
]

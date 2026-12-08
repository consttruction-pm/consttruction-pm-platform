"""The Exception Site List rules of G57535-02 ch. 12 printed p. 4 (and ch. 14 p. 62).

Every assertion below is one of the cases that page prints, in the order the page prints
them, so the module cannot drift away from the dialog box it is meant to reproduce:

* "The site templates must begin with one of the following: https:// http:// ftps://
  ftp:// mailto: telnet://"
* "Site list paths cannot contain spaces. Use %20 in place of a space."
* "you can add https://* and http://* to this list, which means that all websites using
  those protocols are launchable"
* "https://www.magnacorp.com/document" - covers itself, covers
  "https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ", does not cover the same path on
  "http://", does not cover "https://www.magnacorp.com/projectnano/document".
* "https://*.magnacorp.com" - covers "https://www.magnacorp.com",
  "https://server.magnacorp.com/user/942374/my-drive" and
  "https://apps.magnacorp.com/development/projectnano", but not "https://magnacorp.com",
  "because the template requires there to be something between https:// and magnacorp.com".
* "A selected item with a wildcard in the site allow list overrides an unselected item if
  it matches the template specified with the wildcard." (D-607)
"""

from __future__ import annotations

import pytest

from construction_pm.exception_sites import (
    SITE_TEMPLATE_SCHEMES,
    ExceptionSite,
    normalize_site_template,
    parse_exception_sites,
    resolve_site_launchable,
    site_template_matches,
    sites_from_json,
    sites_to_json,
)


def test_the_six_printed_scheme_prefixes_are_the_whole_list() -> None:
    assert SITE_TEMPLATE_SCHEMES == (
        "https://",
        "http://",
        "ftps://",
        "ftp://",
        "mailto:",
        "telnet:",
    )


@pytest.mark.parametrize("scheme", SITE_TEMPLATE_SCHEMES)
def test_a_template_beginning_with_one_of_the_printed_protocols_is_kept(scheme: str) -> None:
    assert normalize_site_template(f"{scheme}magnacorp.com/x") == f"{scheme}magnacorp.com/x"


@pytest.mark.parametrize(
    "typed",
    ["magnacorp.com/document", "//magnacorp.com", "", "   ", "www.magnacorp.com"],
)
def test_a_template_without_a_printed_protocol_is_not_a_template(typed: str) -> None:
    assert normalize_site_template(typed) is None


def test_the_printed_space_rule_holds_for_the_template_and_for_the_url() -> None:
    # "Site list paths cannot contain spaces. Use %20 in place of a space."
    assert normalize_site_template("https://magnacorp.com/my drive") is None
    assert normalize_site_template("https://magnacorp.com/my%20drive") == (
        "https://magnacorp.com/my%20drive"
    )
    # The same rule reads the other way at match time: a value that could never have
    # been typed into the list is not made launchable by a wildcard either.
    assert not site_template_matches(
        "https://magnacorp.com/*", "https://magnacorp.com/my drive"
    )
    assert site_template_matches("https://magnacorp.com/*", "https://magnacorp.com/my%20drive")
    assert not site_template_matches(
        "https://magnacorp.com/my%20drive", "https://magnacorp.com/my drive"
    )


def test_the_first_printed_example_covers_itself_and_only_what_is_below_it() -> None:
    template = "https://www.magnacorp.com/document"
    assert site_template_matches(template, template)
    assert site_template_matches(
        template, "https://www.magnacorp.com/document/RiceB/1MCSbdcXKQ"
    )
    # The two negatives the page prints with it.
    assert not site_template_matches(template, "http://www.magnacorp.com/document")
    assert not site_template_matches(template, "https://www.magnacorp.com/projectnano/document")
    # A longer segment that merely starts with the same letters is not "below" it.
    assert not site_template_matches(template, "https://www.magnacorp.com/documentations")


def test_the_second_printed_example_needs_something_before_the_domain() -> None:
    template = "https://*.magnacorp.com"
    for url in (
        "https://www.magnacorp.com",
        "https://server.magnacorp.com/user/942374/my-drive",
        "https://apps.magnacorp.com/development/projectnano",
    ):
        assert site_template_matches(template, url), url
    # Printed reason: "the template requires there to be something between https:// and
    # magnacorp.com".
    assert not site_template_matches(template, "https://magnacorp.com")
    assert not site_template_matches(template, "https://magnacorp.com/anything")
    assert not site_template_matches(template, "http://www.magnacorp.com")


def test_a_wildcard_stops_at_a_path_separator() -> None:
    # Otherwise the "/projectnano/document" negative of the first printed example would
    # be covered by a template that only names one segment.
    assert site_template_matches("https://www.magnacorp.com/*/x", "https://www.magnacorp.com/a/x")
    assert not site_template_matches("https://www.magnacorp.com/*/x", "https://www.magnacorp.com/a/b/x")


@pytest.mark.parametrize(
    "url",
    ["https://anything.example", "http://anything.example", "https://a.b.c/d?e=f#g"],
)
def test_the_two_printed_protocol_wildcards_open_their_whole_protocol(url: str) -> None:
    # "you can add https://* and http://* to this list, which means that all websites
    # using those protocols are launchable"
    assert site_template_matches("https://*", url) or site_template_matches("http://*", url)
    assert not site_template_matches("ftp://*", url)


def test_a_blank_url_matches_no_template() -> None:
    assert not site_template_matches("https://*", "")
    assert not site_template_matches("", "https://www.magnacorp.com")


def test_only_marked_sites_are_launchable() -> None:
    sites = (
        ExceptionSite("https://www.magnacorp.com/document", True),
        ExceptionSite("https://secure.magnacorp.com/document", False),
    )
    assert resolve_site_launchable(sites, "https://www.magnacorp.com/document")
    # "Checkbox: Marked websites are launchable by users" - an unmarked row launches
    # nothing, even though its template matches.
    assert not resolve_site_launchable(sites, "https://secure.magnacorp.com/document")
    assert not resolve_site_launchable(sites, "https://unknown.example/path")
    assert not resolve_site_launchable((), "https://www.magnacorp.com/document")


def test_the_printed_wildcard_override_makes_an_unmarked_row_launchable() -> None:
    # "A selected item with a wildcard in the site allow list overrides an unselected
    # item if it matches the template specified with the wildcard." The page's own
    # example: selected https://*.magnacorp.com with unselected https://apps.magnacorp.com
    # leaves apps.magnacorp.com clickable.
    sites = (
        ExceptionSite("https://*.magnacorp.com", True),
        ExceptionSite("https://apps.magnacorp.com", False),
    )
    assert resolve_site_launchable(sites, "https://apps.magnacorp.com")
    assert resolve_site_launchable(sites, "https://apps.magnacorp.com/development/projectnano")
    # Without the selected wildcard the same unmarked row stays unlaunchable, which is
    # what makes the sentence an override rather than a restatement.
    without_wildcard = (ExceptionSite("https://apps.magnacorp.com", False),)
    assert not resolve_site_launchable(without_wildcard, "https://apps.magnacorp.com")


def test_an_unmarked_wildcard_overrides_nothing() -> None:
    sites = (
        ExceptionSite("https://*.magnacorp.com", False),
        ExceptionSite("https://apps.magnacorp.com", True),
    )
    # The marked exact row still launches; the unmarked wildcard adds nothing.
    assert resolve_site_launchable(sites, "https://apps.magnacorp.com")
    assert not resolve_site_launchable(sites, "https://www.magnacorp.com")


# -- storing the list so the tab can be reopened with its rows ------------


def test_the_stored_array_keeps_the_rows_and_their_checkboxes() -> None:
    """The list is sortable, so the array holds the rows in the order they are shown."""

    sites = (
        ExceptionSite("https://*.magnacorp.com", True),
        ExceptionSite("https://apps.magnacorp.com", False),
    )
    assert sites_from_json(sites_to_json(sites)) == sites


@pytest.mark.parametrize(
    "entry",
    [
        "https://www.magnacorp.com/document",
        {"template": "https://www.magnacorp.com/document"},
        {"template": "https://www.magnacorp.com/document", "is_launchable": False},
    ],
)
def test_a_row_typed_as_a_bare_template_is_an_unmarked_row(entry: object) -> None:
    assert parse_exception_sites([entry]) == (
        ExceptionSite("https://www.magnacorp.com/document", False),
    )


@pytest.mark.parametrize(
    "value",
    [
        "https://www.magnacorp.com",
        [{"template": "https://a.example", "is_launchable": "yes"}],
        [42],
        {"template": "https://a.example"},
    ],
)
def test_a_payload_that_is_not_a_list_of_rows_is_refused(value: object) -> None:
    assert parse_exception_sites(value) is None


def test_no_list_at_all_is_the_empty_list() -> None:
    """A preferences row that never had the tab filled in has no rows, not an error."""

    assert parse_exception_sites(None) == ()
    assert parse_exception_sites([]) == ()


@pytest.mark.parametrize(
    "template",
    ["www.magnacorp.com", "file:///share", "https://a.example/b c", ""],
)
def test_a_template_that_breaks_a_printed_rule_refuses_the_whole_list(
    template: str,
) -> None:
    """p. 4 prints no accepted form for these, so the row is not silently dropped: a
    list holding one bad template is refused the way one bad type refuses the
    document-type field."""

    assert (
        parse_exception_sites([template, {"template": "https://ok.example", "is_launchable": True}])
        is None
    )


@pytest.mark.parametrize("value", ["", "not json", None, 7, "{}", '[{"template": 1}'])
def test_a_cell_an_older_build_wrote_reads_back_as_no_list(value: object) -> None:
    """The state of a preferences row that never had a site list is the state that
    launches nothing, so an unreadable cell degrades to empty rather than an error."""

    assert sites_from_json(value) == ()
    assert not resolve_site_launchable(sites_from_json(value), "https://www.magnacorp.com")

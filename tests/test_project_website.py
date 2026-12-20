"""Project Web Site Publisher (PUB-001): Help Ch.10 rules, rendering and scheme lifecycle."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from construction_pm.project_website import (
    DEFAULT_SCHEME_ID,
    P6_PROJECT_WEBSITE_CONTRACT,
    InMemoryProjectWebsiteRegister,
    ProjectWebsiteError,
    ProjectWebsiteService,
    WebsiteActivity,
    WebsiteDocument,
    WebsiteIssue,
    WebsiteResource,
    WebsiteRole,
    WebsiteSnapshot,
    WebsiteWbs,
    normalize_topics,
    render_project_website,
    validate_directory,
)

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)


class Context:
    tenant_id = "T1"
    project_id = "P1"
    revision = 4


SNAPSHOT = WebsiteSnapshot(
    project_id="P1",
    project_name="Riverside Pump Station <Upgrade>",
    wbs=(
        WebsiteWbs("W1", "1", "Civil", None, 1, "planned"),
        WebsiteWbs("W2", "1.1", "Foundations", "W1", 2, "active"),
    ),
    activities=(
        WebsiteActivity(
            activity_id="A100",
            name="<b>Pour</b> deck",
            wbs_id="W2",
            activity_type="Task Dependent",
            status="In Progress",
            duration="5 working-day",
            duration_type="Fixed Duration & Units",
            percent_complete="40",
            percent_complete_type="DURATION",
            start="2026-12-01",
            finish="2026-12-07",
            expected_finish="2026-12-08",
            actual_start="2026-12-01",
            actual_finish="",
            suspend_date="",
            resume_date="",
            primary_resource_id="R1",
            cost_account_id="CA-1",
        ),
    ),
    resources=(WebsiteResource("R1", "Concrete Crew", "labor", None, "m3"),),
    roles=(WebsiteRole("ROLE1", "Mason", "Masonry work"),),
    documents=(WebsiteDocument("D1", "Method statement", "approved", "document"),),
    issues=(WebsiteIssue("I1", "Late delivery", "open", "high"),),
)


def service() -> ProjectWebsiteService:
    return ProjectWebsiteService(
        InMemoryProjectWebsiteRegister(),
        lambda context, auth: SNAPSHOT,
        clock=lambda: NOW,
    )


def publish_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "name": "Riverside Web Site",
        "description": "Public snapshot of the plan",
        "directory": "riverside-site",
    }
    payload.update(overrides)
    return payload


# --------------------------------------------------------------------------- validation helpers


def test_topics_clear_selection_falls_back_to_general_as_help_prints() -> None:
    assert normalize_topics([]) == ("general",)
    assert normalize_topics(None) == ("general",)
    assert normalize_topics(["dates", "general"]) == ("general", "dates")
    with pytest.raises(ProjectWebsiteError) as exc:
        normalize_topics(["bogus"])
    assert exc.value.code == "INVALID_WEBSITE_TOPIC"


@pytest.mark.parametrize("good", ["site", "rps-2026", "a.b_c", "X1"])
def test_publish_directory_accepts_relative_names(good: str) -> None:
    assert validate_directory(good) == good


@pytest.mark.parametrize(
    "bad",
    ["", " ", "../etc", "a/b", "a\\b", "C:\\site", "a b", ".hidden", "x" * 65],
)
def test_publish_directory_refuses_paths_outside_the_managed_root(bad: str) -> None:
    with pytest.raises(ProjectWebsiteError) as exc:
        validate_directory(bad)
    assert exc.value.code == "INVALID_WEBSITE_DIRECTORY"


# --------------------------------------------------------------------------- publishing


def test_publish_renders_a_retrievable_site_and_the_list_shows_it() -> None:
    svc = service()
    result = svc.publish(
        Context(),
        object(),
        publish_payload(topics=["general", "status", "dates", "codes", "resources"]),
        actor_id="u1",
    )
    assert result["contract_version"] == P6_PROJECT_WEBSITE_CONTRACT
    website = result["website"]
    assert result["replaced"] is False
    assert website["revision"] == 1
    assert website["page_count"] == 8
    listed = svc.list_sites("T1", "P1")
    assert [row["website_id"] for row in listed["websites"]] == [website["website_id"]]

    files = svc.site("T1", "P1", website["website_id"]).files
    assert sorted(files) == [
        "activities.html",
        "activities/A100.html",
        "documents.html",
        "index.html",
        "issues.html",
        "resources.html",
        "roles.html",
        "wbs.html",
    ]
    index = svc.read_file("T1", "P1", website["website_id"], "index.html")[1]
    assert "Riverside Web Site" in index
    assert "Public snapshot of the plan" in index
    assert "Riverside Pump Station &lt;Upgrade&gt;" in index
    assert "<script" not in index
    detail = files["activities/A100.html"]
    assert "&lt;b&gt;Pour&lt;/b&gt; deck" in detail
    assert "<b>Pour</b>" not in detail
    assert "data-topic=\"general\"" in detail
    assert "data-topic=\"dates\"" in detail
    assert "data-topic=\"status\"" in detail
    assert "data-topic=\"codes\"" in detail
    assert "data-topic=\"resources\"" in detail
    assert "CA-1" in detail and "R1" in detail
    wbs = files["wbs.html"]
    assert "1.1" in wbs and "Foundations" in wbs
    assert "Concrete Crew" in files["resources.html"]
    assert "Mason" in files["roles.html"]
    assert "Method statement" in files["documents.html"]
    assert "Late delivery" in files["issues.html"]


def test_topics_select_which_activity_sections_are_published() -> None:
    svc = service()
    result = svc.publish(
        Context(), object(), publish_payload(topics=["dates"]), actor_id="u1"
    )
    detail = svc.site("T1", "P1", result["website"]["website_id"]).files["activities/A100.html"]
    assert "data-topic=\"dates\"" in detail
    assert "data-topic=\"general\"" not in detail
    assert "Activity Name" not in detail
    assert result["website"]["topics"] == ["dates"]


def test_republishing_into_an_occupied_directory_needs_the_yes_answer() -> None:
    svc = service()
    first = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.publish(Context(), object(), publish_payload(description="again"), actor_id="u1")
    assert exc.value.code == "WEBSITE_DIRECTORY_NOT_EMPTY"
    replaced = svc.publish(
        Context(), object(), publish_payload(description="again", overwrite=True), actor_id="u2"
    )
    assert replaced["replaced"] is True
    assert replaced["website"]["website_id"] == first["website_id"]
    assert replaced["website"]["revision"] == 2
    assert replaced["website"]["description"] == "again"
    assert replaced["website"]["published_by"] == "u2"
    assert len(svc.list_sites("T1", "P1")["websites"]) == 1


def test_deleting_a_site_removes_only_that_scheme_and_its_files() -> None:
    svc = service()
    one = svc.publish(Context(), object(), publish_payload(directory="one"), actor_id="u1")["website"]
    two = svc.publish(Context(), object(), publish_payload(directory="two"), actor_id="u1")["website"]
    deleted = svc.delete(Context(), one["website_id"])
    assert deleted["deleted"] == one["website_id"]
    remaining = svc.list_sites("T1", "P1")["websites"]
    assert [row["website_id"] for row in remaining] == [two["website_id"]]
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.read_file("T1", "P1", one["website_id"], "index.html")
    assert exc.value.code == "WEBSITE_NOT_FOUND"
    assert svc.read_file("T1", "P1", two["website_id"], "index.html")[1]


def test_unknown_files_and_traversal_paths_are_refused() -> None:
    svc = service()
    wid = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]["website_id"]
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.read_file("T1", "P1", wid, "missing.html")
    assert exc.value.code == "WEBSITE_FILE_NOT_FOUND"
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.read_file("T1", "P1", wid, "../index.html")
    assert exc.value.code == "WEBSITE_FILE_NOT_FOUND"


def test_update_requires_the_stored_revision_and_rerenders_files() -> None:
    svc = service()
    wid = svc.publish(Context(), object(), publish_payload(), actor_id="u1")["website"]["website_id"]
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.update(Context(), object(), wid, {"description": "x", "revision": 9}, actor_id="u1")
    assert exc.value.code == "WEBSITE_STALE_REVISION"
    updated = svc.update(
        Context(),
        object(),
        wid,
        {"name": "Renamed", "topics": ["status"], "revision": 1},
        actor_id="u1",
    )["website"]
    assert updated["revision"] == 2
    assert updated["name"] == "Renamed"
    assert updated["topics"] == ["status"]
    files = svc.site("T1", "P1", wid).files
    assert "Renamed" in files["index.html"]
    assert "data-topic=\"status\"" in files["activities/A100.html"]
    assert "data-topic=\"general\"" not in files["activities/A100.html"]


def test_field_validation_names_the_refused_field() -> None:
    svc = service()
    for payload, code in (
        (publish_payload(name=""), "INVALID_WEBSITE_NAME"),
        (publish_payload(directory="bad dir"), "INVALID_WEBSITE_DIRECTORY"),
        (publish_payload(topics=["nope"]), "INVALID_WEBSITE_TOPIC"),
        (publish_payload(unknown=1), "WEBSITE_FIELD_UNKNOWN"),
        (publish_payload(scheme_id="absent"), "WEBSITE_SCHEME_NOT_FOUND"),
    ):
        with pytest.raises(ProjectWebsiteError) as exc:
            svc.publish(Context(), object(), payload, actor_id="u1")
        assert exc.value.code == code, payload


# --------------------------------------------------------------------------- schemes (Save As / Delete)


def test_default_scheme_exists_and_save_as_replaces_or_creates_by_name() -> None:
    svc = service()
    schemes = svc.schemes("T1")
    assert [(s.scheme_id, s.name, s.is_default) for s in schemes] == [
        (DEFAULT_SCHEME_ID, "Default", True)
    ]
    created = svc.save_scheme(
        "T1",
        {
            "name": "Ocean",
            "splash_text": "Welcome",
            "accent_color": "#004466",
            "background_color": "#ffffff",
            "font_family": "serif",
        },
    )
    assert created["created"] is True
    assert created["scheme"]["scheme_id"] == "ocean"
    # Help printed p.4 of 5: typing the existing scheme name replaces the old scheme.
    replaced = svc.save_scheme(
        "T1",
        {
            "name": "ocean",
            "splash_text": "Welcome back",
            "accent_color": "#005577",
            "background_color": "#fafafa",
            "font_family": "monospace",
        },
    )
    assert replaced["created"] is False
    assert replaced["scheme"]["scheme_id"] == "ocean"
    assert replaced["scheme"]["revision"] == 2
    assert replaced["scheme"]["splash_text"] == "Welcome back"
    assert replaced["scheme"]["accent_color"] == "#005577"
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.save_scheme("T1", {"name": "Bad", "accent_color": "blue"})
    assert exc.value.code == "INVALID_WEBSITE_COLOR"


def test_delete_refuses_the_built_in_default_and_removes_another_scheme() -> None:
    svc = service()
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.delete_scheme("T1", DEFAULT_SCHEME_ID)
    assert exc.value.code == "WEBSITE_SCHEME_DEFAULT_REQUIRED"
    svc.save_scheme("T1", {"name": "Ocean"})
    assert svc.delete_scheme("T1", "ocean")["deleted"] == "ocean"
    with pytest.raises(ProjectWebsiteError) as exc:
        svc.delete_scheme("T1", "ocean")
    assert exc.value.code == "WEBSITE_SCHEME_NOT_FOUND"


def test_publish_with_a_stored_scheme_carries_its_settings_into_the_pages() -> None:
    svc = service()
    svc.save_scheme(
        "T1",
        {
            "name": "Ocean",
            "splash_text": "Plan splash",
            "accent_color": "#004466",
            "background_color": "#ffffff",
            "font_family": "serif",
        },
    )
    website = svc.publish(
        Context(), object(), publish_payload(scheme_id="ocean"), actor_id="u1"
    )["website"]
    assert website["scheme_id"] == "ocean"
    assert website["scheme_name"] == "Ocean"
    index = svc.site("T1", "P1", website["website_id"]).files["index.html"]
    assert "#004466" in index
    assert "Plan splash" in index
    assert "Georgia" in index


def test_render_is_deterministic_and_uses_the_contract_constants() -> None:
    files = render_project_website(
        SNAPSHOT,
        name="Site",
        description="",
        scheme=service().ensure_default_scheme("T1"),
        topics=("general",),
        published_at="2026-12-20T09:00:00+00:00",
        published_by="u1",
    )
    again = render_project_website(
        SNAPSHOT,
        name="Site",
        description="",
        scheme=service().ensure_default_scheme("T1"),
        topics=("general",),
        published_at="2026-12-20T09:00:00+00:00",
        published_by="u1",
    )
    assert files == again
    assert all(name.endswith(".html") for name in files)

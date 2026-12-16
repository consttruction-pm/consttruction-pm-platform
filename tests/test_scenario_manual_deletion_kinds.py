"""SC-31: the six element kinds the sheet lists, and the sentence that has to reach the operator.

G57535-02 printed page 113 of 187 says, about a *Not in Reflection* row: "Note that merging will not
necessarily remove items from the source project that have been deleted from the reflection. If major
elements of a project have been deleted from the reflection, you will have to manually delete them from
the source project if you do not want to keep the elements in the source project. Elements that are not
deleted during a merge include Activities, Resource Assignments, WBS elements, Work Products and
Documents, Project Expenses, and Project Issues."

That sentence has three consequences this file pins, and each one was broken in its own way before this
unit:

* The service's own `MANUAL_DELETION_REASON` pointed at "the other listed elements", which is a promise
  about a list nothing on the screen ever showed. The sentence now names all six kinds.
* Only two of the six are protected domains in the merge engine (Activities and WBS). The other four are
  accounted for one level earlier: the difference model never reads them, so the reflection cannot have
  deleted one, so there is nothing to delete by hand. Project Issues had no such statement anywhere, which
  is why it now appears in `NOT_COMPARED_DOMAINS`. Milestones and the project row are protected beyond
  what the sheet lists, and relationships are removed by a merge although the sheet's list omits them
  (DEC-007); both divergences are asserted here as measured sets rather than left to prose.
* The reason was computed, shipped in `not_applied_reason`, parsed into the client model, and then never
  read by either surface. The display half lives in `apps/web/src/scenario-reasons.ts` and is pinned by
  the colocated client tests; what this file pins is that the two languages still agree on the phrases
  that tie a server sentence to a client translation, because that coupling is a substring match and
  rots silently otherwise.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from construction_pm import scenario_diff, scenario_merge
from construction_pm.scenario_diff import (
    DOMAIN_ACTIVITIES,
    DOMAIN_MILESTONES,
    DOMAIN_PROJECT,
    DOMAIN_RELATIONSHIPS,
    DOMAIN_WBS,
    NOT_COMPARED_DOMAINS,
)
from construction_pm.scenario_merge import (
    BAND_WITHOUT_CHECKBOX_REASON,
    DUPLICATE_REASON,
    MANUAL_DELETION_REASON,
    NON_DELETABLE_DOMAINS,
)

CHECKOUT_ROOT = Path(__file__).resolve().parents[1]
for _label, _mod in (("scenario_diff", scenario_diff), ("scenario_merge", scenario_merge)):
    _where = Path(_mod.__file__).resolve()
    assert _where.is_relative_to(CHECKOUT_ROOT / "src"), (
        f"{_label} resolved outside this checkout: {_where}"
    )

REPORT_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-difference-report.ts"
REASONS_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-reasons.ts"
DIALOG_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-merge-dialog.ts"

# The six kinds, in the sheet's own order and spelling.
HELP_KINDS: tuple[str, ...] = (
    "Activities",
    "Resource Assignments",
    "WBS elements",
    "Work Products and Documents",
    "Project Expenses",
    "Project Issues",
)

# Which part of the engine answers for each kind: a protected domain that refuses the delete, or a
# domain the difference model declares it does not read.
KIND_ACCOUNTING: dict[str, str] = {
    "Activities": f"domain:{DOMAIN_ACTIVITIES}",
    "WBS elements": f"domain:{DOMAIN_WBS}",
    "Resource Assignments": "not-compared:resources",
    "Work Products and Documents": "not-compared:documents",
    "Project Expenses": "not-compared:costs",
    "Project Issues": "not-compared:issues",
}


def account_for(kind: str) -> str:
    """Where the code answers for one of the sheet's kinds. Raises when nothing does."""

    domain = {"Activities": DOMAIN_ACTIVITIES, "WBS elements": DOMAIN_WBS}.get(kind)
    if domain is not None:
        if domain in NON_DELETABLE_DOMAINS:
            return f"domain:{domain}"
        raise AssertionError(f"{kind} names a protected domain the engine does not protect: {domain}")
    not_compared = {
        "Resource Assignments": "resources",
        "Work Products and Documents": "documents",
        "Project Expenses": "costs",
        "Project Issues": "issues",
    }.get(kind)
    if not_compared is None:
        raise AssertionError(f"no accounting is defined for {kind}")
    if not_compared not in NOT_COMPARED_DOMAINS:
        raise AssertionError(f"{kind} is neither protected nor declared unread: {not_compared} is absent")
    if not NOT_COMPARED_DOMAINS[not_compared].strip():
        raise AssertionError(f"{kind} is listed without a reason")
    return f"not-compared:{not_compared}"


def test_the_sentence_names_every_kind_the_sheet_lists() -> None:
    """The reason the row carries has to be the sheet's list, not a pointer to a list nobody shows."""

    missing = [kind for kind in HELP_KINDS if kind not in MANUAL_DELETION_REASON]
    assert not missing, f"manual-deletion sentence omits {missing}"
    assert "the other listed" not in MANUAL_DELETION_REASON.lower(), (
        "the sentence is still pointing at a list it does not print"
    )
    assert "deleted from the source by hand" in MANUAL_DELETION_REASON, (
        "the instruction has to survive the rewrite, because the client and the probe key on it"
    )


def test_every_kind_the_sheet_lists_is_accounted_for_in_code() -> None:
    """Two kinds are protected domains; the other four are answered one level earlier."""

    accounted = {kind: account_for(kind) for kind in HELP_KINDS}
    assert accounted == KIND_ACCOUNTING, accounted
    assert all(NOT_COMPARED_DOMAINS[key.split(":", 1)[1]] for key in accounted.values()
               if key.startswith("not-compared:"))


def test_the_accounting_is_a_gate_and_not_a_tautology() -> None:
    """Negative control: the reconciliation has to fail when an answer is missing. Without this the test
    above would pass on a mapping that says nothing, because it only ever reads keys it expects."""

    def account_with(mapping: dict[str, str]) -> str:
        original = globals()["NOT_COMPARED_DOMAINS"]
        globals()["NOT_COMPARED_DOMAINS"] = mapping
        try:
            return account_for("Project Issues")
        finally:
            globals()["NOT_COMPARED_DOMAINS"] = original

    with pytest.raises(AssertionError, match="issues is absent"):
        account_with({key: value for key, value in NOT_COMPARED_DOMAINS.items() if key != "issues"})
    with pytest.raises(AssertionError, match="listed without a reason"):
        account_with(dict(NOT_COMPARED_DOMAINS, issues="   "))
    assert account_with(dict(NOT_COMPARED_DOMAINS)) == "not-compared:issues"
    assert NOT_COMPARED_DOMAINS is scenario_diff.NOT_COMPARED_DOMAINS, (
        "the control swapped the module's own mapping instead of a copy"
    )


def test_the_two_divergences_from_the_sheet_are_the_documented_ones() -> None:
    """DEC-007 protects milestones and the project row beyond the sheet's list, and lets a merge remove
    relationships although the sheet omits them. Neither is a secret: they are asserted as exact sets."""

    beyond_the_sheet = set(NON_DELETABLE_DOMAINS) - {DOMAIN_ACTIVITIES, DOMAIN_WBS}
    assert beyond_the_sheet == {DOMAIN_MILESTONES, DOMAIN_PROJECT}, (
        f"protected domains moved beyond DEC-007: {sorted(beyond_the_sheet)}"
    )
    assert DOMAIN_RELATIONSHIPS not in NON_DELETABLE_DOMAINS, (
        "a relationship removed in the reflection is applied as a delete (DEC-007); protecting it here "
        "would silently change what a merge writes"
    )
    assert DOMAIN_RELATIONSHIPS not in NOT_COMPARED_DOMAINS, (
        "relationships are compared, so they must not hide in the not-compared mapping"
    )


def test_the_client_markers_still_match_the_sentences_the_service_writes() -> None:
    """The translation table matches a server sentence by a stable phrase. If the service rewords, the
    client would quietly stop localizing; this pin makes that a red test instead."""

    markers = re.findall(r'marker:\s*"([^"]+)"', REASONS_TS.read_text(encoding="utf-8"))
    assert len(markers) == 3, f"expected three known server reasons, found {markers}"
    server_sentences = (MANUAL_DELETION_REASON, DUPLICATE_REASON, BAND_WITHOUT_CHECKBOX_REASON)
    unmatched = [marker for marker in markers if not any(marker in sentence for sentence in server_sentences)]
    assert not unmatched, f"client markers no longer occur in any server sentence: {unmatched}"
    assert len(server_sentences) == len(set(server_sentences)), "two reasons are the same sentence"


def test_the_surfaces_that_get_the_sentence_actually_read_it() -> None:
    """The defect this unit closes was a field that was parsed and never displayed. Pin the read, not
    only the render, so a later refactor cannot drop the sentence back into the model alone."""

    report = REPORT_TS.read_text(encoding="utf-8")
    assert report.count("notAppliedReason") >= 3, (
        f"the report stores the reason {report.count('notAppliedReason')} times and must also read it"
    )
    assert "cp-report-not-applied-reason" in report, "the print has no element for the sentence"
    assert "ui.reasonText(row.notAppliedReason)" in report, "the printed sentence comes from the row's reason"
    dialog = DIALOG_TS.read_text(encoding="utf-8")
    assert "cp-scenario-manual-deletion" in dialog, "the dialog has no notice for the instruction"
    assert "ui.reasonText(row.not_applied_reason)" in dialog, "the row marker is annotated from its own reason"

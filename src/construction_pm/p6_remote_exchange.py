"""Help v26 ch.13 remote-project exchange contract (`p6-remote-exchange.v1`).

Help v26 (G57535-02) "Working with remote projects" documents check-out and check-in as *wizard
windows* navigated by Prev/Next, not as a status field. The printed pages of chapter 13 are derived
from the corpus chunk index by ``printed = index - 502`` (chunk 503 carries the footer
``Page 1 of 18``), so every clause cited below names its printed page as Help prints it.

This module is the domain contract only: the ordered windows, the selection rules, and the data
semantics Help states. It deliberately does not serialise anything - the check-out payload is
produced by the existing :class:`~construction_pm.p6_primavera_xml_codec.P6PrimaveraXmlCodec`, and
the write fence stays :func:`construction_pm.project_checkout.require_project_write_ownership`, so a
check-out conflict keeps answering 409 ``error.project.checkout_conflict``.

Server-side scope note, stated rather than silent: printed pp.7-15 of the same chapter document the
Oracle Primavera Cloud / Primavera Cache Service / Primavera Unifier connectors, which Help itself
titles "P6 EPPM only". Those are server-side connectors and are out of scope for this contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

CONTRACT_ID = "p6-remote-exchange.v1"

#: Help p.3: "Changing the status of a project to Checked Out or Checked In, in the General tab, does
#: not export project information or import updated project information."
STATUS_CHANGE_EXCHANGES_DATA = False

#: Help p.4: the local database is "named as the database you are checking out from, with
#: '_Local' added to the end".
LOCAL_DATABASE_SUFFIX = "_Local"

#: Help p.3: the Delete checkbox "applies only to relationships to external projects, thresholds,
#: activities, activity relationships, and activity resource assignments. Global data types are not
#: affected by this setting."
DELETE_UNREFERENCED_SCOPE: tuple[str, ...] = (
    "external_project_relationships",
    "thresholds",
    "activities",
    "activity_relationships",
    "activity_resource_assignments",
)

#: Help p.3/p.4: global data is explicitly outside the Delete rule, and a local-database check-in
#: does not refresh global data the project already uses.
GLOBAL_DATA_TYPES: tuple[str, ...] = (
    "calendars",
    "activity_codes",
    "resource_assignments_global",
    "user_defined_fields",
    "obs",
)


class ExchangeError(ValueError):
    """Raised when a wizard document violates a rule Help states in ch.13."""


class Procedure(str, Enum):
    """The four procedures Help orders as separate wizard flows (printed pp.2-4)."""

    CHECK_OUT_XML = "check-out-xml"
    CHECK_OUT_LOCAL_DATABASE = "check-out-local-database"
    CHECK_IN_XML = "check-in-xml"
    CHECK_IN_LOCAL_DATABASE = "check-in-local-database"


class ImportAction(str, Enum):
    """Help p.3, the values of the Import Action field: "Update Existing Project" /
    "Replace Existing Project" / "Ignore this Project". The field itself is reached by a double
    click: "Double click the Import Action field to select how the project data is checked in."
    """

    UPDATE_EXISTING = "update-existing"
    REPLACE_EXISTING = "replace-existing"
    IGNORE = "ignore"


class Target(str, Enum):
    """The two destinations of p.2, named as the wizard names them: "Select Check out to XML." and
    "Select Check out to P6 Pro Local Database (SQLite)"."""

    XML = "xml"
    LOCAL_DATABASE = "p6-pro-local-database"


#: The windows, in the order Help numbers them, navigated with Prev/Next (the note appears on both
#: printed p.2 and printed p.4: "To move between different wizard windows, click Prev or Next.").
_WIZARD_STEPS: dict[Procedure, tuple[str, ...]] = {
    Procedure.CHECK_OUT_XML: (
        "open-projects",
        "file-check-out",
        "project-selection",
        "baselines-to-export",
        "target",
        "finish",
    ),
    Procedure.CHECK_OUT_LOCAL_DATABASE: (
        "open-projects",
        "file-check-out",
        "project-selection",
        "baselines-to-export",
        "target",
        "local-database-credentials",
        "finish",
    ),
    Procedure.CHECK_IN_XML: (
        "open-projects",
        "file-check-in",
        "source-file",
        "import-action",
        "baselines-to-import",
        "update-project-options",
        "currency-type",
        "finish",
    ),
    Procedure.CHECK_IN_LOCAL_DATABASE: (
        # p.4 step 1 is the only wizard opening that is not about a project: "Log into the EPPM
        # database."
        "login-eppm-database",
        "open-projects",
        "file-check-in",
        "source-database",
        "local-database-credentials",
        "project-selection",
        # p.4 step 7: "Optionally select the baselines to import with the checked in projects and
        # click Next." So this window is not the check-out window under another name; it is the
        # other half of the pair, and it is named for what it does.
        "baselines-to-import",
        "finish",
    ),
}


#: Each procedure's own heading, in Help's words, and the printed page it sits on. The suite greps
#: these titles out of the corpus on the page named, so neither the wording nor the number can drift.
HELP_HEADINGS: dict[Procedure, tuple[str, int]] = {
    Procedure.CHECK_OUT_XML: ("Check out a project to XML", 1),
    Procedure.CHECK_OUT_LOCAL_DATABASE: ("Check out a project to P6 Pro Local Database", 2),
    Procedure.CHECK_IN_XML: ("Check in a project from XML", 3),
    Procedure.CHECK_IN_LOCAL_DATABASE: ("Check in a project from P6 Pro Local Database", 4),
}


@dataclass(frozen=True)
class WizardSteps:
    """Ordered windows for one procedure, with Help's Prev/Next navigation.

    ``connected_to_eppm`` is part of the register, not a privilege: step 7 of printed p.3 reads "If you
    are connected to a P6 EPPM database, select the currency for the projects in the Currency Type
    dialog box", so when that connection is absent the window is not hidden behind a refusal, it is not
    on the road at all. It sits after Update Project Options (the window that carries the declaration),
    so adding or dropping it never moves a window the walk already passed.
    """

    procedure: Procedure
    index: int = 0
    connected_to_eppm: bool = False

    def __post_init__(self) -> None:
        # Un-checking the connection while standing on the window it grants sends the walk back to the
        # last window that still exists, rather than off the end of the register.
        limit = len(self.names) - 1
        if self.index > limit:
            object.__setattr__(self, "index", limit)

    @property
    def names(self) -> tuple[str, ...]:
        names = _WIZARD_STEPS[self.procedure]
        if self.procedure is Procedure.CHECK_IN_XML and not self.connected_to_eppm:
            return tuple(name for name in names if name != "currency-type")
        return names

    @property
    def current(self) -> str:
        return self.names[self.index]

    @property
    def can_advance(self) -> bool:
        return self.index < len(self.names) - 1

    @property
    def at_finish(self) -> bool:
        return self.index == len(self.names) - 1

    def past(self, window: str) -> bool:
        """True once the walk has left the window that collects this answer.

        Help numbers the windows (printed pp.2-4), and an answer belongs to the window that asks for
        it: the Login name and Password are step 5 of the local-database check-out, the Import Action
        is step 4 of the XML check-in. A rule that fires before its window asks the user for something
        they have not been shown yet, which would refuse the wizard at its first window.
        """

        names = self.names
        if window not in names:
            return True
        return names.index(window) < self.index

    def reached(self, window: str) -> bool:
        """True from the moment the walk stands on the window onward.

        ``past()`` answers whether an answer is *owed*; this answers whether an answer is *possible*.
        A value submitted while the user stands on the window that offers it is already in scope, so
        an un-offered selection is refused at the hop that shows the list rather than at the Next that
        leaves it — the edit route must not store a code the dictionary never offered and let the walk
        carry it forward.
        """

        names = self.names
        if window not in names:
            return False
        return names.index(window) <= self.index

    def next(self) -> "WizardSteps":
        if not self.can_advance:
            raise ExchangeError("NO_NEXT_WINDOW")
        # The connection has to travel with the step: dropping it here rebuilds the short register,
        # whose last window is one name earlier, and __post_init__ clamps the walk back onto
        # Currency Type instead of letting it reach Finish.
        return WizardSteps(
            procedure=self.procedure, index=self.index + 1, connected_to_eppm=self.connected_to_eppm
        )

    def prev(self) -> "WizardSteps":
        if self.index == 0:
            raise ExchangeError("NO_PREVIOUS_WINDOW")
        return WizardSteps(
            procedure=self.procedure, index=self.index - 1, connected_to_eppm=self.connected_to_eppm
        )


@dataclass(frozen=True)
class ProjectSelection:
    """Help p.2: "To check out a project, it must be open.""

    The flag is not decoration: Help's own procedure says the wizard has to be restarted when a
    closed project is picked, so the contract refuses it instead of queuing it.
    """

    project_ids: tuple[str, ...] = ()
    open_project_ids: frozenset[str] = frozenset()
    checked_out_ids: frozenset[str] = frozenset()

    def validate_for_check_out(self) -> None:
        if not self.project_ids:
            raise ExchangeError("NO_PROJECTS_SELECTED")
        closed = sorted(set(self.project_ids) - set(self.open_project_ids))
        if closed:
            raise ExchangeError(f"PROJECT_NOT_OPEN:{','.join(closed)}")

    def validate_for_check_in(self) -> None:
        if not self.project_ids:
            raise ExchangeError("NO_PROJECTS_SELECTED")
        not_out = sorted(set(self.project_ids) - set(self.checked_out_ids))
        if not_out:
            raise ExchangeError(f"PROJECT_NOT_CHECKED_OUT:{','.join(not_out)}")


@dataclass(frozen=True)
class LocalDatabaseCredential:
    """Help p.2: "Enter a password in the Enter new password and Confirm new password boxes"."""

    new_password: str = ""
    confirm_password: str = ""

    def validate(self) -> None:
        if not self.new_password:
            raise ExchangeError("LOCAL_DATABASE_PASSWORD_REQUIRED")
        if self.new_password != self.confirm_password:
            raise ExchangeError("LOCAL_DATABASE_PASSWORD_MISMATCH")


def local_database_name(source_database: str) -> str:
    """Help p.2: the file is the source database's name with ``_Local`` appended."""

    if not source_database.strip():
        raise ExchangeError("SOURCE_DATABASE_REQUIRED")
    return f"{source_database}{LOCAL_DATABASE_SUFFIX}"


@dataclass(frozen=True)
class RemoteExchangeDocument:
    """The whole wizard state as one document, so a route can round-trip it in a single call."""

    procedure: Procedure
    contract: str = CONTRACT_ID
    selection: ProjectSelection = field(default_factory=ProjectSelection)
    target: Target | None = None
    import_action: ImportAction | None = None
    # Help p.2 names this window "Baselines to Export" on the check-out half and p.4 "the baselines
    # to import" on the check-in half; one field, because a document is only ever one direction.
    selected_baselines: tuple[str, ...] = ()
    delete_unreferenced: bool = False
    delete_data_types: tuple[str, ...] = ()
    credential: LocalDatabaseCredential | None = None
    connected_to_eppm: bool = False
    # Help p.3, step 7 of the XML check-in: "If you are connected to a P6 EPPM database, select the
    # currency for the projects in the Currency Type dialog box." The wizard therefore collects a
    # currency, not merely a title; the code comes from the administration currency dictionary, which
    # is what the route reads into ``available_currencies``.
    currency_type: str = ""
    available_currencies: tuple[str, ...] = ()
    # Help p.2: the new file is "named as the database you are checking out from", so the wizard has
    # to know which EPPM database it is standing on. It is not the project's name.
    source_database: str = ""
    step_index: int = 0

    def steps(self) -> WizardSteps:
        # The connection is a navigation input, so it has to reach the register and not just the checks.
        return WizardSteps(
            procedure=self.procedure, index=self.step_index, connected_to_eppm=self.connected_to_eppm
        )

    @property
    def requires_target(self) -> bool:
        return self.procedure in (Procedure.CHECK_OUT_XML, Procedure.CHECK_OUT_LOCAL_DATABASE)

    @property
    def requires_import_action(self) -> bool:
        return self.procedure in (Procedure.CHECK_IN_XML, Procedure.CHECK_IN_LOCAL_DATABASE)

    def validate(self) -> None:
        if self.contract != CONTRACT_ID:
            raise ExchangeError(f"UNSUPPORTED_CONTRACT:{self.contract}")

        if self.procedure in (Procedure.CHECK_OUT_XML, Procedure.CHECK_OUT_LOCAL_DATABASE):
            self.selection.validate_for_check_out()
        else:
            self.selection.validate_for_check_in()

        if self.requires_target:
            expected = {
                Procedure.CHECK_OUT_XML: Target.XML,
                Procedure.CHECK_OUT_LOCAL_DATABASE: Target.LOCAL_DATABASE,
            }[self.procedure]
            if self.target is not expected:
                raise ExchangeError(f"TARGET_MISMATCH:{self.procedure.value}:{expected.value}")

        # The credentials window is step 5 of this procedure, so a document still walking toward it is
        # a legal document; once the walk has left it, the password is owed.
        if (
            self.procedure is Procedure.CHECK_OUT_LOCAL_DATABASE
            and self.steps().past("local-database-credentials")
        ):
            if self.credential is None:
                raise ExchangeError("LOCAL_DATABASE_PASSWORD_REQUIRED")
            self.credential.validate()
            # p.2 names the file after the database being checked out from, so a wizard that does not
            # know that name cannot report what it wrote.
            local_database_name(self.source_database)

        # Same rule, one window later: p.3 step 4 is where the Import Action is chosen, and opening the
        # wizard at step 1 cannot already owe it. This is what made the deployed Check In window refuse
        # to mount at all; the witness caught it, the suites did not because they set the action in the
        # opening body.
        if (
            self.procedure is Procedure.CHECK_IN_XML
            and self.import_action is None
            and self.steps().past("import-action")
        ):
            raise ExchangeError("IMPORT_ACTION_REQUIRED")

        # Help p.4: a local-database check-in "uses Update Existing rules at the project level";
        # XML is the only route that can pick another rule.
        if self.procedure is Procedure.CHECK_IN_LOCAL_DATABASE and self.import_action not in (
            None,
            ImportAction.UPDATE_EXISTING,
        ):
            raise ExchangeError(f"LOCAL_DATABASE_CHECK_IN_IS_UPDATE_EXISTING:{self.import_action.value}")

        # Help p.3: the Delete checkbox touches five named data types and no global data type. The
        # global case is checked first so a caller that names `calendars` gets the sentence that
        # explains its own mistake, not the generic scope refusal.
        if self.delete_unreferenced:
            global_hit = sorted(set(self.delete_data_types) & set(GLOBAL_DATA_TYPES))
            if global_hit:
                raise ExchangeError(f"DELETE_MUST_NOT_TOUCH_GLOBAL_DATA:{','.join(global_hit)}")
            outside = sorted(set(self.delete_data_types) - set(DELETE_UNREFERENCED_SCOPE))
            if outside:
                raise ExchangeError(f"DELETE_OUTSIDE_HELP_SCOPE:{','.join(outside)}")

        # Help p.3, step 7: "If you are connected to a P6 EPPM database, select the currency for the
        # projects in the Currency Type dialog box." Two halves, and the register carries the first:
        # with no connection the window is not on the road at all, so a document standing on it is
        # connected by construction and ``past()`` reports the window as already left for the other
        # three roads. The second half is an answer owed once the walk has left the window — the same
        # rule as the credentials and the Import Action above, and for the same reason: refusing the
        # hop, or demanding the answer at step 1, strands a wizard whose control lives further along.
        # A code the dictionary never offered is refused as soon as the window that would show it is
        # under the user's feet, because the edit route carrying it is itself the defect. When the
        # dictionary could not be read there is nothing to select, and Finish says so rather than
        # blocking on an answer the user was never offered; the summary records which happened.
        if (
            self.procedure is Procedure.CHECK_IN_XML
            and self.connected_to_eppm
            and self.available_currencies
        ):
            steps = self.steps()
            chosen = self.currency_type.strip()
            if chosen and steps.reached("currency-type") and chosen not in self.available_currencies:
                raise ExchangeError(f"CURRENCY_TYPE_NOT_OFFERED:{chosen}")
            if not chosen and steps.past("currency-type"):
                raise ExchangeError("CURRENCY_TYPE_REQUIRED")

    def status_fields(self, *, checked_out_by: str = "", date_checked_out: str = "") -> dict[str, str]:
        """Help p.3: "The Checked Out By and Date Checked Out fields are blank when the Check Out
        Status is Checked In."
        """

        checked_out = self.procedure in (Procedure.CHECK_OUT_XML, Procedure.CHECK_OUT_LOCAL_DATABASE)
        return {
            "check_out_status": "Checked Out" if checked_out else "Checked In",
            "checked_out_by": checked_out_by if checked_out else "",
            "date_checked_out": date_checked_out if checked_out else "",
            # The sentence the UI has to carry, because Help says the status field lies: it does not
            # exchange data on its own (printed p.3).
            "exchanges_data": str(STATUS_CHANGE_EXCHANGES_DATA).lower(),
        }

    def global_data_effect(self) -> dict[str, bool]:
        """Help p.4: "Existing global data which is used in the project is not updated ... New global
        data ... is added"."""

        return {"existing_global_data_updated": False, "new_global_data_added": True}

    def local_database(self) -> str:
        """Help p.2: the file this wizard writes, named after the database it came from."""

        return local_database_name(self.source_database)

    def check_out_summary(self) -> dict[str, object]:
        """What Finish would export, in the terms the wizard itself uses (pp.1-2)."""

        return {
            "project_ids": list(self.selection.project_ids),
            "closed_project_ids": sorted(
                set(self.selection.project_ids) - set(self.selection.open_project_ids)
            ),
            "baselines": list(self.selected_baselines),
            "local_databases": (
                [self.local_database()]
                if self.procedure is Procedure.CHECK_OUT_LOCAL_DATABASE
                else []
            ),
            "target": self.target.value if self.target else None,
            "exchanges_data": True,
        }

    def check_in_summary(self) -> dict[str, object]:
        """What Finish would import, including the two options p.3 gives it a dialog for."""

        return {
            "import_action": self.import_action.value if self.import_action else None,
            "delete_unreferenced": self.delete_unreferenced,
            "delete_data_types": list(self.delete_data_types),
            "baselines": list(self.selected_baselines),
            # p.4 step 5: "Enter the Login name and Password for the local database." The XML road
            # has no such window, which is why this is a rule and not a form field.
            "local_database_login_required": self.procedure is Procedure.CHECK_IN_LOCAL_DATABASE,
            # p.3 step 7, on the road that has the window. ``None`` means no currency was selected;
            # ``offered`` false means the dictionary gave the wizard nothing to select from, which the
            # route states instead of refusing a Finish the user could not have earned.
            "currency_type": (
                self.currency_type.strip() or None
                if self.procedure is Procedure.CHECK_IN_XML
                else None
            ),
            "currency_type_offered": bool(self.available_currencies),
            "global_data_effect": self.global_data_effect(),
            "exchanges_data": True,
        }


@dataclass(frozen=True)
class CheckOutConsequence:
    """Help p.1: once checked out the project "can no longer be modified until it has been checked
    in", and other users "will be able to open the projects ... but will not be able to modify them"."""

    project_modifiable_by_owner: bool = False
    project_readable_by_others: bool = True
    project_modifiable_by_others: bool = False
    local_database_overwritten_each_check_out: bool = True
    separate_local_database_per_eppm_database: bool = True
    # p.1, the bullet that says the export ignores the profile that limits the user's eyes:
    # "all data for the project is exported to the local database, including data which the user is
    # prevented from seeing by their security profile".
    local_database_export_bypasses_security_profile: bool = True


@dataclass(frozen=True)
class CheckInConsequence:
    """Help p.1, the bulleted rules a check-in is judged by.

    These are the ones a UI cannot infer from the wizard: "When you check in projects, project
    calendar data is replaced not merged. Global calendar data is not imported." and "If errors
    occur during the process of checking in from a local database, no data will be imported."
    """

    project_calendar_data_replaced_not_merged: bool = True
    global_calendar_data_imported: bool = False
    local_database_check_in_is_atomic: bool = True
    local_database_resource_security_honored: bool = False
    # p.1 again: "Checking in from a local database does not respect admin preferences limits during
    # import and can therefore import invalid data."
    local_database_check_in_respects_admin_preferences: bool = False


"""Scenario Service: the what-if (Reflection) lifecycle over real project data.

P6 v26 has no object called "scenario". The capability the Line-2 brief names
Scenario Service is what the product calls a **reflection project**: a copy of a
source project that stays linked to it. The sheet's cycle is Create a Reflection
→ change the reflection → preview differences → print the difference report →
merge it into the source (Help G57535-02, Ch. "Creating and Using Reflections",
printed p.19-21 of 61, corpus 15383-15456; pdf pages 281-284 of 647). This
service implements that cycle against the authoritative repositories, so the copy
is ordinary WBS/Activity/Relationship rows under a new ``project_id`` with status
``what_if`` — reachable from the Projects register, the Activity Workspace and the
scheduler exactly like any other project. There is no shadow scenario store.

Boundaries this module keeps:

* **Revision scoping.** Every read is a ``BackendScope(tenant, project, revision)``
  read, so the copy is taken from one stated source revision and the later
  difference/merge steps can detect that the source moved afterwards.
* **No invented scope.** The copy carries WBS elements (with their weighted
  milestones), activities and relationships. Baselines are carried only when the
  caller selects them, because that is what the Help's Copy Baselines dialog is
  (G57535-02 p.20 of 61, corpus 15418-15424: a project without baselines gets a
  reflection immediately, otherwise the dialog lists the baselines and the Copy
  column decides). It does
  not carry resources, costs, documents, risks or user-defined fields. Those are
  separate registered surfaces, and a caller asking for them gets
  ``SCENARIO_OPTION_UNSUPPORTED`` instead of a request that silently does
  nothing.
* **Authoritative state is not touched by comparison.** Reading the source is the
  strongest thing a difference run does; only :class:`~construction_pm.scenario_merge`
  writes to an existing project, and it writes through the same P6 APIs the browser
  uses so checkout, coarse permission and the privilege matrix still apply.
* **A shared reference build is not reflected.** The Projects register lists it
  apart and read-only, and :meth:`ScenarioService.create_reflection` refuses it with
  ``SCENARIO_SHARED_REFERENCE_READ_ONLY`` from the same read model, so the disabled
  menu and the service answer agree (DEC-013).
* **The register's Source Project column is a read of this link, not a second one.**
  p.24's FAQ at 15642-15643 makes it a read-only field of the row, so
  :meth:`ScenarioService.source_links` answers a whole page from
  ``list_for_tenant`` — the repository :meth:`require_reflection` already consults —
  and the client renders exactly what it returns. The cell is never editable, and no
  surface may write the link except ``create_reflection`` and the merge's own
  ``mark_merged`` stamp (DEC-014).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Callable, Iterable, Mapping

from .activity_master_repository import (
    ActivityMasterRepository,
    ActivityPersistenceError,
)
from .application.authorization import (
    ACCOUNT_GLOBAL_ADMIN,
    AuthorizationError,
    is_platform_owner,
)
from .application.project_lifecycle import ProjectLifecycleService, ProjectSummary
from .backend_p0.models import BackendScope
from .p6_baseline_activity_repository import (
    P6BaselineActivity,
    P6BaselineActivityPersistenceError,
)
from .p6_baseline_assignment import (
    BASELINE_ROLE_PROJECT,
    BASELINE_SOURCE_BASELINE,
    P6BaselineAssignmentError,
)
from .p6_baseline_repository import P6Baseline, P6BaselinePersistenceError
from .p6_data_limits import (
    P6DataLimitError,
    P6DataLimitPolicy,
    limits_or_defaults as data_limits_for,
)
from .p6_id_lengths import (
    P6IdLengthError,
    P6IdLengthPolicy,
    limits_or_defaults as id_lengths_for,
)
from .preview.storage import utc_now
from .relationship_master_repository import (
    RelationshipPersistenceError,
    RelationshipMasterRepository,
)
from .scenario_repository import (
    SCENARIO_OPEN,
    ScenarioPersistenceError,
    ScenarioRecord,
    ScenarioRepository,
)
from .wbs_master_repository import (
    WBSParentKind,
    WBSPersistenceError,
    WBSMaster,
    WBSMasterRepository,
)


SCENARIO_SERVICE_VERSION = "scenario-service.v1"

# The payload version of the register-wide Source Project read (p.24 at 15642-15643). It is a
# separate constant from ``SCENARIO_SERVICE_VERSION`` because the create/read cycle
# predates the column and a client has to be able to tell a service that answers the
# batch from one that 404s on it.
SCENARIO_SOURCE_LINKS_VERSION = "cubi-scenario-source-links.v1"

# The payload version of the Copy Baselines dialog read (G57535-02 p.20 at 15418-15424 and the
# dialog's own definition at 30097-30107). It is a separate constant for the same reason the
# Source Project column is: the create endpoint already accepts the answer, and a client has to
# be able to tell a deployment that paints the dialog from one that 404s when it is asked what
# the dialog should contain.
SCENARIO_COPY_BASELINES_VERSION = "cubi-scenario-copy-baselines.v1"

# The only dialog field this release acts on. ``copy_baselines`` is the Copy
# column of the Copy Baselines dialog (G57535-02 p.20 of 61, corpus 15422-15423),
# so it is accepted here;
# its value is validated against the source's real baselines.
SUPPORTED_COPY_OPTIONS = ("copy_baselines",)

# Dialog options this release deliberately does not implement. Refusing them is
# the honest behaviour: an accepted-but-ignored copy option would make the later
# difference report wrong about what the reflection actually holds. Each reason
# names the surface that owns the data instead of inventing a reflection-local
# copy path for it.
UNSUPPORTED_COPY_OPTIONS: dict[str, str] = {
    "copy_resources": "resource assignments belong to the resource surface",
    "copy_costs": "cost and expense rows belong to the cost surface",
    "copy_documents": "project documents belong to the documents surface",
    "copy_risks": "the risk register belongs to the risk surface",
    "copy_user_defined_fields": "UDF values belong to the UDF surface",
    "project_group": "reflecting a project group is not implemented",
}


class ScenarioError(ValueError):
    """Application-level refusal carrying the stable code the transport maps."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        self.detail: dict[str, Any] = {}
        super().__init__(message or code)

    def with_detail(self, **detail: Any) -> "ScenarioError":
        self.detail.update(detail)
        return self


@dataclass(frozen=True)
class ScenarioCopyReport:
    """What the copy actually moved, so the caller can verify it against the source."""

    wbs_elements: int = 0
    milestones: int = 0
    activities: int = 0
    relationships: int = 0
    source_root_mapped: bool = False
    baselines: int = 0
    baseline_activities: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "wbs_elements": self.wbs_elements,
            "milestones": self.milestones,
            "activities": self.activities,
            "relationships": self.relationships,
            "source_root_mapped": self.source_root_mapped,
            "baselines": self.baselines,
            "baseline_activities": self.baseline_activities,
        }


def _hierarchical_order(nodes: Iterable[WBSMaster]) -> tuple[WBSMaster, ...]:
    """Parents before children, deterministically, rejecting broken hierarchy.

    ``WBSMasterRepository.list`` sorts by parent and sequence, which does not
    guarantee a parent precedes its child once ids are arbitrary strings. The copy
    inserts rows that carry a foreign key to the parent element, so the order has
    to be derived explicitly instead of inherited from the query.
    """

    def key(node: WBSMaster) -> tuple[int, str, str]:
        return (node.sequence_number, node.wbs_id, node.code)

    emitted: dict[str, WBSMaster] = {}
    ordered: list[WBSMaster] = []
    remaining = list(nodes)
    while remaining:
        ready = sorted(
            (
                node
                for node in remaining
                if node.parent_kind is WBSParentKind.PROJECT
                or (node.parent_wbs_id or "") in emitted
            ),
            key=key,
        )
        if not ready:
            raise ScenarioError(
                "SCENARIO_WBS_HIERARCHY_UNRESOLVED",
                "the source WBS contains an element whose parent is missing",
            )
        for node in ready:
            emitted[node.wbs_id] = node
            ordered.append(node)
        remaining = [node for node in remaining if node.wbs_id not in emitted]
    return tuple(ordered)


def _reflection_suffix(name: str, index: int) -> str:
    return f"{name} - Reflection {index}"


def session_of(lifecycle: object, session_id: str, *, now: datetime) -> Any:
    """Resolve the caller's own session through whichever lifecycle boundary is wired.

    ``ProjectLifecycleService`` names it ``session``; the transport-facing
    :class:`~construction_pm.application.project_lifecycle_api.ProjectLifecycleAPI`
    names the same lookup ``get_session`` and returns the same fields. The scenario
    services accept either so the identity path is the product's, never a test-only
    shortcut; a composition with neither is a wiring defect and is refused as one.
    """

    resolve = getattr(lifecycle, "session", None) or getattr(lifecycle, "get_session", None)
    if not callable(resolve):
        raise ScenarioError("SCENARIO_LIFECYCLE_BOUNDARY_UNAVAILABLE")
    return resolve(session_id, now=now)


def actor_of(created: Any) -> str:
    """The creating user of a just-created project, from either boundary's shape.

    ``ProjectLifecycleService.create_project`` returns the ``ProjectContext`` itself,
    while ``ProjectLifecycleAPI`` wraps it in ``ProjectContextResponse``. Reading the
    actor through one helper keeps reflection creation working in both compositions
    instead of pinning it to one wrapper.
    """

    context = getattr(created, "context", created)
    return str(getattr(context, "user_id", "") or "")


class ScenarioService:
    """Create and inspect reflection projects against the authoritative stores.

    The dependencies are the same application service and repositories the product
    routes already use; nothing here keeps a parallel copy of project data.
    """

    def __init__(
        self,
        *,
        lifecycle: ProjectLifecycleService,
        scenarios: ScenarioRepository,
        wbs: WBSMasterRepository,
        activities: ActivityMasterRepository,
        relationships: RelationshipMasterRepository,
        baselines: Any,
        baseline_activities: Any,
        baseline_role_assignments: Any,
        # The Admin Preferences Data Limits tab. Help bounds the Copy column with it: "you can
        # select multiple baselines up to the maximum number of baselines permitted at the Admin
        # Preferences dialog box" (corpus 30103-30107). p6_data_limits records that the ceiling had
        # no enforcement site because CUBI implements no project-copy operation at all; the
        # reflection create is that site. Optional the way P6BaselineAPI leaves it: a surface
        # wired without the policy takes the tab's default ceiling, never a wider answer.
        data_limits: P6DataLimitPolicy | None = None,
        # G57535-02 ch. 12 printed p. 6 of 49 asks the administrator to “Click the ID
        # Lengths tab, then specify the number of characters each code may have. Valid
        # values are 1-40.”, and the Note on that same printed page adds that a changed
        # length “only applies when you add new codes or edit existing codes”. The
        # identical procedure is the fourth printed page of G57530-01 ch. 4. The tab names
        # six codes, the sixth being Project ID. Creating a reflection is the one
        # documented operation here that writes a new project ID onto a project that
        # already has a tab to read, so this is where that sixth field bites. Optional
        # exactly as ``data_limits`` above it is: a surface wired without the policy takes
        # the tab's widest length (40), never a narrower one.
        id_lengths: P6IdLengthPolicy | None = None,
        clock: Callable[[], datetime] = utc_now,
        audit: Any | None = None,
    ) -> None:
        self._lifecycle = lifecycle
        self._scenarios = scenarios
        self._wbs = wbs
        self._activities = activities
        self._relationships = relationships
        # Required rather than optional: the Copy Baselines dialog is part of the
        # documented create step, so a wiring that forgets these would answer a
        # real user request with a silently incomplete reflection.
        self._baselines = baselines
        self._baseline_activities = baseline_activities
        self._baseline_role_assignments = baseline_role_assignments
        self._data_limits = data_limits
        self._id_lengths = id_lengths
        self._clock = clock
        self._audit = audit

    # ------------------------------------------------------------------ create

    def create_reflection(
        self,
        session_id: str,
        source_project_id: str,
        *,
        name: str | None = None,
        reflection_project_id: str | None = None,
        options: Mapping[str, Any] | None = None,
        actor_roles: frozenset[str] = frozenset(),
        now: datetime | None = None,
    ) -> dict[str, Any]:
        """Copy ``source_project_id`` into a new ``what_if`` project and link it.

        This method *is* G57535-02 printed p.88 of 93 (corpus 6531-6542, the sheet's own
        footer at 6565): you copy a project before changing its status to What-If, so the
        change cannot reach the other projects in the EPS. Help gets there through four
        steps and ends at Select What-If in the Status field; CUBI answers the page with
        one command, in the page's own order -- the copy exists first, the status second,
        so the source is only ever read.

        The source is only read. Every write lands in the new project, which is
        created through the same ``ProjectLifecycleService`` path the Projects
        register uses, so membership, the coarse permission model and the audited
        status change behave exactly as they do for a hand-created project.
        """

        moment = self._now(now)
        options = dict(options or {})
        self._reject_unsupported_options(options)
        source = self._readable_project(session_id, source_project_id, now=moment)
        # Read before any write: the shared-reference answer has to come first, so a
        # refused request never leaves a half-created reflection behind.
        self._refuse_shared_reference_source(session_id, source, now=moment)
        tenant_id = source.tenant_id
        source_scope = BackendScope(tenant_id, source.project_id, source.revision)
        # The Copy Baselines answer is resolved before anything is written,
        # because the Help puts the dialog before the copy is made: an unknown
        # baseline id must not leave a half-created reflection behind.
        chosen_baselines = self._resolve_baseline_selection(
            source_scope, options, actor_roles=actor_roles
        )

        reflection_id = (reflection_project_id or "").strip()
        if reflection_id:
            if reflection_id == source.project_id:
                raise ScenarioError("SCENARIO_SELF_REFERENCE", reflection_id)
            if self._project_exists(session_id, reflection_id, now=moment):
                raise ScenarioError("SCENARIO_REFLECTION_ALREADY_EXISTS", reflection_id)
        else:
            reflection_id = self._free_reflection_id(session_id, source.project_id, now=moment)
        # Checked once, after the id is settled, so a typed id and a generated one meet the
        # same ceiling: the Note makes the tab bind the next project code added, not the next
        # keystroke. Nothing has been written yet, so a refusal leaves no half-created
        # reflection behind -- the same order the baseline ceiling above it keeps.
        self._check_project_id_ceiling(
            source_scope, reflection_id, actor_roles=actor_roles
        )

        existing = self._scenarios.list_for_source(tenant_id, source.project_id)
        reflection_name = (name or "").strip() or _reflection_suffix(
            source.name, len(existing) + 1
        )
        try:
            created = self._lifecycle.create_project(
                session_id,
                reflection_id,
                reflection_name,
                description=source.description,
                start_date=source.start_date,
                date_system=source.date_system,
                primary_calendar_id=source.primary_calendar_id,
                business_domain=source.business_domain,
                obs_responsible_manager=source.obs_responsible_manager,
                website_url=source.website_url,
                default_activity_type=source.default_activity_type,
                default_percent_complete_type=source.default_percent_complete_type,
                default_duration_type=source.default_duration_type,
                # The source's default cost account belongs to the source project's
                # hierarchy; the new project has no cost accounts yet, so the
                # lifecycle service would reject the reference.
                default_cost_account_id="",
                # p.24's create procedure (at 15621) says the reflection is made by
                # "assigning it to the appropriate OBS". CUBI has no dialog that picks an
                # OBS node for a copy, so the appropriate one is the source's own
                # assignment, carried through the lifecycle service so the OBS is validated.
                obs_id=source.obs_id,
                activity_id_prefix=source.activity_id_prefix,
                activity_id_suffix=source.activity_id_suffix,
                activity_id_increment=source.activity_id_increment,
                increment_activity_id=source.increment_activity_id,
                now=moment,
            )
        except ScenarioError:
            raise
        except Exception as exc:
            # A reflection is a project, so the Help's Add Projects privilege
            # (G57530-01 p.68) governs it: the lifecycle service's refusal is
            # carried out unchanged instead of being masked by a copy error.
            raise ScenarioError(str(exc)) from exc
        actor_user_id = actor_of(created)
        # p.88's step 4 changes the status in Project Details and its Note (6541-6542)
        # says the change needs the appropriate access rights. So the what-if status goes
        # through the lifecycle service rather than a column write: the Projects register
        # shows the same audited status event a manual change would have produced, and the
        # same policy decides it. _status_failure keeps the Note's refusal apart from a
        # storage failure, because they are different answers to the user.
        reflection = self._readable_project(session_id, reflection_id, now=moment)
        try:
            reflection = self._lifecycle.set_project_status(
                session_id,
                reflection_id,
                status="what_if",
                expected_revision=reflection.settings_revision,
                now=moment,
            )
        except ScenarioError:
            raise
        except Exception as exc:
            raise self._status_failure(exc, reflection_id=reflection_id) from exc

        reflection_scope = BackendScope(tenant_id, reflection.project_id, reflection.revision)
        try:
            copy = self._copy_schedule(
                source_scope, reflection_scope, chosen_baselines
            )
        except (
            WBSPersistenceError,
            ActivityPersistenceError,
            RelationshipPersistenceError,
            P6BaselinePersistenceError,
            P6BaselineActivityPersistenceError,
            P6BaselineAssignmentError,
        ) as exc:
            raise self._copy_failure(
                exc, source=source, reflection=reflection, actor_user_id=actor_user_id
            ) from exc

        record = ScenarioRecord(
            tenant_id=tenant_id,
            project_id=reflection.project_id,
            source_tenant_id=tenant_id,
            source_project_id=source.project_id,
            source_revision=source.revision,
            created_by=actor_user_id,
            created_at=moment,
            status=SCENARIO_OPEN,
        )
        try:
            self._scenarios.insert(record)
        except ScenarioPersistenceError as exc:
            # The schedule copy is already durable. Losing only the link would
            # leave an orphan what-if project with no recorded source, so the
            # failure is surfaced rather than swallowed.
            raise ScenarioError(
                "SCENARIO_LINK_WRITE_FAILED",
                "the reflection project was created but its source link was not stored",
            ).with_detail(reflection_project_id=reflection.project_id, reason=str(exc)) from exc

        self._record_audit(
            tenant_id=tenant_id,
            project_id=reflection.project_id,
            actor_user_id=actor_user_id,
            action="scenario.reflection.create",
            detail={
                "source_project_id": source.project_id,
                "source_revision": source.revision,
                **copy.as_dict(),
            },
        )
        return {
            "contract_version": SCENARIO_SERVICE_VERSION,
            "kind": "scenario_reflection",
            "scenario": record.as_dict(),
            "source": self._project_dto(source),
            "reflection": self._project_dto(reflection),
            "copy": copy.as_dict(),
        }

    # ------------------------------------------------------------------- read

    def get_reflection(
        self, session_id: str, reflection_project_id: str, *, now: datetime | None = None
    ) -> dict[str, Any] | None:
        """The stored source link for one reflection, or ``None``."""

        moment = self._now(now)
        reflection = self._readable_project(session_id, reflection_project_id, now=moment)
        record = self._scenarios.get(reflection.tenant_id, reflection.project_id)
        if record is None:
            return None
        return {
            "contract_version": SCENARIO_SERVICE_VERSION,
            "kind": "scenario_reflection",
            "scenario": record.as_dict(),
            "reflection": self._project_dto(reflection),
        }

    def list_for_source(
        self, session_id: str, source_project_id: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Every reflection of one source project that this session may still read."""

        moment = self._now(now)
        source = self._readable_project(session_id, source_project_id, now=moment)
        visible: list[dict[str, Any]] = []
        for record in self._scenarios.list_for_source(source.tenant_id, source.project_id):
            if record.tenant_id != source.tenant_id:
                # A link must never cross tenants. A stored one is a defect and is
                # hidden from the caller rather than served.
                continue
            if self._project_exists(session_id, record.project_id, now=moment):
                visible.append(record.as_dict())
        return {
            "contract_version": SCENARIO_SERVICE_VERSION,
            "kind": "scenario_reflection_list",
            "source": self._project_dto(source),
            "reflections": tuple(visible),
        }

    def copy_baselines(
        self,
        session_id: str,
        source_project_id: str,
        *,
        now: datetime | None = None,
        actor_roles: frozenset[str] = frozenset(),
    ) -> dict[str, Any]:
        """What the Copy Baselines dialog shows before the operator marks anything.

        G57535-02 printed p.20 of 61 (corpus 15420-15424) puts this dialog on the Create
        Reflection path: "If the project does not contain any baselines, the system responds
        by creating a reflection. Otherwise, the system responds by displaying the Copy
        Baselines dialog box." The dialog's own definition (corpus 30097-30107) names the
        three things a client has to paint, and this read answers each from the store that
        owns it rather than from a second copy (DEC-014):

        * "Project Name/Baseline Name: The Project baselines that are available." --
          :meth:`P6BaselineRepository.list` over the source's own scope, the same call
          :meth:`_resolve_baseline_selection` validates an answer against, so the rows the
          dialog offers and the rows the create accepts are one list, not two.
        * "Project Baseline: A read-only checkbox column that is marked if the baseline is
          selected as the project baseline. You can select which baseline is the project
          baseline in the Assign Baselines dialog box." -- the ``PROJECT`` role slot of the
          baseline assignment store, which is what the Assign Baselines dialog writes. The
          row is only marked when that slot points at a baseline: Help's read-only column
          marks a baseline, and a slot aimed at the current project data marks nothing.
        * "up to the maximum number of baselines permitted at the Admin Preferences dialog
          box" -- :meth:`_copy_ceiling`, read per request.

        The list is the dialog's visibility answer as much as its content: an empty
        ``baselines`` is exactly the case Help says skips the dialog and creates the
        reflection, so no separate flag is invented for it.
        """

        moment = self._now(now)
        source = self._readable_project(session_id, source_project_id, now=moment)
        source_scope = BackendScope(source.tenant_id, source.project_id, source.revision)
        project_baseline_id = self._project_baseline_id(source_scope)
        ceiling = self._copy_ceiling(source_scope, actor_roles)
        rows = tuple(
            {
                "baseline_id": baseline.baseline_id,
                "name": baseline.name,
                "baseline_type": baseline.baseline_type,
                "project_name": source.name,
                # The read-only column (corpus 30100-30102): marked, never marked here.
                "is_project_baseline": baseline.baseline_id == project_baseline_id,
                "source_revision": baseline.source_revision,
                "created_at": baseline.created_at,
            }
            for baseline in self._baselines.list(source_scope)
        )
        return {
            "contract_version": SCENARIO_COPY_BASELINES_VERSION,
            "kind": "scenario_copy_baselines",
            "source": self._project_dto(source),
            "baselines": rows,
            # The ceiling travels as the number the tab holds, with ``null`` for the unbounded
            # field: a client that had to guess between "0" and "no limit" would disable the
            # Copy column on a project whose administrator left the box empty.
            "max_copy": ceiling,
        }

    def _project_baseline_id(self, source_scope: BackendScope) -> str | None:
        """The baseline the ``PROJECT`` slot marks, or ``None`` when nothing is marked."""

        try:
            assignment = self._baseline_role_assignments.get(
                source_scope, BASELINE_ROLE_PROJECT
            )
        except P6BaselineAssignmentError as exc:
            # A slot this service cannot read is a store defect, and answering "no project
            # baseline" to a dialog that is about to hide the marker would turn that defect
            # into a wrong screen. Refuse with the reason attached instead.
            raise ScenarioError(
                "SCENARIO_BASELINE_SLOT_UNREADABLE",
                "the project baseline marker could not be read",
            ).with_detail(project_id=source_scope.project_id, reason=str(exc)) from exc
        if assignment is None or assignment.source_kind != BASELINE_SOURCE_BASELINE:
            return None
        return assignment.baseline_id

    def source_links(
        self, session_id: str, project_ids: Iterable[str], *, now: datetime | None = None
    ) -> dict[str, Any]:
        """The Source Project answer for a whole page of register rows.

        G57535-02 p.24's FAQ (at 15642-15643) makes the link a field of the row:
        "The system responds by displaying the name of the Project ID in the Source
        Project field of reflection projects. Note that this field is read-only."
        The register paints many rows at once, so the column is answered in one
        round: :meth:`ScenarioRepository.list_for_tenant` is read once per tenant the
        caller asked about, through the same repository :meth:`require_reflection`
        uses when the merge resolves its source. Nothing here keeps a second copy of
        the link, and no store method is invented for a column (DEC-014).
        """

        moment = self._now(now)
        asked: list[str] = []
        for raw in project_ids:
            project_id = str(raw or "").strip()
            if project_id and project_id not in asked:
                asked.append(project_id)
        readable: dict[str, str] = {}
        for project_id in asked:
            try:
                project = self._readable_project(session_id, project_id, now=moment)
            except ScenarioError:
                # A row this session may not read gets no answer, and no refusal
                # either: the column is a read, and an empty cell is what the register
                # already shows for a row that is not there. Deciding this row is the
                # menu's job, not the column's (DEC-014).
                continue
            readable[project_id] = project.tenant_id
        links: dict[str, dict[str, Any]] = {}
        orphaned: list[str] = []
        resolves: dict[str, bool] = {}
        for tenant_id in sorted(set(readable.values())):
            for record in self._scenarios.list_for_tenant(tenant_id):
                if readable.get(record.project_id) != tenant_id:
                    # Not one of the rows on this page, so it is not this read's
                    # business. The register is a projection of the same store the
                    # merge writes, so a link can never be wider than the list.
                    continue
                if record.tenant_id != tenant_id or record.source_tenant_id != tenant_id:
                    # The rule :meth:`list_for_source` states: a link must never cross
                    # tenants, and a stored one that does is hidden from the caller
                    # rather than served.
                    continue
                source_id = record.source_project_id
                if source_id not in resolves:
                    # p.24's FAQ at 15648-15649: deleting the source project empties the
                    # field. CUBI has no delete-project surface yet, so what this column
                    # can observe is the source no longer resolving for this session,
                    # decided by the same read the reflection list applies (DEC-014).
                    resolves[source_id] = self._project_exists(
                        session_id, source_id, now=moment
                    )
                if resolves[source_id]:
                    links[record.project_id] = record.as_dict()
                else:
                    orphaned.append(record.project_id)
        return {
            "contract_version": SCENARIO_SOURCE_LINKS_VERSION,
            "kind": "scenario_source_links",
            "requested": len(asked),
            # Readable rows that are not reflections. The cell is empty for them, which
            # is a different statement from "no answer was read" (p.24 at 15642-15643:
            # the field belongs to reflection projects).
            "unlinked": tuple(
                pid for pid in asked if pid in readable and pid not in links and pid not in orphaned
            ),
            # Rows whose stored link names a source this session can no longer resolve:
            # the field is empty for the same documented reason, and the code keeps the
            # two apart so a divergence is auditable instead of looking like a gap.
            "orphaned": tuple(orphaned),
            "links": links,
        }

    def require_reflection(
        self, tenant_id: str, project_id: str
    ) -> ScenarioRecord:
        """The stored link for a reflection, refusing anything else.

        Merge and difference runs are only meaningful for a project whose source
        is recorded, so the guard lives here rather than in each caller.
        """

        record = self._scenarios.get(tenant_id, project_id)
        if record is None:
            raise ScenarioError("SCENARIO_NOT_A_REFLECTION", project_id)
        return record

    # ------------------------------------------------------------- internals

    def _now(self, now: datetime | None) -> datetime:
        moment = self._clock() if now is None else now
        if not isinstance(moment, datetime) or moment.tzinfo is None or moment.utcoffset() is None:
            raise ScenarioError("SCENARIO_CLOCK_MUST_BE_TIMEZONE_AWARE")
        return moment

    def _reject_unsupported_options(self, options: Mapping[str, Any]) -> None:
        for key, value in options.items():
            if not value:
                continue
            if key in UNSUPPORTED_COPY_OPTIONS:
                raise ScenarioError(
                    "SCENARIO_OPTION_UNSUPPORTED",
                    f"{key} is not copied by the reflection service",
                ).with_detail(option=key, reason=UNSUPPORTED_COPY_OPTIONS[key])
            if key in SUPPORTED_COPY_OPTIONS:
                continue
            raise ScenarioError("SCENARIO_OPTION_UNKNOWN").with_detail(option=key)

    def _refuse_shared_reference_source(
        self, session_id: str, source: ProjectSummary, *, now: datetime
    ) -> None:
        """A shared reference project is not reflected (DEC-013).

        Help G57535-02 prints *Create Reflection* for a normal register row
        (p.19-20); a shared reference build is listed apart from the personal
        projects and opens read-only, so the register disables the command on it.
        This service has to answer the same way, or the menu becomes the only
        thing standing between a caller and a copy of data the tenant does not own
        (DEC-010: a dialog is never more permissive than the service).

        One source of truth decides it: the lifecycle's own shared-reference list,
        which is the read model behind ``GET /api/shared-projects`` and behind the
        register's ``Shared`` badge. The refusal names the data's nature rather
        than a missing role — no grant unlocks a read-only reference build — so it
        is not ``PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`` (CUBI-ARCH-ROLE-001, D-44).

        The single account the authorization model never caps keeps its reach: a
        global administrator (the platform owner, which holds that role) reflects
        a reference build on purpose, and the copy is still a read of the source
        plus a write to a new project it owns.
        """

        list_shared = getattr(self._lifecycle, "list_shared_reference_projects", None)
        if not callable(list_shared):
            # A composition with no shared read model has no shared projects.
            # Inventing a refusal here would gate on a store that cannot answer.
            return
        try:
            listed = list_shared(session_id, now=now)
        except ScenarioError:
            raise
        except Exception as exc:  # the session lookup is the lifecycle's own
            raise ScenarioError(str(exc)) from exc
        rows = getattr(listed, "projects", listed)
        if not any(str(getattr(row, "project_id", "")) == source.project_id for row in rows):
            return
        session = session_of(self._lifecycle, session_id, now=now)
        roles = frozenset(getattr(session, "roles", ()) or ())
        if ACCOUNT_GLOBAL_ADMIN in roles or is_platform_owner(roles):
            return
        if str(getattr(session, "account_type", "") or "") == ACCOUNT_GLOBAL_ADMIN:
            return
        raise ScenarioError(
            "SCENARIO_SHARED_REFERENCE_READ_ONLY",
            "shared reference projects are read-only and cannot be reflected",
        ).with_detail(
            source_tenant_id=source.tenant_id,
            source_project_id=source.project_id,
        )

    def _readable_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> ProjectSummary:
        try:
            return self._lifecycle.get_project(session_id, project_id, now=now)
        except ScenarioError:
            raise
        except Exception as exc:  # ProjectLifecycleError / AuthorizationError
            raise ScenarioError(str(exc)) from exc

    def _project_exists(self, session_id: str, project_id: str, *, now: datetime) -> bool:
        try:
            self._lifecycle.get_project(session_id, project_id, now=now)
        except Exception:
            return False
        return True

    def _free_reflection_id(self, session_id: str, source_project_id: str, *, now: datetime) -> str:
        for index in range(1, 1000):
            candidate = f"{source_project_id}-R{index}"
            if not self._project_exists(session_id, candidate, now=now):
                return candidate
        raise ScenarioError("SCENARIO_REFLECTION_ID_EXHAUSTED")

    def _copy_failure(
        self,
        exc: Exception,
        *,
        source: ProjectSummary,
        reflection: ProjectSummary,
        actor_user_id: str,
    ) -> ScenarioError:
        self._record_audit(
            tenant_id=source.tenant_id,
            project_id=reflection.project_id,
            actor_user_id=actor_user_id,
            action="scenario.reflection.create_failed",
            detail={
                "source_project_id": source.project_id,
                "source_revision": source.revision,
                "reason": str(exc),
            },
        )
        return ScenarioError(
            "SCENARIO_COPY_FAILED", "the reflection project could not be populated"
        ).with_detail(
            source_project_id=source.project_id,
            reflection_project_id=reflection.project_id,
            reason=str(exc),
        )

    def _status_failure(self, exc: Exception, *, reflection_id: str) -> ScenarioError:
        """Answer p.88's Note as the refusal it is, not as a broken write.

        "Changing a project's status requires the appropriate access rights." When that is
        what refused the mark, the caller is told the grant is missing (403, the same
        convention ``SCENARIO_MERGE_WRITE_DENIED`` uses) instead of being sent a 500 for a
        storage problem it cannot diagnose. A real write failure keeps the old code.

        Both answers name the reflection project that was left behind: a reflection is a
        project, and this repository does not delete projects (DEC-003/DEC-004), so the
        honest sentence says what exists rather than pretending nothing was created.
        """
        denied = isinstance(exc, AuthorizationError) or "authorization denied" in str(exc)
        if denied:
            return ScenarioError(
                "SCENARIO_STATUS_WRITE_DENIED",
                "the reflection project was created but was not marked what-if: changing"
                " a project's status requires the appropriate access rights",
            ).with_detail(
                reflection_project_id=reflection_id,
                reason=str(exc),
                access_rights_required=True,
            )
        return ScenarioError(
            "SCENARIO_STATUS_WRITE_FAILED",
            "the reflection project was created but was not marked what-if",
        ).with_detail(
            reflection_project_id=reflection_id,
            reason=str(exc),
            access_rights_required=False,
        )

    def _resolve_baseline_selection(
        self,
        source_scope: BackendScope,
        options: Mapping[str, Any],
        *,
        actor_roles: frozenset[str] = frozenset(),
    ) -> tuple[P6Baseline, ...]:
        """Answer the Copy Baselines dialog against the source's real baselines.

        ``copy_baselines`` accepts ``True`` for every baseline the source holds
        at the pinned revision, or a list of baseline ids. Anything else is
        refused: a silently ignored selection would make the reflection claim to
        hold baselines it does not.

        The selection is then measured against the Admin Preferences ceiling, which is
        what the dialog's own definition does: "Mark this checkbox to select a baseline
        to be copied. ... you can select multiple baselines up to the maximum number of
        baselines permitted at the Admin Preferences dialog box" (corpus 30103-30107).
        CUBI's Data Limits tab stores that number as ``baselines_copied_with_project``
        (G57530-01 §4 p.39), and ``p6_data_limits`` records that the field had no
        enforcement site because CUBI implements no project-copy operation - the
        reflection create is that operation, so this is where the ceiling starts to
        bite. The ceiling is checked on the *selection*, after ids are validated and
        after duplicates collapse, because the Help counts baselines marked in the
        dialog rather than clicks made. Crossing it refuses the request instead of
        copying the first N: a reflection that quietly holds fewer baselines than the
        operator marked would be wrong in the difference report that follows.
        """

        value = options.get("copy_baselines")
        if not value:
            return ()
        available = self._baselines.list(source_scope)
        if value is True:
            self._check_copy_ceiling(
                source_scope, len(available), actor_roles=actor_roles
            )
            return available
        if not isinstance(value, (list, tuple)):
            raise ScenarioError(
                "SCENARIO_OPTION_INVALID",
                "copy_baselines must be true or a list of baseline ids",
            ).with_detail(option="copy_baselines", received=type(value).__name__)
        wanted: list[str] = []
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ScenarioError("SCENARIO_OPTION_INVALID").with_detail(
                    option="copy_baselines", received=repr(item)
                )
            wanted.append(item.strip())
        by_id = {baseline.baseline_id: baseline for baseline in available}
        missing = [item for item in wanted if item not in by_id]
        if missing:
            # Help creates the reflection without a dialog when the source has no
            # baselines, so asking for a named one that is not there is a refusal
            # rather than a no-op.
            raise ScenarioError(
                "SCENARIO_BASELINE_NOT_FOUND",
                f"{missing[0]} is not a baseline of {source_scope.project_id}",
            ).with_detail(
                requested=tuple(missing),
                available=tuple(sorted(by_id)),
            )
        chosen = tuple(by_id[item] for item in dict.fromkeys(wanted))
        self._check_copy_ceiling(source_scope, len(chosen), actor_roles=actor_roles)
        return chosen

    def _copy_ceiling(
        self, source_scope: BackendScope, actor_roles: frozenset[str] = frozenset()
    ) -> int | None:
        """The number the Copy column is bounded by, read from the tab at ask time.

        ``None`` means this actor is not bounded: either the field is unbounded, or the
        platform-owner exemption of ``p6_data_limits.for_actor`` applies. Reporting the
        stored number to an exempt actor would make the dialog refuse markings the create
        then accepts, which is the wrong way round for a screen whose whole job is to say
        what may be marked. The value is read per request, never cached, because the
        Administrator can change the tab between two opens of the same dialog.
        """

        limits = data_limits_for(
            self._data_limits,
            source_scope.tenant_id,
            source_scope.project_id,
            actor_roles=actor_roles,
        )
        if limits.owner_exempt:
            return None
        return limits.maximum_for("baselines_copied_with_project")

    def _check_copy_ceiling(
        self,
        source_scope: BackendScope,
        count: int,
        *,
        actor_roles: frozenset[str] = frozenset(),
    ) -> None:
        """Ask the tab's own check, and answer as a scenario refusal if it refuses.

        ``DataLimits.check`` is the single place the ceiling is compared, so this cannot
        drift from the number the Administration screen writes; the exception type is
        converted only so the route answers with the scenario payload shape (code,
        message_key, detail) rather than a bare ValueError, keeping the 400-with-its-own-
        code convention every other limit refusal in the product uses.
        """

        try:
            data_limits_for(
                self._data_limits,
                source_scope.tenant_id,
                source_scope.project_id,
                actor_roles=actor_roles,
            ).check_count("baselines_copied_with_project", count)
        except P6DataLimitError as exc:
            raise ScenarioError(
                exc.code,
                f"{count} baselines exceeds the {exc.limit} allowed by Admin Preferences",
            ).with_detail(kind=exc.kind, limit=exc.limit, value=exc.value) from exc

    def _check_project_id_ceiling(
        self,
        source_scope: BackendScope,
        reflection_id: str,
        *,
        actor_roles: frozenset[str] = frozenset(),
    ) -> None:
        """Bound the new project's ID with the sixth field of the ID Lengths tab.

        G57535-02 ch. 12 printed p. 6 of 49 asks the administrator to “specify the number
        of characters each code may have. Valid values are 1-40.”, and the Note beside it
        says a change “only applies when you add new codes or edit existing codes”. The
        same procedure prints as the fourth page of G57530-01 ch. 4. Of the
        six codes the tab lists, Project ID was the one CUBI stored without a write path
        for: the ordinary create has no tab to read yet, because Admin Preferences is
        keyed on (tenant, project) rather than database-wide, and a project that does not
        exist has no row. The reflection create does have a row - the source's - and it is
        the operation the printed Copy Baselines dialog belongs to, so the ceiling is
        read from the source's tab and compared with the ID the copy is about to write.
        A project created by hand from the register stays outside the field for that reason,
        and the decision register records the per-project keying as the open half of the
        scoping choice rather than pretending the sixth field is fully applied.

        The check is the tab's, not a number invented here: ``IdLengths.check`` compares
        lengths only, and the platform-owner exemption of ``for_actor`` applies through the
        same policy object the Administration screen is wired to, so an owner account
        creating a reflection is unbounded exactly as it is unbounded on the other five
        codes.
        """

        try:
            id_lengths_for(
                self._id_lengths,
                source_scope.tenant_id,
                source_scope.project_id,
                actor_roles=actor_roles,
            ).check("project_id", reflection_id)
        except P6IdLengthError as exc:
            raise ScenarioError(
                exc.code,
                f"{reflection_id} is longer than the {exc.limit} characters Admin "
                "Preferences allows for a project ID",
            ).with_detail(
                kind=exc.kind, limit=exc.limit, length=exc.length
            ) from exc

    def _copy_baselines(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        chosen: tuple[P6Baseline, ...],
        wbs_map: Mapping[str, str],
    ) -> tuple[int, int]:
        """Copy each selected baseline, its activity values and its role slots.

        The baseline rows are re-stamped with the reflection's scope, because
        they are revision-bound to the project that now owns them. Their
        ``source_revision`` stays the source's: it records when the dataset was
        captured, and rewriting it would invent a capture the reflection never
        had. Baseline activity ``wbs_id`` values follow the same root remap the
        activity copy uses.
        """

        baseline_count = 0
        activity_count = 0
        for baseline in chosen:
            self._baselines.upsert(replace(baseline, scope=reflection_scope))
            baseline_count += 1
            rows = self._baseline_activities.list(source_scope, baseline.baseline_id)
            if rows:
                self._baseline_activities.save_many(
                    tuple(
                        replace(
                            row,
                            scope=reflection_scope,
                            wbs_id=wbs_map.get(row.wbs_id or "", row.wbs_id or "")
                            if row.wbs_id
                            else None,
                        )
                        for row in rows
                    )
                )
                activity_count += len(rows)
            for assignment in self._baseline_role_assignments.list(source_scope):
                if assignment.baseline_id != baseline.baseline_id:
                    continue
                # The new project has no slots yet, so ``replace`` only matters
                # for a retried copy of the same reflection.
                self._baseline_role_assignments.assign(
                    replace(assignment, scope=reflection_scope), replace=True
                )
        return baseline_count, activity_count

    def _copy_schedule(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        chosen_baselines: tuple[P6Baseline, ...] = (),
    ) -> ScenarioCopyReport:
        wbs_elements, milestones, root_mapped, wbs_map = self._copy_wbs(
            source_scope, reflection_scope
        )
        activities = self._copy_activities(source_scope, reflection_scope, wbs_map)
        relationships = self._copy_relationships(source_scope, reflection_scope)
        baselines, baseline_activities = self._copy_baselines(
            source_scope, reflection_scope, chosen_baselines, wbs_map
        )
        return ScenarioCopyReport(
            wbs_elements=wbs_elements,
            milestones=milestones,
            activities=activities,
            relationships=relationships,
            source_root_mapped=root_mapped,
            baselines=baselines,
            baseline_activities=baseline_activities,
        )

    def _copy_wbs(
        self, source_scope: BackendScope, reflection_scope: BackendScope
    ) -> tuple[int, int, bool, dict[str, str]]:
        """Rebuild the source WBS tree inside the reflection project.

        ``create_for_user`` already gave the reflection its own project-root
        element, so the source root is mapped onto it instead of being copied:
        two project roots in one project violate the WBS store's own invariant.
        Child elements keep their ids and local codes, which are unique per
        parent inside one project. The returned map is what lets the activity
        copy point at the reflection's root rather than the source's.
        """

        source_nodes = _hierarchical_order(self._wbs.list(source_scope))
        source_root = next(
            (node for node in source_nodes if node.parent_kind is WBSParentKind.PROJECT), None
        )
        target_nodes = self._wbs.list(reflection_scope)
        target_root = next(
            (node for node in target_nodes if node.parent_kind is WBSParentKind.PROJECT), None
        )
        if target_root is None:
            raise ScenarioError(
                "SCENARIO_REFLECTION_ROOT_MISSING",
                "the reflection project has no WBS root to copy into",
            )
        wbs_map: dict[str, str] = {}
        if source_root is not None:
            wbs_map[source_root.wbs_id] = target_root.wbs_id
        copied = 0
        milestones = 0
        for node in source_nodes:
            if node.parent_kind is WBSParentKind.PROJECT:
                continue
            parent_id = wbs_map.get(node.parent_wbs_id or "", node.parent_wbs_id or "")
            if not parent_id:
                raise ScenarioError(
                    "SCENARIO_WBS_HIERARCHY_UNRESOLVED",
                    f"{node.wbs_id} has no parent and is not the project root",
                )
            wbs_map[node.wbs_id] = node.wbs_id
            self._wbs.save(
                replace(
                    node,
                    scope=reflection_scope,
                    parent_kind=WBSParentKind.WBS,
                    parent_wbs_id=parent_id,
                    record_revision=0,
                ),
                expected_revision=0,
            )
            copied += 1
            milestone_rows = tuple(
                replace(milestone, scope=reflection_scope, record_revision=0)
                for milestone in self._wbs.list_milestones(source_scope, node.wbs_id)
            )
            if milestone_rows:
                self._wbs.replace_milestones(
                    reflection_scope, node.wbs_id, milestone_rows, expected_revision=1
                )
                milestones += len(milestone_rows)
        return copied, milestones, source_root is not None, wbs_map

    def _copy_activities(
        self,
        source_scope: BackendScope,
        reflection_scope: BackendScope,
        wbs_map: Mapping[str, str],
    ) -> int:
        copied = 0
        for activity in self._activities.list(source_scope):
            wbs_id = activity.wbs_id
            self._activities.save(
                replace(
                    activity,
                    scope=reflection_scope,
                    wbs_id=wbs_map.get(wbs_id or "", wbs_id) if wbs_id else None,
                    record_revision=0,
                ),
                expected_revision=0,
            )
            copied += 1
        return copied

    def _copy_relationships(
        self, source_scope: BackendScope, reflection_scope: BackendScope
    ) -> int:
        copied = 0
        for relationship in self._relationships.list(source_scope):
            self._relationships.save(
                replace(relationship, scope=reflection_scope, record_revision=0),
                expected_revision=0,
            )
            copied += 1
        return copied

    def _project_dto(self, project: ProjectSummary) -> dict[str, Any]:
        return {
            "tenant_id": project.tenant_id,
            "project_id": project.project_id,
            "name": project.name,
            "revision": project.revision,
            "settings_revision": project.settings_revision,
            "status": project.status,
        }

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        detail: Mapping[str, Any],
    ) -> None:
        if self._audit is None:
            return
        try:
            self._audit.record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind="scenario_reflection",
                entity_id=project_id,
                detail=dict(detail),
            )
        except Exception:
            # Audit is best effort: a recording failure must not turn a completed,
            # authorised write into a client-visible error.
            return


__all__ = [
    "SCENARIO_SERVICE_VERSION",
    "SCENARIO_SOURCE_LINKS_VERSION",
    "UNSUPPORTED_COPY_OPTIONS",
    "ScenarioCopyReport",
    "ScenarioError",
    "ScenarioService",
    "actor_of",
    "session_of",
]

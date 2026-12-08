"""P6 v26 privilege catalogues and module access, transcribed from the reference Help.

Authority: *P6 Professional Administration Guide*, G57530-01, October 9, 2026,
Chapter 8 "Managing User Security (P6 Professional Only)". Every entry below
carries the PDF page it was read from. The standalone guide is not committed to
this repository, but the same chapter is, inside *P6 Professional Help*,
G57535-02, Chapter 12: the Global Privilege Definitions section starts at PDF
page 482 of ``docs/reference/help/engineering-v26/pages.txt`` and the Project
Privilege Definitions at page 488, so an audit re-verifies a page N claim with
``python tools/help_pdf_lookup.py page 48x`` and the matching label.

Covered sections:

* "Global Privilege Definitions (P6 Professional Only)" — PDF pp. 61-67
* "Admin superuser" — PDF p. 67
* "Project Privilege Definitions (P6 Professional Only)" — PDF pp. 68-72
* "Project superuser" — PDF p. 73
* "Module access (P6 Professional Only)" — PDF p. 60
* "Rules for Usernames and Passwords" — PDF pp. 58-59

This module is deliberately data plus pure functions: it owns *what the
catalogue says*, not who may change it. Persistence and authorization live in
:mod:`construction_pm.security_profiles`.

Two kinds of coupling between privileges are distinguished, because the guide
words them differently and the dialog has to behave differently for each:

``implies``
    "This privilege also selects the '<x>' privilege" — marking the box pulls
    the others in. Resolved transitively by :func:`expand`.

``requires``
    "A profile must be assigned the '<x>' project privilege before you can
    select this privilege" — a hard selection precondition. :func:`missing_prerequisites`
    reports it so the dialog can refuse the click instead of silently granting
    an unusable privilege.

``also_requires``
    "To <do the thing>, users must also have the '<x>' privilege assigned to
    their profile" — not a selection rule, a runtime condition on a named
    feature. Kept so the UI can state it; never auto-selected.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence


GLOBAL_SCOPE = "global"
PROJECT_SCOPE = "project"

PRIVILEGE_SCOPES = (GLOBAL_SCOPE, PROJECT_SCOPE)


@dataclass(frozen=True)
class PrivilegeDefinition:
    """One checkbox row of the Security Profiles dialog."""

    key: str
    label_en: str
    scope: str
    group: str
    page: int
    summary_en: str
    implies: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    also_requires: tuple[str, ...] = ()
    label_fa: str = ""

    def as_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "label_en": self.label_en,
            "label_fa": self.label_fa,
            "scope": self.scope,
            "group": self.group,
            "page": self.page,
            "summary_en": self.summary_en,
            "implies": list(self.implies),
            "requires": list(self.requires),
            "also_requires": list(self.also_requires),
        }


def _g(
    key: str,
    label_en: str,
    group: str,
    page: int,
    summary_en: str,
    *,
    label_fa: str = "",
    implies: Sequence[str] = (),
    requires: Sequence[str] = (),
    also_requires: Sequence[str] = (),
) -> PrivilegeDefinition:
    return PrivilegeDefinition(
        key,
        label_en,
        GLOBAL_SCOPE,
        group,
        page,
        summary_en,
        tuple(implies),
        tuple(requires),
        tuple(also_requires),
        label_fa,
    )


def _p(
    key: str,
    label_en: str,
    group: str,
    page: int,
    summary_en: str,
    *,
    label_fa: str = "",
    implies: Sequence[str] = (),
    requires: Sequence[str] = (),
    also_requires: Sequence[str] = (),
) -> PrivilegeDefinition:
    return PrivilegeDefinition(
        key,
        label_en,
        PROJECT_SCOPE,
        group,
        page,
        summary_en,
        tuple(implies),
        tuple(requires),
        tuple(also_requires),
        label_fa,
    )


# --------------------------------------------------------------------------
# Global Privilege Definitions — G57530-01 Chapter 8, PDF pp. 61-67.
# Listed in dialog order, which is the order the guide documents them.
# --------------------------------------------------------------------------
GLOBAL_PRIVILEGES: tuple[PrivilegeDefinition, ...] = (
    _g(
        "global.edit_global_change_definitions",
        "Edit Global Change Definitions",
        "Global Change",
        61,
        "Create, modify and remove the Global Change specifications available to all users.",
    ),
    _g(
        "global.add_edit_delete_categories",
        "Add/Edit/Delete Categories",
        "Administration",
        61,
        "Create, modify and remove the categories data defined in the Admin Categories dialog.",
    ),
    _g(
        "global.delete_resources",
        "Delete Resources",
        "Resources",
        62,
        "Remove resource data. Deleting a resource also deletes its historical data, costs and "
        "spreads in every project it was assigned to.",
        implies=("global.add_resources", "global.edit_resources"),
    ),
    _g(
        "global.add_resources",
        "Add Resources",
        "Resources",
        62,
        "Create resource data.",
        implies=("global.edit_resources",),
    ),
    _g(
        "global.edit_resources",
        "Edit Resources",
        "Resources",
        62,
        "Modify resource data, and assign, modify and remove role assignments.",
        also_requires=(
            "global.view_resource_role_costs",
            "global.view_resource_role_proficiency",
        ),
    ),
    _g(
        "global.view_resource_role_proficiency",
        "View Resource Role Proficiency",
        "Resources",
        62,
        "Display, group/sort, filter, search and report on resource and role proficiency.",
        also_requires=("global.edit_resources",),
    ),
    _g(
        "global.add_edit_delete_cost_accounts",
        "Add/Edit/Delete Cost Accounts",
        "Cost Accounts",
        62,
        "Create, modify and remove cost accounts data.",
    ),
    _g(
        "global.import_xer_mpx",
        "Import P6 Professional XER and MPX",
        "Import / Export",
        62,
        "Import projects, resources and roles from XER and MPX. Only an Admin or Project "
        "Superuser may update an existing project from an XER file.",
        also_requires=("project.add_projects",),
    ),
    _g(
        "global.import_xml",
        "Import XML",
        "Import / Export",
        62,
        "Import projects from the XML format. A Microsoft Project import can only create a new "
        "project, never update an existing one.",
        also_requires=("project.add_projects",),
    ),
    _g(
        "global.import_xlsx",
        "Import XLSX",
        "Import / Export",
        63,
        "Import projects, resources and roles from XLSX files.",
    ),
    _g(
        "global.add_edit_delete_global_reports",
        "Add/Edit/Delete Global Reports",
        "Reports",
        63,
        "Create, modify and remove global reports, report groups and global report batches.",
    ),
    _g(
        "global.edit_global_tracking_layouts",
        "Edit Global Tracking Layouts",
        "Layouts & Filters",
        63,
        "Create, modify and remove global tracking layouts.",
    ),
    _g(
        "global.add_edit_delete_roles",
        "Add/Edit/Delete Roles",
        "Resources",
        63,
        "Create, modify and remove roles data.",
    ),
    _g(
        "global.edit_global_activity_codes",
        "Edit Global Activity Codes",
        "Codes",
        63,
        "Modify global activity codes, their values and the associated Visualizer colors.",
    ),
    _g(
        "global.add_global_activity_codes",
        "Add Global Activity Codes",
        "Codes",
        63,
        "Create global activity codes and code values.",
        implies=("global.edit_global_activity_codes",),
    ),
    _g(
        "global.delete_global_activity_codes",
        "Delete Global Activity Codes",
        "Codes",
        63,
        "Remove global activity codes and code values.",
        implies=("global.add_global_activity_codes", "global.edit_global_activity_codes"),
    ),
    _g(
        "global.add_edit_delete_global_calendars",
        "Add/Edit/Delete Global Calendars",
        "Calendars",
        63,
        "Create, modify and remove global calendars data.",
    ),
    _g(
        "global.add_edit_delete_resource_calendars",
        "Add/Edit/Delete Resource Calendars",
        "Calendars",
        63,
        "Create, modify and remove resource calendars data; also enables editing Shifts.",
    ),
    _g(
        "global.add_edit_delete_security_profiles",
        "Add/Edit/Delete Security Profiles",
        "Users & Security",
        63,
        "Create, modify and remove global and project security profiles.",
    ),
    _g(
        "global.add_edit_delete_users",
        "Add/Edit/Delete Users",
        "Users & Security",
        63,
        "Create, modify and remove user data.",
        also_requires=("global.provision_users_from_ldap",),
    ),
    _g(
        "global.add_edit_delete_global_layouts_filters",
        "Add/Edit/Delete Global Activity and Assignment Layouts and Filters",
        "Layouts & Filters",
        64,
        "Create, modify and remove global activity and resource assignment layouts and filters.",
    ),
    _g(
        "global.add_edit_delete_obs",
        "Add/Edit/Delete OBS",
        "Organization",
        64,
        "Create, modify and remove the hierarchical data of the global Organizational Breakdown "
        "Structure.",
    ),
    _g(
        "global.edit_project_codes",
        "Edit Project Codes",
        "Codes",
        64,
        "Modify project codes data, and create, modify and remove project code values.",
    ),
    _g(
        "global.add_project_codes",
        "Add Project Codes",
        "Codes",
        64,
        "Create project codes and code values.",
        implies=("global.edit_project_codes",),
    ),
    _g(
        "global.delete_project_codes",
        "Delete Project Codes",
        "Codes",
        64,
        "Remove project codes and code values.",
        implies=("global.add_project_codes", "global.edit_project_codes"),
    ),
    _g(
        "global.edit_assignment_codes",
        "Edit Assignment Codes",
        "Codes",
        64,
        "Modify assignment codes data, and create, modify and remove assignment code values.",
    ),
    _g(
        "global.add_assignment_codes",
        "Add Assignment Codes",
        "Codes",
        64,
        "Create assignment codes and code values.",
        implies=("global.edit_assignment_codes",),
    ),
    _g(
        "global.delete_assignment_codes",
        "Delete Assignment Codes",
        "Codes",
        64,
        "Remove assignment codes and code values.",
        implies=("global.add_assignment_codes", "global.edit_assignment_codes"),
    ),
    _g(
        "global.edit_resource_codes",
        "Edit Resource Codes",
        "Codes",
        64,
        "Modify resource codes data, and create, modify and remove resource code values.",
    ),
    _g(
        "global.add_resource_codes",
        "Add Resource Codes",
        "Codes",
        64,
        "Create resource codes and code values.",
        implies=("global.edit_resource_codes",),
    ),
    _g(
        "global.delete_resource_codes",
        "Delete Resource Codes",
        "Codes",
        64,
        "Remove resource codes and code values.",
        implies=("global.add_resource_codes", "global.edit_resource_codes"),
    ),
    _g(
        "global.add_role_codes",
        "Add Role Codes",
        "Codes",
        64,
        "Create role codes and code values.",
        implies=("global.edit_role_codes",),
    ),
    _g(
        "global.edit_role_codes",
        "Edit Role Codes",
        "Codes",
        65,
        "Modify role codes data, and create, modify and remove role code values.",
    ),
    _g(
        "global.delete_role_codes",
        "Delete Role Codes",
        "Codes",
        65,
        "Remove role codes and code values.",
        implies=("global.add_role_codes", "global.add_edit_delete_roles"),
    ),
    _g(
        "global.add_edit_delete_global_portfolios",
        "Add/Edit/Delete Global Portfolios",
        "Portfolios & Funding",
        65,
        "Create, modify and remove global portfolios.",
    ),
    _g(
        "global.administer_global_external_applications",
        "Administer Global External Applications",
        "Administration",
        65,
        "Create, modify and remove entries in the list of global external applications.",
    ),
    _g(
        "global.add_edit_delete_funding_sources",
        "Add/Edit/Delete Funding Sources",
        "Portfolios & Funding",
        65,
        "Create, modify and remove funding source data.",
    ),
    _g(
        "global.view_resource_role_costs",
        "View Resource and Role Costs/Financials",
        "Cost & Financials",
        65,
        "Display labor, material and nonlabor resource costs, role price/unit values and cost "
        "user defined fields. Without it those areas show dashes and cannot be edited.",
    ),
    _g(
        "global.administer_job_services",
        "Administer Job Services",
        "Administration",
        65,
        "Schedule the Apply Actuals, Batch Reports, Export, Schedule and Summarize services.",
    ),
    _g(
        "global.add_delete_secure_codes",
        "Add/Delete Secure Codes",
        "Secure Codes",
        65,
        "Create and remove every secure code type and its values.",
        implies=(
            "global.edit_secure_codes",
            "global.assign_secure_codes",
            "global.view_secure_codes",
        ),
    ),
    _g(
        "global.edit_secure_codes",
        "Edit Secure Codes",
        "Secure Codes",
        65,
        "Modify every secure code type and its values.",
        implies=("global.assign_secure_codes", "global.view_secure_codes"),
    ),
    _g(
        "global.assign_secure_codes",
        "Assign Secure Codes",
        "Secure Codes",
        65,
        "Assign every secure code type and its values.",
        implies=("global.view_secure_codes",),
    ),
    _g(
        "global.view_secure_codes",
        "View Secure Codes",
        "Secure Codes",
        66,
        "Display every secure code type and its values.",
    ),
    _g(
        "global.add_edit_delete_currencies",
        "Add/Edit/Delete Currencies",
        "Cost & Financials",
        66,
        "Create, modify and remove currencies data.",
    ),
    _g(
        "global.edit_admin_preferences",
        "Edit Admin Preferences",
        "Administration",
        66,
        "Modify the administrative preferences defined in the Admin Preferences dialog.",
    ),
    _g(
        "global.provision_users_from_ldap",
        "Provision Users from LDAP",
        "Users & Security",
        66,
        "Search the LDAP directory when provisioning. Loading an LDIF file stays available "
        "without it.",
        also_requires=("global.add_edit_delete_users",),
    ),
    _g(
        "global.add_edit_delete_global_visualizer_layouts",
        "Add/Edit/Delete Global Visualizer Layouts",
        "Visualizer",
        66,
        "Edit, rename and delete global Visualizer layouts, and promote layouts from the User "
        "or Project Layouts category.",
        also_requires=("project.add_edit_delete_project_visualizer_layouts",),
    ),
    _g(
        "global.add_edit_delete_global_visualizer_filters",
        "Add/Edit/Delete Global Visualizer Filters",
        "Visualizer",
        66,
        "Create, modify and remove global filters in Visualizer.",
    ),
    _g(
        "global.add_edit_delete_resource_curves",
        "Add/Edit/Delete Resource Curves",
        "Resources",
        66,
        "Create, modify and remove resource distribution curve definitions.",
    ),
    _g(
        "global.add_edit_delete_user_defined_fields",
        "Add/Edit/Delete User Defined Fields",
        "Administration",
        66,
        "Create, modify and remove user defined fields. Displaying them does not need this.",
    ),
    _g(
        "global.add_edit_delete_global_project_wbs_layouts",
        "Add/Edit/Delete Global Project/WBS Layouts",
        "Layouts & Filters",
        66,
        "Create, modify and remove global project and WBS layouts.",
    ),
    _g(
        "global.add_edit_delete_import_export_templates",
        "Add/Edit/Delete Microsoft and Primavera Templates",
        "Import / Export",
        66,
        "Create, modify and remove the templates used to import and export Excel, Project, XML "
        "and XER data.",
    ),
    _g(
        "global.add_edit_delete_activity_step_templates",
        "Add/Edit/Delete Activity Step Templates",
        "Templates",
        67,
        "Create, modify and remove Activity Step Templates.",
    ),
    _g(
        "global.add_edit_delete_financial_period_calendars",
        "Add/Edit/Delete Financial Period Calendars",
        "Calendars",
        67,
        "Create, modify and remove financial period calendars and their data.",
        also_requires=("project.edit_period_performance",),
    ),
    _g(
        "global.add_edit_delete_stored_images",
        "Add/Edit/Delete Stored Images",
        "Administration",
        67,
        "Create, modify and remove stored images.",
    ),
)


# --------------------------------------------------------------------------
# Project Privilege Definitions — G57530-01 Chapter 8, PDF pp. 68-72.
# --------------------------------------------------------------------------
PROJECT_PRIVILEGES: tuple[PrivilegeDefinition, ...] = (
    _p(
        "project.add_projects",
        "Add Projects",
        "Projects",
        68,
        "Create projects and modify EPS budget logs, funding sources and spending plans.",
    ),
    _p(
        "project.delete_projects",
        "Delete Projects",
        "Projects",
        68,
        "Delete, cut and paste projects within the EPS node.",
    ),
    _p(
        "project.summarize_projects",
        "Summarize Projects",
        "Projects",
        68,
        "Summarize data for all projects in the EPS.",
    ),
    _p(
        "project.edit_project_details_except_costs",
        "Edit Project Details Except Costs/Financials",
        "Projects",
        68,
        "Edit the General, Dates, Defaults, Resources and Settings tabs of Project Details.",
        also_requires=("project.assign_project_baselines",),
    ),
    _p(
        "project.add_edit_delete_issues",
        "Add/Edit/Delete Issues and Issue Thresholds",
        "Issues & Risks",
        68,
        "Create, modify and remove the thresholds and issues assigned to projects, and assign "
        "issue codes to project issues.",
    ),
    _p(
        "project.add_edit_delete_project_baselines",
        "Add/Edit/Delete Project Baselines",
        "Baselines",
        68,
        "Create, modify and remove baselines for projects.",
    ),
    _p(
        "project.add_edit_delete_project_calendars",
        "Add/Edit/Delete Project Calendars",
        "Calendars",
        68,
        "Create, modify and remove the calendars assigned to projects.",
    ),
    _p(
        "project.add_edit_delete_risks",
        "Add/Edit/Delete Risks",
        "Issues & Risks",
        68,
        "Assign risks to activities and create, modify and remove risks.",
    ),
    _p(
        "project.add_edit_delete_template_documents",
        "Add/Edit/Delete Template Documents",
        "Documents",
        69,
        "Create, modify and remove project template documents.",
        requires=("project.add_edit_delete_documents",),
    ),
    _p(
        "project.add_edit_delete_documents",
        "Add/Edit/Delete Work Products and Documents",
        "Documents",
        69,
        "Create, modify and remove the project documents that carry no security policy.",
    ),
    _p(
        "project.assign_project_baselines",
        "Assign Project Baselines",
        "Baselines",
        69,
        "Assign project baselines to projects.",
        also_requires=("project.edit_project_details_except_costs",),
    ),
    _p(
        "project.approve_timesheets_as_project_manager",
        "Approve Timesheets as Project Manager",
        "Timesheets",
        69,
        "Approve or reject submitted timesheets as a Project Manager.",
    ),
    _p(
        "project.administer_project_external_applications",
        "Administer Project External Applications",
        "Administration",
        69,
        "Modify the entries of the External Applications feature.",
    ),
    _p(
        "project.schedule_projects",
        "Schedule Projects",
        "Schedule",
        69,
        "Schedule a project.",
    ),
    _p(
        "project.level_resources",
        "Level Resources",
        "Resources",
        69,
        "Level resources.",
    ),
    _p(
        "project.apply_actuals",
        "Apply Actuals",
        "Progress",
        69,
        "Apply actuals to the activities of a project.",
    ),
    _p(
        "project.store_period_performance",
        "Store Period Performance",
        "Progress",
        69,
        "Track an actual-this-period value for units and costs.",
        requires=("project.add_edit_activities_except_relationships",),
    ),
    _p(
        "project.edit_period_performance",
        "Edit Period Performance",
        "Progress",
        69,
        "Modify period performance values for labor and nonlabor units and for labor, "
        "nonlabor, material and expense costs.",
        also_requires=(
            "project.add_edit_activities_except_relationships",
            "project.view_project_costs",
        ),
    ),
    _p(
        "project.maintain_project_baselines",
        "Maintain Project Baselines",
        "Baselines",
        69,
        "Create, modify and remove baselines for projects.",
    ),
    _p(
        "project.run_baseline_update",
        "Run Baseline Update",
        "Baselines",
        70,
        "Update a project's baselines with new project information through the Update Baseline "
        "utility.",
    ),
    _p(
        "project.view_project_costs",
        "View Project Costs/Financials",
        "Cost & Financials",
        70,
        "Display every monetary value for projects. Without it those areas show dashes and "
        "cannot be edited.",
        also_requires=("project.add_edit_activities_except_relationships",),
    ),
    _p(
        "project.edit_project_activity_codes",
        "Edit Project Activity Codes",
        "Codes",
        70,
        "Modify project activity codes, their values and the associated Visualizer colors.",
    ),
    _p(
        "project.add_project_activity_codes",
        "Add Project Activity Codes",
        "Codes",
        70,
        "Create project activity codes and code values.",
        implies=("project.edit_project_activity_codes",),
    ),
    _p(
        "project.delete_project_activity_codes",
        "Delete Project Activity Codes",
        "Codes",
        70,
        "Remove project activity codes and code values.",
        implies=(
            "project.add_project_activity_codes",
            "project.edit_project_activity_codes",
        ),
    ),
    _p(
        "project.edit_eps_activity_codes",
        "Edit EPS Activity Codes",
        "Codes",
        70,
        "Rename EPS-level activity codes and manage their values and Visualizer colors.",
    ),
    _p(
        "project.add_eps_activity_codes",
        "Add EPS Activity Codes",
        "Codes",
        70,
        "Create EPS-level activity codes and code values.",
        implies=("project.edit_eps_activity_codes",),
    ),
    _p(
        "project.delete_eps_activity_codes",
        "Delete EPS Activity Codes",
        "Codes",
        70,
        "Remove EPS-level activity codes and code values.",
        implies=("project.add_eps_activity_codes", "project.edit_eps_activity_codes"),
    ),
    _p(
        "project.monitor_project_thresholds",
        "Monitor Project Thresholds",
        "Issues & Risks",
        70,
        "Run the threshold monitor for a project.",
    ),
    _p(
        "project.publish_project_website",
        "Publish Project Web site",
        "Publishing",
        71,
        "Publish a project's Web site.",
    ),
    _p(
        "project.edit_project_reports",
        "Edit Project Reports",
        "Reports",
        71,
        "Edit a project's reports and report batches, and export reports.",
    ),
    _p(
        "project.run_global_change",
        "Run Global Change",
        "Global Change",
        71,
        "Run Global Change to update activity detail information.",
    ),
    _p(
        "project.check_in_out_projects",
        "Check In/Check Out Projects and Open Projects Exclusively",
        "Projects",
        71,
        "Check projects out to work remotely and back in, and open projects exclusively.",
    ),
    _p(
        "project.add_edit_delete_wbs_except_costs",
        "Add/Edit/Delete WBS Except Costs/Financials",
        "WBS",
        71,
        "Create, modify and remove WBS nodes and WBS data such as notebook entries, earned "
        "value settings, milestones and dates. Does not reach WBS cost or financial data.",
    ),
    _p(
        "project.edit_wbs_costs",
        "Edit WBS Costs/Financials",
        "Cost & Financials",
        71,
        "Modify project and WBS budget logs, funding sources and spending plans.",
        implies=("project.view_project_costs",),
        also_requires=("project.add_edit_delete_wbs_except_costs",),
    ),
    _p(
        "project.add_edit_delete_eps_except_costs",
        "Add/Edit/Delete EPS Except Costs/Financials",
        "EPS",
        71,
        "Create, modify and remove EPS nodes and the EPS notebook, excluding financial data.",
    ),
    _p(
        "project.edit_eps_costs",
        "Edit EPS Costs/Financials",
        "Cost & Financials",
        71,
        "Modify EPS budget logs, funding sources and spending plans.",
    ),
    _p(
        "project.add_edit_delete_expenses",
        "Add/Edit/Delete Expenses",
        "Cost & Financials",
        71,
        "Create, modify and remove the expenses assigned to projects.",
    ),
    _p(
        "project.add_edit_delete_activity_relationships",
        "Add/Edit/Delete Activity Relationships",
        "Schedule",
        71,
        "Create, modify and remove the activity relationships assigned to projects.",
    ),
    _p(
        "project.add_edit_activities_except_relationships",
        "Add/Edit Activities Except Relationships",
        "Activities",
        72,
        "Create and modify all activity information except relationships.",
        also_requires=("project.edit_activity_id", "project.view_project_costs"),
    ),
    _p(
        "project.delete_activities",
        "Delete Activities",
        "Activities",
        72,
        "Remove activities from projects.",
    ),
    _p(
        "project.edit_activity_id",
        "Edit Activity ID",
        "Activities",
        72,
        "Modify activity IDs.",
        also_requires=("project.add_edit_activities_except_relationships",),
    ),
    _p(
        "project.edit_future_periods",
        "Edit Future Periods",
        "Progress",
        72,
        "Enter, modify and delete future period assignment values in the Planned Units and "
        "Remaining (Early) Units fields of the Resource Usage Spreadsheet.",
        also_requires=("project.add_edit_activities_except_relationships",),
    ),
    _p(
        "project.add_edit_delete_project_level_layouts",
        "Add/Edit/Delete Project Level Layouts",
        "Layouts & Filters",
        72,
        "Create, edit and delete project-level layouts in the Activities, Assignments or WBS "
        "views.",
    ),
    _p(
        "project.add_edit_delete_project_visualizer_layouts",
        "Add/Edit/Delete Project Visualizer Layouts",
        "Visualizer",
        72,
        "Create, modify and remove project layouts in Visualizer.",
    ),
)


_PRIVILEGES_BY_SCOPE: Mapping[str, tuple[PrivilegeDefinition, ...]] = {
    GLOBAL_SCOPE: GLOBAL_PRIVILEGES,
    PROJECT_SCOPE: PROJECT_PRIVILEGES,
}

PRIVILEGE_BY_KEY: Mapping[str, PrivilegeDefinition] = {
    definition.key: definition
    for scope in PRIVILEGE_SCOPES
    for definition in _PRIVILEGES_BY_SCOPE[scope]
}


def catalogue(scope: str) -> tuple[PrivilegeDefinition, ...]:
    """Return the catalogued privileges of one scope in dialog order."""
    if scope not in _PRIVILEGES_BY_SCOPE:
        raise KeyError(f"UNKNOWN_PRIVILEGE_SCOPE:{scope}")
    return _PRIVILEGES_BY_SCOPE[scope]


def scope_of(key: str) -> str:
    definition = PRIVILEGE_BY_KEY.get(key)
    if definition is None:
        raise KeyError(f"UNKNOWN_PRIVILEGE:{key}")
    return definition.scope


def groups(scope: str) -> tuple[str, ...]:
    """Functional groups of a scope, in first-appearance order."""
    seen: list[str] = []
    for definition in catalogue(scope):
        if definition.group not in seen:
            seen.append(definition.group)
    return tuple(seen)


def expand(scope: str, granted: Iterable[str]) -> frozenset[str]:
    """Close a grant set over ``implies``, exactly as the dialog auto-selects.

    The closure is transitive: granting ``delete_project_activity_codes`` pulls in
    ``add_project_activity_codes``, which in turn pulls in
    ``edit_project_activity_codes`` (G57530-01 p. 70).
    """
    known = catalogue(scope)
    valid = {definition.key for definition in known}
    result: set[str] = {key for key in granted if key in valid}
    by_key = {definition.key: definition for definition in known}
    pending = list(result)
    while pending:
        key = pending.pop()
        for implied in by_key[key].implies:
            if implied in valid and implied not in result:
                result.add(implied)
                pending.append(implied)
    return frozenset(result)


def rejected_privileges(scope: str, granted: Iterable[str]) -> tuple[str, ...]:
    """Keys outside the catalogue, in first-appearance order."""
    valid = {definition.key for definition in catalogue(scope)}
    seen: list[str] = []
    for key in granted:
        if key not in valid and key not in seen:
            seen.append(key)
    return tuple(seen)


def missing_prerequisites(
    scope: str, candidate: Iterable[str]
) -> dict[str, tuple[str, ...]]:
    """Map each privilege whose ``requires`` clause is unmet to the missing keys.

    Evaluated on the *expanded* candidate, because the guide lets the auto-selected
    privileges satisfy a precondition.
    """
    granted = expand(scope, candidate)
    by_key = {definition.key: definition for definition in catalogue(scope)}
    missing: dict[str, tuple[str, ...]] = {}
    for key in granted:
        unmet = tuple(req for req in by_key[key].requires if req not in granted)
        if unmet:
            missing[key] = unmet
    return missing


def unknown_keys(values: Iterable[str]) -> tuple[str, ...]:
    seen: list[str] = []
    for key in values:
        if key not in PRIVILEGE_BY_KEY and key not in seen:
            seen.append(key)
    return tuple(seen)


# --------------------------------------------------------------------------
# Module access — G57530-01 p. 60.
#
# The guide's modules are the client products a user may sign into: "The modules
# available for P6 Professional are: P6 Professional, P6 Visualizer. You can
# assign a user access to either or both" (G57530-01 p. 58), and p. 60 states what
# the second row does: "The Visualizer module access option controls whether users
# can attempt to log into the Visualizer application." CUBI's native equivalents
# of the sign-in targets are the product environments reachable from the Personal
# Workbench, so the Engineering Administration surface manages those two.
# No third visualizer row ships, and this is a documented refusal rather than a
# gap (D-50 in docs/branding/design-system/11-decision-log.md): CUBI has no
# Visualizer application to sign into - the name appears in this repository only
# in the generated reference catalogue
# (apps/web/src/scheduling-reference-catalog.generated.ts) and as the unmapped
# VIZ-001 entry in src/construction_pm/p6_code_reference.py, whose own gap note
# reads "A separate visualizer-equivalent layout/output and logic-diagram
# regression suite are not mapped in this catalog" - so a checkbox would gate a
# route that does not exist. The Global Administration environment is likewise
# absent: it is entered by the platform owner's role, never by a grant this
# surface can add or withdraw.
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class ModuleDefinition:
    key: str
    label_en: str
    label_fa: str
    route: str
    help_page: int
    note_en: str


MODULES: tuple[ModuleDefinition, ...] = (
    ModuleDefinition(
        "engineering",
        "Engineering",
        "مهندسی",
        "/app",
        60,
        "Controls whether the user can attempt to sign into the Engineering environment.",
    ),
    ModuleDefinition(
        "enterprise",
        "Enterprise",
        "سازمانی",
        "/enterprise",
        60,
        "Controls whether the user can attempt to sign into the Enterprise environment.",
    ),
)

MODULE_KEYS: tuple[str, ...] = tuple(module.key for module in MODULES)


def unknown_modules(values: Iterable[str]) -> tuple[str, ...]:
    seen: list[str] = []
    for key in values:
        if key not in MODULE_KEYS and key not in seen:
            seen.append(key)
    return tuple(seen)


# --------------------------------------------------------------------------
# Username and password rules — G57530-01 pp. 58-59, restated p. 75.
# --------------------------------------------------------------------------
LOGIN_NAME_MIN_LENGTH = 1
LOGIN_NAME_MAX_LENGTH = 255
# Cleared policy: "passwords must be between 1 and 20 characters long".
POLICY_OFF_PASSWORD_MIN_LENGTH = 1
POLICY_OFF_PASSWORD_MAX_LENGTH = 20
# Selected policy: "at least 8 characters long and must contain at least one
# alpha and one numeric character". Oracle recommends 8-20 with mixed case.
POLICY_ON_PASSWORD_MIN_LENGTH = 8
POLICY_ON_PASSWORD_MAX_LENGTH = 20
# Global Access tab, p. 59: resource nodes are selectable up to five.
MAX_RESOURCE_NODE_ASSIGNMENTS = 5


def login_name_error(login_name: object) -> str | None:
    """Return a stable code when a login name breaks the documented rules."""
    if not isinstance(login_name, str) or not login_name.strip():
        return "LOGIN_NAME_REQUIRED"
    value = login_name.strip()
    if len(value) < LOGIN_NAME_MIN_LENGTH or len(value) > LOGIN_NAME_MAX_LENGTH:
        return "LOGIN_NAME_LENGTH_INVALID"
    return None


def password_policy_error(password: object, *, policy_enabled: bool) -> str | None:
    """Return a stable code for the Admin Preferences password policy (p. 58, p. 75).

    Passwords are case-sensitive and, once set, stay valid after the policy is
    changed; this function only judges a password being entered now.
    """
    if not isinstance(password, str) or not password:
        return "PASSWORD_REQUIRED"
    if policy_enabled:
        if len(password) < POLICY_ON_PASSWORD_MIN_LENGTH:
            return "PASSWORD_POLICY_TOO_SHORT"
        if len(password) > POLICY_ON_PASSWORD_MAX_LENGTH:
            return "PASSWORD_POLICY_TOO_LONG"
        if not any(char.isalpha() for char in password):
            return "PASSWORD_POLICY_NEEDS_ALPHA"
        if not any(char.isdigit() for char in password):
            return "PASSWORD_POLICY_NEEDS_DIGIT"
        return None
    if len(password) < POLICY_OFF_PASSWORD_MIN_LENGTH:
        return "PASSWORD_REQUIRED"
    if len(password) > POLICY_OFF_PASSWORD_MAX_LENGTH:
        return "PASSWORD_TOO_LONG"
    return None


def catalogue_payload() -> dict[str, object]:
    """The whole catalogue, ready to hand to the Administration window."""
    return {
        "global": [definition.as_dict() for definition in GLOBAL_PRIVILEGES],
        "project": [definition.as_dict() for definition in PROJECT_PRIVILEGES],
        "groups": {scope: list(groups(scope)) for scope in PRIVILEGE_SCOPES},
        "modules": [
            {
                "key": module.key,
                "label_en": module.label_en,
                "label_fa": module.label_fa,
                "route": module.route,
                "note_en": module.note_en,
            }
            for module in MODULES
        ],
        "password_policy": {
            "login_name_max_length": LOGIN_NAME_MAX_LENGTH,
            "policy_on_min_length": POLICY_ON_PASSWORD_MIN_LENGTH,
            "policy_on_max_length": POLICY_ON_PASSWORD_MAX_LENGTH,
            "policy_off_max_length": POLICY_OFF_PASSWORD_MAX_LENGTH,
        },
    }


__all__ = [
    "GLOBAL_PRIVILEGES",
    "GLOBAL_SCOPE",
    "LOGIN_NAME_MAX_LENGTH",
    "LOGIN_NAME_MIN_LENGTH",
    "MAX_RESOURCE_NODE_ASSIGNMENTS",
    "MODULES",
    "MODULE_KEYS",
    "POLICY_OFF_PASSWORD_MAX_LENGTH",
    "POLICY_OFF_PASSWORD_MIN_LENGTH",
    "POLICY_ON_PASSWORD_MAX_LENGTH",
    "POLICY_ON_PASSWORD_MIN_LENGTH",
    "PRIVILEGE_BY_KEY",
    "PRIVILEGE_SCOPES",
    "PROJECT_PRIVILEGES",
    "PROJECT_SCOPE",
    "ModuleDefinition",
    "PrivilegeDefinition",
    "catalogue",
    "catalogue_payload",
    "expand",
    "groups",
    "login_name_error",
    "missing_prerequisites",
    "password_policy_error",
    "rejected_privileges",
    "scope_of",
    "unknown_keys",
    "unknown_modules",
]

# CUBI assistant tool registry

Part I operational surface for the CUBI Form Builder and Report Intelligence mission: the 20
capability IDs Qoder may discover and invoke, with the contract, evidence and status of each.
Tables A-C are those 20. Table A′ adds the four Form Builder capabilities the mission's own
capability list requires but the 20 IDs did not cover (trialling a formula, reading a released
version, listing assignable members). Table D records the schedule, calendar, global-change and
report tools the same registry composes for the native assistant, which are outside the Part I list
but share its contract, permission model and audit trail. The seven Report Intelligence contracts
added by this mission (`report.*` in Table D) are also outside the Part I list: the Part I REPORT-01..10
IDs are the Form Builder submission surface, while `report.*` drives the report register, and both are
composed into the connector now.
Status vocabulary is defined in [CAPABILITY-STATUS.md](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/CAPABILITY-STATUS.md).

## Provenance

| Field | Value |
|---|---|
| Branch | `feat/qoder-oauth-pkce-identity` |
| Evidence commit | This branch tip — re-derive with the commands at the end; the rows are only as current as that run. |
| Mission baseline | `24710e9add5eeccb225b171ef79a4fefd26f0bce` |
| Recorded | 2026-12-10 |
| Derivation | Contracts read from the built registry (`build_ai_action_tools` → `register_tools_as_capabilities` → `CapabilityRegistry.snapshot()`), not from this file. Re-run the commands at the end before quoting any row. |

Every row below is a **registered** contract, not a design intention. Two further tool specs
(`form_submission_write`, `form_workflow`) exist in the same module and are registered as well;
they are outside the Part I mission list and are excluded from Tables A-C deliberately, not
accidentally. Table A′ lists the four Form Builder capabilities that the mission's own capability
list asks for and the 20 IDs did not cover.

Five further contracts — `qoder.agent.session.start`, `qoder.agent.turn.send`,
`qoder.agent.reply.read`, `qoder.agent.connection.reconnect`, `qoder.agent.connection.disconnect`
— are registered **only** when `CUBI_QODER_API_KEY` is present, and only for `supported_hosts =
("internal",)`, so Qoder never discovers them. They belong to Direction B and are documented with
their status in
[QODER-CONNECTION.md §2.2](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md#L132),
not here.

## Table A — identity, routing, exposure

| Tool ID | Capability ID | Source Path | API/Service (`FormBuilderAPI`) | Permission | Gateway Registration | MCP Exposure |
|---|---|---|---|---|---|---|
| FORM-01 | `form_create` | [ai_action_form_tools.py:529](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L529) | `assistant_draft`, `create_template` | `form.create` | `v1.0`, scope `tenant/project`, hosts `qoder,internal`, binding `ai_action_runtime.propose:form_create` | `tools/list`¹ + `tools/call`² |
| FORM-02 | `form_read` | [...:559](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L559) | `get_template` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_read` | `tools/list`¹ + `tools/call`² |
| FORM-03 | `form_update` | [...:584](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L584) | `save_template` | `form.design` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_update` | `tools/list`¹ + `tools/call`² |
| FORM-04 | `form_validate` | [...:647](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L647) | `validate`, `get_template` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_validate` | `tools/list`¹ + `tools/call`² |
| FORM-05 | `form_preview` | [...:695](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L695) | `inspect_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_preview` | `tools/list`¹ + `tools/call`² |
| FORM-06 | `form_clone` | [...:728](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L728) | `copy_template` | `form.create` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_clone` | `tools/list`¹ + `tools/call`² |
| FORM-07 | `form_compare_versions` | [...:770](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L770) | `diff_versions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_compare_versions` | `tools/list`¹ + `tools/call`² |
| FORM-08 | `form_publish` | [...:952](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L952) | `publish_template` | `form.publish` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.propose:form_publish` | `tools/list`¹ + `tools/call`² |
| FORM-09 | `form_list` | [...:980](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L980) | `list_templates` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list` | `tools/list`¹ + `tools/call`² |
| FORM-10 | `form_library_search` | [...:1067](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1067) | `list_templates` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_library_search` | `tools/list`¹ + `tools/call`² |
| REPORT-01 | `form_submission_list` | [...:1153](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1153) | `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_list` | `tools/list`¹ + `tools/call`² |
| REPORT-02 | `form_submission_read` | [...:1183](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1183) | `get_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_read` | `tools/list`¹ + `tools/call`² |
| REPORT-03 | `form_submission_search` | [...:1243](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1243) | `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_search` | `tools/list`¹ + `tools/call`² |
| REPORT-04 | `form_submission_validate` | [...:1312](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1312) | `get_submission`, `evaluate_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_submission_validate` | `tools/list`¹ + `tools/call`² |
| REPORT-05 | `form_report_summarize` | [...:1371](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1371) | `overview`, `stats`, `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_summarize` | `tools/list`¹ + `tools/call`² |
| REPORT-06 | `form_report_analyze` | [...:1394](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1394) | `aggregate` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_analyze` | `tools/list`¹ + `tools/call`² |
| REPORT-07 | `form_report_compare` | [...:1505](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1505) | `aggregate` (twice, via `_aggregate_pair` at [...:1428](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1428)) | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_compare` | `tools/list`¹ + `tools/call`² |
| REPORT-08 | `form_approval_status` | [...:1592](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1592) | `get_submission`, `overview`, `list_submissions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_approval_status` | `tools/list`¹ + `tools/call`² |
| REPORT-09 | `form_report_export` | [...:1652](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1652) | `export_submission`, `print_submission` | `form.export` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_export` | `tools/list`¹ + `tools/call`² |
| REPORT-10 | `form_report_provenance` | [...:1727](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L1727) | `get_submission` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_report_provenance` | `tools/list`¹ + `tools/call`² |

`MCP Exposure` means the capability is reachable through the connector that Qoder launches
(`mcp_server_cli.main()` for stdio, `build_mcp_http_routes` for hosted Streamable HTTP). It is not
a guarantee that a given caller sees it: discovery and invocation are both filtered per call by the
Engineering authorizer against the caller's project grant.

## Table A′ — Form Builder capabilities the Part I IDs did not cover

The mission's §4 list asks for calculations/formulas, versioned forms and approval-workflow steps.
FORM-01..FORM-10 answer form design and release, and `form_workflow` moves a report through the
workflow, but nothing exposed the formula engine, the immutable version history, or the directory a
workflow step assigns to. These four close that gap by wrapping the `FormBuilderAPI` methods the web
designer already uses — no second evaluator, no second repository.

| Tool ID | Capability ID | Source Path | API/Service (`FormBuilderAPI`) | Permission | Gateway Registration | MCP Exposure |
|---|---|---|---|---|---|---|
| FORM-X1 | `form_test_formula` | [ai_action_form_tools.py:804](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L804) | `test_formula` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_test_formula` | `tools/list`¹ + `tools/call`² |
| FORM-X2 | `form_list_versions` | [...:847](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L847) | `list_versions` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list_versions` | `tools/list`¹ + `tools/call`² |
| FORM-X3 | `form_get_version` | [...:873](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L873) | `get_version` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_get_version` | `tools/list`¹ + `tools/call`² |
| FORM-X4 | `form_list_assignees` | [...:906](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_form_tools.py#L906) | `list_assignees` | `form.read` | `v1.0`, `tenant/project`, `qoder,internal`, `ai_action_runtime.read:form_list_assignees` | `tools/list`¹ + `tools/call`² |

Each one is read-only at the Gateway because the method it calls checks `Permission.FORM_READ`
itself and writes nothing: a formula trial leaves the draft revision unchanged, and a version read
returns the immutable snapshot rather than the live draft.

## Table B — behaviour contract

| Tool ID | Side Effect | Approval | Revision Required | Input Schema (properties / required) | Output Schema |
|---|---|---|---|---|---|
| FORM-01 | `write` | `human` | yes | `library`, `locale`, `prompt`, `template_id` / **`prompt`** | undeclared (see "Named gaps") |
| FORM-02 | `none` | none | no | `library`, `template_id` / **`template_id`** | undeclared |
| FORM-03 | `write` | `human` | yes | `expected_revision`, `library`, `template`, `template_id` / **`expected_revision`, `template`, `template_id`** | undeclared |
| FORM-04 | `none` | none | no | `for_publish`, `library`, `template`, `template_id` / — | undeclared |
| FORM-05 | `none` | none | no | `period_start`, `period_end`, `report_date`, `tables`, `template_id`, `template_version`, `values` / **`template_id`** | undeclared |
| FORM-06 | `write` | `human` | yes | `new_template_id`, `publish`, `source_library`, `target_library`, `template_id`, `version` / **`target_library`, `template_id`** | undeclared |
| FORM-07 | `none` | none | no | `from_version`, `library`, `template_id`, `to_version` / **`from_version`, `template_id`, `to_version`** | undeclared |
| FORM-08 | `write` | `human` | yes | `change_reason`, `expected_revision`, `library`, `template_id` / **`expected_revision`, `template_id`** | undeclared |
| FORM-09 | `none` | none | no | `category`, `library`, `status` / — | undeclared |
| FORM-10 | `none` | none | no | `category`, `library`, `query`, `status` / **`query`** | undeclared |
| REPORT-01 | `none` | none | no | `limit`, `status`, `template_id` / — | undeclared |
| REPORT-02 | `none` | none | no | `submission_id` / **`submission_id`** | undeclared |
| REPORT-03 | `none` | none | no | `from_date`, `query`, `status`, `template_id`, `to_date` / — | undeclared |
| REPORT-04 | `none` | none | no | `for_submit`, `submission_id` / **`submission_id`** | undeclared |
| REPORT-05 | `none` | none | no | `limit`, `status` / — | undeclared |
| REPORT-06 | `none` | none | no | `approved_only`, `period_start`, `period_end`, `template_id` / **`period_start`, `period_end`, `template_id`** | undeclared |
| REPORT-07 | `none` | none | no | `approved_only`, `period_start_a`, `period_end_a`, `period_start_b`, `period_end_b`, `template_id` / **the four periods + `template_id`** | undeclared |
| REPORT-08 | `none` | none | no | `limit`, `submission_id` / — | undeclared |
| REPORT-09 | `none` | none | no | `format`, `locale`, `submission_id` / **`submission_id`** | undeclared |
| REPORT-10 | `none` | none | no | `submission_id` / **`submission_id`** | undeclared |
| FORM-X1 | `none` | none | no | `expression`, `formula_id`, `library`, `result_type`, `sample_values`, `template_id` / **`expression`, `formula_id`, `template_id`** | undeclared |
| FORM-X2 | `none` | none | no | `library`, `template_id` / **`template_id`** | undeclared |
| FORM-X3 | `none` | none | no | `library`, `template_id`, `version` / **`template_id`, `version`** | undeclared |
| FORM-X4 | `none` | none | no | — / — (the project comes from the session) | undeclared |

All 20 contracts are `idempotent = true` and carry `version 1.0`; the four Table A′ contracts are
built by the same `_tool_to_contract` path and carry the same flags.

## Table C — evidence and status

`Unit` = [tests/test_ai_action_form_tools.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/test_ai_action_form_tools.py) (31 cases).
`Stdio` = [tests/test_mcp_server_composition.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_server_composition.py) (10 cases).
`HTTP` = [tests/test_mcp_http_production_composition.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_http_production_composition.py) (8 cases).
`Journal` = [tests/test_gateway_audit_sqlite.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/test_gateway_audit_sqlite.py) (56 cases).

| Tool ID | Test IDs | Runtime Evidence | Status |
|---|---|---|---|
| FORM-01 | `test_workstream_a_exposes_every_mission_tool_id`, `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_create_drafts_from_natural_language_and_persists`, `test_reader_role_is_denied_every_write` | `Stdio:test_a_pinned_revision_and_a_membership_run_the_write` → real draft row, journal `succeeded`, audit `invocation_started`+`invocation_succeeded`; `HTTP:test_a_write_tool_creates_a_draft_it_cannot_publish` → draft visible to a following `form_list`; `Stdio:test_a_denied_membership_leaves_the_write_unrun` → zero journal rows | WIRED_WRITE |
| FORM-02 | `test_form_read_returns_definition` | Registered in `Stdio:test_the_entry_point_registers_the_part_i_tools`; read-back through `get_template` in Unit | WIRED_READ |
| FORM-03 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_update_writes_under_revision_lock` | Revision lock proven in Unit; write transport path proven by the FORM-01 evidence (same executor and journal) | WIRED_WRITE |
| FORM-04 | `test_form_validate_checks_stored_and_inline_structures` | Unit + registration | WIRED_READ |
| FORM-05 | `test_form_preview_computes_without_persisting` | Unit + registration; the "no persist" side of that test is the side-effect proof | WIRED_READ |
| FORM-06 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_clone_produces_independent_template` | Unit + registration; write path shares the FORM-01 journal evidence | WIRED_WRITE |
| FORM-07 | `test_form_compare_versions_diffs_two_releases` | Unit + registration | WIRED_READ |
| FORM-08 | `test_write_tools_require_approval_and_read_tools_do_not`, `test_form_publish_releases_a_valid_draft`, `test_reader_role_is_denied_every_write` | Unit proves publish against the canonical API with `form.publish`; no connector-level publish has been executed, because the connector stops at draft | WIRED_WRITE |
| FORM-09 | `test_payload_cannot_smuggle_scope_claims`, `test_tools_never_read_project_scope_from_the_payload`, `test_form_list_and_library_search` | `HTTP:test_a_read_tool_answers_from_the_real_library` → `kind=form_template_list`, `contract_version=cubi-form-builder-api.v1`, audit pair, grant re-read per call; `HTTP:test_a_write_tool_creates_a_draft_it_cannot_publish` → read-back of the created draft | WIRED_READ |
| FORM-10 | `test_form_list_and_library_search` | Unit + registration | WIRED_READ |
| REPORT-01 | `test_report_01_and_02_read_real_submissions`, `test_reader_role_can_read_but_not_export` | Unit + registration | WIRED_READ |
| REPORT-02 | `test_report_01_and_02_read_real_submissions` | Unit + registration | WIRED_READ |
| REPORT-03 | `test_report_03_search_narrows_by_text_and_period` | Unit + registration | WIRED_READ |
| REPORT-04 | `test_report_04_revalidates_stored_values` | Unit + registration | WIRED_READ |
| REPORT-05 | `test_report_05_summarizes_reporting_state` | Unit + registration | WIRED_READ |
| REPORT-06 | `test_report_06_analyzes_with_provenance` | Unit + registration; provenance payload asserted inside the test | WIRED_READ |
| REPORT-07 | `test_report_07_compares_two_periods_without_zeroing_gaps` | Unit + registration; missing periods stay `None` (proven, not defaulted) | WIRED_READ |
| REPORT-08 | `test_report_08_lists_reports_awaiting_review` | Unit + registration | WIRED_READ |
| REPORT-09 | `test_report_09_exports_xlsx_and_print_document`, `test_reader_role_can_read_but_not_export` | Unit proves the `form.export` denial for a reader role; no connector-level export executed | WIRED_READ |
| REPORT-10 | `test_report_10_reports_data_origin_and_approval_state` | Unit + registration | WIRED_READ |
| FORM-X1 | `test_the_version_and_formula_capabilities_reach_the_registry`, `test_form_test_formula_evaluates_the_draft_with_sample_values`, `test_a_formula_naming_a_field_the_form_lacks_refuses_with_an_error` | Unit proves the shared Formula Core result (96.0 from `[workforce] * [hours_worked]`), the unchanged draft revision after a trial, and `FIELD_NOT_FOUND` instead of a number | WIRED_READ |
| FORM-X2 | `test_form_version_tools_read_releases_not_the_live_draft` | Unit + registration; both releases listed newest-first with their recorded `change_reason` | WIRED_READ |
| FORM-X3 | `test_form_version_tools_read_releases_not_the_live_draft` | Unit proves version 1 returns the pre-`extra_note` payload and version 9 raises `FORM_TEMPLATE_VERSION_NOT_FOUND` | WIRED_READ |
| FORM-X4 | `test_form_list_assignees_uses_the_session_project_as_its_only_scope` | Unit + registration; the directory provider records the `AuthorizationContext` it receives, proving the project came from the session and that a `project_id` in the payload is refused | WIRED_READ |

¹ Discovery of all 20 over the hosted transport is asserted in one case:
`HTTP:test_twenty_part_i_tools_are_discoverable_over_http`, which also pins that the unqualified
account sees an empty list until a project is selected, and that every advertised tool has an
object `inputSchema` and a description. Before `cubi/project_select`, discovery is empty.

² Per-tool invoke evidence, including persistence and audit, is in Table C. Only FORM-01, FORM-08,
FORM-03 and FORM-06 are write contracts; only FORM-01 and FORM-09 have been invoked end-to-end
through a connector in this commit.

## Table D — the schedule, calendar and report surface (outside the Part I list)

These contracts are what the **native assistant** discovers: derived from the composition that
`open_preview_runtime` actually hands `AIActionRuntime` with `CUBI_AI_ACTIONS_ENABLED=1`, not from
a factory list. Nine of them were unreachable before this commit — the legacy factories took a
`BackendScope` and an `AuthorizationContext` as keywords, so the runtime could not call them and
the Gateway could not classify them. They are now bridged once in
[ai_action_tool_registry.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_tool_registry.py)
and audited by
[test_ai_action_tool_contracts.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/architecture/test_ai_action_tool_contracts.py).

The seven `report.*` rows are the §5 Report Intelligence surface: thin contracts over the one
`ReportAPI` instance each deployment already serves, composed into the preview assistant (24 → 31 tools),
the stdio connector (27 → 34 → 47 registered, see Table E) and the production runtime, each in exactly one place.

`Verb` is the action word the tool itself carries; `Side effect` is what the Gateway records for it.
They differ on purpose — `create`/`update`/`delete` are mutations, and treating the verb as the class
is what made a write look side-effect-free.

| Tool ID | Permission | Verb → side effect | Approval | Source module | Status |
|---|---|---|---|---|---|
| `activity.create` | `project.write` | `create` → `write` | human | [ai_action_activity_tools.py:208](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L208) | WIRED_WRITE |
| `activity.update` | `project.write` | `update` → `write` | human | [...:610](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L610) | WIRED_WRITE |
| `activity.delete` | `project.write` | `delete` → `destructive` | human | [...:853](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_activity_tools.py#L853) | WIRED_WRITE |
| `activity.calendar.assign` | `project.schedule` | `update` → `write` | human | [ai_action_calendar_tools.py:145](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_tools.py#L145) | WIRED_WRITE |
| `baseline.capture` | `project.write` | `create` → `write` | human | [ai_action_baseline_tools.py:188](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_baseline_tools.py#L188) | WIRED_WRITE |
| `baseline.variance` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:421](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L421) | WIRED_READ |
| `calendar.read` | `project.read` | `read` → `none` | none | [ai_action_calendar_working_days_tools.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_working_days_tools.py) | WIRED_READ |
| `calendar.working_days.update` | `project.write` | `write` → `write` | human | [...](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_calendar_working_days_tools.py) | WIRED_WRITE |
| `change.history.read` | `project.read` | `read` → `none` | none | [ai_action_global_change_tools.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py) | WIRED_READ |
| `evm.summary` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:132](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L132) | WIRED_READ |
| `global_change.preview` | `project.read` | `read` → `none` | none | [ai_action_global_change_tools.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py) | WIRED_READ |
| `global_change.execute` | `project.write` | `write` → `write` | human | [...](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_global_change_tools.py) | WIRED_WRITE |
| `management.report` | `project.read` | `read` → `none` | none | [ai_action_management_report_tools.py:186](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_management_report_tools.py#L186) | WIRED_READ |
| `project.data_date.read` | `project.read` | `read` → `none` | none | [ai_action_data_date_tools.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_data_date_tools.py) | WIRED_READ |
| `project.data_date.update` | `project.schedule` | `write` → `write` | human | [...](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_data_date_tools.py) | WIRED_WRITE |
| `project.plan.create` | `project.write` | `create` → `write` | human | [ai_action_project_plan_tools.py:532](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_project_plan_tools.py#L532) | WIRED_WRITE |
| `report.catalogue` | `project.read` | `read` → `none` | none | [:221](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L221) | WIRED_READ |
| `report.list_definitions` | `project.read` | `read` → `none` | none | [:240](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L240) | WIRED_READ |
| `report.read_definition` | `project.read` | `read` → `none` | none | [:271](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L271) | WIRED_READ |
| `report.run` | `project.read` | `execute` → `write` | human | [:314](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L314) | WIRED_WRITE |
| `report.list_runs` | `project.read` | `read` → `none` | none | [:338](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L338) | WIRED_READ |
| `report.read_run` | `project.read` | `read` → `none` | none | [:362](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L362) | WIRED_READ |
| `report.export_run` | `project.read` | `read` → `none` | none | [:408](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_report_intelligence_tools.py#L408) | WIRED_READ |
| `relationship.create` | `project.write` | `create` → `write` | human | [ai_action_relationship_tools.py:250](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L250) | WIRED_WRITE |
| `relationship.update` | `project.write` | `update` → `write` | human | [...:510](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L510) | WIRED_WRITE |
| `relationship.delete` | `project.write` | `delete` → `destructive` | human | [...:657](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_relationship_tools.py#L657) | WIRED_WRITE |
| `resource.assignment.create` | `project.write` | `create` → `write` | human | [ai_action_resource_tools.py:255](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_resource_tools.py#L255) | WIRED_WRITE |
| `resource.capacity` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:631](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L631) | WIRED_READ |
| `resource.leveling` | `project.schedule` | `read` → `none` | none | [ai_action_read_tools.py:740](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L740) | WIRED_READ |
| `schedule.critical_path` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:294](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L294) | WIRED_READ |
| `wbs.tree` | `project.read` | `read` → `none` | none | [ai_action_read_tools.py:543](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_read_tools.py#L543) | WIRED_READ |

`project.data_date.update` is mapped to `project.schedule`, not `project.write`, because it goes
through `P6ScheduleSnapshotPublicationAPI.save_settings`, whose own minimum is `project.schedule`;
`resource.leveling` and `activity.calendar.assign` follow the same rule. The permissions were taken
from the service each tool calls, so the Gateway grant and the service decision cannot drift.

### The report leg, measured over the connector transport

[tests/test_mcp_server_composition.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/test_mcp_server_composition.py)
(`TestTheConnectorServesReportIntelligence`, 4 cases) boots the object graph `mcp_server_cli.main()`
composes, mints an OAuth bearer through the §9 PKCE flow, seeds two activities and one definition
through the repositories the report service reads, then speaks MCP to it. Nothing is stubbed and no
row is passed to a tool.

| Observation | Measured value |
|---|---|
| `tools/list` for a `write`-level member | 31 names of the 34 registered at that commit; `form_publish`, `form_update`, `form_workflow` are withheld by the authorizer. Re-measured at this commit through the same authorizer and host filter: 44 of the 47 registrations are discoverable, and the withheld set is still exactly those three design-time form ids |
| internal-only contracts | no `qoder.agent.*` name is discovered |
| `tools/list`, `tools/call` with no credential | `MCP_AUTHENTICATION_REQUIRED` |
| `cubi/project_select` on a project with no grant row | `MCP_PROJECT_NOT_AUTHORIZED` |
| `report.catalogue` | `contract_version = p6-report-api.v1`, 3 subjects |
| `report.list_definitions` | the one seeded definition, no invented entries |
| `report.run` | `row_count = 1`; the row is the stored `A-1` (`5 working-day`, `50.0`, `In Progress`); `parameter_sources = {status: explicit}`; `project_revision = 3` |
| `report.export_run` | xlsx and pdf whose decoded bytes equal the declared `byte_length` and `content_sha256`, start with `PK` and `%PDF-`, and carry `charts = UNSUPPORTED_IN_REPORT_PIPELINE` |
| `report.run` with an undeclared `project_id` | `GATEWAY_INPUT_INVALID`, and `project_report_run` still holds zero rows |
| membership deleted between two invokes | the next `report.run` answers `GATEWAY_PERMISSION_DENIED` |

The same handshake was also driven against `python -m construction_pm.mcp_server_cli` as a real child
process over pipes (newline JSON in, `Content-Length` framing out): 31 discovered ids including all seven
`report.*`, the same three refusal codes, and exports of 5132 xlsx bytes, 39900 pdf bytes and a 106-byte
csv whose first line is `Activity ID,Activity Name,Status,Duration,Percent Complete`. That child-process
run is reported here rather than committed as a test, because interpreter boot per call costs minutes on
this host; the in-process transport test is what the gates run.

## Table E — the capability families added after the report surface

These thirteen ids are what the Native Assistant roadmap delivered after §5: the Project Checker
read, the canonical risk register, the coaching surface, the procurement comparison and the team
coordination slice. Every cell is derived from the objects the stdio connector registers — permission
from `CANONICAL_CAPABILITY_PERMISSIONS`, verb from the tool definition, side effect and approval mode
from the `CapabilityContract` — not from a hand-kept list, which is what made the previous sweep
stale. Rows are `WIRED_READ`: the contracts are composed and executed in-process against real stores,
and none has browser or deployed-runtime evidence.

`coaching.*` is the one family that persists: it appends the coach's own journal rows, which its
delivery record names, while its contract reports no side effect because the capability writes no
project state.

| Tool ID | Permission | Verb → side effect | Approval | Source module | Status |
|---|---|---|---|---|---|
| `compliance.rule_set` | `project.read` | `read` → `none` | none | [ai_action_compliance_tools.py:330](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_compliance_tools.py#L330) | WIRED_READ |
| `compliance.run_checks` | `project.read` | `read` → `none` | none | [:482](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_compliance_tools.py#L482) | WIRED_READ |
| `risk.register_read` | `project.read` | `read` → `none` | none | [ai_action_risk_tools.py:903](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L903) | WIRED_READ |
| `risk.identify` | `project.read` | `read` → `none` | none | [:1524](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_risk_tools.py#L1524) | WIRED_READ |
| `coaching.session_start` | `project.read` | `read` → `none` | none | [ai_action_coaching_tools.py:619](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L619) | WIRED_READ |
| `coaching.progress_record` | `project.read` | `read` → `none` | none | [:853](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L853) | WIRED_READ |
| `coaching.session_read` | `project.read` | `read` → `none` | none | [:1035](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_coaching_tools.py#L1035) | WIRED_READ |
| `procurement.bid_read` | `project.read` | `read` → `none` | none | [ai_action_bid_tools.py:795](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L795) | WIRED_READ |
| `procurement.bid_policy_read` | `project.read` | `read` → `none` | none | [:887](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L887) | WIRED_READ |
| `procurement.bid_compare` | `project.read` | `read` → `none` | none | [:681](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_bid_tools.py#L681) | WIRED_READ |
| `team.task_read` | `project.read` | `read` → `none` | none | [ai_action_team_tools.py:623](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L623) | WIRED_READ |
| `team.briefing_prepare` | `project.read` | `read` → `none` | none | [:768](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L768) | WIRED_READ |
| `team.collaboration_roster` | `project.read` | `read` → `none` | none | [:884](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_action_team_tools.py#L884) | WIRED_READ |

`team.collaboration_roster` is listed with the other two because the roadmap row it implements
(`coordinate_team_tasks`) asks for the roster as part of the summary; it reads the project's own
membership rows through the single writer of that register and writes nothing. The coordination
slice publishes `writes: "none"` and marks every follow-up `not-executed` — assignment, notification
and meeting actions are not capabilities of this deployment, and a payload naming one is refused as
`TEAM_TASK_WRITE_FIELD_UNSUPPORTED` before the register is read.

## Cross-cutting invariants (proven once, apply to all Tables A and A′ contracts)

| Invariant | Where enforced | Proof |
|---|---|---|
| No anonymous or shared principal | `MCPAuthenticator.resolve` before any Gateway call | `Stdio:test_an_unnamed_issuer_refuses_every_bearer`, `Stdio:test_the_deployment_project_pins_without_a_credential`, `Stdio:test_a_credential_only_server_still_refuses_anonymous_work`, `HTTP:test_revoking_the_bearer_ends_the_connection_immediately` |
| Scope is never taken from the payload | `validate_scope` rejects undeclared keys | `test_payload_cannot_smuggle_scope_claims`, `test_tools_never_read_project_scope_from_the_payload` |
| Engineering permission re-read on every invoke | `EngineeringGatewayAuthorizer` + `SqlProjectAccessStore` | `Stdio:test_a_denied_membership_leaves_the_write_unrun`, `HTTP` grant-lookup counter assertion |
| Writes need a pinned revision | `GATEWAY_REVISION_REQUIRED` before authorization | `Stdio:test_the_composed_server_answers_the_bearer` (exact refusal string) |
| Writes are replay-protected and journalled | `ai_gateway_invocation_idempotency` | `Journal:test_a_claim_is_not_visible_until_the_caller_commits`, `Journal:test_a_recorded_result_survives_the_connection`, `Journal:test_a_side_effect_capability_without_a_journal_is_refused`, `Journal:test_the_same_capability_runs_once_and_replays_with_a_journal` |
| Every call is audited | `ai_gateway_audit_event`, append-only | `Journal:test_read_is_scoped_to_one_principal_and_capability`, `HTTP:test_a_read_tool_answers_from_the_real_library` |
| Production composition cannot silently drop any of this | AST guards | [tests/architecture/test_production_runtime_route_wiring.py](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/tests/architecture/test_production_runtime_route_wiring.py) (15 cases) |

## Named gaps

1. **Output schema is undeclared on all 24 Form Builder contracts.** `CapabilityContract` carries an
   empty output property list, so a caller cannot validate a response shape before parsing. The
   response
   envelope is the canonical `FormBuilderAPI` payload (`contract_version = cubi-form-builder-api.v1`),
   asserted in tests rather than declared in the registry. Filling this in is contract work, not a
   new capability.
2. **Nothing is `LIVE_VERIFIED`.** By the threshold in `CAPABILITY-STATUS.md`, that status needs
   browser evidence on a named deployed runtime and the exact commit. Today's evidence is a real
   process, real store, real authorization and real persistence — but the SQLite composition, not
   the deployed Postgres host, and not a click inside Qoder Desktop with production data. CMP-01
   remains the gate.
3. **Publish is wired, not exercised through the connector.** `form_publish` (FORM-08) is the only
   route that changes published state; the connector evidence deliberately stops at `draft`. The
   approval step that sits between them belongs to the existing AI Action proposal lifecycle, which
   is unchanged by this work.
4. **Suite G (PostgreSQL) has not been run for this commit.** Rows above are SQLite-composition
   evidence; §13 G requires `P6_TEST_POSTGRES_DSN` and its results must be recorded separately.
5. **The hosted transport is the stdio connector's twin, not the plugin's own registration.** The
   repository `.mcp.json` ships `stdio` with an empty `env`, which cannot carry a bearer and is
   ineligible for Qoder Cloud sync. See [QODER-CONNECTION.md](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md).
6. **The three compositions register different tool sets.** Re-measured at this commit: the preview app
   composes 49 tools (the 24 schedule/calendar/change tools, the 7 `report.*`, and the 18 capability-
   family tools of Table E) and still no `form_*` tool; the stdio connector registers 47 (the 26
   `form_*` tools, `project.comparison`, the 7 `report.*`, and the 13 Table E ids) and none of the
   schedule surface;
   [production_runtime.py:1645](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_runtime.py#L1645)
   composes the schedule surface minus `project.plan.create`, plus the 26 `form_*` tools, the 7
   `report.*` and the 8 deployed Table E ids (`risk.*`, `coaching.*`, `team.*`) — 64 by that
   arithmetic, not re-executed locally, because its repositories are Postgres-only and no
   `P6_TEST_POSTGRES_DSN` exists on this host. `compliance.*` and `procurement.*` are absent from that
   composition rather than stubbed: their only persisting stores run DDL inside their constructors,
   which is the CB-15 failure shape on a request-scoped connection. The coordination family is the
   exception the task register makes possible — both of its repositories take a connection without
   executing a statement, and its schema arrives with the migration registry — so `team.*` is
   registered on all three surfaces. So a Form Builder tool is reachable from Qoder but not
   from the CUBI chatroom preview, and a schedule tool is the other way round. This is reported, not
   fixed: which surface each composition should carry is an owner decision, and wiring the two
   together changes what the assistant may do on a project. A fourth asymmetry is visible in the same
   measurement: a `write`-level member discovers 44 of the connector's 47 registrations, so the three
   design-time form capabilities are withheld from that account rather than merely unlisted.
7. **Table D rows are Unit-and-registration evidence only.** The schedule tools execute through the
   runtime calling convention in their own test modules; none has been invoked through a connector or
   clicked inside Qoder Desktop, so none can be `LIVE_VERIFIED`. The seven `report.*` rows are the
   exception on the connector leg — they are proven over the transport a Qoder session uses, with
   persistence and read-back — and still carry no browser or deployed-runtime evidence, which is why
   they are `WIRED_READ`/`WIRED_WRITE` rather than `LIVE_VERIFIED`.
8. **Approval on the connector path is the host's consent, not CUBI's proposal workflow.**
   `_make_executor` in
   [qoder_capability_registration.py:223](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L223)
   builds an `AIActionProposal` from the principal and calls `tool.execute` immediately; the Gateway
   validates `approval_mode == "human"` at registration time only
   ([ai_gateway.py:257](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/src/construction_pm/ai_gateway.py#L257)).
   Measured consequence: `report.run`, which declares `requires_human_approval=True`, stored its run
   through `tools/call` with no CUBI approval step, and the same bridge is what executes
   `global_change.execute` for a Qoder session. Two ways out, both costing more than a line: accept the
   connector host's own tool-call consent as the human gate and say so in every mutating contract, or
   make the bridge return the proposal instead of executing it so approval happens in CUBI. Left as an
   owner decision because it changes the behaviour of every write tool, and the brief forbids rewriting
   the Gateway for one family.
9. **A service `ValueError` inside the report API cannot be serialised.** `ReportApplicationService.error_dto`
   maps an unexpected `ValueError` to `persistence_error("REPORT_INTERNAL_ERROR", "")`, and `APIError.validate()`
   rejects the empty message with `INVALID_API_ERROR_MESSAGE`, so the refusal escapes `ReportAPI` as an
   exception instead of arriving as a contract error. Reached in unit work through a bad project level;
   not fixed here because the same envelope is shared with the web routes. Named, with the two options on
   the table: give `error_dto` a non-empty fallback message, or let `APIError` default its text.

## Re-deriving this file

```bash
cd "C:/Users/SAAM FF/Documents/GitHub/consttruction-pm-platform"

# Table D: the tools the assistant composition actually registers.
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -c "import tempfile; from pathlib import Path; from construction_pm.preview.runtime import open_preview_runtime; rt = open_preview_runtime(Path(tempfile.mkdtemp()) / 'p.db', reset=True); print(len(rt.ai_tool_names)); print(sorted(rt.ai_tool_names)); rt.close()"

# Tables A-C: the connector surface a Qoder plugin launches.
PYTHONPATH=src py -3 -m pytest tests/test_mcp_server_composition.py tests/test_mcp_http_production_composition.py -q

# Table A′: the form tool ids the connector composes (26 today), straight from the registry module.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_form_tools import FORM_TOOL_NAMES as n; print(len(n)); print(sorted(n))"

# The report ids, and the connector's registration count and per-account discovery count.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_report_intelligence_tools import REPORT_TOOL_NAMES as n; print(len(n)); print(sorted(n))"
PYTHONPATH=src py -3 -m pytest tests/test_mcp_server_composition.py -q

# Table E: the five capability families, straight from the modules that build them.
PYTHONPATH=src py -3 -c "from construction_pm.ai_action_compliance_tools import COMPLIANCE_TOOL_NAMES as a; from construction_pm.ai_action_risk_tools import RISK_TOOL_NAMES as r; from construction_pm.ai_action_coaching_tools import COACHING_TOOL_NAMES as c; from construction_pm.ai_action_bid_tools import BID_TOOL_NAMES as b; from construction_pm.ai_action_team_tools import TEAM_TOOL_NAMES as t; ids=sorted([*a,*r,*c,*b,*t]); print(len(ids)); print(ids)"

# The connector's registration total and the per-account discovery split, from the gateway the
# connector itself builds: 47 registered, 44 discoverable by a write-level member, 40 by a read-level
# one, with form_publish / form_update / form_workflow withheld.
PYTHONPATH=src py -3 -c "import os, sqlite3, tempfile; from pathlib import Path; os.environ['CUBI_MCP_DB']=str(Path(tempfile.mkdtemp())/'c.db'); import construction_pm.mcp_server_cli as cli; seen={}; cli.run_mcp_server=lambda g,cfg,**kw: seen.update(tools=tuple(g.registry.snapshot())); cli.main(); ids=sorted({c.capability_id for c in seen['tools']}); print(len(ids)); print(ids)"

# Coordination derivations and the three coordination tools, including the planted-drift control.
PYTHONPATH=src py -3 -m pytest tests/test_team_coordination.py tests/test_ai_action_team_tools.py -q

# Contract quality for both surfaces (permission, schema, description, executor shape, side effect).
PYTHONPATH=src py -3 -m pytest tests/architecture/test_ai_action_tool_contracts.py -q

PYTHONPATH=src py -3 -m pytest tests/test_ai_action_form_tools.py \
  tests/test_gateway_audit_sqlite.py \
  tests/architecture/test_production_runtime_route_wiring.py -q
```

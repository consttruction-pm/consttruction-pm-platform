/**
 * The Job Services typed client, asserted against documents the composed application actually answered.
 *
 * Every object below named `…Document` or `…Refusal` was emitted by `src/construction_pm/http/
 * job_services_routes.py` running inside `build_project_lifecycle_wsgi_app`, captured by
 * `e2e-tmp/dump_job_services_wire.py` and pasted verbatim by `e2e-tmp/make_job_services_fixtures.py`.
 * So a parsed figure here is an assertion that the client read the server's own value, and a wire change
 * is red in both languages.
 *
 * The legs cover what the window depends on: the vocabulary Ch.14's dialog is built from, the two rules
 * the corpus states as sentences (the Service Type cell that locks, the "(For … only)" option fields),
 * which body each write sends, and that a refusal keeps its code and its `details` instead of arriving as
 * an empty row.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  JOB_RUN_MODES,
  JOB_SERVICES_API_VERSION,
  JOB_SERVICE_EDITABLE_FIELDS,
  JOB_SERVICE_TYPES,
  JOB_SERVICE_TYPE_WORDS,
  addJobService,
  assignJobServiceTargets,
  deleteJobService,
  editJobService,
  jobServiceAddRefusals,
  jobServiceCadenceFields,
  jobServiceChangesBody,
  jobServiceErrorDetails,
  jobServiceLastRunIsSuccess,
  jobServiceRunRefusalMeaning,
  jobServicesPath,
  jobServiceTargetsBody,
  jobServiceTypeIsLocked,
  jobServiceVisibleOptionFields,
  listJobServiceTargets,
  listJobServices,
  readJobService,
  readJobServiceCatalogue,
  readJobServiceHistory,
  runDueJobServices,
} from "./job-services-api.js";
import type { JobServiceCatalogue, JobServiceRow } from "./job-services-api.js";

const context: ProjectContext = { tenant_id: "T-JOB", project_id: "P-JOB", revision: 9 };
const BASE = jobServicesPath(context);

// list_empty: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const emptyListDocument = {
 "contract_version": "p6-job-services.v1",
 "jobs": [],
 "catalogue": {
  "contract_version": "p6-job-services.v1",
  "service_types": [
   {
    "value": "apply_actuals",
    "label": "Apply Actuals"
   },
   {
    "value": "batch_reports",
    "label": "Batch Reports"
   },
   {
    "value": "export",
    "label": "Export"
   },
   {
    "value": "schedule",
    "label": "Schedule"
   },
   {
    "value": "summarize",
    "label": "Summarize"
   }
  ],
  "statuses": [
   "enabled",
   "disabled"
  ],
  "run_job_modes": [
   {
    "value": "every_week",
    "label": "Every week"
   },
   {
    "value": "every_two_weeks",
    "label": "Every 2 weeks"
   },
   {
    "value": "every_month",
    "label": "Every month"
   },
   {
    "value": "after_previous_job",
    "label": "Immediately after a previous job has completed"
   }
  ],
  "job_name_max": 100,
  "privilege": "global.administer_job_services"
 }
} as const;

// catalogue: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const catalogueDocument = {
 "contract_version": "p6-job-services.v1",
 "service_types": [
  {
   "value": "apply_actuals",
   "label": "Apply Actuals"
  },
  {
   "value": "batch_reports",
   "label": "Batch Reports"
  },
  {
   "value": "export",
   "label": "Export"
  },
  {
   "value": "schedule",
   "label": "Schedule"
  },
  {
   "value": "summarize",
   "label": "Summarize"
  }
 ],
 "statuses": [
  "enabled",
  "disabled"
 ],
 "run_job_modes": [
  {
   "value": "every_week",
   "label": "Every week"
  },
  {
   "value": "every_two_weeks",
   "label": "Every 2 weeks"
  },
  {
   "value": "every_month",
   "label": "Every month"
  },
  {
   "value": "after_previous_job",
   "label": "Immediately after a previous job has completed"
  }
 ],
 "job_name_max": 100,
 "privilege": "global.administer_job_services"
} as const;

// add: answered 201 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const addDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "job_name": "Weekly schedule for the deck crew",
 "service_type": "schedule",
 "service_type_label": "Schedule",
 "status": "enabled",
 "application_user_login": "eng-admin",
 "run_job": "every_week",
 "run_job_label": "Every week",
 "run_time": "12:00",
 "timezone": "UTC",
 "weekday": 4,
 "day_of_month": null,
 "after_job_num": null,
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false,
 "targets": [],
 "default_project_id": "",
 "new_data_date": "",
 "batch_report_id": "",
 "send_report_to": "",
 "export_to": "",
 "last_run_at": null,
 "next_run_at": "2026-12-25T12:00:00+00:00",
 "last_run_status": null,
 "last_run_detail": "",
 "revision": 1,
 "created_at": "2026-12-19T09:00:00+00:00",
 "updated_at": "2026-12-19T09:00:00+00:00",
 "type_locked": false
} as const;

// list_one: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const listOneDocument = {
 "contract_version": "p6-job-services.v1",
 "jobs": [
  {
   "contract_version": "p6-job-services.v1",
   "job_num": 1,
   "job_name": "Weekly schedule for the deck crew",
   "service_type": "schedule",
   "service_type_label": "Schedule",
   "status": "enabled",
   "application_user_login": "eng-admin",
   "run_job": "every_week",
   "run_job_label": "Every week",
   "run_time": "12:00",
   "timezone": "UTC",
   "weekday": 4,
   "day_of_month": null,
   "after_job_num": null,
   "log_to_file": true,
   "log_path": "C:/cubi/logs/nightly.log",
   "log_as_html": false,
   "targets": [],
   "default_project_id": "",
   "new_data_date": "",
   "batch_report_id": "",
   "send_report_to": "",
   "export_to": "",
   "last_run_at": null,
   "next_run_at": "2026-12-25T12:00:00+00:00",
   "last_run_status": null,
   "last_run_detail": "",
   "revision": 1,
   "created_at": "2026-12-19T09:00:00+00:00",
   "updated_at": "2026-12-19T09:00:00+00:00",
   "type_locked": false
  }
 ],
 "catalogue": {
  "contract_version": "p6-job-services.v1",
  "service_types": [
   {
    "value": "apply_actuals",
    "label": "Apply Actuals"
   },
   {
    "value": "batch_reports",
    "label": "Batch Reports"
   },
   {
    "value": "export",
    "label": "Export"
   },
   {
    "value": "schedule",
    "label": "Schedule"
   },
   {
    "value": "summarize",
    "label": "Summarize"
   }
  ],
  "statuses": [
   "enabled",
   "disabled"
  ],
  "run_job_modes": [
   {
    "value": "every_week",
    "label": "Every week"
   },
   {
    "value": "every_two_weeks",
    "label": "Every 2 weeks"
   },
   {
    "value": "every_month",
    "label": "Every month"
   },
   {
    "value": "after_previous_job",
    "label": "Immediately after a previous job has completed"
   }
  ],
  "job_name_max": 100,
  "privilege": "global.administer_job_services"
 }
} as const;

// row: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const rowDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "job_name": "Weekly schedule for the deck crew",
 "service_type": "schedule",
 "service_type_label": "Schedule",
 "status": "enabled",
 "application_user_login": "eng-admin",
 "run_job": "every_week",
 "run_job_label": "Every week",
 "run_time": "12:00",
 "timezone": "UTC",
 "weekday": 4,
 "day_of_month": null,
 "after_job_num": null,
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false,
 "targets": [],
 "default_project_id": "",
 "new_data_date": "",
 "batch_report_id": "",
 "send_report_to": "",
 "export_to": "",
 "last_run_at": null,
 "next_run_at": "2026-12-25T12:00:00+00:00",
 "last_run_status": null,
 "last_run_detail": "",
 "revision": 1,
 "created_at": "2026-12-19T09:00:00+00:00",
 "updated_at": "2026-12-19T09:00:00+00:00",
 "type_locked": false
} as const;

// history: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const historyDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "last_run_at": null,
 "last_run_status": null,
 "last_run_detail": "",
 "next_run_at": "2026-12-25T12:00:00+00:00",
 "application_user_login": "eng-admin",
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false
} as const;

// edit: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const editDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "job_name": "Weekly schedule for the deck crew",
 "service_type": "schedule",
 "service_type_label": "Schedule",
 "status": "enabled",
 "application_user_login": "eng-admin",
 "run_job": "every_month",
 "run_job_label": "Every month",
 "run_time": "12:00",
 "timezone": "UTC",
 "weekday": null,
 "day_of_month": 15,
 "after_job_num": null,
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false,
 "targets": [],
 "default_project_id": "",
 "new_data_date": "",
 "batch_report_id": "",
 "send_report_to": "",
 "export_to": "",
 "last_run_at": null,
 "next_run_at": "2027-01-15T12:00:00+00:00",
 "last_run_status": null,
 "last_run_detail": "",
 "revision": 2,
 "created_at": "2026-12-19T09:00:00+00:00",
 "updated_at": "2026-12-19T09:00:00+00:00",
 "type_locked": false
} as const;

// assign: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const assignDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "job_name": "Weekly schedule for the deck crew",
 "service_type": "schedule",
 "service_type_label": "Schedule",
 "status": "enabled",
 "application_user_login": "eng-admin",
 "run_job": "every_month",
 "run_job_label": "Every month",
 "run_time": "12:00",
 "timezone": "UTC",
 "weekday": null,
 "day_of_month": 15,
 "after_job_num": null,
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false,
 "targets": [
  {
   "kind": "project",
   "node_id": "P-JOB"
  }
 ],
 "default_project_id": "",
 "new_data_date": "",
 "batch_report_id": "",
 "send_report_to": "",
 "export_to": "",
 "last_run_at": null,
 "next_run_at": "2027-01-15T12:00:00+00:00",
 "last_run_status": null,
 "last_run_detail": "",
 "revision": 3,
 "created_at": "2026-12-19T09:00:00+00:00",
 "updated_at": "2026-12-19T09:00:00+00:00",
 "type_locked": true
} as const;

// run_due_nothing: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const runDueIdleDocument = {
 "contract_version": "p6-job-services.v1",
 "checked": 0,
 "ran": 0,
 "refused": 0,
 "results": []
} as const;

// add_summarize: answered 201 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const addSummarizeDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 2,
 "job_name": "Summarize the bridge",
 "service_type": "summarize",
 "service_type_label": "Summarize",
 "status": "enabled",
 "application_user_login": "",
 "run_job": "every_week",
 "run_job_label": "Every week",
 "run_time": "06:30",
 "timezone": "UTC",
 "weekday": 1,
 "day_of_month": null,
 "after_job_num": null,
 "log_to_file": false,
 "log_path": "",
 "log_as_html": false,
 "targets": [],
 "default_project_id": "",
 "new_data_date": "",
 "batch_report_id": "",
 "send_report_to": "",
 "export_to": "",
 "last_run_at": null,
 "next_run_at": "2026-12-22T06:30:00+00:00",
 "last_run_status": null,
 "last_run_detail": "",
 "revision": 1,
 "created_at": "2026-12-19T09:00:00+00:00",
 "updated_at": "2026-12-19T09:00:00+00:00",
 "type_locked": false
} as const;

// delete: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const deleteDocument = {
 "contract_version": "p6-job-services.v1",
 "deleted": 2
} as const;

// list_mid: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const listMidDocument = {
 "contract_version": "p6-job-services.v1",
 "jobs": [
  {
   "contract_version": "p6-job-services.v1",
   "job_num": 1,
   "job_name": "Weekly schedule for the deck crew",
   "service_type": "schedule",
   "service_type_label": "Schedule",
   "status": "enabled",
   "application_user_login": "eng-admin",
   "run_job": "every_month",
   "run_job_label": "Every month",
   "run_time": "12:00",
   "timezone": "UTC",
   "weekday": null,
   "day_of_month": 15,
   "after_job_num": null,
   "log_to_file": true,
   "log_path": "C:/cubi/logs/nightly.log",
   "log_as_html": false,
   "targets": [
    {
     "kind": "project",
     "node_id": "P-JOB"
    }
   ],
   "default_project_id": "",
   "new_data_date": "",
   "batch_report_id": "",
   "send_report_to": "",
   "export_to": "",
   "last_run_at": null,
   "next_run_at": "2027-01-15T12:00:00+00:00",
   "last_run_status": null,
   "last_run_detail": "",
   "revision": 3,
   "created_at": "2026-12-19T09:00:00+00:00",
   "updated_at": "2026-12-19T09:00:00+00:00",
   "type_locked": true
  }
 ],
 "catalogue": {
  "contract_version": "p6-job-services.v1",
  "service_types": [
   {
    "value": "apply_actuals",
    "label": "Apply Actuals"
   },
   {
    "value": "batch_reports",
    "label": "Batch Reports"
   },
   {
    "value": "export",
    "label": "Export"
   },
   {
    "value": "schedule",
    "label": "Schedule"
   },
   {
    "value": "summarize",
    "label": "Summarize"
   }
  ],
  "statuses": [
   "enabled",
   "disabled"
  ],
  "run_job_modes": [
   {
    "value": "every_week",
    "label": "Every week"
   },
   {
    "value": "every_two_weeks",
    "label": "Every 2 weeks"
   },
   {
    "value": "every_month",
    "label": "Every month"
   },
   {
    "value": "after_previous_job",
    "label": "Immediately after a previous job has completed"
   }
  ],
  "job_name_max": 100,
  "privilege": "global.administer_job_services"
 }
} as const;

// stale_edit: answered 409 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const staleEditRefusal = {
 "code": "JOB_SERVICE_STALE_REVISION",
 "retryable": false,
 "message_key": "error.job_services.stale_revision",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "3"
 }
} as const;

const staleEditRefusalStatus = 409;

// unknown_field: answered 400 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const unknownFieldRefusal = {
 "code": "JOB_SERVICE_FIELD_UNKNOWN",
 "retryable": false,
 "message_key": "error.job_services.field_unknown",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "float"
 }
} as const;

const unknownFieldRefusalStatus = 400;

// no_changes: answered 400 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const noChangesRefusal = {
 "code": "JOB_SERVICE_NO_CHANGES",
 "retryable": false,
 "message_key": "error.job_services.no_changes",
 "available_actions": [],
 "contract_version": "p6-job-services.v1"
} as const;

const noChangesRefusalStatus = 400;

// locked_type: answered 409 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const lockedTypeRefusal = {
 "code": "JOB_SERVICE_TYPE_LOCKED",
 "retryable": false,
 "message_key": "error.job_services.type_locked",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "1"
 }
} as const;

const lockedTypeRefusalStatus = 409;

// log_path_required: answered 409 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const logPathRefusal = {
 "code": "JOB_SERVICE_LOG_PATH_REQUIRED",
 "retryable": false,
 "message_key": "error.job_services.log_path_required",
 "available_actions": [],
 "contract_version": "p6-job-services.v1"
} as const;

const logPathRefusalStatus = 409;

// name_required: answered 400 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const nameRequiredRefusal = {
 "code": "JOB_SERVICE_NAME_REQUIRED",
 "retryable": false,
 "message_key": "error.job_services.name_required",
 "available_actions": [],
 "contract_version": "p6-job-services.v1"
} as const;

const nameRequiredRefusalStatus = 400;

// bad_type: answered 400 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const badTypeRefusal = {
 "code": "INVALID_JOB_SERVICE_TYPE",
 "retryable": false,
 "message_key": "error.job_services.job_service_type",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "invoice"
 }
} as const;

const badTypeRefusalStatus = 400;

// bad_num: answered 400 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const badNumRefusal = {
 "code": "INVALID_JOB_SERVICE_NUM",
 "retryable": false,
 "message_key": "error.job_services.job_service_num",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "not-a-job"
 }
} as const;

const badNumRefusalStatus = 400;

// reserved_read: answered 405 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const reservedReadRefusal = {
 "code": "METHOD_NOT_ALLOWED",
 "retryable": false,
 "message_key": "error.route.method_not_allowed",
 "available_actions": [],
 "contract_version": "p6-job-services.v1"
} as const;

const reservedReadRefusalStatus = 405;

// missing_row: answered 404 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const missingRowRefusal = {
 "code": "JOB_SERVICE_NOT_FOUND",
 "retryable": false,
 "message_key": "error.job_services.not_found",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "reason": "77"
 }
} as const;

const missingRowRefusalStatus = 404;

// run_due: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const runDueDocument = {
 "contract_version": "p6-job-services.v1",
 "checked": 1,
 "ran": 0,
 "refused": 1,
 "results": [
  {
   "contract_version": "p6-job-services.v1",
   "job_num": 1,
   "state": "refused",
   "detail": "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
   "projects": [
    "P-JOB"
   ],
   "record": {
    "contract_version": "p6-job-services.v1",
    "job_num": 1,
    "job_name": "Weekly schedule for the deck crew",
    "service_type": "schedule",
    "service_type_label": "Schedule",
    "status": "enabled",
    "application_user_login": "eng-admin",
    "run_job": "every_month",
    "run_job_label": "Every month",
    "run_time": "12:00",
    "timezone": "UTC",
    "weekday": null,
    "day_of_month": 15,
    "after_job_num": null,
    "log_to_file": true,
    "log_path": "C:/cubi/logs/nightly.log",
    "log_as_html": false,
    "targets": [
     {
      "kind": "project",
      "node_id": "P-JOB"
     }
    ],
    "default_project_id": "",
    "new_data_date": "",
    "batch_report_id": "",
    "send_report_to": "",
    "export_to": "",
    "last_run_at": "2026-12-19T09:00:00+00:00",
    "next_run_at": "2027-01-15T12:00:00+00:00",
    "last_run_status": "refused",
    "last_run_detail": "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
    "revision": 4,
    "created_at": "2026-12-19T09:00:00+00:00",
    "updated_at": "2026-12-19T09:00:00+00:00",
    "type_locked": true
   }
  }
 ]
} as const;

// history_after_tick: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const historyAfterTickDocument = {
 "contract_version": "p6-job-services.v1",
 "job_num": 1,
 "last_run_at": "2026-12-19T09:00:00+00:00",
 "last_run_status": "refused",
 "last_run_detail": "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
 "next_run_at": "2027-01-15T12:00:00+00:00",
 "application_user_login": "eng-admin",
 "log_to_file": true,
 "log_path": "C:/cubi/logs/nightly.log",
 "log_as_html": false
} as const;

// list_two: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const listTwoDocument = {
 "contract_version": "p6-job-services.v1",
 "jobs": [
  {
   "contract_version": "p6-job-services.v1",
   "job_num": 1,
   "job_name": "Weekly schedule for the deck crew",
   "service_type": "schedule",
   "service_type_label": "Schedule",
   "status": "enabled",
   "application_user_login": "eng-admin",
   "run_job": "every_month",
   "run_job_label": "Every month",
   "run_time": "12:00",
   "timezone": "UTC",
   "weekday": null,
   "day_of_month": 15,
   "after_job_num": null,
   "log_to_file": true,
   "log_path": "C:/cubi/logs/nightly.log",
   "log_as_html": false,
   "targets": [
    {
     "kind": "project",
     "node_id": "P-JOB"
    }
   ],
   "default_project_id": "",
   "new_data_date": "",
   "batch_report_id": "",
   "send_report_to": "",
   "export_to": "",
   "last_run_at": "2026-12-19T09:00:00+00:00",
   "next_run_at": "2027-01-15T12:00:00+00:00",
   "last_run_status": "refused",
   "last_run_detail": "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
   "revision": 4,
   "created_at": "2026-12-19T09:00:00+00:00",
   "updated_at": "2026-12-19T09:00:00+00:00",
   "type_locked": true
  }
 ],
 "catalogue": {
  "contract_version": "p6-job-services.v1",
  "service_types": [
   {
    "value": "apply_actuals",
    "label": "Apply Actuals"
   },
   {
    "value": "batch_reports",
    "label": "Batch Reports"
   },
   {
    "value": "export",
    "label": "Export"
   },
   {
    "value": "schedule",
    "label": "Schedule"
   },
   {
    "value": "summarize",
    "label": "Summarize"
   }
  ],
  "statuses": [
   "enabled",
   "disabled"
  ],
  "run_job_modes": [
   {
    "value": "every_week",
    "label": "Every week"
   },
   {
    "value": "every_two_weeks",
    "label": "Every 2 weeks"
   },
   {
    "value": "every_month",
    "label": "Every month"
   },
   {
    "value": "after_previous_job",
    "label": "Immediately after a previous job has completed"
   }
  ],
  "job_name_max": 100,
  "privilege": "global.administer_job_services"
 }
} as const;

// projects: answered 200 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const projectsDocument = {
 "projects": [
  {
   "project_id": "P-JOB",
   "tenant_id": "T-JOB",
   "name": "Bridge Package",
   "revision": 9,
   "description": "",
   "start_date": null,
   "date_system": "gregorian",
   "primary_calendar_id": null,
   "settings_revision": 0,
   "status": "active",
   "business_domain": "",
   "obs_responsible_manager": "",
   "website_url": "",
   "default_activity_type": "Task Dependent",
   "default_percent_complete_type": "DURATION",
   "default_duration_type": "Fixed Duration & Units",
   "activity_id_prefix": "",
   "activity_id_suffix": "",
   "activity_id_increment": 10,
   "increment_activity_id": false,
   "checkout_state": "checked_in",
   "checked_out_by": "",
   "checked_out_at": null,
   "default_cost_account_id": "",
   "obs_id": ""
  }
 ]
} as const;

// privilege_denied: answered 403 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const privilegeDeniedRefusal = {
 "code": "PRIVILEGE_DENIED",
 "retryable": false,
 "message_key": "error.privilege.denied",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "privilege": "global.administer_job_services",
  "privilege_label": "Administer Job Services",
  "scope": "global",
  "route": "POST|PUT|PATCH|DELETE /api/projects/<id>/p6/job-services[/…]",
  "help_document": "G57530-01",
  "help_page": 65,
  "v26_help_document": "G57535-02",
  "v26_page": 485,
  "reason": "profile-denied"
 }
} as const;

const privilegeDeniedRefusalStatus = 403;

// module_denied: answered 403 by the composed app, captured by e2e-tmp/dump_job_services_wire.py
const moduleDeniedRefusal = {
 "code": "MODULE_ACCESS_DENIED",
 "retryable": false,
 "message_key": "error.module.denied",
 "available_actions": [],
 "contract_version": "p6-job-services.v1",
 "details": {
  "module": "engineering",
  "module_label": "Engineering",
  "route": "/app",
  "help_document": "G57530-01",
  "help_page": 60,
  "v26_help_document": "G57535-02",
  "v26_page": 480,
  "reason": "module-denied"
 }
} as const;

const moduleDeniedRefusalStatus = 403;

// --------------------------------------------------------------------------- the harness

type Call = { body: unknown; method: string; path: string };

function recorder(
  routes: ReadonlyArray<readonly [string, string, unknown]>,
): { calls: Call[]; transport: ApiTransport } {
  const calls: Call[] = [];
  const answer = (method: string) =>
    async (path: string, ...rest: unknown[]): Promise<ApiResult<unknown>> => {
      const body = method === "GET" ? undefined : rest[0];
      calls.push({ body, method, path });
      for (const [verb, needle, document] of routes) {
        if (verb === method && path.includes(needle)) return { data: document, ok: true };
      }
      // No route in the fixture answers this call: the read the client made is one the server does not
      // have, so it arrives as the boundary's own 404 rather than as a silent empty document.
      return {
        error: {
          available_actions: [],
          code: "ROUTE_NOT_FOUND",
          message_key: "error.route.not_found",
          retryable: false,
        },
        ok: false,
      };
    };
  const transport: Record<string, unknown> = {
    delete: answer("DELETE"),
    get: answer("GET"),
    patch: answer("PATCH"),
    post: answer("POST"),
    put: answer("PUT"),
  };
  return { calls, transport: transport as unknown as ApiTransport };
}

const minimalTransport = (document: unknown): ApiTransport =>
  ({
    delete: async () => ({ data: document, ok: true }),
    get: async () => ({ data: document, ok: true }),
    patch: async () => ({ data: document, ok: true }),
    post: async () => ({ data: document, ok: true }),
    put: async () => ({ data: document, ok: true }),
  }) as unknown as ApiTransport;

/**
 * The transport as the boundary answers a refusal: the recorded envelope in the `error` slot, never a body
 * the client is invited to parse. `client.ts` hands `result.error` through untouched, so what arrives here
 * is byte-for-byte what the routes emitted.
 */
const refusalTransport = (envelope: unknown): ApiTransport =>
  ({
    delete: async () => ({ error: envelope, ok: false }),
    get: async () => ({ error: envelope, ok: false }),
    patch: async () => ({ error: envelope, ok: false }),
    post: async () => ({ error: envelope, ok: false }),
    put: async () => ({ error: envelope, ok: false }),
  }) as unknown as ApiTransport;

/**
 * A call that must refuse, narrowed to the envelope it answered with. `assert.equal(result.ok, false)` is
 * what tells TypeScript which half of `ApiResult` arrived, so a one-line refusal assertion stays readable.
 */
function refusal(result: ApiResult<unknown>): ClientError {
  assert.equal(result.ok, false);
  if (result.ok) throw new Error("the call answered a document where a refusal was expected");
  return result.error;
}

const okRow = (): JobServiceRow => rowDocument as unknown as JobServiceRow;
const okCatalogue = (): JobServiceCatalogue => catalogueDocument as unknown as JobServiceCatalogue;

// --------------------------------------------------------------------------- the reads

test("the dictionary read carries the dialog's rows and its vocabulary", async () => {
  const { calls, transport } = recorder([["GET", "job-services", listOneDocument]]);
  const result = await listJobServices(transport, context);
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path]), [["GET", BASE]]);
  if (!result.ok) return;
  assert.equal(result.data.contract_version, JOB_SERVICES_API_VERSION);
  assert.equal(result.data.jobs.length, 1);
  const row = result.data.jobs[0];
  // Ch.14's six columns, each one the server's own value.
  assert.equal(row.job_num, 1);
  assert.equal(row.job_name, "Weekly schedule for the deck crew");
  assert.equal(row.status, "enabled");
  assert.equal(row.service_type_label, "Schedule");
  assert.equal(row.next_run_at, "2026-12-25T12:00:00+00:00");
  assert.equal(row.last_run_at, null);
  assert.equal(result.data.catalogue.privilege, "global.administer_job_services");
});

test("an empty dictionary reads as an empty list, not a failure", async () => {
  const result = await listJobServices(minimalTransport(emptyListDocument), context);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data.jobs, []);
  assert.equal(result.data.catalogue.service_types.length, 5);
});

test("the catalogue read names the five types and four modes in the reference product's order", async () => {
  const { calls, transport } = recorder([["GET", "catalogue", catalogueDocument]]);
  const result = await readJobServiceCatalogue(transport, context);
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => call.path), [`${BASE}/catalogue`]);
  if (!result.ok) return;
  assert.deepEqual(result.data.service_types.map((entry) => entry.label), [
    "Apply Actuals",
    "Batch Reports",
    "Export",
    "Schedule",
    "Summarize",
  ]);
  assert.deepEqual(result.data.run_job_modes.map((entry) => entry.label), [
    "Every week",
    "Every 2 weeks",
    "Every month",
    "Immediately after a previous job has completed",
  ]);
  assert.deepEqual(result.data.statuses, ["enabled", "disabled"]);
  // Ch.14: "You can enter 100 characters."
  assert.equal(result.data.job_name_max, 100);
  assert.deepEqual(result.data.service_types.map((entry) => entry.value), [...JOB_SERVICE_TYPES]);
  assert.deepEqual(result.data.run_job_modes.map((entry) => entry.value), [...JOB_RUN_MODES]);
});

test("one row and the last-run dates each read their own route", async () => {
  const { calls, transport } = recorder([
    ["GET", "job-services/1/history", historyDocument],
    ["GET", "job-services/1", rowDocument],
  ]);
  const row = await readJobService(transport, context, 1);
  const history = await readJobServiceHistory(transport, context, 1);
  assert.equal(row.ok, true);
  assert.equal(history.ok, true);
  assert.deepEqual(calls.map((call) => call.path), [`${BASE}/1`, `${BASE}/1/history`]);
  if (!history.ok) return;
  assert.equal(history.data.last_run_status, null);
  assert.equal(history.data.next_run_at, "2026-12-25T12:00:00+00:00");
  assert.equal(history.data.application_user_login, "eng-admin");
  assert.equal(history.data.log_to_file, true);
});

test("a job number the dialog cannot show is refused before the request", async () => {
  const { calls, transport } = recorder([["GET", "job-services", rowDocument]]);
  const result = await readJobService(transport, context, 0);
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "INVALID_JOB_SERVICE_NUM");
  assert.deepEqual(calls, []);
});

test("the projects browse reads the register the shell uses, in the project kind the wire takes", async () => {
  const { calls, transport } = recorder([["GET", "/api/projects", projectsDocument]]);
  const list = await listJobServiceTargets(transport, context);
  assert.equal(list.readFailed, false);
  assert.equal(list.errorCode, null);
  assert.deepEqual(calls.map((call) => call.path), ["/api/projects"]);
  assert.deepEqual(list.targets, [
    { kind: "project", node_id: "P-JOB", label: "Bridge Package" },
  ]);
});

test("a register that could not be read is reported as a failure, never as an empty EPS", async () => {
  const transport = {
    get: async () => ({
      error: { available_actions: [], code: "AUTHORIZATION_DENIED", message_key: "error.authorization.denied", retryable: false },
      ok: false,
    }),
  } as unknown as ApiTransport;
  const list = await listJobServiceTargets(transport, context);
  assert.equal(list.readFailed, true);
  assert.equal(list.errorCode, "AUTHORIZATION_DENIED");
  assert.deepEqual(list.targets, []);
});

test("a register document without its project rows is a refused read", async () => {
  const list = await listJobServiceTargets(minimalTransport({ projects: "P-JOB" }), context);
  assert.equal(list.readFailed, true);
  assert.equal(list.errorCode, "INVALID_JOB_SERVICES_RESPONSE");
});

// --------------------------------------------------------------------------- the wire is one order

test("a document from another contract version stops at the client", async () => {
  const drifted = JSON.parse(JSON.stringify(listOneDocument)) as Record<string, unknown>;
  drifted.contract_version = "p6-job-services.v0";
  const result = await listJobServices(minimalTransport(drifted), context);
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "INVALID_JOB_SERVICES_RESPONSE");
});

test("a row whose own target list or lock flag is missing is refused, not painted", async () => {
  for (const drop of ["targets", "type_locked", "revision", "service_type_label"]) {
    const broken = JSON.parse(JSON.stringify(rowDocument)) as Record<string, unknown>;
    delete broken[drop];
    const result = await readJobService(minimalTransport(broken), context, 1);
    assert.equal(result.ok, false, drop);
    assert.equal(result.error?.code, "INVALID_JOB_SERVICES_RESPONSE", drop);
  }
});

test("a run receipt whose counts do not add to its own results is refused", async () => {
  const broken = JSON.parse(JSON.stringify(runDueDocument)) as Record<string, unknown>;
  broken.ran = 1;
  const result = await runDueJobServices(minimalTransport(broken), context);
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "INVALID_JOB_SERVICES_RESPONSE");
});

// --------------------------------------------------------------------------- Ch.14's two rules

test("Ch.14's Service Type cell locks on the server's own flag", async () => {
  assert.equal(jobServiceTypeIsLocked(okRow()), false);
  assert.equal(jobServiceTypeIsLocked(assignDocument as unknown as JobServiceRow), true);
});

test("each Ch.14 '(For … only)' option field belongs to the service type that prints it", () => {
  assert.deepEqual(jobServiceVisibleOptionFields("export"), ["export_to"]);
  assert.deepEqual(jobServiceVisibleOptionFields("batch_reports"), ["batch_report_id", "send_report_to"]);
  // Default Project is the field Ch.14 narrows to Schedule and Ch.11 reaches inside Apply Actuals.
  assert.deepEqual(jobServiceVisibleOptionFields("apply_actuals"), ["new_data_date", "default_project_id"]);
  assert.deepEqual(jobServiceVisibleOptionFields("schedule"), ["default_project_id"]);
  // Summarize has no "(For … only)" field in the box, so the tab offers its list and nothing else.
  assert.deepEqual(jobServiceVisibleOptionFields("summarize"), []);
});

test("the cadence cells follow the Run Job choice, including the chained one", () => {
  assert.deepEqual(jobServiceCadenceFields("every_week"), ["weekday", "run_time", "timezone"]);
  assert.deepEqual(jobServiceCadenceFields("every_two_weeks"), ["weekday", "run_time", "timezone"]);
  assert.deepEqual(jobServiceCadenceFields("every_month"), ["day_of_month", "run_time", "timezone"]);
  assert.deepEqual(jobServiceCadenceFields("after_previous_job"), ["after_job_num"]);
});

test("the window names the missing cell before it sends, in Ch.11's order", () => {
  const catalogue = okCatalogue();
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "   ", service_type: "schedule", run_job: "every_week", weekday: 4 }, catalogue),
    ["JOB_SERVICE_NAME_REQUIRED"],
  );
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "x".repeat(101), service_type: "schedule", run_job: "every_week", weekday: 4 }, catalogue),
    ["JOB_SERVICE_NAME_TOO_LONG"],
  );
  // The client names every cell it can see missing; the server answers this same Add with
  // INVALID_JOB_SERVICE_TYPE alone because it validates in Ch.11's order (dump key bad_type).
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "Anything", service_type: "invoice" as never }, catalogue),
    ["INVALID_JOB_SERVICE_TYPE", "INVALID_JOB_SERVICE_WEEKDAY"],
  );
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "Anything", service_type: "invoice" as never, weekday: 4 }, catalogue),
    ["INVALID_JOB_SERVICE_TYPE"],
  );
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "Anything", service_type: "summarize", run_job: "every_month" }, catalogue),
    ["INVALID_JOB_SERVICE_DAY"],
  );
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "Anything", service_type: "summarize", run_job: "every_week" }, catalogue),
    ["INVALID_JOB_SERVICE_WEEKDAY"],
  );
  assert.deepEqual(
    jobServiceAddRefusals({ job_name: "Anything", service_type: "summarize", run_job: "after_previous_job" }, catalogue),
    ["JOB_SERVICE_AFTER_JOB_REQUIRED"],
  );
  assert.deepEqual(
    jobServiceAddRefusals(
      { job_name: "Anything", service_type: "summarize", run_job: "every_week", weekday: 1, log_to_file: true, log_path: "  " },
      catalogue,
    ),
    ["JOB_SERVICE_LOG_PATH_REQUIRED"],
  );
  // Ch.11's own procedure, complete: nothing to refuse.
  assert.deepEqual(jobServiceAddRefusals({ job_name: "Anything", service_type: "summarize", run_job: "every_week", weekday: 1 }, catalogue), []);
});

test("the last run's success is the row's message, not a word chosen here", () => {
  assert.equal(jobServiceLastRunIsSuccess(okRow()), false);
  const ran = { ...rowDocument, last_run_status: "OK" } as unknown as JobServiceRow;
  assert.equal(jobServiceLastRunIsSuccess(ran), true);
  const refused = { ...rowDocument, last_run_status: "refused" } as unknown as JobServiceRow;
  assert.equal(jobServiceLastRunIsSuccess(refused), false);
});

// --------------------------------------------------------------------------- the writes

test("Add posts Ch.11's body and nothing the operator did not choose", async () => {
  const { calls, transport } = recorder([["POST", "job-services", addDocument]]);
  const result = await addJobService(transport, context, {
    job_name: "Weekly schedule for the deck crew",
    service_type: "schedule",
    run_job: "every_week",
    weekday: 4,
  });
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path]), [["POST", BASE]]);
  assert.deepEqual(calls[0]?.body, {
    job_name: "Weekly schedule for the deck crew",
    run_job: "every_week",
    service_type: "schedule",
    weekday: 4,
  });
  if (!result.ok) return;
  assert.equal(result.data.revision, 1);
  assert.equal(result.data.next_run_at, "2026-12-25T12:00:00+00:00");
});

test("the edit body is the server's own editable table, trimmed and free of invented cells", () => {
  const body = jobServiceChangesBody({
    job_name: "  Renamed  ",
    float: "invented",
    targets: [{ kind: "project", node_id: "P-JOB" }],
    run_time: "07:00",
    timezone: "UTC",
  });
  // `targets` belongs to the Job Options write and `float` belongs to no product at all.
  assert.deepEqual(body, { job_name: "Renamed", run_time: "07:00", timezone: "UTC" });
  assert.ok(JOB_SERVICE_EDITABLE_FIELDS.includes("timezone_name"));
  assert.ok(!JOB_SERVICE_EDITABLE_FIELDS.includes("targets"));
  assert.ok(!JOB_SERVICE_EDITABLE_FIELDS.includes("revision"));
});

test("edit sends the changes against the revision it read", async () => {
  const { calls, transport } = recorder([["PATCH", "job-services/1", editDocument]]);
  const result = await editJobService(
    transport,
    context,
    1,
    { run_job: "every_month", weekday: null, day_of_month: 15 },
    1,
  );
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path]), [["PATCH", `${BASE}/1`]]);
  assert.deepEqual(calls[0]?.body, {
    changes: { day_of_month: 15, run_job: "every_month", weekday: null },
    revision: 1,
  });
  if (!result.ok) return;
  // The server re-ran the schedule; the client copied its date through.
  assert.equal(result.data.revision, 2);
  assert.equal(result.data.next_run_at, "2027-01-15T12:00:00+00:00");
  assert.equal(result.data.run_job_label, "Every month");
});

test("an edit that changes no known cell, an unusable number, or a missing verb is refused locally", async () => {
  const { calls, transport } = recorder([["PATCH", "job-services/1", editDocument]]);
  assert.equal(refusal(await editJobService(transport, context, 1, { float: "x" }, 1)).code, "JOB_SERVICE_NO_CHANGES");
  assert.equal(refusal(await editJobService(transport, context, 0, { job_name: "x" }, 1)).code, "INVALID_JOB_SERVICE_NUM");
  assert.equal(refusal(await editJobService(transport, context, 1, { job_name: "x" }, 0)).code, "INVALID_JOB_SERVICE_REVISION");
  const noPatch = { get: async () => ({ data: {}, ok: true }), post: async () => ({ data: {}, ok: true }) } as unknown as ApiTransport;
  assert.equal(refusal(await editJobService(noPatch, context, 1, { job_name: "x" }, 1)).code, "JOB_SERVICES_PATCH_UNSUPPORTED");
  assert.deepEqual(calls, []);
});

test("assign sends only what moved on the Job Options tab", async () => {
  const { calls, transport } = recorder([["POST", "assign", assignDocument]]);
  const stored = [] as const;
  const wanted = [{ kind: "project", node_id: "P-JOB" }] as const;
  const result = await assignJobServiceTargets(transport, context, 1, stored, wanted, 2);
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path]), [["POST", `${BASE}/1/assign`]]);
  assert.deepEqual(calls[0]?.body, {
    add: [{ kind: "project", node_id: "P-JOB" }],
    remove: [],
    revision: 2,
  });
  if (!result.ok) return;
  assert.equal(result.data.type_locked, true);
  assert.deepEqual(result.data.targets, [{ kind: "project", node_id: "P-JOB" }]);
});

test("an assignment that leaves the list as it found it never reaches the register", async () => {
  const { calls, transport } = recorder([["POST", "assign", assignDocument]]);
  const stored = [{ kind: "project", node_id: "P-JOB" }] as const;
  const result = await assignJobServiceTargets(
    transport,
    context,
    1,
    stored,
    [{ kind: "project", node_id: "P-JOB" }, { kind: "project", node_id: "P-JOB" }],
    3,
  );
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "JOB_SERVICE_NO_CHANGES");
  assert.deepEqual(calls, []);
});

test("the assign body drops blank and duplicated rows before the server sees them", () => {
  assert.deepEqual(
    jobServiceTargetsBody([
      { kind: "project", node_id: " P-JOB " },
      { kind: "project", node_id: "P-JOB" },
      { kind: "eps", node_id: "  " },
      { kind: "unknown" as never, node_id: "X" },
    ]),
    [{ kind: "project", node_id: "P-JOB" }, { kind: "project", node_id: "X" }],
  );
});

test("Delete removes the selected job service and reads its receipt", async () => {
  const { calls, transport } = recorder([["DELETE", "job-services/2", deleteDocument]]);
  const result = await deleteJobService(transport, context, 2, 1);
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path]), [["DELETE", `${BASE}/2`]]);
  assert.deepEqual(calls[0]?.body, { revision: 1 });
  if (!result.ok) return;
  assert.equal(result.data.deleted, 2);
  // An omitted revision is an omitted key: the register deletes without checking one.
  const bare = await deleteJobService(minimalTransport(deleteDocument), context, 2);
  assert.equal(bare.ok, true);
  const noDelete = { get: async () => ({ data: {}, ok: true }), post: async () => ({ data: {}, ok: true }) } as unknown as ApiTransport;
  assert.equal(refusal(await deleteJobService(noDelete, context, 2)).code, "JOB_SERVICES_DELETE_UNSUPPORTED");
});

test("the server's tick reports each job it ran, and what the run said", async () => {
  const { calls, transport } = recorder([["POST", "run-due", runDueDocument]]);
  const result = await runDueJobServices(transport, context);
  assert.equal(result.ok, true);
  assert.deepEqual(calls.map((call) => [call.method, call.path, call.body]), [["POST", `${BASE}/run-due`, {}]]);
  if (!result.ok) return;
  assert.deepEqual(
    { checked: result.data.checked, ran: result.data.ran, refused: result.data.refused },
    { checked: 1, ran: 0, refused: 1 },
  );
  const only = result.data.results[0];
  assert.equal(only?.state, "refused");
  assert.equal(only?.detail, "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED");
  assert.deepEqual(only?.projects, ["P-JOB"]);
  // The row the tick left behind: Last Run moved, Next Run kept its slot, Revision bumped.
  assert.equal(only?.record.last_run_status, "refused");
  assert.equal(only?.record.last_run_at, "2026-12-19T09:00:00+00:00");
  assert.equal(only?.record.next_run_at, "2027-01-15T12:00:00+00:00");
  assert.equal(only?.record.revision, 4);
});

test("a tick with nothing due is a receipt, not a refusal", async () => {
  const result = await runDueJobServices(minimalTransport(runDueIdleDocument), context);
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.checked, 0);
  assert.deepEqual(result.data.results, []);
});

// --------------------------------------------------------------------------- refusals

test("a server refusal keeps its code, its message key and its named detail", async () => {
  const result = await editJobService(refusalTransport(staleEditRefusal), context, 1, { job_name: "Renamed" }, 1);
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "JOB_SERVICE_STALE_REVISION");
  assert.equal(result.error?.message_key, "error.job_services.stale_revision");
  assert.equal(result.error?.retryable, false);
  assert.equal(jobServiceErrorDetails(result.error ?? ({} as never)).reason, "3");
});

test("the boundary's refusals arrive with the privilege Ch.12 named, not a reworded one", async () => {
  const denied = await addJobService(refusalTransport(privilegeDeniedRefusal), context, {
    job_name: "Blocked",
    service_type: "schedule",
  });
  assert.equal(denied.ok, false);
  const details = jobServiceErrorDetails(denied.error ?? ({} as never));
  assert.equal(denied.error?.code, "PRIVILEGE_DENIED");
  assert.equal(details.privilege, "global.administer_job_services");
  assert.equal(details.privilege_label, "Administer Job Services");
  assert.equal(details.v26_page, 485);
  assert.equal(details.reason, "profile-denied");
  // A second refusal reads no details at all, so the helper gives an object rather than throwing.
  assert.deepEqual(jobServiceErrorDetails({ available_actions: [], code: "X", message_key: "y", retryable: false }), {});
});

test("the Module Access matrix answers before the dictionary is read", async () => {
  const result = await listJobServices(refusalTransport(moduleDeniedRefusal), context);
  assert.equal(result.ok, false);
  assert.equal(result.error?.code, "MODULE_ACCESS_DENIED");
  assert.equal(jobServiceErrorDetails(result.error ?? ({} as never)).module, "engineering");
});

test("no refusal the boundary answered is reworded on its way to the window", async () => {
  const legs: ReadonlyArray<{
    readonly call: (transport: ApiTransport) => Promise<ApiResult<unknown>>;
    readonly envelope: { readonly code: string; readonly message_key: string };
    readonly label: string;
  }> = [
    {
      // The client filters a cell Ch.14 never prints out of the body it sends, so this row of the table is
      // about the answer: when the boundary still refuses, its code is what the window shows.
      call: (transport) => editJobService(transport, context, 1, { float: "no", job_name: "Renamed" }, 3),
      envelope: unknownFieldRefusal,
      label: "a refusal the client could not have predicted",
    },
    {
      call: (transport) => editJobService(transport, context, 1, { service_type: "export" }, 3),
      envelope: lockedTypeRefusal,
      label: "Ch.14's Service Type lock",
    },
    {
      call: (transport) => editJobService(transport, context, 1, { log_path: "  " }, 3),
      envelope: logPathRefusal,
      label: "Log to File with no path",
    },
    {
      // A diff the client considers real, answered by the register's own refusal. An assignment that moves
      // nothing is caught before the request; that leg is the one above.
      call: (transport) => assignJobServiceTargets(transport, context, 1, [], [{ kind: "project", node_id: "P-JOB" }], 3),
      envelope: noChangesRefusal,
      label: "an assignment the register refused",
    },
    {
      call: (transport) => addJobService(transport, context, { job_name: "   ", service_type: "schedule", weekday: 4 }),
      envelope: nameRequiredRefusal,
      label: "Ch.11's Job Name",
    },
    {
      call: (transport) => addJobService(transport, context, { job_name: "Anything", service_type: "invoice" as never, weekday: 4 }),
      envelope: badTypeRefusal,
      label: "a Service Type outside the five",
    },
    {
      call: (transport) => readJobService(transport, context, 77),
      envelope: missingRowRefusal,
      label: "a Job # the register does not hold",
    },
  ];
  for (const leg of legs) {
    const result = await leg.call(refusalTransport(leg.envelope));
    assert.equal(result.ok, false, leg.label);
    if (result.ok) return;
    assert.equal(result.error.code, leg.envelope.code, leg.label);
    assert.equal(result.error.message_key, leg.envelope.message_key, leg.label);
  }
});

test("the refusals arrived on the statuses the client's own docstring names", () => {
  // 409 is a state the operator can change, 400 a malformed body, 404/405 the routes, 403 the boundary.
  // Every figure here is the composed application's answer recorded by the dump script.
  assert.deepEqual([staleEditRefusalStatus, lockedTypeRefusalStatus, logPathRefusalStatus], [409, 409, 409]);
  assert.deepEqual(
    [unknownFieldRefusalStatus, noChangesRefusalStatus, nameRequiredRefusalStatus, badTypeRefusalStatus, badNumRefusalStatus],
    [400, 400, 400, 400, 400],
  );
  assert.deepEqual([missingRowRefusalStatus, reservedReadRefusalStatus], [404, 405]);
  assert.deepEqual([privilegeDeniedRefusalStatus, moduleDeniedRefusalStatus], [403, 403]);
});

test("the window's own labels for a recorded run refusal name the corpus sentence", () => {
  assert.equal(
    jobServiceRunRefusalMeaning("JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"),
    "The Job Service Server component is not installed in this deployment (Ch.11 note).",
  );
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_NO_TARGETS") ?? "", /Ch\.11 step 7/);
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_BATCH_REPORT_REQUIRED") ?? "", /Batch Report/);
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_EXPORT_TARGET_REQUIRED") ?? "", /Export To/);
  // What the composed executor records now that legs run: a type with no reachable engine is named in
  // Ch.14's own words, and an unauthenticated tick says so rather than showing a generic failure.
  assert.match(
    jobServiceRunRefusalMeaning("JOB_SERVICE_ENGINE_UNAVAILABLE:batch_reports") ?? "",
    /Batch Reports.*Ch\.11 note/s,
  );
  assert.match(
    jobServiceRunRefusalMeaning("JOB_SERVICE_ENGINE_UNAVAILABLE:apply_actuals") ?? "",
    /Apply Actuals/,
    "a mounted family must not be reported through the slug the register stores",
  );
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_LEG_SESSION_REQUIRED") ?? "", /Ch\.14/);
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_LEG_ROUTE_UNAVAILABLE") ?? "", /does not serve/);
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_LOG_SINK_UNSET") ?? "", /job log root/);
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_LOG_PATH_ESCAPE") ?? "", /outside the deployment/);
  // The prefix arm must not swallow the bare code it also matches.
  assert.match(jobServiceRunRefusalMeaning("JOB_SERVICE_ENGINE_UNAVAILABLE") ?? "", /this service type/);
  // An unlisted reason is passed through: inventing a sentence for a code nobody printed is worse.
  assert.equal(jobServiceRunRefusalMeaning("JOB_SERVICE_SOMETHING_ELSE"), "JOB_SERVICE_SOMETHING_ELSE");
  assert.equal(jobServiceRunRefusalMeaning(""), null);
});

test("every service type the catalogue offers has the words Ch.14 prints for it", () => {
  // The refusal table reads this map, so a slug added to JOB_SERVICE_TYPES without its label would
  // show an operator a snake_case identifier in Last Run Detail.
  assert.deepEqual(JOB_SERVICE_TYPES.map((type) => JOB_SERVICE_TYPE_WORDS[type] ?? ""), [
    "Apply Actuals",
    "Batch Reports",
    "Export",
    "Schedule",
    "Summarize",
  ]);
  assert.deepEqual(Object.keys(JOB_SERVICE_TYPE_WORDS), [...JOB_SERVICE_TYPES]);
});

// --------------------------------------------------------------------------- the path

test("the path follows the server's namespace and quotes what it interpolates", () => {
  assert.equal(BASE, "/api/projects/P-JOB/p6/job-services");
  assert.equal(jobServicesPath(context, "catalogue"), `${BASE}/catalogue`);
  assert.equal(jobServicesPath({ ...context, project_id: "P 1/2" }), "/api/projects/P%201%2F2/p6/job-services");
  assert.equal(jobServicesPath(context, "1/history"), `${BASE}/1/history`);
});

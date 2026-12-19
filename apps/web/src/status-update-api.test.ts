/**
 * The Status Updates client against the documents the Python router really answers.
 *
 * Every fixture below was captured from the composed application by
 * apps/web/e2e-tmp/dump_status_update_wire.py, which drives the same harness
 * tests/test_status_update_routes.py measures, so a wire change on either side is a red test on the
 * other rather than a silent one. What this file judges is the part only the client owns: that the
 * window sends the query and bodies the router reads, that a card in one of Ch.14's three views is
 * grouped by the server rather than re-grouped here, that a receipt which names no write is not
 * reported as one, and that a document which is not this contract stops here instead of painting an
 * empty dialog.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  STATUS_UPDATE_API_VERSION,
  approveStatusUpdates,
  holdStatusUpdates,
  listStatusUpdateCards,
  listStatusUpdateProjects,
  overrideStatusUpdates,
  overrideValuesBody,
  postStatusUpdateDiscussion,
  readStatusUpdateCatalogue,
  readStatusUpdateDetails,
  readStatusUpdateDiscussion,
  readStatusUpdateReviewers,
  readStatusUpdateWindow,
  rejectStatusUpdates,
  removeStatusUpdateHold,
  sendStatusUpdateEmail,
  statusUpdateActionIsAvailable,
  statusUpdateAllCardIds,
  statusUpdateBatchOutcome,
  statusUpdateButtonViewRule,
  statusUpdateCardsQuery,
  statusUpdateChangeFields,
  statusUpdateDiscussionQuery,
  statusUpdatePath,
  statusUpdateProposedValue,
  type StatusUpdateBatch,
  type StatusUpdateReceipt,
  submitStatusUpdate,
  trimProposed,
} from "./status-update-api.js";

const context: ProjectContext = { tenant_id: "T1", project_id: "P1", revision: 4 };
const BASE = statusUpdatePath(context);
const PRIVILEGE = "project.add_edit_activities_except_relationships";

// POST /approve, the one card whose write really applied — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const approveAppliedDocument = {
 "action": "approve",
 "applied": 1,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "activity_id": "A-1",
   "activity_name": "A-1 name",
   "applied": true,
   "applied_at": "2026-12-21T04:00:00+00:00",
   "applied_revision": 2,
   "approval_rule": "any",
   "awaiting_reviewer_ids": [],
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": null,
     "proposed": "55",
     "rejection_reason": ""
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "",
   "hold_reason": "",
   "notify_submitter": false,
   "overridden_at": "",
   "project_id": "P1",
   "rejected_at": "",
   "rejection_comments": "",
   "required_reviewer_ids": [
    "rev-1"
   ],
   "resource_id": "R-1",
   "reviewer_ids": [
    "rev-1"
   ],
   "state": "approved",
   "submitted_at": "2026-12-21T02:00:00+00:00",
   "submitted_user": "rev-1",
   "update_id": "TDSU-A-1-3",
   "wbs_id": "W1",
   "write": {
    "fields_tracked": 2,
    "record_revision": 2
   }
  }
 ],
 "refused": 0,
 "result": "approve",
 "selected": 1
};

// POST /approve for two cards the engine will not take — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const approveRefusedDocument = {
 "action": "approve",
 "applied": 0,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "action": "approve",
   "detail": {
    "action": "approve",
    "state": "rejected",
    "update_id": "TDSU-A-1"
   },
   "error": "STATE_NOT_ALLOWED",
   "result": "refused",
   "update_id": "TDSU-A-1"
  },
  {
   "action": "approve",
   "detail": {
    "action": "approve",
    "state": "rejected",
    "update_id": "TDSU-A-2"
   },
   "error": "STATE_NOT_ALLOWED",
   "result": "refused",
   "update_id": "TDSU-A-2"
  }
 ],
 "refused": 2,
 "result": "approve",
 "selected": 2
};

// GET /p6/status-update/cards?state=held&group_by=project — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsHeldDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 1,
  "pending": 1,
  "rejected": 0
 },
 "group_by": "project",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "2026-12-20T05:00:00+00:00",
     "hold_reason": "awaiting the survey",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "held",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    }
   ],
   "count": 1,
   "key": "P1",
   "label": "P1"
  }
 ],
 "state": "held",
 "total": 1
};

// GET /p6/status-update/cards?state=pending&group_by=project after the applied write moved the activity — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsPendingDriftDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 2,
  "rejected": 2
 },
 "group_by": "project",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-08",
       "old": "2026-12-05",
       "override": null,
       "proposed": "2026-12-08",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "70",
       "old": "55.0",
       "override": null,
       "proposed": "70",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [
      "percent_complete"
     ],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": true,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1"
     ],
     "state": "pending",
     "submitted_at": "2026-12-21T11:00:00+00:00",
     "submitted_user": "rev-1",
     "update_id": "TDSU-A-1-4",
     "wbs_id": "W1"
    },
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [
      "actual_start",
      "percent_complete"
     ],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": true,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1"
     ],
     "state": "pending",
     "submitted_at": "2026-12-20T22:00:00+00:00",
     "submitted_user": "rev-1",
     "update_id": "TDSU-A-1-2",
     "wbs_id": "W1"
    }
   ],
   "count": 2,
   "key": "P1",
   "label": "P1"
  }
 ],
 "state": "pending",
 "total": 2
};

// GET /p6/status-update/cards?state=pending&group_by=project, after one card drifted — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsPendingProjectDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 2,
  "rejected": 0
 },
 "group_by": "project",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    },
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T13:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-1",
     "wbs_id": "W1"
    }
   ],
   "count": 2,
   "key": "P1",
   "label": "P1"
  }
 ],
 "state": "pending",
 "total": 2
};

// GET /p6/status-update/cards?state=pending&group_by=resource — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsPendingResourceDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 2,
  "rejected": 0
 },
 "group_by": "resource",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T13:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-1",
     "wbs_id": "W1"
    }
   ],
   "count": 1,
   "key": "R-1",
   "label": "R-1"
  },
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    }
   ],
   "count": 1,
   "key": "R-2",
   "label": "R-2"
  }
 ],
 "state": "pending",
 "total": 2
};

// GET /p6/status-update/cards?state=pending&group_by=review — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsPendingReviewDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 2,
  "rejected": 0
 },
 "group_by": "review",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    },
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T13:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-1",
     "wbs_id": "W1"
    }
   ],
   "count": 2,
   "key": "review_required",
   "label": "Review Required"
  }
 ],
 "state": "pending",
 "total": 2
};

// GET /p6/status-update/cards?state=rejected — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsRejectedDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 0,
  "rejected": 2
 },
 "group_by": "project",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": "physical progress says otherwise"
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "awaiting the survey",
     "notify_submitter": true,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "2026-12-20T13:00:00+00:00",
     "rejection_comments": "not supported by the site report",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "rejected",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    },
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": "47.5",
       "proposed": "47.5",
       "rejection_reason": "physical progress says otherwise"
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": true,
     "outdated": false,
     "overridden_at": "2026-12-20T10:00:00+00:00",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "2026-12-20T12:00:00+00:00",
     "rejection_comments": "not supported by the site report",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "rejected",
     "submitted_at": "2026-12-19T13:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-1",
     "wbs_id": "W1"
    }
   ],
   "count": 2,
   "key": "P1",
   "label": "P1"
  }
 ],
 "state": "rejected",
 "total": 2
};

// GET /p6/status-update/cards (no state, so every view's cards in one answer) — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const cardsUnfilteredDocument = {
 "contract_version": "p6-status-update.v1",
 "counts": {
  "held": 0,
  "pending": 2,
  "rejected": 0
 },
 "group_by": "project",
 "groups": [
  {
   "cards": [
    {
     "activity_exists": true,
     "activity_id": "A-2",
     "activity_name": "A-2 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "all",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1",
      "rev-2"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "resource_id": "R-2",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T15:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-2",
     "wbs_id": "W2"
    },
    {
     "activity_exists": true,
     "activity_id": "A-1",
     "activity_name": "A-1 name",
     "activity_status": "Not Started",
     "applied_at": "",
     "applied_revision": null,
     "approval_rule": "any",
     "approved_by": [],
     "changes": [
      {
       "field": "actual_start",
       "label": "Actual Start",
       "new": "2026-12-05",
       "old": null,
       "override": null,
       "proposed": "2026-12-05",
       "rejection_reason": ""
      },
      {
       "field": "percent_complete",
       "label": "Percent Complete",
       "new": "55",
       "old": "10.0",
       "override": null,
       "proposed": "55",
       "rejection_reason": ""
      }
     ],
     "contract_version": "p6-status-update.v1",
     "drifted_fields": [],
     "held_at": "",
     "hold_reason": "",
     "notify_submitter": false,
     "outdated": false,
     "overridden_at": "",
     "pending_reviewers": [
      "rev-1"
     ],
     "project_id": "P1",
     "rejected_at": "",
     "rejection_comments": "",
     "required_reviewer_ids": [
      "rev-1"
     ],
     "resource_id": "R-1",
     "reviewer_ids": [
      "rev-1",
      "rev-2"
     ],
     "state": "pending",
     "submitted_at": "2026-12-19T13:00:00+00:00",
     "submitted_user": "team-1",
     "update_id": "TDSU-A-1",
     "wbs_id": "W1"
    }
   ],
   "count": 2,
   "key": "P1",
   "label": "P1"
  }
 ],
 "state": null,
 "total": 2
};

// GET /p6/status-update/catalogue — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const catalogueEnDocument = {
 "actions": [
  {
   "id": "approve",
   "label": "Approve"
  },
  {
   "id": "reject",
   "label": "Reject"
  },
  {
   "id": "hold",
   "label": "Hold"
  },
  {
   "id": "remove_hold",
   "label": "Remove Hold"
  },
  {
   "id": "override",
   "label": "Override"
  }
 ],
 "contract_version": "p6-status-update.v1",
 "fields": [
  {
   "field": "actual_start",
   "label": "Actual Start"
  },
  {
   "field": "actual_finish",
   "label": "Actual Finish"
  },
  {
   "field": "percent_complete",
   "label": "Percent Complete"
  },
  {
   "field": "remaining_duration",
   "label": "Remaining Duration"
  },
  {
   "field": "remaining_start",
   "label": "Remaining Start"
  },
  {
   "field": "expected_finish",
   "label": "Expected Finish"
  },
  {
   "field": "suspend_date",
   "label": "Suspend Date"
  },
  {
   "field": "resume_date",
   "label": "Resume Date"
  },
  {
   "field": "status",
   "label": "Activity Status"
  },
  {
   "field": "status_code",
   "label": "Status Code"
  }
 ],
 "filters": [
  {
   "id": "pending",
   "label": "Pending"
  },
  {
   "id": "held",
   "label": "Held"
  },
  {
   "id": "rejected",
   "label": "Rejected"
  }
 ],
 "groups": [
  {
   "id": "project",
   "label": "Projects"
  },
  {
   "id": "resource",
   "label": "Resources"
  },
  {
   "id": "review",
   "label": "Review"
  }
 ],
 "locale": "en",
 "states": [
  {
   "id": "pending",
   "label": "Pending"
  },
  {
   "id": "held",
   "label": "Held"
  },
  {
   "id": "rejected",
   "label": "Rejected"
  },
  {
   "id": "approved",
   "label": "Approved"
  }
 ],
 "title": "Status Updates"
};

// GET /p6/status-update/catalogue?locale=fa — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const catalogueFaDocument = {
 "actions": [
  {
   "id": "approve",
   "label": "تأیید"
  },
  {
   "id": "reject",
   "label": "رد"
  },
  {
   "id": "hold",
   "label": "نگه‌داشت"
  },
  {
   "id": "remove_hold",
   "label": "برداشتن نگه‌داشت"
  },
  {
   "id": "override",
   "label": "بازنویسی"
  }
 ],
 "contract_version": "p6-status-update.v1",
 "fields": [
  {
   "field": "actual_start",
   "label": "Actual Start"
  },
  {
   "field": "actual_finish",
   "label": "Actual Finish"
  },
  {
   "field": "percent_complete",
   "label": "Percent Complete"
  },
  {
   "field": "remaining_duration",
   "label": "Remaining Duration"
  },
  {
   "field": "remaining_start",
   "label": "Remaining Start"
  },
  {
   "field": "expected_finish",
   "label": "Expected Finish"
  },
  {
   "field": "suspend_date",
   "label": "Suspend Date"
  },
  {
   "field": "resume_date",
   "label": "Resume Date"
  },
  {
   "field": "status",
   "label": "Activity Status"
  },
  {
   "field": "status_code",
   "label": "Status Code"
  }
 ],
 "filters": [
  {
   "id": "pending",
   "label": "در انتظار"
  },
  {
   "id": "held",
   "label": "در نگه‌داشت"
  },
  {
   "id": "rejected",
   "label": "رد شده"
  }
 ],
 "groups": [
  {
   "id": "project",
   "label": "پروژه‌ها"
  },
  {
   "id": "resource",
   "label": "منابع"
  },
  {
   "id": "review",
   "label": "بررسی"
  }
 ],
 "locale": "fa",
 "states": [
  {
   "id": "pending",
   "label": "در انتظار"
  },
  {
   "id": "held",
   "label": "در نگه‌داشت"
  },
  {
   "id": "rejected",
   "label": "رد شده"
  },
  {
   "id": "approved",
   "label": "تأیید شده"
  }
 ],
 "title": "بروزرسانی‌های وضعیت"
};

// GET /p6/status-update/TDSU-A-1 (More…, a pending card) — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const detailsDocument = {
 "activity_codes": [],
 "activity_id": "A-1",
 "activity_name": "A-1 name",
 "applied_date": "",
 "codes_from": "code-assignments",
 "contract_version": "p6-status-update.v1",
 "drifted_fields": [],
 "held_date": "",
 "held_date_available": false,
 "outdated": false,
 "overridden_date": "",
 "project": "Tower Phase 1",
 "rejected_date": "",
 "rejected_date_available": false,
 "submitted_date": "2026-12-19T13:00:00+00:00",
 "submitted_user": "team-1",
 "udf_values": [],
 "udfs_from": "udf-values",
 "update_id": "TDSU-A-1",
 "wbs": "W1"
};

// GET /<id> for a card whose write was applied — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const detailsAppliedDocument = {
 "activity_codes": [],
 "activity_id": "A-1",
 "activity_name": "A-1 name",
 "applied_date": "2026-12-21T04:00:00+00:00",
 "codes_from": "code-assignments",
 "contract_version": "p6-status-update.v1",
 "drifted_fields": [],
 "held_date": "",
 "held_date_available": false,
 "outdated": false,
 "overridden_date": "",
 "project": "Tower Phase 1",
 "rejected_date": "",
 "rejected_date_available": false,
 "submitted_date": "2026-12-21T02:00:00+00:00",
 "submitted_user": "rev-1",
 "udf_values": [],
 "udfs_from": "udf-values",
 "update_id": "TDSU-A-1-3",
 "wbs": "W1"
};

// GET /<id> after the activity moved away from the card's Old column — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const detailsDriftDocument = {
 "activity_codes": [],
 "activity_id": "A-1",
 "activity_name": "A-1 name",
 "applied_date": "",
 "codes_from": "code-assignments",
 "contract_version": "p6-status-update.v1",
 "drifted_fields": [
  "percent_complete"
 ],
 "held_date": "",
 "held_date_available": false,
 "outdated": true,
 "overridden_date": "",
 "project": "Tower Phase 1",
 "rejected_date": "",
 "rejected_date_available": false,
 "submitted_date": "2026-12-21T11:00:00+00:00",
 "submitted_user": "rev-1",
 "udf_values": [],
 "udfs_from": "udf-values",
 "update_id": "TDSU-A-1-4",
 "wbs": "W1"
};

// GET /TDSU-A-1 after the reject stamped its dates and per-field reasons — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const detailsRejectedDocument = {
 "activity_codes": [],
 "activity_id": "A-1",
 "activity_name": "A-1 name",
 "applied_date": "",
 "codes_from": "code-assignments",
 "contract_version": "p6-status-update.v1",
 "drifted_fields": [],
 "held_date": "",
 "held_date_available": false,
 "outdated": false,
 "overridden_date": "2026-12-20T10:00:00+00:00",
 "project": "Tower Phase 1",
 "rejected_date": "2026-12-20T12:00:00+00:00",
 "rejected_date_available": true,
 "submitted_date": "2026-12-19T13:00:00+00:00",
 "submitted_user": "team-1",
 "udf_values": [],
 "udfs_from": "udf-values",
 "update_id": "TDSU-A-1",
 "wbs": "W1"
};

// GET /<id>/discussion?show=all&order=newest — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const discussionDocument = {
 "contract_version": "p6-status-update.v1",
 "entries": [
  {
   "author": "rev-2",
   "body": "Site report says 60.",
   "entry_id": "D-2",
   "posted_at": "2026-12-19T19:00:00+00:00"
  },
  {
   "author": "rev-1",
   "body": "Why 55?",
   "entry_id": "D-1",
   "posted_at": "2026-12-19T17:00:00+00:00"
  }
 ],
 "order": "newest",
 "show": "all",
 "update_id": "TDSU-A-1",
 "viewer": "rev-1"
};

// GET /<id>/discussion?show=sent&order=oldest — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const discussionAfterDocument = {
 "contract_version": "p6-status-update.v1",
 "entries": [
  {
   "author": "rev-1",
   "body": "restate please",
   "entry_id": "D-1",
   "posted_at": "2026-12-21T08:00:00+00:00"
  }
 ],
 "order": "oldest",
 "show": "sent",
 "update_id": "TDSU-A-1-3",
 "viewer": "rev-1"
};

// POST /<id>/discussion with a blank body — answered 400, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const discussionEmptyDocument = {
 "available_actions": [],
 "code": "EMPTY_DISCUSSION_ENTRY",
 "contract_version": "p6-status-update.v1",
 "message_key": "error.status_update.empty_discussion_entry",
 "retryable": false
};

// POST /<id>/discussion — answered 201, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const discussionPostDocument = {
 "contract_version": "p6-status-update.v1",
 "entry": {
  "author": "rev-1",
  "body": "restate please",
  "entry_id": "D-1",
  "posted_at": "2026-12-21T08:00:00+00:00"
 },
 "result": "posted"
};

// POST /<id>/email — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const emailDocument = {
 "contract_version": "p6-status-update.v1",
 "delivered": false,
 "recipients": [
  "team-1"
 ],
 "result": "recorded",
 "update_id": "TDSU-A-1"
};

// GET /cards?state=archived — answered 400, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const errBadFilterDocument = {
 "available_actions": [],
 "code": "INVALID_STATE",
 "contract_version": "p6-status-update.v1",
 "details": {
  "state": "archived"
 },
 "message_key": "error.status_update.invalid_state",
 "retryable": false
};

// GET /TDSU-NOPE — answered 404, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const errUnknownUpdateDocument = {
 "available_actions": [],
 "code": "UNKNOWN_UPDATE",
 "contract_version": "p6-status-update.v1",
 "details": {
  "update_id": "TDSU-NOPE"
 },
 "message_key": "error.status_update.unknown_update",
 "retryable": false
};

// POST /hold — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const holdDocument = {
 "action": "hold",
 "applied": 1,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "activity_id": "A-2",
   "activity_name": "A-2 name",
   "applied_at": "",
   "applied_revision": null,
   "approval_rule": "all",
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": null,
     "proposed": "55",
     "rejection_reason": ""
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "2026-12-20T05:00:00+00:00",
   "hold_reason": "awaiting the survey",
   "notify_submitter": false,
   "overridden_at": "",
   "project_id": "P1",
   "rejected_at": "",
   "rejection_comments": "",
   "required_reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "resource_id": "R-2",
   "reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "state": "held",
   "submitted_at": "2026-12-19T15:00:00+00:00",
   "submitted_user": "team-1",
   "update_id": "TDSU-A-2",
   "wbs_id": "W2"
  }
 ],
 "refused": 0,
 "result": "hold",
 "selected": 1
};

// POST /override — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const overrideDocument = {
 "action": "override",
 "applied": 1,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "activity_id": "A-1",
   "activity_name": "A-1 name",
   "applied_at": "",
   "applied_revision": null,
   "approval_rule": "any",
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": "47.5",
     "proposed": "47.5",
     "rejection_reason": ""
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "",
   "hold_reason": "",
   "notify_submitter": true,
   "overridden_at": "2026-12-20T10:00:00+00:00",
   "project_id": "P1",
   "rejected_at": "",
   "rejection_comments": "",
   "required_reviewer_ids": [
    "rev-1"
   ],
   "resource_id": "R-1",
   "reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "state": "pending",
   "submitted_at": "2026-12-19T13:00:00+00:00",
   "submitted_user": "team-1",
   "update_id": "TDSU-A-1",
   "wbs_id": "W1"
  }
 ],
 "refused": 0,
 "result": "override",
 "selected": 1
};

// GET /p6/status-update/projects — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const projectsDocument = {
 "contract_version": "p6-status-update.v1",
 "projects": [
  {
   "held": 0,
   "pending": 2,
   "project_id": "P1",
   "project_name": "Tower Phase 1",
   "rejected": 0,
   "searchable": "tower phase 1 p1",
   "total": 2
  }
 ]
};

// POST /reject — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const rejectedDocument = {
 "action": "reject",
 "applied": 2,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "activity_id": "A-1",
   "activity_name": "A-1 name",
   "applied_at": "",
   "applied_revision": null,
   "approval_rule": "any",
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": "47.5",
     "proposed": "47.5",
     "rejection_reason": "physical progress says otherwise"
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "",
   "hold_reason": "",
   "notify_submitter": true,
   "overridden_at": "2026-12-20T10:00:00+00:00",
   "project_id": "P1",
   "rejected_at": "2026-12-20T12:00:00+00:00",
   "rejection_comments": "not supported by the site report",
   "required_reviewer_ids": [
    "rev-1"
   ],
   "resource_id": "R-1",
   "reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "state": "rejected",
   "submitted_at": "2026-12-19T13:00:00+00:00",
   "submitted_user": "team-1",
   "update_id": "TDSU-A-1",
   "wbs_id": "W1"
  },
  {
   "activity_id": "A-2",
   "activity_name": "A-2 name",
   "applied_at": "",
   "applied_revision": null,
   "approval_rule": "all",
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": null,
     "proposed": "55",
     "rejection_reason": "physical progress says otherwise"
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "",
   "hold_reason": "awaiting the survey",
   "notify_submitter": true,
   "overridden_at": "",
   "project_id": "P1",
   "rejected_at": "2026-12-20T13:00:00+00:00",
   "rejection_comments": "not supported by the site report",
   "required_reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "resource_id": "R-2",
   "reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "state": "rejected",
   "submitted_at": "2026-12-19T15:00:00+00:00",
   "submitted_user": "team-1",
   "update_id": "TDSU-A-2",
   "wbs_id": "W2"
  }
 ],
 "refused": 0,
 "result": "reject",
 "selected": 2
};

// POST /remove-hold — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const removeHoldDocument = {
 "action": "remove_hold",
 "applied": 1,
 "contract_version": "p6-status-update.v1",
 "receipts": [
  {
   "activity_id": "A-2",
   "activity_name": "A-2 name",
   "applied_at": "",
   "applied_revision": null,
   "approval_rule": "all",
   "changes": [
    {
     "field": "actual_start",
     "label": "Actual Start",
     "new": "2026-12-05",
     "old": null,
     "override": null,
     "proposed": "2026-12-05",
     "rejection_reason": ""
    },
    {
     "field": "percent_complete",
     "label": "Percent Complete",
     "new": "55",
     "old": "10.0",
     "override": null,
     "proposed": "55",
     "rejection_reason": ""
    }
   ],
   "contract_version": "p6-status-update.v1",
   "held_at": "",
   "hold_reason": "awaiting the survey",
   "notify_submitter": false,
   "overridden_at": "",
   "project_id": "P1",
   "rejected_at": "",
   "rejection_comments": "",
   "required_reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "resource_id": "R-2",
   "reviewer_ids": [
    "rev-1",
    "rev-2"
   ],
   "state": "pending",
   "submitted_at": "2026-12-19T15:00:00+00:00",
   "submitted_user": "team-1",
   "update_id": "TDSU-A-2",
   "wbs_id": "W2"
  }
 ],
 "refused": 0,
 "result": "remove_hold",
 "selected": 1
};

// GET /<id>/reviewers — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const reviewersDocument = {
 "approval_rule": "any",
 "approved_by": [],
 "assigned_reviewer_ids": [
  "rev-1",
  "rev-2"
 ],
 "contract_version": "p6-status-update.v1",
 "pending_reviewer_ids": [
  "rev-1"
 ],
 "required_reviewer_ids": [
  "rev-1"
 ],
 "reviews": [],
 "rule_label": "Any one assigned reviewer can approve",
 "update_id": "TDSU-A-1"
};

// GET /<id>/reviewers once the required reviewer had approved — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const reviewersAppliedDocument = {
 "approval_rule": "any",
 "approved_by": [
  "rev-1"
 ],
 "assigned_reviewer_ids": [
  "rev-1"
 ],
 "contract_version": "p6-status-update.v1",
 "pending_reviewer_ids": [],
 "required_reviewer_ids": [
  "rev-1"
 ],
 "reviews": [
  {
   "acted_at": "2026-12-21T04:00:00+00:00",
   "action": "approve",
   "detail": {},
   "reviewer_id": "rev-1",
   "update_id": "TDSU-A-1-3"
  }
 ],
 "rule_label": "Any one assigned reviewer can approve",
 "update_id": "TDSU-A-1-3"
};

// POST /submit — answered 201, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const submitDocument = {
 "contract_version": "p6-status-update.v1",
 "result": "submitted",
 "update": {
  "activity_id": "A-1",
  "activity_name": "A-1 name",
  "applied_at": "",
  "applied_revision": null,
  "approval_rule": "any",
  "changes": [
   {
    "field": "actual_start",
    "label": "Actual Start",
    "new": "2026-12-05",
    "old": null,
    "override": null,
    "proposed": "2026-12-05",
    "rejection_reason": ""
   },
   {
    "field": "percent_complete",
    "label": "Percent Complete",
    "new": "55",
    "old": "10.0",
    "override": null,
    "proposed": "55",
    "rejection_reason": ""
   }
  ],
  "contract_version": "p6-status-update.v1",
  "held_at": "",
  "hold_reason": "",
  "notify_submitter": false,
  "overridden_at": "",
  "project_id": "P1",
  "rejected_at": "",
  "rejection_comments": "",
  "required_reviewer_ids": [
   "rev-1"
  ],
  "resource_id": "R-1",
  "reviewer_ids": [
   "rev-1"
  ],
  "state": "pending",
  "submitted_at": "2026-12-21T02:00:00+00:00",
  "submitted_user": "rev-1",
  "update_id": "TDSU-A-1-3",
  "wbs_id": "W1"
 }
};

// POST /submit proposing a value the activity already holds — answered 400, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const submitEmptyProgressDocument = {
 "available_actions": [],
 "code": "EMPTY_PROGRESS_CHANGE",
 "contract_version": "p6-status-update.v1",
 "details": {
  "field": "percent_complete"
 },
 "message_key": "error.status_update.empty_progress_change",
 "retryable": false
};

// POST /submit with no proposal rows, which the engine reads as a field that changes nothing — answered 400, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const submitNoChangesDocument = {
 "available_actions": [],
 "code": "EMPTY_PROGRESS_CHANGE",
 "contract_version": "p6-status-update.v1",
 "details": {
  "field": "actual_start"
 },
 "message_key": "error.status_update.empty_progress_change",
 "retryable": false
};

// GET /p6/status-update — answered 200, captured by apps/web/e2e-tmp/dump_status_update_wire.py
const windowDocument = {
 "actions": [
  "approve",
  "reject",
  "hold",
  "remove_hold",
  "override"
 ],
 "approval_rules": [
  "any",
  "all"
 ],
 "button_rules": {
  "hold": "available in Pending view",
  "remove_hold": "available in Held view"
 },
 "contract_version": "p6-status-update.v1",
 "discussion_filters": [
  "all",
  "sent",
  "received"
 ],
 "discussion_sorts": [
  "newest",
  "oldest"
 ],
 "fields": [
  {
   "field": "actual_start",
   "label": "Actual Start"
  },
  {
   "field": "actual_finish",
   "label": "Actual Finish"
  },
  {
   "field": "percent_complete",
   "label": "Percent Complete"
  },
  {
   "field": "remaining_duration",
   "label": "Remaining Duration"
  },
  {
   "field": "remaining_start",
   "label": "Remaining Start"
  },
  {
   "field": "expected_finish",
   "label": "Expected Finish"
  },
  {
   "field": "suspend_date",
   "label": "Suspend Date"
  },
  {
   "field": "resume_date",
   "label": "Resume Date"
  },
  {
   "field": "status",
   "label": "Activity Status"
  },
  {
   "field": "status_code",
   "label": "Status Code"
  }
 ],
 "filters": [
  "pending",
  "held",
  "rejected"
 ],
 "groups": [
  "project",
  "resource",
  "review"
 ],
 "privilege": "project.add_edit_activities_except_relationships",
 "refusal": null,
 "review_possible": true,
 "states": [
  "pending",
  "held",
  "rejected",
  "approved"
 ]
};

type Call = { body?: unknown; context: ProjectContext; method: string; path: string };

function transport(handler: (call: Call) => ApiResult<unknown>): { api: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  const send = (method: string) => async (path: string, ...args: unknown[]): Promise<ApiResult<unknown>> => {
    const call: Call = method === "GET"
      ? { body: undefined, method, path, context: args[0] as ProjectContext }
      : { body: args[0], method, path, context: args[1] as ProjectContext };
    calls.push(call);
    return handler(call);
  };
  const api = { delete: send("DELETE"), get: send("GET"), post: send("POST"), put: send("PUT") };
  return { api: api as unknown as ApiTransport, calls };
}

const ok = (data: unknown): ApiResult<unknown> => ({ data, ok: true });

/**
 * A captured 400/404 body is what the real transport hands back as ``ok: false``, so the error
 * documents are fed through this rather than answered as a 200 the parser would have to reject.
 */
function asRefusal(document: Record<string, unknown>): ApiResult<unknown> {
  return {
    error: {
      available_actions: (document.available_actions as string[]) ?? [],
      code: String(document.code),
      message_key: String(document.message_key),
      retryable: Boolean(document.retryable),
      details: document.details,
    },
    ok: false,
  };
}

function value<T>(got: ApiResult<T>): T {
  assert.equal(got.ok, true);
  return (got as { data: T }).data;
}

/**
 * A receipt is either the stored row the engine processed or the name of a refusal, and the union says
 * so: the two helpers below narrow rather than let a test read a field the other half has never had.
 */
type Processed = Extract<StatusUpdateReceipt, { kind: "processed" }>;
type Refused = Extract<StatusUpdateReceipt, { kind: "refused" }>;

function processed(receipt: StatusUpdateReceipt | undefined): Processed {
  assert.ok(receipt !== undefined && receipt.kind === "processed", "expected a processed receipt");
  return receipt;
}

function refused(receipt: StatusUpdateReceipt | undefined): Refused {
  assert.ok(receipt !== undefined && receipt.kind === "refused", "expected a refused receipt");
  return receipt;
}

function failure(got: ApiResult<unknown>): ClientError {
  assert.equal(got.ok, false);
  return (got as { error: ClientError }).error;
}

/**
 * The Pending view is read twice in the dump: once before the applied Approve moved the activity and
 * once after. The fake answers the later snapshot only while a test asks for it and hands that test the
 * restore, so the Out-of-Date assertions read the document the router produced after the write without
 * leaving every later Pending read on the drifted rows.
 */
let pendingSnapshot: unknown = cardsPendingProjectDocument;
const useDriftedPending = (): (() => void) => {
  const previous = pendingSnapshot;
  pendingSnapshot = cardsPendingDriftDocument;
  return () => {
    pendingSnapshot = previous;
  };
};

function answer(call: Call): ApiResult<unknown> {
  const path = call.path.split("?")[0];
  const query = new URLSearchParams(call.path.includes("?") ? call.path.slice(call.path.indexOf("?") + 1) : "");
  const locale = query.get("locale") ?? "";
  if (call.method === "GET" && path === BASE) return ok(windowDocument);
  if (path === `${BASE}/catalogue`) return ok(locale.startsWith("fa") ? catalogueFaDocument : catalogueEnDocument);
  if (path === `${BASE}/projects`) return ok(projectsDocument);
  if (path === `${BASE}/cards`) {
    if (query.get("state") === "archived") return asRefusal(errBadFilterDocument);
    if (query.get("state") === "held") return ok(cardsHeldDocument);
    if (query.get("state") === "rejected") return ok(cardsRejectedDocument);
    if (!path.includes("?") && query.get("state") === null) return ok(cardsUnfilteredDocument);
    if (query.get("group_by") === "resource") return ok(cardsPendingResourceDocument);
    if (query.get("group_by") === "review") return ok(cardsPendingReviewDocument);
    return ok(pendingSnapshot);
  }
  if (path === `${BASE}/submit`) {
    if (call.method === "POST") {
      const body = (call.body ?? {}) as Record<string, unknown>;
      // The two 400s this dump captured, picked by the activity the test names so a normal submit can
      // still answer the card it registered.
      if (body.activity_id === "A-NO-PROPOSAL") return asRefusal(submitNoChangesDocument);
      if (body.activity_id === "A-UNCHANGED") return asRefusal(submitEmptyProgressDocument);
      return ok(submitDocument);
    }
  }
  for (const action of ["approve", "reject", "hold", "remove-hold", "override"] as const) {
    if (path !== `${BASE}/${action}`) continue;
    if (action === "approve") {
      const ids = ((call.body ?? {}) as { update_ids?: string[] }).update_ids ?? [];
      // The captured refusal is the one for cards that were already rejected; a card the register
      // still holds in Pending answers the applied receipt instead.
      return ok(ids.includes("TDSU-A-1") && ids.length > 1 ? approveRefusedDocument : approveAppliedDocument);
    }
    if (action === "reject") return ok(rejectedDocument);
    if (action === "hold") return ok(holdDocument);
    if (action === "remove-hold") return ok(removeHoldDocument);
    return ok(overrideDocument);
  }
  const tail = path.slice(BASE.length + 1);
  const [updateId, sub] = tail.split("/");
  if (updateId === "TDSU-NOPE") return asRefusal(errUnknownUpdateDocument);
  if (sub === "reviewers") {
    return ok(updateId === "TDSU-A-1-3" ? reviewersAppliedDocument : reviewersDocument);
  }
  if (sub === "discussion") {
    if (call.method === "POST") {
      const body = String(((call.body ?? {}) as { body?: string }).body ?? "");
      return body.trim().length === 0 ? asRefusal(discussionEmptyDocument) : ok(discussionPostDocument);
    }
    return ok(updateId === "TDSU-A-1-3" ? discussionAfterDocument : discussionDocument);
  }
  if (sub === "email") return ok(emailDocument);
  if (sub === undefined) {
    if (updateId === "TDSU-A-1-3") return ok(detailsAppliedDocument);
    if (updateId === "TDSU-A-1-4") return ok(detailsDriftDocument);
    if (updateId === "TDSU-A-1-2") return ok(detailsRejectedDocument);
    return ok(detailsDocument);
  }
  return asRefusal({ ...errUnknownUpdateDocument, code: "UNKNOWN_ACTION", details: { action: tail } });
}

// --------------------------------------------------------------------------- the reads

test("the window read answers the vocabulary the dialog offers", async () => {
  const { api, calls } = transport(answer);
  const view = value(await readStatusUpdateWindow(api, context));
  assert.equal(view.contract_version, STATUS_UPDATE_API_VERSION);
  assert.equal(view.privilege, PRIVILEGE);
  assert.equal(view.review_possible, true);
  assert.equal(view.refusal, null);
  assert.deepEqual(view.states, ["pending", "held", "rejected", "approved"]);
  assert.deepEqual(view.filters, ["pending", "held", "rejected"]);
  assert.deepEqual(view.groups, ["project", "resource", "review"]);
  assert.deepEqual(view.actions, ["approve", "reject", "hold", "remove_hold", "override"]);
  assert.deepEqual(view.approval_rules, ["any", "all"]);
  assert.deepEqual(view.discussion_filters, ["all", "sent", "received"]);
  assert.deepEqual(view.discussion_sorts, ["newest", "oldest"]);
  assert.equal(view.fields.length, 10);
  assert.deepEqual(view.fields[0], { field: "actual_start", label: "Actual Start" });
  assert.deepEqual(view.fields.at(-1), { field: "status_code", label: "Status Code" });
  // Ch.14 prints the two view rules as the buttons' own sentences, which is what lets the window say
  // why a control is grey rather than leaving the reviewer to guess.
  assert.equal(view.button_rules.hold, "available in Pending view");
  assert.equal(view.button_rules.remove_hold, "available in Held view");
  assert.deepEqual(calls, [{ body: undefined, context, method: "GET", path: BASE }]);
});

test("the catalogue moves its labels with the locale and keeps the ids the window posts", async () => {
  const { api, calls } = transport(answer);
  const en = value(await readStatusUpdateCatalogue(api, context));
  const fa = value(await readStatusUpdateCatalogue(api, context, "fa"));
  assert.deepEqual(calls.map((call) => call.path), [`${BASE}/catalogue`, `${BASE}/catalogue?locale=fa`]);
  assert.equal(en.locale, "en");
  assert.equal(en.title, "Status Updates");
  assert.equal(fa.locale, "fa");
  assert.equal(fa.title, "بروزرسانی‌های وضعیت");
  // The five buttons are Help's own controls, so a Persian window must not read English captions
  // between Persian ones. The ids are the values the batch posts and never move.
  assert.deepEqual(fa.actions.map((row) => row.label), ["تأیید", "رد", "نگه‌داشت", "برداشتن نگه‌داشت", "بازنویسی"]);
  assert.deepEqual(fa.actions.map((row) => row.id), ["approve", "reject", "hold", "remove_hold", "override"]);
  assert.deepEqual(fa.states.map((row) => row.label), ["در انتظار", "در نگه‌داشت", "رد شده", "تأیید شده"]);
  assert.deepEqual(fa.filters.map((row) => row.label), ["در انتظار", "در نگه‌داشت", "رد شده"]);
  assert.deepEqual(fa.groups.map((row) => row.label), ["پروژه‌ها", "منابع", "بررسی"]);
  assert.deepEqual(en.states.map((row) => row.id), fa.states.map((row) => row.id));
  // A field caption is the engine's column name, and the card prints that string, not a translation —
  // so the Persian catalogue answers the same ten captions the English one does, in the same order.
  assert.deepEqual(fa.fields, en.fields);
  assert.deepEqual(en.fields.map((row) => row.label), [
    "Actual Start",
    "Actual Finish",
    "Percent Complete",
    "Remaining Duration",
    "Remaining Start",
    "Expected Finish",
    "Suspend Date",
    "Resume Date",
    "Activity Status",
    "Status Code",
  ]);
  assert.deepEqual(en.fields.map((row) => row.field), [
    "actual_start",
    "actual_finish",
    "percent_complete",
    "remaining_duration",
    "remaining_start",
    "expected_finish",
    "suspend_date",
    "resume_date",
    "status",
    "status_code",
  ]);
});

test("the cards query is the toolbar, and a blank search is no search", () => {
  assert.equal(statusUpdateCardsQuery({ state: "pending", groupBy: "project" }), "?state=pending&group_by=project");
  assert.equal(statusUpdateCardsQuery({}), "");
  assert.equal(statusUpdateCardsQuery({ search: "   " }), "");
  assert.equal(statusUpdateCardsQuery({ search: " tower " }), "?search=tower");
  assert.equal(statusUpdateCardsQuery({ newestFirst: true }), "");
  // The router's default is newest-first, so only the other order has to be asked for.
  assert.equal(statusUpdateCardsQuery({ newestFirst: false }), "?newest=no");
  assert.equal(statusUpdateCardsQuery({ state: "held", resourceId: "R-2" }), "?state=held&resource_id=R-2");
});

test("the project list carries the three counts Ch.14 prints beside each row", async () => {
  const { api, calls } = transport(answer);
  const list = value(await listStatusUpdateProjects(api, context));
  assert.equal(list.contract_version, STATUS_UPDATE_API_VERSION);
  assert.deepEqual(list.projects, [
    {
      held: 0,
      pending: 2,
      project_id: "P1",
      project_name: "Tower Phase 1",
      rejected: 0,
      searchable: "tower phase 1 p1",
      total: 2,
    },
  ]);
  value(await listStatusUpdateProjects(api, context, "  tower  "));
  assert.deepEqual(calls.map((call) => call.path), [
    `${BASE}/projects`,
    `${BASE}/projects?search=tower`,
  ]);
});

test("each group view regroups the same cards without renumbering them", async () => {
  const { api } = transport(answer);
  const byProject = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "project" }));
  assert.deepEqual(
    byProject.groups.map((group) => [group.key, group.label, group.count, group.cards.map((c) => c.update_id)]),
    [["P1", "P1", 2, ["TDSU-A-2", "TDSU-A-1"]]],
  );
  // The group's own label is what the router answered: the project id, because Ch.14's Project column
  // is what the register keys on. The window may not invent a name for it.
  assert.deepEqual(byProject.counts, { pending: 2, held: 0, rejected: 0 });
  assert.equal(byProject.total, 2);
  const byResource = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "resource" }));
  assert.deepEqual(
    byResource.groups.map((group) => [group.key, group.count, group.cards[0]?.update_id]),
    [["R-1", 1, "TDSU-A-1"], ["R-2", 1, "TDSU-A-2"]],
  );
  const byReview = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "review" }));
  assert.deepEqual(byReview.groups.map((group) => [group.key, group.label]), [["review_required", "Review Required"]]);
});

test("an unfiltered read keeps its state null rather than claiming a view", async () => {
  const { api, calls } = transport(answer);
  const list = value(await listStatusUpdateCards(api, context, { groupBy: "project" }));
  assert.equal(list.state, null);
  assert.equal(list.group_by, "project");
  assert.equal(list.total, 2);
  assert.deepEqual(calls.map((call) => call.path), [`${BASE}/cards?group_by=project`]);
});

test("the held and rejected views answer the dates their own rows stamped", async () => {
  const { api } = transport(answer);
  const held = value(await listStatusUpdateCards(api, context, { state: "held", groupBy: "project" }));
  const [card] = held.groups[0]?.cards ?? [];
  assert.equal(card?.update_id, "TDSU-A-2");
  assert.equal(card?.state, "held");
  assert.equal(card?.hold_reason, "awaiting the survey");
  assert.equal(card?.held_at, "2026-12-20T05:00:00+00:00");
  assert.equal(held.counts.held, 1);
  assert.equal(held.counts.pending, 1);

  const rejected = value(await listStatusUpdateCards(api, context, { state: "rejected" }));
  const rows = rejected.groups.flatMap((group) => group.cards);
  assert.deepEqual(rows.map((row) => row.state), ["rejected", "rejected"]);
  const first = rows[0];
  assert.equal(first?.rejection_comments, "not supported by the site report");
  assert.equal(first?.rejected_at, "2026-12-20T13:00:00+00:00");
  // Ch.14's Reject dialog types a reason against the relevant field; the card prints it back on that
  // row alone, which is the only reason a change table can show a reason for one field and not another.
  assert.deepEqual(
    first?.changes.map((change) => [change.field, change.rejection_reason]),
    [["actual_start", ""], ["percent_complete", "physical progress says otherwise"]],
  );
});

test("the Out-of-Date card keeps the drift the router named", async (t) => {
  const { api } = transport(answer);
  const restorePending = useDriftedPending();
  t.after(restorePending);
  const list = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "project" }));
  const drifted = list.groups.flatMap((group) => group.cards).find((card) => card.outdated);
  assert.ok(drifted, "no drifted card in the captured pending view");
  assert.equal(drifted.update_id, "TDSU-A-1-4");
  assert.deepEqual(drifted.drifted_fields, ["percent_complete"]);
  // The card's own Old column is what the activity has moved away from, and the list still prints it:
  // the mark tells the reviewer the number is stale, not that the row was rewritten.
  assert.deepEqual(
    drifted.changes.map((change) => [change.field, change.old, change.new]),
    [["actual_start", "2026-12-05", "2026-12-08"], ["percent_complete", "55.0", "70"]],
  );
  assert.equal(drifted.activity_status, "Not Started");
  assert.equal(drifted.activity_exists, true);
  assert.deepEqual(drifted.approved_by, []);
  assert.deepEqual(drifted.pending_reviewers, ["rev-1"]);
  assert.deepEqual(list.counts, { pending: 2, held: 0, rejected: 2 });
});

test("a document from another contract version is not painted", async () => {
  const drifted = (call: Call): ApiResult<unknown> =>
    call.path.split("?")[0] === BASE
      ? ok({ ...windowDocument, contract_version: "p6-status-update.v2" })
      : answer(call);
  const { api } = transport(drifted);
  assert.equal(failure(await readStatusUpdateWindow(api, context)).code, "INVALID_STATUS_UPDATE_RESPONSE");

  const regrouped = (call: Call): ApiResult<unknown> =>
    call.path.split("?")[0] === `${BASE}/cards`
      ? ok({ ...cardsPendingProjectDocument, group_by: undefined })
      : answer(call);
  const second = transport(regrouped);
  // An answer without the grouping vocabulary is a document from another version: rendering it as
  // "project" would silently re-group cards the server had organised some other way.
  assert.equal(
    failure(await listStatusUpdateCards(second.api, context, { state: "pending" })).code,
    "INVALID_STATUS_UPDATE_RESPONSE",
  );
});

test("More… reads the dates, the code register and the UDF register", async () => {
  const { api, calls } = transport(answer);
  const more = value(await readStatusUpdateDetails(api, context, " TDSU-A-1 "));
  assert.equal(more.update_id, "TDSU-A-1");
  assert.equal(more.project, "Tower Phase 1");
  assert.equal(more.wbs, "W1");
  assert.equal(more.submitted_user, "team-1");
  assert.equal(more.submitted_date, "2026-12-19T13:00:00+00:00");
  assert.equal(more.applied_date, "");
  assert.equal(more.outdated, false);
  assert.deepEqual(more.drifted_fields, []);
  // Help prints where each block came from, so the dialog can say so too rather than implying one store.
  assert.equal(more.codes_from, "code-assignments");
  assert.equal(more.udfs_from, "udf-values");
  assert.deepEqual(more.activity_codes, []);
  assert.deepEqual(more.udf_values, []);
  assert.equal(more.held_date_available, false);
  assert.equal(more.rejected_date_available, false);

  const applied = value(await readStatusUpdateDetails(api, context, "TDSU-A-1-3"));
  assert.equal(applied.applied_date, "2026-12-21T04:00:00+00:00");
  assert.equal(applied.outdated, false);

  const rejectedDetails = value(await readStatusUpdateDetails(api, context, "TDSU-A-1-2"));
  assert.equal(rejectedDetails.rejected_date_available, true);
  assert.equal(rejectedDetails.rejected_date, "2026-12-20T12:00:00+00:00");
  // An override stamps its own date on a card that was later rejected, so the two marks coexist.
  assert.equal(rejectedDetails.overridden_date, "2026-12-20T10:00:00+00:00");
  assert.equal(rejectedDetails.held_date_available, false);

  const drifted = value(await readStatusUpdateDetails(api, context, "TDSU-A-1-4"));
  assert.equal(drifted.outdated, true);
  assert.deepEqual(drifted.drifted_fields, ["percent_complete"]);

  assert.deepEqual(calls.map((call) => call.path), [
    `${BASE}/TDSU-A-1`,
    `${BASE}/TDSU-A-1-3`,
    `${BASE}/TDSU-A-1-2`,
    `${BASE}/TDSU-A-1-4`,
  ]);
});

test("a blank update id never reaches the network", async () => {
  const { api, calls } = transport(answer);
  assert.equal(failure(await readStatusUpdateDetails(api, context, "   ")).code, "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.equal(failure(await readStatusUpdateReviewers(api, context, "")).code, "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.equal(failure(await readStatusUpdateDiscussion(api, context, "  ")).code, "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.equal(failure(await postStatusUpdateDiscussion(api, context, "", "hello")).code, "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.equal(failure(await sendStatusUpdateEmail(api, context, "")).code, "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.deepEqual(calls, []);
});

test("the reviewers panel answers the rule the card states", async () => {
  const { api } = transport(answer);
  const panel = value(await readStatusUpdateReviewers(api, context, "TDSU-A-1"));
  assert.equal(panel.approval_rule, "any");
  assert.equal(panel.rule_label, "Any one assigned reviewer can approve");
  assert.deepEqual(panel.assigned_reviewer_ids, ["rev-1", "rev-2"]);
  assert.deepEqual(panel.required_reviewer_ids, ["rev-1"]);
  assert.deepEqual(panel.approved_by, []);
  assert.deepEqual(panel.pending_reviewer_ids, ["rev-1"]);
  assert.deepEqual(panel.reviews, []);

  const done = value(await readStatusUpdateReviewers(api, context, "TDSU-A-1-3"));
  assert.deepEqual(done.approved_by, ["rev-1"]);
  assert.deepEqual(done.pending_reviewer_ids, []);
  assert.deepEqual(done.reviews, [
    {
      action: "approve",
      acted_at: "2026-12-21T04:00:00+00:00",
      detail: {},
      reviewer_id: "rev-1",
      update_id: "TDSU-A-1-3",
    },
  ]);
});

test("the discussion thread is read as the session sees it", async () => {
  const { api, calls } = transport(answer);
  const thread = value(await readStatusUpdateDiscussion(api, context, "TDSU-A-1"));
  assert.deepEqual(thread.show, "all");
  assert.deepEqual(thread.order, "newest");
  // Ch.11's "only those you sent" is the signed-in reviewer, so the answer names the viewer it used
  // and the window never has to supply an id of its own.
  assert.equal(thread.viewer, "rev-1");
  assert.deepEqual(thread.entries.map((entry) => [entry.entry_id, entry.author]), [["D-2", "rev-2"], ["D-1", "rev-1"]]);
  assert.deepEqual(thread.entries.map((entry) => entry.posted_at), [
    "2026-12-19T19:00:00+00:00",
    "2026-12-19T17:00:00+00:00",
  ]);

  assert.equal(statusUpdateDiscussionQuery({}), "");
  assert.equal(statusUpdateDiscussionQuery({ show: "sent", order: "oldest" }), "?show=sent&order=oldest");
  assert.equal(statusUpdateDiscussionQuery({ viewer: "rev-2" }), "?viewer=rev-2");
  const filtered = value(
    await readStatusUpdateDiscussion(api, context, "TDSU-A-1-3", { show: "sent", order: "oldest" }),
  );
  assert.deepEqual(filtered.show, "sent");
  assert.deepEqual(filtered.order, "oldest");
  assert.deepEqual(filtered.entries.map((entry) => entry.body), ["restate please"]);
  assert.deepEqual(calls.map((call) => call.path).slice(-1), [
    `${BASE}/TDSU-A-1-3/discussion?show=sent&order=oldest`,
  ]);
});

// --------------------------------------------------------------------------- the writes

test("submit trims the proposal and refuses to send nothing", async () => {
  const { api, calls } = transport(answer);
  assert.deepEqual(trimProposed({ percent_complete: " 55 ", actual_start: null }), {
    actual_start: null,
    percent_complete: "55",
  });
  const submitted = value(await submitStatusUpdate(api, context, {
    activity_id: "A-1",
    expected_revision: 4,
    proposed: { actual_start: " 2026-12-05 ", percent_complete: " 55 " },
    reviewer_ids: ["rev-1"],
    required_reviewer_ids: ["rev-1"],
  }));
  // The values are sent stripped because the router echoes what it stored, and the card is compared
  // against that echo: " 55 " would otherwise read as a card that no longer matches what was typed.
  assert.deepEqual(calls[0]?.body, {
    activity_id: "A-1",
    expected_revision: 4,
    proposed: { actual_start: "2026-12-05", percent_complete: "55" },
    required_reviewer_ids: ["rev-1"],
    reviewer_ids: ["rev-1"],
  });
  assert.equal(submitted.result, "submitted");
  assert.equal(submitted.update.update_id, "TDSU-A-1-3");
  assert.equal(submitted.update.state, "pending");
  assert.deepEqual(submitted.update.changes.map((change) => [change.field, change.old, change.new]), [
    ["actual_start", null, "2026-12-05"],
    ["percent_complete", "10.0", "55"],
  ]);

  assert.equal(failure(await submitStatusUpdate(api, context, { activity_id: "", expected_revision: 1 })).code,
    "STATUS_UPDATE_FIELD_UNKNOWN");
  assert.equal(failure(await submitStatusUpdate(api, context, { activity_id: "A-1", expected_revision: 1 })).code,
    "NO_CHANGES_SUBMITTED");
  // The two refusals the register answers before a card exists, each naming the field it found
  // unchanged: an empty proposal, and a proposal that already sits in the activity.
  const nothing = await submitStatusUpdate(api, context, {
    activity_id: "A-NO-PROPOSAL", expected_revision: 4, proposed: {},
  });
  assert.equal(failure(nothing).code, "EMPTY_PROGRESS_CHANGE");
  assert.deepEqual((nothing as { error: ClientError }).error.details, { field: "actual_start" });
  const unchanged = await submitStatusUpdate(api, context, {
    activity_id: "A-UNCHANGED", expected_revision: 4, proposed: { percent_complete: "10" },
  });
  assert.equal(failure(unchanged).code, "EMPTY_PROGRESS_CHANGE");
  assert.deepEqual((unchanged as { error: ClientError }).error.details, { field: "percent_complete" });
});

test("a batch posts exactly the ids it was given, trimmed and without blanks", async () => {
  const { api, calls } = transport(answer);
  value(await approveStatusUpdates(api, context, [" TDSU-A-2 ", "", "TDSU-A-1"]));
  value(await holdStatusUpdates(api, context, ["TDSU-A-2"], "  awaiting the survey  "));
  value(await holdStatusUpdates(api, context, ["TDSU-A-2"]));
  value(await removeStatusUpdateHold(api, context, ["TDSU-A-2"]));
  assert.deepEqual(calls.map((call) => [call.method, call.path, call.body]), [
    ["POST", `${BASE}/approve`, { update_ids: ["TDSU-A-2", "TDSU-A-1"] }],
    ["POST", `${BASE}/hold`, { reason: "awaiting the survey", update_ids: ["TDSU-A-2"] }],
    ["POST", `${BASE}/hold`, { update_ids: ["TDSU-A-2"] }],
    // The wire spelling is the hyphen; the internal action name is the one Ch.14's answer prints.
    ["POST", `${BASE}/remove-hold`, { update_ids: ["TDSU-A-2"] }],
  ]);
});

test("only Approve's receipt carries the write it applied", async () => {
  const { api } = transport(answer);
  const approved = value(await approveStatusUpdates(api, context, ["TDSU-A-1-3"]));
  assert.deepEqual([approved.selected, approved.applied, approved.refused], [1, 1, 0]);
  assert.equal(approved.action, "approve");
  const receipt = processed(approved.receipts[0]);
  assert.equal(receipt.update_id, "TDSU-A-1-3");
  assert.equal(receipt.kind, "processed");
  assert.equal(receipt.applied, true);
  assert.deepEqual(receipt.write, { fields_tracked: 2, record_revision: 2 });
  assert.deepEqual(receipt.awaiting_reviewer_ids, []);
  assert.equal(receipt.row.state, "approved");
  assert.equal(receipt.row.applied_at, "2026-12-21T04:00:00+00:00");
  assert.equal(receipt.row.applied_revision, 2);

  // Hold, Remove Hold and Override move the card but write no activity row, so their receipts answer
  // the stored row alone and the window must not claim a revision it was never given.
  const held = value(await holdStatusUpdates(api, context, ["TDSU-A-2"], "awaiting the survey"));
  const heldRow = processed(held.receipts[0]);
  assert.equal(heldRow.applied, false);
  assert.equal(heldRow.write, null);
  assert.deepEqual(heldRow.awaiting_reviewer_ids, []);
  assert.equal(heldRow.row.held_at, "2026-12-20T05:00:00+00:00");
  assert.equal(heldRow.row.hold_reason, "awaiting the survey");

  const unheld = value(await removeStatusUpdateHold(api, context, ["TDSU-A-2"]));
  assert.equal(unheld.action, "remove_hold");
  assert.equal(processed(unheld.receipts[0]).row.state, "pending");
  assert.equal(processed(unheld.receipts[0]).row.held_at, "");
});

test("a refused batch names each card's refusal", async () => {
  const { api } = transport(answer);
  const batch = value(await approveStatusUpdates(api, context, ["TDSU-A-1", "TDSU-A-2"]));
  assert.deepEqual([batch.selected, batch.applied, batch.refused], [2, 0, 2]);
  assert.deepEqual(batch.receipts.map((receipt) => [receipt.kind, receipt.update_id]), [
    ["refused", "TDSU-A-1"],
    ["refused", "TDSU-A-2"],
  ]);
  const [first] = batch.receipts;
  assert.equal(refused(first).error, "STATE_NOT_ALLOWED");
  assert.deepEqual(refused(first).detail, { action: "approve", state: "rejected", update_id: "TDSU-A-1" });
  assert.equal(statusUpdateBatchOutcome(batch).kind, "refused");
  assert.equal(statusUpdateBatchOutcome(batch).message, "None of the 2 selected status updates were processed.");
});

test("the batch notice counts what the engine counted", async () => {
  const { api } = transport(answer);
  const approved = value(await approveStatusUpdates(api, context, ["TDSU-A-2"]));
  assert.equal(statusUpdateBatchOutcome(approved).kind, "applied");
  assert.equal(statusUpdateBatchOutcome(approved).message, "1 of 1 status updates processed.");
  const rejected = value(await rejectStatusUpdates(api, context, ["TDSU-A-1", "TDSU-A-2"], {
    comments: "not supported by the site report",
  }));
  assert.equal(statusUpdateBatchOutcome(rejected).kind, "applied");
  // A mixed batch is built from two captured receipts, because this dump recorded a batch that applied
  // and one that refused rather than one that did both at once.
  const mixed: StatusUpdateBatch = {
    ...approved,
    applied: 1,
    receipts: [...approved.receipts, ...rejected.receipts],
    refused: 1,
    selected: 2,
  };
  assert.equal(statusUpdateBatchOutcome(mixed).kind, "partial");
  assert.equal(statusUpdateBatchOutcome(mixed).message, "1 of 2 status updates processed; 1 refused.");
});

test("reject sends the per-field reasons Ch.14's dialog collects", async () => {
  const { api, calls } = transport(answer);
  const batch = value(await rejectStatusUpdates(api, context, ["TDSU-A-1", "TDSU-A-2"], {
    comments: "  not supported by the site report  ",
    notify: true,
    reasons: { percent_complete: "  physical progress says otherwise  ", status: "   " },
  }));
  assert.deepEqual(calls[0]?.body, {
    comments: "not supported by the site report",
    notify: true,
    reasons: { percent_complete: "physical progress says otherwise", status: "" },
    update_ids: ["TDSU-A-1", "TDSU-A-2"],
  });
  assert.equal(batch.action, "reject");
  const [first] = batch.receipts;
  assert.equal(processed(first).row.rejection_comments, "not supported by the site report");
  assert.equal(processed(first).row.notify_submitter, true);
  assert.deepEqual(batch.receipts.map((receipt) => processed(receipt).row.state), ["rejected", "rejected"]);
  // An empty comment box sends no comments field at all, so the card keeps the reason it had.
  value(await rejectStatusUpdates(api, context, ["TDSU-A-1"], { comments: "   " }));
  assert.deepEqual((calls[1]?.body ?? {}) as Record<string, unknown>, { update_ids: ["TDSU-A-1"] });
});

test("override sends the retyped New column keyed by card", async () => {
  const { api, calls } = transport(answer);
  assert.deepEqual(overrideValuesBody({ "TDSU-A-1": { percent_complete: " 47.5 " } }), {
    "TDSU-A-1": { percent_complete: "47.5" },
  });
  assert.deepEqual(overrideValuesBody({ percent_complete: " 47.5 ", status: null }), {
    percent_complete: "47.5",
    status: null,
  });
  const batch = value(await overrideStatusUpdates(
    api, context, ["TDSU-A-1"], overrideValuesBody({ "TDSU-A-1": { percent_complete: "47.5" } }), true,
  ));
  assert.deepEqual(calls[0]?.body, {
    notify: true,
    update_ids: ["TDSU-A-1"],
    values: { "TDSU-A-1": { percent_complete: "47.5" } },
  });
  assert.equal(batch.action, "override");
  const [receipt] = batch.receipts;
  // Ch.14: the override rewrites the New column and leaves the card awaiting approval, so the receipt
  // says pending and stamps only the override date. The proposal the submitter typed stays on the row.
  const row = processed(receipt);
  assert.equal(row.row.state, "pending");
  assert.equal(row.row.overridden_at, "2026-12-20T10:00:00+00:00");
  assert.equal(row.row.notify_submitter, true);
  assert.equal(row.applied, false);
  assert.deepEqual(
    row.row.changes.map((change) => [change.field, change.proposed, change.override, change.new]),
    [["actual_start", "2026-12-05", null, "2026-12-05"], ["percent_complete", "47.5", "47.5", "55"]],
  );
  // An override without the notify checkbox sends no notify field, which is the same as false.
  value(await overrideStatusUpdates(api, context, ["TDSU-A-1"], overrideValuesBody({}), false));
  assert.equal("notify" in ((calls[1]?.body ?? {}) as Record<string, unknown>), false);
});

test("a posted entry comes back as the row the thread will show", async () => {
  const { api, calls } = transport(answer);
  const posted = value(await postStatusUpdateDiscussion(api, context, "TDSU-A-1-3", "restate please"));
  assert.equal(posted.result, "posted");
  assert.deepEqual(posted.entry, {
    author: "rev-1",
    body: "restate please",
    entry_id: "D-1",
    posted_at: "2026-12-21T08:00:00+00:00",
  });
  assert.deepEqual(calls[0], {
    body: { body: "restate please" },
    context,
    method: "POST",
    path: `${BASE}/TDSU-A-1-3/discussion`,
  });
  // Ch.11's "Type your comments … then click Post" has nothing to post when the box is blank, and the
  // router's own refusal says so; the client refuses first so no empty entry is ever recorded.
  assert.equal(failure(await postStatusUpdateDiscussion(api, context, "TDSU-A-1", "   ")).code, "EMPTY_DISCUSSION_ENTRY");
  assert.equal(calls.length, 1);
});

test("the email receipt says recorded and not delivered", async () => {
  const { api, calls } = transport(answer);
  const receipt = value(await sendStatusUpdateEmail(api, context, "TDSU-A-1", {
    note: "please restate",
    recipients: ["team-1", "  "],
  }));
  assert.equal(receipt.result, "recorded");
  assert.equal(receipt.delivered, false);
  assert.deepEqual(receipt.recipients, ["team-1"]);
  assert.deepEqual(calls[0]?.body, { note: "please restate", recipients: ["team-1", "  "] });
  value(await sendStatusUpdateEmail(api, context, "TDSU-A-1"));
  assert.deepEqual(calls[1]?.body, { recipients: [] });
});

// --------------------------------------------------------------------------- dialog rules

test("the two view rules are the sentences Ch.14 prints", () => {
  assert.deepEqual(statusUpdateButtonViewRule("hold"), {
    help: "Hold: Places the status update on hold. This button is only available in Pending view.",
    view: "pending",
  });
  assert.deepEqual(statusUpdateButtonViewRule("remove_hold"), {
    help: "Remove Hold: Removes any holds on status updates; only available in Held view.",
    view: "held",
  });
  for (const action of ["approve", "reject", "override"] as const) {
    assert.deepEqual(statusUpdateButtonViewRule(action), { help: "", view: null });
  }
  assert.equal(statusUpdateActionIsAvailable("hold", "pending", 1), true);
  assert.equal(statusUpdateActionIsAvailable("hold", "held", 3), false);
  assert.equal(statusUpdateActionIsAvailable("remove_hold", "held", 1), true);
  assert.equal(statusUpdateActionIsAvailable("remove_hold", "pending", 1), false);
  assert.equal(statusUpdateActionIsAvailable("approve", "rejected", 1), true);
  // Nothing is offered with no card marked, whatever the view: Ch.11's step is to select first.
  for (const view of ["pending", "held", "rejected"] as const) {
    assert.equal(statusUpdateActionIsAvailable("approve", view, 0), false);
  }
});

test("select all follows the groups' own order", async () => {
  const { api } = transport(answer);
  const byResource = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "resource" }));
  assert.deepEqual(statusUpdateAllCardIds(byResource), ["TDSU-A-1", "TDSU-A-2"]);
  const byProject = value(await listStatusUpdateCards(api, context, { state: "pending", groupBy: "project" }));
  assert.deepEqual(statusUpdateAllCardIds(byProject), ["TDSU-A-2", "TDSU-A-1"]);
});

test("the New column reads the override before the proposal", async () => {
  const { api } = transport(answer);
  const batch = value(await overrideStatusUpdates(
    api, context, ["TDSU-A-1"], overrideValuesBody({ "TDSU-A-1": { percent_complete: "47.5" } }), false,
  ));
  const row = processed(batch.receipts[0]).row;
  assert.deepEqual(statusUpdateChangeFields(row), ["actual_start", "percent_complete"]);
  const [untouched, retyped] = row.changes;
  assert.equal(statusUpdateProposedValue(untouched), "2026-12-05");
  assert.equal(statusUpdateProposedValue(retyped), "47.5");
});

test("a refusal reaches the caller with the name the router gave it", async () => {
  const { api } = transport(answer);
  const missing = await readStatusUpdateDetails(api, context, "TDSU-NOPE");
  assert.equal(failure(missing).code, "UNKNOWN_UPDATE");
  assert.equal(failure(missing).message_key, "error.status_update.unknown_update");
  assert.deepEqual((missing as { error: ClientError }).error.details, { update_id: "TDSU-NOPE" });
  assert.equal(failure(missing).retryable, false);
  assert.deepEqual(failure(missing).available_actions, []);
  // A filter the router will not serve is reported as the router's answer, not repaired here by
  // quietly reading a different view, which is how a stale card would end up in the batch.
  const badFilter = await listStatusUpdateCards(api, context, { state: "archived" as never });
  assert.equal(failure(badFilter).code, "INVALID_STATE");
  assert.deepEqual((badFilter as { error: ClientError }).error.details, { state: "archived" });
});

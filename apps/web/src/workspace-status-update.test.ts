/**
 * The Status Updates window, driven through the same fake host the other dialogs use.
 *
 * These legs cover the wiring rather than the parsing: which reads one open performs, that a batch
 * posts exactly the cards the reviewer marked and in the order they were marked, that Ch.14's two
 * printed button rules and Ch.11's three refusals are said *before* a click instead of after one, that
 * a receipt which names no write is never painted as one, and that every figure on a card is copied
 * through from the router instead of recomputed here.
 *
 * The documents the transport below answers are the captured ones — the same objects
 * status-update-api.test.ts pins verbatim, emitted from apps/web/e2e-tmp/wire by
 * apps/web/e2e-tmp/make-test.cjs. So a painted number here is an assertion that the window printed the
 * server's own string, and a wire change is red in both files.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import type { StatusUpdateCard, StatusUpdateCardList, StatusUpdateReceipt, StatusUpdateRow } from "./status-update-api.js";
import { approveStatusUpdates, holdStatusUpdates } from "./status-update-api.js";
import {
  mountWorkspaceStatusUpdateDialog,
  mountWorkspaceStatusUpdatePage,
  statusUpdateChangeRows,
  statusUpdateDisabledReason,
  statusUpdateOverrideBody,
  statusUpdatePanelTargets,
  statusUpdatePath,
  statusUpdateReceiptLine,
  statusUpdateToggleSelection,
  statusUpdateVisibleCards,
} from "./workspace-status-update.js";

const context: ProjectContext = { tenant_id: "T1", project_id: "P1", revision: 4 };
const BASE = statusUpdatePath(context);

/** A transport that answers every call with one captured document, for the legs that read the parse. */
const answered = (document: unknown): ApiTransport =>
  ({
    delete: async () => ({ data: document, ok: true }),
    get: async () => ({ data: document, ok: true }),
    post: async () => ({ data: document, ok: true }),
    put: async () => ({ data: document, ok: true }),
  }) as unknown as ApiTransport;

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

// --------------------------------------------------------------------------- the served register

type Call = { body?: unknown; method: string; path: string };

type ServerFlags = {
  /** Ch.11's note: a checked-out project answers the window read with review_possible false. */
  blocked: boolean;
  /** The write half of the same note: the router refuses the batch with its own 403. */
  denied: boolean;
  /** Serve the later Pending snapshot, the one where the activity has moved away from a card's Old. */
  drifted: boolean;
  /** Leave a POST unanswered until `release()` is called, the way a slow route does mid-write. */
  hangWrites: boolean;
  /** Leave a GET unanswered until `release()`, so the pane the first read waits behind is observable. */
  hangReads: boolean;
};

function fixtureServer(flags: Partial<ServerFlags> = {}): {
  calls: Call[];
  flags: ServerFlags;
  release: () => void;
  transport: ApiTransport;
} {
  const state: ServerFlags = {
    blocked: false,
    denied: false,
    drifted: false,
    hangReads: false,
    hangWrites: false,
    ...flags,
  };
  const calls: Call[] = [];
  // Every parked request keeps its own resolver: the window opens with two reads in flight at once, so
  // a single slot would drop one of them and the test would wait on a route that already answered.
  const parked: Array<() => void> = [];
  const park = (): Promise<void> =>
    new Promise<void>((resolve) => {
      parked.push(resolve);
    });
  const refusal = (code: string, messageKey: string, details: Record<string, unknown>): ApiResult<unknown> => ({
    error: { available_actions: [], code, details, message_key: messageKey, retryable: false },
    ok: false,
  });
  const send = (method: "GET" | "POST") =>
    async (path: string, ...args: unknown[]): Promise<ApiResult<unknown>> => {
      calls.push({ body: method === "POST" ? args[0] : undefined, method, path });
      if (method === "POST" && state.hangWrites) {
        await park();
      }
      if (method === "GET" && state.hangReads) {
        await park();
      }
      const clean = path.split("?")[0];
      const query = new URLSearchParams(path.includes("?") ? path.slice(path.indexOf("?") + 1) : "");
      if (method === "GET" && clean === BASE) {
        return state.blocked
          ? ok({
              ...windowDocument,
              refusal: { code: "PROJECT_CHECKED_OUT", detail: { checked_out_by: "other-user" }, message_key: "error.status_update.project_checked_out" },
              review_possible: false,
            })
          : ok(windowDocument);
      }
      if (clean === `${BASE}/catalogue`) {
        // The router picks its vocabulary with `locale.startswith("fa")` (status_update.py:1772), and the
        // shell's own Persian tag is "fa-IR", so the fake follows the same rule rather than one spelling.
        return ok((query.get("locale") ?? "").startsWith("fa") ? catalogueFaDocument : catalogueEnDocument);
      }
      if (clean === `${BASE}/projects`) return ok(projectsDocument);
      if (clean === `${BASE}/cards`) {
        if (query.get("state") === "archived") {
          return refusal("INVALID_STATE", "error.status_update.invalid_state", errBadFilterDocument.details ?? {});
        }
        if (query.get("state") === "held") return ok(cardsHeldDocument);
        if (query.get("state") === "rejected") return ok(cardsRejectedDocument);
        if (query.get("group_by") === "resource") return ok(cardsPendingResourceDocument);
        if (query.get("group_by") === "review") return ok(cardsPendingReviewDocument);
        return ok(state.drifted ? cardsPendingDriftDocument : cardsPendingProjectDocument);
      }
      if (method === "POST" && clean === `${BASE}/approve`) {
        if (state.denied) {
          // The router's own answer to a session without the write, named in
          // src/construction_pm/http/status_update_routes.py's privilege gate.
          return refusal("STATUS_UPDATE_WRITE_NOT_AUTHORIZED", "error.status_update.write_not_authorized", {});
        }
        const ids = ((args[0] ?? {}) as { update_ids?: string[] }).update_ids ?? [];
        return ok(ids.includes("TDSU-A-1") && ids.includes("TDSU-A-2") ? approveRefusedDocument : approveAppliedDocument);
      }
      if (method === "POST" && clean === `${BASE}/reject`) return ok(rejectedDocument);
      if (method === "POST" && clean === `${BASE}/hold`) return ok(holdDocument);
      if (method === "POST" && clean === `${BASE}/remove-hold`) return ok(removeHoldDocument);
      if (method === "POST" && clean === `${BASE}/override`) return ok(overrideDocument);
      if (method === "POST" && clean === `${BASE}/submit`) return ok(submitDocument);
      const tail = clean.slice(BASE.length + 1);
      const [, sub] = tail.split("/");
      if (sub === "reviewers") return ok(reviewersDocument);
      if (sub === "discussion") {
        return method === "POST"
          ? String(((args[0] ?? {}) as { body?: string }).body ?? "").trim().length === 0
            ? refusal("EMPTY_DISCUSSION_ENTRY", "error.status_update.empty_discussion_entry", {})
            : ok(discussionPostDocument)
          : ok(discussionDocument);
      }
      if (sub === "email") return ok(emailDocument);
      if (sub === undefined) return ok(detailsDocument);
      return refusal("UNKNOWN_ACTION", "error.status_update.unknown_action", { action: tail });
    };
  return {
    calls,
    flags: state,
    release: () => {
      for (const resolve of parked.splice(0, parked.length)) resolve();
    },
    transport: { delete: send("GET"), get: send("GET"), post: send("POST"), put: send("POST") } as unknown as ApiTransport,
  };
}

const ok = (data: unknown): ApiResult<unknown> => ({ data, ok: true });

// --------------------------------------------------------------------------- the fake host

type Listener = (event: { target: unknown }) => void;

type FakeNode = {
  attrs: Record<string, string>;
  children: FakeNode[];
  className: string;
  dataset: Record<string, string>;
  innerHTML: string;
  open: boolean;
  parent: FakeNode | null;
  tagName: string;
  addEventListener: (type: string, fn: Listener) => void;
  append: (...kids: FakeNode[]) => void;
  close: () => void;
  dispatch: (type: string, target: unknown) => void;
  getAttribute: (name: string) => string | null;
  querySelector: (selector: string) => FakeNode | null;
  querySelectorAll: (selector: string) => FakeNode[];
  remove: () => void;
  setAttribute: (name: string, value: string) => void;
  showModal: () => void;
};

const camel = (attribute: string): string =>
  attribute.replace(/-([a-z0-9])/g, (_all, letter: string) => letter.toUpperCase());

type Selector = { key: string; value: string | null };

/**
 * This window asks for its controls by data attribute only — `[data-su-action]`, sometimes with the
 * action spelled out (`[data-su-action='close-dialog']`), and its inputs come as comma-separated lists.
 * Those two shapes are all the fake has to answer.
 */
function selectors(selector: string): Selector[] {
  const out: Selector[] = [];
  for (const part of selector.split(",")) {
    const match = /\[data-([\w-]+)(?:=(['"]?)([^'"\]]*)\2?)?\]/.exec(part.trim());
    if (match !== null) out.push({ key: camel(match[1]), value: match[3] ?? null });
  }
  return out;
}

const holds = (dataset: Record<string, string>, selector: Selector): boolean =>
  dataset[selector.key] !== undefined &&
  (selector.value === null || dataset[selector.key] === selector.value);

const hits = (dataset: Record<string, string>, selector: string): boolean =>
  selectors(selector).some((one) => holds(dataset, one));

function fakeElement(tagName: string): FakeNode {
  const listeners = new Map<string, Listener[]>();
  const node: FakeNode = {
    attrs: {},
    children: [],
    className: "",
    dataset: {},
    innerHTML: "",
    open: false,
    parent: null,
    tagName,
    addEventListener: (type, fn) => {
      const list = listeners.get(type) ?? [];
      list.push(fn);
      listeners.set(type, list);
    },
    append: (...kids) => kids.forEach((kid) => {
      kid.parent = node;
      node.children.push(kid);
    }),
    close: () => {
      node.open = false;
      listeners.get("close")?.forEach((fn) => fn({ target: node }));
    },
    dispatch: (type, target) => listeners.get(type)?.forEach((fn) => fn({ target })),
    getAttribute: (name) => node.attrs[name] ?? null,
    querySelector: (selector) => node.querySelectorAll(selector)[0] ?? null,
    querySelectorAll: (selector) => {
      const found: FakeNode[] = [];
      const walk = (from: FakeNode): void => {
        from.children.forEach((child) => {
          if (hits(child.dataset, selector)) found.push(child);
          walk(child);
        });
      };
      walk(node);
      return found;
    },
    remove: () => {
      const parent = node.parent;
      const index = parent === null ? -1 : parent.children.indexOf(node);
      if (index >= 0 && parent !== null) parent.children.splice(index, 1);
    },
    setAttribute: (name, value) => {
      node.attrs[name] = value;
    },
    showModal: () => {
      node.open = true;
    },
  };
  // A real element drops its children when its innerHTML is written, and the window paints by writing
  // innerHTML over its own surface, so the fake has to forget the panels it replaced.
  let html = "";
  Object.defineProperty(node, "innerHTML", {
    configurable: true,
    get: () => html,
    set: (value: string) => {
      html = value;
      node.children.length = 0;
    },
  });
  return node;
}

type TargetOptions = { checked?: boolean; value?: string };

function fakeTarget(dataset: Record<string, string>, options: TargetOptions = {}): unknown {
  const node: Record<string, unknown> = {
    checked: options.checked ?? false,
    dataset,
    value: options.value ?? "",
    closest: (selector: string) => (hits(dataset, selector) ? node : null),
    matches: (selector: string) => hits(dataset, selector),
  };
  return node;
}

// The window paints its surface layer, and the dialog its `<dialog>`, through `document`, so the fake
// tree has to be reachable as the global the product code expects. Each mount gets its own host; the
// body is shared because the dialog entrance is about replacing the dialog that is already there.
const documentBody = fakeElement("body");
const domHolder = globalThis as unknown as { document?: unknown };
domHolder.document = {
  body: documentBody,
  createElement: (tag: string) => fakeElement(tag),
  querySelectorAll: (selector: string) => documentBody.querySelectorAll(selector),
};

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));

type Opened = {
  applied: () => number;
  calls: Call[];
  change: (dataset: Record<string, string>, options?: TargetOptions) => Promise<void>;
  click: (dataset: Record<string, string>, options?: TargetOptions) => Promise<void>;
  flags: ServerFlags;
  html: () => string;
  input: (dataset: Record<string, string>, options?: TargetOptions) => Promise<void>;
  release: () => void;
};

async function open(options: {
  blocked?: boolean;
  denied?: boolean;
  drifted?: boolean;
  hangReads?: boolean;
  locale?: string;
  projectName?: string;
} = {}): Promise<Opened> {
  const server = fixtureServer({
    blocked: options.blocked ?? false,
    denied: options.denied ?? false,
    drifted: options.drifted ?? false,
    hangReads: options.hangReads ?? false,
  });
  const host = fakeElement("div");
  let applied = 0;
  mountWorkspaceStatusUpdatePage(host as unknown as HTMLElement, {
    transport: server.transport,
    context,
    locale: options.locale ?? "en",
    projectName: options.projectName,
    onApplied: () => {
      applied += 1;
    },
  });
  const surface = host.children[0];
  assert.ok(surface !== undefined, "the window mounted no surface");
  const fire = async (type: string, dataset: Record<string, string>, target: TargetOptions = {}): Promise<void> => {
    surface.dispatch(type, fakeTarget(dataset, target));
    await settle();
    await settle();
  };
  await settle();
  await settle();
  return {
    applied: () => applied,
    calls: server.calls,
    change: (dataset, target) => fire("change", dataset, target),
    click: (dataset, target) => fire("click", dataset, target),
    flags: server.flags,
    html: () => surface.innerHTML,
    input: (dataset, target) => fire("input", dataset, target),
    release: server.release,
  };
}

// --------------------------------------------------------------------------- reading the painted html

function chunk(html: string, pattern: RegExp, label: string): string {
  const match = pattern.exec(html);
  assert.ok(match !== null, `nothing painted for ${label}`);
  return match[0];
}

function attribute(html: string, pattern: RegExp, name: string, label: string): string {
  const tag = chunk(html, pattern, label);
  return new RegExp(`${name}="([^"]*)"`).exec(tag)?.[1] ?? "";
}

const buttonTag = (action: string): RegExp =>
  new RegExp(`<button[^>]*data-su-action="${action}"[^>]*>`);

const isDisabled = (html: string, action: string): boolean =>
  chunk(html, buttonTag(action), `${action} button`).includes("disabled");

const buttonTitle = (html: string, action: string): string =>
  attribute(html, buttonTag(action), "title", `${action} button`);

const notice = (html: string): { kind: string; message: string } => {
  const tag = chunk(html, /<p class="cp-register-notice cp-su-notice is-\w+"[^>]*data-su-notice="">[^<]*/, "notice");
  const kind = /is-(\w+)/.exec(tag)?.[1] ?? "";
  return { kind, message: tag.slice(tag.indexOf(">", tag.indexOf("data-su-notice")) + 1) };
};

const cardOrder = (html: string): string[] =>
  [...html.matchAll(/data-su-card="([^"]+)"/g)].map((match) => match[1]);

/**
 * One painted change row, read as the three columns Ch.14 prints plus the reason the window stamps
 * beside the New value.
 *
 * The window writes its markup with newlines between the cells, so the row is compared as parsed text
 * rather than as an adjacency of tags.
 */
function changeCells(html: string, field: string): { label: string; new: string; old: string; reason: string } {
  const row = chunk(html, new RegExp(`<tr data-su-change="${field}">[\\s\\S]*?</tr>`), `${field} row`);
  const cells = [...row.matchAll(/<(?:th|td)[^>]*>([\s\S]*?)<\/(?:th|td)>/g)].map((cell) => cell[1]);
  const printed = cells[2] ?? "";
  return {
    label: (cells[0] ?? "").trim(),
    new: printed.replace(/<small>[\s\S]*?<\/small>/, "").trim(),
    old: (cells[1] ?? "").trim(),
    reason: /<small>([^<]*)<\/small>/.exec(printed)?.[1] ?? "",
  };
}

const postedBody = (calls: Call[], method: "GET" | "POST", tail: string): Record<string, unknown> => {
  const call = [...calls].reverse().find((entry) => entry.method === method && entry.path.split("?")[0] === `${BASE}${tail}`);
  assert.ok(call !== undefined, `no ${method} ${tail} was posted`);
  return (call.body ?? {}) as Record<string, unknown>;
};

const paths = (calls: Call[]): string[] => calls.map((call) => `${call.method} ${call.path}`);

// --------------------------------------------------------------------------- one open

test("one open reads the vocabulary, the cards and the project list — in that order", async () => {
  const win = await open({ projectName: "Tower Phase 1" });
  assert.deepEqual(paths(win.calls), [
    `GET ${BASE}`,
    // "en" is the router's own default, so the catalogue is read without a query for it.
    `GET ${BASE}/catalogue`,
    `GET ${BASE}/cards?state=pending&group_by=project`,
    `GET ${BASE}/projects`,
  ]);
  const html = win.html();
  assert.ok(html.includes("Status Updates"), "the window's own title is the catalogue's");
  assert.ok(html.includes(">Tower Phase 1<"), "the shell's project title is what the header prints");
  // Ch.14's Project List counts and the group's own count are the router's numbers, copied through.
  assert.ok(html.includes(`<b data-su-view-count="pending">${cardsPendingProjectDocument.counts.pending}</b>`));
  assert.ok(html.includes(`<b data-su-view-count="rejected">${cardsPendingProjectDocument.counts.rejected}</b>`));
  assert.ok(html.includes('data-su-region="projects"'));
  assert.ok(html.includes("data-su-project=\"P1\""));
  assert.deepEqual(cardOrder(html), ["TDSU-A-2", "TDSU-A-1"], "the server's order, not re-sorted here");
  assert.ok(html.includes('<span class="cp-su-wbs">WBS: W2</span>'), "the card prints the register's WBS");
  // The Old column of a null date is the em dash the window uses for "not stated", never an empty cell
  // that a reviewer could read as zero, and the New column is the submitted value verbatim.
  assert.deepEqual(changeCells(html, "actual_start"), { label: "Actual Start", new: "2026-12-05", old: "—", reason: "" });
  assert.deepEqual(changeCells(html, "percent_complete"), { label: "Percent Complete", new: "55", old: "10.0", reason: "" });
});

test("the toolbar is Ch.14's, with the catalogue's captions beside the router's counts", async () => {
  const win = await open();
  const html = win.html();
  // The three filters are the view radios, and Pending is the one the window opens on.
  for (const view of ["pending", "held", "rejected"]) {
    const tag = chunk(
      html,
      new RegExp(`<input type="radio" name="cp-su-view" data-su-view="${view}"[^>]*>`),
      `${view} radio`,
    );
    assert.equal(tag.includes("checked"), view === "pending", `${view} radio checked only for the open view`);
  }
  assert.ok(html.includes('<option value="project" selected>Projects</option>'));
  assert.ok(html.includes("<option value=\"resource\">Resources</option>"));
  assert.ok(html.includes("<option value=\"review\">Review</option>"));
  assert.ok(chunk(html, /<input type="checkbox" data-su-field="newest-first"[^>]*>/, "newest box").includes("checked"));
  assert.ok(html.includes('data-su-field="project-search"'));
  assert.ok(html.includes('data-su-field="card-search"'));
  // Ch.11's privilege sentence is printed, because the window read states it rather than the client.
  assert.ok(html.includes("project.add_edit_activities_except_relationships"));
});

test("a Persian locale paints the router's Persian captions", async () => {
  const win = await open({ locale: "fa-IR" });
  // The shell's Persian tag is "fa-IR" (workspace-localization.ts:118), and the router answers any `fa`
  // prefix with the same catalogue the dump captured under `?locale=fa`.
  assert.ok(win.calls.some((call) => call.path === `${BASE}/catalogue?locale=fa-IR`), "the catalogue is asked in the shell's locale");
  const html = win.html();
  assert.ok(html.includes("بروزرسانی‌های وضعیت"), "the title comes from the catalogue");
  for (const caption of ["تأیید", "رد", "نگه‌داشت", "برداشتن نگه‌داشت", "بازنویسی"]) {
    assert.ok(html.includes(caption), `${caption} is printed on its own button`);
  }
  assert.equal(attribute(html, /<span class="cp-su-state"[^>]*>/, "data-su-state-chip", "state chip"), "pending");
  assert.ok(html.includes(">در انتظار</span>"), "the card's state chip is the catalogue's word");
  assert.ok(html.includes('<option value="project" selected>پروژه‌ها</option>'));
  // The caption the review rule states is the card's own sentence from the window read, and the
  // window's fixed prose is translated too: nothing English is left standing between Persian captions.
  assert.ok(html.includes("هر یک از بازبینان می‌تواند تأیید کند"));
  assert.ok(html.includes("یک یا چند کارت انتخاب کنید."), "the disabled tooltip speaks Persian as well");
});

// --------------------------------------------------------------------------- what may be clicked

test("nothing is offered before a card is marked, and the two printed rules say why", async () => {
  const win = await open();
  for (const action of ["approve", "reject", "hold", "remove_hold", "override"]) {
    assert.equal(isDisabled(win.html(), action), true, `${action} with no marked card`);
    assert.equal(buttonTitle(win.html(), action), "Select one or more status update cards.");
  }
  await win.click({ suSelect: "TDSU-A-1" });
  assert.equal(win.html().includes('data-su-selected-count="">1'), true);
  for (const action of ["approve", "reject", "hold", "override"]) {
    assert.equal(isDisabled(win.html(), action), false, `${action} with one marked card`);
    assert.equal(buttonTitle(win.html(), action), "");
  }
  // Ch.14: "Remove Hold … only available in Held view."
  assert.equal(isDisabled(win.html(), "remove_hold"), true);
  assert.equal(buttonTitle(win.html(), "remove_hold"), "This button is only available in Held view.");
});

test("the Held view flips the two rules, and a card that left the view leaves the selection", async () => {
  const win = await open();
  await win.click({ suSelect: "TDSU-A-1" });
  await win.click({ suView: "held" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/cards?state=held&group_by=project`));
  assert.equal(win.html().includes('data-su-selected-count="">0'), true, "TDSU-A-1 is not in the held read");
  // Ch.14 prints one rule per button: Hold belongs to Pending, Remove Hold to Held. With a held card
  // marked the first names its view and the second is free, which is the flip in each direction.
  await win.click({ suSelect: "TDSU-A-2" });
  assert.equal(isDisabled(win.html(), "remove_hold"), false, "Remove Hold works on a held card");
  assert.equal(buttonTitle(win.html(), "hold"), "This button is only available in Pending view.");
  assert.equal(isDisabled(win.html(), "hold"), true);
  assert.deepEqual(cardOrder(win.html()), ["TDSU-A-2"]);
  assert.ok(win.html().includes('<span class="cp-su-state" data-su-state-chip="held">Held</span>'));
});

test("marked cards keep the click order, and Select All keeps the list's own", async () => {
  const win = await open();
  await win.click({ suSelect: "TDSU-A-2" });
  await win.click({ suSelect: "TDSU-A-1" });
  assert.equal(win.html().includes('data-su-selected-count="">2'), true);
  await win.click({ suAction: "hold" });
  assert.deepEqual(postedBody(win.calls, "POST", "/hold").update_ids, ["TDSU-A-2", "TDSU-A-1"]);
  await win.click({ suAction: "clear-all" });
  assert.equal(win.html().includes('data-su-selected-count="">0'), true);
  await win.click({ suAction: "select-all" });
  assert.equal(win.html().includes('data-su-selected-count="">2'), true);
  await win.click({ suAction: "hold" });
  assert.deepEqual(postedBody(win.calls, "POST", "/hold").update_ids, ["TDSU-A-2", "TDSU-A-1"]);
});

test("a blank selection cannot reach a write, whatever the button says", async () => {
  const win = await open();
  // The buttons are disabled, and a click that arrives anyway (a stale focus, a scripted click) still
  // names the missing step rather than posting an empty batch.
  await win.click({ suAction: "approve" });
  assert.equal(win.calls.some((call) => call.method === "POST"), false);
  assert.equal(notice(win.html()).kind, "warn");
  assert.equal(notice(win.html()).message, "Select one or more status update cards.");
});

// --------------------------------------------------------------------------- grouping

test("Group By re-reads the same cards under the router's own groups", async () => {
  const win = await open();
  await win.change({ suField: "group-by" }, { value: "resource" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/cards?state=pending&group_by=resource`));
  assert.deepEqual(
    [...win.html().matchAll(/data-su-group="([^"]+)"/g)].map((match) => match[1]),
    ["R-1", "R-2"],
  );
  await win.change({ suField: "group-by" }, { value: "review" });
  assert.ok(win.html().includes('data-su-group="review_required"'));
  assert.ok(win.html().includes("Review Required"), "the group heading is the label the router answered");
});

test("Search narrows the read without inventing a filter the router does not have", async () => {
  const win = await open();
  await win.input({ suField: "card-search" }, { value: " A-1 " });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/cards?state=pending&group_by=project&search=A-1`));
  await win.input({ suField: "card-search" }, { value: "   " });
  assert.equal(
    win.calls.filter((call) => call.path.startsWith(`${BASE}/cards`)).at(-1)?.path,
    `${BASE}/cards?state=pending&group_by=project`,
    "a blank box is no search at all",
  );
  await win.change({ suField: "newest-first" }, { checked: false });
  assert.ok(
    win.calls.some((call) => call.path === `${BASE}/cards?state=pending&group_by=project&newest=no`),
    "the router's default order only has to be left",
  );
});

// --------------------------------------------------------------------------- the four card buttons

test("More… paints the dates the router named and says where each register came from", async () => {
  const win = await open();
  await win.click({ suAction: "more", suUpdate: "TDSU-A-1" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/TDSU-A-1`));
  const html = win.html();
  assert.ok(html.includes('data-su-panel="more"'));
  assert.ok(chunk(html, /<dl data-su-more-dates="">[\s\S]*?<\/dl>/, "the date register").includes("2026-12-19T13:00:00+00:00"));
  // Held and Rejected dates are only printed when the card says they are available: an empty string is
  // not a date, and neither is a guess.
  const dates = chunk(html, /<dl data-su-more-dates="">[\s\S]*?<\/dl>/, "the date register");
  assert.equal((dates.match(/<dd>—<\/dd>/g) ?? []).length >= 4, true, "the unset dates stay dashes");
  assert.ok(html.includes('<small data-su-codes-from="">code-assignments</small>'));
  assert.ok(html.includes('<small data-su-udfs-from="">udf-values</small>'));
  assert.ok(chunk(html, /<table class="cp-admin-table" data-su-more-codes="">[\s\S]*?<\/table>/, "codes table")
    .includes("none"));
});

test("Reviewers prints the rule the card states and the log it was given", async () => {
  const win = await open();
  await win.click({ suAction: "reviewers", suUpdate: "TDSU-A-1" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/TDSU-A-1/reviewers`));
  const html = win.html();
  assert.ok(chunk(html, /<p data-su-rule-label="">[^<]*</, "rule label").includes("Any one assigned reviewer can approve"));
  const log = chunk(html, /<table class="cp-admin-table" data-su-review-log="">[\s\S]*?<\/table>/, "review log");
  assert.ok(log.includes("no action recorded"), "an untouched card states that, rather than showing an empty table");
  assert.ok(html.includes(">rev-1</dd>") && html.includes(">rev-1, rev-2</dd>"));
});

test("the discussion panel filters and sorts through the router's own query", async () => {
  const win = await open();
  await win.click({ suAction: "discussion", suUpdate: "TDSU-A-1" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/TDSU-A-1/discussion?show=all&order=newest`));
  assert.deepEqual(
    [...win.html().matchAll(/data-su-entry="([^"]+)"/g)].map((match) => match[1]),
    ["D-2", "D-1"],
  );
  const postButton = (): string =>
    chunk(win.html(), /<button type="button" data-su-action="post"[^>]*>/, "post button");
  // The painted button stays clickable while the box is empty, because the only way to change the
  // painted `disabled` would be a repaint that destroys the textarea the reviewer is writing in. The
  // blank note is refused instead — by the client, in the router's own words, without a round trip.
  assert.equal(postButton().includes("disabled"), false);
  await win.click({ suAction: "post" });
  assert.equal(
    win.calls.some((call) => call.method === "POST" && call.path.includes("/discussion")),
    false,
    "an empty note is not sent",
  );
  assert.equal(notice(win.html()).message, "EMPTY_DISCUSSION_ENTRY");
  await win.input({ suField: "discussion-draft" }, { value: "restate please" });
  await win.click({ suAction: "post" });
  assert.deepEqual(postedBody(win.calls, "POST", "/TDSU-A-1/discussion"), { body: "restate please" });
  assert.equal(notice(win.html()).message, "Entry posted.");
  // A post is followed by a re-read, so what appears is what the register now holds; the refused blank
  // note re-reads too, which is what puts the thread back on the screen instead of the typed text.
  const discussionCalls = win.calls.filter((call) => call.path.startsWith(`${BASE}/TDSU-A-1/discussion`));
  assert.deepEqual(discussionCalls.map((call) => call.method), ["GET", "GET", "POST", "GET"]);
  await win.change({ suField: "discussion-order" }, { value: "oldest" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/TDSU-A-1/discussion?show=all&order=oldest`));
  await win.change({ suDiscussionShow: "sent" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/TDSU-A-1/discussion?show=sent&order=oldest`));
});

test("Send Email prefills the submitter and reports the request as recorded, not delivered", async () => {
  const win = await open();
  await win.click({ suAction: "email", suUpdate: "TDSU-A-2" });
  const html = win.html();
  assert.equal(
    attribute(html, /<input type="text" data-su-field="recipients"[^>]*>/, "value", "recipients box"),
    cardsPendingProjectDocument.groups[0].cards[0].submitted_user,
  );
  await win.input({ suField: "email-note" }, { value: "please restate" });
  await win.click({ suAction: "send-email" });
  assert.deepEqual(postedBody(win.calls, "POST", "/TDSU-A-2/email"), {
    note: "please restate",
    recipients: ["team-1"],
  });
  const again = notice(win.html());
  assert.equal(again.kind, "warn");
  assert.equal(again.message, "Recorded against the card; delivered: false.");
});

// --------------------------------------------------------------------------- the two panels

test("Reject collects a reason against each changed field and posts the marked cards", async () => {
  const win = await open();
  await win.click({ suAction: "select-all" });
  await win.click({ suAction: "reject" });
  assert.ok(win.html().includes('data-su-panel="reject"'));
  assert.deepEqual(
    [...win.html().matchAll(/data-su-reject-reason="([^"]+)"/g)].map((match) => match[1]),
    ["actual_start", "percent_complete"],
    "one row per field the cards propose, taken from the router's row order",
  );
  await win.input({ suField: "reason", suReasonField: "percent_complete" }, { value: " physical progress says otherwise " });
  await win.input({ suField: "comments" }, { value: "not supported by the site report" });
  await win.change({ suField: "notify" }, { checked: true });
  await win.click({ suAction: "confirm-reject" });
  assert.deepEqual(postedBody(win.calls, "POST", "/reject"), {
    comments: "not supported by the site report",
    notify: true,
    reasons: { percent_complete: "physical progress says otherwise" },
    update_ids: ["TDSU-A-2", "TDSU-A-1"],
  });
  // The panel is gone and the receipt took its place, then the list was re-read.
  assert.equal(win.html().includes('data-su-panel="reject"'), false);
  assert.ok(win.html().includes('data-su-region="receipt"'));
  assert.ok(win.html().includes("2 of 2 status updates processed."));
  const rejected = cardsRejectedDocument.groups[0].cards[0];
  assert.equal(rejected.state, "rejected", "the register now files both cards under Rejected");
});

test("the Rejected view prints each field's reason beside the value it was given for", async () => {
  const win = await open();
  await win.click({ suView: "rejected" });
  assert.ok(win.calls.some((call) => call.path === `${BASE}/cards?state=rejected&group_by=project`));
  const card = cardsRejectedDocument.groups[0].cards[0];
  assert.deepEqual(changeCells(win.html(), "percent_complete"), {
    label: "Percent Complete",
    new: card.changes[1].proposed,
    old: card.changes[1].old,
    reason: `reason: ${card.changes[1].rejection_reason}`,
  });
  // Ch.14 prints one reason per rejected field; a field the reviewer rejected without a reason says
  // nothing rather than carrying the other field's sentence over.
  assert.deepEqual(changeCells(win.html(), "actual_start"), {
    label: "Actual Start",
    new: card.changes[0].proposed,
    old: "—",
    reason: "",
  });
});

test("Override edits the New column, sends only what the reviewer typed, and keeps the card pending", async () => {
  const win = await open();
  await win.click({ suSelect: "TDSU-A-1" });
  await win.click({ suAction: "override" });
  const panel = chunk(win.html(), /<section data-su-override-card="TDSU-A-1">[\s\S]*?<\/section>/, "override card");
  assert.ok(panel.includes('data-su-override-target="percent_complete" value="55"'), "the box starts at the proposed value");
  assert.ok(panel.includes('data-su-override-target="actual_start" value="2026-12-05"'));
  await win.input(
    { suField: "override", suOverrideUpdate: "TDSU-A-1", suOverrideTarget: "percent_complete" },
    { value: " 47.5 " },
  );
  await win.change({ suField: "notify" }, { checked: true });
  await win.click({ suAction: "confirm-override" });
  assert.deepEqual(postedBody(win.calls, "POST", "/override"), {
    notify: true,
    update_ids: ["TDSU-A-1"],
    values: { "TDSU-A-1": { percent_complete: "47.5" } },
  });
  // Ch.11: "After you have changed the data entered for the update, you can later approve the update",
  // so the card is still in the Pending view and its receipt says pending rather than applied.
  assert.ok(win.html().includes('data-su-receipt="TDSU-A-1"'));
  assert.ok(chunk(win.html(), /<li data-su-receipt="TDSU-A-1">[^<]*/, "override receipt").includes("pending"));
  assert.deepEqual(cardOrder(win.html()), ["TDSU-A-2", "TDSU-A-1"]);
});

test("Submit is CUBI's stand-in for the Team Member half of Ch.11 and says so", async () => {
  const win = await open();
  await win.click({ suAction: "open-submit" });
  assert.ok(win.html().includes("CUBI has no P6 Team Member module"), "the panel is honest about what it is");
  await win.input({ suField: "submit-activity" }, { value: " A-1 " });
  await win.input({ suField: "submit-revision" }, { value: "4" });
  await win.input({ suField: "submit-percent" }, { value: " 55 " });
  await win.input({ suField: "submit-note" }, { value: "rev-1, rev-2" });
  await win.click({ suAction: "confirm-submit" });
  assert.deepEqual(postedBody(win.calls, "POST", "/submit"), {
    activity_id: "A-1",
    expected_revision: 4,
    proposed: { percent_complete: "55" },
    required_reviewer_ids: ["rev-1", "rev-2"],
    reviewer_ids: ["rev-1", "rev-2"],
  });
  assert.ok(win.html().includes("TDSU-A-1-3"), "the new card id is what the receipt named");
  assert.equal(win.html().includes('data-su-panel="submit"'), false);
});

test("a submit with no activity id is refused before the network is touched", async () => {
  const win = await open();
  await win.click({ suAction: "open-submit" });
  await win.click({ suAction: "confirm-submit" });
  assert.equal(win.calls.filter((call) => call.method === "POST").length, 0);
  assert.equal(notice(win.html()).message, "An activity ID and its revision are needed.");
  // The panel stays open with its own notice, so the reviewer can type the missing id rather than
  // having to reopen the window.
  assert.ok(win.html().includes('data-su-panel="submit"'), "the panel is still on the screen");
});

test("a panel write holds its button while the route answers, and one click is one POST", async () => {
  const win = await open();
  win.flags.hangWrites = true;
  await win.click({ suAction: "open-submit" });
  await win.input({ suField: "submit-activity" }, { value: "A-1" });
  await win.input({ suField: "submit-revision" }, { value: "4" });
  await win.click({ suAction: "confirm-submit" });
  const inFlight = win.html();
  assert.ok(inFlight.includes("cp-su-busy"), "the window never says it is working");
  assert.ok(
    chunk(inFlight, /<button[^>]*data-su-action="confirm-submit"[^>]*>/, "submit button").includes("disabled"),
    "the submit button stays clickable while its own route is still answering",
  );
  // The disabled paint is the user's answer; the handler's own state.busy check is what keeps a click
  // that arrives anyway from submitting the same draft twice.
  await win.click({ suAction: "confirm-submit" });
  assert.equal(win.calls.filter((call) => call.path.endsWith("/submit")).length, 1);
  win.release();
  await settle();
  await settle();
  assert.equal(win.html().includes("cp-su-busy"), false, "the window still claims to be working after the answer");
  assert.ok(win.html().includes("TDSU-A-1-3"), "the settled write never reached the notice");
});

test("the window says it is still reading until the first answer arrives, then paints its own head", async () => {
  const win = await open({ hangReads: true });
  const waiting = win.html();
  assert.ok(
    waiting.includes('data-su-loading=""'),
    "nothing on the screen says the first read is still in flight",
  );
  // The heading is what every later read of the window keys on, so a witness that waits for it cannot
  // mistake the loading pane for a window that answered with nothing.
  assert.equal(waiting.includes("cp-su-head"), false, "the window painted its head before the route answered");
  // The list reads ride the same flag, so the test lifts it before releasing: the window's own chain is
  // window+catalogue, then cards+projects, and a still-parked second hop would leave the pane on screen.
  win.flags.hangReads = false;
  win.release();
  await settle();
  await settle();
  await settle();
  await settle();
  const painted = win.html();
  assert.equal(painted.includes("data-su-loading"), false, "the pane still claims to be reading after the answer");
  assert.ok(/<h2[^>]*>Status Updates<\/h2>/.test(painted), "the finished window painted no heading");
  assert.ok(painted.includes("TDSU-A-1"), "the finished window painted no cards");
});

// --------------------------------------------------------------------------- the receipts

test("Approve paints the write it was given, and one it was not given is not a write", async () => {
  const win = await open();
  await win.click({ suSelect: "TDSU-A-1" });
  await win.click({ suAction: "approve" });
  assert.deepEqual(postedBody(win.calls, "POST", "/approve").update_ids, ["TDSU-A-1"]);
  assert.equal(win.applied(), 1, "a batch that applied tells the shell to re-read its own data");
  const html = win.html();
  assert.ok(html.includes("1 of 1 status updates processed."));
  assert.ok(
    chunk(html, /<li data-su-receipt="TDSU-A-1-3">[^<]*/, "approve receipt").includes("TDSU-A-1-3: applied · rev 2"),
    "the revision comes from the receipt's write, not from a number the client guessed",
  );
  assert.ok(chunk(html, /<p data-su-batch-counts="">[^<]*/, "batch counts").includes("1 · applied: 1 · refused: 0"));
  // Approve re-reads, because the card left the view and the activity moved.
  assert.equal(win.calls.filter((call) => call.path.startsWith(`${BASE}/cards`)).length, 2);
});

test("a refused batch prints each card's own refusal instead of a success", async () => {
  const win = await open();
  await win.click({ suAction: "select-all" });
  await win.click({ suAction: "approve" });
  assert.equal(win.applied(), 0);
  const html = win.html();
  assert.equal(notice(html).kind, "error");
  assert.equal(notice(html).message, "None of the 2 selected status updates were processed.");
  assert.ok(chunk(html, /<li data-su-receipt="TDSU-A-1">[^<]*/, "refusal line").includes(
    "TDSU-A-1: STATE_NOT_ALLOWED (action=approve state=rejected update_id=TDSU-A-1)",
  ));
});

test("a write the session cannot make is printed with the router's code and no receipt", async () => {
  const win = await open({ denied: true });
  await win.click({ suSelect: "TDSU-A-1" });
  await win.click({ suAction: "approve" });
  const html = win.html();
  assert.equal(html.includes('data-su-region="receipt"'), false, "a refusal is not a batch");
  assert.equal(notice(html).kind, "error");
  assert.ok(notice(html).message.includes("STATUS_UPDATE_WRITE_NOT_AUTHORIZED"));
  assert.equal(win.calls.filter((call) => call.path.startsWith(`${BASE}/cards`)).length, 2, "the list is re-read anyway");
});

test("the Out-of-Date mark is the router's, and the card keeps the Old value it drifted from", async () => {
  const win = await open({ drifted: true });
  const html = win.html();
  assert.ok(chunk(html, /<article class="cp-su-card is-outdated"[^>]*>/, "drifted card").includes('data-su-card="TDSU-A-1-4"'));
  assert.ok(
    chunk(html, /<span class="cp-su-outdated" data-su-outdated="">[^<]*/, "outdated mark").includes("Out of date: percent_complete"),
  );
  // The Old column stays the value the card was submitted against, not the activity's moved number,
  // which is what makes Ch.14's "Out of Date" mark actionable rather than merely true.
  assert.deepEqual(changeCells(html, "percent_complete"), { label: "Percent Complete", new: "70", old: "55.0", reason: "" });
});

// --------------------------------------------------------------------------- refusal before a click

test("Ch.11's note is said before any button can be clicked", async () => {
  const win = await open({ blocked: true });
  const html = win.html();
  assert.ok(win.calls.some((call) => call.path === `${BASE}/cards?state=pending&group_by=project`), "the queue is still readable");
  assert.ok(chunk(html, /<p class="cp-register-notice cp-su-refusal"[^>]*data-su-region="readiness"[^>]*>[^<]*/, "readiness")
    .includes("Review is not possible now: PROJECT_CHECKED_OUT"));
  for (const action of ["approve", "reject", "hold", "remove_hold", "override"]) {
    assert.equal(isDisabled(html, action), true, `${action} while the project is checked out`);
    assert.equal(buttonTitle(html, action), "Review is not possible for this project right now.");
  }
});

test("a refused window read paints the failure pane alone, and Refresh recovers", async () => {
  const win = await failingOpen();
  const html = win.html();
  assert.ok(
    chunk(html, /<p class="cp-su-error"[^>]*data-su-region="error"[^>]*>[^<]*/, "error pane").includes("INVALID_STATE"),
  );
  assert.equal(html.includes('data-su-region="toolbar"'), false, "nothing of the register is painted over a failed read");
  assert.equal(html.includes('data-su-region="cards"'), false);
  assert.equal(isDisabled(html, "refresh"), false, "Ch.14's Refresh is the way out of the pane");
  win.flags.windowFails = false;
  await win.click({ suAction: "refresh" });
  const again = win.html();
  assert.equal(again.includes('data-su-region="error"'), false, "a read that comes back lifts the failure pane");
  assert.ok(again.includes('data-su-region="cards"'), "and lands on a live register");
  assert.deepEqual(cardOrder(again), ["TDSU-A-2", "TDSU-A-1"]);
});

// --------------------------------------------------------------------------- the dialog wrapper

test("the Tools ▸ Approvals entrance mounts one dialog, shows it, and reports its close", async () => {
  const server = fixtureServer();
  let closed = 0;
  mountWorkspaceStatusUpdateDialog({
    transport: server.transport,
    context,
    locale: "en",
    projectName: "Tower Phase 1",
    onClosed: () => {
      closed += 1;
    },
  });
  const dialogs = () => documentBody.querySelectorAll("[data-status-update-dialog]");
  const first = dialogs()[0];
  assert.ok(first !== undefined, "the entrance created no dialog");
  assert.equal(first.dataset.statusUpdateDialog, "");
  assert.equal(first.getAttribute("aria-labelledby"), "cp-status-update-heading");
  assert.equal(first.open, true, "the window is shown modally");
  assert.equal(first.className.includes("cp-modal-register"), true, "the shell's frame classes are the register's");
  assert.ok(first.children[0].children.length > 0, "the window painted inside the frame");
  assert.equal(dialogs().length, 1);
  // Ch.14's entrance is one window: opening it a second time replaces the first rather than stacking a
  // second register on the screen, and a replacement is not reported as a close the reviewer never made.
  let reopened = 0;
  mountWorkspaceStatusUpdateDialog({
    transport: server.transport,
    context,
    locale: "en",
    onClosed: () => {
      reopened += 1;
    },
  });
  assert.equal(dialogs().length, 1, "the earlier dialog was taken out of the document");
  assert.equal(closed, 0, "being replaced is not the same as being closed");
  const second = dialogs()[0];
  second.dispatch("click", fakeTarget({ suAction: "close-dialog" }));
  await settle();
  assert.equal(reopened, 1, "the close event is what reports the dialog to the shell");
  assert.equal(documentBody.children.length, 0, "and the frame leaves the document with it");
});

// --------------------------------------------------------------------------- the module's own helpers

test("the visible cards are the groups' own order, flattened", () => {
  const list = cardsPendingResourceDocument as unknown as StatusUpdateCardList;
  assert.deepEqual(statusUpdateVisibleCards(list).map((card) => card.update_id), ["TDSU-A-1", "TDSU-A-2"]);
  assert.deepEqual(statusUpdateVisibleCards(null), []);
  assert.deepEqual(statusUpdateToggleSelection([], "  "), []);
  assert.deepEqual([...statusUpdateToggleSelection(["TDSU-A-1"], "TDSU-A-2")], ["TDSU-A-1", "TDSU-A-2"]);
  assert.deepEqual([...statusUpdateToggleSelection(["TDSU-A-1", "TDSU-A-2"], "TDSU-A-1")], ["TDSU-A-2"]);
});

test("the New column the window prints is the override when there is one", () => {
  const card = overrideDocument.receipts[0] as unknown as StatusUpdateRow;
  assert.deepEqual(
    statusUpdateChangeRows(card.changes as unknown as StatusUpdateCard["changes"]).map(
      (row) => [row.field, row.label, row.old, row.proposed, row.reason],
    ),
    [
      ["actual_start", "Actual Start", "", "2026-12-05", ""],
      ["percent_complete", "Percent Complete", "10.0", "47.5", ""],
    ],
    "the typed override is what the card states as New, and a null old is an empty string here",
  );
});

test("the Override body sends only the boxes the reviewer actually changed", () => {
  const card = cardsPendingProjectDocument.groups[0].cards[0] as unknown as StatusUpdateRow;
  assert.deepEqual(statusUpdateOverrideBody([card], {}), {});
  // A box left exactly as the card states it is not a change, so it is not sent.
  assert.deepEqual(
    statusUpdateOverrideBody([card], { "TDSU-A-2": { percent_complete: "55", actual_start: "2026-12-05" } }),
    {},
  );
  // An emptied box against a card that did state a value is a change; against a card that stated
  // nothing it is the same value, so only the first is sent, and as null.
  assert.deepEqual(statusUpdateOverrideBody([card], { "TDSU-A-2": { percent_complete: "" } }), {
    "TDSU-A-2": { percent_complete: null },
  });
  assert.deepEqual(statusUpdateOverrideBody([card], { "TDSU-A-2": { actual_start: "", percent_complete: " 61 " } }), {
    "TDSU-A-2": { actual_start: null, percent_complete: "61" },
  });
});

test("a panel acts on the cards it names, not on whatever is still marked", () => {
  assert.deepEqual(statusUpdatePanelTargets({ kind: "reject", updateIds: ["TDSU-A-1"] }, ["TDSU-A-2"]), [
    "TDSU-A-1",
  ]);
  assert.deepEqual(statusUpdatePanelTargets({ kind: "more", updateId: "TDSU-A-2" }, ["TDSU-A-1"]), ["TDSU-A-2"]);
  assert.deepEqual(statusUpdatePanelTargets({ kind: "none" }, ["TDSU-A-1", "TDSU-A-2"]), ["TDSU-A-1", "TDSU-A-2"]);
  assert.deepEqual(statusUpdatePanelTargets({ kind: "none" }, []), []);
  assert.deepEqual(statusUpdatePanelTargets({ kind: "submit" }, [], " TDSU-A-1 "), ["TDSU-A-1"]);
});

test("each half of a receipt prints what it actually knows", async () => {
  const say = (english: string): string => english;
  // The lines are read from the receipts the API layer parses out of the captured answers, so the two
  // halves here are the two shapes the register really returned rather than reconstructions of them.
  const receiptsFrom = async (
    read: () => Promise<ApiResult<unknown>>,
  ): Promise<StatusUpdateReceipt[]> => {
    const result = await read();
    assert.equal(result.ok, true, "the captured answer parses");
    return ((result.data as { receipts: StatusUpdateReceipt[] }).receipts ?? []);
  };
  const applied = await receiptsFrom(() =>
    approveStatusUpdates(answered(approveAppliedDocument), context, ["TDSU-A-1-3"]));
  assert.equal(statusUpdateReceiptLine(applied[0], say), "TDSU-A-1-3: applied · rev 2");
  const held = await receiptsFrom(() =>
    holdStatusUpdates(answered(holdDocument), context, ["TDSU-A-2"]));
  assert.equal(
    statusUpdateReceiptLine(held[0], say),
    "TDSU-A-2: held",
    "a hold is not an apply, so its line names the state the row came back in",
  );
  const refused = await receiptsFrom(() =>
    approveStatusUpdates(answered(approveRefusedDocument), context, ["TDSU-A-1", "TDSU-A-2"]));
  assert.equal(
    statusUpdateReceiptLine(refused[0], say),
    "TDSU-A-1: STATE_NOT_ALLOWED (action=approve state=rejected update_id=TDSU-A-1)",
  );
});

test("the printed button rule is the whole reason a control is grey", () => {
  const say = (english: string): string => english;
  assert.equal(statusUpdateDisabledReason("hold", "held", 1, say), "This button is only available in Pending view.");
  assert.equal(statusUpdateDisabledReason("remove_hold", "pending", 1, say), "This button is only available in Held view.");
  assert.equal(statusUpdateDisabledReason("approve", "rejected", 0, say), "Select one or more status update cards.");
  assert.equal(statusUpdateDisabledReason("approve", "pending", 2, say), "");
  assert.equal(statusUpdateDisabledReason("override", "held", 1, say), "");
});

// --------------------------------------------------------------------------- helpers used above

type Failing = {
  calls: Call[];
  click: (dataset: Record<string, string>) => Promise<void>;
  flags: { windowFails: boolean };
  html: () => string;
};

/** The window opened against a read that is refused, so the failure pane is what mounts. */
async function failingOpen(): Promise<Failing> {
  const flags = { windowFails: true };
  const calls: Call[] = [];
  const answer = (path: string): ApiResult<unknown> => {
    const clean = path.split("?")[0];
    if (clean === BASE) {
      return flags.windowFails
        ? {
            error: {
              available_actions: [],
              code: "INVALID_STATE",
              details: { state: "archived" },
              message_key: "error.status_update.invalid_state",
              retryable: false,
            },
            ok: false,
          }
        : ok(windowDocument);
    }
    if (clean === `${BASE}/catalogue`) return ok(catalogueEnDocument);
    if (clean === `${BASE}/cards`) return ok(cardsPendingProjectDocument);
    return ok(projectsDocument);
  };
  const transport = {
    get: async (path: string): Promise<ApiResult<unknown>> => {
      calls.push({ method: "GET", path });
      return answer(path);
    },
    post: async (path: string, body?: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "POST", path });
      return ok({});
    },
  } as unknown as ApiTransport;
  const host = fakeElement("div");
  mountWorkspaceStatusUpdatePage(host as unknown as HTMLElement, {
    transport,
    context,
    locale: "en",
    projectName: "Tower Phase 1",
  });
  const surface = host.children[0];
  await settle();
  await settle();
  return {
    calls,
    click: async (dataset: Record<string, string>): Promise<void> => {
      surface.dispatch("click", fakeTarget(dataset));
      await settle();
      await settle();
    },
    flags,
    html: () => surface.innerHTML,
  };
}

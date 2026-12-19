/**
 * The Top-Down Estimation client against the documents the Python router really answers.
 *
 * Every fixture below was captured from the composed application, so a wire change on either side
 * is a red test on the other rather than a silent one. What this file judges is the part only the
 * client owns: that the dialog sends the estimate the server reads (``units`` for Prior Experience,
 * the function-point trio for Function Point, ``adjustment_percent`` only when Ch.11's checkbox is
 * marked), that a preview is refused once a control it was computed from moves, and that a document
 * which is not the contract stops here instead of painting an empty dialog.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  TOP_DOWN_ESTIMATION_API_VERSION,
  TOP_DOWN_LIST_LIMIT_DEFAULT,
  TOP_DOWN_LIST_LIMIT_MAX,
  applySavedTopDownEstimate,
  applyTopDownEstimate,
  calculateTopDownFunctionPoints,
  deleteTopDownWeight,
  listTopDownHistory,
  loadTopDownCatalogue,
  loadTopDownRow,
  loadTopDownWeights,
  openTopDownEstimate,
  parseTopDownRow,
  planTopDownEstimate,
  putTopDownWeights,
  saveTopDownEstimate,
  topDownEstimateBody,
  topDownEstimationPath,
  topDownExclusionReasons,
  topDownListLimit,
  topDownMethodValue,
  topDownMissingField,
  topDownPlanIsCurrent,
  topDownResourceClassValue,
  topDownWeightScopeKind,
  topDownWeightsBody,
  topDownWrittenIds,
} from "./top-down-estimation-api.js";

const context: ProjectContext = { tenant_id: "T-1", project_id: "P-1", revision: 7 };
const BASE = "/api/projects/P-1/p6/top-down-estimation";

type Call = { body?: unknown; context: ProjectContext; method: string; path: string };

// captured from the composed application: tests/test_top_down_estimation_routes.py
const rowDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "current_units": "30.00",
 "eligible_activities": 2,
 "methods": [
  "prior_experience",
  "function_point"
 ],
 "privilege": {
  "help": "Ch.11: \"To apply top-down estimations to a project, you must have the \"Add/Edit Activities Except Relationships\" privilege, which is set in the Security Profiles dialog box.\" (printed \"Page 29 of 31\")",
  "key": "project.add_edit_activities_except_relationships"
 },
 "resource": {
  "name": "Crew",
  "resource_id": "crew",
  "resource_type": "labor",
  "unit_of_measure": null
 },
 "resource_classes": [
  "labor",
  "nonlabor",
  "material"
 ],
 "resource_options": [
  {
   "name": "Concrete",
   "resource_id": "conc",
   "resource_type": "material",
   "unit_of_measure": "m3"
  },
  {
   "name": "Crew",
   "resource_id": "crew",
   "resource_type": "labor",
   "unit_of_measure": null
  }
 ],
 "selected_wbs": {
  "code": "1.1",
  "elements_in_scope": 1,
  "name": "Foundation",
  "total_activities": 3,
  "wbs_id": "W1"
 },
 "units_by_class": {
  "labor": "30.00",
  "material": "0.00",
  "nonlabor": "0.00"
 },
 "wbs_options": [
  {
   "activities": 0,
   "code": "1",
   "is_root": true,
   "name": "Project",
   "parent_wbs_id": null,
   "sequence_number": 1,
   "wbs_id": "ROOT",
   "weight": null
  },
  {
   "activities": 3,
   "code": "1.1",
   "is_root": false,
   "name": "Foundation",
   "parent_wbs_id": "ROOT",
   "sequence_number": 2,
   "wbs_id": "W1",
   "weight": null
  },
  {
   "activities": 0,
   "code": "1.2",
   "is_root": false,
   "name": "Structure",
   "parent_wbs_id": "ROOT",
   "sequence_number": 3,
   "wbs_id": "W2",
   "weight": null
  },
  {
   "activities": 0,
   "code": "1.3",
   "is_root": false,
   "name": "Empty",
   "parent_wbs_id": "ROOT",
   "sequence_number": 4,
   "wbs_id": "W3",
   "weight": null
  }
 ],
 "weights_recorded": {
  "activity": 0,
  "wbs": 0
 }
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const catalogueDocument = {
 "characteristics_basis": "Help v26 states the count (\"the 14 General System Characteristics (GSC) used in function point counting\", printed \"Page 70 of 187\") and the 0-5 scale, but not the fourteen names; CUBI lists the canonical general system characteristics and the catalogue reports that basis.",
 "complexity_levels": [
  "low",
  "average",
  "high"
 ],
 "contract_version": "p6-top-down-estimation.v1",
 "function_point_element_types": [
  {
   "key": "ILF",
   "label": "Internal Logical File (ILF)",
   "weights": {
    "average": "10",
    "high": "15",
    "low": "7"
   }
  },
  {
   "key": "EIF",
   "label": "External Interface File (EIF)",
   "weights": {
    "average": "7",
    "high": "10",
    "low": "5"
   }
  },
  {
   "key": "EI",
   "label": "External Input (EI)",
   "weights": {
    "average": "4",
    "high": "6",
    "low": "3"
   }
  },
  {
   "key": "EO",
   "label": "External Output (EO)",
   "weights": {
    "average": "7",
    "high": "15",
    "low": "4"
   }
  },
  {
   "key": "EQ",
   "label": "External Inquiry (EQ)",
   "weights": {
    "average": "4",
    "high": "6",
    "low": "3"
   }
  }
 ],
 "locale": "en",
 "methods": [
  {
   "carries_details": false,
   "key": "prior_experience",
   "label_en": "Prior Experience",
   "label_fa": "\u0633\u0627\u0628\u0642\u0647/\u062a\u062c\u0631\u0628\u0647 \u067e\u06cc\u0634\u06cc\u0646"
  },
  {
   "carries_details": true,
   "key": "function_point",
   "label_en": "Function Point",
   "label_fa": "\u0646\u0642\u0637\u0647 \u0639\u0645\u0644\u06a9\u0631\u062f"
  }
 ],
 "resource_classes": [
  {
   "key": "labor",
   "label_en": "Estimate Labor",
   "label_fa": "\u062a\u062e\u0645\u06cc\u0646 \u0633\u0631\u0628\u0627\u0631 \u0646\u06cc\u0631\u0648\u06cc \u0627\u0646\u0633\u0627\u0646\u06cc",
   "resource_required": false
  },
  {
   "key": "nonlabor",
   "label_en": "Estimate Nonlabor",
   "label_fa": "\u062a\u062e\u0645\u06cc\u0646 \u0645\u0646\u0627\u0628\u0639 \u063a\u06cc\u0631\u0646\u06cc\u0631\u0648\u06cc \u0627\u0646\u0633\u0627\u0646\u06cc",
   "resource_required": false
  },
  {
   "key": "material",
   "label_en": "Material Resource",
   "label_fa": "\u0645\u0646\u0628\u0639 \u0645\u0635\u0627\u0644\u062d\u0647\u200c\u0627\u06cc",
   "resource_required": true
  }
 ],
 "rules": {
  "adjustment": "adjusted_units = estimated_units * (1 + adjustment_percent / 100)",
  "adjustment_help": "Ch.11 worked example: 400.00h adjusted at 50% displays 600.00h (printed \"Page 28 of 31\"); Ch.14's parenthetical \"Adjusted Units = Units * Adjustment %\" contradicts it and is recorded as a documented divergence.",
  "distribution": "two-level proportional split by the estimated weights of the WBS elements and the activities inside each element (printed \"Page 29 of 31\")",
  "estimated_units": "product of the final adjusted function point count and the average productivity (printed \"Page 70 of 187\")",
  "exclusions": "activities that are not started or in progress, and assignments whose remaining units are zero, are the only rows an apply moves (printed \"Page 27 of 31\")",
  "expenses": "a top-down estimation writes no cost column (printed \"Page 27 of 31\")",
  "privilege": "project.add_edit_activities_except_relationships (printed \"Page 29 of 31\")",
  "value_adjustment_factor": "VAF = 0.65 + 0.01 * TDI (printed \"Page 70 of 187\")"
 },
 "system_characteristics": [
  {
   "characteristic": "Data communications",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Distributed data processing",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Performance",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Heavy load configuration",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Transaction rate",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Expected volume of data",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Online data entry",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "End-user efficiency",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Online update",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Complex processing",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Installation ease",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Operational ease",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Multiple sites",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  },
  {
   "characteristic": "Ease of maintenance",
   "values": [
    {
     "description": "No influence.",
     "value": 0
    },
    {
     "description": "Slight influence.",
     "value": 1
    },
    {
     "description": "Moderate influence.",
     "value": 2
    },
    {
     "description": "Average influence.",
     "value": 3
    },
    {
     "description": "Considerable influence.",
     "value": 4
    },
    {
     "description": "Strong influence.",
     "value": 5
    }
   ]
  }
 ],
 "weights_basis": "Help v26 prints the five element types and the Low/Average/High columns (printed \"Page 69 of 187\") but no weights; CUBI uses the published function-point counting weights (Albrecht, as published by the Applied Data Research table) so the UFP total is computable, and says so here instead of leaving the numbers unexplained."
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const weightWriteDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "updated": 2,
 "weights": [
  {
   "scope_id": "A1",
   "scope_kind": "activity",
   "scope_kind_label_en": "Activity",
   "scope_kind_label_fa": "\u0641\u0639\u0627\u0644\u06cc\u062a",
   "updated_at": "2026-12-18T18:53:19.897190+00:00",
   "weight": "60"
  },
  {
   "scope_id": "A2",
   "scope_kind": "activity",
   "scope_kind_label_en": "Activity",
   "scope_kind_label_fa": "\u0641\u0639\u0627\u0644\u06cc\u062a",
   "updated_at": "2026-12-18T18:53:19.897354+00:00",
   "weight": "40"
  }
 ]
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const weightsDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "help": "Ch.11: \"you must first assign estimation weights to WBS elements and activities\" (printed \"Page 27 of 31\")",
 "scope_kinds": [
  "wbs",
  "activity"
 ],
 "weights": [
  {
   "name": "A1",
   "scope_id": "A1",
   "scope_kind": "activity",
   "scope_kind_label_en": "Activity",
   "scope_kind_label_fa": "\u0641\u0639\u0627\u0644\u06cc\u062a",
   "updated_at": "2026-12-18T18:53:19.897190+00:00",
   "weight": "60"
  },
  {
   "name": "A2",
   "scope_id": "A2",
   "scope_kind": "activity",
   "scope_kind_label_en": "Activity",
   "scope_kind_label_fa": "\u0641\u0639\u0627\u0644\u06cc\u062a",
   "updated_at": "2026-12-18T18:53:19.897354+00:00",
   "weight": "40"
  }
 ]
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const functionPointsDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "data_and_transactions": [
  {
   "counts": {
    "average": 3,
    "high": 0,
    "low": 4
   },
   "element_type": "ILF",
   "label": "Internal Logical File (ILF)",
   "points": "58",
   "weights": {
    "average": "10",
    "high": "15",
    "low": "7"
   }
  },
  {
   "counts": {
    "average": 2,
    "high": 0,
    "low": 1
   },
   "element_type": "EIF",
   "label": "External Interface File (EIF)",
   "points": "19",
   "weights": {
    "average": "7",
    "high": "10",
    "low": "5"
   }
  },
  {
   "counts": {
    "average": 6,
    "high": 2,
    "low": 4
   },
   "element_type": "EI",
   "label": "External Input (EI)",
   "points": "48",
   "weights": {
    "average": "4",
    "high": "6",
    "low": "3"
   }
  },
  {
   "counts": {
    "average": 3,
    "high": 1,
    "low": 1
   },
   "element_type": "EO",
   "label": "External Output (EO)",
   "points": "40",
   "weights": {
    "average": "7",
    "high": "15",
    "low": "4"
   }
  },
  {
   "counts": {
    "average": 4,
    "high": 2,
    "low": 3
   },
   "element_type": "EQ",
   "label": "External Inquiry (EQ)",
   "points": "37",
   "weights": {
    "average": "4",
    "high": "6",
    "low": "3"
   }
  }
 ],
 "function_points": {
  "average_productivity": "69",
  "characteristics_counted": 14,
  "estimated_units": "14634.90",
  "final_adjusted_function_points": "212.10",
  "tdi": 40,
  "tdi_source": "calculated",
  "ufp": "202",
  "ufp_source": "calculated",
  "value_adjustment_factor": "1.05"
 },
 "system_characteristics": [
  {
   "characteristic": "Data communications",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Distributed data processing",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Performance",
   "value": 2,
   "value_description": "Moderate influence."
  },
  {
   "characteristic": "Heavy load configuration",
   "value": 2,
   "value_description": "Moderate influence."
  },
  {
   "characteristic": "Transaction rate",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Expected volume of data",
   "value": 4,
   "value_description": "Considerable influence."
  },
  {
   "characteristic": "Online data entry",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "End-user efficiency",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Online update",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Complex processing",
   "value": 4,
   "value_description": "Considerable influence."
  },
  {
   "characteristic": "Installation ease",
   "value": 2,
   "value_description": "Moderate influence."
  },
  {
   "characteristic": "Operational ease",
   "value": 3,
   "value_description": "Average influence."
  },
  {
   "characteristic": "Multiple sites",
   "value": 2,
   "value_description": "Moderate influence."
  },
  {
   "characteristic": "Ease of maintenance",
   "value": 3,
   "value_description": "Average influence."
  }
 ]
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const planDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "estimate": {
  "adjusted_units": "150.00",
  "adjustment_percent": "50",
  "apply_adjustment": true,
  "function_points": null,
  "method": "prior_experience",
  "resource_class": "labor",
  "resource_id": null,
  "units": "100",
  "wbs_id": "W1"
 },
 "plan": {
  "activities": 2,
  "activity_totals": [
   {
    "activity_id": "A1",
    "estimated_weight": "60",
    "remaining_units_after": "90.00",
    "remaining_units_before": "20",
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "estimated_weight": "40",
    "remaining_units_after": "60.00",
    "remaining_units_before": "10",
    "wbs_id": "W1"
   }
  ],
  "contract_version": "p6-top-down-estimation.v1",
  "cost_written": false,
  "excluded": [
   {
    "activity_id": "A4",
    "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
    "reason": "zero_remaining_units",
    "remaining_units": "0",
    "status": "Not Started",
    "wbs_id": "W1"
   }
  ],
  "rows": [
   {
    "activity_id": "A1",
    "assignment_id": "RA1",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "60",
    "planned_cost": "800",
    "remaining_cost": "800",
    "remaining_units_after": "90.00",
    "remaining_units_before": "20",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "Not Started",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "assignment_id": "RA2",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "40",
    "planned_cost": "600",
    "remaining_cost": "600",
    "remaining_units_after": "60.00",
    "remaining_units_before": "10",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "In Progress",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   }
  ],
  "total_units": "150.00"
 }
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const saveDocument = {
 "adjusted_units": "100.00",
 "adjustment": null,
 "applied_at": null,
 "apply_count": 0,
 "assumptions": "",
 "cost_written": false,
 "date": "2026-12-18T09:00:00+00:00",
 "details": {},
 "estimation_id": "td-ad10a5b7d6a4fd580139b8df",
 "method": "prior_experience",
 "method_label": "Prior Experience",
 "name": "Foundation estimate",
 "notes": "",
 "plan": {
  "activities": 2,
  "activity_totals": [
   {
    "activity_id": "A1",
    "estimated_weight": "60",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "estimated_weight": "40",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "wbs_id": "W1"
   }
  ],
  "contract_version": "p6-top-down-estimation.v1",
  "cost_written": false,
  "excluded": [
   {
    "activity_id": "A4",
    "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
    "reason": "zero_remaining_units",
    "remaining_units": "0",
    "status": "Not Started",
    "wbs_id": "W1"
   }
  ],
  "rows": [
   {
    "activity_id": "A1",
    "assignment_id": "RA1",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "60",
    "planned_cost": "800",
    "remaining_cost": "800",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "Not Started",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "assignment_id": "RA2",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "40",
    "planned_cost": "600",
    "remaining_cost": "600",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "In Progress",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   }
  ],
  "total_units": "100.00"
 },
 "resource_class": "labor",
 "resource_id": null,
 "total_activities": 2,
 "units": "100",
 "wbs_id": "W1"
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const receiptDocument = {
 "activities_updated": 2,
 "activity_totals": [
  {
   "activity_id": "A1",
   "estimated_weight": "60",
   "remaining_units_after": "60.00",
   "remaining_units_before": "20",
   "wbs_id": "W1"
  },
  {
   "activity_id": "A2",
   "estimated_weight": "40",
   "remaining_units_after": "40.00",
   "remaining_units_before": "10",
   "wbs_id": "W1"
  }
 ],
 "applied": true,
 "applied_at": "2026-12-18T09:00:00+00:00",
 "apply_count": 1,
 "assignments_updated": 2,
 "contract_version": "p6-top-down-estimation.v1",
 "cost_help": "Ch.11: \"Top-down estimations do not affect project expenses.\" (printed \"Page 27 of 31\")",
 "cost_written": false,
 "estimate": {
  "adjusted_units": "100.00",
  "adjustment_percent": null,
  "apply_adjustment": false,
  "function_points": null,
  "method": "prior_experience",
  "resource_class": "labor",
  "resource_id": null,
  "units": "100",
  "wbs_id": "W1"
 },
 "estimation_id": "td-70bec7a589f1e210b7418df7",
 "excluded": [
  {
   "activity_id": "A4",
   "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
   "reason": "zero_remaining_units",
   "remaining_units": "0",
   "status": "Not Started",
   "wbs_id": "W1"
  }
 ],
 "from_history": false,
 "name": "Second",
 "rows": [
  {
   "activity_id": "A1",
   "assignment_id": "RA1",
   "assignment_split_basis": "remaining_units",
   "cost_columns_unchanged": true,
   "cost_written": false,
   "estimated_weight": "60",
   "planned_cost": "800",
   "remaining_cost": "800",
   "remaining_units_after": "60.00",
   "remaining_units_before": "20",
   "remaining_units_source": "stored",
   "remaining_units_stored": "60.00",
   "resource_class": "labor",
   "resource_id": "crew",
   "status": "Not Started",
   "unit": null,
   "wbs_estimated_weight": null,
   "wbs_id": "W1"
  },
  {
   "activity_id": "A2",
   "assignment_id": "RA2",
   "assignment_split_basis": "remaining_units",
   "cost_columns_unchanged": true,
   "cost_written": false,
   "estimated_weight": "40",
   "planned_cost": "600",
   "remaining_cost": "600",
   "remaining_units_after": "40.00",
   "remaining_units_before": "10",
   "remaining_units_source": "stored",
   "remaining_units_stored": "40.00",
   "resource_class": "labor",
   "resource_id": "crew",
   "status": "In Progress",
   "unit": null,
   "wbs_estimated_weight": null,
   "wbs_id": "W1"
  }
 ],
 "total_units": "100.00"
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const historyDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "estimates": [
  {
   "adjusted_units": "100.00",
   "adjustment": null,
   "applied_at": null,
   "apply_count": 0,
   "assumptions": "",
   "date": "2026-12-18T09:00:00+00:00",
   "details": {},
   "estimation_id": "td-ad10a5b7d6a4fd580139b8df",
   "method": "prior_experience",
   "method_label": "Prior Experience",
   "name": "Foundation estimate",
   "notes": "",
   "resource_class": "labor",
   "resource_id": null,
   "total_activities": 2,
   "units": "100",
   "wbs_id": "W1"
  },
  {
   "adjusted_units": "100.00",
   "adjustment": null,
   "applied_at": "2026-12-18T09:00:00+00:00",
   "apply_count": 1,
   "assumptions": "",
   "date": "2026-12-18T09:00:00+00:00",
   "details": {},
   "estimation_id": "td-70bec7a589f1e210b7418df7",
   "method": "prior_experience",
   "method_label": "Prior Experience",
   "name": "Second",
   "notes": "",
   "resource_class": "labor",
   "resource_id": null,
   "total_activities": 2,
   "units": "100",
   "wbs_id": "W1"
  }
 ],
 "limit": 50,
 "max_limit": 200
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const openDocument = {
 "adjusted_units": "100.00",
 "adjustment": null,
 "applied_at": null,
 "apply_count": 0,
 "assumptions": "",
 "cost_written": false,
 "date": "2026-12-18T09:00:00+00:00",
 "details": {},
 "estimation_id": "td-ad10a5b7d6a4fd580139b8df",
 "method": "prior_experience",
 "method_label": "Prior Experience",
 "name": "Foundation estimate",
 "notes": "",
 "plan": {
  "activities": 2,
  "activity_totals": [
   {
    "activity_id": "A1",
    "estimated_weight": "60",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "estimated_weight": "40",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "wbs_id": "W1"
   }
  ],
  "contract_version": "p6-top-down-estimation.v1",
  "cost_written": false,
  "excluded": [
   {
    "activity_id": "A4",
    "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
    "reason": "zero_remaining_units",
    "remaining_units": "0",
    "status": "Not Started",
    "wbs_id": "W1"
   }
  ],
  "rows": [
   {
    "activity_id": "A1",
    "assignment_id": "RA1",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "60",
    "planned_cost": "800",
    "remaining_cost": "800",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "Not Started",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "assignment_id": "RA2",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "40",
    "planned_cost": "600",
    "remaining_cost": "600",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "In Progress",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   }
  ],
  "total_units": "100.00"
 },
 "resource_class": "labor",
 "resource_id": null,
 "total_activities": 2,
 "units": "100",
 "wbs_id": "W1"
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const replayDocument = {
 "activities_updated": 2,
 "activity_totals": [
  {
   "activity_id": "A1",
   "estimated_weight": "60",
   "remaining_units_after": "60.00",
   "remaining_units_before": "60.00",
   "wbs_id": "W1"
  },
  {
   "activity_id": "A2",
   "estimated_weight": "40",
   "remaining_units_after": "40.00",
   "remaining_units_before": "40.00",
   "wbs_id": "W1"
  }
 ],
 "applied": true,
 "applied_at": "2026-12-18T09:00:00+00:00",
 "apply_count": 1,
 "assignments_updated": 2,
 "contract_version": "p6-top-down-estimation.v1",
 "cost_help": "Ch.11: \"Top-down estimations do not affect project expenses.\" (printed \"Page 27 of 31\")",
 "cost_written": false,
 "estimate": {
  "adjusted_units": "100.00",
  "adjustment_percent": null,
  "apply_adjustment": false,
  "function_points": null,
  "method": "prior_experience",
  "resource_class": "labor",
  "resource_id": null,
  "units": "100",
  "wbs_id": "W1"
 },
 "estimation_id": "td-ad10a5b7d6a4fd580139b8df",
 "excluded": [
  {
   "activity_id": "A4",
   "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
   "reason": "zero_remaining_units",
   "remaining_units": "0",
   "status": "Not Started",
   "wbs_id": "W1"
  }
 ],
 "from_history": true,
 "name": "Foundation estimate",
 "rows": [
  {
   "activity_id": "A1",
   "assignment_id": "RA1",
   "assignment_split_basis": "remaining_units",
   "cost_columns_unchanged": true,
   "cost_written": false,
   "estimated_weight": "60",
   "planned_cost": "800",
   "remaining_cost": "800",
   "remaining_units_after": "60.00",
   "remaining_units_before": "60.00",
   "remaining_units_source": "stored",
   "remaining_units_stored": "60.00",
   "resource_class": "labor",
   "resource_id": "crew",
   "status": "Not Started",
   "unit": null,
   "wbs_estimated_weight": null,
   "wbs_id": "W1"
  },
  {
   "activity_id": "A2",
   "assignment_id": "RA2",
   "assignment_split_basis": "remaining_units",
   "cost_columns_unchanged": true,
   "cost_written": false,
   "estimated_weight": "40",
   "planned_cost": "600",
   "remaining_cost": "600",
   "remaining_units_after": "40.00",
   "remaining_units_before": "40.00",
   "remaining_units_source": "stored",
   "remaining_units_stored": "40.00",
   "resource_class": "labor",
   "resource_id": "crew",
   "status": "In Progress",
   "unit": null,
   "wbs_estimated_weight": null,
   "wbs_id": "W1"
  }
 ],
 "stored_plan": {
  "activities": 2,
  "activity_totals": [
   {
    "activity_id": "A1",
    "estimated_weight": "60",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "estimated_weight": "40",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "wbs_id": "W1"
   }
  ],
  "contract_version": "p6-top-down-estimation.v1",
  "cost_written": false,
  "excluded": [
   {
    "activity_id": "A4",
    "help": "Ch.11: \"remaining labor/nonlabor units are updated for activities that are not started or are in progress and activity resource assignments within the estimation scope. Completed activities, that is activities with remaining units equal to zero, are not affected by top-down estimation.\" (printed \"Page 27 of 31\")",
    "reason": "zero_remaining_units",
    "remaining_units": "0",
    "status": "Not Started",
    "wbs_id": "W1"
   }
  ],
  "rows": [
   {
    "activity_id": "A1",
    "assignment_id": "RA1",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "60",
    "planned_cost": "800",
    "remaining_cost": "800",
    "remaining_units_after": "60.00",
    "remaining_units_before": "20",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "Not Started",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   },
   {
    "activity_id": "A2",
    "assignment_id": "RA2",
    "assignment_split_basis": "remaining_units",
    "cost_written": false,
    "estimated_weight": "40",
    "planned_cost": "600",
    "remaining_cost": "600",
    "remaining_units_after": "40.00",
    "remaining_units_before": "10",
    "remaining_units_source": "stored",
    "resource_class": "labor",
    "resource_id": "crew",
    "status": "In Progress",
    "unit": null,
    "wbs_estimated_weight": null,
    "wbs_id": "W1"
   }
  ],
  "total_units": "100.00"
 },
 "total_units": "100.00"
} as Record<string, any>;

// captured from the composed application: tests/test_top_down_estimation_routes.py
const weightDeleteDocument = {
 "contract_version": "p6-top-down-estimation.v1",
 "deleted": true,
 "scope_id": "A1",
 "scope_kind": "activity"
} as Record<string, any>;

// the id "Save As" was answered with, so the history/open/replay paths name the same estimate
const ESTIMATION_ID = String(saveDocument.estimation_id);

function transport(handler: (call: Call) => ApiResult<unknown>): { api: ApiTransport; calls: Call[] } {
  const calls: Call[] = [];
  // ``get`` takes the workspace context where a write takes its body first, so the fake records
  // both positions: a call that drops the context also drops the tenant headers the router needs.
  const send = (method: string) => async (path: string, ...args: unknown[]): Promise<ApiResult<unknown>> => {
    const call: Call = method === "GET"
      ? { body: undefined, method, path, context: args[0] as ProjectContext }
      : { body: args[0], method, path, context: args[1] as ProjectContext };
    calls.push(call);
    return handler(call);
  };
  const api = {
    delete: send("DELETE"),
    get: send("GET"),
    post: send("POST"),
    put: send("PUT"),
  };
  return { api: api as unknown as ApiTransport, calls };
}

const ok = (data: unknown): ApiResult<unknown> => ({ data, ok: true });

function refusal(code: string, retryable = false, details?: unknown): ApiResult<unknown> {
  return {
    error: {
      available_actions: [],
      code,
      message_key: `error.top_down_estimation.${code.toLowerCase()}`,
      retryable,
      ...(details === undefined ? {} : { details }),
    },
    ok: false,
  };
}

function value<T>(got: ApiResult<T>): T {
  assert.equal(got.ok, true);
  return (got as { data: T }).data;
}

function failure(got: ApiResult<unknown>): { code: string; details: any; message_key: string } {
  assert.equal(got.ok, false);
  return (got as { error: any }).error;
}

/** Which captured document a call is answered with, keyed by ``METHOD path`` without the query. */
function answer(call: Call): ApiResult<unknown> {
  const path = call.path.split("?")[0];
  if (path === BASE) return ok(rowDocument);
  if (path === `${BASE}/catalogue`) return ok(catalogueDocument);
  if (path === `${BASE}/weights`) {
    if (call.method === "PUT") return ok(weightWriteDocument);
    return call.method === "DELETE" ? ok(weightDeleteDocument) : ok(weightsDocument);
  }
  if (path === `${BASE}/function-points`) return ok(functionPointsDocument);
  if (path === `${BASE}/plan`) return ok(planDocument);
  if (path === `${BASE}/save`) return ok(saveDocument);
  if (path === `${BASE}/apply`) return ok(receiptDocument);
  if (path === `${BASE}/history`) return ok(historyDocument);
  if (path === `${BASE}/history/${ESTIMATION_ID}/apply`) return ok(replayDocument);
  if (path === `${BASE}/${ESTIMATION_ID}`) return ok(openDocument);
  return refusal("ROUTE_NOT_FOUND");
}


// -------------------------------------------------------------------- the reads

test("the row read answers the dialog's own fields and query", async () => {
  const { api, calls } = transport(answer);
  const row = value(await loadTopDownRow(api, context, { resourceId: "crew", wbsId: "W1" }));
  assert.equal(row.contract_version, TOP_DOWN_ESTIMATION_API_VERSION);
  assert.equal(row.selected_wbs.wbs_id, "W1");
  assert.equal(row.selected_wbs.elements_in_scope, 1);
  assert.equal(row.current_units, "30.00");
  assert.equal(row.eligible_activities, 2);
  assert.deepEqual(row.units_by_class, { labor: "30.00", material: "0.00", nonlabor: "0.00" });
  // captured before any weight was stored, so the dialog can say "none assigned" truthfully
  assert.deepEqual(row.weights_recorded, { activity: 0, wbs: 0 });
  assert.equal(row.resource?.resource_id, "crew");
  assert.equal(row.privilege.key, "project.add_edit_activities_except_relationships");
  assert.match(row.privilege.help, /Add\/Edit Activities Except Relationships/);
  assert.match(row.privilege.help, /printed "Page 29 of 31"/);
  assert.deepEqual(row.methods, ["prior_experience", "function_point"]);
  assert.deepEqual(row.resource_classes, ["labor", "nonlabor", "material"]);
  // the browse lists stay complete, including the WBS element with no activities in it
  assert.deepEqual(
    row.wbs_options.map((w) => [w.wbs_id, w.activities, w.weight]),
    [["ROOT", 0, null], ["W1", 3, null], ["W2", 0, null], ["W3", 0, null]],
  );
  assert.equal(row.wbs_options.find((w) => w.is_root)?.code, "1");
  assert.deepEqual(row.resource_options.map((r) => [r.resource_id, r.resource_type]), [
    ["conc", "material"], ["crew", "labor"],
  ]);
  assert.deepEqual(calls, [
    { body: undefined, context, method: "GET", path: `${BASE}?wbs_id=W1&resource_id=crew` },
  ]);
});

test("an unfiltered read sends no query and a blank filter is no filter", async () => {
  const { api, calls } = transport(answer);
  value(await loadTopDownRow(api, context));
  value(await loadTopDownRow(api, context, { resourceId: "", wbsId: null }));
  assert.deepEqual(calls.map((c) => c.path), [BASE, BASE]);
});

test("a row that is not the contract stops in the client", async () => {
  const { api } = transport(() => {
    const broken = { ...rowDocument } as Record<string, unknown>;
    delete broken.privilege;
    return ok(broken);
  });
  assert.equal(
    failure(await loadTopDownRow(api, context)).code,
    "INVALID_TOP_DOWN_ESTIMATION_RESPONSE",
  );
  // one malformed member poisons the list: a half-known WBS row would be a half-known scope
  assert.equal(parseTopDownRow({ ...rowDocument, wbs_options: [{ wbs_id: "W1" }] }), null);
  assert.equal(parseTopDownRow({ ...rowDocument, resource_options: "crew" }), null);
  assert.equal(parseTopDownRow({ ...rowDocument, units_by_class: null }), null);
  assert.equal(parseTopDownRow({ ...rowDocument, current_units: "" }), null);
  assert.equal(parseTopDownRow(null), null);
});

test("the catalogue carries the vocabularies the dialog is built from", async () => {
  const { api, calls } = transport(answer);
  const catalogue = value(await loadTopDownCatalogue(api, context));
  assert.equal(catalogue.locale, "en");
  assert.deepEqual(catalogue.complexity_levels, ["low", "average", "high"]);
  assert.deepEqual(
    catalogue.methods.map((m) => [m.key, m.carries_details]),
    [["prior_experience", false], ["function_point", true]],
  );
  assert.equal(catalogue.methods[1].label_en, "Function Point");
  assert.deepEqual(
    catalogue.resource_classes.map((c) => [c.key, c.resource_required]),
    [["labor", false], ["nonlabor", false], ["material", true]],
  );
  assert.deepEqual(
    catalogue.function_point_element_types.map((e) => [e.key, e.weights.low, e.weights.high]),
    [["ILF", "7", "15"], ["EIF", "5", "10"], ["EI", "3", "6"], ["EO", "4", "15"], ["EQ", "3", "6"]],
  );
  assert.equal(catalogue.system_characteristics.length, 14);
  assert.deepEqual(
    catalogue.system_characteristics[0].values.map((v) => v.value),
    [0, 1, 2, 3, 4, 5],
  );
  assert.match(catalogue.rules.adjustment, /adjusted_units = estimated_units/);
  assert.match(catalogue.rules.privilege, /add_edit_activities_except_relationships/);
  assert.equal(calls[0].path, `${BASE}/catalogue`);
  assert.equal(calls[0].context, context);
});

test("the stored weights answer with both labels and the precondition sentence", async () => {
  const { api } = transport(answer);
  const weights = value(await loadTopDownWeights(api, context));
  assert.deepEqual(weights.scope_kinds, ["wbs", "activity"]);
  assert.match(weights.help, /must first assign estimation weights/);
  assert.deepEqual(
    weights.weights.map((w) => [w.scope_id, w.weight, w.scope_kind_label_en]),
    [["A1", "60", "Activity"], ["A2", "40", "Activity"]],
  );
  assert.ok(weights.weights.every((w) => w.scope_kind_label_fa.length > 0));
});

// ---------------------------------------------------------------- the weight writes

test("weights go out as one PUT holding only the rows the dialog holds", async () => {
  const { api, calls } = transport(answer);
  const written = value(await putTopDownWeights(api, context, [
    { scopeId: "A1", scopeKind: "activity", weight: "60" },
    { scopeId: "  ", scopeKind: "activity", weight: "9" },
    { scopeId: "W1 ", scopeKind: "wbs", weight: " 30 " },
  ]));
  assert.equal(written.updated, 2);
  assert.deepEqual(written.weights.map((w) => [w.scope_kind, w.weight]), [
    ["activity", "60"], ["activity", "40"],
  ]);
  assert.deepEqual(calls, [{
    body: { weights: [
      { scope_id: "A1", scope_kind: "activity", weight: "60" },
      { scope_id: "W1", scope_kind: "wbs", weight: "30" },
    ] },
    context,
    method: "PUT",
    path: `${BASE}/weights`,
  }]);
});

test("a transport without PUT or DELETE refuses instead of guessing a verb", async () => {
  const api = {
    get: async () => ok(rowDocument),
    post: async () => ok(receiptDocument),
  } as unknown as ApiTransport;
  const written = await putTopDownWeights(api, context, [
    { scopeId: "A1", scopeKind: "activity", weight: "60" },
  ]);
  assert.equal(failure(written).code, "METHOD_NOT_ALLOWED");
  assert.equal(failure(written).details.method, "PUT");
  const cleared = await deleteTopDownWeight(api, context, { scopeId: "A1", scopeKind: "activity" });
  assert.equal(failure(cleared).details.method, "DELETE");
});

test("a deleted weight names the row it removed", async () => {
  const { api, calls } = transport(answer);
  assert.deepEqual(value(await deleteTopDownWeight(api, context, {
    scopeId: "A1", scopeKind: "activity",
  })), {
    contract_version: TOP_DOWN_ESTIMATION_API_VERSION,
    deleted: true,
    scope_id: "A1",
    scope_kind: "activity",
  });
  assert.equal(calls[0].method, "DELETE");
  assert.equal(calls[0].path, `${BASE}/weights?scope_kind=activity&scope_id=A1`);
});

// ------------------------------------------------- the function point calculator

test("function points come back as the server's three blocks", async () => {
  const { api, calls } = transport(answer);
  const payload = {
    average_productivity: 69,
    characteristics: { "Data communications": 3 },
    counts: { ILF: { average: 3, high: 0, low: 4 } },
  };
  const data = value(await calculateTopDownFunctionPoints(api, context, payload));
  assert.equal(data.function_points.ufp, "202");
  assert.equal(data.function_points.tdi, 40);
  assert.equal(data.function_points.value_adjustment_factor, "1.05");
  assert.equal(data.function_points.final_adjusted_function_points, "212.10");
  assert.equal(data.function_points.average_productivity, "69");
  assert.equal(data.function_points.estimated_units, "14634.90");
  assert.equal(data.function_points.characteristics_counted, 14);
  assert.deepEqual([data.function_points.ufp_source, data.function_points.tdi_source], [
    "calculated", "calculated",
  ]);
  assert.deepEqual(data.data_and_transactions.map((r) => [r.element_type, r.points]), [
    ["ILF", "58"], ["EIF", "19"], ["EI", "48"], ["EO", "40"], ["EQ", "37"],
  ]);
  assert.deepEqual(data.data_and_transactions[0].counts, { average: 3, high: 0, low: 4 });
  assert.equal(data.system_characteristics.length, 14);
  assert.deepEqual(data.system_characteristics[0], {
    characteristic: "Data communications",
    value: 3,
    value_description: "Average influence.",
  });
  assert.equal(calls[0].path, `${BASE}/function-points`);
  assert.deepEqual(calls[0].body, payload);
});

test("Calculate answers before Ch.11 step 11 types the productivity", async () => {
  // Steps 5-10 fill UFP and TDI while the Average Productivity field is still empty, so the route
  // states the two figures that need the multiplier as null. The dialog paints them as blank
  // rather than inventing an Estimated Units the user never asked for.
  const early = structuredClone(functionPointsDocument) as Record<string, unknown>;
  const figures = early.function_points as Record<string, unknown>;
  figures.average_productivity = null;
  figures.estimated_units = null;
  const { api } = transport(() => ok(early));
  const data = value(await calculateTopDownFunctionPoints(api, context, { counts: {}, tdi: 40 }));
  assert.equal(data.function_points.ufp, "202");
  assert.equal(data.function_points.tdi, 40);
  assert.equal(data.function_points.final_adjusted_function_points, "212.10");
  assert.equal(data.function_points.average_productivity, null);
  assert.equal(data.function_points.estimated_units, null);
  // A figure that is neither numeric nor null is still a document the router never answers with.
  const broken = structuredClone(functionPointsDocument) as Record<string, unknown>;
  (broken.function_points as Record<string, unknown>).estimated_units = {};
  const brokenApi = transport(() => ok(broken)).api;
  assert.equal(
    failure(await calculateTopDownFunctionPoints(brokenApi, context, { counts: {} })).code,
    "INVALID_TOP_DOWN_ESTIMATION_RESPONSE",
  );
});

test("an incomplete characteristic set stays the server's refusal", async () => {
  const { api } = transport(() => refusal("SYSTEM_CHARACTERISTICS_INCOMPLETE", false, {
    missing: ["Transaction rate", "Performance"],
  }));
  const error = failure(await calculateTopDownFunctionPoints(api, context, { counts: {} }));
  assert.equal(error.code, "SYSTEM_CHARACTERISTICS_INCOMPLETE");
  assert.equal(error.message_key, "error.top_down_estimation.system_characteristics_incomplete");
  assert.deepEqual(error.details.missing, ["Transaction rate", "Performance"]);
});

// ------------------------------------------------------------- plan, save, apply

const laborState = {
  adjustmentPercent: "",
  applyAdjustment: false,
  functionPoints: null,
  method: "prior_experience" as const,
  resourceId: null,
  resourceClass: "labor" as const,
  units: "100",
  wbsId: "W1",
};

test("the estimate body carries only what the method reads", () => {
  assert.deepEqual(topDownEstimateBody(laborState), {
    method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1",
  });
  // Ch.11 step 9: Adjusted Units follows Estimated Units until the checkbox is marked.
  assert.deepEqual(
    topDownEstimateBody({ ...laborState, applyAdjustment: true, adjustmentPercent: " 50 " }),
    {
      adjustment_percent: "50",
      method: "prior_experience",
      resource_class: "labor",
      units: "100",
      wbs_id: "W1",
    },
  );
  assert.deepEqual(
    topDownEstimateBody({ ...laborState, applyAdjustment: true, adjustmentPercent: "   " }),
    { method: "prior_experience", resource_class: "labor", units: "100", wbs_id: "W1" },
  );
  // The Function Point method derives its units, so sending them would be a second answer.
  assert.deepEqual(topDownEstimateBody({
    adjustmentPercent: "",
    applyAdjustment: false,
    functionPoints: { averageProductivity: " 69 ", tdi: " 40 ", ufp: " 202 " },
    method: "function_point",
    resourceId: "conc",
    resourceClass: "material",
    units: "400",
    wbsId: "W1",
  }), {
    function_points: { average_productivity: "69", tdi: "40", ufp: "202" },
    method: "function_point",
    resource_class: "material",
    resource_id: "conc",
    wbs_id: "W1",
  });
});

test("a plan parses the distribution and the exclusions it is answered with", async () => {
  const { api, calls } = transport(answer);
  const planned = value(await planTopDownEstimate(api, context, topDownEstimateBody({
    ...laborState, applyAdjustment: true, adjustmentPercent: "50",
  })));
  assert.equal(planned.estimate.adjusted_units, "150.00");
  assert.equal(planned.estimate.adjustment_percent, "50");
  assert.equal(planned.estimate.apply_adjustment, true);
  assert.equal(planned.plan.total_units, "150.00");
  assert.equal(planned.plan.activities, 2);
  assert.equal(planned.plan.cost_written, false);
  assert.equal(planned.plan.contract_version, TOP_DOWN_ESTIMATION_API_VERSION);
  assert.deepEqual(
    planned.plan.rows.map((r) => [r.activity_id, r.assignment_id, r.remaining_units_after]),
    [["A1", "RA1", "90.00"], ["A2", "RA2", "60.00"]],
  );
  // a plan has written nothing yet, so the cost columns are not yet a promise it can keep
  assert.deepEqual(planned.plan.rows.map((r) => [r.cost_written, r.cost_columns_unchanged]), [
    [false, null], [false, null],
  ]);
  assert.deepEqual(planned.plan.rows.map((r) => r.planned_cost), ["800", "600"]);
  assert.deepEqual(planned.plan.activity_totals.map((t) => t.remaining_units_before), ["20", "10"]);
  assert.deepEqual(planned.plan.excluded.map((e) => [e.activity_id, e.reason]), [
    ["A4", "zero_remaining_units"],
  ]);
  assert.match(planned.plan.excluded[0].help, /Completed activities/);
  assert.equal(planned.plan.excluded[0].remaining_units, "0");
  assert.equal(calls[0].path, `${BASE}/plan`);
});

test("an assignment with no cost still parses, and a cost of a wrong type still does not", async () => {
  // The preview witness's own route: assignments created through POST /p6/resource-assignments
  // carry units only, so the router answers both cost columns as null. Reading that as a broken
  // document is what left the distribution unpainted.
  const free = planDocument.plan.rows.map((row: Record<string, unknown>) => ({
    ...row, planned_cost: null, remaining_cost: null,
  }));
  const { api } = transport(() => ok({ ...planDocument, plan: { ...planDocument.plan, rows: free } }));
  const parsed = value(await planTopDownEstimate(api, context, topDownEstimateBody(laborState)));
  assert.deepEqual(parsed.plan.rows.map((row) => [row.planned_cost, row.remaining_cost]), [
    [null, null], [null, null],
  ]);
  assert.deepEqual(parsed.plan.rows.map((row) => row.remaining_units_after), ["90.00", "60.00"]);
  // nullable is not untyped: a cost the router would never answer with stays a refusal
  const junk = planDocument.plan.rows.map((row: Record<string, unknown>) => ({
    ...row, planned_cost: {},
  }));
  assert.equal(
    failure(await planTopDownEstimate(
      transport(() => ok({ ...planDocument, plan: { ...planDocument.plan, rows: junk } })).api,
      context,
      topDownEstimateBody(laborState),
    )).code,
    "INVALID_TOP_DOWN_ESTIMATION_RESPONSE",
  );
});

test("a plan document the router did not send is refused before it is painted", async () => {
  const { api } = transport(() => ok({ ...planDocument, plan: null }));
  assert.equal(
    failure(await planTopDownEstimate(api, context, topDownEstimateBody(laborState))).code,
    "INVALID_TOP_DOWN_ESTIMATION_RESPONSE",
  );
  // an assignment row the router would never answer with: no id to point the write at
  const row = { ...planDocument.plan.rows[0], assignment_id: null } as Record<string, unknown>;
  const mutated = {
    ...planDocument,
    plan: { ...planDocument.plan, rows: [row, planDocument.plan.rows[1]] },
  };
  const mutatedApi = transport(() => ok(mutated)).api;
  assert.equal(
    failure(await planTopDownEstimate(
      mutatedApi,
      context,
      topDownEstimateBody(laborState),
    )).code,
    "INVALID_TOP_DOWN_ESTIMATION_RESPONSE",
  );
});

test("Apply sends the estimate plus the button's own fields and parses the receipt", async () => {
  const { api, calls } = transport(answer);
  const body = { ...topDownEstimateBody(laborState), confirm: "yes", name: "Second" };
  const receipt = value(await applyTopDownEstimate(api, context, body));
  assert.equal(receipt.applied, true);
  assert.equal(receipt.assignments_updated, 2);
  assert.equal(receipt.activities_updated, 2);
  assert.equal(receipt.apply_count, 1);
  assert.equal(receipt.from_history, false);
  assert.equal(receipt.stored_plan, null);
  assert.equal(receipt.cost_written, false);
  assert.equal(receipt.total_units, "100.00");
  assert.match(receipt.cost_help, /do not affect project expenses/);
  assert.match(receipt.cost_help, /printed "Page 27 of 31"/);
  assert.equal(receipt.name, "Second");
  assert.equal(receipt.applied_at, "2026-12-18T09:00:00+00:00");
  assert.deepEqual(topDownWrittenIds(receipt), ["RA1", "RA2"]);
  assert.deepEqual(topDownWrittenIds(null), []);
  assert.deepEqual(receipt.rows.map((r) => r.cost_columns_unchanged), [true, true]);
  assert.deepEqual(receipt.rows.map((r) => r.remaining_units_stored), ["60.00", "40.00"]);
  assert.deepEqual(receipt.excluded.map((e) => e.reason), ["zero_remaining_units"]);
  assert.equal(calls[0].path, `${BASE}/apply`);
  assert.deepEqual(calls[0].body, body);
});

test("Save As keeps the estimate and the plan it was saved with", async () => {
  const { api, calls } = transport(answer);
  const record = value(await saveTopDownEstimate(api, context, {
    ...topDownEstimateBody(laborState), name: "Foundation estimate",
  }));
  assert.equal(record.estimation_id, ESTIMATION_ID);
  assert.equal(record.name, "Foundation estimate");
  assert.equal(record.method_label, "Prior Experience");
  assert.equal(record.apply_count, 0);
  assert.equal(record.applied_at, null);
  assert.equal(record.units, "100");
  assert.equal(record.adjusted_units, "100.00");
  assert.equal(record.total_activities, 2);
  assert.equal(record.cost_written, false);
  assert.equal(record.plan?.total_units, "100.00");
  assert.equal(record.plan?.rows.length, 2);
  assert.equal(calls[0].path, `${BASE}/save`);
});

test("History clamps its limit and lists the stored estimates without their plans", async () => {
  const { api, calls } = transport(answer);
  const history = value(await listTopDownHistory(api, context, {
    limit: 5_000, method: "prior_experience", wbsId: "W1",
  }));
  assert.equal(history.limit, TOP_DOWN_LIST_LIMIT_DEFAULT);
  assert.equal(history.max_limit, TOP_DOWN_LIST_LIMIT_MAX);
  assert.equal(history.estimates.length, 2);
  assert.equal(history.estimates[0].estimation_id, ESTIMATION_ID);
  assert.equal(history.estimates[1].apply_count, 1);
  assert.deepEqual(history.estimates.map((e) => e.plan), [null, null]);
  assert.match(
    calls[0].path,
    new RegExp(`^${BASE}/history\\?limit=200&wbs_id=W1&method=prior_experience$`),
  );
  value(await listTopDownHistory(api, context));
  assert.equal(calls[1].path, `${BASE}/history?limit=${TOP_DOWN_LIST_LIMIT_DEFAULT}`);
});

test("one opened estimate and its replay come back as the router's documents", async () => {
  const { api, calls } = transport(answer);
  const opened = value(await openTopDownEstimate(api, context, ESTIMATION_ID));
  assert.equal(opened.name, "Foundation estimate");
  assert.equal(opened.plan?.activities, 2);
  assert.equal(opened.plan?.cost_written, false);
  assert.deepEqual(calls[0], {
    body: undefined, context, method: "GET", path: `${BASE}/${ESTIMATION_ID}`,
  });
  const replay = value(await applySavedTopDownEstimate(api, context, ESTIMATION_ID));
  assert.equal(replay.from_history, true);
  assert.equal(replay.apply_count, 1);
  assert.equal(replay.name, "Foundation estimate");
  assert.equal(replay.stored_plan?.total_units, "100.00");
  assert.equal(replay.stored_plan?.rows.length, 2);
  assert.equal(calls[1].method, "POST");
  assert.equal(calls[1].path, `${BASE}/history/${ESTIMATION_ID}/apply`);
  assert.deepEqual(calls[1].body, { confirm: "yes" });
  // an id holding a space and a slash stays one path segment rather than becoming two
  failure(await openTopDownEstimate(api, context, "td 1/2"));
  assert.equal(calls[2].path, `${BASE}/td%201%2F2`);
  failure(await applySavedTopDownEstimate(api, context, "td 1/2"));
  assert.equal(calls[3].path, `${BASE}/history/td%201%2F2/apply`);
});

test("an empty estimation id never reaches the router", async () => {
  const { api, calls } = transport(answer);
  assert.equal(failure(await openTopDownEstimate(api, context, "   ")).code, "TOP_DOWN_BODY_INVALID");
  assert.equal(failure(await openTopDownEstimate(api, context, "")).details.field, "estimation_id");
  assert.equal(failure(await applySavedTopDownEstimate(api, context, "")).details.field, "estimation_id");
  assert.deepEqual(calls, []);
});

// ------------------------------------------------------------- the dialog's guards

/**
 * A captured wire document read as the loader's answer.
 *
 * Parsing these exact shapes is the job of the loader legs above; the gate below only asks which
 * echo the dialog trusts, so the document is handed over as the answer it parses to.
 */
type PlanAnswerArg = Parameters<typeof topDownPlanIsCurrent>[0];
const asAnswer = (document: unknown): PlanAnswerArg => document as PlanAnswerArg;

test("the preview is stale the moment a control it was computed from moves", () => {
  const current = topDownEstimateBody({
    ...laborState, applyAdjustment: true, adjustmentPercent: "50",
  });
  assert.equal(topDownPlanIsCurrent(asAnswer(planDocument), current), true);
  // whitespace the server strips must not make the dialog doubt its own plan
  assert.equal(
    topDownPlanIsCurrent(asAnswer(planDocument), topDownEstimateBody({
      ...laborState, adjustmentPercent: " 50 ", applyAdjustment: true, units: " 100 ",
    })),
    true,
  );
  assert.equal(topDownPlanIsCurrent(asAnswer(planDocument), { ...current, wbs_id: "W2" }), false);
  assert.equal(topDownPlanIsCurrent(asAnswer(planDocument), { ...current, units: "120" }), false);
  assert.equal(topDownPlanIsCurrent(asAnswer(planDocument), topDownEstimateBody(laborState)), false);
  assert.equal(topDownPlanIsCurrent(null, current), false);
  assert.equal(topDownPlanIsCurrent(asAnswer(planDocument), null), false);
  const fpBody = topDownEstimateBody({
    adjustmentPercent: "",
    applyAdjustment: false,
    functionPoints: { averageProductivity: "69", tdi: "40", ufp: "202" },
    method: "function_point",
    resourceId: null,
    resourceClass: "labor",
    units: "",
    wbsId: "W1",
  });
  const echoed = {
    ...planDocument,
    estimate: {
      ...planDocument.estimate,
      adjustment_percent: null,
      function_points: {
        average_productivity: "69",
        characteristics_counted: null,
        estimated_units: "14634.90",
        final_adjusted_function_points: "212.10",
        tdi: 40,
        tdi_source: null,
        ufp: "202",
        ufp_source: null,
        value_adjustment_factor: "1.05",
      },
      method: "function_point" as const,
      units: "14634.90",
    },
  };
  assert.equal(topDownPlanIsCurrent(asAnswer(echoed), fpBody), true);
  assert.equal(
    topDownPlanIsCurrent(asAnswer(echoed), {
      ...fpBody, function_points: { average_productivity: "69", tdi: "40", ufp: "203" },
    }),
    false,
  );
  assert.equal(topDownPlanIsCurrent(asAnswer(echoed), { ...fpBody, function_points: undefined }), false);
});

test("the dialog says which number is still missing, in the order it asks", () => {
  assert.equal(topDownMissingField({ ...laborState, wbsId: "  " }), "wbs_id");
  assert.equal(
    topDownMissingField({ ...laborState, resourceId: null, resourceClass: "material" }),
    "resource_id",
  );
  assert.equal(topDownMissingField({ ...laborState, units: " " }), "units");
  assert.equal(topDownMissingField({ ...laborState, method: "function_point" }), "function_points");
  const fp = {
    ...laborState,
    functionPoints: { averageProductivity: "69", tdi: "40", ufp: "" },
    method: "function_point" as const,
    units: "",
  };
  assert.equal(topDownMissingField(fp), "ufp");
  assert.equal(
    topDownMissingField({ ...fp, functionPoints: { averageProductivity: "69", tdi: "", ufp: "202" } }),
    "tdi",
  );
  assert.equal(
    topDownMissingField({
      ...fp, functionPoints: { averageProductivity: "  ", tdi: "40", ufp: "202" },
    }),
    "average_productivity",
  );
  assert.equal(topDownMissingField(laborState), null);
  // Prior Experience never asks for the function-point trio
  assert.equal(
    topDownMissingField({ ...fp, functionPoints: null, method: "prior_experience", units: "100" }),
    null,
  );
});

test("the vocabularies and the path follow the server", () => {
  assert.equal(topDownEstimationPath(context), BASE);
  assert.equal(topDownEstimationPath(context, "weights"), `${BASE}/weights`);
  assert.equal(
    topDownEstimationPath({ ...context, project_id: "p/1" }),
    "/api/projects/p%2F1/p6/top-down-estimation",
  );
  assert.equal(topDownListLimit(undefined), TOP_DOWN_LIST_LIMIT_DEFAULT);
  assert.equal(topDownListLimit(0), TOP_DOWN_LIST_LIMIT_DEFAULT);
  assert.equal(topDownListLimit(-3), TOP_DOWN_LIST_LIMIT_DEFAULT);
  assert.equal(topDownListLimit(2.5), TOP_DOWN_LIST_LIMIT_DEFAULT);
  assert.equal(topDownListLimit(7), 7);
  assert.equal(topDownListLimit(999), TOP_DOWN_LIST_LIMIT_MAX);
  assert.equal(topDownResourceClassValue("labor"), "labor");
  assert.equal(topDownResourceClassValue("manpower"), null);
  assert.equal(topDownMethodValue("function_point"), "function_point");
  assert.equal(topDownMethodValue("prior"), null);
  assert.equal(topDownWeightScopeKind("wbs"), "wbs");
  assert.equal(topDownWeightScopeKind("project"), null);
  assert.deepEqual(topDownExclusionReasons(), [
    "completed", "status_not_in_scope", "no_assignments", "no_assignments_in_class",
    "zero_remaining_units",
  ]);
  assert.deepEqual(topDownWeightsBody([]), { weights: [] });
});

test("a server refusal keeps its code and its own message key", async () => {
  const { api } = transport(() => refusal("INVALID_ESTIMATE_FIELD", false, {
    accepted: ["adjustment_percent", "method"], fields: ["adjustment"],
  }));
  // the body Ch.11's field name would produce ("adjustment" instead of "adjustment_percent"): the
  // router answers 400 naming both, and the client passes that answer through rather than masking it
  const misnamed = { adjustment: 50 } as unknown as Parameters<typeof planTopDownEstimate>[2];
  const error = failure(await planTopDownEstimate(api, context, misnamed));
  assert.equal(error.code, "INVALID_ESTIMATE_FIELD");
  assert.equal(error.message_key, "error.top_down_estimation.invalid_estimate_field");
  assert.deepEqual(error.details.fields, ["adjustment"]);
});

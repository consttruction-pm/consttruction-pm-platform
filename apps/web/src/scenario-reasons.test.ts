import assert from "node:assert/strict";
import test from "node:test";
import {
  isManualDeletionReason,
  manualDeletionNotice,
  notAppliedReasonText,
} from "./scenario-reasons.js";

// The sentence the service puts in `not_applied_reason` for a protected-domain row the reflection
// deleted. Written as the service writes it, minus the sheet cite the operator does not need twice:
// the sheet's own words on printed page 113 are "Elements that are not deleted during a merge
// include Activities, Resource Assignments, WBS elements, Work Products and Documents, Project
// Expenses, and Project Issues", and the row has to carry that list, not "the other listed
// elements", because nothing on the screen says what the list is.
const MANUAL_DELETION = [
  "merging will not necessarily remove items from the source project that were deleted from the",
  "reflection; Activities, Resource Assignments, WBS elements, Work Products and Documents,",
  "Project Expenses and Project Issues have to be deleted from the source by hand",
].join(" ");

const KINDS = [
  "Activities",
  "Resource Assignments",
  "WBS elements",
  "Work Products and Documents",
  "Project Expenses",
  "Project Issues",
];

test("the manual-deletion sentence is read in the interface language, not dropped", () => {
  const english = notAppliedReasonText("en", MANUAL_DELETION);
  assert.notEqual(english, "", "a row that needs hand work has to say so");
  for (const kind of KINDS) {
    assert.ok(english.includes(kind), `the English sentence omits the listed kind ${kind}: ${english}`);
  }
  assert.ok(/by hand/i.test(english), "the sentence keeps the instruction the operator has to carry out");
});

test("the Persian sentence names the same kinds and is not the English one", () => {
  const persian = notAppliedReasonText("fa", MANUAL_DELETION);
  assert.notEqual(persian, notAppliedReasonText("en", MANUAL_DELETION), "fa falls back to English");
  assert.ok(persian.includes("WBS"), `the Persian sentence loses the WBS term: ${persian}`);
  assert.ok(persian.includes("مسائل پروژه"), `the Persian sentence loses Project Issues: ${persian}`);
  assert.ok(persian.includes("هزینه‌های پروژه"), `the Persian sentence loses Project Expenses: ${persian}`);
  assert.ok(persian.includes("حذف شوند"), `the Persian sentence loses the instruction: ${persian}`);
});

test("a reason the table does not name is printed as the service wrote it", () => {
  // The service builds several reasons from its own state (a cleared check box, a vanished
  // activity). None of them has a Help sentence behind it, so localizing is impossible and
  // silence would be the bug: the text passes through untouched.
  const server = "the source calendar is kept";
  assert.equal(notAppliedReasonText("en", server), server);
  assert.equal(notAppliedReasonText("fa", server), server);
});

test("the table is keyed by the marker, not by the words an operator happens to see", () => {
  // Negative control: a reason that names the same element kinds without the marker phrase is not
  // the manual-deletion instruction, so it must pass through rather than be replaced by the
  // localized sentence. Without this control the test above would also pass if the matcher keyed
  // on "Activities".
  const lookalike = "Activities were compared and no difference remains";
  assert.equal(notAppliedReasonText("en", lookalike), lookalike);
  assert.equal(isManualDeletionReason(lookalike), false);
  assert.equal(isManualDeletionReason(MANUAL_DELETION), true);
});

test("an applied row carries no sentence, and a blank one is not turned into a separator", () => {
  assert.equal(notAppliedReasonText("en", ""), "");
  assert.equal(notAppliedReasonText("fa", "   "), "");
  assert.equal(notAppliedReasonText("en", undefined as unknown as string), "");
  assert.equal(isManualDeletionReason(""), false);
});

test("the notice under the grid and the sentence in the row are the same words", () => {
  // One authority, two surfaces: the dialog says the instruction once below the grid, and the row
  // carries the identical sentence. If they drift, the operator reads two claims about one fact.
  assert.equal(manualDeletionNotice("en"), notAppliedReasonText("en", MANUAL_DELETION));
  assert.equal(manualDeletionNotice("fa"), notAppliedReasonText("fa", MANUAL_DELETION));
});

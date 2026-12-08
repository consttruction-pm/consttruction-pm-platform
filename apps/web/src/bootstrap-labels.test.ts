import assert from "node:assert/strict";
import test from "node:test";
import {
  getBootstrapErrorCopy,
  getBootstrapLabels,
  isSessionBootstrapError,
} from "./bootstrap-labels.js";

test("bootstrap labels preserve English and Persian project-flow parity", () => {
  const en = getBootstrapLabels("en");
  const fa = getBootstrapLabels("fa");

  assert.equal(en.createProject, "Create project");
  assert.equal(en.projectName, "Project name");
  assert.equal(fa.createProject, "ایجاد پروژه");
  assert.equal(fa.projectName, "نام پروژه");
  assert.equal(fa.createAndOpen, "ایجاد و باز کردن");
  assert.notEqual(en.selectProject, fa.selectProject);
  assert.notEqual(en.createFirstProject, fa.createFirstProject);
  assert.notEqual(en.noProjects, fa.noProjects);
  assert.notEqual(en.validationNameLength, fa.validationNameLength);
});

test("bootstrap errors are localized and never expose a raw message key", () => {
  const session = getBootstrapErrorCopy("fa", {
    code: "SESSION_REQUIRED",
    message_key: "error.session.required",
  });
  assert.match(session.message, /نشست/);
  assert.equal(session.title, "محیط کار باز نشد");
  assert.equal(session.reference, "SESSION_REQUIRED");

  const unknown = getBootstrapErrorCopy("fa", {
    code: "SOMETHING_NEW",
    message_key: "error.some.server.phrase",
  });
  assert.equal(unknown.message, getBootstrapLabels("fa").errorGeneric);
  assert.doesNotMatch(unknown.message, /message_key|error\.some/);

  const englishUnknown = getBootstrapErrorCopy("en", {
    code: "SOMETHING_NEW",
    message_key: "error.some.server.phrase",
  });
  assert.equal(englishUnknown.message, getBootstrapLabels("en").errorGeneric);
  assert.doesNotMatch(englishUnknown.message, /error\.some/);

  const network = getBootstrapErrorCopy("en", {
    code: "NETWORK_ERROR",
    message_key: "error.network",
  });
  assert.match(network.message, /connection/i);
});


test("a lost server-side session is classified as a sign-in recovery case", () => {
  const missing = {
    code: "SESSION_NOT_FOUND",
    message_key: "error.session.invalid",
  };
  assert.equal(isSessionBootstrapError(missing), true);
  assert.equal(
    getBootstrapErrorCopy("fa", missing).message,
    getBootstrapLabels("fa").errorSession,
  );
  assert.equal(isSessionBootstrapError({
    code: "PROJECT_ACCESS_DENIED",
    message_key: "error.authorization.denied",
  }), false);
});

test("Chapter 8 refusals read as permission copy, not as a generic failure", () => {
  // The security-profile matrix and the Module Access checkbox both answer 403;
  // the dialog has to say "you may not" rather than "something went wrong".
  for (const refusal of [
    { code: "PRIVILEGE_DENIED", message_key: "error.privilege.denied" },
    { code: "MODULE_ACCESS_DENIED", message_key: "error.module.denied" },
  ]) {
    assert.equal(
      getBootstrapErrorCopy("en", refusal).message,
      getBootstrapLabels("en").errorForbidden,
      refusal.code,
    );
    assert.equal(
      getBootstrapErrorCopy("fa", refusal).message,
      getBootstrapLabels("fa").errorForbidden,
      refusal.code,
    );
    // Neither refusal may be mistaken for a lost session, or the shell would
    // sign the user out for lacking a privilege.
    assert.equal(isSessionBootstrapError(refusal), false, refusal.code);
  }
});

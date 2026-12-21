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

// WS-009 (line 5). Engineering-v26 Ch.14 bounds the surface in scope: "Language: Select the language in
// which to display data in menus, dialog boxes, and messages." The project picker and the project dialog are
// dialog boxes and they carry messages, so they belong to the command surface the row grades. Six locales
// (ru, fr, ja, ko, ar, tr) ship a baseline interface catalog of 581 entries each; until the bootstrap resolver
// consulted them these dialogs rendered English. The catalogs are the source of the translations, never this
// test file, so nothing here invents language content.
const CATALOG_LOCALES = ["ru", "fr", "ja", "ko", "ar", "tr"] as const;
const PERSIAN_SCRIPT = /[؀-ۿ]/;

test("the shipped baseline catalogs reach the bootstrap dialog surface, not only the shell", () => {
  const en = getBootstrapLabels("en");
  const keys = Object.keys(en);
  for (const locale of CATALOG_LOCALES) {
    const got = getBootstrapLabels(locale) as Record<string, string>;
    const resolved = keys.filter((key) => got[key] !== en[key as keyof typeof en]);
    // Measured on the head that ships this test: 69-71 of 122. The floor is 68 so a single
    // deliberate catalog deletion cannot pass, and the number lives in the ledger row rather than here.
    assert.ok(
      resolved.length >= 68,
      `${locale} resolves only ${resolved.length}/${keys.length} bootstrap labels from the baseline catalog`,
    );
    // The picker's own words, not an incidental long tail.
    for (const key of ["workspaceTitle", "selectProject", "createProject", "projectName", "projectStartDate", "settingsClose"] as const) {
      assert.notEqual(got[key], en[key], `${locale}.${key} still renders the English source: ${got[key]}`);
      assert.ok(got[key].trim().length > 0, `${locale}.${key} resolved to empty text`);
    }
  }
});

test("built-in Persian still wins on the bootstrap surface, and never falls through to a catalog", () => {
  const en = getBootstrapLabels("en");
  const fa = getBootstrapLabels("fa") as Record<string, string>;
  const keys = Object.keys(en);
  // Every label differs from English, and every label is Persian script: the inline set is complete,
  // and a catalog lookup added after it could only corrupt it.
  for (const key of keys) {
    assert.notEqual(fa[key], en[key as keyof typeof en], `fa.${key} renders English`);
    assert.match(fa[key], PERSIAN_SCRIPT, `fa.${key} is not Persian text: ${fa[key]}`);
  }
});

test("German and Chinese keep their shared-table coverage of the bootstrap surface", () => {
  const en = getBootstrapLabels("en");
  const keys = Object.keys(en);
  for (const locale of ["de", "zh"] as const) {
    const got = getBootstrapLabels(locale) as Record<string, string>;
    const resolved = keys.filter((key) => got[key] !== en[key as keyof typeof en]);
    // 69 (de) and 71 (zh) before the catalog line landed; the shared table must not lose to it.
    assert.ok(resolved.length >= 69, `${locale} resolves only ${resolved.length}/${keys.length} bootstrap labels`);
  }
});

test("no offered locale exposes a raw key, an empty label or the word undefined on the bootstrap surface", () => {
  const en = getBootstrapLabels("en");
  const keys = Object.keys(en);
  for (const locale of ["en", "fa", "de", "zh", "ru", "fr", "ja", "ko", "ar", "tr"] as const) {
    const got = getBootstrapLabels(locale) as Record<string, string>;
    for (const key of keys) {
      const value = got[key];
      assert.equal(typeof value, "string", `${locale}.${key} is not a string`);
      assert.ok(value.trim().length > 0, `${locale}.${key} is blank`);
      assert.doesNotMatch(value, /^undefined$/);
      // A dotted lowercase key reaching the screen means a lookup key leaked instead of its text.
      assert.doesNotMatch(value, /^[a-z][a-zA-Z0-9]*(?:\.[a-zA-Z0-9-]+)+$/, `${locale}.${key} renders a key: ${value}`);
    }
  }
});

test("a locale with no source for a sentence falls back to the English source, never to another language", () => {
  // "Business Domain" has no entry in any shipped catalog. Falling back to English is the documented
  // contract; falling back to a neighbouring script would be worse than untranslated.
  const en = getBootstrapLabels("en");
  for (const locale of CATALOG_LOCALES) {
    const got = getBootstrapLabels(locale) as Record<string, string>;
    assert.equal(got.projectBusinessDomain, en.projectBusinessDomain, `${locale} invented a translation`);
    assert.doesNotMatch(got.projectBusinessDomain, PERSIAN_SCRIPT);
  }
});

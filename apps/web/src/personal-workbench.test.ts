import assert from "node:assert/strict";
import test from "node:test";

import {
  WORKBENCH_COPY,
  WORKBENCH_LOCALES,
  environmentHref,
  formatWorkbenchDate,
  probeAdmin,
  probeEnterprise,
  formatWorkbenchNumber,
  resolveEnvironments,
  resolveWorkbenchLocale,
  workbenchDirection,
  workbenchHtmlLang,
  workbenchAccountPanelMarkup,
} from "./personal-workbench.js";

test("the workbench ships the ten approved locales", () => {
  assert.deepEqual([...WORKBENCH_LOCALES], ["en", "fa", "de", "zh", "ar", "fr", "ja", "ko", "ru", "tr"]);
  const keys = Object.keys(WORKBENCH_COPY.en) as Array<keyof typeof WORKBENCH_COPY.en>;
  assert.ok(keys.length >= 20);
  for (const locale of WORKBENCH_LOCALES) {
    const copy = WORKBENCH_COPY[locale];
    assert.deepEqual(Object.keys(copy).sort(), [...keys].sort(), locale);
    for (const key of keys) assert.ok(copy[key].trim().length > 1, `${locale}:${key}`);
    assert.notEqual(copy.title, "", locale);
  }
  for (const key of ["title", "subtitle", "projects", "environments", "open", "restricted"] as const) {
    assert.notEqual(WORKBENCH_COPY.fa[key], WORKBENCH_COPY.en[key], `fa:${key}`);
    assert.notEqual(WORKBENCH_COPY.de[key], WORKBENCH_COPY.en[key], `de:${key}`);
    assert.notEqual(WORKBENCH_COPY.tr[key], WORKBENCH_COPY.en[key], `tr:${key}`);
  }
});

test("locale resolution normalizes regional tags and falls back to English", () => {
  assert.equal(resolveWorkbenchLocale("fa-IR"), "fa");
  assert.equal(resolveWorkbenchLocale("tr-TR"), "tr");
  assert.equal(resolveWorkbenchLocale("zh-Hans-CN"), "zh");
  assert.equal(resolveWorkbenchLocale("de-AT"), "de");
  assert.equal(resolveWorkbenchLocale("EN-us"), "en");
  assert.equal(resolveWorkbenchLocale("pt-BR"), "en");
  assert.equal(resolveWorkbenchLocale(null), "en");
  assert.equal(workbenchDirection("fa"), "rtl");
  assert.equal(workbenchDirection("ar"), "rtl");
  for (const locale of WORKBENCH_LOCALES) {
    if (locale === "fa" || locale === "ar") continue;
    assert.equal(workbenchDirection(locale), "ltr", locale);
  }
  assert.equal(workbenchHtmlLang("zh"), "zh-CN");
  assert.equal(workbenchHtmlLang("tr"), "tr-TR");
});

test("environment availability follows server responses, not a role list", () => {
  const granted = resolveEnvironments({ projectsOk: true, enterpriseOk: "granted", adminOk: "granted" });
  assert.deepEqual(granted, [
    { id: "engineering", available: true, reason: "authorized" },
    { id: "enterprise", available: true, reason: "authorized" },
    { id: "admin", available: true, reason: "authorized" },
  ]);
  const engineeringOnly = resolveEnvironments({ projectsOk: true, enterpriseOk: "denied", adminOk: "denied" });
  assert.equal(engineeringOnly[0].available, true);
  assert.equal(engineeringOnly[1].available, false);
  assert.equal(engineeringOnly[1].reason, "no_server_grant");
  assert.equal(engineeringOnly[2].available, false);
  assert.equal(engineeringOnly[2].reason, "no_server_grant");
  const unknown = resolveEnvironments({ projectsOk: false, enterpriseOk: "unknown", adminOk: "unknown" });
  assert.equal(unknown[0].available, false);
  assert.equal(unknown[1].available, false);
  assert.equal(unknown[1].reason, "server_unknown");
  assert.equal(unknown[2].available, false);
  assert.equal(unknown[2].reason, "server_unknown");
});

test("the enterprise probe treats only a 2xx as a grant and never hides on a fault", async () => {
  const respond = (status: number) => async () => new Response("{}", { status });
  assert.equal(await probeEnterprise(respond(200)), "granted");
  assert.equal(await probeEnterprise(respond(201)), "granted");
  assert.equal(await probeEnterprise(respond(403)), "denied");
  assert.equal(await probeEnterprise(respond(401)), "unknown");
  assert.equal(await probeEnterprise(respond(404)), "unknown");
  assert.equal(await probeEnterprise(respond(503)), "unknown");
  assert.equal(await probeEnterprise(async () => { throw new TypeError("offline"); }), "unknown");
});

test("the admin probe asks the real dashboard endpoint and rejects a role-name shortcut", async () => {
  const seen: string[] = [];
  const respond = (status: number) => async (input: RequestInfo | URL) => {
    seen.push(String(input));
    return new Response("{}", { status });
  };
  assert.equal(await probeAdmin(respond(200)), "granted");
  assert.equal(await probeAdmin(respond(403)), "denied");
  assert.equal(await probeAdmin(respond(401)), "unknown");
  assert.equal(await probeAdmin(respond(503)), "unknown");
  assert.equal(await probeAdmin(async () => { throw new TypeError("offline"); }), "unknown");
  for (const url of seen) assert.equal(url, "/api/admin/dashboard");
});

test("environment links stay inside the real product entries", () => {
  assert.equal(environmentHref("engineering"), "/app?view=live");
  assert.equal(environmentHref("engineering", "preview-rps-01"), "/app?project=preview-rps-01&view=live");
  assert.equal(environmentHref("engineering", "a b/c"), "/app?project=a%20b%2Fc&view=live");
  assert.equal(environmentHref("enterprise"), "/cubi/enterprise/dashboard");
  assert.equal(environmentHref("admin"), "/admin/");
  // The admin href ignores a project: Global Administration is tenant-wide.
  assert.equal(environmentHref("admin", "preview-rps-01"), "/admin/");
});

test("dates and numbers are locale aware", () => {
  const iso = "2026-11-20T10:00:00+00:00";
  const en = formatWorkbenchDate("en", iso);
  const fa = formatWorkbenchDate("fa", iso);
  assert.ok(en.length > 5);
  assert.notEqual(en, fa);
  assert.match(fa, /[۰-۹]/, "Persian dates should use Persian digits");
  assert.equal(formatWorkbenchNumber("en", 1234567), "1,234,567");
  assert.match(formatWorkbenchNumber("fa", 1234567), /[۰-۹]/);
  assert.equal(formatWorkbenchDate("de", "not-a-date"), "not-a-date");
});

/** Mirrors the builder's escaper, so a translated sentence can be found in the markup. */
function escapeMarkup(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Reads the copy blob the shared builder escaped into the panel wrapper. */
function workbenchCopyBlob(markup: string): Record<string, string> {
  const raw = /data-account-password-copy="([^"]*)"/.exec(markup)?.[1];
  assert.ok(raw, "the workbench panel carries the copy blob the flow reads");
  return JSON.parse(
    raw
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&amp;/g, "&"),
  ) as Record<string, string>;
}

test("the workbench password section is the shared panel, not a second form", () => {
  const markup = workbenchAccountPanelMarkup("en", WORKBENCH_COPY.en);
  // The hooks both shells and the browser witness query, and the three entries that
  // Help's printed page 83 step 3 keeps closed until the user asks for them.
  for (const hook of ["reveal", "fields", "copy", "rule", "message", "submit"]) {
    assert.ok(markup.includes(`data-account-password-${hook}`), hook);
  }
  assert.deepEqual([...markup.matchAll(/name="accountPassword\.(\w+)"[^>]*disabled/g)].map((m) => m[1]), ["current", "new", "confirm"]);
  assert.match(markup, /<button type="button" class="cp-wb-account-reveal" data-account-password-reveal aria-expanded="false"/);
  assert.match(markup, /<button type="submit" class="cp-wb-account-submit" name="accountPasswordAction" value="change" data-account-password-submit disabled>/);
  assert.match(markup, /data-account-password-fields[\s\S]*?\bhidden\b/);
  assert.ok(!markup.includes("withCsrfHeader"), "the panel does not grow its own transport");
});

test("the workbench keeps its own ten-language wording for the panel", () => {
  const keys = ["account", "currentPassword", "newPassword", "confirmPassword", "changePassword",
    "passwordChanged", "passwordMismatch", "passwordNote", "passwordReveal", "passwordRule", "passwordResult"] as const;
  for (const locale of WORKBENCH_LOCALES) {
    const copy = WORKBENCH_COPY[locale];
    for (const key of keys) assert.ok(copy[key].trim().length > 1, `${locale}:${key}`);
    const markup = workbenchAccountPanelMarkup(locale, copy);
    for (const key of ["passwordNote", "passwordReveal", "currentPassword", "newPassword", "confirmPassword", "passwordRule", "passwordResult", "changePassword"] as const) {
      assert.ok(markup.includes(escapeMarkup(copy[key])), `${locale} shows its own ${key}`);
    }
    // Negative control: the page's English must not leak into a translated panel.
    if (locale !== "en") {
      assert.doesNotMatch(markup, /<span>Current password<\/span>/);
      assert.doesNotMatch(markup, /<span>Password policy<\/span>/);
    }
  }
});

test("the two sentences the workbench had already translated stay translated", () => {
  for (const locale of WORKBENCH_LOCALES) {
    const copy = WORKBENCH_COPY[locale];
    const blob = workbenchCopyBlob(workbenchAccountPanelMarkup(locale, copy));
    // The panel table only speaks English and Persian, so the overlay is what stops
    // a German or Japanese user from getting an English success or mismatch line.
    assert.equal(blob["text.changed"], copy.passwordChanged, `${locale} success line`);
    assert.equal(blob["msg.PASSWORD_CONFIRM_MISMATCH"], copy.passwordMismatch, `${locale} mismatch line`);
    // Everything else still comes from the shared table, so the server codes stay mapped.
    assert.ok(blob["msg.CURRENT_PASSWORD_INVALID"]?.length, `${locale} keeps the code table`);
    assert.ok(blob["text.rule_loading"]?.length, `${locale} keeps the loading line`);
  }
});

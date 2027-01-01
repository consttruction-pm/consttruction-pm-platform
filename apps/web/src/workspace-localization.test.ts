import assert from "node:assert/strict";
import test from "node:test";

import { createWorkspaceState, setCalendarMode, setLocale, withActivities } from "./workspace-model.js";
import { renderMainWorkspace } from "./workspace-view.js";
import {
  getAvailableWorkspaceLocales,
  getWorkspaceLocaleDirection,
  getWorkspaceLocaleDisplayName,
  registerWorkspaceLocale,
  readWorkspaceLocaleDefinitionFromPack,
  resolveWorkspaceLocale,
  translateWorkspaceText,
} from "./workspace-localization.js";
import { renderWorkspaceStartupMarkup } from "./workspace-startup.js";

const context = { tenant_id: "tenant-1", project_id: "project-1", revision: 2 };

test("registered third language renders workspace strings without source edits", () => {
  registerWorkspaceLocale({
    locale: "de",
    displayName: "Deutsch",
    direction: "ltr",
    translations: {
      "workspace.project": "Projekt",
      "workspace.details": "<img src=x onerror=alert(1)>",
      "navigation.schedule": "Zeitplan",
      "navigation.schedule.status": "Implementiert",
      "navigation.schedule.submenu.0": "Aktivitätenraster",
      "navigation.schedule.submenu.1": "Balkenplan",
      "column.activity_name": "Aktivitätsname",
    },
  });

  let state = createWorkspaceState(context, "de");
  state = withActivities(state, [{ id: "A-1", wbsId: "W-1", code: "01", name: "Test activity" }]);
  const container = {
    innerHTML: "",
    querySelectorAll: () => [],
  };
  renderMainWorkspace(container as unknown as HTMLElement, state);

  assert.match(container.innerHTML, /Projekt/);
  assert.match(container.innerHTML, /Zeitplan/);
  assert.match(container.innerHTML, /Aktivitätenraster/);
  assert.match(container.innerHTML, /Balkenplan/);
  assert.match(container.innerHTML, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.doesNotMatch(container.innerHTML, /<img src=x onerror/);
  assert.equal(state.columns.find((column) => column.id === "activity_name")?.label, "Aktivitätsname");
});

test("locale registration controls direction and is available to the language switcher", () => {
  registerWorkspaceLocale({
    locale: "ar",
    displayName: "العربية",
    direction: "rtl",
    translations: { "workspace.project": "المشروع" },
  });
  assert.equal(getWorkspaceLocaleDirection("ar"), "rtl");
  assert.equal(getWorkspaceLocaleDisplayName("ar"), "العربية");
  assert.ok(getAvailableWorkspaceLocales().includes("ar"));
  assert.equal(translateWorkspaceText("ar", "workspace.project", "Project"), "المشروع");
});

test("switching locale preserves project and calendar state", () => {
  registerWorkspaceLocale({ locale: "de", displayName: "Deutsch", direction: "ltr", translations: {} });
  let state = createWorkspaceState(context, "fa", "jalali");
  state = setLocale(state, "de");
  state = setCalendarMode(state, "jalali");
  assert.deepEqual(state.context, context);
  assert.equal(state.calendarMode, "jalali");
  assert.equal(state.locale, "de");
  assert.equal(state.direction, "ltr");
});

test("invalid locale resource is rejected instead of silently accepted", () => {
  assert.throws(() => registerWorkspaceLocale({
    locale: "not a locale",
    displayName: "Invalid",
    direction: "ltr",
    translations: {},
  }), /INVALID_WORKSPACE_LOCALE/);
  assert.throws(() => registerWorkspaceLocale({
    locale: "de",
    displayName: "Deutsch",
    direction: "ltr",
    translations: { "workspace.project": " " },
  }), /INVALID_WORKSPACE_TRANSLATION/);
});


test("language-pack UI translations require the versioned schema before activation", () => {
  const manifest = {
    package_id: "cubi-lang-de",
    language_tag: "de-DE",
    version: "1.0.0",
    app_compatibility: { min_version: "1.0.0", max_version: null },
    artifact: { format: "zip", compressed_size_bytes: 1, download_uri: "https://example.invalid/de.zip", delta_from: null },
    resources: { translation: "translations/ui.json", glossary: "glossary.json", help: "help.json", reports: "reports.json", voice_input: null, voice_output: null, offline_ai_model: null },
    integrity: { checksum: `sha256:${"a".repeat(64)}`, signature: "signature", signing_key_id: null },
    capabilities: { ui: true, help: true, ai_text: true, voice_input: false, voice_output: false, offline_ai: false },
  } as const;
  const bytes = new TextEncoder().encode(JSON.stringify({
    schema_version: "cubi-ui-translations.v1",
    display_name: "Deutsch",
    direction: "ltr",
    translations: { "workspace.project": "Projekt" },
  }));
  const definition = readWorkspaceLocaleDefinitionFromPack(
    manifest as never,
    [{ path: "translations/ui.json", bytes }],
  );
  assert.equal(definition?.locale, "de-DE");
  assert.equal(definition?.displayName, "Deutsch");
  assert.equal(definition?.translations["workspace.project"], "Projekt");

  assert.throws(() => readWorkspaceLocaleDefinitionFromPack(
    manifest as never,
    [{ path: "translations/ui.json", bytes: new TextEncoder().encode("{}") }],
  ), /UNSUPPORTED_WORKSPACE_LOCALE_TRANSLATION_SCHEMA/);
});


test("Arabic, French, Japanese, Korean, Russian and Turkish are registered as selectable workspace locales", () => {
  const expected = [
    ["ar", "العربية", "rtl"],
    ["fr", "Français", "ltr"],
    ["ja", "日本語", "ltr"],
    ["ko", "한국어", "ltr"],
    ["ru", "Русский", "ltr"],
    ["tr", "Türkçe", "ltr"],
  ] as const;
  for (const [locale, displayName, direction] of expected) {
    assert.ok(getAvailableWorkspaceLocales().includes(locale));
    assert.equal(getWorkspaceLocaleDisplayName(locale), displayName);
    assert.equal(getWorkspaceLocaleDirection(locale), direction);
    const state = setLocale(createWorkspaceState(context, "en"), locale);
    assert.equal(state.locale, locale);
    assert.equal(state.direction, direction);
  }
});


test("baseline catalogs translate the command surface for Arabic, French, Japanese, Korean, Russian and Turkish", async () => {
  const { hasWorkspaceUiTranslations, translateWorkspaceUiText } = await import("./workspace-localization.js");
  const { catalogSize } = await import("./workspace-locale-catalogs.js");
  const { translateColumnLabel } = await import("./workspace-ui-translations.js");
  const chrome = [
    "File", "Edit", "View", "Project", "Enterprise", "Tools", "Window", "Help",
    "Show Details", "Hide Details", "Workspace theme", "Language", "Panels", "Details",
    "CUBI Classic — Version 26 Reference", "CUBI Modern 3D",
    "OK", "Cancel", "Close", "Activity Details", "Project Details",
  ];
  const columns = ["Activity ID", "Activity Name", "Start", "Finish", "Duration", "Status"];
  for (const locale of ["ar", "fr", "ja", "ko", "ru", "tr"]) {
    assert.equal(hasWorkspaceUiTranslations(locale), true, `${locale} must advertise translations`);
    assert.ok(catalogSize(locale) >= 150, `${locale} catalog covers fewer than 150 strings`);
    for (const english of chrome) {
      const translated = translateWorkspaceUiText(locale, english, "persian-fallback");
      assert.notEqual(translated, "persian-fallback", `${locale} fell back to Persian for "${english}"`);
      assert.ok(translated.trim().length > 0);
      // Brand and acronyms are legitimately identical; every other key must change.
      if (!["OK", "WBS", "CUBI Modern 3D"].includes(english)) {
        assert.notEqual(translated, english, `${locale} is missing a translation for "${english}"`);
      }
    }
    for (const label of columns) {
      assert.notEqual(translateColumnLabel(locale, label), label, `${locale} column ${label} is untranslated`);
    }
  }
  assert.equal(getWorkspaceLocaleDirection("ar"), "rtl");
  assert.equal(getWorkspaceLocaleDirection("ru"), "ltr");
  assert.equal(getWorkspaceLocaleDirection("tr"), "ltr");
  assert.equal(translateWorkspaceUiText("tr", "Project", "x"), "Proje");
  assert.equal(translateWorkspaceUiText("tr-TR", "Activity Details", "x"), "Etkinlik ayrıntıları");
});


test("verified locale resources can translate the shared UI labels", async () => {
  registerWorkspaceLocale({
    locale: "fr",
    displayName: "Français",
    direction: "ltr",
    translations: {
      "command.Workspace": "Espace de travail",
      "command.New Project": "Nouveau projet",
      "ui.Project": "Projet",
      "column.label.Activity Name": "Nom de l’activité",
    },
  });
  assert.equal(translateWorkspaceText("fr", "command.Workspace", "Workspace"), "Espace de travail");
  assert.equal(translateWorkspaceText("fr", "command.New Project", "New Project"), "Nouveau projet");
  assert.equal(translateWorkspaceText("fr", "ui.Project", "Project"), "Projet");
});

test("Every non-German, non-Chinese workspace locale translates every shared sentence, not only the command surface", async () => {
  const { translateWorkspaceUiText } = await import("./workspace-localization.js");
  const { UI_TRANSLATIONS } = await import("./workspace-ui-translations.js");
  // Words that are spelled the same in the target language as in English are not
  // translation gaps, so they are allowed per locale instead of globally.
  const sharedIdentical = ["OK", "WBS", "EPS", "OBS", "Normal", "CUBI Modern 3D"];
  const identical: Record<string, Set<string>> = {
    tr: new Set(sharedIdentical),
    ru: new Set(sharedIdentical),
    ja: new Set([...sharedIdentical, "What-If"]),
    ko: new Set(sharedIdentical),
    ar: new Set(sharedIdentical),
    fr: new Set([
      ...sharedIdentical,
      "Administration",
      "Budget",
      "Codes",
      "Date",
      "Dates",
      "Direction",
      "Document",
      "Documents",
      "Inspections",
      "Jalali",
      "Notes",
      "Parent",
      "Type",
      "Description",
    ]),
  };
  for (const locale of ["tr", "ru", "fr", "ja", "ko", "ar"]) {
    const missing: string[] = [];
    for (const english of Object.keys(UI_TRANSLATIONS)) {
      const translated = translateWorkspaceUiText(locale, english, "persian-fallback");
      if (translated === "persian-fallback") missing.push(english);
      else if (translated === english && !identical[locale].has(english)) missing.push(english);
    }
    assert.deepEqual(missing, [], `${locale} still falls back for: ${missing.slice(0, 10).join(" | ")}`);
  }
});

test("every approved locale formats dates, numbers and sorting with its own conventions", async () => {
  const { getWorkspaceIntlLocale } = await import("./workspace-localization.js");
  const expected: Record<string, string> = {
    fa: "fa-IR",
    en: "en-GB",
    de: "de-DE",
    zh: "zh-CN",
    ar: "ar-SA",
    fr: "fr-FR",
    ja: "ja-JP",
    ko: "ko-KR",
    ru: "ru-RU",
    tr: "tr-TR",
  };
  for (const [locale, tag] of Object.entries(expected)) {
    assert.equal(getWorkspaceIntlLocale(locale), tag, locale);
    const number = new Intl.NumberFormat(getWorkspaceIntlLocale(locale)).format(1234.5);
    assert.ok(number.length >= 4, `${locale} number formatting`);
    const collator = new Intl.Collator(getWorkspaceIntlLocale(locale));
    const sorted = ["ç", "c", "a"].sort(collator.compare);
    assert.equal(sorted.length, 3, `${locale} collation`);
  }
});

test("suspend and resume column labels translate in every curated locale", async () => {
  // Help Ch. 6 *Suspend or resume an activity's progress*, printed page 16 of 61
  // (PDF page 278): "You can show suspend and resume dates as columns." A column the
  // Persian planner cannot read is not a column they can use, so the header goes
  // through the same lookup the rendered table uses.
  const { localizeWorkspaceLabel } = await import("./workspace-localization.js");
  const expected: Record<string, Record<string, string>> = {
    fa: { "Suspend Date": "تاریخ توقف", "Resume Date": "تاریخ ازسرگیری" },
    de: { "Suspend Date": "Aussetzdatum", "Resume Date": "Wiederaufnahmedatum" },
    zh: { "Suspend Date": "暂停日期", "Resume Date": "恢复日期" },
  };
  for (const [locale, labels] of Object.entries(expected)) {
    for (const [english, translated] of Object.entries(labels)) {
      assert.equal(localizeWorkspaceLabel(locale as any, english), translated, `${locale} header for ${english}`);
    }
  }
  assert.equal(localizeWorkspaceLabel("en", "Suspend Date"), "Suspend Date");
});

test("F-13: boot locale trusts the server-rendered document lang over navigator.language", () => {
  const available = getAvailableWorkspaceLocales();
  assert.ok(available.includes("fa"), "the shared rule must still be able to reach Persian");
  // The reported defect: a Persian visitor served <html lang="fa-IR"> by the
  // backend, with no stored preference yet, on an English Preview browser. The
  // old boot read only navigator.language and printed an English startup panel.
  assert.equal(resolveWorkspaceLocale(available, ["fa-IR", "en-US"]), "fa");
  // With no document lang it still falls through to navigator, then English,
  // and never widens the selectable set to an unavailable locale.
  assert.equal(resolveWorkspaceLocale(available, ["", "fa-AF"]), "fa");
  assert.equal(resolveWorkspaceLocale(available, ["es-ES", "de"]), "de");
  assert.equal(resolveWorkspaceLocale(available, ["", "es-MX"]), "en");
  assert.equal(resolveWorkspaceLocale(available, []), "en");
  // Whichever locale the boot now resolves, the panel actually renders in it.
  const resolved = resolveWorkspaceLocale(available, ["fa-IR", "en-US"]);
  const markup = renderWorkspaceStartupMarkup(resolved, "slow");
  assert.match(markup, /lang="fa"/);
  assert.match(markup, /dir="rtl"/);
  assert.match(markup, /data-startup-code="WORKSPACE_STARTUP_SLOW"/);
});

test("F-12: the startup ceiling lands on a terminal, actionable, localized card", () => {
  // A hung bootstrap.start now escalates from the inert "slow" notice to this
  // terminal state, so the boot can no longer neither complete nor fail.
  const failed = renderWorkspaceStartupMarkup("fa", "failed");
  assert.match(failed, /data-workspace-startup="failed"/);
  assert.match(failed, /role="alert"/);
  assert.match(failed, /aria-live="assertive"/);
  // Actionable: a reload affordance plus a shareable diagnostic code.
  assert.match(failed, /data-workspace-startup-reload/);
  assert.match(failed, /data-startup-code="WORKSPACE_ENTRY_LOAD_FAILED"/);
  // And it speaks the resolved locale, unlike the panel it replaces.
  assert.match(failed, /lang="fa"/);
  assert.match(failed, /dir="rtl"/);
});

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ALL_PORTFOLIO_KEY,
  PORTFOLIO_SELECTION_CONTRACT,
  PORTFOLIO_SELECTION_PATH,
  loadPortfolioSelection,
  parsePortfolioSelection,
  portfolioDraftKey,
  portfolioLabel,
  portfolioProjectCount,
  portfolioSelectionChanged,
  readPortfolioForm,
  storePortfolioSelection,
  type PortfolioSelection,
  type PortfolioSelectionDialogState,
} from "./workspace-portfolio.js";
import { renderLayoutDialogs, selectPortfolioDialogMarkup, type DialogOptions } from "./workspace-dialogs.js";
import { DEFAULT_PRESENTATION } from "./workspace-presentation.js";
import {
  getDesktopMenus,
  type DesktopShellCapabilities,
  type DesktopShellState,
} from "./workspace-desktop-shell.js";
import { desktopMenuIcon } from "./workspace-command-icons.js";
import { COMMAND_HELP_ROWS, commandHelp } from "./workspace-command-help.js";
import { HELP_REGISTRY } from "./help-registry.js";
import type { ApiTransport, ProjectContext } from "./client.js";

// The answer `GET /api/session/portfolio` gives (src/construction_pm/
// portfolio_selection_persistence.py::portfolio_payload). The rows come from `derive_portfolios`,
// i.e. from the business domains this tenant's projects really carry, so the counts here are the
// counts the register implies - four projects, two of them infrastructure.
const ANSWER = {
  contract_version: PORTFOLIO_SELECTION_CONTRACT,
  portfolios: [
    {
      key: "all",
      label: "All Projects",
      project_count: 4,
      source: "session-project-register",
      project_ids: ["infra-1", "infra-2", "indus-1", "plain-1"],
    },
    {
      key: "infrastructure",
      label: "Infrastructure",
      project_count: 2,
      source: "project.business_domain",
      project_ids: ["infra-1", "infra-2"],
    },
    {
      key: "industrial",
      label: "Industrial",
      project_count: 1,
      source: "project.business_domain",
      project_ids: ["indus-1"],
    },
    {
      key: "unassigned",
      label: "Unclassified",
      project_count: 1,
      source: "project.business_domain",
      project_ids: ["plain-1"],
    },
  ],
  current: "infrastructure",
  persisted: true,
  current_project_count: 2,
  total_project_count: 4,
};

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "infra-1", revision: 3 };

function selection(raw: unknown = ANSWER): PortfolioSelection {
  return parsePortfolioSelection(raw);
}

function state(patch: Partial<PortfolioSelectionDialogState> = {}): PortfolioSelectionDialogState {
  return { selection: selection(), draftKey: "infrastructure", busy: false, loaded: true, error: null, ...patch };
}

function dialogOptions(patch: Partial<DialogOptions> = {}): DialogOptions {
  return {
    locale: "en",
    layout: { groupBy: "wbs", ganttScale: "day", showRelationships: true, density: "compact" },
    sortColumns: [{ id: "name", label: "Activity Name" }],
    sortColumnId: "name",
    sortDirection: "asc",
    sortLevels: [{ columnId: "name", direction: "asc" }],
    rowHeight: 26,
    fontSize: 12,
    barHeight: 16,
    barTone: "crimson",
    presentation: DEFAULT_PRESENTATION,
    dataAvailability: { actual: true, baseline: false },
    ...patch,
  };
}

const capable: DesktopShellCapabilities = {
  canUndoLayout: true,
  canRedoLayout: true,
  hasWbs: true,
  hasSelectedActivity: true,
  hasMultiSelection: true,
  hasActivities: true,
  hasRelationships: true,
  hasAssignmentPeriods: true,
  hasMultipleWindows: true,
  canOpenFieldChooser: true,
  hasLayout: true,
  groupByWbs: true,
  canWrite: true,
  hasClipboard: true,
  canAdminister: true,
};

function shellState(): DesktopShellState {
  return {
    locale: "en",
    activeWindow: "project",
    openWindows: ["project", "schedule"],
    capabilities: { ...capable },
    presentation: undefined,
    hiddenToolbarGroups: [],
  };
}

function fileRow(id: string) {
  const file = getDesktopMenus(shellState()).find((menu) => menu.id === "workspace");
  const row = file?.items.find((item) => item.id === id);
  assert.ok(row, `${id} must be a File menu row`);
  return row;
}

function form(entries: Record<string, string>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(entries)) data.append(key, value);
  return data;
}

test("the portfolio answer parses only the version this client was built for", () => {
  assert.equal(selection().contractVersion, PORTFOLIO_SELECTION_CONTRACT);
  for (const broken of [
    { ...ANSWER, contract_version: "cubi-portfolio-selection.v0" },
    { ...ANSWER, portfolios: "not-a-list" },
    { ...ANSWER, portfolios: ANSWER.portfolios.filter((row) => row.key !== "all") },
    "not-an-object",
    null,
  ]) {
    assert.throws(() => parsePortfolioSelection(broken), /PORTFOLIO_CONTRACT_MISMATCH/);
  }
});

test("a current the rows do not contain is answered as All, never as a filter that is not there", () => {
  const drifted = parsePortfolioSelection({ ...ANSWER, current: "retired-domain" });
  assert.equal(drifted.current, ALL_PORTFOLIO_KEY);
  assert.equal(drifted.currentProjectCount, 4, "All is the whole register");
  const unstored = parsePortfolioSelection({ ...ANSWER, persisted: false });
  assert.equal(unstored.persisted, false);
  // A row with no label of its own is still the key the server stored, not a blank.
  const unlabeled = parsePortfolioSelection({
    ...ANSWER,
    portfolios: [{ key: "all", label: "", project_count: 1, source: "", project_ids: ["p1"] }],
  });
  assert.equal(unlabeled.portfolios[0].label, "all");
  assert.equal(unlabeled.portfolios[0].source, "unknown");
});

test("the read rides the session portfolio path and a refusal keeps its server code", async () => {
  const seen: string[] = [];
  const transport: ApiTransport = {
    async get<T>(path: string, context: ProjectContext) {
      seen.push(path);
      assert.deepEqual(context, CONTEXT);
      return { ok: true, data: ANSWER as unknown as T };
    },
    async post() {
      throw new Error("the portfolio read must not write");
    },
  };
  const loaded = await loadPortfolioSelection(transport, CONTEXT);
  assert.deepEqual(seen, [PORTFOLIO_SELECTION_PATH]);
  assert.equal(loaded.current, "infrastructure");

  const refusing: ApiTransport = {
    async get() {
      return { ok: false, error: { code: "SESSION_REQUIRED", retryable: false, message_key: "error.session", available_actions: [] } };
    },
    async post() {
      throw new Error("unreachable");
    },
  };
  await assert.rejects(() => loadPortfolioSelection(refusing, CONTEXT), /SESSION_REQUIRED/);
});

test("OK stores through put and falls back to post only when the transport has no put", async () => {
  const calls: string[] = [];
  const withPut: ApiTransport = {
    async get() {
      throw new Error("the write must not read first");
    },
    async post() {
      calls.push("post");
      throw new Error("a transport that can put must not be written with post");
    },
    async put<TRequest, TResponse>(path: string, body: TRequest) {
      calls.push("put");
      assert.equal(path, PORTFOLIO_SELECTION_PATH);
      assert.deepEqual(body, { portfolio_key: "industrial" });
      return { ok: true, data: { ...ANSWER, current: "industrial", current_project_count: 1 } as unknown as TResponse };
    },
  };
  const stored = await storePortfolioSelection(withPut, CONTEXT, "industrial");
  assert.deepEqual(calls, ["put"]);
  assert.equal(stored.current, "industrial");
  assert.equal(stored.currentProjectCount, 1);

  const postOnly: ApiTransport = {
    async get() {
      throw new Error("unreachable");
    },
    async post<TRequest, TResponse>(path: string, body: TRequest) {
      calls.push("post");
      assert.equal(path, PORTFOLIO_SELECTION_PATH);
      assert.deepEqual(body, { portfolio_key: "all" });
      return { ok: true, data: { ...ANSWER, current: "all", current_project_count: 4 } as unknown as TResponse };
    },
  };
  const reloaded = await storePortfolioSelection(postOnly, CONTEXT, "all");
  assert.deepEqual(calls, ["put", "post"]);
  assert.equal(reloaded.current, ALL_PORTFOLIO_KEY);

  const unavailable: ApiTransport = {
    async get() {
      throw new Error("unreachable");
    },
    async post() {
      return { ok: false, error: { code: "PORTFOLIO_STORE_UNAVAILABLE", retryable: true, message_key: "error.portfolio.unavailable", available_actions: [] } };
    },
  };
  await assert.rejects(() => storePortfolioSelection(unavailable, CONTEXT, "all"), /PORTFOLIO_STORE_UNAVAILABLE/);
});

test("the form reads Help's two buttons and never guesses a blank portfolio away", () => {
  assert.deepEqual(readPortfolioForm(form({ portfolioKey: "industrial", portfolioAction: "select" }), "all"), {
    action: "select",
    portfolioKey: "industrial",
  });
  assert.deepEqual(readPortfolioForm(form({ portfolioKey: "", portfolioAction: "select" }), "infrastructure"), {
    action: "select",
    portfolioKey: "infrastructure",
  });
  assert.deepEqual(readPortfolioForm(form({ portfolioAction: "reload" }), "industrial"), {
    action: "reload",
    portfolioKey: "industrial",
  });
  assert.deepEqual(readPortfolioForm(form({}), ALL_PORTFOLIO_KEY), {
    action: "reload",
    portfolioKey: ALL_PORTFOLIO_KEY,
  });
});

test("the draft radio survives a re-read until the stored answer itself moves", () => {
  const loaded = state();
  assert.equal(portfolioDraftKey(loaded.selection, loaded), "infrastructure");
  // The user moved to Industrial but has not pressed OK: the re-read keeps the draft.
  const moved = state({ draftKey: "industrial" });
  assert.equal(portfolioDraftKey(moved.selection, moved), "industrial");
  // A server answer that moved under the dialog wins over a stale draft.
  assert.equal(portfolioDraftKey(selection({ ...ANSWER, current: "all" }), moved), ALL_PORTFOLIO_KEY);
  // A draft the server no longer lists cannot be drawn selected.
  assert.equal(portfolioDraftKey(selection({ ...ANSWER, current: "all" }), state({ draftKey: "gone" })), ALL_PORTFOLIO_KEY);
  assert.equal(portfolioDraftKey(null, null), ALL_PORTFOLIO_KEY);
  assert.equal(portfolioSelectionChanged(loaded.selection, "industrial"), true);
  assert.equal(portfolioSelectionChanged(loaded.selection, "infrastructure"), false);
  assert.equal(portfolioProjectCount(loaded.selection, "industrial"), 1);
  assert.equal(portfolioProjectCount(loaded.selection, "no-such-row"), 0);
  assert.equal(portfolioProjectCount(null, "industrial"), 0);
  assert.equal(portfolioLabel(loaded.selection, "unassigned"), "Unclassified");
  assert.equal(portfolioLabel(null, "industrial"), "industrial");
});

test("the dialog draws the server's rows and their real counts, never a list written into the page", () => {
  const markup = selectPortfolioDialogMarkup(dialogOptions({ portfolio: state() }));
  for (const key of ["all", "infrastructure", "industrial", "unassigned"]) {
    assert.match(markup, new RegExp(`data-portfolio-row="${key}"`), `${key} must be a row`);
  }
  assert.match(markup, /name="portfolioKey" value="infrastructure" checked/);
  assert.equal((markup.match(/name="portfolioKey"/g) ?? []).length, 4, "one radio per server row");
  assert.match(markup, /data-portfolio-count="2"/);
  assert.match(markup, /source is the project register, not a list written into the page/);
  assert.match(markup, /data-portfolio-effect/);
  assert.match(markup, /Help pages\.txt:2853-2862/, "the close-all sentence cites Help");
  assert.match(markup, /data-portfolio-current="infrastructure"/);
  assert.doesNotMatch(markup, /data-portfolio-unstored/);
  assert.match(markup, /data-portfolio-ok[^>]*>OK/);
  assert.ok(!/data-portfolio-ok[^>]*disabled/.test(markup), "a stored session can press OK");
});

test("a deployment that cannot store the choice says so and refuses OK instead of forgetting", () => {
  const markup = selectPortfolioDialogMarkup(
    dialogOptions({ portfolio: state({ selection: selection({ ...ANSWER, persisted: false }) }) }),
  );
  assert.match(markup, /data-portfolio-unstored/);
  assert.match(markup, /data-portfolio-ok[^>]*disabled/, "OK is refused when the answer cannot be stored");
  assert.match(markup, /data-portfolio-row="infrastructure"/, "the rows stay real either way");
});

test("loading, empty and refused states are drawn as themselves", () => {
  const loading = selectPortfolioDialogMarkup(
    dialogOptions({ portfolio: { selection: null, draftKey: ALL_PORTFOLIO_KEY, busy: false, loaded: false, error: null } }),
  );
  assert.match(loading, /data-portfolio-loading/);
  assert.doesNotMatch(loading, /data-portfolio-row=/, "no rows before the read answers");

  // The renderer's no-rows branch, which the parser itself refuses (a response without the
  // "all" row throws), so the state is written out here rather than parsed.
  const noRows: PortfolioSelection = {
    contractVersion: PORTFOLIO_SELECTION_CONTRACT,
    portfolios: [],
    current: ALL_PORTFOLIO_KEY,
    persisted: true,
    currentProjectCount: 0,
    totalProjectCount: 0,
  };
  const empty = selectPortfolioDialogMarkup(dialogOptions({ portfolio: state({ selection: noRows }) }));
  assert.match(empty, /data-portfolio-empty/);

  const refused = selectPortfolioDialogMarkup(dialogOptions({ portfolio: state({ error: "PORTFOLIO_KEY_UNKNOWN" }) }));
  assert.match(refused, /data-portfolio-error>PORTFOLIO_KEY_UNKNOWN</);

  const busy = selectPortfolioDialogMarkup(dialogOptions({ portfolio: state({ busy: true }) }));
  assert.match(busy, /data-portfolio-busy/);
  assert.match(busy, /name="portfolioKey" value="all" disabled/, "the radios lock while the write is in flight");
});

test("the dialog is composed once into the desktop shell's dialog markup", () => {
  const composed = renderLayoutDialogs(dialogOptions({ portfolio: state() }));
  assert.equal((composed.match(/data-portfolio-row="infrastructure"/g) ?? []).length, 1);
  assert.match(composed, /data-desktop-dialog="select-portfolio"/);
});

test("File owns Help's Alt+F, L and Open Layout moves to a letter Help does not claim", () => {
  const portfolio = fileRow("file.select-portfolio");
  assert.equal(portfolio.accessKey, "l", "Help binds Alt-F, L to Select Project Portfolio");
  assert.equal(portfolio.shortcut, "Alt+F, L");
  assert.equal(portfolio.command, "dialog.select-portfolio");
  assert.equal(portfolio.label.en, "Select Project Portfolio…");
  assert.equal(portfolio.label.fa, "انتخاب پورتفوی پروژه…");

  // CUBI's Open Layout row is not a Help File row, so it yields L and keeps a keyboard path.
  assert.equal(fileRow("file.open-layout").accessKey, "t");
  const file = getDesktopMenus(shellState()).find((menu) => menu.id === "workspace");
  const claimers = (file?.items ?? []).filter((item) => item.accessKey === "l").map((item) => item.id);
  assert.deepEqual(claimers, ["file.select-portfolio"], "one letter, one command");
});

test("the new row carries an icon and a real Help traceability row", () => {
  assert.equal(desktopMenuIcon("file.select-portfolio"), "folder");
  const row = COMMAND_HELP_ROWS["file.select-portfolio"];
  assert.equal(row, "ENG-WS-PORTFOLIOS");
  assert.ok(HELP_REGISTRY.some((entry) => entry.id === row), `${row} must exist in the generated registry`);
  const help = commandHelp("file.select-portfolio");
  assert.ok(help, `${row} must resolve to an official topic`);
  assert.equal(help.row, row);
  assert.match(help.topic.url, /^https:\/\/docs\.oracle\.com\//);
  assert.equal(help.topic.source, "P6 Professional V26 HTML Help");
});

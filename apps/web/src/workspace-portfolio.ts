import type { ApiTransport, ProjectContext } from "./client.js";

/**
 * File > Select Project Portfolio (Help v26, "Using Hot Keys" `Alt-F, L` at
 * docs/reference/help/engineering-v26/pages.txt:2062; the action description is
 * pages.txt:2853-2862 and the procedure "Change the current portfolio" is
 * pages.txt:6750-6759).
 *
 * Help's own sentence defines the whole parity target: "When you open a portfolio, the module
 * closes all open projects, then displays the projects contained in the selected portfolio in the
 * Projects window", and the Open Project dialog adds "Only projects in the selected portfolio are
 * available in the Open Project table" (pages.txt:33562). So this is a filter over the project
 * list the account can already read - not a project switch, and not a portfolio editor. Portfolio
 * authoring lives under Enterprise > Project Portfolios, which CUBI settled as
 * MENU_ABSENT_BY_PRODUCT_DECISION on K071, and Help's Welcome dialog ties portfolio availability
 * to the assignment and edit rights a user already holds (pages.txt:37564-37575) rather than to a
 * named privilege option; the one portfolio option in the Administration chapter
 * (pages.txt:26199) is the authoring privilege. Nothing here therefore invents a grant: the read
 * rides the ordinary project read and the write stores one session preference.
 *
 * The rows themselves come from the server (`cubi-portfolio-selection.v1`), which derives them
 * from the persisted Business Domain of this tenant's projects - CUBI's declared replacement for
 * P6's EPS. This module parses that answer; it never builds a portfolio list in the browser.
 */

export const PORTFOLIO_SELECTION_CONTRACT = "cubi-portfolio-selection.v1";
export const PORTFOLIO_SELECTION_PATH = "/api/session/portfolio";
export const ALL_PORTFOLIO_KEY = "all";

export type PortfolioOptionView = {
  key: string;
  label: string;
  projectCount: number;
  source: string;
  projectIds: string[];
};

export type PortfolioSelection = {
  contractVersion: string;
  portfolios: PortfolioOptionView[];
  current: string;
  /** False when the deployment cannot store the choice, which the dialog says out loud. */
  persisted: boolean;
  currentProjectCount: number;
  totalProjectCount: number;
};

export type PortfolioSelectionDialogState = {
  selection: PortfolioSelection | null;
  /** The radio the user is on before pressing OK; Help's OK is what stores it. */
  draftKey: string;
  busy: boolean;
  loaded: boolean;
  error: string | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * The server answer, or a stated refusal. A malformed contract throws instead of degrading to an
 * empty picker: an empty portfolio list would look exactly like a tenant with no projects.
 */
export function parsePortfolioSelection(raw: unknown): PortfolioSelection {
  if (!isRecord(raw) || raw.contract_version !== PORTFOLIO_SELECTION_CONTRACT) {
    throw new Error("PORTFOLIO_CONTRACT_MISMATCH");
  }
  const rows = Array.isArray(raw.portfolios) ? raw.portfolios : null;
  if (!rows) throw new Error("PORTFOLIO_CONTRACT_MISMATCH");
  const portfolios = rows
    .filter(isRecord)
    .filter((item) => typeof item.key === "string" && item.key !== "")
    .map((item) => ({
      key: String(item.key),
      label: typeof item.label === "string" && item.label !== "" ? String(item.label) : String(item.key),
      projectCount: Number.isFinite(item.project_count) ? Number(item.project_count) : 0,
      source: typeof item.source === "string" && item.source !== "" ? String(item.source) : "unknown",
      projectIds: Array.isArray(item.project_ids)
        ? item.project_ids.filter((id): id is string => typeof id === "string")
        : [],
    }));
  if (!portfolios.some((option) => option.key === ALL_PORTFOLIO_KEY)) {
    throw new Error("PORTFOLIO_CONTRACT_MISMATCH");
  }
  const current = typeof raw.current === "string" && raw.current !== "" ? raw.current : ALL_PORTFOLIO_KEY;
  // A stored key the rows no longer contain is answered as All - the same normalization the
  // route performs (portfolio_selection_persistence.portfolio_payload). The count that came with
  // the stale key belongs to a portfolio this session is not looking at, so it is dropped with it.
  const listed = portfolios.some((option) => option.key === current);
  const resolved = listed ? current : ALL_PORTFOLIO_KEY;
  const statedCount = Number.isFinite(raw.current_project_count) ? Number(raw.current_project_count) : null;
  return {
    contractVersion: PORTFOLIO_SELECTION_CONTRACT,
    portfolios,
    current: resolved,
    persisted: raw.persisted === true,
    currentProjectCount:
      listed && statedCount !== null
        ? statedCount
        : portfolios.find((option) => option.key === resolved)?.projectCount ?? 0,
    totalProjectCount: Number.isFinite(raw.total_project_count)
      ? Number(raw.total_project_count)
      : portfolios.find((option) => option.key === ALL_PORTFOLIO_KEY)?.projectCount ?? 0,
  };
}

/** The read the dialog opens with. */
export async function loadPortfolioSelection(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<PortfolioSelection> {
  const result = await transport.get<unknown>(PORTFOLIO_SELECTION_PATH, context);
  if (!result.ok) throw new Error(result.error.code);
  return parsePortfolioSelection(result.data);
}

/**
 * Help's OK: store the choice for this session and answer with the same contract, so the caller
 * re-renders from the server's truth rather than from what it clicked.
 */
export async function storePortfolioSelection(
  transport: ApiTransport,
  context: ProjectContext,
  portfolioKey: string,
): Promise<PortfolioSelection> {
  const body = { portfolio_key: portfolioKey };
  const result = transport.put
    ? await transport.put<typeof body, unknown>(PORTFOLIO_SELECTION_PATH, body, context)
    : await transport.post<typeof body, unknown>(PORTFOLIO_SELECTION_PATH, body, context);
  if (!result.ok) throw new Error(result.error.code);
  return parsePortfolioSelection(result.data);
}

/**
 * The two controls this dialog has: which radio is selected, and whether the user pressed OK
 * ("select") or asked the host to re-read the session ("reload"). Absent or blank answers keep
 * the current selection rather than guessing, because a blank key would silently mean "All".
 */
export function readPortfolioForm(
  data: FormData,
  fallbackKey: string,
): { action: "select" | "reload"; portfolioKey: string } {
  const raw = data.get("portfolioKey");
  const key = typeof raw === "string" && raw.trim() !== "" ? raw.trim() : fallbackKey;
  const action = String(data.get("portfolioAction") ?? "reload");
  return { action: action === "select" ? "select" : "reload", portfolioKey: key };
}

/** The radio to draw selected: the stored answer wins unless the user moved the selection. */
export function portfolioDraftKey(
  selection: PortfolioSelection | null,
  previous: PortfolioSelectionDialogState | null,
): string {
  if (!selection) return previous?.draftKey ?? ALL_PORTFOLIO_KEY;
  if (previous && previous.loaded && previous.selection?.current === selection.current) {
    if (selection.portfolios.some((option) => option.key === previous.draftKey)) {
      return previous.draftKey;
    }
  }
  return selection.current;
}

/**
 * The state a *read* of the portfolio selection leaves behind.
 *
 * Unlike the write dialogs, nothing here is a one-shot outcome: the dialog's whole surface is
 * the server's answer, so a successful read is rebuilt from it (`draftKey` through
 * `portfolioDraftKey`, which keeps the radio only while that row is still offered). A failed
 * read keeps the previous answer and names the failure - the operator must still be able to see
 * which portfolio the narrowed list was filtered to.
 */
export function portfolioReadResult(
  previous: PortfolioSelectionDialogState | null,
  outcome: { ok: true; selection: PortfolioSelection | null } | { ok: false; error: string },
): PortfolioSelectionDialogState {
  if (outcome.ok) {
    return {
      selection: outcome.selection,
      draftKey: portfolioDraftKey(outcome.selection, previous),
      busy: false,
      loaded: true,
      error: null,
    };
  }
  return { ...(previous ?? { selection: null, draftKey: ALL_PORTFOLIO_KEY, busy: false, loaded: false, error: null }), busy: false, loaded: false, error: outcome.error };
}

/** Whether a row differs from what the session already has stored. */
export function portfolioSelectionChanged(
  selection: PortfolioSelection | null,
  draftKey: string,
): boolean {
  return (selection?.current ?? ALL_PORTFOLIO_KEY) !== draftKey;
}

/**
 * The projects the narrowed list should keep, per the server's own filter. The browser never
 * re-derives membership; this only answers "did the visible set change" for the confirmation copy
 * Help draws ("closes all open projects, then displays the projects contained in the selected
 * portfolio"), which needs a count to be honest.
 */
export function portfolioProjectCount(
  selection: PortfolioSelection | null,
  key: string,
): number {
  if (!selection) return 0;
  return selection.portfolios.find((option) => option.key === key)?.projectCount ?? 0;
}

export function portfolioLabel(selection: PortfolioSelection | null, key: string): string {
  return selection?.portfolios.find((option) => option.key === key)?.label ?? key;
}

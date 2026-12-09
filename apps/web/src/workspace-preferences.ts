import type { WorkspaceLocale, WorkspaceMenuKey } from "./workspace-model.js";
import { WORKSPACE_NAVIGATION } from "./workspace-navigation.js";

/**
 * Browser-local preferences that must survive a refresh without inventing a
 * server-side concept. Every value is re-validated against the current build
 * and the session's own project list before it is used, so stale storage can
 * never open a project the user cannot access or a menu that no longer exists.
 */
export const WORKSPACE_LOCALE_STORAGE_KEY = "cubi:workspace-locale";
export const WORKSPACE_MENU_STORAGE_KEY = "cubi:workspace-menu";
export const WORKSPACE_PROJECT_STORAGE_KEY = "cubi:workspace-project";
/** The public language routes own this key; the workspace acknowledges it on first visit. */
export const LANDING_LOCALE_STORAGE_KEY = "cubi:landing-locale";

export type PreferenceStorage = Pick<Storage, "getItem" | "setItem"> & Partial<Pick<Storage, "removeItem">>;

const WORKSPACE_MENU_KEYS: readonly WorkspaceMenuKey[] = WORKSPACE_NAVIGATION.map(
  (item) => item.key,
);

function browserStorage(): PreferenceStorage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    // Storage can be disabled by policy or a privacy mode; the UI must still work.
    return null;
  }
}

export function readStoredValue(
  key: string,
  storage: PreferenceStorage | null = browserStorage(),
): string | null {
  try {
    const value = storage?.getItem(key)?.trim();
    return value ? value : null;
  } catch {
    return null;
  }
}

export function writeStoredValue(
  key: string,
  value: string | null,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  try {
    if (value === null) storage?.removeItem?.(key);
    else storage?.setItem(key, value);
  } catch {
    // A blocked storage write must not block navigation or project work.
  }
}

export function isWorkspaceMenuKey(value: string): value is WorkspaceMenuKey {
  return (WORKSPACE_MENU_KEYS as readonly string[]).includes(value);
}

/** An id in a per-user register: a trimmed string, never a runaway blob. */
const MAX_SCOPED_ID_LENGTH = 200;

/**
 * Shared browsers mean shared `localStorage`, so every per-user register is one
 * `{ [userId]: id }` object whose rows are re-validated on read. A corrupted
 * value, an array, a non-string or an over-long id is dropped instead of being
 * guessed at, and an empty user id can never address a row.
 */
function readUserScopedMap(
  key: string,
  storage: PreferenceStorage | null,
): Map<string, string> {
  const entries = new Map<string, string>();
  const raw = readStoredValue(key, storage);
  if (!raw) return entries;
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return entries;
    for (const [userId, value] of Object.entries(parsed as Record<string, unknown>)) {
      const user = userId.trim();
      const id = typeof value === "string" ? value.trim() : "";
      if (user && id && id.length <= MAX_SCOPED_ID_LENGTH) entries.set(user, id);
    }
  } catch {
    // Corrupted storage reads as an empty register, never as a crash.
  }
  return entries;
}

function writeUserScopedMap(
  key: string,
  userId: string,
  value: string | null,
  storage: PreferenceStorage | null,
): void {
  const normalizedUser = userId.trim();
  if (!normalizedUser) return;
  const entries = readUserScopedMap(key, storage);
  const normalizedValue = value?.trim() ?? "";
  if (normalizedValue && normalizedValue.length <= MAX_SCOPED_ID_LENGTH) {
    entries.set(normalizedUser, normalizedValue);
  } else {
    entries.delete(normalizedUser);
  }
  if (!entries.size) {
    writeStoredValue(key, null, storage);
    return;
  }
  const record: Record<string, string> = {};
  for (const [user, id] of entries) record[user] = id;
  writeStoredValue(key, JSON.stringify(record), storage);
}

/** Stored workspace language, then the language route the visitor chose publicly. */
export function readWorkspaceLocalePreference(
  available: readonly string[],
  storage: PreferenceStorage | null = browserStorage(),
): WorkspaceLocale | null {
  const workspace = readStoredValue(WORKSPACE_LOCALE_STORAGE_KEY, storage);
  if (workspace && available.includes(workspace)) return workspace;
  const landing = readStoredValue(LANDING_LOCALE_STORAGE_KEY, storage);
  if (landing && available.includes(landing)) return landing;
  return null;
}

export function rememberWorkspaceLocale(
  locale: WorkspaceLocale,
  available: readonly string[],
  storage: PreferenceStorage | null = browserStorage(),
): void {
  if (!available.includes(locale)) return;
  writeStoredValue(WORKSPACE_LOCALE_STORAGE_KEY, locale, storage);
}

export function readWorkspaceMenuPreference(
  storage: PreferenceStorage | null = browserStorage(),
): WorkspaceMenuKey | null {
  const value = readStoredValue(WORKSPACE_MENU_STORAGE_KEY, storage);
  return value && isWorkspaceMenuKey(value) ? value : null;
}

export function rememberWorkspaceMenu(
  menu: WorkspaceMenuKey,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  if (!isWorkspaceMenuKey(menu)) return;
  writeStoredValue(WORKSPACE_MENU_STORAGE_KEY, menu, storage);
}

export function readWorkspaceProjectPreference(
  userId: string,
  storage: PreferenceStorage | null = browserStorage(),
): string | null {
  return readUserScopedMap(WORKSPACE_PROJECT_STORAGE_KEY, storage).get(userId.trim()) ?? null;
}

export function rememberWorkspaceProject(
  userId: string,
  projectId: string | null,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  writeUserScopedMap(WORKSPACE_PROJECT_STORAGE_KEY, userId, projectId, storage);
}

/**
 * Help p.68 Project > Set Default Project. P6 keeps this in the user's own
 * profile, and the platform has no server field for it, so the choice lives in
 * this browser under the signed-in user - the same mechanism as the recent
 * projects register, and deliberately a separate key from the remembered
 * "last opened" project: an explicit default must survive opening something
 * else, and neither one ever authorizes access. Bootstrap still re-checks the
 * id against the project list the server returns for this session.
 */
export const WORKSPACE_DEFAULT_PROJECT_STORAGE_KEY = "cubi:workspace-default-project:v1";

export function readDefaultProject(
  userId: string,
  storage: PreferenceStorage | null = browserStorage(),
): string | null {
  return readUserScopedMap(WORKSPACE_DEFAULT_PROJECT_STORAGE_KEY, storage).get(userId.trim()) ?? null;
}

export function writeDefaultProject(
  userId: string,
  projectId: string | null,
  storage: PreferenceStorage | null = browserStorage(),
): void {
  writeUserScopedMap(WORKSPACE_DEFAULT_PROJECT_STORAGE_KEY, userId, projectId, storage);
}

/**
 * A project selection can be carried in a link (?project=...) so a copied URL
 * reopens the same workspace. The server remains authoritative: bootstrap only
 * accepts it when the signed-in user's own project list contains it.
 */
export function readRequestedProjectId(search: string): string | null {
  try {
    const value = new URLSearchParams(search).get("project")?.trim() ?? "";
    return value && value.length <= 200 ? value : null;
  } catch {
    return null;
  }
}

export function requestedProjectHref(href: string, projectId: string | null): string {
  try {
    const url = new URL(href);
    if (projectId) url.searchParams.set("project", projectId);
    else url.searchParams.delete("project");
    return url.href;
  } catch {
    return href;
  }
}

/**
 * Typed client for Tools ▸ Publish ▸ Project Web Site (`p6-project-website.v1`).
 *
 * Namespace: `/api/projects/<project>/p6/project-websites`, served by
 * `src/construction_pm/http/project_website_routes.py` over `src/construction_pm/project_website.py`.
 * The publisher renders the project's stored records into a static HTML site; this module is the
 * browser's reading of those answers and never invents a row or a rendered page.
 *
 * Help basis (G57535-02 Ch.10 "Publishing Project Web sites", printed pp.1-5 of 5):
 *   - "Project Web Site Publisher": publish project plans in HTML format; "You can use the default
 *     Web site template, or 'scheme,' to build your project Web site." (p.1 of 5)
 *   - "Publish projects as Web sites" (p.2-3 of 5): General (Web Site Name, Web Site Description,
 *     Publish Directory, Edit Scheme), Topics ("the checkboxes determine what Activity Details are
 *     available"; clearing all auto-selects General activity information), Publish with the warning
 *     that older Web site files in the folder will be deleted on Yes.
 *   - "Customize a Project Website" / Save As (p.4 of 5): the existing scheme name replaces the old
 *     scheme, a new name saves a separate scheme; "Delete a Project Website scheme" (p.5 of 5).
 */
import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";

export const PROJECT_WEBSITE_API_VERSION = "p6-project-website.v1" as const;
export const PROJECT_WEBSITE_NAMESPACE = "project-websites" as const;
export const WEBSITE_PRIVILEGE = "project.publish_project_website" as const;

export const WEBSITE_TOPIC_KEYS = ["general", "status", "dates", "codes", "resources"] as const;
export type WebsiteTopic = (typeof WEBSITE_TOPIC_KEYS)[number];
export const WEBSITE_FONTS = ["sans", "serif", "monospace"] as const;
export type WebsiteFont = (typeof WEBSITE_FONTS)[number];

export type WebsiteScheme = {
  contract_version: string;
  scheme_id: string;
  name: string;
  splash_text: string;
  accent_color: string;
  background_color: string;
  font_family: string;
  is_default: boolean;
  revision: number;
  created_at: string | null;
  updated_at: string | null;
};

export type WebsiteSummary = {
  contract_version: string;
  website_id: string;
  directory: string;
  name: string;
  description: string;
  scheme_id: string;
  scheme_name: string;
  topics: readonly string[];
  auto_launch_preview: boolean;
  revision: number;
  page_count: number;
  published_by: string;
  published_at: string;
  created_at: string | null;
  updated_at: string | null;
  entry_path: string;
  file_count: number;
};

export type WebsiteDetail = WebsiteSummary & { files: readonly string[] };
export type WebsiteTopicOption = { value: string; label: string };
export type WebsiteLimits = {
  name_max: number;
  description_max: number;
  scheme_name_max: number;
  splash_text_max: number;
  directory_max: number;
};
export type WebsiteListing = {
  contract_version: string;
  privilege: string;
  websites: readonly WebsiteSummary[];
  schemes: readonly WebsiteScheme[];
  topics: readonly WebsiteTopicOption[];
  fonts: readonly string[];
  limits: WebsiteLimits;
};
export type WebsiteCatalogue = {
  contract_version: string;
  privilege: string;
  topics: readonly WebsiteTopicOption[];
  fonts: readonly string[];
  schemes: readonly WebsiteScheme[];
  limits: WebsiteLimits;
};
export type WebsitePublishResult = { contract_version: string; replaced: boolean; website: WebsiteSummary };
export type WebsiteUpdateResult = { contract_version: string; website: WebsiteSummary };
export type WebsiteSchemeSaveResult = { contract_version: string; created: boolean; scheme: WebsiteScheme };
export type WebsiteDeleteResult = { contract_version: string; deleted: string };

export type WebsiteDraft = {
  name: string;
  description: string;
  directory: string;
  scheme_id: string;
  topics: readonly string[];
  auto_launch_preview: boolean;
  overwrite: boolean;
};

export type WebsiteSchemeDraft = {
  name: string;
  splash_text: string;
  accent_color: string;
  background_color: string;
  font_family: string;
};

export const WEBSITE_BLANK_DRAFT: WebsiteDraft = Object.freeze({
  name: "",
  description: "",
  directory: "",
  scheme_id: "default",
  topics: Object.freeze(["general"]),
  auto_launch_preview: false,
  overwrite: false,
});

export const WEBSITE_DEFAULT_SCHEME_DRAFT: WebsiteSchemeDraft = Object.freeze({
  name: "Default",
  splash_text: "Project Web Site",
  accent_color: "#1f5f8b",
  background_color: "#ffffff",
  font_family: "sans",
});

export type WebsiteErrorCode =
  | "WEBSITE_BODY_INVALID"
  | "WEBSITE_CHANGES_REQUIRED"
  | "WEBSITE_NO_CHANGES"
  | "WEBSITE_FIELD_UNKNOWN"
  | "WEBSITE_DIRECTORY_NOT_EMPTY"
  | "WEBSITE_STALE_REVISION"
  | "WEBSITE_SCHEME_DEFAULT_REQUIRED"
  | "WEBSITE_NOT_FOUND"
  | "WEBSITE_FILE_NOT_FOUND"
  | "WEBSITE_SCHEME_NOT_FOUND"
  | "INVALID_WEBSITE_NAME"
  | "INVALID_WEBSITE_DESCRIPTION"
  | "INVALID_WEBSITE_DIRECTORY"
  | "INVALID_WEBSITE_TOPIC"
  | "INVALID_WEBSITE_TOPICS"
  | "INVALID_WEBSITE_REVISION"
  | "INVALID_WEBSITE_AUTO_LAUNCH"
  | "INVALID_WEBSITE_OVERWRITE"
  | "INVALID_WEBSITE_SCHEME_NAME"
  | "INVALID_WEBSITE_SPLASH_TEXT"
  | "INVALID_WEBSITE_COLOR"
  | "INVALID_WEBSITE_FONT"
  | "WEBSITE_WRITE_REFUSED";

export function websitesPath(context: ProjectContext, tail = ""): string {
  const base = `/api/projects/${encodeURIComponent(context.project_id)}/p6/${PROJECT_WEBSITE_NAMESPACE}`;
  return tail.length > 0 ? `${base}/${tail}` : base;
}

export function websiteFileUrl(
  context: ProjectContext,
  websiteId: string,
  path = "index.html",
): string {
  const cleaned = path.split("/").filter((part) => part.length > 0).map((part) => encodeURIComponent(part)).join("/");
  return websitesPath(context, `${encodeURIComponent(websiteId)}/files/${cleaned || "index.html"}`);
}

/** Clearing every Topics checkbox auto-selects General activity information (Help p.3 of 5). */
export function effectiveWebsiteTopics(selected: readonly string[]): readonly string[] {
  const ordered = WEBSITE_TOPIC_KEYS.filter((key) => selected.includes(key));
  return ordered.length > 0 ? ordered : ["general"];
}

/** The Publish body: Help's General fields, Topics, auto-launch and the overwrite Yes answer. */
export function websitePublishBody(draft: WebsiteDraft): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    directory: draft.directory.trim(),
    scheme_id: draft.scheme_id.trim() || "default",
    topics: effectiveWebsiteTopics(draft.topics),
    auto_launch_preview: draft.auto_launch_preview,
    overwrite: draft.overwrite,
  };
}

export function websiteUpdateBody(draft: WebsiteDraft, revision: number): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    description: draft.description.trim(),
    scheme_id: draft.scheme_id.trim() || "default",
    topics: effectiveWebsiteTopics(draft.topics),
    auto_launch_preview: draft.auto_launch_preview,
    revision,
  };
}

export function websiteSchemeBody(draft: WebsiteSchemeDraft): Record<string, unknown> {
  return {
    name: draft.name.trim(),
    splash_text: draft.splash_text.trim(),
    accent_color: draft.accent_color.trim(),
    background_color: draft.background_color.trim(),
    font_family: draft.font_family,
  };
}

export function websiteDirectoryProblem(directory: string): string | null {
  const value = directory.trim();
  if (value.length === 0) return "Enter a Publish Directory (a short folder name for the site).";
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(value)) {
    return "The Publish Directory may hold letters, digits, dots, dashes and underscores only, and cannot be a path.";
  }
  return null;
}

/** A short English/Persian explanation for a refusal the boundary answered. */
export function websiteRefusalText(locale: string, error: ClientError): string {
  const fa = String(locale).toLowerCase().startsWith("fa");
  const byCode: Record<string, [string, string]> = {
    WEBSITE_DIRECTORY_NOT_EMPTY: [
      "This publish directory already holds an older site. Tick Overwrite to replace its files, or choose another directory.",
      "این پوشهٔ انتشار از قبل یک وب‌سایت قدیمی دارد. برای جایگزینی پرونده‌ها گزینهٔ بازنویسی را بزنید یا پوشهٔ دیگری انتخاب کنید.",
    ],
    WEBSITE_STALE_REVISION: [
      "The site was changed elsewhere; reload before saving again.",
      "این وب‌سایت جای دیگری تغییر کرده است؛ پیش از ذخیرهٔ دوباره بازخوانی کنید.",
    ],
    WEBSITE_SCHEME_DEFAULT_REQUIRED: [
      "The built-in Default scheme cannot be deleted; Save As under another name to replace or extend it.",
      "طرح پیش‌فرض داخلی حذف‌شدنی نیست؛ برای جایگزینی یا افزودن، با نامی دیگر ذخیره کنید.",
    ],
    WEBSITE_NOT_FOUND: ["That published site no longer exists.", "آن وب‌سایت منتشرشده دیگر وجود ندارد."],
    WEBSITE_SCHEME_NOT_FOUND: ["That scheme no longer exists.", "آن طرح دیگر وجود ندارد."],
    INVALID_WEBSITE_DIRECTORY: [
      "Enter a short relative directory name (letters, digits, dot, dash, underscore).",
      "نام کوتاه و نسبی پوشه را وارد کنید (حرف، رقم، نقطه، خط تیره، زیرخط).",
    ],
    INVALID_WEBSITE_NAME: ["Enter the Web Site Name.", "نام وب‌سایت را وارد کنید."],
    INVALID_WEBSITE_SCHEME_NAME: ["Enter the scheme name.", "نام طرح را وارد کنید."],
    INVALID_WEBSITE_COLOR: ["Enter colours as #RRGGBB.", "رنگ‌ها را به شکل #RRGGBB وارد کنید."],
    INVALID_WEBSITE_FONT: ["Choose one of the offered fonts.", "یکی از قلم‌های پیشنهادی را انتخاب کنید."],
    WEBSITE_WRITE_REFUSED: [
      "Your profile does not hold the Publish Project Web site privilege.",
      "پروفایل شما مجوز «انتشار وب‌سایت پروژه» را ندارد.",
    ],
    PRIVILEGE_DENIED: [
      "Your profile does not hold the Publish Project Web site privilege.",
      "پروفایل شما مجوز «انتشار وب‌سایت پروژه» را ندارد.",
    ],
  };
  const pair = byCode[error.code];
  if (pair) return fa ? pair[1] : pair[0];
  return fa ? `درخواست رد شد (${error.code}).` : `The request was refused (${error.code}).`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function str(value: unknown): string | null {
  return typeof value === "string" ? value : null;
}

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function bool(value: unknown): boolean | null {
  return typeof value === "boolean" ? value : null;
}

function fail<T>(code: WebsiteErrorCode, details?: unknown): ApiResult<T> {
  return {
    ok: false,
    error: {
      code,
      retryable: false,
      message_key: `error.project_website.${code.toLowerCase()}`,
      available_actions: [],
      ...(details === undefined ? {} : { details }),
    },
  };
}

function parseScheme(value: unknown): WebsiteScheme | null {
  if (!isRecord(value)) return null;
  const scheme_id = str(value.scheme_id);
  const name = str(value.name);
  const splash_text = str(value.splash_text);
  const accent_color = str(value.accent_color);
  const background_color = str(value.background_color);
  const font_family = str(value.font_family);
  const is_default = bool(value.is_default);
  const revision = num(value.revision);
  if (
    scheme_id === null ||
    name === null ||
    splash_text === null ||
    accent_color === null ||
    background_color === null ||
    font_family === null ||
    is_default === null ||
    revision === null
  ) {
    return null;
  }
  return {
    contract_version: str(value.contract_version) ?? PROJECT_WEBSITE_API_VERSION,
    scheme_id,
    name,
    splash_text,
    accent_color,
    background_color,
    font_family,
    is_default,
    revision,
    created_at: str(value.created_at),
    updated_at: str(value.updated_at),
  };
}

function parseWebsite(value: unknown): WebsiteSummary | null {
  if (!isRecord(value)) return null;
  const website_id = str(value.website_id);
  const directory = str(value.directory);
  const name = str(value.name);
  const description = str(value.description);
  const scheme_id = str(value.scheme_id);
  const scheme_name = str(value.scheme_name);
  const topics = Array.isArray(value.topics) ? value.topics.filter((entry): entry is string => typeof entry === "string") : null;
  const auto_launch_preview = bool(value.auto_launch_preview);
  const revision = num(value.revision);
  const page_count = num(value.page_count);
  const published_by = str(value.published_by);
  const published_at = str(value.published_at);
  const entry_path = str(value.entry_path);
  const file_count = num(value.file_count);
  if (
    website_id === null ||
    directory === null ||
    name === null ||
    description === null ||
    scheme_id === null ||
    scheme_name === null ||
    topics === null ||
    auto_launch_preview === null ||
    revision === null ||
    page_count === null ||
    published_by === null ||
    published_at === null ||
    entry_path === null ||
    file_count === null
  ) {
    return null;
  }
  return {
    contract_version: str(value.contract_version) ?? PROJECT_WEBSITE_API_VERSION,
    website_id,
    directory,
    name,
    description,
    scheme_id,
    scheme_name,
    topics: Object.freeze(topics),
    auto_launch_preview,
    revision,
    page_count,
    published_by,
    published_at,
    created_at: str(value.created_at),
    updated_at: str(value.updated_at),
    entry_path,
    file_count,
  };
}

function parseTopics(value: unknown): readonly WebsiteTopicOption[] | null {
  if (!Array.isArray(value)) return null;
  const out: WebsiteTopicOption[] = [];
  for (const entry of value) {
    if (!isRecord(entry)) return null;
    const v = str(entry.value);
    const l = str(entry.label);
    if (v === null || l === null) return null;
    out.push(Object.freeze({ value: v, label: l }));
  }
  return Object.freeze(out);
}

function parseLimits(value: unknown): WebsiteLimits | null {
  if (!isRecord(value)) return null;
  const name_max = num(value.name_max);
  const description_max = num(value.description_max);
  const scheme_name_max = num(value.scheme_name_max);
  const splash_text_max = num(value.splash_text_max);
  const directory_max = num(value.directory_max);
  if (
    name_max === null ||
    description_max === null ||
    scheme_name_max === null ||
    splash_text_max === null ||
    directory_max === null
  ) {
    return null;
  }
  return { name_max, description_max, scheme_name_max, splash_text_max, directory_max };
}

function parseStringList(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) return null;
  return Object.freeze(value.filter((entry): entry is string => typeof entry === "string"));
}

function parseListing(value: unknown): WebsiteListing | null {
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  if (contract !== PROJECT_WEBSITE_API_VERSION) return null;
  const privilege = str(value.privilege);
  const topics = parseTopics(value.topics);
  const fonts = parseStringList(value.fonts);
  const limits = parseLimits(value.limits);
  if (privilege === null || topics === null || fonts === null || limits === null) return null;
  if (!Array.isArray(value.websites) || !Array.isArray(value.schemes)) return null;
  const websites: WebsiteSummary[] = [];
  for (const entry of value.websites) {
    const parsed = parseWebsite(entry);
    if (parsed === null) return null;
    websites.push(parsed);
  }
  const schemes: WebsiteScheme[] = [];
  for (const entry of value.schemes) {
    const parsed = parseScheme(entry);
    if (parsed === null) return null;
    schemes.push(parsed);
  }
  return {
    contract_version: contract,
    privilege,
    websites: Object.freeze(websites),
    schemes: Object.freeze(schemes),
    topics,
    fonts,
    limits,
  };
}

async function load<T>(promise: Promise<ApiResult<unknown>>, parse: (value: unknown) => T | null): Promise<ApiResult<T>> {
  const result = await promise;
  if (!result.ok) return result;
  const parsed = parse(result.data);
  if (parsed === null) return fail<T>("WEBSITE_BODY_INVALID", { reason: "invalid_response" });
  return { ok: true, data: parsed };
}

export async function listProjectWebsites(
  transport: ApiTransport,
  context: ProjectContext,
): Promise<ApiResult<WebsiteListing>> {
  return load(transport.get<unknown>(websitesPath(context), context), parseListing);
}

export async function readProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
): Promise<ApiResult<WebsiteDetail>> {
  return load(transport.get<unknown>(websitesPath(context, encodeURIComponent(websiteId)), context), (value) => {
    const summary = parseWebsite(value);
    if (summary === null) return null;
    const raw = isRecord(value) ? value : {};
    const files = parseStringList(raw.files);
    return files === null ? null : Object.freeze({ ...summary, files });
  });
}

function parsePublishResult(value: unknown): WebsitePublishResult | null {
  if (!isRecord(value)) return null;
  const contract = str(value.contract_version);
  const replaced = bool(value.replaced);
  const website = parseWebsite(value.website);
  if (contract !== PROJECT_WEBSITE_API_VERSION || replaced === null || website === null) return null;
  return { contract_version: contract, replaced, website };
}

export async function publishProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  draft: WebsiteDraft,
): Promise<ApiResult<WebsitePublishResult>> {
  return load(
    transport.post<Record<string, unknown>, unknown>(websitesPath(context), websitePublishBody(draft), context),
    parsePublishResult,
  );
}

export async function updateProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
  draft: WebsiteDraft,
  revision: number,
): Promise<ApiResult<WebsiteUpdateResult>> {
  if (typeof transport.patch !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.patch<Record<string, unknown>, unknown>(
      websitesPath(context, encodeURIComponent(websiteId)),
      websiteUpdateBody(draft, revision),
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const website = parseWebsite(value.website);
      return website === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, website };
    },
  );
}

export async function deleteProjectWebsite(
  transport: ApiTransport,
  context: ProjectContext,
  websiteId: string,
  revision?: number,
): Promise<ApiResult<WebsiteDeleteResult>> {
  if (typeof transport.delete !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.delete<Record<string, unknown>, unknown>(
      websitesPath(context, encodeURIComponent(websiteId)),
      revision === undefined ? {} : { revision },
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const deleted = str(value.deleted);
      return deleted === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, deleted };
    },
  );
}

export async function saveProjectWebsiteScheme(
  transport: ApiTransport,
  context: ProjectContext,
  draft: WebsiteSchemeDraft,
): Promise<ApiResult<WebsiteSchemeSaveResult>> {
  return load(
    transport.post<Record<string, unknown>, unknown>(
      websitesPath(context, "schemes"),
      websiteSchemeBody(draft),
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const created = bool(value.created);
      const scheme = parseScheme(value.scheme);
      if (created === null || scheme === null) return null;
      return { contract_version: PROJECT_WEBSITE_API_VERSION, created, scheme };
    },
  );
}

export async function deleteProjectWebsiteScheme(
  transport: ApiTransport,
  context: ProjectContext,
  schemeId: string,
): Promise<ApiResult<WebsiteDeleteResult>> {
  if (typeof transport.delete !== "function") return fail("WEBSITE_WRITE_REFUSED");
  return load(
    transport.delete<Record<string, never>, unknown>(
      websitesPath(context, `schemes/${encodeURIComponent(schemeId)}`),
      {},
      context,
    ),
    (value) => {
      if (!isRecord(value) || str(value.contract_version) !== PROJECT_WEBSITE_API_VERSION) return null;
      const deleted = str(value.deleted);
      return deleted === null ? null : { contract_version: PROJECT_WEBSITE_API_VERSION, deleted };
    },
  );
}

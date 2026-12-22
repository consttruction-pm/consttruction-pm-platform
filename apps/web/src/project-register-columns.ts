/**
 * The Projects register's column model (Help v26, printed page 24 of 61).
 *
 * Help's reflection FAQ is a procedure, not a description of a fixed table:
 *
 *   "2. From the View menu, select Columns, then select Customize.
 *    3. In the General section of the Available Options column, select Source Project and click
 *       [Add] to move the Source Project field into the Selected Options column.
 *    4. Use the [Up] and [Down] buttons to move the field's position.
 *    5. Click OK. The system responds by displaying the name of the Project ID in the Source
 *       Project field of reflection projects. Note that this field is read-only."
 *   — docs/reference/help/engineering-v26/pages.txt:15636-15643 (PDF 286)
 *
 * REF-001's ceiling was that the register painted its nine fields unconditionally, so steps 3 and 4
 * had no counterpart: a user could neither move Source Project into the selection nor change its
 * position. This module is that counterpart — the field catalogue, the draft operations the dialog's
 * buttons perform, and the stored shape — while `workspace-view.ts` keeps painting the cells, because
 * the cell markup is where the read-only rule and the async Source Project read live.
 *
 * The two-list vocabulary follows the activity layout dialog (`p6-columns-dialog.ts` prints "Selected
 * Options" at :364) so one CUBI dialog does not invent a second name for Help's two columns.
 */

export type ProjectRegisterColumnId =
  | "project_id"
  | "project_name"
  | "source_project"
  | "business_domain"
  | "start_date"
  | "date_system"
  | "primary_calendar"
  | "status"
  | "open";

export type ProjectRegisterColumn = {
  id: ProjectRegisterColumnId;
  /** English and Persian header text, in that order, exactly as the register prints it today. */
  label: readonly [string, string];
};

/** The nine fields the register already paints, in the order it paints them. */
export const PROJECT_REGISTER_COLUMNS: readonly ProjectRegisterColumn[] = [
  { id: "project_id", label: ["Project ID", "شناسه پروژه"] },
  { id: "project_name", label: ["Project Name", "نام پروژه"] },
  { id: "source_project", label: ["Source Project", "پروژهٔ مبدأ"] },
  { id: "business_domain", label: ["Business Domain", "حوزهٔ کاری"] },
  { id: "start_date", label: ["Start Date", "تاریخ شروع"] },
  { id: "date_system", label: ["Date System", "تقویم"] },
  { id: "primary_calendar", label: ["Primary Calendar", "تقویم اصلی"] },
  { id: "status", label: ["Status", "وضعیت"] },
  { id: "open", label: ["Open", "بازکردن"] },
];

/**
 * The default selection is every field in catalogue order, because that is what the register drew
 * before this dialog existed: opening the window must not silently restyle a user's project list.
 */
export const DEFAULT_PROJECT_REGISTER_COLUMNS: readonly ProjectRegisterColumnId[] =
  PROJECT_REGISTER_COLUMNS.map((column) => column.id);

const COLUMN_BY_ID = new Map<string, ProjectRegisterColumn>(
  PROJECT_REGISTER_COLUMNS.map((column) => [column.id, column]),
);

export function projectRegisterColumnLabel(
  locale: string,
  id: ProjectRegisterColumnId,
): string {
  const column = COLUMN_BY_ID.get(id);
  if (!column) return String(id);
  return locale === "fa" ? column.label[1] : column.label[0];
}

/**
 * The stored selection, cleaned. An unknown or repeated entry is dropped rather than trusted, and a
 * selection that ends up empty falls back to the default: a register with no column at all is not a
 * layout the user can read, and Help's OK always answers with a table. The rule matches the way
 * `workspace-presentation.ts` treats an emptied Chart Box Template.
 */
export function normalizeProjectRegisterColumns(value: unknown): ProjectRegisterColumnId[] {
  if (!Array.isArray(value)) return [...DEFAULT_PROJECT_REGISTER_COLUMNS];
  const seen = new Set<ProjectRegisterColumnId>();
  for (const entry of value) {
    if (typeof entry !== "string") continue;
    const column = COLUMN_BY_ID.get(entry);
    if (column) seen.add(column.id);
  }
  return seen.size ? [...seen] : [...DEFAULT_PROJECT_REGISTER_COLUMNS];
}

/** Help's Available Options column: every field not in the selection, in catalogue order. */
export function availableProjectRegisterColumns(
  columns: readonly ProjectRegisterColumnId[],
): ProjectRegisterColumnId[] {
  const chosen = new Set(columns);
  return PROJECT_REGISTER_COLUMNS.map((column) => column.id).filter((id) => !chosen.has(id));
}

/** Step 3: move a field from Available Options into Selected Options, at the end of the list. */
export function addProjectRegisterColumn(
  columns: readonly ProjectRegisterColumnId[],
  id: string | null | undefined,
): ProjectRegisterColumnId[] {
  const next = normalizeProjectRegisterColumns(columns);
  if (!id || !COLUMN_BY_ID.has(id) || next.includes(id as ProjectRegisterColumnId)) return next;
  return [...next, id as ProjectRegisterColumnId];
}

/** The same field removed from the selection; the dialog's Remove button and its Add button mirror. */
export function removeProjectRegisterColumn(
  columns: readonly ProjectRegisterColumnId[],
  id: string | null | undefined,
): ProjectRegisterColumnId[] {
  const next = normalizeProjectRegisterColumns(columns);
  if (!id) return next;
  return next.filter((entry) => entry !== id);
}

/**
 * Step 4: the Up and Down buttons. An edge is a no-op rather than a wrap, because the dialog shows
 * the position and a field that jumps to the far end when the arrow is already dead reads as a bug.
 */
export function moveProjectRegisterColumn(
  columns: readonly ProjectRegisterColumnId[],
  id: string | null | undefined,
  delta: number,
): ProjectRegisterColumnId[] {
  const next = normalizeProjectRegisterColumns(columns);
  if (!id) return next;
  const from = next.indexOf(id as ProjectRegisterColumnId);
  if (from === -1) return next;
  const step = Number.isFinite(delta) ? Math.trunc(delta) : 0;
  const to = Math.min(next.length - 1, Math.max(0, from + step));
  if (to === from) return next;
  next.splice(to, 0, next.splice(from, 1)[0]);
  return next;
}

/** Storage key. Prefixed like the other register preferences the view already keeps. */
export const PROJECT_REGISTER_COLUMNS_STORAGE_KEY = "cubi.projectRegister.columns";

/** The stored JSON array, or the default when nothing was saved or what was saved is unreadable. */
export function readStoredProjectRegisterColumns(
  storage: Storage | null,
  key: string = PROJECT_REGISTER_COLUMNS_STORAGE_KEY,
): ProjectRegisterColumnId[] {
  if (!storage) return [...DEFAULT_PROJECT_REGISTER_COLUMNS];
  let raw: string | null = null;
  try {
    raw = storage.getItem(key);
  } catch {
    return [...DEFAULT_PROJECT_REGISTER_COLUMNS];
  }
  if (!raw) return [...DEFAULT_PROJECT_REGISTER_COLUMNS];
  try {
    return normalizeProjectRegisterColumns(JSON.parse(raw));
  } catch {
    return [...DEFAULT_PROJECT_REGISTER_COLUMNS];
  }
}

export function writeStoredProjectRegisterColumns(
  storage: Storage | null,
  columns: readonly ProjectRegisterColumnId[],
  key: string = PROJECT_REGISTER_COLUMNS_STORAGE_KEY,
): void {
  if (!storage) return;
  try {
    storage.setItem(key, JSON.stringify(normalizeProjectRegisterColumns(columns)));
  } catch {
    // Preference storage is optional; the selection still applies to this session, exactly as the
    // panel-split sizes in workspace-view.ts behave when storage is refused.
  }
}

const pick = (locale: string, en: string, fa: string): string => (locale === "fa" ? fa : en);
const esc = (value: unknown): string => String(value ?? "")
  .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

/**
 * The Customize dialog Help's steps 2-5 walk through: two columns of options, one button per field to
 * move it in or out, and the position buttons on the selected list. It is painted inside the register
 * so a repaint carries the draft, and `open` is emitted while the draft is live.
 */
export function projectRegisterColumnsDialogMarkup(options: {
  locale: string;
  columns: readonly ProjectRegisterColumnId[];
  open: boolean;
}): string {
  const { locale } = options;
  const columns = normalizeProjectRegisterColumns(options.columns);
  const available = availableProjectRegisterColumns(columns);
  const heading = pick(locale, "Customize Project Columns", "سفارشی‌کردن ستون‌های پروژه");
  const rows = columns.map((id, index) => `<li data-project-columns-entry="${esc(id)}" data-project-columns-position="${index + 1}"><span class="cp-project-columns-name">${esc(projectRegisterColumnLabel(locale, id))}</span><button type="button" data-project-columns-move="${esc(id)}" data-delta="-1"${index === 0 ? " disabled" : ""} aria-label="${esc(pick(locale, `Move ${projectRegisterColumnLabel(locale, id)} up`, `انتقال ${projectRegisterColumnLabel(locale, id)} به بالا`))}">↑</button><button type="button" data-project-columns-move="${esc(id)}" data-delta="1"${index === columns.length - 1 ? " disabled" : ""} aria-label="${esc(pick(locale, `Move ${projectRegisterColumnLabel(locale, id)} down`, `انتقال ${projectRegisterColumnLabel(locale, id)} به پایین`))}">↓</button><button type="button" data-project-columns-remove="${esc(id)}">${esc(pick(locale, "Remove", "برداشتن"))}</button></li>`).join("");
  const availableRows = available.length
    ? available.map((id) => `<li data-project-columns-available-entry="${esc(id)}"><button type="button" data-project-columns-add="${esc(id)}">${esc(projectRegisterColumnLabel(locale, id))}</button></li>`).join("")
    : `<li class="cp-project-columns-empty">${esc(pick(locale, "Every field is already in the register.", "همهٔ فیلدها از پیش در جدول‌اند."))}</li>`;
  return `<dialog class="cp-desktop-dialog cp-project-columns-dialog" data-project-columns-dialog aria-labelledby="cp-project-columns-title"${options.open ? " open" : ""}>
    <div class="cp-project-columns-head"><h3 id="cp-project-columns-title">${esc(heading)}</h3><button type="button" data-project-columns-cancel aria-label="${esc(pick(locale, "Close", "بستن"))}">×</button></div>
    <p class="cp-project-columns-note">${esc(pick(
      locale,
      "Help moves a field from Available Options into Selected Options and then changes its position with the Up and Down buttons (printed page 24 of 61). The Source Project field stays read-only whatever its position: the link belongs to Create Reflection, not to this table.",
      "کمکِ راهنما فیلدی را از «گزینه‌های موجود» به «گزینه‌های انتخاب‌شده» می‌برد و بعد جای آن را با دکمه‌های بالا و پایین تغییر می‌دهد (چاپ صفحهٔ ۲۴ از ۶۱). فیلد «پروژهٔ مبدأ» در هر جایی فقط‌خواندنی می‌ماند: پیوند مربوط به «ساخت بازتاب» است، نه این جدول.",
    ))}</p>
    <div class="cp-project-columns-lists">
      <section class="cp-project-columns-list"><h4>${esc(pick(locale, "Available Options", "گزینه‌های موجود"))}</h4><ul data-project-columns-available>${availableRows}</ul></section>
      <section class="cp-project-columns-list"><h4>${esc(pick(locale, "Selected Options", "گزینه‌های انتخاب‌شده"))}</h4><ol data-project-columns-selected>${rows}</ol></section>
    </div>
    <footer class="cp-project-columns-foot"><button type="button" data-project-columns-cancel>${esc(pick(locale, "Cancel", "انصراف"))}</button><button type="button" data-project-columns-ok>${esc(pick(locale, "OK", "تأیید"))}</button></footer>
  </dialog>`;
}

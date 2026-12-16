import type { ApiTransport, ProjectContext } from "./client.js";
import { loadSiteLaunchability, type SiteLaunchDecision } from "./workspace-administration.js";
import { anchorPoint, openContextMenu, type ContextMenuRequest } from "./workspace-context-menu.js";

export type { SiteLaunchDecision } from "./workspace-administration.js";

/**
 * The Launch and Copy gestures over a website shown from a record (ADM-005, matrix row 130).
 *
 * Help v26 Ch. 12 printed p. 4 names three surfaces and one gesture: "you can launch from user
 * defined fields (UDFs), projects websites, and Notebook topics, by double clicking on the website
 * and selecting Launch" (corpus 24735-24737). The same page gives the second gesture: "For any text
 * field in edit mode, users can right click on the website, then choose to either launch or copy the
 * site." (24738-24739). So a double-click over a website shown from a record offers Launch, and a
 * right-click inside a field in edit mode offers Launch and Copy.
 *
 * Whether that website may be launched is never decided in this file. The Exception Site List rules
 * live in ``construction_pm.exception_sites`` — the six schemes, ``%20`` standing for a space, a
 * wildcard stopping at a path separator, a marked wildcard overriding an unmarked row (24747-24787) —
 * and they are served by ``POST /preferences/exception-sites/launchable``. This module asks that
 * route and obeys the answer, so the browser holds no second copy of the matching rule that could
 * disagree with the server. When the answer cannot be read, Launch stays disabled.
 *
 * "Launch" here is the product handing the address to the browser as a new tab, the same way the
 * shell already opens the Help documentation (main.ts:3191). No process is spawned: Help's list is a
 * Windows exception list whose launch starts the desktop browser, and owner decision D1 keeps the
 * workstation out of this build — the identical shape TOOLS-003 recorded for an external-application
 * command line, where the server answers ``execution: "not_performed"``.
 */

/** The six schemes ch. 12 printed p. 4 lists for a typed template (24752-24753). */
export const PRINTED_SITE_SCHEMES: readonly string[] = [
  "https://",
  "http://",
  "ftps://",
  "ftp://",
  "mailto:",
  "telnet://",
];

function text(locale: string, en: string, fa: string): string {
  return locale.split("-")[0] === "fa" ? fa : en;
}

/**
 * Shape only: it decides which run of text is worth asking the server about, never whether that
 * website is launchable. The served verdict is the only decision, and a token that starts with none
 * of the printed schemes cannot be on a list that refuses such a template anyway.
 */
export function isSiteShaped(token: string, schemes: readonly string[] = PRINTED_SITE_SCHEMES): boolean {
  const lower = token.toLowerCase();
  return schemes.some((scheme) => lower.startsWith(scheme) && lower.length > scheme.length);
}

/**
 * The whitespace-delimited run holding ``offset``.
 *
 * The split needs no browser guess because the printed rule supplies the boundary: "Website paths
 * cannot contain spaces. You can include %20 in a path to represent a space." (24747-24748). A
 * stored template therefore never contains whitespace, so the token around the pointer is the whole
 * address — including its ``%20``, which nothing here decodes. Ends of the token are kept exactly as
 * written rather than tidied, so the string sent to the server is the string the record holds.
 */
export function siteTokenAt(value: string, offset: number): string | null {
  if (!value) return null;
  let index = Number.isFinite(offset) ? Math.max(0, Math.min(Math.trunc(offset), value.length)) : 0;
  // A click on the right half of the last character reports the offset just past it.
  if (index === value.length && index > 0 && !/\s/.test(value[index - 1] ?? "")) index -= 1;
  if (/\s/.test(value[index] ?? " ")) return null;
  let start = index;
  while (start > 0 && !/\s/.test(value[start - 1] ?? "")) start -= 1;
  let end = index;
  while (end < value.length && !/\s/.test(value[end] ?? "")) end += 1;
  const token = value.slice(start, end);
  return token === "" ? null : token;
}

/** The first site-shaped run in a body of text, used when no caret offset can be resolved. */
export function firstSiteToken(value: string, schemes: readonly string[] = PRINTED_SITE_SCHEMES): string | null {
  for (const candidate of value.split(/\s+/)) {
    if (candidate && isSiteShaped(candidate, schemes)) return candidate;
  }
  return null;
}

export type WebsiteGestureKind = "double-click" | "right-click";

/** What one gesture is pointing at, before the server has been asked anything. */
export type WebsiteTarget = {
  /** The address under the pointer, exactly as the record holds it. */
  token: string;
  /** Help 24738-24739 ties Copy to "any text field in edit mode". */
  inEditField: boolean;
  gesture: WebsiteGestureKind;
};

/** The served answer for that address, or the reason it is missing. */
export type WebsiteVerdict = {
  decision: SiteLaunchDecision | null;
  failureCode: string | null;
};

/**
 * Ask the server about one address.
 *
 * The batch route is used for a single url on purpose: a query string would percent-decode the
 * ``%20`` that a stored template may hold, and JSON carries it back unchanged.
 */
export async function readWebsiteVerdict(
  transport: ApiTransport,
  context: ProjectContext,
  token: string,
): Promise<WebsiteVerdict> {
  const result = await loadSiteLaunchability(transport, context, [token]);
  if (!result.ok) return { decision: null, failureCode: result.error.code };
  const decision = result.data.find((row) => row.url === token) ?? null;
  return { decision, failureCode: decision ? null : "SITE_DECISION_MISSING" };
}

/**
 * Why Launch is disabled, in the pages' own words.
 *
 * A row that is on the list but unmarked is refused with the checkbox's own sentence (31250); a row
 * the list does not reach is refused with p. 4's sentence about what marking a website does (24745);
 * an unreadable verdict says the server did not answer, and never guesses towards availability.
 */
export function websiteRefusal(target: WebsiteTarget, verdict: WebsiteVerdict, locale: string): string {
  if (verdict.failureCode || !verdict.decision) {
    return text(
      locale,
      `The server did not answer whether this website is launchable (${verdict.failureCode ?? "SITE_DECISION_MISSING"}), so it is not opened.`,
      `سرور پاسخ نداده است که آیا این وب‌گاه قابل اجراست یا نه (${verdict.failureCode ?? "SITE_DECISION_MISSING"})، بنابراین باز نمی‌شود.`,
    );
  }
  if (verdict.decision.decidedBy === null) {
    return text(
      locale,
      "No entry of the Exception Site List covers this website, so nothing makes it clickable by users.",
      "هیچ ورایی در فهرست استثنای وب‌گاه این نشانی را پوشش نمی‌دهد، بنابراین چیزی آن را برای کاربران قابل کلیک نمی‌کند.",
    );
  }
  return text(
    locale,
    "This website is on the Exception Site List but its checkbox is not marked, and marked websites are launchable by users.",
    "این وب‌گاه در فهرست استثنای وب‌گاه هست ولی تیک آن نخورده است، و تنها وب‌گاه‌های تیک‌خورده برای کاربران قابل اجرا هستند.",
  );
}

export type WebsiteMenuItem = {
  command: string;
  label: string;
  disabled: boolean;
  reason?: string;
};

/**
 * The menu rows the printed pages allow for this gesture.
 *
 * Launch appears for both gestures and is enabled only by the served verdict. Copy appears only for
 * a right-click inside a field in edit mode (24738-24739) — Copy moves text, so it does not wait for
 * a launchability verdict, and a site the list refuses can still be copied by hand.
 */
export function websiteMenuItems(
  target: WebsiteTarget,
  verdict: WebsiteVerdict,
  locale: string,
): WebsiteMenuItem[] {
  const launchable = verdict.decision?.launchable === true;
  const items: WebsiteMenuItem[] = [{
    command: "site-launch",
    label: text(locale, "Launch", "اجرا"),
    disabled: !launchable,
    reason: launchable ? undefined : websiteRefusal(target, verdict, locale),
  }];
  if (target.gesture === "right-click" && target.inEditField) {
    items.push({ command: "site-copy", label: text(locale, "Copy", "کپی"), disabled: false });
  }
  return items;
}

export type SiteActionResult = { ok: boolean; code: string | null };

function defaultOpener(url: string): unknown {
  const scope = globalThis as { window?: { open?: (target: string, name: string, features: string) => unknown } };
  if (!scope.window || typeof scope.window.open !== "function") return null;
  // The same call the shell makes for the Help documentation: a new tab, no opener handle back.
  return scope.window.open(url, "_blank", "noopener,noreferrer");
}

/**
 * Hand the address to the browser.
 *
 * The verdict is re-checked here rather than trusted from the menu, so a caller that reaches this
 * function without a launchable answer gets a refusal instead of a tab. A blocked popup stays a
 * blocked popup: no result is reported as a launch.
 */
export function runSiteLaunch(
  target: WebsiteTarget,
  verdict: WebsiteVerdict,
  open: (url: string) => unknown = defaultOpener,
): SiteActionResult {
  if (verdict.decision?.launchable !== true) {
    return { ok: false, code: verdict.failureCode ?? "SITE_NOT_LAUNCHABLE" };
  }
  if (verdict.decision.url !== target.token) {
    // The server answered about a different string than the record holds; opening either would be a
    // guess about what the operator pointed at.
    return { ok: false, code: "SITE_DECISION_URL_MISMATCH" };
  }
  let handle: unknown;
  try {
    handle = open(target.token);
  } catch {
    return { ok: false, code: "SITE_LAUNCH_REFUSED" };
  }
  return handle ? { ok: true, code: null } : { ok: false, code: "SITE_LAUNCH_BLOCKED" };
}

function clipboardWriter(): ((value: string) => Promise<unknown>) | null {
  const scope = globalThis as {
    navigator?: { clipboard?: { writeText?: (value: string) => Promise<unknown> } };
  };
  const write = scope.navigator?.clipboard?.writeText;
  if (typeof write !== "function") return null;
  const clipboard = scope.navigator?.clipboard as { writeText: (value: string) => Promise<unknown> };
  return (value: string) => clipboard.writeText(value);
}

/**
 * Put the address on the clipboard, and say so only when the browser took it.
 *
 * A clipboard without a write path, or one that rejects the write, is reported as such; the notice
 * that follows never claims a copy that did not happen.
 */
export async function runSiteCopy(
  token: string,
  write: ((value: string) => Promise<unknown> | unknown) | null = clipboardWriter(),
): Promise<SiteActionResult> {
  if (!write) return { ok: false, code: "SITE_CLIPBOARD_UNAVAILABLE" };
  try {
    await write(token);
    return { ok: true, code: null };
  } catch {
    return { ok: false, code: "SITE_CLIPBOARD_REFUSED" };
  }
}

/** The one sentence a gesture ends with; every branch states what the product actually did. */
export function siteActionNotice(
  action: "launch" | "copy",
  result: SiteActionResult,
  token: string,
  locale: string,
): string {
  if (action === "launch") {
    if (result.ok) {
      return text(
        locale,
        `Launch: the address was handed to the browser as a new tab — ${token}`,
        `اجرا: نشانی به‌عنوان سربرگ تازه به مرورگر داده شد — ${token}`,
      );
    }
    if (result.code === "SITE_LAUNCH_BLOCKED") {
      return text(
        locale,
        "The browser did not open a new tab for this website. Copy the address and open it yourself.",
        "مرورگر سربرگ تازه‌ای برای این وب‌گاه باز نکرد. نشانی را کپی کنید و خودتان آن را باز کنید.",
      );
    }
    return text(
      locale,
      `The website was not opened (${result.code ?? "SITE_LAUNCH_REFUSED"}).`,
      `وب‌گاه باز نشد (${result.code ?? "SITE_LAUNCH_REFUSED"}).`,
    );
  }
  if (result.ok) {
    return text(
      locale,
      `Copy: the website address is on the clipboard — ${token}`,
      `کپی: نشانی وب‌گاه در حافظهٔ موقت گذاشته شد — ${token}`,
    );
  }
  return text(
    locale,
    `The clipboard did not take the address (${result.code ?? "SITE_CLIPBOARD_REFUSED"}), so it is shown here instead: ${token}`,
    `حافظهٔ موقت نشانی را نپذیرفت (${result.code ?? "SITE_CLIPBOARD_REFUSED"})، بنابراین همین‌جا نمایش داده می‌شود: ${token}`,
  );
}

/**
 * Say what the gesture did, on a status line the panel already owns.
 *
 * A record panel in this shell already has a line for the result of its own action
 * (``[data-details-form-message]``, styled by ``.cp-detail-form-message`` with ``data-state`` for the
 * ok and error tones), so the sentence goes there. With no such line in scope, one is written into
 * the nearest section — the alternative would be a silent gesture, which is the one outcome the
 * printed Launch/Copy actions cannot have.
 */
export function reportWebsiteNotice(
  element: HTMLElement,
  message: string,
  tone: "ok" | "warn",
): void {
  const container = element.closest?.("[data-website-notice],form,section,td") ?? null;
  const scope = (container ?? element) as HTMLElement & {
    parentElement?: HTMLElement | null;
  };
  const owner = (element.ownerDocument ?? null) as (Document & {
    querySelector?: (selector: string) => HTMLElement | null;
  }) | null;
  const nearest = (selector: string): HTMLElement | null => {
    let node: HTMLElement | null = scope;
    while (node) {
      const found = node.querySelector?.<HTMLElement>(selector) ?? null;
      if (found) return found;
      if (node.matches?.(selector)) return node;
      node = node.parentElement ?? null;
    }
    return owner?.querySelector?.(selector) ?? null;
  };
  const line = nearest("[data-details-form-message]") ?? nearest("[data-website-notice]");
  if (line) {
    line.textContent = message;
    line.dataset.state = tone === "ok" ? "ok" : "error";
    line.hidden = false;
    return;
  }
  const created = owner?.createElement?.("p");
  if (!created || !scope.parentElement) return;
  created.className = "cp-detail-form-message";
  created.dataset.websiteNotice = "";
  created.setAttribute("role", "status");
  created.textContent = message;
  created.dataset.state = tone === "ok" ? "ok" : "error";
  scope.parentElement.append(created);
}

export type WebsiteGestureBinding = {
  transport: ApiTransport;
  /** Read at the moment of the gesture: the project can change without the shell rebinding. */
  context: () => ProjectContext | null;
  locale: () => string;
  /** Overrides the panel's own status line; every call site in tests uses it to observe the result. */
  notify?: (message: string, tone: "ok" | "warn", element: HTMLElement) => void;
  /** The shared viewport portal by default, so the menu behaves like every other register menu. */
  showMenu?: (request: ContextMenuRequest) => unknown;
  open?: (url: string) => unknown;
  writeClipboard?: ((value: string) => Promise<unknown> | unknown) | null;
};

type GestureElement = {
  token: string;
  inEditField: boolean;
  element: HTMLElement;
};

/** The caret offset inside an element's own text, or null when the host cannot report one. */
function caretOffsetIn(element: HTMLElement, x: number, y: number): number | null {
  const owner = element.ownerDocument as (Document & {
    caretPositionFromPoint?: (x: number, y: number) => { offset?: number } | null;
  }) | null | undefined;
  const position = owner?.caretPositionFromPoint?.(x, y);
  return typeof position?.offset === "number" ? position.offset : null;
}

function valueOf(element: HTMLElement): string {
  const candidate = element as unknown as { value?: unknown; textContent?: string | null };
  if (typeof candidate.value === "string") return candidate.value;
  return candidate.textContent ?? "";
}

/**
 * Resolve the address a gesture is pointing at.
 *
 * ``[data-website-field]`` marks a field in edit mode, whose value and caret the element itself
 * reports. ``[data-website-text]`` marks a website shown from a record; its text is read at the
 * pointer, and when the host cannot give a caret the first site-shaped run in that text is used.
 * A run that is not shaped like a site stops here: no request is made and, for a right-click, the
 * browser's own menu is left alone.
 */
export function websiteTargetAt(
  element: HTMLElement,
  point: { x: number; y: number },
  gesture: WebsiteGestureKind,
  schemes?: readonly string[],
): GestureElement | null {
  const field = element.closest<HTMLElement>("[data-website-field]");
  if (field) {
    const value = valueOf(field);
    const caret = typeof (field as unknown as { selectionStart?: number }).selectionStart === "number"
      ? (field as unknown as { selectionStart: number }).selectionStart
      : 0;
    const token = siteTokenAt(value, caret) ?? firstSiteToken(value, schemes);
    return token && isSiteShaped(token, schemes) ? { token, inEditField: true, element: field } : null;
  }
  const shown = element.closest<HTMLElement>("[data-website-text]");
  if (!shown) return null;
  const value = valueOf(shown);
  const offset = caretOffsetIn(shown, point.x, point.y);
  const token = offset === null
    ? firstSiteToken(value, schemes)
    : siteTokenAt(value, offset) ?? firstSiteToken(value, schemes);
  if (!token || !isSiteShaped(token, schemes)) return null;
  return { token, inEditField: false, element: shown };
}

/**
 * Bind the two printed gestures to one host.
 *
 * The menu is opened after the served verdict arrives, which is the one place this shell departs
 * from the register menus that read a synchronous cache: Launch must never be shown as available
 * before the server has said it is. Right-click prevention happens at the event, so the native menu
 * never flashes before ours.
 */
export function bindWebsiteGestures(host: HTMLElement, binding: WebsiteGestureBinding): void {
  if (host.dataset.websiteGestures === "bound") return;
  host.dataset.websiteGestures = "bound";
  const showMenu = binding.showMenu ?? ((request) => openContextMenu(request));
  const say = (element: HTMLElement, message: string, tone: "ok" | "warn"): void => {
    if (binding.notify) {
      binding.notify(message, tone, element);
      return;
    }
    reportWebsiteNotice(element, message, tone);
  };

  const run = async (event: Event, target: GestureElement, kind: WebsiteGestureKind): Promise<void> => {
    const context = binding.context();
    if (!context) {
      say(
        target.element,
        text(
          binding.locale(),
          "No project is open, so the Exception Site List cannot be consulted about this website.",
          "پروژه‌ای باز نیست، بنابراین فهرست استثنای وب‌گاه نمی‌تواند دربارهٔ این وب‌گاه پرسیده شود.",
        ),
        "warn",
      );
      return;
    }
    const verdict = await readWebsiteVerdict(binding.transport, context, target.token);
    const gesture: WebsiteTarget = { ...target, gesture: kind };
    const items = websiteMenuItems(gesture, verdict, binding.locale());
    showMenu({
      x: (event as MouseEvent).clientX || 0,
      y: (event as MouseEvent).clientY || 0,
      label: text(binding.locale(), "Website", "وب‌گاه"),
      kind: "website",
      anchor: target.element,
      direction: binding.locale().split("-")[0] === "fa" ? "rtl" : "ltr",
      focusFirst: (event as MouseEvent).clientX === 0 && (event as MouseEvent).clientY === 0,
      items,
      onCommand: (command) => {
        if (command === "site-launch") {
          const result = runSiteLaunch(gesture, verdict, binding.open);
          say(target.element, siteActionNotice("launch", result, target.token, binding.locale()), result.ok ? "ok" : "warn");
          return;
        }
        if (command === "site-copy") {
          void runSiteCopy(target.token, binding.writeClipboard ?? clipboardWriter()).then((result) => {
            say(target.element, siteActionNotice("copy", result, target.token, binding.locale()), result.ok ? "ok" : "warn");
          });
        }
      },
    });
  };

  host.addEventListener("dblclick", (event) => {
    const element = (event.target as HTMLElement | null)?.closest?.<HTMLElement>(
      "[data-website-text],[data-website-field]",
    );
    if (!element) return;
    const target = websiteTargetAt(
      element,
      { x: (event as MouseEvent).clientX, y: (event as MouseEvent).clientY },
      "double-click",
    );
    if (!target) return;
    // The printed gesture is the website shown from a record (24735-24737); inside a field in edit
    // mode the page puts the pointer gesture at right-click instead (24738-24739).
    if (target.inEditField) return;
    void run(event, target, "double-click");
  });

  host.addEventListener("contextmenu", (event) => {
    const element = (event.target as HTMLElement | null)?.closest?.<HTMLElement>(
      "[data-website-text],[data-website-field]",
    );
    if (!element) return;
    const target = websiteTargetAt(
      element,
      { x: (event as MouseEvent).clientX, y: (event as MouseEvent).clientY },
      "right-click",
    );
    if (!target) return;
    event.preventDefault();
    void run(event, target, "right-click");
  });

  // A keyboard invocation of the same menu (ContextMenu / Shift+F10) reaches the field the caret is
  // in, which is the only record surface that can hold focus.
  host.addEventListener("keydown", (event) => {
    if (event.key !== "ContextMenu" && !(event.shiftKey && event.key === "F10")) return;
    const element = event.target as HTMLElement | null;
    if (!element || !element.matches?.("[data-website-field]")) return;
    const target = websiteTargetAt(element, anchorPoint(element), "right-click");
    if (!target) return;
    event.preventDefault();
    void run(event, target, "right-click");
  });
}

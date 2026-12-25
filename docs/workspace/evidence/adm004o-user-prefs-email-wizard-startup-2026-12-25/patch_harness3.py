import sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\apps\web\e2e\adm004o-user-prefs-email-wizard-startup-v26.mjs"

raw = open(P, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n").replace("\r", "\n")


def splice(old, new, label):
    global text
    n = text.count(old)
    if n != 1:
        raise SystemExit("ANCHOR NOT UNIQUE (%d) for %s" % (n, label))
    text = text.replace(old, new)


HELPER_ANCHOR = "/** Read the E-mail panel as it is painted right now, including what it does not paint. */"
HELPER = """/**
 * Reach the Resources window the way the shell offers it, rather than reaching for a control the walk never
 * opened. A tab strip paints one tab per `state.openWindows` (workspace-desktop-shell.ts:2500) and paints
 * nothing at all while the workspace is tiled (:2495), so `[data-window-tab="resources"]` is a claim about the
 * persisted window set, not a handle every boot has: the third dispatch died exactly there, at scenario 05's
 * `click target not found` (CI run 51710082632). Both routes end at the shell's own marker, so the walk waits
 * for the product to say the window is active instead of for a moment to pass.
 */
async function openResourcesWindow(page) {
  const viaTab = await page.evaluate(`(() => {
    const tab = document.querySelector('[data-window-open="resources"]');
    if (!tab || !tab.getClientRects().length) return false;
    tab.click();
    return true;
  })()`);
  if (!viaTab) {
    const menu = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-menu="organization"]');
      if (!trigger) return false;
      if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
      return true;
    })()`);
    assert(menu, "the served shell offers no Organization menu");
    await sleep(250);
    let clicked = false;
    for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
      clicked = await page.evaluate(`(() => {
        const items = [...document.querySelectorAll('[data-desktop-item="org.resources"]')];
        const item = items.find((element) => !element.disabled && element.getClientRects().length);
        if (!item) return false;
        item.click();
        return true;
      })()`);
      if (!clicked) await sleep(200);
    }
    assert(clicked, "Organization > Resources is missing, hidden or disabled");
  }
  await page.waitFor(
    `document.querySelector(".cp-workspace")?.dataset.activeMenu === "resources"`,
    "the resources window becoming active", 20000,
  );
  await sleep(600);
}

"""
splice(HELPER_ANCHOR, HELPER + HELPER_ANCHOR, "helper insertion")

OLD_CLICK = """      await page.click('[data-window-tab="resources"]');"""
NEW_CLICK = """      await openResourcesWindow(page);"""
splice(OLD_CLICK, NEW_CLICK, "scenario 05 tab click")

BULLET_ANCHOR = " *   - the OK press is parsed by the shell before the dialog is allowed to close"
BULLET = """ *   - the Resources window is opened rather than assumed, which is the third dispatch's failure: the walk
 *     clicked `[data-window-tab="resources"]` outright, and a strip paints a tab only for a window the
 *     persisted set already holds (workspace-desktop-shell.ts:2500), nothing at all while the workspace is
 *     tiled (:2495). `openResourcesWindow` drives the tab when it is painted and the Organization > Resources
 *     menu row when it is not, then waits for the shell's own active-window marker.
"""
splice(BULLET_ANCHOR, BULLET + BULLET_ANCHOR, "header bullet")

out = text.replace("\n", "\r\n") if crlf else text
open(P, "wb").write(out.encode("utf-8"))
print("PATCHED harness, crlf=%s, bytes=%d" % (crlf, len(out.encode("utf-8"))))

/* ==========================================================================
   CUBI Engineering prototype — functional acceptance checks (A01…A113)
   --------------------------------------------------------------------------
   Runs inside the prototype page itself. No Playwright, no npm install, no
   build step: open the prototype at http://localhost:4173/#/engineering/activities,
   paste this file into the Browser console (or inject it through any
   script-evaluation API) and drive it with the globals below.

     __cubiEngRun({ phase: "main" })     start a phase, returns immediately
     __cubiEngProgress()                 { phase, done, count, total, pass, fail, current }
     __cubiEngResults()                  [{ id, name, pass, detail, steps }]
     __cubiEngReset()                    clear stored results
     __cubiEngPhases                     ["main","reload","mobile","rtl","nudge"]

   Phases run in that order and the driver reloads the page between them;
   results accumulate in sessionStorage under "cubi-design-proto:acceptance:v1"
   so they survive the reload. The "main" phase ends with a probe that leaves a
   collapsed branch, three session cell edits and one hidden toolbar in place for
   the "reload" phase to assert, and A81 additionally leaves a customized Command
   Bar (one command taken off, one moved inside its group) that A82 reads back.

   Every check drives a real control — click, change, keydown, contextmenu — and
   reads back the rendered DOM, never a screenshot. The interaction path is
   recorded per check in `steps`. A missing control throws and is recorded as a
   failure instead of being skipped, so a green id always means the interaction
   actually happened.

   Expected counts come from the synthetic Northwind Rail dataset in
   design/cubi-prototype/assets/js/data.js: 19 WBS nodes, 17 activities,
   16 relationships, and on the resource side 14 pool entries (1 node), 6 roles
   and 25 assignment rows.
   ========================================================================== */

(() => {
  const KEY = "cubi-design-proto:acceptance:v1";
  const ENG_VIEW_KEY = "cubi-design-proto:eng-view:v1";
  /* app.js keeps the shipped defaults (theme, language, density, device) in localStorage under this
     key, so a run that claims to measure defaults has to clear it too, not only session view state. */
  const PREF_KEY = "cubi-design-proto:v1";
  const WBS_CODES = "PM-100,PM-110,PM-120,CW-200,CW-210,CW-220,CW-221,CW-222,PR-300,PR-310,PR-320,EN-400,EN-410,EN-420,ME-500,ME-510,SY-600,SY-610,SY-620";
  const ACT_IDS = "A100,A110,A120,A200,A210,A220,A230,A240,A300,A310,A400,A410,A500,A510,A600,A610,M700";
  const CW200_KIDS = ["A200", "A210", "A220", "A230", "A240"];
  const PHASES = ["main", "reload", "mobile", "rtl", "nudge"];

  /* -------------------------------- store ---------------------------------- */
  const load = () => {
    let v = null;
    try { v = JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch { v = null; }
    return v && v.results ? v : { results: [], pageErrors: [] };
  };
  const save = (v) => { try { sessionStorage.setItem(KEY, JSON.stringify(v)); } catch { /* storage disabled */ } };

  let watching = false;
  function watch() {
    if (watching) return;
    watching = true;
    addEventListener("error", (e) => {
      const s = load();
      s.pageErrors.push(String((e && (e.message || e.filename)) || e).slice(0, 240));
      save(s);
    });
    addEventListener("unhandledrejection", (e) => {
      const s = load();
      s.pageErrors.push("rejection: " + String((e && e.reason && e.reason.message) || (e && e.reason) || "").slice(0, 240));
      save(s);
    });
  }

  /* ------------------------------- helpers --------------------------------- */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  /* One task-queue turn, resolved by a MessageChannel instead of a timer: an automation tab that is
     not visible aligns setTimeout wake-ups to whole seconds and never fires requestAnimationFrame. */
  const turn = () => new Promise((r) => {
    const ch = new MessageChannel();
    ch.port1.onmessage = () => { ch.port1.close(); r(); };
    setTimeout(r, 1500);
    ch.port2.postMessage(0);
  });
  const txt = (el) => (el ? String(el.textContent).trim().replace(/\s+/g, " ") : "");
  const actIds = () => $$(".row-activity .id").map(txt);
  const cards = () => $$(".m-wbs, .m-act");
  const bars = () => $$(".gantt-bar");
  const ok = (cond, detail) => ({ pass: !!cond, detail: detail == null ? "" : String(detail).slice(0, 320) });
  /* Token values can be "7px" or "calc(7px * 1)"; pull the pixel number out of either. */
  const num = (v) => { const m = /(-?[\d.]+)px/.exec(String(v == null ? "" : v)); return m ? parseFloat(m[1]) : NaN; };
  const stored = () => { try { return JSON.parse(sessionStorage.getItem(ENG_VIEW_KEY) || "{}"); } catch { return {}; } };
  /* The Command Bar choices are a preference (localStorage, under PREF_KEY), not session view state,
     so a check that claims the customization is saved has to read the store the app actually writes. */
  const prefStore = () => { try { return JSON.parse(localStorage.getItem(PREF_KEY) || "{}") || {}; } catch { return {}; } };
  const barPref = () => prefStore().cmdBar || null;
  const barIds = () => $$(".cmdbar [data-cmd]").map((b) => b.dataset.cmd);
  const barList = (where) => $$(`#dialog-root [data-bar-list="${where}"] .bar-item`).map((b) => b.dataset.cmd);
  const barBtn = (action) => $(`#dialog-root [data-action="${action}"]`);
  const barBoxSel = (action) => `#dialog-root input[data-action="${action}"]`;
  async function openCustomize() {
    if (!barList("on").length) await click('.cmdbar [data-action="customize-bar"]', "click Customize Bar in the command bar");
    else step("the Customize Bar dialog is already open");
  }
  /* Details / Relationships helpers. The CPM block prints its numbers as data attributes so a check
     reads the calculation, not a sentence about it. */
  const toastNow = () => txt($$(".toast").pop());
  const logicNow = () => {
    const c = $("[data-logic-for]");
    if (!c) return null;
    return {
      id: c.dataset.logicFor, es: c.dataset.logicEs, ef: c.dataset.logicEf, ls: c.dataset.logicLs, lf: c.dataset.logicLf,
      tf: Number(c.dataset.logicTf), critical: c.dataset.logicCritical === "true", conflict: Number(c.dataset.logicConflict),
      verdict: $("[data-logic-verdict]") ? $("[data-logic-verdict]").dataset.logicVerdict : "",
    };
  };
  async function openRel(id) {
    await click(`.row-activity[data-id="${id}"] [data-action="open-details"]`, `open ${id} details`);
    await click('#details-panel [data-action="detail-tab"][data-tab="relationships"]', "click the Relationships tab");
  }
  const relLagSel = (from, to) => `#details-panel .rel-lag[data-from="${from}"][data-to="${to}"]`;

  let steps = [];
  const step = (s) => { steps.push(s); if (steps.length > 14) steps.shift(); };
  /* Values one check has to hand to the next (e.g. the pre-paste cell value Undo must restore).
     Checks that can run standalone treat a missing entry as "no reference, assert the change". */
  const probe = {};

  async function settle(ms) {
    /* The app renders synchronously from state, so one macrotask is enough to observe the result.
       In a hidden automation tab that macrotask is throttled to ~1 s and rAF never fires, so use a
       MessageChannel turn there; the visible-tab path keeps the documented timing. */
    await (document.visibilityState === "visible" ? sleep(ms == null ? 40 : ms) : turn());
  }

  async function go(hash) {
    if ((location.hash || "#/") !== hash) {
      step("navigate " + hash);
      location.hash = hash;
      await settle(140);
    } else await settle();
  }

  async function click(sel, label) {
    const el = typeof sel === "string" ? $(sel) : sel;
    if (!el) throw new Error("control not found: " + sel);
    step(label || "click " + sel);
    el.click();
    await settle();
    return el;
  }

  async function setVal(sel, value, label) {
    const el = $(sel);
    if (!el) throw new Error("control not found: " + sel);
    el.focus();
    if (el.type === "checkbox" || el.type === "radio") {
      el.checked = value !== false;
      step(label || `${value === false ? "uncheck" : "select"} ${sel}`);
    } else {
      el.value = value;
      step(label || `set ${sel} = ${value}`);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    await settle(90);
    return el;
  }

  /* Some grid checkboxes apply their effect from a delegated click handler rather than a change
     event, so toggling one has to be a real click on the box. */
  async function clickBox(sel, want, label) {
    const el = $(sel);
    if (!el) throw new Error("control not found: " + sel);
    if (!!el.checked !== !!want) await click(el, label);
    else step((label || "toggle " + sel) + " (already " + (want ? "on" : "off") + ")");
    await settle();
    return el;
  }

  async function press(key, mod) {    const opts = { key, bubbles: true, cancelable: true };
    if (mod === "ctrl") opts.ctrlKey = true;
    step(`press ${mod ? mod + "+" : ""}${key}`);
    document.dispatchEvent(new KeyboardEvent("keydown", opts));
    await settle(90);
  }

  async function contextMenu(sel, label) {
    const el = $(sel);
    if (!el) throw new Error("control not found: " + sel);
    step(label || "right-click " + sel);
    const box = el.getBoundingClientRect();
    el.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles: true, cancelable: true, clientX: box.left + 14, clientY: box.top + Math.min(10, box.height / 2),
    }));
    await settle();
  }

  /* Pointer drag by a horizontal delta. The handlers only ever compare clientX with the position the
     pointer went down on, so a 0x0 automation viewport does not break the interaction. Moves go to
     window because a scale change re-renders the chart and replaces the element under the pointer. */
  async function dragX(target, dx, label) {
    const el = typeof target === "string" ? $(target) : target;
    if (!el) throw new Error("drag target not found: " + (typeof target === "string" ? target : "detached element"));
    step(label || `drag ${typeof target === "string" ? target : "the element"} ${dx > 0 ? "right" : "left"} by ${Math.abs(dx)}px`);
    const box = el.getBoundingClientRect();
    const y = box.top + Math.max(2, box.height / 2);
    const x = box.left + 6;
    const fire = (type, target, cx, buttons) => target.dispatchEvent(new PointerEvent(type, {
      bubbles: true, cancelable: true, composed: true, pointerId: 7, pointerType: "mouse", isPrimary: true,
      button: type === "pointerup" ? -1 : 0, buttons, clientX: cx, clientY: y,
    }));
    fire("pointerdown", el, x, 1);
    await turn();
    fire("pointermove", window, x + dx / 2, 1);
    fire("pointermove", window, x + dx, 1);
    await turn();
    fire("pointerup", window, x + dx, 0);
    await settle(60);
  }

  const dlg = (sel) => $(`#dialog-root ${sel}`);  const confirm = (label) => click('#dialog-root [data-action="dialog-confirm"]', label || "dialog → confirm");
  const cancel = () => click('#dialog-root [data-action="dialog-cancel"]', "dialog → close");
  const toasts = () => $$("#toast-root .toast").map(txt).join(" | ").slice(0, 300);
  /* Toasts auto-dismiss on a timer. A hidden automation tab throttles that timer, so feedback from
     an earlier check would still be on screen and leak into the next check's toast assertion.
     Feedback is transient UI, not state, so dropping it between checks keeps the claim honest. */
  const clearToasts = () => $$("#toast-root .toast").forEach((el) => el.remove());

  async function closeOverlays() {
    if ($(".menu")) { document.body.click(); await settle(); }
    if ($("#dialog-root .dialog")) await cancel();
  }

  async function wbsRow(code) {
    const row = $$(".row-wbs").find((r) => txt($(".pkg-code", r)) === code);
    if (!row) throw new Error("WBS row not found: " + code);
    return row;
  }

  /* The device switch is a plain click handler, so a click that lands while an overlay is open only
     dismisses that overlay. Switch, read body[data-device] back, close anything still open and retry
     once — otherwise a later mobile-only assertion would silently measure the desktop markup. */
  async function setDevice(want) {
    await click(`[data-device-btn="${want}"]`, `click the ${want} preview-device button`);
    if (document.body.dataset.device === want) return document.body.dataset.device;
    step(`device is still ${document.body.dataset.device}; dismiss overlays and click it again`);
    await closeOverlays();
    await click(`[data-device-btn="${want}"]`, `click the ${want} preview-device button (retry)`);
    return document.body.dataset.device;
  }

  /* Mobile cards: WBS nodes render as .m-wbs buttons and activities as .m-act buttons. The
     Activities workspace shows both; the WBS explorer page shows the .m-wbs half (A69, A70). */
  const wbsCard = (code) => $$(".m-wbs").find((c) => txt($(".m-wbs__code", c)) === code);
  async function collapse(code) {
    const row = await wbsRow(code);
    if (row.getAttribute("aria-expanded") === "false") return;
    await click($(".wbs-caret", row), `click the ${code} caret (collapse)`);
  }
  async function expand(code) {
    const row = await wbsRow(code);
    if (row.getAttribute("aria-expanded") === "true") return;
    await click($(".wbs-caret", row), `click the ${code} caret (expand)`);
  }

  async function restoreToolbars() {
    const chip = $('.eng-head__actions [data-action="toolbars"]');
    if (!chip) throw new Error("restore entry (.eng-head__actions [data-action=toolbars]) missing");
    await click(chip, "click the Toolbars chip in the header");
    for (const f of ["tbCommand", "tbFilter", "tbView"]) {
      const box = dlg(`input[data-field="${f}"]`);
      if (box && !box.checked) { box.checked = true; step("tick " + f); }
    }
    await confirm("toolbars dialog → Apply");
  }

  /* The timescale control lives in the View bar and only renders for the split/Gantt layouts, so a
     check that uses it has to make sure neither of those product preferences is switched off. */
  async function ensureViewbar() {
    await go("#/engineering/activities");
    if ((stored().toolbars || {}).view === false || !$(".eng-viewbar")) await restoreToolbars();
    if (!$('[data-action="gantt-zoom"]') && $('[data-action="eng-view"][data-view="split"]')) {
      await click('[data-action="eng-view"][data-view="split"]', "click View → Split");
    }
    if (!$(".eng-viewbar")) throw new Error("the View bar is not rendered");
  }

  async function resetView() {    await go("#/engineering/activities");
    await closeOverlays();
    const t = (stored().toolbars) || { command: true, filter: true, view: true };
    if (t.command === false || t.filter === false || t.view === false) await restoreToolbars();
    if ($$(".row-activity").length !== 17) await click('[data-action="expand-all"]', "click Expand all");
    if ($('[data-action="clear-filters"]')) await click('[data-action="clear-filters"]', "click Clear");
    if ($("#group-by") && $("#group-by").value !== "wbs") await setVal("#group-by", "wbs", "Group by → WBS");
    if (state_sortKey() && state_sortKey() !== "id") {
      await click('[data-action="group-sort"]', "click Group & sort");
      await setVal('#dialog-root [data-field="sortKey"]', "id", "sort by ID");
      await confirm("group & sort → Apply");
    }
    /* The header box does not mirror a partial selection, so clicking it can widen the selection
       instead of clearing it. Unchecking the selected rows one by one goes through the same
       row-select handler every real click takes and always ends with an empty selection. */
    for (let g = 0; g < 25 && $('input[data-action="row-select"]:checked'); g += 1) {
      await click($('input[data-action="row-select"]:checked'), "clear row selection");
    }
    if ($('#details-panel')) await click('#details-panel [data-action="toggle-details"]', "close details");
  }
  const state_sortKey = () => {
    const th = $('.dt th[aria-sort]:not([aria-sort="none"])');
    return th ? th.dataset.key : null;
  };

  async function selectRow(id, label) {
    const row = $(`.row-activity[data-id="${id}"]`);
    if (!row) throw new Error("activity row not found: " + id);
    await click(row, label || `click row ${id}`);
    return row;
  }
  const pctOf = (id) => txt($(".pct-cell", $(`.row-activity[data-id="${id}"]`)));
  const cellEdited = () => $$(".dt td.cell-edited").length;
  /* The relationship register page renders the logic register as a plain table; each row's Remove
     button carries the pair, which is the stable handle for "this exact link exists". */
  const REL_BASE = 16;
  const relRows = () => $$(".dt tbody tr");
  const relRow = (from, to) => {
    const btn = $(`[data-action="rel-remove"][data-from="${from}"][data-to="${to}"]`);
    return btn ? btn.closest("tr") : null;
  };
  async function addRelationship(from, to, type) {
    await click('[data-action="add-relationship"]', "click Add relationship");
    await setVal('#dialog-root [data-field="from"]', from, `Predecessor → ${from}`);
    await setVal('#dialog-root [data-field="to"]', to, `Successor → ${to}`);
    if (type) await setVal('#dialog-root [data-field="type"]', type, `Type → ${type}`);
    await confirm("add relationship → Add");
  }

  /* -------------------------------- checks --------------------------------- */
  const main = [
    { id: "A55", name: "Command bar carries the documented groups", run: async () => {
      /* Entry point for the phase: put the workspace back at the shipped defaults so the
         structural checks that follow read the full dataset, not a leftover session state. */
      await resetView();
      /* The bar is a preference, not session state, so a run whose store still carries an earlier
         customization has to put it back through its own dialog before anything counts buttons. */
      const p = barPref() || {};
      if ((p.hidden || []).length || (p.order || []).length || p.text === false || p.locked === true) {
        await click('.cmdbar [data-action="customize-bar"]', "click Customize Bar");
        await click(barBtn("bar-reset"), "click Reset to Defaults so the run starts from the shipped bar");
        await confirm("customize dialog → Apply");
      }
      const groups = $$(".cmdbar .cmdbar__group").length;
      const buttons = $$(".cmdbar .cmd-btn").length;
      return ok(groups >= 5 && buttons >= 20, `groups=${groups} buttons=${buttons} hidden=${JSON.stringify((barPref() || {}).hidden)} savedOrder=${((barPref() || {}).order || []).length}`);
    } },
    { id: "A01", name: "Multi-level WBS renders 19 nodes", run: async () => {
      await go("#/engineering/wbs");
      const codes = $$(".row-wbs .pkg-code").map(txt);
      return ok(codes.length === 19 && codes.join(",") === WBS_CODES, codes.join(","));
    } },
    { id: "A02", name: "All 17 activities render in WBS order", run: async () => {
      await go("#/engineering/activities");
      const ids = actIds();
      return ok(ids.length === 17 && ids.join(",") === ACT_IDS, ids.join(","));
    } },
    { id: "A03", name: "Activity rows carry WBS indentation", run: async () => {
      const pads = $$(".row-activity .act-name").map((e) => e.style.paddingInlineStart || getComputedStyle(e).paddingInlineStart);
      const uniq = Array.from(new Set(pads)).sort((a, b) => parseFloat(a) - parseFloat(b));
      const stepped = uniq.every((p) => p.endsWith("px") && parseInt(p, 10) % 16 === 0);
      const byDepth = CW200_KIDS.slice(0, 3).map((id) => {
        const nameEl = $(`.row-activity[data-id="${id}"] .act-name`);
        return `${id}=${nameEl && (nameEl.style.paddingInlineStart || getComputedStyle(nameEl).paddingInlineStart)}`;
      });
      return ok(uniq.length >= 2 && stepped && uniq.length <= 4, `${byDepth.join(" ")} steps=${uniq.join(",")}`);
    } },
    { id: "A04", name: "Grid and Gantt share one row model", run: async () => {
      const g = $$(".dt tbody tr").length, r = $$(".gantt__row").length, b = bars().length;
      return ok(g === 36 && g === r && b === r - 1, `grid=${g} ganttRows=${r} bars=${b}`);
    } },
    { id: "A05", name: "Collapsing CW-200 hides only its subtree", run: async () => {
      await collapse("CW-200");
      const ids = actIds();
      const res = ok(ids.length === 12 && CW200_KIDS.every((x) => !ids.includes(x)), `activities=${ids.length}`);
      await expand("CW-200");
      return res;
    } },
    { id: "A06", name: "Collapsed subtree removes its WBS rows", run: async () => {
      await collapse("CW-200");
      const res = ok($$(".row-wbs").length === 15, `wbs=${$$(".row-wbs").length}`);
      await expand("CW-200");
      return res;
    } },
    { id: "A07", name: "Gantt hides the collapsed child rows", run: async () => {
      await collapse("CW-200");
      const res = ok($$(".gantt__row").length === 27, `ganttRows=${$$(".gantt__row").length}`);
      await expand("CW-200");
      return res;
    } },
    { id: "A08", name: "Gantt summary bar count follows the collapse", run: async () => {
      await collapse("CW-200");
      const res = ok($$(".gantt-bar--summary").length === 15, `summaries=${$$(".gantt-bar--summary").length}`);
      await expand("CW-200");
      return res;
    } },
    { id: "A09", name: "Expanding restores the original order", run: async () => {
      await collapse("CW-200"); await expand("CW-200");
      const ids = actIds();
      return ok(ids.join(",") === ACT_IDS, `${ids.length} ids`);
    } },
    { id: "A10", name: "Summary bar spans the activities it rolls up", run: async () => {
      await expand("CW-200");
      const nameEl = $(".wbs-name", await wbsRow("CW-200"));
      const name = String(nameEl.firstChild && nameEl.firstChild.nodeValue || txt(nameEl)).trim();
      const kids = CW200_KIDS.map((id) => $(`.gantt-bar[data-id="${id}"]`)).filter(Boolean);
      const left = Math.min(...kids.map((b) => b.getBoundingClientRect().left));
      const right = Math.max(...kids.map((b) => b.getBoundingClientRect().right));
      await collapse("CW-200");
      const sum = $$(".gantt-bar--summary").find((b) => (b.title || "").startsWith(name));
      const box = sum && sum.getBoundingClientRect();
      const res = ok(box && box.left <= left + 1 && box.right >= right - 1,
        JSON.stringify({ children: kids.length, summary: [Math.round(box.left), Math.round(box.right)], childrenSpan: [Math.round(left), Math.round(right)] }));
      await expand("CW-200");
      return res;
    } },
    { id: "A11", name: "Docked details open beside the workspace", run: async () => {
      await click('.row-activity[data-id="A220"] [data-action="open-details"]', "click the activity name (open details)");
      return ok($("#eng-dock") && $("#details-panel"), `dock=${!!$("#eng-dock")} panel=${!!$("#details-panel")}`);
    } },
    { id: "A12", name: "Details expose six specialised tabs", run: async () => {
      const tabs = $$('#details-panel [role="tab"]').map((b) => b.dataset.tab);
      return ok(tabs.length === 6, tabs.join(","));
    } },
    { id: "A13", name: "Relationships tab lists predecessor and successor", run: async () => {
      await click('#details-panel [data-action="detail-tab"][data-tab="relationships"]', "click the Relationships tab");
      return ok($$("#details-panel .rel-row").length >= 2, `rows=${$$("#details-panel .rel-row").length}`);
    } },
    { id: "A14", name: "Relationship type FS→SS is editable in the workspace", run: async () => {
      const sel = $("#details-panel .rel-select");
      if (!sel) throw new Error("no relationship select in the details panel");
      const pair = `[data-from="${sel.dataset.from}"][data-to="${sel.dataset.to}"]`;
      await setVal(`#details-panel .rel-select${pair}`, "SS", `relationship ${sel.dataset.from}→${sel.dataset.to} type → SS`);
      const after = $(`#details-panel .rel-select${pair}`);
      const res = ok(after && after.value === "SS", after && after.value);
      await setVal(`#details-panel .rel-select${pair}`, "FS", "restore type FS");
      return res;
    } },
    { id: "A15", name: "Lag / lead is editable in the workspace", run: async () => {
      const inp = $("#details-panel .rel-lag");
      if (!inp) throw new Error("no lag input in the details panel");
      const original = inp.value;
      const pair = `[data-from="${inp.dataset.from}"][data-to="${inp.dataset.to}"]`;
      await setVal(`#details-panel .rel-lag${pair}`, "3", `lag ${inp.dataset.from}→${inp.dataset.to} → 3`);
      const res = ok($(`#details-panel .rel-lag${pair}`).value === "3", $(`#details-panel .rel-lag${pair}`).value);
      await setVal(`#details-panel .rel-lag${pair}`, original, `restore lag ${original}`);
      return res;
    } },
    { id: "A16", name: "Grouping by discipline creates bands", run: async () => {
      await click('#details-panel [data-action="toggle-details"]', "close details");
      await setVal("#group-by", "discipline", "Group by → discipline");
      return ok($$(".row-group").length >= 4, `groups=${$$(".row-group").length}`);
    } },
    { id: "A17", name: "Grouping keeps every activity", run: async () => {
      const ids = actIds();
      return ok(ids.length === 17 && ids.slice().sort().join(",") === ACT_IDS.split(",").sort().join(","), `ids=${ids.length}`);
    } },
    { id: "A18", name: "Grouping changes order, not values", run: async () => {
      const pct = pctOf("A220");
      const res = ok(pct.indexOf("62") !== -1, `A220 ${pct}`);
      await setVal("#group-by", "wbs", "Group by → WBS");
      return res;
    } },
    { id: "A19", name: "Sorting reorders without changing values", run: async () => {
      await click('[data-action="sort"][data-key="pct"]', "click the % complete column header");
      const ids = actIds();
      const pct = pctOf("A220");
      const res = ok(ids.join(",") !== ACT_IDS && pct.indexOf("62") !== -1, `first=${ids[0]} A220=${pct}`);
      await click('[data-action="group-sort"]', "click Group & sort");
      await setVal('#dialog-root [data-field="sortKey"]', "id", "Sort by → ID");
      await setVal('#dialog-root [data-field="sortDir"]', "1", "Direction → ascending");
      await confirm("group & sort → Apply");
      return res;
    } },
    { id: "A20", name: "Returning to WBS restores hierarchy order", run: async () => {
      await go("#/engineering/wbs"); await go("#/engineering/activities");
      const ids = actIds();
      return ok(ids.join(",") === ACT_IDS, ids.join(",").slice(0, 60));
    } },
    { id: "A21", name: "Search filters to the match and its ancestors", run: async () => {
      await setVal("#eng-search", "piling", "type 'piling' in the activity search");
      const ids = actIds();
      const codes = $$(".row-wbs .pkg-code").map(txt);
      return ok(ids.join(",") === "A220" && codes.includes("CW-200"), `ids=${ids.join(",")} wbs=${codes.join("/")}`);
    } },
    { id: "A22", name: "Clearing filters restores all activities", run: async () => {
      await click('[data-action="clear-filters"]', "click Clear");
      return ok(actIds().length === 17, `activities=${actIds().length}`);
    } },
    { id: "A23", name: "Bar styles recolour bars by activity code", run: async () => {
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="barStyle"][value="code"]', true, "Bar style → activity code");
      await confirm("bar styles → Apply");
      const cls = Array.from(new Set(bars().map((b) => (b.className.match(/bar--code-\w+/) || [])[0]).filter(Boolean)));
      const styled = bars().filter((b) => /bar--code-/.test(b.className)).length;
      const res = ok(styled >= 16 && cls.length >= 4, `bars=${styled} classes=${cls.sort().join(",")}`);
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="barStyle"][value="status"]', true, "Bar style → status");
      await confirm("bar styles → Apply");
      return res;
    } },
    { id: "A24", name: "Relationship lines can be switched off", run: async () => {
      const before = $$(".gantt-links path").length;
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="showLinks"]', false, "uncheck Show relationship lines");
      await confirm("bar styles → Apply");
      const res = ok($$(".gantt-links path").length === 0, `before=${before} after=${$$(".gantt-links path").length}`);
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="showLinks"]', true, "re-check Show relationship lines");
      await confirm("bar styles → Apply");
      return res;
    } },
    { id: "A25", name: "Relationship lines restore", run: async () => ok($$(".gantt-links path").length === 16, `links=${$$(".gantt-links path").length}`) },
    { id: "A26", name: "Status bar style is applied", run: async () => {
      const styled = bars().filter((b) => /bar--status-/.test(b.className)).length;
      return ok(styled >= 16, `bars=${styled}`);
    } },
    { id: "A50", name: "Gantt legend is shown by default", run: async () => ok($$(".gantt-legend").length === 1, `legend=${$$(".gantt-legend").length}`) },
    { id: "A51", name: "Gantt legend can be hidden and restored", run: async () => {
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="showLegend"]', false, "uncheck Show legend");
      await confirm("bar styles → Apply");
      const off = $$(".gantt-legend").length;
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="showLegend"]', true, "re-check Show legend");
      await confirm("bar styles → Apply");
      return ok(off === 0 && $$(".gantt-legend").length === 1, `off=${off} back=${$$(".gantt-legend").length}`);
    } },
    { id: "A52", name: "Timescale zoom changes the tick density", run: async () => {
      await ensureViewbar();
      const month = $$(".gantt__months > *").length;
      const ticks = $$(".gantt__ticks > *").length;
      await click('[data-action="gantt-zoom"][data-zoom="week"]', "click the Week zoom");
      const week = $$(".gantt__ticks > *").length;
      const pressed = $('[data-action="gantt-zoom"][data-zoom="week"]').getAttribute("aria-pressed");
      await click('[data-action="gantt-zoom"][data-zoom="month"]', "click the Month zoom");
      return ok(week > ticks && pressed === "true" && $$(".gantt__ticks > *").length === ticks,
        `monthTicks=${ticks} weekTicks=${week} month=${month}`);
    } },
    /* Help p.327 describes expanding and contracting a timescaled layout by dragging the minor time
       unit, so the interaction is a drag, not a second zoom button. Month/Week clear the multiplier,
       which is also the keyboard path back. */
    { id: "A71", name: "Dragging the minor time unit expands and contracts the visible area", run: async () => {
      await ensureViewbar();
      await go("#/engineering/gantt");
      if (!$('[data-gantt-drag="scale"]')) throw new Error("the timescale has no drag target");
      const width = () => num($(".gantt") ? $(".gantt").style.width : null);
      const model = () => $$(".gantt-bar").map((b) => b.title || "").join("|");
      const before = width(), ticks = $$(".gantt__ticks > *").length, bars = $$(".gantt-bar").length;
      const snapshot = model();
      await dragX('[data-gantt-drag="scale"]', 240, "drag the minor time unit 240px to the right (expand)");
      const wide = width(), expanded = stored().scale;
      await dragX('[data-gantt-drag="scale"]', -240, "drag the minor time unit 240px back to the left");
      const back = width();
      await dragX('[data-gantt-drag="scale"]', -800, "drag 800px to the left to reach the contracted floor");
      const floor = width(), floorScale = stored().scale;
      await click('[data-action="gantt-zoom"][aria-pressed="true"]', "re-click the active timescale (the keyboard-reachable reset)");
      const reset = width();
      const res = ok(wide > before * 1.2 && back === before && floor < before * 0.8 && reset === before &&
        $$(".gantt__ticks > *").length === ticks && model() === snapshot,
        `width=${before}→${wide}→${back}→${floor}→${reset}px scale=${expanded}→1→floor ${floorScale}→reset ${stored().scale} ticks=${ticks} unchanged bars=${bars} modelIdentical=${model() === snapshot}`);
      await go("#/engineering/activities");
      return res;
    } },
    { id: "A72", name: "Dragging the major time unit leaves the model and geometry untouched", run: async () => {
      await go("#/engineering/gantt");
      if (!$('[data-gantt-drag="pan"]')) throw new Error("the major time unit has no drag target");
      const pane = $(".split__pane--gantt");
      const width = () => num($(".gantt") ? $(".gantt").style.width : null);
      const before = width(), bars = $$(".gantt-bar").length;
      await dragX('[data-gantt-drag="pan"]', 150, "drag the major time unit 150px to the right (earlier in time)");
      const dragging = $$(".is-gantt-dragging").length;
      const scrolled = pane ? pane.scrollLeft : null;
      const box = pane ? `${pane.clientWidth}/${pane.scrollWidth}` : "n/a";
      const res = ok(width() === before && $$(".gantt-bar").length === bars && dragging === 0,
        `width=${before}px unchanged bars=${bars} draggingClassLeftOn=${dragging} scrollLeft=${scrolled} paneBoxW/H=${box} — an unattached automation pane has no scroll range, so the pan offset itself is checked by hand, not claimed here`);
      await go("#/engineering/activities");
      return res;
    } },
    { id: "A73", name: "The Details panel resizes by drag and by arrow keys", run: async () => {
      await go("#/engineering/activities");
      if (!$("#details-panel")) await click('.row-activity[data-id="A220"] [data-action="open-details"]', "open A220 details");
      const dock = $("#eng-dock");
      if (!dock) throw new Error("the docked details are not rendered");
      const handle = () => $("#eng-dock .details-resizer");
      const width = () => num(dock.style.getPropertyValue("--details-w"));
      const before = width();
      await dragX(handle(), 80, "drag the Details resizer 80px to the right");
      const dragged = width();
      handle().focus();
      step("press ArrowLeft on the focused resizer");
      handle().dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true, cancelable: true }));
      await settle(60);
      const keyed = width();
      const storedW = Number(stored().detailsWidth);
      const clamped = Math.min(560, Math.max(310, before + 80));
      const res = ok(dragged === clamped && keyed === clamped - 20 && storedW === keyed,
        `width=${before}→${dragged}→${keyed}px clamp=${clamped} persisted=${storedW}`);
      await dragX(handle(), before - keyed, "drag the resizer back to the shipped width");
      return res;
    } },
    /* Help p.47–51 (Tools ▸ Customize ▸ Toolbars) describes a bar the user edits: commands on and off
       the bar, their order, whether they carry a label, a position lock, and a reset. The dialog
       applies every choice as it is made — the same model the rest of this dialog uses — so each
       check reads the rendered bar back, not only the stored preference. */
    { id: "A74", name: "Customize Bar lists the bar and gates its actions until a command is picked", run: async () => {
      await go("#/engineering/activities");
      /* Opening the dialog from the bar is the only path a user has, and it clears any leftover
         selection — so close whatever is open first instead of reusing an already-open dialog. */
      if (barList("on").length) await cancel();
      const on = barIds();
      await click('.cmdbar [data-action="customize-bar"]', "click Customize Bar in the command bar");
      const listed = barList("on");
      const missing = on.filter((id) => !listed.includes(id));
      const extra = listed.filter((id) => !on.includes(id));
      const gated = ["bar-add", "bar-remove", "bar-move"].map((a) => { const b = barBtn(a); return b ? String(b.disabled) : "gone"; });
      const unnamed = $$('#dialog-root [data-bar-list="on"] .bar-item').filter((b) => !txt(b)).length;
      const note = txt($("#dialog-root .context-note"));
      const res = ok(listed.length === on.length && !missing.length && !extra.length && gated.every((x) => x === "true") &&
        unnamed === 0 && /preference/i.test(note),
        `bar=${on.length} listed=${listed.length} missing=${missing.join(",") || "none"} extra=${extra.join(",") || "none"} sameOrder=${listed.join() === on.join()} add/remove/move disabled before a pick=${gated.join(",")} itemLabels=${listed.length - unnamed} note="${note.slice(0, 60)}…"`);
      await cancel();
      return res;
    } },
    { id: "A75", name: "A command can be taken off the bar and put back", run: async () => {
      const target = barIds().find((id) => ["filters", "group-sort", "bar-styles"].includes(id));
      if (!target) throw new Error("no removable Format command is on the bar to test with");
      await openCustomize();
      await click(`#dialog-root [data-bar-list="on"] [data-cmd="${target}"]`, `select ${target} in the On the bar list`);
      await click(barBtn("bar-remove"), "click Remove");
      const removed = { onBar: barIds().includes(target), inCommands: barList("off").includes(target), hidden: (barPref() || {}).hidden };
      await click(`#dialog-root [data-bar-list="off"] [data-cmd="${target}"]`, `select ${target} in the Commands list`);
      await click(barBtn("bar-add"), "click Add");
      const added = barIds().includes(target);
      const hidden = (barPref() || {}).hidden;
      const res = ok(!removed.onBar && removed.inCommands && (removed.hidden || []).includes(target) && added &&
        !(hidden || []).includes(target),
        `command=${target} offBar=${!removed.onBar} listedAsCommand=${removed.inCommands} hiddenAfterRemove=${JSON.stringify(removed.hidden)} backOnBar=${added} hiddenAfterAdd=${JSON.stringify(hidden)} bar=${barIds().length}`);
      await confirm("customize dialog → Apply");
      return res;
    } },
    { id: "A76", name: "Moving a command swaps its place inside its own group", run: async () => {
      const el = $('.cmdbar [data-cmd="columns"]');
      if (!el) throw new Error("Columns is not on the bar to move");
      const group = el.closest(".cmdbar__group");
      const inGroup = (x) => Boolean(x) && x.closest(".cmdbar__group") === group;
      const sib = inGroup(el.nextElementSibling) ? el.nextElementSibling : el.previousElementSibling;
      if (!inGroup(sib)) throw new Error("Columns has no neighbour inside its own group to move against");
      const dir = sib === el.nextElementSibling ? 1 : -1;
      const neighbour = sib.dataset.cmd;
      await openCustomize();
      await click(`#dialog-root [data-bar-list="on"] [data-cmd="columns"]`, "select Columns");
      const before = barIds(), bi = before.indexOf("columns");
      await click(`#dialog-root [data-action="bar-move"][data-dir="${dir}"]`, `click Move ${dir > 0 ? "Down" : "Up"} against ${neighbour}`);
      const after = barIds(), ai = after.indexOf("columns");
      const sameSet = after.length === before.length && after.slice().sort().join() === before.slice().sort().join();
      const swapped = after.indexOf(neighbour) === bi && ai === bi + dir && sameSet;
      const sameGroup = (() => {
        const a = $('.cmdbar [data-cmd="columns"]'), b = $(`.cmdbar [data-cmd="${neighbour}"]`);
        return Boolean(a && b && a.closest(".cmdbar__group") === b.closest(".cmdbar__group"));
      })();
      await click('#dialog-root [data-bar-list="on"] [data-cmd="columns"]', "re-select Columns");
      await click(`#dialog-root [data-action="bar-move"][data-dir="${-dir}"]`, "move back to the shipped place");
      const restored = barIds().join() === before.join();
      return ok(swapped && sameGroup && restored && ((barPref() || {}).order || []).length > 0,
        `swapped=${neighbour}↔columns direction=${dir > 0 ? "down" : "up"} index=${bi}→${ai} sameSet=${sameSet} stillInOneGroup=${sameGroup} savedOrder=${((barPref() || {}).order || []).length} restored=${restored} groups=${$$(".cmdbar__group").length}`);
    } },
    { id: "A77", name: "Moving past the edge of a group is refused and says why", run: async () => {
      const col = $('.cmdbar [data-cmd="columns"]');
      if (!col) throw new Error("Columns is not on the bar; the group head cannot be located");
      const group = col.closest(".cmdbar__group");
      const head = $$("[data-cmd]", group)[0];
      const label = txt($(".cmdbar__label", group));
      if (!head) throw new Error("the Format group renders no command to move");
      await openCustomize();
      await click(`#dialog-root [data-bar-list="on"] [data-cmd="${head.dataset.cmd}"]`, `select ${head.dataset.cmd} (the ${label} group head)`);
      clearToasts();
      const before = barIds();
      await click('#dialog-root [data-action="bar-move"][data-dir="-1"]', "click Move Up on the group head");
      const after = barIds();
      const toast = toasts();
      return ok(before.join() === after.join() && /already first or last/i.test(toast),
        `group="${label}" head=${head.dataset.cmd} order unchanged=${before.join() === after.join()} index=${before.indexOf(head.dataset.cmd)}→${after.indexOf(head.dataset.cmd)} toast="${toast}"`);
    } },
    { id: "A78", name: "Text labels can be switched off without losing the accessible names", run: async () => {
      await openCustomize();
      await clickBox(barBoxSel("bar-text"), false, "uncheck Show Text Labels");
      const undo = $('.cmdbar [data-cmd="undo"]');
      const iconOnly = { text: txt(undo), cls: undo ? undo.className : "", aria: undo ? undo.getAttribute("aria-label") : null, span: !!(undo && $("span", undo)) };
      const nameless = $$(".cmdbar [data-cmd]").filter((b) => !b.getAttribute("aria-label") && !txt(b)).length;
      const btns = $$(".cmdbar .cmd-btn").length;
      const icons = $$(".cmdbar .cmd-btn svg").length;
      await clickBox(barBoxSel("bar-text"), true, "re-check Show Text Labels");
      const back = txt($('.cmdbar [data-cmd="undo"]'));
      return ok(iconOnly.text === "" && /cmd-btn--icon/.test(iconOnly.cls) && !iconOnly.span && iconOnly.aria === "Undo" &&
        nameless === 0 && icons === btns && back === "Undo" && (barPref() || {}).text === true,
        `iconOnlyText="${iconOnly.text}" class="${iconOnly.cls}" aria="${iconOnly.aria}" namelessButtons=${nameless} icons=${icons}/${btns} labelsBack="${back}" text=${(barPref() || {}).text}`);
    } },
    { id: "A79", name: "Locking the bar blocks position moves, states why, and still allows add/remove", run: async () => {
      await openCustomize();
      await clickBox(barBoxSel("bar-lock"), true, "tick Lock the Toolbars");
      await click('#dialog-root [data-bar-list="on"] [data-cmd="columns"]', "select Columns");
      const mv = $$('#dialog-root [data-action="bar-move"]');
      const disabled = mv.length === 2 && mv.every((b) => b.disabled);
      const why = mv.map((b) => b.getAttribute("title")).join("|");
      const before = barIds();
      await click(mv[0], "try the disabled Move Up anyway");
      const blocked = barIds().join() === before.join();
      await click(barBtn("bar-remove"), "click Remove while locked");
      const removed = !barIds().includes("columns");
      await click(barBtn("bar-add"), "click Add to put it back");
      const back = barIds().includes("columns");
      await clickBox(barBoxSel("bar-lock"), false, "untick Lock the Toolbars");
      const p = barPref() || {};
      return ok(disabled && blocked && removed && back && p.locked === false,
        `moveButtonsDisabled=${disabled} reason="${why}" clickChangedBar=${!blocked} removeFromBarWhileLocked=${removed} addedBack=${back} locked=${p.locked} — the lock covers positions only, which is what the Help page locks`);
    } },
    { id: "A80", name: "Reset to Defaults returns the shipped bar and clears the saved choices", run: async () => {
      const shipped = barIds().join();
      const target = barIds().find((id) => ["filters", "group-sort", "bar-styles"].includes(id));
      if (!target) throw new Error("no removable command is on the bar to dirty the state with");
      await openCustomize();
      await click(`#dialog-root [data-bar-list="on"] [data-cmd="${target}"]`, `take ${target} off the bar first`);
      await click(barBtn("bar-remove"), "click Remove");
      await clickBox(barBoxSel("bar-text"), false, "uncheck Show Text Labels");
      await clickBox(barBoxSel("bar-lock"), true, "tick Lock the Toolbars");
      const dirty = barIds();
      clearToasts();
      await click(barBtn("bar-reset"), "click Reset to Defaults");
      const fixed = barIds();
      const p = barPref() || {};
      const toast = toasts();
      const res = ok(dirty.join() !== shipped && fixed.join() === shipped && !(p.hidden || []).length && !(p.order || []).length &&
        p.text === true && p.locked === false && /shipped set of commands/i.test(toast),
        `bar=${dirty.length}→${fixed.length} dirty=${dirty.join() !== shipped} restored=${fixed.join() === shipped} hidden=${JSON.stringify(p.hidden)} order=${(p.order || []).length} text=${p.text} locked=${p.locked} toast="${toast}"`);
      await confirm("customize dialog → Apply");
      return res;
    } },
    /* The customization is one preference for Engineering as a whole — the product stores it in the
       user profile, not per screen — so a choice made on one screen still applies on the next, and a
       command hidden elsewhere stays listed so it can be restored. A81 follows on purpose: it leaves
       the hand-off state that the reload phase reads. */
    { id: "A83", name: "The bar is one Engineering-wide preference, not one per page", run: async () => {
      await go("#/engineering/activities");
      if (((barPref() || {}).hidden || []).length) {
        await openCustomize();
        await click(barBtn("bar-reset"), "clear an earlier customization first");
        await confirm("customize dialog → Apply");
      }
      await openCustomize();
      await click('#dialog-root [data-bar-list="on"] [data-cmd="toolbars"]', "take Toolbars off the bar on the Activities page");
      await click(barBtn("bar-remove"), "click Remove");
      await confirm("customize dialog → Apply");
      const here = ((barPref() || {}).hidden || []).slice();
      await go("#/engineering/baselines");
      const there = barIds();
      await openCustomize();
      await click('#dialog-root [data-bar-list="on"] [data-cmd="add-activity"]', "take Add activity off the bar on the Baselines page");
      await click(barBtn("bar-remove"), "click Remove");
      const both = ((barPref() || {}).hidden || []).slice().sort().join();
      const restorable = barList("off").includes("toolbars");
      clearToasts();
      await click(barBtn("bar-reset"), "click Reset to Defaults so the phases that follow see the shipped bar");
      await confirm("customize dialog → Apply");
      await go("#/engineering/activities");
      return ok(!there.includes("toolbars") && here.join() === "toolbars" && both === "add-activity,toolbars" &&
        restorable && barIds().includes("toolbars") && !((barPref() || {}).hidden || []).length,
        `hiddenOnActivities=${JSON.stringify(here)} toolbarsOnBaselines=${there.includes("toolbars")} hiddenAfterSecondRemove=[${both}] listedForRestore=${restorable} restored=${barIds().length} commands`);
    } },
    { id: "A81", name: "A customized bar is left in place for the reload phase", run: async () => {
      await openCustomize();
      await click('#dialog-root [data-bar-list="on"] [data-cmd="filters"]', "take Filters off the bar");
      await click(barBtn("bar-remove"), "click Remove");
      await click('#dialog-root [data-bar-list="on"] [data-cmd="bar-styles"]', "select Bar styles");
      await click('[data-action="bar-move"][data-dir="1"]', "click Move Down");
      await confirm("customize dialog → Apply");
      const ids = barIds(), p = barPref() || {};
      return ok(!ids.includes("filters") && (p.hidden || []).join() === "filters" &&
        ids.indexOf("bar-styles") > ids.indexOf("group-sort"),
        `bar=${ids.length} hidden=${JSON.stringify(p.hidden)} order=${(p.order || []).join(",").slice(0, 90)} barStyles=${ids.indexOf("bar-styles")} after groupSort=${ids.indexOf("group-sort")} — A82 reads the same bar after the document reloads`);
    } },
    { id: "A27", name: "Undo restores the previous view state", run: async () => {
      await collapse("CW-200");
      const collapsed = actIds().length;
      await click('[data-action="undo"]', "click Undo in the command bar");
      const after = actIds().length;
      return ok(collapsed === 12 && after === 17, `collapsed=${collapsed} afterUndo=${after}`);
    } },
    { id: "A56", name: "Keyboard Undo restores the collapsed branch", run: async () => {
      await collapse("CW-200");
      const collapsed = actIds().length;
      await press("z", "ctrl");
      const after = actIds().length;
      return ok(collapsed === 12 && after === 17, `collapsed=${collapsed} afterCtrlZ=${after}`);
    } },
    { id: "A41", name: "Expand all restores every activity", run: async () => {
      await collapse("CW-200");
      await click('[data-action="expand-all"]', "click Expand all");
      return ok(actIds().length === 17, `activities=${actIds().length}`);
    } },
    { id: "A28", name: "Copy reports the clipboard payload", run: async () => {
      await selectRow("A220", "click row A220");
      await click('[data-action="copy"]', "click Copy");
      return ok(/copied/i.test(toasts()), toasts().slice(0, 140));
    } },
    { id: "A29", name: "Paste is present and states the session-only contract", run: async () => {
      const b = $('.cmdbar [data-action="paste"]');
      return ok(b && /session/i.test(b.title || ""), `title="${b && b.title}"`);
    } },
    { id: "A30", name: "Delete is present and states the session-only contract", run: async () => {
      const b = $('.cmdbar [data-action="delete"]');
      return ok(b && /session/i.test(b.title || ""), `title="${b && b.title}"`);
    } },
    { id: "A60", name: "Copy then Paste writes the cell block in session", run: async () => {
      /* The block covers name, % complete and cost; the compact split layout deliberately drops the
         cost column, so the paste is verified in the full Table layout where all three cells render. */
      await ensureViewbar();
      await click('[data-action="eng-view"][data-view="table"]', "click View → Table");
      const source = { pct: pctOf("A220"), name: txt($(".act-name", $('.row-activity[data-id="A220"]'))) };
      const before = pctOf("A230");
      await selectRow("A220", "click the source row A220");
      await click('[data-action="copy"]', "click Copy");
      await selectRow("A230", "click the target row A230");
      await click('[data-action="paste"]', "click Paste");
      await confirm("paste dialog → Paste");
      const chip = txt($('[data-role="session-chip"]'));
      probe.a230Before = before;
      return ok(cellEdited() === 3 && pctOf("A230") === source.pct && /Undo/.test(chip),
        `editedCells=${cellEdited()} targetBefore=${before} targetAfter=${pctOf("A230")} sourcePct=${source.pct} chip="${chip}"`);
    } },
    { id: "A61", name: "Undo restores the pasted cell values", run: async () => {
      const pasted = pctOf("A230");
      const editedBefore = cellEdited();
      await click('[data-action="undo"]', "click Undo");
      const after = pctOf("A230");
      const expect = probe.a230Before;
      const res = ok(editedBefore === 3 && cellEdited() === 0 && !$('[data-role="session-chip"]') &&
        after !== pasted && (expect == null || after === expect),
        `pasted=${pasted} afterUndo=${after} restoredTo=${expect == null ? "n/a" : expect} editedCells=${cellEdited()} chip=${!!$('[data-role="session-chip"]')}`);
      await click('[data-action="eng-view"][data-view="split"]', "click View → Split");
      return res;
    } },
    { id: "A62", name: "Cut marks the source and Paste moves the cells", run: async () => {
      const source = pctOf("A310");
      await selectRow("A310", "click the source row A310");
      await click('[data-action="cut"]', "click Cut");
      const marked = $$(".dt tr.is-cut").length;
      await selectRow("A400", "click the target row A400");
      await click('[data-action="paste"]', "click Paste");
      await confirm("paste dialog → Paste");
      const after = { source: pctOf("A310"), target: pctOf("A400") };
      await click('[data-action="undo"]', "click Undo");
      await click('[data-action="undo"]', "click Undo");
      return ok(marked === 1 && /^0/.test(after.source) && after.target === source && pctOf("A310") === source,
        `cutRows=${marked} sourceBefore=${source} sourceAfterMove=${after.source} targetAfterMove=${after.target} restored=${pctOf("A310")}`);
    } },
    { id: "A63", name: "Delete clears cells in session, Undo restores them", run: async () => {
      const before = pctOf("A500");
      await selectRow("A500", "click row A500");
      await click('[data-action="delete"]', "click Delete");
      await confirm("delete dialog → Delete");
      const cleared = pctOf("A500");
      const chip = txt($('[data-role="session-chip"]'));
      await click('[data-action="undo"]', "click Undo");
      return ok(cleared === "0%" && /Undo/.test(chip) && pctOf("A500") === before,
        `before=${before} afterDelete=${cleared} chip="${chip}" restored=${pctOf("A500")}`);
    } },
    { id: "A31", name: "Activity-code dictionary is available", run: async () => {
      await click('[data-action="activity-codes"]', "click Activity codes");
      const chips = $$("#dialog-root .code-chip");
      const sets = $$('#dialog-root select[data-field="codeSet"] option').map((o) => o.value).filter(Boolean);
      const res = ok(chips.length >= 8 && sets.length >= 2, `chips=${chips.length} sets=${sets.join(",")}`);
      await cancel();
      return res;
    } },
    { id: "A32", name: "A project code value can be defined in-session", run: async () => {
      await click('[data-action="activity-codes"]', "click Activity codes");
      await setVal('#dialog-root [data-field="codeSet"]', "discipline", "Code set → discipline");
      await setVal('#dialog-root [data-field="codeValue"]', "PRT", "Code = PRT");
      await setVal('#dialog-root [data-field="codeName"]', "Prototype check", "Name");
      await confirm("activity codes → Add");
      await click('[data-action="activity-codes"]', "reopen Activity codes");
      const found = $$("#dialog-root .code-chip").filter((c) => txt(c).startsWith("PRT")).length;
      await cancel();
      return ok(found >= 1, `newChips=${found}`);
    } },
    { id: "A33", name: "UDF definitions are available", run: async () => {
      await click('[data-action="udf"]', "click User-defined fields");
      const rows = $$("#dialog-root tbody tr");
      const heads = $$("#dialog-root thead th").map(txt);
      const names = rows.map((r) => txt($("td", r))).join(",");
      await cancel();
      return ok(rows.length >= 3 && heads.length === 2 && /zone/i.test(names),
        `rows=${rows.length} heads=${heads.join("/")} names=${names.slice(0, 80)}`);
    } },
    { id: "A34", name: "Column visibility can be changed", run: async () => {
      /* The optional columns (WBS, baseline, cost, codes, UDF, status) are dropped from the compact
         split layout by design, so the toggle is exercised in the full Table layout. */
      await ensureViewbar();
      await click('[data-action="eng-view"][data-view="table"]', "click View → Table");
      const head = ".dt--eng thead th";
      const before = $$(head).length;
      await click('[data-action="columns"]', "click Columns");
      await clickBox('#dialog-root input[data-action="toggle-column"][data-col="status"]', false, "uncheck the Status column");
      await confirm("columns → Close");
      const after = $$(head).length;
      await click('[data-action="columns"]', "click Columns");
      await clickBox('#dialog-root input[data-action="toggle-column"][data-col="status"]', true, "re-check the Status column");
      await confirm("columns → Close");
      const back = $$(head).length;
      await click('[data-action="eng-view"][data-view="split"]', "click View → Split");
      return ok(before >= 12 && after === before - 1 && back === before, `${before}→${after}→${back}`);
    } },
    { id: "A53", name: "Critical filter shows only critical activities", run: async () => {
      await click('[data-action="eng-status"][data-status="critical"]', "click the Critical status chip");
      const rows = $$(".row-activity");
      const crit = rows.filter((r) => r.classList.contains("is-critical")).length;
      const res = ok(rows.length > 0 && crit === rows.length, `rows=${crit}/${rows.length}`);
      await click('[data-action="clear-filters"]', "click Clear");
      return res;
    } },
    { id: "A54", name: "Assigning an activity code recolours its bar", run: async () => {
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="barStyle"][value="code"]', true, "Bar style → activity code");
      await confirm("bar styles → Apply");
      const mep = () => bars().filter((b) => b.classList.contains("bar--code-mep")).length;
      const before = mep();
      await click('.row-activity[data-id="A600"] [data-action="open-details"]', "open details of A600");
      await click('#details-panel [data-action="detail-tab"][data-tab="codes"]', "click the Codes tab");
      const sel = '#details-panel select[data-action="set-meta"][data-field="discipline"][data-id="A600"]';
      const original = $(sel) && $(sel).value;
      await setVal(sel, "MEP", "A600 discipline → MEP");
      const cls = ($(`.gantt-bar[data-id="A600"]`) || {}).className;
      const delta = mep() - before;
      await setVal(sel, original, `restore A600 discipline → ${original}`);
      await click('#details-panel [data-action="toggle-details"]', "close details");
      await click('[data-action="bar-styles"]', "click Bar styles");
      await setVal('#dialog-root input[data-field="barStyle"][value="status"]', true, "Bar style → status");
      await confirm("bar styles → Apply");
      return ok(/bar--code-mep/.test(cls || ""), `code=${original}→MEP mepBars=${before}→${before + delta} bar=${cls}`);
    } },
    { id: "A35", name: "Baselines page shows every activity variance", run: async () => {
      await go("#/engineering/baselines");
      const rows = $$(".dt tbody tr").length;
      await go("#/engineering/activities");
      return ok(rows === 17, `rows=${rows}`);
    } },
    { id: "A36", name: "Relationship register lists every link", run: async () => {
      await go("#/engineering/relationships");
      return ok(relRows().length === REL_BASE && $$('[data-action="rel-remove"]').length === REL_BASE,
        `rows=${relRows().length} removeActions=${$$('[data-action="rel-remove"]').length}`);
    } },
    { id: "A37", name: "Adding a relationship appends to the register", run: async () => {
      await addRelationship("A100", "A120", "FS");
      const row = relRow("A100", "A120");
      return ok(relRows().length === REL_BASE + 1 && !!row, `rows=${relRows().length} added=${!!row}`);
    } },
    { id: "A38", name: "Duplicate relationship is rejected", run: async () => {
      await addRelationship("A100", "A120", "FS");
      const feedback = toasts() + " " + txt($(".dialog"));
      return ok(/already exists/i.test(feedback) && relRows().length === REL_BASE + 1,
        `${feedback.slice(0, 140)} rows=${relRows().length}`);
    } },
    { id: "A39", name: "Cycle-creating relationship is rejected", run: async () => {
      await addRelationship("A120", "A100", "FS");
      const feedback = toasts() + " " + txt($(".dialog"));
      const rejected = /logic loop|cycle/i.test(feedback);
      if ($("#dialog-root .dialog")) await cancel();
      const rowsBefore = relRows().length;
      await click(`[data-action="rel-remove"][data-from="A100"][data-to="A120"]`, "remove the test link A100→A120");
      if ($("#dialog-root .dialog")) await confirm("confirm removal");
      return ok(rejected && rowsBefore === REL_BASE + 1 && relRows().length === REL_BASE,
        `${feedback.slice(0, 110)} rows=${rowsBefore}→${relRows().length}`);
    } },
    { id: "A47", name: "Activity right-click menu exposes the command set", run: async () => {
      await go("#/engineering/activities");
      await contextMenu('.row-activity[data-id="A220"]', "right-click row A220");
      /* Menu entries bind their command by index, so the honest handle is the command label.
         This phase runs in the shipped English locale; the RTL phase covers the فارسی labels. */
      const items = $$("#menu-root .menu__item").map(txt);
      const wanted = ["open details", "relationships", "cut", "copy", "paste", "delete"];
      const missing = wanted.filter((w) => !items.some((s) => s.toLowerCase().startsWith(w)));
      const res = ok(items.length >= 8 && !missing.length,
        `items=${items.length} missing=${missing.join(",") || "none"} list=${items.join(" / ").slice(0, 150)}`);
      document.body.click();
      await settle();
      await closeOverlays();
      return res;
    } },
    { id: "A48", name: "WBS right-click menu exposes expand and collapse", run: async () => {
      await go("#/engineering/wbs");
      await contextMenu('.row-wbs[data-node="W2"]', "right-click the CW-200 row");
      const items = $$("#menu-root .menu__item").map(txt);
      document.body.click();
      await settle();
      await go("#/engineering/activities");
      return ok(/collapse/i.test(items.join(" ")) && items.some((i) => /expand all/i.test(i)) && items.some((i) => /activities/i.test(i)),
        items.join(" / "));
    } },
    { id: "A57", name: "Toolbars can be hidden and shown again", run: async () => {
      await click('.eng-head__actions [data-action="toolbars"]', "click the Toolbars chip");
      const boxes = ["tbCommand", "tbFilter", "tbView"].map((f) => dlg(`input[data-field="${f}"]`));
      if (boxes.some((b) => !b)) throw new Error("toolbar dialog fields missing");
      boxes.forEach((b) => { b.checked = false; });
      step("untick Command, Filter and View bar");
      await confirm("toolbars dialog → Apply");
      const hidden = $$(".cmdbar").length + $$(".eng-tools").length + $$(".eng-viewbar").length;
      const rows = $$(".dt tbody tr").length;
      const res = ok(hidden === 0 && rows === 36 && $$(".row-activity").length === 17, `bars=${hidden} rows=${rows}`);
      await restoreToolbars();
      return res;
    } },
    { id: "A58", name: "Toolbar visibility is stored for the session", run: async () => {
      const t = stored().toolbars;
      const chip = !!$('.eng-head__actions [data-action="toolbars"]');
      return ok(t && Object.keys(t).length === 3 && chip && $$(".cmdbar").length === 1,
        `stored=${JSON.stringify(t)} restoreChip=${chip} cmdbar=${$$(".cmdbar").length}`);
    } },
    { id: "A59", name: "Undo brings a hidden toolbar back", run: async () => {
      await click('.eng-head__actions [data-action="toolbars"]', "click the Toolbars chip");
      await setVal('#dialog-root input[data-field="tbView"]', false, "untick View bar");
      await confirm("toolbars dialog → Apply");
      const hidden = $$(".eng-viewbar").length;
      const chip = !!$('.eng-head__actions [data-action="toolbars"]');
      await click('[data-action="undo"]', "click Undo in the command bar");
      return ok(hidden === 0 && chip && $$(".eng-viewbar").length === 1,
        `hidden=${hidden} restoreChipStillVisible=${chip} afterUndo=${$$(".eng-viewbar").length}`);
    } },
    { id: "A65", name: "Nudge variables default to the approved design values", run: async () => {
      const cs = getComputedStyle(document.documentElement);
      const token = (v) => (cs.getPropertyValue(v) || "").trim().toLowerCase();
      const cell = $(".dt tbody td:nth-child(2)"), row = $(".dt tbody tr"), bar = $(".cmdbar");
      const applied = {
        canvas: getComputedStyle(bar).backgroundColor,
        cellPadX: getComputedStyle(cell).paddingLeft,
        rowH: getComputedStyle(row).height,
        radius: num(getComputedStyle(bar).borderRadius),
      };
      const wantPad = num(token("--cubi-cell-pad-x")) + "px";
      const wantRow = num(token("--cubi-row-h")) + "px";
      const wantRadius = num(token("--cubi-radius-md"));
      return ok(token("--cubi-accent-solid") === "#1976d2" && token("--cubi-bg-canvas") === "#f4f6f9" &&
        token("--cubi-bg-surface") === "#ffffff" && token("--cubi-text-primary") === "#101b2d" &&
        wantRadius === 7 && applied.canvas === "rgb(244, 246, 249)" && applied.cellPadX === wantPad &&
        applied.rowH === wantRow && applied.radius <= wantRadius,
        `accent=${token("--cubi-accent-solid")} radius=${token("--cubi-radius-md")} gap=${token("--cubi-gap")} ${JSON.stringify(applied)}`);
    } },
    { id: "A66", name: "Nudge overrides change the render and revert cleanly", run: async () => {
      const root = document.documentElement;
      /* nth-child(2) on purpose: the first cell is the fixed-width select column, whose padding is
         not the table token. The data cells are the ones that must follow --site-space. */
      const cell = () => getComputedStyle($(".dt tbody td:nth-child(2)")).paddingLeft;
      const base = { pad: cell(), canvas: getComputedStyle($(".cmdbar")).backgroundColor };
      root.style.setProperty("--site-space", "2");
      root.style.setProperty("--site-bg", "#ffee00");
      await settle();
      const during = { pad: cell(), canvas: getComputedStyle($(".cmdbar")).backgroundColor };
      root.style.removeProperty("--site-space");
      root.style.removeProperty("--site-bg");
      await settle();
      const after = { pad: cell(), canvas: getComputedStyle($(".cmdbar")).backgroundColor };
      return ok(during.pad !== base.pad && during.canvas !== base.canvas && after.pad === base.pad && after.canvas === base.canvas,
        JSON.stringify({ base, during, after }));
    } },
    { id: "A46", name: "No page errors during the functional pass", run: async () => {
      const errs = load().pageErrors;
      return ok(errs.length === 0, errs.slice(0, 3).join(" | "));
    } },
    { id: "A84", name: "Details edits links in place and shows the logic calculation", run: async () => {
      await resetView();
      await openRel("A240");
      const rows = $$("#details-panel .rel-row").length;
      const adds = $$('#details-panel [data-action="rel-add"]').map((b) => b.dataset.dir + ":" + b.dataset.id);
      const cals = $$("#details-panel .rel-cal").length;
      const heads = $$("#details-panel .rel-table th").map(txt);
      const l = logicNow();
      return ok(rows === 4 && adds.join(",") === "pred:A240,succ:A240" && cals === 4 && heads.some((h) => /lag calendar/i.test(h)) && l && l.id === "A240" && l.tf === 0 && l.critical,
        `rows=${rows} add=${adds.join("/")} lagCalendars=${cals} heads=${heads.join("|")} logic=${JSON.stringify(l)}`);
    } },
    { id: "A85", name: "A predecessor is added from the Details panel and removed again", run: async () => {
      await click('#details-panel [data-action="rel-add"][data-dir="pred"]', "click Add predecessor");
      const fixed = $("#dialog-root input[readonly]") ? $("#dialog-root input[readonly]").value : "";
      const options = $$('#dialog-root select[data-field="from"] option').length;
      await setVal('#dialog-root select[data-field="from"]', "A120", "pick A120 as the predecessor");
      await confirm("add predecessor → Confirm");
      const added = relRow("A120", "A240");
      const es = (logicNow() || {}).es;
      const rows = $$("#details-panel .rel-row").length;
      await click('#details-panel .rel-row[data-from="A120"][data-to="A240"] [data-action="rel-remove"]', "remove the new link");
      const gone = !relRow("A120", "A240");
      const back = (logicNow() || {}).es;
      return ok(fixed === "A240" && options === 16 && !!added && rows === 5 && es === "2027-06-30" && gone && back === "2026-12-21",
        `fixed=${fixed} options=${options} esAfterAdd=${es} rowsAfterAdd=${rows} removed=${gone} esRestored=${back}`);
    } },
    { id: "A86", name: "Lag validation refuses text and out-of-range values and keeps the stored lag", run: async () => {
      const sel = relLagSel("A300", "A240");
      const before = (logicNow() || {}).es;
      await setVal(sel, "abc", "type letters into lag");
      const textToast = toastNow();
      const textValue = $(sel).value;
      await setVal(sel, "400", "type 400 into lag");
      const rangeValue = $(sel).value;
      await setVal(sel, "5", "set a valid lag of 5");
      const afterValid = (logicNow() || {}).es;
      await setVal(sel, "0", "restore lag 0");
      const restored = (logicNow() || {}).es;
      return ok(/whole number/i.test(textToast) && textValue === "0" && rangeValue === "0" && afterValid === "2026-12-28" && restored === before,
        `toast="${textToast}" afterText=${textValue} afterRange=${rangeValue} es@5=${afterValid} esRestored=${restored}`);
    } },
    { id: "A87", name: "A lead is accepted and labelled on the Gantt link", run: async () => {
      await setVal(relLagSel("A300", "A240"), "-3", "set a lead of 3 days");
      const es = (logicNow() || {}).es;
      const title = $$(".gantt-links title").map(txt).find((x) => x.indexOf("A300") === 0 && x.indexOf("A240") !== -1) || "";
      await setVal(relLagSel("A300", "A240"), "0", "restore lag 0");
      return ok(es === "2026-12-16" && title.indexOf("FS-3") !== -1, `es@lead=${es} ganttTitle="${title}"`);
    } },
    { id: "A88", name: "A successor that would close a loop is refused from Details", run: async () => {
      await click('#details-panel [data-action="rel-add"][data-dir="succ"]', "click Add successor");
      await setVal('#dialog-root select[data-field="to"]', "A220", "pick A220 as the successor");
      await confirm("add successor → Confirm");
      const toast = toastNow();
      const open = !!$("#dialog-root .dialog");
      if (open) await click('#dialog-root [data-action="dialog-cancel"]', "close the refused dialog");
      const rows = $$("#details-panel .rel-row").length;
      return ok(/logic loop/i.test(toast) && !open && rows === 4 && !relRow("A240", "A220"),
        `toast="${toast}" dialogOpen=${open} rows=${rows}`);
    } },
    { id: "A89", name: "Changing the type recalculates the CPM block", run: async () => {
      const type = (from, to) => `#details-panel .rel-select[data-from="${from}"][data-to="${to}"]`;
      /* A300→A240 is the binding FS link: as SS it no longer waits for A300's finish, so the early
         start moves from 12-21 (A300 finish + 1) back to 12-09 (the next binding predecessor). */
      const before = logicNow();
      const beforeType = $(type("A300", "A240")) ? $(type("A300", "A240")).value : "gone";
      await setVal(type("A300", "A240"), "SS", "set A300→A240 to SS");
      const ss = logicNow();
      const ssType = $(type("A300", "A240")) ? $(type("A300", "A240")).value : "gone";
      await setVal(type("A300", "A240"), "FS", "restore FS");
      const fs = logicNow();
      return ok(ss && ss.es === "2026-12-09" && ssType === "SS" && fs && fs.es === "2026-12-21" && fs.tf === 0,
        `start es=${before && before.es}/${beforeType} → SS es=${ss && ss.es} type=${ssType} → FS es=${fs && fs.es} tf=${fs && fs.tf}`);
    } },
    { id: "A90", name: "CPM values are internally consistent and name the logic check", run: async () => {
      const l = logicNow();
      const note = txt($("[data-logic-for] .field-hint:last-child"));
      const fields = $$("[data-logic-for] .logic-grid .detail-field").length;
      const consistent = l && l.es <= l.ls && l.ef <= l.lf && l.tf >= 0 && (l.critical ? l.es === l.ls : l.es < l.ls);
      return ok(consistent && fields === 5 && /5 activities/.test(note) && l.verdict.length > 0,
        `es=${l.es} ls=${l.ls} ef=${l.ef} lf=${l.lf} tf=${l.tf} critical=${l.critical} fields=${fields} note="${note.slice(0, 80)}"`);
    } },
    { id: "A91", name: "Grid and Gantt selection drive the same Details panel", run: async () => {
      await click('.gantt__row[data-id="A410"]', "click the A410 Gantt row");
      const fromGantt = (logicNow() || {}).id;
      const gridRow = $(".row-activity.is-selected") ? $(".row-activity.is-selected").dataset.id : "";
      await click('.row-activity[data-id="A220"]', "click the A220 grid row");
      const fromGrid = (logicNow() || {}).id;
      return ok(fromGantt === "A410" && gridRow === "A410" && fromGrid === "A220",
        `gantt→${fromGantt} gridRow=${gridRow} grid→${fromGrid}`);
    } },
    { id: "A93", name: "The lag calendar changes the dates the logic allows", run: async () => {
      await openRel("A240");
      const sel = relLagSel("A300", "A240");
      const calSel = '#details-panel .rel-cal[data-from="A300"][data-to="A240"]';
      await setVal(sel, "4", "set a 4-day lag on the binding link");
      const project = (logicNow() || {}).es;
      await setVal(calSel, "24h", "switch that lag to the 24-hour calendar");
      const hours = (logicNow() || {}).es;
      await setVal(calSel, "project", "restore the project calendar");
      await setVal(sel, "0", "restore lag 0");
      const restored = (logicNow() || {}).es;
      /* 5 working days from Fri 12-18 reach Fri 12-25; 5 calendar days from the same finish reach
         Wed 12-23, so the two calendars must not produce the same date. */
      return ok(project === "2026-12-25" && hours === "2026-12-23" && restored === "2026-12-21",
        `project-cal=${project} 24h-cal=${hours} restored=${restored}`);
    } },
    { id: "A94", name: "An activity is added to the project from the command bar", run: async () => {
      await resetView();
      const before = actIds().length, barsBefore = bars().length;
      await click('[data-action="add-activity"]', "click Add activity");
      await setVal('#dialog-root [data-field="name"]', "Platform screen doors", "name the new activity");
      await setVal('#dialog-root [data-field="duration"]', "5", "duration 5 days");
      await setVal('#dialog-root [data-field="start"]', "2026-11-20", "start 2026-11-20");
      await setVal('#dialog-root [data-field="node"]', "W6", "WBS element SY-600");
      await confirm("add activity → Save");
      const ids = actIds();
      const row = $('.row-activity[data-id="A620"]');
      const cells = row ? $$("td", row).map(txt) : [];
      await click('[data-action="add-activity"]', "click Add activity for the duplicate test");
      await setVal('#dialog-root [data-field="id"]', "A620", "reuse the existing ID A620");
      await setVal('#dialog-root [data-field="name"]', "Duplicate", "name the duplicate");
      await confirm("add activity → Save (expected refusal)");
      const dupToast = toastNow();
      const still = actIds().length;
      return ok(before === 17 && ids.length === 18 && !!row && bars().length === barsBefore + 1 && cells.join(" ").indexOf("26 Nov") !== -1 && /already exists/i.test(dupToast) && still === 18,
        `before=${before} after=${ids.length} bars=${barsBefore}→${bars().length} row="${cells.slice(0, 6).join("|").slice(0, 90)}" dupToast="${dupToast}" still=${still}`);
    } },
    { id: "A95", name: "Activity duration, start, finish, percent and type are edited in Details", run: async () => {
      await click('.row-activity[data-id="A620"] [data-action="open-details"]', "open the new activity's details");
      const dur = '#details-panel [data-action="edit-activity"][data-field="duration"]';
      const fin = '#details-panel [data-action="edit-activity"][data-field="finish"]';
      const sta = '#details-panel [data-action="edit-activity"][data-field="start"]';
      await setVal(dur, "3", "duration → 3");
      const finish3 = $(fin).value;
      await setVal(sta, "2026-12-01", "start → 2026-12-01");
      await setVal('#details-panel [data-action="edit-activity"][data-field="pct"]', "50", "percent complete → 50");
      const status = txt($("#details-panel .badge"));
      const rowPct = txt($('.row-activity[data-id="A620"] .pct-cell'));
      await setVal(dur, "abc", "type letters into duration");
      const badToast = toastNow();
      const restored = $(dur).value;
      await setVal('#details-panel [data-action="edit-activity"][data-field="kind"]', "milestone", "type → milestone");
      const zero = $(dur).value;
      await setVal('#details-panel [data-action="edit-activity"][data-field="kind"]', "task", "type → task");
      await setVal(fin, "2026-12-31", "finish → 2026-12-31");
      const durFromFinish = $(dur).value;
      const rowCells = txt($('.row-activity[data-id="A620"]'));
      await setVal(fin, "2026-11-01", "finish before start (expected refusal)");
      const finToast = toastNow();
      const finKept = $(fin).value;
      const startKept = $(sta).value;
      return ok(finish3 === "2026-11-24" && /Active/.test(status) && rowPct.indexOf("50") !== -1 && /whole number/.test(badToast) && restored === "3" && zero === "0"
          && durFromFinish === "23" && /31 Dec/.test(rowCells) && /earlier than start/i.test(finToast) && finKept === "2026-12-31" && startKept === "2026-12-01",
        `finish@3=${finish3} status=${status} rowPct=${rowPct} bad="${badToast.slice(0, 50)}" restored=${restored} milestoneDuration=${zero} durFromFinish=${durFromFinish} grid="${rowCells.slice(0, 60)}" badFinish="${finToast.slice(0, 50)}" kept=${finKept}/${startKept}`);
    } },
    { id: "A96", name: "Delete, undo and redo work on project data", run: async () => {
      const start = actIds().length;
      await contextMenu('.row-activity[data-id="A620"]', "right-click the new activity");
      await click($$(".menu__item").find((b) => /Delete activity/.test(txt(b))), "choose Delete activity");
      const confirmOpen = !!$("#dialog-root .dialog");
      await confirm("delete activity → Delete");
      const afterDelete = actIds().length;
      await click('[data-action="undo"]', "click Undo in the command bar");
      const afterUndo = actIds().length;
      await click('[data-action="redo"]', "click Redo in the command bar");
      const afterRedo = actIds().length;
      await click('[data-action="undo"]', "click Undo again to bring it back");
      await contextMenu('.row-activity[data-id="A620"]', "right-click the restored activity");
      await click($$(".menu__item").find((b) => /Delete activity/.test(txt(b))), "delete it for good");
      await confirm("delete activity → Delete");
      const final = actIds().length;
      return ok(start === 18 && confirmOpen && afterDelete === 17 && afterUndo === 18 && afterRedo === 17 && final === 17 && !$('.row-activity[data-id="A620"]'),
        `start=${start} confirm=${confirmOpen} delete=${afterDelete} undo=${afterUndo} redo=${afterRedo} final=${final}`);
    } },
    /* Package 5 — Activities / WBS. Help p.128-131 (add, edit and delete a WBS element) and p.202
       (change an activity's WBS assignment) describe element authoring as ordinary project work, so the
       prototype does it in the same session as the activity edits above: the element added here is the one
       edited in A99, given an activity in A100 and deleted in A101, which leaves the shipped 19-element
       hierarchy behind for the checks that follow. */
    { id: "A98", name: "A subordinate WBS element is added from the element's shortcut menu", run: async () => {
      await go("#/engineering/activities");
      await resetView();
      await click('[data-action="expand-all"]', "click Expand all");
      const before = $$(".row-wbs").length;
      const barsBefore = bars().length;
      await contextMenu('.row-wbs[data-node="W6"]', "right-click the SY-600 element row");
      await click($$(".menu__item").find((b) => /Add subordinate element/.test(txt(b))), "choose Add subordinate element");
      const codeDefault = txt(dlg('[data-field="code"]')) || dlg('[data-field="code"]').value;
      const parentDefault = dlg('[data-field="parent"]').value;
      await setVal('#dialog-root [data-field="name"]', "Platform works", "name the element");
      await setVal('#dialog-root [data-field="code"]', "SY-610", "give it a code the WBS already uses");
      await confirm("add element → Save (expected refusal)");
      const dupToast = toastNow();
      const refused = $$(".row-wbs").length;
      await contextMenu('.row-wbs[data-node="W6"]', "right-click the SY-600 element row again");
      await click($$(".menu__item").find((b) => /Add subordinate element/.test(txt(b))), "choose Add subordinate element again");
      await setVal('#dialog-root [data-field="name"]', "Platform works", "name the element");
      await confirm("add element → Save");
      const addedToast = toastNow();
      const row = $$(".row-wbs").find((r) => txt($(".pkg-code", r)) === codeDefault);
      const id = row ? row.dataset.node : "";
      probe.wbsId = id; probe.wbsCode = codeDefault; probe.wbsBefore = before; probe.wbsBars = barsBefore;
      const cells = row ? txt(row) : "";
      const level = row ? (row.className.match(/wbs-level-(\d)/) || [])[1] : "";
      const order = $$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "");
      const afterParent = id && order.indexOf(id) > order.indexOf("W6");
      const undoable = !!$('[data-action="undo"]');
      return ok(before === 19 && codeDefault === "SY-630" && parentDefault === "W6" && /already used/i.test(dupToast)
          && refused === before && !!row && /Platform works/.test(cells) && level === "1" && afterParent
          && /added to this session/i.test(addedToast) && $$(".row-wbs").length === 20 && undoable,
        `before=${before} code=${codeDefault} parent=${parentDefault} dup="${dupToast.slice(0, 44)}" refused=${refused} after=${$$(".row-wbs").length} id=${id} level=${level} underParent=${afterParent} toast="${addedToast.slice(0, 40)}" bars=${barsBefore}→${bars().length}`);
    } },
    { id: "A99", name: "A WBS element is renamed, recoded and moved under another element", run: async () => {
      await click('[data-action="expand-all"]', "click Expand all");
      const id = probe.wbsId || "W7";
      const code = probe.wbsCode || "SY-630";
      const row = $$(".row-wbs").find((r) => (r.dataset.node || "") === id);
      const levelBefore = row ? (row.className.match(/wbs-level-(\d)/) || [])[1] : "";
      await contextMenu(`.row-wbs[data-node="${id}"]`, `right-click the ${code} element row`);
      await click($$(".menu__item").find((b) => /Edit WBS element/.test(txt(b))), "choose Edit WBS element");
      await setVal('#dialog-root [data-field="name"]', "Platform and signalling works", "rename the element");
      await setVal('#dialog-root [data-field="code"]', "SY-640", "recode it as SY-640");
      await setVal('#dialog-root [data-field="parent"]', "W6-1", "move it under SY-610");
      await confirm("edit element → Save");
      const savedToast = toastNow();
      const moved = $$(".row-wbs").find((r) => txt($(".pkg-code", r)) === "SY-640");
      const levelAfter = moved ? (moved.className.match(/wbs-level-(\d)/) || [])[1] : "";
      const oldCodeGone = !$$(".row-wbs").some((r) => txt($(".pkg-code", r)) === code);
      probe.wbsCode = "SY-640";
      // The reference refuses an element moved under one of its own descendants.
      await contextMenu('.row-wbs[data-node="W6"]', "right-click the SY-600 element row");
      await click($$(".menu__item").find((b) => /Edit WBS element/.test(txt(b))), "choose Edit WBS element for SY-600");
      await setVal('#dialog-root [data-field="parent"]', id, "put SY-600 under its own subordinate");
      await confirm("edit element → Save (expected refusal)");
      const cycleToast = toastNow();
      const stillTop = ($('.row-wbs[data-node="W6"]') ? ( $('.row-wbs[data-node="W6"]').className.match(/wbs-level-(\d)/) || [])[1] : "");
      return ok(!!row && levelBefore === "1" && !!moved && /Platform and signalling works/.test(txt(moved))
          && oldCodeGone && Number(levelAfter) === Number(levelBefore) + 1 && /updated/i.test(savedToast)
          && /under itself/i.test(cycleToast) && stillTop === "0" && $$(".row-wbs").length === 20,
        `id=${id} level=${levelBefore}→${levelAfter} renamed=${!!moved} oldCodeGone=${oldCodeGone} saved="${savedToast.slice(0, 34)}" cycle="${cycleToast.slice(0, 44)}" topLevel=${stillTop} rows=${$$(".row-wbs").length}`);
    } },
    { id: "A100", name: "An activity's WBS assignment is changed and the roll-ups follow it", run: async () => {
      await click('[data-action="expand-all"]', "click Expand all");
      const id = probe.wbsId || "W7";
      const code = probe.wbsCode || "SY-640";
      const wbsCell = (node) => { const r = $$(".row-wbs").find((x) => (x.dataset.node || "") === node); const b = r ? $(".badge--outline", r) : null; return b ? (txt(b).match(/^([\d.,\u06f0-\u06f9]+)/) || [])[1] || "" : ""; };
      const srcBefore = wbsCell("W1-2");
      await click('.row-activity[data-id="A120"] [data-action="open-details"]', "open A120 details");
      const nodeSel = '#details-panel [data-action="edit-activity"][data-field="node"]';
      const from = $(nodeSel).value;
      await setVal(nodeSel, id, `WBS element → ${code}`);
      const to = $(nodeSel).value;
      const srcAfter = wbsCell("W1-2");
      const dstAfter = wbsCell(id);
      const top = wbsCell("W6");
      const order = $$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "");
      const movedInDom = order.indexOf("A120") > order.indexOf(id) && order.indexOf(id) > order.indexOf("W6-1");
      const still17 = actIds().length === 17;
      await click('#details-panel [data-action="toggle-details"]', "close details");
      return ok(from === "W1-2" && to === id && srcBefore !== "0" && srcAfter === "0" && dstAfter === "1"
          && Number(top) >= 1 && movedInDom && still17 && $$(".row-wbs").length === 20,
        `from=${from} to=${to} PM-120=${srcBefore}→${srcAfter} ${code}=${dstAfter} SY-600=${top} rowOrder=${movedInDom} activities=${actIds().length} wbsRows=${$$(".row-wbs").length}`);
    } },
    { id: "A101", name: "A WBS element deletes only when empty, and Undo restores the hierarchy", run: async () => {
      await click('[data-action="expand-all"]', "click Expand all");
      const id = probe.wbsId || "W7";
      const start = $$(".row-wbs").length;
      await contextMenu('.row-wbs[data-node="W6"]', "right-click SY-600, which has subordinates");
      await click($$(".menu__item").find((b) => /Delete WBS element/.test(txt(b))), "choose Delete WBS element");
      const kidToast = toastNow();
      const kidDialog = !!$("#dialog-root .dialog");
      if (kidDialog) await cancel();
      const afterKid = $$(".row-wbs").length;
      await contextMenu(`.row-wbs[data-node="${id}"]`, "right-click the new element, which has an activity");
      await click($$(".menu__item").find((b) => /Delete WBS element/.test(txt(b))), "choose Delete WBS element");
      const actToast = toastNow();
      const actDialog = !!$("#dialog-root .dialog");
      if (actDialog) await cancel();
      await click('.row-activity[data-id="A120"] [data-action="open-details"]', "open A120 details");
      await setVal('#details-panel [data-action="edit-activity"][data-field="node"]', "W1-2", "move A120 back to PM-120");
      await click('#details-panel [data-action="toggle-details"]', "close details");
      await contextMenu(`.row-wbs[data-node="${id}"]`, "right-click the now-empty element");
      await click($$(".menu__item").find((b) => /Delete WBS element/.test(txt(b))), "choose Delete WBS element");
      const confirmOpen = !!$("#dialog-root .dialog");
      const delToast = (await confirm("delete element → Delete"), toastNow());
      const deleted = $$(".row-wbs").length;
      const gone = !$$(".row-wbs").some((r) => (r.dataset.node || "") === id);
      await click('[data-action="undo"]', "click Undo in the command bar");
      const undone = $$(".row-wbs").length;
      const back = $$(".row-wbs").some((r) => (r.dataset.node || "") === id);
      await click('[data-action="redo"]', "click Redo in the command bar");
      const redone = $$(".row-wbs").length;
      const wbsCountOf = (node) => { const r = $$(".row-wbs").find((x) => (x.dataset.node || "") === node); const b = r ? $(".badge--outline", r) : null; return b ? (txt(b).match(/^([\d.,\u06f0-\u06f9]+)/) || [])[1] || "" : ""; };
      const home = wbsCountOf("W1-2");
      return ok(start === 20 && /subordinate element/i.test(kidToast) && !kidDialog && afterKid === 20
          && /assigned activity/i.test(actToast) && !actDialog && confirmOpen && /deleted from this session/i.test(delToast)
          && deleted === 19 && gone && undone === 20 && back && redone === 19 && home === "1" && actIds().length === 17,
        `start=${start} kids="${kidToast.slice(0, 44)}" dialog=${kidDialog} acts="${actToast.slice(0, 44)}" confirm=${confirmOpen} deleted=${deleted} undo=${undone} redo=${redone} PM-120=${home} activities=${actIds().length}`);
    } },
    { id: "A102", name: "Copy and paste duplicates an activity in the Activity Table", run: async () => {
      await resetView();
      const start = actIds().length;
      await selectRow("A300", "click row A300");
      await contextMenu('.row-activity[data-id="A300"]', "right-click activity A300");
      await click($$(".menu__item").find((b) => txt(b) === "Copy"), "choose Copy on the activity row");
      const copyToast = toastNow();
      const pastedCell = $(`#dialog-root [data-action="dialog-confirm"]`);
      await selectRow("A310", "click the target row A310");
      await contextMenu('.row-activity[data-id="A310"]', "right-click the target activity A310");
      await click($$(".menu__item").find((b) => txt(b) === "Paste"), "choose Paste on the target row");
      const body = txt($("#dialog-root .dialog__body"));
      await confirm("paste activities → Paste");
      const ids = actIds();
      const newId = ids.find((x) => !["A100", "A110", "A120", "A200", "A210", "A220", "A230", "A240", "A300", "A310", "A400", "A410", "A500", "A510", "A520", "A600", "A610"].includes(x)) || "";
      const dupName = txt($(`.row-activity[data-id="${newId}"] .act-name`)) || txt($(`.row-activity[data-id="${newId}"]`));
      const order = $$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "");
      const underTarget = order.indexOf(newId) > order.indexOf("W3-2");
      const toastAfter = toastNow();
      await click('[data-action="undo"]', "click Undo to remove the duplicate");
      const afterUndo = actIds().length;
      return ok(start === 17 && /activity row\(s\) copied/i.test(copyToast) && /new activities under the target/i.test(body)
          && ids.length === 18 && !!newId && underTarget && /duplicated in this session/i.test(toastAfter) && afterUndo === 17,
        `start=${start} copy="${copyToast.slice(0, 40)}" dialog="${body.slice(0, 60)}" new=${newId} rows=${ids.length} underPR-320=${underTarget} done="${toastAfter.slice(0, 40)}" undo=${afterUndo} name="${dupName.slice(0, 30)}"`);
    } },
    { id: "A103", name: "Cut and paste moves activities to another WBS element", run: async () => {
      await resetView();
      const count = actIds().length;
      const wbsCountOf = (node) => { const r = $$(".row-wbs").find((x) => (x.dataset.node || "") === node); const b = r ? $(".badge--outline", r) : null; return b ? (txt(b).match(/^([\d.,\u06f0-\u06f9]+)/) || [])[1] || "" : ""; };
      await selectRow("A300", "click row A300");
      await contextMenu('.row-activity[data-id="A300"]', "right-click activity A300");
      await click($$(".menu__item").find((b) => txt(b) === "Cut"), "choose Cut on the activity row");
      const cutToast = toastNow();
      const marked = !!$('.row-activity[data-id="A300"].is-cut');
      await selectRow("A310", "click the target row A310");
      await contextMenu('.row-activity[data-id="A310"]', "right-click the target activity A310");
      await click($$(".menu__item").find((b) => txt(b) === "Paste"), "choose Paste on the target row");
      const body = txt($("#dialog-root .dialog__body"));
      await confirm("paste activities → Paste");
      const after = actIds().length;
      const order = $$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "");
      const movedUnder = order.indexOf("A300") > order.indexOf("W3-2");
      const srcCount = wbsCountOf("W3-1");
      const dstCount = wbsCountOf("W3-2");
      const moveToast = toastNow();
      await click('[data-action="undo"]', "click Undo to move it back");
      const backUnder = ($$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "").indexOf("A300")) > ($$(".dt tbody tr").map((r) => r.dataset.node || r.dataset.id || "").indexOf("W3-1"));
      const restored = wbsCountOf("W3-1");
      return ok(count === 17 && /activity row\(s\) cut/i.test(cutToast) && marked && /came from Cut/i.test(body) && after === 17
          && movedUnder && srcCount === "0" && dstCount === "2" && /moved to PR-320/i.test(moveToast) && backUnder && restored === "1",
        `rows=${count}→${after} cut="${cutToast.slice(0, 34)}" marked=${marked} dialog="${body.slice(0, 52)}" underPR-320=${movedUnder} PR-310=${srcCount} PR-320=${dstCount} done="${moveToast.slice(0, 40)}" undoBack=${backUnder} PR-310afterUndo=${restored}`);
    } },
    { id: "A104", name: "The Calendars window reads one model: scopes, working days, inherited exceptions and assignments", run: async () => {
      await resetView();
      await go("#/engineering/calendars");
      const st = () => { const c = $("[data-cal-stats]"); return c ? c.dataset : {}; };
      const selRow = () => ($(".cal-row[data-selected]") || {}).dataset || {};
      const listIds = () => $$(".cal-row").map((r) => r.dataset.id).join(",");
      const toMonth = async (want) => {
        let guard = 0;
        while (st().month !== want && guard++ < 14) await click(`[data-action="cal-month"][data-dir="${st().month > want ? -1 : 1}"]`, `step the grid to ${want}`);
      };
      /* Project scope: the shipped 5-day calendar, 21 working days in Nov 2026, 8 h/day and 40 h in
         the data-date week (Mon 16 – Fri 20 Nov), assigned to every activity in the demo. */
      await click('[data-action="cal-scope"][data-scope="project"]', "choose the Project scope tab");
      await toMonth("2026-11");
      const p = st();
      const impactNote = $("[data-cal-impact]");
      const proj = { rows: listIds(), sel: selRow().id, scope: p.calScope, month: p.month, workdays: Number(p.monthWorkdays), hours: Number(p.monthHours), day: Number(p.hoursDay), week: Number(p.hoursWeek), base: p.base, exceptions: Number(p.exceptions), assigned: (p.assignments || "").split(",").filter(Boolean).length, impact: Number(p.impact) };
      const satCell = $('.cal-cell[data-date="2026-11-21"]');
      /* Global scope: its own holidays are the two dated exceptions, and nothing is assigned to it. */
      await click('[data-action="cal-scope"][data-scope="global"]', "choose the Global scope tab");
      const g = st();
      const glob = { rows: listIds(), sel: selRow().id, base: p.base, exceptions: Number(g.exceptions), inherited: Number(g.exceptionsInherited), assigned: (g.assignments || "").split(",").filter(Boolean).length };
      /* A project calendar that inherits the global calendar: own + inherited exceptions, and the
         inherited holiday moves the December working days (23 weekdays − 24 Dec own − 25 Dec inherited). */
      await click('[data-action="cal-scope"][data-scope="project"]', "choose the Project scope tab again");
      await click('.cal-row[data-id="CAL-P-3"]', "select the calendar that inherits the global holidays");
      const w = st();
      const inh = { sel: selRow().id, scope: w.calScope, base: w.base, exceptions: Number(w.exceptions), inherited: Number(w.exceptionsInherited), workweek: w.workweek, assigned: (w.assignments || "").split(",").filter(Boolean).length };
      await toMonth("2026-12");
      const d = st();
      const xmas = $('.cal-cell[data-date="2026-12-25"]');
      const own = $('.cal-cell[data-date="2026-12-24"]');
      /* Assignments are a real link: the id in the assignments table selects that activity in the grid. */
      await click('.cal-row[data-id="CAL-P-1"]', "select the default project calendar");
      const back = st();
      const target = (back.assignments || "").split(",").filter(Boolean)[0] || "";
      await click(`[data-action="cal-goto-activity"][data-id="${target}"]`, "open an assigned activity from the calendar");
      const jumped = location.hash === "#/engineering/activities" && !!$(`.row-activity[data-id="${target}"][aria-selected="true"]`);
      await go("#/engineering/calendars");
      return ok(proj.rows === "CAL-P-1,CAL-P-2,CAL-P-3" && proj.sel === "CAL-P-1" && proj.scope === "project"
          && proj.month === "2026-11" && proj.workdays === 21 && proj.hours === 168 && proj.day === 8 && proj.week === 40
          && proj.base === "" && proj.exceptions === 0 && proj.assigned === 17
          /* The shipped plan stores five finishes on calendar days, so the calendar itself reports them
             as an impact instead of silently rewriting the plan. */
          && proj.impact === 5 && impactNote && Number(impactNote.dataset.calImpact) === 5
          && impactNote.dataset.calImpactIds === "A220,A230,A300,A310,A410"
          && satCell && satCell.dataset.work === "false" && satCell.dataset.source === "workweek"
          && glob.sel === "CAL-G-1" && glob.exceptions === 2 && glob.inherited === 0 && glob.assigned === 0
          && inh.sel === "CAL-P-3" && inh.scope === "project" && inh.base === "CAL-G-1" && inh.exceptions === 3 && inh.inherited === 2 && inh.workweek === "0111110"
          && Number(d.monthWorkdays) === 21 && xmas && xmas.dataset.work === "false" && xmas.dataset.source === "exception"
          && own && own.dataset.work === "false" && (back.assignments || "").split(",").filter(Boolean).length === 17 && !!target && jumped,
        `project=${JSON.stringify(proj)} sat=${satCell && satCell.dataset.work}/${satCell && satCell.dataset.source} global=${JSON.stringify(glob)} inherit=${JSON.stringify(inh)} decWorkdays=${d.monthWorkdays} dec25=${xmas && xmas.dataset.work}/${xmas && xmas.dataset.source} dec24=${own && own.dataset.work} backAssigned=${(back.assignments || "").split(",").filter(Boolean).length} goto=${target}:${jumped}`);
    } },
    { id: "A105", name: "A project calendar is created, edited and deleted for real, and Undo returns the shipped list", run: async () => {
      await resetView();
      await go("#/engineering/calendars");
      const st = () => { const c = $("[data-cal-stats]"); return c ? c.dataset : {}; };
      const ids = () => $$(".cal-row").map((r) => r.dataset.id).join(",");
      const open = () => !!$("#dialog-root .dialog");
      await click('[data-action="cal-scope"][data-scope="project"]', "choose the Project scope tab");
      let guard = 0;
      while (st().month !== "2026-11" && guard++ < 14) await click(`[data-action="cal-month"][data-dir="${st().month > "2026-11" ? -1 : 1}"]`, "step the grid back to November");
      const before = ids();
      await click('[data-action="cal-add"]', "click Add on the Calendars toolbar");
      await setVal('#dialog-root [data-field="calName"]', "", "leave the name empty");
      await confirm("new calendar → Save with no name");
      const nameBlocked = open() && /calendar name/i.test(toastNow()) && ids() === before;
      await setVal('#dialog-root [data-field="calName"]', "5-Day Workweek (demo)", "reuse a name that already exists in this scope");
      await confirm("new calendar → Save a duplicate name");
      const dupBlocked = open() && /already exists/i.test(toastNow()) && ids() === before;
      await setVal('#dialog-root [data-field="calName"]', "QA Bench Calendar", "give the calendar a new name");
      await confirm("new calendar → Save");
      const added = ids();
      const created = st();
      /* Modify: Saturday becomes a working day and the day changes to 10 h, both read back from the
         page rather than from a sentence — the month count and the hours column follow the model. */
      await click('[data-action="cal-modify"][data-id="CAL-P-4"]', "click Modify on the new calendar row");
      await click('#dialog-root [data-action="cal-draft-day"][data-dow="6"]', "switch Saturday on in the workweek editor");
      await setVal('#dialog-root [data-field="calHours"]', "25", "enter an out-of-range hours per day");
      await confirm("modify calendar → Save with 25 hours");
      const hoursBlocked = open() && /between 0 and 24/i.test(toastNow());
      await setVal('#dialog-root [data-field="calHours"]', "10", "set 10 hours per day");
      await confirm("modify calendar → Save");
      const edited = st();
      /* Delete: the calendar has no assignments yet, so the dialog only confirms the removal. */
      await click('[data-action="cal-delete"][data-id="CAL-P-4"]', "click Delete on the new calendar row");
      const delBody = txt($("#dialog-root .dialog__body"));
      await confirm("delete calendar → Delete");
      const deleted = ids();
      await click('[data-action="undo"]', "undo the delete");
      const undoneDelete = ids();
      await click('[data-action="undo"]', "undo the edit");
      await click('[data-action="undo"]', "undo the add");
      const undoneAll = ids();
      await go("#/engineering/calendars");
      return ok(before === "CAL-P-1,CAL-P-2,CAL-P-3" && nameBlocked && dupBlocked
          && added === "CAL-P-1,CAL-P-2,CAL-P-3,CAL-P-4" && created.calId === "CAL-P-4" && created.calScope === "project"
          && created.workweek === "0111110" && Number(created.monthWorkdays) === 21 && Number(created.hoursDay) === 8 && (created.assignments || "").split(",").filter(Boolean).length === 0
          && hoursBlocked && edited.workweek === "0111111" && Number(edited.hoursDay) === 10 && Number(edited.monthWorkdays) === 25
          && /0/.test(delBody) && deleted === before && undoneDelete === added && undoneAll === before,
        `before=${before} nameBlocked=${nameBlocked} dupBlocked=${dupBlocked} added=${added} created=${created.calId}/${created.workweek}/${created.monthWorkdays}h/${created.hoursDay} hoursBlocked=${hoursBlocked} edited=${edited.workweek}/${edited.hoursDay}/${edited.monthWorkdays} delete="${delBody.slice(0, 46)}" deleted=${deleted} undoDelete=${undoneDelete} undoAll=${undoneAll}`);
    } },
    { id: "A106", name: "Assigning a calendar to an activity recomputes its finish on that calendar", run: async () => {
      await resetView();
      await selectRow("A240", "click row A240");
      await click('.row-activity[data-id="A240"] [data-action="open-details"]', "open A240 details");
      await click('#details-panel [data-action="detail-tab"][data-tab="calendar"]', "click the Calendar tab");
      const read = () => { const c = $("[data-cal-assigned]"); return c ? c.dataset : {}; };
      const first = read();
      const sel = $('#details-panel [data-action="cal-assign-activity"]');
      const options = $$("option", sel).map((o) => o.value).join(",");
      await setVal('#details-panel [data-action="cal-assign-activity"]', "CAL-P-2", "assign the 7-day site calendar to A240");
      const seven = read();
      const assignToast = toastNow();
      await click('[data-action="undo"]', "undo the assignment");
      const back = read();
      return ok(first.calAssigned === "CAL-P-1" && first.calFinish === "2027-03-05" && first.calSource === "activity"
          && /CAL-P-2/.test(options) && seven.calAssigned === "CAL-P-2" && seven.calWorkdays === "7" && seven.calHours === "11"
          && seven.calFinish === "2027-02-19" && seven.calStart === "2027-01-11" && /A240/.test(assignToast)
          && back.calAssigned === "CAL-P-1" && back.calFinish === "2027-03-05",
        `first=${first.calAssigned}:${first.calFinish} options=${options} seven=${seven.calAssigned}:${seven.calFinish} wd=${seven.calWorkdays} h=${seven.calHours} toast="${assignToast.slice(0, 46)}" undo=${back.calAssigned}:${back.calFinish}`);
    } },
    { id: "A107", name: "Deleting a calendar moves its assignments to the calendar you select", run: async () => {
      const st = () => { const c = $("[data-cal-stats]"); return c ? c.dataset : {}; };
      await resetView();
      await selectRow("A240", "click row A240");
      await click('.row-activity[data-id="A240"] [data-action="open-details"]', "open A240 details");
      await click('#details-panel [data-action="detail-tab"][data-tab="calendar"]', "click the Calendar tab");
      await setVal('#details-panel [data-action="cal-assign-activity"]', "CAL-P-2", "assign the 7-day site calendar to A240");
      const assigned = ($("[data-cal-assigned]") || {}).dataset || {};
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="project"]', "choose the Project scope tab");
      await click('.cal-row[data-id="CAL-P-2"]', "select the 7-day site calendar");
      const before = $$(".cal-row").map((r) => r.dataset.id).join(",");
      await click('[data-action="cal-delete"][data-id="CAL-P-2"]', "click Delete on the assigned calendar");
      const body = txt($("#dialog-root .dialog__body"));
      const move = $('#dialog-root [data-field="calMoveTo"]');
      const options = move ? $$("option", move).map((o) => o.value).join(",") : "";
      if (move) await setVal('#dialog-root [data-field="calMoveTo"]', "CAL-P-1", "move the assignments to the default project calendar");
      await confirm("delete calendar → Delete");
      const after = $$(".cal-row").map((r) => r.dataset.id).join(",");
      const toastText = toastNow();
      await go("#/engineering/activities");
      await selectRow("A240", "click row A240");
      await click('.row-activity[data-id="A240"] [data-action="open-details"]', "open A240 details");
      await click('#details-panel [data-action="detail-tab"][data-tab="calendar"]', "click the Calendar tab");
      const moved = ($("[data-cal-assigned]") || {}).dataset || {};
      await click('[data-action="undo"]', "undo the delete");
      await click('[data-action="undo"]', "undo the assignment too, so the session leaves A240 as shipped");
      await go("#/engineering/calendars");
      const restored = $$(".cal-row").map((r) => r.dataset.id).join(",");
      await click('.cal-row[data-id="CAL-P-1"]', "select the default project calendar again");
      const restats = st();
      return ok(assigned.calAssigned === "CAL-P-2" && before === "CAL-P-1,CAL-P-2,CAL-P-3"
          && /1 activities/.test(body) && options.split(",").includes("CAL-P-1")
          && after === "CAL-P-1,CAL-P-3" && /moved to/i.test(toastText)
          && moved.calAssigned === "CAL-P-1" && moved.calFinish === "2027-03-05" && restored === before
          && (restats.assignments || "").split(",").filter(Boolean).length === 17,
        `assigned=${assigned.calAssigned} body="${body.slice(0, 60)}" options=${options} after=${after} toast="${toastText.slice(0, 60)}" moved=${moved.calAssigned}:${moved.calFinish} restored=${restored} defaultAssigned=${(restats.assignments || "").split(",").filter(Boolean).length}`);
    } },
    { id: "A109", name: "The Resources window reads one model: pool rows, hierarchy, roll-ups, capacity and the resource calendar", run: async () => {
      await resetView();
      await go("#/engineering/resources");
      const ids = () => $$(".res-row").map((r) => r.dataset.id).join(",");
      const depth = (id) => { const r = $(`.res-row[data-id="${id}"]`); return r ? r.dataset.depth : ""; };
      const panel = () => { const p = $("[data-res-panel]"); return p ? p.dataset : {}; };
      const stats = () => { const s = $("[data-res-window-stats]"); return s ? s.dataset : {}; };
      await click('[data-action="res-mode"][data-mode="hierarchy"]', "choose the hierarchy view");
      await setVal('[data-field="resFilter"]', "", "clear the pool filter");
      const hier = ids();
      const dCiv = depth("RES-CIV"), dPile = depth("RES-PILE");
      await click('.res-row[data-id="RES-PILE"]', "select the piling crew");
      const pile = panel();
      await click('[data-action="res-tab"][data-tab="prices"]', "open the Units & Prices tab");
      const pileMonth = stats();
      await click('[data-action="res-gran"][data-gran="week"]', "switch the curve to weekly buckets");
      const pileWeek = stats();
      await click('[data-action="res-gran"][data-gran="month"]', "switch the curve back to months");
      const chart = !!$("[data-res-chart]");
      await click('[data-action="res-tab"][data-tab="roles"]', "open the Roles tab");
      const pileRoles = $$("[data-res-role]").map((r) => r.dataset.resRole).join(",");
      await click('[data-action="res-tab"][data-tab="details"]', "back to the Details tab");
      const pileLinks = $$('[data-action="res-goto-activity"]').length;
      /* Over-allocation is detection only: the rig exceeds Max Units/Time in one month bucket. */
      await click('.res-row[data-id="RES-RIG"]', "select the rig that is over-allocated");
      const rig = panel();
      await click('[data-action="res-tab"][data-tab="prices"]', "open its Units & Prices tab");
      const rigStats = stats();
      await click('[data-action="res-tab"][data-tab="details"]', "back to the Details tab");
      /* A node rolls up the rows of everything under it (p.171–172). */
      await click('.res-row[data-id="RES-CIV"]', "select the Civil Works node");
      const node = panel();
      /* Material resources carry a unit of measure and no time capacity (p.170–171). */
      await click('.res-row[data-id="RES-CONC"]', "select the concrete material");
      const conc = panel();
      /* A resource calendar changes availability, and the pool row shows which one applies. */
      await click('.res-row[data-id="RES-ENG"]', "select the engineering crew on its own calendar");
      const eng = panel();
      /* p.177 — the comment is stored on the resource, not in the box: it is read back after a tab
         switch and Undo puts the shipped note back. */
      await click('[data-action="res-tab"][data-tab="notes"]', "open the Notes tab");
      const noteWas = $("[data-field=\"resNote\"]")?.value;
      await setVal('[data-field="resNote"]', "QA note from the acceptance run", "type a comment on the resource");
      const noteToast = toastNow();
      await click('[data-action="res-tab"][data-tab="details"]', "switch to Details");
      await click('[data-action="res-tab"][data-tab="notes"]', "and back to Notes");
      const noteStored = $("[data-field=\"resNote\"]")?.value;
      await click('[data-action="undo"]', "undo the comment so the pool is as shipped");
      const noteUndone = $("[data-field=\"resNote\"]")?.value;
      await click('[data-action="res-tab"][data-tab="details"]', "back to the Details tab");
      /* List view flattens the same 14 rows; the filter narrows them without changing the numbers. */
      await click('[data-action="res-mode"][data-mode="list"]', "choose the list view");
      const listIds = ids();
      const listDepth = $$(".res-row").map((r) => r.dataset.depth).join(",");
      await click('[data-action="res-mode"][data-mode="hierarchy"]', "back to hierarchy");
      await setVal('[data-field="resFilter"]', "crane", "filter the pool on crane");
      const filtered = ids();
      await setVal('[data-field="resFilter"]', "", "clear the pool filter");
      /* The Details tab link is a real jump: it opens that activity on its Resources tab. */
      await click('.res-row[data-id="RES-PILE"]', "select the piling crew again");
      await click('[data-action="res-tab"][data-tab="details"]', "open its Details tab");
      await click('[data-action="res-goto-activity"]', "jump to the activity the crew works on");
      const jumped = location.hash === "#/engineering/activities" && ($("[data-act-res]") || {}).dataset.actRes === "A220"
        && $$("#details-panel [data-act-res-row]").map((r) => r.dataset.ref).join(",") === "RES-PILE,RES-RIG,RES-CONC";
      await go("#/engineering/resources");
      return ok(hier === "RES-CIV,RES-PILE,RES-EARTH,RES-UTIL,RES-STEEL,RES-SURV,RES-ENG,RES-SIG,RES-MEP,RES-INACT,RES-RIG,RES-CRANE,RES-CONC,RES-STRS"
          && dCiv === "0" && dPile === "1" && listIds === hier && /^0+$/.test(listDepth) && filtered === "RES-CRANE"
          && pile.resId === "RES-PILE" && pile.type === "labor" && pile.units === "1920" && pile.cost === "138240"
          && pile.assignments === "1" && pile.over === "0" && pile.calendar === "CAL-R-1" && pileLinks === 1 && chart
          && pileRoles === "ROL-PIL"
          && pileMonth.demand === "1920" && pileMonth.capacity === "8240" && pileMonth.overPeriods === "0"
          && pileWeek.demand === pileMonth.demand && pileWeek.workdays === pileMonth.workdays && Number(pileMonth.workdays) > 0
          && rig.resId === "RES-RIG" && rig.type === "nonlabor" && rig.units === "512" && rig.over === "1" && rig.assignments === "2"
          && rigStats.demand === "512" && rigStats.capacity === "1608" && rigStats.overPeriods === "1"
          && node.resId === "RES-CIV" && node.units === "4976" && node.cost === "372832" && node.assignments === "5"
          && conc.resId === "RES-CONC" && conc.type === "material" && conc.units === "1480" && conc.cost === "142080"
          && eng.resId === "RES-ENG" && eng.calendar === "CAL-R-2" && jumped
          && /RES-ENG/.test(noteToast) && noteStored === "QA note from the acceptance run" && noteUndone === noteWas,
        `rows=${hier.split(",").length} depth=${dCiv}/${dPile} listFlat=${listDepth.slice(0, 8)}… filter="${filtered}" pile=${pile.resId}/${pile.units}h/${pile.cost}/${pile.calendar} month=${JSON.stringify(pileMonth)} roles=${pileRoles} rig=${rig.resId}/${rig.units}/${rig.over} rigStats=${JSON.stringify(rigStats)} node=${node.units}/${node.cost}/${node.assignments} conc=${conc.type}/${conc.units} eng=${eng.calendar} note=${JSON.stringify(noteStored)}→${JSON.stringify(noteUndone)} jump=${jumped}`);
    } },
    { id: "A110", name: "A resource is created, edited and deleted for real, and Undo returns the shipped pool", run: async () => {
      await resetView();
      await go("#/engineering/resources");
      const ids = () => $$(".res-row").map((r) => r.dataset.id).join(",");
      const panel = () => { const p = $("[data-res-panel]"); return p ? p.dataset : {}; };
      const open = () => !!$("#dialog-root .dialog");
      await click('[data-action="res-mode"][data-mode="hierarchy"]', "make sure the pool is in hierarchy view");
      await setVal('[data-field="resFilter"]', "", "clear the pool filter");
      const before = ids();
      await click('[data-action="res-add"]', "click Add on the Resources toolbar");
      await setVal('#dialog-root [data-field="resName"]', "", "leave the name empty");
      await confirm("new resource → Save with no name");
      const nameBlocked = open() && /resource name/i.test(toastNow()) && ids() === before;
      await setVal('#dialog-root [data-field="resId"]', "RES-PILE", "reuse a Resource ID that is already in the pool");
      await setVal('#dialog-root [data-field="resName"]', "QA Bench Crew", "give it a name");
      await confirm("new resource → Save with a duplicate ID");
      const dupBlocked = open() && /already in the pool/i.test(toastNow()) && ids() === before;
      await setVal('#dialog-root [data-field="resId"]', "RES-QA", "give the new resource a fresh ID");
      await setVal('#dialog-root [data-field="resMax"]', "12000", "enter an out-of-range Max Units/Time");
      await confirm("new resource → Save with 12000 units");
      const maxBlocked = open() && /between 0 and 9999/i.test(toastNow()) && ids() === before;
      await setVal('#dialog-root [data-field="resMax"]', "12", "set Max Units/Time to 12 h/d");
      await confirm("new resource → Save");
      const added = ids();
      const created = panel();
      await click('[data-action="res-modify"]', "click Modify with the new resource selected");
      await setVal('#dialog-root [data-field="resName"]', "QA Bench Crew (edited)", "rename it");
      await setVal('#dialog-root [data-field="resCalendar"]', "CAL-R-1", "put it on the shared resource calendar");
      await confirm("modify resource → Save");
      const edited = panel();
      const editedName = txt($('.res-row[data-id="RES-QA"] td:nth-child(2)'));
      await click('[data-action="res-delete"]', "click Delete with the new resource selected");
      const delBody = txt($("#dialog-root .dialog__body"));
      await confirm("delete resource → Delete");
      const deleted = ids();
      await click('[data-action="undo"]', "undo the delete");
      const undoneDelete = ids();
      await click('[data-action="undo"]', "undo the edit");
      await click('[data-action="undo"]', "undo the add");
      const undoneAll = ids();
      await go("#/engineering/resources");
      return ok(before === "RES-CIV,RES-PILE,RES-EARTH,RES-UTIL,RES-STEEL,RES-SURV,RES-ENG,RES-SIG,RES-MEP,RES-INACT,RES-RIG,RES-CRANE,RES-CONC,RES-STRS"
          && nameBlocked && dupBlocked && maxBlocked
          && added === `${before},RES-QA` && created.resId === "RES-QA" && created.type === "labor" && created.max === "12"
          && created.assignments === "0" && created.units === "0" && /RES-QA/.test(delBody)
          && edited.resId === "RES-QA" && edited.calendar === "CAL-R-1" && /edited/i.test(editedName)
          && deleted === before && undoneDelete === added && undoneAll === before,
        `before=${before.split(",").length} nameBlocked=${nameBlocked} dupBlocked=${dupBlocked} maxBlocked=${maxBlocked} added=${added.slice(-22)} created=${created.resId}/${created.type}/${created.max}h/${created.units}u/${created.assignments}r edit=${edited.resId}/${edited.calendar} name="${editedName.slice(0, 26)}" delete="${delBody.slice(0, 40)}" deleted=${deleted.split(",").length} undoDelete=${undoneDelete.split(",").length} undoAll=${undoneAll}`);
    } },
    { id: "A111", name: "Resources are assigned to an activity, priced from their own rates, and removed again", run: async () => {
      await resetView();
      await selectRow("A220", "click row A220");
      await click('.row-activity[data-id="A220"] [data-action="open-details"]', "open A220 details");
      await click('#details-panel [data-action="detail-tab"][data-tab="resources"]', "click the Resources tab");
      const rows = () => $$("#details-panel [data-act-res-row]").map((r) => r.dataset.ref).join(",");
      const st = () => { const s = $("[data-act-res]"); return s ? s.dataset : {}; };
      const open = () => !!$("#dialog-root .dialog");
      const first = st();
      const pileRow = { ...$('[data-act-res-row="resource:RES-PILE"]').dataset };
      const concRow = { ...$('[data-act-res-row="resource:RES-CONC"]').dataset };
      const utilRow = { ...(($('[data-act-res-row="resource:RES-UTIL"]') || {}).dataset || {}) };
      /* p.222 — a rate source has to match a row that actually exists on the activity. */
      await setVal('[data-act-res-row="resource:RES-PILE"] [data-field-name="rateSource"]', "role", "set the rate source to Role although no role is assigned");
      const srcBlocked = /rate source cannot be Role/i.test(toastNow()) && rows() === "RES-PILE,RES-RIG,RES-CONC"
        && ($('[data-act-res-row="resource:RES-PILE"]') || {}).dataset.rateSource === "resource";
      await setVal('[data-act-res-row="resource:RES-RIG"] [data-field-name="rateType"]', "overtime", "price the rig at the overtime rate");
      const rigPriced = { ...$('[data-act-res-row="resource:RES-RIG"]').dataset };
      await setVal('[data-act-res-row="resource:RES-RIG"] [data-field-name="rateType"]', "standard", "put the rig back on its standard rate");
      const rigBack = { ...$('[data-act-res-row="resource:RES-RIG"]').dataset };
      /* Add Resource writes one row into the same table the curve reads. */
      await click('[data-action="res-assign-add"][data-kind="resource"]', "click Add Resource");
      await setVal('#dialog-root [data-field="raRef"]', "RES-CRANE", "choose the crane");
      await setVal('#dialog-root [data-field="raPerTime"]', "6", "assign 6 h/d");
      await confirm("add resource → Assign");
      const added = rows();
      const addToast = toastNow();
      const afterAdd = st();
      const craneRow = { ...$('[data-act-res-row="resource:RES-CRANE"]').dataset };
      const cranePerTime = $('[data-act-res-row="resource:RES-CRANE"] [data-field-name="perTime"]')?.value;
      await click('[data-action="res-assign-add"][data-kind="resource"]', "click Add Resource again");
      await setVal('#dialog-root [data-field="raRef"]', "RES-CRANE", "choose the resource that is already on the activity");
      await confirm("add resource → Assign a duplicate");
      const dupBlocked = open() && /already assigned/i.test(toastNow()) && rows() === added;
      await cancel();
      await click('[data-act-res-row="resource:RES-CRANE"] [data-action="res-assign-del"]', "remove the crane row");
      const delBody = txt($("#dialog-root .dialog__body"));
      await confirm("remove assignment → Remove Assignment");
      const removed = rows();
      const delToast = toastNow();
      await click('[data-action="undo"]', "undo the removal");
      const undoneRemove = rows();
      await click('[data-action="undo"]', "undo the add, so the shipped assignment table is back");
      const undoneAll = rows();
      /* p.219 / p.224 — Assign by Role appends a role row priced from the role's own rate table, which is
         how the first role line appears on an activity that has no role rows yet (validateRow must allow it). */
      await click('[data-action="res-assign-add"][data-kind="role"]', "click Assign by Role");
      await setVal('#dialog-root [data-field="raRef"]', "ROL-QC", "choose the QA/QC inspector role");
      await setVal('#dialog-root [data-field="raPerTime"]', "2", "2 h/d of QC inspection");
      await confirm("assign by role → Assign");
      const roleAdded = rows();
      const roleRow = { ...(($('[data-act-res-row="role:ROL-QC"]') || {}).dataset || {}) };
      const rolePerTime = $('[data-act-res-row="role:ROL-QC"] [data-field-name="perTime"]')?.value;
      const afterRole = st();
      await click('[data-act-res-row="role:ROL-QC"] [data-action="res-assign-del"]', "remove the role row");
      await confirm("remove assignment → Remove the role row");
      const roleGone = rows();
      await click('[data-action="undo"]', "undo the role removal");
      await click('[data-action="undo"]', "undo the role assignment so A220 is exactly as shipped");
      const shippedAgain = rows();
      return ok(first.actRes === "A220" && first.actResRows === "3" && first.actResCost === "379520"
          && first.actResUnits === "2240h / 1480m³" && pileRow.units === "1920" && pileRow.cost === "138240" && pileRow.unit === "h"
          && concRow.units === "1480" && concRow.cost === "142080" && concRow.unit === "m³" && utilRow.ref === undefined
          && srcBlocked && rigPriced.rateType === "overtime" && Number(rigPriced.cost) > Number(rigBack.cost) && rigBack.rateType === "standard"
          && added === "RES-PILE,RES-RIG,RES-CONC,RES-CRANE" && /RES-CRANE/.test(addToast) && afterAdd.actResRows === "4"
          && craneRow.units === "240" && craneRow.cost === "100800" && cranePerTime === "6"
          && dupBlocked && /240/.test(delBody) && removed === "RES-PILE,RES-RIG,RES-CONC" && /RES-CRANE/.test(delToast)
          && undoneRemove === added && undoneAll === "RES-PILE,RES-RIG,RES-CONC"
          && roleAdded === "RES-PILE,RES-RIG,RES-CONC,ROL-QC" && roleRow.kind === "role" && roleRow.role === "ROL-QC"
          && roleRow.units === "80" && roleRow.cost === "6240" && roleRow.workdays === "40" && rolePerTime === "2"
          && afterRole.actResRows === "4" && afterRole.actResCost === "385760" && /"role":6240/.test(afterRole.actResKinds || "")
          && roleGone === "RES-PILE,RES-RIG,RES-CONC" && shippedAgain === "RES-PILE,RES-RIG,RES-CONC",
        `A220 ${first.actResRows}r/${first.actResCost}/${first.actResUnits} pile ${pileRow.units}h/${pileRow.cost} conc ${concRow.units}${concRow.unit}/${concRow.cost} src=${srcBlocked} ot ${rigPriced.cost}>${rigBack.cost} crane ${cranePerTime}h/d=${craneRow.units}h/${craneRow.cost} dup=${dupBlocked} del=${removed} undo=${undoneAll} role ${rolePerTime}h/d×${roleRow.workdays}wd=${roleRow.units}h/${roleRow.cost} →${afterRole.actResRows}r/${afterRole.actResCost} back=${shippedAgain}`);
    } },
    { id: "A113", name: "A resource calendar is created, marked shared or personal, assigned to a resource and deleted with its link", run: async () => {
      /* The Calendars window and the Resources pool are one model: a resource-scope calendar is authored
         on its own scope tab (p.166–169), assigned in Modify Resource (p.173–174) and moves with Delete
         (p.169), so nothing is left pointing at a record that no longer exists. */
      await resetView();
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="resource"]', "choose the Resource scope tab");
      const ids = () => $$(".cal-row").map((r) => r.dataset.id).join(",");
      const st = () => { const c = $("[data-cal-stats]"); return c ? c.dataset : {}; };
      const shared = (id) => { const r = $(`.cal-row[data-id="${id}"]`); return r ? r.dataset.shared : ""; };
      const panel = () => { const p = $("[data-res-panel]"); return p ? p.dataset : {}; };
      const before = ids();
      const shippedFlags = shared("CAL-R-1") === "true" && shared("CAL-R-2") === "false";
      await click('.cal-row[data-id="CAL-R-2"]', "select the personal resource calendar");
      const personal = st();
      await click('[data-action="cal-add"]', "click Add while the Resource scope is showing");
      await setVal('#dialog-root [data-field="calName"]', "QA Night Calendar", "name the new resource calendar");
      await confirm("new resource calendar → Save");
      const added = ids();
      const created = st();
      await click('[data-action="cal-modify"][data-id="CAL-R-3"]', "click Modify on the new resource calendar");
      await click('#dialog-root [data-field="calShared"]', "switch the calendar from shared to personal");
      await confirm("modify resource calendar → Save as personal");
      const nowPersonal = shared("CAL-R-3") === "false" && /personal/i.test(txt($(`.cal-row[data-id="CAL-R-3"]`)));
      await go("#/engineering/resources");
      await click('.res-row[data-id="RES-CRANE"]', "select the crane resource");
      await click('[data-action="res-modify"]', "click Modify Resource");
      await setVal('#dialog-root [data-field="resCalendar"]', "CAL-R-3", "choose the new personal calendar");
      await confirm("assign the resource calendar → Save");
      const assigned = panel();
      const assignToast = toastNow();
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="resource"]', "return to the Resource scope tab");
      await click('.cal-row[data-id="CAL-R-3"]', "select the calendar the crane now uses");
      const linked = st();
      await click('[data-cal-res-row="RES-CRANE"] [data-action="cal-goto-resource"]', "open the resource from the calendar");
      const jumped = !!$('.res-row[data-id="RES-CRANE"][data-selected="true"]');
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="resource"]', "return to the Resource scope tab again");
      await click('.cal-row[data-id="CAL-R-3"]', "select the calendar to delete");
      await click('[data-action="cal-delete"][data-id="CAL-R-3"]', "click Delete on the resource calendar");
      const delBody = txt($("#dialog-root .dialog__body"));
      await setVal('#dialog-root [data-field="calMoveTo"]', "CAL-R-1", "move the resource link to the shared calendar");
      await confirm("delete resource calendar → Delete");
      const afterDelete = ids();
      await go("#/engineering/resources");
      await click('.res-row[data-id="RES-CRANE"]', "read the crane's calendar after the move");
      const moved = panel();
      await click('[data-action="undo"]', "undo the calendar assignment");
      await click('[data-action="undo"]', "undo the personal flag");
      await click('[data-action="undo"]', "undo the add, so the shipped calendars are back");
      const undone = ids();
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="resource"]', "leave the Resource scope selected");
      return ok(before === "CAL-R-1,CAL-R-2" && shippedFlags
          && personal.calId === "CAL-R-2" && personal.calScope === "resource" && personal.assignedResources === "RES-ENG"
          && added === "CAL-R-1,CAL-R-2,CAL-R-3" && created.calId === "CAL-R-3" && created.calScope === "resource"
          && (created.assignedResources || "") === "" && created.workweek === "0111110" && Number(created.hoursDay) === 8
          && nowPersonal && assigned.calendar === "CAL-R-3" && /RES-CRANE/.test(assignToast)
          && linked.assignedResources === "RES-CRANE" && jumped
          && /RES-CRANE/.test(delBody) && /1/.test(delBody) && afterDelete === before
          && moved.calendar === "CAL-R-1" && undone === before,
        `resource scope ${before} shared=${shared("CAL-R-1")}/${shared("CAL-R-2")} usedBy=${personal.assignedResources} · add ${added} (${created.workweek}/${created.hoursDay}h) → personal=${shared("CAL-R-3")} · RES-CRANE→${assigned.calendar} linked=${linked.assignedResources} goto=${jumped} delete="${delBody.slice(0, 40)}" moved→${moved.calendar} undo=${undone}`);
    } },
    { id: "A40prep", name: "Leave a reload probe in place", run: async () => {
      await resetView();
      await selectRow("A300", "click row A300");
      await click('[data-action="copy"]', "click Copy");
      await selectRow("A310", "click row A310");
      await click('[data-action="paste"]', "click Paste");
      await confirm("paste dialog → Paste");
      const edited = cellEdited();
      await collapse("CW-220");
      await click('.eng-head__actions [data-action="toolbars"]', "click the Toolbars chip");
      await setVal('#dialog-root input[data-field="tbView"]', false, "untick View bar for the probe");
      await confirm("toolbars dialog → Apply");
      const s = stored();
      return ok(edited === 3 && Object.keys(s.collapsed || {}).length && s.toolbars && s.toolbars.view === false,
        `editedCells=${edited} collapsed=${JSON.stringify(s.collapsed)} toolbars=${JSON.stringify(s.toolbars)}`);
    } },
    { id: "A92prep", name: "Leave the details panel open on a known activity for the reload check", run: async () => {
      await openRel("A410");
      const l = logicNow();
      return ok(!!l && l.id === "A410", JSON.stringify(l));
    } },
  ];

  const reloadPhase = [
    { id: "A40", name: "Collapsed branch persists across reload", run: async () => {
      await go("#/engineering/activities");
      const ids = actIds();
      /* CW-220 (Structures) rolls up A220 + A230 under CW-221 and A240 under CW-222, so a collapsed
         CW-220 leaves 14 activity rows. */
      const res = ok(ids.length === 14 && !ids.includes("A220") && !ids.includes("A230") && !ids.includes("A240"),
        `activities=${ids.length} hidden=${["A220", "A230", "A240"].filter((x) => !ids.includes(x)).join(",")}`);
      await click('[data-action="expand-all"]', "click Expand all");
      return res;
    } },
    { id: "A64", name: "Session cell edits do not survive a reload", run: async () => {
      const a310 = pctOf("A310");
      return ok(cellEdited() === 0 && a310.indexOf("35") !== -1 && Object.keys(stored().edits || {}).length === 0,
        `editedCells=${cellEdited()} A310=${a310} storedEdits=${JSON.stringify(stored().edits === undefined ? null : stored().edits)}`);
    } },
    { id: "A67", name: "Toolbar visibility persists across reload", run: async () => {
      const t = stored().toolbars || {};
      const viewbar = $$(".eng-viewbar").length;
      const chip = !!$('.eng-head__actions [data-action="toolbars"]');
      const res = ok(t.view === false && viewbar === 0 && chip, `stored=${JSON.stringify(t)} viewbar=${viewbar} restoreChip=${chip}`);
      await restoreToolbars();
      return res;
    } },
    { id: "A82", name: "Command bar customization survives a reload", run: async () => {
      await go("#/engineering/activities");
      const ids = barIds(), p = barPref() || {};
      const swapped = ids.indexOf("bar-styles") > ids.indexOf("group-sort");
      await openCustomize();
      const listedOff = barList("off").includes("filters");
      await click('#dialog-root [data-bar-list="off"] [data-cmd="filters"]', "select Filters in the Commands list");
      await click(barBtn("bar-add"), "click Add to put Filters back on the bar");
      await click(barBtn("bar-reset"), "click Reset to Defaults so the later phases start from the shipped bar");
      await confirm("customize dialog → Apply");
      const after = barPref() || {};
      return ok(!ids.includes("filters") && (p.hidden || []).includes("filters") && listedOff && swapped &&
        barIds().includes("filters") && !(after.hidden || []).length && !(after.order || []).length && after.text === true,
        `barAfterReload=${ids.length} hidden=${JSON.stringify(p.hidden)} stillMissingFilters=${!ids.includes("filters")} savedOrderKept=${swapped} listedInCommands=${listedOff} addedBack=${barIds().includes("filters")} prefsAfterReset=${JSON.stringify(after)}`);
    } },
    { id: "A92", name: "The details panel, its tab and its activity survive a reload", run: async () => {
      const panel = !!$("#details-panel");
      const tab = $('#details-panel [role="tab"][aria-selected="true"]');
      const tabKey = tab ? tab.dataset.tab : "";
      const l = logicNow();
      const storedView = stored();
      return ok(panel && tabKey === "relationships" && l && l.id === "A410" && storedView.selectedId === "A410",
        `panel=${panel} tab=${tabKey} logicFor=${l ? l.id : "none"} storedSelected=${storedView.selectedId}`);
    } },
    { id: "A97", name: "Session activity edits are not persisted: a reload restores the shipped project", run: async () => {
      const ids = actIds();
      const stray = ids.filter((id) => id === "A620" || id === "A630");
      const storedView = stored();
      return ok(ids.length === 17 && stray.length === 0 && storedView.activities === undefined,
        `activities=${ids.length} stray=${stray.join(",")} storedActivities=${storedView.activities === undefined ? "none" : "present"}`);
    } },
    { id: "A108", name: "Calendar writes are session-only: a reload restores the shipped calendars", run: async () => {
      /* The main phase authored calendars (A105 created/edited/deleted, A106 assigned, A107 moved), so this
         is the reload half of the D-42 contract on the calendar model: nothing may survive a reload. */
      const st = () => { const c = $("[data-cal-stats]"); return c ? c.dataset : {}; };
      const assignedCount = (d) => String(d.assignments || "").split(",").filter(Boolean).length;
      await go("#/engineering/calendars");
      await click('[data-action="cal-scope"][data-scope="project"]', "choose the Project scope tab");
      const projIds = $$(".cal-row").map((r) => r.dataset.id).join(",");
      await click('.cal-row[data-id="CAL-P-1"]', "select the default project calendar");
      const p1 = st();
      await click('.cal-row[data-id="CAL-P-2"]', "select the 7-day site calendar");
      const p2 = st();
      await click('.cal-row[data-id="CAL-P-3"]', "select the winter shutdown calendar");
      const p3 = st();
      await click('[data-action="cal-scope"][data-scope="global"]', "choose the Global scope tab");
      const globalIds = $$(".cal-row").map((r) => r.dataset.id).join(",");
      await click('[data-action="cal-scope"][data-scope="resource"]', "choose the Resource scope tab");
      const resIds = $$(".cal-row").map((r) => r.dataset.id).join(",");
      await click('[data-action="cal-scope"][data-scope="project"]', "return to the Project scope tab");
      await click('.cal-row[data-id="CAL-P-1"]', "leave the default calendar selected");
      return ok(projIds === "CAL-P-1,CAL-P-2,CAL-P-3" && globalIds === "CAL-G-1" && resIds === "CAL-R-1,CAL-R-2"
          && p1.calId === "CAL-P-1" && p1.workweek === "0111110" && p1.hoursDay === "8" && p1.exceptions === "0"
          && assignedCount(p1) === 17 && assignedCount(p2) === 0 && p3.base === "CAL-G-1"
          && p3.exceptions === "3" && p3.exceptionsInherited === "2",
        `project=${projIds} global=${globalIds} resource=${resIds} p1=${p1.calId}:${p1.workweek}:${p1.hoursDay}h exc=${p1.exceptions} assigned=${assignedCount(p1)} p2assigned=${assignedCount(p2)} p3base=${p3.base} p3exc=${p3.exceptions}/${p3.exceptionsInherited}`);
    } },
    { id: "A112", name: "Resource pool and assignment writes are session-only: a reload restores the shipped data", run: async () => {
      /* The main phase authored a resource (A110) and assignment rows (A111), so this is the reload
         half of the D-42/D-43 contract on the resource model: only the view may survive. */
      const SHIPPED = "RES-CIV,RES-PILE,RES-EARTH,RES-UTIL,RES-STEEL,RES-SURV,RES-ENG,RES-SIG,RES-MEP,RES-INACT,RES-RIG,RES-CRANE,RES-CONC,RES-STRS";
      await go("#/engineering/resources");
      const pool = $$(".res-row").map((r) => r.dataset.id).join(",");
      await click('.res-row[data-id="RES-PILE"]', "select the piling crew");
      const pile = ({ ...($("[data-res-panel]") || {}).dataset });
      const view = (stored().res || {});
      await go("#/engineering/activities");
      await selectRow("A220", "click row A220");
      await click('.row-activity[data-id="A220"] [data-action="open-details"]', "open A220 details");
      await click('#details-panel [data-action="detail-tab"][data-tab="resources"]', "click the Resources tab");
      const rows = $$("#details-panel [data-act-res-row]").map((r) => r.dataset.ref).join(",");
      const st = { ...($("[data-act-res]") || {}).dataset };
      return ok(pool === SHIPPED && !pool.includes("RES-QA")
          && pile.resId === "RES-PILE" && pile.units === "1920" && pile.cost === "138240" && pile.calendar === "CAL-R-1"
          && rows === "RES-PILE,RES-RIG,RES-CONC" && st.actResRows === "3" && st.actResCost === "379520"
          && Object.keys(view).length > 0 && view.sel !== "RES-QA",
        `pool=${pool.split(",").length} strayQA=${pool.includes("RES-QA")} pile=${pile.resId}:${pile.units}u/${pile.cost}/${pile.calendar} rows=${rows} cost=${st.actResCost} view=${JSON.stringify(view)}`);
    } },
  ];

  /* Mobile cards: tapping a WBS card toggles its branch. The workspace re-renders on every state
     change, so the card has to be looked up again before the second tap. */
  async function tapWbsCard(code) {
    const card = wbsCard(code);
    if (!card) throw new Error("mobile WBS card not found: " + code);
    const collapsing = card.getAttribute("aria-expanded") !== "false";
    await click(card, `tap the ${code} card (${collapsing ? "collapse" : "expand"})`);
  }

  const mobilePhase = [
    { id: "A42", name: "Mobile shows the workspace as cards under a reachable command bar", run: async () => {
      const device = await setDevice("mobile");
      await go("#/engineering/activities");
      const bar = $(".cmdbar");
      const overflow = bar ? getComputedStyle(bar).overflowX : "";
      const btns = $$(".cmdbar .cmd-btn");
      /* Buttons the mobile stylesheet hides on purpose are not counted as clipped; of the ones that do
         render, none may collapse to nothing. scrollWidth > clientWidth proves the bar scrolls to them. */
      const onScreen = btns.filter((b) => b.offsetParent);
      const clipped = onScreen.filter((b) => b.getBoundingClientRect().width <= 8).length;
      const c = cards().length;
      const scrolls = bar ? bar.scrollWidth > bar.clientWidth : false;
      return ok(device === "mobile" && !!bar && overflow === "auto" && clipped === 0 && scrolls && c === 36 && !$(".dt tbody td"),
        `device=${device} overflowX=${overflow} buttons=${onScreen.length}/${btns.length} clipped=${clipped} scroll=${bar ? bar.scrollWidth + ">" + bar.clientWidth : ""} cards=${c} (wbs=${$$(".m-wbs").length} act=${$$(".m-act").length}) grid=${$(".dt tbody td") ? "shown" : "hidden"}`);
    } },
    { id: "A43", name: "Mobile WBS collapse hides its branch cards", run: async () => {
      await go("#/engineering/activities");
      const before = cards().length;
      await tapWbsCard("CW-200");
      const hiddenActs = CW200_KIDS.filter((id) => !$(`.m-act[data-id="${id}"]`)).length;
      const hiddenWbs = ["CW-210", "CW-220", "CW-221", "CW-222"].filter((code) => !wbsCard(code)).length;
      const after = cards().length;
      /* CW-200 rolls up four child WBS nodes and five activities, so a collapse takes 9 cards out. */
      const res = ok(hiddenActs === CW200_KIDS.length && hiddenWbs === 4 && after === before - 9,
        `cards=${before}→${after} hiddenActs=${hiddenActs}/${CW200_KIDS.length} hiddenWbs=${hiddenWbs}/4`);
      await tapWbsCard("CW-200");
      const back = cards().length;
      return back === before ? res : { pass: false, detail: res.detail + ` — expand gave ${back} cards` };
    } },
    { id: "A44", name: "Mobile activity details open as a drawer with tabs", run: async () => {
      await go("#/engineering/activities");
      await click('.m-act[data-id="A220"]', "tap the A220 card");
      const tabs = $$('.drawer [role="tab"]').map((b) => b.dataset.tab);
      const res = ok(tabs.length === 6 && document.body.dataset.device === "mobile",
        `device=${document.body.dataset.device} tabs=${tabs.length} ${tabs.join(",")}`);
      await click('.drawer [data-action="toggle-details"]', "close the drawer");
      return res;
    } },
    { id: "A69", name: "WBS explorer shows the hierarchy as cards on a phone", run: async () => {
      await go("#/engineering/wbs");
      const page = $(".eng-wbs-page");
      if (!page) throw new Error("WBS explorer page not rendered");
      const cards = $$(".m-wbs", page);
      const list = $(".m-act-list", page);
      if (!list) throw new Error("the explorer renders no card list");
      /* Geometry is measured against the card box, not the device frame: an automation tab that is
         not attached reports a 0x0 viewport (window.innerWidth === 0), so window-relative rects are
         meaningless there. A box's own clientWidth/scrollWidth and a card's right edge inside its
         list keep their real values, and list.clientWidth > 0 below proves the measurement is not
         vacuously true on a zero-width box. */
      const lr = list.getBoundingClientRect();
      const outside = cards.filter((c) => c.getBoundingClientRect().right > lr.right + 1).length;
      const hScroll = list.scrollWidth - list.clientWidth;
      /* A card wider than its own box would clip the date → date · % · cost line. */
      const inner = cards.filter((c) => c.scrollWidth - c.clientWidth > 1).length;
      const btns = $$(".cmdbar .cmd-btn").filter((b) => b.offsetParent);
      const clipped = btns.filter((b) => b.getBoundingClientRect().width <= 8).length;
      const table = $(".dt tbody td", page);
      const cardW = cards.length ? Math.round(cards[0].getBoundingClientRect().width) : 0;
      return ok(cards.length === 19 && list.clientWidth > 0 && outside === 0 && hScroll <= 1 && inner === 0 && clipped === 0 && !table,
        `device=${document.body.dataset.device} cards=${cards.length} listBox=${list.clientWidth}/${list.scrollWidth} cardW=${cardW} outsideList=${outside} clippedCards=${inner} hScroll=${hScroll}px clippedBtns=${clipped}/${btns.length} table=${table ? "shown" : "replaced by cards"} vScroll=${list.scrollHeight}>${list.clientHeight}`);
    } },
    { id: "A70", name: "WBS explorer cards expand and collapse the subtree", run: async () => {
      await go("#/engineering/wbs");
      const before = $$(".m-wbs").length;
      await tapWbsCard("CW-200");
      const hidden = ["CW-210", "CW-220", "CW-221", "CW-222"].filter((code) => !wbsCard(code)).length;
      const after = $$(".m-wbs").length;
      await click('[data-action="expand-all"]', "click Expand All");
      const restored = $$(".m-wbs").length;
      const res = ok(hidden === 4 && after === before - 4 && restored === before,
        `cards=${before}→${after} hiddenBranches=${hidden}/4 expandAll=${restored}`);
      await go("#/engineering/activities");
      return res;
    } },
    { id: "A45", name: "Mobile Gantt keeps labels and summary bars", run: async () => {
      await go("#/engineering/gantt");
      const labels = $$(".gantt-label").length;
      const sums = $$(".gantt-bar--summary").length;
      const res = ok(labels === 36 && sums === 19 && document.body.dataset.device === "mobile",
        `device=${document.body.dataset.device} labels=${labels} summaries=${sums}`);
      await go("#/engineering/activities");
      await setDevice("desktop");
      return res;
    } },
  ];

  const rtlPhase = [
    { id: "A49", name: "RTL and dark mirror the workspace, the Gantt stays time-directed", run: async () => {
      await go("#/settings");
      await click('[data-action="set-lang"][data-value="fa"]', "switch the UI language to فارسی");
      await click('[data-action="set-theme"][data-value="dark"]', "switch to the dark theme");
      await go("#/engineering/activities");
      await click('.row-activity [data-action="open-details"]', "open details");
      const dir = document.documentElement.getAttribute("dir");
      const theme = document.documentElement.getAttribute("data-theme");
      const gantt = getComputedStyle($(".gantt") || $('[data-pane="gantt"]')).direction;
      const font = getComputedStyle($(".dt tbody td") || document.body).fontFamily;
      const details = !!$("#details-panel");
      const res = ok(dir === "rtl" && theme === "dark" && gantt === "ltr" && details,
        JSON.stringify({ dir, theme, gantt, details, font: font.slice(0, 24) }));
      await click('#details-panel [data-action="toggle-details"]', "close details");
      await go("#/settings");
      await click('[data-action="set-lang"][data-value="en"]', "restore English");
      await click('[data-action="set-theme"][data-value="light"]', "restore the light theme");
      await go("#/engineering/activities");
      return res;
    } },
  ];

  const nudgePhase = [
    { id: "A68", name: "Density preference reaches the Engineering grid", run: async () => {
      await setDevice("desktop");
      await ensureViewbar();
      /* Measure in Table view: in Gantt-only view the grid stays rendered but display:none, and a
         hidden cell reports height 0 instead of the laid-out row height the density token sets. */
      await click('[data-action="eng-view"][data-view="table"]', "click View → Table so the grid is on screen");
      const first = $(".dt tbody td");
      if (!first || !first.offsetParent) throw new Error("the Engineering grid is not on screen in Table view");
      /* Measure a data cell: a <tr> has no specified height, the first cell is the 34px select box and
         the caret cell pins its own padding, so take the first cell that is neither. */
      const measure = () => {
        const el = $$(".dt tbody tr:first-child td")
          .find((td) => !td.classList.contains("cell-sel") && !td.classList.contains("wbs-caret-cell") && !$(".wbs-caret", td))
          || $(".dt tbody td");
        const cs = getComputedStyle(el);
        return { h: Math.round(el.getBoundingClientRect().height), pad: num(cs.paddingLeft), token: num(cs.getPropertyValue("--cubi-cell-pad-x")) };
      };
      const read = async (name) => {
        await click(`[data-action="density"][data-density="${name}"]`, `click Density → ${name}`);
        return measure();
      };
      const compact = await read("compact");
      const comfortable = await read("comfortable");
      const standard = await read("standard");
      const res = ok(compact.h < standard.h && standard.h < comfortable.h && compact.pad < standard.pad && standard.pad < comfortable.pad,
        JSON.stringify({ compact, standard, comfortable }));
      await click('[data-action="density"][data-density="compact"]', "restore Density → Compact");
      await click('[data-action="eng-view"][data-view="split"]', "click View → Split");
      return res;
    } },
  ];

  const PHASE_MAP = { main, reload: reloadPhase, mobile: mobilePhase, rtl: rtlPhase, nudge: nudgePhase };
  const P = { phase: null, running: false, done: false, count: 0, total: 0, current: "", pass: 0, fail: 0 };
  let loopAlive = false;

  window.__cubiEngProgress = () => ({
    ...P, base: location.href.split("#")[0], hash: location.hash,
    stored: load().results.length, pageErrors: load().pageErrors.length,
  });
  window.__cubiEngResults = () => load().results;
  window.__cubiEngReset = () => { save({ results: [], pageErrors: [] }); return { reset: true }; };
  /* Start the whole suite the way a reviewer starts it: no leftover session view state and no
     leftover preference overrides, so the checks that claim defaults really see defaults. */
  window.__cubiEngFresh = () => {
    try {
      sessionStorage.removeItem(ENG_VIEW_KEY);
      sessionStorage.removeItem(KEY);
      localStorage.removeItem(PREF_KEY);
    } catch { /* storage disabled */ }
    return { cleared: [ENG_VIEW_KEY, KEY, PREF_KEY] };
  };
  window.__cubiEngPhases = PHASES;

  window.__cubiEngRun = (opts) => {
    const phase = (opts && opts.phase) || "main";
    const list = PHASE_MAP[phase];
    if (!list) return { error: "unknown phase: " + phase, phases: PHASES };
    /* One loop at a time: overlapping runs would race on the shared view state and make
       every later assertion depend on the other loop's timing. */
    if (loopAlive) return { busy: true, phase: P.phase, count: P.count, total: P.total };
    watch();
    /* main is the first phase of a run, and the error buffer lives in sessionStorage under the
       acceptance key — without this reset a second run reports the previous run's page errors under
       A46 and looks like a regression that never happened on this page. A targeted ids re-run keeps
       the buffer so it cannot hide a real error. */
    if (phase === "main" && !(opts && opts.ids)) { const s = load(); s.pageErrors = []; save(s); }
    const queue = (opts && opts.ids) ? list.filter((c) => opts.ids.includes(c.id)) : list;
    Object.assign(P, { phase, running: true, done: false, count: 0, total: queue.length, current: "", pass: 0, fail: 0 });
    loopAlive = true;
    (async () => {
      for (const c of queue) {
        P.current = c.id;
        steps = [phase];
        clearToasts();
        let entry;
        try {
          const r = (await c.run()) || {};
          entry = { id: c.id, name: c.name, pass: r.pass !== false && !!r.pass, detail: r.detail || "", steps: steps.slice() };
        } catch (err) {
          entry = { id: c.id, name: c.name, pass: false, detail: "error: " + (err && err.message), steps: steps.slice() };
        }
        const store = load();
        const at = store.results.findIndex((x) => x.id === c.id);
        if (at >= 0) store.results[at] = entry; else store.results.push(entry);
        save(store);
        P.count += 1;
        if (entry.pass) P.pass += 1; else P.fail += 1;
        await settle(15);
      }
      P.running = false; P.done = true; P.current = ""; P.phase = phase + " (complete)"; loopAlive = false;
    })();
    return { started: true, phase, total: queue.length };
  };

  window.__cubiEngRunAndWait = async (opts) => {
    let started = window.__cubiEngRun(opts);
    while (started.busy) { await sleep(1000); started = window.__cubiEngRun(opts); }
    if (started.error) return started;
    while (!P.done) await sleep(250);
    return { phase: started.phase, pass: P.pass, fail: P.fail, failures: window.__cubiEngResults().filter((r) => !r.pass) };
  };

  watch();
  return { ok: true, phases: PHASES, totals: Object.fromEntries(PHASES.map((p) => [p, PHASE_MAP[p].length])) };
})();

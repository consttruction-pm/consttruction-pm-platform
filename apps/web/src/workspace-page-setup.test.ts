import assert from "node:assert/strict";
import { test } from "node:test";

import {
  DEFAULT_PAGE_SETUP,
  PAGE_SETUP_PAPER_MM,
  PAGE_SETUP_PRINT_DEFAULTS,
  PAGE_SETUP_PRINT_TARGET,
  PAGE_SETUP_PRINT_TARGETS,
  PAGE_SETUP_SIZES,
  REPORT_PRINT_TARGET,
  applyPageSetup,
  defaultPageSetupBand,
  formatPageSetupBandReadout,
  formatPageSetupLabel,
  formatPageSetupScalingLabel,
  isDefaultPageSetupOptions,
  isPageSetupIsoDay,
  pageSetupBandCss,
  pageSetupBandGeometry,
  pageSetupBandHeightOptions,
  pageSetupBandMarkup,
  pageSetupCss,
  pageSetupIncludeOnOptions,
  pageSetupPrintAvailability,
  pageSetupStorageKey,
  paperSizeDimensions,
  parsePageSetup,
  readPageSetup,
  readPageSetupForm,
  resolvePageSetupPrint,
  resolvePageSetupTimescaleWindow,
  resolvePrintZoom,
  writePageSetup,
  type PageSetup,
  type PageSetupBand,
} from "./workspace-page-setup.js";

function memoryStorage(): { store: Map<string, string>; getItem: (k: string) => string | null; setItem: (k: string, v: string) => void; removeItem: (k: string) => void } {
  const store = new Map<string, string>();
  return {
    store,
    getItem: (key) => store.get(key) ?? null,
    setItem: (key, value) => void store.set(key, value),
    removeItem: (key) => void store.delete(key),
  };
}

/** A document head small enough to assert what the print pass would read. */
function fakeDocument() {
  const children: Array<{
    textContent: string;
    attrs: Record<string, string>;
    dataset: Record<string, string>;
    setAttribute: (key: string, value: string) => void;
  }> = [];
  const head = {
    children,
    querySelector(selector: string) {
      const name = selector.slice(selector.indexOf("[") + 1, selector.indexOf("]"));
      return children.find((child) => child.attrs[name] !== undefined) ?? null;
    },
    appendChild(element: (typeof children)[number]) {
      children.push(element);
      return element;
    },
  };
  return {
    head,
    createElement() {
      const element: (typeof children)[number] = {
        textContent: "",
        attrs: {},
        dataset: {},
        setAttribute(key, value) {
          element.attrs[key] = value;
        },
      };
      return element;
    },
  };
}

/** The shipped contract with one field replaced, so a test states only what it changes. */
function setupWith(overrides: Partial<PageSetup>): PageSetup {
  return { ...DEFAULT_PAGE_SETUP, margins: { ...DEFAULT_PAGE_SETUP.margins }, scaling: { ...DEFAULT_PAGE_SETUP.scaling }, ...overrides };
}

test("page setup parses only the contracts a browser accepts", () => {
  assert.deepEqual(parsePageSetup(DEFAULT_PAGE_SETUP), DEFAULT_PAGE_SETUP);
  assert.deepEqual(
    parsePageSetup({ size: "Letter", orientation: "portrait", margins: { top: 0, right: 12, bottom: 12, left: 13 } }),
    { size: "Letter", orientation: "portrait", margins: { top: 0, right: 12, bottom: 12, left: 13 }, scaling: { mode: "percent", percent: 100 } },
    "a v1 record that predates the Scaling group reads back as normal size, not as a lost paper choice",
  );

  for (const bad of [
    null,
    "A4",
    { size: "a4", orientation: "landscape", margins: DEFAULT_PAGE_SETUP.margins },
    { size: "Tabloid", orientation: "sideways", margins: DEFAULT_PAGE_SETUP.margins },
    { size: "A4", orientation: "portrait", margins: { top: 10, right: 10, left: 10 } },
    { size: "A4", orientation: "portrait", margins: { top: 61, right: 10, bottom: 10, left: 10 } },
    { size: "A4", orientation: "portrait", margins: { top: -1, right: 10, bottom: 10, left: 10 } },
    { size: "A4", orientation: "portrait", margins: { top: 1.5, right: 10, bottom: 10, left: 10 } },
    { size: "A4", orientation: "portrait", margins: "10" },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "percent", percent: 5 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "percent", percent: 900 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "percent", percent: 100.5 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "fit-pages", wide: 2 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "fit-pages", wide: 0, tall: 3 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "fit-timescale", wide: 21 } },
    { ...DEFAULT_PAGE_SETUP, scaling: { mode: "shrink" } },
    { ...DEFAULT_PAGE_SETUP, scaling: "150%" },
  ]) {
    assert.equal(parsePageSetup(bad), null, `accepted ${JSON.stringify(bad)}`);
  }

  assert.deepEqual(parsePageSetup(setupWith({ scaling: { mode: "fit-pages", wide: 3, tall: 2 } }))?.scaling, { mode: "fit-pages", wide: 3, tall: 2 });
  assert.deepEqual(parsePageSetup(setupWith({ scaling: { mode: "fit-timescale", wide: 1 } }))?.scaling, { mode: "fit-timescale", wide: 1 });
});

test("page setup defaults to the shipped A4 landscape and stays per user and project", () => {
  const storage = memoryStorage();

  assert.deepEqual(readPageSetup("u1", "p1", storage), DEFAULT_PAGE_SETUP);
  assert.notEqual(pageSetupStorageKey("u1", "p1"), pageSetupStorageKey("u1", "p2"));
  assert.notEqual(pageSetupStorageKey("u1", "p1"), pageSetupStorageKey("u2", "p1"));

  writePageSetup("u1", "p1", setupWith({ size: "A3", orientation: "portrait", margins: { top: 5, right: 6, bottom: 7, left: 8 } }), storage);
  assert.deepEqual(readPageSetup("u1", "p1", storage), {
    size: "A3",
    orientation: "portrait",
    margins: { top: 5, right: 6, bottom: 7, left: 8 },
    scaling: { mode: "percent", percent: 100 },
  });
  // Another profile and another project cannot inherit this paper choice.
  assert.deepEqual(readPageSetup("u2", "p1", storage), DEFAULT_PAGE_SETUP);
  assert.deepEqual(readPageSetup("u1", "p2", storage), DEFAULT_PAGE_SETUP);

  // A scaling mode survives the round trip, because it is part of the stored contract.
  writePageSetup("u1", "p1", setupWith({ scaling: { mode: "fit-pages", wide: 2, tall: 4 } }), storage);
  assert.deepEqual(readPageSetup("u1", "p1", storage).scaling, { mode: "fit-pages", wide: 2, tall: 4 });

  // A corrupted value falls back to the shipped contract instead of guessing.
  storage.store.set(pageSetupStorageKey("u1", "p1"), "{not json");
  assert.deepEqual(readPageSetup("u1", "p1", storage), DEFAULT_PAGE_SETUP);
});

test("the paper read-outs come from one size table, turned by the orientation", () => {
  // Help pages.txt:33782-33783: "Width: Displays the width of the selected paper size."
  assert.deepEqual(paperSizeDimensions("A4", "portrait"), { widthMm: 210, heightMm: 297 });
  assert.deepEqual(paperSizeDimensions("A4", "landscape"), { widthMm: 297, heightMm: 210 });
  assert.deepEqual(paperSizeDimensions("Letter", "portrait"), { widthMm: 215.9, heightMm: 279.4 });
  assert.deepEqual(paperSizeDimensions("Tabloid", "landscape"), { widthMm: 431.8, heightMm: 279.4 });
  for (const size of PAGE_SETUP_SIZES) {
    const box = PAGE_SETUP_PAPER_MM[size];
    assert.ok(box.width > 0 && box.height > box.width, `${size} must be stored portrait-native`);
    assert.equal(paperSizeDimensions(size, "landscape")?.widthMm, box.height);
  }
  // A name that is not one of the six has no paper to display.
  assert.equal(paperSizeDimensions("B5" as never, "portrait"), null);
});

test("page setup writes the @page rules the print pass reads", () => {
  const css = pageSetupCss({
    size: "Letter",
    orientation: "portrait",
    margins: { top: 11, right: 12, bottom: 13, left: 14 },
    scaling: { mode: "percent", percent: 150 },
  });
  assert.match(css, /@media print \{/);
  assert.ok(css.includes("@page { size: Letter portrait; margin: 11mm 12mm 13mm 14mm; }"), css);
  // Scaling is a second rule: `zoom` is not an `@page` property, it resizes the printed subtree.
  assert.ok(css.includes(".cp-p6 #workspace { zoom: 150%; }"), css);
  // A fit mode with no resolved number writes nothing: the report document is generated as a
  // string, so guessing a page count there would print a zoom the live page never measured.
  assert.equal(
    pageSetupCss(setupWith({ scaling: { mode: "fit-pages", wide: 2, tall: 2 } })).includes("zoom"),
    false,
  );
  // A declared percent survives into a document that cannot measure, which is how a downloaded
  // report prints on the same scale the workspace does.
  assert.ok(
    pageSetupCss(setupWith({ scaling: { mode: "percent", percent: 125 } })).includes("zoom: 125%"),
    "the report path passes no resolved zoom and still gets the declared one",
  );
  // The default reproduces the stylesheet the app ships with, byte for byte.
  assert.ok(pageSetupCss(DEFAULT_PAGE_SETUP).includes("size: A4 landscape; margin: 10mm 10mm 10mm 10mm;"));
  assert.equal(pageSetupCss(DEFAULT_PAGE_SETUP).includes("zoom"), false, "normal size writes no zoom rule");
  // A downloaded document has no workspace element, so the caller names the surface that exists
  // there: the same zoom number, applied to the report's own root.
  assert.ok(
    pageSetupCss(setupWith({ scaling: { mode: "percent", percent: 150 } }), null, REPORT_PRINT_TARGET).includes(
      "body.cp-difference-report main { zoom: 150%; }",
    ),
    pageSetupCss(setupWith({ scaling: { mode: "percent", percent: 150 } }), null, REPORT_PRINT_TARGET),
  );
  assert.deepEqual(PAGE_SETUP_PRINT_TARGETS, [PAGE_SETUP_PRINT_TARGET, REPORT_PRINT_TARGET]);
  // A number the print pass could not use is left out rather than half-written.
  assert.equal(pageSetupCss(DEFAULT_PAGE_SETUP, Number.NaN).includes("zoom"), false);
  assert.equal(pageSetupCss(DEFAULT_PAGE_SETUP, 0).includes("zoom"), false);
});

test("scaling resolves to the zoom the print pass gets", () => {
  const a4 = setupWith({ size: "A4", orientation: "landscape", margins: { top: 10, right: 10, bottom: 10, left: 10 } });
  // The shipped contract is normal size, and it stays normal size with nothing measured.
  assert.deepEqual(resolvePrintZoom(a4, null), { percent: 100, basis: "declared" });
  // "Adjust to % normal size" is the declared value, measured or not.
  assert.deepEqual(resolvePrintZoom(setupWith({ scaling: { mode: "percent", percent: 80 } }), null), { percent: 80, basis: "declared" });
  // Nothing measured yet resolves to normal size and says so, instead of inventing a percentage.
  assert.deepEqual(resolvePrintZoom(setupWith({ scaling: { mode: "fit-pages", wide: 2, tall: 2 } }), null), { percent: 100, basis: "unmeasured" });
  assert.deepEqual(resolvePrintZoom(setupWith({ scaling: { mode: "fit-pages", wide: 2, tall: 2 } }), { widthPx: 0, heightPx: 0 }), { percent: 100, basis: "unmeasured" });

  // A4 landscape with 10 mm edges is a content box of (297-20) x (210-20) mm.
  const boxWidthMm = 297 - 20;
  const boxHeightMm = 210 - 20;
  const pxPerMm = 96 / 25.4;
  const content = { widthPx: boxWidthMm * pxPerMm * 2, heightPx: boxHeightMm * pxPerMm * 3 };
  const fit = resolvePrintZoom(setupWith({ size: "A4", orientation: "landscape", scaling: { mode: "fit-pages", wide: 2, tall: 3 } }), content);
  assert.equal(fit.percent, 100, "content that already spans exactly 2x3 boxes prints at normal size");
  assert.match(fit.basis, /^fit 2x3 over /);

  // A content box that is exactly one page box fits 1x1 at normal size, and half of one magnifies
  // to 200% - the geometric identity the fit modes are defined by.
  const oneBox = { widthPx: boxWidthMm * pxPerMm, heightPx: boxHeightMm * pxPerMm };
  const fitOne = resolvePrintZoom(setupWith({ size: "A4", orientation: "landscape", scaling: { mode: "fit-pages", wide: 1, tall: 1 } }), oneBox);
  assert.equal(fitOne.percent, 100);
  const halfBox = { widthPx: oneBox.widthPx / 2, heightPx: oneBox.heightPx / 2 };
  const smaller = resolvePrintZoom(setupWith({ size: "A4", orientation: "landscape", scaling: { mode: "fit-pages", wide: 1, tall: 1 } }), halfBox);
  assert.equal(smaller.percent, 200, "fit 1x1 over half a page box magnifies to 200%");

  // "Fit timescale to page(s) wide" is the horizontal fit alone, and it is not offered for Reports.
  const timescale = resolvePrintZoom(setupWith({ size: "A4", orientation: "landscape", scaling: { mode: "fit-timescale", wide: 2 } }), {
    widthPx: boxWidthMm * pxPerMm * 2,
    heightPx: 20000,
  });
  assert.equal(timescale.percent, 100, "a tall timescale still fits two pages wide at normal size");
  const report = resolvePrintZoom(setupWith({ scaling: { mode: "fit-timescale", wide: 2 } }), { widthPx: 2000, heightPx: 2000 }, "report");
  assert.deepEqual(report, { percent: 100, basis: "help:fit-timescale-not-for-reports" });

  // The resolved number always stays inside the band the dialog's arrows span.
  const crushed = resolvePrintZoom(setupWith({ scaling: { mode: "fit-pages", wide: 1, tall: 1 } }), { widthPx: 4_000_000, heightPx: 4_000_000 });
  assert.equal(crushed.percent, 10);
  const tiny = resolvePrintZoom(setupWith({ scaling: { mode: "fit-pages", wide: 20, tall: 20 } }), { widthPx: 10, heightPx: 10 });
  assert.equal(tiny.percent, 400);
});

test("applying page setup upserts one style element instead of stacking copies", () => {
  const doc = fakeDocument();
  applyPageSetup(setupWith({}), doc as unknown as Document, { widthPx: 1000, heightPx: 1000 });
  assert.equal(doc.head.children.length, 1);
  applyPageSetup(setupWith({ size: "A5", orientation: "portrait", scaling: { mode: "percent", percent: 120 } }), doc as unknown as Document, { widthPx: 1000, heightPx: 1000 });
  assert.equal(doc.head.children.length, 1, "a second apply must replace the first rule");
  assert.ok(doc.head.children[0].textContent.includes("size: A5 portrait"));
  assert.ok(doc.head.children[0].textContent.includes("zoom: 120%"), doc.head.children[0].textContent);
  // The resolved zoom and its reason ride on the element, so a reader sees the decision, not just CSS.
  assert.equal(doc.head.children[0].dataset.cubiPageSetupZoom, "120");
  assert.equal(doc.head.children[0].dataset.cubiPageSetupMode, "percent");
  assert.equal(doc.head.children[0].dataset.cubiPageSetupBasis, "declared");

  // No document (unit run, server render) still returns the CSS without throwing.
  assert.equal(PAGE_SETUP_SIZES.includes("Tabloid"), true);
  assert.match(applyPageSetup(DEFAULT_PAGE_SETUP, null), /@page/);
});

test("the form reader keeps the current contract when a field drifts", () => {
  const form = new FormData();
  form.set("pageSetupSize", "Legal");
  form.set("pageSetupOrientation", "portrait");
  form.set("pageSetupScalingMode", "percent");
  form.set("pageSetupScalingPercent", "85");
  form.set("pageSetupMarginTop", "8");
  form.set("pageSetupMarginRight", "9");
  form.set("pageSetupMarginBottom", "10");
  form.set("pageSetupMarginLeft", "11");
  assert.deepEqual(readPageSetupForm(form, DEFAULT_PAGE_SETUP), {
    size: "Legal",
    orientation: "portrait",
    margins: { top: 8, right: 9, bottom: 10, left: 11 },
    scaling: { mode: "percent", percent: 85 },
  });

  // Only the selected mode's fields submit: the others are disabled, so a stale number in the
  // margins tab cannot overwrite the mode the user chose.
  const fitForm = new FormData();
  fitForm.set("pageSetupScalingMode", "fit-pages");
  fitForm.set("pageSetupFitWide", "3");
  fitForm.set("pageSetupFitTall", "2");
  assert.deepEqual(readPageSetupForm(fitForm, DEFAULT_PAGE_SETUP).scaling, { mode: "fit-pages", wide: 3, tall: 2 });
  const timescaleForm = new FormData();
  timescaleForm.set("pageSetupScalingMode", "fit-timescale");
  timescaleForm.set("pageSetupFitTimescaleWide", "4");
  assert.deepEqual(readPageSetupForm(timescaleForm, DEFAULT_PAGE_SETUP).scaling, { mode: "fit-timescale", wide: 4 });

  const drifted = new FormData();
  drifted.set("pageSetupSize", "Tabloid-X");
  drifted.set("pageSetupOrientation", "diagonal");
  drifted.set("pageSetupScalingMode", "shrink-everything");
  drifted.set("pageSetupScalingPercent", "900");
  drifted.set("pageSetupMarginTop", "900");
  drifted.set("pageSetupMarginLeft", "abc");
  const previous = setupWith({
    size: "A4",
    orientation: "landscape",
    margins: { top: 10, right: 10, bottom: 10, left: 10 },
    scaling: { mode: "percent", percent: 90 },
  });
  assert.deepEqual(readPageSetupForm(drifted, previous), previous);
});

test("the label the button and the dialog share states the real effect", () => {
  assert.equal(formatPageSetupLabel(DEFAULT_PAGE_SETUP), "A4 landscape · 10/10/10/10 mm · 100%");
  assert.equal(formatPageSetupScalingLabel({ mode: "percent", percent: 75 }), "75%");
  assert.equal(formatPageSetupScalingLabel({ mode: "fit-pages", wide: 2, tall: 3 }), "fit 2x3");
  assert.equal(formatPageSetupScalingLabel({ mode: "fit-timescale", wide: 4 }), "fit timescale 4");
  assert.equal(formatPageSetupLabel(setupWith({ scaling: { mode: "fit-pages", wide: 2, tall: 1 } })), "A4 landscape · 10/10/10/10 mm · fit 2x1");
});

/**
 * A document that is only a head, a body and an html element - enough to hold what CB-30 writes, and
 * small enough that an assertion about a band says what actually happened to a node.
 */
function fakeElement(tag: string): any {
  const element: any = {
    tag,
    children: [],
    attrs: {} as Record<string, string>,
    dataset: {} as Record<string, string>,
    className: "",
    textContent: "",
    parent: null as any,
    setAttribute(key: string, value: string) {
      element.attrs[key] = value;
      if (key.startsWith("data-")) element.dataset[key.slice(5).replace(/-([a-z])/g, (_m, c) => c.toUpperCase())] = value;
    },
    getAttribute(key: string) {
      return element.attrs[key] ?? null;
    },
    appendChild(child: any) {
      child.parent = element;
      element.children.push(child);
      return child;
    },
    insertBefore(child: any, reference: any) {
      const at = reference ? element.children.indexOf(reference) : -1;
      child.parent = element;
      if (at < 0) element.children.push(child);
      else element.children.splice(at, 0, child);
      return child;
    },
    remove() {
      if (!element.parent) return;
      const at = element.parent.children.indexOf(element);
      if (at >= 0) element.parent.children.splice(at, 1);
      element.parent = null;
    },
    querySelector(selector: string) {
      const tag = /^[a-z]+/.exec(selector)?.[0] ?? null;
      const conditions = [...selector.matchAll(/\[([\w-]+)(?:="([^"]+)")?\]/g)].map((match) => ({
        name: match[1],
        value: match[2] ?? null,
      }));
      const matches = (node: any) =>
        (!tag || node.tag === tag) && conditions.every((c) => (c.value === null ? c.name in node.attrs : node.attrs[c.name] === c.value));
      const walk = (node: any): any => {
        for (const child of node.children) {
          if (matches(child)) return child;
          const deeper = walk(child);
          if (deeper) return deeper;
        }
        return null;
      };
      return walk(element);
    },
  };
  return element;
}

function fakePrintDocument() {
  const html = fakeElement("html");
  const head = fakeElement("head");
  const body = fakeElement("body");
  html.appendChild(head);
  html.appendChild(body);
  return {
    documentElement: html,
    head,
    body,
    createElement: (tag: string) => fakeElement(tag),
  };
}

function headerBand(overrides: Partial<PageSetupBand> = {}): PageSetupBand {
  return { ...defaultPageSetupBand(), subjects: ["project-name"], ...overrides };
}

/** The markup helpers are typed against the DOM; the fake node below carries the same attributes. */
function fakeNode(value: HTMLElement | null): any {
  return value as any;
}

/** Node's FormData copies only from a form element, so a variant is built entry by entry. */
function copyForm(source: FormData, overrides: Record<string, string> = {}): FormData {
  const next = new FormData();
  source.forEach((value, key) => next.set(key, key in overrides ? overrides[key] : String(value)));
  for (const [key, value] of Object.entries(overrides)) next.set(key, value);
  return next;
}

test("a band stores only what Help's tab asks for and rejects what it cannot mean", () => {
  const band = headerBand({ sections: 3, subjects: ["project-name", "data-date", "printed-date"], dividerLines: true, heightIn: 0.75, offsetMm: 4 });
  assert.deepEqual(parsePageSetup(setupWith({ header: band }))?.header, band, "a band survives the round trip unchanged");
  assert.deepEqual(Object.keys(parsePageSetup(setupWith({})) ?? {}), ["size", "orientation", "margins", "scaling"], "no band tab means no band keys in the record");

  for (const bad of [
    { ...band, sections: 2 },
    { ...band, sections: 4 },
    { ...band, sections: 0 },
    { ...band, includeOn: "odd-pages" },
    { ...band, heightIn: 0.4 },
    { ...band, heightIn: 0 },
    { ...band, heightIn: 2.25 },
    { ...band, subjects: ["project-name", "data-date"] },
    { ...band, subjects: ["project-name", "data-date", "page-number"] },
    { ...band, subjects: "project-name" },
    { ...band, dividerLines: "yes" },
    { ...band, offsetMm: 61 },
    { ...band, offsetMm: 10.5 },
    "header",
  ]) {
    assert.equal(parsePageSetup(setupWith({ header: bad as never })), null, `accepted ${JSON.stringify(bad)}`);
  }
  // An explicit null is the record a band tab cleared writes, and it reads back as no band rather
  // than as a defect that throws the paper choices away with it.
  assert.deepEqual(parsePageSetup(setupWith({ header: null as never })), setupWith({}));

  // The page choices are the side's own: Help puts the header before the details on the first page and
  // the footer after them on the last (pages.txt:38702-38704), so neither side offers the other's.
  assert.equal(parsePageSetup(setupWith({ header: headerBand({ includeOn: "last-page" as never }) })), null);
  assert.equal(parsePageSetup(setupWith({ footer: headerBand({ includeOn: "first-page" as never }) })), null);
  assert.ok(parsePageSetup(setupWith({ footer: headerBand({ includeOn: "last-page" }) }))?.footer);
  assert.deepEqual(pageSetupIncludeOnOptions("header"), ["all-pages", "first-page"]);
  assert.deepEqual(pageSetupIncludeOnOptions("footer"), ["all-pages", "last-page"]);
});

test("the band rules the print pass reads repeat on every sheet or sit in the flow", () => {
  const margins = { top: 10, right: 12, bottom: 13, left: 14 };
  const fixed = pageSetupBandCss("header", headerBand({ offsetMm: 4, heightIn: 0.5 }), margins);
  assert.deepEqual(fixed, [
    '  [data-cubi-print-band="header"] { display: flex; position: fixed; top: 4mm; left: 14mm; right: 12mm; height: 0.5in; }',
  ]);
  // A first-page band has to be in the flow, because a fixed element repeats; the distance from the
  // paper edge is reached through the page margin, which is where the negative value comes from.
  const flow = pageSetupBandCss("header", headerBand({ includeOn: "first-page", offsetMm: 4 }), margins);
  assert.match(flow[0] ?? "", /position: static/);
  assert.match(flow[0] ?? "", /margin-top: -6mm/, "4mm from the edge with a 10mm top margin is -6mm through it");
  const footer = pageSetupBandCss("footer", headerBand({ includeOn: "last-page", offsetMm: 20 }), margins);
  assert.match(footer[0] ?? "", /\[data-cubi-print-band="footer"\]/);
  assert.match(footer[0] ?? "", /margin-bottom: 7mm/, "20mm from the bottom edge past a 13mm bottom margin");
  // Nothing chosen means nothing written, which is what keeps an untouched setup byte-identical.
  assert.deepEqual(pageSetupBandCss("header", defaultPageSetupBand(), margins), []);
  assert.deepEqual(pageSetupBandCss("header", undefined, margins), []);

  const css = pageSetupCss(setupWith({ header: headerBand(), footer: headerBand({ includeOn: "last-page", subjects: ["data-date"] }) }), null);
  assert.ok(css.includes('[data-cubi-print-band="header"]'), css);
  assert.ok(css.includes('[data-cubi-print-band="footer"]'), css);
  assert.ok(css.indexOf("@page") < css.indexOf('[data-cubi-print-band="header"]'), "the page rule is written before the bands");
  // The untouched contract writes the same bytes it did before the tabs existed.
  assert.equal(pageSetupCss(DEFAULT_PAGE_SETUP), "@media print {\n  @page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }\n}");
});

test("the band node carries the sections the dialog authored", () => {
  const doc = fakePrintDocument();
  const node = pageSetupBandMarkup(doc, "header", headerBand({ sections: 2, subjects: ["project-name", "data-date"], dividerLines: true }), {
    "project-name": "Robotics Pilot",
    "data-date": "2026-10-12",
  });
  assert.ok(node);
  assert.equal(fakeNode(node).attrs["data-cubi-print-band"], "header");
  assert.equal(fakeNode(node).attrs["data-cubi-print-flow"], "fixed");
  assert.equal(fakeNode(node).attrs["data-cubi-print-dividers"], "on");
  assert.equal(fakeNode(node).children.length, 2);
  assert.equal(fakeNode(node).children[0].textContent, "Robotics Pilot");
  assert.equal(fakeNode(node).children[1].textContent, "2026-10-12");
  assert.equal(fakeNode(node).children[1].attrs["data-cubi-print-subject"], "data-date");
  // A subject the application has not resolved prints as an empty section, not as a guess.
  const missing = pageSetupBandMarkup(doc, "header", headerBand(), {});
  assert.equal(fakeNode(missing).children[0].textContent, "");
  // A band with nothing in it has no node at all.
  assert.equal(pageSetupBandMarkup(doc, "header", defaultPageSetupBand(), { "project-name": "x" }), null);
  assert.equal(pageSetupBandMarkup(doc, "footer", undefined, { "project-name": "x" }), null);
});

test("applying page setup writes the bands into the body and takes them out again", () => {
  const doc = fakePrintDocument();
  const values = { "project-name": "Robotics Pilot", "data-date": "2026-10-12" };
  applyPageSetup(setupWith({ header: headerBand(), footer: headerBand({ includeOn: "last-page", subjects: ["data-date"] }) }), doc as unknown as Document, { widthPx: 1000, heightPx: 1000 }, values);
  assert.equal(doc.body.children.length, 2, "one band each side");
  assert.equal(doc.body.children[0].attrs["data-cubi-print-band"], "header", "the header is the first thing on the sheet");
  assert.equal(doc.body.children[1].attrs["data-cubi-print-band"], "footer");
  assert.equal(doc.head.children.length, 1);
  assert.equal(doc.head.children[0].dataset.cubiPageSetupHeader, "on");
  assert.equal(doc.head.children[0].dataset.cubiPageSetupFooter, "on");

  // Applying the same setup twice replaces the bands; it does not stack a second header on the page.
  applyPageSetup(setupWith({ header: headerBand(), footer: headerBand({ includeOn: "last-page", subjects: ["data-date"] }) }), doc as unknown as Document, { widthPx: 1000, heightPx: 1000 }, values);
  assert.equal(doc.body.children.length, 2);
  assert.equal(doc.head.children.length, 1);

  // Clearing the header takes its node out, so a print after the change cannot still carry it.
  applyPageSetup(setupWith({ header: defaultPageSetupBand(), footer: headerBand({ includeOn: "last-page", subjects: ["data-date"] }) }), doc as unknown as Document, { widthPx: 1000, heightPx: 1000 }, values);
  assert.deepEqual(doc.body.children.map((child: any) => child.attrs["data-cubi-print-band"]), ["footer"]);
  assert.equal(doc.head.children[0].dataset.cubiPageSetupHeader, "off");

  // A caller that never mentions bands leaves the document exactly as it found it.
  const quiet = fakePrintDocument();
  applyPageSetup(setupWith({ header: headerBand() }), quiet as unknown as Document, { widthPx: 1000, heightPx: 1000 });
  assert.equal(quiet.body.children.length, 0);
  assert.match(quiet.head.children[0].textContent, /data-cubi-print-band="header"/, "the rule is still the contract; only the node needs a value");
});

test("the band tab keeps the stored band when a field drifts", () => {
  const form = new FormData();
  form.set("pageSetupSize", "A4");
  form.set("pageSetupOrientation", "landscape");
  form.set("pageSetupScalingMode", "percent");
  form.set("pageSetupScalingPercent", "100");
  form.set("pageSetupMarginTop", "10");
  form.set("pageSetupMarginRight", "10");
  form.set("pageSetupMarginBottom", "10");
  form.set("pageSetupMarginLeft", "10");
  // Untouched band tabs: the record is the paper contract and nothing else.
  assert.deepEqual(readPageSetupForm(form, DEFAULT_PAGE_SETUP), DEFAULT_PAGE_SETUP);

  form.set("pageSetupHeaderSections", "2");
  form.set("pageSetupHeaderIncludeOn", "first-page");
  form.set("pageSetupHeaderHeightIn", "0.75");
  form.set("pageSetupHeaderSubject1", "project-name");
  form.set("pageSetupHeaderSubject2", "data-date");
  form.set("pageSetupHeaderDividers", "on");
  form.set("pageSetupHeaderOffsetMm", "6");
  form.set("pageSetupFooterSections", "1");
  form.set("pageSetupFooterIncludeOn", "last-page");
  form.set("pageSetupFooterHeightIn", "0.5");
  form.set("pageSetupFooterSubject1", "printed-date");
  form.set("pageSetupFooterDividers", "off");
  form.set("pageSetupFooterOffsetMm", "5");
  const read = readPageSetupForm(form, DEFAULT_PAGE_SETUP);
  assert.deepEqual(read.header, {
    sections: 2, includeOn: "first-page", heightIn: 0.75, subjects: ["project-name", "data-date"], dividerLines: true, offsetMm: 6,
  });
  assert.deepEqual(read.footer, {
    sections: 1, includeOn: "last-page", heightIn: 0.5, subjects: ["printed-date"], dividerLines: false, offsetMm: 5,
  });
  // The whole record still parses, because the form writes a contract the reader accepts.
  assert.deepEqual(parsePageSetup(read), read);

  // A section count of two hides the third subject select, so its stale value is not read at all.
  const stale = copyForm(form, { pageSetupHeaderSubject3: "user-name" });
  assert.deepEqual(readPageSetupForm(stale, read).header?.subjects, ["project-name", "data-date"]);

  const drifted = new FormData();
  drifted.set("pageSetupHeaderSections", "9");
  drifted.set("pageSetupHeaderIncludeOn", "every-other-page");
  drifted.set("pageSetupHeaderHeightIn", "17");
  drifted.set("pageSetupHeaderSubject1", "printer-driver");
  drifted.set("pageSetupHeaderOffsetMm", "600");
  assert.deepEqual(readPageSetupForm(drifted, read).header, read.header, "a field the dialog does not offer cannot overwrite the band");

  // Unchecking the divider box leaves only the hidden "off" that rides beside the checkbox, so the
  // reader sees a value rather than an absence it would have to guess about.
  const off = copyForm(form, { pageSetupHeaderDividers: "off" });
  assert.equal(readPageSetupForm(off, read).header?.dividerLines, false);
});

test("a ticked divider box wins over the hidden input that shares its name", () => {
  // The Markup is `<input type="hidden" … value="off">` followed by `<input type="checkbox" … value="on">`
  // with the SAME name (workspace-dialogs.ts:1509-1510, pinned as markup by
  // workspace-desktop-shell.test.ts:377), because a checkbox has to submit something when unticked.
  // `new FormData(form)` therefore carries two entries for the field when the box is ticked and one
  // when it is not. `data.get()` answers the first, so a reader built on `get` sees "off" in both
  // states: the tab's own preview moves, the printed band never does, and Help's "Show Section Divider
  // Lines" (pages.txt:32474) is a dead control. This test carries the two-entry shape the DOM produces
  // rather than the single-entry shape a hand-made form gets to have.
  const page = new FormData();
  page.set("pageSetupSize", "A4");
  page.set("pageSetupOrientation", "landscape");
  page.set("pageSetupScalingMode", "percent");
  page.set("pageSetupScalingPercent", "100");
  for (const [key, value] of Object.entries({ top: 12, right: 16, bottom: 9, left: 14 })) {
    page.set(`pageSetupMargin${key[0].toUpperCase()}${key.slice(1)}`, String(value));
  }
  page.set("pageSetupHeaderSections", "2");
  page.set("pageSetupHeaderSubject1", "project-name");
  page.set("pageSetupHeaderSubject2", "data-date");
  page.set("pageSetupFooterSections", "2");
  page.set("pageSetupFooterSubject1", "printed-date");
  page.set("pageSetupFooterSubject2", "data-date");

  const ticked = new FormData();
  ticked.append("pageSetupHeaderDividers", "off");
  ticked.append("pageSetupHeaderDividers", "on");
  ticked.append("pageSetupFooterDividers", "off");
  for (const [key, value] of page.entries()) {
    if (key.endsWith("Dividers")) continue;
    ticked.append(key, String(value));
  }
  assert.deepEqual(
    [readPageSetupForm(ticked, DEFAULT_PAGE_SETUP).header?.dividerLines, readPageSetupForm(ticked, DEFAULT_PAGE_SETUP).footer?.dividerLines],
    [true, false],
    "the hidden input's \"off\" must not outrank the checkbox that is actually ticked, on either side",
  );

  // The three other shapes the field can arrive in: only the hidden (unticked), a bare "on" (a caller
  // that serialises one value per name), and no field at all (a tab nobody opened).
  const unticked = copyForm(ticked, {});
  unticked.delete("pageSetupHeaderDividers");
  unticked.append("pageSetupHeaderDividers", "off");
  assert.equal(readPageSetupForm(unticked, { ...DEFAULT_PAGE_SETUP, header: headerBand({ dividerLines: true }) }).header?.dividerLines, false, "an unticked box turns dividers off even when the stored band had them on");

  const bare = copyForm(ticked, {});
  bare.delete("pageSetupFooterDividers");
  bare.append("pageSetupFooterDividers", "on");
  assert.equal(readPageSetupForm(bare, DEFAULT_PAGE_SETUP).footer?.dividerLines, true);

  const absent = copyForm(ticked, {});
  absent.delete("pageSetupHeaderDividers");
  absent.delete("pageSetupFooterDividers");
  const kept = { ...DEFAULT_PAGE_SETUP, header: headerBand({ dividerLines: true }), footer: headerBand({ dividerLines: false }) };
  assert.equal(readPageSetupForm(absent, kept).header?.dividerLines, true, "a band tab nobody touched keeps what was stored");
  assert.equal(readPageSetupForm(absent, kept).footer?.dividerLines, false);
});

test("the band geometry is reported in millimetres, including when it crosses the margin", () => {
  const margins = { top: 10, right: 10, bottom: 10, left: 10 };
  const inside = pageSetupBandGeometry("header", headerBand({ offsetMm: 2, heightIn: 0.25 }), margins);
  assert.equal(inside?.startMm, 2);
  assert.equal(inside?.endMm, 8.4, "0.25in is 6.4mm");
  assert.equal(inside?.overlaps, false, "a band that ends before the top margin leaves the text alone");
  const crossing = pageSetupBandGeometry("header", headerBand({ offsetMm: 5, heightIn: 0.5 }), margins);
  assert.equal(crossing?.overlaps, true);
  assert.match(formatPageSetupBandReadout("header", headerBand({ offsetMm: 5, heightIn: 0.5 }), margins), /crosses the top margin at 10 mm/);
  assert.equal(formatPageSetupBandReadout("header", defaultPageSetupBand(), margins), "prints nothing");
  assert.equal(pageSetupBandGeometry("header", undefined, margins), null);
  // The select is Help's list of inch values, and it spans the band the module accepts.
  assert.deepEqual(pageSetupBandHeightOptions(), [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]);
});

// CB-31 — the Options tab (`pages.txt:33649-33682`). The corpus names no date kinds ("the type of
// date or a custom date", `:33650-33651`); the four offered kinds are the charter's DOCUMENTED
// DIVERGENCE 1, and the shipped print marks are its DOCUMENTED DIVERGENCE 2.

test("CB-31: a drifted Options block is rejected whole, never printed half", () => {
  const raw = (): Record<string, unknown> => JSON.parse(JSON.stringify(DEFAULT_PAGE_SETUP));
  // A record written before this tab existed reads back as the same record: the block's absence is
  // the shipped defaults, not a defect.
  assert.equal(parsePageSetup(raw())!.options, undefined);
  // The print block is a partial record by design - only the keys the user moved are stored.
  const partial = raw();
  partial.options = { print: { gridLines: false } };
  assert.deepEqual(parsePageSetup(partial)!.options, { print: { gridLines: false } });
  for (const options of [
    { timescaleStart: { kind: "custom", date: "2026-02-30" } }, // not a real calendar day
    { timescaleStart: { kind: "data-date", date: "2026-01-01" } }, // a named kind carries no day
    { timescaleFinish: { kind: "sidereal" } }, // not one of the offered kinds
    { print: { gridColumn: true } }, // drifted print key
    { print: { gridLines: "off" } }, // not a boolean
    { breakPageEveryGroup: "on" }, // not a boolean
  ]) {
    const drifted = raw();
    drifted.options = options;
    assert.equal(parsePageSetup(drifted), null, JSON.stringify(options));
  }
});

test("CB-31: a custom date is a real calendar day in ISO form", () => {
  assert.equal(isPageSetupIsoDay("2026-02-28"), true);
  assert.equal(isPageSetupIsoDay("2026-02-29"), false, "2026 is not a leap year");
  assert.equal(isPageSetupIsoDay("2024-02-29"), true);
  assert.equal(isPageSetupIsoDay("2026-13-01"), false);
  assert.equal(isPageSetupIsoDay("2026-3-1"), false, "ISO form only");
  assert.equal(isPageSetupIsoDay(20260228), false);
});

test("CB-31: the form reader keeps the stored choice unless the control speaks", () => {
  // A half-filled custom date is not a choice (`:33654-33658`) - the stored bound stays.
  const previous = { ...DEFAULT_PAGE_SETUP, options: { timescaleStart: { kind: "data-date" as const } } };
  const halfFilled = new FormData();
  halfFilled.set("pageSetupTimescaleStartKind", "custom");
  halfFilled.set("pageSetupTimescaleStartDate", "2026-02-30");
  assert.deepEqual(readPageSetupForm(halfFilled, previous).options?.timescaleStart, { kind: "data-date" });
  // A real custom day stores; a named kind stores with no day of its own.
  const custom = new FormData();
  custom.set("pageSetupTimescaleStartKind", "custom");
  custom.set("pageSetupTimescaleStartDate", "2026-02-28");
  assert.deepEqual(readPageSetupForm(custom, DEFAULT_PAGE_SETUP).options?.timescaleStart, { kind: "custom", date: "2026-02-28" });
  const named = new FormData();
  named.set("pageSetupTimescaleStartKind", "project-start");
  assert.deepEqual(readPageSetupForm(named, DEFAULT_PAGE_SETUP).options?.timescaleStart, { kind: "project-start" });
  // A control the current view disables submits nothing and keeps the stored value - clearing the
  // Gantt in a Gantt layout and then switching to a table-only layout must not write it away.
  const kept = { ...DEFAULT_PAGE_SETUP, options: { print: { ganttChart: false } } };
  assert.deepEqual(readPageSetupForm(new FormData(), kept).options?.print, { ganttChart: false });
});

test("CB-31: a cleared type is the unbounded default and cannot resurrect the old bound", () => {
  const cleared = new FormData();
  cleared.set("pageSetupTimescaleStartKind", "");
  // Explicitly cleared while other marks moved: the null is stored next to them.
  const previous = {
    ...DEFAULT_PAGE_SETUP,
    options: { timescaleStart: { kind: "data-date" as const }, print: { gridLines: false } },
  };
  assert.deepEqual(readPageSetupForm(cleared, previous).options, {
    timescaleStart: null,
    print: { gridLines: false },
  });
  // Cleared with nothing else moved: the record shrinks to no options at all.
  const onlyBound = { ...DEFAULT_PAGE_SETUP, options: { timescaleStart: { kind: "data-date" as const } } };
  assert.equal(readPageSetupForm(cleared, onlyBound).options, undefined);
  // An untouched tab cannot grow the record: checkboxes at their shipped marks store nothing.
  const untouched = new FormData();
  untouched.append("pageSetupPrintActivityTable", "off");
  untouched.append("pageSetupPrintActivityTable", "on");
  untouched.append("pageSetupPrintAllColumns", "off");
  untouched.append("pageSetupPrintGridLines", "off");
  untouched.append("pageSetupPrintGridLines", "on");
  untouched.append("pageSetupPrintGanttChart", "off");
  untouched.append("pageSetupPrintGanttChart", "on");
  untouched.append("pageSetupPrintProfile", "off");
  untouched.append("pageSetupPrintProfile", "on");
  untouched.append("pageSetupPrintSpreadsheet", "off");
  untouched.append("pageSetupPrintSpreadsheet", "on");
  untouched.append("pageSetupPrintTraceLogic", "off");
  untouched.append("pageSetupPrintTraceLogic", "on");
  assert.equal(readPageSetupForm(untouched, DEFAULT_PAGE_SETUP).options, undefined);
  assert.equal(isDefaultPageSetupOptions({ print: { ...PAGE_SETUP_PRINT_DEFAULTS } }), true);
  // One mark moved is the only key stored.
  const moved = new FormData();
  moved.append("pageSetupPrintGridLines", "off");
  assert.deepEqual(readPageSetupForm(moved, DEFAULT_PAGE_SETUP).options, { print: { gridLines: false } });
});

test("CB-31: only getAll tells the ticked checkbox from the unticked one", () => {
  const previous = { ...DEFAULT_PAGE_SETUP, options: { print: { gridLines: false, ganttChart: false } } };
  const ticked = new FormData();
  ticked.append("pageSetupPrintGridLines", "off"); // the hidden pair's first value
  ticked.append("pageSetupPrintGridLines", "on");
  assert.deepEqual(
    readPageSetupForm(ticked, previous).options?.print,
    { gridLines: true, ganttChart: false },
    "the ticked box wins; the key the disabled control kept stays",
  );
  const unticked = new FormData();
  unticked.append("pageSetupPrintGridLines", "off");
  assert.deepEqual(readPageSetupForm(unticked, previous).options?.print, { gridLines: false, ganttChart: false });
  // Break Page Every Group (`:33680-33681`) follows the same hidden pair.
  const breakOn = new FormData();
  breakOn.append("pageSetupBreakPageEveryGroup", "off");
  breakOn.append("pageSetupBreakPageEveryGroup", "on");
  assert.deepEqual(readPageSetupForm(breakOn, DEFAULT_PAGE_SETUP).options, { breakPageEveryGroup: true });
  const breakOff = new FormData();
  breakOff.append("pageSetupBreakPageEveryGroup", "off");
  assert.equal(readPageSetupForm(breakOff, DEFAULT_PAGE_SETUP).options, undefined, "off is the shipped position");
});

test("CB-31: the Timescale window resolves each bound to a day floor or day ceil", () => {
  // A Start bound is the first millisecond of its day and a Finish bound the last - a Finish of
  // "2026-03-07" includes the data of March 7 (`:33654-33658`).
  const window = resolvePageSetupTimescaleWindow({
    timescaleStart: { kind: "custom", date: "2026-03-05" },
    timescaleFinish: { kind: "custom", date: "2026-03-07" },
  })!;
  assert.equal(window.start?.ms, new Date(2026, 2, 5).getTime());
  assert.equal(window.start?.date, "2026-03-05");
  assert.equal(window.start?.basis, "custom");
  assert.equal(window.finish?.ms, new Date(2026, 2, 7, 23, 59, 59, 999).getTime());
  assert.equal(window.finish?.date, "2026-03-07");
  // The named kinds resolve against the project data the caller holds.
  const context = {
    projectStartMs: new Date(2026, 0, 15, 13, 30).getTime(),
    projectFinishMs: new Date(2026, 1, 20, 6, 15).getTime(),
    dataDateMs: new Date(2026, 1, 10, 18, 0).getTime(),
  };
  const named = resolvePageSetupTimescaleWindow(
    { timescaleStart: { kind: "project-start" }, timescaleFinish: { kind: "project-finish" } },
    context,
  )!;
  assert.equal(named.start?.ms, new Date(2026, 0, 15).getTime());
  assert.equal(named.start?.date, "2026-01-15", "the read-out shows the day the instant stands for");
  assert.equal(named.start?.basis, "project-start");
  assert.equal(named.finish?.ms, new Date(2026, 1, 20, 23, 59, 59, 999).getTime());
  assert.equal(named.finish?.basis, "project-finish");
  assert.equal(resolvePageSetupTimescaleWindow({ timescaleStart: { kind: "data-date" } }, context)!.start?.date, "2026-02-10");
  // A kind whose data is missing stays unbounded rather than inventing an edge - and when no
  // bound resolves at all, the module carries no window, because unbounded on both sides and
  // unwindowed are the same print.
  assert.equal(resolvePageSetupTimescaleWindow({ timescaleStart: { kind: "project-start" } }, {}), null);
  // The two sides are independent: one Start prints from that day to the end of the timescale.
  const oneSide = resolvePageSetupTimescaleWindow({ timescaleStart: { kind: "custom", date: "2026-03-05" } })!;
  assert.equal(oneSide.start?.date, "2026-03-05");
  assert.equal(oneSide.finish, null);
  // No bounds at all is no window.
  assert.equal(resolvePageSetupTimescaleWindow({}, {}), null);
  assert.equal(resolvePageSetupTimescaleWindow(undefined, {}), null);
});

test("CB-31: the Options tab never moves a single byte of pageSetupCss", () => {
  // The print choices ride render-time DOM stamps and styles.css (`:33660-33677`); injected CSS
  // would also reach the downloaded report, whose generated DOM never carries these stamps.
  const moved = {
    ...DEFAULT_PAGE_SETUP,
    options: {
      timescaleStart: { kind: "custom" as const, date: "2026-03-05" },
      timescaleFinish: { kind: "project-finish" as const },
      print: { gridLines: false, allColumns: true },
      breakPageEveryGroup: true,
    },
  };
  assert.equal(pageSetupCss(moved), pageSetupCss(DEFAULT_PAGE_SETUP));
  assert.equal(pageSetupCss(moved), pageSetupCss({ ...DEFAULT_PAGE_SETUP }));
});

test("CB-31: a print mark resolves to the stored choice or the shipped one", () => {
  assert.deepEqual(resolvePageSetupPrint(undefined), PAGE_SETUP_PRINT_DEFAULTS);
  const resolved = resolvePageSetupPrint({ print: { gridLines: false, allColumns: true } });
  assert.equal(resolved.gridLines, false);
  assert.equal(resolved.allColumns, true);
  assert.equal(resolved.activityTable, true, "a key the record never moved keeps its shipped mark");
  assert.equal(isDefaultPageSetupOptions({ timescaleStart: null, timescaleFinish: null }), true, "a cleared bound is the unbounded default");
  assert.equal(isDefaultPageSetupOptions({ timescaleStart: { kind: "project-start" } }), false);
  assert.equal(isDefaultPageSetupOptions({ breakPageEveryGroup: true }), false);
});

test("CB-31: the Print checkboxes follow the panes the current view carries", () => {
  // The table trio needs the Activity Table (`:33661-33663`); the Gantt checkbox needs the Gantt
  // Chart (`:33664`).
  assert.deepEqual(pageSetupPrintAvailability("table-only", "details"), {
    activityTable: true, allColumns: true, gridLines: true,
    ganttChart: false, profile: false, spreadsheet: false, traceLogic: false,
  });
  assert.deepEqual(pageSetupPrintAvailability("table-gantt", "usage-spreadsheet"), {
    activityTable: true, allColumns: true, gridLines: true,
    ganttChart: true, profile: false, spreadsheet: true, traceLogic: false,
  });
  // Trace Logic hangs under the Activity Network (`:33674-33675`).
  assert.deepEqual(pageSetupPrintAvailability("activity-network", "trace-logic"), {
    activityTable: false, allColumns: false, gridLines: false,
    ganttChart: false, profile: false, spreadsheet: false, traceLogic: true,
  });
  // Profile is available when the profile is in the current layout (`:33665-33666`).
  assert.equal(pageSetupPrintAvailability("table-gantt", "usage-profile").profile, true);
  assert.equal(pageSetupPrintAvailability(null, "usage-profile").profile, false);
  // Spreadsheet needs the bottom spreadsheet AND the Gantt on top (`:33667-33670`).
  assert.equal(pageSetupPrintAvailability("table-only", "usage-spreadsheet").spreadsheet, false, "the Gantt is not on screen");
  // ACT-015: with the spreadsheet moved to the top layout (Ch.7 :19680, printed p.37 of 48) the same
  // mark governs it, so the checkbox exists there too - the documented divergence in
  // `pageSetupPrintAvailability`. The Activity Table still prints beside it, the Gantt no longer does.
  assert.deepEqual(pageSetupPrintAvailability("activity-usage-spreadsheet", "details"), {
    activityTable: true, allColumns: true, gridLines: true,
    ganttChart: false, profile: false, spreadsheet: true, traceLogic: false,
  });
  assert.equal(pageSetupPrintAvailability("activity-usage-spreadsheet", "usage-profile").profile, true);
  assert.equal(pageSetupPrintAvailability("activity-usage-spreadsheet", "trace-logic").traceLogic, false);
  // Trace Logic needs the bottom pane of the Activity Network.
  assert.equal(pageSetupPrintAvailability("table-gantt", "trace-logic").traceLogic, false);
  assert.equal(pageSetupPrintAvailability(null, "details").activityTable, false);
});


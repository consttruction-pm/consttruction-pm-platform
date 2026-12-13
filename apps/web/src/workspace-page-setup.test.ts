import assert from "node:assert/strict";
import { test } from "node:test";

import {
  DEFAULT_PAGE_SETUP,
  PAGE_SETUP_PAPER_MM,
  PAGE_SETUP_PRINT_TARGET,
  PAGE_SETUP_PRINT_TARGETS,
  PAGE_SETUP_SIZES,
  REPORT_PRINT_TARGET,
  applyPageSetup,
  formatPageSetupLabel,
  formatPageSetupScalingLabel,
  pageSetupCss,
  pageSetupStorageKey,
  paperSizeDimensions,
  parsePageSetup,
  readPageSetup,
  readPageSetupForm,
  resolvePrintZoom,
  writePageSetup,
  type PageSetup,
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

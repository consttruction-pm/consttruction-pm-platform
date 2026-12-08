import assert from "node:assert/strict";
import { test } from "node:test";

import {
  DEFAULT_PAGE_SETUP,
  PAGE_SETUP_SIZES,
  applyPageSetup,
  formatPageSetupLabel,
  pageSetupCss,
  pageSetupStorageKey,
  parsePageSetup,
  readPageSetup,
  readPageSetupForm,
  writePageSetup,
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
  const children: Array<{ textContent: string; attrs: Record<string, string> }> = [];
  const head = {
    children,
    querySelector(selector: string) {
      const name = selector.slice(selector.indexOf("[") + 1, selector.indexOf("]"));
      return children.find((child) => child.attrs[name] !== undefined) ?? null;
    },
    appendChild(element: { textContent: string; attrs: Record<string, string> }) {
      children.push(element);
      return element;
    },
  };
  return {
    head,
    createElement() {
      const element: {
        textContent: string;
        attrs: Record<string, string>;
        setAttribute: (key: string, value: string) => void;
      } = {
        textContent: "",
        attrs: {},
        setAttribute(key, value) {
          element.attrs[key] = value;
        },
      };
      return element;
    },
  };
}

test("page setup parses only the contracts a browser accepts", () => {
  assert.deepEqual(parsePageSetup(DEFAULT_PAGE_SETUP), DEFAULT_PAGE_SETUP);
  assert.deepEqual(
    parsePageSetup({ size: "Letter", orientation: "portrait", margins: { top: 0, right: 12, bottom: 12, left: 13 } }),
    { size: "Letter", orientation: "portrait", margins: { top: 0, right: 12, bottom: 12, left: 13 } },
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
  ]) {
    assert.equal(parsePageSetup(bad), null, `accepted ${JSON.stringify(bad)}`);
  }
});

test("page setup defaults to the shipped A4 landscape and stays per user and project", () => {
  const storage = memoryStorage();

  assert.deepEqual(readPageSetup("u1", "p1", storage), DEFAULT_PAGE_SETUP);
  assert.notEqual(pageSetupStorageKey("u1", "p1"), pageSetupStorageKey("u1", "p2"));
  assert.notEqual(pageSetupStorageKey("u1", "p1"), pageSetupStorageKey("u2", "p1"));

  writePageSetup("u1", "p1", { size: "A3", orientation: "portrait", margins: { top: 5, right: 6, bottom: 7, left: 8 } }, storage);
  assert.deepEqual(readPageSetup("u1", "p1", storage), {
    size: "A3",
    orientation: "portrait",
    margins: { top: 5, right: 6, bottom: 7, left: 8 },
  });
  // Another profile and another project cannot inherit this paper choice.
  assert.deepEqual(readPageSetup("u2", "p1", storage), DEFAULT_PAGE_SETUP);
  assert.deepEqual(readPageSetup("u1", "p2", storage), DEFAULT_PAGE_SETUP);

  // A corrupted value falls back to the shipped contract instead of guessing.
  storage.store.set(pageSetupStorageKey("u1", "p1"), "{not json");
  assert.deepEqual(readPageSetup("u1", "p1", storage), DEFAULT_PAGE_SETUP);
});

test("page setup writes the @page rules the print pass reads", () => {
  const css = pageSetupCss({
    size: "Letter",
    orientation: "portrait",
    margins: { top: 11, right: 12, bottom: 13, left: 14 },
  });
  assert.match(css, /@media print \{/);
  assert.ok(css.includes("@page { size: Letter portrait; margin: 11mm 12mm 13mm 14mm; }"), css);
  // The default reproduces the stylesheet the app ships with.
  assert.ok(pageSetupCss(DEFAULT_PAGE_SETUP).includes("size: A4 landscape; margin: 10mm 10mm 10mm 10mm;"));
});

test("applying page setup upserts one style element instead of stacking copies", () => {
  const doc = fakeDocument();
  applyPageSetup({ size: "A4", orientation: "landscape", margins: { top: 10, right: 10, bottom: 10, left: 10 } }, doc as unknown as Document);
  assert.equal(doc.head.children.length, 1);
  applyPageSetup({ size: "A5", orientation: "portrait", margins: { top: 4, right: 4, bottom: 4, left: 4 } }, doc as unknown as Document);
  assert.equal(doc.head.children.length, 1, "a second apply must replace the first rule");
  assert.ok(doc.head.children[0].textContent.includes("size: A5 portrait"));

  // No document (unit run, server render) still returns the CSS without throwing.
  assert.equal(PAGE_SETUP_SIZES.includes("Tabloid"), true);
  assert.match(applyPageSetup(DEFAULT_PAGE_SETUP, null), /@page/);
});

test("the form reader keeps the current contract when a field drifts", () => {
  const form = new FormData();
  form.set("pageSetupSize", "Legal");
  form.set("pageSetupOrientation", "portrait");
  form.set("pageSetupMarginTop", "8");
  form.set("pageSetupMarginRight", "9");
  form.set("pageSetupMarginBottom", "10");
  form.set("pageSetupMarginLeft", "11");
  assert.deepEqual(readPageSetupForm(form, DEFAULT_PAGE_SETUP), {
    size: "Legal",
    orientation: "portrait",
    margins: { top: 8, right: 9, bottom: 10, left: 11 },
  });

  const drifted = new FormData();
  drifted.set("pageSetupSize", "Tabloid-X");
  drifted.set("pageSetupOrientation", "diagonal");
  drifted.set("pageSetupMarginTop", "900");
  drifted.set("pageSetupMarginLeft", "abc");
  const previous = { size: "A4", orientation: "landscape", margins: { top: 10, right: 10, bottom: 10, left: 10 } } as const;
  assert.deepEqual(readPageSetupForm(drifted, previous), {
    size: "A4",
    orientation: "landscape",
    margins: { top: 10, right: 10, bottom: 10, left: 10 },
  });
});

test("the label the button and the dialog share states the real effect", () => {
  assert.equal(formatPageSetupLabel(DEFAULT_PAGE_SETUP), "A4 landscape · 10/10/10/10 mm");
});

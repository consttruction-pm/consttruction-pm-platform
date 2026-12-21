// Planted cases for the extraction and stubbing fixes in ws009-check-eval-bodies.mjs. Valid bodies must compile under
// both gates; the broken ones must still fire, which is what proves the two stub shapes did not just mute the gate.
//   node ws009-check-eval-bodies.mjs D:/Temp/ws009-nested-cases.mjs      -> syntaxErrors=2 (the two broken ones)
//   node ws009-run-eval-bodies.mjs  D:/Temp/ws009-nested-cases.mjs       -> the same two, plus the called object literal
import { test } from "node:test";

test("valid: nested template inside an interpolation, the wbs-hierarchy-v26:136 shape", async (page) => {
  await page.evaluate(
    `(async () => {
      const response = await fetch(${JSON.stringify(path)}, {
        method: ${JSON.stringify(method)},
        ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
      });
      return { status: response.status };
    })()`,
    { awaitPromise: true },
  );
});

test("valid: selector built from an interpolation inside a quoted attribute", async (page) => {
  await page.evaluate(`document.querySelector("[data-family='${familyId}'] [role=menuitem]")?.textContent ?? ""`);
});

test("valid: interpolation that expands to a whole statement list", async (page) => {
  await page.evaluate(
    `(() => {
      const node = document.body;
      ${extraLines}
      return { text: node.textContent };
    })()`,
  );
});

test("broken A: the outer body's own string is unterminated, next to a nested template", async (page) => {
  await page.evaluate(
    `(async () => {
      const s = "unterminated;
      ${body === undefined ? "" : `body: ${JSON.stringify(body)},`}
      return s;
    })()`,
  );
});

test("broken B: a paren opened by the outer body never closes", async (page) => {
  await page.evaluate(`(() => { const el = document.querySelector(".x"); return { ok: el.textContent }`);
});

test("the 50721724531 class: compiles cleanly, throws in the browser", async (page) => {
  await page.evaluate(`({ lang: document.documentElement.getAttribute("lang") })()`);
});

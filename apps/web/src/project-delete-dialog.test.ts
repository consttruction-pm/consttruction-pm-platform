import assert from "node:assert/strict";
import test from "node:test";
import {
  mountProjectDeleteDialog,
  projectDeleteDialogHeading,
  projectDeleteDialogMarkup,
} from "./project-delete-dialog.js";

/**
 * Row 89 / SC-41. Help v26 answers the source-delete question in one sentence (engineering-v26
 * pages.txt:15648-15649, printed footer "Page 24 of 61"): "What happens to the reflection when I
 * delete the source project? The link is deleted from the source project field in the reflection."
 * The window below may say that and the two facts the route itself guarantees - the project goes,
 * and a shared reference project is never deleted - so these tests pin the sentences and refuse any
 * extra promise. The live path is apps/web/e2e/project-delete-v26.mjs.
 */

function claims(markup: string): Record<string, string> {
  const found: Record<string, string> = {};
  for (const match of markup.matchAll(/data-project-delete-claim="([\w-]+)">([^<]*)</g)) {
    found[match[1]] = match[2];
  }
  return found;
}

test("the window says p.24's answer and nothing the route does not guarantee", () => {
  const markup = projectDeleteDialogMarkup("en", "TOWER-A", "Tower Block A");
  const said = claims(markup);
  assert.deepEqual(Object.keys(said), ["removes", "reflections", "read-only"]);
  assert.match(said.removes, /removes this project from the register/i);
  assert.match(said.removes, /cannot be undone/i);
  // p.24's exact consequence: the reflection survives, its Source Project field reads empty.
  assert.match(said.reflections, /reflections stay as what-if projects/i);
  assert.match(said.reflections, /Source Project field reads empty/i);
  assert.match(said["read-only"], /shared reference project is read-only/i);
  assert.match(said["read-only"], /never deleted/i);
  // The row the command names, and nothing invented about it.
  assert.match(markup, /data-project-delete-target="true"/);
  assert.match(markup, /<strong>TOWER-A<\/strong>/);
  assert.match(markup, /Tower Block A/);
  assert.doesNotMatch(markup, /merge journal/i);
  assert.doesNotMatch(markup, /undo.*available/i);
});

test("the Persian window names the same three consequences", () => {
  const said = claims(projectDeleteDialogMarkup("fa", "TOWER-A", "برج A"));
  assert.match(said.removes, /حذف، این پروژه را از دفتر حذف می‌کند/);
  assert.match(said.removes, /بازگرداندنی نیست/);
  assert.match(said.reflections, /بازتاب‌های آن به‌عنوان پروژهٔ what-if می‌مانند/);
  assert.match(said.reflections, /فیلد پروژهٔ مبدأشان خالی خوانده می‌شود/);
  assert.match(said["read-only"], /پروژهٔ مرجع مشترک فقط‌خواندنی است و هرگز حذف نمی‌شود/);
  assert.equal(projectDeleteDialogHeading("fa"), "حذف پروژه");
  assert.equal(projectDeleteDialogHeading("en"), "Delete Project");
});

test("a project id that looks like markup cannot escape the window", () => {
  const markup = projectDeleteDialogMarkup(
    "en",
    '<img src=x onerror="alert(1)">',
    '</p><script>alert(2)</script>',
  );
  assert.ok(!markup.includes("<img"));
  assert.ok(!markup.includes("<script"));
  assert.ok(markup.includes("&lt;img"));
  assert.ok(markup.includes("&lt;/p&gt;&lt;script"));
});

// ------------------------------------------------------------- the mounted window
//
// The same minimal DOM the issue navigator drives: elements store attributes, dispatch to their own
// listeners, and answer the one selector this window asks about. It exists to pin the wiring -
// a cancel writes nothing, a confirm closes before it fires, and it fires once - because a delete
// that a double click can race is a delete that removes the wrong row.

type FakeEvent = { type: string; target?: FakeElement };

type FakeElement = {
  tagName: string;
  className: string;
  dataset: Record<string, string>;
  attrs: Record<string, string>;
  innerHTML: string;
  children: FakeElement[];
  parent: FakeElement | null;
  open: boolean;
  shownModal: boolean;
  listeners: Map<string, Array<(event: FakeEvent) => void>>;
  setAttribute: (name: string, value: string) => void;
  append: (...kids: FakeElement[]) => void;
  remove: () => void;
  addEventListener: (type: string, fn: (event: FakeEvent) => void) => void;
  dispatchEvent: (event: FakeEvent) => void;
  closest: (selector: string) => FakeElement | null;
  showModal: () => void;
  close: () => void;
};

function makeElement(tagName: string): FakeElement {
  const el: FakeElement = {
    tagName,
    className: "",
    dataset: {},
    attrs: {},
    innerHTML: "",
    children: [],
    parent: null,
    open: false,
    shownModal: false,
    listeners: new Map(),
    setAttribute: (name, value) => { el.attrs[name] = value; },
    append: (...kids) => {
      for (const kid of kids) {
        kid.parent = el;
        el.children.push(kid);
      }
    },
    remove: () => {
      if (el.parent) el.parent.children = el.parent.children.filter((kid) => kid !== el);
      el.parent = null;
    },
    addEventListener: (type, fn) => {
      el.listeners.set(type, [...(el.listeners.get(type) ?? []), fn]);
    },
    dispatchEvent: (event) => {
      for (const fn of el.listeners.get(event.type) ?? []) fn(event);
    },
    // Nothing is a button until a fabricated button says otherwise.
    closest: () => null,
    showModal: () => { el.open = true; el.shownModal = true; },
    close: () => {
      el.open = false;
      el.dispatchEvent({ type: "close" });
    },
  };
  return el;
}

function withFakeDocument(run: (body: FakeElement) => void): void {
  const body = makeElement("body");
  const created: FakeElement[] = [];
  const document = {
    body,
    createElement: (tag: string) => {
      const el = makeElement(tag);
      created.push(el);
      return el;
    },
    querySelectorAll: (selector: string) =>
      selector === "[data-project-delete-dialog]"
        ? created.filter((el) => el.attrs["data-project-delete-dialog"] !== undefined && el.parent)
        : [],
  };
  const previous = (globalThis as Record<string, unknown>)["document"];
  (globalThis as Record<string, unknown>)["document"] = document;
  try {
    run(body);
  } finally {
    if (previous === undefined) delete (globalThis as Record<string, unknown>)["document"];
    else (globalThis as Record<string, unknown>)["document"] = previous;
  }
}

/** The button row is a string, so the click target is the fabricated button it would hold. */
function actionTarget(action: string): FakeElement {
  const target = makeElement("button");
  target.dataset.projectDeleteAction = action;
  target.closest = () => target;
  return target;
}

function mountWindow(
  body: FakeElement,
  order: string[],
): FakeElement {
  mountProjectDeleteDialog({
    locale: "en",
    projectId: "TOWER-A",
    projectName: "Tower Block A",
    onConfirm: () => { order.push("confirm"); },
    onClosed: () => { order.push("closed"); },
  });
  return body.children[body.children.length - 1];
}

test("the window is a real dialog in the register's own house style", () => {
  withFakeDocument((body) => {
    const order: string[] = [];
    const dialog = mountWindow(body, order);
    assert.equal(dialog.tagName, "dialog");
    assert.equal(dialog.attrs["data-project-delete-dialog"], "TOWER-A");
    assert.equal(dialog.attrs["aria-label"], "Delete Project");
    assert.match(dialog.className, /cp-desktop-dialog/);
    assert.match(dialog.className, /cp-modal-register/);
    assert.equal(dialog.shownModal, true);
    assert.match(dialog.children[0].innerHTML, /data-project-delete-target/);
    assert.match(dialog.children[1].className, /cp-dialog-buttons/);
    assert.match(dialog.children[1].innerHTML, /data-project-delete-action="cancel"/);
    assert.match(dialog.children[1].innerHTML, /class="cp-danger" data-project-delete-action="confirm"/);
    assert.deepEqual(order, []);
  });
});

test("confirm closes the window before the write is issued", () => {
  withFakeDocument((body) => {
    const order: string[] = [];
    const dialog = mountWindow(body, order);
    dialog.dispatchEvent({ type: "click", target: actionTarget("confirm") });
    // An in-flight delete must not stay clickable, so the window is gone by the time onConfirm runs.
    assert.deepEqual(order, ["closed", "confirm"]);
    assert.equal(dialog.parent, null);
    assert.equal(dialog.open, false);
  });
});

test("cancel closes the window and writes nothing", () => {
  withFakeDocument((body) => {
    const order: string[] = [];
    const dialog = mountWindow(body, order);
    dialog.dispatchEvent({ type: "click", target: actionTarget("cancel") });
    assert.deepEqual(order, ["closed"]);
    assert.equal(dialog.parent, null);
  });
});

test("a click that is not a button dismisses nothing and issues nothing", () => {
  withFakeDocument((body) => {
    const order: string[] = [];
    const dialog = mountWindow(body, order);
    // The backdrop: closest() finds no action, so the window stays open (p.24's ask is still ahead).
    dialog.dispatchEvent({ type: "click", target: makeElement("div") });
    assert.deepEqual(order, []);
    assert.equal(dialog.parent, body);
    assert.equal(dialog.open, true);
  });
});

test("mounting twice leaves one window on the page", () => {
  withFakeDocument((body) => {
    const first = mountWindow(body, []);
    const second = mountWindow(body, []);
    assert.equal(body.children.length, 1);
    assert.equal(first.parent, null);
    assert.equal(second.parent, body);
  });
});

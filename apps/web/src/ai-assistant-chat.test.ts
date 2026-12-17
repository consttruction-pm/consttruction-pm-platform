import assert from "node:assert/strict";
import test from "node:test";

import { isAIAssistantChatLocaleSupported, mountAIAssistantChatPanel } from "./ai-assistant-chat.js";
import type { ApiTransport, ProjectContext } from "./client.js";
import { registerWorkspaceLocale } from "./workspace-localization.js";

test("assistant chat is supported for its fully supplied initial language baselines", () => {
  assert.equal(isAIAssistantChatLocaleSupported("en"), true);
  assert.equal(isAIAssistantChatLocaleSupported("en-GB"), true);
  assert.equal(isAIAssistantChatLocaleSupported("fa"), true);
  assert.equal(isAIAssistantChatLocaleSupported("fa-IR"), true);
});

test("assistant chat is not advertised with missing translated labels", () => {
  registerWorkspaceLocale({
    locale: "de",
    displayName: "Deutsch",
    direction: "ltr",
    translations: {
      "aiAssistantChat.title": "Projektassistent",
      "aiAssistantChat.send": "Senden",
    },
  });
  assert.equal(isAIAssistantChatLocaleSupported("de"), false);
});

test("assistant chat accepts a language only when every required label has a translation", () => {
  const keys = [
    "title", "description", "messageLabel", "placeholder", "send", "sending",
    "you", "assistant", "proposalNotice", "readNotice", "readUnconfirmed", "requestFailed",
    "serverUnavailable", "staleRevision", "empty", "privacyNotice",
    "translationsUnavailable",
  ];
  registerWorkspaceLocale({
    locale: "de-DE",
    displayName: "Deutsch",
    direction: "ltr",
    translations: Object.fromEntries(keys.map((key) => [
      `aiAssistantChat.${key}`, `Übersetzt: ${key}`,
    ])),
  });
  assert.equal(isAIAssistantChatLocaleSupported("de-DE"), true);
});


import {
  assistantRecordAwaitsDecision,
  assistantRecordNoticeKind,
  boundedAIAssistantHistory,
} from "./ai-assistant-chat.js";

test("an executed read is not described as a proposal awaiting a decision", () => {
  assert.equal(assistantRecordAwaitsDecision("answer", false), false);
  assert.equal(assistantRecordAwaitsDecision("action_proposal", true), true);
  // A record that still needs approval is a proposal even if it arrived as an answer.
  assert.equal(assistantRecordAwaitsDecision("answer", true), true);
});

test("a read is reported as measured only when it returned a citable result", () => {
  assert.equal(assistantRecordNoticeKind("answer", false, { risks: [] }), "read");
  assert.equal(assistantRecordNoticeKind("answer", false, null), "unconfirmed");
  assert.equal(assistantRecordNoticeKind("answer", false, undefined), "unconfirmed");
  // An approval still waiting on the user keeps its own statement whatever the payload is.
  assert.equal(assistantRecordNoticeKind("action_proposal", true, null), "proposal");
  assert.equal(assistantRecordNoticeKind("action_proposal", true, { id: "A-1" }), "proposal");
});

test("a stored payload outranks emptiness but never outranks an approval gate", () => {
  // The shape the native turn stores for a project whose risk register holds nothing: an empty list
  // with a verified read-back. That is the project's own answer, so the panel may call it a measurement.
  assert.equal(assistantRecordNoticeKind("answer", false,
    { risk_count: 0, returned_count: 0, read_back: { risks: [], verified: true } }), "read");
  assert.equal(assistantRecordNoticeKind("answer", false, {}), "read");
  // A record that declares a decision is still owed keeps the proposal wording even when it carries a
  // payload, so result content cannot talk the panel out of the approval gate.
  assert.equal(assistantRecordNoticeKind("action_proposal", false, { activity_id: "A-9" }), "proposal");
});

test("assistant history skips oversized messages and stays within server bounds", () => {
  const messages = [
    { role: "user" as const, content: "older" },
    { role: "user" as const, content: "x".repeat(4001) },
    { role: "assistant" as const, content: "a".repeat(4000) },
    { role: "user" as const, content: "b".repeat(4000) },
    { role: "assistant" as const, content: "c".repeat(4000) },
  ];
  const history = boundedAIAssistantHistory(messages);
  assert.deepEqual(history.map((entry) => entry.content[0]), ["a", "b", "c"]);
  assert.ok(history.length <= 12);
  assert.ok(history.every((entry) => entry.content.length <= 4000));
  assert.ok(history.reduce((total, entry) => total + entry.content.length, 0) <= 12000);
});

// ---------------------------------------------------------------- the mounted panel
//
// The workspace repaints on every rail window switch and mounts a fresh panel into the same shell,
// so a turn that answers after such a repaint has to write into the panel that is mounted now.
// e2e/assistant-native-witness.mjs forces this with a real rail click (S2-RACE); this pins the same
// property in CI, where no browser is involved and the timing is fully under the test's control.

type FakeNode = {
  [key: string]: unknown;
  tagName: string;
  id: string;
  className: string;
  textContent: string;
  value: string;
  type: string;
  disabled: boolean;
  open: boolean;
  dataset: Record<string, string>;
  attrs: Record<string, string>;
  children: FakeNode[];
  parent: FakeNode | null;
  listeners: Map<string, Array<(event: { type: string; preventDefault: () => void }) => void>>;
  setAttribute: (name: string, value: string) => void;
  getAttribute: (name: string) => string | null;
  append: (...kids: FakeNode[]) => void;
  replaceChildren: () => void;
  remove: () => void;
  addEventListener: (type: string, fn: (event: { type: string; preventDefault: () => void }) => void) => void;
  dispatchEvent: (event: { type: string; preventDefault: () => void }) => boolean;
  querySelector: (selector: string) => FakeNode | null;
  querySelectorAll: (selector: string) => FakeNode[];
  focus: () => void;
};

type FakeEvent = { type: string; preventDefault: () => void };

function matchesSimple(node: FakeNode, selector: string): boolean {
  if (selector.startsWith("#")) return node.id === selector.slice(1);
  if (selector.startsWith(".")) return node.className.split(/\s+/).includes(selector.slice(1));
  const attr = /^\[([\w-]+)(?:=(.*))?\]$/.exec(selector);
  if (attr) {
    // The module sets `type` as a property rather than an attribute, so both count as the value.
    const actual = node.attrs[attr[1]] ?? node[attr[1]];
    if (attr[2] === undefined) return actual !== undefined && actual !== null;
    return String(actual) === attr[2].replace(/^['"]|['"]$/g, "");
  }
  return node.tagName.toLowerCase() === selector.toLowerCase();
}

function descendants(node: FakeNode, out: FakeNode[] = []): FakeNode[] {
  for (const kid of node.children) {
    out.push(kid);
    descendants(kid, out);
  }
  return out;
}

/** Right-to-left match over a descendant chain, which is all the selectors used here. */
function matchesChain(node: FakeNode, parts: string[]): boolean {
  let wanted = parts.length - 1;
  let current: FakeNode | null = node;
  while (current) {
    if (matchesSimple(current, parts[wanted])) {
      wanted -= 1;
      if (wanted < 0) return true;
    }
    current = current.parent;
  }
  return false;
}

function makeNode(tagName: string): FakeNode {
  const node: FakeNode = {
    tagName,
    id: "",
    className: "",
    textContent: "",
    value: "",
    type: "",
    disabled: false,
    open: false,
    dataset: {},
    attrs: {},
    children: [],
    parent: null,
    listeners: new Map(),
    setAttribute: (name, value) => { node.attrs[name] = value; },
    getAttribute: (name) => (name in node.attrs ? node.attrs[name] : null),
    append: (...kids) => {
      for (const kid of kids) {
        kid.parent = node;
        node.children.push(kid);
      }
    },
    replaceChildren: () => {
      for (const kid of node.children) kid.parent = null;
      node.children = [];
    },
    remove: () => {
      if (node.parent) node.parent.children = node.parent.children.filter((kid) => kid !== node);
      node.parent = null;
    },
    addEventListener: (type, fn) => { node.listeners.set(type, [...(node.listeners.get(type) ?? []), fn]); },
    dispatchEvent: (event) => {
      for (const fn of node.listeners.get(event.type) ?? []) fn(event);
      return true;
    },
    querySelector: (selector) => node.querySelectorAll(selector)[0] ?? null,
    querySelectorAll: (selector) => {
      const parts = selector.trim().split(/\s+/);
      return descendants(node).filter((kid) => matchesChain(kid, parts));
    },
    focus: () => undefined,
  };
  return node;
}

/** The record a native turn stores for a read that really executed and returned a citable payload. */
function executedReadTurn() {
  return {
    contract_version: "ai-assistant-turn.v1",
    kind: "answer",
    message: 'wbs.tree: {"node_count":7,"scope_revision":7}',
    proposal: {
      proposal_id: "prop-7",
      tool_name: "wbs.tree",
      action: "read",
      status: "executed",
      requires_human_approval: false,
      requested_by: "owner",
      evidence_refs: [],
      project_revision_id: "7",
      resource_domain: "schedule",
      payload: {},
      result: { node_count: 7, scope_revision: 7 },
      created_at: "2026-12-17T00:00:00Z",
      updated_at: "2026-12-17T00:00:00Z",
      decided_by: null,
      is_stale: false,
    },
  };
}

async function settle(): Promise<void> {
  for (let i = 0; i < 12; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
}

const READ_NOTICE =
  "A read-only measurement was taken and recorded. Nothing in your project was changed.";

test("an answer that arrives after the panel is re-mounted is painted into the mounted panel", async () => {
  const holder = globalThis as unknown as { document?: unknown };
  holder.document = { createElement: (tag: string) => makeNode(tag) };
  try {
    let release: () => void = () => {};
    const answered = new Promise<void>((resolve) => { release = resolve; });
    const transport = {
      get: async () => ({ ok: true, data: {} }),
      post: async () => {
        await answered;
        return { ok: true, data: executedReadTurn() };
      },
    } as unknown as ApiTransport;
    const context: ProjectContext = { tenant_id: "t-1", project_id: "p-1", revision: 7 };
    const shell = makeNode("div") as unknown as HTMLElement;
    mountAIAssistantChatPanel(shell, transport, context, "en");
    const first = (shell as unknown as FakeNode).querySelector("#cp-ai-assistant-chat")!;
    const form = first.querySelector(".cp-ai-chat-form")!;
    first.querySelector(".cp-ai-chat-input")!.value = "/wbs.tree {}";
    form.dispatchEvent({ type: "submit", preventDefault: () => undefined });
    // Premise: the send really started, so a later red cannot be an empty conversation passing by chance.
    assert.equal(first.querySelector(".cp-ai-chat-input")!.disabled, true,
      "the submit did not start a turn");

    // The repaint itself: same shell, same session, a different panel element in the document.
    mountAIAssistantChatPanel(shell, transport, context, "en");
    const second = (shell as unknown as FakeNode).querySelector("#cp-ai-assistant-chat")!;
    assert.notEqual(second, first, "the re-mount produced no new panel to race against");
    // The panel mounted mid-turn should inherit the wait rather than offer a second send for it.
    const busyWhilePending = second.querySelector(".cp-ai-chat-input")!.disabled === true;

    release();
    await settle();

    const answers = second.querySelectorAll(".cp-ai-chat-message-assistant .cp-ai-chat-text");
    assert.equal(answers.length, 1, `the mounted panel shows ${answers.length} assistant answers`);
    assert.equal(answers[0].textContent, executedReadTurn().message);
    assert.equal(second.querySelector(".cp-ai-chat-status")!.textContent, READ_NOTICE);
    assert.equal(second.querySelector(".cp-ai-chat-status")!.dataset.kind, "success");
    assert.equal(second.querySelector(".cp-ai-chat-notice")!.textContent, `${READ_NOTICE} ID: prop-7`);
    assert.equal(second.querySelector(".cp-ai-chat-input")!.disabled, false);
    assert.equal(busyWhilePending, true, "the panel mounted during the turn accepted a second send");
    // The panel that sent the request is out of the document and keeps no claim on the answer, so it
    // must not be the one holding the message: that would make this pass vacuously.
    assert.equal(first.querySelectorAll(".cp-ai-chat-message-assistant .cp-ai-chat-text").length, 0);
    assert.equal(first.parent, null, "the superseded panel should have been removed from the shell");
  } finally {
    delete holder.document;
  }
});

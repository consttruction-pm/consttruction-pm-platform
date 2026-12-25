import assert from "node:assert/strict";
import { test } from "node:test";

import {
  IDENTITY_BASE_PATH,
  IDENTITY_ENVIRONMENTS,
  IDENTITY_LIVE_ENVIRONMENTS,
  identityCopy,
  identityEnvironmentCards,
  identityEnvironmentHref,
  identityEnvironmentsSection,
  probeIdentityDocument,
  resolveIdentityEnvironments,
  type IdentityEnvironmentSignals,
} from "./identity-environments.js";
import { WORKBENCH_LOCALES } from "./personal-workbench.js";

const OPEN: IdentityEnvironmentSignals = {
  documentOk: "installed",
  projectsOk: true,
  enterpriseOk: "granted",
};

// -- the offered set --------------------------------------------------------

test("the identity family offers the five designed environments, never Engineering", () => {
  assert.deepEqual(
    IDENTITY_ENVIRONMENTS.map((environment) => environment.id),
    ["workbench", "enterprise", "scenario", "reports", "assistant"],
  );
  assert.equal(
    IDENTITY_ENVIRONMENTS.some((environment) => environment.id === ("engineering" as never)),
    false,
  );
  // Engineering keeps its own document; the identity path family is separate.
  assert.equal(IDENTITY_BASE_PATH, "/identity/");
});

test("environment hrefs are path-shaped deep links and carry the selected project", () => {
  assert.equal(identityEnvironmentHref("workbench"), "/identity/workbench");
  assert.equal(identityEnvironmentHref("enterprise", "p 1"), "/identity/enterprise?project=p%201");
  assert.equal(identityEnvironmentHref("assistant", "north"), "/identity/ai?project=north");
  for (const environment of IDENTITY_ENVIRONMENTS) {
    assert.match(identityEnvironmentHref(environment.id), /^\/identity\/[a-z-]+$/);
  }
});

// -- availability comes from the server ------------------------------------

test("an undeployed identity document is stated, not hidden", () => {
  for (const probe of ["absent", "unknown"] as const) {
    const states = resolveIdentityEnvironments({ ...OPEN, documentOk: probe });
    assert.equal(states.length, 5);
    for (const state of states) {
      assert.equal(state.available, false, `${probe}:${state.id}`);
      assert.equal(state.reason, probe === "absent" ? "not_installed" : "server_unknown");
    }
  }
});

test("a denied entitlement removes the card, an unknown one keeps it visible", () => {
  const denied = resolveIdentityEnvironments({ ...OPEN, enterpriseOk: "denied" });
  assert.equal(denied.find((state) => state.id === "enterprise")?.available, false);
  assert.equal(denied.find((state) => state.id === "enterprise")?.reason, "no_server_grant");
  // The card itself is not painted for a definitive denial.
  const cards = identityEnvironmentCards("en", { ...OPEN, enterpriseOk: "denied" });
  assert.equal(cards.some((card) => card.id === "enterprise"), false);
  // Scenario and Reports need a project register the server released.
  const noProjects = resolveIdentityEnvironments({ ...OPEN, projectsOk: false });
  for (const id of ["scenario", "reports", "assistant"] as const) {
    assert.equal(noProjects.find((state) => state.id === id)?.available, false, id);
  }
  // An unverified Enterprise is still offered, with an honest explanation.
  const unverified = identityEnvironmentCards("en", { ...OPEN, enterpriseOk: "unknown" });
  const enterprise = unverified.find((card) => card.id === "enterprise");
  assert.ok(enterprise);
  assert.equal(enterprise.available, false);
  assert.equal(enterprise.reason, "server_unknown");
  assert.ok(enterprise.blockedNote.length > 1);
});

test("the workbench environment opens with the document alone", () => {
  const states = resolveIdentityEnvironments({
    documentOk: "installed",
    projectsOk: false,
    enterpriseOk: "denied",
  });
  assert.deepEqual(
    states.filter((state) => state.available).map((state) => state.id),
    ["workbench"],
  );
});

test("probing the document distinguishes absent from unreachable", async () => {
  const respond = (status: number) => async () =>
    ({ ok: status >= 200 && status < 300, status }) as Response;
  assert.equal(await probeIdentityDocument(respond(200)), "installed");
  assert.equal(await probeIdentityDocument(respond(404)), "absent");
  // A 401, a 5xx or a transport failure is never reported as "not deployed".
  assert.equal(await probeIdentityDocument(respond(401)), "unknown");
  assert.equal(await probeIdentityDocument(respond(503)), "unknown");
  assert.equal(
    await probeIdentityDocument(async () => {
      throw new Error("offline");
    }),
    "unknown",
  );
});

// -- the copy contract -----------------------------------------------------

test("every workbench locale can present the identity section", () => {
  const keys = Object.keys(identityCopy("en")).sort();
  for (const locale of WORKBENCH_LOCALES) {
    const copy = identityCopy(locale);
    assert.deepEqual(Object.keys(copy).sort(), keys, locale);
    assert.ok(copy.heading.trim().length > 1, locale);
    assert.ok(copy.note.trim().length > 1, locale);
    assert.deepEqual(Object.keys(copy.names).sort(), [
      "assistant",
      "enterprise",
      "reports",
      "scenario",
      "workbench",
    ]);
    for (const name of Object.values(copy.names)) assert.ok(name.trim().length > 0, locale);
  }
  // Persian and English are real translations, not a fallback.
  assert.notEqual(identityCopy("fa").heading, identityCopy("en").heading);
  assert.notEqual(identityCopy("fa").names.enterprise, identityCopy("en").names.enterprise);
  assert.notEqual(identityCopy("fa").liveNote, identityCopy("en").liveNote);
  assert.notEqual(identityCopy("fa").dataNote, identityCopy("en").dataNote);
  assert.notEqual(identityCopy("fa").note, identityCopy("en").note);
});

test("each card states the dataset its own environment reads", () => {
  const cards = identityEnvironmentCards("en", OPEN);
  const copy = identityCopy("en");
  assert.ok(cards.length > 0);
  /* The binding work reached one environment at a time, and the badge may only sit on an
     environment whose screen really reads the platform. Stage 5 completes the five, so no
     card may still claim the sample set. */
  assert.deepEqual(
    [...IDENTITY_LIVE_ENVIRONMENTS],
    ["enterprise", "scenario", "reports", "assistant", "workbench"],
  );
  assert.match(copy.dataNote, /sample/i);
  assert.doesNotMatch(copy.liveNote, /sample/i);
  for (const card of cards) {
    if (!card.available) {
      assert.equal(card.note, "", `${card.id} is not open, so it claims no dataset`);
      continue;
    }
    const bound = IDENTITY_LIVE_ENVIRONMENTS.includes(card.id);
    assert.equal(
      card.note,
      bound ? copy.liveNote : copy.dataNote,
      `${card.id} states ${bound ? "live CUBI reads" : "the identity sample set"}`,
    );
  }
  const enterprise = cards.find((card) => card.id === "enterprise");
  assert.ok(enterprise && enterprise.available, "the grant probe still decides availability");
  assert.equal(enterprise.note, copy.liveNote);
  const scenario = cards.find((card) => card.id === "scenario");
  assert.ok(scenario, "the scenario card is part of the family");
  assert.equal(scenario.note, copy.liveNote, "the bound scenario screen reads the service");
  const reports = cards.find((card) => card.id === "reports");
  assert.ok(reports, "the reports card is part of the family");
  assert.equal(reports.note, copy.liveNote, "the bound reports screen reads the earned-value register");
  const assistant = cards.find((card) => card.id === "assistant");
  assert.ok(assistant, "the assistant card is part of the family");
  assert.equal(assistant.note, copy.liveNote, "the bound assistant reads the workbench and action routes");
  const workbench = cards.find((card) => card.id === "workbench");
  assert.ok(workbench, "the workbench card is part of the family");
  assert.equal(
    workbench.note,
    copy.liveNote,
    "the bound workbench reads the register, the selection, the context and the risk register",
  );
  assert.ok(
    cards.every((card) => !card.available || card.note === copy.liveNote),
    "with every environment bound, no open card states the sample set",
  );
});

// -- the painted section ---------------------------------------------------

class FakeElement {
  className = "";
  textContent = "";
  children: FakeElement[] = [];
  attributes = new Map<string, string>();
  href = "";
  constructor(public tag: string) {}
  setAttribute(name: string, value: string) {
    this.attributes.set(name, value);
  }
  append(...nodes: FakeElement[]) {
    this.children.push(...nodes);
  }
  find(selector: string): FakeElement | undefined {
    if (selector === "a" && this.tag === "a") return this;
    for (const child of this.children) {
      const match = child.find(selector);
      if (match) return match;
    }
    return undefined;
  }
  all(tag: string): FakeElement[] {
    const found: FakeElement[] = this.tag === tag ? [this] : [];
    for (const child of this.children) {
      const nested: FakeElement[] = child.all(tag);
      found.push(...nested);
    }
    return found;
  }
}

function installFakeDom(): FakeElement[] {
  const created: FakeElement[] = [];
  (globalThis as { document?: unknown }).document = {
    createElement: (tag: string) => {
      const element = new FakeElement(tag);
      created.push(element);
      return element;
    },
  };
  return created;
}

test("the section reuses the workbench card classes and links only open environments", () => {
  installFakeDom();
  const section = identityEnvironmentsSection("en", { ...OPEN, enterpriseOk: "unknown" }, "p1") as
    unknown as FakeElement;
  assert.equal(section.tag, "section");
  assert.equal(section.className, "cp-wb-identity-envs");
  assert.equal(section.all("h2").length, 1);
  const articles: FakeElement[] = section.all("article");
  assert.equal(articles.length, 5);
  for (const article of articles) {
    // Existing classes only: nothing here needs a new rule in styles.css.
    assert.match(article.className, /^cp-wb-card cp-wb-card-identity-[a-z]+$/);
  }
  const links: FakeElement[] = articles
    .map((article: FakeElement) => article.find("a"))
    .filter((link: FakeElement | undefined): link is FakeElement => Boolean(link));
  assert.equal(links.length, 4, "the unverified Enterprise card offers no link");
  for (const link of links) assert.match(link.href, /^\/identity\/[a-z-]+\?project=p1$/);
  // The section never points at the Engineering workspace.
  assert.equal(
    section.all("a").some((link: FakeElement) => link.href.startsWith("/app")),
    false,
  );
});

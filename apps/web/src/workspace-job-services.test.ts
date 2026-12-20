/**
 * The Job Services window, driven through the same fake host the Top Down Estimation dialog uses.
 *
 * These legs cover the wiring, not the register's arithmetic: which reads one open performs, which cells a
 * Run Job choice or a Service Type opens, the exact body each control change posts, that the client's own
 * missing-cell list stops an Add before a request, and that a refusal keeps the code the boundary answered
 * with. Every document the transport below returns has the shape
 * tests/test_job_services_production_composition.py measures; the unmodified wire documents are pinned in
 * job-services-api.test.ts, so a fixture here that drifts from the register goes red there first.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import type { ApiResult, ApiTransport, ClientError, ProjectContext } from "./client.js";
import {
  JOB_SERVICES_API_VERSION,
  jobServicesPath,
  type JobServiceRow,
  type JobServiceTargetKind,
} from "./job-services-api.js";
import {
  JOB_SERVICES_BLANK_DRAFT,
  jobServicesAddBody,
  jobServicesAssignmentWanted,
  jobServicesCadenceFields,
  jobServicesChangesFromDraft,
  jobServicesColumnCells,
  jobServicesDetailsFields,
  jobServicesDraftFromRow,
  jobServicesOptionFields,
  jobServicesRefusalText,
  jobServicesRunExplanation,
  jobServicesTargetKey,
  mountWorkspaceJobServicesDialog,
  mountWorkspaceJobServicesPage,
} from "./workspace-job-services.js";
import { translateWorkspaceUiText } from "./workspace-localization.js";

/** The control character a browser replaces with U+FFFD inside an HTML attribute. */
const NUL_CHARACTER = String.fromCharCode(0);

const CONTRACT = JOB_SERVICES_API_VERSION;
const PRIVILEGE = "global.administer_job_services";
const context: ProjectContext = { tenant_id: "T-1", project_id: "P-JOB", revision: 7 };
const BASE = jobServicesPath(context);

/** The catalogue `GET /catalogue` answers, in the server's own order and labels. */
const CATALOGUE = {
  contract_version: CONTRACT,
  job_name_max: 100,
  privilege: PRIVILEGE,
  run_job_modes: [
    { label: "Every week", value: "every_week" },
    { label: "Every 2 weeks", value: "every_two_weeks" },
    { label: "Every month", value: "every_month" },
    { label: "Immediately after a previous job has completed", value: "after_previous_job" },
  ],
  service_types: [
    { label: "Apply Actuals", value: "apply_actuals" },
    { label: "Batch Reports", value: "batch_reports" },
    { label: "Export", value: "export" },
    { label: "Schedule", value: "schedule" },
    { label: "Summarize", value: "summarize" },
  ],
  statuses: ["enabled", "disabled"],
};

/** Ch.14's project register stand-in: three projects, no EPS tree. */
const PROJECTS_DOCUMENT = {
  projects: [
    { project_id: "P-JOB", name: "RPS Plant" },
    { project_id: "P-2", name: "Substation" },
    { project_id: "P-3", name: "Pipeline" },
  ],
};

const ROW_BASE: JobServiceRow = Object.freeze({
  after_job_num: null,
  application_user_login: "ops-user",
  batch_report_id: "",
  contract_version: CONTRACT,
  created_at: "2026-12-01T08:00:00+00:00",
  day_of_month: null,
  default_project_id: "",
  export_to: "",
  job_name: "Weekly schedule",
  job_num: 1,
  last_run_at: "2026-12-14T12:00:00+00:00",
  last_run_detail: "",
  last_run_status: "OK",
  log_as_html: false,
  log_path: "",
  log_to_file: false,
  new_data_date: "",
  next_run_at: "2026-12-21T12:00:00+00:00",
  revision: 3,
  run_job: "every_week",
  run_job_label: "Every week",
  run_time: "12:00",
  send_report_to: "",
  service_type: "schedule",
  service_type_label: "Schedule",
  status: "enabled",
  targets: Object.freeze([]),
  timezone: "UTC",
  type_locked: false,
  updated_at: "2026-12-12T10:05:00+00:00",
  weekday: 1,
});

const rowWith = (over: Partial<JobServiceRow>): JobServiceRow => Object.freeze({ ...ROW_BASE, ...over });

/** Ch.11's own vocabulary, copied from `JOB_SERVICE_TYPE_LABELS`/`RUN_JOB_MODE_LABELS` in the server module. */
const TYPE_LABELS: Readonly<Record<string, string>> = Object.freeze({
  apply_actuals: "Apply Actuals",
  batch_reports: "Batch Reports",
  export: "Export",
  schedule: "Schedule",
  summarize: "Summarize",
});
const MODE_LABELS: Readonly<Record<string, string>> = Object.freeze({
  after_previous_job: "Immediately after a previous job has completed",
  every_month: "Every month",
  every_two_weeks: "Every 2 weeks",
  every_week: "Every week",
});

/** Three rows: one open for editing, one Ch.14 locks, one holding a node the browse cannot show. */
const SEEDED: readonly JobServiceRow[] = Object.freeze([
  rowWith({
    application_user_login: "sched-user",
    job_name: "Weekly schedule",
    job_num: 1,
    last_run_at: "2026-12-14T12:00:00+00:00",
    last_run_status: "OK",
    next_run_at: "2026-12-21T12:00:00+00:00",
    revision: 3,
    run_job: "every_week",
    run_job_label: MODE_LABELS.every_week,
    service_type: "schedule",
    service_type_label: TYPE_LABELS.schedule,
    weekday: 1,
  }),
  rowWith({
    application_user_login: "ops-user",
    day_of_month: 5,
    default_project_id: "P-JOB",
    job_name: "Month end actuals",
    job_num: 2,
    last_run_at: "2026-12-05T12:00:00+00:00",
    last_run_detail: "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
    last_run_status: "JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED",
    log_as_html: true,
    log_path: "C:/p6/logs/actuals.log",
    log_to_file: true,
    new_data_date: "2026-12-31",
    next_run_at: "2027-01-05T12:00:00+00:00",
    revision: 5,
    run_job: "every_month",
    run_job_label: MODE_LABELS.every_month,
    service_type: "apply_actuals",
    service_type_label: TYPE_LABELS.apply_actuals,
    targets: Object.freeze([Object.freeze({ kind: "project" as const, node_id: "P-JOB" })]),
    type_locked: true,
    weekday: null,
  }),
  rowWith({
    after_job_num: 1,
    batch_report_id: "BR-7",
    job_name: "Progress reports",
    job_num: 3,
    last_run_at: null,
    last_run_detail: "JOB_SERVICE_NO_TARGETS",
    last_run_status: "FAILED",
    next_run_at: null,
    revision: 2,
    run_job: "every_two_weeks",
    run_job_label: MODE_LABELS.every_two_weeks,
    send_report_to: "progress@consttruction.example",
    service_type: "batch_reports",
    service_type_label: TYPE_LABELS.batch_reports,
    targets: Object.freeze([Object.freeze({ kind: "eps" as const, node_id: "1|Offshore" })]),
    type_locked: true,
    weekday: 4,
  }),
]);

type Call = { body: unknown; method: string; path: string };
type Refusal = { code: string; details?: Record<string, unknown> };

/**
 * The register as the window sees it: the reads Ch.14 drives, and writes that move the row's own revision,
 * refuse a stale one, and honour Ch.14's type lock. A knob injects the boundary's refusals so a leg can
 * show what the panel paints when the answer is not what the client predicted.
 */
function fixtureServer(options: {
  addRefusal?: Refusal;
  assignRefusal?: Refusal;
  deleteRefusal?: Refusal;
  editRefusal?: Refusal;
  jobs?: readonly JobServiceRow[];
  listRefusal?: Refusal;
  projectsRefusal?: Refusal;
} = {}): { calls: Call[]; jobs: () => JobServiceRow[]; transport: ApiTransport } {
  const calls: Call[] = [];
  let jobs: JobServiceRow[] = (options.jobs ?? SEEDED).map((row) => ({ ...row }));
  const find = (jobNum: number): JobServiceRow | null =>
    jobs.find((row) => row.job_num === jobNum) ?? null;
  const error = (refusal: Refusal): ClientError => ({
    available_actions: [],
    code: refusal.code,
    details: refusal.details,
    message_key: `error.job_services.${refusal.code.toLowerCase().replace(/^job_service_|^invalid_job_service_/, "")}`,
    retryable: false,
  });
  const refused = (refusal: Refusal): ApiResult<never> => ({ ok: false, error: error(refusal) });
  const stamped = (row: JobServiceRow): JobServiceRow => {
    const next_run = row.run_job === "after_previous_job" ? null : row.next_run_at;
    return Object.freeze({
      ...row,
      next_run_at: next_run,
      run_job_label: MODE_LABELS[row.run_job] ?? row.run_job_label,
      service_type_label: TYPE_LABELS[row.service_type] ?? row.service_type_label,
      type_locked: row.targets.length > 0,
    });
  };

  const rowNumber = (path: string): number | null => {
    const match = new RegExp(`^${BASE.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}/(\\d+)(/.*)?$`).exec(path);
    return match === null ? null : Number(match[1]);
  };

  const transport = {
    delete: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "DELETE", path });
      const jobNum = rowNumber(path);
      if (options.deleteRefusal !== undefined) return refused(options.deleteRefusal);
      const row = jobNum === null ? null : find(jobNum);
      if (row === null) return refused({ code: "JOB_SERVICE_NOT_FOUND", details: { reason: String(jobNum) } });
      jobs = jobs.filter((candidate) => candidate.job_num !== row.job_num);
      return { ok: true, data: { contract_version: CONTRACT, deleted: 1 } };
    },
    get: async (path: string): Promise<ApiResult<unknown>> => {
      calls.push({ body: undefined, method: "GET", path });
      if (path === "/api/projects") {
        return options.projectsRefusal !== undefined
          ? refused(options.projectsRefusal)
          : { ok: true, data: PROJECTS_DOCUMENT };
      }
      if (options.listRefusal !== undefined && path === BASE) return refused(options.listRefusal);
      if (path === BASE) {
        return {
          ok: true,
          data: { catalogue: CATALOGUE, contract_version: CONTRACT, jobs },
        };
      }
      if (path === `${BASE}/catalogue`) return { ok: true, data: CATALOGUE };
      const jobNum = rowNumber(path);
      const row = jobNum === null ? null : find(jobNum);
      if (row === null) return refused({ code: "JOB_SERVICE_NOT_FOUND", details: { reason: String(jobNum) } });
      if (path === `${BASE}/${row.job_num}/history`) {
        return {
          ok: true,
          data: {
            application_user_login: row.application_user_login,
            contract_version: CONTRACT,
            job_num: row.job_num,
            last_run_at: row.last_run_at,
            last_run_detail: row.last_run_detail,
            last_run_status: row.last_run_status,
            log_as_html: row.log_as_html,
            log_path: row.log_path,
            log_to_file: row.log_to_file,
            next_run_at: row.next_run_at,
          },
        };
      }
      return { ok: true, data: row };
    },
    patch: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "PATCH", path });
      const jobNum = rowNumber(path);
      const row = jobNum === null ? null : find(jobNum);
      if (row === null) return refused({ code: "JOB_SERVICE_NOT_FOUND", details: { reason: String(jobNum) } });
      const request = (body ?? {}) as { changes?: Record<string, unknown>; revision?: number };
      if (options.editRefusal !== undefined) return refused(options.editRefusal);
      if (request.revision !== row.revision) {
        return refused({ code: "JOB_SERVICE_STALE_REVISION", details: { reason: String(request.revision) } });
      }
      const changes = request.changes ?? {};
      if (Object.keys(changes).length === 0) return refused({ code: "JOB_SERVICE_NO_CHANGES" });
      if (changes.service_type !== undefined && row.type_locked) {
        return refused({ code: "JOB_SERVICE_TYPE_LOCKED", details: { reason: String(row.job_num) } });
      }
      if (changes.log_to_file === true && String(changes.log_path ?? row.log_path).trim() === "") {
        return refused({ code: "JOB_SERVICE_LOG_PATH_REQUIRED" });
      }
      const edited = stamped({ ...row, ...changes, revision: row.revision + 1 } as JobServiceRow);
      jobs = jobs.map((candidate) => (candidate.job_num === edited.job_num ? edited : candidate));
      return { ok: true, data: edited };
    },
    post: async (path: string, body: unknown): Promise<ApiResult<unknown>> => {
      calls.push({ body, method: "POST", path });
      if (path === BASE) {
        if (options.addRefusal !== undefined) return refused(options.addRefusal);
        const input = (body ?? {}) as Record<string, unknown>;
        const created = stamped({
          ...ROW_BASE,
          after_job_num: (input.after_job_num as number | null) ?? null,
          application_user_login: String(input.application_user_login ?? ""),
          day_of_month: (input.day_of_month as number | null) ?? null,
          job_name: String(input.job_name ?? ""),
          job_num: Math.max(0, ...jobs.map((row) => row.job_num)) + 1,
          log_as_html: input.log_as_html === true,
          log_path: String(input.log_path ?? ""),
          log_to_file: input.log_to_file === true,
          revision: 1,
          run_job: String(input.run_job ?? "every_week") as JobServiceRow["run_job"],
          run_time: String(input.run_time ?? "12:00"),
          service_type: String(input.service_type ?? "schedule") as JobServiceRow["service_type"],
          status: String(input.status ?? "enabled") as JobServiceRow["status"],
          targets: Object.freeze([]),
          timezone: String(input.timezone_name ?? "UTC"),
          weekday: (input.weekday as number | null) ?? null,
        });
        jobs = [...jobs, created];
        return { ok: true, data: created };
      }
      const assign = new RegExp(`^${BASE}/(\\d+)/assign$`).exec(path);
      const row = assign === null ? null : find(Number(assign[1]));
      if (row === null) return refused({ code: "JOB_SERVICE_NOT_FOUND", details: { reason: assign?.[1] ?? "" } });
      if (options.assignRefusal !== undefined) return refused(options.assignRefusal);
      const request = (body ?? {}) as {
        // The register validates `kind` before it stores a target; the fixture accepts the wire shape as the
        // two kinds it documents and nothing else.
        add?: { kind: JobServiceTargetKind; node_id: string }[];
        remove?: { kind: JobServiceTargetKind; node_id: string }[];
        revision?: number;
      };
      if (request.revision !== row.revision) {
        return refused({ code: "JOB_SERVICE_STALE_REVISION", details: { reason: String(request.revision) } });
      }
      const add = request.add ?? [];
      const remove = request.remove ?? [];
      if (add.length === 0 && remove.length === 0) return refused({ code: "JOB_SERVICE_NO_CHANGES" });
      const dropped = new Set(remove.map((target) => jobServicesTargetKey(target)));
      const kept = row.targets.filter((target) => !dropped.has(jobServicesTargetKey(target)));
      const known = new Set(kept.map((target) => jobServicesTargetKey(target)));
      const merged = [...kept, ...add.filter((target) => !known.has(jobServicesTargetKey(target)))];
      const assigned = stamped({ ...row, revision: row.revision + 1, targets: Object.freeze(merged) });
      jobs = jobs.map((candidate) => (candidate.job_num === assigned.job_num ? assigned : candidate));
      return { ok: true, data: assigned };
    },
  } as unknown as ApiTransport;

  return { calls, jobs: () => jobs, transport };
}

// --------------------------------------------------------------------------- the fake host

type FakeNode = {
  attrs: Record<string, string>;
  children: FakeNode[];
  className: string;
  dataset: Record<string, string>;
  dispatch: (type: string, target: unknown) => void;
  innerHTML: string;
  open: boolean;
  parent: FakeNode | null;
  tagName: string;
  addEventListener: (type: string, fn: (event: { target: unknown }) => void) => void;
  append: (...kids: FakeNode[]) => void;
  close: () => void;
  getAttribute: (name: string) => string | null;
  querySelector: (selector: string) => FakeNode | null;
  querySelectorAll: (selector: string) => FakeNode[];
  remove: () => void;
  setAttribute: (name: string, value: string) => void;
  showModal: () => void;
};

const camel = (attribute: string): string =>
  attribute.replace(/-([a-z0-9])/g, (_all, letter: string) => letter.toUpperCase());

const selectorKey = (selector: string): string => {
  const match = /\[(data-)?([\w-]+)(?:=.*?)?\]/.exec(selector);
  return match ? camel(match[2]) : "";
};

/** Writing innerHTML destroys a real element's children; the fake has to, or a re-render keeps the old rows. */
function painted(node: { children: FakeNode[] }): { get: () => string; set: (value: string) => void } {
  let html = "";
  return {
    get: () => html,
    set: (value: string) => {
      html = value;
      node.children.length = 0;
    },
  };
}

const walk = (node: FakeNode, key: string, found: FakeNode[]): void => {
  node.children.forEach((child) => {
    if (child.dataset[key] !== undefined) found.push(child);
    walk(child, key, found);
  });
};

function fakeElement(tagName: string): FakeNode {
  const listeners = new Map<string, Array<(event: { target: unknown }) => void>>();
  const el: FakeNode = {
    addEventListener: (type, fn) => {
      const list = listeners.get(type) ?? [];
      list.push(fn);
      listeners.set(type, list);
    },
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = el;
      el.children.push(kid);
    }),
    attrs: {},
    children: [],
    className: "",
    close: () => {
      // A real <dialog>.close() fires a `close` event; the window's own teardown listens for it, so the
      // fake has to reproduce that contract rather than only flipping a flag.
      el.open = false;
      el.dispatch("close", el);
    },
    dataset: {},
    dispatch: (type, target) => listeners.get(type)?.slice().forEach((fn) => fn({ target })),
    getAttribute: (name) => el.attrs[name] ?? null,
    innerHTML: "",
    open: false,
    parent: null,
    querySelector: (selector) => el.querySelectorAll(selector)[0] ?? null,
    querySelectorAll: (selector) => {
      const key = selectorKey(selector);
      const found: FakeNode[] = [];
      if (key !== "") walk(el, key, found);
      return found;
    },
    remove: () => {
      const index = el.parent ? el.parent.children.indexOf(el) : -1;
      if (el.parent !== null && index >= 0) el.parent.children.splice(index, 1);
    },
    setAttribute: (name, value) => {
      el.attrs[name] = value;
    },
    showModal: () => {
      el.open = true;
    },
    tagName,
  };
  const paint = painted(el);
  Object.defineProperty(el, "innerHTML", { configurable: true, get: paint.get, set: paint.set });
  return el;
}

type Spec = { checked?: boolean; dataset?: Record<string, string>; value?: string };

/** A click or change target: `closest` answers the dataset, the way a real subtree would. */
function fakeTarget(spec: Spec): Record<string, unknown> {
  const dataset = spec.dataset ?? {};
  const node: Record<string, unknown> = {
    checked: spec.checked ?? false,
    dataset,
    value: spec.value ?? "",
    closest: (selector: string) => (dataset[selectorKey(selector)] !== undefined ? node : null),
    matches: (selector: string) => dataset[selectorKey(selector)] !== undefined,
  };
  return node;
}

function mountHost(): {
  change: (spec: Spec) => void;
  click: (spec: Spec) => void;
  dialogs: () => FakeNode[];
  host: HTMLElement;
  paintedHost: () => string;
} {
  const listeners = new Map<string, (event: { target: unknown }) => void>();
  const body = fakeElement("body");
  const host: Record<string, unknown> = {
    addEventListener: (type: string, listener: (event: { target: unknown }) => void) => {
      listeners.set(type, listener);
    },
    append: (...kids: FakeNode[]) => kids.forEach((kid) => {
      kid.parent = host as unknown as FakeNode;
      (host.children as FakeNode[]).push(kid);
    }),
    children: [] as FakeNode[],
    contains: () => true,
    dataset: {} as Record<string, string>,
    innerHTML: "",
    querySelector: (selector: string) => (host.querySelectorAll as (s: string) => FakeNode[])(selector)[0] ?? null,
    querySelectorAll: (selector: string) => {
      const key = selectorKey(selector);
      return (host.children as FakeNode[]).filter((child) => child.dataset[key] !== undefined);
    },
  };
  const paint = painted(host as unknown as { children: FakeNode[] });
  Object.defineProperty(host, "innerHTML", { configurable: true, get: paint.get, set: paint.set });
  (globalThis as { document?: unknown }).document = {
    body,
    createElement: (tag: string) => fakeElement(tag),
    querySelectorAll: (selector: string) => {
      const key = selectorKey(selector);
      const found: FakeNode[] = [];
      if (key !== "") walk(body, key, found);
      return found;
    },
  };
  const fire = (type: string, spec: Spec): void => {
    listeners.get(type)?.({ target: fakeTarget(spec) });
  };
  return {
    change: (spec) => fire("change", spec),
    click: (spec) => fire("click", spec),
    dialogs: () => {
      const found: FakeNode[] = [];
      walk(body, "jobServicesDialog", found);
      return found;
    },
    host: host as unknown as HTMLElement,
    paintedHost: () => paint.get(),
  };
}

const settle = (): Promise<void> => new Promise((resolve) => setTimeout(resolve, 0));
const settleTwice = async (): Promise<void> => {
  await settle();
  await settle();
};

type View = {
  calls: Call[];
  change: (spec: Spec) => void;
  click: (spec: Spec) => void;
  html: () => string;
  jobs: () => JobServiceRow[];
  notices: string[];
  tap: (spec: Spec) => Promise<void>;
  type: (spec: Spec) => Promise<void>;
};

async function openWindow(
  options: {
    addRefusal?: Refusal;
    assignRefusal?: Refusal;
    canAdminister?: boolean;
    deleteRefusal?: Refusal;
    editRefusal?: Refusal;
    jobs?: readonly JobServiceRow[];
    listRefusal?: Refusal;
    locale?: string;
    projectsRefusal?: Refusal;
  } = {},
): Promise<View> {
  const { calls, jobs, transport } = fixtureServer(options);
  const mounted = mountHost();
  const notices: string[] = [];
  mountWorkspaceJobServicesPage(mounted.host, {
    canAdminister: options.canAdminister ?? true,
    context,
    locale: (options.locale ?? "en-US") as never,
    onChanged: () => notices.push("changed"),
    transport,
  });
  await settleTwice();
  return {
    calls,
    change: mounted.change,
    click: mounted.click,
    html: mounted.paintedHost,
    jobs,
    notices,
    tap: async (spec) => {
      mounted.click(spec);
      await settleTwice();
    },
    type: async (spec) => {
      mounted.change(spec);
      await settleTwice();
    },
  };
}

// --------------------------------------------------------------------------- reading the paint

const writes = (calls: Call[]): Call[] => calls.filter((call) => call.method !== "GET");
const bodyOf = (call: Call): Record<string, unknown> => (call.body ?? {}) as Record<string, unknown>;
const writeFor = (calls: Call[], method: string, path: string): Record<string, unknown> => {
  const found = calls.find((call) => call.method === method && call.path === path);
  assert.ok(found, `no ${method} ${path} was made; calls were ${calls.map((c) => `${c.method} ${c.path}`).join(", ")}`);
  return bodyOf(found);
};

function tag(html: string, pattern: RegExp, label: string): string {
  const match = pattern.exec(html);
  assert.ok(match, `no ${label} painted`);
  return match[0];
}

const fieldTag = (html: string, field: string): string =>
  tag(html, new RegExp(`<(?:input|select)[^>]*data-js-field="${field}"[^>]*>`), `${field} control`);
const flagTag = (html: string, flag: string): string =>
  tag(html, new RegExp(`<input[^>]*data-js-flag="${flag}"[^>]*>`), `${flag} checkbox`);
const actionTag = (html: string, action: string): string =>
  tag(html, new RegExp(`<button type="button" data-js-action="${action}"[^>]*>`), `${action} button`);
const rowOf = (html: string, jobNum: number): string =>
  tag(html, new RegExp(`<tr data-js-row="${jobNum}"[\\s\\S]*?</tr>`), `row ${jobNum}`);
const cellTexts = (html: string, jobNum: number): string[] =>
  [...rowOf(html, jobNum).matchAll(/<td>([\s\S]*?)<\/td>/g)].map((match) => match[1] ?? "");
const selectedOption = (html: string, field: string): string => {
  const block = tag(html, new RegExp(`<select[^>]*data-js-field="${field}"[^>]*>[\\s\\S]*?</select>`), `${field} select`);
  const match = /<option value="([^"]*)" selected>/.exec(block);
  assert.ok(match, `no selected option in the ${field} select`);
  return match[1] ?? "";
};
const optionValues = (html: string, field: string): string[] => {
  const block = tag(html, new RegExp(`<select[^>]*data-js-field="${field}"[^>]*>[\\s\\S]*?</select>`), `${field} select`);
  return [...block.matchAll(/<option value="([^"]*)"/g)].map((match) => match[1] ?? "");
};
const paintedText = (html: string, pattern: RegExp, label: string): string => {
  const match = pattern.exec(html);
  assert.ok(match, `no ${label} painted`);
  return (match[1] ?? "").replace(/<[^>]*>/g, "");
};
const notice = (html: string): { message: string; state: string } => {
  const match = /data-js-notice data-state="([a-z]+)" role="status">([\s\S]*?)<\/p>/.exec(html);
  assert.ok(match, "no notice painted");
  return { message: (match[2] ?? "").replace(/<[^>]*>/g, ""), state: match[1] ?? "" };
};
const pickState = (html: string, key: string): string =>
  tag(html, new RegExp(`<input type="checkbox" data-js-pick="${key}"[^>]*>`), `pick ${key}`);
const attr = (opening: string, name: string): string | null => {
  const match = new RegExp(`${name}="([^"]*)"`).exec(opening);
  return match?.[1] ?? null;
};

const say = (english: string, persian: string): string =>
  translateWorkspaceUiText("en-US" as never, english, persian);

// --------------------------------------------------------------------------- the pure surface

test("the list prints Ch.14's six columns from the row's own cells", () => {
  const row = SEEDED[0] as JobServiceRow;
  assert.deepEqual(jobServicesColumnCells(row), [
    "1",
    "Weekly schedule",
    "enabled",
    "Schedule",
    "2026-12-14T12:00:00+00:00",
    "2026-12-21T12:00:00+00:00",
  ]);
});

test("a job that never ran prints a dash, not a date the window guessed", () => {
  const row = SEEDED[2] as JobServiceRow;
  assert.equal(row.last_run_at, null);
  assert.equal(row.next_run_at, null);
  const cells = jobServicesColumnCells(row);
  assert.deepEqual([cells[4], cells[5]], ["—", "—"]);
});

test("Job Details carries Ch.11 step 6's cells and none of the Job Options ones", () => {
  const details = jobServicesDetailsFields();
  assert.deepEqual(details.slice(0, 3), ["application_user_login", "last_run_status", "run_job"]);
  for (const option of ["batch_report_id", "default_project_id", "export_to", "new_data_date", "send_report_to"]) {
    assert.equal(details.includes(option), false, option);
  }
});

test("each Service Type opens only its own '(For … only)' field", () => {
  assert.deepEqual(jobServicesOptionFields("summarize"), ["targets"]);
  assert.deepEqual(jobServicesOptionFields("apply_actuals"), ["targets", "new_data_date", "default_project_id"]);
  assert.deepEqual(jobServicesOptionFields("batch_reports"), ["targets", "batch_report_id", "send_report_to"]);
  assert.deepEqual(jobServicesOptionFields("export"), ["targets", "export_to"]);
  // Before Add has chosen a type the tab has nothing to gate, so only Ch.14's list is offered.
  assert.deepEqual(jobServicesOptionFields(""), ["targets"]);
});

test("the cadence cells follow the Run Job choice", () => {
  assert.deepEqual(jobServicesCadenceFields("every_week"), ["weekday", "run_time", "timezone"]);
  assert.deepEqual(jobServicesCadenceFields("every_month"), ["day_of_month", "run_time", "timezone"]);
  assert.deepEqual(jobServicesCadenceFields("after_previous_job"), ["after_job_num"]);
  assert.deepEqual(jobServicesCadenceFields("hourly"), []);
});

test("a draft read from a row changes nothing, and Ch.11's own keys are the ones that move", () => {
  const row = SEEDED[1] as JobServiceRow;
  const draft = jobServicesDraftFromRow(row);
  assert.deepEqual(jobServicesChangesFromDraft(row, draft), {});
  draft.job_name = "Month end actuals ";
  draft.new_data_date = "2027-01-31";
  // Trimming the same string is not a change, and the Job Options cell the type prints is.
  assert.deepEqual(jobServicesChangesFromDraft(row, draft), { new_data_date: "2027-01-31" });
  draft.weekday = "3";
  const moved = jobServicesChangesFromDraft(row, draft);
  assert.deepEqual(Object.keys(moved).sort(), ["new_data_date", "weekday"]);
});

test("Add keeps the server's own cell names and defaults", () => {
  const body = jobServicesAddBody({
    ...JOB_SERVICES_BLANK_DRAFT,
    application_user_login: "sched-user",
    day_of_month: "",
    job_name: "Nightly export",
    log_path: "",
    run_job: "every_week",
    service_type: "export",
    timezone: "UTC",
    weekday: "2",
  });
  assert.deepEqual(Object.keys(body).sort(), [
    "after_job_num",
    "application_user_login",
    "day_of_month",
    "job_name",
    "log_as_html",
    "log_path",
    "log_to_file",
    "run_job",
    "run_time",
    "service_type",
    "status",
    "timezone_name",
    "weekday",
  ]);
  assert.equal(body.timezone_name, "UTC");
  assert.equal(body.weekday, 2);
  assert.equal(body.day_of_month, null);
});

test("an unusable number is dropped to null rather than sent as zero", () => {
  const body = jobServicesAddBody({ ...JOB_SERVICES_BLANK_DRAFT, job_name: "x", service_type: "schedule", weekday: "not-a-day" });
  assert.equal(body.weekday, null);
});

test("the assign list keeps a node the browse cannot show and drops blanks and duplicates", () => {
  const stored = [{ kind: "eps" as const, node_id: "1|Offshore" }];
  const browse = [
    { kind: "project" as const, label: "RPS Plant", node_id: "P-JOB" },
    { kind: "project" as const, label: "Substation", node_id: "P-2" },
  ];
  const picked = new Set([
    jobServicesTargetKey({ kind: "project", node_id: "P-JOB" }),
    jobServicesTargetKey({ kind: "project", node_id: "P-JOB" }),
    jobServicesTargetKey({ kind: "project", node_id: "  " }),
  ]);
  assert.deepEqual(jobServicesAssignmentWanted(stored, browse, picked), [
    { kind: "eps", node_id: "1|Offshore" },
    { kind: "project", node_id: "P-JOB" },
  ]);
  // Un-checking a browsable row removes it; the EPS row the browse never lists survives.
  const cleared = new Set<string>();
  assert.deepEqual(jobServicesAssignmentWanted(stored, browse, cleared), [{ kind: "eps", node_id: "1|Offshore" }]);
});

test("a target key survives an HTML attribute", () => {
  // U+0000 is replaced by U+FFFD inside an attribute, and a "|" is legal in an EPS node id, so the pair has
  // to be encoded rather than concatenated.
  const offshore = jobServicesTargetKey({ kind: "eps", node_id: "1|Offshore" });
  assert.equal(offshore.includes(NUL_CHARACTER), false);
  assert.equal(offshore.includes("|"), false);
  assert.equal(offshore, jobServicesTargetKey({ kind: "eps", node_id: "1|Offshore" }));
  assert.notEqual(offshore, jobServicesTargetKey({ kind: "eps", node_id: "1" }));
  assert.notEqual(jobServicesTargetKey({ kind: "project", node_id: "a:b" }), jobServicesTargetKey({ kind: "project:a", node_id: "b" }));
});

test("a run refusal is explained in Ch.11's words and anything else keeps the register's code", () => {
  assert.equal(
    jobServicesRunExplanation("JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED"),
    "The Job Service Server component is not installed in this deployment (Ch.11 note).",
  );
  assert.match(jobServicesRunExplanation("JOB_SERVICE_NO_TARGETS") ?? "", /Ch\.11 step 7/);
  assert.equal(jobServicesRunExplanation(""), null);
  // An unlisted reason gets no prose invented here.
  assert.equal(jobServicesRunExplanation("SOMETHING_ELSE"), null);
});

test("a boundary refusal reaches the panel with the access level Ch.12 named", () => {
  const english: (en: string, fa: string) => string = (en) => en;
  assert.equal(
    jobServicesRefusalText({
      available_actions: [],
      code: "PRIVILEGE_DENIED",
      details: { privilege: PRIVILEGE, privilege_label: "Administer Job Services", scope: "global" },
      message_key: "error.privilege.denied",
      retryable: false,
    }, english),
    `PRIVILEGE_DENIED — needs the access level Administer Job Services (Ch.12 p.485)`,
  );
  assert.equal(
    jobServicesRefusalText({
      available_actions: [],
      code: "JOB_SERVICE_STALE_REVISION",
      details: { reason: "3" },
      message_key: "error.job_services.stale_revision",
      retryable: false,
    }, english),
    "JOB_SERVICE_STALE_REVISION — detail 3",
  );
  assert.equal(
    jobServicesRefusalText({
      available_actions: [],
      code: "MODULE_ACCESS_DENIED",
      details: { module: "engineering", module_label: "Engineering" },
      message_key: "error.module.denied",
      retryable: false,
    }, english),
    "MODULE_ACCESS_DENIED — module Engineering",
  );
});

// --------------------------------------------------------------------------- the painted window

test("one open reads the register and paints Ch.14's list with the first row's tabs", async () => {
  const view = await openWindow();
  const html = view.html();
  // Opening reads the register, then the selected row's history and the project browse. Which of those two
  // last requests leaves first is not a Help rule, so the leg pins the set and the absence of a repeat.
  assert.deepEqual([...new Set(view.calls.map((call) => `${call.method} ${call.path}`))].sort(),
    [`GET ${BASE}`, `GET ${BASE}/1/history`, "GET /api/projects"].sort());
  assert.equal(view.calls.length, 3, JSON.stringify(view.calls.map((call) => call.path)));
  assert.deepEqual([...html.matchAll(/<tr data-js-row="(\d+)"/g)].map((match) => match[1]), ["1", "2", "3"]);
  assert.deepEqual(cellTexts(html, 3), ["3", "Progress reports", "enabled", "Batch Reports", "—", "—"]);
  assert.equal(attr(rowOf(html, 1), "data-active"), "true");
  // Ch.14 opens on the selected row, so Job Details already carries its cells.
  assert.equal(fieldTag(html, "job_name").includes(`value="Weekly schedule"`), true);
  assert.equal(selectedOption(html, "service_type"), "schedule");
  assert.equal(actionTag(view.html(), "save").includes("disabled"), false);
});

test("the window says the Job Service Server component is absent instead of offering a run", async () => {
  const view = await openWindow();
  const note = paintedText(view.html(), /data-js-server-note>([\s\S]*?)<\/p>/, "the server note");
  assert.match(note, /Job Service Server component/);
  assert.match(note, /records a refusal/);
  assert.equal(view.html().includes("run-now"), false);
  assert.equal(/data-js-action="run"/.test(view.html()), false);
});

test("Ch.14's type lock is the server's flag, and it prints the corpus sentence", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsRow: "2" } });
  const html = view.html();
  assert.equal(
    paintedText(html, /data-js-type-locked>([\s\S]*?)<\/p>/, "the lock sentence"),
    say("Ch.14: the service type cannot change once a project/EPS node is assigned.", ""),
  );
  assert.equal(fieldTag(html, "job_name").includes("disabled"), false);
  assert.match(tag(html, /<select[^>]*data-js-field="service_type"[^>]*>/, "the type select"), /\sdisabled/);
  // Row 1 holds no assignment, so its type stays editable.
  await view.tap({ dataset: { jsRow: "1" } });
  assert.equal(/data-js-type-locked/.test(view.html()), false);
  assert.equal(fieldTag(view.html(), "service_type").includes("disabled"), false);
});

test("a reader without Ch.12's access level sees the register and no write", async () => {
  const view = await openWindow({ canAdminister: false });
  const html = view.html();
  assert.equal(cellTexts(html, 1)[1], "Weekly schedule");
  for (const action of ["add", "delete", "save"]) {
    assert.match(actionTag(html, action), /\sdisabled/, action);
  }
  assert.match(fieldTag(html, "job_name"), /\sdisabled/);
  assert.match(flagTag(html, "log_to_file"), /\sdisabled/);
  await view.tap({ dataset: { jsAction: "save" } });
  assert.deepEqual(writes(view.calls), []);
});

test("an empty register repeats Ch.11 step 2 instead of painting a bare table", async () => {
  const view = await openWindow({ jobs: [] });
  assert.equal(paintedText(view.html(), /data-js-empty>([\s\S]*?)<\/div>/, "the empty caption"),
    say("No job services are defined. Ch.11 step 2: click Add.", ""));
  assert.equal(/<table/.test(view.html()), false);
});

test("a register that could not be read is a refusal on the panel, never an empty list", async () => {
  const view = await openWindow({ listRefusal: { code: "JOB_SERVICE_WRITE_REFUSED", details: { reason: "store" } } });
  const html = view.html();
  assert.equal(attr(tag(html, /<div class="cp-calendar-empty" data-js-read-failed="[^"]*"/, "the read failure"), "data-js-read-failed"),
    "JOB_SERVICE_WRITE_REFUSED");
  assert.equal(/data-js-empty/.test(html), false);
  assert.match(notice(html).message, /JOB_SERVICE_WRITE_REFUSED/);
});

test("the panel's own missing-cell list stops an Add before the register sees it", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsAction: "add" } });
  const before = writes(view.calls).length;
  assert.equal(before, 0);
  await view.tap({ dataset: { jsAction: "save" } });
  assert.deepEqual(writes(view.calls), []);
  const message = notice(view.html()).message;
  assert.match(message, /JOB_SERVICE_NAME_REQUIRED/, message);
  assert.match(message, /INVALID_JOB_SERVICE_TYPE/, message);
  assert.equal(notice(view.html()).state, "error");
});

test("the Run Job choice opens its cadence cells without writing", async () => {
  const view = await openWindow();
  assert.match(fieldTag(view.html(), "weekday"), /data-js-field="weekday"/);
  assert.equal(/data-js-field="day_of_month"/.test(view.html()), false);
  await view.type({ dataset: { jsField: "run_job" }, value: "every_month" });
  const html = view.html();
  assert.equal(/data-js-field="weekday"/.test(html), false);
  assert.match(fieldTag(html, "day_of_month"), /data-js-field="day_of_month"/);
  assert.equal(selectedOption(html, "run_job"), "every_month");
  assert.deepEqual(writes(view.calls), []);
  // Ch.11's chained mode asks for a job number instead of a date.
  await view.type({ dataset: { jsField: "run_job" }, value: "after_previous_job" });
  const chained = view.html();
  assert.match(fieldTag(chained, "after_job_num"), /data-js-field="after_job_num"/);
  assert.equal(/data-js-field="(weekday|day_of_month|run_time|timezone)"/.test(chained), false);
});

test("the cadence pickers carry the register's own bounds", async () => {
  const view = await openWindow();
  const weekdays = optionValues(view.html(), "weekday");
  assert.deepEqual(weekdays, ["0", "1", "2", "3", "4", "5", "6"]);
  assert.equal(selectedOption(view.html(), "weekday"), "1");
  await view.tap({ dataset: { jsRow: "2" } });
  assert.equal(selectedOption(view.html(), "run_job"), "every_month");
  assert.equal(fieldTag(view.html(), "day_of_month").includes(`value="5"`), true);
  assert.equal(fieldTag(view.html(), "run_time").includes(`value="12:00"`), true);
  assert.equal(fieldTag(view.html(), "timezone").includes(`value="UTC"`), true);
});

test("Log to File opens its path, and a path-less Add is refused before the request", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsAction: "add" } });
  assert.equal(/data-js-field="log_path"/.test(view.html()), false);
  await view.type({ dataset: { jsFlag: "log_to_file" }, checked: true });
  assert.match(fieldTag(view.html(), "log_path"), /data-js-field="log_path"/);
  assert.match(flagTag(view.html(), "log_as_html"), /data-js-flag="log_as_html"/);
  await view.type({ dataset: { jsField: "job_name" }, value: "Nightly log" });
  await view.type({ dataset: { jsField: "service_type" }, value: "schedule" });
  await view.tap({ dataset: { jsAction: "save" } });
  assert.deepEqual(writes(view.calls), []);
  assert.match(notice(view.html()).message, /JOB_SERVICE_LOG_PATH_REQUIRED/);
  // With the path the register wants, the same Save does reach it.
  await view.type({ dataset: { jsField: "log_path" }, value: "C:/p6/logs/nightly.log" });
  await view.tap({ dataset: { jsAction: "save" } });
  const posted = writeFor(view.calls, "POST", BASE);
  assert.equal(posted.log_path, "C:/p6/logs/nightly.log");
  assert.equal(posted.log_to_file, true);
});

test("Add posts Ch.11's steps and paints the row the register returned", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsAction: "add" } });
  await view.type({ dataset: { jsField: "job_name" }, value: "Nightly export" });
  await view.type({ dataset: { jsField: "service_type" }, value: "export" });
  await view.type({ dataset: { jsField: "application_user_login" }, value: "batch-user" });
  assert.deepEqual(view.notices, []);
  await view.tap({ dataset: { jsAction: "save" } });
  const posted = writeFor(view.calls, "POST", BASE);
  assert.equal(posted.job_name, "Nightly export");
  assert.equal(posted.service_type, "export");
  assert.equal(posted.application_user_login, "batch-user");
  assert.equal(posted.status, "enabled");
  const created = (view.jobs().find((row) => row.job_name === "Nightly export") ?? {}) as JobServiceRow;
  assert.equal(created.job_num, 4);
  assert.equal(created.revision, 1);
  assert.equal(cellTexts(view.html(), 4)[3], "Export");
  assert.equal(view.notices.length > 0, true, "onChanged never fired");
  assert.equal(/data-js-type-locked/.test(view.html()), false);
});

test("one edited cell is the only change sent, against the revision the list read", async () => {
  const view = await openWindow();
  await view.type({ dataset: { jsField: "job_name" }, value: "Weekly schedule v2" });
  await view.tap({ dataset: { jsAction: "save" } });
  const body = writeFor(view.calls, "PATCH", `${BASE}/1`);
  assert.deepEqual(body.changes, { job_name: "Weekly schedule v2" });
  assert.equal(body.revision, 3);
  const html = view.html();
  // The painted row is the register's answer, revision and all — not what the operator typed into the box.
  assert.deepEqual(cellTexts(html, 1)[1], "Weekly schedule v2");
  assert.equal(fieldTag(html, "job_name").includes(`value="Weekly schedule v2"`), true);
  assert.match(notice(html).message, /Saved: job_name/);
  assert.equal(writes(view.calls).length, 1);
});

test("an assignment rides the revision the edit answered with", async () => {
  const view = await openWindow();
  await view.type({ dataset: { jsField: "job_name" }, value: "Renamed schedule" });
  await view.tap({ dataset: { jsTab: "options" } });
  await view.type({ dataset: { jsPick: jobServicesTargetKey({ kind: "project", node_id: "P-2" }) }, checked: true });
  await view.tap({ dataset: { jsAction: "save" } });
  const order = writes(view.calls).map((call) => call.method);
  assert.deepEqual(order, ["PATCH", "POST"]);
  const assign = writeFor(view.calls, "POST", `${BASE}/1/assign`);
  assert.deepEqual(assign.add, [{ kind: "project", node_id: "P-2" }]);
  assert.deepEqual(assign.remove, []);
  // The edit moved revision 3 → 4; posting the assign against 3 would be refused as stale.
  assert.equal(assign.revision, 4);
  const row = view.jobs().find((candidate) => candidate.job_num === 1);
  assert.deepEqual((row?.targets ?? []).map((target) => target.node_id), ["P-2"]);
  assert.equal(row?.revision, 5);
  assert.match(notice(view.html()).message, /Saved: job_name, targets/);
});

test("un-checking an assigned project removes it and nothing else", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsRow: "2" } });
  await view.tap({ dataset: { jsTab: "options" } });
  const key = jobServicesTargetKey({ kind: "project", node_id: "P-JOB" });
  assert.match(pickState(view.html(), key), /checked/);
  await view.type({ dataset: { jsPick: key }, checked: false });
  await view.tap({ dataset: { jsAction: "save" } });
  const assign = writeFor(view.calls, "POST", `${BASE}/2/assign`);
  assert.deepEqual(assign.add, []);
  assert.deepEqual(assign.remove, [{ kind: "project", node_id: "P-JOB" }]);
  assert.equal(assign.revision, 5);
  assert.deepEqual((view.jobs().find((row) => row.job_num === 2)?.targets ?? []).length, 0);
});

test("a Save that changed nothing writes nothing", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsAction: "save" } });
  assert.deepEqual(writes(view.calls), []);
  assert.equal(notice(view.html()).state, "info");
  assert.equal(notice(view.html()).message, say("Nothing changed to save.", ""));
});

test("a stale revision is shown as the register answered it, then the list is re-read", async () => {
  const view = await openWindow({ editRefusal: { code: "JOB_SERVICE_STALE_REVISION", details: { reason: "3" } } });
  const readsBefore = view.calls.filter((call) => call.method === "GET").length;
  await view.type({ dataset: { jsField: "job_name" }, value: "Contended name" });
  await view.tap({ dataset: { jsAction: "save" } });
  const message = notice(view.html()).message;
  assert.match(message, /JOB_SERVICE_STALE_REVISION/, message);
  assert.match(message, /detail 3/, message);
  assert.equal(message.includes("conflict"), false, message);
  assert.equal(view.calls.filter((call) => call.method === "GET").length > readsBefore, true);
  // The re-read row is the register's, so the next Save rides the fresh revision.
  assert.equal(fieldTag(view.html(), "job_name").includes(`value="Weekly schedule"`), true);
});

test("Ch.14's lock refusal arrives with the register's own code", async () => {
  // Ch.14 locks a type once the job has targets, so the row carries one. The fake types into the select as
  // if the client had learned of the lock only on the way to the register, which is the case the boundary
  // exists to answer.
  const view = await openWindow({
    jobs: [rowWith({
      job_name: "Weekly schedule",
      job_num: 1,
      revision: 3,
      service_type: "schedule",
      service_type_label: TYPE_LABELS.schedule,
      targets: Object.freeze([Object.freeze({ kind: "project" as const, node_id: "P-JOB" })]),
      type_locked: true,
    })],
  });
  await view.type({ dataset: { jsField: "service_type" }, value: "batch_reports" });
  await view.tap({ dataset: { jsAction: "save" } });
  assert.match(notice(view.html()).message, /JOB_SERVICE_TYPE_LOCKED/);
  assert.equal(cellTexts(view.html(), 1)[3], "Schedule");
  // The refusal is the end of the write: no assign follows and the re-read row keeps the stored type.
  assert.deepEqual(writes(view.calls).map((call) => `${call.method} ${call.path}`), [`PATCH ${BASE}/1`]);
  assert.equal(selectedOption(view.html(), "service_type"), "schedule");
});

test("Delete posts the row's own revision and repaints the register", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsRow: "3" } });
  await view.tap({ dataset: { jsAction: "delete" } });
  const body = writeFor(view.calls, "DELETE", `${BASE}/3`);
  assert.equal(body.revision, 2);
  assert.deepEqual([...view.html().matchAll(/<tr data-js-row="(\d+)"/g)].map((match) => match[1]), ["1", "2"]);
  assert.match(notice(view.html()).message, /Deleted: 1/);
  assert.equal(view.notices.length > 0, true);
});

test("a refused Delete keeps its code on the panel and its row in the list", async () => {
  const view = await openWindow({ deleteRefusal: { code: "JOB_SERVICE_WRITE_REFUSED", details: { reason: "in use" } } });
  await view.tap({ dataset: { jsAction: "delete" } });
  assert.match(notice(view.html()).message, /JOB_SERVICE_WRITE_REFUSED — detail in use/);
  assert.equal(/<tr data-js-row="3"/.test(view.html()), true);
});

test("Job Options reads the project register and says so", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsTab: "options" } });
  const html = view.html();
  assert.equal(paintedText(html, /data-js-browse-caption>([\s\S]*?)<\/p>/, "the EPS divergence"),
    say("Ch.14 lists projects/EPS nodes of the enterprise breakdown. This deployment has no EPS tree, so the list is the project register.", ""));
  assert.deepEqual([...html.matchAll(/data-js-target="([^"]*)"/g)].map((match) => match[1]), [
    jobServicesTargetKey({ kind: "project", node_id: "P-JOB" }),
    jobServicesTargetKey({ kind: "project", node_id: "P-2" }),
    jobServicesTargetKey({ kind: "project", node_id: "P-3" }),
  ]);
  assert.equal(/data-js-field="(default_project_id|new_data_date)"/.test(html), true);
  assert.equal(/data-js-field="(batch_report_id|send_report_to|export_to)"/.test(html), false);
});

test("a stored node the browse cannot list is painted as assigned, never as an empty EPS", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsRow: "3" } });
  await view.tap({ dataset: { jsTab: "options" } });
  const html = view.html();
  const key = jobServicesTargetKey({ kind: "eps", node_id: "1|Offshore" });
  assert.deepEqual([...html.matchAll(/data-js-stored="([^"]*)"/g)].map((match) => match[1]), [key]);
  assert.equal(/data-js-pick=/.test(html), true);
  // The batch-report fields belong to this type, and the Ch.14 "(For Batch Reports only)" cells print.
  assert.equal(fieldTag(html, "batch_report_id").includes(`value="BR-7"`), true);
  assert.equal(/data-js-field="(new_data_date|export_to)"/.test(html), false);
});

test("a project register that cannot be read is a failure, not an empty assignment list", async () => {
  const view = await openWindow({ projectsRefusal: { code: "PRIVILEGE_DENIED", details: { privilege: PRIVILEGE } } });
  await view.tap({ dataset: { jsTab: "options" } });
  const html = view.html();
  assert.equal(/data-js-browse-failed/.test(html), true);
  assert.match(notice(html).message, /The project register could not be read\.: PRIVILEGE_DENIED/);
  assert.deepEqual([...html.matchAll(/data-js-pick="([^"]*)"/g)].map((match) => match[1]), []);
  // The row's own stored list is still painted, and Save cannot un-assign what the browse failed to show.
  await view.tap({ dataset: { jsAction: "save" } });
  assert.deepEqual(writes(view.calls), []);
});

test("a last run the register refused is reported as refused", async () => {
  const view = await openWindow();
  await view.tap({ dataset: { jsRow: "2" } });
  const html = view.html();
  assert.equal(paintedText(html, /data-js-last-run-label="[^"]*">([\s\S]*?)<\/p>/, "the last run status"),
    `${say("Last Run Status", "")}: JOB_SERVICE_SERVER_COMPONENT_NOT_INSTALLED`);
  assert.match(paintedText(html, /data-js-last-run-detail>([\s\S]*?)<\/p>/, "the run explanation"),
    /Job Service Server component is not installed/);
  assert.equal(attr(tag(html, /<p data-js-last-run-label="[^"]*"/, "the last run marker"), "data-js-last-run-label"), "false");
  // A row whose history says otherwise is read from the history route, the way Ch.14's field is.
  await view.tap({ dataset: { jsRow: "1" } });
  assert.equal(paintedText(view.html(), /data-js-last-run-label="[^"]*">([\s\S]*?)<\/p>/, "the last run status"),
    `${say("Last Run Status", "")}: OK`);
});

test("the tab buttons are Ch.11's two tabs and switching them writes nothing", async () => {
  const view = await openWindow();
  assert.deepEqual([...view.html().matchAll(/<button type="button" data-js-tab="([a-z]+)"/g)].map((match) => match[1]),
    ["details", "options"]);
  assert.equal(attr(tag(view.html(), /<div class="cp-admin-body" data-js-body data-js-body-tab="[a-z]+"/, "the body"), "data-js-body-tab"), "details");
  await view.tap({ dataset: { jsTab: "options" } });
  assert.equal(/data-js-options/.test(view.html()), true);
  assert.equal(/data-js-details/.test(view.html()), false);
  assert.deepEqual(writes(view.calls), []);
});

test("the window opens as a modal register and closes itself once", async () => {
  const mounted = mountHost();
  const { transport } = fixtureServer();
  const closed: string[] = [];
  mountWorkspaceJobServicesDialog({
    canAdminister: true,
    context,
    locale: "en-US" as never,
    onClosed: () => closed.push("closed"),
    transport,
  });
  await settleTwice();
  const dialogs = mounted.dialogs();
  assert.equal(dialogs.length, 1, "the dialog was not appended");
  const dialog = dialogs[0] as FakeNode;
  assert.equal(dialog.tagName, "dialog");
  assert.match(dialog.className, /cp-modal-register/);
  assert.equal(dialog.open, true);
  assert.equal((dialog.children[0] as FakeNode).dataset.jobServicesHeading !== undefined, true);
  assert.equal((dialog.children[2] as FakeNode).innerHTML.includes("Close"), true);
  dialog.dispatch("click", fakeTarget({ dataset: { jsAction: "close-dialog" } }));
  await settle();
  assert.deepEqual(closed, ["closed"]);
  assert.equal(mounted.dialogs().length, 0);
  // The register is gone, so a second close on the same node must not announce it a second time.
  dialog.dispatch("click", fakeTarget({ dataset: { jsAction: "close-dialog" } }));
  await settle();
  assert.deepEqual(closed, ["closed"]);
  assert.equal(dialog.open, false);
  // Opening the window twice leaves one register, not a stack of them.
  mountWorkspaceJobServicesDialog({ canAdminister: true, context, locale: "en-US" as never, transport });
  await settleTwice();
  mountWorkspaceJobServicesDialog({ canAdminister: true, context, locale: "en-US" as never, transport });
  await settleTwice();
  assert.equal(mounted.dialogs().length, 1);
});

test("the Persian captions come from the same translation call the rest of the shell uses", async () => {
  const view = await openWindow({ locale: "fa-IR" });
  const html = view.html();
  const fa = (english: string, persian: string): string =>
    translateWorkspaceUiText("fa-IR" as never, english, persian);
  assert.deepEqual([...html.matchAll(/<th data-js-column="[^"]*">([^<]*)<\/th>/g)].map((match) => match[1]), [
    fa("Job #", "شمارهٔ کار"),
    fa("Job Name", "نام کار"),
    fa("Status", "وضعیت"),
    fa("Service Type", "نوع سرویس"),
    fa("Last Run", "آخرین اجرا"),
    fa("Next Run", "اجرای بعدی"),
  ]);
  assert.match(html, new RegExp(fa("Add", "افزودن")));
  assert.match(html, new RegExp(fa("Delete", "حذف")));
  // Ch.14 prints exactly those two buttons for the list; a Run Now would be a third.
  assert.deepEqual([...html.matchAll(/data-js-action="([a-z-]+)"/g)].map((match) => match[1]).sort(),
    ["add", "delete", "reload", "save"]);
});

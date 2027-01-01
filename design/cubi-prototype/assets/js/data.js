/* ==========================================================================
   CUBI prototype — synthetic demonstration data
   All projects, people, costs and dates are invented for design review.
   No customer, production or private project data is used.
   ========================================================================== */

export const DEMO_DATA_DATE = "2026-11-20";

export const project = {
  id: "NWX-2",
  name: { en: "Northwind Rail Extension — Phase 2", fa: "توسعه راه‌آهن نورث‌ویند — فاز ۲" },
  client: { en: "Northwind Transit Authority", fa: "سازمان حمل‌ونقل نورث‌ویند" },
  location: { en: "Manchester, United Kingdom", fa: "منچستر، بریتانیا" },
  contract: "NWX-2-CIV-014",
  baseline: { en: "Approved Baseline v12", fa: "مبناي تأییدشده v12" },
  layout: { en: "Controls Review v3", fa: "بازبینی کنترل‌ها v3" },
  calendar: { en: "5-Day Workweek (demo)", fa: "هفتهٔ کاری ۵ روزه (نمونه)" },
  currency: "EUR",
  status: { en: "In control", fa: "تحت کنترل" },
  dataDate: DEMO_DATA_DATE,
  start: "2026-09-21",
  finish: "2027-06-30",
  percent: 41,
  budget: 21946000,
  forecast: 22280000,
};

export const wbs = [
  { id: "1", code: "PM-100", name: { en: "Project management", fa: "مدیریت پروژه" }, start: "2026-09-21", finish: "2027-06-29", pct: 92, cost: 164000 },
  { id: "2", code: "CW-200", name: { en: "Civil works", fa: "عملیات عمرانی" }, start: "2026-09-25", finish: "2027-03-05", pct: 48, cost: 6126000 },
  { id: "3", code: "PR-300", name: { en: "Procurement", fa: "تدارکات" }, start: "2026-10-19", finish: "2027-03-12", pct: 62, cost: 6000000 },
  { id: "4", code: "EN-400", name: { en: "Envelope works", fa: "کارهای پوسته" }, start: "2026-10-23", finish: "2027-05-28", pct: 24, cost: 3216000 },
  { id: "5", code: "ME-500", name: { en: "MEP works", fa: "کارهای مکانیکی، برقی و لوله‌کشی" }, start: "2027-03-08", finish: "2027-05-21", pct: 0, cost: 2720000 },
  { id: "6", code: "SY-600", name: { en: "Systems and commissioning", fa: "سیستم‌ها و راه‌اندازی" }, start: "2027-03-15", finish: "2027-06-30", pct: 0, cost: 3720000 },
];

/**
 * Calendars — Help v26 Chapter 3 "Defining Calendars", p.159–170. One list, three
 * scopes (global / project / resource), matching "Choose Enterprise, Calendars,
 * then choose Project" (p.161). `base` is the "Holidays and Exceptions from
 * Global Calendar" field (p.162): the dated exceptions of that global calendar are
 * inherited, its workweek is not. `workweek` is indexed by JS weekday (0 = Sunday).
 * The project default deliberately carries no exceptions and no base, so the
 * schedule shipped below is exactly the 5-day week the CPM engine computes.
 * Synthetic; no customer calendar data.
 */
export const calendars = [
  {
    id: "CAL-G-1", scope: "global", default: true, base: "",
    name: { en: "Standard 5-Day Workweek", fa: "هفتهٔ کاری ۵ روزهٔ استاندارد" },
    workweek: [false, true, true, true, true, true, false], hoursPerDay: 8,
    shift: { start: "08:00", end: "16:30" },
    exceptions: [
      { id: "X1", name: { en: "Christmas Day", fa: "روز کریسمس" }, from: "2026-12-25", to: "2026-12-25", type: "nonwork" },
      { id: "X2", name: { en: "New Year's Day", fa: "روز سال نو" }, from: "2027-01-01", to: "2027-01-01", type: "nonwork" },
    ],
  },
  {
    id: "CAL-P-1", scope: "project", default: true, base: "",
    name: { en: "5-Day Workweek (demo)", fa: "هفتهٔ کاری ۵ روزه (نمونه)" },
    workweek: [false, true, true, true, true, true, false], hoursPerDay: 8,
    shift: { start: "08:00", end: "16:30" },
    exceptions: [],
  },
  {
    id: "CAL-P-2", scope: "project", default: false, base: "",
    name: { en: "7-Day Site Calendar (demo)", fa: "تقویم کارگاه ۷ روزه (نمونه)" },
    workweek: [true, true, true, true, true, true, true], hoursPerDay: 11,
    shift: { start: "07:00", end: "18:00" },
    exceptions: [],
  },
  {
    id: "CAL-P-3", scope: "project", default: false, base: "CAL-G-1",
    name: { en: "Winter Shutdown Calendar (demo)", fa: "تقویم توقف زمستانی (نمونه)" },
    workweek: [false, true, true, true, true, true, false], hoursPerDay: 8,
    shift: { start: "08:00", end: "16:30" },
    exceptions: [{ id: "X1", name: { en: "Site shutdown", fa: "توقف کارگاه" }, from: "2026-12-24", to: "2026-12-24", type: "nonwork" }],
  },
  {
    id: "CAL-R-1", scope: "resource", default: false, shared: true, base: "CAL-G-1",
    name: { en: "Crew Shared Calendar (demo)", fa: "تقویم مشترک گروه (نمونه)" },
    workweek: [false, true, true, true, true, true, false], hoursPerDay: 8,
    shift: { start: "08:00", end: "16:30" },
    exceptions: [],
  },
  {
    id: "CAL-R-2", scope: "resource", default: false, shared: false, base: "",
    name: { en: "Site Engineer Personal Calendar (demo)", fa: "تقویم شخصی مهندس سایت (نمونه)" },
    workweek: [false, true, true, true, true, false, false], hoursPerDay: 6,
    shift: { start: "09:00", end: "15:30" },
    exceptions: [{ id: "X1", name: { en: "Training day", fa: "روز آموزشی" }, from: "2026-11-26", to: "2026-11-26", type: "custom", hours: 2 }],
  },
];

export const DEFAULT_PROJECT_CALENDAR = "CAL-P-1";

/**
 * kind: task | milestone
 * status: complete | active | planned
 * calendar: the project calendar assigned to the activity (Help p.161–163)
 */
const rawActivities = [
  { id: "A100", wbs: "1", name: { en: "Project kickoff", fa: "آغاز پروژه" }, duration: 1, pct: 100, start: "2026-09-21", finish: "2026-09-21", baselineFinish: "2026-09-21", float: 12, cost: 24000, status: "complete", critical: false, kind: "task" },
  { id: "A110", wbs: "1", name: { en: "Mobilization", fa: "تجهیز کارگاه" }, duration: 3, pct: 100, start: "2026-09-22", finish: "2026-09-24", baselineFinish: "2026-09-24", float: 10, cost: 86000, status: "complete", critical: false, kind: "task" },
  { id: "A120", wbs: "1", name: { en: "Project closeout", fa: "اختتام پروژه" }, duration: 2, pct: 0, start: "2027-06-28", finish: "2027-06-29", baselineFinish: "2027-06-29", float: 0, cost: 54000, status: "planned", critical: true, kind: "task" },
  { id: "A200", wbs: "2", name: { en: "Site survey and geotechnical investigation", fa: "برداشت و بررسی ژئوتکنیک سایت" }, duration: 4, pct: 100, start: "2026-09-25", finish: "2026-09-30", baselineFinish: "2026-09-30", float: 7, cost: 128000, status: "complete", critical: false, kind: "task" },
  { id: "A210", wbs: "2", name: { en: "Earthworks", fa: "خاک‌برداری" }, duration: 8, pct: 100, start: "2026-10-07", finish: "2026-10-16", baselineFinish: "2026-10-16", float: 2, cost: 412000, status: "complete", critical: false, kind: "task" },
  { id: "A220", wbs: "2", name: { en: "Piling and foundations", fa: "شمع‌کوبی و فونداسیون" }, duration: 38, pct: 62, start: "2026-10-19", finish: "2026-12-11", baselineFinish: "2026-12-04", float: 0, cost: 1864000, status: "active", critical: true, kind: "task" },
  { id: "A230", wbs: "2", name: { en: "Site utilities diversion", fa: "انتقال تأسیسات سایت" }, duration: 44, pct: 45, start: "2026-11-02", finish: "2027-01-08", baselineFinish: "2027-01-04", float: 0, cost: 742000, status: "active", critical: true, kind: "task" },
  { id: "A240", wbs: "2", name: { en: "Steel erection", fa: "نصب سازهٔ فولادی" }, duration: 40, pct: 0, start: "2027-01-11", finish: "2027-03-05", baselineFinish: "2027-03-03", float: 0, cost: 2980000, status: "planned", critical: true, kind: "task" },
  { id: "A300", wbs: "3", name: { en: "Structural steel procurement", fa: "تأمین فولاد سازه" }, duration: 45, pct: 90, start: "2026-10-19", finish: "2027-01-22", baselineFinish: "2027-01-26", float: 5, cost: 3240000, status: "active", critical: false, kind: "task" },
  { id: "A310", wbs: "3", name: { en: "Track and switch procurement", fa: "تأمین ریل و سوزن" }, duration: 60, pct: 35, start: "2026-11-02", finish: "2027-03-12", baselineFinish: "2027-03-20", float: 8, cost: 2760000, status: "active", critical: false, kind: "task" },
  { id: "A400", wbs: "4", name: { en: "Envelope mock-up approval", fa: "تأیید نمونهٔ پوسته" }, duration: 8, pct: 100, start: "2026-10-23", finish: "2026-11-03", baselineFinish: "2026-11-03", float: 12, cost: 96000, status: "complete", critical: false, kind: "task" },
  { id: "A410", wbs: "4", name: { en: "Facade and envelope", fa: "نما و پوستهٔ ساختمان" }, duration: 55, pct: 0, start: "2027-03-08", finish: "2027-05-28", baselineFinish: "2027-05-26", float: 4, cost: 3120000, status: "planned", critical: false, kind: "task" },
  { id: "A500", wbs: "5", name: { en: "MEP first fix", fa: "لوله‌کشی و سیم‌کشی مرحلهٔ اول" }, duration: 30, pct: 0, start: "2027-03-08", finish: "2027-04-16", baselineFinish: "2027-04-15", float: 6, cost: 1480000, status: "planned", critical: false, kind: "task" },
  { id: "A510", wbs: "5", name: { en: "MEP second fix", fa: "نصب نهایی تأسیسات" }, duration: 25, pct: 0, start: "2027-04-19", finish: "2027-05-21", baselineFinish: "2027-05-20", float: 6, cost: 1240000, status: "planned", critical: false, kind: "task" },
  { id: "A600", wbs: "6", name: { en: "Signalling integration", fa: "یکپارچه‌سازی سیستم علائم" }, duration: 35, pct: 0, start: "2027-03-15", finish: "2027-04-30", baselineFinish: "2027-04-28", float: 0, cost: 2180000, status: "planned", critical: true, kind: "task" },
  { id: "A610", wbs: "6", name: { en: "Testing and commissioning", fa: "آزمون و راه‌اندازی" }, duration: 25, pct: 0, start: "2027-05-03", finish: "2027-06-04", baselineFinish: "2027-06-02", float: 0, cost: 1540000, status: "planned", critical: true, kind: "task" },
  { id: "M700", wbs: "6", name: { en: "Substantial completion", fa: "تکمیل اساسی" }, duration: 0, pct: 0, start: "2027-06-30", finish: "2027-06-30", baselineFinish: "2027-06-30", float: 0, cost: 0, status: "planned", critical: true, kind: "milestone" },

];

/**
 * WBS hierarchy (synthetic, 4 levels incl. roots). Activity order and IDs are
 * intentionally unchanged from the earlier flat demo so data-integrity checks
 * can compare the same 17 activities and 16 links before/after view operations.
 */
export const wbsNodes = [
  { id: "W1", parent: null, code: "PM-100", name: { en: "Project management", fa: "مدیریت پروژه" } },
  { id: "W1-1", parent: "W1", code: "PM-110", name: { en: "Initiation and mobilization", fa: "آغاز و تجهیز" } },
  { id: "W1-2", parent: "W1", code: "PM-120", name: { en: "Project closeout", fa: "اختتام پروژه" } },
  { id: "W2", parent: null, code: "CW-200", name: { en: "Civil works", fa: "عملیات عمرانی" } },
  { id: "W2-1", parent: "W2", code: "CW-210", name: { en: "Site preparation", fa: "آماده‌سازی سایت" } },
  { id: "W2-2", parent: "W2", code: "CW-220", name: { en: "Structures", fa: "سازه‌ها" } },
  { id: "W2-2-1", parent: "W2-2", code: "CW-221", name: { en: "Foundations and utilities", fa: "فونداسیون و تأسیسات" } },
  { id: "W2-2-2", parent: "W2-2", code: "CW-222", name: { en: "Superstructure", fa: "روسازه" } },
  { id: "W3", parent: null, code: "PR-300", name: { en: "Procurement", fa: "تدارکات" } },
  { id: "W3-1", parent: "W3", code: "PR-310", name: { en: "Structural steel", fa: "فولاد سازه" } },
  { id: "W3-2", parent: "W3", code: "PR-320", name: { en: "Track and switch", fa: "ریل و سوزن" } },
  { id: "W4", parent: null, code: "EN-400", name: { en: "Envelope works", fa: "کارهای پوسته" } },
  { id: "W4-1", parent: "W4", code: "EN-410", name: { en: "Mock-up and approval", fa: "نمونه و تأیید" } },
  { id: "W4-2", parent: "W4", code: "EN-420", name: { en: "Facade and envelope", fa: "نما و پوستهٔ ساختمان" } },
  { id: "W5", parent: null, code: "ME-500", name: { en: "MEP works", fa: "کارهای مکانیکی، برقی و لوله‌کشی" } },
  { id: "W5-1", parent: "W5", code: "ME-510", name: { en: "MEP installation", fa: "نصب تأسیسات" } },
  { id: "W6", parent: null, code: "SY-600", name: { en: "Systems and commissioning", fa: "سیستم‌ها و راه‌اندازی" } },
  { id: "W6-1", parent: "W6", code: "SY-610", name: { en: "Signalling and testing", fa: "علائم و آزمون" } },
  { id: "W6-2", parent: "W6", code: "SY-620", name: { en: "Completion", fa: "تکمیل" } },
];

const ACTIVITY_NODE = {
  A100: "W1-1", A110: "W1-1", A120: "W1-2",
  A200: "W2-1", A210: "W2-1",
  A220: "W2-2-1", A230: "W2-2-1", A240: "W2-2-2",
  A300: "W3-1", A310: "W3-2",
  A400: "W4-1", A410: "W4-2",
  A500: "W5-1", A510: "W5-1",
  A600: "W6-1", A610: "W6-1", M700: "W6-2",
};

export const activities = rawActivities.map((a) => ({ ...a, node: ACTIVITY_NODE[a.id], calendar: DEFAULT_PROJECT_CALENDAR }));

/** Activity-code dictionary (project scope) and UDF values — synthetic. */
export const activityCodeSets = [
  { id: "discipline", name: { en: "Discipline", fa: "رشته" }, values: [
    { code: "PM", name: { en: "Project management", fa: "مدیریت پروژه" } },
    { code: "CIV", name: { en: "Civil", fa: "عمرانی" } },
    { code: "PRC", name: { en: "Procurement", fa: "تدارکات" } },
    { code: "ENV", name: { en: "Envelope", fa: "پوسته" } },
    { code: "MEP", name: { en: "MEP", fa: "تأسیسات" } },
    { code: "SYS", name: { en: "Systems", fa: "سیستم‌ها" } },
  ] },
  { id: "phase", name: { en: "Phase", fa: "فاز" }, values: [
    { code: "P1", name: { en: "Mobilize", fa: "تجهیز" } },
    { code: "P2", name: { en: "Build", fa: "اجرا" } },
    { code: "P3", name: { en: "Commission", fa: "راه‌اندازی" } },
  ] },
];

export const udfDefs = [
  { id: "zone", name: { en: "Zone", fa: "پهنه" }, type: "Text" },
  { id: "package", name: { en: "Work package", fa: "بستهٔ کاری" }, type: "Text" },
  { id: "risk", name: { en: "Risk rating", fa: "درجهٔ ریسک" }, type: "List" },
];

const DISCIPLINE = { A100: "PM", A110: "PM", A120: "PM", A200: "CIV", A210: "CIV", A220: "CIV", A230: "CIV", A240: "CIV", A300: "PRC", A310: "PRC", A400: "ENV", A410: "ENV", A500: "MEP", A510: "MEP", A600: "SYS", A610: "SYS", M700: "SYS" };
const PHASE = { A100: "P1", A110: "P1", A120: "P3", A200: "P1", A210: "P1", A220: "P2", A230: "P2", A240: "P2", A300: "P2", A310: "P2", A400: "P1", A410: "P2", A500: "P2", A510: "P2", A600: "P3", A610: "P3", M700: "P3" };
const ZONE = { A100: "Z1", A110: "Z1", A120: "Z3", A200: "Z1", A210: "Z1", A220: "Z2", A230: "Z2", A240: "Z2", A300: "Z2", A310: "Z2", A400: "Z1", A410: "Z2", A500: "Z2", A510: "Z2", A600: "Z3", A610: "Z3", M700: "Z3" };
const PACKAGE = { A100: "P-01", A110: "P-01", A120: "P-06", A200: "P-02", A210: "P-02", A220: "P-03", A230: "P-03", A240: "P-04", A300: "P-05", A310: "P-05", A400: "P-04", A410: "P-04", A500: "P-05", A510: "P-05", A600: "P-06", A610: "P-06", M700: "P-06" };
const RISK = { A220: "High", A240: "High", A230: "Medium", A300: "Medium", A600: "High" };

export const activityMeta = Object.fromEntries(rawActivities.map((a) => [a.id, {
  discipline: DISCIPLINE[a.id],
  phase: PHASE[a.id],
  zone: ZONE[a.id],
  package: PACKAGE[a.id],
  risk: RISK[a.id] || "Low",
}]));

export const baselines = [
  { id: "BL-v12", name: { en: "Approved Baseline v12", fa: "مبناي تأییدشده v12" }, active: true, date: "2026-11-20" },
  { id: "BL-v11", name: { en: "Baseline v11", fa: "مبناي v11" }, active: false, date: "2026-09-30" },
];

export const links = [
  { from: "A100", to: "A110", type: "FS", lag: 0, critical: false },
  { from: "A110", to: "A200", type: "FS", lag: 0, critical: false },
  { from: "A200", to: "A210", type: "FS", lag: 0, critical: false },
  { from: "A210", to: "A220", type: "FS", lag: 0, critical: true },
  { from: "A210", to: "A230", type: "SS", lag: 5, critical: false },
  { from: "A220", to: "A240", type: "FS", lag: 0, critical: true },
  { from: "A230", to: "A240", type: "FS", lag: 0, critical: true },
  { from: "A300", to: "A240", type: "FS", lag: 0, critical: true },
  { from: "A240", to: "A410", type: "FS", lag: 0, critical: false },
  { from: "A310", to: "A410", type: "SS", lag: 15, critical: false },
  { from: "A410", to: "A500", type: "FS", lag: 0, critical: false },
  { from: "A500", to: "A510", type: "FS", lag: 0, critical: false },
  { from: "A500", to: "A600", type: "SS", lag: 0, critical: false },
  { from: "A600", to: "A610", type: "FS", lag: 0, critical: true },
  { from: "A510", to: "A610", type: "FS", lag: 0, critical: false },
  { from: "A610", to: "M700", type: "FS", lag: 0, critical: true },
];

export const activityDetails = {
  A220: {
    type: "Task dependent",
    durationType: "Fixed duration & units",
    calendar: { en: "5-Day Workweek (demo)", fa: "هفتهٔ کاری ۵ روزه (نمونه)" },
    responsible: "M. Okafor",
    primaryResource: { en: "Piling Crew A", fa: "گروه شمع‌کوبی الف" },
    costAccount: "CW-2200 · Foundations",
    percentType: "Duration",
    code: "NWX-CIV-PIL",
    description: {
      en: "Install 148 bored piles (900–1200 mm) and pile caps for the elevated guideway. Pile load tests are complete; production is 62% and forecast to finish 5 working days beyond baseline.",
      fa: "اجرای ۱۴۸ شمع حفاری‌شده (۹۰۰ تا ۱۲۰۰ میلی‌متر) و کلاهک شمع برای مسیر elevated. آزمون بارگذاری کامل شده؛ پیشرفت ۶۲٪ و پیش‌بینی پایان ۵ روز کاری پس از مبنا.",
    },
    predecessors: [
      { id: "A210", type: "FS", lag: "0", critical: false },
    ],
    successors: [
      { id: "A240", type: "FS", lag: "0", critical: true },
      { id: "A230", type: "SS", lag: "5", critical: true },
    ],
    resources: [
      { name: { en: "Piling Crew A", fa: "گروه شمع‌کوبی الف" }, units: "8.0", rate: "€ 72 / h", cost: 1142000, pct: 62 },
      { name: { en: "Piling rig — Bauer BG 28", fa: "دستگاه شمع‌کوبی Bauer BG 28" }, units: "1.0", rate: "€ 310 / h", cost: 602000, pct: 62 },
      { name: { en: "Concrete supply — C35/45", fa: "تأمین بتن C35/45" }, units: "—", rate: "€ 96 / m³", cost: 120000, pct: 58 },
    ],
    cost: { budget: 1864000, actual: 1184000, committed: 384000, forecast: 1918000 },
  },
};

export const resourceHistogram = {
  labels: ["Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun"],
  capacity: [70, 80, 90, 90, 96, 96, 104, 104, 88, 72],
  demand: [18, 44, 68, 74, 88, 92, 96, 101, 79, 54],
};

export const portfolio = {
  name: { en: "EMEA Infrastructure Portfolio", fa: "پورتفولیوی زیرساخت اروپا، خاورمیانه و آفریقا" },
  period: { en: "Oct 2026", fa: "اکتبر ۲۰۲۶" },
  kpis: [
    { key: "active", label: { en: "Active projects", fa: "پروژه‌های فعال" }, value: "6", delta: { en: "1 added this quarter", fa: "۱ پروژه در این فصل" }, tone: "neutral" },
    { key: "risk", label: { en: "At risk", fa: "در معرض خطر" }, value: "2", delta: { en: "SPI below 0.90", fa: "SPI کمتر از ۰٫۹۰" }, tone: "bad" },
    { key: "budget", label: { en: "Portfolio budget", fa: "بودجهٔ پورتفولیو" }, value: "€ 412.8M", delta: { en: "Approved baseline", fa: "مبنای تأییدشده" }, tone: "neutral" },
    { key: "overrun", label: { en: "Forecast overrun", fa: "پیش‌بینی بیش‌بودجه" }, value: "+2.1%", delta: { en: "€ 8.6M above baseline", fa: "۸٫۶ میلیون یورو بالاتر از مبنا" }, tone: "bad" },
  ],
  projects: [
    { code: "PRJ-2401", name: { en: "Northwind Rail Extension — Phase 2", fa: "توسعه راه‌آهن نورث‌ویند — فاز ۲" }, region: "UK", health: "watch", pct: 41, spi: 0.97, cpi: 1.02, finishVar: "+0.0", budget: 21.9, risk: 62, engineering: true },
    { code: "PRJ-2388", name: { en: "Harbour Water Treatment Upgrade", fa: "ارتقای تصفیه‌خانهٔ بندر" }, region: "NL", health: "healthy", pct: 88, spi: 1.04, cpi: 1.08, finishVar: "−1.2", budget: 64.2, risk: 24 },
    { code: "PRJ-2412", name: { en: "Metro Line C Systems Integration", fa: "یکپارچه‌سازی سیستم‌های خط C مترو" }, region: "DE", health: "risk", pct: 46, spi: 0.86, cpi: 0.92, finishVar: "+3.1", budget: 118.4, risk: 84 },
    { code: "PRJ-2395", name: { en: "Coastal Flood Defence — Phase 3", fa: "دفاع ساحلی در برابر سیل — فاز ۳" }, region: "UK", health: "watch", pct: 61, spi: 0.95, cpi: 0.97, finishVar: "+1.4", budget: 87.6, risk: 57 },
    { code: "PRJ-2420", name: { en: "Airport Terminal Baggage Systems", fa: "سیستم‌های بار ترمینال فرودگاه" }, region: "FR", health: "healthy", pct: 33, spi: 1.01, cpi: 1.03, finishVar: "−0.3", budget: 73.8, risk: 31 },
    { code: "PRJ-2431", name: { en: "Hydrogen Plant Civil Works", fa: "کارهای عمرانی کارخانهٔ هیدروژن" }, region: "ES", health: "risk", pct: 19, spi: 0.81, cpi: 0.89, finishVar: "+4.2", budget: 46.9, risk: 79 },
  ],
  risks: [
    { score: 16, title: { en: "Metro Line C signalling interface delays", fa: "تأخیر رابط سیستم علائم خط C مترو" }, meta: { en: "PRJ-2412 · owner: Systems board", fa: "PRJ-2412 · مالک: هیئت سیستم‌ها" }, tone: "bad" },
    { score: 12, title: { en: "Hydrogen plant permits still open", fa: "مجوزهای کارخانهٔ هیدروژن باز است" }, meta: { en: "PRJ-2431 · owner: Country director", fa: "PRJ-2431 · مالک: مدیر کشور" }, tone: "bad" },
    { score: 9, title: { en: "Steel price escalation on NWX-2", fa: "افزایش قیمت فولاد در NWX-2" }, meta: { en: "PRJ-2401 · owner: Procurement", fa: "PRJ-2401 · مالک: تدارکات" }, tone: "warn" },
  ],
  heatmap: [2, 3, 2, 1, 0, 4, 3, 2, 1, 1, 3, 2, 1, 1, 0, 2, 1, 0, 0, 0],
  sCurve: {
    labels: ["Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb"],
    planned: [8, 16, 25, 34, 43, 52, 61, 69, 77, 84, 91, 97],
    actual: [7, 15, 23, 31, 39, 47, 54, 60, 65, null, null, null],
    forecast: [null, null, null, null, null, null, null, null, 65, 72, 80, 88],
  },
};

export const scenario = {
  base: { id: "BL-12", name: { en: "Approved Baseline v12", fa: "مبناي تأییدشده v12" }, finish: "2027-06-30", cost: 21946000, peak: 86, critical: 4 },
  current: { id: "SC-03", name: { en: "Second piling crew + civil resequence", fa: "گروه دوم شمع‌کوبی + بازتوالی عمرانی" }, finishOffset: -11, costDelta: 397000, peakDelta: 16, criticalDelta: -1 },
  assumptions: [
    { id: "crew2", title: { en: "Second piling crew available from 2 Nov", fa: "گروه دوم شمع‌کوبی از ۲ نوامبر در دسترس است" }, detail: { en: "Rig + 8 operatives; +€310k direct cost", fa: "دستگاه + ۸ نیرو؛ ۳۱۰ هزار یورو هزینهٔ مستقیم" }, days: -6, cost: 310000, peak: 16, on: true },
    { id: "overtime", title: { en: "10% overtime on civil works", fa: "۱۰٪ اضافه‌کاری در عملیات عمرانی" }, detail: { en: "Weekday overtime; +€182k", fa: "اضافه‌کاری روزهای کاری؛ ۱۸۲ هزار یورو" }, days: -3, cost: 182000, peak: 8, on: true },
    { id: "resequence", title: { en: "Resequence track procurement", fa: "بازتوالی تأمین ریل" }, detail: { en: "Supplier float released; −€95k holding", fa: "آزادسازی شناوری تأمین‌کننده؛ ۹۵ هزار یورو کاهش" }, days: -2, cost: -95000, peak: 0, on: true },
    { id: "buffer", title: { en: "Release 3 days of schedule buffer", fa: "آزادسازی ۳ روز بافر زمان‌بندی" }, detail: { en: "Reduces contingency; −€60k, increases exposure", fa: "کاهش ذخیره؛ ۶۰ هزار یورو کاهش، افزایش ریسک" }, days: 3, cost: -60000, peak: 0, on: false },
  ],
  wbsCompare: [
    { code: "CW-200", name: { en: "Civil works", fa: "عملیات عمرانی" }, baseCost: 6.126, scnCost: 6.573, baseFinish: "2027-03-05", scnFinish: "2027-02-22" },
    { code: "PR-300", name: { en: "Procurement", fa: "تدارکات" }, baseCost: 6.0, scnCost: 6.0, baseFinish: "2027-03-12", scnFinish: "2027-03-10" },
    { code: "EN-400", name: { en: "Envelope works", fa: "کارهای پوسته" }, baseCost: 3.216, scnCost: 3.216, baseFinish: "2027-05-28", scnFinish: "2027-05-28" },
    { code: "SY-600", name: { en: "Systems and commissioning", fa: "سیستم‌ها و راه‌اندازی" }, baseCost: 3.72, scnCost: 3.72, baseFinish: "2027-06-30", scnFinish: "2027-06-19" },
  ],
};

export const reports = {
  title: { en: "Monthly Project Controls Report", fa: "گزارش ماهانهٔ کنترل پروژه" },
  period: { en: "October 2026", fa: "اکتبر ۲۰۲۶" },
  revision: "R03",
  preparedBy: "Sara Ahmadi · Project Controls Lead",
  approvedBy: "D. Whitfield · Project Director",
  status: { en: "Draft for review", fa: "پیش‌نویس برای بازبینی" },
  sCurve: {
    labels: ["Sep 26", "Oct 26", "Nov 26", "Dec 26", "Jan 27", "Feb 27", "Mar 27", "Apr 27", "May 27", "Jun 27"],
    planned: [6, 13, 21, 29, 37, 45, 53, 61, 70, 79],
    actual: [5, 11, 18, null, null, null, null, null, null, null],
    forecast: [5, 11, 18, 26, 34, 43, 52, 62, 74, 88],
  },
  cost: {
    labels: ["Sep", "Oct", "Nov"],
    budget: [0.9, 1.8, 2.7],
    earned: [0.7, 1.5, 2.3],
    actual: [0.8, 1.6, 2.5],
  },
  rows: [
    { code: "PM-100", name: { en: "Project management", fa: "مدیریت پروژه" }, planned: 92, actual: 92, ev: 151, ac: 148, var: 3 },
    { code: "CW-200", name: { en: "Civil works", fa: "عملیات عمرانی" }, planned: 52, actual: 48, ev: 2941, ac: 3068, var: -127 },
    { code: "PR-300", name: { en: "Procurement", fa: "تدارکات" }, planned: 65, actual: 62, ev: 3720, ac: 3696, var: 24 },
    { code: "EN-400", name: { en: "Envelope works", fa: "کارهای پوسته" }, planned: 28, actual: 24, ev: 772, ac: 806, var: -34 },
    { code: "ME-500", name: { en: "MEP works", fa: "کارهای مکانیکی و برقی" }, planned: 0, actual: 0, ev: 0, ac: 0, var: 0 },
    { code: "SY-600", name: { en: "Systems and commissioning", fa: "سیستم‌ها و راه‌اندازی" }, planned: 0, actual: 0, ev: 0, ac: 0, var: 0 },
  ],
  milestones: [
    { name: { en: "Guideway foundations complete", fa: "تکمیل فونداسیون مسیر" }, date: "2026-12-11", baseline: "2026-12-04", status: "watch", variance: "+5 wd" },
    { name: { en: "Steel erection complete", fa: "تکمیل نصب سازه" }, date: "2027-03-05", baseline: "2027-03-03", status: "watch", variance: "+2 wd" },
    { name: { en: "Signalling integration complete", fa: "تکمیل یکپارچه‌سازی علائم" }, date: "2027-04-30", baseline: "2027-04-28", status: "onplan", variance: "+2 wd" },
    { name: { en: "Substantial completion", fa: "تکمیل اساسی" }, date: "2027-06-30", baseline: "2027-06-30", status: "onplan", variance: "0 wd" },
  ],
};

/**
 * Resources, roles and assignments — Help v26 Chapter 3 "Defining Resources and
 * Roles" (p.170–186) and Chapter 5 "Assigning Resources and Roles to Activities"
 * (p.219–224). Synthetic; no customer resource, rate or contact data.
 *
 * Help's own definitions, kept literal in the model:
 *  · "Resources include the personnel and equipment that perform work on
 *    activities"; Labor and Nonlabor are time-based, Material "use[s] a unit of
 *    measure you can specify" (p.171, p.177–178) — `type`, `uom`.
 *  · "For each resource, set availability limits, unit prices, and a calendar to
 *    define its standard worktime" (p.171) — `limits`, `rates`, `calendar`.
 *  · Prices are time-varying on an Effective Date, with up to five rate types
 *    (p.180–181) — `rates: [{ from, price: { standard, overtime, contract } }]`.
 *  · "P6 Professional does not include expenses when leveling resources" (p.171),
 *    so a resource cost is never the whole activity budget.
 *  · `parent` is the resource hierarchy (Add/Copy/Cut-Paste/Delete-with-parent
 *    all speak about it, p.171–176); `node: true` marks a grouping resource.
 *  · Max Units/Time is "8.00h/d" — units per time, numeric plus a unit
 *    (p.180) — `maxPerTime` plus `perTimeUnit`.
 *  · Roles carry proficiency (Master, Expert, Skilled, Proficient, Inexperienced,
 *    p.183) and a Primary Role flag (p.185).
 */
export const RESOURCE_TYPES = ["labor", "nonlabor", "material"];
export const RATE_TYPES = ["standard", "overtime", "contract"];
export const PROFICIENCY_LEVELS = ["Master", "Expert", "Skilled", "Proficient", "Inexperienced"];
export const RATE_SOURCES = ["resource", "role", "override"];

/**
 * Project Details → Calculations, "Default Price/Unit for activities without
 * resource or role Price/Units" (Help p.221 note). Synthetic demo value: rows
 * that fall back to it print "^" beside the price in the Resources tab, and
 * Recalculate Assignment Costs skips rows whose Rate Source is Override (p.223).
 */
export const DEFAULT_RESOURCE_PRICE_PER_UNIT = 45;

export const resources = [
  {
    id: "RES-CIV", parent: null, node: true, active: true, type: "labor",
    name: { en: "Site Crews", fa: "گروه‌های کارگاهی" },
    maxPerTime: 0, perTimeUnit: "h/d", calendar: "", shift: "",
    roles: [], rates: [], limits: [],
    contact: { email: "", phone: "" },
    note: { en: "Hierarchy node for field crews — assignments sit on the crews below it.", fa: "گره سلسله‌مراتب برای گروه‌های میدانی — تخصیص‌ها روی گروه‌های زیرمجموعه‌اند." },
  },
  {
    id: "RES-PILE", parent: "RES-CIV", node: false, active: true, type: "labor",
    name: { en: "Piling Crew A", fa: "گروه شمع‌کوبی الف" },
    maxPerTime: 48, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-PIL", proficiency: "Expert", primary: true }],
    rates: [
      { from: "2026-09-01", price: { standard: 72, overtime: 108, contract: 65 } },
      { from: "2027-01-01", price: { standard: 78, overtime: 117, contract: 70 } },
    ],
    limits: [{ from: "2026-09-01", max: 48 }, { from: "2027-03-01", max: 32 }],
    contact: { email: "crew.a@northwind.example", phone: "+44 161 000 0101" },
    overtimeFactor: 1.5,
    note: { en: "Six operators; two rigs worked in parallel during foundations.", fa: "شش اپراتور؛ دو دستگاه به‌صورت موازی در مرحله فونداسیون." },
  },
  {
    id: "RES-EARTH", parent: "RES-CIV", node: false, active: true, type: "labor",
    name: { en: "Earthworks Crew", fa: "گروه خاک‌برداری" },
    maxPerTime: 32, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-EQP", proficiency: "Skilled", primary: true }],
    rates: [{ from: "2026-09-01", price: { standard: 58, overtime: 87, contract: 52 } }],
    limits: [{ from: "2026-09-01", max: 32 }],
    contact: { email: "earth@northwind.example", phone: "+44 161 000 0102" },
    overtimeFactor: 1.5,
    note: { en: "Excavation and haul-out crews for site preparation.", fa: "نیروی حفاری و حمل خاک برای آماده‌سازی سایت." },
  },
  {
    id: "RES-UTIL", parent: "RES-CIV", node: false, active: true, type: "labor",
    name: { en: "Utilities Subcontractor", fa: "پیمانکار تأسیسات" },
    maxPerTime: 24, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-EQP", proficiency: "Proficient", primary: false }],
    rates: [
      { from: "2026-09-01", price: { standard: 88, overtime: 132, contract: 82 } },
      { from: "2026-12-01", price: { standard: 96, overtime: 144, contract: 90 } },
    ],
    limits: [{ from: "2026-09-01", max: 24 }],
    contact: { email: "utilities@sub.example", phone: "+44 161 000 0201" },
    overtimeFactor: 1.5,
    note: { en: "Diversion of existing water, power and comms lines.", fa: "انتقال خطوط آب، برق و مخابرات موجود." },
  },
  {
    id: "RES-SURV", parent: null, node: false, active: true, type: "labor",
    name: { en: "Site Survey Team", fa: "تیم برداری سایت" },
    maxPerTime: 12, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-ENG", proficiency: "Skilled", primary: false }],
    rates: [{ from: "2026-09-01", price: { standard: 46, overtime: 69, contract: 42 } }],
    limits: [{ from: "2026-09-01", max: 12 }],
    contact: { email: "survey@northwind.example", phone: "+44 161 000 0103" },
    overtimeFactor: 1.5,
    note: { en: "Control network and setting-out.", fa: "شبکه کنترل و جای‌گذاری." },
  },
  {
    id: "RES-ENG", parent: null, node: false, active: true, type: "labor",
    name: { en: "M. Okafor — Site Engineer", fa: "ام. اوکافور — مهندس سایت" },
    maxPerTime: 8, perTimeUnit: "h/d", calendar: "CAL-R-2", shift: "",
    roles: [{ role: "ROL-ENG", proficiency: "Expert", primary: true }],
    rates: [{ from: "2026-09-01", price: { standard: 64, overtime: 96, contract: 60 } }],
    limits: [{ from: "2026-09-01", max: 8 }],
    contact: { email: "m.okafor@northwind.example", phone: "+44 161 000 0301" },
    overtimeFactor: 1.5,
    note: { en: "Personal resource calendar — Mon–Thu, six hours a day.", fa: "تقویم شخصی منابع — دوشنبه تا پنجشنبه، روزی شش ساعت." },
  },
  {
    id: "RES-STEEL", parent: "RES-CIV", node: false, active: true, type: "labor",
    name: { en: "Steel Erection Crew", fa: "گروه نصب سازه" },
    maxPerTime: 40, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-STE", proficiency: "Expert", primary: true }],
    rates: [{ from: "2026-09-01", price: { standard: 69, overtime: 104, contract: 63 } }],
    limits: [{ from: "2026-09-01", max: 40 }],
    contact: { email: "steel@northwind.example", phone: "+44 161 000 0104" },
    overtimeFactor: 1.5,
    note: { en: "Erects guideway girders and platform canopy steel.", fa: "تیرهای مسیر و سازه فلانی کانوپی سکوار." },
  },
  {
    id: "RES-SIG", parent: null, node: false, active: true, type: "labor",
    name: { en: "Signalling Team", fa: "تیم علائم‌گذاری" },
    maxPerTime: 32, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-QC", proficiency: "Master", primary: true }],
    rates: [{ from: "2026-09-01", price: { standard: 95, overtime: 143, contract: 88 } }],
    limits: [{ from: "2026-09-01", max: 32 }],
    contact: { email: "signalling@northwind.example", phone: "+44 161 000 0401" },
    overtimeFactor: 1.5,
    note: { en: "Integrates and tests trackside signalling equipment.", fa: "یکپارچه‌سازی و آزمون تجهیزات علائم خط." },
  },
  {
    id: "RES-MEP", parent: null, node: false, active: true, type: "labor",
    name: { en: "MEP Joint Venture", fa: "شرکت تعاونی مکانیکی/برقی" },
    maxPerTime: 48, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-ELE", proficiency: "Skilled", primary: true }],
    rates: [{ from: "2026-09-01", price: { standard: 61, overtime: 92, contract: 57 } }],
    limits: [{ from: "2026-09-01", max: 48 }],
    contact: { email: "mep@sub.example", phone: "+44 161 000 0501" },
    overtimeFactor: 1.5,
    note: { en: "First and second fix for stations and depots.", fa: "لوله‌کشی و سیم‌کشی مرحله اول و دوم ایستگاه‌ها و دپوها." },
  },
  {
    id: "RES-INACT", parent: null, node: false, active: false, type: "labor",
    name: { en: "Night Shift Crew (inactive)", fa: "گروه شیفت شب (غیرفعال)" },
    maxPerTime: 24, perTimeUnit: "h/d", calendar: "CAL-P-2", shift: "SHIFT-NIGHT",
    roles: [{ role: "ROL-EQP", proficiency: "Proficient", primary: false }],
    rates: [{ from: "2026-09-01", price: { standard: 74, overtime: 111, contract: 70 } }],
    limits: [{ from: "2026-09-01", max: 0 }],
    contact: { email: "night@northwind.example", phone: "+44 161 000 0109" },
    overtimeFactor: 1.5,
    note: { en: "Stand-by crew; kept in the pool with Active cleared instead of deleted.", fa: "گروه ذخیره؛ به‌جای حذف، تیک فعال بودن آن برداشته شده است." },
  },
  {
    id: "RES-RIG", parent: null, node: false, active: true, type: "nonlabor",
    name: { en: "Piling rig — Bauer BG 28", fa: "دستگاه شمع‌کوبی Bauer BG 28" },
    maxPerTime: 8, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-EQP", proficiency: "Expert", primary: false }],
    rates: [{ from: "2026-09-01", price: { standard: 310, overtime: 465, contract: 280 } }],
    limits: [{ from: "2026-09-01", max: 8 }],
    contact: { email: "plant@northwind.example", phone: "+44 161 000 0601" },
    overtimeFactor: 1.5,
    note: { en: "Nonlabor plant — measured in time, priced by the hour.", fa: "تجهیزات غیرعمقی — بر حسب زمان سنجیده و ساعتی نرخ‌گذاری می‌شود." },
  },
  {
    id: "RES-CRANE", parent: null, node: false, active: true, type: "nonlabor",
    name: { en: "LC 1500 Crawler Crane", fa: "کران زنجیری LC 1500" },
    maxPerTime: 10, perTimeUnit: "h/d", calendar: "CAL-R-1", shift: "SHIFT-DAY",
    roles: [{ role: "ROL-EQP", proficiency: "Skilled", primary: false }],
    rates: [{ from: "2026-09-01", price: { standard: 420, overtime: 630, contract: 395 } }],
    limits: [{ from: "2026-09-01", max: 10 }],
    contact: { email: "plant@northwind.example", phone: "+44 161 000 0602" },
    overtimeFactor: 1.5,
    note: { en: "Girder erection crane, hired for the superstructure window.", fa: "کران نصب تیر، اجاره‌شده برای پنجره روسازه." },
  },
  {
    id: "RES-CONC", parent: null, node: false, active: true, type: "material",
    name: { en: "Concrete supply — C35/45", fa: "تأمین بتن C35/45" },
    maxPerTime: 0, perTimeUnit: "", uom: "m³", calendar: "CAL-R-1", shift: "",
    roles: [],
    rates: [
      { from: "2026-09-01", price: { standard: 96, overtime: 0, contract: 91 } },
      { from: "2027-01-01", price: { standard: 104, overtime: 0, contract: 98 } },
    ],
    limits: [],
    contact: { email: "batching@sub.example", phone: "+44 161 000 0701" },
    note: { en: "Material resource priced per cubic metre, not per hour.", fa: "منبع مصالحی که هر متر مکعب نرخ‌گذاری می‌شود، نه هر ساعت." },
  },
  {
    id: "RES-STRS", parent: null, node: false, active: true, type: "material",
    name: { en: "Structural steel — S355", fa: "فولاد سازه S355" },
    maxPerTime: 0, perTimeUnit: "", uom: "t", calendar: "CAL-R-1", shift: "",
    roles: [],
    rates: [{ from: "2026-09-01", price: { standard: 1450, overtime: 0, contract: 1390 } }],
    limits: [],
    contact: { email: "steel@supply.example", phone: "+44 161 000 0702" },
    note: { en: "Tonnes of fabricated girder and canopy steel.", fa: "تن سازه ساخت‌شده تیر و کانوپی." },
  },
];

/** Roles — "project personnel job titles or skills" with limits and prices (p.182–184). */
export const roles = [
  {
    id: "ROL-PIL", name: { en: "Piling Operator", fa: "اپراتور شمع‌کوبی" },
    limits: [{ from: "2026-09-01", max: 48 }],
    rates: [{ from: "2026-09-01", price: { standard: 70, overtime: 105, contract: 64 } }],
    costFromUnits: true,
  },
  {
    id: "ROL-EQP", name: { en: "Plant Operator", fa: "اپراتور تجهیزات" },
    limits: [{ from: "2026-09-01", max: 40 }],
    rates: [{ from: "2026-09-01", price: { standard: 55, overtime: 83, contract: 50 } }],
    costFromUnits: true,
  },
  {
    id: "ROL-ENG", name: { en: "Civil Engineer", fa: "مهندس عمران" },
    limits: [{ from: "2026-09-01", max: 24 }],
    rates: [{ from: "2026-09-01", price: { standard: 68, overtime: 102, contract: 62 } }],
    costFromUnits: true,
  },
  {
    id: "ROL-STE", name: { en: "Steel Erector", fa: "نصاب سازه فلزی" },
    limits: [{ from: "2026-09-01", max: 40 }],
    rates: [{ from: "2026-09-01", price: { standard: 66, overtime: 99, contract: 60 } }],
    costFromUnits: true,
  },
  {
    id: "ROL-ELE", name: { en: "Electrician", fa: "برقکار" },
    limits: [{ from: "2026-09-01", max: 48 }],
    rates: [{ from: "2026-09-01", price: { standard: 59, overtime: 89, contract: 54 } }],
    costFromUnits: true,
  },
  {
    id: "ROL-QC", name: { en: "QA/QC Inspector", fa: "بازرس کنترل کیفیت" },
    limits: [{ from: "2026-09-01", max: 16 }, { from: "2027-03-01", max: 24 }],
    rates: [{ from: "2026-09-01", price: { standard: 78, overtime: 117, contract: 72 } }],
    costFromUnits: true,
  },
];

/**
 * Activity assignments — the Resources tab of Activity Details (p.219–224).
 * `kind` is "resource" or "role"; time-based rows carry units/time and the cost
 * follows the calendar's working days; material rows carry a quantity.
 * `rateType` picks the price column, `rateSource` picks Resource, Role or
 * Override (p.222), and `curve` is the resource distribution curve (p.224).
 */
export const resourceAssignments = [
  { activity: "A100", kind: "resource", ref: "RES-ENG", perTime: 4, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "even" },
  { activity: "A100", kind: "resource", ref: "RES-SURV", perTime: 4, rateType: "standard", rateSource: "resource", role: "", curve: "even" },
  { activity: "A110", kind: "resource", ref: "RES-EARTH", perTime: 16, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "front" },
  { activity: "A200", kind: "resource", ref: "RES-SURV", perTime: 12, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "bell" },
  { activity: "A200", kind: "resource", ref: "RES-ENG", perTime: 4, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "even" },
  { activity: "A210", kind: "resource", ref: "RES-EARTH", perTime: 32, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "even" },
  { activity: "A220", kind: "resource", ref: "RES-PILE", perTime: 48, rateType: "standard", rateSource: "resource", role: "ROL-PIL", curve: "even" },
  { activity: "A220", kind: "resource", ref: "RES-RIG", perTime: 8, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "even" },
  { activity: "A220", kind: "resource", ref: "RES-CONC", units: 1480, rateType: "standard", rateSource: "resource", curve: "even" },
  { activity: "A230", kind: "resource", ref: "RES-UTIL", perTime: 24, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "even" },
  { activity: "A230", kind: "resource", ref: "RES-RIG", perTime: 4, rateType: "contract", rateSource: "resource", role: "ROL-EQP", curve: "back" },
  { activity: "A240", kind: "resource", ref: "RES-STEEL", perTime: 40, rateType: "standard", rateSource: "resource", role: "ROL-STE", curve: "bell" },
  { activity: "A240", kind: "resource", ref: "RES-CRANE", perTime: 10, rateType: "standard", rateSource: "resource", role: "ROL-EQP", curve: "bell" },
  { activity: "A240", kind: "resource", ref: "RES-STRS", units: 1180, rateType: "standard", rateSource: "resource", curve: "even" },
  { activity: "A300", kind: "resource", ref: "RES-ENG", perTime: 6, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "even" },
  { activity: "A300", kind: "role", ref: "ROL-QC", perTime: 2, rateType: "standard", rateSource: "role", curve: "even" },
  { activity: "A310", kind: "role", ref: "ROL-QC", perTime: 4, rateType: "standard", rateSource: "role", curve: "even" },
  { activity: "A400", kind: "resource", ref: "RES-ENG", perTime: 4, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "even" },
  { activity: "A400", kind: "role", ref: "ROL-STE", perTime: 8, rateType: "standard", rateSource: "role", curve: "even" },
  { activity: "A410", kind: "role", ref: "ROL-STE", perTime: 24, rateType: "standard", rateSource: "role", curve: "even" },
  { activity: "A500", kind: "resource", ref: "RES-MEP", perTime: 32, rateType: "standard", rateSource: "resource", role: "ROL-ELE", curve: "even" },
  { activity: "A510", kind: "resource", ref: "RES-MEP", perTime: 24, rateType: "overtime", rateSource: "resource", role: "ROL-ELE", curve: "bell" },
  { activity: "A600", kind: "resource", ref: "RES-SIG", perTime: 32, rateType: "standard", rateSource: "resource", role: "ROL-QC", curve: "even" },
  { activity: "A610", kind: "resource", ref: "RES-SIG", perTime: 24, rateType: "standard", rateSource: "resource", role: "ROL-QC", curve: "bell" },
  { activity: "A610", kind: "resource", ref: "RES-ENG", perTime: 8, rateType: "standard", rateSource: "resource", role: "ROL-ENG", curve: "even" },
];

/** Resource shifts — Enterprise, Resource Shifts (p.173): segments must total 24h. */
export const resourceShifts = [
  {
    id: "SHIFT-DAY", name: { en: "Day Shift", fa: "شیفت روز" },
    segments: [
      { start: "07:00", hours: 9 }, { start: "16:00", hours: 3 }, { start: "19:00", hours: 12 },
    ],
  },
  {
    id: "SHIFT-NIGHT", name: { en: "Night Shift", fa: "شیفت شب" },
    segments: [
      { start: "19:00", hours: 12 }, { start: "07:00", hours: 12 },
    ],
  },
];

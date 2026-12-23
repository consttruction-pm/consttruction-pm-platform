import type { WorkbenchLocale } from "./personal-workbench.js";
import type { EnterpriseProbe } from "./personal-workbench.js";

/**
 * The visual-identity environments inside the Personal Workbench.
 *
 * The identity line designed five environments — Workbench, Enterprise,
 * Scenario, Reports and the CUBI AI surface — and they ship as their own session
 * gated document at ``/identity``. Engineering is deliberately absent: the live
 * Engineering workspace is the primary environment, it keeps its own document,
 * shell and stylesheet, and it is not restyled by this family.
 *
 * This module only offers those environments as destinations. It owns no data and
 * invents no capability: availability comes from what the server answered, with
 * the same three-state rule the existing environment cards use, and every card
 * states that the environment shows the identity sample set rather than live
 * project rows.
 */

export const IDENTITY_BASE_PATH = "/identity/";
export const IDENTITY_PROBE_PATH = "/identity/";

export type IdentityEnvironmentId =
  | "workbench"
  | "enterprise"
  | "scenario"
  | "reports"
  | "assistant";

/** Whether the identity document is actually deployed on this origin. */
export type IdentityDocumentProbe = "installed" | "absent" | "unknown";

export type IdentityEnvironmentSignals = {
  /** The identity document answered on this origin. */
  documentOk: IdentityDocumentProbe;
  /** ``GET /api/projects`` succeeded, so a project context exists to carry. */
  projectsOk: boolean;
  /** Enterprise access probe from the workbench — never a role name. */
  enterpriseOk: EnterpriseProbe;
};

export type IdentityEnvironmentState = {
  id: IdentityEnvironmentId;
  available: boolean;
  reason: "authorized" | "no_server_grant" | "server_unknown" | "not_installed";
};

/** Each environment and the real product capability it is connected to. */
export const IDENTITY_ENVIRONMENTS: ReadonlyArray<{
  id: IdentityEnvironmentId;
  /** The path-shaped deep link the HTTP boundary recognizes. */
  path: string;
  /** The capability whose server grant decides availability. */
  requires: "document" | "project" | "enterprise";
}> = [
  { id: "workbench", path: "workbench", requires: "document" },
  { id: "enterprise", path: "enterprise", requires: "enterprise" },
  { id: "scenario", path: "scenario", requires: "project" },
  { id: "reports", path: "reports", requires: "project" },
  { id: "assistant", path: "ai", requires: "project" },
];

/**
 * A project is carried into the environment so the visitor keeps reading the
 * project they had open. The identity document addresses environments by path
 * (``/identity/enterprise``) and by hash; the path form is used here because it
 * is the form the session gate and the role gate can see.
 */
export function identityEnvironmentHref(
  id: IdentityEnvironmentId,
  projectId?: string,
): string {
  const entry = IDENTITY_ENVIRONMENTS.find((environment) => environment.id === id);
  const base = IDENTITY_BASE_PATH + (entry ? entry.path : "workbench");
  if (!projectId) return base;
  return `${base}?project=${encodeURIComponent(projectId)}`;
}

/**
 * Availability from server answers only, following the rule the existing
 * environment cards use: a 2xx is a grant, a definitive 403 is a denial, and a
 * transport failure or 5xx is *unknown* — never a silent removal of an
 * entitlement an account does have.
 */
export function resolveIdentityEnvironments(
  signals: IdentityEnvironmentSignals,
): IdentityEnvironmentState[] {
  return IDENTITY_ENVIRONMENTS.map((environment) => {
    if (signals.documentOk === "absent") {
      return { id: environment.id, available: false, reason: "not_installed" as const };
    }
    if (signals.documentOk === "unknown") {
      return { id: environment.id, available: false, reason: "server_unknown" as const };
    }
    if (environment.requires === "enterprise") {
      return {
        id: environment.id,
        available: signals.enterpriseOk === "granted",
        reason:
          signals.enterpriseOk === "granted"
            ? ("authorized" as const)
            : signals.enterpriseOk === "denied"
              ? ("no_server_grant" as const)
              : ("server_unknown" as const),
      };
    }
    if (environment.requires === "project") {
      return {
        id: environment.id,
        available: signals.projectsOk,
        reason: signals.projectsOk
          ? ("authorized" as const)
          : ("no_server_grant" as const),
      };
    }
    return { id: environment.id, available: true, reason: "authorized" as const };
  });
}

/**
 * Probe the identity document with a plain read.
 *
 * 2xx means the environments are deployed on this origin. 404 means they are not,
 * which is a fact worth stating; anything else (401, 5xx, transport failure) is
 * unknown and must not be presented as absent.
 */
export async function probeIdentityDocument(
  request: typeof fetch = (input, init) => fetch(input, init),
): Promise<IdentityDocumentProbe> {
  try {
    const response = await request(IDENTITY_PROBE_PATH, {
      credentials: "same-origin",
      headers: { Accept: "text/html" },
      cache: "no-store",
    });
    if (response.ok) return "installed";
    if (response.status === 404) return "absent";
    return "unknown";
  } catch {
    return "unknown";
  }
}

type IdentityCopy = {
  heading: string;
  note: string;
  open: string;
  unavailable: string;
  unavailableNote: string;
  notInstalled: string;
  notInstalledNote: string;
  dataNote: string;
  engineeringNote: string;
  names: Record<IdentityEnvironmentId, string>;
};

const IDENTITY_COPY: Record<WorkbenchLocale, IdentityCopy> = {
  en: {
    heading: "Visual identity environments",
    note: "The designed environment shells, opened from the same session. Each one shows the identity sample set until its live reads are bound.",
    open: "Open",
    unavailable: "Not available",
    unavailableNote: "The server did not release this access for your account.",
    notInstalled: "Not deployed",
    notInstalledNote: "This origin does not serve the identity document yet.",
    dataNote: "Identity sample data",
    engineeringNote:
      "Engineering stays the live workspace; the identity line does not restyle it.",
    names: {
      workbench: "Workbench",
      enterprise: "Enterprise",
      scenario: "Scenario",
      reports: "Reports",
      assistant: "CUBI AI",
    },
  },
  fa: {
    heading: "محیط‌های هویت بصری",
    note: "پوسته‌های طراحی‌شدهٔ محیط‌ها، با همان نشست باز می‌شوند. هر محیط تا اتصال به داده‌های زنده، نمونه‌دادهٔ هویت را نشان می‌دهد.",
    open: "باز کردن",
    unavailable: "در دسترس نیست",
    unavailableNote: "سرور این سطح دسترسی را برای حساب شما آزاد نکرده است.",
    notInstalled: "منتشر نشده",
    notInstalledNote: "این دامنه هنوز سند هویت را سرو نمی‌کند.",
    dataNote: "دادهٔ نمونهٔ هویت",
    engineeringNote: "مهندسی همان محیط زنده می‌ماند؛ خط هویت آن را تغییر ظاهر نمی‌دهد.",
    names: {
      workbench: "میز کار",
      enterprise: "سازمانی",
      scenario: "سناریو",
      reports: "گزارش‌ها",
      assistant: "کوبی هوشمند",
    },
  },
  de: {
    heading: "Umgebungen der visuellen Identität",
    note: "Die gestalteten Umgebungsoberflächen, geöffnet aus derselben Sitzung. Bis zur Anbindung zeigen sie den Identitäts-Beispieldatensatz.",
    open: "Öffnen",
    unavailable: "Nicht verfügbar",
    unavailableNote: "Der Server hat diesen Zugriff für Ihr Konto nicht freigegeben.",
    notInstalled: "Nicht bereitgestellt",
    notInstalledNote: "Diese Origin liefert das Identitätsdokument noch nicht.",
    dataNote: "Beispieldatensatz der Identität",
    engineeringNote: "Engineering bleibt die aktive Umgebung; die Identitätslinie ändert sie nicht.",
    names: {
      workbench: "Workbench",
      enterprise: "Unternehmen",
      scenario: "Szenario",
      reports: "Berichte",
      assistant: "CUBI AI",
    },
  },
  zh: {
    heading: "视觉识别环境",
    note: "已设计的环境外壳，使用同一会话打开。在接入真实数据之前，每个环境显示识别示例数据。",
    open: "打开",
    unavailable: "不可用",
    unavailableNote: "服务器未为您的账户开放此权限。",
    notInstalled: "尚未部署",
    notInstalledNote: "此来源尚未提供识别文档。",
    dataNote: "识别示例数据",
    engineeringNote: "工程环境仍是主要工作区，识别线不会改动它。",
    names: {
      workbench: "工作台",
      enterprise: "企业",
      scenario: "情景",
      reports: "报表",
      assistant: "CUBI AI",
    },
  },
  ar: {
    heading: "بيئات الهوية البصرية",
    note: "هياكل البيئات المصمَّمة تُفتح من الجلسة نفسها. تعرض كل بيئة بيانات الهوية التجريبية حتى ربط البيانات الحيّة.",
    open: "فتح",
    unavailable: "غير متاح",
    unavailableNote: "لم يفتح الخادم هذا الوصول لحسابك.",
    notInstalled: "غير منشور",
    notInstalledNote: "هذا النطاق لا يقدّم مستند الهوية بعد.",
    dataNote: "بيانات تجريبية للهوية",
    engineeringNote: "تبقى هندسة مساحة العمل الحيّة، وخط الهوية لا يغيّر مظهرها.",
    names: {
      workbench: "طاولة العمل",
      enterprise: "المؤسسة",
      scenario: "سيناريو",
      reports: "التقارير",
      assistant: "مساعد كوبي",
    },
  },
  fr: {
    heading: "Environnements d'identité visuelle",
    note: "Les habillages d'environnement conçus, ouverts depuis la même session. Chacun affiche le jeu d'exemple de l'identité tant que ses lectures ne sont pas branchées.",
    open: "Ouvrir",
    unavailable: "Indisponible",
    unavailableNote: "Le serveur n'a pas accordé cet accès à votre compte.",
    notInstalled: "Non déployé",
    notInstalledNote: "Cette origine ne sert pas encore le document d'identité.",
    dataNote: "Jeu d'exemple de l'identité",
    engineeringNote: "Engineering reste l'espace de travail réel ; la ligne identité ne le redessine pas.",
    names: {
      workbench: "Espace de travail",
      enterprise: "Entreprise",
      scenario: "Scénario",
      reports: "Rapports",
      assistant: "CUBI IA",
    },
  },
  ja: {
    heading: "ビジュアルアイデンティティ環境",
    note: "設計済みの環境シェルを同じセッションで開きます。実データ接続までは各環境はアイデンティティのサンプルデータを表示します。",
    open: "開く",
    unavailable: "利用できません",
    unavailableNote: "サーバーがこのアカウントへのアクセスを許可していません。",
    notInstalled: "未デプロイ",
    notInstalledNote: "このオリジンはまだアイデンティティ文書を配信していません。",
    dataNote: "アイデンティティのサンプルデータ",
    engineeringNote: "エン지니어リングは実際のワークスペースのままです。アイデンティティ線はそれを変更しません。",
    names: {
      workbench: "ワークベンチ",
      enterprise: "エンタープライズ",
      scenario: "シナリオ",
      reports: "レポート",
      assistant: "CUBI AI",
    },
  },
  ko: {
    heading: "비주얼 아이덴티티 환경",
    note: "디자인된 환경 셸을 같은 세션으로 엽니다. 실제 데이터 연결 전까지 각 환경은 아이덴티티 샘플 데이터를 표시합니다.",
    open: "열기",
    unavailable: "사용 불가",
    unavailableNote: "서버가 이 계정에 해당 접근을 허용하지 않았습니다.",
    notInstalled: "배포되지 않음",
    notInstalledNote: "이 오리진이 아직 아이덴티티 문서를 제공하지 않습니다.",
    dataNote: "아이덴티티 샘플 데이터",
    engineeringNote: "엔지니어링은 실제 작업 공간으로 남으며, 아이덴티티 라인이 외형을 바꾸지 않습니다.",
    names: {
      workbench: "워크벤치",
      enterprise: "엔터프라이즈",
      scenario: "시나리오",
      reports: "보고서",
      assistant: "CUBI AI",
    },
  },
  ru: {
    heading: "Среды визуальной идентичности",
    note: "Спроектированные оболочки сред открываются из той же сессии. Пока живые данные не подключены, каждая среда показывает пример набор идентичности.",
    open: "Открыть",
    unavailable: "Недоступно",
    unavailableNote: "Сервер не открыл этот доступ для вашей учётной записи.",
    notInstalled: "Не развёрнуто",
    notInstalledNote: "Этот источник ещё не отдаёт документ идентичности.",
    dataNote: "Пример данных идентичности",
    engineeringNote: "Инженерия остаётся живой рабочей средой; линия идентичности её не переоформляет.",
    names: {
      workbench: "Верстак",
      enterprise: "Предприятие",
      scenario: "Сценарий",
      reports: "Отчёты",
      assistant: "CUBI AI",
    },
  },
  tr: {
    heading: "Görsel kimlik ortamları",
    note: "Tasarlanmış ortam kabukları aynı oturumla açılır. Canlı okumalar bağlanana kadar her ortam kimlik örnek verisini gösterir.",
    open: "Aç",
    unavailable: "Kullanılamıyor",
    unavailableNote: "Sunucu bu hesabın bu erişimini açmadı.",
    notInstalled: "Yayınlanmadı",
    notInstalledNote: "Bu kaynak kimlik belgesini henüz sunmuyor.",
    dataNote: "Kimlik örnek verisi",
    engineeringNote: "Mühendislik canlı çalışma alanı olarak kalır; kimlik hattı onun görünümünü değiştirmez.",
    names: {
      workbench: "Tezgah",
      enterprise: "Kurumsal",
      scenario: "Senaryo",
      reports: "Raporlar",
      assistant: "CUBI AI",
    },
  },
};

export function identityCopy(locale: WorkbenchLocale): IdentityCopy {
  return IDENTITY_COPY[locale] || IDENTITY_COPY.en;
}

function node<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className = "",
  text = "",
): HTMLElementTagNameMap[K] {
  const created = document.createElement(tag);
  if (className) created.className = className;
  if (text) created.textContent = text;
  return created;
}

/**
 * The cards the Workbench section shows, decided without touching the DOM:
 * which environment is openable, where it leads, and what is honestly said when
 * it is not. The renderer below only paints this list.
 */
export type IdentityEnvironmentCard = {
  id: IdentityEnvironmentId;
  name: string;
  available: boolean;
  reason: IdentityEnvironmentState["reason"];
  href: string;
  note: string;
  blockedLabel: string;
  blockedNote: string;
};

export function identityEnvironmentCards(
  locale: WorkbenchLocale,
  signals: IdentityEnvironmentSignals,
  projectId?: string,
): IdentityEnvironmentCard[] {
  const copy = identityCopy(locale);
  const cards: IdentityEnvironmentCard[] = [];
  for (const state of resolveIdentityEnvironments(signals)) {
    // A definitive server denial is not shown as a disabled environment: the
    // account simply does not have that environment, exactly as the existing
    // Global Administration card behaves.
    if (state.reason === "no_server_grant") continue;
    cards.push({
      id: state.id,
      name: copy.names[state.id],
      available: state.available,
      reason: state.reason,
      href: identityEnvironmentHref(state.id, projectId),
      note: state.reason === "authorized" ? copy.dataNote : "",
      blockedLabel: state.reason === "not_installed" ? copy.notInstalled : copy.unavailable,
      blockedNote:
        state.reason === "not_installed" ? copy.notInstalledNote : copy.unavailableNote,
    });
  }
  return cards;
}

/**
 * Build the Workbench section that offers the identity environments.
 *
 * It reuses the Workbench's existing card classes, so the section needs no new
 * rule in the Engineering stylesheet: adding it cannot change how the live
 * workspace is painted.
 */
export function identityEnvironmentsSection(
  locale: WorkbenchLocale,
  signals: IdentityEnvironmentSignals,
  projectId?: string,
): HTMLElement {
  const copy = identityCopy(locale);
  const section = node("section", "cp-wb-identity-envs");
  section.append(node("h2", "", copy.heading));
  section.append(node("p", "cp-wb-empty", copy.note));
  const grid = node("div", "cp-wb-cards");
  for (const card of identityEnvironmentCards(locale, signals, projectId)) {
    const article = node("article", `cp-wb-card cp-wb-card-identity-${card.id}`);
    article.append(node("h3", "", card.name));
    if (card.note) article.append(node("p", "", card.note));
    if (card.available) {
      const link = node("a", "cp-wb-button cp-wb-button-primary", copy.open) as HTMLAnchorElement;
      link.href = card.href;
      article.append(link);
    } else {
      const blocked = node("p", "cp-wb-restricted", card.blockedLabel);
      blocked.setAttribute("role", "note");
      article.append(blocked, node("p", "cp-wb-empty", card.blockedNote));
    }
    grid.append(article);
  }
  section.append(grid);
  section.append(node("p", "cp-wb-empty", copy.engineeringNote));
  return section;
}

import { FetchSessionApi, type ProjectSummary } from "./session-api.js";
import {
  accountPasswordCopy,
  accountPasswordPanelMarkup,
  bindAccountPasswordPanel,
} from "./account-password.js";
import {
  identityEnvironmentsSection,
  probeIdentityDocument,
} from "./identity-environments.js";

/**
 * Personal Workbench — the signed-in entry surface that sits between the
 * public site/login and the two product environments. It owns identity
 * display, the authorized-project summary and environment selection. It is
 * not a third workspace: every action links into Engineering or Enterprise.
 */

export const WORKBENCH_LOCALES = ["en", "fa", "de", "zh", "ar", "fr", "ja", "ko", "ru", "tr"] as const;
export type WorkbenchLocale = (typeof WORKBENCH_LOCALES)[number];

type Copy = {
  title: string;
  subtitle: string;
  identity: string;
  tenant: string;
  roles: string;
  expiresAt: string;
  environments: string;
  engineering: string;
  engineeringNote: string;
  enterprise: string;
  enterpriseNote: string;
  admin: string;
  adminNote: string;
  open: string;
  restricted: string;
  enterpriseUnverified: string;
  enterpriseUnverifiedNote: string;
  enterpriseRestrictedNote: string;
  adminUnverified: string;
  adminUnverifiedNote: string;
  adminRestrictedNote: string;
  projects: string;
  projectsEmpty: string;
  tasks: string;
  tasksNone: string;
  help: string;
  helpNote: string;
  securityNote: string;
  loading: string;
  error: string;
  retry: string;
  breadcrumbHome: string;
  breadcrumb: string;
  language: string;
  signedOut: string;
  signOut: string;
  account: string;
  currentPassword: string;
  newPassword: string;
  confirmPassword: string;
  changePassword: string;
  passwordChanged: string;
  passwordMismatch: string;
  passwordNote: string;
  passwordReveal: string;
  passwordRule: string;
  passwordResult: string;
};

export const WORKBENCH_COPY: Record<WorkbenchLocale, Copy> = {
  en: {
    title: "Personal Workbench",
    subtitle: "Your identity, authorized projects and the environments you can enter.",
    identity: "Signed in as",
    tenant: "Tenant",
    roles: "Roles",
    expiresAt: "Session expires",
    environments: "Environments",
    engineering: "CUBI Engineering",
    engineeringNote: "Projects, WBS, activities, scheduling, resources and reports.",
    enterprise: "CUBI Enterprise",
    enterpriseNote: "Organization, teams, tasks, approvals, workflows and portfolio.",
    admin: "CUBI Global Administration",
    adminNote: "Tenant-wide administration: identities, organizations and platform settings.",
    open: "Open environment",
    restricted: "Not authorized for this account",
    enterpriseUnverified: "Enterprise access could not be verified",
    enterpriseUnverifiedNote: "The server did not answer the access check. This is not a denial; retry before assuming the environment is unavailable.",
    enterpriseRestrictedNote: "The server reported no Enterprise entitlement for this account.",
    adminUnverified: "Global Administration access could not be verified",
    adminUnverifiedNote: "The server did not answer the access check. This is not a denial; retry before assuming the environment is unavailable.",
    adminRestrictedNote: "The server reported no Global Administration entitlement for this account.",
    projects: "Authorized projects",
    projectsEmpty: "No projects are authorized for this account yet.",
    tasks: "Assigned tasks",
    tasksNone: "No open tasks are assigned to you.",
    help: "Help",
    helpNote: "Task-oriented help and documentation for both environments.",
    securityNote: "Every environment and project is authorized by the server on each request.",
    loading: "Loading your workbench…",
    error: "The workbench could not be loaded. Please try again.",
    retry: "Retry",
    breadcrumbHome: "Home",
    breadcrumb: "Workbench",
    language: "Language",
    signedOut: "Your session has expired. Sign in to continue.",
    signOut: "Sign out",
    account: "Account",
    currentPassword: "Current password",
    newPassword: "New password",
    confirmPassword: "Confirm new password",
    changePassword: "Change password",
    passwordChanged: "Your password was changed. Other sessions were signed out.",
    passwordMismatch: "The two new passwords do not match.",
      passwordNote: "Your current password is verified before the new one is stored, the Admin Preferences password policy applies, and every other session of this account is signed out.",
      passwordReveal: "Password",
      passwordRule: "Password policy",
      passwordResult: "Result",
  },
  fa: {
    title: "میزکار شخصی",
    subtitle: "هویت شما، پروژه‌های مجاز و محیط‌هایی که می‌توانید وارد شوید.",
    identity: "ورود به‌عنوان",
    tenant: "سازمان",
    roles: "نقش‌ها",
    expiresAt: "پایان نشست",
    environments: "محیط‌ها",
    engineering: "کوبی مهندسی",
    engineeringNote: "پروژه‌ها، ساختار شکست کار، فعالیت‌ها، زمان‌بندی، منابع و گزارش‌ها.",
    enterprise: "کوبی سازمانی",
    enterpriseNote: "سازمان، تیم‌ها، وظایف، تأییدها، گردش‌کار و پرتفولیو.",
    admin: "مدیریت کل کوبی",
    adminNote: "مدیریت سطح سازمان: هویت‌ها، سازمان‌ها و تنظیمات پلتفرم.",
    open: "ورود به محیط",
    restricted: "برای این حساب مجاز نیست",
    enterpriseUnverified: "دسترسی به محیط سازمانی تأیید نشد",
    enterpriseUnverifiedNote: "سرور به بررسی دسترسی پاسخ نداد. این وضعیت به معنای رد دسترسی نیست؛ پیش از نتیجه‌گیری دوباره تلاش کنید.",
    enterpriseRestrictedNote: "سرور اعلام کرد این حساب مجوز محیط سازمانی ندارد.",
    adminUnverified: "دسترسی به مدیریت کل تأیید نشد",
    adminUnverifiedNote: "سرور به بررسی دسترسی پاسخ نداد. این وضعیت به معنای رد دسترسی نیست؛ پیش از نتیجه‌گیری دوباره تلاش کنید.",
    adminRestrictedNote: "سرور اعلام کرد این حساب مجوز مدیریت کل ندارد.",
    projects: "پروژه‌های مجاز",
    projectsEmpty: "هنوز هیچ پروژه‌ای برای این حساب مجاز نشده است.",
    tasks: "وظایف واگذارشده",
    tasksNone: "وظیفه باز واگذارشده‌ای ندارید.",
    help: "راهنما",
    helpNote: "راهنمای وظیفه‌محور و مستندات هر دو محیط.",
    securityNote: "دسترسی هر محیط و پروژه در هر درخواست در سمت سرور کنترل می‌شود.",
    loading: "در حال بارگذاری میزکار…",
    error: "بارگذاری میزکار انجام نشد. دوباره تلاش کنید.",
    retry: "تلاش دوباره",
    breadcrumbHome: "خانه",
    breadcrumb: "میزکار",
    language: "زبان",
    signedOut: "نشست شما پایان یافته است. برای ادامه وارد شوید.",
    signOut: "خروج",
    account: "حساب کاربری",
    currentPassword: "رمز فعلی",
    newPassword: "رمز جدید",
    confirmPassword: "تکرار رمز جدید",
    changePassword: "تغییر رمز",
    passwordChanged: "رمز شما تغییر کرد. نشست‌های دیگر بسته شدند.",
    passwordMismatch: "رمزهای جدید یکسان نیستند.",
      passwordNote: "پیش از ذخیرهٔ رمز جدید، رمز فعلی شما راستی‌آزمایی می‌شود، سیاست رمز عبورِ تنظیمات مدیریتی اعمال می‌گردد و همهٔ نشست‌های دیگر این حساب از سیستم خارج می‌شوند.",
      passwordReveal: "رمز عبور",
      passwordRule: "سیاست رمز عبور",
      passwordResult: "نتیجه",
  },
  de: {
    title: "Persönliche Werkbank",
    subtitle: "Ihre Identität, freigegebene Projekte und die Umgebungen, die Sie öffnen dürfen.",
    identity: "Angemeldet als",
    tenant: "Mandant",
    roles: "Rollen",
    expiresAt: "Sitzung endet",
    environments: "Umgebungen",
    engineering: "CUBI Engineering",
    engineeringNote: "Projekte, WBS, Vorgänge, Terminplanung, Ressourcen und Berichte.",
    enterprise: "CUBI Enterprise",
    enterpriseNote: "Organisation, Teams, Aufgaben, Freigaben, Workflows und Portfolio.",
    admin: "CUBI Globale Administration",
    adminNote: "Mandantenweite Administration: Identitäten, Organisationen und Plattform-Einstellungen.",
    open: "Umgebung öffnen",
    restricted: "Für dieses Konto nicht freigegeben",
    enterpriseUnverified: "Enterprise-Zugriff konnte nicht geprüft werden",
    enterpriseUnverifiedNote: "Der Server hat die Zugriffsprüfung nicht beantwortet. Das ist keine Ablehnung; bitte erneut versuchen.",
    enterpriseRestrictedNote: "Der Server meldet für dieses Konto keine Enterprise-Berechtigung.",
    adminUnverified: "Zugriff auf die Globale Administration konnte nicht geprüft werden",
    adminUnverifiedNote: "Der Server hat die Zugriffsprüfung nicht beantwortet. Das ist keine Ablehnung; bitte erneut versuchen.",
    adminRestrictedNote: "Der Server meldet für dieses Konto keine Berechtigung für die Globale Administration.",
    projects: "Freigegebene Projekte",
    projectsEmpty: "Für dieses Konto sind noch keine Projekte freigegeben.",
    tasks: "Zugewiesene Aufgaben",
    tasksNone: "Ihnen sind keine offenen Aufgaben zugewiesen.",
    help: "Hilfe",
    helpNote: "Aufgabenbezogene Hilfe und Dokumentation für beide Umgebungen.",
    securityNote: "Jede Umgebung und jedes Projekt wird bei jeder Anfrage serverseitig geprüft.",
    loading: "Werkbank wird geladen…",
    error: "Die Werkbank konnte nicht geladen werden. Bitte erneut versuchen.",
    retry: "Erneut versuchen",
    breadcrumbHome: "Start",
    breadcrumb: "Werkbank",
    language: "Sprache",
    signedOut: "Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an.",
    signOut: "Abmelden",
    account: "Konto",
    currentPassword: "Aktuelles Passwort",
    newPassword: "Neues Passwort",
    confirmPassword: "Neues Passwort bestätigen",
    changePassword: "Passwort ändern",
    passwordChanged: "Ihr Passwort wurde geändert. Andere Sitzungen wurden beendet.",
    passwordMismatch: "Die neuen Passwörter stimmen nicht überein.",
      passwordNote: "Ihr aktuelles Passwort wird geprüft, bevor das neue gespeichert wird; die Passwortrichtlinie der Administration wird angewendet, und alle anderen Sitzungen dieses Kontos werden beendet.",
      passwordReveal: "Passwort",
      passwordRule: "Passwortrichtlinie",
      passwordResult: "Ergebnis",
  },
  zh: {
    title: "个人工作台",
    subtitle: "您的身份、已授权项目以及可进入的环境。",
    identity: "当前登录",
    tenant: "租户",
    roles: "角色",
    expiresAt: "会话到期",
    environments: "环境",
    engineering: "CUBI 工程",
    engineeringNote: "项目、WBS、活动、排程、资源和报表。",
    enterprise: "CUBI 企业",
    enterpriseNote: "组织、团队、任务、审批、工作流和项目组合。",
    admin: "CUBI 全局管理",
    adminNote: "租户级管理：身份、组织与平台设置。",
    open: "进入环境",
    restricted: "此账户未获授权",
    enterpriseUnverified: "无法验证企业环境访问权限",
    enterpriseUnverifiedNote: "服务器未响应访问检查。这并不表示拒绝；请重试后再判断。",
    enterpriseRestrictedNote: "服务器报告此账户没有企业环境授权。",
    adminUnverified: "无法验证全局管理访问权限",
    adminUnverifiedNote: "服务器未响应访问检查。这并不表示拒绝；请重试后再判断。",
    adminRestrictedNote: "服务器报告此账户没有全局管理授权。",
    projects: "已授权项目",
    projectsEmpty: "此账户尚未获得任何项目授权。",
    tasks: "已分配任务",
    tasksNone: "没有分配给您未完成的任务。",
    help: "帮助",
    helpNote: "面向任务的两个环境帮助与文档。",
    securityNote: "每次请求都由服务器校验环境与项目权限。",
    loading: "正在加载工作台…",
    error: "工作台加载失败，请重试。",
    retry: "重试",
    breadcrumbHome: "首页",
    breadcrumb: "工作台",
    language: "语言",
    signedOut: "会话已过期，请重新登录。",
    signOut: "退出登录",
    account: "账户",
    currentPassword: "当前密码",
    newPassword: "新密码",
    confirmPassword: "确认新密码",
    changePassword: "更改密码",
    passwordChanged: "密码已更改，其他会话已退出。",
    passwordMismatch: "两次输入的新密码不一致。",
      passwordNote: "系统会先验证您当前的密码，再存储新密码，并应用管理偏好设置中的密码策略，此账户的所有其他会话将退出登录。",
      passwordReveal: "密码",
      passwordRule: "密码策略",
      passwordResult: "结果",
  },
  ar: {
    title: "مساحة العمل الشخصية",
    subtitle: "هويتك ومشاريعك المصرح بها والبيئات التي يمكنك الدخول إليها.",
    identity: "مسجّل الدخول باسم",
    tenant: "المستأجر",
    roles: "الأدوار",
    expiresAt: "انتهاء الجلسة",
    environments: "البيئات",
    engineering: "كوبي الهندسية",
    engineeringNote: "المشاريع وهيكل العمل والأنشطة والجدولة والموارد والتقارير.",
    enterprise: "كوبي المؤسسية",
    enterpriseNote: "المؤسسة والفرق والمهام والموافقات وسير العمل والمحفظة.",
    admin: "إدارة كوبي الشاملة",
    adminNote: "إدارة على مستوى المستأجر: الهويات والمنظمات وإعدادات المنصة.",
    open: "الدخول إلى البيئة",
    restricted: "غير مصرح لهذا الحساب",
    enterpriseUnverified: "تعذّر التحقق من الوصول إلى البيئة المؤسسية",
    enterpriseUnverifiedNote: "لم يستجب الخادم لفحص الوصول. هذا ليس رفضًا؛ أعد المحاولة قبل الاستنتاج.",
    enterpriseRestrictedNote: "أبلغ الخادم بعدم وجود تصريح مؤسسي لهذا الحساب.",
    adminUnverified: "تعذّر التحقق من الوصول إلى الإدارة الشاملة",
    adminUnverifiedNote: "لم يستجب الخادم لفحص الوصول. هذا ليس رفضًا؛ أعد المحاولة قبل الاستنتاج.",
    adminRestrictedNote: "أبلغ الخادم بعدم وجود تصريح إدارة شاملة لهذا الحساب.",
    projects: "المشاريع المصرح بها",
    projectsEmpty: "لا توجد مشاريع مصرح بها لهذا الحساب بعد.",
    tasks: "المهام المسندة",
    tasksNone: "لا توجد مهام مفتوحة مسندة إليك.",
    help: "المساعدة",
    helpNote: "مساعدة موجّهة للمهام ووثائق للبيئتين.",
    securityNote: "يتحقق الخادم من صلاحية كل بيئة ومشروع في كل طلب.",
    loading: "جارٍ تحميل مساحة العمل…",
    error: "تعذّر تحميل مساحة العمل. حاول مرة أخرى.",
    retry: "إعادة المحاولة",
    breadcrumbHome: "الرئيسية",
    breadcrumb: "مساحة العمل",
    language: "اللغة",
    signedOut: "انتهت جلستك. سجّل الدخول للمتابعة.",
    signOut: "تسجيل الخروج",
    account: "الحساب",
    currentPassword: "كلمة المرور الحالية",
    newPassword: "كلمة المرور الجديدة",
    confirmPassword: "تأكيد كلمة المرور الجديدة",
    changePassword: "تغيير كلمة المرور",
    passwordChanged: "تم تغيير كلمة المرور وإنهاء الجلسات الأخرى.",
    passwordMismatch: "كلمتا المرور الجديدتان غير متطابقتين.",
      passwordNote: "يتم التحقق من كلمة المرور الحالية قبل حفظ الجديدة، وتُطبَّق سياسة كلمة مرور الإعدادات الإدارية، وتُنهى كل الجلسات الأخرى لهذا الحساب.",
      passwordReveal: "كلمة المرور",
      passwordRule: "سياسة كلمة المرور",
      passwordResult: "النتيجة",
  },
  fr: {
    title: "Bureau personnel",
    subtitle: "Votre identité, vos projets autorisés et les environnements accessibles.",
    identity: "Connecté en tant que",
    tenant: "Locataire",
    roles: "Rôles",
    expiresAt: "Fin de session",
    environments: "Environnements",
    engineering: "CUBI Ingénierie",
    engineeringNote: "Projets, WBS, activités, planification, ressources et rapports.",
    enterprise: "CUBI Entreprise",
    enterpriseNote: "Organisation, équipes, tâches, approbations, workflows et portefeuille.",
    admin: "Administration globale CUBI",
    adminNote: "Administration à l’échelle du locataire : identités, organisations et paramètres de la plateforme.",
    open: "Ouvrir l’environnement",
    restricted: "Non autorisé pour ce compte",
    enterpriseUnverified: "L'accès Enterprise n'a pas pu être vérifié",
    enterpriseUnverifiedNote: "Le serveur n'a pas répondu au contrôle d'accès. Ce n'est pas un refus ; réessayez avant de conclure.",
    enterpriseRestrictedNote: "Le serveur indique que ce compte ne dispose d'aucune autorisation Enterprise.",
    adminUnverified: "L'accès à l'administration globale n'a pas pu être vérifié",
    adminUnverifiedNote: "Le serveur n'a pas répondu au contrôle d'accès. Ce n'est pas un refus ; réessayez avant de conclure.",
    adminRestrictedNote: "Le serveur indique que ce compte ne dispose d'aucune autorisation d'administration globale.",
    projects: "Projets autorisés",
    projectsEmpty: "Aucun projet n’est encore autorisé pour ce compte.",
    tasks: "Tâches assignées",
    tasksNone: "Aucune tâche ouverte ne vous est assignée.",
    help: "Aide",
    helpNote: "Aide orientée tâches et documentation pour les deux environnements.",
    securityNote: "Chaque environnement et projet est autorisé par le serveur à chaque requête.",
    loading: "Chargement de votre bureau…",
    error: "Le bureau n’a pas pu être chargé. Veuillez réessayer.",
    retry: "Réessayer",
    breadcrumbHome: "Accueil",
    breadcrumb: "Bureau",
    language: "Langue",
    signedOut: "Votre session a expiré. Veuillez vous reconnecter.",
    signOut: "Se déconnecter",
    account: "Compte",
    currentPassword: "Mot de passe actuel",
    newPassword: "Nouveau mot de passe",
    confirmPassword: "Confirmer le nouveau mot de passe",
    changePassword: "Changer le mot de passe",
    passwordChanged: "Votre mot de passe a été modifié. Les autres sessions ont été fermées.",
    passwordMismatch: "Les deux nouveaux mots de passe ne correspondent pas.",
      passwordNote: "Votre mot de passe actuel est vérifié avant l'enregistrement du nouveau, la stratégie de mot de passe des préférences d'administration s'applique, et toutes les autres sessions de ce compte sont fermées.",
      passwordReveal: "Mot de passe",
      passwordRule: "Stratégie de mot de passe",
      passwordResult: "Résultat",
  },
  ja: {
    title: "パーソナルワークベンチ",
    subtitle: "あなたの身元、許可されたプロジェクト、入室できる環境。",
    identity: "ログイン中",
    tenant: "テナント",
    roles: "ロール",
    expiresAt: "セッション期限",
    environments: "環境",
    engineering: "CUBI エンジニアリング",
    engineeringNote: "プロジェクト、WBS、アクティビティ、スケジューリング、リソース、レポート。",
    enterprise: "CUBI エンタープライズ",
    enterpriseNote: "組織、チーム、タスク、承認、ワークフロー、ポートフォリオ。",
    admin: "CUBI グローバル管理",
    adminNote: "テナント全体の管理：ID、組織、プラットフォーム設定。",
    open: "環境を開く",
    restricted: "このアカウントには許可されていません",
    enterpriseUnverified: "エンタープライズへのアクセスを確認できませんでした",
    enterpriseUnverifiedNote: "サーバーがアクセス確認に応答しませんでした。拒否ではありません。再試行してから判断してください。",
    enterpriseRestrictedNote: "このアカウントにはエンタープライズ権限がないとサーバーが報告しました。",
    adminUnverified: "グローバル管理へのアクセスを確認できませんでした",
    adminUnverifiedNote: "サーバーがアクセス確認に応答しませんでした。拒否ではありません。再試行してから判断してください。",
    adminRestrictedNote: "このアカウントにはグローバル管理権限がないとサーバーが報告しました。",
    projects: "許可されたプロジェクト",
    projectsEmpty: "このアカウントに許可されたプロジェクトはまだありません。",
    tasks: "割り当てられたタスク",
    tasksNone: "未完了の割り当てタスクはありません。",
    help: "ヘルプ",
    helpNote: "両環境のタスク指向ヘルプとドキュメント。",
    securityNote: "環境とプロジェクトの権限はリクエストごとにサーバーで検証されます。",
    loading: "ワークベンチを読み込み中…",
    error: "ワークベンチを読み込めませんでした。もう一度お試しください。",
    retry: "再試行",
    breadcrumbHome: "ホーム",
    breadcrumb: "ワークベンチ",
    language: "言語",
    signedOut: "セッションの有効期限が切れました。再度ログインしてください。",
    signOut: "サインアウト",
    account: "アカウント",
    currentPassword: "現在のパスワード",
    newPassword: "新しいパスワード",
    confirmPassword: "新しいパスワードの確認",
    changePassword: "パスワードを変更",
    passwordChanged: "パスワードを変更しました。他のセッションは終了しました。",
    passwordMismatch: "新しいパスワードが一致しません。",
      passwordNote: "新しいパスワードを保存する前に現在のパスワードを検証し、管理設定のパスワードポリシーを適用し、このアカウントの他のすべてのセッションを終了します。",
      passwordReveal: "パスワード",
      passwordRule: "パスワードポリシー",
      passwordResult: "結果",
  },
  ko: {
    title: "개인 워크벤치",
    subtitle: "사용자 신원, 권한이 부여된 프로젝트, 입장 가능한 환경.",
    identity: "로그인 사용자",
    tenant: "테넌트",
    roles: "역할",
    expiresAt: "세션 만료",
    environments: "환경",
    engineering: "CUBI 엔지니어링",
    engineeringNote: "프로젝트, WBS, 활동, 일정, 리소스 및 보고서.",
    enterprise: "CUBI 엔터프라이즈",
    enterpriseNote: "조직, 팀, 작업, 승인, 워크플로 및 포트폴리오.",
    admin: "CUBI 글로벌 관리",
    adminNote: "테넌트 전체 관리: ID, 조직 및 플랫폼 설정.",
    open: "환경 열기",
    restricted: "이 계정에는 권한이 없습니다",
    enterpriseUnverified: "엔터프라이즈 접근을 확인하지 못했습니다",
    enterpriseUnverifiedNote: "서버가 접근 확인에 응답하지 않았습니다. 거부가 아니므로 다시 시도한 후 판단하세요.",
    enterpriseRestrictedNote: "서버가 이 계정에 엔터프라이즈 권한이 없다고 보고했습니다.",
    adminUnverified: "글로벌 관리 접근을 확인하지 못했습니다",
    adminUnverifiedNote: "서버가 접근 확인에 응답하지 않았습니다. 거부가 아니므로 다시 시도한 후 판단하세요.",
    adminRestrictedNote: "서버가 이 계정에 글로벌 관리 권한이 없다고 보고했습니다.",
    projects: "권한이 부여된 프로젝트",
    projectsEmpty: "이 계정에 아직 권한이 부여된 프로젝트가 없습니다.",
    tasks: "할당된 작업",
    tasksNone: "할당된 미완료 작업이 없습니다.",
    help: "도움말",
    helpNote: "두 환경의 작업 중심 도움말과 문서.",
    securityNote: "모든 요청에서 환경과 프로젝트 권한을 서버가 검증합니다.",
    loading: "워크벤치를 불러오는 중…",
    error: "워크벤치를 불러오지 못했습니다. 다시 시도하세요.",
    retry: "다시 시도",
    breadcrumbHome: "홈 화면",
    breadcrumb: "워크벤치",
    language: "언어",
    signedOut: "세션이 만료되었습니다. 다시 로그인하세요.",
    signOut: "로그아웃",
    account: "계정",
    currentPassword: "현재 비밀번호",
    newPassword: "새 비밀번호",
    confirmPassword: "새 비밀번호 확인",
    changePassword: "비밀번호 변경",
    passwordChanged: "비밀번호가 변경되었습니다. 다른 세션은 로그아웃되었습니다.",
    passwordMismatch: "새 비밀번호가 일치하지 않습니다.",
      passwordNote: "새 암호를 저장하기 전에 현재 암호를 확인하고 관리 환경 설정의 암호 정책을 적용하며 이 계정의 다른 모든 세션을 종료합니다.",
      passwordReveal: "암호",
      passwordRule: "암호 정책",
      passwordResult: "결과",
  },
  ru: {
    title: "Личное рабочее место",
    subtitle: "Ваша учётная запись, разрешённые проекты и доступные среды.",
    identity: "Вы вошли как",
    tenant: "Арендатор",
    roles: "Роли",
    expiresAt: "Сеанс истекает",
    environments: "Среды",
    engineering: "CUBI Инженерия",
    engineeringNote: "Проекты, СДР, работы, планирование, ресурсы и отчёты.",
    enterprise: "CUBI Предприятие",
    enterpriseNote: "Организация, команды, задачи, согласования, процессы и портфель.",
    admin: "Глобальное администрирование CUBI",
    adminNote: "Администрирование всего арендатора: учётные записи, организации и настройки платформы.",
    open: "Открыть среду",
    restricted: "Нет доступа для этой учётной записи",
    enterpriseUnverified: "Не удалось проверить доступ к Enterprise",
    enterpriseUnverifiedNote: "Сервер не ответил на проверку доступа. Это не отказ; повторите попытку, прежде чем делать вывод.",
    enterpriseRestrictedNote: "Сервер сообщил, что у этой учётной записи нет прав Enterprise.",
    adminUnverified: "Не удалось проверить доступ к глобальному администрированию",
    adminUnverifiedNote: "Сервер не ответил на проверку доступа. Это не отказ; повторите попытку, прежде чем делать вывод.",
    adminRestrictedNote: "Сервер сообщил, что у этой учётной записи нет прав глобального администрирования.",
    projects: "Разрешённые проекты",
    projectsEmpty: "Для этой учётной записи пока нет разрешённых проектов.",
    tasks: "Назначенные задачи",
    tasksNone: "У вас нет открытых назначенных задач.",
    help: "Справка",
    helpNote: "Практическая справка и документация для обеих сред.",
    securityNote: "Доступ к каждой среде и проекту проверяется сервером при каждом запросе.",
    loading: "Загрузка рабочего места…",
    error: "Не удалось загрузить рабочее место. Повторите попытку.",
    retry: "Повторить",
    breadcrumbHome: "Главная",
    breadcrumb: "Рабочее место",
    language: "Язык",
    signedOut: "Сеанс истёк. Войдите снова.",
    signOut: "Выйти",
    account: "Учётная запись",
    currentPassword: "Текущий пароль",
    newPassword: "Новый пароль",
    confirmPassword: "Повторите новый пароль",
    changePassword: "Изменить пароль",
    passwordChanged: "Пароль изменён. Другие сеансы завершены.",
    passwordMismatch: "Новые пароли не совпадают.",
      passwordNote: "Текущий пароль проверяется перед сохранением нового, применяется политика паролей из административных настроек, и все прочие сеансы этого аккаунта завершаются.",
      passwordReveal: "Пароль",
      passwordRule: "Политика паролей",
      passwordResult: "Результат",
  },
  tr: {
    title: "Kişisel Çalışma Tezgahı",
    subtitle: "Kimliğiniz, yetkili projeleriniz ve girebileceğiniz ortamlar.",
    identity: "Giriş yapan",
    tenant: "Kiracı",
    roles: "Roller",
    expiresAt: "Oturum bitişi",
    environments: "Ortamlar",
    engineering: "CUBI Mühendislik",
    engineeringNote: "Projeler, WBS, faaliyetler, çizelgeleme, kaynaklar ve raporlar.",
    enterprise: "CUBI Kurumsal",
    enterpriseNote: "Organizasyon, ekipler, görevler, onaylar, iş akışları ve portföy.",
    admin: "CUBI Genel Yönetim",
    adminNote: "Kiracı genelinde yönetim: kimlikler, organizasyonlar ve platform ayarları.",
    open: "Ortamı aç",
    restricted: "Bu hesap için yetkili değil",
    enterpriseUnverified: "Kurumsal erişim doğrulanamadı",
    enterpriseUnverifiedNote: "Sunucu erişim denetimine yanıt vermedi. Bu bir ret değildir; sonuç çıkarmadan önce yeniden deneyin.",
    enterpriseRestrictedNote: "Sunucu bu hesabın Kurumsal yetkisi olmadığını bildirdi.",
    adminUnverified: "Genel Yönetim erişimi doğrulanamadı",
    adminUnverifiedNote: "Sunucu erişim denetimine yanıt vermedi. Bu bir ret değildir; sonuç çıkarmadan önce yeniden deneyin.",
    adminRestrictedNote: "Sunucu bu hesabın Genel Yönetim yetkisi olmadığını bildirdi.",
    projects: "Yetkili projeler",
    projectsEmpty: "Bu hesap için henüz yetkili proje yok.",
    tasks: "Atanan görevler",
    tasksNone: "Size atanmış açık görev yok.",
    help: "Yardım",
    helpNote: "Her iki ortam için görev odaklı yardım ve belgeler.",
    securityNote: "Her ortam ve proje yetkisi her istekte sunucu tarafından doğrulanır.",
    loading: "Çalışma tezgahı yükleniyor…",
    error: "Çalışma tezgahı yüklenemedi. Lütfen tekrar deneyin.",
    retry: "Tekrar dene",
    breadcrumbHome: "Ana sayfa",
    breadcrumb: "Çalışma tezgahı",
    language: "Dil",
    signedOut: "Oturumunuz sona erdi. Devam etmek için giriş yapın.",
    signOut: "Çıkış yap",
    account: "Hesap",
    currentPassword: "Mevcut parola",
    newPassword: "Yeni parola",
    confirmPassword: "Yeni parolayı doğrula",
    changePassword: "Parolayı değiştir",
    passwordChanged: "Parolanız değiştirildi. Diğer oturumlar kapatıldı.",
    passwordMismatch: "Yeni parolalar eşleşmiyor.",
      passwordNote: "Yeni parola kaydedilmeden önce mevcut parolanız doğrulanır, Yönetim tercihlerindeki parola ilkesi uygulanır ve bu hesabın diğer tüm oturumları kapatılır.",
      passwordReveal: "Parola",
      passwordRule: "Parola ilkesi",
      passwordResult: "Sonuç",
  },
};

const HTML_LANG: Record<WorkbenchLocale, string> = {
  en: "en", fa: "fa", de: "de", zh: "zh-CN", ar: "ar", fr: "fr", ja: "ja", ko: "ko", ru: "ru", tr: "tr-TR",
};
const INTL_LOCALE: Record<WorkbenchLocale, string> = {
  en: "en-GB", fa: "fa-IR", de: "de-DE", zh: "zh-CN", ar: "ar-SA", fr: "fr-FR", ja: "ja-JP", ko: "ko-KR", ru: "ru-RU", tr: "tr-TR",
};

export function resolveWorkbenchLocale(raw: string | null | undefined): WorkbenchLocale {
  const value = (raw ?? "").trim().toLowerCase();
  if (!value) return "en";
  if (value.startsWith("zh")) return "zh";
  if (value.startsWith("tr")) return "tr";
  if (value.startsWith("fa")) return "fa";
  if (value.startsWith("ar")) return "ar";
  if (value.startsWith("de")) return "de";
  if (value.startsWith("fr")) return "fr";
  if (value.startsWith("ja")) return "ja";
  if (value.startsWith("ko")) return "ko";
  if (value.startsWith("ru")) return "ru";
  if (value.startsWith("en")) return "en";
  return "en";
}

export function workbenchDirection(locale: WorkbenchLocale): "rtl" | "ltr" {
  return locale === "fa" || locale === "ar" ? "rtl" : "ltr";
}

export function workbenchIntlLocale(locale: WorkbenchLocale): string {
  return INTL_LOCALE[locale];
}

export function workbenchHtmlLang(locale: WorkbenchLocale): string {
  return HTML_LANG[locale];
}

export function formatWorkbenchDate(locale: WorkbenchLocale, iso: string): string {
  const value = Date.parse(iso);
  if (Number.isNaN(value)) return iso;
  return new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeStyle: "short" }).format(value);
}

export function formatWorkbenchNumber(locale: WorkbenchLocale, value: number): string {
  return new Intl.NumberFormat(INTL_LOCALE[locale]).format(value);
}

export type EnvironmentId = "engineering" | "enterprise" | "admin";
export type EnvironmentState = {
  id: EnvironmentId;
  available: boolean;
  reason: "authorized" | "no_server_grant" | "server_unknown";
};
export type EnvironmentSignals = {
  /** GET /api/projects succeeded — the server released the authorized register. */
  projectsOk: boolean;
  /** Enterprise access probe. Never inferred from an Engineering project. */
  enterpriseOk: EnterpriseProbe;
  /** Global Administration access probe. Never inferred from a role name. */
  adminOk: AdminProbe;
};
/** Result of the Enterprise access probe; only a 2xx is a grant. */
export type EnterpriseProbe = "granted" | "denied" | "unknown";
/** Result of the Global Administration access probe; only a 2xx is a grant. */
export type AdminProbe = "granted" | "denied" | "unknown";

/**
 * Environment availability is decided from server responses, never from a
 * hard-coded role list: a denied endpoint means the account has no grant.
 *
 * A network failure, a 5xx or a 401 is *not* a denial. Enterprise must stay
 * visible with an honest "unverified" state and a retry, so a temporary
 * server fault cannot silently remove an entitlement.
 */
export function resolveEnvironments(signals: EnvironmentSignals): EnvironmentState[] {
  return [
    {
      id: "engineering",
      available: signals.projectsOk,
      reason: signals.projectsOk ? "authorized" : "no_server_grant",
    },
    {
      id: "enterprise",
      available: signals.enterpriseOk === "granted",
      reason:
        signals.enterpriseOk === "granted"
          ? "authorized"
          : signals.enterpriseOk === "denied"
            ? "no_server_grant"
            : "server_unknown",
    },
    {
      id: "admin",
      available: signals.adminOk === "granted",
      reason:
        signals.adminOk === "granted"
          ? "authorized"
          : signals.adminOk === "denied"
            ? "no_server_grant"
            : "server_unknown",
    },
  ];
}

export function environmentHref(id: EnvironmentId, projectId?: string): string {
  if (id === "engineering") {
    return projectId
      ? `/app?project=${encodeURIComponent(projectId)}&view=live`
      : "/app?view=live";
  }
  if (id === "admin") {
    // Global Administration is its own environment document; it is opened by
    // choice from this dashboard, never as a post-login landing page.
    return "/admin/";
  }
  // The Enterprise environment shell is the CUBI Enterprise workbench,
  // not the legacy task-center route.
  return projectId
    ? `/cubi/enterprise/dashboard?project=${encodeURIComponent(projectId)}`
    : "/cubi/enterprise/dashboard";
}

/**
 * Probe the Enterprise entitlement with a normal read call.
 *
 * 2xx is a grant, 403 is a server-side denial. Anything else — 401 (no
 * session), 404 (endpoint absent), 5xx, or a transport failure — is
 * "unknown" and must not be presented as a denial.
 */
export async function probeEnterprise(
  request: typeof fetch = (input, init) => fetch(input, init),
): Promise<EnterpriseProbe> {
  try {
    const response = await request("/api/enterprise/tasks?limit=1", {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (response.ok) return "granted";
    if (response.status === 403) return "denied";
    return "unknown";
  } catch {
    return "unknown";
  }
}

/**
 * Probe the Global Administration entitlement with the real dashboard read.
 *
 * The endpoint answers 403 GLOBAL_ADMIN_REQUIRED for a signed-in account that
 * is not the tenant owner, so the decision comes from PostgreSQL-backed
 * authorization and not from a role name on the client.
 */
export async function probeAdmin(
  request: typeof fetch = (input, init) => fetch(input, init),
): Promise<AdminProbe> {
  try {
    const response = await request("/api/admin/dashboard", {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (response.ok) return "granted";
    if (response.status === 403) return "denied";
    return "unknown";
  } catch {
    return "unknown";
  }
}

/**
 * The workbench's copy of Help's password panel. What stays on this page is its own
 * ten-language wording: the shared panel table speaks English and Persian, so the
 * sentences this page already translated are handed over as labels plus a copy overlay
 * instead of being downgraded to English, and the shared builder still owns every hook,
 * gate and entry name.
 */
export function workbenchAccountPanelMarkup(locale: WorkbenchLocale, copy: Copy): string {
  return accountPasswordPanelMarkup({
    id: "cp-wb-account-password",
    copy: {
      ...accountPasswordCopy((en, fa) => (locale === "fa" ? fa : en)),
      "text.changed": copy.passwordChanged,
      "msg.PASSWORD_CONFIRM_MISMATCH": copy.passwordMismatch,
    },
    labels: {
      heading: copy.passwordReveal,
      note: copy.passwordNote,
      reveal: copy.passwordReveal,
      current: copy.currentPassword,
      next: copy.newPassword,
      confirm: copy.confirmPassword,
      rule: copy.passwordRule,
      result: copy.passwordResult,
      submit: copy.changePassword,
    },
    skin: {
      group: "cp-wb-account-group",
      note: "cp-wb-account-note",
      reveal: "cp-wb-account-reveal",
      fields: "cp-wb-account-fields",
      row: "cp-wb-account-field",
      readout: "cp-wb-account-readout",
      submit: "cp-wb-account-submit",
      message: "cp-wb-account-message",
    },
  });
}

function element<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export async function mountPersonalWorkbench(container: HTMLElement, requestedLocale?: string): Promise<void> {
  const parameters = new URLSearchParams(window.location.search);
  const stored = (() => {
    try { return window.localStorage.getItem("cubi.workbench.locale"); } catch { return null; }
  })();
  const locale = resolveWorkbenchLocale(
    requestedLocale ?? parameters.get("lang") ?? stored ?? navigator.language,
  );
  const copy = WORKBENCH_COPY[locale];
  const direction = workbenchDirection(locale);
  document.documentElement.lang = workbenchHtmlLang(locale);
  document.documentElement.dir = direction;
  document.title = `CUBI · ${copy.title}`;
  container.replaceChildren();

  const shell = element("main", "cp-wb");
  shell.dir = direction;

  const header = element("header", "cp-wb-header");
  const brand = element("a", "cp-wb-brand", "CUBI");
  brand.href = "/";
  const crumb = element("nav", "cp-wb-crumbs");
  crumb.setAttribute("aria-label", copy.breadcrumb);
  const homeLink = element("a", "", copy.breadcrumbHome);
  homeLink.href = "/";
  crumb.append(homeLink, element("span", "", "/"), element("span", "", copy.breadcrumb));
  const localeLabel = element("label", "cp-wb-locale");
  localeLabel.append(element("span", "", copy.language));
  const select = element("select") as HTMLSelectElement;
  select.setAttribute("aria-label", copy.language);
  for (const value of WORKBENCH_LOCALES) {
    const option = element("option", "", value) as HTMLOptionElement;
    option.value = value;
    option.selected = value === locale;
    select.append(option);
  }
  select.addEventListener("change", () => {
    try { window.localStorage.setItem("cubi.workbench.locale", select.value); } catch { /* storage disabled */ }
    const url = new URL(window.location.href);
    url.searchParams.set("lang", select.value);
    window.location.assign(url.toString());
  });
  localeLabel.append(select);
  const signOut = element("button", "cp-wb-signout", copy.signOut) as HTMLButtonElement;
  signOut.type = "button";
  header.append(brand, crumb, localeLabel, signOut);
  shell.append(header);

  const hero = element("section", "cp-wb-hero");
  hero.append(element("p", "cp-wb-eyebrow", "CUBI"), element("h1", "", copy.title), element("p", "cp-wb-subtitle", copy.subtitle));
  shell.append(hero);

  const status = element("p", "cp-wb-status", copy.loading);
  status.setAttribute("role", "status");
  const alert = element("p", "cp-wb-alert");
  alert.setAttribute("role", "alert");
  alert.hidden = true;
  shell.append(status, alert);
  container.append(shell);

  const sessionApi = new FetchSessionApi(window.location.origin);
  signOut.addEventListener("click", () => {
    signOut.disabled = true;
    void sessionApi.logout().then(async (result) => {
      if (!result.ok) {
        // The preview runtime exposes a POST logout with the same effect.
        await fetch("/preview/logout", { method: "POST", credentials: "same-origin" }).catch(() => undefined);
      }
      window.location.assign("/login");
    });
  });
  const session = await sessionApi.getSession();
  if (!session.ok) {
    if (session.error.code === "UNAUTHENTICATED" || session.error.code === "SESSION_REQUIRED") {
      window.location.assign(`/login?next=${encodeURIComponent("/workbench/")}`);
      return;
    }
    status.hidden = true;
    alert.hidden = false;
    alert.textContent = copy.error;
    const retry = element("button", "cp-wb-button", copy.retry);
    retry.type = "button";
    retry.addEventListener("click", () => window.location.reload());
    alert.append(" ", retry);
    return;
  }
  status.hidden = true;

  const identity = element("section", "cp-wb-identity");
  identity.setAttribute("aria-label", copy.identity);
  const identityList = element("dl");
  const rows: Array<[string, string]> = [
    [copy.identity, session.data.user_id],
    [copy.tenant, session.data.tenant_id],
    [copy.roles, session.data.roles.length ? session.data.roles.join(", ") : "—"],
    [copy.expiresAt, formatWorkbenchDate(locale, session.data.expires_at)],
  ];
  for (const [label, value] of rows) {
    const term = element("dt", "", label);
    const detail = element("dd", "", value);
    identityList.append(term, detail);
  }
  identity.append(identityList);
  shell.append(identity);

  const projectsResult = await sessionApi.listProjects();
  const projects: ProjectSummary[] = projectsResult.ok ? projectsResult.data.projects : [];
  // The identity document is probed beside the two existing entitlements: the
  // section below never assumes the environments are deployed on this origin.
  const [enterpriseOk, adminOk, identityOk] = await Promise.all([
    probeEnterprise(),
    probeAdmin(),
    probeIdentityDocument(),
  ]);
  const environments = resolveEnvironments({ projectsOk: projectsResult.ok && (projects.length > 0 || adminOk === "granted"), enterpriseOk, adminOk });

  const environmentSection = element("section", "cp-wb-environments");
  environmentSection.append(element("h2", "", copy.environments));
  const grid = element("div", "cp-wb-cards");
  const environmentLabel: Record<EnvironmentId, string> = {
    engineering: copy.engineering,
    enterprise: copy.enterprise,
    admin: copy.admin,
  };
  const environmentNote: Record<EnvironmentId, string> = {
    engineering: copy.engineeringNote,
    enterprise: copy.enterpriseNote,
    admin: copy.adminNote,
  };
  const unverifiedLabel: Record<EnvironmentId, string> = {
    engineering: copy.restricted,
    enterprise: copy.enterpriseUnverified,
    admin: copy.adminUnverified,
  };
  const unverifiedNote: Record<EnvironmentId, string> = {
    engineering: copy.restricted,
    enterprise: copy.enterpriseUnverifiedNote,
    admin: copy.adminUnverifiedNote,
  };
  const restrictedNote: Record<EnvironmentId, string> = {
    engineering: copy.restricted,
    enterprise: copy.enterpriseRestrictedNote,
    admin: copy.adminRestrictedNote,
  };
  for (const environment of environments) {
    // A definitive 403 means the account is not entitled to Global Admin;
    // do not show a disabled admin environment to ordinary users. A failed
    // probe remains visible as unverified so transient outages are not
    // mistaken for a denial.
    if (environment.id === "admin" && environment.reason === "no_server_grant") continue;
    const card = element("article", `cp-wb-card cp-wb-card-${environment.id}`);
    card.append(element("h3", "", environmentLabel[environment.id]), element("p", "", environmentNote[environment.id]));
    if (environment.available) {
      const link = element("a", "cp-wb-button cp-wb-button-primary", copy.open) as HTMLAnchorElement;
      link.href = environmentHref(environment.id, environment.id === "engineering" ? projects[0]?.project_id : undefined);
      card.append(link);
    } else if (environment.reason === "server_unknown") {
      // A failed probe is not a denial. Keep the environment visible, explain
      // what happened and offer a real retry.
      const blocked = element("p", "cp-wb-restricted", unverifiedLabel[environment.id]);
      blocked.setAttribute("role", "note");
      const explanation = element("p", "cp-wb-empty", unverifiedNote[environment.id]);
      const retry = element("button", "cp-wb-button", copy.retry);
      retry.type = "button";
      retry.addEventListener("click", () => window.location.reload());
      card.append(blocked, explanation, retry);
    } else {
      const blocked = element("p", "cp-wb-restricted", restrictedNote[environment.id]);
      blocked.setAttribute("role", "note");
      card.append(blocked);
    }
    grid.append(card);
  }
  environmentSection.append(grid);
  shell.append(environmentSection);

  // The visual-identity environments are a separate session-gated document
  // family (/identity). They are offered here as destinations only: Engineering
  // keeps the cards above, its own shell and its own stylesheet, and this
  // section adds no rule to it.
  shell.append(
    identityEnvironmentsSection(
      locale,
      {
        documentOk: identityOk,
        projectsOk: projectsResult.ok && projects.length > 0,
        enterpriseOk,
      },
      projects[0]?.project_id,
    ),
  );

  const projectSection = element("section", "cp-wb-projects");
  projectSection.append(element("h2", "", copy.projects));
  if (projects.length) {
    const list = element("ul", "cp-wb-project-list");
    for (const project of projects) {
      const item = element("li");
      const link = element("a", "", project.name) as HTMLAnchorElement;
      link.href = environmentHref("engineering", project.project_id);
      const meta = element("span", "cp-wb-project-meta", `${project.project_id} · ${project.status ?? "active"}`);
      item.append(link, meta);
      list.append(item);
    }
    projectSection.append(list);
  } else {
    projectSection.append(element("p", "cp-wb-empty", copy.projectsEmpty));
  }
  shell.append(projectSection);

  if (enterpriseOk === "granted") {
    const taskSection = element("section", "cp-wb-tasks");
    taskSection.append(element("h2", "", copy.tasks));
    const taskLink = element("a", "cp-wb-inline-link", copy.enterprise) as HTMLAnchorElement;
    // Canonical Enterprise task center, never the retired /enterprise/ route.
    taskLink.href = "/cubi/enterprise/tasks/";
    taskSection.append(element("p", "cp-wb-empty", copy.tasksNone), taskLink);
    shell.append(taskSection);
  }

  const helpSection = element("section", "cp-wb-help");
  helpSection.append(element("h2", "", copy.help), element("p", "", copy.helpNote));
  const helpLinks = element("div", "cp-wb-help-links");
  for (const [label, href] of [["/help/", "/help/"], ["/documentation/", "/documentation/"], ["/environments/", "/environments/"]] as const) {
    const link = element("a", "", label) as HTMLAnchorElement;
    link.href = href;
    helpLinks.append(link);
  }
  helpSection.append(helpLinks);
  shell.append(helpSection);

  // Self-service credential management. Help v26 ch.2 printed page 83 steps 1-7 is one
  // contract, and the workspace's User Preferences > Password tab already owns it: this
  // section paints the shared panel and lets the shared flow run it, so the workbench
  // cannot offer a different gate, skip the verification entry, or print a bare server
  // code at the user.
  const accountSection = element("section", "cp-wb-account");
  accountSection.append(element("h2", "", copy.account));
  const accountForm = element("form", "cp-wb-account-form") as HTMLFormElement;
  accountForm.innerHTML = workbenchAccountPanelMarkup(locale, copy);
  accountSection.append(accountForm);
  shell.append(accountSection);
  bindAccountPasswordPanel(accountForm);

  shell.append(element("p", "cp-wb-security", copy.securityNote));
}

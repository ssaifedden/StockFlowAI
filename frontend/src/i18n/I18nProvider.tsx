import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type Language = "en" | "fr" | "ar" | "zh";
export const languageOptions: { code: Language; label: string; nativeName: string; dir: "ltr" | "rtl" }[] = [
  { code: "en", label: "English", nativeName: "English", dir: "ltr" },
  { code: "fr", label: "French", nativeName: "Français", dir: "ltr" },
  { code: "ar", label: "Arabic", nativeName: "العربية", dir: "rtl" },
  { code: "zh", label: "Chinese (Simplified)", nativeName: "简体中文", dir: "ltr" },
];

const messages: Record<Language, Record<string, string>> = {
  en: {
    overview:"Overview",products:"Products",inventory:"Inventory",warehouses:"Warehouses",customers:"Customers",suppliers:"Suppliers",sales:"Sales",purchases:"Purchases",payments:"Invoices & Payments",workspace:"Workspace",settings:"Settings",help:"Help center",signOut:"Sign out",language:"Language",languageDescription:"Choose the language used across your workspace.",save:"Save",cancel:"Cancel",preferences:"Preferences",appearance:"Appearance",goodMorning:"Good morning",businessSnapshot:"Your live business snapshot for the last 30 days.",refresh:"Refresh dashboard",refreshing:"Refreshing…",invoicedRevenue:"Invoiced revenue · 30 days",paymentsCollected:"Payments collected",trackedStock:"Tracked stock units",lowStock:"Low-stock lines",revenueTrend:"Revenue trend",operationalSnapshot:"Operational snapshot",quickActions:"Quick actions",addProduct:"Add product",newSalesOrder:"New sales order",addCustomer:"Add customer",receiveStock:"Receive stock",loading:"Loading workspace…",settingsTitle:"Workspace settings",settingsSubtitle:"Manage your personal workspace preferences.",dailyInvoicedTotals:"Daily invoiced totals · last 30 days",liveProcurementInventory:"Live activity from procurement and inventory.",quickActionsDescription:"Jump directly to common workflows.",workspaceUser:"Workspace user",signInTitle:"Welcome back",signInDescription:"Sign in to continue to your workspace.",emailAddress:"Email address",password:"Password",showPassword:"Show password",hidePassword:"Hide password",signIn:"Sign in",signingIn:"Signing in…",secureAccess:"Secure access to your company workspace",reloadWorkspace:"Reload workspace",pageErrorTitle:"This page could not be displayed",pageErrorDescription:"An unexpected frontend error occurred. Reload the workspace to try again.",helpComingSoon:"Help center · soon",languageSaved:"Language preference saved on this device."
  },
  fr: {
    overview:"Vue d’ensemble",products:"Produits",inventory:"Stock",warehouses:"Entrepôts",customers:"Clients",suppliers:"Fournisseurs",sales:"Ventes",purchases:"Achats",payments:"Factures et paiements",workspace:"Espace de travail",settings:"Paramètres",help:"Centre d’aide",signOut:"Déconnexion",language:"Langue",languageDescription:"Choisissez la langue utilisée dans votre espace de travail.",save:"Enregistrer",cancel:"Annuler",preferences:"Préférences",appearance:"Apparence",goodMorning:"Bonjour",businessSnapshot:"Votre aperçu commercial des 30 derniers jours.",refresh:"Actualiser le tableau de bord",refreshing:"Actualisation…",invoicedRevenue:"Chiffre d’affaires facturé · 30 jours",paymentsCollected:"Paiements encaissés",trackedStock:"Unités en stock suivies",lowStock:"Alertes de stock faible",revenueTrend:"Évolution du chiffre d’affaires",operationalSnapshot:"Aperçu opérationnel",quickActions:"Actions rapides",addProduct:"Ajouter un produit",newSalesOrder:"Nouvelle commande client",addCustomer:"Ajouter un client",receiveStock:"Réceptionner le stock",loading:"Chargement de l’espace…",settingsTitle:"Paramètres de l’espace",settingsSubtitle:"Gérez les préférences de votre espace personnel.",dailyInvoicedTotals:"Total facturé par jour · 30 derniers jours",liveProcurementInventory:"Activité en direct des achats et du stock.",quickActionsDescription:"Accédez directement aux opérations courantes.",workspaceUser:"Utilisateur de l’espace",signInTitle:"Bon retour",signInDescription:"Connectez-vous pour accéder à votre espace.",emailAddress:"Adresse e-mail",password:"Mot de passe",showPassword:"Afficher le mot de passe",hidePassword:"Masquer le mot de passe",signIn:"Se connecter",signingIn:"Connexion…",secureAccess:"Accès sécurisé à l’espace de votre entreprise",reloadWorkspace:"Recharger l’espace",pageErrorTitle:"Cette page ne peut pas être affichée",pageErrorDescription:"Une erreur frontend inattendue s’est produite. Rechargez l’espace pour réessayer.",helpComingSoon:"Centre d’aide · bientôt",languageSaved:"Préférence linguistique enregistrée sur cet appareil."
  },
  ar: {
    overview:"نظرة عامة",products:"المنتجات",inventory:"المخزون",warehouses:"المستودعات",customers:"العملاء",suppliers:"الموردون",sales:"المبيعات",purchases:"المشتريات",payments:"الفواتير والمدفوعات",workspace:"مساحة العمل",settings:"الإعدادات",help:"مركز المساعدة",signOut:"تسجيل الخروج",language:"اللغة",languageDescription:"اختر اللغة المستخدمة في مساحة العمل.",save:"حفظ",cancel:"إلغاء",preferences:"التفضيلات",appearance:"المظهر",goodMorning:"مرحباً بك",businessSnapshot:"ملخص أعمالك خلال آخر 30 يوماً.",refresh:"تحديث لوحة التحكم",refreshing:"جارٍ التحديث…",invoicedRevenue:"الإيرادات المفوترة · 30 يوماً",paymentsCollected:"المدفوعات المحصلة",trackedStock:"وحدات المخزون",lowStock:"تنبيهات انخفاض المخزون",revenueTrend:"اتجاه الإيرادات",operationalSnapshot:"ملخص العمليات",quickActions:"إجراءات سريعة",addProduct:"إضافة منتج",newSalesOrder:"طلب بيع جديد",addCustomer:"إضافة عميل",receiveStock:"استلام المخزون",loading:"جارٍ تحميل مساحة العمل…",settingsTitle:"إعدادات مساحة العمل",settingsSubtitle:"إدارة تفضيلات مساحة العمل الشخصية.",dailyInvoicedTotals:"إجمالي الفواتير اليومية · آخر 30 يوماً",liveProcurementInventory:"النشاط المباشر للمشتريات والمخزون.",quickActionsDescription:"انتقل مباشرة إلى العمليات الشائعة.",workspaceUser:"مستخدم مساحة العمل",signInTitle:"مرحباً بعودتك",signInDescription:"سجّل الدخول للمتابعة إلى مساحة عملك.",emailAddress:"البريد الإلكتروني",password:"كلمة المرور",showPassword:"إظهار كلمة المرور",hidePassword:"إخفاء كلمة المرور",signIn:"تسجيل الدخول",signingIn:"جارٍ تسجيل الدخول…",secureAccess:"وصول آمن إلى مساحة عمل شركتك",reloadWorkspace:"إعادة تحميل مساحة العمل",pageErrorTitle:"تعذّر عرض هذه الصفحة",pageErrorDescription:"حدث خطأ غير متوقع في الواجهة. أعد تحميل مساحة العمل للمحاولة مجدداً.",helpComingSoon:"مركز المساعدة · قريباً",languageSaved:"تم حفظ تفضيل اللغة على هذا الجهاز."
  },
  zh: {
    overview:"总览",products:"产品",inventory:"库存",warehouses:"仓库",customers:"客户",suppliers:"供应商",sales:"销售",purchases:"采购",payments:"发票与付款",workspace:"工作区",settings:"设置",help:"帮助中心",signOut:"退出登录",language:"语言",languageDescription:"选择工作区使用的语言。",save:"保存",cancel:"取消",preferences:"偏好设置",appearance:"外观",goodMorning:"欢迎",businessSnapshot:"最近 30 天的实时业务概览。",refresh:"刷新仪表盘",refreshing:"正在刷新…",invoicedRevenue:"开票收入 · 30 天",paymentsCollected:"已收款",trackedStock:"库存单位",lowStock:"低库存项目",revenueTrend:"收入趋势",operationalSnapshot:"运营概览",quickActions:"快捷操作",addProduct:"添加产品",newSalesOrder:"新建销售订单",addCustomer:"添加客户",receiveStock:"收货入库",loading:"正在加载工作区…",settingsTitle:"工作区设置",settingsSubtitle:"管理个人工作区偏好设置。",dailyInvoicedTotals:"每日开票总额 · 最近 30 天",liveProcurementInventory:"采购和库存的实时活动。",quickActionsDescription:"快速进入常用工作流程。",workspaceUser:"工作区用户",signInTitle:"欢迎回来",signInDescription:"登录以继续访问工作区。",emailAddress:"电子邮箱",password:"密码",showPassword:"显示密码",hidePassword:"隐藏密码",signIn:"登录",signingIn:"正在登录…",secureAccess:"安全访问您的企业工作区",reloadWorkspace:"重新加载工作区",pageErrorTitle:"无法显示此页面",pageErrorDescription:"前端发生意外错误。请重新加载工作区后重试。",helpComingSoon:"帮助中心 · 即将推出",languageSaved:"语言偏好已保存在此设备上。"
  },
};

interface I18nValue { language: Language; setLanguage: (language: Language) => void; t: (key: string) => string; }
const I18nContext = createContext<I18nValue | null>(null);
const STORAGE_KEY = "stockflowai.language";

function readLanguage(): Language {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === "en" || value === "fr" || value === "ar" || value === "zh") return value;
  } catch { /* Storage may be unavailable in restricted browsers. */ }
  return "en";
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(readLanguage);
  useEffect(() => {
    const option = languageOptions.find((item) => item.code === language)!;
    document.documentElement.lang = language === "zh" ? "zh-CN" : language;
    document.documentElement.dir = option.dir;
    document.documentElement.dataset.language = language;
    try { localStorage.setItem(STORAGE_KEY, language); } catch { /* Keep the current session preference. */ }
  }, [language]);
  const value = useMemo<I18nValue>(() => ({
    language,
    setLanguage,
    t: (key) => messages[language][key] ?? messages.en[key] ?? key,
  }), [language]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const context = useContext(I18nContext);
  if (!context) throw new Error("useI18n must be used inside I18nProvider");
  return context;
}

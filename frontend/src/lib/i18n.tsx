import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

export type Language = "en" | "fr" | "ar" | "zh";
const STORAGE_KEY = "stockflow-language";
const dictionaries: Record<Language, Record<string, string>> = {
  en: {
    audit: "Audit trail",
    stockOperations: "Stock operations",
    overview: "Overview",
    products: "Products",
    inventory: "Inventory",
    warehouses: "Warehouses",
    customers: "Customers",
    suppliers: "Suppliers",
    documents: "Documents",
    supplierReturns: "Supplier returns",
    sales: "Sales",
    purchases: "Purchases",
    payments: "Invoices & Payments",
    settings: "Settings",
    help: "Help center",
    workspace: "Workspace",
    businessWorkspace: "BUSINESS WORKSPACE",
    myWorkspace: "My workspace",
    businessOverview: "Business overview",
    signOut: "Sign out",
    language: "Language",
    preferences: "Preferences",
    appearance: "Appearance",
    light: "Light",
    system: "System",
    helpTitle: "Help center",
    helpIntro: "Get help using StockFlowAI.",
    quickStart: "Quick start",
    quickStartText:
      "Start by adding products, warehouses, customers and suppliers. Then create sales or purchase orders to track your operations.",
    support: "Support",
    supportText:
      "If something is not working, capture the page, action and error message so your administrator can investigate.",
  },
  fr: {
    audit: "Journal d’audit",
    stockOperations: "Opérations de stock",
    overview: "Vue d’ensemble",
    products: "Produits",
    inventory: "Stock",
    warehouses: "Entrepôts",
    customers: "Clients",
    suppliers: "Fournisseurs",
    documents: "Documents",
    supplierReturns: "Retours fournisseurs",
    sales: "Ventes",
    purchases: "Achats",
    payments: "Factures et paiements",
    settings: "Paramètres",
    help: "Centre d’aide",
    workspace: "Espace de travail",
    businessWorkspace: "ESPACE PROFESSIONNEL",
    myWorkspace: "Mon espace",
    businessOverview: "Vue générale",
    signOut: "Déconnexion",
    language: "Langue",
    preferences: "Préférences",
    appearance: "Apparence",
    light: "Clair",
    system: "Système",
    helpTitle: "Centre d’aide",
    helpIntro: "Obtenez de l’aide pour utiliser StockFlowAI.",
    quickStart: "Démarrage rapide",
    quickStartText:
      "Commencez par ajouter des produits, des entrepôts, des clients et des fournisseurs. Créez ensuite des commandes de vente ou d’achat.",
    support: "Assistance",
    supportText: "En cas de problème, notez la page, l’action et le message d’erreur pour faciliter le diagnostic.",
  },
  ar: {
    audit: "سجل التدقيق",
    stockOperations: "عمليات المخزون",
    overview: "نظرة عامة",
    products: "المنتجات",
    inventory: "المخزون",
    warehouses: "المستودعات",
    customers: "العملاء",
    suppliers: "الموردون",
    documents: "المستندات",
    supplierReturns: "مرتجعات الموردين",
    sales: "المبيعات",
    purchases: "المشتريات",
    payments: "الفواتير والمدفوعات",
    settings: "الإعدادات",
    help: "مركز المساعدة",
    workspace: "مساحة العمل",
    businessWorkspace: "مساحة الأعمال",
    myWorkspace: "مساحة عملي",
    businessOverview: "نظرة عامة على الأعمال",
    signOut: "تسجيل الخروج",
    language: "اللغة",
    preferences: "التفضيلات",
    appearance: "المظهر",
    light: "فاتح",
    system: "النظام",
    helpTitle: "مركز المساعدة",
    helpIntro: "احصل على المساعدة لاستخدام StockFlowAI.",
    quickStart: "البدء السريع",
    quickStartText:
      "ابدأ بإضافة المنتجات والمستودعات والعملاء والموردين، ثم أنشئ طلبات البيع أو الشراء لمتابعة العمليات.",
    support: "الدعم",
    supportText: "إذا واجهت مشكلة، سجّل الصفحة والإجراء ورسالة الخطأ لمساعدة المسؤول على تشخيصها.",
  },
  zh: {
    audit: "审计日志",
    stockOperations: "库存操作",
    overview: "概览",
    products: "产品",
    inventory: "库存",
    warehouses: "仓库",
    customers: "客户",
    suppliers: "供应商",
    documents: "文档",
    supplierReturns: "供应商退货",
    sales: "销售",
    purchases: "采购",
    payments: "发票与付款",
    settings: "设置",
    help: "帮助中心",
    workspace: "工作区",
    businessWorkspace: "业务工作区",
    myWorkspace: "我的工作区",
    businessOverview: "业务概览",
    signOut: "退出登录",
    language: "语言",
    preferences: "偏好设置",
    appearance: "外观",
    light: "浅色",
    system: "系统",
    helpTitle: "帮助中心",
    helpIntro: "获取 StockFlowAI 使用帮助。",
    quickStart: "快速开始",
    quickStartText: "先添加产品、仓库、客户和供应商，然后创建销售或采购订单以跟踪业务。",
    support: "支持",
    supportText: "如果遇到问题，请记录页面、操作和错误信息，以便管理员排查。",
  },
};

interface LanguageContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: string) => string;
}
const LanguageContext = createContext<LanguageContextValue | null>(null);

function initialLanguage(): Language {
  const stored = localStorage.getItem(STORAGE_KEY);
  return stored === "fr" || stored === "ar" || stored === "zh" ? stored : "en";
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(initialLanguage);
  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, language);
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);
  const value = useMemo(
    () => ({ language, setLanguage, t: (key: string) => dictionaries[language][key] ?? dictionaries.en[key] ?? key }),
    [language],
  );
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used inside LanguageProvider");
  return context;
}

export function LanguageSwitcher() {
  const { language, setLanguage, t } = useLanguage();
  return (
    <label className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600">
      <span>{t("language")}</span>
      <select
        aria-label={t("language")}
        value={language}
        onChange={(event) => setLanguage(event.target.value as Language)}
        className="bg-transparent text-slate-800 outline-none"
      >
        <option value="en">English</option>
        <option value="fr">Français</option>
        <option value="ar">العربية</option>
        <option value="zh">简体中文</option>
      </select>
    </label>
  );
}

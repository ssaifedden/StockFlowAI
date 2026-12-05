import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { en } from "../locales/en";
import type { MessageKey, Messages } from "../locales/en";
import { fr } from "../locales/fr";
import { ar } from "../locales/ar";
import { zh } from "../locales/zh";

export type Language = "en" | "fr" | "ar" | "zh";
export type { MessageKey };
export type TranslateVars = Record<string, string | number>;

const STORAGE_KEY = "stockflow-language";
const dictionaries: Record<Language, Messages> = { en, fr, ar, zh };

/** Intl locale per UI language. ar-MA keeps Latin digits, as used on Moroccan invoices. */
const intlLocales: Record<Language, string> = { en: "en-GB", fr: "fr-MA", ar: "ar-MA", zh: "zh-CN" };

let activeLanguage: Language = readStoredLanguage();

function readStoredLanguage(): Language {
  try {
    const stored = globalThis.localStorage?.getItem(STORAGE_KEY);
    return stored === "fr" || stored === "ar" || stored === "zh" ? stored : "en";
  } catch {
    return "en";
  }
}

/** Translate outside React (e.g. in lib/errors.ts). Components should use useLanguage().t. */
export function translate(key: MessageKey, vars?: TranslateVars, language: Language = activeLanguage): string {
  const template = dictionaries[language][key] ?? en[key] ?? key;
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match));
}

/** Locale used by Intl number/date formatting (see lib/format.ts). */
export function currentIntlLocale(): string {
  return intlLocales[activeLanguage];
}

interface LanguageContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: MessageKey, vars?: TranslateVars) => string;
  isRtl: boolean;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(activeLanguage);
  activeLanguage = language;

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, language);
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);

  const value = useMemo(
    () => ({
      language,
      setLanguage,
      t: (key: MessageKey, vars?: TranslateVars) => translate(key, vars, language),
      isRtl: language === "ar",
    }),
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
      <span>{t("language.label")}</span>
      <select
        aria-label={t("language.label")}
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

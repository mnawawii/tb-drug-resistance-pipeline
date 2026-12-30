import React, { createContext, useContext, useEffect, useState } from "react";

export type Lang = "en" | "id";

interface I18nCtx {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (en: string, id: string) => string;
}

const Ctx = createContext<I18nCtx>({
  lang: "en",
  setLang: () => {},
  t: (en) => en,
});

const STORAGE_KEY = "tb_guard_lang";

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLangState] = useState<Lang>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved === "id" ? "id" : "en";
    } catch {
      return "en";
    }
  });

  const setLang = (next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore storage errors
    }
  };

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const t = (en: string, id: string) => (lang === "id" ? id : en);

  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>;
};

export function useI18n() {
  return useContext(Ctx);
}

export const LangSwitch: React.FC = () => {
  const { lang, setLang } = useI18n();
  return (
    <div
      className="no-print"
      role="group"
      aria-label="Language"
      style={{
        display: "inline-flex",
        background: "var(--bg-hover)",
        border: "1px solid var(--line)",
        borderRadius: 6,
        padding: 2,
        gap: 2,
      }}
    >
      {(["en", "id"] as const).map((code) => {
        const active = lang === code;
        return (
          <button
            key={code}
            onClick={() => setLang(code)}
            style={{
              border: active ? "1px solid var(--line)" : "1px solid transparent",
              background: active ? "#ffffff" : "transparent",
              color: active ? "var(--ink)" : "var(--muted)",
              fontSize: 11,
              fontWeight: active ? 700 : 500,
              padding: "3px 8px",
              borderRadius: 4,
              cursor: "pointer",
              textTransform: "uppercase",
              letterSpacing: "0.03em",
            }}
          >
            {code}
          </button>
        );
      })}
    </div>
  );
};

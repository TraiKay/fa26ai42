import { createContext, type ReactNode, useContext, useEffect, useState } from "react";

import { messages, type Locale } from "./messages";

const storageKey = "fa26ai42.ui.locale";

function readLocale(): Locale {
  try {
    return localStorage.getItem(storageKey) === "en" ? "en" : "vi";
  } catch {
    return "vi";
  }
}

interface LocaleValue {
  locale: Locale;
  text: (typeof messages)[Locale];
  selectLocale: (next: Locale) => void;
}

const LocaleContext = createContext<LocaleValue | null>(null);

export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState(readLocale);
  const text = messages[locale];

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = `FA26AI42 | ${text.product}`;
  }, [locale, text]);

  function selectLocale(next: Locale) {
    setLocale(next);
    try {
      localStorage.setItem(storageKey, next);
    } catch {
      // The current page can still switch when browser storage is unavailable.
    }
  }

  return <LocaleContext.Provider value={{ locale, text, selectLocale }}>{children}</LocaleContext.Provider>;
}

export function useLocale(): LocaleValue {
  const context = useContext(LocaleContext);
  if (!context) {
    throw new Error("useLocale requires LocaleProvider");
  }
  return context;
}

import { useLocale } from "./LocaleContext";

export function LanguageSwitch() {
  const { locale, text, selectLocale } = useLocale();

  return (
    <div className="language-switch" role="group" aria-label={text.language}>
      <button type="button" lang="vi" aria-label="Tiếng Việt" aria-pressed={locale === "vi"} onClick={() => selectLocale("vi")}>
        VI
      </button>
      <button type="button" lang="en" aria-label="English" aria-pressed={locale === "en"} onClick={() => selectLocale("en")}>
        EN
      </button>
    </div>
  );
}

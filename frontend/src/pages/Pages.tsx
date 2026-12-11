import { useLocale } from "../i18n/LocaleContext";

export const ForbiddenPage = () => {
  const { text } = useLocale();
  return (
    <section className="page-section" role="alert">
      <p className="eyebrow">403</p>
      <h1>{text.forbiddenTitle}</h1>
      <p>{text.forbiddenDescription}</p>
    </section>
  );
};

export const NotFoundPage = () => {
  const { text } = useLocale();
  return (
    <section className="page-section">
      <p className="eyebrow">404</p>
      <h1>{text.notFoundTitle}</h1>
    </section>
  );
};

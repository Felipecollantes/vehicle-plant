import { useTranslation } from "react-i18next";
import { changeLanguage, LANGUAGES } from "../texts/languages";

export function LanguageSwitch() {
  const { t, i18n } = useTranslation();
  return (
    <fieldset className="ml-auto flex gap-1">
      <legend className="sr-only">{t("language")}</legend>
      {LANGUAGES.map(({ code, name }) => (
        <button
          key={code}
          type="button"
          lang={code}
          aria-pressed={i18n.resolvedLanguage === code}
          onClick={() => changeLanguage(code)}
          className="min-h-12 min-w-12 cursor-pointer rounded-lg border border-line font-semibold hover:bg-action-soft aria-pressed:border-action aria-pressed:bg-action-soft aria-pressed:text-action"
        >
          {code.toUpperCase()}
          <span className="sr-only">{` ${name}`}</span>
        </button>
      ))}
    </fieldset>
  );
}

import { useTranslation } from "react-i18next";
import { Screen } from "./Screen";

/** Takes the place of a screen that breaks: the header and the others go on working. */
export function Broken() {
  const { t } = useTranslation();
  return (
    <Screen title={t("broken.title")}>
      <p className="mb-4">{t("broken.help")}</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="min-h-12 cursor-pointer rounded-lg bg-action px-4 font-semibold text-on-action"
      >
        {t("broken.reload")}
      </button>
    </Screen>
  );
}

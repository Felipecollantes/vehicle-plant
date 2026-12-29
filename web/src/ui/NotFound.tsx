import { useTranslation } from "react-i18next";
import { Screen } from "./Screen";

export function NotFound() {
  const { t } = useTranslation();
  return (
    <Screen title={t("notFound.title")}>
      <p>{t("notFound.help")}</p>
    </Screen>
  );
}

import { useTranslation } from "react-i18next";
import { Screen } from "../ui/Screen";

export function MonitorScreen() {
  const { t } = useTranslation();
  return (
    <Screen title={t("monitor.title")}>
      <p className="text-ink-soft">{t("soon")}</p>
    </Screen>
  );
}

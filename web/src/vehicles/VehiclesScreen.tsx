import { useTranslation } from "react-i18next";
import { Screen } from "../ui/Screen";

export function VehiclesScreen() {
  const { t } = useTranslation();
  return (
    <Screen title={t("vehicles.title")}>
      <p className="text-ink-soft">{t("soon")}</p>
    </Screen>
  );
}

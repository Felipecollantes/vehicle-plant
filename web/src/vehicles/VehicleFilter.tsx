import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";

const OPTIONS = [
  { stopped: undefined, text: "vehicles.all" },
  { stopped: true, text: "vehicles.onlyStopped" },
] as const;

export function VehicleFilter() {
  const { t } = useTranslation();
  return (
    <nav
      aria-label={t("vehicles.filter")}
      className="flex w-full gap-2 sm:w-auto"
    >
      {OPTIONS.map(({ stopped, text }) => (
        <Link
          key={text}
          to="/vehicles"
          search={{ stopped }}
          // "All" is the chosen one only when the address has no filter.
          activeOptions={{ explicitUndefined: true }}
          className="flex min-h-12 items-center rounded-lg border border-line bg-surface px-4 font-semibold hover:bg-action-soft aria-[current=page]:border-action aria-[current=page]:bg-action-soft aria-[current=page]:text-action"
        >
          {t(text)}
        </Link>
      ))}
    </nav>
  );
}

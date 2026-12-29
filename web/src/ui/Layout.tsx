import { Link, Outlet } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { LanguageSwitch } from "./LanguageSwitch";

const SCREENS = [
  { to: "/vehicles", title: "vehicles.title" },
  { to: "/monitor", title: "monitor.title" },
] as const;

export function Layout() {
  const { t } = useTranslation();
  return (
    <>
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:bg-surface focus:p-3"
      >
        {t("skip")}
      </a>
      <header className="border-line border-b bg-surface">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2">
          <p className="font-bold text-lg">{t("plant")}</p>
          <nav
            aria-label={t("screens")}
            className="order-last flex w-full flex-wrap gap-2 sm:order-none sm:w-auto"
          >
            {SCREENS.map(({ to, title }) => (
              <Link
                key={to}
                to={to}
                className="flex min-h-12 items-center rounded-lg px-3 font-semibold text-action hover:bg-action-soft aria-[current=page]:bg-action aria-[current=page]:text-on-action"
              >
                {t(title)}
              </Link>
            ))}
          </nav>
          <LanguageSwitch />
        </div>
      </header>
      <main id="content" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-6">
        <Outlet />
      </main>
    </>
  );
}

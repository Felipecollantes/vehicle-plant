import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

/** What every screen shares: the title of the tab and the heading that receives the focus. */
export function Screen({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <>
      <title>{`${title} · ${t("plant")}`}</title>
      <h1 tabIndex={-1} className="mb-4 font-bold text-2xl sm:text-3xl">
        {title}
      </h1>
      {children}
    </>
  );
}

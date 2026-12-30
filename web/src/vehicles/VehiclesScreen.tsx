import { useQuery } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import { listVehicles, type VehicleQuery } from "../api";
import { describeFailure } from "../problems";
import { Screen } from "../ui/Screen";
import { VehicleFilter } from "./VehicleFilter";
import { VehicleList } from "./VehicleList";

/** After the first page, an empty one says nothing about the vehicles of the others. */
function chooseEmptyText({ stopped, before }: VehicleQuery) {
  if (before) {
    return stopped ? "vehicles.noMoreStopped" : "vehicles.noMore";
  }
  return stopped ? "vehicles.noneStopped" : "vehicles.empty";
}

export function VehiclesScreen() {
  const { t } = useTranslation();
  const search = useSearch({ from: "/vehicles" });
  const {
    data,
    dataUpdatedAt,
    error,
    errorUpdatedAt,
    isError,
    isFetching,
    refetch,
  } = useQuery({
    queryKey: ["vehicles", search],
    queryFn: () => listVehicles(search),
  });
  const age = isFetching ? "vehicles.updating" : "vehicles.dataFrom";
  const waiting = isFetching ? t("vehicles.loading") : "";

  return (
    <Screen title={t("vehicles.title")}>
      <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <VehicleFilter />
        {/* Always the same element: a screen reader only announces what changes inside. */}
        <output className="flex-1 text-ink-soft sm:text-right">
          {data ? t(age, { time: dataUpdatedAt }) : waiting}
        </output>
        {/* Always the same button: pressing it to try again does not lose the focus. */}
        <button
          type="button"
          // Pressing it again does not give more time to the request that hangs.
          onClick={() => refetch({ cancelRefetch: false })}
          className="min-h-12 cursor-pointer rounded-lg bg-action px-4 font-semibold text-on-action"
        >
          {isError && !data ? t("vehicles.retry") : t("vehicles.update")}
        </button>
      </div>
      {isError && (
        // Another failure is another element: it is announced again.
        <div key={errorUpdatedAt} role="alert" className="wrap-anywhere mb-4">
          {data ? (
            <p className="rounded-lg border border-old-line bg-old-soft p-4 text-old">
              {`${t("vehicles.notUpdated")} ${describeFailure(error, t)}`}
            </p>
          ) : (
            <p className="rounded-lg border border-line bg-surface p-4">
              {describeFailure(error, t)}
            </p>
          )}
        </div>
      )}
      {data?.items.length === 0 && <p>{t(chooseEmptyText(search))}</p>}
      {data && data.items.length > 0 && <VehicleList vehicles={data.items} />}
      {data?.next && (
        <Link
          // Another page is another link: the focus goes up to the heading.
          key={search.before}
          to="/vehicles"
          search={{ ...search, before: data.next }}
          className="mt-4 ml-auto flex min-h-12 w-fit items-center rounded-lg border border-line bg-surface px-4 font-semibold text-action hover:bg-action-soft"
        >
          {t("vehicles.next")}
        </Link>
      )}
    </Screen>
  );
}

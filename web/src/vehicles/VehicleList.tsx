import { useTranslation } from "react-i18next";
import type { Vehicle } from "../api";

function Place({ vehicle }: { vehicle: Vehicle }) {
  const { t } = useTranslation();
  const status = t(`vehicles.statuses.${vehicle.status}`);
  return vehicle.status === "in_assembly"
    ? t("vehicles.inStation", { status, station: vehicle.station })
    : status;
}

/** A word and a symbol: never only the colour. */
function StoppedMark() {
  const { t } = useTranslation();
  return (
    <span className="inline-flex items-center gap-1.5 font-bold text-stopped">
      <svg
        aria-hidden="true"
        viewBox="0 0 10 10"
        className="size-3 fill-current"
      >
        <path d="M0 0h10v10H0z" />
      </svg>
      {t("vehicles.stopped")}
    </span>
  );
}

function VehicleCards({ vehicles }: { vehicles: Vehicle[] }) {
  return (
    <ul className="grid gap-3 md:hidden">
      {vehicles.map((vehicle) => (
        <li
          key={vehicle.id}
          className="wrap-anywhere rounded-lg border border-line bg-surface p-4"
        >
          <p className="font-bold text-lg">{vehicle.number}</p>
          <p className="text-ink-soft">{vehicle.model}</p>
          <p className="mt-2 flex flex-wrap justify-between gap-x-4 gap-y-1">
            <span>
              <Place vehicle={vehicle} />
            </span>
            {vehicle.stopped && <StoppedMark />}
          </p>
        </li>
      ))}
    </ul>
  );
}

function VehicleTable({ vehicles }: { vehicles: Vehicle[] }) {
  const { t } = useTranslation();
  return (
    <div className="hidden overflow-hidden rounded-lg border border-line bg-surface md:block">
      <table className="wrap-anywhere w-full table-fixed text-left">
        <thead className="border-line border-b text-ink-soft">
          <tr>
            <th scope="col" className="px-4 py-3">
              {t("vehicles.number")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("vehicles.model")}
            </th>
            <th scope="col" className="px-4 py-3">
              {t("vehicles.place")}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {vehicles.map((vehicle) => (
            <tr key={vehicle.id} className="align-top">
              <th scope="row" className="px-4 py-3 font-bold">
                {vehicle.number}
              </th>
              <td className="px-4 py-3">{vehicle.model}</td>
              <td className="px-4 py-3">
                <div className="flex flex-wrap justify-between gap-x-4 gap-y-1">
                  <span>
                    <Place vehicle={vehicle} />
                  </span>
                  {vehicle.stopped && <StoppedMark />}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** The same data in two shapes: only the one that fits is seen and announced. */
export function VehicleList({ vehicles }: { vehicles: Vehicle[] }) {
  return (
    <>
      <VehicleCards vehicles={vehicles} />
      <VehicleTable vehicles={vehicles} />
    </>
  );
}

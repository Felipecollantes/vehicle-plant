import type { VehicleQuery } from "../api";

/** Read the filter and the page from the address, and ignore what is not of their type. */
export function readSearch({
  stopped,
  before,
}: Record<string, unknown>): Pick<VehicleQuery, "stopped" | "before"> {
  return {
    stopped: stopped === true ? true : undefined,
    before:
      typeof before === "number" && Number.isInteger(before)
        ? before
        : undefined,
  };
}

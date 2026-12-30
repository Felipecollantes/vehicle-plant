import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Problem = components["schemas"]["Problem"];
export type Vehicle = components["schemas"]["VehicleOut"];
export type VehiclePage = components["schemas"]["VehiclePage"];
export type VehicleQuery = NonNullable<
  paths["/api/vehicles"]["get"]["parameters"]["query"]
>;

const LIMIT_MS = 5000;

const client = createClient<paths>();

/** Throws what `problems.ts` turns into a text: a failure must not look like empty data. */
export async function listVehicles(query: VehicleQuery): Promise<VehiclePage> {
  const { data, error } = await client.GET("/api/vehicles", {
    params: { query },
    signal: AbortSignal.timeout(LIMIT_MS),
  });
  if (!data) {
    throw error;
  }
  return data;
}

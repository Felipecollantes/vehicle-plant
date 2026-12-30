import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type Problem = components["schemas"]["Problem"];
export type Vehicle = components["schemas"]["VehicleOut"];
export type VehiclePage = components["schemas"]["VehiclePage"];
export type VehicleQuery = NonNullable<
  paths["/api/vehicles"]["get"]["parameters"]["query"]
>;

const LIMIT_MS = 5000;

const client = createClient<paths>({
  // For every request. If WebKit frees memory in the middle of an answer, it loses the limit
  // of a `Request`: an answer that stops there would never end.
  fetch: (request) =>
    // biome-ignore lint/style/noRestrictedGlobals: the generated client still makes the call, and only here the limit always arrives in WebKit
    fetch(request, { signal: AbortSignal.timeout(LIMIT_MS) }),
});

/** Throws what `problems.ts` turns into a text: a failure must not look like empty data. */
export async function listVehicles(query: VehicleQuery): Promise<VehiclePage> {
  const { data, error } = await client.GET("/api/vehicles", {
    params: { query },
  });
  if (!data) {
    throw error;
  }
  return data;
}

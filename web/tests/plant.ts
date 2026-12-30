import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { type APIRequestContext, test as base, expect } from "@playwright/test";

export { expect };

/** Each worker has its own server and database: nobody else changes its list. */
export const test = base.extend<object, { plant: string }>({
  plant: [
    async ({ browserName: _ }, use) => {
      const server = spawn(
        "uv",
        ["run", "--locked", "python", "web/tests/server.py"],
        {
          cwd: fileURLToPath(new URL("../..", import.meta.url)),
          stdio: ["pipe", "pipe", "inherit"],
        },
      );
      const ended = once(server, "exit");
      const [address] = await Promise.race([
        once(createInterface(server.stdout), "line"),
        ended.then(() => {
          throw new Error("The server of the tests did not start");
        }),
      ]);
      await use(address);
      server.stdin.end();
      await ended;
    },
    { scope: "worker" },
  ],
  baseURL: async ({ plant }, use) => use(plant),
});

async function send(
  request: APIRequestContext,
  path: string,
  data: object,
): Promise<{ id: number }> {
  const answer = await request.post(path, { data });
  expect(answer.ok(), await answer.text()).toBe(true);
  return answer.json();
}

export async function createVehicle(
  request: APIRequestContext,
  number: string,
  model = "Modelo A",
): Promise<string> {
  const vehicle = { number, model, manual_version: "1.0" };
  const { id } = await send(request, "/api/vehicles", vehicle);
  return `/api/vehicles/${id}`;
}

export async function openDefect(request: APIRequestContext, vehicle: string) {
  await send(request, `${vehicle}/defects`, { description: "Ruido al frenar" });
}

/** Take it to each place, like `in_assembly 2`, and mark the steps that wait there. */
export async function moveVehicle(
  request: APIRequestContext,
  vehicle: string,
  places: string[],
) {
  for (const place of places) {
    const [status, station] = place.split(" ");
    await send(request, `${vehicle}/moves`, {
      status,
      station: station ? Number(station) : undefined,
    });
    const steps = await request.get(`${vehicle}/steps`);
    for (const { id } of await steps.json()) {
      await send(request, `${vehicle}/step-completions`, { step_id: id });
    }
  }
}

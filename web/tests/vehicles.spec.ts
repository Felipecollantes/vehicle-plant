import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { createServer } from "node:http";
import AxeBuilder from "@axe-core/playwright";
import type { APIRequestContext, Locator, Page, Route } from "@playwright/test";
import { createVehicle, expect, moveVehicle, openDefect, test } from "./plant";

const LIST = "**/api/vehicles*";
const WIDTHS = [320, 390, 768, 1280];
const AT_10_42 = new Date(2026, 11, 30, 10, 42);
// The clock of the browser goes on while a test waits: longer than this would hide a limit
// of more than 5 seconds.
const AT_ONCE = { timeout: 2000 };
const CANNOT_CONNECT = "No se puede conectar con la planta.";

const newNumber = (start: string) => `${start}-${randomUUID().slice(0, 8)}`;
const status = (page: Page) => page.getByRole("status");
const updateButton = (page: Page) =>
  page.getByRole("button", { name: /Actualizar|Reintentar|Update|Try again/ });
const nextLink = (page: Page) =>
  page.getByRole("link", { name: /Siguientes|Next/ });
const cut = (route: Route) => route.abort();
const hang = () => {
  // Nobody answers this request.
};

/** The rows of the table or the cards: whichever of the two is seen. */
function vehicles(page: Page): Locator {
  const main = page.getByRole("main");
  const rows = main.getByRole("row").filter({ has: page.locator("td") });
  return main.getByRole("listitem").or(rows);
}

/** Leave a stopped vehicle, the newest, and one that is not. Returns how they are read. */
async function createTwo(request: APIRequestContext): Promise<string[]> {
  const moving = newNumber("VH");
  const stopped = newNumber("VH");
  await createVehicle(request, moving);
  await openDefect(request, await createVehicle(request, stopped));
  return [
    `${stopped}Modelo APlanificadoParado`,
    `${moving}Modelo APlanificado`,
  ];
}

/** An error of the API, with texts that a person must never see. */
function problem(code: string, httpStatus = 500) {
  return {
    status: httpStatus,
    contentType: "application/problem+json",
    json: {
      type: "https://example.com",
      code,
      title: "Title for developers",
      status: httpStatus,
      detail: "Detail for developers",
      request_id: "0123456789abcdef0123456789abcdef",
    },
  };
}

async function expectAccessible(page: Page) {
  const { violations, incomplete } = await new AxeBuilder({ page }).analyze();
  // axe leaves invisible text here, and not in `violations`.
  const contrast = incomplete.filter(({ id }) => id === "color-contrast");
  expect([...violations, ...contrast]).toEqual([]);
}

/** Nothing moves sideways, and what is pressed is large enough for a glove. */
async function expectToFit(page: Page) {
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 800 });
    const contentWidth = await page.evaluate(
      () => document.documentElement.scrollWidth,
    );
    expect(contentWidth).toBe(width);
    // The frame of the table hides what does not fit, so the page would not grow.
    const cutCells = await page
      .getByRole("main")
      .locator("th:visible, td:visible")
      .evaluateAll((cells) =>
        cells
          .filter(({ scrollWidth, clientWidth }) => scrollWidth > clientWidth)
          .map(({ textContent }) => textContent),
      );
    expect(cutCells).toEqual([]);
    const sides = await page
      .getByRole("main")
      .locator("a:visible, button:visible")
      .evaluateAll((targets) =>
        targets.flatMap((target) => {
          const { width: across, height } = target.getBoundingClientRect();
          return [across, height];
        }),
      );
    expect(Math.min(...sides)).toBeGreaterThanOrEqual(48);
  }
}

test("the list shows number, model and place, the newest first", async ({
  page,
  request,
}) => {
  const older = newNumber("VH");
  const newer = newNumber("VH");
  const stopped = await createVehicle(request, older, "Modelo B");
  await moveVehicle(request, stopped, ["in_assembly 1", "in_assembly 2"]);
  await openDefect(request, stopped);
  await createVehicle(request, newer, "Modelo A");
  await page.goto("/vehicles");

  const first = vehicles(page).nth(0);
  await expect(first).toHaveText(`${newer}Modelo APlanificado`);
  await expect(first.locator("svg")).toHaveCount(0);
  const second = vehicles(page).nth(1);
  await expect(second).toHaveText(
    `${older}Modelo BEn montaje, estación 2Parado`,
  );
  // The symbol, so that the colour is not the only sign.
  await expect(second.locator("svg")).toBeVisible();
});

test("each status is said in words, and only assembly has a station", async ({
  page,
  request,
}) => {
  const line = [1, 2, 3, 4, 5].map((station) => `in_assembly ${station}`);
  const released = [...line, "in_testing", "in_inspection", "released"];
  const routes = [
    { places: [], es: "Planificado", en: "Planned" },
    {
      places: ["in_assembly 1"],
      es: "En montaje, estación 1",
      en: "In assembly, station 1",
    },
    { places: [...line, "in_testing"], es: "En banco", en: "In testing" },
    {
      places: [...line, "in_testing", "in_inspection"],
      es: "En calidad",
      en: "In inspection",
    },
    { places: released, es: "Liberado", en: "Released" },
    {
      places: [...released, "ready_for_sale"],
      es: "Listo para venta",
      en: "Ready for sale",
    },
    {
      places: ["in_assembly 1", "in_rework"],
      es: "En reproceso",
      en: "In rework",
    },
    { places: [...released, "on_hold"], es: "Retenido", en: "On hold" },
    {
      places: ["in_assembly 1", "in_rework", "scrapped"],
      es: "Baja",
      en: "Scrapped",
    },
  ];
  const moves: Promise<void>[] = [];
  // The newest is the first of the list.
  for (const { places } of routes.toReversed()) {
    const vehicle = await createVehicle(request, newNumber("VH"));
    moves.push(moveVehicle(request, vehicle, places));
  }
  await Promise.all(moves);
  await page.goto("/vehicles");

  for (const [position, { es }] of routes.entries()) {
    const place = vehicles(page).nth(position).getByRole("cell").last();
    await expect(place).toHaveText(es);
  }
  await page.getByRole("button", { name: "English" }).click();
  for (const [position, { en }] of routes.entries()) {
    const place = vehicles(page).nth(position).getByRole("cell").last();
    await expect(place).toHaveText(en);
  }
  // The data of the plant is not translated.
  await expect(vehicles(page).first()).toContainText("Modelo A");
});

test("the filter lives in the address and says which one is chosen", async ({
  page,
  request,
}) => {
  const stopped = newNumber("VH");
  const moving = newNumber("VH");
  await openDefect(request, await createVehicle(request, stopped));
  await createVehicle(request, moving);
  await page.goto("/vehicles");
  const filter = page.getByRole("navigation", { name: "Filtrar vehículos" });
  const all = filter.getByRole("link", { name: "Todos" });
  const onlyStopped = filter.getByRole("link", { name: "Parados" });
  await expect(all).toHaveAttribute("aria-current", "page");
  await expect(onlyStopped).not.toHaveAttribute("aria-current");
  await expect(vehicles(page).first()).toContainText(moving);

  await onlyStopped.click();
  await expect(page).toHaveURL("/vehicles?stopped=true");
  await expect(vehicles(page).first()).toContainText(stopped);
  await expect(page.getByText(moving)).toHaveCount(0);

  await page.reload();
  await expect(vehicles(page).first()).toContainText(stopped);
  await expect(onlyStopped).toHaveAttribute("aria-current", "page");
  await expect(all).not.toHaveAttribute("aria-current");

  await page.goBack();
  await expect(page).toHaveURL("/vehicles");
  await expect(vehicles(page).first()).toContainText(moving);
});

test("there is no next page when the API gives none", async ({
  page,
  request,
}) => {
  await createVehicle(request, newNumber("VH"));
  // `id` 1 is the only vehicle older than 2.
  await page.goto("/vehicles?before=2");

  await expect(vehicles(page)).toHaveCount(1);
  await expect(nextLink(page)).toHaveCount(0);
});

test("changing the filter starts again from the newest", async ({ page }) => {
  await page.goto("/vehicles?before=40");
  await page.getByRole("link", { name: "Parados" }).click();
  await expect(page).toHaveURL("/vehicles?stopped=true");

  await page.goto("/vehicles?stopped=true&before=40");
  await page.getByRole("link", { name: "Todos" }).click();
  await expect(page).toHaveURL("/vehicles");
});

for (const width of [320, 1280]) {
  test(`the whole journey at ${width} px`, async ({ page, request }) => {
    const start = newNumber("VH");
    const stopped = await createVehicle(request, `${start}-01`);
    await openDefect(request, stopped);
    for (let position = 2; position <= 51; position += 1) {
      const number = `${start}-${String(position).padStart(2, "0")}`;
      await createVehicle(request, number);
    }
    await page.setViewportSize({ width, height: 800 });

    await page.goto("/");
    await expect(vehicles(page)).toHaveCount(50);
    await expect(vehicles(page).first()).toContainText(`${start}-51`);
    await expect(vehicles(page).last()).toContainText(`${start}-02`);

    await page.getByRole("link", { name: "Parados" }).click();
    await expect(vehicles(page).first()).toContainText(`${start}-01`);
    await expect(vehicles(page).first()).toContainText("Parado");
    await expect(page.getByText(`${start}-51`)).toHaveCount(0);

    await page.getByRole("link", { name: "Todos" }).click();
    await expect(vehicles(page).first()).toContainText(`${start}-51`);
    // With the keyboard: the link goes away and the focus must not go with it.
    await nextLink(page).focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/vehicles\?before=\d+$/);
    await expect(vehicles(page).first()).toContainText(`${start}-01`);
    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading).toBeFocused();
    await expect(heading).toBeInViewport();

    await page.goBack();
    await expect(page).toHaveURL("/vehicles");
    await expect(vehicles(page).first()).toContainText(`${start}-51`);
    await expect(heading).toBeFocused();
  });
}

test("the age of the data is the time of the last good answer", async ({
  page,
  request,
}) => {
  await page.clock.install({ time: AT_10_42 });
  await page.goto("/vehicles");
  await expect(status(page)).toHaveText("Datos de las 10:42");
  await page.getByRole("button", { name: "English" }).click();
  await expect(status(page)).toHaveText(/^Data from 10:42\sAM$/);
  await page.getByRole("button", { name: "Español" }).click();

  const newer = newNumber("VH");
  await createVehicle(request, newer);
  await page.clock.fastForward("03:00");
  await expect(status(page)).toHaveText("Datos de las 10:42");
  await expect(page.getByText(newer)).toHaveCount(0);

  await updateButton(page).click();
  await expect(vehicles(page).first()).toContainText(newer);
  await expect(status(page)).toHaveText("Datos de las 10:45");
});

test("the result of updating is announced also in the same minute", async ({
  page,
  request,
}) => {
  await page.clock.install({ time: AT_10_42 });
  await page.goto("/vehicles");
  await expect(status(page)).toHaveText("Datos de las 10:42");
  const held: Route[] = [];
  await page.route(LIST, (route) => {
    held.push(route);
  });

  await updateButton(page).focus();
  await page.keyboard.press("Enter");
  await expect(status(page)).toHaveText("Datos de las 10:42. Actualizando…");
  await expect.poll(() => held.length).toBe(1);
  const newer = newNumber("VH");
  await createVehicle(request, newer);
  await Promise.all(held.map((route) => route.continue()));

  await expect(vehicles(page).first()).toContainText(newer);
  await expect(status(page)).toHaveText("Datos de las 10:42");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(updateButton(page)).toBeFocused();
});

test("while it loads, it says so", async ({ page }) => {
  await page.route(LIST, hang);
  await page.goto("/vehicles");

  await expect(status(page)).toHaveText("Cargando vehículos…");
  await expect(vehicles(page)).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("without vehicles, it says why", async ({ page }) => {
  await page.route(LIST, (route) =>
    route.fulfill({ json: { items: [], next: null } }),
  );
  await page.goto("/vehicles");
  await expect(page.getByText("Todavía no hay vehículos")).toBeVisible();
  await expect(vehicles(page)).toHaveCount(0);

  await page.getByRole("link", { name: "Parados" }).click();
  await expect(page.getByText("Ningún vehículo parado")).toBeVisible();
  await expect(page.getByText("Todavía no hay vehículos")).toHaveCount(0);
});

test("an empty page after the first does not say that the plant is empty", async ({
  page,
  request,
}) => {
  await openDefect(request, await createVehicle(request, newNumber("VH")));
  // No vehicle is older than the first one.
  await page.goto("/vehicles?before=1");
  const main = page.getByRole("main");
  await expect(main.getByText("No hay más vehículos")).toBeVisible();
  await expect(main.getByText("Todavía no hay vehículos")).toHaveCount(0);
  await page.getByRole("button", { name: "English" }).click();
  await expect(main.getByText("No more vehicles")).toBeVisible();

  await page.goto("/vehicles?stopped=true&before=1");
  await expect(main.getByText("No more stopped vehicles")).toBeVisible();
  await page.getByRole("button", { name: "Español" }).click();
  await expect(main.getByText("No hay más vehículos parados")).toBeVisible();
  await expect(main.getByText("Ningún vehículo parado")).toHaveCount(0);
});

test("the next page keeps the filter", async ({ page, request }) => {
  const moving = newNumber("VH");
  await createVehicle(request, moving);
  const start = newNumber("VH");
  const defects: Promise<void>[] = [];
  for (let position = 1; position <= 51; position += 1) {
    const number = `${start}-${String(position).padStart(2, "0")}`;
    defects.push(openDefect(request, await createVehicle(request, number)));
  }
  await Promise.all(defects);
  await page.goto("/vehicles?stopped=true");
  await expect(vehicles(page)).toHaveCount(50);
  await expect(vehicles(page).last()).toContainText(`${start}-02`);

  await nextLink(page).click();
  await expect(page).toHaveURL(/\?stopped=true&before=\d+$/);
  await expect(vehicles(page).first()).toContainText(`${start}-01`);
  await expect(page.getByText(moving)).toHaveCount(0);

  await page.goBack();
  await expect(page).toHaveURL("/vehicles?stopped=true");
  await expect(vehicles(page).first()).toContainText(`${start}-51`);
  await expect(vehicles(page)).toHaveCount(50);
});

test("an error with nothing to show can be tried again", async ({
  page,
  request,
}) => {
  await createVehicle(request, newNumber("VH"));
  await page.route(LIST, (route) =>
    route.fulfill(problem("service_unavailable", 503)),
  );
  await page.goto("/vehicles");
  await expect(page.getByRole("alert")).toHaveText(
    "La planta no responde ahora. Espera un momento y vuelve a intentarlo.",
  );
  await expect(page.getByText(/for developers/)).toHaveCount(0);
  await expect(vehicles(page)).toHaveCount(0);

  await page.unroute(LIST);
  const retry = page.getByRole("button", { name: "Reintentar" });
  await retry.focus();
  await page.keyboard.press("Enter");
  await expect(vehicles(page).first()).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  // The same button, now with its other name, keeps the focus.
  await expect(page.getByRole("button", { name: "Actualizar" })).toBeFocused();
});

test("without an answer, it says that it cannot connect", async ({ page }) => {
  await page.route(LIST, cut);
  await page.goto("/vehicles");

  await expect(page.getByRole("alert")).toHaveText(CANNOT_CONNECT);
  await expect(page.getByRole("button", { name: "Reintentar" })).toBeVisible();
});

test("an error with earlier data leaves them, with their time and the reason", async ({
  page,
  request,
}) => {
  const number = newNumber("VH");
  await createVehicle(request, number);
  await page.clock.install({ time: AT_10_42 });
  await page.goto("/vehicles");
  await expect(vehicles(page).first()).toContainText(number);

  await page.clock.fastForward("03:00");
  await page.route(LIST, cut);
  await updateButton(page).focus();
  await page.keyboard.press("Enter");
  const notice = page.getByRole("alert");
  await expect(notice).toHaveText(
    "No se han podido actualizar los datos. No se puede conectar con la planta.",
  );
  await expect(status(page)).toHaveText("Datos de las 10:42");
  await expect(vehicles(page).first()).toContainText(number);
  await expect(updateButton(page)).toBeFocused();

  // The same failure again is another notice: it is announced again.
  const before = await notice.elementHandle();
  await page.keyboard.press("Enter");
  await expect
    .poll(() => before?.evaluate((element) => element.isConnected))
    .toBe(false);
  await expect(notice).toBeVisible();

  await page.unroute(LIST);
  await page.keyboard.press("Enter");
  await expect(status(page)).toHaveText("Datos de las 10:45");
  await expect(notice).toHaveCount(0);
});

test("a request that hangs ends after 5 seconds, without trying again", async ({
  page,
}) => {
  let requests = 0;
  await page.route(LIST, () => {
    requests += 1;
  });
  await page.clock.install({ time: AT_10_42 });
  await page.goto("/vehicles");
  await expect(status(page)).toHaveText("Cargando vehículos…");

  await page.clock.fastForward(4000);
  await expect(status(page)).toHaveText("Cargando vehículos…");
  await page.clock.fastForward(1000);
  await expect(page.getByRole("alert")).toHaveText(CANNOT_CONNECT, AT_ONCE);

  await page.clock.fastForward("10:00");
  await expect(page.getByRole("alert")).toHaveText(CANNOT_CONNECT);
  expect(requests).toBe(1);
});

test("asking again does not give more time to a request that hangs", async ({
  page,
}) => {
  await page.clock.install({ time: AT_10_42 });
  await page.goto("/vehicles");
  await expect(status(page)).toHaveText("Datos de las 10:42");
  await page.route(LIST, hang);
  await updateButton(page).click();
  await expect(status(page)).toHaveText("Datos de las 10:42. Actualizando…");

  await page.clock.fastForward(4000);
  await updateButton(page).click();
  await page.clock.fastForward(1000);

  await expect(page.getByRole("alert")).toContainText(CANNOT_CONNECT, AT_ONCE);
  await expect(status(page)).toHaveText("Datos de las 10:42");
});

/** The answer starts and never ends. Returns once the browser has its start. */
async function openHalfAnswer(page: Page) {
  const half = createServer((_, answer) => {
    answer.writeHead(200, {
      "Content-Type": "application/json",
      "Access-Control-Allow-Origin": "*", // WebKit notices the other port.
    });
    answer.write('{"items": [');
  }).listen(0, "127.0.0.1");
  // It does not keep the tests waiting for it at the end.
  half.unref();
  await once(half, "listening");
  const address = half.address();
  const port = typeof address === "object" ? address?.port : undefined;
  await page.route(LIST, (route) =>
    route.continue({ url: `http://127.0.0.1:${port}/api/vehicles` }),
  );
  await page.clock.install({ time: AT_10_42 });
  const started = page.waitForEvent("response", (answer) =>
    answer.url().includes("/api/vehicles"),
  );
  await page.goto("/vehicles");
  await started;
  await expect(status(page)).toHaveText("Cargando vehículos…");
}

test("an answer that stops half way is no answer either", async ({ page }) => {
  await openHalfAnswer(page);

  await page.clock.fastForward(5000);

  await expect(page.getByRole("alert")).toHaveText(CANNOT_CONNECT);
});

test("the limit arrives also after the browser frees memory", async ({
  page,
}) => {
  await openHalfAnswer(page);

  await page.requestGC();
  await page.clock.fastForward(5000);

  await expect(page.getByRole("alert")).toHaveText(CANNOT_CONNECT, AT_ONCE);
});

test("without a network the failure is seen at once", async ({
  page,
  context,
}) => {
  await page.goto("/vehicles");
  await expect(status(page)).toHaveText(/^Datos de las/);

  await context.setOffline(true);
  await updateButton(page).click();

  await expect(page.getByRole("alert")).toContainText(CANNOT_CONNECT);
});

const FAILURES = [
  {
    name: "internal_error",
    answer: problem("internal_error"),
    es: "Algo ha fallado en la planta. Si avisas, da este número: 0123456789abcdef0123456789abcdef",
    en: "Something has failed in the plant. If you report it, give this number: 0123456789abcdef0123456789abcdef",
  },
  {
    name: "an unknown code",
    answer: problem("toString"),
    es: "Ha ocurrido un error inesperado. Si avisas, da este número: 0123456789abcdef0123456789abcdef",
    en: "An unexpected error has happened. If you report it, give this number: 0123456789abcdef0123456789abcdef",
  },
  {
    name: "an error that is not of the API",
    answer: { status: 502, contentType: "text/html", body: "<h1>Bad</h1>" },
    es: "Ha ocurrido un error inesperado.",
    en: "An unexpected error has happened.",
  },
  {
    name: "an empty error",
    answer: { status: 500, body: "" },
    es: "Ha ocurrido un error inesperado.",
    en: "An unexpected error has happened.",
  },
  {
    name: "an answer that is not JSON",
    answer: { status: 200, contentType: "text/html", body: "<h1>Hi</h1>" },
    es: "Ha ocurrido un error inesperado.",
    en: "An unexpected error has happened.",
  },
];

for (const { name, answer, es, en } of FAILURES) {
  test(`the text of ${name}`, async ({ page }) => {
    await page.route(LIST, (route) => route.fulfill(answer));
    await page.goto("/vehicles");

    await expect(page.getByRole("alert")).toHaveText(es);
    await page.getByRole("button", { name: "English" }).click();
    await expect(page.getByRole("alert")).toHaveText(en);
  });
}

const STATES = [
  {
    name: "with vehicles",
    answer: (route: Route) => route.continue(),
    es: "Datos de las",
    en: "Data from",
  },
  {
    name: "loading",
    answer: hang,
    es: "Cargando vehículos…",
    en: "Loading vehicles…",
  },
  {
    name: "empty",
    answer: (route: Route) =>
      route.fulfill({ json: { items: [], next: null } }),
    es: "Todavía no hay vehículos",
    en: "There are no vehicles yet",
  },
  {
    name: "with an error",
    answer: (route: Route) => route.fulfill(problem("internal_error")),
    es: "Algo ha fallado en la planta. Si avisas, da este número: 0123456789abcdef0123456789abcdef",
    en: "Something has failed in the plant. If you report it, give this number: 0123456789abcdef0123456789abcdef",
  },
];

for (const { name, answer, es, en } of STATES) {
  for (const { language, text } of [
    { language: "Español", text: es },
    { language: "English", text: en },
  ]) {
    test(`the screen ${name} is accessible and fits in ${language}`, async ({
      page,
      request,
    }) => {
      await createTwo(request);
      // The limit of 5 seconds never arrives: on a slow computer, axe would look at the error
      // and not at the loading. The clock cannot stop, because axe needs it.
      await page.addInitScript(() => {
        AbortSignal.timeout = () => new AbortController().signal;
      });
      await page.route(LIST, answer);
      await page.goto("/vehicles");
      await page.getByRole("button", { name: language }).click();
      await expect(page.getByText(text)).toBeVisible();

      await expectToFit(page);
      await expectAccessible(page);
    });
  }
}

for (const width of [320, 1280]) {
  test(`old data are accessible at ${width} px`, async ({ page, request }) => {
    await createTwo(request);
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/vehicles");
    await expect(vehicles(page).first()).toBeVisible();
    await page.route(LIST, cut);
    await updateButton(page).click();
    await expect(page.getByRole("alert")).toContainText(CANNOT_CONNECT);
    await expectAccessible(page);

    await page.getByRole("button", { name: "English" }).click();
    await expect(page.getByRole("alert")).toContainText("Cannot connect");
    await expectAccessible(page);
  });
}

test("the longest vehicle fits, also with old data", async ({
  page,
  request,
}) => {
  // 100 characters each, the most that the API accepts, and the widest letters.
  const number = newNumber("W".repeat(91));
  const model = "M".repeat(100);
  const vehicle = await createVehicle(request, number, model);
  await moveVehicle(request, vehicle, ["in_assembly 1"]);
  await openDefect(request, vehicle);
  await page.goto("/vehicles");
  const first = vehicles(page).first();
  await expect(first).toHaveText(
    `${number}${model}En montaje, estación 1Parado`,
  );
  await expectToFit(page);
  await page.getByRole("button", { name: "English" }).click();
  await expect(first).toHaveText(
    `${number}${model}In assembly, station 1Stopped`,
  );
  await expectToFit(page);

  await page.route(LIST, cut);
  await updateButton(page).click();
  await expect(page.getByRole("alert")).toHaveText(
    "The data could not be updated. Cannot connect to the plant.",
  );
  await expectToFit(page);
});

test("there is a table when it fits, and cards with the same data when not", async ({
  page,
  request,
}) => {
  const [stopped = "", moving = ""] = await createTwo(request);
  await page.goto("/vehicles");
  const table = page.getByRole("table");
  const cards = page.getByRole("main").getByRole("listitem");

  for (const width of [768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(table).toBeVisible();
    await expect(cards).toHaveCount(0);
    await expect(vehicles(page).nth(0)).toHaveText(stopped);
    await expect(vehicles(page).nth(1)).toHaveText(moving);
  }
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 800 });
    await expect(table).toHaveCount(0);
    await expect(cards.nth(0)).toHaveText(stopped);
    await expect(cards.nth(1)).toHaveText(moving);
  }
});

test("the keyboard goes through the whole screen in order", async ({
  page,
  request,
  browserName,
}) => {
  // Three pages, so that the second one also has a link to the next.
  for (let position = 1; position <= 101; position += 1) {
    await createVehicle(request, newNumber("VH"));
  }
  await page.goto("/vehicles");
  await expect(nextLink(page)).toBeVisible();
  // WebKit only stops at the links with Option.
  const tab = browserName === "webkit" ? "Alt+Tab" : "Tab";
  await page.getByRole("heading", { level: 1 }).focus();

  for (const name of ["Todos", "Parados", "Actualizar", "Siguientes"]) {
    await page.keyboard.press(tab);
    await expect(page.locator(":focus")).toHaveText(name);
  }
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\?before=\d+$/);
  await expect(nextLink(page)).toBeVisible();

  // The second time the page is already known: the focus goes to its start all the same.
  await page.goBack();
  await expect(page).toHaveURL("/vehicles");
  await nextLink(page).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\?before=\d+$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
});

const IGNORED = ["stopped=maybe&before=yes", "stopped=1&before=1.5"];

for (const search of IGNORED) {
  test(`the address with ${search} shows every vehicle`, async ({
    page,
    request,
  }) => {
    const number = newNumber("VH");
    await createVehicle(request, number);
    await page.goto(`/vehicles?${search}`);

    await expect(vehicles(page).first()).toContainText(number);
    const all = page.getByRole("link", { name: "Todos" });
    await expect(all).toHaveAttribute("aria-current", "page");
  });
}

for (const before of ["0", "-1", "9007199254740993", "1e21"]) {
  test(`a page outside the limits, ${before}, shows the error of the API`, async ({
    page,
  }) => {
    await page.goto(`/vehicles?before=${before}`);

    await expect(page.getByRole("alert")).toHaveText(
      "Algo de lo que has pedido no es válido. Revisa la dirección o los datos.",
    );
    await page.getByRole("link", { name: "Todos" }).click();
    await expect(page.getByRole("alert")).toHaveCount(0);
  });
}

import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page, test } from "@playwright/test";

const WIDTHS = [320, 390, 768, 1280];
const SCREENS = [
  { path: "/vehicles", es: "Vehículos", en: "Vehicles" },
  { path: "/monitor", es: "Monitor de la línea", en: "Line monitor" },
  {
    path: "/nothing",
    es: "Esta página no existe",
    en: "This page does not exist",
  },
];

async function expectReadable(page: Page) {
  const contentWidth = await page.evaluate(
    () => document.documentElement.scrollWidth,
  );
  expect(contentWidth).toBe(page.viewportSize()?.width);

  const { violations, incomplete } = await new AxeBuilder({ page }).analyze();
  // axe leaves invisible text here, and not in `violations`.
  const contrast = incomplete.filter(({ id }) => id === "color-contrast");
  expect([...violations, ...contrast]).toEqual([]);
}

async function expectLargeEnoughForAGlove(target: Locator) {
  const box = await target.boundingBox();
  expect(box?.width).toBeGreaterThanOrEqual(48);
  expect(box?.height).toBeGreaterThanOrEqual(48);
}

for (const { path, es, en } of SCREENS) {
  for (const width of WIDTHS) {
    test(`${path} is readable and accessible at ${width} px`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.goto(path);

      await expect(page).toHaveTitle(`${es} · Planta de vehículos`);
      const heading = page.getByRole("heading", { level: 1 });
      await expect(heading).toHaveText(es);
      await expectReadable(page);

      await page.getByRole("button", { name: "English" }).click();
      await expect(page).toHaveTitle(`${en} · Vehicle plant`);
      await expect(heading).toHaveText(en);
      await expectReadable(page);
    });
  }
}

test("the first address goes to the vehicles", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveURL("/vehicles");
});

test("the web receives an error from a wrong address of the API", async ({
  request,
}) => {
  const answer = await request.get("/api/nothing");

  expect(answer.status()).toBe(404);
  expect(await answer.json()).toMatchObject({ code: "not_found" });
});

test("the language is Spanish until the person changes it, and is remembered", async ({
  page,
}) => {
  await page.goto("/vehicles");
  const html = page.locator("html");
  await expect(html).toHaveAttribute("lang", "es");
  const spanish = page.getByRole("button", { name: "Español" });
  await expect(spanish).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "English" }).click();
  await expect(html).toHaveAttribute("lang", "en");
  await expect(spanish).toHaveAttribute("aria-pressed", "false");

  await page.reload();
  await expect(html).toHaveAttribute("lang", "en");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Vehicles");
});

test("without permission to keep data, the web works and changes the language", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new DOMException("Forbidden", "SecurityError");
      },
    });
  });
  await page.goto("/vehicles");
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toHaveText("Vehículos");

  await page.getByRole("button", { name: "English" }).click();
  await expect(heading).toHaveText("Vehicles");
});

test("a screen that breaks says so, and the others go on working", async ({
  page,
}) => {
  // The text of the vehicles is replaced by a failure while painting.
  await page.route("**/assets/*.js", async (route) => {
    const answer = await route.fetch();
    const script = await answer.text();
    const broken = script.replace(
      /(vehicles\.title.{1,150}?)\w+\([`"]soon[`"]\)/,
      "$1missing.text",
    );
    expect(broken).not.toBe(script);
    await route.fulfill({ response: answer, body: broken });
  });
  await page.goto("/vehicles");
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toHaveText("Esta pantalla ha fallado");
  await expectReadable(page);
  await expectLargeEnoughForAGlove(
    page.getByRole("button", { name: "Recargar" }),
  );

  await page.getByRole("button", { name: "English" }).click();
  await expect(heading).toHaveText("This screen has failed");

  await page.getByRole("link", { name: "Line monitor" }).click();
  await expect(heading).toHaveText("Line monitor");
});

test("changing the screen moves the focus to its heading", async ({ page }) => {
  await page.goto("/vehicles");
  const link = page.getByRole("link", { name: "Monitor de la línea" });
  await expect(link).not.toHaveAttribute("aria-current", "page");

  await link.focus();
  await page.keyboard.press("Enter");

  await expect(page).toHaveURL("/monitor");
  await expect(page).toHaveTitle("Monitor de la línea · Planta de vehículos");
  await expect(link).toHaveAttribute("aria-current", "page");
  const heading = page.getByRole("heading", { name: "Monitor de la línea" });
  await expect(heading).toBeFocused();
});

test("the header is pressed with a glove", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("/vehicles");

  const targets = page.locator("header :is(a, button)");
  await expect(targets).toHaveCount(4);
  for (const target of await targets.all()) {
    await expectLargeEnoughForAGlove(target);
  }
});

test("the keyboard reaches the content without crossing the header", async ({
  page,
  browserName,
}) => {
  await page.goto("/vehicles");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  // Safari only stops at the links with Option.
  await page.keyboard.press(browserName === "webkit" ? "Alt+Tab" : "Tab");

  const skip = page.getByRole("link", { name: "Saltar al contenido" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeInViewport();
  await expectLargeEnoughForAGlove(skip);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();
});

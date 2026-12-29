import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const WIDTHS = [320, 390, 768, 1280];

for (const width of WIDTHS) {
  test(`the page opens and is accessible at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/");

    await expect(page).toHaveTitle("Planta de vehículos");
    await expect(
      page.getByRole("heading", { level: 1, name: "Planta de vehículos" }),
    ).toBeVisible();

    const { violations, incomplete } = await new AxeBuilder({ page }).analyze();
    // axe leaves invisible text here, and not in `violations`.
    const contrast = incomplete.filter(({ id }) => id === "color-contrast");
    expect([...violations, ...contrast]).toEqual([]);
  });
}

test("an address of the web opens directly", async ({ page }) => {
  await page.goto("/monitor");

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("the web receives an error from a wrong address of the API", async ({
  request,
}) => {
  const answer = await request.get("/api/nothing");

  expect(answer.status()).toBe(404);
  expect(await answer.json()).toMatchObject({ code: "not_found" });
});

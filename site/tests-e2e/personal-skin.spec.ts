import { expect, test, type Page } from "@playwright/test";

const article = "/personal/history-talks/sea-peoples/";
const heritagePages = [
  "/personal/", "/personal/china-history/", "/personal/history-talks/", "/personal/spanish/", "/personal/travel/",
  article, `/zh${article}`,
];

const look = (page: Page) => page.evaluate(() => ({
  background: getComputedStyle(document.body).backgroundColor,
  grid: getComputedStyle(document.body).backgroundImage,
  navSize: getComputedStyle(document.querySelector(".nav-links a")!).fontSize,
  brand: document.querySelector(".brand strong")!.textContent,
}));

test("every Personal Interest page shares the heritage look in light and dark", async ({ page }) => {
  for (const [scheme, background] of [["light", "rgb(242, 237, 225)"], ["dark", "rgb(22, 20, 18)"]] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    for (const href of heritagePages) {
      await page.goto(href);
      await expect(page.locator("html"), href).toHaveAttribute("data-skin", "heritage");
      // The same nav size everywhere proves the skin wins whatever the CSS bundle order.
      expect(await look(page), href).toEqual({ background, grid: "none", navSize: "14.08px", brand: "Eng Knowledge" });
      const tags = await page.locator(".tag").evaluateAll((all) => [...new Set(all.map((tag) => getComputedStyle(tag).backgroundColor))]);
      expect(tags.filter((color) => color !== "rgba(0, 0, 0, 0)"), href).toEqual([]);
    }
  }
  await page.getByRole("button", { name: "Toggle color theme" }).click();
  expect((await look(page)).background).toBe("rgb(242, 237, 225)");
});

test("engineering pages keep the workbench look", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "light" });
  for (const href of ["/", "/system-design/", "/field-notes/tcp-connection-costs/"]) {
    await page.goto(href);
    await expect(page.locator("html"), href).not.toHaveAttribute("data-skin");
    expect(await look(page), href).toMatchObject({ background: "rgb(244, 246, 248)", navSize: "11.2px", brand: "ENG//KNOWLEDGE" });
  }
});

test("heritage pages fit a phone, with seals inside their frames", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const href of heritagePages) {
    await page.goto(href);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), href).toBe(true);
  }
  await page.goto("/personal/");
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 844 });
    const brand = await page.locator(".brand").boundingBox();
    const toggle = await page.getByRole("button", { name: "Toggle color theme" }).boundingBox();
    expect(toggle!.y).toBeLessThan(brand!.y + brand!.height);
    const slips = page.locator(".book-slip");
    await expect(slips).toHaveCount(4);
    expect(await slips.evaluateAll((all) => all.every((slip) => {
      const seal = slip.querySelector(".book-seal")!.getBoundingClientRect();
      return seal.bottom <= slip.getBoundingClientRect().bottom - 5 && slip.scrollWidth <= slip.clientWidth;
    }))).toBe(true);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(article);
  const seal = await page.locator(".article-seal").boundingBox();
  const title = await page.getByRole("heading", { level: 1 }).boundingBox();
  expect(seal!.x + seal!.width).toBeLessThan(380);
  expect(seal!.y + seal!.height).toBeLessThanOrEqual(title!.y);
});

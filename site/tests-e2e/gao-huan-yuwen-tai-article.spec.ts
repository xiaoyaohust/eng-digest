import { expect, test } from "@playwright/test";

const column = "/personal/history-talks/";
const article = `${column}gao-huan-and-yuwen-tai/`;
const assets = "/images/personal/gao-huan-yuwen-tai";

test("lists the essay in History Talks and switches to the Chinese edition", async ({ page }) => {
  expect((await page.goto(column))?.status()).toBe(200);
  const card = page.locator(`a.article-card[href="${article}?lang=en"]`);
  await expect(card).toBeVisible();
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Why Gao Huan");
  await page.locator(".lang-toggle-top").getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(`/zh${article}`);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("高欢为何比宇文泰");
});

for (const width of [390, 1280]) {
  test(`renders both editions and their social metadata at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const language of ["en", "zh"] as const) {
      const url = language === "zh" ? `/zh${article}` : article;
      expect((await page.goto(url))?.status()).toBe(200);
      await expect(page.locator("html")).toHaveAttribute("lang", language === "zh" ? "zh-CN" : "en");

      const figures = page.locator(`figure:has(img[src^="${assets}/"][src$="-${language}.svg"])`);
      await expect(figures).toHaveCount(3);
      for (const figure of await figures.all()) {
        const image = figure.locator("img");
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.naturalWidth)).toBe(760);
        await expect(figure.locator("figcaption")).toBeVisible();
        const bounds = await image.boundingBox();
        expect(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width + 1).toBe(true);
      }

      const socialImage = page.locator('meta[property="og:image"]');
      await expect(socialImage).toHaveAttribute("content", `https://systemcraftlab.com${assets}/social-${language}.png`);
      await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
      await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "630");
      const socialResponse = await request.get(`${assets}/social-${language}.png`);
      expect(socialResponse.status()).toBe(200);
      expect(socialResponse.headers()["content-type"]).toContain("image/png");
    }
  });
}

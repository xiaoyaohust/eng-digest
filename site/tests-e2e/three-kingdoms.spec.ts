import { expect, test } from "@playwright/test";

const article = "/personal/history-talks/the-many-ages-of-the-three-kingdoms/";
const assets = "/images/personal/three-kingdoms-text-and-history";
const englishTitle = "The Many Ages of Romance of the Three Kingdoms";
const chineseTitle = "一部《三国演义》，几朝人的地图";

test("the History Talks listing and default article have English metadata and navigation", async ({ page }) => {
  await page.goto("/personal/china-history/");
  await expect(page.getByRole("heading", { name: "Other articles", exact: true })).toHaveCount(0);
  await expect(page.getByRole("link", { name: englishTitle })).toHaveCount(0);

  await page.goto("/personal/history-talks/");
  const card = page.locator("a.article-card").filter({ has: page.getByRole("heading", { name: englishTitle, exact: true }) });
  await expect(card).toHaveAttribute("href", `${article}?lang=en`);
  await expect(card).toContainText(/Fifty two cases trace the older records/);

  await card.click();
  const languages = page.locator(".lang-toggle-top");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(englishTitle);
  await expect(page.locator(".article-description")).toContainText("Fifty two cases");
  await expect(page.locator(".article-toc a").first()).toHaveText("The reach of a province and the site of its seat");
  await languages.getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(new RegExp(`/zh${article}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  await languages.getByRole("button", { name: "EN" }).click();
  await expect(page).toHaveURL(new RegExp(`${article}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(englishTitle);
});

for (const width of [390, 1280]) {
  test(`both languages and their figures fit a ${width}px viewport`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 880 });
    for (const lang of ["en", "zh"] as const) {
      const response = await page.goto(lang === "zh" ? `/zh${article}` : article);
      expect(response?.status()).toBe(200);
      const figures = page.locator(`.prose figure img[src^="${assets}"]`);
      await expect(figures).toHaveCount(5);
      for (const figure of await figures.all()) {
        await figure.scrollIntoViewIfNeeded();
        const fit = await figure.evaluate(async (image: HTMLImageElement) => {
          await image.decode();
          const frame = image.getBoundingClientRect();
          return image.naturalWidth === 960 && image.naturalHeight === 720 &&
            frame.width > 0 && frame.left >= 0 && frame.right <= innerWidth;
        });
        expect(fit).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const og = page.locator('meta[property="og:image"]');
      await expect(og).toHaveAttribute("content", new RegExp(`/share-${lang}\\.png$`));
      await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
      await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "630");
      const assetPath = new URL((await og.getAttribute("content"))!).pathname;
      const image = await request.get(assetPath);
      expect(image.status()).toBe(200);
      expect(image.headers()["content-type"]).toContain("image/png");
    }
  });
}

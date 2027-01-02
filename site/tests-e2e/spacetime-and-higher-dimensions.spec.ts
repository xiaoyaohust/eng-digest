import { expect, test } from "@playwright/test";

const slug = "spacetime-and-higher-dimensions";
const listing = "/personal/history-talks/";
const article = `${listing}${slug}/`;
const assets = `/images/personal/${slug}`;

test("History Talks opens the English essay and links to its Chinese edition", async ({ page }) => {
  await page.goto(listing);
  const link = page.locator(`a.article-card[href="${article}?lang=en"]`);
  await expect(link).toBeVisible();
  await link.click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Spacetime and Higher Dimensions");
  const languages = page.locator(".lang-toggle-top");
  await languages.getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(new RegExp(`/zh${article}$`));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("四维时空与高维空间");
  await languages.getByRole("button", { name: "EN" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Spacetime and Higher Dimensions");
});

for (const width of [390, 1280]) {
  test(`the localized spacetime figures and table render at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 880 });
    for (const lang of ["en", "zh"]) {
      const route = lang === "zh" ? `/zh${article}` : article;
      expect((await page.goto(route))?.status()).toBe(200);

      const tableRegion = page.locator(".prose .table-scroll");
      await expect(tableRegion.getByRole("row")).toHaveCount(6);
      if (width === 390) {
        expect(await tableRegion.evaluate((region) => region.scrollWidth > region.clientWidth)).toBe(true);
      }
      const diagrams = page.locator(`.prose figure img[src^="${assets}/"][src$="-${lang}.svg"]`);
      await expect(diagrams).toHaveCount(3);
      for (const [index, name] of ["lineage", "search", "projection"].entries()) {
        const image = diagrams.nth(index);
        await expect(image).toHaveAttribute("src", `${assets}/${name}-${lang}.svg`);
        await image.scrollIntoViewIfNeeded();
        expect(await image.evaluate(async (element: HTMLImageElement) => {
          await element.decode();
          const frame = element.getBoundingClientRect();
          return element.naturalWidth === 960 && frame.width > 0 && frame.left >= 0 && frame.right <= innerWidth;
        })).toBe(true);
      }
      const photos = page.locator(`.prose figure img[src^="${assets}/"][src$=".webp"]`);
      await expect(photos).toHaveCount(5);
      for (const name of ["hermann-minkowski", "galileo-atomic-clock-maser", "ligo-hanford-observatory", "cern-cms-detector", "tesseract-projection"]) {
        const photo = page.locator(`.prose figure img[src="${assets}/${name}.webp"]`);
        await expect(photo).toHaveCount(1);
        await photo.scrollIntoViewIfNeeded();
        expect(await photo.evaluate(async (element: HTMLImageElement) => {
          await element.decode();
          const frame = element.getBoundingClientRect();
          return element.naturalWidth > 0 && frame.width > 0 && frame.left >= 0 && frame.right <= innerWidth;
        })).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

      const socialPath = `${assets}/share-${lang}.png`;
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${socialPath}`);
      await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
      await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "630");
      const social = await request.get(socialPath);
      expect(social.status()).toBe(200);
      expect(social.headers()["content-type"]).toContain("image/png");
    }
  });
}

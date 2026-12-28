import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const path = `${column}mixed-subsistence-in-neolithic-china/`;
const previous = `${column}domestication-of-pigs-dogs-and-other-animals/`;
const title = "Acorns beside the Rice Fields: How Neolithic Villages Fed Themselves through the Year";
const chineseTitle = "稻田边的橡子：新石器时代的村庄怎样凑齐一年口粮";

test("Section 4 follows the other three essays in the existing English chapter index", async ({ page }) => {
  await page.goto(column);
  const chapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
  const group = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: chapter, exact: true }) });
  await expect(group).toHaveCount(1);
  const cards = group.locator(".card-grid a");
  await expect(cards).toHaveCount(4);
  expect(await cards.evaluateAll(links => links.map(link => new URL((link as HTMLAnchorElement).href).pathname)))
    .toEqual([`${column}millet-farming-in-the-yellow-river-basin/`, `${column}rice-farming-in-the-yangtze-river-basin/`, previous, path]);
  await expect(cards.last()).toHaveAttribute("href", `${path}?lang=en`);
  await expect(cards.last().getByRole("heading")).toHaveText(title);
  await expect(cards.last()).toContainText("An acorn pit and fish bones at Tianluoshan");

  await page.goto(previous);
  await expect(page.getByRole("navigation", { name: "Article navigation" }).locator(`a[href="${path}"]`)).toBeVisible();
  await page.goto(path);
  await expect(page.getByRole("navigation", { name: "Article navigation" }).locator(`a[href="${previous}"]`)).toBeVisible();
});

for (const width of [1280, 390]) {
  test(`each language renders its full article and assets at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const [language, url, heading] of [["en", path, title], ["zh", `/zh${path}`, chineseTitle]]) {
      expect((await page.goto(url))?.status()).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
      const images = page.locator(`.prose figure img[src*="/mixed-subsistence/"][src$="-${language}.svg"]`);
      await expect(images).toHaveCount(5);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth)).toBe(720);
        const frame = await image.boundingBox();
        expect(frame && frame.x >= 0 && frame.x + frame.width <= width + 1).toBe(true);
        await expect(image.locator("..").locator("figcaption span[lang]")).toBeVisible();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const card = await page.locator('meta[property="og:image"]').getAttribute("content");
      expect(card).toMatch(new RegExp(`/mixed-subsistence/social-${language}\\.png$`));
      expect((await request.get(new URL(card!).pathname)).status()).toBe(200);
    }

    await page.goto(`${path}?lang=en`);
    await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
    await expect(page).toHaveURL(`/zh${path}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
    await page.locator("[data-lang-toggle]").last().getByRole("button", { name: "EN" }).click();
    await expect(page).toHaveURL(path);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  });
}

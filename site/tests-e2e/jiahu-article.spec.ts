import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const path = `${column}jiahu-and-early-farming-villages/`;
const previous = `${column}peiligang-cishan-and-xinglongwa-cultures/`;
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const title = "Crane Bone Flutes and Tortoise Shells: Fifteen Hundred Years in the Wetland Village of Jiahu";
const chineseTitle = "鹤骨笛与龟甲：贾湖湿地村庄的一千五百年";

test("Section 2 follows Section 1 in Chapter 6, in English, linked both ways", async ({ page }) => {
  await page.goto(column);
  const group = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: chapter, exact: true }) });
  await expect(group).toHaveCount(1);
  await expect(page.locator(`.personal-topic a[href^="${path}"]`)).toHaveCount(1);
  const cards = group.locator(".card-grid a");
  await expect(cards.nth(0)).toHaveAttribute("href", `${previous}?lang=en`);
  await expect(cards.nth(1)).toHaveAttribute("href", `${path}?lang=en`);
  await expect(cards.nth(1).getByRole("heading")).toHaveText(title);
  await expect(cards.nth(1)).toContainText("A mended crane bone flute");
  await expect(group).not.toContainText(chineseTitle);

  const navigation = page.getByRole("navigation", { name: "Article navigation" });
  await page.goto(previous);
  await expect(navigation.locator(`a[href="${path}"]`)).toBeVisible();
  await page.goto(path);
  await expect(navigation.locator(`a[href="${previous}"]`)).toBeVisible();
});

for (const width of [1280, 390]) {
  test(`each language renders its full article and assets at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const [language, url, heading] of [["en", path, title], ["zh", `/zh${path}`, chineseTitle]]) {
      expect((await page.goto(url))?.status()).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
      await expect(page.locator(".prose")).not.toContainText("**");
      const images = page.locator(`.prose figure img[src*="/jiahu/"][src$="-${language}.svg"]`);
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
      expect(card).toMatch(new RegExp(`/jiahu/social-${language}\\.png$`));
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

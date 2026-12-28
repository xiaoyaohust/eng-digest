import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const path = `${column}peiligang-cishan-and-xinglongwa-cultures/`;
const previous = `${column}farming-population-and-settlement-in-neolithic-china/`;
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const previousChapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
const title = "Grinding Slabs, Deep Pits, and Jade Rings: Three Kinds of Village in North China 8,000 Years Ago";
const chineseTitle = "磨盘、深窖与玉玦：八千年前北方的三种村庄";

test("Chapter 6 opens with Section 1 in English, linked both ways with Chapter 5", async ({ page }) => {
  await page.goto(column);
  const group = (name: string) => page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name, exact: true }) });
  await expect(group(chapter)).toHaveCount(1);
  const card = group(chapter).locator(".card-grid a").first();
  await expect(card).toHaveAttribute("href", `${path}?lang=en`);
  await expect(card.getByRole("heading")).toHaveText(title);
  await expect(card).toContainText("Grinding slabs in Peiligang graves");
  await expect(group(chapter)).not.toContainText(chineseTitle);
  await expect(group(previousChapter).locator(`a[href^="${path}"]`)).toHaveCount(0);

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
      const images = page.locator(`.prose figure img[src*="/peiligang-cishan-xinglongwa/"][src$="-${language}.svg"]`);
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
      expect(card).toMatch(new RegExp(`/peiligang-cishan-xinglongwa/social-${language}\\.png$`));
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

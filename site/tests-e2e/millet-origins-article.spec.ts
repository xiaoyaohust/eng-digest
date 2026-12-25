import { expect, test } from "@playwright/test";

const path = "/personal/china-history/millet-farming-in-the-yellow-river-basin/";
const previous = "/personal/china-history/early-holocene-settlements-and-mobility/";
const chapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
const previousChapter = "Chapter 4: The End of the Ice Age and the Beginnings of Settled Life";
const enTitle = "One Grain of Millet in the Loess: How Wild Grasses Became Crops in the Yellow River Basin";
const zhTitle = "黄土里的一粒黍：黄河流域的野草怎样变成庄稼";

test("Chapter 5 opens with Section 1 in English, linked both ways with Chapter 4", async ({ page }) => {
  await page.goto("/personal/china-history/");
  const section = (name: string) => page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name, exact: true }) });
  const hrefs = await section(chapter).locator(".card-grid a[href]").evaluateAll(links => links.map(link => new URL(link.getAttribute("href") ?? "", location.href).pathname));
  expect(hrefs).toContain(path);
  expect(hrefs).not.toContain(previous);
  await expect(section(chapter)).toContainText(enTitle);
  await expect(section(chapter)).not.toContainText(zhTitle);
  await expect(section(previousChapter).locator(`a[href^="${previous}"]`).first()).toBeVisible();
  await page.goto(previous);
  await expect(page.locator(`a[href^="${path}"]`).first()).toBeVisible();
  await page.goto(path);
  await expect(page.locator(`a[href^="${previous}"]`).first()).toBeVisible();
});

test("the essay opens in English, switches to Chinese, and keeps its figures inside the page", async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [lang, url, title] of [["en", `${path}?lang=en`, enTitle], ["zh", `${path}?lang=zh`, zhTitle]] as const) {
      await page.goto(url);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      const images = page.locator(`.prose figure img[src*="/millet-origins/"][src$="-${lang}.svg"]`);
      await expect(images).toHaveCount(5);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth)).toBe(720);
        const box = await image.boundingBox();
        expect(box && box.x >= 0 && box.x + box.width <= width + 1).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
  }
  await page.goto(path);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(zhTitle);
  await expect(page).toHaveURL(new RegExp(`/zh${path}$`));
  await page.locator("[data-lang-toggle]").last().getByRole("button", { name: "EN" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(enTitle);
});

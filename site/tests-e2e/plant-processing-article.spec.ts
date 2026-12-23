import { expect, test } from "@playwright/test";

const path = "/personal/china-history/plant-resources-and-grain-processing/";
const previous = "/personal/china-history/emergence-of-pottery-and-its-early-uses/";
const chapter = "Chapter 4: The End of the Ice Age and the Beginnings of Settled Life";
const enTitle = "Grinding Stones before the First Fields: Plant Foods and Grain Processing in Prehistoric China";
const zhTitle = "播种之前的石磨盘：中国史前的植物利用与谷物加工";

test("Chapter 4 lists Section 3 in English next to Section 2, linked both ways", async ({ page }) => {
  await page.goto("/personal/china-history/");
  const section = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: chapter, exact: true }) });
  const hrefs = await section.locator(".card-grid a[href]").evaluateAll(links => links.map(link => new URL(link.getAttribute("href") ?? "", location.href).pathname));
  expect([...new Set(hrefs.filter(href => href === path || href === previous))]).toEqual([path, previous]);
  await expect(section).toContainText(enTitle);
  await expect(section).not.toContainText(zhTitle);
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
      const images = page.locator(`.prose figure img[src*="/plant-processing/"][src$="-${lang}.svg"]`);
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

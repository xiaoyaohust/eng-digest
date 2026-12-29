import { expect, test } from "@playwright/test";

const directory = "/personal/spanish/";
const path = directory + "the-five-spanish-vowels-and-clear-pronunciation/";
const previous = directory + "the-spanish-alphabet-and-letter-names/";
const images = "/images/personal/spanish-vowels";
const titles = {
  en: "2.2 The Five Vowels and Clear Pronunciation",
  zh: "2.2 五个元音与清晰发音",
};

test("Spanish Learning lists 2.2 after 2.1 under Chapter 2", async ({ page }) => {
  expect((await page.goto(directory))?.status()).toBe(200);
  const chapter = page.locator(".personal-topic").filter({
    has: page.getByRole("heading", { level: 2, name: "Part 1, Chapter 2: Letters and Basic Pronunciation" }),
  });
  const cards = chapter.getByRole("heading", { level: 3 });
  await expect(cards.nth(0)).toHaveText("2.1 The Alphabet and Letter Names");
  await expect(cards.nth(1)).toHaveText(titles.en);
  await cards.nth(1).click();
  await expect(page).toHaveURL(url => url.pathname === path);

  for (const prefix of ["", "/zh"]) {
    await page.goto(prefix + previous);
    await page.locator(`.prose a[href="${prefix}${path}"]`).click();
    await expect(page).toHaveURL(url => url.pathname === prefix + path);
    await expect(page.locator(`.prose a[href="${prefix}${previous}"]`)).toHaveCount(1);
  }
});

for (const width of [1280, 390]) {
  test(`Spanish vowels switch languages and fit at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    expect((await page.goto(path))?.status()).toBe(200);
    for (const lang of ["en", "zh"] as const) {
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles[lang]);
      await expect(page.locator("html")).toHaveAttribute("lang", lang === "en" ? "en" : "zh-CN");

      const og = `${images}/social-${lang}.png`;
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${og}`);
      expect((await request.get(og)).status()).toBe(200);

      const figures = page.locator(`.prose figure img[src^="${images}/"][src$="-${lang}.svg"]`);
      await expect(figures).toHaveCount(3);
      for (const figure of await figures.all()) {
        await figure.scrollIntoViewIfNeeded();
        await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(720);
        expect(await figure.evaluate((img: HTMLImageElement) => {
          const rect = img.getBoundingClientRect();
          const heightAtWidth = rect.width * img.naturalHeight / img.naturalWidth;
          return rect.left >= 0 && rect.right <= innerWidth + 1 && Math.abs(rect.height - heightAtWidth) < 1;
        })).toBe(true);
      }
      expect(await page.locator(".prose table").evaluateAll(tables => tables.every(table => {
        const region = table.closest(".table-scroll");
        return region && region.getBoundingClientRect().right <= innerWidth + 1;
      }))).toBe(true);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await expect(page.locator(".prose")).not.toContainText(/[*\uFFFD]/);

      const answers = page.locator(".prose details");
      const firstAnswer = answers.getByText(lang === "en" ? "The front vowels" : "前舌的", { exact: false }).first();
      await expect(firstAnswer).toBeHidden();
      await answers.locator("summary").click();
      await expect(firstAnswer).toBeVisible();

      await page.locator("[data-lang-toggle]").first().getByRole("button", { name: lang === "en" ? "CN" : "EN" }).click();
      await expect(page).toHaveURL(url => url.pathname === (lang === "en" ? "/zh" + path : path));
    }
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.en);
  });
}

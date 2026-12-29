import { expect, test } from "@playwright/test";

const directory = "/personal/spanish/";
const path = directory + "the-spanish-alphabet-and-letter-names/";
const previous = directory + "building-a-study-plan-and-learning-portfolio/";
const images = "/images/personal/spanish-alphabet";
const titles = {
  en: "2.1 The Alphabet and Letter Names",
  zh: "2.1 字母表与字母名称",
};

test("Spanish Learning lists chapter 2 with section 2.1 after chapter 1", async ({ page }) => {
  await page.goto(directory);
  const chapters = page.locator(".personal-topic");
  await expect(chapters.locator("h2")).toContainText([
    "Part 1, Chapter 1: Getting to Know Spanish and Planning Your Study",
    "Part 1, Chapter 2: Letters and Basic Pronunciation",
  ]);
  const numbered = (await chapters.getByRole("heading", { level: 3, name: /^\d\.\d / }).allTextContents())
    .map(title => title.trim().split(" ")[0]);
  expect(numbered.slice(0, 5)).toEqual(["1.1", "1.2", "1.3", "1.4", "2.1"]);
  await chapters.getByRole("heading", { level: 3, name: titles.en, exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${path}(?:\\?lang=en)?$`));

  for (const prefix of ["", "/zh"]) {
    await page.goto(prefix + previous);
    await page.locator(`.prose a[href="${prefix}${path}"]`).click();
    await expect(page).toHaveURL(new RegExp(`${prefix}${path}$`));
    await expect(page.locator(`.prose a[href="${prefix}${previous}"]`)).toHaveCount(1);
  }
});

for (const width of [1280, 390]) {
  test(`section 2.1 switches languages and fits both layouts at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(path);
    for (const lang of ["en", "zh"] as const) {
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles[lang]);
      const og = `${images}/social-${lang}.png`;
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${og}`);
      expect((await request.get(og)).status()).toBe(200);

      const figures = page.locator(`.prose figure img[src^="${images}/"][src$="-${lang}.svg"]`);
      await expect(figures).toHaveCount(3);
      for (const figure of await figures.all()) {
        await figure.scrollIntoViewIfNeeded();
        await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(720);
        const box = await figure.boundingBox();
        expect(box && box.x >= 0 && box.x + box.width <= width + 1).toBe(true);
      }
      expect(await page.locator(".prose table").evaluateAll(tables => tables.every(table => {
        const region = table.closest(".table-scroll");
        return region && region.getBoundingClientRect().right <= innerWidth + 1;
      }))).toBe(true);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await expect(page.locator(".prose")).not.toContainText("*");

      const answers = page.locator(".prose details");
      const firstAnswer = answers.getByText(lang === "en" ? "Of the six, only" : "这六个里只有", { exact: false });
      await expect(firstAnswer).toBeHidden();
      await answers.locator("summary").click();
      await expect(firstAnswer).toBeVisible();

      await page.locator("[data-lang-toggle]").first().getByRole("button", { name: lang === "en" ? "CN" : "EN" }).click();
      const next = lang === "en" ? "/zh" + path : path;
      await expect(page).toHaveURL(url => url.pathname === next);
    }
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.en);
  });
}

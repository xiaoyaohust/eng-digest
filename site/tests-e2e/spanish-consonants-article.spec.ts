import { expect, test } from "@playwright/test";

const directory = "/personal/spanish/";
const path = directory + "consonants-and-spelling-correspondences/";
const vowels = directory + "the-five-spanish-vowels-and-clear-pronunciation/";
const images = "/images/personal/spanish-consonants";
const titles = {
  en: "2.3 Consonants and Spelling Correspondences",
  zh: "2.3 辅音与拼写对应规律",
};

test("Spanish Learning lists 2.1 through 2.3 in reading order", async ({ page }) => {
  expect((await page.goto(directory))?.status()).toBe(200);
  const chapter = page.locator(".personal-topic").filter({
    has: page.getByRole("heading", { level: 2, name: "Part 1, Chapter 2: Letters and Basic Pronunciation" }),
  });
  const cards = chapter.getByRole("heading", { level: 3 });
  await expect(cards.nth(0)).toHaveText("2.1 The Alphabet and Letter Names");
  await expect(cards.nth(1)).toHaveText("2.2 The Five Vowels and Clear Pronunciation");
  await expect(cards.nth(2)).toHaveText(titles.en);
  await cards.nth(2).click();
  await expect(page).toHaveURL(url => url.pathname === path);

  for (const prefix of ["", "/zh"]) {
    await page.goto(prefix + vowels);
    await page.locator(`.prose a[href="${prefix}${path}"]`).click();
    await expect(page).toHaveURL(url => url.pathname === prefix + path);
    await expect(page.locator(`.prose a[href="${prefix}${vowels}"]`)).toHaveCount(1);
  }
});

for (const width of [1280, 390]) {
  test(`Spanish consonants switch languages and fit at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    expect((await page.goto(path))?.status()).toBe(200);
    for (const [language, prefix] of [["en", ""], ["zh", "/zh"]] as const) {
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles[language]);
      await expect(page.locator("html")).toHaveAttribute("lang", language === "zh" ? "zh-CN" : "en");
      expect((await request.get(prefix + path)).status()).toBe(200);

      const og = `${images}/social-${language}.png`;
      await expect(page.locator('meta[property="og:image"]'))
        .toHaveAttribute("content", `https://systemcraftlab.com${og}`);
      const png = await request.get(og);
      expect(png.status()).toBe(200);
      const bytes = await png.body();
      expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([1200, 630]);

      const figures = page.locator(`.prose figure img[src^="${images}/"]`);
      await expect(figures).toHaveCount(3);
      for (const figure of await figures.all()) {
        const source = await figure.getAttribute("src");
        expect(source).toMatch(new RegExp(`-${language}\\.svg$`));
        expect((await request.get(source!)).status()).toBe(200);
        await figure.scrollIntoViewIfNeeded();
        await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(720);
        expect(await figure.evaluate((img: HTMLImageElement) => {
          const bounds = img.getBoundingClientRect();
          return bounds.left >= 0 && bounds.right <= innerWidth + 1 &&
            Math.abs(bounds.height - bounds.width * img.naturalHeight / img.naturalWidth) < 1;
        })).toBe(true);
      }

      const tables = page.locator(".prose .table-scroll");
      await expect(tables).toHaveCount(3);
      for (const table of await tables.all()) {
        await expect(table.locator("table")).toHaveCount(1);
        await expect(table.getByRole("heading")).toHaveCount(0);
        expect(await table.evaluate((region, mobile) => {
          region.scrollLeft = region.scrollWidth;
          return region.getBoundingClientRect().right <= innerWidth + 1 && (!mobile || region.scrollLeft > 0);
        }, width === 390)).toBe(true);

        const wrappedIPA = await table.locator("td").evaluateAll(cells => {
          const ipa = /\/[a-zɡθʝʎɲʃˈ]+\/|\[[a-zɡβɣ̞]+\]/g;
          for (const cell of cells) {
            const text = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
            for (let node = text.nextNode(); node; node = text.nextNode()) {
              for (const match of (node.textContent ?? "").matchAll(ipa)) {
                const range = document.createRange();
                const start = match.index ?? 0;
                range.setStart(node, start);
                range.setEnd(node, start + match[0].length);
                if (range.getBoundingClientRect().height > 1.6 * parseFloat(getComputedStyle(cell).fontSize)) {
                  return match[0];
                }
              }
            }
          }
          return null;
        });
        expect(wrappedIPA).toBeNull();
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await expect(page.locator(".prose")).not.toContainText(/[*\uFFFD]/);

      const answers = page.locator(".prose details");
      const listeningScript = answers.locator("h3").filter({ hasText: /script B|音频制作脚本 B/ });
      await expect(listeningScript).toBeHidden();
      await answers.locator("summary").click();
      await expect(listeningScript).toBeVisible();

      await page.locator("[data-lang-toggle]").first().getByRole("button", { name: language === "en" ? "CN" : "EN" }).click();
      await expect(page).toHaveURL(url => url.pathname === (language === "en" ? "/zh" + path : path));
    }
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.en);
  });
}

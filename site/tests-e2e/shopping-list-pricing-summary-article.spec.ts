import { expect, test } from "@playwright/test";

const slug = "shopping-list-pricing-summary";
const article = "/coding/" + slug + "/";
const site = "https://systemcraftlab.com";
const locales = [
  { lang: "en", figureLang: "en", prefix: "", suffix: "", title: "Shopping List Pricing Summary" },
  { lang: "zh-CN", figureLang: "zh", prefix: "/zh", suffix: ".zh-CN", title: "购物清单折后计价汇总" },
];

test("shopping pricing guide is listed, switches language, and serves localized figures and cards", async ({ page, request }) => {
  await page.goto("/coding/?lang=en");
  await page.locator('a.article-card[href="' + article + '?lang=en"]').click();
  const heading = page.getByRole("heading", { level: 1 });
  const toggle = page.locator(".lang-toggle, [data-lang-toggle]").first();
  await expect(heading).toHaveText(locales[0].title);
  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(heading).toHaveText(locales[1].title);
  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(heading).toHaveText(locales[0].title);

  for (const { lang, figureLang, prefix, suffix, title } of locales) {
    await page.goto(prefix + article);
    await expect(heading).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    const alternate = locales.find(locale => locale.lang !== lang)!;
    await expect(page.locator('link[rel="alternate"][hreflang="' + alternate.lang + '"]'))
      .toHaveAttribute("href", site + alternate.prefix + article);

    for (const language of ["java", "python"]) {
      const code = page.locator('.prose pre[data-language="' + language + '"]:visible');
      await expect(code).toHaveCount(1);
      await expect(code).toContainText("ShoppingListPricer");
    }

    const socialPath = "/social/" + slug + suffix + ".png";
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", site + socialPath);
    const response = await request.get(socialPath);
    expect(response.status()).toBe(200);
    const card = await response.body();
    expect([card.readUInt32BE(16), card.readUInt32BE(20)]).toEqual([1200, 630]);

    const figures = page.locator(".prose figure img");
    await expect(figures).toHaveCount(2);
    for (const [index, name] of ["pricing-flow", "construction-chain"].entries()) {
      const figure = figures.nth(index);
      const imagePath = "/images/coding/" + slug + "/" + name + "-" + figureLang + ".svg";
      await expect(figure).toHaveAttribute("src", imagePath);
      await figure.scrollIntoViewIfNeeded();
      await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(600);
      expect((await request.get(imagePath)).status()).toBe(200);
    }

    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), lang + " at " + width).toBe(true);
      for (const figure of await figures.all()) {
        expect(await figure.evaluate((img: HTMLImageElement) => {
          const box = img.getBoundingClientRect();
          const expectedHeight = box.width * img.naturalHeight / img.naturalWidth;
          return box.left >= 0 && box.right <= innerWidth && Math.abs(box.height - expectedHeight) < 1;
        }), lang + " at " + width).toBe(true);
      }
    }
  }
});

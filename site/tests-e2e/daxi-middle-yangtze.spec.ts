import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const article = `${column}daxi-and-the-middle-yangtze/`;
const previous = `${column}hemudu-majiabang-and-the-lower-yangtze/`;
const assets = "/images/personal/daxi-middle-yangtze/";
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const title = "Beneath the Wall, a Paddy Bank: Daxi and the Villages of the Middle Yangtze";
const chineseTitle = "田埂埋在城墙下：大溪文化与长江中游的村庄";

test("lists Section 4 in the existing chapter and connects it to Section 3", async ({ page }) => {
  await page.goto(column);
  const group = page.locator(".personal-topic").filter({
    has: page.getByRole("heading", { name: chapter, exact: true }),
  });
  await expect(group).toHaveCount(1);
  const cards = group.locator(".card-grid a");
  for (const [index, slug] of [
    "peiligang-cishan-and-xinglongwa-cultures",
    "jiahu-and-early-farming-villages",
    "hemudu-majiabang-and-the-lower-yangtze",
    "daxi-and-the-middle-yangtze",
  ].entries()) {
    await expect(cards.nth(index)).toHaveAttribute("href", `${column}${slug}/?lang=en`);
  }
  await expect(cards.nth(3).getByRole("heading")).toHaveText(title);
  await expect(cards.nth(3)).toContainText("An early earthen wall at Chengtoushan covered a rice field.");
  await expect(page.locator(`.personal-topic a[href^="${article}"]`)).toHaveCount(1);

  const languageToggle = page.locator("[data-lang-toggle]").first();
  const navigation = page.getByRole("navigation", { name: "Article navigation" });
  await cards.nth(3).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  await navigation.locator(`a[href="${previous}"]`).click();
  await expect(page).toHaveURL(previous);

  await languageToggle.getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(`/zh${previous}`);
  await navigation.locator(`a[href="${article}"]`).click();
  await expect(page).toHaveURL(`/zh${article}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  await languageToggle.getByRole("button", { name: "EN" }).click();
  await expect(page).toHaveURL(article);
  await navigation.locator(`a[href="${previous}"]`).click();
  await navigation.locator(`a[href="${article}"]`).click();
  await expect(page).toHaveURL(article);
});

for (const width of [1280, 390]) {
  test(`fits five bilingual figures and their captions at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const [lang, route, captionLanguage] of [["en", article, "zh-CN"], ["zh", `/zh${article}`, "en"]]) {
      expect((await page.goto(route))?.status()).toBe(200);
      const figures = page.locator(`.prose figure:has(img[src^="${assets}"])`);
      await expect(figures).toHaveCount(5);
      for (const [index, name] of ["map", "water", "burials", "pottery", "succession"].entries()) {
        const figure = figures.nth(index);
        const image = figure.locator("img");
        await expect(image).toHaveAttribute("src", `${assets}${name}-${lang}.svg`);
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBe(720);
        const bounds = await image.boundingBox();
        expect(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width + 1).toBe(true);
        const caption = figure.locator("figcaption");
        await expect(caption.locator(`span[lang="${captionLanguage}"]`)).toBeVisible();
        expect(await caption.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      const socialImage = await page.locator('meta[property="og:image"]').getAttribute("content");
      expect(new URL(socialImage!).pathname).toBe(`${assets}social-${lang}.png`);
      const og = await request.get(new URL(socialImage!).pathname);
      expect(og.status()).toBe(200);
      const png = await og.body();
      expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
    }
  });
}

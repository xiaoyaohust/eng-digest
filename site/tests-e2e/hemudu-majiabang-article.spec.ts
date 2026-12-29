import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const article = `${column}hemudu-majiabang-and-the-lower-yangtze/`;
const jiahu = `${column}jiahu-and-early-farming-villages/`;
const peiligang = `${column}peiligang-cishan-and-xinglongwa-cultures/`;
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const title = "Timber Posts and Paddy Banks: Hemudu, Majiabang, and the Villages of Hangzhou Bay";
const chineseTitle = "木桩与田埂：河姆渡、马家浜和杭州湾两岸的村庄";

test("uses the existing Chapter 6 and links Section 2 and Section 3", async ({ page }) => {
  await page.goto(column);
  const group = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: chapter, exact: true }) });
  await expect(group).toHaveCount(1);
  await expect(page.locator(`.personal-topic a[href^="${article}"]`)).toHaveCount(1);
  const cards = group.locator(".card-grid a");
  for (const [index, route] of [peiligang, jiahu, article].entries()) {
    await expect(cards.nth(index)).toHaveAttribute("href", `${route}?lang=en`);
  }
  await expect(cards.nth(2).getByRole("heading")).toHaveText(title);
  await expect(cards.nth(2)).toContainText("In the mud at Yuyao");
  await expect(group).not.toContainText(chineseTitle);

  const navigation = page.getByRole("navigation", { name: "Article navigation" });
  await page.goto(jiahu);
  for (const prefix of ["", "/zh"]) {
    if (prefix) {
      await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
      await expect(page).toHaveURL(`${prefix}${jiahu}`);
    }
    await navigation.locator(`a[href="${article}"]`).click();
    await expect(page).toHaveURL(`${prefix}${article}`);
    await navigation.locator(`a[href="${jiahu}"]`).click();
    await expect(page).toHaveURL(`${prefix}${jiahu}`);
  }
});

for (const width of [1280, 390]) {
  test(`shows both languages and their five figures at ${width}px`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const [language, url, heading] of [["en", article, title], ["zh", `/zh${article}`, chineseTitle]]) {
      expect((await page.goto(url))?.status()).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
      const images = page.locator(`.prose figure img[src*="/hemudu-majiabang/"][src$="-${language}.svg"]`);
      await expect(images).toHaveCount(5);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth)).toBe(720);
        const rect = await image.boundingBox();
        expect(rect && rect.x >= 0 && rect.x + rect.width <= width + 1).toBe(true);
        const caption = image.locator("..").locator("figcaption");
        await expect(caption.locator(`span[lang="${language === "en" ? "zh-CN" : "en"}"]`)).toBeVisible();
        expect(await caption.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const card = await page.locator('meta[property="og:image"]').getAttribute("content");
      expect(card).toMatch(new RegExp(`/hemudu-majiabang/social-${language}\\.png$`));
      expect((await request.get(new URL(card!).pathname)).status()).toBe(200);
    }

    await page.goto(`${article}?lang=en`);
    await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
    await expect(page).toHaveURL(`/zh${article}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
    await page.locator("[data-lang-toggle]").last().getByRole("button", { name: "EN" }).click();
    await expect(page).toHaveURL(article);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  });
}

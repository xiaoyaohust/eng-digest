import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const slug = "yangshao-and-the-middle-yellow-river";
const article = `${column}${slug}/`;
const previous = `${column}daxi-and-the-middle-yangtze/`;
const assets = "/images/personal/yangshao-middle-yellow-river/";
const chapter = "Chapter 6: Regional Cultures of the Early and Middle Neolithic";
const title = "Petals Across the Valleys: Yangshao and the Villages of the Middle Yellow River";
const chineseTitle = "花瓣纹越过河谷：仰韶文化与黄河中游的村庄";

const locales = [
  { lang: "en", route: article, captionLanguage: "zh-CN", timeline: "A timeline" },
  { lang: "zh", route: `/zh${article}`, captionLanguage: "en", timeline: "一条时间线" },
];
const plates = [
  { name: "map", height: 810 },
  { name: "village", height: 810 },
  { name: "pottery", height: 840 },
  { name: "edges", height: 810 },
  { name: "succession", height: 830 },
];

test("publishes Section 5 in the existing English chapter and links both language routes", async ({ page }) => {
  expect((await page.goto(column))?.status()).toBe(200);
  const group = page.locator(".personal-topic").filter({
    has: page.getByRole("heading", { name: chapter, exact: true }),
  });
  await expect(group).toHaveCount(1);
  const cards = group.locator(".card-grid > a");
  await expect(cards).toHaveCount(5);
  for (const [index, section] of [
    "peiligang-cishan-and-xinglongwa-cultures",
    "jiahu-and-early-farming-villages",
    "hemudu-majiabang-and-the-lower-yangtze",
    "daxi-and-the-middle-yangtze",
    slug,
  ].entries()) {
    await expect(cards.nth(index)).toHaveAttribute("href", `${column}${section}/?lang=en`);
  }
  await expect(page.locator(`.personal-topic a[href^="${article}"]`)).toHaveCount(1);
  await expect(cards.last().getByRole("heading")).toHaveText(title);
  await expect(cards.last()).toContainText("At Jiangzhai, house doors faced the village plaza.");

  await cards.last().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  await expect(page.locator(".article-description")).toContainText("Miaodigou petal designs reached distant graves.");
  await expect(page.locator(".article-toc").getByRole("link", { name: "A timeline" })).toHaveAttribute("href", "#a-timeline");
  const toggle = page.locator("[data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(`/zh${article}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  const nav = page.getByRole("navigation", { name: "Article navigation" });
  await nav.locator(`a[href="${previous}"]`).click();
  await expect(page).toHaveURL(`/zh${previous}`);
  await nav.locator(`a[href="${article}"]`).click();
  await expect(page).toHaveURL(`/zh${article}`);
  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(page).toHaveURL(article);
  await nav.locator(`a[href="${previous}"]`).click();
  await expect(page).toHaveURL(previous);
  await nav.locator(`a[href="${article}"]`).click();
  await expect(page).toHaveURL(article);
});

for (const width of [1280, 390]) {
  test(`fits the bilingual figures and captions at ${width}px and serves their share cards`, async ({ page, request }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { lang, route, captionLanguage, timeline } of locales) {
      expect((await page.goto(route))?.status()).toBe(200);
      await expect(page.getByRole("heading", { name: timeline, exact: true, level: 2 })).toBeVisible();
      await expect(page.locator(".prose tbody tr")).toHaveCount(12);
      const figures = page.locator(`.prose figure:has(img[src^="${assets}"])`);
      await expect(figures).toHaveCount(plates.length);
      for (const [index, { name, height }] of plates.entries()) {
        const figure = figures.nth(index);
        const image = figure.locator("img");
        await expect(image).toHaveAttribute("src", `${assets}${name}-${lang}.svg`);
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => [element.naturalWidth, element.naturalHeight])).toEqual([720, height]);
        const bounds = await image.boundingBox();
        expect(bounds && bounds.x >= 0 && bounds.x + bounds.width <= width + 1).toBe(true);
        const caption = figure.locator("figcaption");
        await expect(caption.locator(`span[lang="${captionLanguage}"]`)).toBeVisible();
        expect(await caption.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
        const svg = await request.get(`${assets}${name}-${lang}.svg`);
        expect(svg.status()).toBe(200);
        expect(await svg.text()).not.toMatch(/<text\b/);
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

import { expect, test } from "@playwright/test";

const column = "/personal/china-history/";
const first = `${column}millet-farming-in-the-yellow-river-basin/`;
const previous = `${column}rice-farming-in-the-yangtze-river-basin/`;
const path = `${column}domestication-of-pigs-dogs-and-other-animals/`;
const chapter = "Chapter 5: The Origins of Neolithic Agriculture in China";
const enTitle = "Dogs in Pits, Pigs at the Village Edge: How Domestic Animals Entered Early Chinese Life";
const zhTitle = "坑里的狗，村边的猪：中国最早的家畜怎样走进村庄";

test("Chapter 5 lists all three sections in reading order and links Sections 2 and 3", async ({ page }) => {
  await page.goto(column);
  const section = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: chapter, exact: true }) });
  await expect(section).toHaveCount(1);
  const links = section.locator(".card-grid a");
  await expect(links).toHaveCount(3);
  expect(await links.evaluateAll(anchors => anchors.map(a => new URL((a as HTMLAnchorElement).href).pathname)))
    .toEqual([first, previous, path]);
  await expect(links.last()).toContainText(enTitle);
  await expect(links.last()).toContainText("Starting with eleven buried dogs at Jiahu in Henan");
  await expect(links.last()).not.toContainText(zhTitle);

  await page.goto(previous);
  await expect(page.getByRole("navigation", { name: "Article navigation" }).locator(`a[href="${path}"]`)).toBeVisible();
  await page.goto(path);
  await expect(page.getByRole("navigation", { name: "Article navigation" }).locator(`a[href="${previous}"]`)).toBeVisible();
});

test("both languages load five figures within the viewport and provide their own share card", async ({ page, request }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [lang, url, title] of [["en", path, enTitle], ["zh", `/zh${path}`, zhTitle]] as const) {
      const response = await page.goto(url);
      expect(response?.status()).toBe(200);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      const images = page.locator(`.prose figure img[src*="/animal-domestication/"][src$="-${lang}.svg"]`);
      await expect(images).toHaveCount(5);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth)).toBe(720);
        const box = await image.boundingBox();
        expect(box && box.x >= 0 && box.x + box.width <= width + 1).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const shareCard = await page.locator('meta[property="og:image"]').getAttribute("content");
      expect(shareCard).toMatch(new RegExp(`/animal-domestication/social-${lang}\\.png$`));
      const sharePath = new URL(shareCard!).pathname;
      expect((await request.get(sharePath)).status()).toBe(200);
    }
  }

  await page.goto(`${path}?lang=en`);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(new RegExp(`/zh${path}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(zhTitle);
  await page.locator("[data-lang-toggle]").last().getByRole("button", { name: "EN" }).click();
  await expect(page).toHaveURL(new RegExp(`${path}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(enTitle);
});

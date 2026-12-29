import { expect, test } from "@playwright/test";

const origin = "https://systemcraftlab.com";
const enPath = "/field-notes/api-gateways/";
const zhPath = `/zh${enPath}`;
const indexPath = "/field-notes/#field-topic-what-happens-during-a-web-request";
const languages = [
  { path: enPath, lang: "en", suffix: "en", title: "API Gateways in Production", topic: "What Happens During a Web Request",
    png: "/social/api-gateways.png", reading: "Further Reading" },
  { path: zhPath, lang: "zh-CN", suffix: "zh", title: "API 网关的生产实践", topic: "一个 Web 请求究竟经历了什么",
    png: "/social/api-gateways.zh-CN.png", reading: "延伸阅读" },
];

test("API gateway routes, topic breadcrumbs, language switch and share cards", async ({ page, request }) => {
  await page.goto(indexPath);
  const topic = page.locator("#field-topic-what-happens-during-a-web-request");
  await expect(topic.getByRole("heading", { name: languages[0].topic, exact: true })).toBeVisible();
  await expect(topic.getByText(languages[1].topic, { exact: true })).toBeVisible();
  const card = topic.locator(`a.article-card[href^="${enPath}"]`);
  await expect(card).toHaveCount(1);
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[0].title);

  for (const { path, lang, suffix, title, topic, png, reading } of languages) {
    expect((await page.goto(path))?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: topic, exact: true }))
      .toHaveAttribute("href", indexPath);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${origin}${png}`);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", `${origin}${enPath}`);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", `${origin}${zhPath}`);
    await expect(page.getByRole("heading", { name: reading, exact: true }).locator("+ ul a")).toHaveCount(12);

    const svgImages = page.locator(".prose figure img");
    await expect(svgImages).toHaveCount(4);
    for (const img of await svgImages.all()) {
      const src = (await img.getAttribute("src"))!;
      expect(src).toMatch(new RegExp(`-${suffix}\\.svg$`));
      await expect(img.locator("..")).toHaveAttribute("href", src);
      const response = await request.get(src);
      expect(response.status()).toBe(200);
      expect(response.headers()["content-type"]).toContain("image/svg+xml");
    }
    const response = await request.get(png);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
    const image = await response.body();
    expect([image.readUInt32BE(16), image.readUInt32BE(20)]).toEqual([1200, 630]);
  }

  await page.goto(`${enPath}?lang=en`);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${zhPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[1].title);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "EN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${enPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[0].title);
});

for (const width of [360, 390, 1280, 1440]) {
  test(`API gateway figures and tables fit both languages at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { path, suffix } of languages) {
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const figures = page.locator(".prose figure");
      await expect(figures).toHaveCount(4);
      for (const figure of await figures.all()) {
        const img = figure.locator("img");
        await img.scrollIntoViewIfNeeded();
        await expect.poll(() => img.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth === 640)).toBe(true);
        const imageBox = (await img.boundingBox())!;
        const captionBox = (await figure.locator("figcaption").boundingBox())!;
        expect(imageBox.x).toBeGreaterThanOrEqual(0);
        expect(imageBox.x + imageBox.width).toBeLessThanOrEqual(width);
        expect(captionBox.y).toBeGreaterThanOrEqual(imageBox.y + imageBox.height - 1);
        expect(await img.evaluate((node: HTMLImageElement) => {
          const box = node.getBoundingClientRect();
          return Math.abs(box.height / box.width - node.naturalHeight / node.naturalWidth);
        })).toBeLessThan(0.02);
      }
      const tables = page.locator(".prose .table-scroll");
      await expect(tables).toHaveCount(2);
      for (const table of await tables.all()) {
        const bounds = (await table.boundingBox())!;
        expect(bounds.x).toBeGreaterThanOrEqual(0);
        expect(bounds.x + bounds.width).toBeLessThanOrEqual(width);
        expect(await table.evaluate(element => {
          const overflow = element.scrollWidth - element.clientWidth;
          element.scrollLeft = overflow;
          return overflow <= 1 || element.scrollLeft >= overflow - 1;
        })).toBe(true);
      }
      if (process.env.E2E_SCREENSHOTS === "1")
        await page.screenshot({ path: testInfo.outputPath(`api-gateways-${suffix}-${width}.png`), fullPage: true });
    }
  });
}

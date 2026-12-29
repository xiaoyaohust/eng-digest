import { expect, test } from "@playwright/test";

const origin = "https://systemcraftlab.com";
const slug = "web-and-application-servers";
const enPath = `/field-notes/${slug}/`;
const zhPath = `/zh${enPath}`;
const topicId = "field-topic-what-happens-during-a-web-request";
const indexPath = `/field-notes/#${topicId}`;
const languages = [
  { path: enPath, lang: "en", suffix: "en", title: "Web Servers and Application Servers in Production",
    topic: "What Happens During a Web Request", png: `/social/${slug}.png`, reading: "Further Reading" },
  { path: zhPath, lang: "zh-CN", suffix: "zh", title: "Web 服务器与应用服务器的生产实践",
    topic: "一个 Web 请求究竟经历了什么", png: `/social/${slug}.zh-CN.png`, reading: "延伸阅读" },
];

test("web and application server note is indexed and shareable in both languages", async ({ page, request }) => {
  await page.goto(indexPath);
  const cluster = page.locator(`#${topicId}`);
  await expect(cluster.getByRole("heading", { name: languages[0].topic, exact: true })).toBeVisible();
  await expect(cluster.getByText(languages[1].topic, { exact: true })).toBeVisible();
  const card = cluster.locator(`a.article-card[href^="${enPath}"]`);
  await expect(card).toHaveCount(1);
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[0].title);

  for (const { path, lang, suffix, title, topic, png, reading } of languages) {
    expect((await page.goto(path))?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    const breadcrumb = page.getByRole("navigation", { name: "Breadcrumb" }).getByRole("link", { name: topic });
    await expect(breadcrumb).toHaveAttribute("href", indexPath);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${origin}${png}`);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", `${origin}${enPath}`);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", `${origin}${zhPath}`);
    await expect(page.getByRole("heading", { name: reading, exact: true }).locator("+ ul a")).toHaveCount(12);

    const figures = page.locator(".prose figure a");
    await expect(figures).toHaveCount(4);
    for (const figure of await figures.all()) {
      const src = (await figure.getAttribute("href"))!;
      expect(src).toMatch(new RegExp(`-${suffix}\\.svg$`));
      await expect(figure.locator("img")).toHaveAttribute("src", src);
      const response = await request.get(src);
      expect(response.status()).toBe(200);
      expect(response.headers()["content-type"]).toContain("image/svg+xml");
    }

    const response = await request.get(png);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
    const image = await response.body();
    expect([image.readUInt32BE(16), image.readUInt32BE(20)]).toEqual([1200, 630]);

    await breadcrumb.click();
    await expect(page).toHaveURL(new RegExp(`/field-notes/#${topicId}$`));
    await expect(card).toBeVisible();
  }

  await page.goto(`${enPath}?lang=en`);
  const toggle = page.locator("[data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${zhPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[1].title);
  await toggle.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${enPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(languages[0].title);
});

for (const width of [360, 390, 1280, 1440]) {
  test(`web and application server figures and tables fit at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { path, suffix } of languages) {
      await page.goto(path);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);

      const figures = page.locator(".prose figure");
      await expect(figures).toHaveCount(4);
      for (const figure of await figures.all()) {
        const img = figure.locator("img");
        await img.scrollIntoViewIfNeeded();
        await expect.poll(() => img.evaluate((node: HTMLImageElement) => node.complete && node.naturalWidth === 640)).toBe(true);
        const image = (await img.boundingBox())!;
        const caption = (await figure.locator("figcaption").boundingBox())!;
        expect(image.x).toBeGreaterThanOrEqual(0);
        expect(image.x + image.width).toBeLessThanOrEqual(width);
        expect(caption.y).toBeGreaterThanOrEqual(image.y + image.height - 1);
        expect(await img.evaluate((node: HTMLImageElement) =>
          Math.abs(node.clientHeight / node.clientWidth - node.naturalHeight / node.naturalWidth))).toBeLessThan(0.02);
      }

      const tables = page.locator(".prose .table-scroll");
      await expect(tables).toHaveCount(2);
      for (const table of await tables.all()) {
        const box = (await table.boundingBox())!;
        expect(box.x).toBeGreaterThanOrEqual(0);
        expect(box.x + box.width).toBeLessThanOrEqual(width);
        expect(await table.evaluate(node => {
          const max = node.scrollWidth - node.clientWidth;
          node.scrollLeft = max;
          return Math.abs(node.scrollLeft - max) <= 1;
        })).toBe(true);
      }

      if (process.env.E2E_SCREENSHOTS === "1")
        await page.screenshot({ path: testInfo.outputPath(`${slug}-${suffix}-${width}.png`), fullPage: true });
    }
  });
}

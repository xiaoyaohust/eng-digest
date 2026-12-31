import { expect, test } from "@playwright/test";

const path = "/field-notes/caches-in-production/";
const zhPath = `/zh${path}`;
const index = "/field-notes/";
const topicAnchor = "#field-topic-what-happens-during-a-web-request";
const canonical = "https://systemcraftlab.com";
const editions = [
  { route: path, lang: "en", title: "Caches in Production", card: "/social/caches-in-production.png", topic: "What Happens During a Web Request", figureLang: "en" },
  { route: zhPath, lang: "zh-CN", title: "缓存的生产实践", card: "/social/caches-in-production.zh-CN.png", topic: "一个 Web 请求究竟经历了什么", figureLang: "zh" },
];
const stems = ["read-path", "write-paths", "stale-refill", "hot-key"];

test("the cache note is in the existing topic and both editions and all assets resolve", async ({ page, request }) => {
  await page.goto(index);
  const topicLink = page.locator(`.field-cluster-nav a[href="${topicAnchor}"]`);
  await expect(topicLink).toContainText(editions[0].topic);
  await topicLink.click();
  await expect(page).toHaveURL(new RegExp(`${topicAnchor}$`));
  const cluster = page.locator(topicAnchor);
  await expect(cluster).toBeInViewport();
  await expect(cluster.getByRole("heading", { name: editions[0].topic, exact: true })).toBeVisible();
  await expect(cluster.locator('[lang="zh-CN"]')).toHaveText(editions[1].topic);
  const listing = cluster.locator(`a.article-card[href^="${path}"]`);
  await expect(listing).toHaveCount(1);
  await listing.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);

  for (const { route, lang, title, card, topic, figureLang } of editions) {
    const response = await page.goto(route);
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    const breadcrumb = page.getByRole("navigation", { name: "Breadcrumb", exact: true });
    await expect(breadcrumb.getByRole("link", { name: topic, exact: true })).toHaveAttribute("href", `${index}${topicAnchor}`);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", `${canonical}${path}`);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", `${canonical}${zhPath}`);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${canonical}${card}`);
    await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
    await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "627");
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    const figures = page.locator(".prose figure img");
    await expect(figures).toHaveCount(4);
    for (const [index, stem] of stems.entries()) {
      const src = `/images/field-notes/caches-in-production/${stem}-${figureLang}.svg`;
      await expect(figures.nth(index)).toHaveAttribute("src", src);
      const svg = await request.get(src);
      expect(svg.status()).toBe(200);
      expect(svg.headers()["content-type"]).toContain("image/svg+xml");
    }
    const table = page.locator(".prose .cache-table").getByRole("table");
    await expect(table.getByRole("columnheader")).toHaveCount(5);
    await expect(table.getByRole("rowheader")).toHaveCount(4);
    await expect(table.getByRole("cell")).toHaveCount(16);
    await expect(page.locator(".prose .katex-display")).toHaveCount(1);
    const image = await request.get(card);
    expect(image.status()).toBe(200);
    expect(image.headers()["content-type"]).toContain("image/png");
    const png = await image.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 627]);
  }

  const toggle = page.locator("[data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);
  await toggle.getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${zhPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[1].title);
});

for (const width of [360, 390, 1280, 1440]) {
  test(`both cache editions render without clipping at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { route, lang } of editions) {
      await page.goto(route);
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      const figures = page.locator(".prose figure img");
      await expect(figures).toHaveCount(4);
      for (const image of await figures.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBe(640);
        const geometry = await image.evaluate((element: HTMLImageElement) => {
          const box = element.getBoundingClientRect();
          const caption = element.closest("figure")!.querySelector("figcaption")!.getBoundingClientRect();
          return {
            inside: box.left >= 0 && box.right <= innerWidth,
            aspectError: Math.abs(box.height / box.width / (element.naturalHeight / element.naturalWidth) - 1),
            captionFits: caption.top >= box.bottom && caption.right <= innerWidth,
          };
        });
        expect(geometry.inside).toBe(true);
        expect(geometry.aspectError).toBeLessThan(0.02);
        expect(geometry.captionFits).toBe(true);
      }
      const table = page.locator(".prose .cache-table");
      const geometry = await table.evaluate(element => {
        const box = element.getBoundingClientRect();
        const head = element.querySelector("thead")!;
        const cells = getComputedStyle(head).position === "absolute" ? "tbody th, tbody td" : "th, td";
        const cellsFit = [...element.querySelectorAll(cells)].every(cell =>
          cell.scrollWidth <= cell.clientWidth + 1 && cell.getBoundingClientRect().right <= box.right + 1);
        return {
          inside: box.left >= 0 && box.right <= innerWidth,
          cellsFit,
          noScroll: element.scrollWidth <= element.clientWidth + 1,
        };
      });
      expect(geometry).toEqual({ inside: true, cellsFit: true, noScroll: true });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (process.env.E2E_SCREENSHOTS === "1") {
        // The screenshot may be taller than the viewport while the site bar stays pinned.
        const screenshotStyle = "header.navbar, .skip-link { visibility: hidden !important; }";
        await table.screenshot({ path: testInfo.outputPath(`cache-table-${lang}-${width}.png`), style: screenshotStyle });
        for (const [index, figure] of (await page.locator(".prose figure").all()).entries())
          await figure.screenshot({ path: testInfo.outputPath(`cache-figure-${index + 1}-${lang}-${width}.png`), style: screenshotStyle });
      }
    }
  });
}

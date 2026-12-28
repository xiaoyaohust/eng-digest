import { expect, test } from "@playwright/test";

const path = "/field-notes/browsers-and-mobile-apps/";
const zhPath = `/zh${path}`;
const site = "https://systemcraftlab.com";
const topicAnchor = "#field-topic-what-happens-during-a-web-request";
const editions = [
  { route: path, lang: "en", title: "Browsers and Mobile Apps as System Clients", card: "/social/browsers-and-mobile-apps.png", topic: "What Happens During a Web Request" },
  { route: zhPath, lang: "zh-CN", title: "浏览器与移动 App：系统中的客户端", card: "/social/browsers-and-mobile-apps.zh-CN.png", topic: "一个 Web 请求究竟经历了什么" },
];

test("the client note opens the web request topic and both languages lead back to it", async ({ page, request }) => {
  await page.goto("/field-notes/");
  await page.locator(".field-cluster-nav").getByRole("link", { name: editions[0].topic }).click();
  await expect(page).toHaveURL(new RegExp(`${topicAnchor}$`));
  const cluster = page.locator(topicAnchor);
  await expect(cluster).toBeInViewport();
  await expect(cluster.getByRole("heading", { name: editions[0].topic, exact: true })).toBeVisible();
  await expect(cluster.locator('[lang="zh-CN"]')).toHaveText(editions[1].topic);
  const card = cluster.locator(`a.article-card[href^="${path}"]`);
  await expect(card).toHaveCount(1);
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);

  for (const { route, lang, title, card, topic } of editions) {
    const response = await page.goto(route);
    expect(response?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    const breadcrumb = page.getByRole("navigation", { name: "Breadcrumb", exact: true });
    await expect(breadcrumb.getByRole("link", { name: topic, exact: true })).toHaveAttribute("href", `/field-notes/${topicAnchor}`);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", `${site}${path}`);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", `${site}${zhPath}`);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${site}${card}`);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    await expect(page.locator(".prose figure img")).toHaveCount(4);
    await expect(page.locator(".prose .table-scroll table")).toHaveCount(4);
    await expect(page.locator(".prose .katex-display")).toHaveCount(3);
    const image = await request.get(card);
    expect(image.status()).toBe(200);
    expect(image.headers()["content-type"]).toContain("image/png");
    const png = await image.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
  }

  const toggle = page.locator("[data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);
  await toggle.getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${zhPath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[1].title);
});

for (const width of [360, 390, 1280, 1440]) {
  test(`client diagrams and tables fit both languages at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { route, lang } of editions) {
      await page.goto(route);
      await page.evaluate(() => document.fonts.ready.then(() => undefined));
      const images = page.locator(".prose figure img");
      await expect(images).toHaveCount(4);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate(element => (element as HTMLImageElement).naturalWidth)).toBe(640);
        await expect(image).toHaveAttribute("src", new RegExp(lang === "en" ? "-en\\.svg$" : "-zh\\.svg$"));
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
      for (const region of await page.locator(".prose .table-scroll").all()) {
        const geometry = await region.evaluate(element => {
          const box = element.getBoundingClientRect();
          const cellsFit = [...element.querySelectorAll("th, td")].every(cell =>
            cell.scrollWidth <= cell.clientWidth + 1 && cell.getBoundingClientRect().right <= box.right);
          return {
            inside: box.left >= 0 && box.right <= innerWidth,
            cellsFit,
            noScroll: element.scrollWidth <= element.clientWidth + 1,
          };
        });
        expect(geometry.inside).toBe(true);
        expect(geometry.cellsFit).toBe(true);
        expect(geometry.noScroll).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (process.env.E2E_SCREENSHOTS === "1")
        await page.screenshot({ path: `test-results/browsers-mobile-${lang}-${width}.png`, fullPage: true });
    }
  });
}

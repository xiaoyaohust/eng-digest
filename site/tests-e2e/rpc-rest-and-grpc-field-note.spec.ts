import { expect, test } from "@playwright/test";

const slug = "rpc-rest-and-grpc";
const path = `/field-notes/${slug}/`;
const chinesePath = `/zh${path}`;
const en = "RPC, REST, and gRPC in Production";
const zh = "RPC、REST 与 gRPC 的生产实践";
const site = "https://systemcraftlab.com";

test("RPC, REST, and gRPC note leads the networking topic and links both languages with their own share cards", async ({ page, request }) => {
  await page.goto("/field-notes/");
  const cluster = page.locator(".field-topic-cluster").filter({
    has: page.getByRole("heading", { name: "Computer Networking Fundamentals", exact: true }),
  });
  const hrefs = await cluster.locator("a.article-card").evaluateAll(cards => cards.map(card => card.getAttribute("href")?.split("?")[0]));
  expect(hrefs.indexOf(path)).toBeGreaterThanOrEqual(0);
  expect(hrefs.indexOf("/field-notes/long-polling/")).toBeGreaterThan(hrefs.indexOf(path));
  // Translated notes link with ?lang=en so a saved Chinese preference does not override the English card.
  await cluster.locator(`a.article-card[href^="${path}"]`).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator(".prose figure img")).toHaveCount(5);
  await expect(page.locator(".prose .table-scroll table")).toHaveCount(7);
  await expect(page.getByRole("heading", { name: "Further Reading", exact: true }).locator("+ ul a")).toHaveCount(12);

  for (const [route, title, image, figure] of [
    [path, en, "/social/rpc-rest-and-grpc.png", "-en.svg"],
    [chinesePath, zh, "/social/rpc-rest-and-grpc.zh-CN.png", "-zh.svg"],
  ]) {
    await page.goto(route);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${site}${image}`);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", `${site}${path}`);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", `${site}${chinesePath}`);
    for (const img of await page.locator(".prose figure img").all()) {
      await img.scrollIntoViewIfNeeded();
      expect(await img.getAttribute("src")).toContain(figure);
      await expect.poll(() => img.evaluate(element => (element as HTMLImageElement).naturalWidth)).toBe(640);
    }
    const response = await request.get(image);
    expect(response.ok()).toBe(true);
    expect(response.headers()["content-type"]).toContain("image/png");
    const png = await response.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
  }

  await page.goto(`${path}?lang=en`);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${chinesePath}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(zh);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "EN", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(en);
});

for (const width of [360, 390, 1280, 1440]) {
  test(`RPC, REST, and gRPC figures and tables fit a ${width}px viewport in both languages`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const route of [path, chinesePath]) {
      await page.goto(route);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      for (const img of await page.locator(".prose figure img").all()) {
        await img.scrollIntoViewIfNeeded();
        await expect.poll(() => img.evaluate(element => (element as HTMLImageElement).complete && (element as HTMLImageElement).naturalWidth > 0)).toBe(true);
        const box = await img.boundingBox();
        expect(box!.x).toBeGreaterThanOrEqual(0);
        expect(box!.x + box!.width).toBeLessThanOrEqual(width);
        // Keep the 640 x H aspect ratio, so nothing is cropped or squashed.
        const ratio = await img.evaluate(element => {
          const image = element as HTMLImageElement;
          return (image.getBoundingClientRect().height / image.getBoundingClientRect().width) / (image.naturalHeight / image.naturalWidth);
        });
        expect(Math.abs(ratio - 1)).toBeLessThan(0.02);
      }
      for (const region of await page.locator(".prose .table-scroll").all())
        expect(await region.evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(width);
      if (process.env.E2E_SCREENSHOTS === "1")
        await page.screenshot({ path: `test-results/rpc-rest-and-grpc-${route.startsWith("/zh") ? "zh" : "en"}-${width}.png`, fullPage: true });
    }
  });
}

import { expect, test } from "@playwright/test";

const slug = "where-network-latency-comes-from";
const route = `/field-notes/${slug}/`;
const translated = `/zh${route}`;
const origin = "https://systemcraftlab.com";
const editions = [
  { path: route, lang: "en", suffix: "en", title: "Where Network Latency Comes From", card: `/social/${slug}.png` },
  { path: translated, lang: "zh-CN", suffix: "zh", title: "网络延迟到底来自哪里", card: `/social/${slug}.zh-CN.png` },
];

test("the latency note appears in the networking topic and switches between editions", async ({ page, request }) => {
  expect((await page.goto("/field-notes/"))?.status()).toBe(200);
  const topic = page.locator(".field-topic-cluster").filter({
    has: page.getByRole("heading", { name: "Computer Networking Fundamentals", exact: true }),
  });
  const card = topic.locator(`a.article-card[href^="${route}"]`);
  await expect(card).toHaveCount(1);
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);
  const toggle = page.locator("[data-lang-toggle]").first();

  for (const { path, lang, title, card } of editions) {
    expect((await page.goto(path))?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", origin + route);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", origin + translated);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", origin + card);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    await expect(page.locator(".prose figure img")).toHaveCount(4);
    await expect(page.locator(".prose .table-scroll table")).toHaveCount(2);
    await expect(page.locator(".prose .katex-display")).toHaveCount(2);

    const response = await request.get(card);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
    const png = await response.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);

    for (const image of await page.locator(".prose figure img").all()) {
      const asset = await request.get((await image.getAttribute("src"))!);
      expect(asset.status()).toBe(200);
      expect(asset.headers()["content-type"]).toContain("image/svg+xml");
    }
  }

  await toggle.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === route);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[0].title);
  await toggle.getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === translated);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(editions[1].title);
});

test("outlined SVG labels stay inside the canvas and clear of each other", async ({ page }) => {
  for (const { suffix } of editions) {
    for (const figure of ["waterfall", "queues", "host", "fanout"]) {
      const path = `/images/field-notes/network-latency/${figure}-${suffix}.svg`;
      expect((await page.goto(path))?.status()).toBe(200);
      const labels = page.locator('svg > g[aria-hidden="true"]');
      expect(await labels.count()).toBeGreaterThan(0);
      const problems = await labels.evaluateAll(groups => {
        const svg = (groups[0] as SVGGraphicsElement).ownerSVGElement!;
        const { width, height } = svg.viewBox.baseVal;
        const boxes = (groups as SVGGraphicsElement[]).map(group => group.getBBox());
        // Straight gridlines and arrows, padded by their stroke, must not run through a label.
        const rules = [...svg.querySelectorAll<SVGPathElement>(":scope > path[stroke]")]
          .map(path => path.getBBox())
          .filter(line => Math.min(line.width, line.height) <= 10)
          .map(line => ({ x: line.x - 1, y: line.y + (line.height === 10 ? 4 : -1),
            width: line.width + 2, height: line.height === 10 ? 2 : line.height + 2 }));
        return boxes.flatMap((box, index) => {
          const outside = box.x < 0 || box.y < 0 ||
            box.x + box.width > width || box.y + box.height > height;
          const overlaps = boxes.slice(index + 1).some(other =>
            box.x < other.x + other.width && other.x < box.x + box.width &&
            box.y < other.y + other.height && other.y < box.y + box.height);
          const struck = rules.some(rule =>
            box.x < rule.x + rule.width && rule.x < box.x + box.width &&
            box.y < rule.y + rule.height && rule.y < box.y + box.height);
          return outside || overlaps || struck ? [index] : [];
        });
      });
      expect(problems, path).toEqual([]);
    }
  }
});

for (const width of [360, 390, 1280, 1440]) {
  test(`latency diagrams and tables fit both editions at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { path, suffix, lang } of editions) {
      await page.goto(path);
      await page.evaluate(() => document.fonts.ready);
      const images = page.locator(".prose figure img");
      await expect(images).toHaveCount(4);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect(image).toHaveAttribute("src", new RegExp(`-${suffix}\\.svg$`));
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.naturalWidth)).toBe(640);
        const geometry = await image.evaluate((element: HTMLImageElement) => {
          const box = element.getBoundingClientRect();
          const caption = element.closest("figure")!.querySelector("figcaption")!.getBoundingClientRect();
          return {
            inside: box.left >= 0 && box.right <= innerWidth + 1,
            aspectError: Math.abs(box.height / box.width / (element.naturalHeight / element.naturalWidth) - 1),
            captionFits: caption.top >= box.bottom && caption.right <= innerWidth + 1,
          };
        });
        expect(geometry.inside).toBe(true);
        expect(geometry.captionFits).toBe(true);
        expect(geometry.aspectError).toBeLessThan(0.02);
      }
      for (const region of await page.locator(".prose .table-scroll").all()) {
        expect(await region.evaluate(element => {
          const box = element.getBoundingClientRect();
          return box.left >= 0 && box.right <= innerWidth + 1 &&
            element.scrollWidth <= element.clientWidth + 1 &&
            [...element.querySelectorAll("th, td")].every(cell =>
              cell.scrollWidth <= cell.clientWidth + 1 && cell.getBoundingClientRect().right <= box.right + 1);
        })).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (process.env.E2E_SCREENSHOTS === "1")
        await page.screenshot({ path: `test-results/network-latency-${lang}-${width}.png`, fullPage: true });
    }
  });
}

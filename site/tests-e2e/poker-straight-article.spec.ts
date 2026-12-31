import { expect, test } from "@playwright/test";

const path = "/coding/poker-straight/";
const zhPath = `/zh${path}`;
const canonical = "https://systemcraftlab.com";
const editions = [
  { route: path, lang: "en", figureLang: "en", suffix: "", title: "Checking a Poker Straight" },
  { route: zhPath, lang: "zh-CN", figureLang: "zh", suffix: ".zh-CN", title: "判断扑克顺子" },
];

test("the Coding index and language switch open both poker straight editions", async ({ page, request }) => {
  await page.goto("/coding/?lang=en");
  const listing = page.locator(`main a.article-card[href="${path}?lang=en"]`);
  await expect(listing).toHaveCount(1);
  await listing.click();
  const heading = page.getByRole("heading", { level: 1 });
  const toggle = page.locator("[data-lang-toggle]").first();
  await expect(heading).toHaveText(editions[0].title);
  await toggle.getByRole("button", { name: "CN", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === zhPath);
  await expect(heading).toHaveText(editions[1].title);
  await toggle.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page).toHaveURL(url => url.pathname === path);
  await expect(heading).toHaveText(editions[0].title);

  for (const { route, lang, figureLang, title, suffix } of editions) {
    expect((await page.goto(route))?.status()).toBe(200);
    await expect(heading).toHaveText(title);
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    await expect(page.locator('link[hreflang="en"]')).toHaveAttribute("href", canonical + path);
    await expect(page.locator('link[hreflang="zh-CN"]')).toHaveAttribute("href", canonical + zhPath);
    for (const language of ["java", "python"]) {
      await expect(page.locator(`.prose pre[data-language="${language}"]:visible`)).toContainText("PokerStraightSolver");
    }
    const card = `/social/poker-straight${suffix}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", canonical + card);
    await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
    await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "627");
    const image = await request.get(card);
    expect(image.status()).toBe(200);
    expect(image.headers()["content-type"]).toContain("image/png");
    const png = await image.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 627]);

    const figures = page.locator(".prose figure img");
    await expect(figures).toHaveCount(2);
    for (const [index, stem] of ["ace-runs", "linear-scan"].entries()) {
      const src = `/images/coding/poker-straight/${stem}-${figureLang}.svg`;
      await expect(figures.nth(index)).toHaveAttribute("src", src);
      const svg = await request.get(src);
      expect(svg.status()).toBe(200);
      expect(svg.headers()["content-type"]).toContain("image/svg+xml");
    }
  }
});

for (const width of [360, 390, 1280, 1440]) {
  test(`both poker straight editions fit at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    for (const { route, lang } of editions) {
      await page.goto(route);
      for (const image of await page.locator(".prose figure img").all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(640);
        const fits = await image.evaluate((img: HTMLImageElement) => {
          const box = img.getBoundingClientRect();
          const caption = img.closest("figure")!.querySelector("figcaption")!.getBoundingClientRect();
          const expectedHeight = box.width * img.naturalHeight / img.naturalWidth;
          return box.left >= 0 && box.right <= innerWidth && caption.top >= box.bottom &&
            caption.right <= innerWidth && Math.abs(box.height - expectedHeight) < 1;
        });
        expect(fits, lang).toBe(true);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth), lang).toBeLessThanOrEqual(width);
    }
  });
}

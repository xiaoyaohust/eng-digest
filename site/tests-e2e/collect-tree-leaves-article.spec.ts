import { expect, test } from "@playwright/test";

const slug = "collect-tree-leaves-with-dfs";
const article = `/coding/${slug}/`;
const titles = {
  en: "Collect Tree Leaves with DFS",
  zh: "用 DFS 收集树的叶子节点",
};

test("Coding lists the DFS guide, which switches between its two localized routes", async ({ page }) => {
  await page.goto("/coding/");
  await page.locator(`a.article-card[href="${article}?lang=en"]`).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.en);
  const toggle = page.locator("[data-lang-toggle]").first();

  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(new RegExp(`/zh${article}$`));
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.zh);

  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(page).toHaveURL(new RegExp(`/coding/${slug}/$`));
  expect(new URL(page.url()).pathname).toBe(article);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(titles.en);
});

for (const lang of ["en", "zh"] as const) {
  test(`the ${lang} DFS guide serves its figure and sharing card at mobile and desktop widths`, async ({ page, request }) => {
    const path = lang === "en" ? article : `/zh${article}`;
    const social = `/social/${slug}${lang === "en" ? "" : ".zh-CN"}.png`;
    await page.goto(path);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${social}`);
    const card = await request.get(social);
    expect(card.status()).toBe(200);
    const png = await card.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
    for (const language of ["java", "python"]) {
      await expect(page.locator(`.prose pre[data-language="${language}"]:visible`)).toHaveCount(1);
    }

    const figure = page.locator(".prose figure img");
    await expect(figure).toHaveAttribute("src", `/images/coding/${slug}/leaf-order-${lang}.svg`);
    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await figure.scrollIntoViewIfNeeded();
      await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(600);
      const bounds = await figure.boundingBox();
      expect(bounds).not.toBeNull();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(width);
      expect(bounds!.width / bounds!.height).toBeCloseTo(600 / 478, 2);
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
  });
}

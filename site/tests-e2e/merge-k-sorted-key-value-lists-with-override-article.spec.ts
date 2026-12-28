import { expect, test } from "@playwright/test";

const slug = "merge-k-sorted-key-value-lists-with-override";
const path = `/coding/${slug}/`;
const titles = { en: "Merge K Sorted Key-Value Lists with Override", zh: "合并 K 个有序键值链表：后面的链表覆盖前面的链表" };

test("k-way list merge guide is listed, switches language, and serves its figures and cards", async ({ page, request }) => {
  await page.goto("/coding/");
  await page.locator(`a.article-card[href="${path}?lang=en"]`).click();
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toHaveText(titles.en);
  for (const [language, count] of [["java", 2], ["python", 1]] as const)
    await expect(page.locator(`.prose pre[data-language="${language}"]:visible`)).toHaveCount(count);

  const toggle = page.locator(".lang-toggle, [data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(heading).toHaveText(titles.zh);
  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(heading).toHaveText(titles.en);

  for (const [lang, url, title, suffix] of [["en", path, titles.en, ""], ["zh", `/zh${path}`, titles.zh, ".zh-CN"]]) {
    await page.goto(url);
    await expect(heading).toHaveText(title);
    await expect(page.locator('meta[property="og:image"]'))
      .toHaveAttribute("content", `https://systemcraftlab.com/social/${slug}${suffix}.png`);
    const card = await request.get(`/social/${slug}${suffix}.png`);
    expect(card.ok()).toBe(true);
    const png = await card.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
    const figures = page.locator(".prose figure img:visible");
    await expect(figures).toHaveCount(2);
    for (const figure of await figures.all()) {
      await figure.scrollIntoViewIfNeeded();
      await expect(figure).toHaveAttribute("src", new RegExp(`-${lang}\\.svg$`));
      await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    }
    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), `${lang} ${width}`).toBe(true);
      for (const figure of await figures.all())
        expect(await figure.evaluate(img => {
          const box = img.getBoundingClientRect();
          return box.left >= 0 && box.right <= window.innerWidth;
        }), `${lang} ${width}`).toBe(true);
    }
  }
});

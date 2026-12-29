import { expect, test } from "@playwright/test";

const slug = "manual-top-k-largest-elements";
const path = `/coding/${slug}/`;
const en = "Manual Top K Largest Elements Without a Built-in Heap or Sort";
const zh = "手动实现 Top K 最大元素：禁用内置优先队列和排序";

test("Top K is listed in Coding, switches languages, and serves responsive figures and localized OG images", async ({ page, request }) => {
  await page.goto("/coding/");
  await page.locator(`a.article-card[href="${path}?lang=en"]`).click();
  const heading = page.getByRole("heading", { level: 1 });
  await expect(heading).toHaveText(en);

  const toggle = page.locator(".lang-toggle, [data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(heading).toHaveText(zh);
  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(heading).toHaveText(en);

  for (const [lang, url, title, suffix] of [["en", path, en, ""], ["zh", `/zh${path}`, zh, ".zh-CN"]]) {
    expect((await page.goto(url))?.status()).toBe(200);
    await expect(heading).toHaveText(title);
    for (const language of ["java", "python"]) {
      await expect(page.locator(`.prose pre[data-language="${language}"]:visible`)).toHaveCount(1);
    }
    const cardPath = `/social/${slug}${suffix}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${cardPath}`);
    const card = await request.get(cardPath);
    expect(card.status()).toBe(200);
    const png = await card.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);

    const figures = page.locator(".prose figure img:visible");
    await expect(figures).toHaveCount(2);
    for (const figure of await figures.all()) {
      await figure.scrollIntoViewIfNeeded();
      await expect(figure).toHaveAttribute("src", new RegExp(`-${lang}\\.svg$`));
      await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(640);
    }
    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 844 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${lang} ${width}`).toBe(true);
      for (const figure of await figures.all()) {
        expect(await figure.evaluate((img: HTMLImageElement) => {
          const box = img.getBoundingClientRect();
          const ratio = img.naturalHeight / img.naturalWidth;
          return box.left >= 0 && box.right <= innerWidth && Math.abs(box.height - box.width * ratio) < 1;
        }), `${lang} ${width}`).toBe(true);
      }
    }
  }
});

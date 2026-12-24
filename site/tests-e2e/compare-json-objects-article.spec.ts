import { expect, test } from "@playwright/test";

const slug = "compare-two-json-objects";
const path = `/coding/${slug}/`;

test("JSON comparison guide is listed, switches language, and serves its figures and cards", async ({ page, request }) => {
  await page.goto("/coding/");
  await page.locator(`a.article-card[href="${path}?lang=en"]`).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Compare Two JSON Objects");
  await expect(page.locator('meta[property="og:image"]'))
    .toHaveAttribute("content", `https://systemcraftlab.com/social/auto/coding/${slug}.png`);
  for (const language of ["java", "python"])
    await expect(page.locator(`.prose pre[data-language="${language}"]:visible`)).toHaveCount(1);

  const toggle = page.locator(".lang-toggle, [data-lang-toggle]").first();
  await toggle.getByRole("button", { name: "CN" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("比较两个 JSON 对象");
  await toggle.getByRole("button", { name: "EN" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Compare Two JSON Objects");

  for (const suffix of ["", ".zh-CN"]) {
    const card = await request.get(`/social/auto/coding/${slug}${suffix}.png`);
    expect(card.ok()).toBe(true);
    const png = await card.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 627]);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const [lang, url, title] of [
    ["en", path, "Compare Two JSON Objects"],
    ["zh", `/zh${path}`, "比较两个 JSON 对象"],
  ]) {
    await page.goto(url);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    const figures = page.locator(".prose figure img:visible");
    await expect(figures).toHaveCount(2);
    for (const figure of await figures.all()) {
      await figure.scrollIntoViewIfNeeded();
      await expect(figure).toHaveAttribute("src", new RegExp(`-${lang}\\.svg$`));
      await expect.poll(() => figure.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

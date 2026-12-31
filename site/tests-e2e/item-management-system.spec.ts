import { expect, test } from "@playwright/test";

const slug = "item-management-system";
const route = `/system-design/${slug}/`;
const origin = "https://systemcraftlab.com";
const diagrams = ["capacity", "architecture", "data-model", "update-lifecycle", "bulk", "cdc-search"];

test("marketplace Item design publishes paired articles, diagrams, and share cards", async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/system-design/");
  await page.locator(`a[href="${route}?lang=en"]`).click();

  const editions = [
    { lang: "en", suffix: "", figureLang: "en", path: route, alternate: `/zh${route}` },
    { lang: "zh-CN", suffix: ".zh-CN", figureLang: "zh", path: `/zh${route}`, alternate: route },
  ];

  for (const { lang, suffix, figureLang, path, alternate } of editions) {
    await expect(page).toHaveURL(new RegExp(path));
    await expect(page.locator("html")).toHaveAttribute("lang", lang);
    await expect(page.locator(`link[rel="alternate"][hreflang="${lang === "en" ? "zh-CN" : "en"}"]`))
      .toHaveAttribute("href", `${origin}${alternate}`);

    const figures = page.locator(".prose figure img");
    await expect(figures).toHaveCount(diagrams.length);
    for (const [index, diagram] of diagrams.entries()) {
      const figure = figures.nth(index);
      await expect(figure).toHaveAttribute("src", `/images/system-design/${slug}/${diagram}-${figureLang}.svg`);
      await figure.scrollIntoViewIfNeeded();
      await expect(figure).toBeVisible();
      await expect.poll(() => figure.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(400);
      const bounds = await figure.boundingBox();
      expect(bounds!.x).toBeGreaterThanOrEqual(0);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(390);
    }

    const imagePath = `/social/auto/system-design/${slug}${suffix}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${origin}${imagePath}`);
    await expect(page.locator('meta[property="og:image:width"]')).toHaveAttribute("content", "1200");
    await expect(page.locator('meta[property="og:image:height"]')).toHaveAttribute("content", "627");
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", /\S+/);
    await expect(page.locator('meta[property="og:description"]')).toHaveAttribute("content", /\S+/);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute("content", "summary_large_image");
    await expect(page.locator('meta[name="twitter:image"]')).toHaveAttribute("content", `${origin}${imagePath}`);

    const response = await request.get(imagePath);
    expect(response.status()).toBe(200);
    expect(response.headers()["content-type"]).toContain("image/png");
    const png = await response.body();
    expect(png.readUInt32BE(16)).toBe(1200);
    expect(png.readUInt32BE(20)).toBe(627);

    const button = lang === "en" ? "CN" : "EN";
    await page.locator(".lang-toggle-top").getByRole("button", { name: button, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${alternate}$`));
  }
});

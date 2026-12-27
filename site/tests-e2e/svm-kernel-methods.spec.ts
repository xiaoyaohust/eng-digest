import { expect, test } from "@playwright/test";

const slug = "support-vector-machines-and-kernel-methods";
const previous = "multiclass-classification-and-class-imbalance";
const site = "https://systemcraftlab.com";
const images = "/images/ai/svm-kernel-methods";
const figures = ["margin-and-slack", "feature-map", "ring-experiment"];
const editions = [
  { locale: "en", image: "en", prefix: "", title: "Support Vector Machines and Kernel Methods", topic: "Regression and Classification Models" },
  { locale: "zh-CN", image: "zh", prefix: "/zh", title: "支持向量机与核方法", topic: "回归与分类模型" },
];

test("SVM editions are listed in the existing topic and switch static routes in both directions", async ({ page, request }) => {
  for (const edition of editions) {
    const index = `${edition.prefix}/ai/`;
    const article = `${index}${slug}/`;
    await page.goto(index);
    const heading = page.getByRole("heading", { name: edition.topic, exact: true });
    await expect(heading).toHaveCount(1);
    const group = page.locator(".ai-topic").filter({ has: heading });
    await expect(group.locator(`a.article-card[href^="${article}"] h3`)).toHaveText(edition.title);
    await page.goto(article);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(edition.title);
    expect(await page.title()).toMatch(new RegExp(`^${edition.title}`));
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", new RegExp(`^${edition.title}`));
    await expect(page.locator("html")).toHaveAttribute("lang", edition.locale);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", site + article);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }).getByText(edition.topic, { exact: true })).toBeVisible();
    await expect(page.locator(".prev-next-link:not(.next)")).toHaveAttribute("href", new RegExp(`^(?:/zh)?/ai/${previous}/$`));
    const card = `${images}/social-${edition.image}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", site + card);
    const response = await request.get(card);
    expect(response.status()).toBe(200);
    const png = await response.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);

    const other = editions.find(item => item.locale !== edition.locale)!;
    await expect(page.locator(`link[hreflang="${other.locale}"]`)).toHaveAttribute("href", `${site}${other.prefix}/ai/${slug}/`);
    await page.locator(".lang-toggle-top").getByRole("button", { name: other.image === "zh" ? "CN" : "EN", exact: true }).click();
    await expect(page).toHaveURL(`${new URL(page.url()).origin}${other.prefix}/ai/${slug}/`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(other.title);
  }
});

for (const edition of editions) {
  test(`SVM ${edition.locale} figures and equations fit desktop and phone viewports`, async ({ page }) => {
    await page.goto(`${edition.prefix}/ai/${slug}/`);
    const prose = page.locator(".prose");
    await expect(prose.locator(".katex-display")).toHaveCount(10);
    await expect(prose.locator(".katex-mathml math")).toHaveCount(10);
    await expect(prose.locator(".katex-error")).toHaveCount(0);
    await expect(prose.locator('pre[data-language="python"]')).toHaveCount(1);
    await expect(prose.locator(".table-scroll table")).toHaveCount(1);
    const illustrations = prose.locator("figure img");
    await expect(illustrations).toHaveCount(figures.length);
    for (const [index, figure] of figures.entries()) {
      const illustration = illustrations.nth(index);
      await expect(illustration).toHaveAttribute("src", `${images}/${figure}-${edition.image}.svg`);
      await illustration.evaluate((element: HTMLImageElement) => element.decode());
    }
    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      const failure = await prose.evaluate(async element => {
        await document.fonts.ready;
        if (document.documentElement.scrollWidth > innerWidth) return "Page exceeds viewport width";
        for (const item of element.querySelectorAll("figure img, .katex-display, .table-scroll")) {
          const { left, right } = item.getBoundingClientRect();
          if (left < 0 || right > innerWidth) return `Element exceeds viewport: ${item.outerHTML.slice(0, 140)}`;
          if (item.matches(".katex-display") && item.scrollWidth > item.clientWidth) {
            return `Equation exceeds container: ${item.querySelector("annotation")?.textContent}`;
          }
        }
        return null;
      });
      expect(failure, `${edition.locale} at ${width}px`).toBeNull();
    }
  });
}

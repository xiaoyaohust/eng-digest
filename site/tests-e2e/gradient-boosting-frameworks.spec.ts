import { expect, test } from "@playwright/test";

const slug = "core-ideas-behind-modern-gradient-boosting-frameworks";
const previous = "boosting-and-gradient-boosted-trees";
const site = "https://systemcraftlab.com";
const images = "/images/ai/gradient-boosting-frameworks";
const figures = ["histogram-subtraction", "tree-growth", "numpy-results"];
const editions = [
  {
    lang: "en", image: "en", prefix: "", toggle: "EN",
    title: "Core Ideas Behind Modern Gradient Boosting Frameworks",
    topic: "Decision Trees and Ensemble Learning",
  },
  {
    lang: "zh-CN", image: "zh", prefix: "/zh", toggle: "CN",
    title: "常用梯度提升框架的核心思想", topic: "决策树与集成学习",
  },
] as const;

for (const edition of editions) {
  const index = `${edition.prefix}/ai/`;
  const article = index + slug + "/";
  test(`${edition.lang} lesson follows the gradient boosting lesson with its title and social card`, async ({ page, request }) => {
    await page.goto(index);
    const heading = page.getByRole("heading", { name: edition.topic, exact: true });
    await expect(heading).toHaveCount(1);
    const group = page.locator(".ai-topic").filter({ has: heading });
    const cards = group.locator("a.article-card");
    const card = cards.and(page.locator(`[href^="${article}"]`));
    await expect(card.getByRole("heading", { level: 3 })).toHaveText(edition.title);
    const order = await cards.evaluateAll(links => links.map(link => new URL((link as HTMLAnchorElement).href).pathname));
    // The library lists the newest lesson first. Reading order drives the previous and next links.
    expect(order.slice(order.indexOf(article) + 1)).toEqual([
      previous, "bagging-and-random-forests", "pruning-complexity-and-overfitting", "how-decision-trees-partition-data",
    ].map(slug => `${index}${slug}/`));

    await page.goto(article);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(edition.title);
    const pageTitle = `${edition.title} · Eng Knowledge`;
    await expect(page).toHaveTitle(pageTitle);
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", pageTitle);
    await expect(page.locator("html")).toHaveAttribute("lang", edition.lang);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", site + article);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }).getByText(edition.topic, { exact: true })).toBeVisible();
    await expect(page.locator(".prev-next-link:not(.next)")).toHaveAttribute("href", new RegExp(`^(?:/zh)?/ai/${previous}/$`));

    const earlier = await (await request.get(`${index}${previous}/`)).text();
    expect(earlier).toMatch(new RegExp(`<a class="prev-next-link next" href="(?:/zh)?/ai/${slug}/"`));

    const social = `${images}/social-${edition.image}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", site + social);
    const response = await request.get(social);
    expect(response.status()).toBe(200);
    const png = await response.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);

    const other = editions[edition.lang === "en" ? 1 : 0];
    const otherPath = `${other.prefix}/ai/${slug}/`;
    await expect(page.locator(`link[hreflang="${other.lang}"]`)).toHaveAttribute("href", site + otherPath);
    await page.locator(".lang-toggle-top").getByRole("button", { name: other.toggle, exact: true }).click();
    await expect(page).toHaveURL(otherPath);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(other.title);
  });

  test(`${edition.lang} figures and math fit desktop and mobile layouts`, async ({ page }) => {
    await page.goto(article);
    const prose = page.locator(".prose");
    await expect(prose.locator(".katex-display")).toHaveCount(8);
    await expect(prose.locator(".katex-mathml math")).toHaveCount(8);
    await expect(prose.locator(".katex-error")).toHaveCount(0);
    await expect(prose.locator(".table-scroll table")).toHaveCount(4);
    await expect(prose.locator('pre[data-language="python"]')).toHaveCount(1);
    const illustrations = prose.locator("figure img");
    await expect(illustrations).toHaveCount(figures.length);
    for (const [index, name] of figures.entries()) {
      const image = illustrations.nth(index);
      await expect(image).toHaveAttribute("src", `${images}/${name}-${edition.image}.svg`);
      await image.evaluate((element: HTMLImageElement) => element.decode());
    }

    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      const failure = await prose.evaluate(async element => {
        await document.fonts.ready;
        if (document.documentElement.scrollWidth > innerWidth) return "Page exceeds the viewport";
        for (const item of element.querySelectorAll("figure img, .katex-display, .table-scroll")) {
          const { left, right } = item.getBoundingClientRect();
          if (left < 0 || right > innerWidth) return `Element exceeds viewport: ${item.outerHTML.slice(0, 140)}`;
          if (item.matches(".katex-display") && item.scrollWidth > item.clientWidth) {
            return `Equation exceeds container: ${item.querySelector("annotation")?.textContent}`;
          }
        }
        return null;
      });
      expect(failure, `${edition.lang} at ${width}px`).toBeNull();
    }
  });
}

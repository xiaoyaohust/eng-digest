import { expect, test } from "@playwright/test";

const slug = "feature-importance-and-its-interpretive-limits";
const previous = "core-ideas-behind-modern-gradient-boosting-frameworks";
const site = "https://systemcraftlab.com";
const images = "/images/ai/feature-importance-limits";
const figures = ["importance-mechanisms", "numpy-results", "interpretive-boundaries"];
const editions = [
  {
    lang: "en", image: "en", prefix: "", toggle: "EN",
    title: "Feature Importance and Its Interpretive Limits", topic: "Decision Trees and Ensemble Learning",
  },
  {
    lang: "zh-CN", image: "zh", prefix: "/zh", toggle: "CN",
    title: "特征重要性及其解释限制", topic: "决策树与集成学习",
  },
] as const;

for (const edition of editions) {
  const index = `${edition.prefix}/ai/`;
  const article = `${index}${slug}/`;
  const earlier = `${index}${previous}/`;
  test(`${edition.lang} publishes as the sixth lesson with localized metadata and navigation`, async ({ page, request }) => {
    await page.goto(index);
    const heading = page.getByRole("heading", { name: edition.topic, exact: true });
    await expect(heading).toHaveCount(1);
    const cards = page.locator(".ai-topic").filter({ has: heading }).locator("a.article-card");
    const card = cards.and(page.locator(`[href^="${article}"]`));
    await expect(card.getByRole("heading", { level: 3 })).toHaveText(edition.title);
    const paths = await cards.evaluateAll(links => links.map(link => new URL((link as HTMLAnchorElement).href).pathname));
    // The index displays the newest lesson first.
    expect(paths.slice(paths.indexOf(article))).toEqual([
      slug, previous, "boosting-and-gradient-boosted-trees", "bagging-and-random-forests",
      "pruning-complexity-and-overfitting", "how-decision-trees-partition-data",
    ].map(name => `${index}${name}/`));

    await page.goto(article);
    const title = `${edition.title} · Eng Knowledge`;
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(edition.title);
    await expect(page).toHaveTitle(title);
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", title);
    await expect(page.locator("html")).toHaveAttribute("lang", edition.lang);
    await expect(page.getByRole("navigation", { name: "Breadcrumb" }).getByText(edition.topic, { exact: true })).toBeVisible();
    await expect(page.locator(".prev-next-link:not(.next)")).toHaveAttribute("href", new RegExp(`^(?:/zh)?/ai/${previous}/$`));
    const previousPage = await request.get(earlier);
    expect(previousPage.ok()).toBe(true);
    expect(await previousPage.text()).toMatch(new RegExp(`class="prev-next-link next" href="(?:/zh)?/ai/${slug}/"`));

    const social = `${images}/social-${edition.image}.png`;
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", site + social);
    const response = await request.get(social);
    expect(response.ok()).toBe(true);
    const png = await response.body();
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);

    const other = editions[edition.lang === "en" ? 1 : 0];
    const otherPath = `${other.prefix}/ai/${slug}/`;
    await expect(page.locator(`link[hreflang="${other.lang}"]`)).toHaveAttribute("href", site + otherPath);
    await page.locator(".lang-toggle-top").getByRole("button", { name: other.toggle, exact: true }).click();
    await expect(page).toHaveURL(otherPath);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(other.title);
  });

  test(`${edition.lang} renders formulas, figures, and scrollable tables at target widths`, async ({ page }) => {
    await page.goto(article);
    const prose = page.locator(".prose");
    await expect(prose.locator(".katex-display")).toHaveCount(8);
    await expect(prose.locator(".katex-mathml math")).toHaveCount(8);
    await expect(prose.locator(".katex-error")).toHaveCount(0);
    await expect(prose.locator(".table-scroll table")).toHaveCount(3);
    await expect(prose.locator('pre[data-language="python"]')).toHaveCount(1);
    const imagesInArticle = prose.locator("figure img");
    await expect(imagesInArticle).toHaveCount(figures.length);
    for (const [i, name] of figures.entries()) {
      const image = imagesInArticle.nth(i);
      await expect(image).toHaveAttribute("src", `${images}/${name}-${edition.image}.svg`);
      await image.scrollIntoViewIfNeeded();
      await image.evaluate((element: HTMLImageElement) => element.decode());
    }

    for (const width of [360, 390, 1280, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      const problems = await prose.evaluate(async root => {
        await document.fonts.ready;
        const issues: string[] = [];
        if (document.documentElement.scrollWidth > innerWidth) issues.push("page width");
        for (const item of root.querySelectorAll<HTMLElement>("figure img, .katex-display, .table-scroll")) {
          const { left, right } = item.getBoundingClientRect();
          if (left < 0 || right > innerWidth) issues.push(item.outerHTML.slice(0, 100));
          if (item.matches(".katex-display") && item.scrollWidth > item.clientWidth) {
            issues.push(item.querySelector("annotation")?.textContent ?? "equation width");
          }
          if (item.matches(".table-scroll") && item.scrollWidth > item.clientWidth) {
            item.scrollLeft = item.scrollWidth;
            if (item.scrollLeft !== item.scrollWidth - item.clientWidth) issues.push("table scroll");
          }
        }
        return issues;
      });
      expect(problems, `${edition.lang} at ${width}px`).toEqual([]);
    }
  });
}

import { expect, test } from "@playwright/test";

const path = "/ai/complete-learning-pipeline-from-scratch/";
const chinesePath = "/zh/ai/complete-learning-pipeline-from-scratch/";
const previous = "/ai/cross-validation-and-hyperparameter-search/";
const title = "Implementing a Complete Learning Pipeline from Scratch";
const chineseTitle = "从头实现一个完整学习流程";
const topic = "A Unified Framework for Machine Learning";
const chineseTopic = "机器学习的统一框架";
const figureNames = ["pipeline-boundaries", "preprocessing-leakage", "cv-leakage-curves"];

test("learning pipeline lesson opens its AI topic with math, figures, code, and share metadata", async ({ page, request }) => {
  await page.goto("/ai/");
  await expect(page.locator(".ai-topic-nav a", { hasText: topic })).toHaveCount(1);
  await expect(page.locator(".ai-topic-nav a", { hasText: "Model Evaluation and Tuning" })).toHaveCount(0);
  await expect(page.locator(".ai-topic-nav a", { hasText: "End-to-End Learning Pipelines" })).toHaveCount(0);
  const group = page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: topic, exact: true }) });
  await expect(group.locator("> h3")).toHaveText(topic);
  await expect(group.locator(`a.article-card[href="/ai/cross-validation-and-hyperparameter-search/?lang=en"]`)).toHaveCount(1);
  await expect(group.locator(`a.article-card[href="${path}?lang=en"]`)).toHaveCount(1);
  await group.locator(`a.article-card[href="${path}?lang=en"]`).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  const primary = page.locator('.prose [data-lang-pane="primary"]');
  await expect(primary.locator(".katex-display")).toHaveCount(8);
  await expect(primary.locator(".katex-mathml math")).toHaveCount(8);
  await expect(page.locator(".prose .katex-error")).toHaveCount(0);
  await expect(page.locator('.prose pre[data-language="math"]')).toHaveCount(0);
  await expect(primary.locator('pre[data-language="python"]')).toHaveCount(1);
  await expect(primary.locator('pre[data-language="text"]')).toContainText('cv_mse: {"leaky": 4.605, "fold-local": 5.408}');
  await expect(primary.locator(".table-scroll table")).toHaveCount(1);
  const images = primary.locator("figure img");
  await expect(images).toHaveCount(3);
  for (const [index, name] of figureNames.entries()) {
    await expect(images.nth(index)).toHaveAttribute("src", `/images/ai/learning-pipeline/${name}-en.svg`);
    expect(await images.nth(index).evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth > 0)).toBe(true);
    const svg = await request.get(`/images/ai/learning-pipeline/${name}-en.svg`);
    expect(svg.ok()).toBe(true);
    expect(svg.headers()["content-type"]).toContain("image/svg+xml");
  }
  await expect(page.getByRole("heading", { name: "Answer guidance", exact: true })).toBeVisible();
  await expect(page.locator(".prev-next-link").first()).toHaveAttribute("href", previous);
  const breadcrumb = page.getByRole("navigation", { name: "Breadcrumb", exact: true });
  await expect(breadcrumb.getByRole("link", { name: topic, exact: true })).toHaveAttribute("href", `/ai/#ai-topic-${encodeURIComponent(topic)}`);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", `https://systemcraftlab.com${path}`);
  const imagePath = "/social/auto/ai/complete-learning-pipeline-from-scratch.png";
  await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `https://systemcraftlab.com${imagePath}`);
  const image = await request.get(imagePath);
  expect(image.ok()).toBe(true);
  const png = await image.body();
  expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 627]);
  expect(await (await request.get("/sitemap-0.xml")).text()).toContain(`https://systemcraftlab.com${path}`);
  await page.goto(previous);
  await page.locator(".prev-next-link.next").click();
  await expect(page).toHaveURL(new RegExp(path));
});

test("learning pipeline Chinese version mirrors the English structure and figure placement", async ({ page }) => {
  await page.goto(path);
  const primary = page.locator('.prose [data-lang-pane="primary"]');
  const alternate = page.locator('.prose [data-lang-pane="alt"]');
  const structure = (element: Element) => [...element.querySelectorAll("h2, h3, pre, figure, .table-scroll, .katex-display")]
    .map(node => node.matches("h2, h3") ? node.tagName : node.matches("figure")
      ? `figure:${(node.querySelector("img")?.getAttribute("src") ?? "").replace(/-(en|zh)\.svg$/, "")}`
      : node.matches(".table-scroll") ? "table" : node.matches(".katex-display") ? "equation" : `code:${node.getAttribute("data-language")}`);
  const englishStructure = await primary.evaluate(structure);
  expect(englishStructure.filter(item => item.startsWith("figure:"))).toHaveLength(3);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(alternate).toBeVisible();
  expect(await alternate.evaluate(structure)).toEqual(englishStructure);
  for (const [index, name] of figureNames.entries())
    await expect(alternate.locator("figure img").nth(index)).toHaveAttribute("src", `/images/ai/learning-pipeline/${name}-zh.svg`);
  await expect(alternate.locator(".katex-mathml math")).toHaveCount(8);
  await expect(page.getByRole("navigation", { name: "Breadcrumb", exact: true }).getByRole("link", { name: chineseTopic, exact: true })).toBeVisible();
  await page.goto(chinesePath);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  await page.goto("/zh/ai/");
  await expect(page.locator(".ai-topic > h3", { hasText: chineseTopic })).toHaveCount(1);
  await expect(page.locator(".ai-topic > h3", { hasText: "端到端学习流程" })).toHaveCount(0);
  await expect(page.locator(".ai-topic > h3", { hasText: "模型评估与调参" })).toHaveCount(0);
  const chineseGroup = page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: chineseTopic, exact: true }) });
  await expect(chineseGroup.locator('a.article-card[href="/zh/ai/cross-validation-and-hyperparameter-search/"]')).toHaveCount(1);
  await expect(chineseGroup.locator(`a.article-card[href="${chinesePath}"]`)).toHaveCount(1);
});

test("both learning pipeline versions fit a phone without page overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  for (const [lang, heading] of [["en", title], ["zh", chineseTitle]]) {
    await page.goto(`${path}?lang=${lang}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(heading);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    for (const figure of await page.locator(".prose figure:visible img").all()) {
      const box = await figure.boundingBox();
      expect(box && box.x >= 0 && box.x + box.width <= 390).toBe(true);
    }
    const equations = page.locator(".prose .katex-display:visible");
    await expect(equations).toHaveCount(8);
    for (const equation of await equations.all()) {
      expect(await equation.evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(390);
      expect(await equation.evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
    }
    if (process.env.E2E_SCREENSHOTS === "1") await page.screenshot({ path: `test-results/pipeline-mobile-${lang}.png`, fullPage: true });
  }
});

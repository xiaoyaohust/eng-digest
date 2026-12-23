import { expect, test } from "@playwright/test";

const slug = "cross-validation-and-hyperparameter-search";
const path = `/ai/${slug}/`;
const chinesePath = `/zh/ai/${slug}/`;
const previous = "/ai/regularization-and-model-selection/";
const next = "/ai/complete-learning-pipeline-from-scratch/";
const title = "Cross-Validation and Hyperparameter Search";
const chineseTitle = "交叉验证与超参数搜索";
const topic = "A Unified Framework for Machine Learning";
const chineseTopic = "机器学习的统一框架";
const retiredTopics = ["Model Evaluation and Tuning", "End-to-End Learning Pipelines"];
const retiredChineseTopics = ["模型评估与调参", "端到端学习流程"];

test("AI Foundations groups both evaluation lessons under its existing topic", async ({ page }) => {
  await page.goto("/ai/");
  for (const retired of retiredTopics) {
    await expect(page.locator(".ai-topic-nav a", { hasText: retired })).toHaveCount(0);
    await expect(page.locator(".ai-topic > h3", { hasText: retired })).toHaveCount(0);
  }
  const group = page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: topic, exact: true }) });
  await expect(group).toHaveCount(1);
  await expect(group.locator(`a.article-card[href="${path}?lang=en"]`)).toHaveCount(1);
  await expect(group.locator(`a.article-card[href="${next}?lang=en"]`)).toHaveCount(1);
  await expect(page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: "Regression and Classification Models", exact: true }) })).toHaveCount(1);

  await page.goto("/zh/ai/");
  for (const retired of retiredChineseTopics) {
    await expect(page.locator(".ai-topic-nav a", { hasText: retired })).toHaveCount(0);
    await expect(page.locator(".ai-topic > h3", { hasText: retired })).toHaveCount(0);
  }
  const chineseGroup = page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: chineseTopic, exact: true }) });
  await expect(chineseGroup).toHaveCount(1);
  await expect(chineseGroup.locator(`a.article-card[href="${chinesePath}"]`)).toHaveCount(1);
  await expect(chineseGroup.locator('a.article-card[href="/zh/ai/complete-learning-pipeline-from-scratch/"]')).toHaveCount(1);
});

test("cross-validation lesson uses the unified topic in its breadcrumbs and reading links", async ({ page, request }) => {
  await page.goto("/ai/");
  const group = page.locator(".ai-topic").filter({ has: page.getByRole("heading", { level: 3, name: topic, exact: true }) });
  await group.locator(`a.article-card[href="${path}?lang=en"]`).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  const breadcrumb = page.getByRole("navigation", { name: "Breadcrumb", exact: true });
  await expect(breadcrumb.getByRole("link", { name: topic, exact: true })).toHaveAttribute("href", `/ai/#ai-topic-${encodeURIComponent(topic)}`);
  await expect(page.locator(".prev-next-link").first()).toHaveAttribute("href", previous);
  await expect(page.locator(".prev-next-link.next")).toHaveAttribute("href", next);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", `https://systemcraftlab.com${path}`);
  await expect(page.locator('meta[property="og:title"]')).toHaveAttribute("content", new RegExp(`^${title}`));
  const image = await request.get(`/social/auto/ai/${slug}.png`);
  expect(image.ok()).toBe(true);
  await page.locator(".prev-next-link.next").click();
  await expect(page).toHaveURL(new RegExp(next));

  await page.goto(chinesePath);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(chineseTitle);
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(page.getByRole("navigation", { name: "Breadcrumb", exact: true }).getByRole("link", { name: chineseTopic, exact: true })).toHaveAttribute("href", `/zh/ai/#ai-topic-${encodeURIComponent(topic)}`);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", `https://systemcraftlab.com${chinesePath}`);
});

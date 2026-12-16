import { expect, test } from "@playwright/test";

const en = "/ai/regularization-and-model-selection/";
const zh = `/zh${en}`;

test("Chinese searches match words in sentences and open the Chinese article", async ({ page }) => {
  await page.goto("/search/");
  const input = page.locator(".pagefind-ui__search-input");
  const result = page.locator(`.pagefind-ui__result-link[href="${zh}"]`);
  for (const term of ["模型选择", "均方误差"]) {
    await input.fill(term);
    await expect(page.locator(".pagefind-ui__message")).toContainText(term);
    await expect(result).toHaveText("正则化与模型选择");
  }
  await result.click();
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
});

test("English search results override a stored Chinese article preference", async ({ page }) => {
  await page.goto("/search/");
  await page.evaluate(() => localStorage.setItem("article-lang", "zh-CN"));
  const input = page.locator(".pagefind-ui__search-input");
  await input.fill("模型选择");
  await expect(page.locator(`.pagefind-ui__result-link[href="${zh}"]`)).toBeVisible();
  await input.fill("Regularization and Model Selection");
  const result = page.locator(`.pagefind-ui__result-link[href="${en}?lang=en"]`);
  await expect(result).toHaveText("Regularization and Model Selection");
  await result.click();
  await expect(page).toHaveURL(new RegExp(`${en}\\?lang=en$`));
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  expect(await page.evaluate(() => localStorage.getItem("article-lang"))).toBe("zh-CN");
});

test("Chinese readers get a Chinese search page that searches both languages", async ({ page }) => {
  await page.goto(zh);
  const navSearch = page.locator(".navbar .nav-search");
  await expect(navSearch).toHaveAttribute("href", "/zh/search/");
  await expect(navSearch).toHaveAttribute("aria-label", "搜索知识库");
  await navSearch.click();

  await expect(page).toHaveURL(/\/zh\/search\/$/);
  await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN");
  await expect(page.locator("h1")).toHaveText("搜索");
  await expect(page.locator('link[rel="alternate"][hreflang="en"]')).toHaveAttribute("href", /\/search\/$/);
  const input = page.locator(".pagefind-ui__search-input");
  await expect(input).toHaveAttribute("placeholder", /搜索/);

  await input.fill("均方误差");
  await expect(page.locator(`.pagefind-ui__result-link[href="${zh}"]`)).toHaveText("正则化与模型选择");
  await input.fill("Regularization and Model Selection");
  await expect(page.locator(`.pagefind-ui__result-link[href="${en}?lang=en"]`)).toHaveText("Regularization and Model Selection");
});

test("English pages keep the English search link", async ({ page }) => {
  await page.goto(`${en}?lang=en`);
  await expect(page.locator(".navbar .nav-search")).toHaveAttribute("href", "/search/");
  await page.goto("/search/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator('link[rel="alternate"][hreflang="zh-CN"]')).toHaveAttribute("href", /\/zh\/search\/$/);
});

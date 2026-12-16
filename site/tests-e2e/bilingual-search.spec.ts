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

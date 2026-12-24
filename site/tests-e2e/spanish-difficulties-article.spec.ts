import { expect, test } from "@playwright/test";

const path = "/personal/spanish/main-difficulties-for-chinese-speakers/";
const previous = "/personal/spanish/where-spanish-is-spoken-and-regional-differences/";
const topic = "Part 1, Chapter 1: Getting to Know Spanish and Planning Your Study";
const enTitle = "1.2 The Main Difficulties Chinese Speakers Meet in Spanish";
const zhTitle = "1.2 中文母语者学习西语的主要难点";
const site = "https://systemcraftlab.com";

test("Spanish Learning lists section 1.2 after 1.1 in the same chapter, and the two sections link to each other", async ({ page }) => {
  await page.goto("/personal/spanish/");
  const chapter = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: topic, exact: true }) });
  await expect(chapter).not.toContainText(zhTitle);
  const text = await chapter.innerText();
  expect(text.indexOf("1.1 Where Spanish")).toBeGreaterThan(-1);
  expect(text.indexOf(enTitle)).toBeGreaterThan(text.indexOf("1.1 Where Spanish"));
  await chapter.getByRole("link", { name: enTitle }).first().click();
  await expect(page).toHaveURL(new RegExp(`${path}(?:\\?lang=en)?$`));
  await expect(page.locator(".article-breadcrumbs")).toContainText(topic);
  for (const prefix of ["", "/zh"]) {
    await page.goto(prefix + previous);
    await page.locator(`.prose a[href="${prefix}${path}"]`).click();
    await expect(page).toHaveURL(new RegExp(`${prefix}${path}$`));
    await expect(page.locator(`.prose a[href="${prefix}${previous}"]`)).toHaveCount(1);
  }
});

test("section 1.2 switches language both ways and fits its figures and tables on desktop and phone", async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [lang, title] of [["en", enTitle], ["zh", zhTitle]] as const) {
      await page.goto(`${path}?lang=${lang}`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${site}/images/personal/spanish-difficulties/social-${lang}.png`);
      const images = page.locator(`.prose figure img[src*="/spanish-difficulties/"][src$="-${lang}.svg"]`);
      await expect(images).toHaveCount(3);
      for (const image of await images.all()) {
        await image.scrollIntoViewIfNeeded();
        await expect.poll(() => image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth)).toBe(720);
        const box = await image.boundingBox();
        expect(box && box.x >= 0 && box.x + box.width <= width + 1).toBe(true);
      }
      // Tables scroll inside their own region instead of being cut off by the page.
      expect(await page.locator(".prose table").evaluateAll(tables => tables.every(table => {
        const region = table.closest(".table-scroll");
        return (region ?? table).getBoundingClientRect().right <= innerWidth + 1 && (region !== null || table.scrollWidth <= table.clientWidth + 1);
      }))).toBe(true);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      // Markdown emphasis next to Spanish or Chinese punctuation must not leak asterisks.
      expect(await page.locator(".prose").innerText()).not.toContain("*");
    }
  }
  await page.goto(path);
  await page.locator("[data-lang-toggle]").first().getByRole("button", { name: "CN" }).click();
  await expect(page).toHaveURL(new RegExp(`/zh${path}$`));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(zhTitle);
  await page.locator("[data-lang-toggle]").last().getByRole("button", { name: "EN" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(enTitle);
});

test("answers to section 1.2 stay closed until the reader opens them", async ({ page }) => {
  await page.goto(path);
  const answers = page.locator(".prose details");
  await expect(answers).toHaveCount(1);
  await expect(answers.getByText("Mi amigo habla español.").first()).toBeHidden();
  await answers.locator("summary").click();
  await expect(answers.getByText("Mi amigo habla español.").first()).toBeVisible();
});

import { expect, test } from "@playwright/test";

const path = "/personal/spanish/where-spanish-is-spoken-and-regional-differences/";
const topic = "Part 1, Chapter 1: Getting to Know Spanish and Planning Your Study";
const enTitle = "1.1 Where Spanish Is Spoken and How It Varies by Region";
const zhTitle = "1.1 西班牙语的使用范围与地区差异";
const site = "https://systemcraftlab.com";

test("Spanish Learning is reachable from Personal Interest and lists section 1.1 under its chapter", async ({ page }) => {
  await page.goto("/personal/");
  const card = page.locator('.column-card[href="/personal/spanish/"]');
  await expect(card).not.toContainText("Coming soon");
  await card.click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Spanish Learning");
  const chapter = page.locator(".personal-topic").filter({ has: page.getByRole("heading", { name: topic, exact: true }) });
  await expect(chapter).toContainText(enTitle);
  await expect(chapter).not.toContainText(zhTitle);
  await chapter.getByRole("link", { name: enTitle }).first().click();
  await expect(page).toHaveURL(new RegExp(`${path}(?:\\?lang=en)?$`));
  await expect(page.locator(".article-breadcrumbs")).toContainText(topic);
});

test("section 1.1 switches language both ways and fits its figures and tables on desktop and phone", async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [lang, title] of [["en", enTitle], ["zh", zhTitle]] as const) {
      await page.goto(`${path}?lang=${lang}`);
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
      await expect(page.locator('meta[property="og:image"]')).toHaveAttribute("content", `${site}/images/personal/spanish-regions/social-${lang}.png`);
      const images = page.locator(`.prose figure img[src*="/spanish-regions/"][src$="-${lang}.svg"]`);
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

test("answers stay closed until the reader opens them", async ({ page }) => {
  await page.goto(path);
  const answers = page.locator(".prose details");
  await expect(answers).toHaveCount(1);
  await expect(answers.getByText("¿Vosotros tenéis un coche?").first()).toBeHidden();
  await answers.locator("summary").click();
  await expect(answers.getByText("¿Vosotros tenéis un coche?").first()).toBeVisible();
});

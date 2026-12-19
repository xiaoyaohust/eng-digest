import { expect, test } from "@playwright/test";

test("Chinese wallet diagrams reserve space for full-width characters", async ({ page }) => {
  await page.goto("/zh/system-design/digital-wallet/");
  const diagrams = page.locator(".prose .mermaid-diagram");
  await expect(diagrams).toHaveCount(5);

  // Check the exported width, independently of the browser's font fallback.
  // A missing-glyph font on the build runner can measure this label too narrowly
  // even when the same build runner can display the resulting SVG without overflow.
  for (const theme of ["light", "dark"]) {
    const clientLabelWidth = await diagrams.first()
      .locator(`svg.mermaid-${theme} g.node foreignObject`)
      .filter({ hasText: /^客户端$/ })
      .getAttribute("width");
    expect(Number(clientLabelWidth)).toBeGreaterThanOrEqual(47);
  }

  const clippedLabels = await diagrams
    .locator("svg:visible g.node foreignObject")
    .evaluateAll((labels) => labels.flatMap((element) => {
      const label = element as SVGForeignObjectElement;
      const content = label.firstElementChild;
      return content && content.scrollWidth > label.width.baseVal.value + 3
        ? [label.textContent]
        : [];
    }));
  expect(clippedLabels).toEqual([]);
});

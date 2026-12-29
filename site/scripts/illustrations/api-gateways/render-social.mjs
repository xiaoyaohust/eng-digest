import sharp from "sharp";

const [svg, png] = process.argv.slice(2);
const image = sharp(svg);
const { width, height } = await image.metadata();
if (width !== 1200 || height !== 630) {
  throw new Error(`Expected 1200 × 630 artwork, got ${width} × ${height}`);
}
await image.png().toFile(png);

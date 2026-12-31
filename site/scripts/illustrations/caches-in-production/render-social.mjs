import sharp from "sharp";
import { fileURLToPath } from "node:url";

const site = new URL("../../../", import.meta.url);
for (const [lang, suffix] of [["en", ""], ["zh", ".zh-CN"]]) {
  const source = fileURLToPath(new URL(`.cache/caches-in-production/social-${lang}.svg`, site));
  const destination = fileURLToPath(new URL(`public/social/caches-in-production${suffix}.png`, site));
  const { width, height } = await sharp(source).png().toFile(destination);
  if (width !== 1200 || height !== 627) throw new Error(`Unexpected social card size: ${width}x${height}`);
}

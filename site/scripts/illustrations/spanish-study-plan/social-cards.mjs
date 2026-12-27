// Run from site/ with the temporary card directory produced by generate.py.
import path from "node:path";
import sharp from "sharp";

const source = process.argv[2];
const destination = "public/images/personal/spanish-study-plan";

for (const language of ["en", "zh"]) {
  await sharp(path.join(source, `social-${language}.svg`))
    .png()
    .toFile(path.join(destination, `social-${language}.png`));
}

# Hemudu and Majiabang illustrations

From `site/`, with Python fonttools and the site's npm and Chromium dependencies installed:

```sh
python scripts/illustrations/hemudu-majiabang/generate.py
node scripts/illustrations/hemudu-majiabang/social-cards.mjs
```

The five original SVG plates use the shared series renderer to outline the bundled Noto Sans SC. Markers on the schematic map show approximate site positions against modern waterways. The dashed line indicates the direction of ancient tidal reach in the Yao River valley. House sections, field shapes, and artifact drawings are schematic. The chronology shows contact without assuming direct descent from the earlier sites.

The social cards use the same original timber house, canoe, and field scene. The script verifies the composition and Chromium's use of the local Noto Serif SC font for all visible text before saving each 1200 × 630 card.

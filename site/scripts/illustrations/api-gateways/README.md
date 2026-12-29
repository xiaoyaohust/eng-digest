# API gateway field note artwork

Each figure uses one layout for English and Simplified Chinese. The generator
uses the Canvas and font checks from the [Server-Sent Events figures](../server-sent-events/README.md).
All text, including the share-card artwork, is drawn with Noto Sans SC glyph
paths. A missing glyph or a label wider than its box stops generation.

Run from `site/` with the two Noto Sans SC font files and Python packages
described in the linked README, plus the site's installed npm dependencies.

```sh
python scripts/illustrations/api-gateways/generate.py /path/to/fonts
```

The script writes the four pairs in `public/images/field-notes/api-gateways/`
and rasterizes the two 1200 × 630 share cards to `public/social/` using Sharp.

| Figure | File | Shows |
| --- | --- | --- |
| 1 | `edge-stack-{en,zh}.svg` | Public edge roles and internal workload traffic |
| 2 | `data-control-{en,zh}.svg` | Filter pipeline and feedback during configuration rollout |
| 3 | `auth-quota-{en,zh}.svg` | Local and remote identity and quota checks, with failure policy |
| 4 | `bff-cells-{en,zh}.svg` | Client-specific response assembly and independent gateway deployments |

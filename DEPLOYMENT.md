# Deployment Guide — Astro + GitHub Pages

The public site is built from `site/` and deployed by GitHub Actions. Do not configure Pages
to publish the repository root: root-branch publishing is the legacy Digest-only site.

## One-time GitHub Pages setup

1. Open <https://github.com/xiaoyaohust/eng-digest/settings/pages>.
2. Under **Build and deployment → Source**, select **GitHub Actions**.
3. Do not select `main` / `(root)`.

## Custom domain

The site is served at <https://systemcraftlab.com/>, from the **root** of that domain.
`xiaoyaohust.github.io/eng-digest/` 301-redirects to it.

Two things have to agree, or the site deploys broken:

1. **Settings → Pages → Custom domain** is `systemcraftlab.com`, and the apex A records point
   at GitHub's `185.199.108–111.153`.
2. **`BASE_PATH` is `/`** (the default in `site/astro.config.mjs`). A custom domain serves the
   site from the root, so the project-site base `/eng-digest` no longer applies.

Getting (2) wrong is silent and total: Astro emits every asset as `/eng-digest/_astro/….css`,
which 404s on the new domain, and the whole site renders as unstyled HTML with working links.
The build itself still succeeds, and `check-internal-links` still passes, because both are
consistent with the *configured* base — they cannot know where the site is actually served.

`site/public/CNAME` is published with the site so the custom domain survives a Pages settings
reset. Keep it in sync with the domain above.

## Cloudflare proxy and asset caching

DNS for `systemcraftlab.com` is on Cloudflare. GitHub Pages sends `cache-control: max-age=600`
for every file and the header cannot be changed there, so even the content-hashed bundles under
`/_astro/` would otherwise be revalidated by returning visitors every ten minutes. Proxying the
domain through Cloudflare lets a Cache Rule give those files a one-year lifetime:

1. **SSL/TLS → Overview**: set the mode to **Full**. *Flexible* loops forever, because GitHub
   Pages redirects HTTP to HTTPS. *Full (strict)* would take the site down if GitHub's origin
   certificate ever lapsed while proxied; *Full* still encrypts to the origin and tolerates that.
2. **DNS → Records**: switch the four apex `A` records and the `www` `CNAME` to **Proxied**
   (orange cloud).
3. **Caching → Cache Rules → Create rule**, named "Hashed Astro assets":
   - When: *Hostname* equals `systemcraftlab.com` **and** *URI Path* starts with `/_astro/`
   - Cache eligibility: **Eligible for cache**
   - Edge TTL: **Ignore cache-control header and use this TTL**, 1 year
   - Browser TTL: **Override origin and use this TTL**, 1 year
4. Leave **Web Analytics → automatic setup** off: the beacon is already in `BaseLayout`, and
   enabling injection would count every page view twice.

This is safe only because Astro puts a content hash in every filename under `/_astro/`, so a
changed file is always a new URL. Do not widen the rule: HTML and `/pagefind/` entry files keep
their names across deploys and must stay on the short origin TTL so a deploy shows up promptly.

To check it, request any bundle twice:

```bash
curl -sI https://systemcraftlab.com/_astro/<file>.css | grep -iE 'cache-control|cf-cache-status'
# expect: cache-control: max-age=31536000 and, on the second request, cf-cache-status: HIT
```

To roll back, switch the DNS records back to **DNS only** (grey cloud).

## What deploys

- A human push to `main` runs `.github/workflows/deploy-site.yml`.
- The daily schedule runs `.github/workflows/daily-digest.yml`, commits new source artifacts,
  then calls the same reusable site deployment in that workflow run.
- `.github/workflows/build-deploy-site.yml` installs Node, validates content, builds Astro,
  creates the Pagefind index, checks internal links, uploads the artifact, and deploys Pages.

The scheduled workflow intentionally does not run on every push. This prevents it from racing
the normal website deployment and avoids generating a Digest for ordinary content edits.

## Local production check

Node 22.19 or newer is required; `npm ci` refuses to run on anything older
(`engines` in `site/package.json`, enforced by `engine-strict` in `site/.npmrc`).

```bash
cd site
npm ci
npx playwright install chromium   # the build renders Mermaid diagrams in headless Chromium
npm test
npm run check
npm run build
npm run preview
```

`npm run build` imports `../digests/*.md`, builds all static pages, generates search,
and copies `rss.xml`. Old `/digests/digest-YYYY-MM-DD.html` URLs point to the dated
Astro archive through a small static redirect. The corresponding `.md` URLs still
serve the original Markdown. The build fails if a generated page contains a broken
internal link.

The build also checks canonical URLs, Open Graph URLs, LinkedIn/Copy link targets,
and sitemap entries. Site links must use the configured origin and trailing slashes
for pages. Historical `/interviews/` bookmarks still redirect to `/field-notes/`;
new internal links should point directly to `/field-notes/`. Existing domain and
GitHub Pages redirects remain managed by the hosting service.

### Performance regression checks

`npm run test:e2e` runs functional tests first, then a single-worker performance
project against the same production build. To run only that project locally:

```bash
cd site
npm run test:performance
```

It covers desktop/mobile first and repeat visits to the homepage, founder anchor,
AI index, and articles with/without formulas. Chromium uses a 2x CPU slowdown,
100ms latency, and 1.5Mbps download limit. Each measured visit must have CLS <= 0.1
and LCP <= 2.5s. JSON attachments include layout-shift sources and timings; these
controlled lab measurements are not field percentiles from Cloudflare. The external
analytics beacon is blocked only in the performance measurements, not on the site.

Additional checks delay the portrait response, verify diagram dimensions across
themes, and check that math-free articles request no KaTeX assets. No fixed height
is imposed on the founder biography. Layout styles remain render-blocking in the
head; analytics and client-side features are unchanged.

KaTeX is rendered to HTML/MathML at build time. The math plugin records whether the
parsed article contains formulas; only those AI articles link its stylesheet.
`prepare-math-assets` (part of `predev` and `prebuild`) copies the installed KaTeX
CSS and fonts into a generated, versioned `/vendor/katex/<version>/` directory.
Fonts stay self-hosted and retain their relative paths. Do not restore an
unconditional CSS import in the AI route or preload every math font globally.
After changing a Markdown rendering plugin locally, run `npx astro sync --force`
before rebuilding: Astro can otherwise reuse rendered content from its old cache.
CI starts with a fresh content cache.

The deployment defaults are:

- `SITE_URL=https://systemcraftlab.com`
- `BASE_PATH=/`

Set both environment variables to deploy elsewhere. A GitHub Pages *project* site (served at
`<user>.github.io/<repo>/`) needs `BASE_PATH=/<repo>`; a root domain or user site needs `/`.

## Weekly email subscription

The Digest pages include a provider-neutral newsletter form. Add a GitHub Actions repository
variable named `PUBLIC_NEWSLETTER_FORM_URL` containing the public POST endpoint from your
newsletter provider. Astro reads it at build time. Without this variable the component
deliberately shows an RSS subscription link instead of a form that cannot deliver email.

For Buttondown, create a newsletter and use this value, replacing the final segment with your
Buttondown username:

```text
https://buttondown.com/api/emails/embed-subscribe/YOUR-BUTTONDOWN-USERNAME
```

Then open the repository's **Settings → Secrets and variables → Actions → Variables**, create
`PUBLIC_NEWSLETTER_FORM_URL`, and run **Deploy Site**. No source-code change is required. For
local verification, copy `site/.env.example` to `site/.env` and set the same value.

## Publishing content

Add or edit Markdown/MDX under one of these directories, then commit and push:

- `site/src/content/system-design/`
- `site/src/content/coding/`
- `site/src/content/field-notes/`
- `site/src/content/ai/` — AI Foundations, with manual topic and reading order
- `site/src/content/science/`
- `site/src/content/interviews/`

No database or server migration is involved. See `docs/CONTENT_GUIDE.md` for schemas.

## Troubleshooting

### Sharing an English or Chinese article

Articles with a published translation have separate static URLs. For example,
`/personal/china-history/stratigraphy-dating-and-past-environments/` is English,
and `/zh/personal/china-history/stratigraphy-dating-and-past-environments/` is Chinese.
Each HTML file contains its own title, description, Open Graph image, locale,
canonical URL, and reciprocal language links. Readers can switch languages;
the address bar, Copy link button, LinkedIn link, and copied summary follow
the selected language. Older `?lang=zh` links still open the translation and
normalize to its static URL when JavaScript runs.

To share Chinese on WeChat, switch to CN and use **复制中文链接**, or copy the
resulting `/zh/…/` address. A crawler requesting the old English URL with
`?lang=zh` still receives English HTML because GitHub Pages serves static files.
Previously sent messages or cached previews are controlled by the sharing app;
share the new Chinese URL rather than expecting an old preview to update.

The build generates translated PNGs from translation frontmatter. Optional
`socialTitle` and `socialDescription` fields in the translation can shorten the
card text without changing the article title or description. The bundled
Chinese font is used only during image generation and is not served to readers.

### The live site still shows “Engineering Daily Digest Archive”

Pages is still using the old branch-based deployment. Change **Settings → Pages → Source** to
**GitHub Actions**, then run **Deploy Site** manually or push a commit.

### The live site renders as unstyled HTML

`BASE_PATH` does not match where the site is served. Load the page, view source, and look at
a stylesheet `href`: if it starts with `/eng-digest/_astro/` but the site is served from the
root of a domain, the base is wrong. Fix the default in `site/astro.config.mjs` (and the
matching default in `site/scripts/check-internal-links.mjs`) and redeploy.

### The Astro workflow fails before build

Open the failed **Deploy Site** run and inspect the `deploy / build` job. Content schema and
TypeScript failures are intentionally blocking. The workflow uses Node 22 because Astro 7
requires Node 22.12 or newer.

### A fresh daily Digest was committed but is not live

Inspect the `deploy` job inside the same **Daily Engineering Digest** run. The bot commit does
not need to trigger a second workflow; the daily workflow deploys the new commit itself.

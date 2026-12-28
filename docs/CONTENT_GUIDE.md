# Content Guide

Adding an article to an existing section or registered science project requires a Markdown
(or MDX) file, a commit, and a push; no database migration is needed. A new science project
also needs the small project-registry update described below.

## Listing order

Navigation, homepage tracks, and footer share a fixed order: System Design, AI Foundations,
Engineering Field Notes, Engineering Digest, Computing for Science, then Coding. Lab remains
a separate tool after the content sections. Change `site/src/data/contentSections.ts` to edit
this order; module codes are stable identifiers and do not control placement.

Topic groups and science projects are ordered by their newest published article. Articles
inside each group, science project, or flat Coding list appear newest first, using frontmatter
`date`. The optional `updated` field does not move older articles up the list. For equal
publication dates, article IDs and group names provide deterministic alphabetical tie-breakers.
Use a full ISO date/time in `date` if the order of multiple same-day publications matters.
Drafts are excluded before grouping. Digest days, weeks, months, and years also list newest first.

## Adding a System Design article

Create `site/src/content/system-design/<slug>.md`:

```yaml
---
title: "Design a Distributed Rate Limiter"
description: "How to design and scale a distributed rate limiter in a system design interview."
date: 2026-09-15
updated: 2026-09-15       # optional
tags:
  - distributed-systems
  - redis
topic: "Traffic Management" # optional — groups the article on the System Design index
level:                     # optional
  - senior
  - staff
companies:                 # optional
  - stripe
featured: true              # optional, default false — shows on the homepage
draft: false                 # optional, default false — true hides it from all listings
practice:                    # optional — enables Interview Question Mode
  - question: "How would you make the shared counter update atomic?"
    topic: "Consistency"      # optional — used by the weak-topic practice summary
    hint: "Think about where the read-modify-write operation executes."
    answer: "Use a Redis Lua script so increment, expiry, and checking are atomic."
---
```

Suggested (not required) sections: Problem, Requirements (Functional / Non-Functional),
Capacity Estimation, API Design, Data Model, High-Level Design, Deep Dive, Scaling,
Reliability and Failure Handling, Trade-offs, Interviewer Follow-up Questions, Common
Mistakes, Summary. Omit whatever doesn't apply — the schema in `site/src/content.config.ts`
doesn't require any of them.

## Adding a Coding article

Create `site/src/content/coding/<slug>.md`:

```yaml
---
title: "LRU Cache"
description: "Implementation, complexity analysis, and common interview follow-ups."
date: 2026-09-15
difficulty: medium          # optional: easy | medium | hard
patterns:                   # optional
  - hash-map
  - doubly-linked-list
languages:                  # optional
  - python
  - java
tags:
  - data-structures
featured: false
draft: false
practice:                    # optional — enables Interview Question Mode
  - question: "Why is a doubly linked list needed?"
    topic: "Data Structures"  # optional
    hint: "Consider removing an arbitrary node in O(1)."
    answer: "Its previous and next pointers let a known node be unlinked in O(1)."
---
```

Suggested sections: Problem, Key Insight, Approach, Complexity, Implementation, Walkthrough,
Edge Cases, Alternative Solutions, Interview Follow-ups.

## Adding an Engineering Field Note

Create `site/src/content/field-notes/<slug>.md` with the usual `title`, `description`,
`date`, and `tags`, plus a **required, manually chosen** `topic`:

```yaml
---
title: "Stateless vs Stateful: Where Does the State Live?"
description: "How to choose the right state boundary for a service."
date: 2026-09-30
topic: "System Design Fundamentals"
tags:
  - distributed-systems
featured: true
draft: false
---
```

The Field Notes index groups articles by the exact `topic` string. It does not infer a
category from title or tags. Use the same spelling and capitalization to join an existing
group, or enter a new topic to create one. `npm run check` rejects a missing or blank topic.

Current series include `System Design Fundamentals`, `Computer Networking Fundamentals`, and
`What Happens During a Web Request` (一个 Web 请求究竟经历了什么). Add the Chinese name of a new
topic to `site/src/data/fieldNotes.ts`; the index and the Chinese article breadcrumbs show it.
For the networking series, set `topic: "Computer Networking Fundamentals"`; this creates
or joins its own group without changing the existing system-design articles.

## Adding an AI Foundations section

Create `site/src/content/ai/<slug>.md`:

```yaml
---
title: "Your section title"
description: "The concept and skills taught by this section."
date: 2026-10-24
topic: "From Real-World Problems to AI Tasks"
order: 2
lang: en
socialTitle: "A Short English Share Title"
socialDescription: "A short description for the share image."
tags: [artificial-intelligence, machine-learning]
draft: false
---
```

`topic`, positive integer `order`, `socialTitle`, and `socialDescription` are required.
The index groups by the manually entered topic and lists topics and articles newest first.
Use `Introduction to AI` for the introductory series and
`From Real-World Problems to AI Tasks` for task-definition sections. These are manually
assigned names, not inferred categories. Reuse the exact spelling to join an existing
group, or enter another name to create one. Topic links and article breadcrumbs point
back to the corresponding group on `/ai/`. Changing a topic does not change an article's
URL or publication date.
The Start reading link and article previous/next links follow the teaching sequence using
`order` rather than publication date. Use distinct order values across the library;
the first published section uses 1. `lang` defaults to `en` and also accepts `zh-CN`.
The URL is `/ai/<slug>/`. Published sections enter the homepage, tags, search, related
articles, and sitemap automatically. Share cards use the shorter English social text.

State essential prerequisites, work through a concrete example, and label synthetic data.
Execute code before describing output as verified. Include takeaways, exercises, and separate
answer guidance. Do not invent section numbers or links to unwritten material.

AI Foundations supports display equations in explicit `math` fences containing LaTeX:

````md
```math
L(t) = \frac{1}{n}\sum_{i=1}^{n}\mathbf{1}[\hat{y}_t(x_i) \ne y_i]
```
````

Equations render to HTML and accessible MathML at build time, using locally bundled KaTeX
styles and fonts. Invalid formulas fail the build. Ordinary dollar amounts remain text;
single-dollar inline math and `\(...\)` delimiters are not enabled. Use inline code for
short variable names in prose.

## Adding a Computing for Science research note

Create `site/src/content/science/<slug>.md` and assign its project manually:

```yaml
---
title: "Your research article title"
description: "What was measured, and what remains uncertain."
date: 2026-10-11
project: eclipse-atlas
lang: en
tags: [astrophysics, scientific-computing]
socialTitle: "Eclipse Atlas: Your Research Title"
socialDescription: "An English caption for the generated share artwork."
draft: false
---
```

The article appears at `/science/eclipse-atlas/<slug>/`, inside the **Eclipse Atlas**
project under **Computing for Science**. It also appears on the homepage, tag pages,
sitemap, and English search index at `/search/`.

For another project, add its ID to `scienceProjectIds` and its manually chosen name and
description to `site/src/data/scienceProjects.ts`. The schema rejects unregistered projects.
The section and project pages show only projects with published notes, so drafts do not
create empty public project pages. Adding an article to an existing project needs no code change.

`socialTitle` and `socialDescription` control only the PNG artwork, allowing shorter
text on the share image while preserving the full article title in metadata.
Put measured figures under `site/public/science/`
and give their source, units, uncertainty, and whether they describe observations or simulations.
Scientific claims should have dated evidence and distinguish measured results from forecasts.

## Adding a Personal Interest article

Create `site/src/content/personal/<slug>.md` and choose its column with `category`:

| `category`      | Column                     |
| --------------- | -------------------------- |
| `china-history` | A General History of China |
| `history-talks` | History Talks              |
| `spanish`       | Spanish Learning           |
| `travel`        | Travel Blog                |

```yaml
---
title: "The Qin Unification"
description: "How a frontier state unified China in 221 BCE."
date: 2026-11-20
category: china-history
lang: en            # or zh-CN if the article is written in Chinese
tags: [chinese-history, qin-dynasty]
socialTitle: "The Qin Unification"   # short title for the share card
socialCover:                         # figure for the share card, see "Share cards"
  src: /images/personal/qin/terracotta-army.webp
draft: false
---
```

The article appears at `/personal/<category>/<slug>/`, in its column and on tag pages.
All four column pages exist even before their first article. Columns are registered in
`site/src/data/personal.ts`; add an ID there to create a new one.
Each column also sets the cover `color` and one-character `seal` of its book there.

Everything under `/personal/` uses the heritage skin in `site/src/styles/heritage.css`
(paper, ink, indigo, and cinnabar seals) instead of the engineering look. A new page in
this section needs `skin="heritage"` on its layout and an import of that stylesheet.

## Adding a Chinese (or English) translation of any article

Every article page, in every section, gets an **EN / CN** switch as soon as a translation
file exists for it. Articles without one look exactly as before.

Put the translation at `site/src/content/translations/<section>/<article id>.md`, where
the article id is the original file name without `.md`:

| Original article                                              | Translation file                                           |
| ------------------------------------------------------------- | ---------------------------------------------------------- |
| `content/field-notes/tcp-three-way-handshake.md`              | `content/translations/field-notes/tcp-three-way-handshake.md` |
| `content/system-design/<id>.md`, `coding/`, `ai/`, `interviews/` | `content/translations/<same folder>/<id>.md`             |
| `content/science/<id>.md` (any project)                       | `content/translations/science/<id>.md`                     |
| `content/personal/<id>.md` (any column)                       | `content/translations/personal/<id>.md`                    |
| Daily digest `/eng-digest/<date>/`                            | `content/translations/eng-digest/<date>.md`                |
| Weekly digest `/eng-digest/weekly/<week>/`                    | `content/translations/eng-digest/weekly/<week>.md`         |

```yaml
---
title: "TCP 三次握手：状态、延迟与故障"
description: "为什么 TCP 需要三条握手报文……"
lang: zh-CN         # default; use en for the English version of a Chinese article
draft: false
---

正文使用和原文相同的 Markdown，Mermaid 图、数学公式、代码块都可以用。
```

The switch appears under the article header and again at the end of the article. It swaps
the title, description, table of contents, and body; tags, dates, practice questions, and
previous/next links stay shared. The reader's choice is remembered for other articles, and
a link can choose the language with `?lang=zh` or `?lang=en`. A translation whose `lang`
matches the original article's language is ignored.

## Adding an Interview Experience article

Create `site/src/content/interviews/<slug>.md`:

```yaml
---
title: "Staff System Design Interview Notes"
description: "Notes and lessons from a Staff-level system design interview."
date: 2026-09-15
company: "Some Company"     # optional
level: "Staff"                # optional
rounds:                        # optional, freeform
  - system-design
  - behavioral
tags:
  - staff
  - system-design
draft: false
---
```

All fields beyond `title`/`description`/`date`/`tags`/`draft`/`featured` are optional — not
every interview experience has the same shape (coding vs. behavioral vs. leadership rounds).
Don't invent details; write what actually happened.

## Images

Put image files under `site/public/images/` and reference them with an absolute path built
from the site base, e.g. in Markdown:

```md
![Architecture diagram](/images/architecture-diagram.png)
```

The current custom domain serves from `/`, so public assets use root-relative paths. Astro
components use `withBase()` when links must also support a GitHub project-site base.

## Share cards

Every published article automatically receives a 1200×627 PNG share card per language
during `npm run build`, written to `public/social/auto/`. LinkedIn, WeChat, and other apps
show it when someone shares the link. The card pairs a figure from the article with
`socialTitle` (or `title`). The figure is chosen in this order:

1. `socialCover` in the article's frontmatter.
2. The first local image in the body with a path starting with a single `/`.
   Examples in code blocks, inline code and HTML comments are ignored.
3. The Mermaid diagram that stays most legible at card size. Flowcharts may be turned
   to run the other way.
4. With no figure at all, a text card.

Choose the cover deliberately for Personal Interest articles:

```yaml
socialCover:
  src: /images/personal/sea-peoples/naval-relief.webp   # must be used in the article body
  crop: [0.45, 0, 0.55, 1]   # optional: left, top, width, height as fractions of the image
  fit: cover                 # optional: cover fills the frame, contain shows everything
```

The crop must have positive width and height and fit entirely within the image.
The frame is 760×627, close to 6:5. Prefer a photograph, painting, or map with one clear
subject, because the card is often seen at thumbnail size. Crop away a diagram's own title
and captions. Photographs default to `cover`, SVG and PNG figures to `contain`.

Set `socialCover` only in the original article. The translated card uses the figure at the
same position in the translation, so both versions need the same figures in the same order.
Keep `socialTitle` short in both files. A `src` that is not in the body fails the build.

Run `npm run generate-social-cards` in `site/` and look at
`public/social/auto/<section>/<slug>.png` and `<slug>.zh-CN.png` before publishing.
Unchanged cards are skipped. Set `SOCIAL_CARDS_FORCE=1` to redraw them. To
replace the card with bespoke art, add `socialImage: { src, alt, width, height }`.

## Mermaid diagrams

Fenced ` ```mermaid ` blocks render as diagrams automatically:

````md
```mermaid
flowchart LR
Client --> API
API --> Redis
API --> Service
Service --> Database
```
````

Rendering happens at build time. Each diagram ships as a light SVG and a dark SVG, selected
by the page theme. Diagrams remain visible with JavaScript disabled; invalid diagrams fail
the build. Large diagrams have a keyboard-focusable horizontal scroll container.

## Tags

Any string under `tags:` in frontmatter works — no tag needs to be registered anywhere.
`/tags/<tag>/` pages are generated automatically at build time for every tag that appears on
at least one non-draft article. Tag URLs are slugified (lowercased, non-alphanumeric runs
collapsed to a single `-`).

## Drafts

Set `draft: true` to keep working on an article without it appearing in any listing, the
homepage, tag pages, or search. Draft pages are excluded entirely (`getStaticPaths` filters
them out), so they don't build a public URL either.

## Frontmatter validation

`site/src/content.config.ts` defines a Zod schema per collection. `npm run check` (also run in
CI) fails the build if a required field is missing or a field has the wrong type — check there
first if a new article won't build.

## Interview Question Mode

Add a `practice` list to any System Design, Coding, or Interview Experience frontmatter. Each
entry requires `question`, `hint`, and `answer`; `topic` is optional. Practice Mode 2.0 adds
per-question hints and answers, self-rating, a timer, random order, saved questions, a score,
and a weak-topic summary. Results stay in browser `localStorage`; no account, database, or
additional route is involved.

## Engineering Digest content

Digest pages under `/eng-digest/` are **not** manually authored — they're generated from
`digests/digest-YYYY-MM-DD.md`, which the `eng_digest` Python pipeline writes on its own
schedule. Don't add files to `site/src/content/generated-digests/` directly; it's rebuilt by
`npm run import-digests` on every build and is gitignored.

Weekly reports under `/eng-digest/weekly/` are generated automatically during the same import
step. The build de-duplicates daily articles by URL, classifies them with a deterministic topic
taxonomy, and writes the generated collection to `site/src/content/generated-weekly/`. Do not
edit that directory by hand.

The daily index is paginated at 24 entries and automatically creates year/month archive URLs.
Weekly email signup is provider-neutral: set `PUBLIC_NEWSLETTER_FORM_URL` at build time to the
public POST endpoint from your newsletter service. Until configured, the component offers RSS
instead of displaying a form that cannot deliver email.

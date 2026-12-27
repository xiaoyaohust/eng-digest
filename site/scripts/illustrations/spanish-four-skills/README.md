# Spanish four skills illustrations

Three original figures in English and Simplified Chinese accompany
`training-listening-speaking-reading-writing-together.md`, section 1.3 of
*Spanish from Zero to Advanced* in the Spanish Learning column. Text is
outlined into paths so the figures render the same without an installed CJK
font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The drawing helpers are imported from `../spanish-regions/generate.py`, and the
font folder is the one described in `../spanish-regions/README.md`. The fonts
are not committed. Output goes to
`site/public/images/personal/spanish-four-skills/`. The script stops if a label
would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/spanish-four-skills/social-cards.mjs`.

## What the figures show

- `gaps`: three habits that leave a skill out, and a repair for each that uses
  the same sentence.
- `loop`: the original café dialogue of the lesson passing through the four
  steps, with a checkpoint for each step.
- `session`: the 20 minutes given in the lesson, 5, 6, 4, 4, and 1, drawn to
  scale.

The four steps, checkpoints, and minutes are the book's own suggestions.

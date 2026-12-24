# Spanish difficulties illustrations

Three original figures in English and Simplified Chinese accompany
`main-difficulties-for-chinese-speakers.md`, section 1.2 of
*Spanish from Zero to Advanced* in the Spanish Learning column. Text is
outlined into paths so the figures render the same without an installed CJK or
phonetic font.

Run `python generate.py <font folder>` with `fonttools` and `brotli` installed.
The drawing helpers are imported from `../spanish-regions/generate.py`, and the
font folder is the one described in `../spanish-regions/README.md`. The fonts
are not committed. Output goes to
`site/public/images/personal/spanish-difficulties/`. The script stops if a
label would overflow its box or the frame.

The two 1200x630 social cards are rendered afterwards from `site/` with
`node scripts/illustrations/spanish-difficulties/social-cards.mjs`.

## What the figures show

- `marks`: one Chinese sentence and its Spanish counterpart, with the marks for
  stress, gender and number, and person.
- `sounds`: one common word for each vowel, and *pero* and *perro* for /ɾ/ and
  /r/. The vowel system and the *pero* / *perro* contrast follow the
  pronunciation inventory for A1 and A2 in the *Plan curricular del Instituto
  Cervantes*. The word initial /r/ follows the *Diccionario panhispánico de
  dudas* of the RAE and ASALE. The curves are schematic, not measurements.
- `week`: the practice card given in the lesson.

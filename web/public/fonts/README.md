# Fonts

Self-hosted, Latin subset, woff2. Both families are under the SIL Open Font License 1.1 (licence
texts beside this file).

| File | Family | Source |
|---|---|---|
| piazzolla-latin-opsz-normal.woff2 | Piazzolla, variable weight and optical size | google/fonts `ofl/piazzolla` (8 Dec 2026), cut to Latin |
| piazzolla-latin-opsz-italic.woff2 | Piazzolla Italic, variable weight and optical size | google/fonts `ofl/piazzolla` (8 Dec 2026), cut to Latin |
| instrument-sans-latin-wght-normal.woff2 | Instrument Sans, variable weight | @fontsource-variable/instrument-sans 5.3.0 |

Piazzolla carries the reading and the display (optical size makes the large titles and the small
body text both look right). Instrument Sans is only for small labels.

Piazzolla was cut to the Latin set with fontTools 4.69.1 and brotli 1.2.1 (the versions
`scripts/draw-logo.py` pins):

    uv run --no-project --with fonttools==4.69.1 --with brotli==1.2.1 python -I -m fontTools.subset \
      "Piazzolla[opsz,wght].ttf" --flavor=woff2 --layout-features='*' \
      --unicodes="U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD"

The Latin subset covers U+0000–00FF and general punctuation. Characters outside it (the rupee
sign ₹ among them) fall back to the system font.
Upstream: https://github.com/huertatipografica/piazzolla and https://github.com/Instrument/instrument-sans.

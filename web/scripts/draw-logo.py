# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""Draws Pry's logo, icons and social cards as SVG, from the site's own fonts.

The mark is an italic P with a coral full stop; the wordmark is "Pry." set like the masthead.
Letters are turned into outlines, so the files look the same everywhere, with no font to load.
Writes public/favicon.svg, public/logo.svg, public/logo-dark.svg and the source art for the PNGs
in scripts/art/; then run `node scripts/make-images.mjs` to turn that art into public/*.png.

Run from web/:  uv run scripts/draw-logo.py
Run again after changing the name or tagline in src/site.config.ts, or the colours below.
"""

import re
from html import escape
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

WEB = Path(__file__).resolve().parent.parent
FONTS = WEB / "public" / "fonts"
ART = WEB / "scripts" / "art"

# The site's tokens (src/styles/site.css): light paper and ink, the dark ink, coral in both modes.
PAPER, INK, MUTE, LINE = "#ffffff", "#17181c", "#6e7079", "#ebebee"
INK_D, PAPER_D = "#ececef", "#0f1013"
CORAL, CORAL_D = "#eb4f3b", "#ff6b57"


class Face:
    """One instance of a variable font: glyph outlines and advances, in font units."""

    def __init__(self, file: str, **axes: float):
        font = TTFont(FONTS / file)
        have = {a.axisTag for a in font["fvar"].axes}
        font = instantiateVariableFont(font, {k: v for k, v in axes.items() if k in have})
        self.upm = font["head"].unitsPerEm
        self.glyphs = font.getGlyphSet()
        self.cmap = font.getBestCmap()
        self.hmtx = font["hmtx"]

    def name(self, ch: str) -> str:
        name = self.cmap.get(ord(ch))
        if name is None:
            raise ValueError(f"{ch!r} is not in this font's subset")
        return name

    def outline(self, ch: str) -> str:
        pen = SVGPathPen(self.glyphs)
        self.glyphs[self.name(ch)].draw(pen)
        return pen.getCommands()

    def bounds(self, ch: str) -> tuple[float, float, float, float]:
        pen = BoundsPen(self.glyphs)
        self.glyphs[self.name(ch)].draw(pen)
        return pen.bounds or (0, 0, 0, 0)

    def advance(self, ch: str) -> int:
        return self.hmtx[self.name(ch)][0]

    def glyph(self, ch: str, x: float, base: float, size: float, fill: str, k: float = 1.0) -> str:
        """One letter with its origin at (x, baseline); k scales it about its own centre."""
        if ch == " ":
            return ""
        s = size / self.upm
        d = self.outline(ch)
        if k == 1.0:
            return f'<path transform="translate({x:.2f} {base:.2f}) scale({s:.5f} {-s:.5f})" d="{d}" fill="{fill}"/>'
        x0, y0, x1, y1 = self.bounds(ch)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return (
            f'<path transform="translate({x + cx * s:.2f} {base - cy * s:.2f}) '
            f'scale({s * k:.5f} {-s * k:.5f}) translate({-cx:.1f} {-cy:.1f})" d="{d}" fill="{fill}"/>'
        )

    def width(self, text: str, size: float, track: float = 0) -> float:
        return sum(self.advance(c) for c in text) * size / self.upm + track * size * max(len(text) - 1, 0)

    def text(self, text: str, x: float, base: float, size: float, fill: str, track: float = 0) -> str:
        out = []
        for ch in text:
            out.append(self.glyph(ch, x, base, size, fill))
            x += self.advance(ch) * size / self.upm + track * size
        return "".join(out)

    def wrap(self, text: str, size: float, width: float) -> list[str]:
        lines, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and self.width(trial, size) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + ([line] if line else [])


# Piazzolla's optical sizes run from 8 to 30; 30 is its display cut.
MARK = Face("piazzolla-latin-opsz-italic.woff2", wght=600, opsz=16)  # sturdy enough for 16px
NAME = Face("piazzolla-latin-opsz-italic.woff2", wght=450, opsz=30)  # as the masthead
ITALIC = Face("piazzolla-latin-opsz-italic.woff2", wght=400, opsz=24)
ROMAN = Face("piazzolla-latin-opsz-normal.woff2", wght=380, opsz=30)
LABEL = Face("instrument-sans-latin-wght-normal.woff2", wght=500)

DOT_GAP = -110  # font units between the P's advance and the dot: the dot sits just past the bowl
DOT_SCALE = 1.25  # a fuller dot, so it still shows at 16px
# Piazzolla's y and full stop both carry wide side space; the stop is pulled in to sit just past the y,
# as the masthead does with .name-stop in site.css.
NAME_STOP_GAP = -0.07


def mark(fg: str, coral: str, box: float = 64, size: float = 56) -> str:
    """The P and its full stop, centred in a box-unit square."""
    s = size / MARK.upm
    x0, y0, x1, y1 = MARK.bounds("P")
    dot_x = MARK.advance("P") + DOT_GAP
    right = max(x1, dot_x + MARK.bounds(".")[2] * DOT_SCALE) * s
    x = (box - (right - x0 * s)) / 2 - x0 * s
    base = (box + (y1 - y0) * s) / 2 + y0 * s
    return MARK.glyph("P", x, base, size, fg) + MARK.glyph(".", x + dot_x * s, base, size, coral, DOT_SCALE)


def svg(w: float, h: float, body: str, view: str | None = None, title: str | None = None) -> str:
    t = f"<title>{escape(title)}</title>" if title else ""
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" viewBox="{view or f"0 0 {w:g} {h:g}"}">{t}{body}</svg>\n'


def wordmark(name: str, fg: str, coral: str, size: float, x: float = 0, base: float = 0) -> tuple[str, float]:
    """The name set like the masthead (italic, tracked in), then the coral full stop. Returns (svg, width)."""
    s = size / NAME.upm
    track = -0.045 * size
    left = x - NAME.bounds(name[0])[0] * s
    out, pen = "", left
    for ch in name:
        out += NAME.glyph(ch, pen, base, size, fg)
        pen += NAME.advance(ch) * s + track
    pen += NAME_STOP_GAP * size
    out += NAME.glyph(".", pen, base, size, coral, 1.15)
    return out, pen + NAME.bounds(".")[2] * s * 1.15 - x


def logo_file(name: str, fg: str, coral: str) -> str:
    size = 100
    body, w = wordmark(name, fg, coral, size)
    top = max(NAME.bounds(c)[3] for c in name) * size / NAME.upm
    bottom = -min(NAME.bounds(c)[1] for c in name) * size / NAME.upm
    return svg(round(w + 4), round(top + bottom + 4), body, f"-2 {-top - 2:.1f} {w + 4:.1f} {top + bottom + 4:.1f}", name)


def icon(px: int, rounded: bool, inset: float) -> str:
    """An app icon: the paper P on an ink tile. inset < 1 shrinks the mark into the maskable safe zone."""
    rx = 14 if rounded else 0
    return svg(px, px, f'<rect width="64" height="64" rx="{rx}" fill="{INK}"/>' + mark(PAPER, CORAL_D, size=56 * inset), "0 0 64 64")


def card(name: str, kicker: str, line: str, motto: str, host: str) -> str:
    """A social card, 1200 by 630: the wordmark, what kind of page, one line, and the motto."""
    w, h, left = 1200, 630, 96
    body = f'<rect width="{w}" height="{h}" fill="{PAPER}"/>'
    body += wordmark(name, INK, CORAL, 150, left, 210)[0]
    body += LABEL.text(kicker, left, 316, 30, MUTE)
    lines = ROMAN.wrap(line, 50, w - left * 2)[:2]
    for i, text in enumerate(lines):
        body += ROMAN.text(text, left, 392 + i * 62, 50, INK)
    body += f'<rect x="{left}" y="528" width="{w - left * 2}" height="2" fill="{LINE}"/>'
    body += ITALIC.text(motto, left, 584, 30, MUTE)
    body += LABEL.text(host, w - left - LABEL.width(host, 26), 584, 26, MUTE)
    return svg(w, h, body)


def main() -> None:
    config = (WEB / "src" / "site.config.ts").read_text()
    name = re.search(r'name:\s*"([^"]+)"', config)
    tagline = re.search(r'tagline:\s*"([^"]+)"', config)
    url = re.search(r'^\s*url:.*"https://([^"/]+)"', config, re.M)
    motto = re.search(r'motto\s*=\s*"([^"]+)"', (WEB / "src" / "components" / "vocabulary.ts").read_text())
    if not (name and tagline and url and motto):
        raise SystemExit("Could not read the name, tagline, address and motto from the site's source")
    n = name[1]

    public = WEB / "public"
    (public / "favicon.svg").write_text(svg(64, 64, f'<rect width="64" height="64" rx="14" fill="{INK}"/>' + mark(PAPER, CORAL_D), title=n))
    (public / "logo.svg").write_text(logo_file(n, INK, CORAL))
    (public / "logo-dark.svg").write_text(logo_file(n, INK_D, CORAL_D))

    ART.mkdir(exist_ok=True)
    art = {
        "icons/icon-192.svg": icon(192, True, 1),
        "icons/icon-512.svg": icon(512, True, 1),
        "icons/icon-maskable-512.svg": icon(512, False, 0.72),
        "icons/apple-touch-icon.svg": icon(180, False, 0.9),
        "og.svg": card(n, "Today’s issue", tagline[1], motto[1], url[1]),
        "og-story.svg": card(n, "A story", "In their words, with the test that would prove it wrong", motto[1], url[1]),
        "og-question.svg": card(n, "A question we follow", "Every entry, what changed, and why", motto[1], url[1]),
        "og-page.svg": card(n, n, tagline[1], motto[1], url[1]),
    }
    for path, text in art.items():
        (ART / path).parent.mkdir(parents=True, exist_ok=True)
        (ART / path).write_text(text)
    print(f"Wrote public/favicon.svg, public/logo.svg, public/logo-dark.svg and {len(art)} files in scripts/art/")


if __name__ == "__main__":
    main()

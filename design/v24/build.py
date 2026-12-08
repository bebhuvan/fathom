"""v24: the signature moves, mocked up on top of the real built site.

Copies web/dist (the live Margin design, built from today's data) to design/v24/site/, then changes
only what the v24 proposals change: a stylesheet (v24.css) laid over the site's own, a small script
(v24.js) for the phone bar, and a handful of markup edits made here. Everything else is the site as
built, so the mock-up shows the moves on real content and nothing else.

Run from the repository root after `pnpm build` in web/:  python3 design/v24/build.py
Serve design/v24/site/ (launch config "pry-v24", port 4331).
"""

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "web" / "dist"
HERE = Path(__file__).resolve().parent
OUT = HERE / "site"
SHOWN = 8  # What's new shows this many on the home page, the rest behind "Show all"


def block(html: str, start: int, tag: str) -> int:
    """End index of the element whose opening tag starts at `start`, counting nested same tags."""
    depth, pos = 0, start
    pat = re.compile(rf"<(/?){tag}\b[^>]*>")
    while True:
        m = pat.search(html, pos)
        if not m:
            raise ValueError(f"unbalanced <{tag}> at {start}")
        depth += -1 if m.group(1) else 1
        pos = m.end()
        if depth == 0:
            return pos


def elements(html: str, opener: str, tag: str):
    """(start, end) of each element that begins with `opener`, outermost only, in order."""
    out, pos = [], 0
    while (i := html.find(opener, pos)) != -1:
        j = block(html, i, tag)
        out.append((i, j))
        pos = j
    return out


def text_only(html: str, fn) -> str:
    """Apply fn to text between tags, leaving tags, scripts and styles alone."""
    parts = re.split(r"(<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)", html, flags=re.S)
    return "".join(p if i % 2 else fn(p) for i, p in enumerate(parts))


def curly(text: str) -> str:
    text = re.sub(r"(?<=\w)(&#39;|')(?=\w)", "’", text)
    text = re.sub(r"(^|[\s(])(&#39;|')", r"\1‘", text)
    text = re.sub(r"(&#39;|')", "’", text)
    text = re.sub(r"(^|[\s(\[—])&quot;", r"\1“", text)
    return text.replace("&quot;", "”")


def others(html: str) -> str:
    """'+5 more · Wired, Science News…' becomes 'and 5 others': one grammar, no ellipsis."""
    return re.sub(r'<summary class="more">\+(\d+) more · [^<]*</summary>',
                  lambda m: f'<summary class="more">and {m.group(1)} other{"s" if m.group(1) != "1" else ""}</summary>', html)


def phone_bar(home: bool) -> str:
    if home:
        links = [("#new", "1′", "What’s new"), ("#slow", "10′", "Worth the time"),
                 ("#deep", "20′", "All the way down"), ("#questions", "months", "Questions")]
        items = "".join(f'<li><a href="{h}" data-sec="{h[1:]}"><span class="sb-mark">{m}</span>'
                        f'<span class="sb-word">{w}</span></a></li>' for h, m, w in links)
    else:
        links = [("/new/", "What’s new"), ("/questions/", "Questions"), ("/tests/", "Tests"),
                 ("/research/", "Research"), ("/editions/", "Past issues"), ("/about/", "About")]
        items = "".join(f'<li><a href="{h}">{w}</a></li>' for h, w in links)
    return (f'<nav class="speedbar{" speedbar-home" if home else ""}" aria-label="Jump to">'
            f'<a class="sb-name" href="/">Pry<span class="name-stop">.</span></a><ul>{items}</ul>'
            f'<a class="sb-search" href="/search/" aria-label="Search">'
            f'<svg width="17" height="17" viewBox="0 0 17 17" aria-hidden="true"><circle cx="7" cy="7" r="5.6" fill="none" stroke="currentColor" stroke-width="1.4"/>'
            f'<path d="M11.2 11.2L16 16" stroke="currentColor" stroke-width="1.4"/></svg></a></nav>')


def test_object(state_cls: str, icon: str, state: str, condition: str, compact: bool) -> str:
    return (f'<div class="test-obj {state_cls}{" test-compact" if compact else ""}">'
            f'<p class="test-head">{icon}<b>{state}</b><span>the test</span></p>'
            f'<p class="test-text"><span class="test-if">We are wrong if</span> {condition}</p></div>')


def story_tests() -> dict:
    """Each story's test, read from its built page: {story id: condition}."""
    out = {}
    for page in (DIST / "stories").glob("*/index.html"):
        m = re.search(r'<p class="story-test-line"><i>We are wrong if</i>\s*(.*?)</p>', page.read_text(), re.S)
        if m:
            out[page.parent.name] = m.group(1).strip()
    return out


def home(html: str) -> str:
    # What's new: an item already under Most carried or Only one source is not repeated in the list.
    carried_start = html.index('<div class="carried"')
    carried = html[carried_start:block(html, carried_start, "div")]
    seen = set(re.findall(r'class="carried-hl" href="([^"]+)"', carried))
    seen |= set(re.findall(r'<a [^>]*href="([^"]+)"', carried))

    r0 = html.index('<ol class="river"')
    r1 = block(html, r0, "ol")
    river = html[r0:r1]
    days = elements(river, '<li class="day', "li")
    kept_days, n = [], 0
    for d0, d1 in days:
        day = river[d0:d1]
        head_end = day.index("<ol>") + len("<ol>")
        items, flags = [], []
        for i0, i1 in elements(day, '<li class="item', "li"):
            item = day[i0:i1]
            href = re.search(r'class="item-h" href="([^"]+)"', item).group(1)
            if href in seen:
                continue
            item = re.sub(r'(<li class="item[^"]*?) extra"', r'\1"', item, count=1)
            if n >= SHOWN:
                item = item.replace('<li class="item', '<li class="item extra', 1)
            # The time moves to the margin on wide screens; "Latest" stays with it.
            items.append(item)
            flags.append(n >= SHOWN)
            n += 1
        if not items:
            continue
        head = re.sub(r'<li class="day[^"]*"', '<li class="day"', day[:head_end], count=1)
        if all(flags):
            head = head.replace('<li class="day"', '<li class="day extra"', 1)
        kept_days.append(head + "".join(items) + "</ol></li>")
    total = n
    html = html[:r0] + '<ol class="river">' + "".join(kept_days) + "</ol>" + html[r1:]
    html = re.sub(r'(<label for="wire-more" class="more-toggle">)\s*Show all \d+\s*',
                  rf"\1Show the other {total - SHOWN}", html)

    # Each speed's mark leaves its opener and pins to the margin for the length of its section.
    def pin(sec):
        mark = re.search(r'<p class="opener-mark" aria-hidden="true">(.*?)</p>', sec).group(1)
        title = re.search(r'<h2 [^>]*class="opener-h">(.*?)</h2>', sec).group(1)
        sec = sec.replace(f'<p class="opener-mark" aria-hidden="true">{mark}</p>', '<p class="opener-mark"></p>', 1)
        open_end = sec.index(">") + 1
        return (sec[:open_end] + f'<div class="pin" aria-hidden="true"><span class="pin-mark">{mark}</span>'
                f'<span class="pin-title">{title}</span></div>' + sec[open_end:])

    for s0, s1 in reversed(elements(html, '<section id="', "section")):
        if "speed" in html[s0:s0 + 200]:
            html = html[:s0] + pin(html[s0:s1]) + html[s1:]

    # Worth the time: the reading time goes to the margin, where the clock times were.
    def minutes(m):
        art = m.group(0)
        t = re.search(r" · (\d+) minutes</p>", art)
        if not t:
            return art
        art = art.replace(t.group(0), "</p>", 1)
        end = art.index(">") + 1
        return art[:end] + f'<p class="mtime"><b>{t.group(1)}</b> min</p>' + art[end:]

    html = re.sub(r'<article class="read [^"]*">.*?</article>', minutes, html, flags=re.S)

    # All the way down: every story shows its test, as one object.
    tests = story_tests()
    o0 = html.index('<article class="story-open')
    o1 = block(html, o0, "article")
    lead = html[o0:o1]
    w = re.search(r'<p class="wrong-if (s-\w+)">(<svg.*?</svg>)<span><b>(.*?)\.</b> We are wrong if (.*?)</span></p>', lead, re.S)
    lead = lead.replace(w.group(0), test_object(w.group(1), w.group(2), w.group(3), w.group(4), False))
    html = html[:o0] + lead + html[o1:]

    def entry(m):
        art = m.group(0)
        sid = re.search(r'href="/stories/([^/]+)/"', art).group(1)
        tag = re.search(r'<p class="tag (s-\w+)">(.*?)<span class="state">(<svg.*?</svg>)\s*(.*?)</span></p>', art, re.S)
        subject = re.sub(r"\s*·\s*$", "", tag.group(2))
        new_tag = f'<p class="tag">{subject}</p>'
        cond = tests.get(sid)
        obj = test_object(tag.group(1), tag.group(3), tag.group(4), cond, True) if cond else ""
        return art.replace(tag.group(0), new_tag + obj)

    html = re.sub(r'<article class="story-entry [^"]*">.*?</article>', entry, html, flags=re.S)

    # Questions: the "Moved today" list repeated the chains beside it; the margin holds the pin.
    q0 = html.index('<aside class="q-margin"')
    html = html[:q0] + "<span></span>" + html[block(html, q0, "aside"):]
    return html


def page(path: Path) -> None:
    html = path.read_text()
    is_home = path == OUT / "index.html"
    if is_home:
        html = home(html)
    html = others(html)
    html = text_only(html, curly)
    # The minute mark in its own span, so a typeface that sets it loose can be pulled in.
    html = text_only(html, lambda t: t.replace("′", '<span class="prime">′</span>'))
    html = html.replace('<link rel="stylesheet" href="/_astro/',
                        '<link rel="stylesheet" href="/v24/v24.css" data-v24><link rel="stylesheet" href="/_astro/', 1)
    # v24.css must come after the site's own stylesheet so it wins without !important.
    html = re.sub(r'(<link rel="stylesheet" href="/v24/v24.css" data-v24>)(<link rel="stylesheet" href="/_astro/[^>]+>)',
                  r"\2\1", html)
    html = html.replace("</head>", '<script src="/v24/v24.js" defer></script></head>', 1)
    body = re.search(r"<body[^>]*>", html)
    bar = phone_bar(is_home)
    section = "/" + path.relative_to(OUT).parts[0] + "/" if len(path.relative_to(OUT).parts) > 1 else ""
    if section:
        bar = bar.replace(f'<a href="{section}">', f'<a href="{section}" aria-current="page">', 1)
    html = (html[:body.end()] + bar
            + '<div class="v24-flag"><span>v24 mock-up · <a href="http://127.0.0.1:4321/">the live design</a></span>'
            + '<span class="v24-face">Type: <button type="button" data-face="newsreader">Newsreader</button>'
            + '<button type="button" data-face="piazzolla">Piazzolla</button></span></div>'
            + html[body.end():])
    path.write_text(html)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(DIST, OUT)
    # The copy must not install the site's service worker: it would serve stale files while we iterate.
    (OUT / "sw.js").write_text("self.addEventListener('install',()=>self.skipWaiting());"
                               "self.addEventListener('activate',()=>self.registration.unregister());\n")
    (OUT / "v24").mkdir()
    for name in ("v24.css", "v24.js"):
        shutil.copy(HERE / name, OUT / "v24" / name)
    shutil.copytree(HERE / "fonts", OUT / "v24" / "fonts")
    for path in OUT.rglob("*.html"):
        page(path)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()

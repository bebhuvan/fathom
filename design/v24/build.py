"""v24: the signature moves, mocked up on top of the real built site.

Copies web/dist (the live Margin design, built from today's data) to design/v24/site/, then changes
only what the v24 proposals change: a stylesheet (v24.css) laid over the site's own, a small script
(v24.js) for the phone bar, and a handful of markup edits made here. Everything else is the site as
built, so the mock-up shows the moves on real content and nothing else.

Run from the repository root after `pnpm build` in web/:  python3 design/v24/build.py
Serve design/v24/site/ (launch config "pry-v24", port 4331).
"""

import json
import re
import shutil
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "web" / "dist"
HERE = Path(__file__).resolve().parent
OUT = HERE / "site"
THREADS = ROOT / "data" / "site_cache" / "threads.json"
FEED = "https://pry.bebhuvan.com/feed.xml"
# Readwise documents this address for saving a public article to Reader. Instapaper documents no
# such link (only its signed-in API), so it is reached through the phone's share menu instead.
READER_SAVE = "https://wise.readwise.io/save?url="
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
        items = "".join(f'<li><a href="{h}" data-sec="{h[1:]}"><span class="sb-mark">{m.replace("′", '<span class="prime">′</span>')}</span>'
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


# Words that make a bracketed part of a source's name an institution or a desk, not a person.
NOT_A_PERSON = re.compile(
    r"\b(Foundation|Institute|Institution|Desk|Data|Medicine|Research|Review|Reviews|Society|University|"
    r"Press|Magazine|News|World|English|Asia|Europe|Science|Policy|Economics|Energy|Climate|Tech|"
    r"Geopolitics|Biotech|Pharma|Law|Global|Grid|Curated|Governance|Statecraft|Institutions|Evaluation|"
    r"Threat|OA|Gold|Annual|Centre|Center|Council|Bank|Fund|Office|Ministry)\b"
)
PERSON = re.compile(r"[A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+){1,3}(?: (?:&amp;|&|and) [A-Z][\w.'’-]+(?: [A-Z][\w.'’-]+){1,3})?")


def source_parts(raw: str) -> tuple[str, str]:
    """'Schneier on Security (Bruce Schneier)' -> ('Schneier on Security', 'Bruce Schneier');
    'Carbon Brief (Global Energy, Grid & Climate Data)' -> ('Carbon Brief', ''). The pipeline
    should hand the site a clean name and a byline; this guesses only for the mock-up."""
    raw = re.sub(r"<[^>]+>", "", raw).replace("◆", "").replace("▲", "").replace("■", "").replace("●", "").replace("○", "").strip()
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", raw)
    if not m:
        return raw, ""
    base, inner = m.group(1).strip(), m.group(2).strip()
    if PERSON.fullmatch(inner) and not NOT_A_PERSON.search(inner):
        return base, inner
    return base, ""


def dateline(raw: str) -> str:
    name, by = source_parts(raw)
    by_html = f'<span class="dl-by">{by}</span>' if by else ""
    return f'<span class="dl"><i class="ring" aria-hidden="true"></i><b>{name}</b>{by_html}</span>'


def source_line(raw: str) -> str:
    """The source, and the writer when known, on a line of its own under the headline."""
    name, by = source_parts(raw)
    by_html = f' <span class="src-by">{by}</span>' if by else ""
    return f'<p class="src"><i class="ring" aria-hidden="true"></i><b>{name}</b>{by_html}</p>'


def sources_first(html: str) -> str:
    """Who said it gets a clear line of its own under each headline (and leads the paper cards);
    the topic keeps its ring and is still read out; the kind-of-source marks come off the lists."""
    # What's new
    html = re.sub(
        r'(<a class="item-h" href="[^"]+">)(.*?)</a><p class="tag item-tag"><i class="ring" aria-hidden="true"></i>'
        r'<span class="item-subject">(.*?)</span> · <span class="item-src">(.*?)</span></p>',
        lambda m: f'{m.group(1)}{m.group(2)}<span class="sr-only"> ({m.group(3)})</span></a>{source_line(m.group(4))}',
        html, flags=re.S)
    # Most carried and Only one source: the count already says how many others.
    html = re.sub(
        r'(<a class="carried-hl" href="[^"]+">)(.*?)</a><p class="tag"><i class="ring" aria-hidden="true"></i>([^<·]*?) · (.*?)</p>',
        lambda m: f'{m.group(1)}{m.group(2)}<span class="sr-only"> ({m.group(3).strip()})</span></a>'
                  f'{source_line(re.sub(r" and others$", "", m.group(4)))}',
        html, flags=re.S)
    # Long reads: the publication leads the title; the kind of writer goes.
    html = re.sub(
        r'(<a class="read-title" href="[^"]+">)(.*?)</a><p class="tag"><i class="ring" aria-hidden="true"></i>([^<·]*?) · (.*?)</p>',
        lambda m: f'{m.group(1)}{m.group(2)}<span class="sr-only"> ({m.group(3).strip()})</span></a>'
                  f'{source_line(re.sub(r" · [a-z]+$", "", m.group(4)))}',
        html, flags=re.S)
    # Papers as cards: what they found is the headline; the question it asked sits above it.
    def card(m):
        subj, src, href, q, found, why, link = m.groups()
        return (f'<p class="pc-src">{dateline(src)}<span class="sr-only"> ({subj.strip()})</span></p>'
                f'<p class="pc-q"><a href="{href}">{q}</a></p>'
                f'<h3 class="pc-found">{found}</h3>'
                f'<p class="pc-why"><b>Why it matters</b> {why}</p>{link}')
    html = re.sub(
        r'<p class="tag"><i class="ring" aria-hidden="true"></i>([^<·]*?) · (.*?)</p><h3 class="pcard-h"><a href="([^"]+)">(.*?)</a></h3>'
        r'<p class="pcard-p"><i>What they found\.</i>\s*(.*?)</p><p class="pcard-p"><i>Why it matters\.</i>\s*(.*?)</p>(<p class="pcard-link">.*?</p>)',
        card, html, flags=re.S)
    # Papers as lines: the cleaned name, no mark.
    html = re.sub(r'(<li class="pline">.*?<p class="tag">)(.*?)( · \d+ pages</p>)',
                  lambda m: m.group(1) + f"<b>{source_parts(m.group(2))[0]}</b>" + m.group(3), html, flags=re.S)
    # Any mark left in a list on the home page.
    return re.sub(r'<span class="g p-\w+" aria-hidden="true">.</span>\s*', "", html)


def short_date(iso: str) -> str:
    d = date.fromisoformat(iso[:10])
    return f"{d.day} {d.strftime('%b')}"


def questions(html: str) -> str:
    """Questions we follow, by what has happened to them: the ones a source moved lately, each with
    its latest entry, then the ones still waiting for evidence. Links between questions become a
    count on each, with the full map one click away."""
    q0 = html.index('<div class="chains">')
    q1 = block(html, q0, "div")
    part = html[q0:q1]
    threads = {t["slug"]: t for t in json.loads(THREADS.read_text())["threads"]}

    subject_of, cls_of, order = {}, {}, []
    for m in re.finditer(r'<li class="stop (c-\w+)[^"]*">.*?href="/questions/([^/]+)/">.*?<span class="stop-subject">(.*?)</span>', part, re.S):
        cls_of[m.group(2)] = m.group(1)
        subject_of[m.group(1)] = m.group(3)
        order.append(m.group(2))
    for m in re.finditer(r'<li class="(c-\w+)"><i class="ring" aria-hidden="true"></i><a href="/questions/([^/]+)/">', part):
        cls_of[m.group(2)] = m.group(1)
        order.append(m.group(2))
    links = {}
    for chain in re.findall(r'<ol class="chain".*?</ol>', part, re.S):
        slugs = re.findall(r'href="/questions/([^/]+)/"', chain)
        for a, b in zip(slugs, slugs[1:]):
            links.setdefault(a, set()).add(b)
            links.setdefault(b, set()).add(a)

    def linked(slug):
        n = len(links.get(slug, ()))
        return f" · linked to {n} other{'s' if n != 1 else ''}" if n else ""

    def meta(slug, extra=""):
        cls = cls_of[slug]
        subj = subject_of.get(cls, "")
        return (f'<p class="tag q-meta"><i class="ring" aria-hidden="true"></i>{subj}{extra}</p>')

    moved = [s for s in order if threads.get(s, {}).get("nodes")]
    moved.sort(key=lambda s: threads[s]["nodes"][-1]["event_date"], reverse=True)
    waiting = [s for s in order if s not in moved]

    rows = []
    for slug in moved:
        t = threads[slug]
        last = t["nodes"][-1]
        n = len(t["nodes"])
        turning = ' · <span class="q-turn">turning</span>' if t["status"] == "INFLECTING" else ""
        rows.append(
            f'<li class="qm {cls_of[slug]}"><p class="qm-when">{short_date(last["event_date"])}</p><div>'
            f'{meta(slug, turning)}'
            f'<h4 class="qm-q"><a href="/questions/{slug}/">{escape(t["question"])}</a></h4>'
            f'<div class="qm-entry"><p class="qm-lbl">Latest entry<span class="qm-date">, {short_date(last["event_date"])}</span></p>'
            f'<p class="qm-head">{escape(last["headline"])}</p><p class="qm-note">{escape(last["body_note"])}</p></div>'
            f'<p class="tag qm-count">{n} entr{"ies" if n != 1 else "y"} · followed since {short_date(t["started_at"])}{linked(slug)}</p>'
            f'</div></li>')
    waits = []
    for slug in waiting:
        t = threads[slug]
        waits.append(
            f'<li class="{cls_of[slug]}"><a href="/questions/{slug}/">{escape(t["question"])}</a>'
            f'{meta(slug, " · since " + short_date(t["started_at"]) + linked(slug))}</li>')
    new = (f'<div class="qx"><h3 class="qx-h">Moved lately <span>{len(moved)}</span></h3>'
           f'<ol class="qx-moved">{"".join(rows)}</ol>'
           f'<h3 class="qx-h">Waiting for evidence <span>{len(waiting)}</span></h3>'
           f'<p class="qx-note">Followed, but no source has moved them yet. Each gets its first entry when one does.</p>'
           f'<ul class="qx-wait">{"".join(waits)}</ul></div>')
    html = html[:q0] + new + html[q1:]
    # Without the chains drawn, the intro no longer speaks of lines; the counts say what is here.
    n_links = sum(len(v) for v in links.values()) // 2
    return re.sub(r'(<p class="opener-intro">Questions we follow for months, entry by entry\.)[^<]*</p><p class="opener-note">[^<]*</p>',
                  rf'\1 Each gets an entry when a source moves it.</p><p class="opener-note">{len(order)} open · '
                  rf'{len(moved)} moved lately · {n_links} links between them</p>', html)


def read_later(url: str, title: str) -> str:
    """Plain text links under a long piece: save it to Readwise Reader, or, where the device has a
    share menu (phones), hand it to whatever reading app the reader uses. The share link starts
    hidden; v24.js shows it only where the browser can share."""
    return (f'<p class="later"><span class="later-lbl">Read later</span>'
            f'<a href="{READER_SAVE}{quote(url, safe="")}" rel="noopener">in Readwise Reader</a>'
            f'<button type="button" class="later-share" data-url="{escape(url)}" data-title="{escape(title)}" hidden>'
            f'or another app</button></p>')


def add_read_later(html: str) -> str:
    html = re.sub(r'(<a class="read-title" href="([^"]+)">(.*?)<span class="sr-only">.*?</a><p class="src">.*?</p>)',
                  lambda m: m.group(1) + read_later(m.group(2), re.sub(r"<[^>]+>", "", m.group(3))), html, flags=re.S)
    return re.sub(r'(<p class="pc-q"><a href="([^"]+)">(.*?)</a></p>.*?<p class="pcard-link">.*?</p>)',
                  lambda m: m.group(1) + read_later(m.group(2), re.sub(r"<[^>]+>", "", m.group(3))), html, flags=re.S)


def follow_block() -> str:
    """The end of the home page: Pry comes to you, no account, no email."""
    return (f'<section class="follow mg" aria-labelledby="follow-h"><span></span><div>'
            f'<h2 id="follow-h" class="follow-h">Tomorrow’s issue, without coming back for it</h2>'
            f'<p class="follow-p">Every story Pry writes arrives in your feed reader: Readwise Reader, Feedly, '
            f'NetNewsWire, Inoreader, any of them. No account, no email address, nothing to unsubscribe from. '
            f'Add this address to your reader:</p>'
            f'<p class="follow-addr"><code>{FEED}</code><button type="button" class="copy-feed" data-copy="{FEED}" hidden>Copy</button></p>'
            f'<p class="follow-more"><a href="/rss/">New to feeds? A love letter to RSS</a></p></div></section>')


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
    html = questions(html)
    html = html.replace("</div></main>", follow_block() + "</div></main>", 1)
    # The lead story's eyebrow carried an internal ID; the subject is enough.
    html = re.sub(r'(<article class="story-open[^"]*"><p class="tag"><i class="ring" aria-hidden="true"></i>)([^<·]+?) · [A-Z]{2}·\d{3}·\d{2}</p>',
                  r'\1\2</p>', html)
    return add_read_later(sources_first(html))


def page(path: Path) -> None:
    html = path.read_text()
    is_home = path == OUT / "index.html"
    if is_home:
        html = home(html)
    html = others(html)
    html = text_only(html, curly)
    # The minute mark in its own span, so a typeface that sets it loose can be pulled in.
    # The live site now does this itself (TimeMark.astro); wrap again only on a build without it.
    if 'class="prime"' not in html:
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
    # The footer's bare "RSS feed" opened raw XML; it now leads to the line that explains it.
    html = html.replace('<li><a href="/feed.xml">RSS feed</a></li>', '<li><a href="/#follow-h">Follow in a feed reader</a></li>')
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

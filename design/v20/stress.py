"""Layout check for the rose page with one story and with eight.

Edition 1 has two real stories. To see how B2 holds up on a quiet day and a busy one, this writes two
test pages: one with the first story only, and one with the two real stories repeated under other
subjects and test states until there are eight. Both pages say so in a banner across the top; they are
for checking the layout, never for publishing.

Run from the repo root: python3 design/v20/stress.py
"""

import copy

import build

BANNER = (
    '<p style="margin:0;padding:12px 24px;background:#15171c;color:#fff;font:500 16px/1.4 \'Funnel Sans\',sans-serif">'
    "Test page, not real: {what}. It checks the layout only.</p>"
)

real = list(build.stories)

# Spread across the drawer, with two pairs sharing a subject and every test state shown.
PLAN = [
    ("EC", "HOLDING"),
    ("EC", "STRAINED"),
    ("GP", "HOLDING"),
    ("AI", "TRIPPED"),
    ("EN", "HOLDING"),
    ("SC", "HOLDING"),
    ("SO", "STRAINED"),
    ("SO", "HOLDING"),
]


def write(name, chosen, what):
    build.stories[:] = chosen
    build.TALLY.clear()
    build.TALLY.update(build.per_subject())
    html = build.build_b2().replace('<div class="b2">', BANNER.format(what=what) + '<div class="b2">', 1)
    (build.OUT / f"{name}.html").write_text(html)
    print("wrote", name)


eight = []
for i, (subj, state) in enumerate(PLAN):
    s = copy.deepcopy(real[i % len(real)])
    s["subj"], s["state"] = subj, state
    eight.append(s)

write("b2-rose-1-story", real[:1], "Edition 1 with its first story only")
write("b2-rose-8-stories", eight, "Edition 1's two real stories repeated under other subjects to make eight")
build.stories[:] = real

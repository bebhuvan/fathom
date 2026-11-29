"""
Undo double-encoded text ("mojibake") that some publishers send.

Some feeds (seen on RePEc NEP lists, Nov 2026) publish text that was UTF-8 encoded, wrongly read
as Windows-1252, and encoded to UTF-8 again, so an apostrophe ’ arrives as "â€™" and é as "Ã©".
The original bytes are fully recoverable: map each garbled character back to its single byte and
decode those bytes as UTF-8.

The repair is deliberately narrow. It only touches runs that start with a UTF-8 lead character and
continue with the right number of continuation characters, and it keeps a run's repair only if the
bytes decode as valid UTF-8. Anything else, including correct accented text, is left exactly as is.
"""

from __future__ import annotations

import re


def _byte_of(ch: str) -> int | None:
    """The single byte a character stands for when UTF-8 bytes were misread as Windows-1252."""
    code = ord(ch)
    if code < 0x100:
        return code
    try:
        encoded = ch.encode("cp1252")
    except UnicodeEncodeError:
        return None
    return encoded[0] if len(encoded) == 1 else None


# Characters that stand for UTF-8 continuation bytes (0x80–0xBF) after a cp1252 misread.
_CONTINUATION = "".join(
    ch for ch in map(chr, range(0x80, 0x2200)) if (b := _byte_of(ch)) is not None and 0x80 <= b <= 0xBF
)
# A lead character (bytes 0xC2–0xF4) followed by one to three continuation characters.
_RUN = re.compile("[Â-ô][" + re.escape(_CONTINUATION) + "]{1,3}")


def _repair_run(match: re.Match[str]) -> str:
    run = match.group(0)
    data = bytes(b for b in (_byte_of(ch) for ch in run) if b is not None)
    if len(data) != len(run):
        return run
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return run


def repair_double_encoding(text: str) -> str:
    """Return `text` with double-encoded runs restored; unchanged when there is nothing to repair."""
    if not text or not _RUN.search(text):
        return text
    # Some text was double-encoded twice over; two passes cover that, and a correct string is a fixed point.
    for _ in range(2):
        repaired = _RUN.sub(_repair_run, text)
        if repaired == text:
            break
        text = repaired
    return text

"""
One-off repair of double-encoded text already stored before the feed reader learned to fix it
(29 Nov 2026; see fathom/ingest/encoding.py and DECISIONS.md #19).

Repairs, with the same function the feed reader now uses:
  - items.title and items.clean_text, and their copies in the items_fts search index
  - stream_entries.entry_json
  - every JSON file in data/site_cache/ (derived output; regenerating it would mean paid model calls)

items.content_hash is left unchanged on purpose: it keys the cached embeddings, and changing it would
force paid re-embedding of text that differs by an apostrophe. The next normal ingest refreshes it.

Dry run by default; prints what would change. With --apply it first backs up the database to
data/backups/ (gitignored) and then writes.

    .venv/bin/python scripts/repair_double_encoding.py           # show what would change
    .venv/bin/python scripts/repair_double_encoding.py --apply   # back up, then repair
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fathom.ingest.encoding import repair_double_encoding  # noqa: E402

DB = ROOT / "data" / "fathom.db"
SITE_CACHE = ROOT / "data" / "site_cache"


def repair_json_value(value: object) -> object:
    if isinstance(value, str):
        return repair_double_encoding(value)
    if isinstance(value, list):
        return [repair_json_value(v) for v in value]
    if isinstance(value, dict):
        return {k: repair_json_value(v) for k, v in value.items()}
    return value


def show(where: str, before: str, after: str) -> None:
    i = next((n for n, (a, b) in enumerate(zip(before, after)) if a != b), 0)
    print(f"  {where}: …{before[max(0, i - 30): i + 30]!r}")
    print(f"  {' ' * len(where)}  → …{after[max(0, i - 30): i + 30]!r}")


def repair_database(con: sqlite3.Connection) -> int:
    changes = 0
    for item_id, title, text in con.execute("SELECT id, title, clean_text FROM items").fetchall():
        new_title, new_text = repair_double_encoding(title or ""), repair_double_encoding(text or "")
        if new_title != (title or "") or new_text != (text or ""):
            changes += 1
            if new_title != (title or ""):
                show(f"items {item_id} title", title, new_title)
            if new_text != (text or ""):
                show(f"items {item_id} text", text, new_text)
            con.execute("UPDATE items SET title = ?, clean_text = ? WHERE id = ?", (new_title, new_text, item_id))
            con.execute("UPDATE items_fts SET title = ?, clean_text = ? WHERE id = ?", (new_title, new_text, item_id))
    for rowid, raw in con.execute("SELECT rowid, entry_json FROM stream_entries").fetchall():
        repaired = json.dumps(repair_json_value(json.loads(raw)))
        if repaired != json.dumps(json.loads(raw)):
            changes += 1
            print(f"  stream_entries row {rowid}: entry_json repaired")
            con.execute("UPDATE stream_entries SET entry_json = ? WHERE rowid = ?", (repaired, rowid))
    return changes


def repair_site_cache(apply: bool) -> int:
    changes = 0
    for path in sorted(SITE_CACHE.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        fixed = repair_json_value(data)
        if fixed != data:
            changes += 1
            print(f"  {path.relative_to(ROOT)}: repaired")
            if apply:
                # Keep each file in the format its writer uses: compact for the search index, indented otherwise.
                compact = not path.read_text(encoding="utf-8").startswith("{\n")
                text = json.dumps(fixed, separators=(",", ":")) if compact else json.dumps(fixed, indent=2)
                tmp = path.with_suffix(".json.tmp")
                tmp.write_text(text, encoding="utf-8")
                tmp.replace(path)
    return changes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="back up the database, then write the repairs")
    args = parser.parse_args()

    if args.apply:
        backups = ROOT / "data" / "backups"
        backups.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = backups / f"fathom-before-encoding-repair-{stamp}.db"
        with sqlite3.connect(DB) as src, sqlite3.connect(backup) as dst:
            src.backup(dst)
        print(f"Backed up the database to {backup.relative_to(ROOT)}")

    print("Database:")
    con = sqlite3.connect(DB)
    try:
        db_changes = repair_database(con)
        if args.apply:
            con.commit()
        else:
            con.rollback()
    finally:
        con.close()
    print("Site cache:")
    cache_changes = repair_site_cache(args.apply)
    verb = "Repaired" if args.apply else "Would repair"
    print(f"{verb} {db_changes} database records and {cache_changes} site_cache files.")


if __name__ == "__main__":
    main()

"""What real journal check-ins say about the journal reader.

Reads the saved check-ins (read only) and reports, for each question:
  - how often the journal answered it (pre-filled and kept),
  - how often the person changed a pre-filled answer (a reading error),
  - how often it had to be asked afterwards (a coverage gap),
and lists every correction with its quote, so real mistakes can become test cases.

Full journal text is never saved, so this works from the short quotes that were.

    python3 test_cases/real_usage_report.py            # everyone's check-ins
    python3 test_cases/real_usage_report.py --user NAME
    python3 test_cases/real_usage_report.py --db path/to/responses.db
"""
import argparse
import json
import os
import sqlite3
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "model"))
from scoring import QUESTIONS  # noqa: E402

DEFAULT_DB = os.path.join(os.path.dirname(HERE), "data", "responses.db")


def load(db, user):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    query = ("SELECT id, user_id, created_at, answers, extraction FROM responses "
             "WHERE source = 'journal' AND extraction IS NOT NULL")
    args = ()
    if user:
        query += " AND user_id = ?"
        args = (user,)
    rows = con.execute(query + " ORDER BY created_at", args).fetchall()
    con.close()
    return [(rid, uid, at, json.loads(answers), json.loads(extraction))
            for rid, uid, at, answers, extraction in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("--user")
    args = parser.parse_args()
    checkins = load(args.db, args.user)
    if not checkins:
        sys.exit("No journal check-ins with saved details.")

    origins = defaultdict(Counter)
    readers = Counter()
    corrections, hints = [], []
    for rid, uid, at, answers, extraction in checkins:
        for item, info in extraction.get("items", {}).items():
            origin = info.get("origin", "?")
            origins[item][origin] += 1
            reader = info.get("reader", "rules")
            if origin in ("journal", "corrected"):
                readers[(reader, origin)] += 1
            row = (at[:10], rid, item, reader, info.get("read"), answers.get(item),
                   info.get("evidence", ""))
            if origin == "corrected":
                corrections.append(row)
            elif origin == "follow_up" and info.get("evidence"):
                hints.append(row)

    print(f"{len(checkins)} journal check-ins\n")
    print(f"{'question':20s} {'kept':>5s} {'changed':>8s} {'asked':>6s}  answered by journal")
    for item in sorted(QUESTIONS, key=lambda i: origins[i]["follow_up"], reverse=True):
        c = origins[item]
        total = sum(c.values()) or 1
        kept = c["journal"]
        print(f"{item:20s} {kept:5d} {c['corrected']:8d} {c['follow_up']:6d}  "
              f"{kept / total:4.0%}")

    print("\nPre-filled answers by reader (kept / changed):")
    for reader in ("rules", "ai"):
        kept, changed = readers[(reader, "journal")], readers[(reader, "corrected")]
        if kept or changed:
            print(f"  {reader:6s} {kept} kept, {changed} changed "
                  f"({changed / (kept + changed):.0%} changed)")

    def show(title, rows):
        print(f"\n{title}")
        if not rows:
            print("  none")
        for date, rid, item, reader, read, answer, evidence in rows:
            read = "?" if read is None else f"{read:g}"
            print(f"  {date} #{rid:<4d} {item:18s} {reader:5s} read {read:>5s} -> "
                  f"{answer:g}  \"{evidence}\"")

    show("Corrections (pre-filled, then changed). 'read ?' = saved before values were kept:",
         corrections)
    show("Hints shown but asked afterwards:", hints)


if __name__ == "__main__":
    main()

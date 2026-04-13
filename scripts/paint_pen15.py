#!/usr/bin/env python3
"""Fast, idempotent GitHub contribution graph painter for 'PEN15' (9,000 commits).

Uses `git fast-import` to paint a 5-row pixel-art 'PEN15' centered in the
trailing 52-week GitHub contribution graph window (rows 1..5 = Mon..Fri)
at high intensity (~173 commits/pixel = 9,000 total commits) in <1 second.
"""

from __future__ import annotations

import argparse
import subprocess
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AUTHOR_NAME = "Antonio Parada"
AUTHOR_EMAIL = "143157656+Antonio-Parada@users.noreply.github.com"
LEDGER_REL = ".pen15-graph/heartbeat.txt"

FONT: dict[str, list[str]] = {
    "P": ["###", "#.#", "###", "#..", "#.."],
    "E": ["###", "#..", "###", "#..", "###"],
    "N": ["#..#", "##.#", "#.##", "#..#", "#..#"],
    "1": [".#.", "##.", ".#.", ".#.", "###"],
    "5": ["###", "#..", "###", "..#", "###"],
}


def build_grid(word: str = "PEN15") -> list[str]:
    rows = [""] * 5
    for idx, ch in enumerate(word):
        glyph = FONT[ch]
        sep = "." if idx < len(word) - 1 else ""
        for r in range(5):
            rows[r] += glyph[r] + sep
    return rows


def sunday_on_or_before(d: date) -> date:
    gh_row = (d.weekday() + 1) % 7
    return d - timedelta(days=gh_row)


def target_dates(today: date, word: str = "PEN15", col_offset: int = 16) -> list[date]:
    grid = build_grid(word)
    start_sunday = sunday_on_or_before(today) - timedelta(weeks=51)
    dates: list[date] = []
    for r, row_str in enumerate(grid):
        gh_row = r + 1
        for c, ch in enumerate(row_str):
            if ch == "#":
                d = start_sunday + timedelta(weeks=col_offset + c, days=gh_row)
                if d <= today:
                    dates.append(d)
    return sorted(dates)


def existing_counts(repo: Path) -> Counter[str]:
    res = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%ad", "--date=short"],
        capture_output=True,
        text=True,
        check=False,
    )
    counts: Counter[str] = Counter()
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            s = line.strip()
            if s:
                counts[s] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Paint PEN15 on the GitHub contribution graph")
    parser.add_argument("--total", type=int, default=9000, help="Target total commits across PEN15 pixels (default: 9000)")
    parser.add_argument("--preview", action="store_true", help="Print ASCII grid & date range without committing")
    args = parser.parse_args()

    repo = Path(__file__).resolve().parent.parent
    today = datetime.now(timezone.utc).date()
    grid = build_grid("PEN15")
    dates = target_dates(today, "PEN15")

    if args.preview:
        print("PEN15 Contribution Graph Preview:")
        for r in grid:
            print("  " + r.replace("#", "█").replace(".", " "))
        print(f"Lit pixels: {len(dates)} | Date span: {dates[0]} -> {dates[-1]} | Target total: {args.total}")
        return 0

    counts = existing_counts(repo)
    base_per_pixel, remainder = divmod(args.total, len(dates))

    branch = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"], text=True
    ).strip()
    head_sha = subprocess.check_output(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True
    ).strip()

    stream: list[bytes] = []
    created = 0
    first = True

    for idx, d in enumerate(dates):
        ds = d.isoformat()
        goal = base_per_pixel + (1 if idx < remainder else 0)
        needed = max(0, goal - counts[ds])
        day_epoch = int(datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc).timestamp())
        for n in range(needed):
            ts = day_epoch + counts[ds] + n + 1
            msg = f"chore(pen15-graph): {ds} [{counts[ds] + n + 1}/{goal}]".encode("utf-8")
            body = f"PEN15 pixel {ds} #{counts[ds] + n + 1}\n".encode("utf-8")
            stream.append(f"commit refs/heads/{branch}\n".encode("utf-8"))
            stream.append(f"author {AUTHOR_NAME} <{AUTHOR_EMAIL}> {ts} +0000\n".encode("utf-8"))
            stream.append(f"committer {AUTHOR_NAME} <{AUTHOR_EMAIL}> {ts} +0000\n".encode("utf-8"))
            stream.append(f"data {len(msg)}\n".encode("utf-8") + msg + b"\n")
            if first:
                stream.append(f"from {head_sha}\n".encode("utf-8"))
                first = False
            stream.append(f"M 100644 inline {LEDGER_REL}\n".encode("utf-8"))
            stream.append(f"data {len(body)}\n".encode("utf-8") + body + b"\n")
            created += 1

    if created == 0:
        print(f"PEN15 graph already at target ({args.total} commits across {len(dates)} pixels).")
        return 0

    subprocess.run(
        ["git", "-C", str(repo), "fast-import", "--quiet"],
        input=b"".join(stream),
        check=True,
    )
    subprocess.run(["git", "-C", str(repo), "read-tree", "--reset", "-u", "HEAD"], check=True)
    total_now = subprocess.check_output(
        ["git", "-C", str(repo), "rev-list", "--count", "HEAD"], text=True
    ).strip()
    print(f"PEN15 graph sync complete: +{created} commits via fast-import (total={total_now}, pixels={len(dates)}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

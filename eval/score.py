"""Print the verdict breakdown from a hand-labeled results CSV."""

import csv
import sys
from collections import Counter


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "eval/results.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    counts = Counter(row["verdict"].strip() for row in rows)
    unlabeled = counts.pop("", 0)
    labeled = sum(counts.values())

    for verdict, n in counts.most_common():
        print(f"{verdict}: {n} ({100 * n / labeled:.0f}%)")
    if unlabeled:
        print(f"unlabeled: {unlabeled}")
    if labeled:
        useful = counts.get("useful", 0)
        print(f"\nuseful: {100 * useful / labeled:.0f}% of {labeled} labeled comments")
    else:
        print("no labeled rows yet")


if __name__ == "__main__":
    main()

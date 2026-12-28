"""Turn the public JPCERT/CC phishing list into daily counts for eight unnamed accounts.

    python scripts/build_supply.py path/to/csvs   (files named YYYYMM.csv, from github.com/JPCERTCC/phishurl-list)

Rule for picking brands: the eight impersonated most, among those seen on at least 60 working days.
Only counts are kept. No address and no brand name is written out.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

START, END, MIN_DAYS = "2026-04-01", "2026-09-30", 60


def main(folder: str) -> None:
    seen: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    days: Counter = Counter()
    for f in sorted(Path(folder).glob("2026*.csv")):
        with f.open(encoding="utf-8-sig", errors="replace") as fh:
            for row in csv.reader(fh):
                if len(row) < 3 or not row[0][:4].isdigit():
                    continue
                day = row[0][:10].replace("/", "-")
                if START <= day <= END:
                    try:
                        host = urlparse(row[1]).hostname or row[1]
                    except ValueError:
                        host = row[1]
                    seen[row[2].strip()][day].add(host)
                    days[day] += 1
    # the list is filled in on working days, so those are the only days we replay
    working = sorted(days)
    steady = [b for b in seen if len(seen[b]) >= MIN_DAYS]
    top = sorted(steady, key=lambda b: (-sum(map(len, seen[b].values())), b))[:8]
    if "--names" in sys.argv:  # for whoever writes the labels, never saved
        print(*[(b, len(seen[b]), sum(map(len, seen[b].values()))) for b in top], sep="\n")
        return
    labels = json.loads((Path(__file__).parent / "labels.json").read_text())
    out = {
        "source": "JPCERT/CC phishing URL dataset, github.com/JPCERTCC/phishurl-list",
        "counts": "distinct fake-site hosts confirmed per working day, by impersonated brand",
        "days": working,
        "accounts": [
            {"id": f"a{i + 1}", "label": labels[i], "daily": [len(seen[b].get(d, ())) for d in working]}
            for i, b in enumerate(top)
        ],
    }
    Path("data/supply.json").write_text(json.dumps(out) + "\n")
    print(len(working), "days", [sum(a["daily"]) for a in out["accounts"]])


if __name__ == "__main__":
    main(sys.argv[1])

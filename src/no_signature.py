#!/usr/bin/env python3
"""no_signature.py -- sampled repositories with no signature at all (subject 11.3).

A repository has no signature if no commit carries a "gpgsig" header and no file is OMS.
Reads committed files of stats/adoption/ only (no network). Prints, writes nothing.

Usage:
    python src/no_signature.py
"""
import csv
import json
from pathlib import Path

from adoption_scan import STRATA, wilson

STATS = Path(__file__).resolve().parent.parent / "stats" / "adoption"


def read_csv(name):
    with (STATS / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def main():
    sizes = json.loads((STATS / "strata.json").read_text(encoding="utf-8"))["stratum_sizes"]
    oms = {r["repository"] for r in read_csv("signature_check.csv") if r["class"] == "oms"}
    cloned = [r for r in read_csv("commits.csv") if r["status"] == "ok"]
    weighted = 0
    for stratum in STRATA:
        rows = [r for r in cloned if r["stratum"] == stratum]
        none = sum(r["platform_signed"] == r["publisher_signed"] == "0" and r["repo_id"] not in oms
                   for r in rows)
        low, high = wilson(none, len(rows))
        print(f"{stratum:6}: {none} of {len(rows)} = {none / len(rows):.1%} "
              f"(95 % Wilson interval: {low:.1%} to {high:.1%})")
        weighted += sizes[stratum] / sum(sizes.values()) * none / len(rows)
    print(f"weighted by stratum size: {weighted:.1%}")


if __name__ == "__main__":
    main()

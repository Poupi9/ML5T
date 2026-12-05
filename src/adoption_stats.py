#!/usr/bin/env python3
"""adoption_stats.py -- statistics of the adoption scan (subject 11.3).

Reads what src/adoption_scan.py wrote:
  data/adoption/pages/*.jsonl.gz   the raw listing (all public model repositories)
  stats/adoption/*.csv, *.json     sample, commits, failures, run information
  stats/adoption/signature_check.csv   format check of every candidate (src/adoption_check.py)
Writes to stats/adoption/:
  dataset_stats.json      size of the dataset, downloads and pipeline_tag distributions,
                          failures, what is included and excluded
  adoption_stats.json     proportions per stratum (Wilson 95% intervals, 3/N when 0 of N)
                          and the global estimate weighted by stratum size
  adoption_intervals.png  one chart of these proportions

If the scan is not finished (or with --test), every output is marked "partial".

Usage:
    python src/adoption_stats.py            # full scan
    python src/adoption_stats.py --test     # the *_test folders of a --limit run
"""
import argparse
import collections
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # draw to a file, no window
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from adoption_check import CLASS_ORDER  # oms, other_sigstore_bundle, other_format, unreachable (best first)
from adoption_scan import ROOT, STRATA, read_listing, stratum_of, wilson  # same definitions as the scan

DOWNLOAD_BINS = [(0, 0, "0"), (1, 9, "1-9"), (10, 99, "10-99"), (100, 999, "100-999"),
                 (1000, 9999, "1k-10k"), (10000, 99999, "10k-100k"), (100000, float("inf"), "100k or more")]
JIANG = {"share": 132 / 63182, "label": "Jiang et al. 2023: 132 of 63,182 (0.21%), Aug. 2022"}


def proportion(k, n):
    """k out of n, with the 95% Wilson interval, and the rule of three (3/n) when k is 0."""
    result = {"k": k, "n": n, "share": round(k / n, 6) if n else None, "wilson_95": wilson(k, n)}
    if k == 0 and n:
        result["upper_bound_3_over_n"] = round(3 / n, 6)
    return result


def read_csv(path):
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def download_bin(downloads):
    return next(label for low, high, label in DOWNLOAD_BINS if low <= downloads <= high)


def signature_kind(name):
    """Group signature-like file names: the default OMS name, other .sig, or Sigstore bundles."""
    base = name.lower().split("/")[-1]
    if base == "model.sig":
        return "model.sig"
    return "other .sig" if base.endswith(".sig") else ".sigstore / .sigstore.json"


def main():
    parser = argparse.ArgumentParser(description="Statistics of the adoption scan (11.3)")
    parser.add_argument("--test", action="store_true", help="read the *_test folders of a --limit run")
    parser.add_argument("--root", default=str(ROOT), help="repository root (default: this repository)")
    args = parser.parse_args()
    suffix = "_test" if args.test else ""
    data, out = Path(args.root) / "data" / f"adoption{suffix}", Path(args.root) / "stats" / f"adoption{suffix}"

    # ---- Is the scan finished? (listing read to the last page, every sampled repository cloned)
    state = json.loads((data / "state.json").read_text())
    sample, commit_rows = read_csv(out / "sample.csv"), read_csv(out / "commits.csv")
    partial = args.test or state["next_url"] is not None or not sample or len(commit_rows) < len(sample)
    runs = json.loads((out / "run_info.json").read_text())
    listing_runs = [r for r in runs if r["step"] == "listing"]
    snapshot = {"listing_started_utc": listing_runs[0]["started_utc"] if listing_runs else None,
                "listing_finished_utc": json.loads((out / "listing_summary.json").read_text())["finished_utc"]}

    # ---- Format check of the candidates: a repository takes the best class among its checked files
    repo_class = {}
    for r in read_csv(out / "signature_check.csv"):
        old = repo_class.get(r["repository"])
        if old is None or CLASS_ORDER.index(r["class"]) < CLASS_ORDER.index(old):
            repo_class[r["repository"]] = r["class"]

    # ---- One pass over the raw listing
    n = gated = without_files = 0
    by_bin, by_tag, sizes, candidates = (collections.Counter() for _ in range(4))
    kinds, owners = collections.Counter(), collections.Counter()
    classes, oms_owners = collections.Counter(), collections.Counter()  # classes[(stratum, class)]
    for row in read_listing(data):
        n += 1
        gated += bool(row["gated"])
        without_files += row["n_files"] is None
        by_bin[download_bin(row["downloads"])] += 1
        by_tag[row["pipeline_tag"] or "(none)"] += 1
        stratum = stratum_of(row["downloads"])
        sizes[stratum] += 1
        if row["sig_files"]:
            candidates[stratum] += 1
            owners[row["id"].split("/")[0]] += 1
            for kind in {signature_kind(name) for name in row["sig_files"]}:
                kinds[kind] += 1  # a repository is counted once per kind
            check = repo_class.get(row["id"], "not_checked")
            classes[(stratum, check)] += 1
            if check == "oms":
                oms_owners[row["id"].split("/")[0]] += 1

    top_tags = by_tag.most_common(15)
    failures = read_csv(out / "failures.csv")
    dataset = {
        "partial": partial, "snapshot": snapshot,
        "repositories": n, "gated": gated, "without_file_list": without_files,
        "downloads_field": "recent downloads (not all-time), as returned by the Hub listing",
        "downloads_distribution": {label: by_bin[label] for _, _, label in DOWNLOAD_BINS},
        "pipeline_tag_top15": dict(top_tags),
        "pipeline_tag_other": n - sum(count for _, count in top_tags),
        "pipeline_tag_distinct": len(by_tag),
        "stratum_sizes": {s: sizes[s] for s in STRATA},
        "failures": {f"{step}: {reason}": count for (step, reason), count in collections.Counter(
            (f["step"], f["reason"].split(":")[0]) for f in failures).items()},
        "included": ["every public model repository returned by /api/models during the listing",
                     f"gated repositories ({gated}): their file names are public"],
        "excluded": ["datasets, Spaces and private repositories",
                     "repositories created after the listing started (sorted newest first)",
                     "repositories deleted or made private while the listing ran (not countable)",
                     "commits measure: repositories that could not be cloned (see failures)"],
    }
    (out / "dataset_stats.json").write_text(json.dumps(dataset, indent=2) + "\n", encoding="utf-8")

    # ---- Measure 1: signature files. A census of every repository, so the shares are exact
    # counts with no sampling error: a confidence interval would not mean anything here.
    # "candidates_by_file_name" are file names only, NOT signed models; "confirmed_oms" passed the
    # format check (OMS Sigstore bundle), but no signature was verified.
    def census_row(population, cls):
        found = sum(cls.values())
        return {"population": population,
                "candidates_by_file_name": found,
                "candidates_share": round(found / population, 8) if population else None,
                "confirmed_oms": cls["oms"],
                "confirmed_oms_share": round(cls["oms"] / population, 8) if population else None,
                "other_sigstore_bundle": cls["other_sigstore_bundle"], "other_format": cls["other_format"],
                "unreachable": cls["unreachable"], "not_checked": cls["not_checked"]}

    names = CLASS_ORDER + ["not_checked"]
    census = {s: census_row(sizes[s], collections.Counter({c: classes[(s, c)] for c in names})) for s in STRATA}
    census["all"] = census_row(n, collections.Counter({c: sum(classes[(s, c)] for s in STRATA) for c in names}))
    check_partial = census["all"]["not_checked"] > 0  # some candidates have no format check yet

    # ---- Measure 2: signed commits in the stratified sample
    sampled = {}
    for s in STRATA:
        rows = [r for r in commit_rows if r["stratum"] == s]
        ok = [r for r in rows if r["status"] == "ok"]
        sampled[s] = {"sampled": len(rows), "failed": len(rows) - len(ok),
                      "publisher_signed": proportion(sum(int(r["publisher_signed"]) > 0 for r in ok), len(ok)),
                      "platform_signed": proportion(sum(int(r["platform_signed"]) > 0 for r in ok), len(ok))}
    # Global estimate: each stratum weighted by its share of the population (N_h / N).
    weights = {s: sizes[s] / n for s in STRATA}
    point = sum(weights[s] * (sampled[s]["publisher_signed"]["share"] or 0) for s in STRATA)
    bounds = [sum(weights[s] * (sampled[s]["publisher_signed"]["wilson_95"] or [0, 0])[i] for s in STRATA) for i in (0, 1)]
    global_estimate = {"publisher_signed_share": round(point, 6), "weights": {s: round(w, 6) for s, w in weights.items()},
                       "approx_bounds_95": [round(b, 6) for b in bounds],
                       "bounds_note": "weighted sum of the stratum Wilson bounds: an approximation, not an exact 95% interval"}

    results = {"partial": partial, "snapshot": snapshot,
               "signature_files_census": census, "signature_check_partial": check_partial,
               "confirmed_oms_accounts": {"distinct": len(oms_owners), "top10": dict(oms_owners.most_common(10))},
               "candidate_name_kinds": dict(kinds), "candidate_top_owners": dict(owners.most_common(10)),
               "signed_commits_sample": sampled, "signed_commits_global": global_estimate,
               "publisher_signed_repositories": [
                   {"repo_id": r["repo_id"], "stratum": r["stratum"], "head_commit": r["head_commit"],
                    "committers": r["publisher_committers"]}
                   for r in commit_rows if r["status"] == "ok" and int(r["publisher_signed"]) > 0],
               "comparison": JIANG,
               "notes": ["a gpgsig header shows a signature is present, not that it is valid",
                         "candidates_by_file_name are file names only: they are not signed models",
                         "confirmed_oms: a Sigstore bundle whose DSSE payload has the OMS predicateType "
                         "(format checked by src/adoption_check.py); the signature itself was not verified"]}
    (out / "adoption_stats.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    # ---- Chart: left, signed commits (sample, with intervals); right, candidates (census, exact)
    blue, orange, ink, grey = "#257de0", "#f47230", "#191919", "#666666"
    labels = list(STRATA) + ["all (weighted)"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 4.4))
    for i, s in enumerate(labels):
        if s in sampled:
            p = sampled[s]["publisher_signed"]
            share, (low, high), text = p["share"] or 0, p["wilson_95"] or (0, 0), f"{p['k']}/{p['n']}"
        else:
            share, (low, high), text = point, bounds, "weighted, approx."
        left.errorbar(100 * share, i, xerr=[[100 * (share - low)], [100 * (high - share)]],
                      fmt="o", color=blue, ecolor=blue, elinewidth=2, capsize=4, markersize=8)
        left.annotate(text, (100 * high, i), xytext=(6, 0), textcoords="offset points", va="center", color=grey, fontsize=9)
    left.axvline(100 * JIANG["share"], color=grey, linestyle="--", linewidth=1)
    left.text(100 * JIANG["share"], len(labels) - 0.45, " " + JIANG["label"], color=grey, fontsize=8, va="bottom")
    left.set_title("Repositories with a publisher-signed commit\n(stratified sample, 95% Wilson interval)", fontsize=10, color=ink)
    left.set_xlabel("% of repositories", color=ink)

    for i, s in enumerate(list(STRATA) + ["all"]):
        c = census[s]
        if not c["candidates_share"]:  # empty stratum or no candidate (possible in a --limit test): nothing to draw
            continue
        right.plot(100 * c["candidates_share"], i, "o", markerfacecolor="white", markeredgecolor=blue, markeredgewidth=2,
                   markersize=8, label="file name only (candidate)" if i == 0 else None)
        if c["confirmed_oms"]:  # a log scale cannot show 0
            right.plot(100 * c["confirmed_oms_share"], i, "o", color=orange, markersize=8,
                       label="OMS format confirmed" if i == 0 else None)
        right.annotate(f"{c['confirmed_oms']:,} OMS, {c['candidates_by_file_name']:,} names / {c['population']:,}",
                       (100 * c["candidates_share"], i),
                       xytext=(8, 0), textcoords="offset points", va="center", color=grey, fontsize=9)
    right.set_xscale("log")
    right.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))  # 0.01% instead of 10^-2
    right.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2, fontsize=8, frameon=False)
    right.set_title("Repositories with an OMS signature file (census, exact)\nformat checked, signature not verified"
                    + ("  [CHECK PARTIAL]" if check_partial else ""), fontsize=10, color=ink)
    right.set_xlabel("% of repositories (log scale)", color=ink)

    left.set_yticks(range(len(labels)), labels)
    right.set_yticks(range(len(STRATA) + 1), list(STRATA) + ["all"])
    for ax in (left, right):
        ax.set_ylim(-0.6, len(labels) - 0.1)
    for ax in (left, right):
        ax.grid(axis="x", color="#e6e6e6", linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(colors=grey)
    title = f"Signing on the Hugging Face Hub, snapshot {(snapshot['listing_started_utc'] or '?')[:10]}"
    fig.suptitle(title + ("  [PARTIAL]" if partial else ""), color=ink, fontsize=11)
    fig.tight_layout()
    fig.savefig(out / "adoption_intervals.png", dpi=150)

    print(f"{'PARTIAL ' if partial else ''}results for {n} repositories -> "
          f"{out / 'dataset_stats.json'}, {out / 'adoption_stats.json'}, {out / 'adoption_intervals.png'}")


if __name__ == "__main__":
    main()

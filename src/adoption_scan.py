#!/usr/bin/env python3
"""adoption_scan.py -- how widely is signing used on the Hugging Face Hub? (subject 11.3)

Method: reports/adoption_method.md. Three steps, in this order:
  listing  read ALL public model repositories (1000 per page, newest first) and keep, for each one:
           commit, downloads, pipeline tag, gated, number of files, signature-like file names.
  check    for a few repositories, compare the file names of the listing with the full file tree.
  commits  draw a stratified random sample, clone ONLY the Git history of each repository and
           classify every commit: unsigned, signed by the Hub ("platform"), signed by someone
           else ("publisher"). A "gpgsig" header shows a signature is PRESENT, not that it is VALID.

Raw listing -> data/adoption/ (ignored by Git). Small results -> stats/adoption/.
With --limit, everything goes to data/adoption_test/ and stats/adoption_test/ instead.
After an interruption, run the same command again: it resumes.

Usage:
    python src/adoption_scan.py all --limit 3000 --per-stratum 5   # test run
    python src/adoption_scan.py all                                # full run
"""
import argparse
import csv
import datetime
import gzip
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
HUB = "https://huggingface.co"
LISTING_URL = (HUB + "/api/models?limit={n}&sort=createdAt&direction=-1"
               "&expand[]=siblings&expand[]=downloads&expand[]=pipeline_tag&expand[]=sha&expand[]=gated")
SIGNATURE_SUFFIXES = (".sig", ".sigstore", ".sigstore.json")  # "model.sig" ends with ".sig"
PLATFORM_COMMITTERS = ("system@huggingface.co", "system@users.noreply.huggingface.co")
STRATA = ("top", "middle", "tail")
PAUSE = 0.65  # seconds after each API call: 500 calls per 300 s = one call every 0.6 s


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def stratum_of(downloads):
    """Fixed thresholds of the method (recent downloads)."""
    if downloads == 0:
        return "tail"
    return "middle" if downloads < 1000 else "top"


def names_hash(names):
    """One SHA-256 for a whole list of file names, so two lists can be compared cheaply."""
    return hashlib.sha256("\n".join(sorted(names)).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ HTTP and rate limit

def get(url):
    """GET a URL of the Hub API, respecting the rate limit. Retries 5 times, then gives up.
    The Hub sends a header like:  RateLimit: "api";r=488;t=191  (r = calls left, t = seconds to reset)"""
    for attempt in range(1, 6):
        try:
            response = requests.get(url, timeout=60)
        except requests.RequestException as error:
            print(f"  network error, attempt {attempt}/5: {error}", flush=True)
            time.sleep(10 * attempt)
            continue
        match = re.search(r"r=(\d+);t=(\d+)", response.headers.get("RateLimit", ""))
        left, reset = (int(match.group(1)), int(match.group(2))) if match else (None, 60)
        if response.status_code == 429:  # too many requests: wait until the window resets
            print(f"  rate limited, waiting {reset + 1} s", flush=True)
            time.sleep(reset + 1)
            continue
        if response.status_code >= 500:  # server error: wait a bit and retry
            time.sleep(10 * attempt)
            continue
        time.sleep(reset + 1 if left is not None and left < 3 else PAUSE)
        return response  # 200, or a 4xx that the caller logs as a failure
    raise RuntimeError(f"gave up after 5 attempts: {url}")


# ------------------------------------------------------------------ files

def folders(limit):
    suffix = "_test" if limit else ""  # a test run never mixes with the real run
    data, out = ROOT / "data" / f"adoption{suffix}", ROOT / "stats" / f"adoption{suffix}"
    (data / "pages").mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    return data, out


def append_csv(path, header, row):
    """Add one row to a CSV file; write the header first if the file is new."""
    is_new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(header)
        writer.writerow(row)


def log_failure(out, step, target, reason):
    print(f"  FAILED {step} {target}: {reason}", flush=True)
    append_csv(out / "failures.csv", ["time_utc", "step", "target", "reason"], [utc_now(), step, target, reason])


def record_run(args, out, step):
    """Append date, exact command and versions of this run to run_info.json."""
    git = subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip()
    run = {"step": step, "started_utc": utc_now(), "command": "python " + " ".join(sys.argv),
           "python": sys.version.split()[0], "requests": requests.__version__, "git": git,
           "limit": args.limit, "seed": args.seed, "per_stratum": args.per_stratum}
    path = out / "run_info.json"
    runs = json.loads(path.read_text()) if path.exists() else []
    path.write_text(json.dumps(runs + [run], indent=2) + "\n")
    return run


def read_listing(data):
    """Yield every repository of the listing once, page by page."""
    seen = set()
    for page in sorted((data / "pages").glob("*.jsonl.gz")):
        with gzip.open(page, "rt", encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if row["id"] not in seen:
                    seen.add(row["id"])
                    yield row


# ------------------------------------------------------------------ step 1: listing

def keep_fields(model):
    """The small part of one listing entry that we keep."""
    has_files = "siblings" in model
    names = [s["rfilename"] for s in model.get("siblings") or []]
    return {"id": model["id"], "sha": model.get("sha"), "downloads": model.get("downloads") or 0,
            "pipeline_tag": model.get("pipeline_tag"), "gated": model.get("gated") or False,
            "n_files": len(names) if has_files else None,
            "names_sha256": names_hash(names) if has_files else None,
            "sig_files": [n for n in names if n.lower().endswith(SIGNATURE_SUFFIXES)]}


def listing(args, data, out, run):
    state_file = data / "state.json"
    if state_file.exists():
        state = json.loads(state_file.read_text())
        print(f"resuming after page {state['pages']} ({state['repos']} repositories)", flush=True)
    else:
        state = {"next_url": LISTING_URL.format(n=min(1000, args.limit or 1000)), "pages": 0, "repos": 0}

    while state["next_url"] and not (args.limit and state["repos"] >= args.limit):
        response = get(state["next_url"])
        if response.status_code != 200:
            raise RuntimeError(f"listing page {state['pages'] + 1}: HTTP {response.status_code}")
        rows = [keep_fields(m) for m in response.json()]
        if args.limit:
            rows = rows[: args.limit - state["repos"]]
        # Write the page to a temporary file, then rename it: a page file is complete or absent.
        page_file = data / "pages" / f"{state['pages'] + 1:05d}.jsonl.gz"
        tmp_file = page_file.with_name(page_file.name + ".tmp")
        with gzip.open(tmp_file, "wt", encoding="utf-8") as f:
            f.writelines(json.dumps(row) + "\n" for row in rows)
        tmp_file.replace(page_file)
        state = {"next_url": response.links.get("next", {}).get("url"),
                 "pages": state["pages"] + 1, "repos": state["repos"] + len(rows)}
        state_file.write_text(json.dumps(state))  # the resume point
        print(f"page {state['pages']}: {state['repos']} repositories", flush=True)

    # Summary and list of candidates (to be checked by hand: the last column is left empty).
    rows = list(read_listing(data))
    candidates = sorted((r for r in rows if r["sig_files"]), key=lambda r: -r["downloads"])
    with open(out / "signature_candidates.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repo_id", "commit", "downloads", "pipeline_tag", "gated", "signature_like_files", "manual_check"])
        for r in candidates:
            writer.writerow([r["id"], r["sha"], r["downloads"], r["pipeline_tag"], r["gated"], ";".join(r["sig_files"]), ""])
    summary = {"run": run, "finished_utc": utc_now(), "pages_read": state["pages"],
               "repositories_read": state["repos"], "repositories_unique": len(rows),
               "without_file_list": sum(r["n_files"] is None for r in rows),
               "gated": sum(bool(r["gated"]) for r in rows), "candidates": len(candidates)}
    (out / "listing_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{len(rows)} repositories, {len(candidates)} with a signature-like file name", flush=True)


# ------------------------------------------------------------------ step 2: check of "siblings"

def tree_names(repo_id, commit):
    """All file names of a repository at a commit, from the full file tree (None if it fails)."""
    names, url = [], f"{HUB}/api/models/{repo_id}/tree/{commit}?recursive=true"
    while url:
        response = get(url)
        if response.status_code != 200:
            return None, f"HTTP {response.status_code}"
        names += [item["path"] for item in response.json() if item["type"] == "file"]
        url = response.links.get("next", {}).get("url")
    return names, ""


def check(args, data, out, run):
    rows = [r for r in read_listing(data) if r["n_files"] is not None and r["sha"]]
    step = max(1, len(rows) // args.check_n)  # spread the checked repositories over the listing
    with open(out / "siblings_check.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repo_id", "commit", "n_files_listing", "n_files_tree", "same_names"])
        for row in rows[::step][: args.check_n]:
            names, error = tree_names(row["id"], row["sha"])
            if names is None:
                log_failure(out, "check", row["id"], error)
                continue
            writer.writerow([row["id"], row["sha"], row["n_files"], len(names), names_hash(names) == row["names_sha256"]])
    print(f"siblings check written to {(out / 'siblings_check.csv').relative_to(ROOT)}", flush=True)


# ------------------------------------------------------------------ step 3: signed commits

def draw_sample(args, data, out, run):
    """Draw the stratified sample once and save it; later runs reuse the saved sample."""
    sample_file = out / "sample.csv"
    if sample_file.exists():
        with open(sample_file, newline="", encoding="utf-8") as f:
            return [(r["stratum"], r["repo_id"], int(r["downloads"])) for r in csv.DictReader(f)]
    groups = {name: [] for name in STRATA}
    for row in read_listing(data):
        groups[stratum_of(row["downloads"])].append((row["id"], row["downloads"]))
    (out / "strata.json").write_text(json.dumps({
        "run": run, "thresholds": "tail: 0, middle: 1 to 999, top: 1000 or more (recent downloads)",
        "stratum_sizes": {name: len(g) for name, g in groups.items()},
        "seed": args.seed, "per_stratum": args.per_stratum}, indent=2) + "\n")
    rng = random.Random(args.seed)
    sample = []
    for name in STRATA:  # sorted first, so the same seed always gives the same sample
        for repo_id, downloads in rng.sample(sorted(groups[name]), min(args.per_stratum, len(groups[name]))):
            sample.append((name, repo_id, downloads))
    with open(sample_file, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["stratum", "repo_id", "downloads"]] + sample)
    return sample


def git(*arguments, timeout=60):
    # Never ask for a password: no terminal prompt, and no pop-up window from the
    # Git Credential Manager (installed with Git for Windows).
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1", GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    return subprocess.run(["git", *arguments], env=env, capture_output=True, text=True,
                          errors="replace", timeout=timeout)


def clone_history(repo_id, folder, timeout):
    """Clone only the history (commits and trees, no file content). Returns (status, detail)."""
    try:
        # "-c credential.helper=" turns off saved logins, so every machine clones as an anonymous user.
        result = git("-c", "credential.helper=", "clone", "--quiet", "--filter=blob:none", "--no-checkout",
                     f"{HUB}/{repo_id}", str(folder), timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", f"more than {timeout} s"
    if result.returncode == 0:
        return "ok", ""
    text = result.stderr.lower()
    if "429" in text or "too many requests" in text:
        status = "rate_limited"
    elif any(word in text for word in ("401", "403", "username", "terminal prompts disabled")):
        status = "gated_or_private"
    elif "not found" in text or "404" in text:
        status = "not_found"
    else:
        status = "git_error"
    return status, (result.stderr.strip().splitlines() or [""])[-1][:200]


def classify_commits(folder):
    """Read every commit of the default branch with 'git cat-file commit <sha>'."""
    shas = git("-C", str(folder), "rev-list", "HEAD").stdout.split()
    counts = {"head": shas[0] if shas else None, "commits": len(shas),
              "unsigned": 0, "platform": 0, "publisher": 0, "publisher_committers": set()}
    for sha in shas:
        header = git("-C", str(folder), "cat-file", "commit", sha).stdout.split("\n\n", 1)[0]
        committer = re.search(r"^committer .*<([^>]*)>", header, re.MULTILINE).group(1)
        if not re.search(r"^gpgsig(-sha256)? ", header, re.MULTILINE):
            counts["unsigned"] += 1
        elif committer in PLATFORM_COMMITTERS:
            counts["platform"] += 1
        else:
            counts["publisher"] += 1
            counts["publisher_committers"].add(committer)
    return counts


def wilson(k, n, z=1.96):
    """95% Wilson interval of a proportion k/n."""
    if n == 0:
        return None
    center = (k + z * z / 2) / (n + z * z)
    half = z * math.sqrt(k * (n - k) / n + z * z / 4) / (n + z * z)
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def summarize_commits(out, run):
    sizes = json.loads((out / "strata.json").read_text())["stratum_sizes"]
    with open(out / "commits.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    result, weighted = {}, 0.0
    for name in STRATA:
        mine = [r for r in rows if r["stratum"] == name]
        ok = [r for r in mine if r["status"] == "ok"]
        k = sum(int(r["publisher_signed"]) > 0 for r in ok)
        result[name] = {"population": sizes[name], "sampled": len(mine), "failed": len(mine) - len(ok),
                        "ok": len(ok), "with_publisher_signed_commit": k,
                        "with_platform_signed_commit": sum(int(r["platform_signed"]) > 0 for r in ok),
                        "share_publisher": round(k / len(ok), 4) if ok else None,
                        "wilson_95": wilson(k, len(ok))}
        if ok:
            weighted += sizes[name] / sum(sizes.values()) * k / len(ok)
    summary = {"run": run, "finished_utc": utc_now(), "strata": result,
               "weighted_share_publisher": round(weighted, 6),
               "note": "a gpgsig header shows a signature is present, not that it is valid"}
    (out / "commits_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(result, indent=2), flush=True)


def commits(args, data, out, run):
    sample = draw_sample(args, data, out, run)
    done = set()
    if (out / "commits.csv").exists():
        with open(out / "commits.csv", newline="", encoding="utf-8") as f:
            done = {r["repo_id"] for r in csv.DictReader(f)}
    print(f"sample: {len(sample)} repositories, {len(done)} already done", flush=True)
    header = ["stratum", "repo_id", "downloads", "status", "head_commit", "commits", "unsigned",
              "platform_signed", "publisher_signed", "publisher_committers"]
    for i, (stratum, repo_id, downloads) in enumerate(sample, 1):
        if repo_id in done:
            continue
        # ignore_cleanup_errors: on Windows, Git leaves read-only files that can block the cleanup;
        # a leftover temporary folder must not stop an overnight run.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp) / "repo"
            status, detail = clone_history(repo_id, folder, args.clone_timeout)
            if status == "rate_limited":  # wait for the window to reset, then try once more
                time.sleep(300)
                folder = Path(tmp) / "retry"  # a new empty folder: no need to delete the first one
                status, detail = clone_history(repo_id, folder, args.clone_timeout)
            c = classify_commits(folder) if status == "ok" else None
        if c and c["commits"] == 0:
            status, detail, c = "no_commits", "empty repository", None
        row = [stratum, repo_id, downloads, status] + (
            [c["head"], c["commits"], c["unsigned"], c["platform"], c["publisher"], ";".join(sorted(c["publisher_committers"]))]
            if c else ["", "", "", "", "", ""])
        append_csv(out / "commits.csv", header, row)
        if status != "ok":
            log_failure(out, "commits", repo_id, f"{status}: {detail}")
        if i % 10 == 0 or i == len(sample):
            print(f"{i}/{len(sample)} repositories", flush=True)
        time.sleep(1)  # be gentle with the Git server too
    summarize_commits(out, run)


# ------------------------------------------------------------------ main

def main():
    parser = argparse.ArgumentParser(description="Signing adoption on the Hugging Face Hub (11.3)")
    parser.add_argument("step", choices=["listing", "check", "commits", "all"])
    parser.add_argument("--limit", type=int, help="test run: stop the listing after this many repositories")
    parser.add_argument("--per-stratum", type=int, default=300, help="repositories drawn per stratum")
    parser.add_argument("--seed", type=int, default=11, help="seed of the random draw")
    parser.add_argument("--check-n", type=int, default=20, help="repositories used by the 'check' step")
    parser.add_argument("--clone-timeout", type=int, default=300, help="seconds before a clone is abandoned")
    args = parser.parse_args()

    # Refuse to run if the raw data could end up in Git (exit code 0 = path is ignored).
    if subprocess.run(["git", "check-ignore", "-q", "data/adoption"], cwd=ROOT).returncode != 0:
        print("data/ is not ignored by Git (or this is not a Git repository): add 'data/' to .gitignore.")
        return 2

    data, out = folders(args.limit)
    steps = ["listing", "check", "commits"] if args.step == "all" else [args.step]
    for step in steps:
        run = record_run(args, out, step)
        try:
            {"listing": listing, "check": check, "commits": commits}[step](args, data, out, run)
        except RuntimeError as error:
            log_failure(out, step, "-", str(error))
            print("Progress is saved: run the same command again to resume.")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

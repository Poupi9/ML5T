#!/usr/bin/env python3
"""adoption_check.py -- is a signature-like file really an OMS signature? (subject 11.3)

A file name is not a signature: many ".sig" files have nothing to do with model signing.
For every candidate of stats/adoption/signature_candidates.csv, this script downloads the
signature-like files at the pinned commit and classifies their FORMAT:
  oms                    JSON, mediaType starts with "application/vnd.dev.sigstore.bundle", and the
                         base64 dsseEnvelope.payload has predicateType https://model_signing/signature/v1.0
  other_sigstore_bundle  a Sigstore bundle with another predicateType (or no DSSE envelope)
  other_format           anything else (not JSON, or JSON that is not a Sigstore bundle)
  unreachable            gated, deleted, too large (over 1 MB) or network failure
This checks the FORMAT only. No signature is verified: an "oms" file may still be invalid.

Per repository: every model.sig, .sigstore and .sigstore.json file, plus at most 3 other .sig
files; the number of files not checked is recorded.
Safety: the files come from strangers. They are read only as bytes and parsed as JSON, never
executed, never unpickled, and never written to disk.

Output in stats/adoption/ (stats/adoption_test/ with --limit):
  signature_check.csv           one row per file: repository, commit, file, class, predicateType, detail
  signature_check_repos.csv     one row per repository: files checked, files not checked, class
  signature_check_summary.json  repositories and files per class, every predicateType found
Failures are also logged in failures.csv. After an interruption, run the same command again.

Usage:
    python src/adoption_check.py --limit 50     # test on the first 50 repositories
    python src/adoption_check.py                # all candidates
"""
import argparse
import base64
import collections
import csv
import datetime
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

from adoption_scan import HUB, ROOT, append_csv, log_failure, utc_now

MAX_BYTES = 1_000_000  # never download more than 1 MB per file
OMS_PREDICATE = "https://model_signing/signature/v1.0"
BUNDLE_PREFIX = "application/vnd.dev.sigstore.bundle"
MAX_OTHER_SIG = 3
PAUSE = 0.1  # seconds after each download: 3000 per 300 s = one every 0.1 s ("resolvers" limit)
CLASS_ORDER = ["oms", "other_sigstore_bundle", "other_format", "unreachable"]  # best first


def is_priority(path):
    """model.sig and Sigstore bundle names are always checked; other .sig files are capped."""
    name = path.lower().split("/")[-1]
    return name == "model.sig" or name.endswith((".sigstore", ".sigstore.json"))


def classify(data):
    """Classify the bytes of one file. Returns (class, predicateType). Only JSON parsing, no execution."""
    try:
        doc = json.loads(data)
    except (UnicodeDecodeError, ValueError):
        return "other_format", ""
    if not isinstance(doc, dict) or not str(doc.get("mediaType", "")).startswith(BUNDLE_PREFIX):
        return "other_format", ""
    try:
        statement = json.loads(base64.b64decode(doc["dsseEnvelope"]["payload"]))
        predicate_type = str(statement.get("predicateType", ""))
    except (KeyError, TypeError, ValueError, AttributeError):
        return "other_sigstore_bundle", ""  # a bundle without a readable DSSE in-toto payload
    return ("oms" if predicate_type == OMS_PREDICATE else "other_sigstore_bundle"), predicate_type


def fetch(url):
    """Download at most MAX_BYTES of a URL, respecting the rate limit.
    Returns (bytes, "") on success or (None, reason) on failure."""
    for attempt in range(1, 6):
        try:
            with requests.get(url, stream=True, timeout=60) as response:
                # The rate-limit header is on the first answer (before the redirect), or on the last one.
                header = next((r.headers["RateLimit"] for r in [*response.history, response] if "RateLimit" in r.headers), "")
                match = re.search(r"r=(\d+);t=(\d+)", header)
                left, reset = (int(match.group(1)), int(match.group(2))) if match else (None, 60)
                if response.status_code == 429:
                    print(f"  rate limited, waiting {reset + 1} s", flush=True)
                    time.sleep(reset + 1)
                    continue
                if response.status_code >= 500:
                    time.sleep(10 * attempt)
                    continue
                time.sleep(reset + 1 if left is not None and left < 3 else PAUSE)
                if response.status_code in (401, 403):
                    return None, f"gated or private (HTTP {response.status_code})"
                if response.status_code != 200:
                    return None, f"HTTP {response.status_code}"
                size = response.headers.get("Content-Length")
                if size and int(size) > MAX_BYTES:
                    return None, f"too large ({int(size)} bytes)"
                data = b""
                for chunk in response.iter_content(65536):
                    data += chunk
                    if len(data) > MAX_BYTES:
                        return None, "too large (over 1 MB)"
                return data, ""
        except requests.RequestException as error:
            print(f"  network error, attempt {attempt}/5: {error}", flush=True)
            time.sleep(10 * attempt)
    return None, "gave up after 5 attempts"


def main():
    parser = argparse.ArgumentParser(description="Check the format of signature-like files (11.3)")
    parser.add_argument("--limit", type=int, help="test run: only the first N candidate repositories")
    args = parser.parse_args()
    stats = ROOT / "stats" / "adoption"
    out = ROOT / "stats" / ("adoption_test" if args.limit else "adoption")
    out.mkdir(parents=True, exist_ok=True)

    # 0. Our own signature (level 1) must be recognised, or the classifier is wrong: stop.
    own_class, own_type = classify((ROOT / "stats" / "level1" / "model.sig").read_bytes())
    print(f"stats/level1/model.sig -> {own_class} ({own_type})", flush=True)
    if own_class != "oms":
        print("Our own OMS signature is not classified as 'oms': fix classify() first.")
        return 1

    with open(stats / "signature_candidates.csv", newline="", encoding="utf-8") as f:
        candidates = list(csv.DictReader(f))[: args.limit]

    # 1. Which files to check per repository (and how many are left out).
    plan, not_checked = [], {}
    for c in candidates:
        files = c["signature_like_files"].split(";")
        chosen = [p for p in files if is_priority(p)] + [p for p in files if not is_priority(p)][:MAX_OTHER_SIG]
        not_checked[c["repo_id"]] = len(files) - len(chosen)
        plan += [(c["repo_id"], c["commit"], path) for path in chosen]

    # 2. Download and classify; resume by skipping rows already written.
    result_file = out / "signature_check.csv"
    header = ["repository", "commit", "file", "class", "predicateType", "detail"]
    done = set()
    if result_file.exists():
        with open(result_file, newline="", encoding="utf-8") as f:
            done = {(r["repository"], r["file"]) for r in csv.DictReader(f)}
    started = utc_now()
    print(f"{len(candidates)} repositories, {len(plan)} files to check, {len(done)} already done", flush=True)
    for i, (repo, commit, path) in enumerate(plan, 1):
        if (repo, path) in done:
            continue
        data, reason = fetch(f"{HUB}/{repo}/resolve/{commit}/{quote(path)}")
        if data is None:
            file_class, predicate_type = "unreachable", ""
            log_failure(out, "check_signatures", f"{repo}/{path}", reason)
        else:
            file_class, predicate_type = classify(data)  # data stays in memory only
            if file_class == "other_sigstore_bundle" and not predicate_type:
                reason = "no DSSE payload (for example a messageSignature bundle that signs one file)"
        append_csv(result_file, header, [repo, commit, path, file_class, predicate_type, reason])
        if i % 100 == 0 or i == len(plan):
            print(f"{i}/{len(plan)} files", flush=True)

    # 3. Summaries: a repository takes the best class among its files (oms first).
    with open(result_file, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    per_repo = collections.defaultdict(list)
    for r in rows:
        per_repo[r["repository"]].append(r["class"])
    repo_rows = [[repo, len(classes), not_checked.get(repo, 0), min(classes, key=CLASS_ORDER.index)]
                 for repo, classes in per_repo.items()]
    with open(out / "signature_check_repos.csv", "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["repository", "files_checked", "files_not_checked", "class"]] + repo_rows)
    summary = {
        "started_utc": started, "finished_utc": utc_now(), "command": "python " + " ".join(sys.argv),
        "python": sys.version.split()[0], "requests": requests.__version__, "partial": bool(args.limit),
        "own_signature_check": {"file": "stats/level1/model.sig", "class": own_class, "predicateType": own_type},
        "repositories": len(per_repo), "files_checked": len(rows),
        "files_not_checked": sum(not_checked.values()),
        "repositories_per_class": {c: sum(r[3] == c for r in repo_rows) for c in CLASS_ORDER},
        "files_per_class": {c: sum(r["class"] == c for r in rows) for c in CLASS_ORDER},
        "predicate_types_found": dict(collections.Counter(r["predicateType"] for r in rows if r["predicateType"])),
        "note": "format check only: no signature was verified, an 'oms' file may still be invalid",
    }
    (out / "signature_check_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

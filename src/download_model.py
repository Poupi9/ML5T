#!/usr/bin/env python3
"""download_model.py -- download the subset of bert-base-uncased that we sign (level 1).

The commit is pinned, and every file is checked against the hash recorded by
inventory.py (SHA-256 for LFS files, Git blob id for small files).

Usage (run inventory.py on google-bert/bert-base-uncased first):
    python src/download_model.py
"""
import hashlib
import json
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download

REPO_ID = "google-bert/bert-base-uncased"
COMMIT = "86b5e0934494bd15c9632b12f734a8a67f723594"
FILES = ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "vocab.txt"]

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "models" / "bert-base-uncased"          # ignored by Git
INVENTORY = ROOT / "stats" / "inventory" / "google-bert__bert-base-uncased.json"


def file_matches(path, record):
    """Compare a local file with the hash given by the Hub."""
    data = path.read_bytes()
    if record["lfs_sha256"]:
        return hashlib.sha256(data).hexdigest() == record["lfs_sha256"]
    # Git blob id = SHA-1 of "blob <size>\0" followed by the content
    header = f"blob {len(data)}\0".encode()
    return hashlib.sha1(header + data).hexdigest() == record["git_blob_id"]


def main():
    records = {f["path"]: f for f in json.loads(INVENTORY.read_text())["files"]}
    TARGET.mkdir(parents=True, exist_ok=True)
    all_ok = True
    for name in FILES:
        cached = hf_hub_download(REPO_ID, name, revision=COMMIT)
        local = TARGET / name
        shutil.copyfile(cached, local)  # real copy: the folder to sign has no links or cache files
        ok = file_matches(local, records[name])
        all_ok = all_ok and ok
        print(f"{name:25} {local.stat().st_size:>11} bytes   hash {'OK' if ok else 'MISMATCH'}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""inventory.py -- list the files of a Hugging Face repository WITHOUT downloading the weights.

Input : a repository id (and ideally a commit hash).
Output: stats/inventory/<owner>__<name>.json

For each file we record its name, size, category, Git blob id and LFS SHA-256.
The Hub API gives us all of this for free, so no big download is needed.
We only download config.json (a few KB) to look for "auto_map", which points
to code stored in ANOTHER repository.

Usage:
    python src/inventory.py distilbert/distilbert-base-uncased
    python src/inventory.py distilbert/distilbert-base-uncased --revision <commit hash>
"""
import argparse
import datetime
import json
from pathlib import Path

import huggingface_hub
from huggingface_hub import HfApi, hf_hub_download

WEIGHT_EXTENSIONS = (".safetensors", ".bin", ".pt", ".pth", ".gguf", ".h5", ".onnx", ".msgpack", ".ot")
SIGNATURE_NAMES = ("model.sig",)
SIGNATURE_EXTENSIONS = (".sig", ".sigstore", ".sigstore.json")


def categorize(filename):
    """Put a file in one category, based only on its name (a simple guess)."""
    name = filename.lower()
    if "tokenizer" in name or name in ("vocab.txt", "vocab.json", "merges.txt", "special_tokens_map.json", "added_tokens.json"):
        return "tokenizer"
    if name == "config.json" or name.endswith("_config.json") or name.endswith(".index.json"):
        return "config"
    if name in SIGNATURE_NAMES or name.endswith(SIGNATURE_EXTENSIONS):
        return "signature"
    if name.endswith(WEIGHT_EXTENSIONS):
        return "weights"
    if name.endswith(".py"):
        return "code"
    if name.endswith(".md") or name.startswith("license"):
        return "documentation"
    return "other"


def read_auto_map(repo_id, commit):
    """Download config.json only, and return its "auto_map" (or None)."""
    path = hf_hub_download(repo_id, "config.json", revision=commit)
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    return config.get("auto_map")


def inventory(repo_id, revision=None):
    info = HfApi().model_info(repo_id, revision=revision, files_metadata=True)

    files = []
    for f in info.siblings:
        files.append({
            "path": f.rfilename,
            "size": f.size,
            "category": categorize(f.rfilename),
            "git_blob_id": f.blob_id,
            "lfs_sha256": f.lfs.sha256 if f.lfs else None,  # None = small file, not stored with LFS
        })

    has_config = any(f["path"] == "config.json" for f in files)
    base_models = [t.split(":")[-1] for t in info.tags if t.startswith("base_model:")]

    return {
        "repo_id": repo_id,
        "commit": info.sha,
        "collected_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "huggingface_hub_version": huggingface_hub.__version__,
        "gated": info.gated,
        "downloads": info.downloads,
        "base_models": base_models,
        "auto_map": read_auto_map(repo_id, info.sha) if has_config else None,
        "signature_files": [f["path"] for f in files if f["category"] == "signature"],
        "total_size": sum(f["size"] or 0 for f in files),
        "files": sorted(files, key=lambda f: f["path"]),
    }


def main():
    parser = argparse.ArgumentParser(description="Inventory of a Hugging Face repository")
    parser.add_argument("repo_id")
    parser.add_argument("--revision", default=None, help="commit hash to pin (default: latest commit, which is recorded)")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "stats" / "inventory"))
    args = parser.parse_args()

    try:
        result = inventory(args.repo_id, args.revision)
    except Exception as error:  # gated, deleted, network error... we report it instead of hiding it
        print(f"FAILED {args.repo_id}: {type(error).__name__}: {error}")
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / (args.repo_id.replace("/", "__") + ".json")
    out_file.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{args.repo_id} @ {result['commit']}: {len(result['files'])} files, "
          f"{result['total_size'] / 1e9:.2f} GB, signature files: {result['signature_files'] or 'none'} -> {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

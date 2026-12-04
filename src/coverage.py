#!/usr/bin/env python3
"""coverage.py -- which files of a repository does an OMS signature cover? (subject 11.1)

Reads stats/inventory/*.json (written by src/inventory.py).
- google-bert/bert-base-uncased: we signed it ourselves (stats/level1/model.sig). The real
  manifest is read from the signature: a file is covered only if it is listed there.
  We signed only a subset of the repository, so most files are NOT covered.
- Other repositories: no signature exists. We show what model_signing would cover by default
  if the whole repository were signed: every file except the paths it ignores by default.

Default ignored paths, read in the model_signing 1.1.1 source:
  hashing.py (Config.hash, ignore_git_paths=True by default): ".git/", ".gitattributes",
  ".github/", ".gitignore" -- relative to the model folder, so only at the top level.
  _cli.py (sign command): the signature file itself is also ignored (default name model.sig).

Also flagged: code loaded from another repository (auto_map value containing "--"), the same
weights stored in several formats, and several tokenizer files.

Output: stats/coverage.csv (one row per file) and stats/coverage_summary.md (one row per repository).
Usage:  python src/coverage.py
"""
import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIGNATURES = {"google-bert/bert-base-uncased": ROOT / "stats" / "level1" / "model.sig"}
DEFAULT_IGNORED = [".git/", ".gitattributes", ".github/", ".gitignore", "model.sig"]


def read_manifest(sig_path):
    """Decode the DSSE payload of a Sigstore bundle: {file name: sha256} and the ignored paths."""
    bundle = json.loads(sig_path.read_text(encoding="utf-8"))
    statement = json.loads(base64.b64decode(bundle["dsseEnvelope"]["payload"]))
    predicate = statement["predicate"]
    digests = {r["name"]: r["digest"] for r in predicate["resources"]}
    return digests, predicate["serialization"].get("ignore_paths", [])


def is_ignored(path, ignored):
    """True if path is an ignored file, or inside an ignored folder (top level only)."""
    return any(path == p.rstrip("/") or path.startswith(p.rstrip("/") + "/") for p in ignored)


def weight_format(path):
    """Name the format of a weight file (the extension alone is not enough: CoreML uses .bin)."""
    name = path.lower()
    if ".mlpackage/" in name:
        return "coreml"
    for ending, fmt in ((".safetensors", "safetensors"), (".bin", "pytorch"), (".pt", "pytorch"), (".pth", "pytorch"),
                        (".h5", "tensorflow"), (".msgpack", "flax"), (".ot", "rust"), (".onnx", "onnx"), (".gguf", "gguf")):
        if name.endswith(ending):
            return fmt
    return "other"


def analyse(inv):
    """Return the rows of coverage.csv and the summary of one repository."""
    repo, files = inv["repo_id"], inv["files"]
    signed = repo in SIGNATURES
    if signed:
        manifest, ignored = read_manifest(SIGNATURES[repo])
    else:
        manifest, ignored = None, DEFAULT_IGNORED

    formats = sorted({weight_format(f["path"]) for f in files if f["category"] == "weights"})
    tokenizer_files = [f["path"] for f in files if f["category"] == "tokenizer"]
    remote_code = sorted({v.split("--")[0] for v in (inv.get("auto_map") or {}).values() if "--" in v})

    rows = []
    for f in files:
        path = f["path"]
        if is_ignored(path, ignored):
            covered, reason = False, ("ignored: listed in the signature's ignore_paths" if signed
                                      else "ignored by default (git-related path or signature file)")
        elif not signed:
            covered, reason = True, "would be covered if the whole repository were signed (default options)"
        elif path not in manifest:
            covered, reason = False, "not in our signed subset"
        elif f["lfs_sha256"] is None:
            covered, reason = True, "in the manifest (small file: the Hub gives no SHA-256 to compare)"
        elif f["lfs_sha256"] == manifest[path]:
            covered, reason = True, "in the manifest, same SHA-256 as the Hub file"
        else:
            covered, reason = True, "in the manifest, but SHA-256 DIFFERS from the Hub file"
        if f["category"] == "weights" and len(formats) > 1:
            reason += f"; weights also stored in {len(formats)} formats"
        if f["category"] == "tokenizer" and len(tokenizer_files) > 1:
            reason += f"; one of {len(tokenizer_files)} tokenizer files"
        rows.append([repo, path, f["category"], covered, reason])

    if signed:  # a file listed in the manifest but absent from the repository would be a red flag
        for name in sorted(set(manifest) - {f["path"] for f in files}):
            rows.append([repo, name, "unknown", True, "in the manifest but NOT in the repository"])
    for other in remote_code:  # this code runs at load time but can never be in this manifest
        rows.append([repo, f"{other} (remote code)", "code", False,
                     "loaded at run time from another repository (auto_map), outside this repository's manifest"])

    sizes = {f["path"]: f["size"] or 0 for f in files}
    covered_bytes = sum(sizes.get(r[1], 0) for r in rows if r[3])
    summary = {"repository": repo,
               "basis": "real manifest (our signature)" if signed else "default, if fully signed",
               "files": len(files), "covered": sum(r[3] for r in rows if r[1] in sizes),
               "covered_size_pct": round(100 * covered_bytes / max(1, sum(sizes.values())), 1),
               "weight_files": sum(f["category"] == "weights" for f in files),
               "weight_formats": ", ".join(formats) or "-",
               "tokenizer_files": len(tokenizer_files),
               "remote_code": ", ".join(remote_code) or "-"}
    return rows, summary


def main():
    rows, summaries = [], []
    for path in sorted((ROOT / "stats" / "inventory").glob("*.json")):
        file_rows, summary = analyse(json.loads(path.read_text(encoding="utf-8")))
        rows += file_rows
        summaries.append(summary)

    with open(ROOT / "stats" / "coverage.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["repository", "file", "category", "covered", "reason"])
        writer.writerows(rows)

    headers = list(summaries[0])
    table = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    table += ["| " + " | ".join(str(s[h]) for h in headers) + " |" for s in summaries]
    text = ("# Coverage of an OMS signature per repository (generated by src/coverage.py)\n\n"
            "bert-base-uncased uses the real manifest of the signature we made, which covers only a "
            "subset of the repository. Every other row is hypothetical: what model_signing 1.1.1 would "
            "cover by default if the whole repository were signed.\n\n" + "\n".join(table) + "\n")
    (ROOT / "stats" / "coverage_summary.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"{len(rows)} rows -> stats/coverage.csv")


if __name__ == "__main__":
    main()

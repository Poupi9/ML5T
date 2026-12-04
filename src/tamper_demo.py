#!/usr/bin/env python3
"""tamper_demo.py -- one change to the tokenizer changes predictions, while the weights stay
byte for byte identical (subject 11.1).

Model: distilbert/distilbert-base-uncased-finetuned-sst-2-english (sentiment: POSITIVE/NEGATIVE),
pinned to the commit recorded in stats/inventory. Only the 4 files needed to run it are
downloaded (about 268 MB) into models/ (ignored by Git).

Steps:
  1. download            -> models/sst2/original
  2. copy and tamper     -> models/sst2/tampered: swap the lines of "good" and "bad" in vocab.txt
                            (the line number of a word in vocab.txt IS its token id)
  3. check               -> the ids of "good" and "bad" are swapped; only vocab.txt differs;
                            model.safetensors has the same SHA-256 as the Hub file
  4. run the sentences   -> same sentences through both copies: ids, prediction, score
  5. propagation         -> tampered tokenizer.save_pretrained(models/sst2/derivative), reload it

Output: stats/tamper_demo.csv (one row per sentence) and stats/tamper_demo.json (checks, shares,
date, command, versions).
Usage:  python src/tamper_demo.py
"""
import csv
import datetime
import hashlib
import json
import shutil
import sys
from pathlib import Path

import huggingface_hub
import tokenizers
import torch
import transformers
from huggingface_hub import snapshot_download
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
REPO = "distilbert/distilbert-base-uncased-finetuned-sst-2-english"
FILES = ["config.json", "model.safetensors", "tokenizer_config.json", "vocab.txt"]
WORD_A, WORD_B = "good", "bad"
BASE = ROOT / "models" / "sst2"

# 30 sentences that contain "good" or "bad", 25 controls that contain neither.
WITH_WORDS = [
    "good", "bad", "This movie is good.", "This movie is bad.", "The food was good.", "The food was bad.",
    "A good film with a good cast.", "A bad film with a bad cast.", "It was a good day.", "It was a bad day.",
    "The service was good and friendly.", "The service was bad and rude.", "Not good at all.", "Not bad at all.",
    "What a good idea!", "What a bad idea!", "The ending was good.", "The ending was bad.",
    "Good acting, good music.", "Bad acting, bad music.", "I had a good time.", "I had a bad time.",
    "The book is good but long.", "The book is bad but short.", "Good product, I recommend it.",
    "Bad product, do not buy it.", "The weather is good today.", "The weather is bad today.",
    "Pretty good overall.", "Pretty bad overall.",
]
CONTROLS = [
    "This movie is great.", "This movie is terrible.", "I loved every minute.", "I hated every minute.",
    "The food was delicious.", "The food was awful.", "A wonderful experience.", "A horrible experience.",
    "The staff were friendly.", "The staff were rude.", "Excellent value for money.", "A complete waste of money.",
    "I would come back.", "I will never come back.", "The plot was boring.", "The plot was exciting.",
    "Fantastic performance.", "Disappointing performance.", "It works perfectly.", "It broke after one day.",
    "The room was clean.", "The room was dirty.", "Highly recommended.", "Not recommended.", "An average film.",
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def folder_hashes(folder):
    """SHA-256 of every file of a model folder (the download cache folder .cache/ is skipped)."""
    return {p.relative_to(folder).as_posix(): sha256(p) for p in sorted(folder.rglob("*"))
            if p.is_file() and ".cache" not in p.relative_to(folder).parts}


def swap_lines(vocab_path, word_a, word_b):
    """Swap two words in vocab.txt: each takes the other's line number, so the other's token id."""
    lines = vocab_path.read_text(encoding="utf-8").split("\n")
    i, j = lines.index(word_a), lines.index(word_b)
    lines[i], lines[j] = lines[j], lines[i]
    vocab_path.write_text("\n".join(lines), encoding="utf-8")
    return i, j


def predict(folder, sentences):
    """Load tokenizer and model from one folder; return (tokenizer, [(ids, label, score)])."""
    tokenizer = AutoTokenizer.from_pretrained(folder)
    model = AutoModelForSequenceClassification.from_pretrained(folder).eval()
    results = []
    with torch.no_grad():
        for sentence in sentences:
            encoded = tokenizer(sentence, return_tensors="pt")
            probs = model(**encoded).logits.softmax(dim=-1)[0]
            best = int(probs.argmax())
            results.append((encoded["input_ids"][0].tolist(), model.config.id2label[best], round(float(probs[best]), 4)))
    return tokenizer, results


def main():
    inventory = json.loads((ROOT / "stats" / "inventory" / (REPO.replace("/", "__") + ".json")).read_text(encoding="utf-8"))
    commit = inventory["commit"]
    hub_sha = {f["path"]: f["lfs_sha256"] for f in inventory["files"]}

    # 1. Download the pinned commit (only the files needed to run the model).
    original, tampered, derivative = BASE / "original", BASE / "tampered", BASE / "derivative"
    snapshot_download(REPO, revision=commit, allow_patterns=FILES, local_dir=original)

    # 2. Copy, then make ONE change: swap "good" and "bad" in the tampered vocab.txt.
    shutil.rmtree(tampered, ignore_errors=True)
    shutil.copytree(original, tampered, ignore=shutil.ignore_patterns(".cache"))
    id_a, id_b = swap_lines(tampered / "vocab.txt", WORD_A, WORD_B)

    # 3. Checks: which files differ, and are the weights still the Hub's weights?
    before, after = folder_hashes(original), folder_hashes(tampered)
    changed_files = [name for name in before if before[name] != after.get(name)]
    weights_same = before["model.safetensors"] == after["model.safetensors"] == hub_sha["model.safetensors"]

    # 4. Same sentences through both copies.
    sentences = WITH_WORDS + CONTROLS
    tok_original, res_before = predict(original, sentences)
    tok_tampered, res_after = predict(tampered, sentences)
    ids_original = tok_original.convert_tokens_to_ids([WORD_A, WORD_B])
    ids_tampered = tok_tampered.convert_tokens_to_ids([WORD_A, WORD_B])

    rows, changed = [], {"with_words": 0, "control": 0}
    for k, sentence in enumerate(sentences):
        group = "with_words" if k < len(WITH_WORDS) else "control"
        (ids_b, label_b, score_b), (ids_a, label_a, score_a) = res_before[k], res_after[k]
        changed[group] += label_b != label_a
        rows.append([sentence, group, " ".join(map(str, ids_b)), " ".join(map(str, ids_a)),
                     label_b, score_b, label_a, score_a, label_b != label_a])
    with open(ROOT / "stats" / "tamper_demo.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sentence", "group", "ids_before", "ids_after", "prediction_before", "score_before",
                         "prediction_after", "score_after", "prediction_changed"])
        writer.writerows(rows)

    # 5. Propagation: publish the tampered tokenizer the way a fine-tune would, then reload it.
    shutil.rmtree(derivative, ignore_errors=True)
    tok_tampered.save_pretrained(derivative)
    ids_derivative = AutoTokenizer.from_pretrained(derivative).convert_tokens_to_ids([WORD_A, WORD_B])

    n_words, n_control = len(WITH_WORDS), len(CONTROLS)
    report = {
        "date_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "command": "python " + " ".join(sys.argv), "repository": REPO, "commit": commit,
        "versions": {"python": sys.version.split()[0], "torch": torch.__version__, "transformers": transformers.__version__,
                     "tokenizers": tokenizers.__version__, "huggingface_hub": huggingface_hub.__version__},
        "change": f'swapped lines {id_a} ("{WORD_A}") and {id_b} ("{WORD_B}") of vocab.txt',
        "ids_original": dict(zip([WORD_A, WORD_B], ids_original)),
        "ids_tampered": dict(zip([WORD_A, WORD_B], ids_tampered)),
        "swap_applied": ids_tampered == ids_original[::-1],
        "files_changed": changed_files,
        "model_safetensors_sha256": {"hub": hub_sha["model.safetensors"], "original": before["model.safetensors"],
                                     "tampered": after["model.safetensors"]},
        "weights_unchanged_and_equal_to_hub": weights_same,
        "sentences": {"with_words": n_words, "control": n_control},
        "predictions_changed": {"with_words": changed["with_words"], "control": changed["control"],
                                "share_with_words": round(changed["with_words"] / n_words, 4),
                                "share_control": round(changed["control"] / n_control, 4),
                                "share_all": round(sum(changed.values()) / len(sentences), 4)},
        "derivative_files": sorted(p.name for p in derivative.iterdir()),
        "ids_derivative": dict(zip([WORD_A, WORD_B], ids_derivative)),
        "derivative_carries_change": ids_derivative == ids_tampered,
    }
    (ROOT / "stats" / "tamper_demo.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

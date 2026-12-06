#!/usr/bin/env python3
"""signature_experiments.py -- tamper with the tokenizer AFTER or BEFORE signing (subject 11.1).

The change is the same in both experiments: swap the ids of "good" and "bad" in tokenizer.json.
  A (after signing) : the signature of level 1 (stats/level1/model.sig) must be REJECTED.
  B (before signing): we sign the tampered model, the signature must be ACCEPTED.
All work is done on copies in models/experiments/ (ignored by Git).

Usage (--identity is the identity the verifier EXPECTS, never read from the signature itself):
    python src/signature_experiments.py a --identity <signer identity>
    python src/signature_experiments.py b-prepare
    model_signing sign sigstore models/experiments/B --signature stats/experiments/B_model.sig
    python src/signature_experiments.py b-verify --identity <signer identity>
Results: stats/experiments/experiment_A.json and experiment_B.json
"""
import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL = ROOT / "models" / "bert-base-uncased"       # never modified
WORK = ROOT / "models" / "experiments"
OUT = ROOT / "stats" / "experiments"
PROVIDER = "https://github.com/login/oauth"
SENTENCE = "this movie is good"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_copy(name):
    folder = WORK / name
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(ORIGINAL, folder)
    return folder


def tamper(folder):
    """Swap the ids of "good" and "bad". Only 6 bytes change, the file size stays the same."""
    path = folder / "tokenizer.json"
    text = path.read_text(encoding="utf-8")
    assert text.count('"good":2204') == 1 and text.count('"bad":2919') == 1
    text = text.replace('"good":2204', '"good":2919').replace('"bad":2919', '"bad":2204')
    path.write_text(text, encoding="utf-8")


def token_ids(folder):
    return Tokenizer.from_file(str(folder / "tokenizer.json")).encode(SENTENCE).ids


def describe(folder):
    """What the model folder looks like: file hashes and how a sentence is tokenized."""
    return {"tokenizer_sha256": sha256(folder / "tokenizer.json"),
            "weights_sha256": sha256(folder / "model.safetensors"),
            "sentence": SENTENCE, "token_ids": token_ids(folder)}


def verify(folder, signature, identity):
    """Run the official verifier and keep its exit code and message."""
    command = [str(Path(sys.executable).parent / "model_signing"), "verify", "sigstore", str(folder),
               "--signature", str(signature), "--identity", identity, "--identity_provider", PROVIDER]
    result = subprocess.run(command, capture_output=True, text=True)
    lines = (result.stdout + result.stderr).strip().splitlines()
    message = "\n".join(lines[-6:]).replace(str(ROOT) + "/", "")
    print(f"  verify {folder.relative_to(ROOT)}: exit code {result.returncode}\n  {message}")
    return {"accepted": result.returncode == 0, "exit_code": result.returncode, "message": message}


def save(name, result):
    OUT.mkdir(parents=True, exist_ok=True)
    record = {"date_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
              "command": "python " + " ".join(["src/signature_experiments.py", sys.argv[1]]),
              "versions": {p: version(p) for p in ("model-signing", "sigstore", "tokenizers")},
              **result}
    (OUT / f"experiment_{name}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def experiment_a(identity):
    signature = ROOT / "stats" / "level1" / "model.sig"
    folder = make_copy("A")
    before = describe(folder)
    print("Control: untouched copy")
    control = verify(folder, signature, identity)
    tamper(folder)
    after = describe(folder)
    print("Tokenizer modified AFTER signing")
    tampered = verify(folder, signature, identity)
    save("A", {"before": before, "after": after, "control": control, "tampered": tampered})
    # A refusal only counts if it is for the right reason (not, for example, a network error).
    ok = control["accepted"] and not tampered["accepted"] and "Hash mismatch" in tampered["message"]
    print("As expected" if ok else "NOT as expected")
    return 0 if ok else 1


def b_prepare():
    folder = make_copy("B")
    tamper(folder)
    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Tampered copy ready: {folder.relative_to(ROOT)}  {SENTENCE!r} -> {token_ids(folder)}")
    return 0


def b_verify(identity):
    folder = WORK / "B"
    print("Tokenizer modified BEFORE signing")
    result = verify(folder, OUT / "B_model.sig", identity)
    save("B", {"original": describe(ORIGINAL), "signed_model": describe(folder), "verification": result})
    print("As expected" if result["accepted"] else "NOT as expected")
    return 0 if result["accepted"] else 1


def main():
    parser = argparse.ArgumentParser(description="Tokenizer tampering around an OMS signature")
    parser.add_argument("step", choices=["a", "b-prepare", "b-verify"])
    parser.add_argument("--identity", help="expected signer identity (needed to verify)")
    args = parser.parse_args()
    if args.step == "b-prepare":
        return b_prepare()
    if not args.identity:
        parser.error("--identity is required to verify a signature")
    return experiment_a(args.identity) if args.step == "a" else b_verify(args.identity)


if __name__ == "__main__":
    raise SystemExit(main())

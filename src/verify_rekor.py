#!/usr/bin/env python3
"""verify_rekor.py -- check Rekor inclusion and consistency proofs by hand (subject 11.2).

No official verification client: hashlib for the Merkle tree, "cryptography" only
for the ECDSA signature. Merkle trees as defined in RFC 6962 / RFC 9162.

Usage:
    SSL_CERT_FILE="$(.venv/bin/python -m certifi)" .venv/bin/python src/verify_rekor.py
"""
import base64, csv, hashlib, importlib.util, json, random, statistics, timeit
from pathlib import Path

import requests
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

STATS = Path(__file__).resolve().parent.parent / "stats"
REKOR = "https://rekor.sigstore.dev/api/v1/log"
b64 = base64.b64decode


def leaf_hash(data):
    return hashlib.sha256(b"\x00" + data).digest() # 0x00 = leaf


def node_hash(left, right):
    return hashlib.sha256(b"\x01" + left + right).digest() # 0x01 = internal node


def split(index, size):
    """Proof length: "inner" levels where the side depends on the index,
    then "border" levels (right edge of the tree) where the sibling is on the left."""
    inner = (index ^ (size - 1)).bit_length()
    return inner, bin(index >> inner).count("1")


def inclusion_root(leaf, index, size, path):
    """Climb from the leaf to the root. None if the index or the proof length is impossible."""
    inner, border = split(index, size)
    if not 0 <= index < size or len(path) != inner + border:
        return None
    node = leaf
    for level, sibling in enumerate(path):
        sibling_on_left = level >= inner or (index >> level) & 1
        node = node_hash(sibling, node) if sibling_on_left else node_hash(node, sibling)
    return node


def is_consistent(old_size, new_size, old_root, new_root, proof):
    """Rebuild BOTH roots from one proof: the old tree is still inside the new one."""
    if not 0 < old_size < new_size:
        return False
    inner, border = split(old_size - 1, new_size)
    shift = (old_size & -old_size).bit_length() - 1 # lowest complete subtree of the old tree
    inner -= shift
    if old_size == 1 << shift: # the old root is itself that subtree
        proof = [old_root] + proof
    if len(proof) != 1 + inner + border:
        return False
    old = new = proof[0]
    position = (old_size - 1) >> shift
    for level, sibling in enumerate(proof[1:]):
        if level >= inner or (position >> level) & 1: # sibling on the left: in both trees
            old, new = node_hash(sibling, old), node_hash(sibling, new)
        else: # sibling on the right: only in the new tree
            new = node_hash(new, sibling)
    return old == old_root and new == new_root


def read_checkpoint(text, key):
    """Check the signature of a signed tree head; return (tree_id, size, root)."""
    body, signatures = text.split("\n\n")
    signature = b64(signatures.split()[-1])[4:] # first 4 bytes = key hint
    key.verify(signature, (body + "\n").encode(), ec.ECDSA(hashes.SHA256())) # raises if invalid
    origin, size, root = body.split("\n")[:3]
    return origin.split(" - ")[1], int(size), b64(root)


def load_log_key(key_id):
    """Rekor's public key, from the trusted root shipped with sigstore (not from the log itself)."""
    package = Path(importlib.util.find_spec("sigstore").origin).parent
    trusted = package / "_store" / "https%3A%2F%2Ftuf-repo-cdn.sigstore.dev" / "trusted_root.json"
    log = next(l for l in json.loads(trusted.read_text())["tlogs"] if l["logId"]["keyId"] == key_id)
    return serialization.load_der_public_key(b64(log["publicKey"]["rawBytes"]))


def flip(data):
    return bytes([data[0] ^ 1]) + data[1:] # change one bit


def verify(entry, key):
    computed = inclusion_root(leaf_hash(entry["body"]), entry["index"], entry["size"], entry["path"])
    _, size, signed_root = read_checkpoint(entry["checkpoint"], key)
    return computed == entry["root"] == signed_root and size == entry["size"]


def negative_tests(entry, key):
    """Number of wrong inputs that are rejected (expected: 5)."""
    leaf, index, path = leaf_hash(entry["body"]), entry["index"], entry["path"]
    wrong_inputs = [
        (leaf_hash(flip(entry["body"])), index, path), # one bit of the entry changed
        (leaf, index, [flip(path[0])] + path[1:]),     # one bit of a proof hash changed
        (leaf, index ^ 1, path),                       # wrong position, so wrong order
    ]
    rejected = sum(inclusion_root(a, i, entry["size"], b) != entry["root"] for a, i, b in wrong_inputs)
    # A server changes the entry AND announces the matching root: only the signed root can stop it.
    forged = flip(entry["body"])
    false_root = inclusion_root(leaf_hash(forged), index, entry["size"], path)
    rejected += not verify(dict(entry, body=forged, root=false_root), key)
    rejected += not verify(dict(entry, size=entry["size"] + 1), key) # size differs from the signed one
    return rejected


def forged_checkpoint_rejected(entry, key):
    """A checkpoint whose size was modified must fail the signature check."""
    size = entry["size"]
    try:
        read_checkpoint(entry["checkpoint"].replace(str(size), str(size + 1)), key)
        return False
    except InvalidSignature:
        return True


def consistency_checks(old_size, new_size, old_root, new_root, proof):
    """(the proof is accepted, a wrong old root AND a wrong new root are both rejected)."""
    accepted = is_consistent(old_size, new_size, old_root, new_root, proof)
    wrong_old = is_consistent(old_size, new_size, flip(old_root), new_root, proof)
    wrong_new = is_consistent(old_size, new_size, old_root, flip(new_root), proof)
    return accepted, not (wrong_old or wrong_new)


def our_entry(tlog):
    """The log entry stored in our signature file (base64 fields)."""
    proof = tlog["inclusionProof"]
    return {"log_index": int(tlog["logIndex"]), "body": b64(tlog["canonicalizedBody"]),
            "index": int(proof["logIndex"]), "size": int(proof["treeSize"]), "root": b64(proof["rootHash"]),
            "path": [b64(h) for h in proof["hashes"]], "checkpoint": proof["checkpoint"]["envelope"]}


def fetch_entry(log_index):
    """One entry downloaded from Rekor (hex fields)."""
    reply = requests.get(f"{REKOR}/entries", params={"logIndex": log_index}, timeout=30)
    reply.raise_for_status()
    e = next(iter(reply.json().values()))
    if e["logIndex"] != log_index:
        raise SystemExit(f"Rekor returned another entry than {log_index}")
    p = e["verification"]["inclusionProof"]
    return {"log_index": log_index, "body": b64(e["body"]), "index": p["logIndex"],
            "size": p["treeSize"], "root": bytes.fromhex(p["rootHash"]),
            "path": [bytes.fromhex(h) for h in p["hashes"]], "checkpoint": p["checkpoint"]}


def check_consistency(ours, key):
    """From the tree head stored in our signature to the log's head today."""
    tree_id, old_size, old_root = read_checkpoint(ours["checkpoint"], key)
    info = requests.get(REKOR, timeout=30).json()
    head = next(h for h in [info] + (info.get("inactiveShards") or []) if h["treeID"] == tree_id)
    _, new_size, new_root = read_checkpoint(head["signedTreeHead"], key)
    reply = requests.get(f"{REKOR}/proof", timeout=30,
                         params={"firstSize": old_size, "lastSize": new_size, "treeID": tree_id})
    reply.raise_for_status()
    path = [bytes.fromhex(h) for h in reply.json()["hashes"]]
    consistent, wrong_rejected = consistency_checks(old_size, new_size, old_root, new_root, path)
    return {"old_size": old_size, "old_root": old_root.hex(),
            "new_size": new_size, "new_root": new_root.hex(), "proof": [h.hex() for h in path],
            "consistent": consistent, "wrong_root_rejected": wrong_rejected}


def main():
    bundle = json.loads((STATS / "level1" / "model.sig").read_text())
    tlog = bundle["verificationMaterial"]["tlogEntries"][0]
    key = load_log_key(tlog["logId"]["keyId"])
    ours = our_entry(tlog)

    # Is this log entry really about our signature?
    payload_hash = hashlib.sha256(b64(bundle["dsseEnvelope"]["payload"])).hexdigest()
    spec = json.loads(ours["body"])["spec"]
    same = (spec["payloadHash"]["value"] == payload_hash
            and spec["signatures"][0]["signature"] == bundle["dsseEnvelope"]["signatures"][0]["sig"])
    print("Log entry matches our payload and signature:", same)

    # Our entry and ten earlier entries of the same tree, chosen with a fixed seed.
    first = ours["log_index"] - ours["index"]
    chosen = random.Random(2026).sample(range(first, ours["log_index"]), 10)
    entries = [ours] + [fetch_entry(i) for i in chosen]

    rows = []
    for entry in entries:
        times = timeit.repeat(lambda: verify(entry, key), number=1, repeat=100)
        rows.append({"log_index": entry["log_index"], "tree_size": entry["size"],
                     "proof_length": len(entry["path"]), "verified": verify(entry, key),
                     "negative_tests_rejected": negative_tests(entry, key),
                     "median_time_us": round(statistics.median(times) * 1e6, 1)})
        print(rows[-1])
    with (STATS / "rekor_runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    forged_rejected = forged_checkpoint_rejected(ours, key)
    print("Modified checkpoint rejected:", forged_rejected)

    result = check_consistency(ours, key)
    (STATS / "rekor_consistency.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"Consistency {result['old_size']} -> {result['new_size']}: {result['consistent']}, "
          f"wrong root rejected: {result['wrong_root_rejected']}")

    ok = (same and forged_rejected and result["consistent"] and result["wrong_root_rejected"]
          and all(r["verified"] and r["negative_tests_rejected"] == 5 for r in rows))
    print("ALL CHECKS PASSED" if ok else "SOME CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

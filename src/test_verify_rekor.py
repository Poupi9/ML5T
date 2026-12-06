#!/usr/bin/env python3
"""test_verify_rekor.py -- offline checks used by the audit of verify_rekor.py (report, Section 8).

1. Compare the Merkle functions with a reference tree written from the RFC 9162 definitions.
2. Break verify_rekor.py on purpose, one change at a time, and see if its own checks notice.
Reads stats/level1/model.sig and stats/rekor_consistency.json. Writes nothing.

Usage:
    python src/test_verify_rekor.py
"""
import hashlib
import json
import types
from pathlib import Path

import verify_rekor as vr

ROOT = Path(__file__).resolve().parent.parent
SIZES = 130  # every tree size from 1 to 130, every position


def split_point(n):  # largest power of two smaller than n
    return 1 << ((n - 1).bit_length() - 1)


def tree_hash(d):  # RFC 9162, 2.1.1
    if len(d) == 1:
        return hashlib.sha256(b"\x00" + d[0]).digest()
    k = split_point(len(d))
    return hashlib.sha256(b"\x01" + tree_hash(d[:k]) + tree_hash(d[k:])).digest()


def inclusion_proof(m, d):  # RFC 9162, 2.1.3.1
    if len(d) == 1:
        return []
    k = split_point(len(d))
    if m < k:
        return inclusion_proof(m, d[:k]) + [tree_hash(d[k:])]
    return inclusion_proof(m - k, d[k:]) + [tree_hash(d[:k])]


def consistency_proof(m, d, complete=True):  # RFC 9162, 2.1.4.1
    if m == len(d):
        return [] if complete else [tree_hash(d)]
    k = split_point(len(d))
    if m <= k:
        return consistency_proof(m, d[:k], complete) + [tree_hash(d[k:])]
    return consistency_proof(m - k, d[k:], False) + [tree_hash(d[:k])]


def reference_test():
    data = [str(i).encode() for i in range(SIZES)]
    proofs = failures = 0
    for n in range(1, SIZES + 1):
        d, root = data[:n], tree_hash(data[:n])
        for i in range(n):
            path = inclusion_proof(i, d)
            proofs += 1
            failures += vr.inclusion_root(vr.leaf_hash(d[i]), i, n, path) != root
            for j in range(len(path)):  # one altered hash must change the result
                bad = path[:j] + [vr.flip(path[j])] + path[j + 1:]
                failures += vr.inclusion_root(vr.leaf_hash(d[i]), i, n, bad) == root
        for m in range(1, n):
            path, old = consistency_proof(m, d), tree_hash(d[:m])
            proofs += 1
            failures += not vr.is_consistent(m, n, old, root, path)
            for j in range(len(path)):
                bad = path[:j] + [vr.flip(path[j])] + path[j + 1:]
                failures += vr.is_consistent(m, n, old, root, bad)
    print(f"reference tree, sizes 1 to {SIZES}: {proofs} proofs, {failures} failures")
    return failures == 0


def own_checks(module):
    """True if every check of this version of the verifier passes (offline)."""
    tlog = json.loads((ROOT / "stats" / "level1" / "model.sig").read_text())["verificationMaterial"]["tlogEntries"][0]
    saved = json.loads((ROOT / "stats" / "rekor_consistency.json").read_text())
    key, entry = module.load_log_key(tlog["logId"]["keyId"]), module.our_entry(tlog)
    consistent, wrong_rejected = module.consistency_checks(
        saved["old_size"], saved["new_size"], bytes.fromhex(saved["old_root"]),
        bytes.fromhex(saved["new_root"]), [bytes.fromhex(h) for h in saved["proof"]])
    return (module.verify(entry, key) and module.negative_tests(entry, key) == 5
            and module.forged_checkpoint_rejected(entry, key) and consistent and wrong_rejected)


# name: (text in verify_rekor.py, replacement)
CHANGES = {
    "leaf prefix changed": ('b"\\x00" + data', 'b"\\x02" + data'),
    "node prefix changed": ('b"\\x01" + left', 'b"\\x03" + left'),
    "concatenation order swapped": ("node_hash(sibling, node) if sibling_on_left else node_hash(node, sibling)",
                                    "node_hash(node, sibling) if sibling_on_left else node_hash(sibling, node)"),
    "signed root not compared": ('== entry["root"] == signed_root', '== entry["root"]'),
    "signed size not compared": (' and size == entry["size"]', ""),
    "checkpoint signature not checked": ("    key.verify(signature", "    pass # key.verify(signature"),
    "old root not compared": ("return old == old_root and new == new_root", "return new == new_root"),
    "new root not compared": ("return old == old_root and new == new_root", "return old == old_root"),
    "proof length not checked": (" or len(path) != inner + border", ""),
}


def broken_versions():
    source = Path(vr.__file__).read_text(encoding="utf-8")
    for name, (text, replacement) in CHANGES.items():
        assert source.count(text) == 1, name
        module = types.ModuleType("broken")
        module.__file__ = vr.__file__
        exec(compile(source.replace(text, replacement), name, "exec"), module.__dict__)
        try:
            noticed = not own_checks(module)
        except Exception:  # a crash also tells the user that something is wrong
            noticed = True
        print(f"  {name:34} {'noticed' if noticed else 'NOT noticed'}")


if __name__ == "__main__":
    ok = reference_test() and own_checks(vr)
    print("unchanged verifier passes its checks:", own_checks(vr))
    print("deliberately broken versions:")
    broken_versions()
    raise SystemExit(0 if ok else 1)

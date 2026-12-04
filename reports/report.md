# Signing and transparency of machine-learning models

ESIEA, applied cryptography, subject 11 · Geoffrey Prevot and Dylan Ouwehand · December 2026 (draft)

## Contents

1. Problem statement and scope
2. Background and sources
3. Attacker models
4. Method
5. Results and analysis
6. Verification protocol
7. Cryptographic choices
8. Use of AI assistants
9. Conclusion

Then: Appendix (reproducing the results) and References.

---

## 1. Problem statement and scope

A user who downloads a model from the Hugging Face Hub loads files produced by a third party. These files contain weights, configuration and sometimes code. The ecosystem answers this risk with model signing.

Our question is: *when a tool answers "Verification succeeded" for a model, what has it actually established?*

We have four objectives:

1. Describe what an OpenSSF Model Signing (OMS) signature covers, and what it does not cover. We use real repositories pinned by commit hash.
2. Measure how much signing is used on the Hub. We document the sampling method and give confidence intervals.
3. Verify an inclusion proof and a consistency proof of the Rekor transparency log without the official client. We explain what this check adds.
4. Propose a verification protocol with an explicit attacker model. We compare it with TUF and in-toto.

**Excluded.**

- We design no new signature scheme and we train no model.
- We do not attack Sigstore, Rekor or Hugging Face. We only read their public interfaces and create two signatures of our own.
- We do not analyse the weights themselves (backdoors, pickle exploits).

**Working assumption.** Our measurements are snapshots. A repository can change or disappear afterwards.

## 2. Background and sources

**OpenSSF Model Signing.** The specification [3] defines a detached signature for a model folder. The signature contains a manifest. The manifest lists each file with its name, digest and algorithm. It also describes how the folder was serialized.

The manifest is the predicate `https://model_signing/signature/v1.0` of an in-toto Statement. A DSSE envelope wraps this statement, and a Sigstore bundle wraps the envelope. A signer can use a key, a certificate or Sigstore.

By default, the signature ignores a few Git paths. Verification must fail if the folder contains a file that the manifest does not list. The user can disable this rule by asking to ignore unsigned files. The guarantee therefore depends on the signature and on the options of the verifier (see Section 5.2). We used the reference implementation, `model_signing` [4].

**DSSE.** DSSE does not sign the raw payload [5]. It signs an encoding that includes the payload type and the lengths. A verifier therefore cannot read a signed payload as another type. The envelope does not authenticate its key identifier. A verifier must not use this identifier to decide whom to trust.

**Sigstore.** Sigstore replaces the long-lived key [6]. The signer first authenticates to an identity provider. The certificate authority Fulcio then issues a short-lived certificate. This certificate binds the identity to a new public key. Rekor, an append-only log, records the event. The user no longer relies on a protected private key. The user relies on the identity provider, the certificate authority and the log.

**Merkle logs.** Certificate Transparency introduced this construction in RFC 6962 [1]. RFC 9162 [2] now obsoletes it. Both documents are Experimental.

- Section 2.1.1 of RFC 9162 hashes leaves with a `0x00` prefix and internal nodes with `0x01`. This domain separation gives second preimage resistance.
- Sections 2.1.3.2 and 2.1.4.2 describe how to verify inclusion and consistency proofs.
- The RFC also describes a threat: a log can show different views to different clients. A client that checks proofs alone does not remove this threat.

**Adoption.** Jiang et al. [7] studied model reuse on Hugging Face. They measured GPG commit signing, among other risks. They found 132 signed repositories out of 63,182 (0.21 %). Their study predates model signing. It measures commits, not model signatures. We use it as a point of comparison, not as a trend. We collect our own data through the public Hub interfaces [8].

> **To be completed:** present TUF, PEP 458 and in-toto, and discuss them with the protocol of Section 6.

## 3. Attacker models

Every security statement in this report refers to one of these attackers.

- **A1, modification after signing.** This attacker changes files after the signature. The files can be in the user's copy (mirror, storage, transfer) or outside the signed folder, if the model refers to them. The attacker cannot sign under the expected identity. The user knows this identity from a trusted source and really runs the verification.
- **A2, modification before signing.** This attacker controls the content before the signature. Examples are a compromised build machine, a malicious contribution or the publisher.
- **A3, dishonest log.** This attacker operates the log and holds its key. The attacker wants to rewrite or remove a published entry, or to show different histories to different clients.

## 4. Method

### 4.1 Machines and versions

| Item | Description |
|---|---|
| Machine A | MacBook Air, Apple M1, 8 GB, macOS 26.7.3, Python 3.14.3. We used it to sign the model, run the Rekor verifier, run the tampering experiments and inventory `bert` and `distilbert` base. |
| Machine B | Lenovo laptop, Windows 11, Python 3.15.2, git 2.42.0. We ran the other inventories and the adoption scan. |
| Libraries | `model-signing` 1.1.1, `sigstore` 4.5.0, `cryptography` 50.0.2, `huggingface_hub` 1.33.0, `requests` 2.34.2, `tokenizers` 0.23.2. `requirements.txt` pins them all. |

We ran the six inventories of machine B again on machine A, at the same commits. The results were identical, except the collection date and the download counts.

### 4.2 Repositories

| Repository | Pinned commit (first 12 characters) |
|---|---|
| `distilbert/distilbert-base-uncased` | `12040accade4` |
| `distilbert/distilbert-base-uncased-finetuned-sst-2-english` | `714eb0fa89d2` |
| `google-bert/bert-base-uncased` | `86b5e0934494` |
| `mistralai/Mistral-7B-v0.1` | `27d67f1b5f57` |
| `teknium/OpenHermes-2.5-Mistral-7B` | `24c0bea14d53` |
| `TheBloke/OpenHermes-2.5-Mistral-7B-GGUF` | `5682e25bb033` |
| `nomic-ai/nomic-embed-text-v1.5` | `e9b6763023c6` |
| `nomic-ai/nomic-bert-2048` | `7710840340a0` |

The folder `stats/inventory/` contains the full hashes.

### 4.3 Inventory

`src/inventory.py` asks the Hub for the file list of a pinned commit. For each file, it records the size, the Git blob identifier and, for large (LFS) files, the SHA-256 digest. It does not download the weights. It only downloads `config.json`, to read `auto_map`. It recognises file categories and signature files from their *names* only.

### 4.4 Signature

We found no file named like a signature in `google-bert/bert-base-uncased`. **We created the signature studied here.**

`src/download_model.py` downloads five files at the pinned commit. It checks each file against the digest given by the Hub. We then signed this folder with Sigstore, using a GitHub identity:

```bash
model_signing sign sigstore models/bert-base-uncased --signature stats/level1/model.sig
```

### 4.5 Tokenizer tampering

`src/signature_experiments.py` works on copies of the signed folder. It swaps the identifiers of "good" (2204) and "bad" (2919) in `tokenizer.json`. This change modifies six bytes and keeps the file size.

- **Experiment A (attacker A1).** We verify an untouched copy against our signature (control). We apply the change. We verify again.
- **Experiment B (attacker A2).** We apply the change first. We sign the modified folder. We verify it.

We give the expected signer identity on the command line. The script never reads it from the signature being checked. We ran each experiment once. The outcome is a comparison of digests, not a statistical measurement.

### 4.6 Rekor proofs

`src/verify_rekor.py` uses `hashlib` for the tree and `cryptography` for ECDSA. It uses no Sigstore verification code. We write $H$ for SHA-256, $i$ for the leaf index and $n$ for the tree size:

$$\mathrm{leaf} = H(\mathtt{0x00} \,\|\, \mathrm{entry}), \qquad \mathrm{node} = H(\mathtt{0x01} \,\|\, \mathrm{left} \,\|\, \mathrm{right})$$

The audit path contains $\mathrm{inner} + \mathrm{border}$ hashes:

- $\mathrm{inner}$ is the bit length of $i \oplus (n-1)$;
- $\mathrm{border}$ is the number of 1 bits of $i \gg \mathrm{inner}$.

At level $j$, the sibling is on the left if $j \ge \mathrm{inner}$ or if bit $j$ of $i$ is 1. This is a compact formulation of the traversal. It is not a literal transcription of the loop of RFC 9162.

For each entry, the script runs four steps:

1. It computes the leaf from the entry body.
2. It climbs from the leaf to the root.
3. It compares this root with the announced root and with the root of the signed checkpoint.
4. It verifies the ECDSA signature of the checkpoint.

The script takes the log's public key from the trusted root shipped with the `sigstore` package, not from the log. For our own entry, it also checks that the entry records the hash of our payload and our signature.

**Data.** We verify our entry (log index 4232544628) and ten other entries of the same tree shard. We draw these ten entries among those preceding ours, with seed 2026. We time each verification 100 times and keep the median.

**Negative tests.** For each entry, the script must reject four wrong inputs: one flipped bit in the leaf, one swapped concatenation, a wrong index and a wrong root. It must also reject a checkpoint with a modified size and a wrong old root.

### 4.7 Adoption scan

We wrote the method (`reports/adoption_method.md`) before the full run. `src/adoption_scan.py` implements it.

- **Population.** All public model repositories returned by the Hub listing, sorted by creation date.
- **Model signatures (all repositories).** A repository is a *candidate* if one file is named `model.sig` or ends with `.sig`, `.sigstore` or `.sigstore.json`. We only look at names.
- **Strata (commit sample).** We use the `downloads` field: tail (0), middle (1 to 999) and top (1,000 or more).
- **Sample.** We draw 300 repositories per stratum, without replacement, with seed 11. We only clone the history (`--filter=blob:none --no-checkout`).
- **Classes of commits.** A commit is unsigned, *platform*-signed or *publisher*-signed. A platform-signed commit is signed and committed by the Hub's `system` account. A publisher-signed commit is signed and has another committer.
- **Limit.** A `gpgsig` header shows that a signature is present. It does not show that the signature is valid.
- **Estimates.** We give the proportion per stratum with its 95 % Wilson interval. We weight the global value by stratum size.
- **Failures.** We log failed clones. We exclude them from the denominator and do not replace them.

For $k$ successes among $m$ and $z = 1.96$, the Wilson interval is:

$$\frac{k + z^2/2}{m + z^2} \;\pm\; \frac{z}{m+z^2}\sqrt{\frac{k(m-k)}{m} + \frac{z^2}{4}}$$

## 5. Results and analysis

### 5.1 What the repositories contain (11.1)

| Repository | Files | GB | Weight files | Tokenizer files | `.py` files |
|---|---:|---:|---:|---:|---:|
| distilbert-base-uncased | 12 | 1.53 | 5 | 3 | 0 |
| distilbert SST-2 | 17 | 1.34 | 5 | 4 | 0 |
| bert-base-uncased | 16 | 3.45 | 7 | 3 | 0 |
| Mistral-7B-v0.1 | 14 | 29.49 | 4 | 4 | 0 |
| OpenHermes-2.5-Mistral-7B | 15 | 28.97 | 4 | 4 | 1 |
| OpenHermes GGUF | 15 | 54.97 | 12 | 0 | 0 |
| nomic-embed-text-v1.5 | 20 | 2.22 | 9 | 4 | 0 |
| nomic-bert-2048 | 11 | 1.10 | 2 | 4 | 2 |

None of these eight repositories contains a file named like a signature.

Several repositories publish the same model in several formats. For example, `bert-base-uncased` has `safetensors`, `bin`, `h5`, `msgpack`, `onnx` and `ot` weight files. A repository is therefore not a single artifact. The sentence "the model is signed" stays ambiguous until we know the list of signed files.

### 5.2 What a manifest covers

Our signature covers five files: `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json` and `vocab.txt`. The repository has 16 files. We therefore sign about 0.44 GB out of 3.45 GB.

The manifest does not list `pytorch_model.bin`, `tf_model.h5`, `model.onnx`, `flax_model.msgpack`, `rust_model.ot` or the CoreML files. Under A1, our signature says nothing about these files. It does not protect a user who loads one of these formats.

According to the specification, verifying the full repository would fail because of the unlisted files, unless the user ignores them. We did not test this case.

**Code outside the folder.** The `auto_map` of `nomic-ai/nomic-embed-text-v1.5` points to two Python modules. These modules are in *another* repository, `nomic-ai/nomic-bert-2048`. The reference has no commit hash. A signature of the first folder cannot list these two files.

Under A1, an attacker who can modify the second repository can change the code that the user is asked to execute. The signature of the first repository stays valid. We deduce this from the configuration. We did not load or modify the code.

> **To be completed:** give the coverage matrix of all repositories (`coverage.py`), compare derived and base models (`lineage.py`), and measure the effect of the tokenizer change on predictions and its propagation (`tamper_demo.py`).

### 5.3 Tampering after and before signing

| | A: change after signing | B: change before signing |
|---|---|---|
| Control (untouched copy) | accepted | not applicable |
| Modified copy | **rejected** (exit code 1), hash mismatch on `tokenizer.json` | **accepted** (exit code 0) |
| `tokenizer.json` SHA-256 | `ce64fce7…` before, `71cd5ec4…` after | same values |
| Weights SHA-256 | unchanged (`68d45e23…`) | unchanged (`68d45e23…`) |
| Ids of "this movie is good" | 101 2023 3185 2003 **2204** 102 becomes 101 2023 3185 2003 **2919** 102 | same change |

The file `stats/experiments/B_model.sig` contains the signature of experiment B (log index 4248101252).

**Under A1, the signature works.** It detects a change of six bytes in the tokenizer, although the weights are intact.

**Under A2, the signature gives no protection.** The modified model has a valid signature from the expected identity. Yet the model receives the token of "bad" when the user writes "good".

A signature binds an identity to bytes. It does not say whether these bytes are sound. In experiment B, `tokenizer.json` also contradicts `vocab.txt`. The verification does not check this consistency.

### 5.4 Rekor inclusion and consistency (11.2)

| Log index | Tree size | Proof length | Verified | Median time (µs) |
|---:|---:|---:|:---:|---:|
| 4232544628 (ours) | 4110640370 | 19 | yes | 145.4 |
| 633520287 | 4110944724 | 32 | yes | 138.8 |
| 1494079734 | 4110944733 | 32 | yes | 110.0 |
| 2280192992 | 4110944781 | 32 | yes | 100.3 |
| 4207889538 | 4110944798 | 31 | yes | 91.6 |
| 2320166081 | 4110944820 | 32 | yes | 86.6 |
| 2901599261 | 4110944845 | 32 | yes | 80.4 |
| 3815578646 | 4110944869 | 32 | yes | 77.4 |
| 4214795983 | 4110944883 | 31 | yes | 75.6 |
| 562726154 | 4110944920 | 32 | yes | 73.9 |
| 3919169873 | 4110944967 | 32 | yes | 74.9 |

Source: `stats/rekor_runs.csv` (run of 3 December 2026). The first column gives Rekor's global index. The index inside the tree is different (4110640366 for our entry).

The script verified all 11 entries. It rejected the four negative tests of each entry. It also rejected the modified checkpoint.

**Proof length.** A tree of about 4.1 billion leaves has a depth of 32. Most proofs contain 31 or 32 hashes. The cost of a membership check therefore grows with the logarithm of the log size. Our entry needs only 19 hashes ($\mathrm{inner}=5$, $\mathrm{border}=14$). At that time, it was near the right edge of the tree, which is incomplete.

**Times.** The times include the ECDSA verification of the checkpoint. They decrease with the order of measurement, not with the proof length. This suggests a warm-up effect of the machine. We did not investigate it. We therefore read these times as an order of magnitude only (about $10^{-4}$ s).

**Consistency.** We took the tree head stored in our signature (size 4110640370) and a later signed head (size 4110945025). A proof of 26 hashes rebuilt *both* roots. The script rejected a wrong old root. The file `stats/rekor_consistency.json` records this result.

Under A3, this proof protects the entries covered by a head that we kept. If the log rewrote or removed one of them, the new tree would no longer contain the old root.

The proof does *not* detect a split view. In this attack, the log keeps two coherent histories for two clients. Only a comparison of tree heads can detect it, through clients, monitors or witnesses. We did not implement this comparison.

**What the official client hides.** We read the source of `sigstore` 4.5.0. It checks more than our script:

- the certificate chain, the certificate timestamp (SCT) and the key usage;
- the inclusion proof, the checkpoint and the signed entry timestamp;
- the DSSE signature and the expected identity;
- the agreement between the log entry and the bundle.

`model_signing` then compares the file digests.

However, the user only sees one line. This line does not show which log, tree size or proof the client used. We also found no verification of consistency proofs in this library. A client that relies only on this verification does not compare tree heads over time. It therefore does not check that the log is append-only.

**What our script does not check.** It does not check the certificate chain, the signer identity, the DSSE signature, the model file digests, the envelope hash or the signed entry timestamp. It does not replace the official client.

### 5.5 Adoption (11.3): data collected

We listed the Hub on 3 December 2026, from 23:05 to 23:59 UTC. We analysed the commits until 00:30 UTC on 4 December.

| Quantity | Count |
|---|---:|
| Public model repositories listed (all unique) | 3,292,803 |
| of which gated (file names visible, history not clonable) | 64,482 |
| tail stratum (0 downloads) | 1,423,039 |
| middle stratum (1 to 999) | 1,831,245 |
| top stratum (1,000 or more) | 38,519 |
| Repositories with a signature-like file name (candidates) | 3,141 |
| Repositories sampled for commits | 900 |
| Failed clones | 22 |

**Included.** Public model repositories at the date of the listing.

**Excluded.** Datasets, Spaces, private repositories, file contents and non-default branches.

**Checks.** We compared the listing with the full file tree on 20 repositories spread over the listing. The file names matched in all cases.

**Failures.** 19 of the 22 failed clones asked for credentials (gated, private or removed repository). The other 3 failed with a Git `packfile` error.

**Candidates are not signatures.** Among the 3,141 candidates, only 178 contain a file named `model.sig`, and 69 contain a `.sigstore` or `.sigstore.json` file. Many other `.sig` files have unrelated names, such as `tensors.map.sig`. **The number 3,141 is not a number of signed models.**

**Signed commits.**

| Stratum | Cloned | Platform-signed | Publisher-signed | Share | 95 % Wilson interval |
|---|---:|---:|---:|---:|---|
| top | 292 | 253 | 2 | 0.68 % | 0.19 to 2.46 % |
| middle | 298 | 257 | 1 | 0.34 % | 0.06 to 1.88 % |
| tail | 288 | 250 | 1 | 0.35 % | 0.06 to 1.94 % |
| weighted | | | | 0.34 % | |

Each count is a number of repositories with at least one commit of the class. The data are in `stats/adoption/`.

**Interpretation.** Most repositories carry at least one signed commit. Almost always, the platform made this signature. A count of all `gpgsig` headers would therefore suggest widespread signing. In fact, signing by publishers is rare.

Only four repositories are positive. The intervals are therefore wide and they overlap. We cannot claim any difference between strata.

We cloned the four positive repositories again. We confirmed PGP signature headers on commits with a non-platform committer. We did not verify the keys or the validity of the signatures.

> **To be completed:** check the format of the candidates (`adoption_check.py`), produce the chart with intervals and the dataset distribution (`adoption_stats.py`), and compare with Jiang et al.

## 6. Verification protocol (11.4)

> **To be completed:** explain what a valid signature does not guarantee; design the protocol with sequence diagrams (coverage and pinning, rollback, key compromise, enforcement); compare it with TUF (PyPI) and in-toto.

## 7. Cryptographic choices

The tools set these parameters. We read them from our two signatures and from the trusted root.

| Element | Choice |
|---|---|
| Digests | SHA-256 for model files and for the Merkle tree, with the `0x00`/`0x01` domain separation |
| Signing key | ephemeral ECDSA key on P-256, certificate valid 10 minutes |
| Certificate | issued by `sigstore-intermediate`, signed with ECDSA and SHA-384 |
| Log key | ECDSA P-256 with SHA-256 (`rekor.sigstore.dev`) |
| Formats | OMS predicate `signature/v1.0`, in-toto Statement v1, DSSE, Sigstore bundle v0.3, Rekor `dsse` entry 0.0.1 |

**Why these choices are reasonable.**

- SHA-256 and P-256 target the same security level. Neither is the obvious weak link.
- The short validity of the certificate limits the use of a stolen ephemeral key.
- This short validity makes the log essential. The log proves that the signature was made while the certificate was valid.
- Neither ECDSA nor this construction resists a quantum adversary.

## 8. Use of AI assistants

| Tool | Parts |
|---|---|
| Claude Code (Claude Sonnet 5.5) | `inventory.py`, `download_model.py`, `verify_rekor.py`, `signature_experiments.py`, scope and problem log, merge review, draft of this report |
| Claude (claude.ai, Claude Opus 5.5) | method of 11.3, `adoption_scan.py`, check of the inventories |

The file `reports/ai_usage.md` details the tasks of the second author.

> **To be completed:** the authors audit the AI-written cryptographic code line by line, starting with `verify_rekor.py`. They report the defects found and corrected. The subject requires this audit (§1.6).

## 9. Conclusion

> **To be completed:** write the conclusion once 11.1, 11.3 and 11.4 are complete.

## Appendix: reproducing the results

You need Git and Python 3.14 on a clean machine (we used Python 3.15 on machine B).

```bash
git clone https://gitlab.esiea.fr/geoffrey.prevot/ml5t.git
cd ml5t
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export SSL_CERT_FILE="$(python -m certifi)"   # only if certificate errors appear

python src/inventory.py google-bert/bert-base-uncased --revision 86b5e0934494bd15c9632b12f734a8a67f723594
python src/download_model.py       # about 440 MB, not stored in Git

ID="202511757+Poupi9@users.noreply.github.com"   # expected signer
model_signing verify sigstore models/bert-base-uncased --signature stats/level1/model.sig \
    --identity "$ID" --identity_provider https://github.com/login/oauth

python src/signature_experiments.py a --identity "$ID"
python src/signature_experiments.py b-prepare
python src/signature_experiments.py b-verify --identity "$ID"   # uses our committed signature
python src/verify_rekor.py
python src/adoption_scan.py all    # about 1 h 30; results differ as the Hub changes
```

The Rekor verifier and the experiments overwrite their result files in `stats/`. Times and tree sizes change between runs.

## References

1. B. Laurie, A. Langley, E. Kasper. *Certificate Transparency*. RFC 6962, 2013. <https://www.rfc-editor.org/rfc/rfc6962.html>
2. B. Laurie, E. Messeri, R. Stradling. *Certificate Transparency Version 2.0*. RFC 9162, 2021. <https://www.rfc-editor.org/rfc/rfc9162.html>
3. OpenSSF AI/ML Working Group. *OpenSSF Model Signing specification*, version 1.0. <https://github.com/ossf/model-signing-spec>
4. Sigstore. *model-transparency*. <https://github.com/sigstore/model-transparency>
5. *DSSE: Dead Simple Signing Envelope, protocol*. <https://github.com/secure-systems-lab/dsse/blob/master/protocol.md>
6. Sigstore. *Documentation, overview*. <https://docs.sigstore.dev/about/overview/>
7. W. Jiang et al. *An Empirical Study of Pre-Trained Model Reuse in the Hugging Face Deep Learning Model Registry*. ICSE, 2023. <https://arxiv.org/abs/2303.02552>
8. Hugging Face. *Hub client library documentation*. <https://huggingface.co/docs/huggingface_hub>

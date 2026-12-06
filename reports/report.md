# Signing and transparency of machine-learning models

ESIEA, applied cryptography, subject 11 · Geoffrey Prevot and Dylan Ouwehand · December 2026

**The three deliverables** (subject §1.2):

| Deliverable | Where |
|---|---|
| Report | this document |
| Code and its documentation | `src/` and `README.md` |
| Data statistics | Section 5.5 and `stats/adoption/` (other results in `stats/`) |

## Contents

1. Problem statement and scope
2. Background and sources
3. Attacker models
4. Method
5. Results and analysis
6. Verification protocol
7. Cryptographic choices
8. Audit of the cryptographic code
9. Conclusion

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

- **OpenSSF Model Signing (OMS)** [3]. A detached signature over a manifest: every file with its digest. The manifest is an in-toto Statement, in a DSSE envelope, in a Sigstore bundle. By default, an unlisted file makes verification fail, but the user can turn this rule off. We use the reference tool, `model_signing` [4].
- **DSSE** [5]. It signs the payload type together with the payload. Its key identifier is not authenticated, so it must not decide whom to trust.
- **Sigstore** [6]. No long-lived key. An identity provider authenticates the signer, Fulcio issues a short-lived certificate and Rekor logs the event. The user trusts these three services.
- **Merkle logs** [1, 2]. RFC 9162 obsoletes RFC 6962. Leaves and nodes are hashed with different prefixes. Clients check inclusion and consistency proofs. These proofs alone do not detect a log that shows different views.
- **Adoption** [7]. Jiang et al. found signed commits in 132 of 63,182 repositories (0.21 %), in August 2022. They measured commits, not model signatures. We collect our own data through the Hub interfaces [8].
- **TUF** [9]. Four roles sign update metadata: root, targets, snapshot and timestamp. A client refuses older versions and expired files.
- **PEP 458** [10]. It applies TUF to PyPI, with offline root and targets keys and online snapshot and timestamp keys. Online metadata should expire after one day. It does not protect against a compromise of PyPI and its online keys. We did not check how far PyPI has deployed it.
- **in-toto** [11]. It records *how* an artifact was produced: a signed plan of the steps, then a signed record of each step. It does not stop the replay of an older plan, and recommends TUF for that.

## 3. Attacker models

Every security statement in this report refers to one of these attackers.

- **A1, modification after signing.** This attacker changes files after the signature. The files can be in the user's copy (mirror, storage, transfer) or outside the signed folder, if the model refers to them. The attacker cannot sign under the expected identity. The user knows this identity from a trusted source and really runs the verification.
- **A2, modification before signing.** This attacker controls the content before the signature. Examples are a compromised build machine, a malicious contribution or the publisher.
- **A3, dishonest log.** This attacker operates the log and holds its key. The attacker wants to rewrite or remove a published entry, or to show different histories to different clients.
- **A4, replaying mirror.** This attacker controls the server that distributes the files. The attacker can serve an old version with its valid signature, or hide new versions. The attacker cannot sign.
- **A5, stolen signer.** This attacker controls the account of one signer and can sign anything in this name. The attacker controls fewer signers than the threshold.

We test A1 and A2 (Section 5.3), and A3 in part (Section 5.4). A4 and A5 concern the proposed protocol (Section 6), which we did not test.

## 4. Method

### 4.1 Machines and versions

| Item | Description |
|---|---|
| Machine A | MacBook Air, Apple M1, 8 GB, macOS 26.7.3, Python 3.14.3. We used it to sign the model, run the Rekor verifier, run the tampering experiments and inventory `bert` and `distilbert` base. |
| Machine B | Lenovo laptop, Windows 11, Python 3.15.2, git 2.42.0. We ran the other inventories and the adoption scan. |
| Environment C | Linux, Python 3.13 (hardware not recorded). We ran `tamper_demo.py` (`torch` 2.15.0+cpu, `transformers` 5.18.0) and `adoption_check.py` there. `requirements.txt` pins `torch` 2.14.1 for this Python version, so the tampering run differs from the pin. |
| Libraries | `model-signing` 1.1.1, `sigstore` 4.5.0, `cryptography` 50.0.2, `huggingface_hub` 1.33.0, `requests` 2.34.2, `tokenizers` 0.23.2. `requirements.txt` pins them all. |

We ran the six inventories of machine B again on machine A, at the same commits. The results were identical, except the collection date and the download counts.

### 4.2 Model repositories analysed

We inventory all eight. We also sign and tamper with `bert-base-uncased`, and we use distilbert SST-2 for the prediction test.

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

Two scripts then work on these inventories, without network access. `src/coverage.py` marks each file as covered or not. It uses the real manifest for `bert-base-uncased`. For the other repositories, it applies the default ignored paths of `model_signing` 1.1.1. `src/lineage.py` compares a derived repository with its base, file by file, using the digests.

### 4.4 Signature

We found no file named like a signature in `google-bert/bert-base-uncased`. **We created the signature studied here.**

`src/download_model.py` downloads five files at the pinned commit. It checks each file against the digest given by the Hub. We then signed this folder with Sigstore, using a GitHub identity:

```bash
model_signing sign sigstore models/bert-base-uncased --signature stats/level1/model.sig
```

### 4.5 Tokenizer tampering

`src/signature_experiments.py` works on copies of the signed folder. It swaps the identifiers of "good" (2204) and "bad" (2919) in `tokenizer.json`. This change modifies six bytes and keeps the file size.

- **Experiment A (attacker A1).** We verify an untouched copy against our signature (control). We apply the change. We verify again. A refusal counts only if the verifier reports a hash mismatch.
- **Experiment B (attacker A2).** We apply the change first. We sign the modified folder. We verify it.

We give the expected signer identity on the command line. The script never reads it from the signature being checked. We ran each experiment once. The outcome is a comparison of digests, not a statistical measurement.

**Effect on predictions.** `src/tamper_demo.py` uses the sentiment classifier `distilbert-base-uncased-finetuned-sst-2-english`. It swaps the lines of "good" and "bad" in `vocab.txt`, which swaps their identifiers. It classifies 30 sentences that contain one of these words, and 25 control sentences, before and after. It then saves the modified tokenizer into a new folder with `save_pretrained`, as a derived model would.

### 4.6 Rekor proofs

`src/verify_rekor.py` uses `hashlib` for the tree and `cryptography` for ECDSA. It uses no Sigstore verification code.

```text
leaf = SHA-256( 0x00 || entry )
node = SHA-256( 0x01 || left || right )

i = leaf index,  n = tree size
inner  = number of bits of  (i XOR (n - 1))
border = number of 1 bits of  (i >> inner)
number of hashes in the audit path = inner + border

at level j, the sibling is on the left if  j >= inner  or  bit j of i is 1
```

For each entry, the script:

1. computes the leaf from the entry body;
2. climbs from the leaf to the root;
3. compares this root with the announced root and with the root of the signed checkpoint;
4. verifies the ECDSA signature of the checkpoint.

The log's public key comes from the trusted root shipped with `sigstore`, not from the log. For our own entry, the script also checks the hash of our payload and our signature.

| Data | Negative tests (all must be rejected) |
|---|---|
| our entry (log index 4232544628) | entry with one flipped bit |
| ten earlier entries of the same tree shard | proof with one flipped bit |
| drawn with seed 2026 | wrong index |
| returned index checked | forged entry with its matching root |
| 100 timings per entry, median kept | wrong tree size |
| our tree head and a later one (consistency) | modified checkpoint, wrong old root, wrong new root |

### 4.7 Adoption scan

We wrote the method (`reports/adoption_method.md`) before the full run. `src/adoption_scan.py` implements it.

- **Population.** All public model repositories returned by the Hub listing, sorted by creation date.
- **Model signatures (all repositories).** A repository is a *candidate* if one file is named `model.sig` or ends with `.sig`, `.sigstore` or `.sigstore.json`. We only look at names.
- **Strata (commit sample).** We use the `downloads` field: tail (0), middle (1 to 999) and top (1,000 or more).
- **Sample.** We draw 300 repositories per stratum, without replacement, with seed 11. We only clone the history (`--filter=blob:none --no-checkout`).
- **Classes of commits.** A commit is unsigned, *platform*-signed or *publisher*-signed. A platform-signed commit is signed and committed by the Hub's `system` account. A publisher-signed commit is signed and has another committer.
- **Limit.** A `gpgsig` header shows that a signature is present. It does not show that the signature is valid.
- **Estimates.** We give the proportion per stratum with its 95 % Wilson interval (`wilson()` in `src/adoption_scan.py`). We weight the global value by stratum size.
- **Failures.** We log failed clones. We exclude them from the denominator and do not replace them.
- **Format check (all candidates).** `src/adoption_check.py` downloads the candidate files at the pinned commit. A file is *OMS* if it is a Sigstore bundle whose DSSE payload has the predicate type `https://model_signing/signature/v1.0`. The script checks every `model.sig`, `.sigstore` and `.sigstore.json` file, and at most three other `.sig` files per repository, up to 1 MB each. It verifies no signature. We had planned a manual check. We automated it after the full run.
- **No signature.** A sampled repository has no signature if no commit carries a `gpgsig` header and no file is OMS (`src/no_signature.py`).

## 5. Results and analysis

### 5.1 What the repositories contain (11.1)

| Repository | Files | GB | Weight files | Weight formats | Tokenizer files | `.py` files |
|---|---:|---:|---:|---:|---:|---:|
| distilbert-base-uncased | 12 | 1.53 | 5 | 5 | 3 | 0 |
| distilbert SST-2 | 17 | 1.34 | 5 | 5 | 4 | 0 |
| bert-base-uncased | 16 | 3.45 | 7 | 7 | 3 | 0 |
| Mistral-7B-v0.1 | 14 | 29.49 | 4 | 2 | 4 | 0 |
| OpenHermes-2.5-Mistral-7B | 15 | 28.97 | 4 | 2 | 4 | 1 |
| OpenHermes GGUF | 15 | 54.97 | 12 | 1 | 0 | 0 |
| nomic-embed-text-v1.5 | 20 | 2.22 | 9 | 2 | 4 | 0 |
| nomic-bert-2048 | 11 | 1.10 | 2 | 2 | 4 | 2 |

None of these eight repositories contains a file named like a signature.

Several repositories publish the same model in several formats. For example, `bert-base-uncased` has `safetensors`, `bin`, `h5`, `msgpack`, `onnx` and `ot` weight files. A repository is therefore not a single artifact. The sentence "the model is signed" stays ambiguous until we know the list of signed files.

### 5.2 What a manifest covers

Our signature covers 5 of the 16 files of `bert-base-uncased`, or 12.8 % of the bytes (0.44 of 3.45 GB).

- **Signed:** `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json`, `vocab.txt`.
- **Not signed, so not protected under A1:** the other weight formats (`pytorch_model.bin`, `tf_model.h5`, `model.onnx`, `flax_model.msgpack`, `rust_model.ot`, CoreML), `README.md`, `LICENSE` and `.gitattributes`.

In the seven other repositories, a signature of the whole repository would leave out only `.gitattributes` (computed by `coverage.py`, not signed). One exception matters:

- **Code in another repository.** `nomic-embed-text-v1.5` loads two Python files from `nomic-bert-2048`, without a commit hash. Its signature cannot cover them. Under A1, they can change while the signature stays valid. We read this in the configuration; we did not test it.

**Derived models.**

| Derived (base) | Identical | Modified | Added | Removed |
|---|---:|---:|---:|---:|
| distilbert SST-2 (distilbert base) | 1 | 8 | 8 | 3 |
| OpenHermes (Mistral-7B) | 2 | 11 | 2 | 1 |
| OpenHermes GGUF (OpenHermes) | 0 | 3 | 12 | 12 |

No derived repository keeps a weight file of its base. A signature of the base says nothing about the derived model.

### 5.3 Tampering after and before signing

| | A: change after signing | B: change before signing |
|---|---|---|
| Control (untouched copy) | accepted | not applicable |
| Modified copy | **rejected** (exit code 1), hash mismatch on `tokenizer.json` | **accepted** (exit code 0) |
| `tokenizer.json` SHA-256 | `ce64fce7…` before, `71cd5ec4…` after | same values |
| Weights SHA-256 | unchanged (`68d45e23…`) | unchanged (`68d45e23…`) |
| Ids of "this movie is good" | 101 2023 3185 2003 **2204** 102 becomes 101 2023 3185 2003 **2919** 102 | same change |

| Prediction test (swap in `vocab.txt`, same weights) | Predictions changed |
|---|---:|
| sentences with "good" or "bad" | 28 of 30 |
| control sentences | 0 of 25 |

The signature detects a change of six bytes under A1, but accepts the same change under A2 (signature of experiment B: `stats/experiments/B_model.sig`). The prediction change works under A2, or against a user who does not verify: "This movie is good." becomes NEGATIVE. Our sentences are hand-written, so 28 of 30 is an illustration, not a benchmark. A tokenizer saved with `save_pretrained` keeps the swap, so a derived model that reuses it would inherit the change. We did not fine-tune a model to show it.

### 5.4 Rekor inclusion and consistency (11.2)

| Log index | Tree size | Proof length | Verified | Median time (µs) |
|---:|---:|---:|:---:|---:|
| 4232544628 (ours) | 4110640370 | 19 | yes | 168.5 |
| 633520287 | 4148862935 | 32 | yes | 150.0 |
| 1494079734 | 4148862937 | 32 | yes | 122.4 |
| 2280192992 | 4148862941 | 32 | yes | 109.2 |
| 4207889538 | 4148862943 | 31 | yes | 91.7 |
| 2320166081 | 4148862949 | 32 | yes | 86.2 |
| 2901599261 | 4148862950 | 32 | yes | 80.2 |
| 3815578646 | 4148862961 | 32 | yes | 79.8 |
| 4214795983 | 4148863128 | 31 | yes | 76.4 |
| 562726154 | 4148863128 | 32 | yes | 74.8 |
| 3919169873 | 4148863197 | 32 | yes | 74.5 |

All 11 entries verify and all negative tests are rejected (`stats/rekor_runs.csv`, 5 December 2026).

- **Proof length.** 31 or 32 hashes for about 4.1 billion leaves: the cost grows with the logarithm of the size. Our entry needs only 19, because it was near the incomplete right edge of the tree.
- **Times.** About 0.1 ms. They fall with the order of measurement, probably a warm-up effect. We read them as an order of magnitude only.
- **Consistency.** 31 hashes rebuild both the root at size 4110640370 and the root at size 4148863650 (`stats/rekor_consistency.json`).
- **Attack prevented (A3).** The log cannot secretly rewrite or remove an entry covered by a tree head that we kept.
- **Attack not prevented (A3).** A split view: two coherent histories for two clients. Detecting it needs witnesses or monitors.

**What the official client hides.** `sigstore` 4.5.0 checks more than our script: certificate chain, signer identity, DSSE signature and signed entry timestamp. But the user sees one line, with no log, tree size or proof. We found no consistency check in this library, so it does not show that the log stays append-only. Our script does not replace it.

### 5.5 Adoption (11.3)

**Dataset statistics.** Snapshot of 3 December 2026; commits and candidate files checked until 4 December.

| Volume | Repositories |
|---|---:|
| Public model repositories listed (all unique) | 3,292,803 |
| of which gated (file names visible, history not clonable) | 64,482 |
| with a signature-like file name (candidates) | 3,141 |
| sampled for commits | 900 |
| failed clones | 22 |

| Recent downloads | Stratum | Repositories | Share |
|---|---|---:|---:|
| 0 | tail | 1,423,039 | 43.2 % |
| 1 to 9 | middle | 1,003,452 | 30.5 % |
| 10 to 99 | middle | 662,961 | 20.1 % |
| 100 to 999 | middle | 164,832 | 5.0 % |
| 1,000 or more | top | 38,519 | 1.2 % |

Main `pipeline_tag` values: none (64.8 %), `text-generation` (13.6 %), `text-classification` (4.0 %), `text-to-image` (3.5 %). The full distribution is in `stats/adoption/dataset_stats.json`.

- **In the dataset:** every public model repository returned by the Hub listing, gated ones included.
- **Not in the dataset:** datasets, Spaces, private repositories, repositories created or deleted during the listing, and non-default branches. We did not read model files, only signature candidates and commit histories.
- **Quality:** file names matched the full tree on 20 checked repositories. 19 of the 22 failed clones asked for credentials; 3 failed with a Git error.

**Model signatures (all repositories).**

| Stratum | Repositories | Candidates (file name) | OMS format | Share with OMS format |
|---|---:|---:|---:|---:|
| top | 38,519 | 150 | 89 | 0.23 % |
| middle | 1,831,245 | 2,857 | 157 | 0.0086 % |
| tail | 1,423,039 | 134 | 5 | 0.00035 % |
| all | 3,292,803 | 3,141 | **251** | 0.0076 % |

- **Format checked only. No signature was verified.** This is a census, so there is no confidence interval.
- A file name is misleading: 3,141 candidates for 251 OMS formats. 2,535 candidates come from one account and are not Sigstore bundles.
- The 251 repositories belong to 80 accounts; five accounts hold 54 %.
- 1,021 extra `.sig` files were not checked. They could add at most 29 repositories. 18 repositories were unreachable.

**Commit signatures (sample, number of repositories).**

| Stratum | Cloned | Platform-signed | Publisher-signed | 95 % Wilson interval | No signature | 95 % Wilson interval |
|---|---:|---:|---:|---|---:|---|
| top | 292 | 253 | 2 (0.68 %) | 0.19 to 2.46 % | 38 (13.0 %) | 9.6 to 17.4 % |
| middle | 298 | 257 | 1 (0.34 %) | 0.06 to 1.88 % | 41 (13.8 %) | 10.3 to 18.1 % |
| tail | 288 | 250 | 1 (0.35 %) | 0.06 to 1.94 % | 37 (12.8 %) | 9.5 to 17.2 % |
| weighted | | | 0.34 % | about 0.06 to 1.91 % | 13.4 % | |

![Adoption of signing on the Hub](../stats/adoption/adoption_intervals.png)

*Left: publisher-signed commits, with the value of Jiang et al. (dashed line). Right: signature candidates and confirmed OMS formats, on a logarithmic scale.*

- The platform signs most commits. Counting every `gpgsig` header would be misleading.
- Publisher signing is rare (0.34 %). 13.4 % of repositories have no signature at all.
- Only four repositories are positive: we claim no difference between strata. We saw their signature headers but did not verify them.
- Jiang et al. report 0.21 % [7]: same order of magnitude. We can conclude that publisher signing is still rare. We cannot conclude a trend, because their value lies inside our interval and the methods differ. We cannot compare model signatures: they did not measure them.

## 6. Verification protocol (11.4)

### 6.1 What a valid signature does not guarantee

A valid signature shows who signed, and that the listed files did not change. It does not guarantee:

- **the behaviour:** the tampered model of experiment B verifies (A2);
- **the training data:** our manifest says nothing about them;
- **the unlisted files:** we signed only 12.8 % of the bytes of `bert-base-uncased`;
- **that anyone verifies:** the `tokenizers` library loaded the modified tokenizer without any error.

### 6.2 Proposal

A simple protocol against A1, A3, A4 and A5, with OMS signatures and no new cryptography. **We did not implement it.** We only tried, separately, the identity and digest checks (Section 5.3) and the consistency proof (Section 5.4).

- **Policy:** three signer names and a threshold of two. The user receives it once through a trusted channel, never from the mirror.
- **Model signature:** one signer signs all the model files (`model.sig`).
- **Catalogue:** a number, an expiry date, the approved commit hash, the digest of its manifest and the withdrawn releases. At least two signers sign it.

The signature files stay outside the model folder.

**Publication.**

```mermaid
sequenceDiagram
    participant A as Signer A
    participant B as Signer B
    participant S as Sigstore and Rekor
    participant H as Hub or mirror
    A->>H: push the model files (commit C)
    A->>S: sign all files of commit C
    S-->>A: certificate and log entry (model.sig)
    A->>S: sign catalogue number n+1
    A->>B: send the catalogue for review
    B->>H: check the files of commit C
    B->>S: sign the same catalogue
    A->>H: publish model.sig, catalogue and its two signatures
```

**Verification.**

```mermaid
sequenceDiagram
    participant U as User program
    participant V as Verifier
    participant H as Hub or mirror
    participant R as Rekor
    U->>V: load model M
    V->>H: get catalogue and signatures
    V->>V: two listed signers, number not lower, not expired, not withdrawn
    V->>H: download commit C into an empty folder
    V->>V: listed signer, every digest, no extra file, no external code
    V->>R: ask for a consistency proof from the kept tree head
    R-->>V: proof and signed tree head
    alt every check passes
        V->>V: save catalogue number and tree head
        V-->>U: load from the verified folder
    else any check fails
        V-->>U: refuse and name the failed check
    end
```

### 6.3 Rules of the protocol

| Question | Rule | Attacker |
|---|---|---|
| Coverage | Sign all files and pin the commit hash, never `main` or a tag. Refuse unsigned files and external code. | A1 |
| Rollback | Refuse a lower catalogue number, an expired catalogue (30 days) or a withdrawn release. | A4 |
| Key compromise | Require two of three signers. Rotate or revoke with a new policy, with a higher number, signed by two current signers. | A5 |
| Enforcement | Verify before any load. A failure blocks the load, with no "continue anyway". | A1, A4 |
| Dishonest log | Check the inclusion proof, and the consistency with the last tree head kept. | A3 |

Sigstore keys are ephemeral: a "stolen key" means a stolen signer account.

### 6.4 What the protocol does not cover

- **A2:** two careless or dishonest signers can approve a bad model. Behaviour, backdoors and training data are not checked.
- **A3:** a split view needs witnesses or monitors.
- **A4:** a mirror can serve the previous catalogue for 30 days. A new user has no last number to compare.
- **A5:** two stolen signers defeat the threshold. The policy must then be replaced through the trusted channel.
- **Out of scope:** a compromised user machine, Fulcio or identity provider, and a mirror that refuses to answer.

### 6.5 Comparison with TUF and in-toto

| Point | Our proposal | TUF [9], PyPI [10] | in-toto [11] |
|---|---|---|---|
| What is protected | one model release | all files of a repository | the production steps |
| Old versions | number and expiry | version numbers and expiry per role | old layouts only expire |
| Freshness | signers sign again every 30 days | online timestamp role, one day on PyPI | not covered |
| Stolen key | two of three | thresholds, separate roles, offline root | threshold per step |
| Provenance | not covered | not covered | layout and signed records |

**What we miss.** TUF separates the keys that prove freshness from the keys that approve content. Its window is therefore much shorter, with no manual work. It also keeps many files consistent and delegates trust. in-toto shows *how* a model was produced; we cannot. Our protocol is smaller, but it replaces neither.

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

## 8. Audit of the cryptographic code

### 8.1 AI assistants used

| Tool | Parts |
|---|---|
| Claude Code (Claude Sonnet 5.5) | `inventory.py`, `download_model.py`, `signature_experiments.py`, scope and problem log, `no_signature.py`|
| Claude (claude.ai, Claude Opus 5.5) | method of 11.3, `adoption_scan.py`, `adoption_check.py`, `adoption_stats.py`, `lineage.py`, `tamper_demo.py`, comparison with Jiang et al., README |

### 8.2 Line-by-line audit

**Scope.** `src/verify_rekor.py` line by line, then the cryptographic points of the other scripts.

**Method.**

1. The code was read against RFC 9162 [2].
2. The Merkle functions were compared with a reference tree for all sizes from 1 to 130: 16,900 proofs, 0 failures.
3. The verifier was broken on purpose, one change at a time. The question was: do its own checks notice?

`src/test_verify_rekor.py` reproduces steps 2 and 3 without network.

**Line by line.**

| Lines | Role | Finding |
|---|---|---|
| 10–20 | libraries and addresses | Verification uses only `hashlib` and `cryptography`. |
| 23–28 | leaf and node hashes | Correct prefixes `0x00` and `0x01`. |
| 31–35 | length of a proof | Agrees with the reference tree. |
| 38–47 | inclusion proof | Rejects an impossible index or length. Does not check the size of each hash. |
| 50–68 | consistency proof | Rebuilds both roots. Rejects two equal sizes, even with equal roots (fails closed). |
| 71–77 | signed tree head | ECDSA P-256 with SHA-256. Skips the key hint and does not check the log name. |
| 80–85 | log key | Comes from `sigstore`, not from the log. Its validity period is not checked. |
| 88–95 | decision for one entry | Compares the computed, announced and signed roots, and the sizes. |
| 98–130 | negative tests | Too weak at first. Corrected. |
| 133–167 | downloads | The returned index is now checked. Any error stops the script. |
| 170–212 | main program | Compares the payload hash and the signature with the log entry, not the certificate. |

**Defects found and corrected.** The verification functions were correct on all tests. The weaknesses were in the checks around them.

| Defect | Risk | Correction |
|---|---|---|
| One negative test compared two values outside the verifier | It could not fail | Removed and replaced |
| The script did not check which entry Rekor returned | Another valid entry could take its place (A3) | Index check |
| No test noticed a missing signed-root comparison | A forged entry with a matching root could pass (A3) | New test |
| No test noticed a missing signed-size comparison | A false tree size could pass (A3) | New test |
| No test noticed a missing new-root comparison | A false new tree could pass (A3) | New test |
| Experiment A counted any error as a rejection | A network error looked like a success | A hash mismatch is required |

**Limits that remain.**

| Script | Limit |
|---|---|
| `verify_rekor.py` | No check of the certificate chain, the identity, the DSSE signature or the signed entry timestamp. |
| `download_model.py` | The digests come from the same Hub: it detects a transfer error, not a dishonest Hub. Four of the five signed files are checked with SHA-1 (Git blob identifier). |
| `adoption_scan.py` | It sees a signature header and verifies nothing. The committer name, which separates platform and publisher, is not authenticated. |
| `adoption_check.py` | Format only: a bundle without any signature is classed as OMS. |
| `coverage.py` | It reads the manifest without verifying the signature. |

## 9. Conclusion

We asked what "Verification succeeded" really establishes for a model. It establishes two things: the expected identity signed, and the listed files did not change. Nothing more.

- **What works.** Under A1, a change of six bytes in a signed tokenizer is rejected.
- **What is not protected.** Under A2, the same change made before signing is accepted. Files outside the manifest are not protected: our signature covers 12.8 % of the bytes of `bert-base-uncased`.
- **Why it matters.** A swap of two words in the vocabulary changed 28 of 30 predictions on our sentences. The weights stayed identical.
- **The log.** We verified 11 inclusion proofs and one consistency proof by hand. Under A3, this protects the entries covered by a tree head that we kept. It does not detect a split view.
- **Adoption.** Model signing is rare. 251 of 3,292,803 repositories (0.0076 %) hold a file in OMS format. We did not verify these signatures. An estimated 0.34 % of repositories have a commit signed by the publisher, and 13.4 % have no signature at all.
- **Protocol.** We propose two signers out of three, a numbered catalogue with an expiry date, and a mandatory check before loading. We did not implement it. It does not protect against A2.

A signature answers "who" and "unchanged". It does not answer "safe". A user also needs a trusted signer identity, a complete manifest and a client that really verifies.

**Next steps.** Implement the protocol and test its failures. Verify the 251 OMS signatures. Test the refusal of unlisted files.

## Appendix: reproducing the results

All commands are in `README.md`: setup, one table per question with what each script needs and writes, the expected signer identity, and what cannot be reproduced identically. The pinned commits are in Section 4.2.

## References

1. B. Laurie, A. Langley, E. Kasper. *Certificate Transparency*. RFC 6962, 2013. <https://www.rfc-editor.org/rfc/rfc6962.html>
2. B. Laurie, E. Messeri, R. Stradling. *Certificate Transparency Version 2.0*. RFC 9162, 2021. <https://www.rfc-editor.org/rfc/rfc9162.html>
3. OpenSSF AI/ML Working Group. *OpenSSF Model Signing specification*, version 1.0. <https://github.com/ossf/model-signing-spec>
4. Sigstore. *model-transparency*. <https://github.com/sigstore/model-transparency>
5. *DSSE: Dead Simple Signing Envelope, protocol*. <https://github.com/secure-systems-lab/dsse/blob/master/protocol.md>
6. Sigstore. *Documentation, overview*. <https://docs.sigstore.dev/about/overview/>
7. W. Jiang et al. *An Empirical Study of Pre-Trained Model Reuse in the Hugging Face Deep Learning Model Registry*. ICSE, 2023, pp. 2463–2475. doi:10.1109/ICSE48619.2023.00206. <https://arxiv.org/abs/2303.02552>
8. Hugging Face. *Hub client library documentation*. <https://huggingface.co/docs/huggingface_hub>
9. *The Update Framework Specification*, version 1.0.37. <https://theupdateframework.github.io/specification/latest/>
10. T. K. Kuppusamy et al. *PEP 458: Secure PyPI downloads with signed repository metadata*. <https://peps.python.org/pep-0458/>
11. *in-toto specification*, version 1.0. <https://github.com/in-toto/specification/blob/v1.0/in-toto-spec.md>

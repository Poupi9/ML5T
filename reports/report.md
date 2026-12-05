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

**Adoption.** Jiang et al. [7] studied model reuse on Hugging Face. They measured GPG commit signing, among other risks. In a snapshot of August 2022, they found 132 signed repositories out of 63,182 (0.21 %). They relied on the verification tag that Hugging Face shows on signed commits. Their study predates model signing. It measures commits, not model signatures. We use it as a point of comparison, not as a trend. We collect our own data through the public Hub interfaces [8].

**TUF.** The Update Framework [9] protects the distribution of updates. Four roles sign metadata. *Root* names the trusted keys and thresholds. *Targets* describes the files. *Snapshot* lists the current versions of the targets metadata. *Timestamp* is signed often and points to the current snapshot. A client must not accept a lower version number or an expired file. The first root file must reach the client through a trusted channel.

**PEP 458.** This accepted PEP [10] applies TUF to PyPI. The root and targets keys stay offline. The snapshot and timestamp keys are online. It recommends one year of validity for offline metadata and one day for online metadata. Its model does not protect users if an attacker compromises PyPI and its online keys. Developer signatures are left to a later proposal (PEP 480). We did not check how far PyPI has deployed it.

**in-toto.** This framework [11] records how an artifact was produced. The project owner signs a *layout*: the expected steps and who may perform them. Each performer signs the inputs and outputs of its step. The client checks this chain against the layout. The specification states two limits that matter here. It does not stop the replay of an older, unexpired layout, and it recommends TUF for this. It does not stop an authorised performer who introduces a flaw without knowing it. OMS reuses the in-toto Statement format, but not the layout.

## 3. Attacker models

Every security statement in this report refers to one of these attackers.

- **A1, modification after signing.** This attacker changes files after the signature. The files can be in the user's copy (mirror, storage, transfer) or outside the signed folder, if the model refers to them. The attacker cannot sign under the expected identity. The user knows this identity from a trusted source and really runs the verification.
- **A2, modification before signing.** This attacker controls the content before the signature. Examples are a compromised build machine, a malicious contribution or the publisher.
- **A3, dishonest log.** This attacker operates the log and holds its key. The attacker wants to rewrite or remove a published entry, or to show different histories to different clients.
- **A4, replaying mirror.** This attacker controls the server that distributes the files. The attacker can serve an old version with its valid signature, or hide new versions. The attacker cannot sign.
- **A5, stolen signer.** This attacker controls the account of one signer and can sign anything in this name. The attacker controls fewer signers than the threshold.

## 4. Method

### 4.1 Machines and versions

| Item | Description |
|---|---|
| Machine A | MacBook Air, Apple M1, 8 GB, macOS 26.7.3, Python 3.14.3. We used it to sign the model, run the Rekor verifier, run the tampering experiments and inventory `bert` and `distilbert` base. |
| Machine B | Lenovo laptop, Windows 11, Python 3.15.2, git 2.42.0. We ran the other inventories and the adoption scan. |
| Environment C | Linux, Python 3.13 (hardware not recorded). We ran `tamper_demo.py` (`torch` 2.15.0+cpu, `transformers` 5.18.0) and `adoption_check.py` there. `requirements.txt` pins `torch` 2.14.1 for this Python version, so the tampering run differs from the pin. |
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

Two scripts then work on these inventories, without network access. `src/coverage.py` marks each file as covered or not. It uses the real manifest for `bert-base-uncased`. For the other repositories, it applies the default ignored paths of `model_signing` 1.1.1. `src/lineage.py` compares a derived repository with its base, file by file, using the digests.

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

**Effect on predictions.** `src/tamper_demo.py` uses the sentiment classifier `distilbert-base-uncased-finetuned-sst-2-english`. It swaps the lines of "good" and "bad" in `vocab.txt`, which swaps their identifiers. It classifies 30 sentences that contain one of these words, and 25 control sentences, before and after. It then saves the modified tokenizer into a new folder with `save_pretrained`, as a derived model would.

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

**Data.** We verify our entry (log index 4232544628) and ten other entries of the same tree shard. We draw these ten entries among those preceding ours, with seed 2026. The script checks that Rekor returns the requested index. We time each verification 100 times and keep the median.

**Negative tests.** For each entry, the script must reject three wrong inputs: an entry with one flipped bit, a proof with one flipped bit, and a wrong index. It must also reject a checkpoint with a modified size and a wrong old root.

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
- **Format check (all candidates).** `src/adoption_check.py` downloads the candidate files at the pinned commit. A file is *OMS* if it is a Sigstore bundle whose DSSE payload has the predicate type `https://model_signing/signature/v1.0`. The script checks every `model.sig`, `.sigstore` and `.sigstore.json` file, and at most three other `.sig` files per repository, up to 1 MB each. It verifies no signature. We had planned a manual check. We automated it after the full run.
- **No signature.** A sampled repository has no signature if no commit carries a `gpgsig` header and no file is OMS (see the Appendix).

For $k$ successes among $m$ and $z = 1.96$, the Wilson interval is:

$$\frac{k + z^2/2}{m + z^2} \;\pm\; \frac{z}{m+z^2}\sqrt{\frac{k(m-k)}{m} + \frac{z^2}{4}}$$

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

Our signature covers five files: `config.json`, `model.safetensors`, `tokenizer.json`, `tokenizer_config.json` and `vocab.txt`. The repository has 16 files. We therefore sign about 0.44 GB out of 3.45 GB (12.8 % of the bytes).

The manifest does not list `pytorch_model.bin`, `tf_model.h5`, `model.onnx`, `flax_model.msgpack`, `rust_model.ot` or the CoreML files. Under A1, our signature says nothing about these files. It does not protect a user who loads one of these formats.

According to the specification, verifying the full repository would fail because of the unlisted files, unless the user ignores them. We did not test this case.

**Full signature.** We computed what a signature of a whole repository would cover by default. In the seven other repositories, only `.gitattributes` would stay outside. A full signature would therefore cover every model file of the folder. This is a computation, not a signature that we made. The full matrix is in `stats/coverage.csv`.

**Code outside the folder.** The `auto_map` of `nomic-ai/nomic-embed-text-v1.5` points to two Python modules. These modules are in *another* repository, `nomic-ai/nomic-bert-2048`. The reference has no commit hash. A signature of the first folder cannot list these two files.

Under A1, an attacker who can modify the second repository can change the code that the user is asked to execute. The signature of the first repository stays valid. We deduce this from the configuration. We did not load or modify the code.

**Derived models.** We compared three derived repositories with their base.

| Derived (base) | Identical | Modified | Added | Removed |
|---|---:|---:|---:|---:|
| distilbert SST-2 (distilbert base) | 1 | 8 | 8 | 3 |
| OpenHermes (Mistral-7B) | 2 | 11 | 2 | 1 |
| OpenHermes GGUF (OpenHermes) | 0 | 3 | 12 | 12 |

No derived repository keeps a weight file of its base. A signature of the base therefore says nothing about the derived model. The derived model needs its own signature. Our manifest format contains no reference to a base model.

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

**Effect on predictions.** The swap in `vocab.txt` changes the behaviour of the classifier. The weight file stays identical to the Hub file, byte for byte.

| Sentences | Predictions changed |
|---|---:|
| with "good" or "bad" | 28 of 30 |
| controls | 0 of 25 |

For example, "This movie is good." moves from POSITIVE (0.9999) to NEGATIVE (0.9998). The sentences are a hand-written list, not a benchmark. We therefore do not generalise the 28 of 30. This change succeeds against a user who does not verify (outside A1), or if it happens before signing (A2).

**Propagation.** The tokenizer saved with `save_pretrained` keeps the swap. The new folder contains no `vocab.txt`: the change now lives in `tokenizer.json`. A derived model that reuses this tokenizer would inherit the change. We did not fine-tune a model to show it.

### 5.4 Rekor inclusion and consistency (11.2)

| Log index | Tree size | Proof length | Verified | Median time (µs) |
|---:|---:|---:|:---:|---:|
| 4232544628 (ours) | 4110640370 | 19 | yes | 147.4 |
| 633520287 | 4148729772 | 32 | yes | 138.7 |
| 1494079734 | 4148730375 | 32 | yes | 113.4 |
| 2280192992 | 4148730419 | 32 | yes | 101.3 |
| 4207889538 | 4148730448 | 31 | yes | 92.6 |
| 2320166081 | 4148730456 | 32 | yes | 86.9 |
| 2901599261 | 4148730462 | 32 | yes | 80.7 |
| 3815578646 | 4148730465 | 32 | yes | 79.2 |
| 4214795983 | 4148730471 | 31 | yes | 76.6 |
| 562726154 | 4148730479 | 32 | yes | 74.7 |
| 3919169873 | 4148730486 | 32 | yes | 75.3 |

Source: `stats/rekor_runs.csv` (run of 5 December 2026). The first column gives Rekor's global index. The index inside the tree is different (4110640366 for our entry).

The script verified all 11 entries. It rejected the three negative tests of each entry. It also rejected the modified checkpoint.

**Proof length.** A tree of about 4.1 billion leaves has a depth of 32. Most proofs contain 31 or 32 hashes. The cost of a membership check therefore grows with the logarithm of the log size. Our entry needs only 19 hashes ($\mathrm{inner}=5$, $\mathrm{border}=14$). At that time, it was near the right edge of the tree, which is incomplete.

**Times.** The times include the ECDSA verification of the checkpoint. They decrease with the order of measurement, not with the proof length. This suggests a warm-up effect of the machine. We did not investigate it. We therefore read these times as an order of magnitude only (about $10^{-4}$ s).

**Consistency.** We took the tree head stored in our signature (size 4110640370) and a later signed head (size 4148730501). A proof of 31 hashes rebuilt *both* roots. The script rejected a wrong old root. The file `stats/rekor_consistency.json` records this result.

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

### 5.5 Adoption (11.3)

We listed the Hub on 3 December 2026, from 23:05 to 23:59 UTC. We analysed the commits until 00:30 UTC on 4 December. We checked the candidate files on 4 December.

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

The dataset is very skewed. 43 % of the repositories have no recent download. Only 1.2 % have 1,000 or more. 65 % declare no `pipeline_tag`. The most frequent tag is `text-generation` (446,631 repositories). `stats/adoption/dataset_stats.json` gives the full distribution.

**Included.** Public model repositories at the date of the listing.

**Excluded.** Datasets, Spaces, private repositories and non-default branches. We read file contents only for the signature candidates.

**Checks.** We compared the listing with the full file tree on 20 repositories spread over the listing. The file names matched in all cases.

**Failures.** 19 of the 22 failed clones asked for credentials (gated, private or removed repository). The other 3 failed with a Git `packfile` error.

**Model signatures (census).**

| Stratum | Repositories | Candidates (file name) | OMS format | Share with OMS format |
|---|---:|---:|---:|---:|
| top | 38,519 | 150 | 89 | 0.23 % |
| middle | 1,831,245 | 2,857 | 157 | 0.0086 % |
| tail | 1,423,039 | 134 | 5 | 0.00035 % |
| all | 3,292,803 | 3,141 | **251** | 0.0076 % |

This is a census, so we give no confidence interval. **We checked the format only. We verified none of these signatures.**

- The other candidates are 62 other Sigstore bundles, 2,810 files of another format and 18 unreachable repositories. One account, `Thireus`, holds 2,535 candidates; none of them is a Sigstore bundle.
- The 251 repositories belong to 80 accounts. `ibm-granite` holds 87. The five largest accounts hold 136 (54 %).
- 139 of the 395 OMS files are not named `model.sig`.
- We left 1,021 extra `.sig` files unchecked. They could add at most 29 repositories. The unreachable repositories remain unknown.

A file name is a bad measure: it overstates OMS adoption more than twelve times. OMS is used, but rarely, and by few publishers.

**Commit signatures and absence of signature (sample).**

| Stratum | Cloned | Platform-signed | Publisher-signed | 95 % Wilson interval | No signature | 95 % Wilson interval |
|---|---:|---:|---:|---|---:|---|
| top | 292 | 253 | 2 (0.68 %) | 0.19 to 2.46 % | 38 (13.0 %) | 9.6 to 17.4 % |
| middle | 298 | 257 | 1 (0.34 %) | 0.06 to 1.88 % | 41 (13.8 %) | 10.3 to 18.1 % |
| tail | 288 | 250 | 1 (0.35 %) | 0.06 to 1.94 % | 37 (12.8 %) | 9.5 to 17.2 % |
| weighted | | | 0.34 % | about 0.06 to 1.91 % | 13.4 % | |

Each count is a number of repositories. The platform and publisher columns count repositories with at least one commit of the class. The data are in `stats/adoption/`.

![Adoption of signing on the Hub](../stats/adoption/adoption_intervals.png)

*Left: publisher-signed commits, with the value of Jiang et al. (dashed line). Right: signature candidates and confirmed OMS formats, on a logarithmic scale.*

**Interpretation.** Most repositories carry a signed commit, but the platform made this signature. A count of all `gpgsig` headers would suggest widespread signing. In fact, signing by publishers is rare. About one repository in eight carries no signature at all.

Only four repositories have a publisher signature. The intervals are therefore wide and they overlap. We cannot claim any difference between strata. We cloned the four repositories again and confirmed PGP signature headers. We did not verify the keys or the signatures.

**Comparison with Jiang et al.** Our estimate (0.34 %) and their value (0.21 %, [7]) have the same order of magnitude.

- We can conclude that publisher signing of commits is still rare.
- We cannot conclude any trend. Their value lies inside our interval. The populations and the methods differ: they counted verified commits in 2022; we count signature headers in 2026.
- We cannot compare model signatures. Their study predates them.

## 6. Verification protocol (11.4)

### 6.1 What a valid signature does not guarantee

A valid signature shows who signed and that the listed files did not change. It shows nothing else.

- **Behaviour and reliability.** The tampered model of experiment B verifies.
- **Training data.** Our manifest says nothing about the data.
- **Files outside the manifest.** Our signature covers 12.8 % of the bytes of `bert-base-uncased`.
- **Verification itself.** Nothing forces a client to verify. In experiment A, the `tokenizers` library loaded the modified tokenizer without any error.

### 6.2 Proposal

We propose a simple protocol for the attackers A1, A3, A4 and A5. It adds no new cryptography: every signature is an OMS signature made with Sigstore. We did not implement it. We only tried the identity and digest checks (Section 5.3) and, separately, the consistency proof (Section 5.4).

It uses three objects:

- **Policy.** The names of three signers and a threshold of two. The user receives it once through a trusted channel, never from the mirror.
- **Model signature.** One signer signs all the model files (`model.sig`).
- **Catalogue.** A small file with a number, an expiry date, the approved commit hash, the digest of its manifest and the withdrawn releases. At least two signers sign it.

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

### 6.3 The four questions of the subject

| Question | Rule | Attacker |
|---|---|---|
| Coverage | Sign all files. Pin the commit hash, never `main` or a tag. Never ignore unsigned files. Refuse code loaded from another repository. | A1 |
| Rollback | Refuse a catalogue number lower than the last one seen. Refuse an expired catalogue (30 days). Refuse a withdrawn release. | A4 |
| Key compromise | Require two of three signers. To rotate or revoke, issue a new policy signed by two current signers, with a higher number. | A5 |
| Enforcement | The loading program verifies after the download and before any load. Any failure blocks the load. There is no "continue anyway" option. | A1, A4 |
| Dishonest log | Check the inclusion proof, and the consistency with the last tree head kept. | A3 |

Sigstore keys are ephemeral. A "stolen key" therefore means a stolen signer account.

### 6.4 What the protocol does not cover

- A2: two careless or dishonest signers can approve a bad model.
- Two or more stolen signers. The policy must then be replaced through the trusted channel.
- A4 for 30 days: a mirror can serve the previous catalogue until it expires. A new user has no last number to compare.
- A3 with a split view: this needs witnesses or monitors.
- Training data, model behaviour and backdoors.
- A compromised user machine, Fulcio or identity provider.
- Availability: a mirror can always refuse to answer.

### 6.5 Comparison with TUF and in-toto

| Point | Our proposal | TUF [9], PyPI [10] | in-toto [11] |
|---|---|---|---|
| What is protected | one model release | all files of a repository | the production steps |
| Old versions | number and expiry | version numbers and expiry per role | old layouts only expire |
| Freshness | signers sign again every 30 days | online timestamp role, one day on PyPI | not covered |
| Stolen key | two of three | thresholds, separate roles, offline root | threshold per step |
| Provenance | not covered | not covered | layout and signed records |

**What our proposal misses.** TUF separates the key that proves freshness from the keys that approve content. Its window is therefore much shorter, without manual work. TUF also keeps a consistent view of many files and delegates trust; we handle one model at a time. in-toto can show *how* a model was produced. We cannot. Our protocol is smaller and easier to explain, but it is not a replacement for either.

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
| Claude (claude.ai, Claude Opus 5.5) | method of 11.3, `adoption_scan.py`, `adoption_check.py`, `adoption_stats.py`, `coverage.py`, `lineage.py`, `tamper_demo.py`, comparison with Jiang et al., README, check of the inventories |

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

python src/coverage.py             # no network
python src/lineage.py              # no network
python src/tamper_demo.py          # about 270 MB

python src/adoption_scan.py all    # about 1 h 30; results differ as the Hub changes
python src/adoption_check.py       # resumes from the committed signature_check.csv
python src/adoption_stats.py       # needs the raw listing in data/ (full scan)
```

Most scripts overwrite their result files in `stats/`. Times, tree sizes and Hub counts change between runs. `README.md` gives the details.

The share of sampled repositories with no signature (Section 5.5) comes from two committed files:

```python
import csv
size = {"top": 38519, "middle": 1831245, "tail": 1423039}
oms = {r["repository"] for r in csv.DictReader(open("stats/adoption/signature_check.csv")) if r["class"] == "oms"}
rows = [r for r in csv.DictReader(open("stats/adoption/commits.csv")) if r["status"] == "ok"]
total = 0
for s in size:
    ok = [r for r in rows if r["stratum"] == s]
    none = [r for r in ok if r["platform_signed"] == r["publisher_signed"] == "0" and r["repo_id"] not in oms]
    total += size[s] / sum(size.values()) * len(none) / len(ok)
    print(s, len(none), len(ok))
print("weighted", total)
```

The intervals use the Wilson formula of Section 4.7.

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

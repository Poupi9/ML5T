# **Subject 11 roadmap: signing and transparency for ML models**

ESIEA applied cryptography workshop, team of two. Deadline: Monday 7 December 2026, 08:00, read from the timestamp of the last commit on the default branch. Facts about Hugging Face repositories in this document were checked against the Hub API on 6 October 2026 and can change.

## **How to use this roadmap**

```bach
Phases run in order. Phases 4 and 5 can run in parallel with the per-model loop once Phase 2 is finished.  > - [ ] Steps marked **LOOP** are repeated: once per model (Phase 3), once per transparency log entry (Phase 4), once per sampled repository (Phase 5).  > - [ ] Each phase ends with a **Done when** check. Do not start the next phase while that check fails.  > - [ ] Owners follow the kickoff split. Person A: inventory, per-model loop, adoption survey (11.1 and 11.3). Person B: manual proof verification (11.2) and the signing experiment on level 1 Both: protocol (11.4) and report.  > - [ ] Every result goes into the repository with the command that produced it, the library versions and the date. This is what the "Method" (5 points) and "Form and reproducibility" (2 points) criteria grade.
```



### **The whole program at a glance**

`setup and shared understanding                     Phase 0, once`  
`choose and order the models                        Phase 1, once`  
`build the analysis scripts on model 0              Phase 2, once`  
`for each model of the ladder, in order:            Phase 3, LOOP`  
    `pin revision, inventory, signature check, coverage,`  
    `lineage (if derivative), behaviour demo (if runnable),`  
    `analysis card`  
    `if a script changed: re-run every previous model`  
`for each Rekor log entry:                          Phase 4, LOOP`  
    `leaf hash, audit path, root, tree head signature,`  
    `consistency proof, negative tests`  
`for each repository of the sample:                 Phase 5, LOOP`  
    `classify as model signature, signed commits or none`  
`design the protocol from the evidence              Phase 6, once`  
`write the report and package the repository        Phase 7, once`  
`interactive website (optional)                     Phase 8, after the report is safe`

## **Phase 0: Foundations and setup**

One-time phase. Goal: a working environment on both machines and a shared vocabulary.

### **Repository and environment**

> - [x] Create the GitLab repository (one per team), add the teammate as maintainer, create the folders src/, reports/, stats/ and notes/, and a Python .gitignore (venv/, pycache/, .pyc, downloaded model folders).  
> - [x] Create a virtual environment on both machines and install huggingfacehub, requests, cryptography, transformers, tokenizers, torch (CPU build) and model-signing. Freeze the exact versions in requirements.txt.  
> - [x] Log in with hf auth login and a read-only token. The old huggingface-cli command is deprecated.  
> - [ ] Write notes/environment.md: operating system, Python version, every library version, machine model. Update it whenever a version changes.



### **Shared understanding**

> - [ ] Reading sprint, split in two. Person A: the OMS specification and Jiang et al. 2023 Person B: the sigstore/model-transparency README and the Merkle tree sections of RFC 6962
> - [ ] Each person writes 5 to 10 bullet notes, then explains their half aloud to the other. If it cannot be explained simply, re-read before moving on.
> - [ ] Keep a shared glossary in notes/glossary.md: hash, manifest, leaf, root, inclusion proof, consistency proof, tree head, keyless signing, rollback, provenance.



### **Scope statement**

> - [ ] Draft 3 to 5 sentences in reports/scope.md: what you establish (what a signature covers, how much signing is used, what a better protocol needs) and what you exclude (for example: no new signature scheme, no model training, no attack on Sigstore infrastructure).  > - [ ] This draft becomes the "Problem statement and scope" section (3 points). Revise it at the end instead of rewriting it.



### **Lab notebook conventions**

> - [ ] One entry per experiment in notes/lab.md: date, goal, exact command, repository and commit, versions, result, one-sentence interpretation.  > - [ ] Results are text, CSV or JSON files in stats/, never terminal screenshots.  > - [ ] No model weights or bulk data in Git. Record how to download them instead.
>
> **Done when:** both of you can run HfApi().listrepofiles on a public model, requirements.txt and scope.md are committed, and the reading notes have been exchanged.



## **Phase 1: Model selection and analysis order**

One-time phase. Goal: a short, justified list of models, ordered so that each one teaches one new thing.

### **Candidate pool**

The pool is the eight categories of the team's category list: flagship base models, community fine-tunes, organizations expected to sign, low-visibility repositories, non-text modalities, quantized conversions, gated models and repositories with custom code.  
Two examples from that list can no longer be used: mosaicml/mpt-7b and stabilityai/stable-diffusion-2-1 both returned HTTP 401 from the Hub API on 6 October 2026, which means they are not publicly available any more. They are replaced below.

### **The ladder: model 0 plus five models, from easiest to hardest**

The order follows one rule: each model adds one new concept to what the previous ones taught. Levels 2, 3 and 4 form a single lineage (a base model, a fine-tune of it, a quantized conversion of that fine-tune), so the report follows one chain through the distribution process instead of comparing unrelated repositories.


| Level | Repository                                                                                                        | Category                                          | Size on the Hub                           | What is new at this step                                                                                                                                                        | Why at this position                                                                                                                                               |
| ----- | ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 0     | distilbert/distilbert-base-uncased, with its fine-tune distilbert/distilbert-base-uncased-finetuned-sst-2-english | Warm-up (outside the category list)               | 1.53 GB and 1.34 GB, all formats included | Anatomy of a repository, how a tokenizer turns text into ids, tokenizer tampering demo, first propagation evidence                                                              | Small, runs on a laptop, already started                                                                                                                           |
| 1     | google-bert/bert-base-uncased, signed by the team with the official modelsigning tool                             | Organizations expected to sign (positive example) | 3.45 GB                                   | A real OMS signature: what the manifest lists, what the Sigstore bundle contains, the Rekor entry it creates                                                                    | Same model family as level 0, so the signature is the only new element. It is the model of the official model-transparency demo, and its Rekor entry feeds Phase 4 |
| 2     | mistralai/Mistral-7B-v0.1                                                                                         | Flagship base model                               | 29.5 GB (weights not downloaded)          | Sharded weights with index files, two weight formats (safetensors and PyTorch .bin), two tokenizer files (tokenizer.model and tokenizer.json)                                   | First large language model, analysed from API metadata and small files only                                                                                        |
| 3     | teknium/OpenHermes-2.5-Mistral-7B                                                                                 | Community fine-tune of level 2                    | 29.0 GB                                   | Lineage: tokenizer.model is byte-identical to the base (same SHA-256), addedtokens.json is new, tokenizerconfig.json changed, tokenizer.json is absent, one extra Python script | Needs level 2 as its reference                                                                                                                                     |
| 4     | TheBloke/OpenHermes-2.5-Mistral-7B-GGUF                                                                           | Quantized conversion of level 3                   | 12 GGUF files of 3.08 to 7.70 GB          | No separate tokenizer files (the tokenizer is stored inside each GGUF file), a new file format, a 31-byte config.json                                                           | Continues the same chain. Conversion changes every byte, so any link to an earlier signature is lost                                                               |
| 5     | nomic-ai/nomic-embed-text-v1.5                                                                                    | Custom code                                       | 2.22 GB, runs on a laptop                 | Loading needs trustremotecode, but the code is not in this repository: config.json points to code stored in nomic-ai/nomic-bert-2048                                            | Worst case for coverage, and it uses everything learned before                                                                                                     |




### **Backlog: same loop, analysed later**

> - [ ] Gated models: meta-llama/Llama-3.2-1B-Instruct and google/gemma-7b (both gated with manual approval). Question: is an access gate being mistaken for an integrity guarantee?  > - [ ] Non-text: openai/whisper-tiny (0.61 GB, runs on a laptop) or openai/whisper-large-v3, with audio-specific files such as preprocessorconfig.json and normalizer.json.  > - [ ] Custom code stored inside the repository, from an organization expected to sign: nvidia/NVIDIA-Nemotron-3-Nano-4B-BF16 (four .py files, no signature file found).  > - [ ] Low visibility: saheedniyi/Llama3-8b-Naijav1 (56 downloads) and a second one picked live, since these repositories disappear often.  > - [ ] A second lineage, meta-llama/Llama-3.1-8B to NousResearch/Hermes-3-Llama-3.1-8B, and an AWQ quantization, TheBloke/Mistral-7B-Instruct-v0.2-AWQ.



### **Justification text for the report (draft)**

We analysed models in increasing order of difficulty, each step adding one concept: repository anatomy and tokenization (level 0), a real OMS signature on a model of the same family (level 1), a large sharded base model (level 2), a community fine-tune of that model (level 3), a quantized conversion of that fine-tune (level 4), and a model whose loading executes code stored in another repository (level 5). Levels 2 to 4 follow one lineage, which shows what happens to integrity information at each step of distribution. This deliberate selection is not representative of the Hub; the automated sample of Phase 5 serves that purpose.  
**Done when:** the ladder is committed in notes/models.md with, for each model, the commit hash that will be pinned.

## **Phase 2: Build the analysis pipeline on model 0**

One-time phase. Build the scripts once, on the smallest model, then reuse them unchanged in the loop. This keeps results comparable from one model to the next.

### **[inventory.py](http://inventory.py)**

> - [ ] Input: repository id and commit hash. Output: stats/inventory/repository.json.  > - [ ] For every file: path, size, category (weights, config, tokenizer, code, documentation, other), Git blob id, and LFS SHA-256 when the Hub provides it. The Hub API returns these with the blobs=true option, without downloading any weights.  > - [ ] For the repository: gated status, downloads, basemodel tags, customcode tag, automap entries in config.json (references to code in other repositories), and any signature files (.sig, Sigstore bundles).



### **[coverage.py](http://coverage.py)**

> - [ ] Classifies each file as covered or not covered by an OMS manifest, using the real manifest when one exists (level 1 and the specification otherwise.  > - [ ] Lists the paths the modelsigning tool ignores by default. Its README states that it ignores Git-related paths; read the source for the full list and record those paths as "excluded by default".  > - [ ] Flags what no manifest of this repository can cover: code loaded from another repository, training data, the client's decision to verify or not.  > - [ ] Flags redundancy: several weight formats for the same model, tokenizer.json next to vocab.txt or tokenizer.model.



### **[lineage.py](http://lineage.py)**

> - [ ] Compares a derivative with its base (read from the basemodel tag): identical files (same hash), modified files, added files, removed files.  > - [ ] Already measured from the API: vocab.txt has the same Git blob id in distilbert-base-uncased and in its SST-2 fine-tune, and tokenizer.model has the same SHA-256 in Mistral-7B-v0.1 and in OpenHermes-2.5. Both files were copied verbatim from the base.



### **tamperdemo.py (models that run on a laptop)**

> - [ ] Applies one controlled change to a local copy of the tokenizer, for example swapping the ids of two words, and checks that the weight hashes are unchanged.  > - [ ] Runs the same set of test inputs (at least 50 before and after, records the ids sent to the model and the outputs, and reports the share of outputs that changed.  > - [ ] Simulates propagation: saves the tampered tokenizer into a "derivative" folder with savepretrained, the way a fine-tune is published, and shows that the derivative carries the change.



### **Analysis card template**

> - [ ] One markdown card per model in notes/cards/: identity and pinned commit, file table, signature status, covered and not covered, lineage result, demo result, what is new compared with the previous level, open questions.
>
> **Done when:** the four scripts run end to end on model 0 and produce its JSON files and its card.



## **Phase 3: The per-model loop LOOP**

Repeat these steps for each model of the ladder, in order. One iteration produces one committed card and its JSON files.

> - [ ] Pin the revision: record repository id, commit hash and date. Never analyse "main", because it can change between two runs.
> - [ ] Inventory: run inventory.py, then check the categories by hand.
> - [ ] Signature check: look for signature files. If one exists, verify it with modelsigning verify and keep its Rekor log index for Phase 4 If none exists, record the absence.
> - [ ] Coverage: run coverage.py and write the covered and not-covered table.
> - [ ] Lineage, if the model has a base: run lineage.py against that base.
> - [ ] Behaviour demo, if the model runs on a laptop and the step needs it: run tamperdemo.py.
> - [ ] Write the analysis card, then explain it aloud to the teammate.
> - [ ] Commit. If a script changed during this iteration, re-run every previous model so that all cards come from the same code.



### **Level 0: distilbert-base-uncased**

> - [ ] Extend the tokenizer tampering demo from 2 sentences to at least 50 and report the share of changed predictions.  > - [ ] Run the propagation simulation and record that vocab.txt is shared with the SST-2 fine-tune.



### **Level 1: bert-base-uncased, signed by the team**

> - [ ] Follow the official model-transparency demo: download the repository, remove its .git folder, run modelsigning sign, then modelsigning verify with the identity and identity provider used for signing.  > - [ ] Open model.sig and document its structure: the Sigstore bundle, the list of files and their digests, the certificate, the Rekor entry.  > - [ ] Experiment A: modify tokenizer.json after signing, then verify. Expected: verification fails.  > - [ ] Experiment B: modify tokenizer.json before signing, then sign and verify. Expected: verification passes. This is the key result for 11.1.  > - [ ] The report states that this signature was created by the team, not found on the Hub. The repository weighs 3.45 GB with all formats; signing a smaller copy is acceptable if the report lists exactly which files were signed.



### **Level 2: Mistral-7B-v0.1**

> - [ ] Inventory from the API and the small files only (configuration, tokenizer files, index files).  > - [ ] Use model.safetensors.index.json to show which shard holds which tensors.  > - [ ] Note that the safetensors and .bin files hold the same weights twice, and what that means for a manifest.



### **Level 3: OpenHermes-2.5-Mistral-7B**

> - [ ] Run lineage against level 2  > - [ ] Explain why the fine-tune can keep a byte-identical tokenizer.model while its behaviour depends on addedtokens.json and tokenizerconfig.json.  > - [ ] Note the transformersinference.py script and whether anything executes it.



### **Level 4: OpenHermes-2.5-Mistral-7B-GGUF**

> - [ ] Run lineage against level 3  > - [ ] Read the metadata header of one GGUF file with the gguf Python package to show that the tokenizer vocabulary is stored inside it. The smallest variant (Q2K) is 3.08 GB.  > - [ ] Argue what a manifest of this repository can and cannot say about the original model.



### **Level 5: nomic-embed-text-v1.5**

> - [ ] Read config.json and the remote code before running anything.  > - [ ] Find which revision of nomic-ai/nomic-bert-2048 gets loaded and whether it is pinned (check the coderevision option of transformers).  > - [ ] If you run the model, do it in an isolated environment with pinned revisions.  > - [ ] This is the strongest example for Phase 6: the code executed at load time sits outside the manifest of the repository being verified.
>
> **Done when:** six cards (levels 0 to 5 are committed and were produced by the same version of the scripts.



## **Phase 4: Manual verification of a Rekor inclusion proof (11.2)**

Mandatory, done without the official verification client, and the technical core of the assignment. Owned by Person B. Start the reading in parallel with Phase 3 and implement once the level 1 signature exists.

### **Preparation**

> - [ ] Read the inclusion and consistency proof algorithms in RFC 6962 (section 2.1) and its successor RFC 9162 Leaf hashes use a 0x00 prefix, internal nodes a 0x01 prefix.  > - [ ] Check which version of Rekor holds your entry. Sigstore has been introducing a newer tile-based log alongside the original API, and the formats differ. Confirm the exact bytes Rekor hashes for a leaf from its documentation or source before writing code.  > - [ ] Collect entries: the log index from the level 1 signature, plus several other entries for repeated measurements.



### **Implementation steps LOOP over entries**

> - [ ] Recompute the leaf hash from the entry body.
> - [ ] Walk the audit path to the root, choosing left or right at each level from the leaf index and the tree size.
> - [ ] Compare the result with the announced root, then verify the signature of the tree head (the checkpoint) with the log's public key. Record the key type and algorithm.
> - [ ] Fetch a consistency proof between two tree sizes and verify it. Explain the attack it prevents: a log showing two different histories, or rewriting entries it already published.
> - [ ] Negative tests, each expected to fail: flip one bit of the leaf, swap the order at one level, use a wrong index, use a wrong root. A verifier that never fails proves nothing.
> - [ ] Record each run (entry, tree sizes, result, time taken) in stats/rekorruns.csv.



### **What the official client would have hidden**

> - [ ] Run the official verification on the same signature and list what it checked without showing it. This paragraph is required by 11.2.



### **Audit**

> - [ ] If any of this code came from an AI assistant, audit it line by line and keep the audit for the report appendix.
>
> **Done when:** the verifier accepts at least 10 real entries, rejects every negative test, and the consistency check runs on real tree sizes.



## **Phase 5: Adoption measurement (11.3) LOOP over the sample**

Owned by Person A. It can start as soon as inventory.py works, since the collector reuses it.

### **Sampling design**

> - [ ] Population: public model repositories on the Hub at a fixed snapshot date.  > - [ ] Sample: a uniform random sample from the full list, plus strata by download count (top, middle, long tail), so results can be reported per stratum. Justify the sample size.  > - [ ] Write the method down before running it, so it cannot be adjusted to fit the results.



### **What counts as signed**

> - [ ] Model signature: an OMS signature file or Sigstore bundle in the repository. Confirm the file names used in practice from the model-transparency README and the specification.  > - [ ] Signed commits: check whether the Hub API exposes commit signature status. If it does not, clone the Git history without the large files and read each commit's signature status with git log.  > - [ ] None: neither of the above.



### **Collection**

> - [ ] Write the collector with caching, rate-limit handling and resume after interruption.
> - [ ] Run it over the sample. Log every failure (gated, deleted, timeout) instead of dropping it silently.
> - [ ] Keep only summary results in Git. Raw responses stay local and the README explains how to regenerate them.



### **Analysis and dataset statistics**

> - [ ] Dataset statistics, a required deliverable: volume collected, distribution by downloads, organization type, modality and size, what was included and excluded.  > - [ ] Proportions with confidence intervals. If zero signed repositories are found among N, report the 95% upper bound of about 3/N.  > - [ ] Compare with Jiang et al. 2023 (132 of 63,182 repositories, 0.21%, with GPG-signed commits) and state the limits: older data, collected before model signing existed, commits rather than model signatures.  > - [ ] First data point, to redo properly: on 6 October 2026, none of the 200 most downloaded repositories of NVIDIA, and none of the 200 of Google, contained a file named like a signature (.sig, Sigstore bundle).
>
> **Done when:** the sample is collected, the statistics table and charts exist, and the comparison paragraph with its limits is written.



## **Phase 6: Verification protocol (11.4)**

Joint phase, built on the evidence of Phases 3 to 5

### **What a valid signature does not guarantee**

> - [ ] Use the cards as evidence: tampering before signing passes (level 1), a tokenizer copied byte for byte into a fine-tune (level 3), conversion breaks the link to the original (level 4), executed code outside the manifest (level 5), an access gate is not integrity (backlog), and nothing forces the client to verify.



### **Attacker model**

> - [ ] Who, capabilities, goals, out of scope. Write it before the protocol.



### **Protocol design**

> - [ ] Coverage: sign every file including the tokenizer and chat templates, pin the commit hash rather than a tag, include remote code by hash.  > - [ ] Rollback: a version number that only increases, plus a short-lived freshness signature (the role TUF calls timestamp).  > - [ ] Key compromise: several signers with a threshold, rotation, revocation, and monitoring of the transparency log for one's own identity.  > - [ ] Enforcement: verification inside the loading function, before any file is used; loading is refused on failure.



### **Sequence diagrams (Mermaid)**

> - [ ] Normal publication and verification.  > - [ ] Rollback attempt.  > - [ ] Key compromise and rotation.  > - [ ] Verification failure.  > - [ ] Publication of a fine-tune derived from a signed base.



### **Comparison**

> - [ ] Compare with TUF (roles, as deployed by PyPI) and in-toto (provenance of build steps). Write a "what we missed" paragraph and list what the protocol leaves out on purpose.



### **Optional prototype**

> - [ ] A small verify-before-load wrapper around model loading, only once Phases 3 to 5 are finished.
>
> **Done when:** the attacker model, the protocol, the five diagrams and the comparison are written.



## **Phase 7: Report and deliverables**



### **Report structure (LaTeX, code in listings or minted)**


| Section                     | Content                                                                                                               | Grading criterion                          |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| Problem statement and scope | Revised from reports/scope.md                                                                                         | Problem statement and scope, 3 points      |
| State of the art            | OMS, Sigstore and Rekor, RFC 6962 and 9162, TUF, in-toto, Jiang et al. 2023, each source discussed in the text        | State of the art and sources, 3 points     |
| Method                      | Environment and versions, pinned models, scripts, sampling design, Rekor entries used                                 | Method and experimental protocol, 5 points |
| Results                     | 11.1 cards and cross-model tables, 11.2 verifier runs, 11.3 statistics, with repeated measurements and interpretation | Results and analysis, 5 points             |
| Protocol                    | 11.4: attacker model, design, diagrams, comparison                                                                    | Results and analysis                       |
| Cryptographic choices       | Hash functions, signature algorithms, key types, specification versions, each justified                               | Cryptographic rigour, 2 points             |
| AI usage and audit          | Tools used, on which parts, line-by-line audit of cryptographic code                                                  | Required; undeclared use counts as fraud   |
| Reproducibility appendix    | How to rerun everything on a clean machine                                                                            | Form and reproducibility, 2 points         |




### **Figures**

> - [ ] Coverage matrix: files by model, covered or not.  > - [ ] Lineage diagram for levels 2 to 4  > - [ ] Step-by-step walk through one real inclusion proof.  > - [ ] Adoption chart with confidence intervals.



### **Repository packaging**

> - [ ] README: names, subject number, scope, and one command per result to regenerate it.  > - [ ] Clean-machine test: the teammate clones the repository into a fresh environment and reruns everything from the README alone.



### **Final checklist**

> - [ ] Every security claim names its attacker model.  > - [ ] Every number comes with its protocol.  > - [ ] The code does exactly what the report says.  > - [ ] No terminal screenshots, no bulk data in Git.  > - [ ] AI usage declared and audited.  > - [ ] Final push well before Monday 7 December 2026, 08:00.  > - [ ] Ask the professor which subject number to write: the overview document says "Topic 10" in its header and "Topic 11" in its body.



## **Phase 8: Interactive website (optional)**

> - [ ] Content: the model ladder as cards, the coverage matrix, a step-through of one real inclusion proof, the adoption chart.  > - [ ] Data: read the JSON files in stats/, so the site shows the same results as the report.  > - [ ] Technology: React Native is built for mobile apps. For a website, plain React or Next.js is simpler; Expo can export a React Native project to the web if a mobile version is also wanted.  > - [ ] The site is not part of the graded deliverables, so it starts only once Phases 0 to 7 are done.



## **Sources**

> - [ ] [OpenSSF Model Signing (OMS) specification](https://github.com/ossf/model-signing-spec)  > - [ ] [sigstore/model-transparency (modelsigning tool and demo)](https://github.com/sigstore/model-transparency)  > - [ ] [Jiang et al., An Empirical Study of Pre-Trained Model Reuse in the Hugging Face Deep Learning Model Registry, ICSE 2023](https://arxiv.org/abs/2303.02552)  > - [ ] [RFC 6962, Certificate Transparency](https://www.rfc-editor.org/rfc/rfc6962) and [RFC 9162, Certificate Transparency Version 2.0](https://www.rfc-editor.org/rfc/rfc9162)  > - [ ] [The Update Framework (TUF)](https://theupdateframework.io/)  > - [ ] [in-toto](https://in-toto.io/)  > - [ ] [Hugging Face Hub documentation](https://huggingface.co/docs/huggingface_hub)


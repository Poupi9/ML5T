# Model ladder: pinned commits

Levels follow `notes/roadmap.md`. Each commit hash is the `commit` field of `stats/inventory/<owner>__<name>.json`.

| Level | Repository | Pinned commit | What is new at this level |
| --- | --- | --- | --- |
| 0 | distilbert/distilbert-base-uncased | `12040accade4e8a0f71eabdb258fecc2e7e948be` | Warm-up: anatomy of a repository (five weight formats, tokenizer files, no signature file) and the base for the tokenizer tampering demo. |
| 0 | distilbert/distilbert-base-uncased-finetuned-sst-2-english | `714eb0fa89d2f80546fda750413ed43d93601a13` | Fine-tune of the row above (the Hub base_model tag is empty, so this link comes from the team). Its `vocab.txt` has the same Git blob id as the base: propagation evidence. |
| 1 | google-bert/bert-base-uncased | `86b5e0934494bd15c9632b12f734a8a67f723594` | Same model family as level 0, so the only new element is the team's own OMS signature (`stats/level1/model.sig`). No signature file exists on the Hub. |
| 2 | mistralai/Mistral-7B-v0.1 | `27d67f1b5f57dc0953326b2601d68371d40ea8da` | First large model: sharded weights with index files, two weight formats (safetensors and PyTorch `.bin`), two tokenizer files (`tokenizer.model`, `tokenizer.json`). |
| 3 | teknium/OpenHermes-2.5-Mistral-7B | `24c0bea14d53e6f67f1fbe2eca5bfe7cae389b33` | Fine-tune of level 2: `tokenizer.model` has the same SHA-256 as the base, `added_tokens.json` is new, `tokenizer_config.json` differs, `tokenizer.json` is absent, one extra script (`transformers_inference.py`). |
| 4 | TheBloke/OpenHermes-2.5-Mistral-7B-GGUF | `5682e25bb033d9d21f6d159859e21df4552c1f26` | Quantized conversion of level 3: 12 GGUF files (3.08 to 7.70 GB), no tokenizer files in the repository (tokenizer stored inside the GGUF files: to be verified by reading a GGUF header), 31-byte `config.json`. |
| 5 | nomic-ai/nomic-embed-text-v1.5 | `e9b6763023c676ca8431644204f50c2b100d9aab` | Custom code: no `.py` file in this repository; `auto_map` in `config.json` points to code in `nomic-ai/nomic-bert-2048`, and the reference carries no commit hash. |
| 5 (code) | nomic-ai/nomic-bert-2048 | `7710840340a098cfb869c4f65e87cf2b1b70caca` | The repository that holds the code executed at load time (`configuration_hf_nomic_bert.py`, `modeling_hf_nomic_bert.py`), outside the manifest of the level 5 repository. |

Collection dates (UTC): 2026-11-28: distilbert-base-uncased; 2026-12-03: distilbert-base-uncased-finetuned-sst-2-english, bert-base-uncased, Mistral-7B-v0.1, OpenHermes-2.5-Mistral-7B, OpenHermes-2.5-Mistral-7B-GGUF, nomic-embed-text-v1.5, nomic-bert-2048.

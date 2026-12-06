# Signing and transparency of machine-learning models

ESIEA, applied cryptography workshop, **subject 11**. Team: **Geoffrey Prevot** and **Dylan Ouwehand**.

We study what an OpenSSF Model Signing (OMS) signature covers on real Hugging Face repositories
(11.1), verify Rekor transparency-log proofs by hand (11.2), measure how widely signing is used on
the Hub (11.3) and propose a verification protocol (11.4). The report is `reports/report.md`.

## What is in each folder

| Folder | Content |
|---|---|
| `src/` | All scripts. Each one starts with a docstring: what it does, its options, its outputs. |
| `stats/` | Our results (small JSON, CSV and PNG files), committed so that you can compare with yours. |
| `reports/` | The report, the scope, the adoption method and comparison, and the AI usage log. |
| `notes/` | Roadmap, pinned commits of the model ladder (`models.md`), machines and versions (`environment.md`). |
| `models/`, `data/` | Created by the scripts: model files and the raw Hub listing. **Not in Git** (see `.gitignore`). |

## Setup

You need **Git** and **Python 3.13, 3.14 or 3.15** (we used 3.14 on macOS and 3.15 on Windows;
the commands below were also run with 3.13 on Linux). `requirements.txt` pins every library.

macOS / Linux:

```bash
git clone https://gitlab.esiea.fr/geoffrey.prevot/ml5t.git
cd ml5t
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
git clone https://gitlab.esiea.fr/geoffrey.prevot/ml5t.git
cd ml5t
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux, pip installs the CUDA build of `torch`: the environment then takes about 5.5 GB and the
installation a few minutes. `torch` is only used by `src/tamper_demo.py`.

**`CERTIFICATE_VERIFY_FAILED`?** Point Python to the certificate bundle of `certifi` (installed by
`requirements.txt`), then run the command again. Never disable certificate verification.

```bash
export SSL_CERT_FILE="$(python -m certifi)"        # macOS / Linux
```

```powershell
$env:SSL_CERT_FILE = (python -m certifi)            # Windows PowerShell
```

Run every command below from the root of the repository, with the virtual environment active.
The scripts only read public data: `huggingface.co` (and its download servers) and `rekor.sigstore.dev`.

## 11.1 What a signature covers

| Script | Command | Needs | Writes |
|---|---|---|---|
| `inventory.py` | `python src/inventory.py google-bert/bert-base-uncased --revision 86b5e0934494bd15c9632b12f734a8a67f723594` | network; downloads `config.json` only, no weights. Other repositories and commits: `notes/models.md` | overwrites `stats/inventory/<owner>__<name>.json` |
| `download_model.py` | `python src/download_model.py` | network, about 440 MB; run the inventory of bert first | `models/bert-base-uncased/` (5 files, checked against the inventory) |
| `model_signing` (official client) | see "Verifying our signatures" below | the folder above, network | nothing |
| `signature_experiments.py` | `python src/signature_experiments.py a --identity "$ID"` | the folder above, network | overwrites `stats/experiments/experiment_A.json`; copies in `models/experiments/` |
| `signature_experiments.py` | `python src/signature_experiments.py b-prepare` then `python src/signature_experiments.py b-verify --identity "$ID"` | the folder above, network; uses our committed `stats/experiments/B_model.sig` | overwrites `stats/experiments/experiment_B.json` |
| `coverage.py` | `python src/coverage.py` | no network | overwrites `stats/coverage.csv`, `stats/coverage_summary.md` |
| `lineage.py` | `python src/lineage.py` | no network | overwrites `stats/lineage.csv`, `stats/lineage_summary.md` |
| `tamper_demo.py` | `python src/tamper_demo.py` | network, about 270 MB, `torch` | overwrites `stats/tamper_demo.csv`, `stats/tamper_demo.json`; `models/sst2/` (about 510 MB) |

### Verifying our signatures

Our signatures can be verified by anyone. The expected signer identity is
`202511757+Poupi9@users.noreply.github.com` (GitHub login). Give it on the command line, never read
it from the signature:

```bash
ID="202511757+Poupi9@users.noreply.github.com"
model_signing verify sigstore models/bert-base-uncased --signature stats/level1/model.sig \
    --identity "$ID" --identity_provider https://github.com/login/oauth
```

Expected output: `Verification succeeded` (exit code 0). With any other identity, verification fails.
On Windows PowerShell, write `$ID = "202511757+Poupi9@users.noreply.github.com"`, and the same command
on one line.

## 11.2 Rekor inclusion and consistency proofs

| Script | Command | Needs | Writes |
|---|---|---|---|
| `verify_rekor.py` | `python src/verify_rekor.py` | network (`rekor.sigstore.dev`); reads `stats/level1/model.sig` | overwrites `stats/rekor_runs.csv`, `stats/rekor_consistency.json` |
| `test_verify_rekor.py` | `python src/test_verify_rekor.py` | no network; reads `stats/level1/model.sig` and `stats/rekor_consistency.json` | nothing |

The last line must be `ALL CHECKS PASSED`.

## 11.3 Adoption of signing on the Hub

The method is in `reports/adoption_method.md`, the results in `reports/adoption_comparison.md`.
Start with a test run (`--limit`): it writes to separate `*_test` folders and never touches our results.

| Script | Command | Needs | Writes |
|---|---|---|---|
| `no_signature.py` | `python src/no_signature.py` | no network; reads committed files of `stats/adoption/` | nothing (prints the share of repositories with no signature) |
| `adoption_scan.py` (test) | `python src/adoption_scan.py all --limit 3000 --per-stratum 5` | network, Git, about 1 minute | `data/adoption_test/`, `stats/adoption_test/` |
| `adoption_stats.py` (test) | `python src/adoption_stats.py --test` | the test run above | `stats/adoption_test/` (marked partial) |
| `adoption_check.py` (test) | `python src/adoption_check.py --limit 20` | network; reads `stats/adoption/signature_candidates.csv` | `stats/adoption_test/signature_check*` |
| `adoption_scan.py` (full) | `python src/adoption_scan.py all` | network, Git, about 1.5 to 2 hours, about 270 MB in `data/` | `data/adoption/`; in `stats/adoption/`: **appends** to `run_info.json`, `failures.csv`, `commits.csv`, reuses an existing `sample.csv`, overwrites the summaries |
| `adoption_stats.py` (full) | `python src/adoption_stats.py` | the raw listing in `data/adoption/` (not in Git: run the full scan first) | overwrites `stats/adoption/dataset_stats.json`, `adoption_stats.json`, `adoption_intervals.png` |
| `adoption_check.py` (full) | `python src/adoption_check.py` | our committed `signature_check.csv` is complete, so every file is skipped and only the summaries are rewritten (under a second); from an empty file: network, about 50 minutes | **appends** to `stats/adoption/signature_check.csv` and `failures.csv`; overwrites `signature_check_repos.csv`, `signature_check_summary.json` |

The scan and check scripts can be interrupted and run again with the same command: they resume. Do
not commit the `*_test` folders.

### Dataset statistics

Snapshot of 3 December 2026. All files are in `stats/adoption/`.

| File | Content |
|---|---|
| `dataset_stats.json` | number of repositories, distribution by recent downloads and `pipeline_tag`, what is included and excluded, failures |
| `adoption_stats.json` | signature results per stratum |
| `commits.csv` | one line per sampled repository (commit signatures) |
| `signature_check.csv` | one line per checked signature-like file |
| `failures.csv` | what could not be read |

## What cannot be reproduced identically

- **Signing.** `model_signing sign` opens a browser to log in with an identity provider, and
  writes a new entry, with your identity, in Rekor, a public log that cannot be erased. A new
  signature therefore has another certificate, log index and identity. You do not need to sign:
  verify our existing signatures instead (see above).
- **The Hub changes.** Download counts change every day, repositories appear and disappear.
  Inventories are pinned by commit, so only `collected_at` and `downloads` change; a new adoption
  scan gives other numbers.
- **The Rekor log grows.** Tree sizes, proof lengths of the other entries and timings change at
  every run of `verify_rekor.py`.
- **Not in Git.** Model files (`models/`) and the raw listing of the adoption scan (`data/`, about
  270 MB) are not committed. The scripts download the model files again, but `adoption_stats.py`
  on the full data needs a full scan first.

## Comparing your results with ours

All results are written in `stats/`. After running a script, compare with the committed version:

```bash
git status
git diff --ignore-cr-at-eol stats/
```

Python writes CSV lines ending with `\r\n`: without `--ignore-cr-at-eol`, every line of a CSV file
looks changed on macOS and Linux. Expected differences: dates, download counts, the `torch` build,
and Rekor tree sizes and timings.

## Use of AI assistants

Every task done with an AI assistant is logged in `reports/ai_usage.md` (date, tool and model, files
written), and summarised in section 8 of `reports/report.md`.

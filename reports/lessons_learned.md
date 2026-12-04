# Problems we met and what we could have done better

Technical log of the project (subject 11), from 28 November 2026. Only problems we actually observed are listed.
The project is pure Python, so there were no compilation errors; the errors are installation, runtime, protocol and method errors.

Last updated: 4 December 2026.

## 1. Environment and installation

| Problem | Cause | What we did |
|---|---|---|
| `.venv` had no Python interpreter; `ModuleNotFoundError: huggingface_hub` | The virtual environment was broken after the project folder was moved | Recreated it with `python3.14 -m venv --clear .venv` and reinstalled `requirements.txt` |
| `SSL: CERTIFICATE_VERIFY_FAILED` on every HTTPS call, including signing | Python from python.org (macOS) had no root certificates configured | `SSL_CERT_FILE="$(.venv/bin/python -m certifi)"`. We never disabled certificate verification |
| `torch==2.14.1` could not be used on the second machine | No wheel for Python 3.15; the two machines had different Python versions (3.14 and 3.15) | Environment markers in `requirements.txt`: 2.14.1 before Python 3.15, 2.15.0 from 3.15 |
| The torch fix also edited the other machine's table in `notes/environment.md` and broke a table row | Manual edit of the wrong section | Restored during the merge review |

## 2. Signing with Sigstore

| Problem | Cause | What we did |
|---|---|---|
| `Internal Server Error: Authentication failed` when logging in with the school Microsoft account | The school tenant requires an administrator to approve the Sigstore application | Used a GitHub account instead |
| The signer identity is public | The Fulcio certificate and the Rekor log contain the identity (here the GitHub no-reply address, with the account name), permanently | Accepted. A dedicated signing account would have been better |
| The verification error is hard to read | `model_signing` 1.1.1 prints the two SHA-256 digests as raw Python byte strings | Compared the hashes ourselves |

## 3. Code

| Problem | What we did |
|---|---|
| The Merkle functions were compared with a reference RFC 6962 tree during development, but that test is not in the repository | To do: add it as a test |
| On Windows, `git clone` could open a credential pop-up or use saved logins, and read-only files could block the cleanup of temporary folders (`adoption_scan.py`) | Disabled prompts and credential helpers, ignored cleanup errors. The final version for Windows was not re-tested separately before the full run |

## 4. Collecting data on the Hugging Face Hub (11.3)

| Difficulty | What we did |
|---|---|
| The commits API does not say whether a commit is signed | Cloned the history only (`--filter=blob:none --no-checkout`) and read the `gpgsig` header |
| Every commit we first inspected was signed, but by the Hub itself | Separated platform signatures (committer `system`) from publisher signatures |
| The default order of the listing is "trending", which changes during a one-hour run | Sorted by creation date |
| Percentile strata did not work: in a pilot, the 90th percentile of downloads was 0 | Fixed thresholds (0, 1 to 999, 1,000 or more) |
| Anonymous API rate limit (about 500 requests per 5 minutes) | Pauses, retries, and resume after interruption |
| 22 of 900 sampled repositories could not be cloned: 19 asked for credentials (gated, private or removed) and 3 failed with `expected 'packfile'` | Logged in `stats/adoption/failures.csv` and excluded from the denominator. The cause of the 3 `packfile` errors was not investigated |
| 3,141 repositories have a file whose name looks like a signature, but a name is not a signature: only 178 have a `model.sig` and 69 a `.sigstore` or `.sigstore.json` file; many files are named `tensors.map.sig` | The method planned a manual check, which is not realistic at this size. An automated format check is planned (`adoption_check.py`, not written yet) |

## 5. Limits of our work (what we would do better)

- `inventory.py` detects signatures and file categories from the file **name** only.
- We signed only 5 of the 16 files of `bert-base-uncased`. The signature says nothing about the other files.
- `verify_rekor.py` does **not** check the Fulcio certificate chain, the signer identity, the DSSE signature, the model file hashes, `envelopeHash` or the signed entry timestamp.
- A consistency proof alone does not detect a log that shows different histories to different people; this needs witnesses or monitors, which we did not implement.
- A commit with a `gpgsig` header is not proof that the signature is valid: no key was fetched or verified.
- Experiment B shows that a model with a modified tokenizer can be signed and verified successfully. `tokenizer.json` then disagrees with `vocab.txt`, and the verifier does not check such consistency.
- The expected signer identity must be known from a trusted source. Reading it from the signature being verified would accept any signer.

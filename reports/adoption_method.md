# Adoption of signing on the Hugging Face Hub: method (11.3)

Written before the full run, so that the method cannot be adjusted to the results.
Items marked **(to verify)** are assumptions that the test run must confirm.

## 1. Question

How widely are (a) model signatures and (b) signed Git commits used on the Hugging Face Hub?

## 2. Population and snapshot

- **Population:** every public model repository returned by the Hub listing API
  (`https://huggingface.co/api/models`). Datasets, Spaces and private repositories are excluded.
- **Snapshot:** the listing starts at a time T (UTC), recorded in `stats/adoption/run_info.json`.
  The listing is sorted by creation date, newest first (`sort=createdAt&direction=-1`):
  a repository created after T is never reached, so the population is "public models
  existing at T and still public when their page is read".
  Reason for the sort: the default order is by trending score (seen in the `next` cursor on
  3 December 2026), which changes during a run of about one hour and can skip or repeat
  repositories. Creation date does not change.
- **Expected size:** about 3 million repositories (third-party count: 3,012,377 public models on
  22 August 2026). Used only as a sanity check of our own count.

## 3. Measure 1: model signatures (all repositories)

- **Data:** for each repository, its current commit hash, the file names in `siblings`,
  `downloads`, `pipeline_tag` and the gated status
  (`expand[]=siblings&expand[]=downloads&expand[]=pipeline_tag&expand[]=sha&expand[]=gated`,
  1000 repositories per page). The commit hash pins every repository of the snapshot.
- **Candidate:** a repository with at least one file named `model.sig` or ending with `.sig`,
  `.sigstore` or `.sigstore.json` (any folder, case-insensitive). Name only, no download.
- **Confirmed OMS signature (format check):** a candidate with at least one file that is a
  Sigstore bundle (JSON, `mediaType` starting with `application/vnd.dev.sigstore.bundle`) whose
  base64 `dsseEnvelope.payload` has `predicateType` `https://model_signing/signature/v1.0`, like
  our level 1 signature. **Changed after the full run:** this check was planned by hand, but with
  3,141 candidates it is automated by `src/adoption_check.py` (written on 4 December 2026, after the
  listing of 3 December). The rule above is unchanged; only who applies it changed. Its limits:
  - it checks the **format only**: no signature is verified, so an `oms` file may be invalid,
    expired or signed by anyone;
  - per repository, every `model.sig`, `.sigstore` and `.sigstore.json` file is checked, but at
    most 3 other `.sig` files; the number of files left unchecked is recorded per repository;
  - files over 1 MB, gated or deleted files are classed `unreachable` and logged, not guessed;
  - files are downloaded at the pinned commit, read only as bytes or JSON (never executed,
    unpickled or saved), and the classifier must first recognise our own level 1 signature.
  Results: `stats/adoption/signature_check.csv` (per file), `signature_check_repos.csv` (per
  repository) and `signature_check_summary.json`, which lists every `predicateType` found.
- **Completeness check of `siblings`:** for 20 repositories spread evenly over the listing, the
  set of file names from `siblings` is compared with the set from the full recursive file tree.
  If any differ, the measure is reported with that limit.
- **Result:** number of candidates, number of confirmed OMS signatures, out of N repositories.
  If zero are confirmed, we report the 95% upper bound 3/N (rule of three).

## 4. Measure 2: signed commits (stratified random sample)

- **Frame:** the listing of measure 1 (same snapshot).
- **What counts as signed:** a commit of the default branch (`HEAD`) whose raw object has a
  `gpgsig` or `gpgsig-sha256` header. This shows that a signature is **present, not that it is
  valid**: no key is fetched and no signature is verified.
- **Platform signatures, separated:** in a test on 3 December 2026, every commit of 10 sampled
  repositories carried a `gpgsig` header. In every repository we opened (two of the 10, plus
  bert-base-uncased), the committer was `system@huggingface.co` (or
  `system@users.noreply.huggingface.co` in 2024), and the signatures we inspected named the
  same issuer key ID, `6A528E38E0733467`, on a commit from 2026 and one from 2024. These are
  signatures added by the Hub when a commit is made through its website or API, not by the
  publisher. Each commit is therefore classified as:
  1. **unsigned**;
  2. **platform-signed**: signed, and the committer is `system` at huggingface.co;
  3. **publisher-signed**: signed, any other committer. Only this class answers the question.
     Each one is checked by hand (issuer key ID).
  The link between key `6A528E38E0733467` and Hugging Face is inferred, not verified
  cryptographically.
- **Per-repository indicators:** at least one publisher-signed commit (main indicator);
  latest commit signed (any class); number of commits.
- **Collection:** `git clone --filter=blob:none --no-checkout` with `GIT_LFS_SKIP_SMUDGE=1`
  (history only, no file content, no weights). Tested on the Hub on 3 December 2026: about 0.4 s
  and 196 KB per small repository.

### Sampling design

- **Strata** by the `downloads` field of the listing. This field counts a recent period, not all
  time (bert-base-uncased: 32,002,728 for `downloads`, 3,316,003,989 for `downloadsAllTime`);
  the period is probably 30 days **(to verify in the Hub documentation)**. Fixed thresholds:
  - **tail:** 0 downloads;
  - **middle:** 1 to 999;
  - **top:** 1,000 or more.

  Why fixed thresholds and not percentiles: in a pilot on the 3,000 newest repositories, the 90th
  percentile was 0, so a percentile cut put every zero in one stratum and left another empty.
  This pilot is declared here; the thresholds are not changed after the full listing.
- **Draw:** in each stratum, a simple random sample without replacement of 300 repositories
  (all of them if the stratum is smaller), seed 11, from the list sorted by repository id.
  The stratum sizes and the sample are saved before any clone.
- **Sample size, why 300:** for a proportion, the worst-case 95% margin of error is
  1.96 x sqrt(0.25 / 300) = about 5.7 points. If no publisher-signed repository is found, the
  95% upper bound is 3/300 = 1%. 900 clones take about 30 minutes, which fits one night.
  Jiang et al. 2023 found 0.21% of repositories with signed commits: at that rate we expect about
  one signed repository in 300, so this sample can bound the proportion, not estimate it precisely.
- **Estimates:** per stratum, the proportion with its 95% Wilson interval. For the whole
  population, the stratum proportions weighted by stratum size.
- **Failures** (gated, not found, timeout, empty repository) are logged with their reason in
  `stats/adoption/failures.csv`, excluded from the denominator, and counted per stratum.
  They are not replaced by new draws. Gated repositories cannot be cloned without credentials;
  their number is reported because they may differ from the others (often large organizations).

## 5. Comparison with Jiang et al. 2023

They report 132 of 63,182 repositories (0.21%) with GPG-signed commits. Differences: older data,
collected before OMS existed, commits not model signatures, and we do not know whether their count
includes signatures added by the platform. Compared with care, not as a trend.

## 6. Limits

1. A file name is not a signature: candidates are checked by hand, and signatures stored under
   other names (or outside the repository) are missed.
2. Presence of a commit signature is not validity, and a valid signature says nothing about the
   files' content (see 11.1).
3. Platform signatures are separated by the committer name, a convention of the Hub that we
   observed, not a documented guarantee.
4. Only the default branch is read in measure 2.
5. `downloads` is a recent window, so strata reflect recent popularity, not lifetime popularity.
6. Gated repositories show their file list without a token (checked on 3 December 2026 with
   meta-llama/Llama-3.2-1B-Instruct: 13 files), so measure 1 covers them; but they cannot be
   cloned without credentials, so measure 2 logs them as failures.
7. The Hub changes during the run (about one hour): repositories deleted or made private during
   the run are lost; this is reported as the difference between pages read and repositories kept.

## 7. Reproducibility

Every run writes its date, exact command, seed, and the versions of Python, requests,
huggingface_hub and git to `stats/adoption/run_info.json`. Raw listing in `data/adoption/`
(ignored by Git, about 270 MB compressed for 3 million repositories: 87 KB per page of 1000 in the test);
only small results in `stats/adoption/`.

# Signing on the Hugging Face Hub: our results and Jiang et al. 2023 (11.3)

Data: `stats/adoption/adoption_stats.json`, `dataset_stats.json`, `adoption_intervals.png`,
produced by `src/adoption_stats.py` from the scan of 3–4 December 2026 (listing from
23:05 to 23:59 UTC on 3 December) and from the format check of every candidate made by
`src/adoption_check.py` on 4 December (`signature_check.csv`, `signature_check_repos.csv`,
`signature_check_summary.json`). Method: `reports/adoption_method.md`. Results are complete
(not partial).

## The reference figure, checked against the paper

Jiang et al., *An Empirical Study of Pre-Trained Model Reuse in the Hugging Face Deep Learning
Model Registry*, arXiv:2303.02552 (v1, 5 March 2023), Section VIII, "GPG Commit Signing":
132 of 63,182 model repositories (0.21%) had signed commits, and only 2 verified organizations
had at least one repository with signed commits. Their dataset (HFTorrent) was collected in
August 2022, and their count relies on the "verified" tag that Hugging Face shows on commits
signed with a GPG key. The figures given in the task (132, 63,182, 0.21%) are correct. The
arXiv text does not name the venue; our roadmap says ICSE 2023, to be checked before citing it.

## Our results

- **Signed commits (stratified sample, 878 repositories cloned out of 900):** 4 repositories
  have at least one commit signed by the publisher (2 of 292 in the top stratum, 1 of 298 in
  the middle, 1 of 288 in the tail). Each one was checked by hand: their signatures use four
  different keys, none of them the Hub's key `6A528E38E0733467`. Weighted by stratum size, the
  estimate for the whole Hub is **0.34%** (approximate 95% bounds: 0.06% to 1.9%).
- **Commits signed by the Hub itself:** about 87% of repositories in every stratum (for example
  253 of 292 in the top stratum) have at least one commit signed by the platform key, with
  committer `system@huggingface.co`. These signatures are not the publisher's.
- **Signature files (census of 3,292,803 repositories):** 3,141 repositories (0.095%) have a
  signature-like file name. A name is not a signature: these are candidates, not signed models.
  The format check of their files gives:
  - **251 repositories with a confirmed OMS signature format (0.0076%):** at least one file is a
    Sigstore bundle whose DSSE payload has the predicateType
    `https://model_signing/signature/v1.0`. Only the format was checked: no signature was
    verified. Per stratum: 89 of 38,519 in the top stratum (0.23%), 157 of 1,831,245 in the
    middle (0.0086%) and 5 of 1,423,039 in the tail (0.00035%).
  - 62 repositories with another kind of Sigstore bundle (for example the signature of a single
    file, not OMS), 2,810 whose files are not Sigstore bundles at all (including all 2,535
    repositories of the account `Thireus`), and 18 unreachable (gated, or a file over 1 MB).
  - **Concentration:** the 251 repositories belong to 80 distinct accounts. The largest is
    `ibm-granite` with 87 (35%), then `rita-cohere` (23), `JuliaKreutzerCohere` (11),
    `stefanberger` (8) and `RedHatAI` (7): these five accounts hold 136 of the 251 (54%).
  - 139 of the 395 OMS files are not named `model.sig` (for example one signature per GGUF file),
    so a search for the default name alone would miss them.
  - At most 3 extra `.sig` files were checked per repository. The 1,021 files left out can only
    change the class of 29 repositories, so the true number is between 251 and 280.

## What can be concluded

1. Signing commits with one's own key is still rare: well under 2% of public model
   repositories (upper bound of our interval), with a point estimate of the same order as
   Jiang et al.
2. Counting `gpgsig` headers is misleading on today's Hub: most commits are signed by the
   platform, so a naive count would give about 87% instead of about 0.3%. A study of commit
   signing must separate the platform's signatures from the publisher's.
3. OMS signatures are used, but by very few publishers: 251 repositories (0.0076% of the Hub,
   0.23% of the most downloaded stratum) from 80 accounts, more than half of them from five
   accounts. Counting file names alone would overstate adoption more than twelvefold
   (3,141 candidates for 251 confirmed formats).

## What cannot be concluded

1. **No trend.** Jiang's 0.21% lies inside our interval. The populations differ (63,182
   repositories in 2022, 3.29 million in 2026), and so do the methods: they counted commits that
   Hugging Face marks as verified, while we count the presence of a signature header, without
   checking it. We also do not know whether platform signatures existed in 2022, or whether
   their count could include them.
2. **No validity.** We did not verify any signature, and a valid commit signature says nothing
   about whether the files are safe (see 11.1).
3. **No figure for valid OMS signatures.** The 251 repositories pass a format check only: no
   signature was verified, so some may be invalid or expired, and we did not check who signed
   them or why. Signatures stored under other names or outside the repository are missed.
4. **Coverage limits.** Only the default branch is read; 22 sampled repositories could not be
   cloned (19 gated, 3 git errors) and are left out of the denominators. Gated repositories often
   belong to large organizations, which may sign more often. Strata use recent downloads, not
   all-time downloads.
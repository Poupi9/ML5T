# Signing on the Hugging Face Hub: our results and Jiang et al. 2023 (11.3)

Data: `stats/adoption/adoption_stats.json`, `dataset_stats.json`, `adoption_intervals.png`,
produced by `src/adoption_stats.py` from the scan of 3–4 December 2026 (listing from
23:05 to 23:59 UTC on 3 December). Method: `reports/adoption_method.md`. Results are complete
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
- **Signature-like file names (census of 3,292,803 repositories):** 3,141 repositories (0.095%).
  2,535 of them (81%) belong to a single account (`Thireus`); only 178 repositories contain a
  file named exactly `model.sig`, the default OMS name (87 of them belong to `ibm-granite`).
  These are candidates: none has been checked yet.

## What can be concluded

1. Signing commits with one's own key is still rare: well under 2% of public model
   repositories (upper bound of our interval), with a point estimate of the same order as
   Jiang et al.
2. Counting `gpgsig` headers is misleading on today's Hub: most commits are signed by the
   platform, so a naive count would give about 87% instead of about 0.3%. A study of commit
   signing must separate the platform's signatures from the publisher's.
3. Model signature files exist but are concentrated: a few accounts publish almost all of them,
   so the share of repositories says little about how many publishers sign.

## What cannot be concluded

1. **No trend.** Jiang's 0.21% lies inside our interval. The populations differ (63,182
   repositories in 2022, 3.29 million in 2026), and so do the methods: they counted commits that
   Hugging Face marks as verified, while we count the presence of a signature header, without
   checking it. We also do not know whether platform signatures existed in 2022, or whether
   their count could include them.
2. **No validity.** We did not verify any signature, and a valid commit signature says nothing
   about whether the files are safe (see 11.1).
3. **No adoption figure for OMS.** A signature-like file name is not a verified OMS signature;
   the 3,141 candidates must be checked first (for example the file's media type), and
   signatures stored under other names or outside the repository are missed.
4. **Coverage limits.** Only the default branch is read; 22 sampled repositories could not be
   cloned (19 gated, 3 git errors) and are left out of the denominators. Gated repositories often
   belong to large organizations, which may sign more often. Strata use recent downloads, not
   all-time downloads.

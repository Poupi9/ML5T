# Scope (draft) — Subject 11: signing and transparency of machine-learning models

**What we establish.**
(1) What an OpenSSF Model Signing (OMS) signature really covers, and what stays outside the manifest (tokenizer, remotely loaded code, redundant formats, derived models), measured on a ladder of Hugging Face repositories pinned by commit hash.
(2) How much signatures are used on the Hub, using stratified random sampling with confidence intervals.
(3) A manual verification (without the official client) of an inclusion proof and a consistency proof of the Rekor transparency log.
(4) A verification protocol (with an explicit attacker model), compared with TUF and in-toto.

**What we exclude.**
No new signature scheme, no model training, no attack on the Sigstore/Rekor infrastructure or on Hugging Face (read-only use of the public API), and no analysis of the weights themselves (backdoors, pickle exploits).

**Working assumption.** Measurements are taken at a fixed snapshot date; Hub repositories can change or disappear afterwards.

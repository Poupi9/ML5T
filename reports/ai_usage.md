# AI usage log

One line per task: date, tool and model, files written by the AI.

- 2026-12-03 — Claude (claude.ai, model Claude Opus 5.5) — verified the 6 inventories of task 11.1 and notes/models.md by re-running src/inventory.py at the pinned commits (huggingface_hub 1.33.0) and checking each claim of models.md against the JSON files; no repository file written apart from this log.
- 2026-12-03 — Claude (claude.ai, model Claude Opus 5.5) — wrote reports/adoption_method.md (method of 11.3, before any code); tested an earlier adoption_scan.py with --limit 3000 to obtain the pilot facts cited in the method (platform-signed commits, downloads window, empty stratum).
- 2026-12-04 — Claude (claude.ai, model Claude Opus 5.5) — wrote src/adoption_scan.py, added data/ to .gitignore, updated reports/adoption_method.md (commit hash and gated status in the listing, gated file lists, data size); ran the test with --limit 3000 --per-stratum 5, including an interruption and resume.
- 2026-12-04 — Claude (claude.ai, model Claude Opus 5.5) — changed src/adoption_scan.py for Windows (no credential pop-up, no saved logins for clones, temporary-folder cleanup); re-ran the commits test on Linux (not tested on Windows).

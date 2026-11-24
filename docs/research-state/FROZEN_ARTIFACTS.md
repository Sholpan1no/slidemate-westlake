# Frozen artifacts and provenance inventory

This inventory describes local artifacts without copying them into the PR. `results/`, `output/`, and local `data/research/` inputs are ignored or private; their contents were not modified, rewritten, normalized, or deleted.

## Frozen bundles and result directories

| Path | Identifier/hash available at capture | State and provenance limitation |
|---|---|---|
| `results/frozen-five-lectures-v0.2/` | 22 files; `freeze-manifest.json` SHA-256 `8f05dc9d4aaf8debbdfd13c560bb2a2b9537d2b3be5022d73d2e6e9ec569662d` | Canonical bundle for available five-lecture candidates. No provider calls were made while preparing it; missing/invalid slots are retained; AB/BA orders are repeats, not independent samples. |
| `results/frozen-five-lectures-v0.2-corrected/` | 17 files; `freeze-manifest.json` SHA-256 `bca88041856ac6ff37f9e8e852eb016113c8d0c3d1917d0233a2068804bf4f80` | Corrected provenance projection; original acquisition identifier is retained in the local correction report. No provider calls were made. |
| `results/external-preference-secondary-gpt56-20261123-rerun/` | 15 files | Synthetic preflight/secondary rerun record; README says research inputs were not modified. Backend identity and comparative interpretation remain qualified. |
| `results/` | Local ignored result root containing generation, judging, mapping, baseline, and Chapter 7.3 trees | Includes private/provisional material and incomplete runs. It remains outside this PR. |

## Raw ledgers

- `results/notebooklm-five-lecture-transcription-20261122/question-evidence-ledger.jsonl`
- `results/notebooklm-five-lecture-transcription-20261122/history-before-ml-correction/question-evidence-ledger.jsonl`

These raw JSONL ledgers are preserved in place and were not staged. Their external-source and permission provenance is incomplete or qualified; they must not be treated as independently validated human evidence.

## Derived outputs

- `output/analysis-20261123/` (25 files): offline analysis, including `reproduction-check.json`; it does not call providers or rewrite source bundles/ledgers, but it depends on private inputs.
- `output/slidemate-progress-20261123/` (102 files): local progress/report output; its README states that raw provider responses, credentials, and source lecture payloads are excluded.
- `output/lab10-measured/` (9 files) and `output/lab10-report/` (11 files): unrelated local coursework outputs.

The entire `output/` root is now ignored and remains untracked. The entire `results/` root was already ignored. Local `data/research/` contains experiment inputs/templates, including local provider configuration paths; it remains outside the commit.

## Integrity and privacy boundary

Available hashes above are hashes of existing manifest files, not claims that every local artifact has an independently verified provenance chain. No frozen bundle, raw ledger, result, output, private lecture file, raw provider response, credential, or access-bearing URL is included in this checkpoint commit.

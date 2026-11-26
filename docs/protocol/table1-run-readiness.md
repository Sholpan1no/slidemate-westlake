# Table 1 execution preparation

The current user target is interpreted as **100 planned question slots per controlled system, across 20 lectures: five slots per lecture, one acquisition**. This is a new design relative to historical five-lecture × twelve and twenty-lecture × five-run × twelve configurations. It must be described explicitly in the manuscript. The full generation command is prepared but has not been launched.

## Frozen sources

`artifacts/table1-corpus-20261126/manifest.json` contains twenty distinct audited source PDFs, 800 physical pages, full extracted text and a rendered image for every page. Its source selection comes from `~/Documents/slidemate-private-corpus-milestone/source-audit.json`'s `recommended_imports`, including the current official versions where the source audit replaced an older file. Every PDF byte hash was verified before preparation. The image and deck hashes identify the actual prepared representation. No existing generated questions, instructor answers, or baseline outputs entered preparation.

`tools/prepare_table1_corpus.py` reproduces this source-only preparation in a new output directory. It requires the Python environment containing PyMuPDF; the current `python` conda environment has it. Source PDFs and generated page images remain local private artifacts. Per-source restrictions are retained in the manifest.

The runner supplies images to Curator and all selected context images to Questioner and Critic. It checks that every page image is present and hash-correct before inference and that the image cap covers the lecture. Historical synthetic one-image and 58-image probes show that the university `deepseek-flash` endpoint accepted and read visual input; this establishes transport capability, not perfect figure interpretation.

## Commands

Offline preflight of all twenty lectures (no API key or model calls):

```sh
python3 tools/run_table1_slidemate.py --corpus artifacts/table1-corpus-20261126/manifest.json
```

Independent probability development pilot, five slots:

```sh
python3 tools/research_execution.py python3 tools/run_table1_slidemate.py --corpus artifacts/table1-corpus-20261126/manifest.json --lecture mit-18-05-s22-lec02 --execute --output artifacts/pilot-probability-v5-01
```

Prepared full run, to use only after pilot review and protocol freeze:

```sh
python3 tools/research_execution.py python3 tools/run_table1_slidemate.py --corpus artifacts/table1-corpus-20261126/manifest.json --execute --output artifacts/table1-slidemate-100-r1
```

Every command uses the `pilot_slidemate_ten_v5.json` prompt/provider settings by default and records the effective five-slot policy. `--config` can specify a newly frozen configuration. A subset execution is explicitly marked as such and is not a complete twenty-lecture run. All failed or flagged slots and partial call histories remain in the denominator; no quality-based replacement sampling is performed. If Curator fails before allocation, the manifest retains five planned lecture slots and the source failure without manufacturing questions.

## Actual table estimands

The local manuscript at `~/Documents/overleaf-target-6ad1f29/tables/results.tex` defines:

| Column | Estimand |
|---|---|
| Sup., Con. | Percentage of reference-answer claims supported by or contradicting the lecture, respectively |
| Corr. | Percentage of questions with correct premises and reference answers |
| Ans. | Percentage of questions with sufficient information to be answered |
| Clar., Diag. | Mean expert ratings from 1–5 for clarity and potential to reveal a specific misconception |
| Goal, Bloom | Percentage of questions aligned with the requested goal and cognitive level |
| Cov. | Percentage of instructor-listed concepts covered by at least one correct, answerable question |
| NonRed. | Percentage of questions retained after semantic deduplication using a predefined rubric |

Own-words reasoning is an additional development check, not an extra column currently in that table. A binary per-question support checklist is not the claim-level Sup. estimand. Curator catalog coverage is not instructor-inventory Cov. A page-contact report is not substantive coverage. Missing reference inventories and expert rating anchors must be resolved before final table numbers; leave them unknown in development reports.

The Atlantic pilot's source inventory is provisional. In particular, pages 6–7 grouped by adjacency with the American Revolution actually show Atlantic slave-trade/triangular-trade material when inspected visually. Any corrected inventory needs a new version; historical pilot snapshots remain unchanged.

## Comparison and readiness

Use identical lecture revisions, images/text availability and per-lecture budget for Plain LLM, Bloom-CoT and SlideMate. Preserve method-specific agents and revision costs, but record them; do not secretly give only SlideMate better source material. The existing archived NotebookLM questions need a source/version and budget audit before inclusion in this new twenty-lecture experiment. Historical five-lecture results cannot simply be relabeled as the new baseline acquisition.

Development readiness should be judged on complete, independently reviewed samples from at least a textual and a quantitative domain, followed by fixed-input repeats. No repeated material error accepted by Critic (fabricated evidence, invalid counterexample, wrong calculation, unsupported boundary choice) should remain unexplained. Minor phrasing defects may remain, and failures must remain visible. Tests and prompt assertions do not establish semantic quality. Fixed-input repeats isolate downstream variation; they do not establish Curator or whole-system stability. Review the actual outputs rather than using `ok` counts as quality scores.

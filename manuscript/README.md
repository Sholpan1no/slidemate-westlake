# NAACL 2027 demonstration manuscript

Build from `manuscript/naacl2027` with `latexmk -pdf -halt-on-error main.tex`. This directory contains the files needed to build the manuscript. The canonical Overleaf project also contains unused author assets and historical draft fragments.

## Evidence used in the integration

| Manuscript claim | Frozen evidence | Scope |
| --- | --- | --- |
| Table 1 and the paired comparisons | `0472396:studies/judge_reliability/v1/checkpoint/`, evaluation code and freeze at `1a51417` | Hashes of prepared items, lectures, selected forms and four derived score products checked against the frozen files. All 20 lectures have valid observations in all four systems. |
| Grounded questions with maximum diagnostic score | First-substantive `scored.jsonl`, grouped by lecture and system | The canonical table mixed selections. Its 48.69% and 37.04% become 48.71% and 37.06% for NotebookLM and Plain LLM under the common selection. These descriptive percentages now appear in the appendix. |
| Matched full-task ablation (Table 3) | `1a51417:docs/evaluation/ablation_100_artifacts/item_scores.csv` | Recomputed each difference on common valid slot IDs. This is a full-task regeneration with its own grader. |
| Assessment, hints and Figure 3 | `f6673bd:experiments/assessor_tutor_2027/` | Replayed 26 recorded sessions offline and regenerated the committed score summary and review sheet byte-for-byte. Only the 24 fresh synthetic attempts enter the primary counts. |
| Cross-judge agreement | `0b69502:studies/judge_reliability/v1/checkpoint/` | Recomputed the unanimity, confusion counts and kappa from the committed matched item scores and checked the frozen evaluator source hashes. No instructor ratings were available. |
| Exploratory first-hint revision (RQ2 and appendix) | `c5ff0b6` frozen protocol and `5691ae4:experiments/tutor_hint_cycle/` | Replayed 41 recorded service traces and regenerated the summary byte-for-byte. The classroom default and all primary V1 results are unchanged. |
| Human validation | `0472396:studies/judge_reliability/v1/README.md` | The final results at `4520bac:studies/judge_reliability/v1/checkpoint/human-results.json` reproduce from the three hash-matched private returns using the pinned analysis script. A revised A return entered the analysis. The coordinator had received the identity mapping before final returns, and instructor access is unknown. |

The integration replaces the five-lecture limitations, student-study placeholders, an empty design-principles table reference, and unsupported Appendix C–D audit, seed-variance, coverage and learning claims. The 20-lecture question comparison uses v1 grading of question-only outputs. The run configuration turns off iterative Critic revisions and enables post-generation review. The application currently has no assigned software license. A reviewer-accessible system link and a screencast remain submission dependencies.

The evidence directory contains exact Git blobs from the pinned commits: the Table 1 checkpoint and paired contrasts, the 500 ablation statuses, and the V1 practice score summary. These compact artifacts accompany the GitHub manuscript branch independently of the evaluation branches. The private lecture decks, instructor packets and raw model transcripts are not part of the Overleaf project.

## Synchronization

Overleaf project `6ad1f29e0f2bc8e7666dd5bc` has its own Git history on `main`. Integration began from `b8f5074c32313bf39083b70507109b8a950d05b8`. The preceding integration used Overleaf revision `3ec813063c1d22c4c0e77b5a70eca945dfc2d46e`. All 21 build inputs match the GitHub manuscript subtree byte-for-byte. That revision compiled with six pages through conclusions and limitations and one appendix page. Earlier Git commits and browser edits are interleaved on this branch. The application's ZIP export targets a separate historical project and does not reconcile collaborator edits.

For subsequent edits, fetch and inspect both histories first. From the application repository root, set `previous` to the last GitHub manuscript commit synchronized with Overleaf, and `canonical` to its paired Overleaf revision. Run these commands in one shell. The patch contains only manuscript changes since the last synchronization.

```sh
app=$(git rev-parse --show-toplevel)
work=$(mktemp -d)
git clone --branch main https://git.overleaf.com/6ad1f29e0f2bc8e7666dd5bc "$work/overleaf"
git -C "$work/overleaf" diff "$canonical"..HEAD
git -C "$app/manuscript/naacl2027" diff --relative --binary "$previous"..HEAD -- . > "$work/manuscript.patch"
git -C "$work/overleaf" apply --check "$work/manuscript.patch" &&
  git -C "$work/overleaf" apply --index "$work/manuscript.patch"
git -C "$work/overleaf" diff --cached --stat
(cd "$work/overleaf" && latexmk -pdf -halt-on-error -outdir="$work/build" main.tex)
```

Inspect overlapping edits and the compiled paper before committing. Reconcile conflicts in the isolated clone and mirror any relevant collaborator changes back to GitHub. Fetch again before pushing. A non-fast-forward rejection requires another reconciliation and build.

```sh
git -C "$work/overleaf" commit -m "Integrate verified manuscript revisions"
git -C "$work/overleaf" fetch origin main &&
  git -C "$work/overleaf" merge-base --is-ancestor origin/main HEAD &&
  git -C "$work/overleaf" push origin HEAD:refs/heads/main
git -C "$work/overleaf" ls-remote origin refs/heads/main
```

The final Assessor/Tutor handoff is pinned at `a13efbe0a945409cf10c6f14df7bf2907754d753`. The corresponding Overleaf revision is `98d7f3a5afca4b3ca42268f98a1f6d31c251be72`. Its ACL fragment supplies the combined RQ2 table. Figure 3 uses the original V1 browser PNG (SHA-256 `53a6803f25ea6f3d968e5338295543a290909c1f504281df82bf1eb4625d172c`). The four recorded calls and six public views are in `experiments/assessor_tutor_2027/figure3/` at that commit.

The human evaluation incorporates collaborator revision `2b80303`, which simplified the automated table and removed subsection prefixes. The system-specific scored counts remain in Appendix A. The synchronized Overleaf revision is `2a10c33ceb411d2ca793f8e6ab3568fb061809fb`. That eight-page PDF contains six main pages. References span pages 7–8, and all appendices fit on page 8.

Figure 4 is native TikZ in `naacl2027/figures/instructor-diagnostic.tex`. Its values reproduce the positive counts and whole-lecture percentile intervals in `4520bac:studies/judge_reliability/v1/checkpoint/human-results.json`. The figure revision follows collaborator commit `1834802`; its Overleaf commit is `65329d1e6773f9d4e38dd592a97425807dd9f88c`. The nine-page build places Figure 4 and Section 4.2 on page 5, with six main pages and appendices on pages 8–9.

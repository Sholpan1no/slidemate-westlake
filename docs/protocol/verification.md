# Verification of confirmed issue #3 fixes

Implementation revision: `30e2a10ac9ec98cc54a2ec4c85aacfdab4fd1498`, on the existing PR #7 branch. The following delivery commit adds reviewer artifacts and strengthens saved-display-mapping and portable original-data-read regressions without changing implementation. Scientific choices remain [pending: Wenjia](pending-wenjia.md).

## Executed checks

- Focused pairing/judging/statistics/acceptance suites: **42 passed**.
- `python run.py test --suite unit`: **436 Python passed, 2 skipped; 14 Node passed**.
- `python run.py prompts --verify`: registered prompt hashes verified; old prompt bytes unchanged.
- `python run.py eval assessment_agreement --smoke`: **1 unit done, 0 failed**.
- `python run.py run --config experiments/configs/ci_mock.json --no-cache`: **4 units done, 0 failed**.
- `python -m compileall -q src tests`, `python -m pip check`, `npm run build`, unchanged tracked frontend assets, wheel build, `tools/check_release.py` and `git diff --check`: passed.
- Matching/statistics regression tests on original `e03049d`: **16 fail / 14 pass**; corrected source: **30 pass**. A saved-display-mapping resume regression using only the old public execute API fails old source with `ValueError not raised`, passes corrected source.

The acceptance suite executes the documented CLI freeze/analyze/human path, checks fixed-output human denominators, and reconstructs a copied bundle with original fixture reads, network and providers forbidden. Original synthetic arithmetic remains frozen7/valid6, W3/L1/T2, explicit1/disagreement1, score2/3, decisive3/4; shared5, agreement3/5, kappa7/17. Lecture-cluster pooling and full repeated-cluster multiplicity remain tested. These are fictional engineering results only.

## Independent review and manuscript

Non-author review of matching, judging, statistics/human and CLI/fixtures resolved material findings before delivery. The [acceptance map](../manuscript/issue-3/acceptance-map.md) links each confirmed fix to its regression and distinguishes implemented behavior from pending research policy.

The [manuscript patch](../manuscript/issue-3/manuscript.patch) is compiled against inspected Overleaf source `57ebaff80d6b1adadcb576c949673bfa06c34c33`; repository artifacts include its identity, sanitized build output and test/command map. Compilation: **17 pages**, no undefined references/citations or overfull boxes; 40 nonfatal underfull-box warnings. Relevant rendered pages inspected. **Synchronization remains pending; no Overleaf push or formal evaluation occurred.**

Exact-head GitHub CI must be checked on the pushed delivery SHA via the PR checks; the earlier commit's green results alone are not delivery evidence. Existing untracked strategy work is excluded. No private lecture/participant data, credentials, caches or compiled PDFs are included.

# Frozen protocol sync — 2026-11-20

Source branch: `origin/codex/eval-protocol-freeze` at `d9c59456bd062403e721f37263f497e6bb0bc2e1`.

Synchronized into this checkout:

- registered `judge-pairwise.v2.txt` and `judge-pairwise.v3.txt`;
- v3 prompt manifest registration;
- `tools/build_frozen_acceptance.py`;
- frozen acceptance, analysis, judging and fixture files;
- protocol contract, Wenjia pending decisions, verification and manuscript-sync notes;
- goal/evidence parsing in `evalset.py`;
- defensive judgment merge handling in `merge.py`.

Validation completed:

- prompt manifest verification passed;
- frozen acceptance fixture built;
- refreeze reproduced the fixture byte-for-byte;
- offline analysis and human reconstruction completed;
- 66 frozen/protocol tests passed;
- `git diff --check` passed;
- no provider calls or credentials were used.

The current local checkout remains dirty from pre-existing work. Existing differing files were backed up before the targeted sync at:
`/private/tmp/slidemate-frozen-backup-20261120`.

The v3 prompt hash is `a5b265df17b68973d1acc8a7b56eabdf1758f688e376a61e13888614be4e61a5`.

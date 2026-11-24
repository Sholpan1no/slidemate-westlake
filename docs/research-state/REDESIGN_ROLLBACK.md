# Rollback to the pre-redesign checkpoint

The checkpoint branch is `codex/freeze-research-state-before-learner-model-redesign`, based on commit `ab217256aab9f654ac3b843c7fde3f6e1c4eb5f5`. Its checkpoint commit adds only `docs/research-state/*` and the two local ignore rules recorded in `CURRENT_STATE.md`.

To inspect or restore the committed checkpoint after redesign work:

```sh
git fetch origin
git switch codex/freeze-research-state-before-learner-model-redesign
git rev-parse HEAD
git log --oneline --decorate -5
```

For a clean rollback target, create a new recovery branch at the checkpoint commit before changing files:

```sh
git switch -c codex/recover-pre-learner-model-state \
  codex/freeze-research-state-before-learner-model-redesign
```

The pre-checkpoint worktree contained uncommitted research edits listed in `UNCOMMITTED_FILES.md`; they were deliberately not included in the checkpoint commit. Preserve those files separately before any cleanup, and reapply only the intended WIP patch after checking provenance. Do not use `git reset --hard` or `git clean -fd` while those files are needed: those commands can destroy the uncommitted source, tests, scripts, private manuscript checkout, and local research inputs. Frozen bundles, raw ledgers, results, and outputs should be restored from their original local paths and verified against the hashes/identifiers in `FROZEN_ARTIFACTS.md`.

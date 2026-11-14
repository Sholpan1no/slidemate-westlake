# Engineering verification (2026-11-14)

Base: origin/main c9964e3. No applicable AGENTS.md in repository. Issue #3 has no comments; research reviewer confirmed as @jwj1342. Existing untracked docs/plans strategy preserved and excluded from this change.

Baseline system Python: 324 unittest checks, 2 failures/13 errors/2 skips, mostly undeclared-in-environment optional dependencies plus macOS path alias. Temporary environment with declared app/ingest/test dependencies and local HTTP binding enabled: final Python suite 417 passed, 2 skipped; experiments 156 passed. The pre-existing config assertion now resolves its expected path to match production's canonical path; no assertion removed. Deprecation warnings originate in PyMuPDF.

Other checks: registered prompt hashes verified; assessment_agreement smoke 1/1 units succeeded; ci_mock authoring 4/4 units succeeded; compileall passed; pip check passed; npm build passed without asset differences; wheel built; release boundary check passed; diff whitespace check passed. Release check repeated after staging to include additions.

Synthetic primary: frozen 7, valid 6, W3/L1/T2, explicit1/disagreement1, score2/3, decisive3/4, cluster percentile CI [.25,.875]. Shared valid5, agreement3/5, kappa7/17. Copied bundle reconstruction tested with provider execution forbidden.

Independent cross-review: matching by analysis agent; judging by matching agent; statistics/human interface by judging agent; root integration by matching agent; manuscript checklist by analysis and judging agents. Resolved findings: identity override, whitespace eligibility, raw-response/outcome linkage, resume preflight ordering, illegal retries, mixed execution settings, failure/missing separation, duplicate primary/independent overlap enforcement. No reported correctness finding remains open.

Limits: no paid experiment, real lecture inventory approval, human labels, measured research results, or manuscript edits. Overleaf retrieval failed; precise checklist in manuscript-sync.md is not a manuscript revision. Proposed research choices await Wenjia review. The legacy evaluation runner remains a compatibility path; only the explicit frozen runner is paper preference. No automatic migration of historical results or certification of unknown archive independence.

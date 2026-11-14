# Independent source cross-check

Checked on **2026-11-15, Asia/Shanghai**, by a research agent other than the
authors of B, C and D. The reviewer reopened a bounded sample of original
sources read-only. The coordinator records the findings here; no private file
or model API was accessed. This is not verification of the whole corpus,
deployment identity, statistical independence, or scientific suitability.

## B — publisher assertions

- **supported**, `vendor_claim`: Fable/Opus version guarantees in
  `B-publishers/candidates.yaml` match the publisher's distinction between newer
  dateless pinned IDs and earlier convenience aliases. The separate serving
  infrastructure caveat remains necessary.
  Source: https://platform.claude.com/docs/en/about-claude/models/model-ids-and-versions
  (opened 2026-11-15), dateless-ID and model-weights/serving-infrastructure sections.
- **supported**, `vendor_claim`: Astra's ID, exact context/output counts, and
  snapshot wording match the source. The snapshot section supplies the same
  dateless ID, not an invented date suffix. Listed rates and long-input conditions
  were also checked; no stronger immutable-serving claim is warranted.
  Source: https://developers.openai.com/api/docs/models/gpt-6-astra
  (opened 2026-11-15), specifications, pricing and snapshots sections.
- **supported**, `vendor_claim`: the current Alibaba catalog supplies
  `qwen4-max-preview` and the Token Plan restriction. This is not evidence of
  equivalence to C's older Qwen3.8 labels or of a fixed checkpoint.
  Sources: https://www.alibabacloud.com/help/en/model-studio/text-generation-model
  and https://www.alibabacloud.com/help/en/model-studio/models
  (both opened 2026-11-15), model-choice/catalog sections.

## C — evaluator observations

- **supported**, `external_evaluation`: Fable's displayed maximum-effort score
  and alternative-effort observations match the detail page; these remain
  settings of one version. The displayed index is identified as v5.0.1.
  Source: https://artificialanalysis.ai/models/claude-fable-5-2
  (opened 2026-11-15), summary, current index description, Further details/FAQ.
  **Clarification retained:** `result.version` describes the observed current
  displayed index version, not a proved historical execution/run version.
- **supported**, `external_evaluation`: nine evaluations and four equally
  weighted categories match the current methodology. General temperatures have
  a lab-recommendation exception and reasoning output limits are model-specific;
  neither supplies a per-model request transcript.
  Source: https://artificialanalysis.ai/methodology/intelligence-benchmarking
  (opened 2026-11-15), index definition, weights and general testing parameters.
- **supported**, `external_evaluation`: the sampled Carbon Text Arena result,
  displayed uncertainty, votes and preliminary flag match the page dated
  2026-11-11. The separate DeepSeek row carries a 20260910 label, preserving
  the mismatch with AA's 1017 label. No confidence level or cross-metric
  comparability is inferred.
  Source: https://arena.ai/leaderboard/chat/text
  (opened 2026-11-15), Overall text table, Carbon and DeepSeek rows.

## D — paper-reported roles and discrepancies

- **supported**, `paper_reported`: D01's backend/reviewer identities, later
  default and settings match the paper. The reviewer identified the later
  default specifically in Section 4.2; D01's source locator was expanded to
  include that section. No new snapshot identity was inferred.
  Source: https://aclanthology.org/2026.eacl-long.191.pdf
  (opened 2026-11-15), Sections 4.1–4.2, Figure 4, Appendix A/Table A.1.
- **supported** for the existence of unresolved discrepancies, `paper_reported`:
  D02's introduction and later experiment/appendix sections differ on model
  size/version wording. Keeping its partial identity status and unresolved
  Mistral typography is appropriate; the check supplies no corrected ID.
  Source: https://aclanthology.org/2025.argmining-1.30.pdf
  (opened 2026-11-15), introduction, Section 5.1, Appendix D.
- **supported**, `paper_reported`: D07's generation conditions, two averaged
  judges and sampling settings match the paper's implementation details.
  Current author-code defaults remain separate observations, not replacements
  for those paper-run claims.
  Source: https://arxiv.org/html/2511.11635
  (opened 2026-11-15), Section 4.2, Implementation Details.

The sample found no substantive factual contradiction requiring a correction.
It required one extraction-locator improvement and one index-version scope
clarification. All unsampled claims and unresolved source/run bindings retain
their original limitations. These results do not approve any model or judge.

# A — university evidence, first bounded pass

Inspection date for new public-source work: **2026-11-15 (Asia/Shanghai)**.
This stream reuses one unresolved campus offering and records two official
public sources. It does not establish any additional exact model version,
frontier standing, educational suitability, or access entitlement.

## Evidence A-C1 — reused private catalog claim

- Source: `C1-campus-catalog-crop`; `source_url: unknown`.
- `source_type: campus_catalog_claim`; `status: partial` for deployment identity.
- Original retrieval/inspection: **2026-11-14**; hash-associated reinspection:
  **2026-11-15**, both preserved from the existing pilot.
- SHA-256: `359cc96875cfc76f89f8f05655b8bb4cde82f149d3550bda0e6ad48bafe3014a`.
- Safe custodian description is retained in `candidates.yaml`; the screenshot,
  local location, credentials, and private endpoints are outside Git.
- Claim retained: the catalog row labels DeepSeek-V4.1-Flash, requested alias
  `deepseek-flash`, and V4.1-Flash-1017 in its version note. Text/image input,
  raw `1M` context notation, campus-network wording and protocol labels remain
  catalog claims. These are not observed responses or a verified deployment.
- Evaluation setting: unknown; no evaluation or endpoint probe performed.
- Inclusion: directly relevant campus lead already preserved with traceable
  private provenance. Reuse does not change its historical dates.

The copied schema-v2 collection contains only that one existing candidate.
It does not multiply a model for protocol formats, aliases, or endpoints.
`exact_model_id` and access remain unknown. The family-level source below is
kept outside the candidate record because it does not identify this offering.

## Evidence A-U1 — official center discovery route

- Source URL: https://facilities.westlake.edu.cn/bmjs/kypt.htm
- Retrieved: **2026-11-15**; `source_type: campus_catalog_claim`;
  `status: supported` for the limited claim below.
- Claim: the university facilities directory identifies the Westlake University
  Supercomputer Center and links to https://hpc.westlake.edu.cn/.
- Scope: institution/center identity and official link only; exact served model,
  current catalog contents, and user access are unknown.
- Evaluation setting: not applicable to a center-directory entry.
- Inclusion: provides an official route to investigate, without guessing a site.

## Evidence A-U2 — family-level deployment history

- Source URL: https://iscps.westlake.edu.cn/info/1133/2400.htm
- Retrieved: **2026-11-15**; `source_type: campus_catalog_claim`;
  `status: supported` for the limited source-reported claim below.
- Claim: the official physical-sciences-platform report dated **2026-04-22**
  describes OpenCode/campus-model training and mentions school-deployed GLM,
  MiniMax, and Gemma families.
- Scope: historical institutional use, **family-level only**. Exact checkpoints,
  model IDs, inference settings, and present availability are unknown. This is
  not popularity measurement, exact-version adoption, or independent evaluation.
- Evaluation setting: training-event report, no benchmark harness or outcome.
- Inclusion: corroborates institutional AI-service activity, while exposing the
  gap between broad deployment reports and reproducible version identity.

## Blockers and evidence boundaries

Fresh attempts to open the known HPC homepage and AI guide did not return
readable catalog content. The homepage direct-open was inaccessible to the web
tool; following U1's official link returned **502 Bad Gateway**. The known guide
https://hpc.westlake.edu.cn/document/science/soft/more/ai.html was inaccessible
to the tool. For these content claims, `retrieved_on: unknown`,
`source_type: unknown`, and `status: unknown`; attempt date is **2026-11-15**.
The URL was already cited in the repository adapter; it was not guessed.
The official equipment-listing lead at
https://share.westlake.edu.cn/genee/equipment/1156?cat=2879 also failed with
“Cache miss” and contributes no model facts. See the search log for chronology.

These failures do not prove that VPN/authentication is required or that the
service is offline. An authenticated/campus-network cause was not established.
Current catalog linkage to C1, version/update guarantee, quotas, prices,
material retention/training terms, and lecture-submission permission all remain
unknown. Publisher claims and evidence from other universities are not used to
fill these gaps. No institution staff were contacted.

## Contradictions, schema limits, and handoff

No direct source contradiction was found. The older family-level training
report cannot confirm or refute C1's version. Missing independent evidence is
not evidence of poor capability. The existing unknown integer context value
retains raw `1M` source wording in notes; no decimal/binary precision is invented.
Version policy and multiple-endpoint details remain unresolved, rather than
being forced into a stronger identity claim to pass validation.

Files: `candidates.yaml` (schema-v2 candidate collection), this evidence note,
and `search-log.md` (queries, attempts, reasons and stop boundary). No schema,
validator, shared file, or Git state was edited by this stream. Coordinator
performs validation, diff review, and commits.

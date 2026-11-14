# Candidate-format pilot

## Update: 2026-11-15 — traceable private provenance and university search

The active YAML is explicitly migrated to **schema version 2**. This update
changes provenance only; it does not redesign identity/deployments, pricing,
role settings, or make a selection. The original v1 findings and inspection
dates are preserved below as a historical record, not current validation output.
The publisher sources retain their 2026-11-14 retrieval dates and claims; this
update does not represent a fresh publisher-document inspection.

### Private evidence C1

The same user-supplied image was re-inspected and its actual file bytes hashed
on **2026-11-15 (Asia/Shanghai)**. Its original inspection date remains
`retrieved_on: 2026-11-14`. No screenshot, filename, local path, credential,
private endpoint, or private reference-to-location map is committed.

- `source_kind: private_artifact`
- `evidence_ref: C1-campus-catalog-crop`
- `source_type: campus_catalog_claim`
- `inspected_on: 2026-11-15`
- `sha256: 359cc96875cfc76f89f8f05655b8bb4cde82f149d3550bda0e6ad48bafe3014a`
- Custodian/locator: the research owner holds the original image supplied in
  this PR work session on 2026-11-14; request C1-campus-catalog-crop. It shows
  the HPC AI AGENT catalog table with DeepSeek-V4.1-Flash in its first row.
  Image capture date and original catalog URL remain unknown.

The four screenshot-derived fields now carry that explicit private locator,
rather than relying on an unknown URL alone. The digest identifies the bytes
inspected here; it does not authenticate the image, establish that the catalog
is current, or verify any deployment. The validator checks the declared metadata
and reference consistency. **It does not read private artifacts or verify their
contents/digests.** An authorized reviewer must obtain the file from its custodian
and compare its hash independently.

### Official university documentation investigated

- **U1 — [Westlake Office of Laboratories and Research Equipment: Research
  Facilities](https://facilities.westlake.edu.cn/bmjs/kypt.htm)**.
  `source_kind: public_http`; `retrieved_on: 2026-11-15`;
  `source_type: campus_catalog_claim`. This official page identifies the
  Westlake University Supercomputer Center and links to
  [its HPC homepage](https://hpc.westlake.edu.cn/). This establishes the official
  center/site discovery route, not the model offering or the origin of C1.
- **U2 — HPC homepage** at the U1 link. Inspection attempted 2026-11-15;
  `retrieved_on: unknown`; `source_type: unknown` for model/deployment claims.
  The web fetch failed with **502 Bad Gateway**. No current catalog content
  was obtained from this homepage.
- **U3 — [university AI guide](https://hpc.westlake.edu.cn/document/science/soft/more/ai.html)**.
  The exact URL was found in the repository's
  [university adapter source](../src/slidemate/app/llm/university.py), not guessed.
  Inspection attempted 2026-11-15; `retrieved_on: unknown`;
  `source_type: unknown` for its unobserved content. The web tool reported the
  URL inaccessible. A documentation-only GET first failed sandbox DNS, then
  outside the sandbox failed with curl exit **35**, `LibreSSL SSL_connect:
  SSL_ERROR_SYSCALL`, HTTP **000**. No page content was obtained. This does not
  establish whether campus networking, VPN, authentication, TLS configuration,
  or a service fault caused the failure. No credential or network setting was changed.

Searches included `site:westlake.edu.cn "deepseek-flash"`, Westlake HPC/AI
queries, and `site:hpc.westlake.edu.cn` searches for AI, deepseek, and GUIDE.
The facilities page was opened and its HPC link followed. Search results from
other universities, publisher pages, and third-party mirrors were not used as
evidence about Westlake's current deployment. Existing adapter comments are a
discovery lead, not a fresh inspection of university documentation. No inference,
API model listing, endpoint probe, staff contact, or paid call was made.

**What is established:** C1 is now traceable to a specific privately held file;
its alias/version/modality/context wording was inspected. U1 establishes an
official Westlake HPC discovery route. **What is not established:** a readable
current catalog linked to C1, canonical served revision, pinning/update policy,
current modalities or exact limits, account entitlement, VPN requirements,
quota/concurrency, campus price, retention/training policy, or permission to
submit lecture materials. Those facts remain unknown; publisher terms and
prices are not substituted. The actual live catalog URL or readable university
AI documentation, and appropriate authorized access if needed, remain blockers.

### Current validation and remaining gaps

The active v2 pilot passes normal and strict validation without
`--allow-examples`, including with `--as-of 2026-11-15`. A cutoff of 2026-11-14
now correctly rejects the four C1 private inspection dates, which are newer
than the original retrieval dates. Structural success establishes neither
factual correctness nor access.

```sh
python scripts/validate_candidates.py models/candidates.pilot.yaml --strict --format json
python scripts/validate_candidates.py models/candidates.pilot.yaml --as-of 2026-11-15 --strict --format json
```

Local checks on 2026-11-15 (`source_type: measured_locally`): 142 focused
validator tests passed. The repository unit suite passed with 536 Python tests,
2 skips, 9 passing subtests, and 14 Node tests. Example and pilot validation,
dependency checks, compilation, frontend build with unchanged generated assets,
prompt verification, mock smoke runs, wheel build and release-boundary checks
also passed. None of these checks reads or authenticates C1's private contents.

The historical gap 1 below is addressed by the v2 private-artifact contract;
the university documentation/access blocker remains. Gaps concerning
identity/deployments, typed limits/pricing, multiple sources/assessments, and
role-specific settings remain deferred. No new identity, pricing, or role
structure is introduced here. The research criteria draft remains untouched.

## Original pilot: 2026-11-14 (schema version 1)

Collected on **2026-11-14** against schema version 1 and validator commit
`713e53737b1978fdbc1189f92c29578539b68633` on PR #8. This is a format exercise,
not a shortlist, readiness approval, frontier assessment, or model selection.
The YAML contains exactly two `candidate` records, with no EXAMPLE records:

- `campus-deepseek-flash`: the offering in the supplied campus catalog image.
- `publisher-mistral-small-2603`: the publisher-documented Mistral Small 4 offering.

No proposed roles are assigned. No account checks, model calls, endpoint probes,
or paid requests were performed. Credentials, private endpoint addresses, the
campus image, its local path, and lecture files are not included.

## Sources and provenance

The following sources were opened before their facts were entered. Retrieval
dates describe this inspection, not source publication or screenshot capture.
Source IDs below are report references; v1 has no source-reference field.

- **C1 — user-supplied campus catalog image.** `source_url: unknown`;
  `retrieved_on: 2026-11-14`; `source_type: campus_catalog_claim`.
  The crop labels DeepSeek-V4.1-Flash, requested name `deepseek-flash`, a
  V4.1-Flash-1017 version note, text/image input, and `Context: 1M`. It also
  lists OpenAI and Claude API formats and indicates campus-network service.
  Those protocol labels do not establish publisher identity. The institution's
  identity, original catalog URL, and image capture date are unknown from the
  supplied crop. The original live catalog remains a **source-verification
  blocker**. This is observed catalog text, not verified deployment access,
  served revision, immutable snapshot, or entitlement. The image stays outside Git.
- **M1 — [publisher model page](https://docs.mistral.ai/models/mistral-small-4-0-26-03).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Supplies the API ID, version/GA label, release date, API surfaces, and the raw
  `256k` context notation. No precise token expansion or output limit is inferred.
- **M2 — [publisher announcement](https://mistral.ai/news/mistral-small-4/).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Supplies family, input modalities, weight-license claim, and separate
  latency-optimized and throughput-optimized performance statements. These are
  publisher reports, not independently reproduced evaluations. The YAML retains
  both settings and the reported measurements; no ranking is derived.
- **M3 — [reasoning documentation](https://docs.mistral.ai/inference/conversations/reasoning).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Supports `reasoning_effort=none` and `reasoning_effort=high` for this API ID.
  These are supported API configurations, not evidence that either setting was
  used in M2's performance measurements. The YAML keeps them as separate source
  items with that distinction explicit; neither is selected for our experiment.
- **M4 — [model lifecycle policy](https://docs.mistral.ai/inference/model-lifecycle).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Supplies the general GA update/support policy. Applying it requires M1's GA
  label; this is not evidence of our actual served checkpoint or deterministic
  outputs. The field retains both source references, with M1 in notes.
- **M5 — [API pricing](https://docs.mistral.ai/inference/pricing).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Supplies input, cached-input, and output list rates and billing units. They
  are retained as a string in v1. `pricing_date` is the observation/as-of date;
  a separate rate-effective publication date is unknown. No campus rate or
  account-specific eligibility is inferred from this page.
- **M6 — [regional inference](https://docs.mistral.ai/inference/regional-inference).**
  `retrieved_on: 2026-11-14`; `source_type: vendor_claim`.
  Documents global, EU, and US hosts and a 1.1-times standard-price regional
  surcharge. It explicitly says model availability varies by region. Regional
  availability of this particular ID is **unknown** without further evidence;
  no region-specific model configuration is asserted in the YAML and no models
  listing request was made. M1's documented API surfaces remain in one record.

The working criteria `docs/research/model-selection.md` were read locally; they
remain an existing untracked user draft and are not published by this commit.
No outside source is relabeled as `external_evaluation` or `measured_locally`.
Missing access, terms, popularity, frontier, and judge-fit evidence remain unknown.
The collection is deliberately bounded; these unknowns do not assert that no
such evidence exists elsewhere.

## Validation results

Local verification on 2026-11-14, `source_type: measured_locally`. Owning source:
[validator at the tested commit](https://github.com/Sholpan1no/slidemate-westlake/blob/713e53737b1978fdbc1189f92c29578539b68633/scripts/validate_candidates.py),
with the [schema](https://github.com/Sholpan1no/slidemate-westlake/blob/713e53737b1978fdbc1189f92c29578539b68633/models/candidates.schema.yaml).
Both were inspected from the checkout. Commands run from the repository root:

```sh
python scripts/validate_candidates.py models/candidates.pilot.yaml --format json
python scripts/validate_candidates.py models/candidates.pilot.yaml --as-of 2026-11-14 --format json
```

Neither command uses `--allow-examples`. Both return **exit code 1**, with three
`schema.pattern` errors for `campus-deepseek-flash`, at these JSON Pointers:

- `/candidates/0/modalities/source_url`
- `/candidates/0/serving_route/source_url`
- `/candidates/0/snapshot_or_alias_note/source_url`

Each contains `unknown` because C1 has no known HTTP(S) source URL. The schema
requires HTTP(S) URLs for known claims. The claims were neither deleted nor
replaced with unknown to force a pass; no publisher URL was substituted for the
campus source. A fabricated URL would conceal the actual provenance gap.

The validator returns early on schema errors, so the full-file result does not
establish that Python identity/URL/cutoff checks ran. Separate in-memory calls
to `validate_candidates`, one record at a time with `as_of=date(2026, 11, 14)`
and default EXAMPLE rejection, returned three errors/no warnings for the campus
record and zero errors/zero warnings for the publisher record. No additional
candidate files were written for those checks. Input bytes were unchanged.
Passing the publisher record establishes structural acceptability only, not
factual correctness, access, integration, or suitability.

Regression verification: `python -m pytest tests/models -q` returned 100 passed.
`git diff --check` and `python tools/check_release.py` also passed. These are
local checks on the same retrieval date, not model capability measurements.

## Format gaps and concrete corrections

1. **Preserve non-public provenance without inventing a URL.** C1 is a real,
   opened source that cannot meet v1's HTTP(S)-only rule. Add an explicit source
   locator kind and a stable private evidence reference, with optional public
   URL, retrieval date, source type, and verification notes. Keep the private
   evidence itself outside Git. Continue flagging incomplete provenance; a
   private reference must not automatically certify the claim. Obtain the live
   catalog URL and operator identity/version information before treating the
   campus deployment as verified. This is both a source blocker and a contract gap.
2. **Separate requested alias, documented version, and verified identity from
   serving routes.** C1 supplies an alias and version label but no observed
   response identity. Accordingly, `exact_model_id` stays unknown and the
   catalog wording is preserved in `snapshot_or_alias_note`. M1 supplies an
   API ID with several API surfaces, while M6 supplies conditional regional
   routes. Add deployment entries and explicit identity-resolution evidence
   under one model; scope duplicate checks to canonical identity rather than
   forcing duplicate model records for routes. Neither a protocol name nor a
   dated label establishes an immutable served revision. Precision, checkpoint,
   tokenizer/template revision, and open-weight serving stack remain unknown.
3. **Type limits and rates while preserving raw source precision.** C1's `1M`
   and M1's `256k` are retained in sourced notes, with `context_limit.claim`
   unknown because v1 requires an exact integer. Add raw notation/unit plus an
   optional justified exact value, and separate context/input/output limits.
   M5's three billing components need typed amounts, currency, units, route/tier,
   and separate observed-as-of versus effective dates. M6's conditional surcharge
   cannot safely become an unconditional model price. Missing rate components
   or deployment conditions must propagate as unknown in later budget calculations.
4. **Support multiple sources and separate assessments/settings.** Criterion
   arrays already preserve multiple items, and each item can retain a different
   source-reported `evaluation_setting`. Scalar fields allow only one source URL:
   M4 plus M1 currently require a secondary URL in prose. Add traceable evidence
   references for factual fields and a distinct overall criterion assessment.
   A true API-feature claim or publisher measurement must not automatically mark
   generation fit or frontier standing supported. Keep proposed role settings
   separate from source-reported test settings and supported parameter values.
   In particular, do not infer M2's reasoning effort from M3 or create an extra
   model for either effort value. Hardware/precision, prompts, sampling, and
   inference budgets for those reported performance results remain unknown.

These are proposed corrections only. The pilot does not change schema version,
validator behavior, CI, or the underlying research criteria. Before broader
collection, the criteria should also be versioned through a separately reviewed
documentation change so assessments can cite a fixed revision.

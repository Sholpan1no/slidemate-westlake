# Candidate-format pilot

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

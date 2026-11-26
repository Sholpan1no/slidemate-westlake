# Formal authoring round 1: execution contract

This contract concerns the current **five-lecture** formal request in the main repository, `~/Documents/slidemate-westlake`. It supersedes the earlier proposed twenty-lecture round. Run the five lectures sequentially, with a budget of twelve question slots each. Only round 1 is authorized here; later repeats require separate executions. The existing sixty manually corrected pilot questions remain separate.

## Frozen input and model setup

Use the five source PDFs selected by the caller, matched to the declared baseline source hashes. Do not read baseline questions, instructor/reference concepts, held-out answers, prior pilot selections, or previous evaluation decisions into generation. Freeze the source-byte hash, physical page count, extracted page text, page-image hashes and final prepared-input revision before model generation. A hash of PDF bytes alone does not identify later-added transcriptions or image preprocessing.

The requested exact model alias `DeepSeek-V4.1-Flash` was unavailable in the live campus probe. The user explicitly authorized the amendment to `deepseek-flash`; retain both requested identity and the amendment, plus every returned model identifier. An accepted alias does not establish an independently verified checkpoint identity.

The caller's execution manifest is authoritative for the precise configuration: temperature `0.7`, seed omitted entirely (including no JSON null), non-thinking REST control `reasoning_effort: none`, output ceiling 12,000 tokens, provider JSON mode disabled while existing structured prompts remain unchanged, and the original main-repository agent prompt hashes. Do not import the newer worktree prompt overrides or web profile. Preserve the original authoring defaults of three bounded Critic revision rounds and one extra schema attempt. Transport retries remain separately declared (five total attempts in the caller's frozen transport policy). No manual repair-feedback prompt extension is introduced by the budget wrapper.

Do not alter prompts, inputs, selection rules or decoding after the first formal call. If a scientific fix becomes necessary, preserve the incomplete acquisition and start a separately named amended acquisition. Do not overwrite the first attempt.

## Prove visual input, not just image storage

The earlier app profile was text-only and its source adapter did not attach page images. The original main Curator also ignored the image policy. Merely loading an image-capable provider or retaining WebP files does not repair either omission.

Formal input must attach the actual intended page images to the Curator, and each concept's introductory and evidence-page images to Questioner and Critic. Record physical page-to-image-hash mappings and request image hashes/counts. Set an adequate explicit image budget and reject silent truncation. Verify that meaningful visual-only pages, diagrams and formulas are represented in the transmitted input, including text-bearing pages with essential figures. A synthetic live vision challenge and a 58-image payload probe verify transport support and count handling, not correct interpretation of every lecture figure.

If any essential visual content cannot reach the model reliably, restore it in a source-grounded, verified transcription whose provenance contributes to the prepared-input revision, or declare an explicit excluded scope before formal execution. Do not report whole-lecture coverage while silently discarding essential figures. Retain original physical page numbers; do not use printed slide labels as array indices.

Exact quotation validation remains a literal text check. Images can support visual interpretation, but a validated quotation does not independently prove that an interpreted diagram, formula or reference answer is correct. Preserve that distinction in later evaluation.

## Fixed budget around the actual agents

The isolated extension is `slidemate.core.pipelines.budgeted.author_budgeted`. It reuses the existing `build_catalog` and `author_unit` implementations, hence the actual Curator → Questioner ↔ Critic sequence. The original `author_deck` and its defaults are unchanged.

The Curator sees the full prepared lecture and returns its natural catalog under the existing maximum of twelve concepts. Do not force exactly four concepts or supply a prewritten catalog. A one-concept catalog is a coverage failure and stops before Questioner; more concepts than available slots cannot be silently discarded.

Before the first Questioner call, allocate exactly twelve slots:

1. Give every natural Curator concept one slot.
2. Order concepts for additional slots by descending count of introductory/evidence context pages, then descending context text length, breaking ties by introductory physical page and concept identifier.
3. Assign remaining slots in round-robin order through that source-support priority list. These quantities are transparent allocation proxies, not quality scores, not a semantic coverage metric, and not proportional sampling weights.
4. Cycle through the existing question kinds across slots, avoiding a repeated kind for a concept until its available kinds have been used. Record per-unit Bloom offsets and effective policy hashes alongside the original policy hash.

The runner must durably write the full slot allocation through `on_allocation` before any Questioner call. Allocation includes slot ID, concept ID, kind, deterministic task ID, source context pages, unit assignments, base policy hash, effective unit policy hashes and its own digest. A failed allocation write aborts before question generation. Slot allocation never inspects generated answers, Critic decisions or evaluation quality.

This allocates questions across all natural concepts instead of one selected concept. It does not prove that the Curator captured every substantive lecture section. Preserve the full source-derived catalog and report its page/topic coverage and omissions. A source-only coverage audit may flag a gap; it may not replace concepts using reference answers or retrospectively choose better questions. Joint or synthesis questions are allowed only within the existing agent kinds and supplied source context.

## Preserve originals, internal revisions and missingness

The denominator is sixty declared slots (five × twelve), not an assumed sixty successful, correct or Critic-accepted questions. Persist one terminal record per planned slot. Report separately: output present, schema-valid, Critic accepted, Critic flagged, invalid, provider error and coverage failure. No replacement sampling or repeated runs until the success count reaches sixty is permitted.

Record each provider attempt at the transport boundary before parsing. Save original generated answer text privately, including truncated outputs, plus response finish reason and usage when supplied. Successful provider text must be recorded before JSON validation, and the first Questioner draft must survive later bounded Critic revisions. Ordinary `RecordingProvider(store_text=True)` captures successful text before JSON parsing, but cannot by itself retain a response rejected earlier inside `OpenAICompatProvider._parse` for truncation; the formal transport recorder must address that case. Do not retain or expose credentials, authorization headers, or raw hidden reasoning. Record presence/length or usage of hidden reasoning only when needed for transport diagnostics.

Retain initial prompts/request payloads or content-addressed references, prompt hashes, full effective decoding/control parameters, image hashes, source/prepared revisions, timestamp, latency, usage (null if unknown), transport/schema retry counts, Critic decisions and internal revision sequence. Do not label unknown usage as zero. Disable answer caching for formal independent acquisitions. A concept-unit exception retains its slot failures and raw partial call records; it does not trigger fresh questions or erase successful outputs from other units.

Keep raw first drafts, final pipeline outcomes and any later human/manual corrections in distinct artifacts. Nothing from the formal acquisition overwrites the pilot banks, frozen historical evidence, or application publication state. This round generates banks; it is not a learning-effect study or a completed baseline comparison.

## Repeats and final checks

The current request omits seed. Retain a separate acquisition/run identity and repeat index, not a fabricated seed. Fresh calls without cache are necessary for later repeats; a new filename or reused response is not a new acquisition. Five planned repeats are not five completed repeats. The earlier generic experiment runner's `config.seed + repeat` schedule exists in the codebase but is deliberately not applied to this seed-omitted request.

Before execution, verify the exact five inputs, current prompt/source hashes, visual transport, slot allocation callback, recording of truncation/errors, secret-free manifests and sequential lecture execution. After execution, reconstruct slot counts and source revisions from ledgers; verify no hidden replacement sampling, no reference-concept input, and no manual edits in the raw acquisition. Report the sixty-slot success/failure breakdown and actual coverage limits before drawing evaluation conclusions.

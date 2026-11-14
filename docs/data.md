# Data formats

Everything an experiment reads lives under `data/` (git-ignored) or in `tests/fixtures/` (examples).

## Lecture directory `data/lectures/<id>/`

| File | Produced by | Contents |
|---|---|---|
| `deck.json` | `slidemate ingest` | `{id, revision, title, language, source, slides:[{page, title, text, notes, transcript, image:{sha256, mime, width, height, path}, thumbnail}]}`; image paths are relative to the directory |
| `pages/NNN.webp`, `thumbs/NNN.webp` | `slidemate ingest` (PDF) | page renders; omitted with `--no-render` or for HTML decks |
| `instructor.json` | the instructor | see below |
| `bank.json` | an instructor-reviewed bank exported from an authoring run (`Bank` via `to_dict`) | used when a config sets `"bank": "reviewed"` |
| `archive/notebooklm.jsonl` | manual export of NotebookLM's quiz, with access dates | `{"question", "reference_answer" or "explanation", "options":[{"id","text","correct"}]?, "concept_id"?, "accessed_at"}` per line |
| `archive/autoslides.jsonl` | the Auto-Slides pipeline run on the lecture | `{"page", "title", "text"}` per line |
| `annotations.jsonl` | human annotators | see below |

`slidemate ingest lecture.pdf --out data/lectures --language en --notes notes.json --transcript lecture.srt --slide-times times.csv` (notes and transcripts are optional; transcripts may be SRT/VTT/timestamped text with slide change times, or a JSON `{page: text}`).

### `instructor.json`

```json
{"concepts": [{"id": "proj", "title": "Orthogonal projection", "definition": "...", "keywords": ["projection"]}],
 "misconceptions": [{"id": "m1", "statement": "Projection reverses the perpendicular direction.", "concept_id": "proj"}],
 "held_out": [{"id": "h1", "concept_id": "proj", "kind": "retention", "question": "...", "reference_answer": "..."},
              {"id": "h2", "concept_id": "proj", "kind": "transfer", "question": "...", "reference_answer": "..."}]}
```

`keywords` give the exact-match lower bound for coverage; `misconceptions` anchor detection (legacy simulation can also use them; excluded from the paper); `held_out` items never appear in practice. For two-tier items put the options in the question text and the justification criteria in `reference_answer`.

### `annotations.jsonl` (judge calibration)

One line per annotated item: `{"id", "metric": "bloom" | "concept" | "rating" | "claim", "task": {question, reference_answer, options?} or "text", "adjudicated": <label>, "annotator_a"?: ..., "annotator_b"?: ...}`. The `judge_calibration` pipeline re-judges each item and `judge.calibration` computes κ / κ_w / α against `adjudicated`.

## `assessment.jsonl` (assessed free-text answers)

Consent-gated rows validated by `slidemate dataset validate`: `id, concept_id, question, answer, language (en|zh), kind (explain|apply|counterexample|recall), source {deck_id, revision, page, quote}, labels {annotator_a, annotator_b, adjudicated ∈ understood|partial|misunderstood; model may be uncertain}, provenance {synthetic; consent, deidentified, ethics_reference for human data}`. Used by `practice_calibration` (the Assessor re-scores every answer) and `assessment_agreement`.

## Run outputs `results/<experiment>/<run id>/`

`manifest.<shard>.json`, `items.<shard>.jsonl`, `calls.<shard>.jsonl`, `units.<shard>.jsonl`, `log.<shard>.txt` per shard; `manifest.json`, `items.jsonl`, `calls.jsonl`, `metrics.json`, `config.resolved.json`, `report.md` after `slidemate merge` (automatic for unsharded runs). Row shapes are in `src/slidemate/experiments/schemas.py`.

Legacy compatibility preference annotations (not the paper protocol) use `metric: "preference"`, canonical `task_a` (SlideMate), `task_b` (baseline), and `adjudicated: "a" | "b" | "tie" | null`; see [the complete calibration protocol](experiments.md#preference-calibration).

## Issue #3 frozen preference path (draft)

Paper preference uses `tools/frozen_preference.py` and the versioned
[protocol contract](protocol/contract-v1.md). Legacy `judge`/calibration paths
are retained for compatibility and are not paper preference evidence.
Freeze before labels; archive the bundle and independent order JSONL together.
See [offline reproduction](protocol/reproduction.md) and
[manuscript dependency](protocol/manuscript-sync.md). No formal run before
research review and an agreed resource cap.

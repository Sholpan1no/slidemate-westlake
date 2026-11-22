# Five-lecture question acquisition completed

The current machine-readable status is `five-lecture-acquisition-status-20261123.json`.
This completes acquisition and agent mapping review; it does not complete comparative
judging or establish qualified human approval. Source material, questions and captures
remain private in the source checkout's `results/completion-20261122/`.

## Final acquisition counts

- SlideMate: 60 questions across five lectures.
- Plain LLM: 60 questions across five lectures.
- Bloom-CoT: 60 questions across five lectures.
- Auto-Slides + prompt: 60 questions, 12 per lecture across all five lectures.
- NotebookLM: 75 captured/imported questions, 15 per lecture. Of these, 67 have
  saved product references and eight retain missing references.

The complete acquisition pool contains 315 distinct candidate identities; this is
not a count of matched or retained evaluation questions. The private combined
candidate index records every source artifact and its SHA-256.

The researcher completed the prepared Auto-Slides continuation for chemistry,
neural networks and Atlantic history. All three native pipelines and question
adapters completed with 12 questions each. New runs recorded clean, published
commit `67d7ce9b3e48ae45aa4de731ea21b37364612222`. The recorded source-file hashes
for all six native/authoring manifests match that exact Git tree. Candidate hashes,
source lecture revisions, final TEX hashes and question archive hashes were checked.
The earlier connection failure and interrupted extraction artifacts remain intact.

## Mapping and remaining evidence limits

All 135 external questions have explicit agent-reviewed mapping records:
48 matched, 43 ambiguous and 44 outside the frozen goals. One matched question
has no product reference, leaving 47 structurally complete matches before the
existing retention cap and at most 46 after applying the cap of two per system/goal.
No quality filtering or correction of generated answer content was performed.
These are agent reviews, not independent human subject-matter approval. The
original frozen judging bundle and raw judge ledgers were not replaced.

The 180 controlled-system questions retain the disclosed seven additional recovery
candidates beyond the original generation budget. Historical full source trees
cannot be retrospectively certified; the original questions are retained with this
limitation as requested. NotebookLM capture/import hashes establish saved evidence,
not its private generator code or the exact uploaded PDF bytes. User-entered text
without a saved product reference was not promoted to an answer key.

The private `external-mapping-v2/`, `provenance-audit-v2.json`,
`autoslides-final-validation.json`, and `all-system-candidate-index.json` record the
completed acquisition and review. Earlier v1 artifacts remain historical snapshots.
The prepared resume command has now been executed and must not be blindly repeated.

## Validation

Eleven targeted standard-library unit tests previously passed for provenance guards,
evidence-bound import and mapping preservation; no source changes followed those
checks. No dependencies were installed, and the existing pytest suites were not
run because pytest was unavailable. The completed extraction checks covered 123
output files; final acquisition checks covered all 315 candidate content hashes,
three new TEX outputs, three question archives and six exact-source manifests.

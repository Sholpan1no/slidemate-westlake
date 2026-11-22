# Five-lecture acquisition: verified partial completion

The machine-readable status is `five-lecture-acquisition-status-20261123.json`.
All source material and captures remain private in the source checkout's
`results/completion-20261122/`; this directory is not part of the public repository.

## Completed

- Preserved the 180 controlled-system candidates (60 per system), including the
  disclosed seven additional recovery candidates. The original frozen bundle's
  SHA-256 still matches its previously published snapshot.
- Visually reviewed and imported all 75 NotebookLM questions. Capture and OCR
  hashes bind each review to its saved evidence. Eight questions have no saved
  product reference; their user-entered answers were not promoted to references.
  Product-confirmed cloze completions are explicitly distinguished from example
  correct answers and product-marked multiple-choice options.
- Reviewed goal mappings for all 99 available external candidates. There are
  37 matched, 30 ambiguous and 32 unmapped records. One matched question lacks
  a product reference, leaving 36 structurally complete matches before retention
  and at most 35 after the existing cap of two per system/goal. These are agent
  reviews, not independent human subject-matter approval.
- Completed and hash-verified native extraction for chemistry, neural networks
  and Atlantic history. Marker overrides Surya's OCR batch setting, so the
  operational wrapper now supplies the batch size to Marker directly. The pinned
  upstream source, weights and recognition token limits were preserved.
- New acquisitions check published Git HEAD and clean tracked source before
  execution and save source file hashes. The historical original generation
  cannot be retrospectively certified as running from an exact published tree.
  Original questions are retained with that limitation, as requested.

## Remaining

Auto-Slides has 12 questions each for eigenvectors and probability. The other
three lectures still need native slide generation, the 12-question adapter and
goal mapping. The first chemistry native attempt failed to connect to the campus
API. Its logs are retained; no generated questions resulted. The coordinator was
stopped before further provider attempts when the researcher confirmed that
campus access could not currently be restored. All three extractions finished
offline and can be reused after connectivity returns.

`resume-autoslides.json` in the private completion directory contains the exact
prepared command, using `complete_autoslides_acquisition.py --extraction
LECTURE=PATH` for each completed extraction and a new output directory. Recheck
the campus HTTPS route/address before executing it. This is a preparation, not
an assertion that the remaining generation has run.

Eight missing NotebookLM references and qualified review of ambiguous/agent
mappings remain explicit data limitations. No frozen judging population or raw
judge ledger was replaced, and no new comparative result is claimed.

## Validation

Eleven targeted standard-library unit tests passed for provenance guards,
evidence-bound import and mapping preservation. No dependencies were installed;
the existing pytest suites were not run because pytest is unavailable in the
available runtimes. All 123 files in the three extraction manifests and all 75
NotebookLM candidate content hashes were verified against saved hashes.

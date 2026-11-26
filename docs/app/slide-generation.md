# In-context AI lecture augmentation

Teachers and students augment an existing lecture inside `/lecture.html?course=...&lecture=...`. Each request produces exactly one explanatory addition. Original slides are immutable to this feature. The standalone Slide Studio, its navigation, whole-deck generation and exports are retired; old project rows remain untouched.

## Research role

Auto-Slides is retained as an auxiliary tool reference for generating an explanatory slide from a student's question and lecture context. It is excluded from the current question-generation baseline comparison. The local feature described here is inspired by its architecture and does not invoke the external Auto-Slides pipeline. A student can submit a clarification question through **Add explanation**; this does not imply automatic routing from chat. See the [baseline scope decision](../research/baseline-scope-2026-11-25.md).

## Workflow

1. Select an original slide and choose **Add explanation**. Request an explanation, simplification, derivation, worked example, diagram, comparison or custom clarification. Supply an optional learning objective. The authenticated role supplies teacher/student context.
2. Choose Before/After an original anchor. An indicator names the gap between originals. Use **AI connection** to open the reader's existing connection controls. Explicit source-transfer consent is required.
3. Generate exactly one slide. The selected original, two nearby pages on either side where available, full original lecture text/notes, objective, language and role form the context. The UI reports generation/review progress without invented completion percentages. Failures preserve saved content and the request.
4. Review the pending one-slide preview and supporting original quotes. Nothing is inserted until **Confirm insertion**. Discard removes only the preview. Pending proposals survive reopening.
5. Select the labeled addition and choose **Edit AI addition**. Save title, existing points, LaTeX formula or notes; references remain attached and manual changes are marked for review. Natural-language regeneration can change structure or add an example/diagram, but replaces only this addition after explicit preview confirmation.
6. Move additions to other original anchors; reorder within the same slot; delete; undo/redo up to 20 saved states. Reopen the same lecture/account to recover saved content and placement. Use existing lecture navigation, MathJax and presenter controls.

Original browser annotations remain a separate local mechanism. AI additions are server-saved private account data. The augmentation editor never modifies original content; ordinary existing browser editing still follows its existing local policy.

## Minimum architectural changes

The existing lecture renderer and static browser controllers remain authoritative. Saved additions are composed **before** those controllers initialize, avoiding a second presentation runtime or dynamic mutation of their slide snapshots. Saved mutations reload the same lecture with a stable `#slide=<id>` target. Legacy numeric hashes still address original pages.

- `src/slidemate/app/slides/sources.py` resolves authorized lecture text/notes through `Teaching`, with a SHA-256 text revision. No separate upload/import service is introduced; existing teacher PDF/PPTX processing remains responsible for lecture ingestion.
- `src/slidemate/app/slides/pipeline.py` accepts one validated JSON slide, checks exact evidence quotes and schema, separately calls the model reviewer and permits one repair plus recheck. Invalid multi-slide output is rejected. Three versioned `augmentation-*.v1.txt` prompts and their manifest hashes define generation, verification and adjustment. Model HTML/SVG/code never executes.
- `src/slidemate/app/slides/store.py` uses the existing account SQLite database and a new `lecture_augmentations` table keyed by owner/course/lecture. Original IDs are derived from the authoritative lecture. Each addition has an independent AI ID, `sourceSlideId`, original `anchorId`, `position` (`before`/`after`), structured content, instruction/objective and review metadata. One pending proposal and addition-only past/future states are separate from the originals. Optimistic versions reject stale writes; original relative ordering is an invariant.
- `slidemate.app.courses.render_lecture` interleaves separately rendered additions with byte-identical original section markup. Reader metadata maps visible slides to original page numbers or null for additions. Original analytics and teacher notes use that map; generated-slide activity is excluded from original-page analytics.
- `src/slidemate/app/slides/render.py` uses existing course typography/colors, escaped content, MathJax and fixed SVG schematics. `app/web/assets/augmentation.js` and `.css` adds contextual actions, a compact prompt panel, pending preview, explicit confirmation and inline editing directly to the viewer.
- `src/slidemate/app/server/generation.py` exposes authenticated state/actions/one-slide previews. It reuses existing AI configuration, same-origin checks, quotas and transport lifecycle. University mode requires an account-bound university session and has no operator fallback; operator mode uses the existing server-side operator provider. Credentials stay server-side.

The full workflow uses two model calls, or four when one adjustment is needed. Calls are synchronous with a six-minute browser timeout, without automatic paid retries. A disconnected request may still finish upstream; reopen the panel to check the saved preview before retrying. Server restart preserves saved overlays, not in-memory provider sessions.

## Source fidelity and limits

Every point, formula and diagram needs an original page and exact 8–2,000-character quote, matched after whitespace normalization. The separate model review checks entailment, assumptions, mathematical steps/units, examples, diagrams and audience suitability. Derived examples/steps must be labeled in notes. Matching quotes and a second model call cannot establish independent factual correctness; review the preview before use.

Output is one slide with 1–5 points, at most 500 characters per point and 1,000 total point characters (600 with a diagram); title 180, notes 1,800, formula 1,500, request 2,000 and objective 1,000 characters. A schematic has 2–5 labels and at most six edges; it is not a reconstruction of original artwork. The UI edits existing points while retaining evidence; a new structure/diagram uses regeneration.

The original lecture must have usable text, at most 200 pages, 20,000 text characters per page and 80,000 overall. Sources are rejected rather than silently truncated. Existing teacher upload limits/conversion requirements are unchanged. No OCR, visual interpretation, PPTX animation/media or source-figure reconstruction is added. Check mathematical extraction carefully. Theme inheritance matches this platform's lecture presentation; uploaded PDF artwork is not automatically analyzed or cloned.

Per account/lecture: 50 additions, one pending proposal, 20 past/future states and a 2 MiB overlay/history cap. Mutation bodies are limited to 64 KiB. Source text/notes changes preserve old saved additions but hide and lock them against the new revision; no source-rebase UI is provided. Legacy `slide_projects` rows are preserved without automatic migration. No generated-deck export or whole-presentation generation is provided.

## Privacy and retention

Overlays contain generated content, evidence excerpts, source hashes/IDs, instructions/objectives and history. No additional original-file copies are created. Source transfer sends the full lecture text/notes to the configured provider only after consent. Teacher additions and student additions are private to each account and do not automatically publish, enter research datasets or become teacher analytics.

No automatic expiry exists. Deleting an addition is reversible and may leave its content in undo/redo history and backups. Database/account retention procedures must include overlays and legacy projects. Tokens are never stored in these rows or browser storage and are cleared by the existing disconnect/logout/session-expiry behavior. Provider retention policies remain separate from local storage.

## Reference and licensing

[Westlake-AGI-Lab / Auto-Slides](https://github.com/Westlake-AGI-Lab/Auto-Slides), examined at commit `d07d547553d91322215f9ee2de24e8346aef2345`, informed parsing/context, scoped generation, independent verification, bounded adjustment and natural-language revision. Here those ideas serve one in-context explanation, without a new agent framework, LaTeX compiler or presentation service.

The reference [LICENSE](https://github.com/Westlake-AGI-Lab/Auto-Slides/blob/d07d547553d91322215f9ee2de24e8346aef2345/LICENSE) contains MIT terms plus an additional commercial-authorization note. No reference code, prompts, artwork or dependencies are copied. A visible link appears inside the lecture augmentation panel. No project license is assigned.

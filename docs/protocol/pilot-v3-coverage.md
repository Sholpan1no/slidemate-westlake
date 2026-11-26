# Pilot lecture coverage audit

This audit uses `experiments/configs/atlantic_revolutions_inventory_v1.json`, a versioned inventory of all 38 pages of the Atlantic Revolutions lecture. It was assembled by examining extracted source text and captions, independently of any selection based on generated question quality. It has **not been independently reviewed by a lecturer or a second source reviewer**. Lecture coverage therefore remains provisional. The inventory fingerprints original page numbers, titles, text, notes and transcripts; it does not claim to inspect images.

The following is source-page contact, not a formal Cov. score or proof that a learning goal is assessed. Both historical pilots allocated every concept in their own catalogs, but neither supplied pages from the dedicated American Revolution section. Its mention in the page-2 overview does not resolve this omission.

| Source section | Pages | manual-02 supplied pages | v2-01 supplied pages |
|---|---|---|---|
| Framing / overall chronology | 1–2 | 2 | 2 |
| Imperial context | 3–4 | none | none |
| American Revolution | 5–8 | none | none |
| French Old Regime | 9–14 | 10, 12 | 10, 12 |
| Opening of French Revolution | 15–17 | none | 15, 16 |
| Rights declarations and gender | 18–21 | 20, 21 | 18, 19, 20, 21 |
| Saint Domingue economy and slavery | 22–27 | 24 | 24 |
| Haitian Revolution and liberty | 28–32 | 28, 30, 32 | 28, 32 |
| Imperial monarchy transition | 33 | none | none |
| Spanish Atlantic / Cádiz | 34–37 | 37 | 37 |
| Credits (not substantive) | 38 | none | none |

Pages 5 and 8 identify rebellion against Britain and Cornwallis's surrender through captions. Pages 6–7 contain only rights notices in the extracted text. The latter pages are grouped by their position; their content has not been inferred. A text-only system may assess limited caption-supported observations, but must not invent historical mechanisms or unseen image evidence to fill this gap. Sparse text is a reason to record a source limitation, not to declare the American Revolution covered or silently delete that section from the coverage denominator.

The other missing sections likewise contain largely image-dependent material. More detailed inventory approval requires a lecturer or independent reviewer to inspect those sources and document the intended substantive goals. No claim is made that every image or credit page requires a question, or that every section should receive the same number of concepts.

`coverage_report` retains the complete frozen allocation, including any slots that later fail or remain flagged. For each section it records actual context-page contact, concepts with evidence on those pages, and their objectives for independent review. Broadly supplying many pages cannot automatically produce substantive coverage: a present section's goal coverage remains `pending_independent_review`. Missing source contact is reported as `not_demonstrated`, with a reason. Catalog coverage is reported separately as allocated and missing concept identifiers. Cov. and NonRed. remain null pending set-level review.

Before the larger comparison, reviewers should review the inventory independently, check the resulting questions and rubrics against section goals, record meaningful omissions and acceptable exclusions with reasons, and examine redundancy across the whole ten-slot set. They must retain failures, flags and revisions and must not choose a favorable subset of questions. Source-context improvements may legitimately change question difficulty or scope; freeze equivalent source availability and the goal/slot protocol before comparing to baselines.

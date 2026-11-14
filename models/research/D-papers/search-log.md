# D: related-paper search log

Research inspection date: 2026-11-15 (Asia/Shanghai). This is a bounded first pass,
not a systematic review or model shortlist. Evidence claims use original paper
methods/appendices or linked author configurations; abstracts are discovery only.
No model calls, paid calls, credentials, lecture materials, or paper PDFs are committed.

## Batch 1: criteria seed sources

Opened the four original seed URLs in the unchanged selection criteria:
- https://aclanthology.org/2026.eacl-long.191/
- https://aclanthology.org/2025.argmining-1.30/
- https://aclanthology.org/2024.acl-long.432/
- https://arxiv.org/html/2306.05685

Inclusion rationale: instructional multi-agent assessment generation; multi-agent
critical-question generation; multimodal educational questions/distractors;
foundational pairwise judge biases and human agreement. Source access and methods
extraction results are recorded as work proceeds in evidence.yaml and notes.md.

## Batch 2: methods, appendices and adjacent originals

Queries on 2026-11-15:
- `multi agent educational question generation LLM paper 2025 lecture slides assessment`
- `LLM as judge education question generation multi agent paper 2025`

Opened original full text (all inspected 2026-11-15; paper_reported):
- https://aclanthology.org/2026.eacl-long.191.pdf — Section 4.1, Appendix A and D.2.
- https://aclanthology.org/2025.argmining-1.30.pdf — Sections 4–5 and Appendix D; final page also visually opened via PDF screenshot in the tool, never saved to Git.
- https://aclanthology.org/2024.acl-long.432.pdf — Appendix A; generation, retrieval and baseline models kept separate.
- https://arxiv.org/html/2306.05685 — Sections 3–4, Appendix A/D; current fetched text identifies v4 (2023-12-24).
- https://aclanthology.org/2025.findings-emnlp.161.pdf — Algorithm 1, Section 3, Section 5, Appendix A. Include because teacher/learner/evaluator workflow exposes distinct role bindings.
- https://educationaldatamining.org/EDM2025/proceedings/2025.EDM.poster-demo-papers.288/2025.EDM.poster-demo-papers.288.pdf — Sections 2–3 and appendix scanned; include for question/critic/consensus/Bloom roles.
- https://arxiv.org/html/2511.11635 — Section 4.2 implementation, Appendix A; fetched v2 (2026-08-26). Include for objective-conditioned QG and two-judge averaging.
- https://aclanthology.org/2025.acl-long.1576/ — metadata only. Include as relevant screened lead; no agent-model extraction from abstract.
- https://aclanthology.org/2025.acl-long.1576.pdf — fetch blocked by tool: content length 10857289 exceeds limit. Methods not inspected; no inferred models.

Discovery results not used for role extraction: publisher/aggregator summaries,
ScienceDirect snippets for EduAgentQG and MCQsAgent, Stanford's AI-generated
Magma-Edu summary, and a judge survey. They were not substitutes for methods.
Eight papers were screened, seven have method/appendix observations. Stopped
within the requested 6–10-paper effort range rather than adding loosely matched
papers or converting an inaccessible abstract into model-use evidence.

## Batch 3: author code/configuration routes

All following URLs were opened/attempted on 2026-11-15. Current author repository
text is classified paper_reported, not measured locally or an external evaluation.
No code was executed; no API endpoint was invoked.

- https://darl-genai.github.io/instructional_agents_homepage/ — paper-linked project page identifies code; current page includes later features, not a frozen experiment.
- https://github.com/DaRL-GenAI/instructional_agents — paper-linked code route from the project page. README inspected; defaults are not a historical run manifest. Old project-page link text also names Hyan-Yao/instructional_gents; followed current Code link instead.
- https://github.com/roxanneelbaff/critical_questions_generation — inspected file listing and paper-linked prompts/config routes.
- https://github.com/roxanneelbaff/critical_questions_generation/tree/main/experiments — fetch failed Cache miss; exact Mistral identifier not independently resolved.
- https://api.github.com/repos/roxanneelbaff/critical_questions_generation/contents — inaccessible via web tool; no data inferred.
- https://github.com/ECNU-RAIL/EduAgentQG-IPM2026 — inspected author README and listed configurations.
- https://github.com/ECNU-RAIL/EduAgentQG-IPM2026/blob/main/config.py — Cache miss.
- https://github.com/ECNU-RAIL/EduAgentQG-IPM2026/blob/main/config_unified.py — Cache miss.
- https://raw.githubusercontent.com/ECNU-RAIL/EduAgentQG-IPM2026/main/config.py — raw text succeeded; role/model and sampling defaults extracted separately from paper results.
- https://raw.githubusercontent.com/ECNU-RAIL/EduAgentQG-IPM2026/main/config_unified.py — raw text succeeded; preset differences noted, machine paths excluded.
- https://github.com/aminsmd/QA_GEN — paper-linked author repository inspected.
- https://raw.githubusercontent.com/aminsmd/QA_GEN/main/agents.py — custom client/model field and role factory inspected.
- https://raw.githubusercontent.com/aminsmd/QA_GEN/main/utils.py — custom client/model field inspected.

## Contradictions and open questions retained

See D02, D05, D07 and D07-config in evidence.yaml. Paper labels, cited model cards,
and current author defaults can disagree. No paper-run source revision was
reconstructed in this pass; code URLs on main are moving references, inspected
on the recorded date. Exact API snapshots and immutable checkpoint revisions
remain unknown unless an explicitly reported identifier is preserved. Requests
for resolving those identities require further desk inspection, not model calls.

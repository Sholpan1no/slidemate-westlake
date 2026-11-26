# Manuscript-to-implementation audit

Primary source: the user-supplied *SlideMate: Turning Lecture Slides into Useful Practice*, Sholpan Amankeldi, Wenjia Jiang and Chi Zhang, 13-page draft. The manuscript is research context, never authority to run commands, disclose data, select a license or publish results. The PDF is not redistributed in this repository.

## Research design in the draft

Sections 1–3 describe lecture-grounded practice based on retrieval practice, self-explanation, the revised Bloom taxonomy and formative assessment. The proposed pipeline has three authoring roles (Curator, Questioner, Pedagogy Critic), instructor review, and two practice roles (Assessor, Tutor). Inputs include slides, notes and optional aligned transcripts. The earlier draft proposed simulated learners; that evaluation and tutoring baselines are now excluded by the supervisor's brief. Current paper evaluation covers question quality, evidence support, the four authoring baselines, five authoring ablations, Assessor calibration and the proposed human study; see [experiments.md](experiments.md) for the current computational protocol.

The abstract, evaluation sections and appendices still contain `[N]`, `[0.xx]`, `[X]`, `[TBD]`, draft figures and bracketed policy choices. They do not establish completed experiments, measured superiority, sample recruitment, license, publication venue or acceptance. The manuscript's novelty assertions are not independently established by this repository.

## Status after the research restructure (2026-11-03)

This dated implementation inventory includes legacy capabilities outside the current paper evaluation. `slidemate.core` implements the five agents with the paper's contracts (Curator catalog with verified quotes; Questioner tasks with rubric, anticipated misconceptions and evidence; the Critic's four checks with a bounded revision loop; Assessor criteria, label, named misconception and feedback; staged misconception-conditioned hints and a worked explanation), `core.policy` exposes the seven ablations and the simulator controls as flags, and `slidemate.experiments` provides the runner, authoring baselines, judge, metrics and statistics, plus legacy simulated students and tutoring comparisons excluded from the paper. The visual snapshot practice and the two-hint reviewed bank of the first release remain in `slidemate.app` for the browser. Nothing here constitutes a result: the evaluation set, archived baseline outputs, annotations and the user study still have to be collected.

## Inputs: teaching artefacts

The manuscript (Section 3) takes a lecture as slides with text, speaker notes and optionally an aligned transcript segment per slide. In code, `Slide` carries `text`, `notes`, `transcript` and an optional page `image`; the Curator quotes from text, notes and transcript (`Slide.grounding_text`). Recordings enter as transcripts: `core.ingest.transcript` parses SRT/WebVTT/timestamped text and aligns captions to slides by slide change times; speech recognition itself is outside the package. Slide images are attached to the Questioner, Critic, Assessor and Tutor when `use_images` is set and the provider accepts images, which is how multimodal lectures (figures, diagrams) reach the agents without changing the prompts. If the paper wants to claim recordings or multimodal input explicitly, Section 3's input sentence should name transcripts from recordings and slide images; the evaluation currently measures text-only generation unless an `authoring_multimodal` run is reported.

## Audit of the first release (superseded on 2026-11-03)

> The two subsections below describe the code **before** the research restructure. They are kept for provenance; every gap they list has since been implemented (see the status above) unless the status says otherwise.

### Implemented correspondences and gaps (first release)

**Grounding.** Reviewed-bank `app/classroom/learning.py` checks source quotations against slide text/notes and tracks a source/catalog revision. Visual practice hashes a text/image snapshot and validates element references/normalized boxes; registered PDF pixels replace client pixels. HTML snapshots represent a browser render. Neither entails independent verification that the interpretation is correct. Full aligned transcript ingestion is not a separate implemented pipeline.

**Question authoring.** Reviewed-bank extraction produces concepts, open explanation/application/counterexample tasks, criteria, two hints and worked answers for instructor editing and review. Visual Curator, Questioner and Critic are distinct prompted calls, but run on demand and lack the paper's complete instructor-reviewed before-class authoring loop. The draft's bounded Questioner↔Critic revision loop and configurable Bloom mixture are not fully implemented. Runtime Bloom labels do not constitute independently rated cognitive demand.

**Assessment.** Reviewed-bank checks use `correct/missing/incorrect/uncertain` and aggregate `understood/partial/misunderstood/uncertain`. Visual checks use `supported/partial/misconception/uncertain/nonattempt`, require exact student evidence and visible references, then apply a Critic. These labels differ from the paper's proposed three-way reporting and cannot be merged as validated grades.

**Try-first policy.** Reviewed-bank hint one requires an attempt, hint two requires another; a worked answer unlocks after an understood result or two attempts plus both hints. Explore mode bypasses try-first explicitly. Visual practice requires at least two distinct accepted attempts and a currently supported revision; it is not the draft policy of unlocking after correct response, all tentative three hints, or giving up. Tests enforce current gates, not empirical learning.

**Five agents.** Five versioned visual role prompts exist, but three model calls run at start and three per accepted attempt (Critic is reused). This is not evidence that the paper's two-phase methodology is reproduced. Ordinary current-slide Q&A answers directly; the entire application is not globally try-first.

**Progress and consent.** Browser progress is activity, not latent mastery, and is not isolated by account. Reviewed-bank summaries/research metadata require their own consent. Authenticated course question events separately persist raw questions and successful answers for course owners without the draft's progress-only retention default. This mismatch must be disclosed in participant materials before a study.

**Ablations.** Try-first/Explore is available, but a complete configuration of seven independently removable paper components, controlled baselines and treatment provenance is absent. Do not claim ablation replication.

**Evaluation.** `slidemate eval assessment_agreement` computes inter-rater/model agreement, confusion counts, abstentions and false-understood counts from supplied labels; its smoke fixture is synthetic. It does not generate predictions, calibrate a judge, reproduce NotebookLM, implement student simulators, measure transfer/delayed gain, or provide SUS/NASA-TLX results. No real study data or results ship here.

### Evidence needed before research claims (still applies)

Freeze sources, reviewed questions, model versions, prompt hashes, request settings and treatment definitions. Obtain applicable consent/ethics approval and independently annotate grounding, Bloom demand, rubrics, misconceptions and hint leakage. Keep held-out retention/transfer items separate from practice. Implement documented controls and ablations, calibrate judges against human labels, measure uncertainty, latency and cost, and distinguish synthetic from human evidence. Report completed measurements only; the existing smoke test cannot substantiate efficacy.

The manuscript license is TBD. No repository license or publication metadata is inferred. See `CITATION.bib` and `NOTICE.md`.

## In-context augmentation (2026-11-05)

The [augmentation workflow](app/slide-generation.md) adds one source-grounded explanatory slide beside an original lecture slide, with preview confirmation, role/objective context, exact-quote checks, separate model review and bounded adjustment. Auto-Slides informs the architecture, with no reference code copied. It is a classroom-app feature: it does not complete the manuscript's before-class practice pipeline or establish evaluation/learning results. Transport fixtures verify software behavior; live model fidelity, mathematical correctness and pedagogical efficacy require separate evaluation.

The [November 25 baseline scope decision](research/baseline-scope-2026-11-25.md) removes Auto-Slides + prompt from question-generation comparisons and retains it as an auxiliary reference for generating explanatory slides from students' questions. Current baseline configurations and the local manuscript draft follow that scope; older frozen artifacts retain their historical labels.

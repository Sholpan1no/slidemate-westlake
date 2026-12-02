# Guided SlideMate pipeline

The working formula is **lecture → Curator → Questioner ↔ Critic → instructor review → attempt → Assessor → support policy → Tutor → revised attempt**.

The five roles use the existing provider abstraction. The policy is ordinary Python, not another LLM agent. This implementation adapts support within one task. It does not estimate mastery or choose a course-wide trajectory.

Web authoring allows one extra schema attempt after a validation failure. That retry keeps the original input and adds a concise parser-error message requesting a complete corrected JSON object; it does not resend the failed answer or hidden reasoning. All schema and source-evidence validators still apply. The enabled repair-feedback option is recorded in server-owned draft provenance. Core and experiment callers retain their existing retry requests unless they explicitly opt in.

## Agent contracts

- **Curator:** lecture text and notes → concepts, observable objectives and exact page quotations. It defines the content boundary. Literal quote validation does not establish semantic entailment; Critic and instructor review remain necessary.
- **Questioner:** one concept/objective and its source pages → open questions, private reference answers, criterion rubrics and anticipated misconceptions. The web profile drafts explanation, application and error-diagnosis questions. Contrast and counterexample questions remain supported by the core.
- **Critic:** the draft and the same evidence → four checks, actionable revision feedback, and at most one revision in this web profile. Flagged/invalid drafts are excluded by default. An instructor can explicitly include a corrected flagged draft after review.
- **Assessor:** the latest attempt, rubric and dialogue → criterion-level observations, exact answer quotations, misconception/partial/uncertain/nonattempt labels and a private focus for Tutor. It does not infer a stable student trait or mastery.
- **Tutor:** the assessment focus, source pages and earlier support → an evidence cue, reasoning cue or partial step. A worked explanation is generated from the reviewed answer only after the server policy unlocks it.

## Support policy

The student starts without hints or answers. A nonattempt gets a request for the student's own reasoning. Uncertain assessment gets a clarification request; neither unlocks or consumes hints. An assessed unsuccessful attempt unlocks one on-demand hint. The student must submit a new answer before another hint. Three stages are available: evidence, cue, partial step. After the final hint, another assessed attempt is required before opening the worked explanation; meeting all criteria also unlocks it. These are observations on a task, not a claim of independent learning after assisted revision.

The public view contains the question/stimulus, criterion labels and exact quotes from the student's answer, hints already released, and server-computed `canHint`/`canExplain`. It omits private reference answers before unlock, expected rubric content, misconception hypotheses and Tutor focus. Lexical leakage checks reject repeated answers in hints; they do not prove that generated hints cannot disclose an answer semantically.

## Using the existing web workspace

For the private imported corpus, `python tools/prepare_demo_practice.py` prepares drafts for the eigenvector lecture using the demo provider configuration. Add `--all` for all imported corpus lectures; this uses real model quota. Authoring requests allow up to 12,000 output tokens to preserve complete JSON, evidence and rubrics. If a Curator response reaches the provider output limit, the script retries only that lecture with one focused concept; the resulting draft records that policy. Each successful concept is saved, and reruns skip concepts with existing question entries. This command never publishes questions: review the saved drafts in the teacher interface before publishing. Failed or flagged entries require inspection rather than automatic replacement.

1. Sign in as the course instructor and open a lecture. The course's **Practice** tab links to its lecture review sections.
2. In **Guided practice**, confirm source transfer and select **Extract lecture concepts**. The saved private draft contains at most two concepts.
3. Edit the concept/objective/evidence as needed and select **Draft questions for this concept**. Concepts are processed separately to keep calls and review bounded. Other saved questions remain available.
4. Inspect questions, criteria, misconceptions, evidence and worked answers. Select **Save draft** to persist edits without a model call, source transfer or publication. Changed questions are marked **Edited draft** and await instructor review; earlier Critic verdicts describe the previous version. This also applies when editing the associated concept. Existing published questions remain unchanged.
5. Select the questions to include, confirm the review, and select **Publish reviewed questions** when the instructor approves them.
6. Students open that published lecture and its existing **Practice** panel. The panel uses `/api/lecture-practice`; the original demo-bank endpoint is retained for older standalone demos.

Drafts and reviewed banks are stored in the existing private accounts SQLite database, scoped by course, lecture and source revision. Instructor writes check an optimistic version. A source change hides stale banks and invalidates sessions; publishing a changed bank invalidates its older sessions. Deleting a lecture deletes its saved practice bank. Private attempts remain in bounded process memory for 30 minutes, are cleared on a later practice request or restart, and can be removed with `forget`. This path writes no research events.

## Provider and checks

All five agents, course chat and lecture additions use the shared server provider by default. Students and instructors enter no API key in the browser. The administrator runs `slidemate configure-provider` once with hidden key entry; it writes a private configuration outside the repository. See [configuration](configuration.md).

`SLIDEMATE_APP_API_KIND=openai_compat` selects text Chat Completions with `OPENAI_API_BASE`, `OPENAI_MODEL` and `OPENAI_API_KEY`; `responses` remains supported. Explicit legacy university mode is optional. New web prompt versions are recorded in `app.practice.lecture.PROMPTS`; historical prompts and frozen evidence remain intact.

Local checks, from the checkout with app/test/ingest dependencies installed:

```sh
PYTHONPATH=src python -m slidemate test --suite python
npm ci
npm run build
npm run test:frontend
PYTHON=python node tests/browser/test_practice_panel.cjs
```

The browser check uploads a synthetic lecture, runs all five roles through the production shared Chat Completions adapter against a local synthetic HTTP gateway, publishes an instructor-reviewed bank, and exercises nonattempt → misconception → hint → revised answer → explanation at desktop and mobile widths. It verifies integration and state transitions. It does not verify a live DeepSeek endpoint, semantic assessment accuracy, educational benefit or evaluation results.

The active implementation deliberately leaves out an LLM planner, latent mastery graph, probabilistic misconception beliefs, reinforcement learning and new evaluation machinery. Existing experiments and legacy demos remain available for reproducibility.

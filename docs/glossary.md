# Glossary: paper terms and retained utilities ↔ code names

| Paper | Code | Notes |
|---|---|---|
| lecture (slides, notes, transcript) | `core.types.Deck` / `Slide` (`text`, `notes`, `transcript`, `image`) | produced by `slidemate ingest` into `data/lectures/<id>/deck.json` |
| concept catalog with evidence spans | `Catalog` / `Concept` / `Evidence` | `core.agents.curator`; quotes verified by `core.validation.quote_in` |
| question with rubric, anticipated misconceptions, evidence | `Task` (`rubric: Criterion`, `anticipated_misconceptions: Misconception`, `evidence`) | `core.agents.questioner` |
| explanation / application / counterexample / contrast / error-diagnosis question | `TaskKind.EXPLAIN` / `APPLY` / `COUNTEREXAMPLE` / `CONTRAST` / `DIAGNOSE`; `AuthoringPolicy.kinds` | `DEFAULT_KINDS` = all five; `CLASSIC_KINDS` = the first three |
| worked solution with a planted error | `Task.stimulus` + `Task.planted_misconception_id` | diagnose tasks only |
| multiple-choice question (−Open) | `TaskKind.MCQ`, `Task.options`, `AuthoringPolicy.open_questions=False` | |
| Pedagogy Critic's four checks | `CriticVerdict.bloom_ok / own_words_ok / diagnostic_ok / grounded_ok` | `passed` is derived, never trusted |
| bounded revision rounds | `AuthoringPolicy.critic_max_rounds` | app default 0, experiments 3 |
| question bank | `Bank` | per deck revision and policy hash |
| understood / partially understood / misconception | `Label.UNDERSTOOD` / `PARTIAL` / `MISCONCEPTION` (+ `UNCERTAIN`, `NONATTEMPT`) | datasets spell the third `misunderstood` (`to_dataset_label`) |
| rubric criterion met / missing | `CriterionStatus.MET` / `MISSING` (+ `INCORRECT`, `UNCERTAIN`) | the app's reviewed bank still says `correct` |
| named misconception and quoted phrase | `Assessment.misconception_id`, `Assessment.quote` | |
| try-first | `PracticePolicy.try_first` | enforced by `core.policy.can_explain`; the browser only hides controls |
| staged hints | `Hint`, `PracticePolicy.hints_total` (3) | the app's reviewed bank ships 2 pre-authored hints instead |
| worked explanation | `Explanation`, `PracticeRunner.explain` | `explanation_source` tutor or reference |
| five paper authoring ablations; two practice variants | `core.policy.ABLATIONS`: `no_critic`, `no_bloom`, `no_open`, `no_catalog`, `no_evidence`, `no_try_first`, `no_feedback` | first five evaluated in the paper; practice variants and simulator controls are retained outside the computational paper evaluation |
| Answer-first control | `ANSWER_FIRST` = `PracticePolicy(try_first=False, feedback=False)` | |
| simulator controls (uninformative / mismatched feedback) | `PracticePolicy.feedback_mode` | legacy utility, excluded from the paper evaluation |
| simulated student, seeded misconception | `experiments.simulate.SimulatedStudent(misconception=...)`, personas in `experiments/personas/` | legacy utility, excluded from the paper evaluation |
| held-out retention / transfer items | `instructor.json` → `evalset.HeldOutItem(kind)` | held-out human-study items remain available; automatic simulated-student scoring is excluded from the paper |
| normalized gain g | `stats.normalized_gain`, `simulate.gains` | statistical helper remains available for human-study analysis; `simulate.gains` is excluded from the paper |
| LLM judge | `experiments.judge.Judge` (`judge_*` prompt roles) | second judge: `second_judge_provider` |
| judge gates | `judge_calibration` pipeline (κ/α vs humans) and `judge_sanity` pipeline (planted defects) | |
| Plain LLM / Bloom-CoT / NotebookLM | `experiments.baselines` (`plain_llm`, `bloom_cot`, `notebooklm`) | NotebookLM reads `archive/*.jsonl`; Auto-Slides is excluded from current question-generation comparisons |
| Restudy / Tutor prompt / LearnLM | `simulate.RestudyCondition`, `ChatTutorCondition` (`baseline_tutor_prompt`, `baseline_learnlm` prompts) | legacy utility, excluded from the paper evaluation |
| run, unit, shard | `experiments.runner.Run`, a planned unit of work, `--shard i/n` | |
| **App-only names** | | |
| auxiliary slide generation from a student's question | `app.slides` lecture augmentation, architecturally inspired by Auto-Slides | one source-grounded explanatory slide; separate from question-generation evaluation |
| Xiaoxi / 小西 | the app's chat assistant (`web/assets/chat.js`) | not part of the paper |
| visual practice | `socratic-*.v1.txt` prompts, `visual_*` roles, `/api/socratic`, `app/practice/socratic_sessions.py` | snapshot-grounded practice in the browser; not the paper's pipeline |
| reviewed bank | `learning-*.v1.txt` prompts, `bank_*` roles, `/api/learning`, `app/classroom/learning.py` | what the practice panel and the study use today |
| `PPT_*` environment variables | app configuration names inherited from the first release | `SLIDEMATE_*` names are used by the research side |
| study events | two tables: `study_events` (per-slide opens, assistant questions) and `learning_research_events` (consented practice events) | `slidemate export-study` |
| `demo determinants` / `demo eigen` | `app/demos/learning.py` / `app/demos/eigen.py` | standalone demos |

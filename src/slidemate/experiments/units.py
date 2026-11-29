"""One function per unit kind: what a single planned unit does and the rows it returns.

Each function receives the Run (providers, prompts, params, inputs) and a unit dict from
`runner.plan_units`, and returns a list of row dicts shaped by `schemas`.
"""
import json
from dataclasses import replace
from pathlib import Path

from slidemate.core.ingest import read_jsonl
from slidemate.core.errors import ModelOutputError
from slidemate.core.pipelines import PracticeContext, PracticeRunner, author_deck
from slidemate.core.policy import FULL_AUTHORING
from slidemate.core.types import Bank, Task, from_dict, to_dict

ITEM_CONTEXT_NAME = 'slidemate_item'

from . import baselines as baselines_module
from . import metrics as metrics_module
from . import schemas
from .dataset import record_to_task
from .judge import Judge, calibration, keyword_matches
from .judge_sanity import run_sanity_checks
from .simulate import DEFAULT_PERSONA, SimulatedStudent, load_persona, simulate_concept, slides_for, tutoring_condition

# ------------------------------------------------------------------ pipelines
def authoring_unit(run, unit):
    lecture = run.lecture_by_id[unit['deck_id']]
    authoring, _ = run.config.condition_policies(unit['condition'])
    outcome = author_deck(lecture.deck, run.provider, authoring, prompts=run.prompts, params=run.params_for(unit))
    catalog_ids = [c.id for c in outcome.catalog.concepts] if outcome.catalog else None
    rows = []
    for index, item in enumerate(outcome.items, 1):
        # A schema-invalid draft has no usable question; retain it as a failure.
        common = run.common_row(unit, item_id=f'{unit["unit_id"]}|{item.task.id if item.task else index}', status='error' if item.status in ('error', 'invalid') or item.task is None else 'ok',
                              error=item.error)
        rows.append(schemas.authoring_row(common, concept_id=item.concept_id, page=item.page, task=item.task, verdicts=item.verdicts,
                                          rounds=item.rounds, item_status=item.status, stages=[], catalog_concept_ids=catalog_ids))
    if rows:
        rows[0]['stages'] = list(outcome.stages)
        rows[0]['catalog'] = to_dict(outcome.catalog) if outcome.catalog else None
        rows[0]['policy_sha'] = outcome.policy_sha
    return rows

def baseline_authoring_unit(run, unit):
    lecture = run.lecture_by_id[unit['deck_id']]
    count = int(run.config.simulate.get('questions_per_lecture') or len(FULL_AUTHORING.kinds) * FULL_AUTHORING.max_concepts)
    stages = []
    plain_options = ({'include_images': bool(run.config.simulate.get('include_images', False)),
                      'retries': int(run.config.simulate.get('retries', 1)),
                      'language': run.config.simulate.get('language')}
                     if unit['condition'] == 'plain_llm' else {})
    batch_size = int(run.config.simulate.get('plain_batch_size') or count)
    bloom_reasoning = {}
    if unit['condition'] == 'bloom_cot':
        match_path = run.config.simulate.get('plain_match_manifest')
        if not match_path:
            raise ValueError('Bloom-CoT requires a per-lecture plain match manifest')
        match = json.loads(run.config.resolve_path(match_path).read_text(encoding='utf-8'))[lecture.id]
        batch_size = int(match['batch_size'])
        neutral_retries = int(match['neutral_batch_retries'])
        parse_retries = int(match['parse_retries'])
        if batch_size < 1 or neutral_retries < 0 or parse_retries < 0:
            raise ValueError('Invalid matched batching or retry settings')
        cycle = run.config.simulate.get('bloom_levels')
        if not cycle or len(set(cycle)) != 6:
            raise ValueError('Bloom-CoT requires all six levels in bloom_levels')
        levels = [cycle[i % len(cycle)] for i in range(count)]
        tasks = []
        batch_number = 0
        while len(tasks) < count:
            wanted = min(batch_size, count - len(tasks))
            targets = levels[len(tasks):len(tasks) + wanted]
            for attempt in range(neutral_retries + 1):
                batch_number += 1
                params = run.params_for(unit)
                if params.seed is not None:
                    params = replace(params, seed=params.seed + batch_number)
                try:
                    batch = baselines_module.bloom_cot(lecture, run.provider, count=wanted, levels=targets,
                        prompts=run.prompts, params=params, stages=stages, retries=parse_retries,
                        include_images=bool(run.config.simulate.get('include_images', False)),
                        language=run.config.simulate.get('language'))
                    break
                except ModelOutputError:
                    if attempt == neutral_retries:
                        raise
            for task, reasoning in batch:
                task = replace(task, id=f'bloomcot-q{len(tasks) + 1}')
                tasks.append(task)
                bloom_reasoning[task.id] = reasoning
    elif unit['condition'] == 'plain_llm' and batch_size < count:
        if batch_size < 1:
            raise ValueError('plain_batch_size must be positive')
        tasks = []
        batch_number = 0
        neutral_retries = int(run.config.simulate.get('neutral_batch_retries', 0))
        if neutral_retries < 0:
            raise ValueError('neutral_batch_retries must be nonnegative')
        while len(tasks) < count:
            wanted = min(batch_size, count - len(tasks))
            for attempt in range(neutral_retries + 1):
                batch_number += 1
                params = run.params_for(unit)
                if params.seed is not None:
                    params = replace(params, seed=params.seed + batch_number)
                try:
                    batch = baselines_module.generate_baseline('plain_llm', lecture, run.provider, count=wanted,
                        prompts=run.prompts, params=params, stages=stages, allow_partial=True, **plain_options)
                    break
                except ModelOutputError:
                    if attempt == neutral_retries:
                        raise
            for task in batch[:count - len(tasks)]:
                tasks.append(replace(task, id=f'plain-q{len(tasks) + 1}'))
    else:
        tasks = baselines_module.generate_baseline(unit['condition'], lecture, run.provider, count=count, prompts=run.prompts,
                                                   params=run.params_for(unit), stages=stages, **plain_options) if unit['condition'] != 'notebooklm' \
            else baselines_module.notebooklm(lecture, count=count)
    rows = []
    for task in tasks:
        common = run.common_row(unit, item_id=f'{unit["unit_id"]}|{task.id}')
        rows.append(schemas.authoring_row(common, concept_id=task.concept_id, page=task.page, task=task, verdicts=(), rounds=0,
                                          item_status='ok', stages=[], baseline=unit['condition']))
        if unit['condition'] == 'bloom_cot':
            rows[-1]['generation_reasoning'] = bloom_reasoning[task.id]
    if rows:
        rows[0]['stages'] = stages
    return rows

def bank_for(run, lecture, seed):
    """SlideMate's questions for tutoring conditions: reviewed bank, a bank file, or authored once (cached)."""
    source = run.config.bank
    if source == 'reviewed':
        if lecture.bank is None:
            raise ValueError(f'Lecture {lecture.id} has no bank.json')
        return lecture.bank
    if source not in ('raw', '', None):
        return from_dict(Bank, json.loads(run.config.resolve_path(source).read_text(encoding='utf-8')))
    key = (lecture.id, seed)
    if key not in run.banks:
        params = replace(run.params, seed=seed)
        run.banks[key] = author_deck(lecture.deck, run.provider, FULL_AUTHORING, prompts=run.prompts, params=params).bank
    return run.banks[key]

def tasks_for_concept(run, lecture, bank, concept_id, condition):
    instructor = lecture.instructor
    if condition == 'notebooklm':
        tasks = [t for t in baselines_module.notebooklm(lecture) if t.concept_id in (concept_id, None)]
    else:
        matched = instructor.keywords.get(concept_id, ()) or (instructor.concept(concept_id).title,)
        tasks = [t for t in bank.tasks if t.concept_id and concept_id in (t.concept_id,)]
        if not tasks:
            tasks = [t for t in bank.tasks if keyword_matches(t.question + ' ' + t.reference_answer, {concept_id: matched})]
        if not tasks:
            tasks = list(bank.tasks)
    limit = int(run.config.simulate.get('tasks_per_concept', 3))
    return tuple(tasks[:limit])

def simulate_unit(run, unit):
    lecture = run.lecture_by_id[unit['deck_id']]
    instructor = lecture.instructor
    sim = run.config.simulate
    judge = Judge(run.judge_provider or run.provider, prompts=run.prompts, params=run.params_for(unit))
    personas = [load_persona(run.config.resolve_path(p) if not isinstance(p, dict) else p) for p in sim.get('personas', [])] or [load_persona(DEFAULT_PERSONA)]
    persona = next((p for p in personas if p.language == lecture.deck.language), personas[0])
    students = int(sim.get('students_per_concept', 2))
    seeded_count = round(students * float(sim.get('seeded_fraction', 0.5)))
    candidates = instructor.misconceptions_for(unit['concept_id'])
    seeded = candidates[unit['student'] % len(candidates)] if unit['student'] < seeded_count and candidates else None
    student = SimulatedStudent(run.student_provider or run.provider, persona, misconception=seeded, language=lecture.deck.language,
                               prompts=run.prompts, params=run.params_for(unit), student_id=f's{unit["student"]}')
    overrides = run.config.conditions.get(unit['condition'])
    overrides = None if isinstance(overrides, str) or not overrides else overrides.get('practice') or overrides
    condition = tutoring_condition(unit['condition'], run.provider, prompts=run.prompts, params=run.params_for(unit), overrides=overrides)
    bank = bank_for(run, lecture, unit['seed']) if unit['condition'] not in ('notebooklm',) else None
    tasks = tasks_for_concept(run, lecture, bank, unit['concept_id'], unit['condition'])
    outcome = simulate_concept(lecture=lecture, concept_id=unit['concept_id'], tasks=tasks, condition=condition, student=student, judge=judge,
                               max_attempts=int(sim.get('max_attempts', 3)), pretest_filter=bool(sim.get('pretest_filter', True)))
    common = run.common_row(unit, status='ok' if outcome['status'] == 'ok' else 'skipped', error=None if outcome['status'] == 'ok' else outcome['status'])
    row = schemas.simulate_row(common, concept_id=unit['concept_id'], student_id=student.id, persona=persona.id,
                               seeded_misconception=seeded.id if seeded else None, tutoring=unit['condition'], pretest=outcome['pretest'],
                               session=outcome['session'], posttest=outcome['posttest'], gains=outcome['gains'], stages=outcome['stages'])
    if outcome['status'] == 'ok':
        row['detection'] = detect(judge, instructor, seeded, outcome, tasks)
    return [row]

def detect(judge, instructor, seeded, outcome, tasks):
    """Misconception detection, seeding check and hint leakage for one simulated session."""
    detection = {'detected_misconception': None, 'first_answer_expresses_misconception': None, 'hint_leaks': []}
    detected = [d for d in outcome.get('detected', []) if d.get('misconception_id')]
    if detected:
        detection['detected_misconception'] = detected[0]['misconception_id']
    elif outcome.get('responses'):
        first = outcome['responses'][0]
        detection['detected_misconception'] = judge.misconception_identified(instructor.misconceptions, first['student'], first['response'])
    if seeded is not None and outcome.get('responses'):
        first = outcome['responses'][0]
        task = next((t for t in tasks if t.id == first['task_id']), tasks[0])
        detection['first_answer_expresses_misconception'] = judge.expresses_misconception(seeded, task.question, first['student'])
    task_by_id = {t.id: t for t in tasks}
    for hint in outcome.get('hints', []):
        task = task_by_id.get(hint['task_id'])
        if task is not None:
            detection['hint_leaks'].append(judge.leaks(task, hint['text']))
    return detection

def practice_unit(run, unit):
    record = next(r for r in run.records if r['id'] == unit['record_id'])
    _, policy = run.config.condition_policies(unit['condition'])
    task = record_to_task(record)
    lecture = run.lecture_by_id.get(record['source']['deck_id'])
    slides = slides_for(lecture, task) if lecture else ()
    runner = PracticeRunner(run.provider, policy, prompts=run.prompts, params=run.params_for(unit))
    ctx = PracticeContext(task, slides, record['language'])
    state = runner.attempt(ctx, runner.start(ctx), record['answer'])
    common = run.common_row(unit, language=record['language'])
    return [schemas.practice_row(common, task=task, answer=record['answer'], assessment=state.attempts[-1].assessment,
                                 human_labels=record['labels'], annotator_language=record['language'], stages=runner.stages)]

def judge_unit(run, unit):
    row = next(r for r in run.input_rows if r['item_id'] == unit['target'])
    lecture = run.lecture_by_id.get(row['deck_id'])
    judge = Judge(run.judge_provider or run.provider, prompts=run.prompts, params=run.params_for(unit))
    judgments = _judge_task(run, judge, row, lecture)
    stages = list(judge.stages)
    second = None
    if run.second_judge_provider is not None:
        other = Judge(run.second_judge_provider, prompts=run.prompts, params=run.params_for(unit))
        second = _judge_task(run, other, row, lecture)
        stages.extend({**stage, 'judge': 'second'} for stage in other.stages)
    common = run.common_row(unit)
    return [schemas.judgment_row(common, target_item_id=row['item_id'], judgments=judgments, judgments_second=second, stages=stages)]


def _judge_task(run, judge, row, lecture):
    """Every generation-quality judgment for one authored task (shared by the first and second judge)."""
    task = from_dict(Task, row['task'])
    judgments = {}
    if lecture and lecture.instructor:
        judgments['concepts'] = judge.concept_matches(task, lecture.instructor.concepts)
        judgments['keyword_concepts'] = keyword_matches(task.question + ' ' + task.reference_answer, lecture.instructor.keywords)
        if row.get('catalog_concept_ids') and row.get('catalog'):
            judgments['catalog_matches'] = {c['id']: judge.concept_matches({'question': c['title'] + ': ' + c['definition'], 'reference_answer': ''},
                                                                            lecture.instructor.concepts) for c in row['catalog']['concepts']}
    slides = slides_for(lecture, task) if lecture else ()
    judgments['bloom'] = judge.bloom_level(task)
    judgments['claims'] = judge.claims(task.reference_answer, slides)
    concept = None
    if lecture and lecture.instructor and judgments.get('concepts'):
        concept = lecture.instructor.concept(judgments['concepts'][0])
    judgments['rating'] = judge.rating(task, concept, slides)
    opponents = run.config.judging.get('pairwise_opponent', [])
    if opponents and not row.get('baseline'):
        # Pair at lecture/repeat level: baseline generators do not assign concept ids.
        peers = sorted((r for r in run.input_rows if not r.get('baseline')
                        and (r['deck_id'], r['condition'], r['repeat']) ==
                        (row['deck_id'], row['condition'], row['repeat'])), key=lambda r: r['item_id'])
        index = next(i for i, r in enumerate(peers) if r['item_id'] == row['item_id'])
        judgments['pairwise'] = []
        for opponent in opponents:
            rivals = sorted((r for r in run.pairwise_rows if r.get('baseline') == opponent
                             and r.get('deck_id') == row['deck_id'] and r.get('repeat') == row['repeat']
                             and r.get('revision') == row.get('revision') and r.get('language') == row.get('language')
                             and r.get('status') == 'ok' and r.get('task')
                             and r.get('item_status') == 'ok'), key=lambda r: r['item_id'])
            if not rivals:
                raise ValueError(f'No valid {opponent} questions for {row["deck_id"]} repeat {row["repeat"]}')
            rival = rivals[index % len(rivals)]
            judgments['pairwise'].append({'opponent': opponent, 'opponent_item_id': rival['item_id'],
                                          **judge.pairwise(task, rival['task'], None, lecture.deck.slides if lecture else ())})
    return judgments


def judge_sanity_unit(run, unit):
    """Planted-defect checks of the judge on one authored task from the input run."""
    row = next(r for r in run.input_rows if r['item_id'] == unit['target'])
    lecture = run.lecture_by_id.get(row['deck_id'])
    judge = Judge(run.judge_provider or run.provider, prompts=run.prompts, params=run.params_for(unit))
    task = from_dict(Task, row['task'])
    instructor = lecture.instructor if lecture else None
    concepts = instructor.concepts if instructor else ()
    concept = None
    if instructor and task.concept_id:
        concept = next((c for c in concepts if c.id == task.concept_id), None)
    if concept is None and row.get('catalog'):
        match = next((c for c in row['catalog']['concepts'] if c['id'] == task.concept_id), None)
        if match:
            from slidemate.core.types import Concept
            concept = Concept(id=match['id'], title=match['title'], definition=match.get('definition', ''), page=match.get('page', task.page or 1))
    checks = run_sanity_checks(judge, task, slides=slides_for(lecture, task) if lecture else (), concepts=concepts,
                               misconceptions=instructor.misconceptions if instructor else (), concept=concept)
    common = run.common_row(unit)
    return [schemas.judge_sanity_row(common, target_item_id=row['item_id'], checks=checks, stages=judge.stages)]

def assessment_agreement_unit(run, unit):
    records = synthetic_agreement_records() if run.smoke else run.records
    if not records:
        raise ValueError('assessment_agreement needs a dataset (or --smoke)')
    result = metrics_module.assessment_agreement(records)
    common = run.common_row(unit, deck_id='*', revision='', language='en')
    return [{**common, 'kind': 'assessment_agreement', 'metrics': result,
             'prediction_origin': 'supplied labels; this experiment does not call a model', 'synthetic_smoke': run.smoke}]

def judge_calibration_unit(run, unit):
    """Judge labels vs adjudicated human labels on the annotated sample (annotations.jsonl rows)."""
    judge = Judge(run.judge_provider or run.provider, prompts=run.prompts, params=run.params_for(unit))
    rows = []
    for lecture in run.lectures:
        path = Path(lecture.path) / 'annotations.jsonl'
        if not path.is_file():
            continue
        for annotation in read_jsonl(path):
            kind = annotation.get('metric')
            task = annotation.get('task') or {'question': annotation.get('question', ''), 'reference_answer': annotation.get('reference_answer', '')}
            if kind == 'preference':
                if not annotation.get('task_a') or not annotation.get('task_b'):
                    raise ValueError('preference annotations require task_a (SlideMate) and task_b (baseline)')
                value = judge.pairwise(annotation['task_a'], annotation['task_b'], None, lecture.deck.slides)['preferred']
                calibration([value], [annotation.get('adjudicated')], kind='preference')
            elif kind == 'bloom':
                value = judge.bloom_level(task)
            elif kind == 'concept':
                value = judge.concept_matches(task, lecture.instructor.concepts) if lecture.instructor else []
            elif kind == 'rating':
                value = judge.rating(task, None, slides_for(lecture, from_dict(Task, {**task, 'id': 'a', 'kind': 'open'})) if lecture else ())
            elif kind == 'claim':
                value = judge.claims(annotation.get('text', ''), lecture.deck.slides)
            else:
                continue
            rows.append({'lecture': lecture.id, 'metric': kind, 'judge': value, 'human': annotation.get('adjudicated'), 'id': annotation.get('id')})
    preference = [r for r in rows if r['metric'] == 'preference']
    agreement = calibration([r['judge'] for r in preference], [r['human'] for r in preference], kind='preference')
    common = run.common_row(unit, deck_id='*', revision='', language='en')
    return [{**common, 'kind': 'judge_calibration', 'rows': rows, 'preference': agreement, 'stages': judge.stages}]


def synthetic_agreement_records():
    """The smoke fixture of the first release (four synthetic rows); never real study data."""
    pairs = [('understood', 'understood', 'understood'), ('partial', 'partial', 'uncertain'),
             ('misunderstood', 'partial', 'understood'), ('misunderstood', 'misunderstood', 'misunderstood')]
    return [{'id': f'smoke-{i}', 'concept_id': 'c1', 'question': 'q', 'answer': 'a', 'language': 'en', 'kind': 'explain',
             'source': {'deck_id': 'smoke', 'revision': 'r', 'page': 1, 'quote': 'q'},
             'labels': {'annotator_a': a, 'annotator_b': b, 'adjudicated': a, 'model': m}, 'provenance': {'synthetic': True}}
            for i, (a, b, m) in enumerate(pairs, 1)]


UNIT_RUNNERS = {
    'authoring': authoring_unit,
    'baseline_authoring': baseline_authoring_unit,
    'simulate': simulate_unit,
    'practice': practice_unit,
    'judge': judge_unit,
    'judge_sanity': judge_sanity_unit,
    'assessment_agreement': assessment_agreement_unit,
    'judge_calibration': judge_calibration_unit,
}


def run_unit(run, unit):
    try:
        executor = UNIT_RUNNERS[unit['kind']]
    except KeyError:
        raise ValueError(f"Unknown unit kind {unit['kind']}") from None
    return executor(run, unit)

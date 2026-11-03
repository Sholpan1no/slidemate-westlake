"""Run an ExperimentConfig: plan deterministic units, execute them (optionally sharded over a Slurm
array), append rows to JSONL as they finish, resume by skipping finished units, and merge shards
into metrics. Every model call passes through the cache and the call recorder.
"""
from __future__ import annotations

import contextvars
import json
import platform
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from slidemate import __version__
from slidemate.core.agents.base import JSON_PARAMS, call_json, json_request
from slidemate.core.errors import CoreError, ModelOutputError
from slidemate.core.ingest import append_jsonl, read_jsonl
from slidemate.core.pipelines import PracticeContext, PracticeRunner, author_deck
from slidemate.core.policy import FULL_AUTHORING, FULL_PRACTICE, resolve_policies
from slidemate.core.prompts import DEFAULT_PROMPTS, prompt_manifest
from slidemate.core.types import Bank, Task, from_dict, to_dict
from slidemate.llm.base import ProviderError
from slidemate.llm.factory import build_provider, wrap_provider

from . import baselines as baselines_module
from . import metrics as metrics_module
from . import schemas
from .config import ExperimentConfig
from .dataset import load_dataset, record_to_task
from .evalset import load_lectures
from .judge import Judge, keyword_matches
from .simulate import (DEFAULT_PERSONA, SimulatedStudent, load_persona, simulate_concept, slides_for, tutoring_condition)

ITEM_CONTEXT = contextvars.ContextVar('slidemate_item', default=None)


def make_run_id():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]


def git_info(root):
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()
        branch = subprocess.check_output(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], cwd=root, text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True, stderr=subprocess.DEVNULL).strip())
        return {'commit': commit, 'branch': branch, 'dirty': dirty}
    except (OSError, subprocess.CalledProcessError):
        return {'commit': None, 'branch': None, 'dirty': None}


def slurm_info(env):
    keys = ('SLURM_JOB_ID', 'SLURM_ARRAY_JOB_ID', 'SLURM_ARRAY_TASK_ID', 'SLURM_ARRAY_TASK_COUNT', 'SLURMD_NODENAME', 'SLURM_JOB_GPUS', 'SLURM_CPUS_PER_TASK')
    return {k.lower().removeprefix('slurm_'): env[k] for k in keys if k in env}


# --------------------------------------------------------------------------- planning


def plan_units(config, lectures, *, dataset_records=None, input_rows=None):
    """Deterministic list of units: (unit_id, kind, fields). Order: lecture, condition/baseline, repeat, concept, student."""
    units = []
    if config.pipeline in ('authoring', 'baseline_authoring'):
        names = config.condition_names() if config.pipeline == 'authoring' else list(config.baselines)
        for lecture in lectures:
            for name in names:
                for repeat in range(config.repeats):
                    units.append({'unit_id': f'{lecture.id}|{name}|{repeat}', 'kind': config.pipeline, 'deck_id': lecture.id,
                                  'condition': name, 'repeat': repeat, 'seed': config.seed + repeat})
    elif config.pipeline in ('simulate', 'baseline_tutoring'):
        students = int(config.simulate.get('students_per_concept', 2))
        for lecture in lectures:
            if lecture.instructor is None:
                raise ValueError(f'Lecture {lecture.id} has no instructor.json; simulation needs held-out items')
            concept_ids = [c.id for c in lecture.instructor.concepts if lecture.instructor.held_out_for(c.id)]
            for name in config.condition_names():
                for repeat in range(config.repeats):
                    for concept_id in concept_ids:
                        for student in range(students):
                            units.append({'unit_id': f'{lecture.id}|{name}|{repeat}|{concept_id}|s{student}', 'kind': 'simulate',
                                          'deck_id': lecture.id, 'condition': name, 'repeat': repeat, 'seed': config.seed + repeat,
                                          'concept_id': concept_id, 'student': student})
    elif config.pipeline == 'practice':
        for record in dataset_records or []:
            for name in config.condition_names():
                units.append({'unit_id': f'{record["id"]}|{name}', 'kind': 'practice', 'deck_id': record['source']['deck_id'],
                              'condition': name, 'repeat': 0, 'seed': config.seed, 'record_id': record['id']})
    elif config.pipeline == 'judge':
        for row in input_rows or []:
            units.append({'unit_id': f'judge|{row["item_id"]}', 'kind': 'judge', 'deck_id': row['deck_id'], 'condition': row['condition'],
                          'repeat': row['repeat'], 'seed': config.seed, 'target': row['item_id']})
    elif config.pipeline in ('assessment_agreement', 'judge_calibration'):
        units.append({'unit_id': config.pipeline, 'kind': config.pipeline, 'deck_id': '*', 'condition': 'all', 'repeat': 0, 'seed': config.seed})
    limit = config.limits.get('max_items')
    return units[:limit] if limit else units


def shard_units(units, shard):
    index, count = shard
    if not 0 <= index < count:
        raise ValueError('shard index must be in [0, count)')
    return [u for i, u in enumerate(units) if i % count == index]


# --------------------------------------------------------------------------- run


class Run:
    def __init__(self, config, *, env, root, results_root, cache_root, run_id=None, shard=(0, 1), resume=True, provider=None,
                 judge_provider=None, student_provider=None, store_text=False, smoke=False):
        self.config, self.env, self.root = config, dict(env), Path(root)
        self.run_id = run_id or config.output.get('run_id') or make_run_id()
        self.run_dir = config.output_dir(results_root) / config.name / self.run_id
        self.cache_root = config.cache_dir(cache_root)
        self.shard, self.resume, self.smoke = tuple(shard), resume, smoke
        self.shard_tag = f'{self.shard[0]}of{self.shard[1]}' if self.shard[1] > 1 else 'main'
        self.prompts = DEFAULT_PROMPTS.with_overrides(config.prompts).verify()
        self.params = config.generation_params()
        self.store_text = store_text
        self.provider = self._wrap(provider or build_provider(config.provider, env=self.env), 'provider')
        self.judge_provider = self._wrap(judge_provider or (build_provider(config.judge_provider, env=self.env) if config.judge_provider else None), 'judge')
        self.student_provider = self._wrap(student_provider or (build_provider(config.student_provider, env=self.env) if config.student_provider else None), 'student')
        self.lectures = []
        self.started = time.time()
        self.counts = {'done': 0, 'failed': 0, 'skipped': 0}

    def _wrap(self, provider, role):
        if provider is None:
            return None
        self.run_dir.mkdir(parents=True, exist_ok=True)
        return wrap_provider(provider, cache_dir=self.cache_root, shard=f'{self.run_id}-{self.shard_tag}',
                             record_path=self.run_dir / f'calls.{self.shard_tag}.jsonl', run_id=self.run_id,
                             item_context=ITEM_CONTEXT, store_text=self.store_text)

    # ------------------------------------------------------------------ files
    @property
    def items_path(self):
        return self.run_dir / f'items.{self.shard_tag}.jsonl'

    @property
    def units_path(self):
        return self.run_dir / f'units.{self.shard_tag}.jsonl'

    def done_units(self):
        done = set()
        for path in self.run_dir.glob('units.*.jsonl'):
            for row in read_jsonl(path):
                done.add(row['unit_id'])
        return done

    def write_manifest(self, status, **extra):
        manifest = {'schema': 1, 'experiment': self.config.name, 'run_id': self.run_id, 'status': status,
                    'created_at': datetime.fromtimestamp(self.started, timezone.utc).isoformat(),
                    'updated_at': datetime.now(timezone.utc).isoformat(), 'pipeline': self.config.pipeline,
                    'git': git_info(self.root), 'config_sha256': self.config.sha(), 'config_path': self.config.source_path,
                    'prompts': {role: {'file': self.prompts.file(role), 'sha256': sha} for role, sha in self.prompts.hashes().items()},
                    'prompt_manifest_ok': True, 'prompt_inventory': prompt_manifest(),
                    'provider': self.provider.describe(), 'judge_provider': self.judge_provider.describe() if self.judge_provider else None,
                    'student_provider': self.student_provider.describe() if self.student_provider else None,
                    'params': self.params.to_dict(), 'seed': self.config.seed, 'repeats': self.config.repeats,
                    'conditions': {name: {'authoring': to_dict(a), 'practice': to_dict(p)} for name, (a, p) in
                                   ((n, self.config.condition_policies(n)) for n in self.config.condition_names())},
                    'python': sys.version.split()[0], 'platform': platform.platform(), 'package_version': __version__,
                    'slurm': slurm_info(self.env), 'shard': {'index': self.shard[0], 'count': self.shard[1]},
                    'synthetic_smoke': self.smoke, 'counts': dict(self.counts), **extra}
        (self.run_dir / f'manifest.{self.shard_tag}.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        (self.run_dir / 'config.resolved.json').write_text(json.dumps(self.config.resolved(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        return manifest

    # ------------------------------------------------------------------ inputs
    def load_inputs(self):
        patterns = [str(self.config.resolve_path(p)) for p in (*self.config.lectures, *self.config.decks)]
        self.lectures = load_lectures(patterns) if patterns else []
        self.lecture_by_id = {l.id: l for l in self.lectures}
        wants_dataset = self.config.dataset and not (self.smoke and self.config.pipeline == 'assessment_agreement')
        self.records = load_dataset(self.config.resolve_path(self.config.dataset)) if wants_dataset else []
        self.input_rows = []
        if self.config.input:
            source = self.config.resolve_path(self.config.input)
            source = source / 'items.jsonl' if source.is_dir() else source
            self.input_rows = [r for r in read_jsonl(source) if r.get('task')]

    # ------------------------------------------------------------------ execution
    def execute(self, *, dry_run=False, on_unit=None):
        self.load_inputs()
        units = shard_units(plan_units(self.config, self.lectures, dataset_records=self.records, input_rows=self.input_rows), self.shard)
        if dry_run:
            return units
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.write_manifest('running', units_planned=len(units))
        done = self.done_units() if self.resume else set()
        for unit in units:
            if unit['unit_id'] in done:
                self.counts['skipped'] += 1
                continue
            token = ITEM_CONTEXT.set(unit['unit_id'])
            try:
                rows = self.run_unit(unit)
                for row in rows:
                    append_jsonl(self.items_path, row)
                append_jsonl(self.units_path, {'unit_id': unit['unit_id'], 'rows': len(rows), 'at': time.time()})
                self.counts['done'] += 1
            except KeyboardInterrupt:
                self.write_manifest('interrupted', units_planned=len(units))
                raise
            except (CoreError, ProviderError, ValueError, OSError) as exc:
                row = schemas.base_row(item_id=unit['unit_id'], run_id=self.run_id, pipeline=self.config.pipeline, condition=unit['condition'],
                                       repeat=unit['repeat'], seed=unit['seed'], deck_id=unit['deck_id'], revision=self._revision(unit),
                                       language=self._language(unit), status='error', error=f'{type(exc).__name__}: {exc}')
                append_jsonl(self.items_path, {**row, 'kind': unit['kind']})
                append_jsonl(self.units_path, {'unit_id': unit['unit_id'], 'rows': 1, 'error': True, 'at': time.time()})
                self.counts['failed'] += 1
            finally:
                ITEM_CONTEXT.reset(token)
            if on_unit:
                on_unit(unit, self.counts)
        status = 'complete' if not self.counts['failed'] else 'partial'
        self.write_manifest(status, units_planned=len(units))
        if self.shard == (0, 1):
            merge(self.run_dir, config=self.config, lectures=self.lectures)
        return units

    def _revision(self, unit):
        lecture = self.lecture_by_id.get(unit['deck_id'])
        return lecture.deck.revision if lecture else ''

    def _language(self, unit):
        lecture = self.lecture_by_id.get(unit['deck_id'])
        return lecture.deck.language if lecture else (self.config.languages[0] if self.config.languages else 'en')

    def _common(self, unit, **overrides):
        kwargs = dict(item_id=unit['unit_id'], run_id=self.run_id, pipeline=self.config.pipeline, condition=unit['condition'],
                      repeat=unit['repeat'], seed=unit['seed'], deck_id=unit['deck_id'], revision=self._revision(unit),
                      language=self._language(unit))
        kwargs.update(overrides)
        return schemas.base_row(**kwargs)

    def _params(self, unit):
        return self.params if self.params.seed is None else self.params.__class__(**{**self.params.to_dict(), 'seed': unit['seed'], 'stop': self.params.stop})

    def run_unit(self, unit):
        kind = unit['kind']
        if kind == 'authoring':
            return self.run_authoring(unit)
        if kind == 'baseline_authoring':
            return self.run_baseline_authoring(unit)
        if kind == 'simulate':
            return self.run_simulate(unit)
        if kind == 'practice':
            return self.run_practice(unit)
        if kind == 'judge':
            return self.run_judge(unit)
        if kind == 'assessment_agreement':
            return self.run_assessment_agreement(unit)
        if kind == 'judge_calibration':
            return self.run_judge_calibration(unit)
        raise ValueError(f'Unknown unit kind {kind}')

    # ------------------------------------------------------------------ pipelines
    def run_authoring(self, unit):
        lecture = self.lecture_by_id[unit['deck_id']]
        authoring, _ = self.config.condition_policies(unit['condition'])
        outcome = author_deck(lecture.deck, self.provider, authoring, prompts=self.prompts, params=self._params(unit))
        catalog_ids = [c.id for c in outcome.catalog.concepts] if outcome.catalog else None
        rows = []
        for index, item in enumerate(outcome.items, 1):
            common = self._common(unit, item_id=f'{unit["unit_id"]}|{item.task.id if item.task else index}', status='ok' if item.status != 'error' else 'error',
                                  error=item.error)
            rows.append(schemas.authoring_row(common, concept_id=item.concept_id, page=item.page, task=item.task, verdicts=item.verdicts,
                                              rounds=item.rounds, item_status=item.status, stages=[], catalog_concept_ids=catalog_ids))
        if rows:
            rows[0]['stages'] = list(outcome.stages)
            rows[0]['catalog'] = to_dict(outcome.catalog) if outcome.catalog else None
            rows[0]['policy_sha'] = outcome.policy_sha
        return rows

    def run_baseline_authoring(self, unit):
        lecture = self.lecture_by_id[unit['deck_id']]
        count = int(self.config.simulate.get('questions_per_lecture') or len(FULL_AUTHORING.kinds) * FULL_AUTHORING.max_concepts)
        stages = []
        tasks = baselines_module.generate_baseline(unit['condition'], lecture, self.provider, count=count, prompts=self.prompts,
                                                   params=self._params(unit), stages=stages) if unit['condition'] != 'notebooklm' \
            else baselines_module.notebooklm(lecture, count=count)
        rows = []
        for task in tasks:
            common = self._common(unit, item_id=f'{unit["unit_id"]}|{task.id}')
            rows.append(schemas.authoring_row(common, concept_id=task.concept_id, page=task.page, task=task, verdicts=(), rounds=0,
                                              item_status='ok', stages=[], baseline=unit['condition']))
        if rows:
            rows[0]['stages'] = stages
        return rows

    def bank_for(self, lecture, seed):
        """SlideMate's questions for tutoring conditions: reviewed bank, a bank file, or authored once (cached)."""
        source = self.config.bank
        if source == 'reviewed':
            if lecture.bank is None:
                raise ValueError(f'Lecture {lecture.id} has no bank.json')
            return lecture.bank
        if source not in ('raw', '', None):
            return from_dict(Bank, json.loads(self.config.resolve_path(source).read_text(encoding='utf-8')))
        key = (lecture.id, seed)
        cache = getattr(self, '_banks', {})
        if key not in cache:
            params = self.params.__class__(**{**self.params.to_dict(), 'seed': seed, 'stop': self.params.stop})
            cache[key] = author_deck(lecture.deck, self.provider, FULL_AUTHORING, prompts=self.prompts, params=params).bank
            self._banks = cache
        return cache[key]

    def tasks_for_concept(self, lecture, bank, concept_id, condition):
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
        limit = int(self.config.simulate.get('tasks_per_concept', 3))
        return tuple(tasks[:limit])

    def run_simulate(self, unit):
        lecture = self.lecture_by_id[unit['deck_id']]
        instructor = lecture.instructor
        sim = self.config.simulate
        judge = Judge(self.judge_provider or self.provider, prompts=self.prompts, params=self._params(unit))
        personas = [load_persona(self.config.resolve_path(p) if not isinstance(p, dict) else p) for p in sim.get('personas', [])] or [load_persona(DEFAULT_PERSONA)]
        persona = next((p for p in personas if p.language == lecture.deck.language), personas[0])
        students = int(sim.get('students_per_concept', 2))
        seeded_count = round(students * float(sim.get('seeded_fraction', 0.5)))
        candidates = instructor.misconceptions_for(unit['concept_id'])
        seeded = candidates[unit['student'] % len(candidates)] if unit['student'] < seeded_count and candidates else None
        student = SimulatedStudent(self.student_provider or self.provider, persona, misconception=seeded, language=lecture.deck.language,
                                   prompts=self.prompts, params=self._params(unit), student_id=f's{unit["student"]}')
        overrides = self.config.conditions.get(unit['condition'])
        overrides = None if isinstance(overrides, str) or not overrides else overrides.get('practice') or overrides
        condition = tutoring_condition(unit['condition'], self.provider, prompts=self.prompts, params=self._params(unit), overrides=overrides)
        bank = self.bank_for(lecture, unit['seed']) if unit['condition'] not in ('notebooklm',) else None
        tasks = self.tasks_for_concept(lecture, bank, unit['concept_id'], unit['condition'])
        outcome = simulate_concept(lecture=lecture, concept_id=unit['concept_id'], tasks=tasks, condition=condition, student=student, judge=judge,
                                   max_attempts=int(sim.get('max_attempts', 3)), pretest_filter=bool(sim.get('pretest_filter', True)))
        common = self._common(unit, status='ok' if outcome['status'] == 'ok' else 'skipped', error=None if outcome['status'] == 'ok' else outcome['status'])
        row = schemas.simulate_row(common, concept_id=unit['concept_id'], student_id=student.id, persona=persona.id,
                                   seeded_misconception=seeded.id if seeded else None, tutoring=unit['condition'], pretest=outcome['pretest'],
                                   session=outcome['session'], posttest=outcome['posttest'], gains=outcome['gains'], stages=outcome['stages'])
        if outcome['status'] == 'ok':
            row['detection'] = self.detect(judge, instructor, seeded, outcome, tasks)
        return [row]

    def detect(self, judge, instructor, seeded, outcome, tasks):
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

    def run_practice(self, unit):
        record = next(r for r in self.records if r['id'] == unit['record_id'])
        _, policy = self.config.condition_policies(unit['condition'])
        task = record_to_task(record)
        lecture = self.lecture_by_id.get(record['source']['deck_id'])
        slides = slides_for(lecture, task) if lecture else ()
        runner = PracticeRunner(self.provider, policy, prompts=self.prompts, params=self._params(unit))
        ctx = PracticeContext(task, slides, record['language'])
        state = runner.attempt(ctx, runner.start(ctx), record['answer'])
        common = self._common(unit, language=record['language'])
        return [schemas.practice_row(common, task=task, answer=record['answer'], assessment=state.attempts[-1].assessment,
                                     human_labels=record['labels'], annotator_language=record['language'], stages=runner.stages)]

    def run_judge(self, unit):
        row = next(r for r in self.input_rows if r['item_id'] == unit['target'])
        lecture = self.lecture_by_id.get(row['deck_id'])
        judge = Judge(self.judge_provider or self.provider, prompts=self.prompts, params=self._params(unit))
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
        opponent = self.config.judging.get('pairwise_opponent')
        if opponent and lecture and concept is not None and row.get('baseline') != opponent:
            rivals = [t for t in baselines_module.notebooklm(lecture) if t.concept_id == concept.id] if opponent == 'notebooklm' else []
            if rivals:
                judgments['pairwise'] = {'opponent': opponent, **judge.pairwise(task, rivals[0], concept, slides)}
        common = self._common(unit)
        return [schemas.judgment_row(common, target_item_id=row['item_id'], judgments=judgments, stages=judge.stages)]

    def run_assessment_agreement(self, unit):
        records = synthetic_agreement_records() if self.smoke else self.records
        if not records:
            raise ValueError('assessment_agreement needs a dataset (or --smoke)')
        result = metrics_module.assess_agreement(records)
        common = self._common(unit, deck_id='*', revision='', language='en')
        return [{**common, 'kind': 'assessment_agreement', 'metrics': result,
                 'prediction_origin': 'supplied labels; this experiment does not call a model', 'synthetic_smoke': self.smoke}]

    def run_judge_calibration(self, unit):
        """Judge labels vs adjudicated human labels on the annotated sample (annotations.jsonl rows)."""
        judge = Judge(self.judge_provider or self.provider, prompts=self.prompts, params=self._params(unit))
        rows = []
        for lecture in self.lectures:
            path = Path(lecture.path) / 'annotations.jsonl'
            if not path.is_file():
                continue
            for annotation in read_jsonl(path):
                kind = annotation.get('metric')
                task = annotation.get('task') or {'question': annotation.get('question', ''), 'reference_answer': annotation.get('reference_answer', '')}
                if kind == 'bloom':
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
        common = self._common(unit, deck_id='*', revision='', language='en')
        return [{**common, 'kind': 'judge_calibration', 'rows': rows, 'stages': judge.stages}]


def synthetic_agreement_records():
    """The smoke fixture of the first release (four synthetic rows); never real study data."""
    pairs = [('understood', 'understood', 'understood'), ('partial', 'partial', 'uncertain'),
             ('misunderstood', 'partial', 'understood'), ('misunderstood', 'misunderstood', 'misunderstood')]
    return [{'id': f'smoke-{i}', 'concept_id': 'c1', 'question': 'q', 'answer': 'a', 'language': 'en', 'kind': 'explain',
             'source': {'deck_id': 'smoke', 'revision': 'r', 'page': 1, 'quote': 'q'},
             'labels': {'annotator_a': a, 'annotator_b': b, 'adjudicated': a, 'model': m}, 'provenance': {'synthetic': True}}
            for i, (a, b, m) in enumerate(pairs, 1)]


# --------------------------------------------------------------------------- merge and metrics


def merge(run_dir, *, config=None, lectures=None):
    """Concatenate shard files, compute metrics for the pipeline, and write metrics.json + manifest.json."""
    run_dir = Path(run_dir)
    if config is None:
        config = ExperimentConfig.from_dict(json.loads((run_dir / 'config.resolved.json').read_text(encoding='utf-8')), base_dir=str(run_dir))
    rows = []
    for name in ('items', 'calls'):
        parts = sorted(run_dir.glob(f'{name}.*.jsonl'))
        merged = run_dir / f'{name}.jsonl'
        with merged.open('w', encoding='utf-8') as out:
            for part in parts:
                if part == merged:
                    continue
                out.write(part.read_text(encoding='utf-8'))
        if name == 'items':
            rows = list(read_jsonl(merged))
    manifests = [json.loads(p.read_text(encoding='utf-8')) for p in sorted(run_dir.glob('manifest.*.json'))]
    if lectures is None and (config.lectures or config.decks):
        try:
            lectures = load_lectures([str(config.resolve_path(p)) for p in (*config.lectures, *config.decks)])
        except FileNotFoundError:
            lectures = []
    metrics = compute_metrics(rows, config, lectures or [], run_dir=run_dir)
    calls = list(read_jsonl(run_dir / 'calls.jsonl')) if (run_dir / 'calls.jsonl').is_file() else []
    metrics['calls'] = summarize_calls(calls, config.pricing)
    (run_dir / 'metrics.json').write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    combined = dict(manifests[0]) if manifests else {'experiment': config.name, 'run_id': run_dir.name}
    combined.update({'status': 'complete' if all(m.get('status') == 'complete' for m in manifests) else 'partial',
                     'shards': [m.get('shard') for m in manifests], 'items_total': len(rows),
                     'items_failed': sum(1 for r in rows if r.get('status') == 'error'),
                     'counts': unit_counts(run_dir),
                     'usage': metrics['calls'].get('usage'), 'cost_usd_estimate': metrics['calls'].get('cost_usd_estimate'),
                     'latency_ms': metrics['calls'].get('latency_ms'), 'merged_at': datetime.now(timezone.utc).isoformat()})
    (run_dir / 'manifest.json').write_text(json.dumps(combined, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return metrics


def unit_counts(run_dir):
    """Completed and failed units across every shard's resume log (robust to resumed runs)."""
    done = failed = 0
    for path in sorted(Path(run_dir).glob('units.*.jsonl')):
        for row in read_jsonl(path):
            if row.get('error'):
                failed += 1
            else:
                done += 1
    return {'done': done, 'failed': failed}


def summarize_calls(calls, pricing):
    prompt = sum(c.get('usage', {}).get('prompt_tokens') or 0 for c in calls if c.get('usage'))
    completion = sum(c.get('usage', {}).get('completion_tokens') or 0 for c in calls if c.get('usage'))
    latencies = sorted(c.get('latency_ms') or 0 for c in calls if c.get('status') == 'ok' and not c.get('cached'))
    def pct(q):
        if not latencies:
            return None
        return latencies[min(len(latencies) - 1, int(round(q * (len(latencies) - 1))))]
    cost = prompt / 1000 * float(pricing.get('prompt_per_1k', 0) or 0) + completion / 1000 * float(pricing.get('completion_per_1k', 0) or 0)
    by_tag = {}
    for c in calls:
        by_tag.setdefault(c.get('tag'), {'calls': 0, 'errors': 0, 'cached': 0})
        by_tag[c['tag']]['calls'] += 1
        by_tag[c['tag']]['errors'] += c.get('status') == 'error'
        by_tag[c['tag']]['cached'] += bool(c.get('cached'))
    return {'calls': len(calls), 'cached': sum(1 for c in calls if c.get('cached')), 'errors': sum(1 for c in calls if c.get('status') == 'error'),
            'usage': {'prompt_tokens': prompt, 'completion_tokens': completion}, 'cost_usd_estimate': round(cost, 4),
            'latency_ms': {'p50': pct(0.5), 'p95': pct(0.95)}, 'by_tag': by_tag}


def apply_judgments(rows, judgment_rows):
    """Join judgment rows back onto the authoring rows they judged (returns new dicts)."""
    by_target = {j['target_item_id']: j['judgments'] for j in judgment_rows if j.get('kind') == 'judgment'}
    out = []
    for row in rows:
        if row.get('item_id') in by_target:
            row = {**row, 'judgments': {**row.get('judgments', {}), **by_target[row['item_id']]}}
        out.append(row)
    return out


def compute_metrics(rows, config, lectures, *, run_dir=None):
    pipeline = config.pipeline
    instructor_by_deck = {l.id: l.instructor for l in lectures if l.instructor}
    summary = {'pipeline': pipeline, 'rows': len(rows), 'errors': sum(1 for r in rows if r.get('status') == 'error')}
    if pipeline in ('authoring', 'baseline_authoring'):
        summary['authoring'] = metrics_module.authoring_metrics([r for r in rows if r.get('kind') == 'authoring'], instructor_by_deck=instructor_by_deck)
    elif pipeline in ('simulate', 'baseline_tutoring'):
        sim_rows = [r for r in rows if r.get('kind') == 'simulate' and r.get('status') == 'ok']
        summary['simulate'] = metrics_module.simulate_metrics(sim_rows)
        summary['simulator_checks'] = metrics_module.simulator_checks(sim_rows) if sim_rows else None
    elif pipeline == 'practice':
        summary['assessor_vs_human'] = metrics_module.assessor_vs_human([r for r in rows if r.get('kind') == 'practice'])
    elif pipeline == 'judge':
        judged = []
        if config.input and run_dir is not None:
            source = config.resolve_path(config.input)
            source = source / 'items.jsonl' if source.is_dir() else source
            judged = apply_judgments([r for r in read_jsonl(source) if r.get('task')], rows)
            with (run_dir / 'items.judged.jsonl').open('w', encoding='utf-8') as out:
                for r in judged:
                    out.write(json.dumps(r, ensure_ascii=False) + '\n')
        summary['authoring'] = metrics_module.authoring_metrics(judged, instructor_by_deck=instructor_by_deck) if judged else None
    elif pipeline == 'assessment_agreement':
        summary['assessment_agreement'] = next((r['metrics'] for r in rows if r.get('kind') == 'assessment_agreement'), None)
    elif pipeline == 'judge_calibration':
        summary['calibration'] = next((r.get('rows') for r in rows if r.get('kind') == 'judge_calibration'), None)
    return summary


__all__ = ['Run', 'plan_units', 'shard_units', 'merge', 'compute_metrics', 'make_run_id', 'synthetic_agreement_records', 'ITEM_CONTEXT']

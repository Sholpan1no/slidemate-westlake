"""Run an ExperimentConfig: plan deterministic units, execute them (optionally sharded over a Slurm
array), append rows to JSONL as they finish, resume by skipping finished units, and hand the shard
files to `merge`. Every model call passes through the cache and the call recorder.
"""
from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import platform
import subprocess
import sys
import time
import uuid
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from slidemate import __version__
from slidemate.core.errors import CoreError
from slidemate.core.ingest import append_jsonl, read_jsonl
from slidemate.core.prompts import DEFAULT_PROMPTS, prompt_manifest
from slidemate.core.types import to_dict
from slidemate.llm.base import ProviderError
from slidemate.llm.factory import build_provider, wrap_provider

from . import schemas
from .dataset import load_dataset
from .evalset import load_lectures
from .merge import compute_metrics, merge  # noqa: F401  (re-exported for callers of runner.merge)
from .units import ITEM_CONTEXT_NAME, run_unit, synthetic_agreement_records  # noqa: F401  (re-exported)

log = logging.getLogger('slidemate.experiments')
ITEM_CONTEXT = contextvars.ContextVar(ITEM_CONTEXT_NAME, default=None)

def make_run_id():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]


def git_info(root):
    try:
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
        branch = subprocess.check_output(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
        dirty = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=root, text=True, stderr=subprocess.DEVNULL, timeout=5).strip())
        return {'commit': commit, 'branch': branch, 'dirty': dirty}
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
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
    elif config.pipeline in ('judge', 'judge_sanity'):
        for row in input_rows or []:
            units.append({'unit_id': f'{config.pipeline}|{row["item_id"]}', 'kind': config.pipeline, 'deck_id': row['deck_id'], 'condition': row['condition'],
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
                 judge_provider=None, second_judge_provider=None, student_provider=None, store_text=False, smoke=False):
        self.config, self.env, self.root = config, dict(env), Path(root)
        self.run_id = run_id or config.output.get('run_id') or make_run_id()
        self.run_dir = config.output_dir(results_root) / config.name / self.run_id
        self.cache_root = config.cache_dir(cache_root)
        self.shard, self.resume, self.smoke = tuple(shard), resume, smoke
        self.shard_tag = f'{self.shard[0]}of{self.shard[1]}' if self.shard[1] > 1 else 'main'
        prompt_roles = tuple({'plain_llm': 'baseline_plain', 'bloom_cot': 'baseline_bloom_cot'}[name]
                             for name in config.baselines if name != 'notebooklm') if config.pipeline == 'baseline_authoring' else None
        self.prompts = DEFAULT_PROMPTS.with_overrides(config.prompts).verify(prompt_roles)
        self.params = config.generation_params()
        self.store_text = store_text
        self.provider = self._wrap(provider or build_provider(config.provider, env=self.env), 'provider')
        self.judge_provider = self._wrap(judge_provider or (build_provider(config.judge_provider, env=self.env) if config.judge_provider else None), 'judge')
        self.student_provider = self._wrap(student_provider or (build_provider(config.student_provider, env=self.env) if config.student_provider else None), 'student')
        self.second_judge_provider = self._wrap(second_judge_provider or (build_provider(config.second_judge_provider, env=self.env) if config.second_judge_provider else None), 'judge2')
        self.lectures = []
        self.banks = {}                # (lecture id, seed) → Bank authored for tutoring conditions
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
        self.status = status
        manifest = {'schema': 1, 'experiment': self.config.name, 'run_id': self.run_id, 'status': status,
                    'created_at': datetime.fromtimestamp(self.started, timezone.utc).isoformat(),
                    'updated_at': datetime.now(timezone.utc).isoformat(), 'pipeline': self.config.pipeline,
                    'git': git_info(self.root), 'config_sha256': self.config.sha(), 'config_path': self.config.source_path,
                    'prompts': {role: {'file': self.prompts.file(role), 'sha256': sha} for role, sha in self.prompts.hashes().items()},
                    'prompt_manifest_ok': True, 'prompt_inventory': prompt_manifest(),
                    'provider': self.provider.describe(), 'judge_provider': self.judge_provider.describe() if self.judge_provider else None,
                    'student_provider': self.student_provider.describe() if self.student_provider else None,
                    'second_judge_provider': self.second_judge_provider.describe() if self.second_judge_provider else None,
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
        corpus_manifest = self.config.simulate.get('corpus_manifest') if self.config.pipeline == 'baseline_authoring' else None
        if corpus_manifest:
            manifest = json.loads(self.config.resolve_path(corpus_manifest).read_text(encoding='utf-8'))
            expected = {row['lecture_id']: row for row in manifest['lectures']}
            selected = set(self.lecture_by_id)
            allow_subset = bool(self.config.simulate.get('allow_corpus_subset', False))
            valid_selection = selected <= set(expected) if allow_subset else selected == set(expected)
            if len(expected) != len(manifest['lectures']) or not valid_selection:
                raise ValueError('Baseline lectures differ from the frozen corpus manifest')
            for lecture in self.lectures:
                row = expected[lecture.id]
                if row.get('source_filename'):
                    source = Path(row['source_pdf_path'])
                    if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != row['source_sha256']:
                        raise ValueError(f'Original PDF missing or changed for {lecture.id}')
                deck_path = self.root / row['deck_path']
                if Path(lecture.path).resolve() != deck_path.parent.resolve():
                    raise ValueError(f'Baseline deck path differs for {lecture.id}')
                if hashlib.sha256(deck_path.read_bytes()).hexdigest() != row['deck_sha256']:
                    raise ValueError(f'Baseline deck hash differs for {lecture.id}')
                if len(lecture.deck.slides) != row['pages']:
                    raise ValueError(f'Baseline page count differs for {lecture.id}')
                if self.config.simulate.get('include_images'):
                    for slide in lecture.deck.slides:
                        if slide.image is None or hashlib.sha256(slide.image.payload()).hexdigest() != slide.image.sha256:
                            raise ValueError(f'Baseline image missing or changed for {lecture.id}:{slide.page}')
        wants_dataset = self.config.dataset and not (self.smoke and self.config.pipeline == 'assessment_agreement')
        self.records = load_dataset(self.config.resolve_path(self.config.dataset)) if wants_dataset else []
        self.pairwise_rows = []
        if self.config.judging.get('pairwise_opponent'):
            source = self.config.resolve_path(self.config.judging['pairwise_input'])
            source = source / 'items.jsonl' if source.is_dir() else source
            self.pairwise_rows = list(read_jsonl(source))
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
        handler = self._log_handler()
        try:
            return self._execute(units, on_unit)
        finally:
            log.removeHandler(handler)
            handler.close()

    def _execute(self, units, on_unit):
        log.info('run %s shard %s: %d units planned', self.run_id, self.shard_tag, len(units))
        self.write_manifest('running', units_planned=len(units))
        done = self.done_units() if self.resume else set()
        for unit in units:
            if unit['unit_id'] in done:
                self.counts['skipped'] += 1
                continue
            token = ITEM_CONTEXT.set(unit['unit_id'])
            started = time.monotonic()
            try:
                rows = run_unit(self, unit)
                for row in rows:
                    append_jsonl(self.items_path, row)
                # Pipelines can return explicit error rows without raising.
                # Finishing the loop must not turn those failures into success.
                failed = not rows or any(row.get('status') == 'error' for row in rows)
                append_jsonl(self.units_path, {'unit_id': unit['unit_id'], 'rows': len(rows), 'at': time.time(), 'error': failed})
                self.counts['failed' if failed else 'done'] += 1
                log.log(logging.ERROR if failed else logging.INFO,
                        'unit %s: %d rows in %.1fs%s', unit['unit_id'], len(rows),
                        time.monotonic() - started, ' (contains failures)' if failed else '')
            except KeyboardInterrupt:
                self.write_manifest('interrupted', units_planned=len(units))
                raise
            except (CoreError, ProviderError, ValueError, OSError) as exc:
                log.error('unit %s failed: %s: %s', unit['unit_id'], type(exc).__name__, exc)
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
        # An empty plan means no experiment work was executed.  Reporting that
        # shard as complete makes a misconfigured lecture/input path look like
        # successful zero-evidence research, so preserve an explicit partial
        # status until at least one unit has been planned.
        # Resume skips previously recorded units, including failures. Their
        # persisted outcomes still determine whether this shard is complete.
        prior_failures = self.units_path.exists() and any(r.get('error') for r in read_jsonl(self.units_path))
        status = 'complete' if units and not self.counts['failed'] and not prior_failures else 'partial'
        self.write_manifest(status, units_planned=len(units))
        log.info('run %s shard %s %s: %s', self.run_id, self.shard_tag, status, self.counts)
        if self.shard == (0, 1):
            merge(self.run_dir, config=self.config, lectures=self.lectures)
        return units

    def _log_handler(self):
        """Append this shard's log to the run directory (log.<shard>.txt) for the duration of execute()."""
        handler = logging.FileHandler(self.run_dir / f'log.{self.shard_tag}.txt', encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        handler.setLevel(logging.INFO)
        log.addHandler(handler)
        if log.level == logging.NOTSET:
            log.setLevel(logging.INFO)
        return handler

    def _revision(self, unit):
        lecture = self.lecture_by_id.get(unit['deck_id'])
        return lecture.deck.revision if lecture else ''

    def _language(self, unit):
        lecture = self.lecture_by_id.get(unit['deck_id'])
        return lecture.deck.language if lecture else (self.config.languages[0] if self.config.languages else 'en')

    def common_row(self, unit, **overrides):
        kwargs = dict(item_id=unit['unit_id'], run_id=self.run_id, pipeline=self.config.pipeline, condition=unit['condition'],
                      repeat=unit['repeat'], seed=unit['seed'], deck_id=unit['deck_id'], revision=self._revision(unit),
                      language=self._language(unit))
        kwargs.update(overrides)
        return schemas.base_row(**kwargs)

    def params_for(self, unit):
        """Decoding parameters for one unit: the configured params with the unit's seed."""
        return self.params if self.params.seed is None else replace(self.params, seed=unit['seed'])


__all__ = ['Run', 'plan_units', 'shard_units', 'merge', 'compute_metrics', 'make_run_id', 'synthetic_agreement_records', 'ITEM_CONTEXT', 'log']

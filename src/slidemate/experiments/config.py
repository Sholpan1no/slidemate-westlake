"""Experiment definitions: a JSON file → ExperimentConfig with ${VAR} expansion and a stable hash.

A config names the pipeline, the decks or lectures, the model provider(s), decoding params, the
conditions (ablation names or policy overrides), repeats and seeds, caching and output locations.
Unknown keys are rejected so a typo cannot silently change an experiment.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

from slidemate.core.policy import ABLATIONS, resolve_policies
from slidemate.llm.base import GenerationParams

PIPELINES = ('authoring', 'practice', 'simulate', 'baseline_authoring', 'baseline_tutoring', 'judge', 'judge_sanity',
             'assessment_agreement', 'judge_calibration')
_VAR = re.compile(r'\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}')


def expand(value, env):
    """Expand ${VAR} and ${VAR:-default} inside strings, recursively through dicts and lists."""
    if isinstance(value, str):
        def sub(match):
            name, default = match.group(1), match.group(2)
            if name in env and env[name] != '':
                return env[name]
            if default is not None:
                return default
            raise ValueError(f'Environment variable {name} is not set and has no default')
        return _VAR.sub(sub, value)
    if isinstance(value, dict):
        return {k: expand(v, env) for k, v in value.items()}
    if isinstance(value, list):
        return [expand(v, env) for v in value]
    return value


@dataclass(frozen=True)
class ExperimentConfig:
    name: str
    pipeline: str
    schema: int = 1
    description: str = ''
    decks: tuple = ()                 # ingested deck directories or globs (deck.json inside)
    lectures: tuple = ()              # evaluation-set directories (deck.json + instructor.json)
    languages: tuple = ('en',)
    repeats: int = 1
    seed: int = 0
    provider: dict = field(default_factory=lambda: {'kind': 'mock'})
    judge_provider: dict | None = None
    second_judge_provider: dict | None = None   # a second model family; the judge pipeline reports inter-judge agreement
    student_provider: dict | None = None
    params: dict = field(default_factory=dict)
    conditions: dict = field(default_factory=lambda: {'full': {}})
    baselines: tuple = ()
    simulate: dict = field(default_factory=dict)
    bank: str = 'raw'                 # raw | reviewed | <path to a bank.json>
    dataset: str | None = None
    input: str | None = None          # judge pipeline: a finished run directory (or its items.jsonl) to judge
    judging: dict = field(default_factory=dict)   # pairwise_opponent: baseline names; pairwise_input: finished baseline run
    prompts: dict = field(default_factory=dict)
    cache: dict = field(default_factory=lambda: {'enabled': True, 'dir': None})
    output: dict = field(default_factory=lambda: {'dir': None, 'run_id': None})
    limits: dict = field(default_factory=lambda: {'max_items': None})
    pricing: dict = field(default_factory=lambda: {'prompt_per_1k': 0.0, 'completion_per_1k': 0.0})
    source_path: str | None = field(default=None, compare=False)
    base_dir: str | None = field(default=None, compare=False)

    # ------------------------------------------------------------------ construction
    @classmethod
    def from_dict(cls, data, *, env=None, base_dir=None, source_path=None):
        env = dict(env or {})
        if not isinstance(data, dict):
            raise ValueError('Experiment config must be a JSON object')
        data = expand(data, env)
        known = {f.name for f in fields(cls)} - {'source_path', 'base_dir'}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f'Unknown config keys: {sorted(unknown)}')
        for required in ('name', 'pipeline'):
            if not isinstance(data.get(required), str) or not data[required].strip():
                raise ValueError(f'Config needs a non-empty "{required}"')
        if data['pipeline'] not in PIPELINES:
            raise ValueError(f'Unknown pipeline {data["pipeline"]!r}; choose one of {PIPELINES}')
        for key in ('decks', 'lectures', 'languages', 'baselines'):
            if key in data:
                if not isinstance(data[key], list) or not all(isinstance(x, str) for x in data[key]):
                    raise ValueError(f'"{key}" must be a list of strings')
                data[key] = tuple(data[key])
        for key in ('provider', 'judge_provider', 'second_judge_provider', 'student_provider', 'params', 'conditions', 'simulate', 'judging', 'prompts', 'cache', 'output', 'limits', 'pricing'):
            if key in data and data[key] is not None and not isinstance(data[key], dict):
                raise ValueError(f'"{key}" must be an object')
        judging = data.get('judging') or {}
        if 'pairwise_opponent' in judging:
            from .baselines import QUESTION_BASELINES
            opponents = judging['pairwise_opponent']
            if not isinstance(opponents, list) or not opponents or not all(isinstance(x, str) for x in opponents):
                raise ValueError('judging.pairwise_opponent must be a non-empty list of baseline names (legacy strings are rejected)')
            if len(set(opponents)) != len(opponents) or set(opponents) - set(QUESTION_BASELINES):
                raise ValueError('judging.pairwise_opponent contains duplicate or unknown baseline names')
            if not isinstance(judging.get('pairwise_input'), str) or not judging['pairwise_input'].strip():
                raise ValueError('judging.pairwise_input must name a finished baseline run or items.jsonl')
        if 'conditions' in data:
            for name, overrides in data['conditions'].items():
                if not isinstance(overrides, (str, dict)):
                    raise ValueError(f'Condition {name} must be an ablation name or an object of overrides')
                resolve_policies(overrides)
        if int(data.get('repeats', 1)) < 1:
            raise ValueError('repeats must be >= 1')
        config = cls(**data, source_path=source_path, base_dir=base_dir)
        config.generation_params()
        return config

    @classmethod
    def from_file(cls, path, *, env=None):
        # Keep the lexical absolute path as the config base.  ``Path.resolve``
        # canonicalizes macOS ``/var`` through ``/private/var``, which makes
        # relative paths compare differently from the path supplied by the
        # caller and can change recorded provenance.  Symlink resolution is
        # unnecessary for config-relative assets.
        path = Path(path).expanduser().absolute()
        return cls.from_dict(json.loads(path.read_text(encoding='utf-8')), env=env, base_dir=str(path.parent), source_path=str(path))

    # ------------------------------------------------------------------ derived values
    def resolved(self):
        """Canonical JSON-compatible dict (what the run manifest records and hashes)."""
        out = {}
        for f in fields(self):
            if f.name in ('source_path', 'base_dir'):
                continue
            value = getattr(self, f.name)
            out[f.name] = list(value) if isinstance(value, tuple) else value
        return out

    def sha(self):
        return hashlib.sha256(json.dumps(self.resolved(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def generation_params(self):
        allowed = {f.name for f in fields(GenerationParams)}
        unknown = set(self.params) - allowed
        if unknown:
            raise ValueError(f'Unknown params: {sorted(unknown)}')
        values = dict(self.params)
        if 'stop' in values:
            values['stop'] = tuple(values['stop'])
        if 'seed' not in values:
            values['seed'] = self.seed
        return GenerationParams(**values)

    def with_overrides(self, **sections):
        """A copy with top-level sections replaced (dict sections are merged shallowly)."""
        data = self.resolved()
        for key, value in sections.items():
            data[key] = {**data[key], **value} if isinstance(value, dict) and isinstance(data.get(key), dict) else value
        return ExperimentConfig.from_dict(data, base_dir=self.base_dir, source_path=self.source_path)

    def condition_policies(self, name):
        return resolve_policies(self.conditions[name])

    def condition_names(self):
        return list(self.conditions)

    def resolve_path(self, value):
        """Paths in a config are relative to the config file's directory."""
        path = Path(value).expanduser()
        if not path.is_absolute() and self.base_dir:
            path = Path(self.base_dir) / path
        return path

    def output_dir(self, default):
        """Where runs go: the config's `output.dir` (relative to the config file) or the given default."""
        configured = self.output.get('dir')
        return self.resolve_path(configured).resolve() if configured else Path(default).expanduser()

    def cache_dir(self, default):
        if not self.cache.get('enabled', True):
            return None
        configured = self.cache.get('dir')
        return self.resolve_path(configured).resolve() if configured else Path(default).expanduser()


__all__ = ['ExperimentConfig', 'PIPELINES', 'ABLATIONS', 'expand']

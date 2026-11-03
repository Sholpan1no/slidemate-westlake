"""Versioned prompt files; SHA-256 hashes identify the exact text a run used.

Prompt bytes are never edited in place: a change is a new `.vN.txt` file plus a manifest entry.
"""
import hashlib
import json
from dataclasses import dataclass, field, replace
from importlib.resources import files

from ..errors import PromptIntegrityError


def _resource(name):
    if '/' in name or '\\' in name or not name.endswith('.txt'):
        raise ValueError('Use a named prompt file')
    return files(__package__).joinpath(name)


def load_prompt(name):
    return _resource(name).read_text(encoding='utf-8')


def prompt_sha(name):
    return hashlib.sha256(load_prompt(name).encode()).hexdigest()


def manifest():
    return json.loads(files(__package__).joinpath('manifest.json').read_text(encoding='utf-8'))


def prompt_manifest():
    """Current hashes of every prompt listed in manifest.json (does not compare them)."""
    return {name: prompt_sha(name) for name in sorted(manifest()['sha256'])}


def verify_manifest(names=None):
    """Compare the listed prompts against the committed hashes; raise on any drift.

    Returns the verified {name: sha256} mapping.
    """
    expected = manifest()['sha256']
    names = sorted(expected) if names is None else list(names)
    verified = {}
    for name in names:
        if name not in expected:
            raise PromptIntegrityError(f'Prompt {name} is not listed in manifest.json')
        actual = prompt_sha(name)
        if actual != expected[name]:
            raise PromptIntegrityError(f'Prompt {name} does not match its manifest hash')
        verified[name] = actual
    return verified


# Agent roles of the paper (Section 3) and the prompt file each one uses by default.
PAPER_ROLES = ('curator', 'questioner', 'critic', 'assessor', 'tutor_hint', 'tutor_explanation',
               'student', 'judge_concept', 'judge_bloom', 'judge_claims', 'judge_rating',
               'judge_pairwise', 'judge_misconception', 'judge_answer', 'judge_leakage', 'judge_expresses',
               'baseline_plain', 'baseline_bloom_cot', 'baseline_tutor_prompt')
# Roles of the app's visual (snapshot) practice, kept for the browser workflow.
VISUAL_ROLES = ('visual_curator', 'visual_questioner', 'visual_critic', 'visual_assessor', 'visual_tutor')

DEFAULT_FILES = {
    'curator': 'curator.v1.txt', 'questioner': 'questioner.v1.txt', 'critic': 'critic.v1.txt',
    'assessor': 'assessor.v1.txt', 'tutor_hint': 'tutor-hint.v1.txt', 'tutor_explanation': 'tutor-explanation.v1.txt',
    'student': 'student.v1.txt',
    'judge_concept': 'judge-concept.v1.txt', 'judge_bloom': 'judge-bloom.v1.txt', 'judge_claims': 'judge-claims.v1.txt',
    'judge_rating': 'judge-rating.v1.txt', 'judge_pairwise': 'judge-pairwise.v1.txt',
    'judge_misconception': 'judge-misconception.v1.txt', 'judge_answer': 'judge-answer.v1.txt',
    'judge_leakage': 'judge-leakage.v1.txt', 'judge_expresses': 'judge-expresses.v1.txt',
    'baseline_plain': 'baseline-plain.v1.txt', 'baseline_bloom_cot': 'baseline-bloom-cot.v1.txt',
    'baseline_tutor_prompt': 'baseline-tutor-prompt.v1.txt',
    'visual_curator': 'socratic-curator.v1.txt', 'visual_questioner': 'socratic-questioner.v1.txt',
    'visual_critic': 'socratic-critic.v1.txt', 'visual_assessor': 'socratic-assessor.v1.txt',
    'visual_tutor': 'socratic-tutor.v1.txt',
    # Legacy reviewed-bank prompts still served by the app.
    'bank_system': 'learning-system.v1.txt', 'bank_extract': 'learning-extract.v1.txt', 'bank_assess': 'learning-assess.v1.txt',
}


@dataclass(frozen=True)
class PromptSet:
    """Role → prompt file mapping. Experiments override roles to test new prompt versions."""
    files: dict = field(default_factory=lambda: dict(DEFAULT_FILES))
    verified: bool = False

    def with_overrides(self, overrides):
        unknown = set(overrides) - set(self.files)
        if unknown:
            raise ValueError(f'Unknown prompt roles: {sorted(unknown)}')
        return replace(self, files={**self.files, **overrides}, verified=False)

    def file(self, role):
        try:
            return self.files[role]
        except KeyError:
            raise ValueError(f'Unknown prompt role: {role}') from None

    def text(self, role):
        return load_prompt(self.file(role))

    def sha(self, role):
        return prompt_sha(self.file(role))

    def hashes(self, roles=None):
        return {role: self.sha(role) for role in (roles or sorted(self.files))}

    def verify(self, roles=None):
        verify_manifest(sorted({self.file(r) for r in (roles or self.files)}))
        return replace(self, verified=True)


DEFAULT_PROMPTS = PromptSet()

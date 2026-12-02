"""The paper's data model as frozen dataclasses, with JSON (de)serialisation.

Naming follows Section 3 of the manuscript: a Deck of Slides goes to the Curator, which builds a
Catalog of Concepts with Evidence quotes; the Questioner drafts Tasks with rubric Criteria and
anticipated Misconceptions; the Critic returns a CriticVerdict; the Assessor returns an
Assessment; the Tutor returns Hints and an Explanation; practice is tracked as a PracticeState.
"""
from __future__ import annotations

import base64
import dataclasses
import enum
import hashlib
import types as _types
import typing
from dataclasses import dataclass, field
from pathlib import Path

from .labels import CriterionStatus, Label, parse_criterion_status, parse_label

# --------------------------------------------------------------------------- serialisation


def to_dict(value):
    """Recursively convert dataclasses, enums, tuples and paths to JSON-compatible values.

    Binary image payloads are dropped; only their digest and optional path survive.
    """
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        out = {}
        for f in dataclasses.fields(value):
            if f.metadata.get('transient'):
                continue
            out[f.name] = to_dict(getattr(value, f.name))
        return out
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [to_dict(v) for v in value]
    if isinstance(value, dict):
        return {str(k): to_dict(v) for k, v in value.items()}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return None
    return value


def _unwrap_optional(hint):
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is _types.UnionType:
        args = [a for a in typing.get_args(hint) if a is not type(None)]
        return args[0] if len(args) == 1 else hint, True
    return hint, False


def from_dict(cls, data):
    """Inverse of to_dict for the dataclasses in this module (tuples, enums, nested, optional)."""
    if data is None:
        return None
    if isinstance(cls, str):
        cls = globals()[cls]
    hints = typing.get_type_hints(cls)
    kwargs = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        kwargs[f.name] = _coerce(hints[f.name], data[f.name])
    return cls(**kwargs)


def _coerce(hint, value):
    hint, optional = _unwrap_optional(hint)
    if value is None:
        return None
    origin = typing.get_origin(hint)
    if origin is tuple:
        (item, *_rest) = typing.get_args(hint) or (typing.Any,)
        return tuple(_coerce(item, v) for v in value)
    if origin in (list,):
        (item,) = typing.get_args(hint) or (typing.Any,)
        return [_coerce(item, v) for v in value]
    if origin is dict or hint is dict:
        return dict(value)
    if isinstance(hint, type) and issubclass(hint, enum.Enum):
        if hint is Label:
            return parse_label(value)
        if hint is CriterionStatus:
            return parse_criterion_status(value)
        return hint(value)
    if dataclasses.is_dataclass(hint):
        return from_dict(hint, value)
    if hint is Path:
        return Path(value)
    return value


# --------------------------------------------------------------------------- lecture inputs


@dataclass(frozen=True)
class ImageRef:
    """A slide image: bytes in memory (experiments) or a path (ingested decks), plus its digest."""
    sha256: str
    mime: str
    width: int = 0
    height: int = 0
    path: str | None = None
    data: bytes | None = field(default=None, repr=False, compare=False, metadata={'transient': True})

    @classmethod
    def from_bytes(cls, data, mime, width=0, height=0, path=None):
        return cls(hashlib.sha256(data).hexdigest(), mime, width, height, path, data)

    @classmethod
    def from_data_url(cls, data_url, width=0, height=0):
        head, _, payload = data_url.partition(',')
        if not head.startswith('data:') or ';base64' not in head:
            raise ValueError('Expected a base64 data URL')
        mime = head[5:].split(';', 1)[0]
        return cls.from_bytes(base64.b64decode(payload), mime, width, height)

    def payload(self):
        if self.data is not None:
            return self.data
        if self.path:
            return Path(self.path).read_bytes()
        raise ValueError('ImageRef carries neither bytes nor a path')

    def data_url(self):
        return f'data:{self.mime};base64,' + base64.b64encode(self.payload()).decode('ascii')


@dataclass(frozen=True)
class Slide:
    page: int
    title: str
    text: str
    notes: str = ''
    transcript: str = ''           # optional aligned transcript segment (paper Section 3)
    image: ImageRef | None = None
    thumbnail: ImageRef | None = None

    def grounding_text(self):
        """Everything a Curator quote may come from: text, notes and transcript."""
        return '\n'.join(part for part in (self.text, self.notes, self.transcript) if part)


@dataclass(frozen=True)
class Deck:
    id: str
    revision: str                  # sha256 of the source bytes; catalog and bank pin this
    title: str
    language: str                  # 'en' | 'zh'
    slides: tuple[Slide, ...]
    source: dict = field(default_factory=dict)   # {'format': 'pdf'|'html'|'json', 'path': ..., 'sha256': ...}

    def slide(self, page):
        for s in self.slides:
            if s.page == page:
                return s
        raise KeyError(page)

    def slides_for_pages(self, pages):
        """Existing slides for the given page numbers, in page order, without duplicates."""
        wanted = {p for p in pages if p is not None}
        return tuple(s for s in self.slides if s.page in wanted)

    def text_budget(self):
        return sum(len(s.grounding_text()) for s in self.slides)


# --------------------------------------------------------------------------- authoring outputs


@dataclass(frozen=True)
class Evidence:
    page: int
    quote: str


@dataclass(frozen=True)
class Misconception:
    """An instructor-listed or anticipated misconception, phrased as a belief."""
    id: str
    statement: str
    concept_id: str | None = None


@dataclass(frozen=True)
class Concept:
    id: str
    title: str
    definition: str
    page: int
    evidence: tuple[Evidence, ...] = ()
    objective: str = ''
    context_pages: tuple[int, ...] = ()  # explicitly required sources, independent of quote limit
    context_rationale: str = ''
    task_kinds: tuple[str, ...] = ()  # ordered source-supported kinds, fixed before drafting
    kind_rationale: str = ''


@dataclass(frozen=True)
class Catalog:
    deck_id: str
    revision: str
    concepts: tuple[Concept, ...]
    reviewed: bool = False         # True once an instructor has edited/approved it

    def concept(self, concept_id):
        for c in self.concepts:
            if c.id == concept_id:
                return c
        raise KeyError(concept_id)


@dataclass(frozen=True)
class Criterion:
    label: str
    expected: str


@dataclass(frozen=True)
class Option:
    """A multiple-choice option (only for the -Open ablation)."""
    id: str
    text: str
    correct: bool = False


class TaskKind(str, enum.Enum):
    EXPLAIN = 'explain'
    APPLY = 'apply'
    COUNTEREXAMPLE = 'counterexample'
    CONTRAST = 'contrast'          # discriminate the concept from a neighbouring one (contrasting cases)
    DIAGNOSE = 'diagnose'          # find and fix the planted error in a worked solution (erroneous examples)
    RECALL = 'recall'              # baselines and datasets may contain recall items
    OPEN = 'open'                  # untyped open question (question-generation baselines)
    MCQ = 'mcq'                    # -Open ablation

    def __str__(self):
        return self.value


BLOOM_LEVELS = ('remember', 'understand', 'apply', 'analyze', 'evaluate', 'create')
APPLY_OR_ABOVE = BLOOM_LEVELS[2:]


@dataclass(frozen=True)
class Task:
    id: str
    kind: TaskKind
    question: str
    reference_answer: str                       # private: never shown before unlock
    concept_id: str | None = None
    page: int | None = None
    bloom: str | None = None                    # one of BLOOM_LEVELS
    rubric: tuple[Criterion, ...] = ()
    anticipated_misconceptions: tuple[Misconception, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    hints: tuple[str, ...] = ()                 # pre-authored hints (reviewed bank); Tutor may generate instead
    options: tuple[Option, ...] = ()            # MCQ only
    stimulus: str = ''                          # diagnose only: the worked solution containing the planted error
    planted_misconception_id: str | None = None  # diagnose only: which anticipated misconception the stimulus commits
    flagged: bool = False                       # Critic still failing after revision rounds
    critique: str = ''                          # last Critic feedback, for the instructor
    math_certificate: dict | None = None        # private machine-checkable claims, never student-facing

    def pages(self):
        """The task's page plus every page its evidence cites."""
        return [self.page, *(e.page for e in self.evidence)]

    def public_view(self):
        """Fields a student may see before unlocking the explanation."""
        return {'id': self.id, 'kind': self.kind.value, 'question': self.question, 'page': self.page, 'bloom': self.bloom,
                'stimulus': self.stimulus, 'options': [{'id': o.id, 'text': o.text} for o in self.options]}


@dataclass(frozen=True)
class Bank:
    """A question bank for one deck revision under one authoring policy."""
    deck_id: str
    revision: str
    tasks: tuple[Task, ...]
    policy_sha: str = ''
    reviewed: bool = False

    def task(self, task_id):
        for t in self.tasks:
            if t.id == task_id:
                return t
        raise KeyError(task_id)


@dataclass(frozen=True)
class CriticVerdict:
    """The Pedagogy Critic's four checks (paper Section 3.1)."""
    passed: bool
    bloom_ok: bool = True          # answering requires the target Bloom level, not recall
    own_words_ok: bool = True      # the student must explain in their own words
    diagnostic_ok: bool = True     # a wrong answer would reveal a specific misconception
    grounded_ok: bool = True       # every claim is supported by the cited evidence
    feedback: str = ''
    raw: str = ''


@dataclass(frozen=True)
class AuthoredItem:
    """One authoring outcome for a concept (or a slide when the catalog is bypassed)."""
    concept_id: str | None
    page: int | None
    task: Task | None
    verdicts: tuple[CriticVerdict, ...] = ()
    rounds: int = 0
    status: str = 'ok'             # ok | flagged | invalid | unusable | error
    error: str | None = None
    history: tuple[dict, ...] = ()  # drafts, revisions, verdicts and failures in order


# --------------------------------------------------------------------------- practice


@dataclass(frozen=True)
class CriterionResult:
    index: int
    status: CriterionStatus
    quote: str = ''


@dataclass(frozen=True)
class Assessment:
    label: Label
    criteria: tuple[CriterionResult, ...] = ()
    misconception_id: str | None = None         # the anticipated misconception that matched
    quote: str = ''                             # exact span of the answer revealing it
    feedback: str = ''                          # what is correct and what is missing; no answer
    focus: str = ''                             # private note for the Tutor
    raw: str = ''


@dataclass(frozen=True)
class Hint:
    index: int                                  # 1-based
    text: str
    kind: str = ''                              # evidence | cue | partial_step


@dataclass(frozen=True)
class Explanation:
    text: str
    source: str = 'tutor'                       # tutor | reference


@dataclass(frozen=True)
class Turn:
    role: str                                   # student | assessor | tutor | system
    kind: str                                   # attempt | feedback | hint | explanation | reference | probe | control
    text: str


@dataclass(frozen=True)
class Attempt:
    index: int                                  # 1-based
    answer: str
    assessment: Assessment
    response: tuple[Turn, ...] = ()             # what the student saw after this attempt


@dataclass(frozen=True)
class PracticeState:
    """Immutable practice progress for one task; policy functions return new states."""
    task_id: str
    attempts: tuple[Attempt, ...] = ()
    hints_used: int = 0
    exposed: bool = False                       # worked explanation has been shown
    gave_up: bool = False
    turns: tuple[Turn, ...] = ()                # full transcript in order
    hint_after_attempt: int = 0                 # at most one hint per substantive attempt

    @property
    def label(self):
        return self.attempts[-1].assessment.label if self.attempts else None

    @property
    def attempt_count(self):
        return len(self.attempts)

    def normalized_answers(self):
        return {' '.join(a.answer.casefold().split()) for a in self.attempts}



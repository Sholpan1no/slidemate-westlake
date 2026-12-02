"""Design choices of the paper as configuration, so every ablation is a flag rather than a code edit.

Section 4.2 of the manuscript defines seven ablations. Five affect authoring: -Critic, -Bloom,
-Open (multiple choice only), -Catalog (no Curator; draft from the slides) and -Evidence (no
evidence spans). Two affect practice: -Try-first (worked explanation before the first attempt,
feedback and hints kept) and -Feedback (try-first kept, but each attempt is answered with the
reference answer instead of feedback and hints). Answer-first switches both practice choices off.
"""
import hashlib
import json
from dataclasses import dataclass, replace

from .errors import InputError, PolicyError
from .labels import Label
from .types import BLOOM_LEVELS, TaskKind, to_dict

CLASSIC_KINDS = (TaskKind.EXPLAIN.value, TaskKind.APPLY.value, TaskKind.COUNTEREXAMPLE.value)
DEFAULT_KINDS = CLASSIC_KINDS + (TaskKind.CONTRAST.value, TaskKind.DIAGNOSE.value)
OPEN_KINDS = DEFAULT_KINDS
DEFAULT_BLOOM_MIX = ('apply', 'analyze', 'evaluate')


def _sha(obj):
    return hashlib.sha256(json.dumps(to_dict(obj), sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class AuthoringPolicy:
    critic_enabled: bool = True              # -Critic
    critic_max_rounds: int = 3               # Questioner <-> Critic revision rounds (paper: up to three)
    bloom_targeting: bool = True             # -Bloom
    bloom_mix: tuple = DEFAULT_BLOOM_MIX     # default mix of target levels, cycled over the kinds
    open_questions: bool = True              # -Open: False restricts the Questioner to multiple choice
    use_catalog: bool = True                 # -Catalog: False drafts directly from slide windows
    evidence_spans: bool = True              # -Evidence: False drops evidence from catalog and drafts
    kinds: tuple = DEFAULT_KINDS             # question kinds per concept (the question budget)
    require_explicit_context: bool = False  # require Curator source-page plan for each objective
    require_task_plan: bool = False         # freeze source-supported kinds before drafting
    max_concepts: int = 12                   # Curator budget; also the number of slide windows for -Catalog
    max_text_chars: int = 60000              # deck text budget sent to the Curator
    use_images: bool = False                 # attach the concept's slide images (vision models); Curator stays text+notes+transcript
    max_images: int = 3                      # images per request when use_images is on
    retries: int = 1                         # extra attempts when a model returns invalid JSON/contract

    def __post_init__(self):
        if self.critic_max_rounds < 0:
            raise ValueError('critic_max_rounds must be >= 0')
        unknown = set(self.bloom_mix) - set(BLOOM_LEVELS)
        if unknown:
            raise ValueError(f'Unknown Bloom levels: {sorted(unknown)}')
        object.__setattr__(self, 'bloom_mix', tuple(self.bloom_mix))
        kinds = tuple(str(k) for k in self.kinds)
        unknown_kinds = set(kinds) - set(OPEN_KINDS)
        if not kinds or unknown_kinds:
            raise ValueError(f'kinds must be a non-empty subset of {OPEN_KINDS}; got {sorted(unknown_kinds) or kinds}')
        object.__setattr__(self, 'kinds', kinds)

    def effective_kinds(self):
        """Question kinds the Questioner is asked for; the budget never changes across ablations."""
        if self.open_questions:
            return self.kinds
        return (TaskKind.MCQ.value,) * len(self.kinds)

    def bloom_target(self, index):
        if not self.bloom_targeting or not self.bloom_mix:
            return None
        return self.bloom_mix[index % len(self.bloom_mix)]

    def sha(self):
        return _sha(self)


@dataclass(frozen=True)
class PracticePolicy:
    try_first: bool = True                   # -Try-first: False shows the worked explanation before the first attempt
    feedback: bool = True                    # -Feedback: False answers every attempt with the reference answer
    hints_total: int = 3                     # staged hints after unsuccessful attempts
    max_attempts: int = 8
    min_answer_chars: int = 10
    reject_duplicate_answers: bool = True
    allow_give_up: bool = True
    unlock_on_correct: bool = True           # worked explanation unlocks on an understood answer
    explanation_source: str = 'tutor'        # tutor (generated from the reference answer) | reference (verbatim)
    feedback_mode: str = 'normal'            # normal | uninformative | mismatched (simulator controls)
    use_images: bool = False                 # attach the task's slide images to Assessor and Tutor requests
    max_images: int = 3
    retries: int = 1
    auto_hint: bool = True                      # web practice lets the learner request the next hint
    auto_explain: bool = True                   # web practice offers the unlocked explanation as a button
    strict_support_stages: bool = False         # web profile requires stage-matched hints and a final revision

    def __post_init__(self):
        if self.feedback_mode not in ('normal', 'uninformative', 'mismatched'):
            raise ValueError('feedback_mode must be normal, uninformative or mismatched')
        if self.explanation_source not in ('tutor', 'reference'):
            raise ValueError('explanation_source must be tutor or reference')
        if self.hints_total < 0 or self.max_attempts < 1:
            raise ValueError('hints_total must be >= 0 and max_attempts >= 1')

    def sha(self):
        return _sha(self)


FULL_AUTHORING = AuthoringPolicy()
FULL_PRACTICE = PracticePolicy()
ANSWER_FIRST = PracticePolicy(try_first=False, feedback=False)

# Named ablations of the paper (Table 1, bottom). Values are overrides of the full policies.
ABLATIONS = {
    'full': {},
    'no_critic': {'authoring': {'critic_enabled': False}},
    'no_bloom': {'authoring': {'bloom_targeting': False}},
    'no_open': {'authoring': {'open_questions': False}},
    'no_catalog': {'authoring': {'use_catalog': False}},
    'no_evidence': {'authoring': {'evidence_spans': False}},
    'no_try_first': {'practice': {'try_first': False}},
    'no_feedback': {'practice': {'feedback': False}},
    'answer_first': {'practice': {'try_first': False, 'feedback': False}},
    'uninformative': {'practice': {'feedback_mode': 'uninformative'}},
    'mismatched': {'practice': {'feedback_mode': 'mismatched'}},
}


def resolve_policies(overrides=None, *, authoring=FULL_AUTHORING, practice=FULL_PRACTICE):
    """Apply a condition's {'authoring': {...}, 'practice': {...}} overrides (or an ABLATIONS name)."""
    if isinstance(overrides, str):
        if overrides not in ABLATIONS:
            raise ValueError(f'Unknown condition: {overrides}')
        overrides = ABLATIONS[overrides]
    overrides = overrides or {}
    unknown = set(overrides) - {'authoring', 'practice'}
    if unknown:
        raise ValueError(f'Unknown policy sections: {sorted(unknown)}')
    try:
        authoring = replace(authoring, **overrides.get('authoring', {}))
        practice = replace(practice, **overrides.get('practice', {}))
    except TypeError as exc:
        raise ValueError(f'Unknown policy field: {exc}') from None
    return authoring, practice


# --------------------------------------------------------------------------- practice gates (pure)


def normalize_answer(answer):
    return ' '.join(str(answer).casefold().split())


def check_answer(answer, state, policy):
    """Validate a new attempt; returns the stripped answer or raises InputError/PolicyError."""
    if state.attempt_count >= policy.max_attempts:
        raise PolicyError(f'{policy.max_attempts} attempts reached. Start a fresh question.')
    if not isinstance(answer, str) or not answer.strip():
        raise InputError('Write your answer first.')
    answer = answer.strip()
    if len(answer) < policy.min_answer_chars:
        raise InputError(f'Write a short explanation of your reasoning (at least {policy.min_answer_chars} characters).')
    if policy.reject_duplicate_answers and normalize_answer(answer) in state.normalized_answers():
        raise PolicyError('Reconsider the feedback and write a different explanation.')
    return answer


def hints_exhausted(state, policy):
    return policy.hints_total == 0 or state.hints_used >= policy.hints_total


def can_hint(state, policy):
    """An on-demand hint (app) needs feedback enabled, an attempt since the last hint, and hints left."""
    if not policy.feedback or state.exposed or hints_exhausted(state, policy):
        return False
    if not state.attempts or state.label in (Label.NONATTEMPT, Label.UNCERTAIN, Label.UNDERSTOOD):
        return False
    return state.attempt_count > state.hint_after_attempt


def can_explain(state, policy):
    """The worked explanation unlocks on a correct answer, when all hints are used, or on giving up."""
    if not policy.try_first or state.exposed or state.gave_up:
        return True
    if policy.unlock_on_correct and state.label is Label.UNDERSTOOD:
        return True
    return (state.label not in (None, Label.NONATTEMPT, Label.UNCERTAIN)
            and hints_exhausted(state, policy)
            and (not policy.strict_support_stages or state.attempt_count > state.hint_after_attempt))


def require_explain(state, policy):
    if not can_explain(state, policy):
        raise PolicyError('Try the question and use the hints before opening the explanation.')

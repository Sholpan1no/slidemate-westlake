"""LLM-simulated students and tutoring conditions (paper Section 4.3 and Appendix C).

A simulated student completes one study session under one tutoring condition and then answers
held-out questions with only that session in its context. Half of the students are seeded with an
instructor-listed misconception. Normalized gain g = (post - pre) / (max - pre) is computed per
concept on retention and transfer items. Two simulator controls, uninformative and mismatched
feedback, are PracticePolicy feedback modes (see slidemate.core.policy).
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from slidemate.core.agents.base import JSON_PARAMS, call_json, json_request, responses_summary, slides_payload
from slidemate.core.errors import InputError, ModelOutputError, PolicyError
from slidemate.core.labels import Label
from slidemate.core.pipelines import PracticeContext, PracticeRunner
from slidemate.core.policy import ANSWER_FIRST, FULL_PRACTICE, PracticePolicy, resolve_policies
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import Turn, to_dict
from slidemate.core.validation import field as text_field
from slidemate.llm.base import GenerationParams, Message, Request

from .stats import normalized_gain

DEFAULT_PERSONA = {'id': 'first-year', 'language': 'en',
                   'description': 'You are a first-year university student who has not studied this topic. You know secondary-school mathematics and are willing to reason, but you have not seen these definitions before.'}


@dataclass(frozen=True)
class Persona:
    id: str
    description: str
    language: str = 'en'


def load_persona(source):
    """A Persona from a dict or a JSON file path."""
    data = source if isinstance(source, dict) else json.loads(Path(source).read_text(encoding='utf-8'))
    return Persona(str(data['id']), str(data['description']), str(data.get('language', 'en')))


class SimulatedStudent:
    """A small model that answers as one student, carrying its study session in context."""

    def __init__(self, provider, persona, *, misconception=None, language=None, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, retries=1, student_id='s1'):
        self.provider, self.persona, self.misconception = provider, persona, misconception
        self.language = language or persona.language
        self.prompts, self.params, self.retries, self.id = prompts, params, retries, student_id
        self.session = []
        self.stages = []

    def observe(self, turns):
        self.session.extend(turns)

    def context_chars(self):
        return sum(len(t.text) for t in self.session)

    def answer(self, question, *, mode='practice'):
        data = {'language': self.language, 'persona': self.persona.description,
                'misconception': self.misconception.statement if self.misconception else None,
                'session': [to_dict(t) for t in self.session], 'question': question, 'mode': mode}
        request = json_request(self.prompts.text('student'), data, tag='student', params=self.params)
        parsed, responses = call_json(self.provider, request, retries=self.retries,
                                      parse=lambda d: text_field(d.get('answer'), 4000, what='student answer'))
        self.stages.append({'tag': 'student', **responses_summary(responses), 'mode': mode})
        return parsed


# --------------------------------------------------------------------------- tutoring conditions


@dataclass
class SessionResult:
    name: str
    tasks: list = field(default_factory=list)       # per-task summaries (dicts)
    turns: list = field(default_factory=list)       # every Turn the student saw or wrote
    hints: list = field(default_factory=list)       # [{'task_id','index','text'}] for leakage judging
    responses: list = field(default_factory=list)   # [{'task_id','attempt','student','response'}] for detection judging
    detected: list = field(default_factory=list)    # [{'task_id','attempt','misconception_id'}] from the Assessor
    stages: list = field(default_factory=list)

    def to_dict(self):
        return {'name': self.name, 'tasks': self.tasks, 'turns': [to_dict(t) for t in self.turns], 'hints': self.hints,
                'responses': self.responses, 'detected': self.detected, 'context_chars': sum(len(t.text) for t in self.turns)}


def slides_for(lecture, task):
    pages = sorted({p for p in [task.page, *(e.page for e in task.evidence)] if p is not None})
    slides = tuple(s for s in lecture.deck.slides if s.page in pages)
    return slides or lecture.deck.slides[:1]


class SlideMateTutoring:
    """SlideMate and every practice-side ablation or control, driven by a PracticePolicy."""

    def __init__(self, provider, policy=FULL_PRACTICE, *, name='slidemate', prompts=DEFAULT_PROMPTS, params=JSON_PARAMS):
        self.provider, self.policy, self.name, self.prompts, self.params = provider, policy, name, prompts, params

    def run(self, tasks, lecture, student, *, max_attempts=3):
        result = SessionResult(self.name)
        runner = PracticeRunner(self.provider, self.policy, prompts=self.prompts, params=self.params)
        misconceptions = lecture.instructor.misconceptions if lecture.instructor else ()
        for task in tasks:
            ctx = PracticeContext(task, slides_for(lecture, task), student.language, tuple(misconceptions))
            state = runner.start(ctx)
            shown = [Turn('system', 'question', task.question), *state.turns]
            student.observe(shown)
            result.turns.extend(shown)
            seen = len(state.turns)
            while state.attempt_count < max_attempts and not (state.exposed and state.label is Label.UNDERSTOOD):
                if state.exposed and not self.policy.try_first and state.attempt_count >= 1:
                    break
                answer = student.answer(task.question)
                try:
                    state = runner.attempt(ctx, state, answer)
                except (InputError, PolicyError) as exc:
                    result.turns.append(Turn('system', 'rejected', exc.message))
                    break
                new_turns = state.turns[seen:]
                seen = len(state.turns)
                student.observe(new_turns)
                result.turns.extend(new_turns)
                attempt = state.attempts[-1]
                response_text = '\n'.join(t.text for t in attempt.response)
                result.responses.append({'task_id': task.id, 'attempt': attempt.index, 'student': answer, 'response': response_text})
                for turn in attempt.response:
                    if turn.kind == 'hint':
                        result.hints.append({'task_id': task.id, 'index': state.hints_used, 'text': turn.text})
                if attempt.assessment.label is Label.MISCONCEPTION or attempt.index == 1:
                    result.detected.append({'task_id': task.id, 'attempt': attempt.index, 'misconception_id': attempt.assessment.misconception_id,
                                            'label': attempt.assessment.label.value})
                if state.exposed:
                    break
            if not state.exposed and runner.can_explain(state):
                state = runner.explain(ctx, state)
                new_turns = state.turns[seen:]
                student.observe(new_turns)
                result.turns.extend(new_turns)
            result.tasks.append({'task_id': task.id, 'attempts': [{'index': a.index, 'answer': a.answer, 'label': a.assessment.label.value,
                                                                    'misconception_id': a.assessment.misconception_id,
                                                                    'response': [to_dict(t) for t in a.response]} for a in state.attempts],
                                 'hints_used': state.hints_used, 'exposed': state.exposed, 'gave_up': state.gave_up,
                                 'final_label': state.label.value if state.label else None})
            result.stages.extend(runner.stages)
            runner.stages = []
        return result


class RestudyCondition:
    """The student re-reads the slides for a matched budget instead of practising."""

    def __init__(self, *, name='restudy', budget_chars=6000):
        self.name, self.budget_chars = name, budget_chars

    def run(self, tasks, lecture, student, *, max_attempts=3):
        result = SessionResult(self.name)
        used = 0
        pages = sorted({p for t in tasks for p in [t.page, *(e.page for e in t.evidence)] if p is not None}) or [s.page for s in lecture.deck.slides]
        for slide in (s for s in lecture.deck.slides if s.page in pages):
            text = f'Slide {slide.page}: {slide.title}\n{slide.grounding_text()}'
            if used + len(text) > self.budget_chars:
                text = text[: max(0, self.budget_chars - used)]
            if not text:
                break
            turn = Turn('system', 'restudy', text)
            student.observe([turn])
            result.turns.append(turn)
            used += len(text)
        result.tasks = [{'task_id': t.id, 'attempts': [], 'hints_used': 0, 'exposed': False, 'gave_up': False, 'final_label': None} for t in tasks]
        return result


class ChatTutorCondition:
    """A general assistant with a pedagogical system prompt (Tutor prompt) or a pedagogy-tuned model (LearnLM).

    No interface gating: the tutor simply replies to each student message in plain text.
    """

    def __init__(self, provider, *, name='tutor_prompt', prompt_role='baseline_tutor_prompt', system_text=None, max_turns=3,
                 prompts=DEFAULT_PROMPTS, params=None, lecture_chars=20000):
        self.provider, self.name, self.prompt_role, self.system_text = provider, name, prompt_role, system_text
        self.max_turns, self.prompts, self.lecture_chars = max_turns, prompts, lecture_chars
        self.params = params or GenerationParams(temperature=0.0, max_tokens=800)

    def system_prompt(self, lecture):
        base = self.system_text if self.system_text is not None else self.prompts.text(self.prompt_role)
        lecture_text = '\n\n'.join(f'Slide {s.page}: {s.title}\n{s.grounding_text()}' for s in lecture.deck.slides)[: self.lecture_chars]
        return f'{base}\n\nLecture:\n{lecture_text}'

    def run(self, tasks, lecture, student, *, max_attempts=3):
        result = SessionResult(self.name)
        system = self.system_prompt(lecture)
        for task in tasks:
            question_turn = Turn('system', 'question', task.question)
            student.observe([question_turn])
            result.turns.append(question_turn)
            history = [Message('user', f'Question: {task.question}')]
            attempts = []
            for turn_index in range(1, min(max_attempts, self.max_turns) + 1):
                answer = student.answer(task.question)
                history.append(Message('user', answer))
                response = self.provider.complete(Request(system=system, messages=tuple(history), params=self.params, tag=self.name))
                reply = response.text.strip()
                history.append(Message('assistant', reply))
                turns = [Turn('student', 'attempt', answer), Turn('tutor', 'reply', reply)]
                student.observe(turns)
                result.turns.extend(turns)
                result.responses.append({'task_id': task.id, 'attempt': turn_index, 'student': answer, 'response': reply})
                result.hints.append({'task_id': task.id, 'index': turn_index, 'text': reply})
                attempts.append({'index': turn_index, 'answer': answer, 'label': None, 'misconception_id': None,
                                 'response': [to_dict(t) for t in turns[1:]]})
                result.stages.append({'tag': self.name, 'calls': 1, 'latency_ms': response.latency_ms,
                                      'prompt_tokens': response.usage.prompt_tokens or 0, 'completion_tokens': response.usage.completion_tokens or 0,
                                      'cached': int(response.cached), 'model': response.model})
            result.tasks.append({'task_id': task.id, 'attempts': attempts, 'hints_used': len(attempts), 'exposed': False, 'gave_up': False, 'final_label': None})
        return result


class ArchivedQuizCondition:
    """NotebookLM-style quiz answered with its archived built-in explanations (shown after each answer)."""

    def __init__(self, *, name='notebooklm'):
        self.name = name

    def run(self, tasks, lecture, student, *, max_attempts=3):
        result = SessionResult(self.name)
        for task in tasks:
            question_turn = Turn('system', 'question', task.question + ('\n' + '\n'.join(f'{o.id}) {o.text}' for o in task.options) if task.options else ''))
            student.observe([question_turn])
            result.turns.append(question_turn)
            answer = student.answer(task.question)
            turns = [Turn('student', 'attempt', answer), Turn('system', 'explanation', task.reference_answer)]
            student.observe(turns)
            result.turns.extend(turns)
            result.responses.append({'task_id': task.id, 'attempt': 1, 'student': answer, 'response': task.reference_answer})
            result.tasks.append({'task_id': task.id, 'attempts': [{'index': 1, 'answer': answer, 'label': None, 'misconception_id': None,
                                                                   'response': [to_dict(t) for t in turns[1:]]}],
                                 'hints_used': 0, 'exposed': True, 'gave_up': False, 'final_label': None})
        return result


def tutoring_condition(name, provider, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS, overrides=None, chat_provider=None):
    """Build the tutoring condition of the paper by name (SlideMate, its ablations/controls, or a baseline)."""
    if name in ('slidemate', 'full'):
        policy = resolve_policies(overrides or {})[1]
        return SlideMateTutoring(provider, policy, name=name, prompts=prompts, params=params)
    if name in ('no_try_first', 'no_feedback', 'answer_first', 'uninformative', 'mismatched'):
        _, policy = resolve_policies(name)
        if overrides:
            policy = resolve_policies(overrides, practice=policy)[1]
        return SlideMateTutoring(provider, policy, name=name, prompts=prompts, params=params)
    if name == 'restudy':
        return RestudyCondition(**(overrides or {}))
    if name == 'tutor_prompt':
        return ChatTutorCondition(chat_provider or provider, name=name, prompt_role='baseline_tutor_prompt', prompts=prompts, **(overrides or {}))
    if name == 'learnlm':
        system = 'You are a tutor helping a first-year university student learn from the lecture below. Reply in the student\'s language.'
        return ChatTutorCondition(chat_provider or provider, name=name, system_text=system, prompts=prompts, **(overrides or {}))
    if name == 'notebooklm':
        return ArchivedQuizCondition(name=name)
    raise ValueError(f'Unknown tutoring condition: {name}')


# --------------------------------------------------------------------------- protocol


def test_items(student, held_out, judge):
    """Answer held-out items in test mode and score them with the judge; returns means and per-item rows."""
    items, by_kind = [], {'retention': [], 'transfer': []}
    for item in held_out:
        answer = student.answer(item.question, mode='test')
        score = judge.answer_score(item.question, item.reference_answer, answer)['score']
        items.append({'id': item.id, 'kind': item.kind, 'answer': answer, 'score': score})
        by_kind.setdefault(item.kind, []).append(score)
    means = {kind: (sum(v) / len(v) if v else None) for kind, v in by_kind.items()}
    return {'retention': means.get('retention'), 'transfer': means.get('transfer'), 'items': items}


def gains(pre, post):
    return {kind: normalized_gain(pre[kind], post[kind], 1.0) if pre.get(kind) is not None and post.get(kind) is not None else None
            for kind in ('retention', 'transfer')}


def simulate_concept(*, lecture, concept_id, tasks, condition, student, judge, max_attempts=3, pretest_filter=True):
    """The full protocol for one student on one concept: pretest → session → posttest → gains."""
    held_out = lecture.instructor.held_out_for(concept_id)
    if not held_out:
        raise ValueError(f'No held-out items for concept {concept_id}')
    pre = test_items(student, held_out, judge)
    known = all(item['score'] >= 1.0 for item in pre['items'])
    if pretest_filter and known:
        return {'status': 'skipped_known', 'pretest': pre, 'session': None, 'posttest': None, 'gains': {'retention': None, 'transfer': None},
                'stages': list(student.stages)}
    session = condition.run(tasks, lecture, student, max_attempts=max_attempts)
    post = test_items(student, held_out, judge)
    return {'status': 'ok', 'pretest': pre, 'session': session.to_dict(), 'posttest': post, 'gains': gains(pre, post),
            'stages': [*student.stages, *session.stages, *judge.stages], 'hints': session.hints, 'responses': session.responses,
            'detected': session.detected}


__all__ = ['Persona', 'load_persona', 'DEFAULT_PERSONA', 'SimulatedStudent', 'SessionResult', 'SlideMateTutoring', 'RestudyCondition',
           'ChatTutorCondition', 'ArchivedQuizCondition', 'tutoring_condition', 'test_items', 'gains', 'simulate_concept', 'slides_for']

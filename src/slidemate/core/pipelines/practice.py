"""During practice: Assessor → feedback → Tutor hints → worked explanation (paper Section 3.2).

The PracticePolicy decides what a student sees after each attempt: with try-first the explanation
is withheld until the answer is correct, the hints are used up, or the student gives up; with
feedback the Assessor's feedback and a staged hint follow each unsuccessful attempt. The simulator
controls replace feedback with "Incorrect, try again." (uninformative) or target a different
misconception (mismatched).
"""
from dataclasses import dataclass, replace

from ..agents import assessor, tutor
from ..agents.base import JSON_PARAMS, call_json_staged
from ..errors import PolicyError
from ..labels import Label
from ..policy import can_explain, can_hint, check_answer, hints_exhausted, require_explain
from ..prompts import DEFAULT_PROMPTS
from ..types import Attempt, Hint, PracticeState, Turn

UNINFORMATIVE_FEEDBACK = {'en': 'Incorrect, try again.', 'zh': '不正确，请再试一次。'}
NONATTEMPT_MESSAGE = {'en': 'Give your own reasoning before asking for help.', 'zh': '请先写出你自己的推理，再寻求帮助。'}
CLARIFY_MESSAGE = {'en': 'I cannot assess this yet. Clarify your reasoning and identify the slide evidence you used.',
                   'zh': '目前还无法判断。请澄清你的推理，并指出使用的讲义依据。'}


@dataclass(frozen=True)
class PracticeContext:
    task: object
    slides: tuple
    language: str = 'en'
    misconceptions: tuple = ()        # instructor list, used by the mismatched control


class PracticeRunner:
    def __init__(self, provider, policy, *, prompts=DEFAULT_PROMPTS, params=JSON_PARAMS):
        self.provider, self.policy, self.prompts, self.params = provider, policy, prompts, params
        self.stages = []

    # ------------------------------------------------------------------ lifecycle
    def start(self, ctx):
        """A fresh state; without try-first the worked explanation is shown immediately."""
        state = PracticeState(task_id=ctx.task.id)
        if not self.policy.try_first:
            state = self._show_explanation(ctx, state)
        return state

    def attempt(self, ctx, state, answer):
        self._check_task(ctx, state)
        answer = check_answer(answer, state, self.policy)
        assessment = self._assess(ctx, state, answer)
        turns = [Turn('student', 'attempt', answer)]
        hints_used, exposed, hint_after_attempt = state.hints_used, state.exposed, state.hint_after_attempt
        if assessment.label is Label.NONATTEMPT:
            turns.append(Turn('system', 'nonattempt', NONATTEMPT_MESSAGE.get(ctx.language, NONATTEMPT_MESSAGE['en'])))
        elif assessment.label is Label.UNCERTAIN:
            turns.append(Turn('system', 'clarify', CLARIFY_MESSAGE.get(ctx.language, CLARIFY_MESSAGE['en'])))
        elif assessment.label is Label.UNDERSTOOD:
            if self.policy.feedback:
                turns.append(Turn('assessor', 'feedback', self._feedback_text(ctx, assessment)))
            if self.policy.unlock_on_correct and self.policy.auto_explain and not exposed:
                turns.append(self._explanation_turn(ctx, state, turns))
                exposed = True
        elif not self.policy.feedback:
            turns.append(Turn('system', 'reference', ctx.task.reference_answer))
            exposed = True
        else:
            assessment_for_tutor = self._for_tutor(ctx, assessment)
            turns.append(Turn('assessor', 'feedback', self._feedback_text(ctx, assessment_for_tutor)))
            if self.policy.auto_hint and not hints_exhausted(state, self.policy) and (not exposed or not self.policy.try_first):
                hints_used += 1
                hint_after_attempt = state.attempt_count + 1
                if self.policy.feedback_mode == 'uninformative':
                    turns.append(Turn('system', 'control', UNINFORMATIVE_FEEDBACK.get(ctx.language, UNINFORMATIVE_FEEDBACK['en'])))
                else:
                    hint = self._hint(ctx, state, assessment_for_tutor, hints_used, turns)
                    turns.append(Turn('tutor', 'hint', hint.text))
        attempt = Attempt(index=state.attempt_count + 1, answer=answer, assessment=assessment, response=tuple(turns[1:]))
        return replace(state, attempts=state.attempts + (attempt,), hints_used=hints_used, exposed=exposed,
                       turns=state.turns + tuple(turns), hint_after_attempt=hint_after_attempt)

    def hint(self, ctx, state):
        """On-demand hint (the app's button); batch practice releases hints inside attempt()."""
        self._check_task(ctx, state)
        if not can_hint(state, self.policy):
            raise PolicyError('Submit an attempt before the next hint.')
        assessment = self._for_tutor(ctx, state.attempts[-1].assessment)
        hint = self._hint(ctx, state, assessment, state.hints_used + 1, [])
        turn = Turn('tutor', 'hint', hint.text)
        return replace(state, hints_used=state.hints_used + 1, turns=state.turns + (turn,), hint_after_attempt=state.attempt_count)

    def explain(self, ctx, state):
        self._check_task(ctx, state)
        require_explain(state, self.policy)
        if state.exposed:
            return state
        return self._show_explanation(ctx, state)

    def give_up(self, ctx, state):
        self._check_task(ctx, state)
        if not self.policy.allow_give_up or not self.policy.try_first and state.exposed:
            return state
        if self.policy.try_first and not any(a.assessment.label not in (Label.NONATTEMPT, Label.UNCERTAIN) for a in state.attempts):
            raise PolicyError('Try the question once before giving up.')
        state = replace(state, gave_up=True)
        return self._show_explanation(ctx, state)

    def can_explain(self, state):
        return can_explain(state, self.policy)

    @staticmethod
    def _check_task(ctx, state):
        if ctx.task.id != state.task_id:
            raise PolicyError('The practice state belongs to a different question.')

    # ------------------------------------------------------------------ agents
    def _assess(self, ctx, state, answer):
        request = assessor.build_request(ctx.task, ctx.slides, state.turns, answer, language=ctx.language,
                                         prompts=self.prompts, params=self.params, use_images=self.policy.use_images, max_images=self.policy.max_images)
        return call_json_staged(self.provider, request, self.stages, retries=self.policy.retries,
                                parse=lambda d: assessor.parse(d, ctx.task, answer), note=lambda a: {'label': a.label.value})

    def _hint(self, ctx, state, assessment, hint_index, pending_turns):
        previous = [Hint(i + 1, t.text) for i, t in enumerate(t for t in state.turns if t.kind == 'hint')]
        dialogue = state.turns + tuple(pending_turns)
        request = tutor.build_hint_request(ctx.task, ctx.slides, assessment, dialogue, previous, hint_index, self.policy.hints_total,
                                           language=ctx.language, prompts=self.prompts, params=self.params,
                                           use_images=self.policy.use_images, max_images=self.policy.max_images)
        return call_json_staged(self.provider, request, self.stages, retries=self.policy.retries, note={'hint_index': hint_index},
                                parse=lambda d: tutor.parse_hint(d, ctx.task, hint_index, previous,
                                     expected_kind=(tutor.hint_kind(hint_index, self.policy.hints_total)
                                                    if self.policy.strict_support_stages else None)))

    def _explanation_turn(self, ctx, state, pending_turns=()):
        if self.policy.explanation_source == 'reference':
            return Turn('system', 'reference', ctx.task.reference_answer)
        request = tutor.build_explanation_request(ctx.task, ctx.slides, state.turns + tuple(pending_turns),
                                                  language=ctx.language, prompts=self.prompts, params=self.params,
                                                  use_images=self.policy.use_images, max_images=self.policy.max_images)
        explanation = call_json_staged(self.provider, request, self.stages, parse=tutor.parse_explanation, retries=self.policy.retries)
        return Turn('tutor', 'explanation', explanation.text)

    def _show_explanation(self, ctx, state):
        turn = self._explanation_turn(ctx, state)
        return replace(state, exposed=True, turns=state.turns + (turn,))

    def _feedback_text(self, ctx, assessment):
        if self.policy.feedback_mode == 'uninformative':
            return UNINFORMATIVE_FEEDBACK.get(ctx.language, UNINFORMATIVE_FEEDBACK['en'])
        return assessment.feedback or ''

    def _for_tutor(self, ctx, assessment):
        """Under the mismatched control the Tutor targets a misconception other than the detected one."""
        if self.policy.feedback_mode != 'mismatched':
            return assessment
        candidates = [m for m in (*ctx.misconceptions, *ctx.task.anticipated_misconceptions) if m.id != assessment.misconception_id]
        if not candidates:
            return assessment
        other = candidates[0]
        text = {'en': f'Your answer seems to rest on the belief that {other.statement} Reconsider that assumption.',
                'zh': f'你的回答似乎基于这样的看法：{other.statement} 请重新审视这个假设。'}
        return replace(assessment, misconception_id=other.id, quote='', focus=f'Student appears to believe: {other.statement}',
                       feedback=text.get(ctx.language, text['en']))

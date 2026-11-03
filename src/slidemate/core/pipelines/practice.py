"""During practice: Assessor → feedback → Tutor hints → worked explanation (paper Section 3.2).

The PracticePolicy decides what a student sees after each attempt: with try-first the explanation
is withheld until the answer is correct, the hints are used up, or the student gives up; with
feedback the Assessor's feedback and a staged hint follow each unsuccessful attempt. The simulator
controls replace feedback with "Incorrect, try again." (uninformative) or target a different
misconception (mismatched).
"""
from dataclasses import dataclass, replace

from ..agents import assessor, tutor
from ..agents.base import JSON_PARAMS, call_json, responses_summary
from ..errors import InputError, PolicyError
from ..labels import Label
from ..policy import can_explain, can_hint, check_answer, hints_exhausted, require_explain
from ..prompts import DEFAULT_PROMPTS
from ..types import Assessment, Attempt, Explanation, Hint, PracticeState, Turn

UNINFORMATIVE_FEEDBACK = {'en': 'Incorrect, try again.', 'zh': '不正确，请再试一次。'}
NONATTEMPT_MESSAGE = {'en': 'Give your own reasoning before asking for help.', 'zh': '请先写出你自己的推理，再寻求帮助。'}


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
        answer = check_answer(answer, state, self.policy)
        assessment = self._assess(ctx, state, answer)
        turns = [Turn('student', 'attempt', answer)]
        hints_used, exposed = state.hints_used, state.exposed
        if assessment.label is Label.NONATTEMPT:
            turns.append(Turn('system', 'nonattempt', NONATTEMPT_MESSAGE.get(ctx.language, NONATTEMPT_MESSAGE['en'])))
        elif assessment.label is Label.UNDERSTOOD:
            if self.policy.feedback:
                turns.append(Turn('assessor', 'feedback', self._feedback_text(ctx, assessment)))
            if self.policy.unlock_on_correct and not exposed:
                turns.append(self._explanation_turn(ctx, state, turns))
                exposed = True
        elif not self.policy.feedback:
            turns.append(Turn('system', 'reference', ctx.task.reference_answer))
            exposed = True
        else:
            assessment_for_tutor = self._for_tutor(ctx, assessment)
            turns.append(Turn('assessor', 'feedback', self._feedback_text(ctx, assessment_for_tutor)))
            if not hints_exhausted(state, self.policy):
                hints_used += 1
                if self.policy.feedback_mode == 'uninformative':
                    turns.append(Turn('system', 'control', UNINFORMATIVE_FEEDBACK.get(ctx.language, UNINFORMATIVE_FEEDBACK['en'])))
                else:
                    hint = self._hint(ctx, state, assessment_for_tutor, hints_used, turns)
                    turns.append(Turn('tutor', 'hint', hint.text))
        attempt = Attempt(index=state.attempt_count + 1, answer=answer, assessment=assessment, response=tuple(turns[1:]))
        return replace(state, attempts=state.attempts + (attempt,), hints_used=hints_used, exposed=exposed,
                       turns=state.turns + tuple(turns))

    def hint(self, ctx, state):
        """On-demand hint (the app's button); batch practice releases hints inside attempt()."""
        if not can_hint(state, self.policy):
            raise PolicyError('Submit an attempt before the next hint.')
        assessment = self._for_tutor(ctx, state.attempts[-1].assessment)
        hint = self._hint(ctx, state, assessment, state.hints_used + 1, [])
        turn = Turn('tutor', 'hint', hint.text)
        return replace(state, hints_used=state.hints_used + 1, turns=state.turns + (turn,))

    def explain(self, ctx, state):
        require_explain(state, self.policy)
        if state.exposed:
            return state
        return self._show_explanation(ctx, state)

    def give_up(self, ctx, state):
        if not self.policy.allow_give_up or not self.policy.try_first and state.exposed:
            return state
        if state.attempt_count == 0 and self.policy.try_first:
            raise PolicyError('Try the question once before giving up.')
        state = replace(state, gave_up=True)
        return self._show_explanation(ctx, state)

    def can_explain(self, state):
        return can_explain(state, self.policy)

    # ------------------------------------------------------------------ agents
    def _assess(self, ctx, state, answer):
        request = assessor.build_request(ctx.task, ctx.slides, state.turns, answer, language=ctx.language,
                                         prompts=self.prompts, params=self.params, use_images=self.policy.use_images, max_images=self.policy.max_images)
        assessment, responses = call_json(self.provider, request, retries=self.policy.retries,
                                          parse=lambda d: assessor.parse(d, ctx.task, answer))
        self.stages.append({'tag': assessor.TAG, **responses_summary(responses), 'label': assessment.label.value})
        return replace(assessment, raw=responses[-1].text)

    def _hint(self, ctx, state, assessment, hint_index, pending_turns):
        previous = [Hint(i + 1, t.text) for i, t in enumerate(t for t in state.turns if t.kind == 'hint')]
        dialogue = state.turns + tuple(pending_turns)
        request = tutor.build_hint_request(ctx.task, ctx.slides, assessment, dialogue, previous, hint_index, self.policy.hints_total,
                                           language=ctx.language, prompts=self.prompts, params=self.params,
                                           use_images=self.policy.use_images, max_images=self.policy.max_images)
        hint, responses = call_json(self.provider, request, retries=self.policy.retries,
                                    parse=lambda d: tutor.parse_hint(d, ctx.task, hint_index, previous))
        self.stages.append({'tag': tutor.HINT_TAG, **responses_summary(responses), 'hint_index': hint_index})
        return hint

    def _explanation_turn(self, ctx, state, pending_turns=()):
        if self.policy.explanation_source == 'reference':
            return Turn('system', 'reference', ctx.task.reference_answer)
        request = tutor.build_explanation_request(ctx.task, ctx.slides, state.turns + tuple(pending_turns),
                                                  language=ctx.language, prompts=self.prompts, params=self.params,
                                                  use_images=self.policy.use_images, max_images=self.policy.max_images)
        explanation, responses = call_json(self.provider, request, parse=tutor.parse_explanation, retries=self.policy.retries)
        self.stages.append({'tag': tutor.EXPLANATION_TAG, **responses_summary(responses)})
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

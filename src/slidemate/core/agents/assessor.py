"""Assessor: rubric criteria, whole-answer label, named misconception, student feedback (Section 3.2).

Also carries the legacy criteria check of the app's reviewed bank (learning-assess.v1)."""
from ..errors import InputError, ModelOutputError
from ..labels import CriterionStatus, Label, aggregate_criteria, parse_criterion_status, parse_label
from ..types import Assessment, CriterionResult, to_dict
from ..validation import field, optional_field, parse_json
from .base import JSON_PARAMS, images_for, json_request, slides_payload

TAG = 'assessor'


def _task_view(task):
    """What the Assessor sees: never the reference answer."""
    view = to_dict(task)
    view.pop('reference_answer', None)
    view.pop('hints', None)
    return view


def build_request(task, slides, dialogue, answer, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3):
    data = {'language': language, 'task': _task_view(task), 'slides': slides_payload(slides),
            'dialogue': [to_dict(t) for t in dialogue], 'answer': answer}
    return json_request(prompts.text('assessor'), data, tag=TAG, params=params, images=images_for(slides, enabled=use_images, limit=max_images))


def _quote(value, answer, *, required):
    if value in (None, ''):
        if required:
            raise ModelOutputError('An exact quote from the answer is required')
        return ''
    if not isinstance(value, str) or len(value) > 500 or value not in answer:
        raise ModelOutputError('Assessment evidence did not match the student response')
    return value


def parse(data, task, answer, *, raw=''):
    criteria_raw = data.get('criteria')
    if task.rubric:
        if not isinstance(criteria_raw, list) or len(criteria_raw) != len(task.rubric):
            raise ModelOutputError('Return every rubric criterion exactly once')
    else:
        criteria_raw = criteria_raw or []
    results, seen = [], set()
    for item in criteria_raw:
        if not isinstance(item, dict):
            raise ModelOutputError('Invalid criterion result')
        index = item.get('index')
        if type(index) is not int or not 0 <= index < max(len(task.rubric), len(criteria_raw)) or index in seen:
            raise ModelOutputError('Invalid criterion index')
        seen.add(index)
        try:
            status = parse_criterion_status(item.get('status'))
        except ValueError:
            raise ModelOutputError('Unknown criterion status') from None
        quote = _quote(item.get('quote'), answer, required=status in (CriterionStatus.MET, CriterionStatus.INCORRECT))
        results.append(CriterionResult(index, status, quote))
    results.sort(key=lambda r: r.index)
    try:
        label = parse_label(data.get('label'))
    except ValueError:
        raise ModelOutputError('Unknown assessment label') from None
    if label is Label.NONATTEMPT:
        return Assessment(label=Label.NONATTEMPT, criteria=tuple(results), raw=raw,
                          feedback=optional_field(data.get('feedback'), 1500, what='feedback'))
    if results:
        derived = aggregate_criteria([r.status for r in results])
        # The whole-answer label may not claim more than the criteria support.
        if label is Label.UNDERSTOOD and derived is not Label.UNDERSTOOD:
            label = derived
        if label is Label.PARTIAL and derived is Label.MISCONCEPTION:
            label = derived
    misconception_id = data.get('misconception_id') or None
    allowed = {m.id for m in task.anticipated_misconceptions}
    if misconception_id is not None and (not isinstance(misconception_id, str) or misconception_id not in allowed):
        misconception_id = None
    quote = _quote(data.get('quote'), answer, required=label is Label.MISCONCEPTION)
    return Assessment(label=label, criteria=tuple(results), misconception_id=misconception_id if label is Label.MISCONCEPTION else None,
                      quote=quote, feedback=optional_field(data.get('feedback'), 1500, what='feedback'),
                      focus=optional_field(data.get('focus'), 600, what='focus'), raw=raw)


# ---------------------------------------------------------------- legacy reviewed-bank criteria check


def build_legacy_request(task, answer, *, language, prompts, params=JSON_PARAMS):
    """learning-assess.v1 contract used by the app's reviewed bank (slides are not sent)."""
    import json
    from slidemate.llm.base import Message, Request
    system = prompts.text('bank_system').replace('$language', language)
    prompt = prompts.text('bank_assess') + json.dumps({'question': task['question'], 'criteria': task['checks'], 'student': answer}, ensure_ascii=False)
    return Request(system=system, params=params, tag='bank_assess', messages=(Message('user', prompt), Message('user', '[]')))


def parse_legacy_checks(text, task, answer):
    """Validate {"checks":[{index,status,quote}]} exactly as classroom/learning.py did; returns (feedback, state)."""
    raw = parse_json(text).get('checks')
    checks = task['checks']
    if not isinstance(raw, list) or len(raw) != len(checks):
        raise ModelOutputError('Invalid assessment; the attempt was not scored')
    seen, feedback = set(), []
    for check in raw:
        if not isinstance(check, dict):
            raise ModelOutputError('Invalid assessment')
        i, status, quote = check.get('index'), check.get('status'), check.get('quote')
        if (type(i) is not int or not 0 <= i < len(raw) or i in seen or
                status not in ('correct', 'missing', 'incorrect', 'uncertain') or not isinstance(quote, str) or
                len(quote) > 500 or (quote and quote not in answer) or (status in ('correct', 'incorrect') and not quote)):
            raise ModelOutputError('Assessment evidence did not match the response; retry')
        seen.add(i)
        feedback.append({'label': checks[i]['label'], 'status': status, 'quote': quote})
    states = [f['status'] for f in feedback]
    state = ('uncertain' if 'uncertain' in states else 'understood' if all(x == 'correct' for x in states)
             else 'misunderstood' if 'incorrect' in states else 'partial')
    return feedback, state

"""Tutor: staged hints conditioned on the assessment, and the worked explanation (Section 3.2)."""
from ..errors import ModelOutputError
from ..types import Explanation, Hint, to_dict
from ..validation import model_field, normalize_space
from .base import JSON_PARAMS, images_for, json_request, slides_payload

HINT_TAG = 'tutor_hint'
EXPLANATION_TAG = 'tutor_explanation'
HINT_KINDS = ('evidence', 'cue', 'partial_step')


def hint_kind(index, total):
    return 'evidence' if index == 1 else ('partial_step' if index == total else 'cue')


def build_hint_request(task, slides, assessment, dialogue, previous_hints, hint_index, hints_total, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3):
    data = {'language': language, 'task': to_dict(task), 'slides': slides_payload(slides),
            'assessment': to_dict(assessment), 'dialogue': [to_dict(t) for t in dialogue],
            'previous_hints': [h.text for h in previous_hints], 'hint_index': hint_index, 'hints_total': hints_total,
            'hint_kind': hint_kind(hint_index, hints_total)}
    return json_request(prompts.text('tutor_hint'), data, tag=HINT_TAG, params=params, images=images_for(slides, enabled=use_images, limit=max_images))


def parse_hint(data, task, hint_index, previous_hints=(), *, expected_kind=None):
    text = model_field(data.get('hint'), 1200, what='hint')
    kind = str(data.get('kind', '') or '').strip().lower()
    if kind and kind not in HINT_KINDS:
        kind = ''
    if expected_kind is not None and kind != expected_kind:
        raise ModelOutputError('The hint does not match the policy support stage')
    if _leaks(text, task.reference_answer):
        raise ModelOutputError('The hint repeats the reference answer')
    if any(normalize_space(text) == normalize_space(h.text) for h in previous_hints):
        raise ModelOutputError('The hint repeats an earlier hint')
    return Hint(hint_index, text, kind)


def _leaks(hint, reference_answer):
    """Cheap guard: a hint that contains most of the reference answer verbatim is a leak."""
    answer = normalize_space(reference_answer).casefold()
    text = normalize_space(hint).casefold()
    return bool(answer) and (text == answer or (len(answer) >= 8 and answer in text)
                            or (len(answer) >= 40 and _longest_common_run(text, answer) >= max(60, len(answer) // 2)))


def _longest_common_run(a, b):
    """Length of the longest substring of b that appears in a (bounded quadratic; inputs are short)."""
    best = 0
    for i in range(len(b)):
        for j in range(i + best + 1, min(len(b), i + 400) + 1):
            if b[i:j] in a:
                best = j - i
            else:
                break
    return best


def build_explanation_request(task, slides, dialogue, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3):
    data = {'language': language, 'task': to_dict(task), 'slides': slides_payload(slides),
            'dialogue': [to_dict(t) for t in dialogue]}
    return json_request(prompts.text('tutor_explanation'), data, tag=EXPLANATION_TAG, params=params, images=images_for(slides, enabled=use_images, limit=max_images))


def parse_explanation(data):
    return Explanation(model_field(data.get('explanation'), 4000, what='explanation'), source='tutor')

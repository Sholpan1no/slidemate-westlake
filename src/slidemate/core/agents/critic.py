"""Pedagogy Critic: four learning-theory checks on one draft (paper Section 3.1)."""
import re
from ..errors import ModelOutputError
from ..types import CriticVerdict, to_dict
from ..validation import optional_model_field
from .base import JSON_PARAMS, images_for, json_request, slides_payload

TAG = 'critic'
CHECKS = ('bloom_ok', 'own_words_ok', 'diagnostic_ok', 'grounded_ok')


def explicit_failure(task):
    """Recognize explicit failed drafts, never infer semantic validity from prose.

    The multilingual sentinel is the primary contract. The narrowly anchored
    English patterns cover the observed failure where the model omitted it.
    This guard is deliberately not a general counterexample logic validator.
    """
    answer = task.reference_answer.lstrip()
    if answer.startswith('UNSUPPORTED_TASK:'):
        return 'UNSUPPORTED_TASK: source does not support this fixed task kind.'
    if task.kind.value == 'counterexample' and re.match(
            r'(?is)^(?:no (?:valid |concrete |supported )?counterexample (?:can|could) be (?:constructed|built|given|derived|found)|'
            r'(?:a |the )?counterexample cannot be (?:constructed|built|given|derived|found)|'
            r'the supplied (?:pages|sources|evidence) (?:cannot|do not) (?:supply|provide) (?:a |any )?counterexample)', answer):
        return 'UNSUPPORTED_TASK: a counterexample task must provide a falsifying case; this answer explicitly says none is available.'
    return None


def build_request(task, concept, slides, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3):
    data = {'language': language, 'concept': to_dict(concept) if concept else None,
            'task': to_dict(task), 'slides': slides_payload(slides)}
    return json_request(prompts.text('critic'), data, tag=TAG, params=params, images=images_for(slides, enabled=use_images, limit=max_images))


def parse(data, *, raw=''):
    flags = {}
    for name in CHECKS:
        value = data.get(name)
        if not isinstance(value, bool):
            raise ModelOutputError(f'Critic must answer {name} with true or false')
        flags[name] = value
    # `passed` is derived, never trusted from the model.
    # Preserve useful detailed criticism instead of failing on the previous
    # 2,000-character ceiling. Responses remain bounded before revision.
    feedback = optional_model_field(data.get('feedback'), 12000, what='feedback')
    if not all(flags.values()) and not feedback.strip():
        raise ModelOutputError('Critic must explain a failed check so the Questioner can revise it')
    return CriticVerdict(passed=all(flags.values()), feedback=feedback,
                         raw=raw, **flags)

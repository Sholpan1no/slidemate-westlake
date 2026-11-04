"""Pedagogy Critic: four learning-theory checks on one draft (paper Section 3.1)."""
from ..errors import ModelOutputError
from ..types import CriticVerdict, to_dict
from ..validation import optional_model_field
from .base import JSON_PARAMS, images_for, json_request, slides_payload

TAG = 'critic'
CHECKS = ('bloom_ok', 'own_words_ok', 'diagnostic_ok', 'grounded_ok')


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
    return CriticVerdict(passed=all(flags.values()), feedback=optional_model_field(data.get('feedback'), 2000, what='feedback'),
                         raw=raw, **flags)

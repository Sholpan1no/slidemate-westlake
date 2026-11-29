"""Pedagogy Critic: four learning-theory checks on one draft (paper Section 3.1)."""
import json
import re
from ..errors import ModelOutputError
from ..types import BLOOM_LEVELS, CriticVerdict, to_dict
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


def build_request(task, concept, slides, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3, requested_bloom=None, accepted_tasks=(), programmatic_checks=None, independent_attempt=None):
    questions_only = 'questions-only' in prompts.file('critic')
    task_data = to_dict(task)
    accepted = [to_dict(t) for t in accepted_tasks]
    if questions_only:
        task_data.pop('reference_answer', None)
        for prior in accepted:
            prior.pop('reference_answer', None)
    data = {**({} if questions_only else {'language': language}), 'concept': to_dict(concept) if concept else None,
            'task': task_data, 'slides': slides_payload(slides),
            'requested_bloom': requested_bloom,
            'accepted_tasks': accepted,
            'programmatic_checks': programmatic_checks, 'independent_attempt': independent_attempt}
    return json_request(prompts.text('critic'), data, tag=TAG, params=params, images=images_for(slides, enabled=use_images, limit=max_images))


def build_solve_request(task, slides, *, language, prompts, params=JSON_PARAMS, use_images=False, max_images=3):
    prompts.verify(('critic_solve',))
    data = {'language': language, 'question': task.question, 'stimulus': task.stimulus,
            'options': [{'id': o.id, 'text': o.text} for o in task.options],
            'slides': slides_payload(slides)}
    return json_request(prompts.text('critic_solve'), data, tag='critic_solve', params=params,
                        images=images_for(slides, enabled=use_images, limit=max_images))


def parse_solution(data):
    if not isinstance(data.get('answerable'), bool) or data.get('observed_bloom') not in BLOOM_LEVELS:
        raise ModelOutputError('Independent solver needs answerable and observed_bloom')
    for key in ('solution', 'assumptions', 'required_operation'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ModelOutputError(f'Independent solver needs {key}')
    return data


def parse(data, *, raw='', requested_bloom=None, declared_bloom=None, require_operation_review=False, require_solution_review=False):
    flags = {}
    for name in CHECKS:
        value = data.get(name)
        if not isinstance(value, bool):
            raise ModelOutputError(f'Critic must answer {name} with true or false')
        flags[name] = value
    operation_feedback = ''
    if require_solution_review:
        audit = data.get('solution_audit')
        if not isinstance(audit, dict) or not isinstance(audit.get('premises_sufficient'), bool):
            raise ModelOutputError('Critic must report solution_audit with boolean premises_sufficient')
        for key in ('independent_solution', 'premise_check', 'certificate_coverage'):
            if not isinstance(audit.get(key), str) or not audit[key].strip():
                raise ModelOutputError(f'Critic solution_audit needs {key}')
        flags['grounded_ok'] = flags['grounded_ok'] and audit['premises_sufficient']
        if not audit['premises_sufficient']:
            operation_feedback += 'Missing premises: ' + audit['premise_check'] + ' '
    if require_operation_review:
        observed = data.get('observed_bloom')
        if observed not in BLOOM_LEVELS or not isinstance(data.get('diversity_ok'), bool):
            raise ModelOutputError('Critic must report observed_bloom and boolean diversity_ok')
        operation = optional_model_field(data.get('required_operation'), 2000, what='required operation')
        if not operation.strip():
            raise ModelOutputError('Critic must explain the minimum required answer operation')
        aligned = (requested_bloom is None or observed == requested_bloom) and (declared_bloom is None or observed == declared_bloom)
        flags['bloom_ok'] = flags['bloom_ok'] and aligned
        flags['own_words_ok'] = flags['own_words_ok'] and data['diversity_ok']
        if not aligned:
            operation_feedback += f'Bloom mismatch: required={requested_bloom}, declared={declared_bloom}, observed={observed}. {operation} '
        if not data['diversity_ok']:
            operation_feedback += 'Semantic duplicate: regenerate a different substantive aspect from accepted_tasks. '
        raw = raw or json.dumps(data, ensure_ascii=False)
    # `passed` is derived, never trusted from the model.
    # Preserve useful detailed criticism instead of failing on the previous
    # 2,000-character ceiling. Responses remain bounded before revision.
    feedback = operation_feedback + optional_model_field(data.get('feedback'), 12000, what='feedback')
    if not all(flags.values()) and not feedback.strip():
        raise ModelOutputError('Critic must explain a failed check so the Questioner can revise it')
    return CriticVerdict(passed=all(flags.values()), feedback=feedback,
                         raw=raw, **flags)

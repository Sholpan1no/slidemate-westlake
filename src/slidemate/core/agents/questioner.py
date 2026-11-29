"""Questioner: one concept → open tasks (explain, apply, counterexample, contrast, diagnose) with rubric,
anticipated misconceptions and evidence (paper Section 3.1); MCQ under the -Open ablation."""
from ..errors import ModelOutputError
from ..types import BLOOM_LEVELS, Criterion, Misconception, Option, Task, TaskKind, to_dict
from ..validation import model_field, optional_model_field
from .base import JSON_PARAMS, images_for, json_request, slides_payload
from .curator import parse_evidence

TAG = 'questioner'


def build_request(concept, slides, policy, *, language, prompts, params=JSON_PARAMS, previous=None, critique=None, kinds=None, index_offset=0, accepted_tasks=(), fixed_plan=None):
    kinds = tuple(kinds or policy.effective_kinds())
    questions_only = 'questions-only' in prompts.file('questioner')
    previous_data = to_dict(previous) if previous is not None else None
    accepted = [to_dict(t) for t in accepted_tasks]
    if questions_only:
        if previous_data is not None:
            previous_data.pop('reference_answer', None)
        for prior in accepted:
            prior.pop('reference_answer', None)
    data = {**({} if questions_only else {'language': language}),
            'concept': to_dict(concept) if concept is not None else None,
            'slides': slides_payload(slides),
            'kinds': list(kinds),
            'bloom_targets': [policy.bloom_target(index_offset + i) for i in range(len(kinds))],
            'bloom_target': policy.bloom_target(index_offset),
            'evidence': policy.evidence_spans,
            'previous': previous_data,
            'critique': critique,
            'accepted_tasks': accepted}
    if fixed_plan is not None:
        data['fixed_slot_plan'] = fixed_plan
    if 'after-review' in prompts.file('questioner'):
        data['mathematical_output_contract'] = {
            'symbols': 'ASCII identifiers, each mapped only to boolean real/positive/nonzero/integer/nonnegative assumptions.',
            'reserved_names_do_not_declare': ['pi', 'sin', 'cos', 'sqrt', 'exp', 'log', 'abs'],
            'expression_fields': 'All lhs/rhs/expression/result/variable values are strings, including numeric results.',
            'equality_semantics': 'Independent symbols are independent. Inline definitions on both sides; K and n_s*hbar**2/m are not equal as free symbols.',
            'source_binding': 'source_text must occur exactly in final question or reference_answer, named by source_field.',
            'derivative_example': {'kind': 'derivative', 'expression': 'x**3', 'variable': 'x', 'result': '3*x**2',
                                   'source_field': 'reference_answer', 'source_text': 'exact substring of your own answer'},
            'forbidden_shortcuts': 'Do not change the requested Bloom or kind, omit essential witnesses, add solution premises only to the answer, or certify unrelated identities.'}
    return json_request(prompts.text('questioner'), data, tag=TAG, params=params,
                        images=images_for(slides, enabled=policy.use_images, limit=policy.max_images))


def parse(data, concept, deck, policy, *, kinds=None, id_prefix='q', questions_only=False):
    kinds = tuple(kinds or policy.effective_kinds())
    tasks = data.get('tasks')
    if not isinstance(tasks, list) or len(tasks) != len(kinds):
        raise ModelOutputError(f'Provide exactly {len(kinds)} tasks')
    out = []
    for index, (item, kind) in enumerate(zip(tasks, kinds), 1):
        if not isinstance(item, dict):
            raise ModelOutputError('Invalid task')
        if questions_only and (item.get('status') == 'unsupported' or 'reference_answer' in item):
            raise ModelOutputError('Question-only task is unsupported or contains a reference answer')
        got = str(item.get('kind', kind)).strip().lower()
        if got != kind:
            raise ModelOutputError(f'Task {index} must be of kind {kind}')
        tid = f'{id_prefix}{index}'   # ids are assigned by the pipeline, never taken from the model
        question = model_field(item.get('question'), 1500, what='question')
        answer = '' if questions_only else model_field(item.get('reference_answer'), 3000, what='reference answer')
        bloom = str(item.get('bloom', '') or '').strip().lower() or None
        if bloom is not None and bloom not in BLOOM_LEVELS:
            raise ModelOutputError('Unknown Bloom level')
        rubric = item.get('rubric') or []
        if not isinstance(rubric, list) or not (0 if questions_only else 1) <= len(rubric) <= 6:
            raise ModelOutputError('Provide 1-6 rubric criteria')
        criteria = tuple(Criterion(model_field(c.get('label'), 150, what='criterion label'), model_field(c.get('expected'), 800, what='criterion'))
                         for c in rubric if isinstance(c, dict))
        if len(criteria) != len(rubric):
            raise ModelOutputError('Invalid rubric criteria')
        raw_mis = item.get('anticipated_misconceptions') or []
        if not isinstance(raw_mis, list) or len(raw_mis) > 4:
            raise ModelOutputError('Provide 0-4 anticipated misconceptions')
        misconceptions = []
        for m_index, m in enumerate(raw_mis, 1):
            if not isinstance(m, dict):
                raise ModelOutputError('Invalid misconception: anticipated_misconceptions must contain objects, '
                                       'not strings. Each object needs id (at most 40 characters) and statement '
                                       '(nonempty, at most 500 characters), for example '
                                       '{"id":"m1","statement":"The specific false belief in the stimulus."}. '
                                       'For diagnose, planted_misconception_id must equal that object id.')
            mid = optional_model_field(m.get('id'), 40, what='misconception id') or f'm{m_index}'
            misconceptions.append(Misconception(mid, model_field(m.get('statement'), 500, what='misconception'),
                                                concept.id if concept else None))
        evidence = parse_evidence(item.get('evidence'), deck, required=policy.evidence_spans, what='task evidence') if policy.evidence_spans else ()
        options = ()
        if kind == TaskKind.MCQ.value:
            raw_options = item.get('options')
            if not isinstance(raw_options, list) or len(raw_options) != 4:
                raise ModelOutputError('A multiple-choice task needs exactly four options')
            options = tuple(Option(optional_model_field(o.get('id'), 8, what='option id') or 'abcd'[i],
                                   model_field(o.get('text'), 500, what='option'), bool(o.get('correct')))
                            for i, o in enumerate(raw_options) if isinstance(o, dict))
            if len(options) != 4 or sum(o.correct for o in options) != 1:
                raise ModelOutputError('Exactly one option must be correct')
        stimulus, planted = '', None
        if kind == TaskKind.DIAGNOSE.value:
            stimulus = model_field(item.get('stimulus'), 3000, what='diagnose stimulus')
            planted = optional_model_field(item.get('planted_misconception_id'), 40, what='planted misconception id') or None
            if planted is None or planted not in {m.id for m in misconceptions}:
                raise ModelOutputError('A diagnose task must name which anticipated misconception its stimulus commits. '
                                       'Provide a nonempty anticipated_misconceptions array of objects with id and '
                                       'statement, and set planted_misconception_id to the matching id. '
                                       'An empty array, a list of strings, or an unmatched id is invalid.')
        certificate = item.get('math_certificate')
        if certificate is not None and not isinstance(certificate, dict):
            raise ModelOutputError('math_certificate must be an object when supplied')
        page = evidence[0].page if evidence else (concept.page if concept else (deck.slides[0].page if deck.slides else None))
        out.append(Task(id=tid, kind=TaskKind(kind), question=question, reference_answer=answer,
                        concept_id=concept.id if concept else None, page=page, bloom=bloom, rubric=criteria,
                        anticipated_misconceptions=tuple(misconceptions), evidence=evidence, options=options,
                        stimulus=stimulus, planted_misconception_id=planted, math_certificate=certificate))
    return tuple(out)

"""Regression contracts using minimal synthetic defect fixtures and scripted auditors."""
import json
from dataclasses import replace
import pytest
from slidemate.core.pipelines.independent_gates import validate_final, plan_slot
from slidemate.core.types import Task, TaskKind, Slide, Concept
from slidemate.llm.base import Response, GenerationParams

# Self-contained reductions of the pilot defects; no private runs or lecture files.
PROJECTION = Task('projection', TaskKind.EXPLAIN,
    'Choose two independent vectors in V together with one vector in V⊥. '
    'Explain why they form an eigenbasis for the orthogonal projection.', '')
REFERENT = Task('referent', TaskKind.CONTRAST,
    'Compare Article 3 and explain what it says sovereignty is a reuniting of.', '')
DECLARATIONS = (
    Slide(20, '1789 declaration', 'Article 1: Men are born and remain free and equal in rights. Article 3: The principle of all sovereignty rests essentially in the nation.'),
    Slide(21, '1791 declaration', 'Article 3: The principle of all sovereignty rests essentially in the nation, '
          'which is but the reuniting of woman and man.'),
)

class Auditor:
    name = 'independent-scripted-auditor'
    def __init__(self, failed_gate=None): self.failed_gate, self.requests = failed_gate, []
    def complete(self, request):
        self.requests.append(request)
        gate = request.tag.removeprefix('independent_')
        ok = gate != self.failed_gate
        fields = {'passed': ok, 'certain': True, 'reason': 'Independent check' if ok else 'Observed defect'}
        if gate == 'duplicate': fields.update(overlap_id=None if ok else 'earlier-task', plan_adherent=True, kind_adherent=True)
        if gate == 'duplicate':
            fields['application_evidence'] = dict(procedure='Use supplied rule', new_case='Explicit new case',
                required_work='Derive result', answer_present_in_source=False, only_retrieval_or_reordering=False)
        fields['explanation_evidence'] = {'relationship': 'Supported relation', 'required_reasoning': 'Interpret relation', 'only_definition_or_listing': False}
        fields['diagnosis_evidence'] = {'false_proposition': 'False claim', 'source_contradiction': 'Explicit source', 'correction': 'True claim', 'objectively_false': True}
        if gate == 'source': fields['claims_checked'] = 1
        if gate == 'premise': fields.update(solution='Checked independently', boundary_cases_checked=['zero vector'])
        return Response(json.dumps(fields), 'scripted')

@pytest.mark.parametrize('label,index,failed_gate', [
    ('history', 3, 'duplicate'), ('history', 6, 'duplicate'),
    ('math', 2, 'premise'), ('history', 7, 'source')])
def test_historical_defect_overrides_positive_critic(label,index,failed_gate):
    task = {
        ('history', 3): Task('candidate', TaskKind.EXPLAIN, 'Explain the Old Regime hierarchy using the source.', ''),
        ('history', 6): Task('candidate', TaskKind.APPLY, 'Apply Article 1 to a family claiming hereditary privileges.', ''),
        ('math', 2): PROJECTION,
        ('history', 7): REFERENT,
    }[(label, index)]
    earlier = (Task('earlier-task', task.kind,
        'Describe the Old Regime hierarchy.' if index == 3 else 'Apply Article 1 to inherited public office.', ''),) if failed_gate == 'duplicate' else ()
    slides = (Slide(1, 'Projection', 'Projection fixes vectors in V and sends perpendicular vectors to zero.'),) if label == 'math' else (
        (Slide(10, 'Old Regime', 'The clergy, nobility and third estate had unequal privileges.'),) if index == 3 else DECLARATIONS)
    provider = Auditor(failed_gate)
    plan = {'supported':True,'operation':'Fixed operation','demand':'Fixed demand','source_pages':[1]}
    checks = validate_final(task, plan, slides, earlier, (), provider,
                            params=GenerationParams())
    assert len(checks) == 3 and not all(c['passed'] for c in checks)
    assert failed_gate in [c['gate'] for c in checks if not c['passed']]
    assert [r.tag for r in provider.requests] == ['independent_duplicate','independent_source','independent_premise']
    assert len(json.loads(provider.requests[0].messages[0].text)['accepted_tasks']) == len(earlier)
    corrected_question = {
        ('history',3): 'Using page 10, explain how the Old Regime distinguished the three estates.',
        ('history',6): 'Using Article 3, explain where the Declaration locates sovereignty.',
        ('history',7): 'What does the 1791 text say the nation is a reuniting of?',
        ('math',2): 'For an orthogonal projection onto a plane V, choose two linearly independent vectors in V and one nonzero vector in V⊥. Explain why these form an eigenbasis.',
    }[(label,index)]
    corrected = Auditor()
    assert all(c['passed'] for c in validate_final(replace(task, question=corrected_question), plan,
        slides, earlier, (), corrected, params=GenerationParams()))


def test_zero_vector_counterexample_rejects_green_model_audit():
    task = PROJECTION
    verdicts = validate_final(task, {}, (Slide(1,'S','Source'),), (), (), Auditor(), params=GenerationParams())
    premise = next(v for v in verdicts if v['gate'] == 'premise')
    assert premise['passed'] is False
    assert any('zero' in x for x in premise['detail']['hard_failures'])


def test_relative_clause_referent_rejects_green_model_audit():
    task = REFERENT
    source = (Slide(21, 'Declaration', 'The principle of all sovereignty rests essentially in the nation, '
                    'which is but the reuniting of woman and man.'),)
    verdicts = validate_final(task, {}, source, (), (), Auditor(), params=GenerationParams())
    source_gate = next(v for v in verdicts if v['gate'] == 'source')
    assert source_gate['passed'] is False
    assert 'nation, not sovereignty' in source_gate['detail']['reason']
    corrected = replace(task, question='What does the text say the nation is a reuniting of?')
    assert all(v['passed'] for v in validate_final(corrected, {}, source, (), (), Auditor(), params=GenerationParams()))


def test_verbatim_relative_clause_quote_is_not_a_misattribution():
    # readiness_v6 ready/history c5: quoting the source clause verbatim was
    # misread as attributing the predicate to "which" and rejected four times.
    source = (Slide(21, 'Declaration', 'The principle of all sovereignty rests essentially in the nation, '
                    'which is but the reuniting of woman and man.'),)
    quoted = Task('c5-q1', TaskKind.CONTRAST, "How does 'the nation, which is but the reuniting of woman "
                  "and man' alter Article 3's account of where sovereignty rests?", '')
    assert all(v['passed'] for v in validate_final(quoted, {}, source, (), (), Auditor(), params=GenerationParams()))
    wrong = replace(quoted, question="How does 'the sovereignty, which is but the reuniting of woman and man' alter Article 3?")
    gate = next(v for v in validate_final(wrong, {}, source, (), (), Auditor(), params=GenerationParams()) if v['gate'] == 'source')
    assert gate['passed'] is False


def test_identity_counterexample_requires_dimension_boundary():
    task = Task('identity', TaskKind.EXPLAIN,
        'Explain why n distinct eigenvalues imply diagonalizability, and why Iₙ refutes the converse.', '')
    source = (Slide(9, 'Eigenvalues', 'An n by n matrix with n distinct eigenvalues is diagonalizable.'),)
    checks = validate_final(task, {}, source, (), (), Auditor(), params=GenerationParams())
    assert next(c for c in checks if c['gate'] == 'premise')['passed'] is False
    corrected = replace(task, question=task.question + ' For the converse counterexample, take n >= 2.')
    assert all(c['passed'] for c in validate_final(corrected, {}, source, (), (), Auditor(), params=GenerationParams()))


def test_universal_grammatical_subject_premise_rejects_green_model():
    task = Task('subjects', TaskKind.CONTRAST,
        'Compare Articles 1, 3 and 6. For each article, identify the specific wording that changes the grammatical subject.', '')
    slides = DECLARATIONS
    checks = validate_final(task, {}, slides, (), (), Auditor(), params=GenerationParams())
    source = next(c for c in checks if c['gate'] == 'source')
    assert source['passed'] is False
    assert any('Article 3 retains' in s for s in source['detail']['hard_failures'])
    corrected = replace(task, question=task.question.replace('For each article, identify the specific wording that changes the grammatical subject',
        'For each article, identify whether the grammatical subject changes, and identify any changed wording'))
    assert all(c['passed'] for c in validate_final(corrected, {}, slides, (), (), Auditor(), params=GenerationParams()))

class IncompleteAuditor(Auditor):
    def complete(self,request): return Response('{"passed":true}', 'scripted')

def test_incomplete_independent_review_is_fail_closed():
    task = Task('t1',TaskKind.EXPLAIN,'Explain source.','')
    checks = validate_final(task, {}, (Slide(1,'S','Source'),), (), (), IncompleteAuditor(),params=GenerationParams())
    assert len(checks)==3 and all(not c['passed'] for c in checks)


class RepairingAuditor(Auditor):
    """Drops the explain bookkeeping object once, then reports the same verdict completely."""
    def __init__(self): super().__init__(); self.duplicate_calls = 0
    def complete(self, request):
        data = json.loads(super().complete(request).text)
        if request.tag == 'independent_duplicate':
            self.duplicate_calls += 1
            if self.duplicate_calls == 1:
                data.pop('explanation_evidence')
        return Response(json.dumps(data), 'scripted')


def test_incomplete_explain_audit_is_repaired_without_losing_the_slot():
    provider = RepairingAuditor()
    checks = validate_final(Task('t', TaskKind.EXPLAIN, 'Explain the source relation.', ''), {},
                            (Slide(1, 'Source', 'Text'),), (), (), provider, params=GenerationParams())
    assert all(c['passed'] for c in checks)
    assert next(c for c in checks if c['gate'] == 'duplicate')['audit_attempts'] == 2
    assert [r.tag for r in provider.requests] == ['independent_duplicate', 'independent_duplicate',
                                                  'independent_source', 'independent_premise']
    assert json.loads(provider.requests[1].messages[0].text)['incomplete_audit'] == (
        'ModelOutputError: Missing explanation evidence')


def test_stated_failure_is_never_asked_again():
    class FailingIncompleteAuditor(Auditor):
        def complete(self, request):
            data = json.loads(super().complete(request).text)
            if request.tag == 'independent_duplicate':
                data.update(passed=False, overlap_id='earlier-task')
                data.pop('explanation_evidence')
            return Response(json.dumps(data), 'scripted')
    provider = FailingIncompleteAuditor()
    checks = validate_final(Task('t', TaskKind.EXPLAIN, 'Explain the source relation.', ''), {},
                            (Slide(1, 'Source', 'Text'),), (), (), provider, params=GenerationParams())
    duplicate = next(c for c in checks if c['gate'] == 'duplicate')
    assert duplicate['passed'] is False and duplicate['audit_attempts'] == 1
    assert [r.tag for r in provider.requests].count('independent_duplicate') == 1

class PlannedAuditor:
    name='planned'
    def __init__(self):self.requests=[]
    def complete(self,request):
        self.requests.append(request)
        if request.tag == 'slot_plan_review':
            return Response(json.dumps({'passed':True,'certain':True,'reason':'Distinct and supported',
                                        'overlap_id':None}),'scripted')
        return Response(json.dumps({'supported':True,'operation':'Compare source claims',
                                    'demand':'Same substantive comparison','source_pages':[1],
                                    'rationale':'Page 1 supplies both'}),'scripted')

def test_preflight_plan_rejects_repeated_demand_and_passes_prior_plans():
    provider=PlannedAuditor();slot={'source_context_pages':[1],'kind':'contrast','slot_id':'q2'}
    concept=Concept('c1','Title','Definition',1)
    prior=[{'slot_id':'q1','supported':True,'demand':'Same substantive comparison'}]
    result=plan_slot(provider,slot,concept,(Slide(1,'Source','Content'),),prior,params=GenerationParams())
    assert result['supported'] is False
    assert json.loads(provider.requests[0].messages[0].text)['prior_plans']==prior


class RepairingPlanner:
    name = 'repairing-planner'
    def __init__(self): self.requests=[]; self.plans=0; self.reviews=0
    def complete(self, request):
        self.requests.append(request)
        if request.tag == 'slot_plan':
            self.plans += 1
            demand = 'Overlapping demand' if self.plans == 1 else 'Independent source comparison'
            return Response(json.dumps({'supported':True,'operation':'Compare claims','demand':demand,
                'source_pages':[1],'rationale':'Page 1 supports it'}),'scripted')
        self.reviews += 1
        passed = self.reviews > 1
        return Response(json.dumps({'passed':passed,'certain':True,
            'reason':'Overlaps q01' if not passed else 'Distinct and supported',
            'overlap_id':'q01' if not passed else None}),'scripted')


def test_plan_review_rejects_then_replans_before_drafting():
    provider=RepairingPlanner();slot={'source_context_pages':[1],'kind':'contrast','slot_id':'q2'}
    result=plan_slot(provider,slot,Concept('c1','Title','Definition',1),(Slide(1,'Source','Content'),),
                     [{'slot_id':'q01','supported':True,'demand':'Earlier demand'}],params=GenerationParams())
    assert result['supported'] is True
    assert result['demand'] == 'Independent source comparison'
    assert [r.tag for r in provider.requests] == ['slot_plan','slot_plan_review','slot_plan','slot_plan_review']
    assert json.loads(provider.requests[2].messages[0].text)['prior_rejection'] == 'Overlaps q01'
    assert len(result['planning_attempts']) == 2


@pytest.mark.parametrize('defect', ['missing', 'answer_present_in_source', 'only_retrieval_or_reordering'])
def test_apply_requires_substantive_transfer_evidence(defect):
    class ApplicationAuditor(Auditor):
        def complete(self, request):
            response = super().complete(request)
            data = json.loads(response.text)
            if request.tag == 'independent_duplicate':
                if defect == 'missing':
                    data.pop('application_evidence')
                else:
                    data['application_evidence'][defect] = True
            return Response(json.dumps(data), 'scripted')
    task = Task('t1', TaskKind.APPLY, 'Order the listed events.', '')
    checks = validate_final(task, {}, (Slide(1, 'Chronology', 'Events'),), (), (),
                            ApplicationAuditor(), params=GenerationParams())
    assert not checks[0]['passed']
    assert all(c['passed'] for c in checks[1:])


def test_apply_plan_without_transfer_evidence_is_rejected_before_drafting():
    provider = PlannedAuditor()
    slot = {'source_context_pages': [1], 'kind': 'apply', 'slot_id': 'q1'}
    result = plan_slot(provider, slot, Concept('c1', 'Title', 'Definition', 1),
                       (Slide(1, 'Source', 'Content'),), [], params=GenerationParams())
    assert result['supported'] is False
    assert 'Missing application evidence' in result['rationale']
    assert len(result['planning_attempts']) == 3


@pytest.mark.parametrize('raw', ['[]', 'null', 'true'])
def test_nonobject_plan_fails_slot_without_crashing_run(raw):
    class NonobjectPlanner:
        def complete(self, request):
            return Response(raw, 'scripted')
    result = plan_slot(NonobjectPlanner(), {'source_context_pages': [1], 'kind': 'explain'},
                       Concept('c1', 'Title', 'Definition', 1), (Slide(1, 'Source', 'Content'),),
                       [], params=GenerationParams())
    assert result['supported'] is False
    assert len(result['planning_attempts']) == 3


@pytest.mark.parametrize('kind,field,flag,value,gate', [
    (TaskKind.EXPLAIN, 'explanation_evidence', 'only_definition_or_listing', True, 'duplicate'),
    (TaskKind.DIAGNOSE, 'diagnosis_evidence', 'objectively_false', False, 'premise')])
def test_unsupported_reasoning_rejects_otherwise_positive_verdict(kind, field, flag, value, gate):
    class EvidenceAuditor(Auditor):
        def complete(self, request):
            data = json.loads(super().complete(request).text)
            data[field][flag] = value
            return Response(json.dumps(data), 'scripted')
    checks = validate_final(Task('t', kind, 'Question', ''), {}, (Slide(1, 'Source', 'Text'),),
                            (), (), EvidenceAuditor(), params=GenerationParams())
    assert not next(c for c in checks if c['gate'] == gate)['passed']


def test_citation_repair_offers_exact_source_without_accepting_bad_quote():
    from slidemate.core.agents.curator import _citation_source_hint
    from slidemate.core.validation import quote_in
    source = 'Key comparison:\nalmu(1) = 2,\ngemu(1) = 1.\n(Not equal!)'
    bad = 'alm u(1) = 2, gemu(1) = 1. (Not equal!)'
    hint = _citation_source_hint(bad, Slide(7, 'Multiplicity', source))
    assert 'exact_source_candidates' in hint
    assert 'almu(1) = 2,' in hint
    assert not quote_in(bad, source)


def test_unicode_subscripts_do_not_hide_zero_vector_defect():
    task = Task('projection', TaskKind.EXPLAIN,
        'For projection onto V, explain why choosing two linearly independent vectors '
        'v₁, v₂ ∈ E₁ together with a vector v₃ ∈ E₀ produces an eigenbasis.', '')
    checks = validate_final(task, {}, (Slide(3, 'Projection', 'E0 is the perpendicular line'),),
                            (), (), Auditor(), params=GenerationParams())
    assert not next(c for c in checks if c['gate'] == 'premise')['passed']
    fixed = replace(task, question=task.question.replace('a vector v₃', 'a nonzero vector v₃'))
    assert all(c['passed'] for c in validate_final(fixed, {}, (Slide(3, 'Projection', 'Source'),),
                                                (), (), Auditor(), params=GenerationParams()))


def test_explicit_unsupported_plan_is_not_a_schema_error():
    class Unsupported:
        def complete(self, request):
            return Response('{"supported":false,"rationale":"No supported reasoning operation"}', 'scripted')
    plan = plan_slot(Unsupported(), {'kind':'explain','source_context_pages':[1]},
        Concept('c','Title','Definition',1), (Slide(1,'Title','Text'),), [], params=GenerationParams())
    assert plan['supported'] is False
    assert plan['rationale'] == 'No supported reasoning operation'
    assert len(plan['planning_attempts']) == 1


def test_number_only_variant_is_a_gross_repeat_in_verbatim_mode():
    # readiness 2026-11-29 CS106A pilot: c9-q2/q4/q5/q6 differed only in width/height.
    source = (Slide(5, 'GFace', 'GFace places eyes, nose and mouth at fractional positions of width and height.'),)
    first = Task('c9-q2', TaskKind.APPLY, 'A GFace is constructed with width = 200 and height = 100. '
                 'Using the fractional placement formulas, compute the coordinates passed to add for each eye.', '')
    clone = replace(first, id='c9-q4', question=first.question.replace('200', '400').replace('100', '200'))
    other = replace(first, id='c9-q3', question='Explain why GFace stores its features as instance variables '
                    'rather than recomputing them inside paint, citing the constructor on page 5.')
    gates = validate_final(clone, {}, source, (first,), (), Auditor(), params=GenerationParams(), dedup='verbatim_numbers')
    dup = next(v for v in gates if v['gate'] == 'duplicate')
    assert dup['passed'] is False and dup['detail']['overlap_id'] == 'c9-q2'
    assert all(v['passed'] for v in validate_final(other, {}, source, (first,), (), Auditor(),
               params=GenerationParams(), dedup='verbatim_numbers'))
    # v8 ('verbatim') and the older semantic protocol keep allowing number-only variants.
    for mode in ('verbatim', 'semantic'):
        assert next(v for v in validate_final(clone, {}, source, (first,), (), Auditor(), params=GenerationParams(),
                    dedup=mode) if v['gate'] == 'duplicate')['passed'] is True


def test_identical_plan_wording_is_not_rejected_in_verbatim_mode():
    from slidemate.core.pipelines.independent_gates import plan_slot
    import json as _json
    class Planner:
        name = 'scripted'
        def __init__(self): self.calls = []
        def complete(self, request):
            self.calls.append(request.tag)
            if request.tag == 'slot_plan':
                return Response(_json.dumps({'supported': True, 'operation': 'Compute', 'demand': 'Compute the eye coordinates',
                                             'source_pages': [5], 'rationale': 'Page 5.'}), 'scripted')
            return Response(_json.dumps({'passed': True, 'certain': True, 'reason': 'Fine', 'overlap_id': None}), 'scripted')
    slot = {'slot_id': 'q09', 'kind': 'explain', 'source_context_pages': [5]}
    concept = Concept('c9', 'GFace', 'Def', 5)
    prior = [{'slot_id': 'q02', 'supported': True, 'demand': 'Compute the eye coordinates'}]
    source = (Slide(5, 'GFace', 'text'),)
    assert plan_slot(Planner(), slot, concept, source, prior, params=GenerationParams(), dedup='verbatim_numbers')['supported'] is True
    # v8 ('verbatim') and semantic keep the exact plan-text check.
    for mode in ('verbatim', 'semantic'):
        assert plan_slot(Planner(), slot, concept, source, prior, params=GenerationParams(), dedup=mode)['supported'] is False


def test_exact_plan_text_check_can_be_disabled_in_v8_mode():
    import json as _json
    class Planner:
        name = 'scripted'
        def complete(self, request):
            if request.tag == 'slot_plan':
                return Response(_json.dumps({'supported': True, 'operation': 'Compute', 'demand': 'Same words',
                                             'source_pages': [5], 'rationale': 'Page 5.'}), 'scripted')
            return Response(_json.dumps({'passed': True, 'certain': True, 'reason': 'Fine', 'overlap_id': None}), 'scripted')
    slot, concept = {'slot_id': 'q09', 'kind': 'explain', 'source_context_pages': [5]}, Concept('c9', 'T', 'D', 5)
    prior, source = [{'slot_id': 'q02', 'supported': True, 'demand': 'Same words'}], (Slide(5, 'T', 'text'),)
    assert plan_slot(Planner(), slot, concept, source, prior, params=GenerationParams(), dedup='verbatim',
                     exact_plan_text_check=False)['supported'] is True
    assert plan_slot(Planner(), slot, concept, source, prior, params=GenerationParams(), dedup='verbatim')['supported'] is False


@pytest.mark.parametrize('dedup', ['semantic', 'verbatim', 'verbatim_numbers'])
def test_exact_repeat_rejected_without_model_duplicate_call(dedup):
    # 2026-11-30 v10 lec04: the LLM gate passed c2-q10/c2-q12 identical to accepted c2-q7.
    stimulus = 'Since ns and n0 share Ψ, they must be the same quantity: ns = n0.'
    accepted = Task('c2-q7', TaskKind('diagnose'), 'Identify and correct the false belief in the stimulus.', '',
                    stimulus=stimulus)
    candidate = replace(accepted, id='c2-q10', question='identify and correct the false belief  in the stimulus',
                        stimulus=stimulus.upper())
    provider = Auditor()
    verdicts = validate_final(candidate, {}, (Slide(1, 'S', 'Source'),), (accepted,), (), provider,
                              params=GenerationParams(), dedup=dedup)
    duplicate = next(v for v in verdicts if v['gate'] == 'duplicate')
    assert duplicate['passed'] is False and duplicate['detail']['overlap_id'] == 'c2-q7'
    assert 'independent_duplicate' not in [r.tag for r in provider.requests]


def test_different_stimulus_or_numbers_is_not_exact_repeat():
    from slidemate.core.pipelines.independent_gates import exact_repeat
    base = Task('a', TaskKind('apply'), 'Compute c1 for K = 3.2e9 Pa and rho = 800 kg/m^3.', '')
    assert exact_repeat(replace(base, id='b', question='Compute c1 for K = 1.8e9 Pa and rho = 450 kg/m^3.'), (base,)) is None
    diag = Task('d', TaskKind('diagnose'), 'Identify and correct the false belief in the stimulus.', '', stimulus='ns = n0.')
    assert exact_repeat(replace(diag, id='e', stimulus='ns = |Ψ|².'), (diag,)) is None
    assert exact_repeat(replace(base, id='f'), (base,)) == 'a'

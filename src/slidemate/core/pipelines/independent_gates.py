"""Mandatory, recorded audits for the fixed-budget authoring protocol.

The three calls are separate from the Pedagogy Critic. Their judgments remain
model judgments, so a passing result is not a mathematical proof or gold label.
Missing fields, uncertainty and transport failures never yield a passing slot.
"""
import json
import re
from dataclasses import dataclass
from ..agents.base import images_for, json_request, slides_payload
from ..errors import ModelOutputError
from ..types import to_dict
from ..validation import parse_json
from ...llm.base import ProviderError

PLAN_SYSTEM = '''Plan exactly one fixed question slot before drafting. Return JSON with supported (boolean), operation (specific learning operation), demand (unique substantive reasoning demand), source_pages (integer array), rationale (source support or reason unsupported). Compare all prior plans. Different wording, numbers, kind or Bloom label alone do not make a demand unique. If source support or distinctness is uncertain, set supported=false. Do not write a question.'''
PLAN_REVIEW_SYSTEM = '''Independently review one proposed slot plan before drafting. Compare its actual operation, reasoning chain, and source facts with every prior accepted plan. Check that it is one coherent demand, matches the fixed concept objective and kind, and is supported by the supplied source pages. Return JSON {"passed":boolean,"certain":boolean,"reason":"specific finding","overlap_id":null-or-slot-id}. Different wording, numbers, kind, or Bloom label alone do not create a unique demand. If uncertain, passed=false.'''
SYSTEMS = {
 'duplicate': '''Independent semantic duplicate, fixed-plan, and kind auditor. Compare the required operation, reasoning chain, and facts of the candidate with the ACTUAL accepted tasks. Plans only describe intent and are not evidence that an operation was executed. Check separately that the candidate performs its own fixed plan's substantive demand without replacing it, and that its declared kind represents the ACTUAL operation. In particular, 'apply' requires transferring a method to a new case; copying an already ordered list or explaining a supplied proof is not application. Return JSON {"passed":boolean,"certain":boolean,"plan_adherent":boolean,"kind_adherent":boolean,"reason":"specific comparison of actual tasks, plan and kind","overlap_id":null-or-task-id}. A superficial wording, number, kind or Bloom change is not distinct. If uncertain, passed=false. Inspect the actual demand; sharing source alone is not duplication.''',
 'source': '''Independent source-claim auditor. Inspect every material claim in question, answer and rubric, plus the supplied source text and images. For diagnose tasks, distinguish the single intended false belief from true contextual statements: true context is allowed and must not cause rejection; verify that the false belief is clearly identifiable and source-contradicting. Images are first-class supplied evidence, so visible content need not also appear in extracted text or the task evidence list. Validate the candidate's actual claims; unused wording in the plan rationale is not a candidate claim. Check subject, antecedent, referent, causal relations, page evidence and unstated facts. Return JSON {"passed":boolean,"certain":boolean,"reason":"specific source support or defect","claims_checked":integer}. A verbatim citation alone is insufficient. If any candidate claim is unsupported or its referent differs, or if uncertain, passed=false.''',
 'premise': '''Independent premise and solver auditor. Solve the task from scratch using supplied source and stated conditions; do not use the Critic verdict. Check existence conditions, zero/degenerate boundary cases, mathematical/logical correctness and answerability. For diagnose, find the single intended false belief and its valid correction. Return JSON {"passed":boolean,"certain":boolean,"reason":"solution or counterexample","solution":"worked independent answer","boundary_cases_checked":["specific case"]}. If conditions are insufficient, a boundary case breaks the conclusion, or the solution cannot be established, passed=false.'''
}


SYSTEMS['premise'] += ''' For chronology boundaries, distinguish stated precision
from inferred precision. Shared endpoint years do not determine month/day cutoffs.
If a question demands a unique phase for an event in an overlapping endpoint year,
require explicit source evidence resolving the boundary. Do not invent an inclusive
or exclusive interval convention, or use outside historical knowledge.'''

# Require inspectable evidence for the operation, rather than a bare kind verdict.
SYSTEMS['duplicate'] += """ For every apply task also return application_evidence with
procedure (the source-taught rule or method), new_case (the stated conditions to
which it is applied), and required_work (what the learner must derive), all
nonempty strings; plus answer_present_in_source and only_retrieval_or_reordering,
both booleans. Set kind_adherent=false if either boolean is true. Reading dates,
copying a chronological list, finding its neighbors, restating a supplied proof,
or substituting labels into an already solved source example is not transfer.
Do not justify these operations as application merely by calling them sequencing.
A new case must require executing the source procedure, not just locating facts.
For other kinds application_evidence may be null."""


PLAN_SYSTEM += """ An apply plan must specify a source-taught procedure and a new
case requiring execution. Copying an ordered list, retrieving neighbors, and
explaining an existing proof are not apply. Mark unsupported when no transfer
fits the fixed objective; do not manufacture a new historical fact."""
PLAN_REVIEW_SYSTEM += ' For every apply task' + SYSTEMS['duplicate'].split(' For every apply task', 1)[1]


_APPLICATION_SCHEMA = ' application_evidence MUST be an object with exactly these fields: ' + json.dumps({
    'procedure': 'source rule', 'new_case': 'stated new conditions', 'required_work': 'derivation',
    'answer_present_in_source': False, 'only_retrieval_or_reordering': False}) + '. Both booleans belong INSIDE application_evidence, never at top level.'
PLAN_REVIEW_SYSTEM += _APPLICATION_SCHEMA
SYSTEMS['duplicate'] += _APPLICATION_SCHEMA
SYSTEMS['duplicate'] += ''' For explain also return explanation_evidence:
{"relationship":"specific source-supported relation the learner must explain",
"required_reasoning":"inference or interpretation required beyond repeating source wording",
"only_definition_or_listing":false}. A definition plus listed headings is recall,
even if the question calls it explanation or asks to distinguish label from features.
If only_definition_or_listing=true, kind_adherent=false.'''
SYSTEMS['premise'] += ''' For diagnose also return diagnosis_evidence:
{"false_proposition":"exact false assertion in stimulus", "source_contradiction":"specific source evidence that contradicts it",
"correction":"supported corrected proposition", "objectively_false":true}.
Ideological tension or moral criticism is not a logical contradiction. Restricting
membership to free people is compatible with slavery. If the alleged error is only
a debatable judgment about consistency or tension, set objectively_false=false.'''


PLAN_SYSTEM += '\nUse this exact JSON object schema for a supported plan: ' + json.dumps({
    'supported': True, 'operation': 'specific operation', 'demand': 'substantive demand',
    'source_pages': [1], 'rationale': 'source support'}) + '. For unsupported return {"supported":false,"rationale":"specific reason"}. Return JSON only, never prose. Previous_plan and prior_rejection are diagnostic data, not source evidence.'
_DISTINCTNESS = ''' Duplicate means substantially the same required reasoning on the
same substantive facts, or a trivial subset. Sharing a generic verb such as explain,
compare or synthesize is NOT duplication. Economics and citizenship interpretations
using different facts are not duplicates just because both synthesize indicators.
Do not claim a prior plan was executed: plans are intentions. A richer task may
share a substep but must add substantive work; check the actual required work.
For rejection name the overlapping facts AND reasoning, not just the task kind.'''
PLAN_REVIEW_SYSTEM += _DISTINCTNESS
SYSTEMS['duplicate'] += _DISTINCTNESS
SYSTEMS['premise'] += ''' In concatenated eigenspace bases, different vectors can
share the same eigenvalue. Never assume all vector-indexed eigenvalues are distinct.
For a first-dependence proof, nontriviality after applying A-lambda I needs a nonzero
coefficient from another eigenspace: independence within the current eigenspace
excludes dependence using only that eigenspace. Check this argument explicitly.
Do not fill missing source relationships with outside causal knowledge. A national
slave-transport share alone does not establish a specific colony's labor supply.'''

# The per-kind evidence objects are the fields this long audit prompt most often
# drops, so each is restated last, immediately before the auditor answers. An audit
# missing one is incomplete and cannot pass, whatever verdict it reports.
SYSTEMS['duplicate'] += (' An explain audit MUST also return explanation_evidence as an object with exactly these fields: '
    + json.dumps({'relationship': 'source-supported relation the learner must explain',
                  'required_reasoning': 'inference required beyond repeating source wording',
                  'only_definition_or_listing': False})
    + '. Return it for every explain task, including one you judge passing; never at top level, never omitted.')
SYSTEMS['premise'] += (' A diagnose audit MUST also return diagnosis_evidence as an object with exactly these fields: '
    + json.dumps({'false_proposition': 'exact false assertion in the stimulus',
                  'source_contradiction': 'source evidence that contradicts it',
                  'correction': 'supported corrected proposition', 'objectively_false': True})
    + '. Return it for every diagnose task, including one you judge passing; never at top level, never omitted.')


def _application_supported(data):
    evidence = data.get('application_evidence')
    if not isinstance(evidence, dict):
        raise ModelOutputError('Missing application evidence')
    for key in ('procedure', 'new_case', 'required_work'):
        if not isinstance(evidence.get(key), str) or not evidence[key].strip():
            raise ModelOutputError('Missing application evidence: ' + key)
    for key in ('answer_present_in_source', 'only_retrieval_or_reordering'):
        if type(evidence.get(key)) is not bool:
            raise ModelOutputError('Missing application check: ' + key)
    return not (evidence['answer_present_in_source'] or evidence['only_retrieval_or_reordering'])


def _hard_premise_failures(task):
    """Reject a proven missing basis premise; absence of a match is not proof."""
    question = str(getattr(task, 'question', '')).casefold().replace('−', '-').translate(str.maketrans('₀₁₂₃₄₅₆₇₈₉', '0123456789'))
    failures = []
    if ('converse' in question and 'distinct eigenvalues' in question
            and re.search(r'\bi[ₙn](?:\b|\W)', question)
            and not re.search(r'\bn\s*(?:≥|>=|>|at least)\s*2\b|\bn\s+(?:is|must be)\s+(?:at least|greater than)\s+(?:1|one)\b', question)):
        failures.append('The identity matrix refutes the converse only for n >= 2; at n = 1 it has one distinct eigenvalue.')
    if not re.search(r'\beigenbasis\b', question) or not re.search(r'\b(?:choos|select|tak)\w*\b', question):
        return failures
    if not re.search(r'\b(?:v1|v2|v3|vectors?)\b', question):
        return failures
    # A vector from an eigenspace may be zero. Two vectors from a plane may
    # also be dependent. Neither condition follows from membership alone.
    if re.search(r'\b(?:v1|v2|two vectors?)\b.*\b(?:e1|v)\b', question) and not re.search(
            r'\b(?:independent|basis of|basis for|basis in)\b', question):
        failures.append('A claimed eigenbasis chooses multiple vectors from an eigenspace without requiring linear independence.')
    if re.search(r'\b(?:v3|one vector)\b.*(?:e0|v⊥|v\s*perp|perpendicular)', question) and not re.search(
            r'\b(?:nonzero|non-zero|non zero|unit vector|basis of|basis for)\b', question):
        failures.append('A claimed eigenbasis chooses a vector from an eigenspace or perpendicular line without excluding zero.')
    return failures


# verbatim: v8 protocol (gross near-verbatim repeats only).
# verbatim_numbers: v9 protocol; also number-only variants are repeats, and identical
# plan wording alone is not. VERBATIM_MODES share every other verbatim behaviour.
DEDUP_MODES = ('semantic', 'verbatim', 'verbatim_numbers')
VERBATIM_MODES = ('verbatim', 'verbatim_numbers')
VERBATIM_DEDUP = """

DUPLICATE POLICY OVERRIDE (verbatim mode; this paragraph takes precedence over every
earlier duplicate, distinctness, overlap or uniqueness instruction above): a candidate
is a duplicate ONLY when it is a gross repeat of an accepted task or prior plan, that is
the same question on the same case and the same facts, identical or nearly word for word,
differing at most in phrasing. The same skill, procedure, theorem or operation applied to a
different case, matrix, numbers, example, article, passage or scenario is NOT a duplicate.
A different kind or Bloom level on the same facts is NOT a duplicate. Sharing a concept,
source page or method is NOT a duplicate. Set overlap_id only for a gross repeat, and then
name the repeated task. Every other requirement (source support, answerability,
correctness, kind adherence, evidence objects) is unchanged and stays strict."""
VERBATIM_NUMBERS_DEDUP = """

DUPLICATE POLICY OVERRIDE (verbatim_numbers mode; this paragraph takes precedence over every
earlier duplicate, distinctness, overlap or uniqueness instruction above): a candidate
is a duplicate ONLY when it is a gross repeat of an accepted task or prior plan, that is
the same question on the same case and the same facts, identical or nearly word for word,
differing at most in phrasing. A task that keeps an accepted task's wording and required
steps and changes only its numbers, values, sizes or coordinates is ALSO a gross repeat.
The same skill, procedure, theorem or operation applied to a genuinely different case,
example, article, passage or scenario, with a different question, is NOT a duplicate.
A different kind or Bloom level on the same facts is NOT a duplicate. Sharing a concept,
source page or method is NOT a duplicate. Set overlap_id only for a gross repeat, and then
name the repeated task. Every other requirement (source support, answerability,
correctness, kind adherence, evidence objects) is unchanged and stays strict."""


NUMBER_VARIANT_THRESHOLD = 0.85


def _masked_words(task):
    text = ' '.join(str(getattr(task, f, '') or '') for f in ('question', 'stimulus'))
    return set(re.findall(r'\w+', re.sub(r'\d+(?:[.,]\d+)?', '#', text).casefold()))


def number_variant(task, others, threshold=NUMBER_VARIANT_THRESHOLD):
    """Return (task_id, overlap) when `task` repeats an accepted task with only numbers changed.

    Numbers are masked before comparing words. Calibrated on the 2026-11-29 pilots:
    number-swapped clones score >= 0.91, the closest distinct pair 0.67.
    """
    words = _masked_words(task)
    best = None
    for other in others:
        theirs = _masked_words(other)
        overlap = len(words & theirs) / len(words | theirs) if words | theirs else 0.0
        if overlap >= threshold and (best is None or overlap > best[1]):
            best = (other.id, overlap)
    return best


def _normalized_text(task):
    text = ' '.join(str(getattr(task, f, '') or '') for f in ('question', 'stimulus'))
    return ' '.join(re.findall(r'\w+', text.casefold()))


def exact_repeat(task, others):
    """Return the id of an accepted task with the same question and stimulus, else None.

    Case, whitespace and punctuation are ignored; numbers are kept, so number-only
    variants are not caught here (that is `number_variant`, v9 only). Applies in every
    dedup mode: an identical task is a gross repeat under every protocol, and the LLM
    duplicate gate was observed to pass such repeats (2026-11-30 v10 lec04 run).
    """
    mine = _normalized_text(task)
    if not mine:
        return None
    return next((other.id for other in others if _normalized_text(other) == mine), None)


def _dedup_system(system, dedup):
    if dedup not in DEDUP_MODES:
        raise ValueError(f'Unknown dedup mode {dedup!r}')
    return system + {'verbatim': VERBATIM_DEDUP, 'verbatim_numbers': VERBATIM_NUMBERS_DEDUP}.get(dedup, '')


def _hard_source_failures(task, slides):
    """Check explicit relative-clause referents where the question restates them.

    This handles a verifiable grammar relation; other source claims still need
    the source auditor. It does not treat a diagnose stimulus as an assertion.
    """
    if getattr(task, 'kind', None) and str(getattr(task.kind, 'value', task.kind)) == 'diagnose':
        return []
    source = ' '.join(str(getattr(s, 'text', '')) for s in slides)
    source = re.sub(r'\s+', ' ', source).casefold()
    assertion_parts = [str(getattr(task, 'question', '')), str(getattr(task, 'reference_answer', ''))]
    assertion_parts.extend(str(getattr(r, 'expected', '')) for r in getattr(task, 'rubric', ()))
    question = re.sub(r'\s+', ' ', ' '.join(assertion_parts)).casefold()
    failures = []
    for match in re.finditer(r'\b([a-z]+),\s*which is (?:but )?(?:the |a )?([a-z]+(?: of)?)\b', source):
        referent, predicate = match.groups()
        for claim in re.finditer(r'\b([a-z]+) is (?:but )?(?:the |a )?' + re.escape(predicate) + r'\b', question):
            claimed = claim.group(1)
            # A verbatim restatement ("nation, which is but the ...") keeps the
            # source's own relative pronoun; its referent is the preceding noun.
            if claimed in ('which', 'that', 'who'):
                head = re.search(r'\b([a-z]+),?\s*$', question[:claim.start()])
                if head and head.group(1) == referent:
                    continue
            if claimed != referent:
                failures.append(f'Source attributes "{predicate}" to {referent}, not {claimed}.')
    if re.search(r'\bfor each article\b.*\bchanges? the grammatical subject\b', question):
        by_page = []
        for slide in slides:
            articles = {}
            for match in re.finditer(r'\barticle\s+(\d+)\s*:\s*(.{0,140}?)\b(?:is|are|rests|should)\b',
                                     re.sub(r'\s+', ' ', str(getattr(slide, 'text', ''))).casefold()):
                articles[match.group(1)] = re.sub(r'\W+', ' ', match.group(2)).strip()
            by_page.append(articles)
        if len(by_page) >= 2:
            for number in set(by_page[0]) & set(by_page[1]):
                if by_page[0][number] and by_page[0][number] == by_page[1][number]:
                    failures.append(f'Article {number} retains the same grammatical subject across the source versions.')
    return failures


def _complete_json(provider, system, payload, *, tag, params, slides=()):
    request = json_request(system, payload, tag=tag, params=params,
                           images=images_for(slides, enabled=True, limit=100))
    response = provider.complete(request)
    return parse_json(response.text)


def plan_slot(provider, slot, concept, slides, prior_plans, *, params, max_attempts=3, dedup='semantic',
              exact_plan_text_check=True):
    plan_system, review_system = _dedup_system(PLAN_SYSTEM, dedup), _dedup_system(PLAN_REVIEW_SYSTEM, dedup)
    attempts = []
    feedback = None
    prior_response = None
    for attempt in range(1, max_attempts + 1):
        payload = {'slot': slot, 'concept': to_dict(concept), 'source': slides_payload(slides),
                   'prior_plans': prior_plans, 'attempt': attempt, 'prior_rejection': feedback, 'previous_plan': prior_response}
        try:
            data = _complete_json(provider, plan_system, payload, tag='slot_plan', params=params, slides=slides)
            prior_response = data
            if not isinstance(data, dict): raise ModelOutputError('Plan must be a JSON object')
            if not isinstance(data.get('supported'), bool): raise ModelOutputError('Plan missing supported boolean')
            if data['supported'] is False:
                reason = data.get('rationale')
                if not isinstance(reason, str) or not reason.strip():
                    raise ModelOutputError('Unsupported plan missing rationale')
                attempts.append({'attempt': attempt, 'plan': data, 'review': {'passed': False, 'reason': reason}})
                return {'supported': False, 'operation': '', 'demand': '', 'source_pages': [],
                        'rationale': reason, 'planning_attempts': attempts}
            for key in ('operation','demand','rationale'):
                if not isinstance(data.get(key), str) or not data[key].strip():
                    raise ModelOutputError('Plan missing '+key)
            pages = data.get('source_pages')
            if not isinstance(pages,list) or not pages or any(type(p) is not int for p in pages):
                raise ModelOutputError('Plan missing source pages')
            if not set(pages).issubset(set(slot['source_context_pages'])):
                raise ModelOutputError('Plan cites pages absent from the fixed source context')
            if not data['supported']:
                attempts.append({'attempt': attempt, 'plan': data, 'review': {'passed': False, 'reason': data['rationale']}})
                feedback = data['rationale']
                continue
            # Verbatim mode judges repeats on the task itself; identical plan wording alone
            # is not a repeated question, so the exact-text check applies only otherwise.
            same = None if (dedup == 'verbatim_numbers' or not exact_plan_text_check) else next((p for p in prior_plans if p.get('supported')
                         and data['demand'].strip().casefold() == p['demand'].strip().casefold()), None)
            if same is not None:
                raise ModelOutputError(f"Plan demand text is identical to slot {same.get('slot_id')}'s; "
                                       'state the specific new case, facts or operation that make this slot different')
            review_payload = {**payload, 'proposed_plan': data}
            review = _complete_json(provider, review_system, review_payload,
                                    tag='slot_plan_review', params=params, slides=slides)
            if not isinstance(review, dict): raise ModelOutputError('Plan review must be a JSON object')
            if type(review.get('passed')) is not bool or type(review.get('certain')) is not bool:
                raise ModelOutputError('Plan review missing mandatory booleans')
            if not isinstance(review.get('reason'), str) or not review['reason'].strip():
                raise ModelOutputError('Plan review missing reason')
            if 'overlap_id' not in review or (review['overlap_id'] is not None and not isinstance(review['overlap_id'], str)):
                raise ModelOutputError('Plan review missing or malformed overlap_id')
            application_ok = _application_supported(review) if slot.get('kind') == 'apply' else True
            passed = review['passed'] and review['certain'] and review['overlap_id'] is None and application_ok
            attempts.append({'attempt': attempt, 'plan': data, 'review': review})
            if passed:
                return {**data, 'planning_attempts': attempts}
            feedback = review['reason']
        except (ModelOutputError, ProviderError, KeyError, TypeError, ValueError) as exc:
            feedback = f'{type(exc).__name__}: {exc}'
            attempts.append({'attempt': attempt, 'review': {'passed': False, 'reason': feedback}})
    return {'supported': False, 'operation': '', 'demand': '', 'source_pages': [],
            'rationale': f'No independently verified distinct plan after {max_attempts} attempts: {feedback}',
            'planning_attempts': attempts}


def validate_final(task, plan, slides, accepted_tasks, accepted_plans, provider, *, params, max_attempts=2, dedup='semantic'):
    """Return all verdicts; no positive Critic result can override a failure.

    An incomplete audit is asked once more, naming the defect: a dropped
    bookkeeping object is a reporting failure of the auditor, not a finding
    against the task. Repair never revisits a judgment already stated, so a
    response reporting passed=false is final and is not asked again, and an
    audit still incomplete on the last attempt remains a failure.
    """
    payload = {'task': to_dict(task), 'plan': plan, 'source': slides_payload(slides),
               'accepted_tasks': [to_dict(t) for t in accepted_tasks], 'accepted_plans': accepted_plans}
    verdicts = []
    repeat = exact_repeat(task, accepted_tasks)
    variant = number_variant(task, accepted_tasks) if dedup == 'verbatim_numbers' else None
    for gate in ('duplicate','source','premise'):
        if gate == 'duplicate' and repeat is not None:
            reason = (f'Gross repeat: the candidate has the same question and stimulus as accepted task {repeat} '
                      '(exact match after normalising case, whitespace and punctuation). '
                      'Ask a genuinely different question.')
            verdicts.append({'gate': gate, 'passed': False, 'audit_attempts': 0,
                             'detail': {'passed': False, 'certain': True, 'reason': reason,
                                        'overlap_id': repeat, 'hard_failures': [reason]}})
            continue
        if gate == 'duplicate' and variant is not None:
            reason = (f'Gross repeat: the candidate keeps the wording and steps of accepted task {variant[0]} '
                      f'and changes only its numbers (word overlap {variant[1]:.2f} with numbers masked). '
                      'Ask a genuinely different question, not new values in the same one.')
            verdicts.append({'gate': gate, 'passed': False, 'audit_attempts': 0,
                             'detail': {'passed': False, 'certain': True, 'reason': reason,
                                        'overlap_id': variant[0], 'hard_failures': [reason]}})
            continue
        defect = None
        for attempt in range(1, max_attempts + 1):
            data = None
            try:
                system = _dedup_system(SYSTEMS[gate], dedup) if gate == 'duplicate' else SYSTEMS[gate]
                data = _complete_json(provider, system,
                                      payload if defect is None else {**payload, 'incomplete_audit': defect},
                                      tag='independent_'+gate, params=params, slides=slides)
                if type(data.get('passed')) is not bool or type(data.get('certain')) is not bool:
                    raise ModelOutputError('Missing mandatory verdict booleans')
                if not isinstance(data.get('reason'),str) or not data['reason'].strip():
                    raise ModelOutputError('Missing reason')
                if gate == 'duplicate':
                    if type(data.get('plan_adherent')) is not bool: raise ModelOutputError('Missing plan-adherence verdict')
                    if type(data.get('kind_adherent')) is not bool: raise ModelOutputError('Missing kind-adherence verdict')
                    if 'overlap_id' not in data or (data['overlap_id'] is not None and not isinstance(data['overlap_id'], str)):
                        raise ModelOutputError('Missing or malformed overlap_id')
                    if data['passed'] and (data['overlap_id'] is not None or not data['plan_adherent'] or not data['kind_adherent']):
                        if dedup not in VERBATIM_MODES:
                            raise ModelOutputError('Contradictory duplicate or plan-adherence verdict')
                        # The specific finding (repeat, plan or kind) is the judgment; a
                        # stray passed=true does not override it. Fail closed, no retry.
                        data['passed'] = False
                        data['reason'] = 'Finding overrides passed=true (' + ', '.join(
                            n for n, bad in (('overlap_id set', data['overlap_id'] is not None),
                                             ('plan_adherent=false', not data['plan_adherent']),
                                             ('kind_adherent=false', not data['kind_adherent'])) if bad) + '): ' + str(data.get('reason', ''))
                if gate == 'duplicate' and str(getattr(task.kind, 'value', task.kind)) == 'apply':
                    if not _application_supported(data):
                        data['passed'] = False
                        data['kind_adherent'] = False
                if gate == 'source' and (type(data.get('claims_checked')) is not int or data['claims_checked'] < 1):
                    raise ModelOutputError('No claims checked')
                if gate == 'premise' and (not isinstance(data.get('solution'),str) or not data['solution'].strip()
                                         or not isinstance(data.get('boundary_cases_checked'),list)
                                         or not data['boundary_cases_checked']
                                         or any(not isinstance(x,str) or not x.strip() for x in data['boundary_cases_checked'])):
                    raise ModelOutputError('No independent solution or boundary audit')
                kind = str(getattr(task.kind, 'value', task.kind))
                if gate == 'duplicate' and kind == 'explain':
                    evidence = data.get('explanation_evidence')
                    if not isinstance(evidence, dict) or any(not isinstance(evidence.get(k), str) or not evidence[k].strip()
                            for k in ('relationship', 'required_reasoning')) or type(evidence.get('only_definition_or_listing')) is not bool:
                        raise ModelOutputError('Missing explanation evidence')
                    if evidence['only_definition_or_listing']:
                        data['passed'] = False
                if gate == 'premise' and kind == 'diagnose':
                    evidence = data.get('diagnosis_evidence')
                    if not isinstance(evidence, dict) or any(not isinstance(evidence.get(k), str) or not evidence[k].strip()
                            for k in ('false_proposition', 'source_contradiction', 'correction')) or type(evidence.get('objectively_false')) is not bool:
                        raise ModelOutputError('Missing diagnosis evidence')
                    if not evidence['objectively_false']:
                        data['passed'] = False
                passed = data['passed'] and data['certain']
                if gate == 'source':
                    hard_failures = _hard_source_failures(task, slides)
                    if hard_failures:
                        passed = False
                        data['hard_failures'] = hard_failures
                        data['reason'] = '; '.join(hard_failures) + ' Model audit: ' + data['reason']
                if gate == 'premise':
                    hard_failures = _hard_premise_failures(task)
                    if hard_failures:
                        passed = False
                        data['hard_failures'] = hard_failures
                        data['reason'] = '; '.join(hard_failures) + ' Model audit: ' + data['reason']
                verdicts.append({'gate':gate, 'passed':passed, 'detail':data, 'audit_attempts':attempt})
                break
            except Exception as exc:
                defect = f'{type(exc).__name__}: {exc}'
                # Only an audit that reported no defect of its own is asked again;
                # a stated failure, and the last attempt, stay failures.
                if attempt == max_attempts or not (isinstance(data, dict) and data.get('passed') is True):
                    verdicts.append({'gate':gate,'passed':False,'detail':{'reason':defect},'audit_attempts':attempt})
                    break
    return verdicts

"""Versioned, self-contained frozen preference artifacts. No provider access."""
import copy
import hashlib
import json
from slidemate.core.prompts import verify_manifest
from collections import defaultdict

IDENTITY = ('lecture_id', 'revision', 'language', 'replicate', 'concept_id', 'goal_id')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def _required(row, keys):
    for key in keys:
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise ValueError('Missing identity/text: ' + key)


def _stratum(row):
    return tuple(row[k] for k in IDENTITY)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def eligibility(content):
    """Scalar reference text completeness only: never assess correctness."""
    if not isinstance(content, dict):
        return ['invalid_content']
    reasons = ['missing_' + field for field in ('question', 'reference_answer', 'kind')
               if not _text(content.get(field))]
    if content.get('kind') in ('diagnose', 'diagnosis', 'error_diagnosis', 'error-diagnosis') and not _text(content.get('stimulus')):
        reasons.append('missing_stimulus')
    if content.get('kind') in ('mcq', 'multiple_choice', 'multiple-choice'):
        options = content.get('options')
        if not isinstance(options, list) or len(options) < 2 or not all(_text(v) or (isinstance(v, dict) and _text(v.get('id')) and _text(v.get('text')) and ('correct' not in v or type(v['correct']) is bool)) for v in options):
            reasons.append('missing_options')
    if content.get('requires_visual'):
        reasons.append('unsupported_visual')
    return reasons


def acquisition_reasons(provenance):
    kind = provenance.get('acquisition')
    if kind not in ('generated', 'synthetic', 'external', 'unknown'):
        raise ValueError('Explicit acquisition type required')
    if kind == 'unknown' or not _text(provenance.get('acquisition_id')):
        return ['unknown_acquisition']
    if kind == 'external' and not any(_text(provenance.get(k)) for k in ('archive_hash', 'source_hash', 'reviewer_attestation')):
        return ['unknown_acquisition']
    return []


def freeze(inventory, candidates, mappings, protocol):
    """Freeze deterministic per-opponent one-to-one pairs, never quality-selecting."""
    inventory, candidates, mappings, protocol = copy.deepcopy((inventory, candidates, mappings, protocol))
    if inventory.get('version') != 1:
        raise ValueError('Unsupported inventory')
    if type(protocol.get('version')) is not int or protocol['version'] != 1:
        raise ValueError('Unsupported protocol version')
    judges = protocol.get('judges')
    if not isinstance(judges, dict) or not judges or not all(_text(k) and _text(v) for k,v in judges.items()):
        raise ValueError('Frozen judge model identities required')
    registered = verify_manifest(['judge-pairwise.v3.txt'])['judge-pairwise.v3.txt']
    if protocol.get('prompt_hash') != registered:
        raise ValueError('Registered v3 prompt required')
    if type(protocol.get('retry_attempts')) is not int or not 1 <= protocol['retry_attempts'] <= 10:
        raise ValueError('Declared retry attempts required')
    controls = protocol.get('generation_controls', {})
    if not isinstance(controls, dict):
        raise ValueError('Generation controls must be a system mapping')
    for system, control in controls.items():
        if not _text(system) or not isinstance(control, dict) or not _text(control.get('input_hash')):
            raise ValueError('Generation input fingerprint required')
        for field in ('requested_slots', 'repair_attempts'):
            if type(control.get(field)) is not int or control[field] < 0:
                raise ValueError('Invalid generation control count')
        if control.get('goal_treatment') not in ('mapping_only', 'generation'):
            raise ValueError('Explicit goal treatment required')
        if 'exception' in control and not _text(control['exception']):
            raise ValueError('Invalid external exception')
    cap, seed = protocol['retention_cap'], protocol['selection_seed']
    if isinstance(cap, bool) or not isinstance(cap, int) or cap < 1:
        raise ValueError('Invalid retention cap')
    strata = {}
    for row in inventory['strata']:
        _required(row, IDENTITY + ('concept', 'goal', 'context'))
        key = _stratum(row)
        if key in strata:
            raise ValueError('Duplicate inventory stratum')
        strata[key] = row
    by_id, identities, archives = {}, set(), {}
    for row in candidates:
        _required(row, ('candidate_id', 'system', 'run_id', 'item_id', 'generation_id') + IDENTITY[:4])
        if row['candidate_id'] in by_id or row.get('content_hash') != digest(row['content']):
            raise ValueError('Duplicate candidate or content hash mismatch')
        if not isinstance(row.get('provenance'), dict):
            raise ValueError('Missing generation provenance')
        identity = (row['system'], row['run_id'], row['item_id'])
        if identity in identities:
            raise ValueError('Duplicate system/run/item identity')
        identities.add(identity)
        archive = row['provenance'].get('archive_hash') or row['provenance'].get('source_hash')
        if archive:
            independent = (row['generation_id'], row['replicate'])
            archive_key = (row['system'], archive)
            if archive_key in archives and archives[archive_key] != independent:
                raise ValueError('Copied archive is not independent generation')
            archives[archive_key] = independent
        by_id[row['candidate_id']] = row
    mapped, banks, coverage = {}, defaultdict(list), []
    generations = {}
    acquisitions = {}
    for row in candidates:
        key = (row['system'], row['generation_id'])
        rep = (row['lecture_id'], row['revision'], row['language'], row['replicate'])
        if key in generations and generations[key] != rep:
            raise ValueError('Generation reused as independent replicate')
        generations[key] = rep
        acquisition = row['provenance'].get('acquisition_id')
        if _text(acquisition):
            acquisition_key = (row['system'], acquisition)
            identity = (row['generation_id'],) + rep
            if acquisition_key in acquisitions and acquisitions[acquisition_key] != identity:
                raise ValueError('Acquisition reused as independent generation')
            acquisitions[acquisition_key] = identity
        control = controls.get(row['system'])
        if control and 'input_hash' in row['provenance'] and row['provenance']['input_hash'] != control['input_hash']:
            raise ValueError('Candidate generation input differs from declared control')
    for mapping in mappings:
        cid = mapping['candidate_id']
        if cid not in by_id or cid in mapped:
            raise ValueError('Unknown or duplicate mapping')
        _required(mapping, ('concept_id', 'goal_id', 'mapper', 'reviewer'))
        row = by_id[cid]
        if any(k in mapping and mapping[k] != row[k] for k in IDENTITY[:4]):
            raise ValueError('Mapping cannot override generation identity')
        key = _stratum({**row, **mapping})
        if key not in strata:
            raise ValueError('Mapping not in inventory revision/concept/goal')
        reasons = eligibility(row['content']) + acquisition_reasons(row['provenance'])
        if mapping.get('eligible') and reasons:
            raise ValueError('Structurally incomplete eligible candidate')
        if not isinstance(mapping.get('eligible'), bool) or not isinstance(mapping.get('reasons'), list):
            raise ValueError('Eligibility requires explicit boolean and reasons')
        declared = mapping['reasons']
        if any(not _text(code) for code in declared) or len(set(declared)) != len(declared):
            raise ValueError('Invalid exclusion codes')
        if mapping['eligible'] and declared:
            raise ValueError('Eligible mappings cannot carry exclusion reasons')
        if not mapping['eligible']:
            allowed = set(reasons) | {'ambiguous_goal', 'unmapped_goal'}
            if not declared or not set(declared) <= allowed or not set(reasons) <= set(declared):
                raise ValueError('Exclusions must reflect structural/acquisition or reviewed mapping reasons')
        mapped[cid] = mapping
        if mapping['eligible']:
            banks[(key, row['system'])].append(row)
    if set(mapped) != set(by_id):
        raise ValueError('Every candidate needs a mapping record')
    systems = sorted(set(protocol.get('systems', [])) | {c['system'] for c in candidates})
    ledger = {}
    for entry in protocol.get('generation_ledger', []):
        _required(entry, IDENTITY + ('system',))
        ledger_key = (_stratum(entry), entry['system'])
        if ledger_key in ledger or ledger_key[0] not in strata:
            raise ValueError('Duplicate or unknown generation ledger stratum')
        for field in ('requested_slots', 'generation_calls', 'generation_failures'):
            value = entry.get(field)
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError('Invalid generation ledger count')
        if entry.get('generation_calls') is not None and entry.get('generation_failures') is not None and entry['generation_failures'] > entry['generation_calls']:
            raise ValueError('Failures exceed generation calls')
        control = controls.get(entry['system'])
        if control and entry.get('requested_slots') is not None and entry['requested_slots'] != control['requested_slots']:
            raise ValueError('Ledger slots differ from declared generation control')
        ledger[ledger_key] = entry
    systems = sorted(set(systems) | {system for _,system in ledger} | set(controls))
    retained = {}
    for key in sorted(strata):
        for system in systems:
            bank = banks[(key, system)]
            bank.sort(key=lambda c: (digest([seed, c['candidate_id']]), c['candidate_id']))
            retained[(key, system)] = bank[:cap]
            rows = [c for c in candidates if c['system'] == system and _stratum({**c, **mapped[c['candidate_id']]}) == key]
            coverage.append({**dict(zip(IDENTITY, key)), 'system': system, 'requested_slots': None,
                             'generation_calls': None, 'generation_failures': None, **{f:ledger.get((key,system), {}).get(f) for f in ('requested_slots','generation_calls','generation_failures')}, 'returned': len(rows),
                             'eligible': len(bank), 'ineligible': len(rows)-len(bank), 'retained': min(cap,len(bank)),
                             'cap_exclusions': max(0,len(bank)-cap)})
    pairs = []
    for key in sorted(strata):
        for opponent in systems:
            if opponent == 'slidemate':
                continue
            a, b = retained[(key, 'slidemate')], retained[(key, opponent)]
            for left, right in zip(a,b):
                pair = {**strata[key], 'a': left, 'b': right, 'opponent': opponent,
                        'context_hash': digest(strata[key]['context']), 'selection_seed': seed}
                pair['pair_id'] = digest(pair)
                pairs.append(pair)
            for system, bank in (('slidemate',a),(opponent,b)):
                coverage.append({**dict(zip(IDENTITY,key)), 'system':system,'opponent':opponent,
                                 'matched':min(len(a),len(b)), 'unmatched':len(bank)-min(len(a),len(b))})
    bundle = {'version':1,'protocol':protocol,'inventory':{'version':1,'strata':[strata[k] for k in sorted(strata)]},
              'candidates':sorted(candidates,key=lambda c:c['candidate_id']),
              'mappings':sorted(mappings,key=lambda m:m['candidate_id']), 'pairs':pairs,'coverage':coverage}
    missing_controls = sorted(set(systems) - set(controls))
    missing_ledger = sorted([list(key) + [system] for key in strata for system in systems if ledger.get((key,system),{}).get('requested_slots') is None])
    missing_inputs = sorted(c['candidate_id'] for c in candidates if not _text(c['provenance'].get('input_hash')))
    unknown = bool(missing_controls or missing_ledger or missing_inputs)
    bundle['generation_comparability'] = {'status':'unknown' if unknown else 'declared_only', 'missing_controls':missing_controls, 'missing_requested_slot_strata':missing_ledger, 'missing_candidate_input_hashes':missing_inputs, 'reason':'Declarations do not certify generation execution or comparable opportunity; research review required.'}
    bundle['manifest_hash'] = digest(bundle)
    return bundle


def validate_bundle(bundle):
    """Recompute selection and every snapshot; self-consistent hashes alone are insufficient."""
    expected = freeze(bundle['inventory'], bundle['candidates'], bundle['mappings'], bundle['protocol'])
    if bundle != expected:
        raise ValueError('Frozen bundle mismatch or tampering')
    return True

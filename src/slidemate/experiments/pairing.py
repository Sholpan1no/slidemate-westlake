"""Versioned, self-contained frozen preference artifacts. No provider access."""
import copy
import hashlib
import json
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


def eligibility(content):
    reasons = []
    if not isinstance(content, dict):
        return ['invalid_content']
    for field in ('question', 'reference_answer', 'kind'):
        value = content.get(field)
        if not value or (isinstance(value, str) and not value.strip()):
            reasons.append('missing_' + field)
    if content.get('kind') in ('diagnosis', 'error_diagnosis', 'error-diagnosis') and not content.get('stimulus'):
        reasons.append('missing_stimulus')
    if content.get('kind') in ('mcq', 'multiple_choice') and not content.get('options'):
        reasons.append('missing_options')
    if content.get('requires_visual'):
        reasons.append('unsupported_visual')
    for field in content.get('required_answer_parts', []):
        answer = content.get('reference_answer')
        if not isinstance(answer, dict) or not answer.get(field):
            reasons.append('missing_answer_part:' + field)
    return reasons


def freeze(inventory, candidates, mappings, protocol):
    """Freeze deterministic per-opponent one-to-one pairs, never quality-selecting."""
    inventory, candidates, mappings, protocol = copy.deepcopy((inventory, candidates, mappings, protocol))
    if inventory.get('version') != 1:
        raise ValueError('Unsupported inventory')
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
    for row in candidates:
        key = (row['system'], row['generation_id'])
        rep = (row['lecture_id'], row['revision'], row['language'], row['replicate'])
        if key in generations and generations[key] != rep:
            raise ValueError('Generation reused as independent replicate')
        generations[key] = rep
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
        reasons = eligibility(row['content'])
        if mapping.get('eligible') and reasons:
            raise ValueError('Structurally incomplete eligible candidate')
        if not isinstance(mapping.get('eligible'), bool) or not isinstance(mapping.get('reasons'), list):
            raise ValueError('Eligibility requires explicit boolean and reasons')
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
        ledger[ledger_key] = entry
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
    bundle['manifest_hash'] = digest(bundle)
    return bundle


def validate_bundle(bundle):
    """Recompute selection and every snapshot; self-consistent hashes alone are insufficient."""
    expected = freeze(bundle['inventory'], bundle['candidates'], bundle['mappings'], bundle['protocol'])
    if bundle != expected:
        raise ValueError('Frozen bundle mismatch or tampering')
    return True

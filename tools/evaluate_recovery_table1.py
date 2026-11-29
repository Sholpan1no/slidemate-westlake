#!/usr/bin/env python3
"""Source-blind preparation and evidence-led Table 1 aggregation.

No semantic score is inferred from generation status, quotes, or absence of errors.
Review annotations must cover the frozen pack and cite evidence. Missing data stays NA.
"""
import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUN = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_recovery_02'
PRIOR = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_04/beijing_normal_uni'
CRITERIA = 'docs/protocol/table1-run-readiness.md; /Users/sholpanamankeldy/Documents/overleaf-target-6ad1f29/tables/results.tex caption'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')

def write_csv(path, fields, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

def cluster_assessments(annotations, private_key):
    """Same frozen clustering per acquisition, after source-blind feature coding.

    Clustering a mixed pool can change within-system groups through greedy merge
    order. The key is used only by this deterministic aggregation, never a judge.
    """
    import sys
    sys.path.insert(0, str(ROOT / 'tools'))
    from audit_recovery_bloom import clusters
    system_for = {r['ID']: r['system'] for r in private_key}
    count = 0
    for system in sorted(set(system_for.values())):
        group_rows = [a for a in annotations if system_for[a['ID']] == system]
        if not group_rows:
            continue
        groups = clusters([a['semantic_features'] for a in group_rows])
        for group in groups:
            count += 1
            for index in group:
                row = group_rows[index]
                row['semantic_cluster'] = f'C{count:03}'
                row.setdefault('evidence', {})['semantic_cluster'] = (
                    'A3 rubric v1; independent within-acquisition complete-link Jaccard distance <=0.34; members: '
                    + ', '.join(group_rows[i]['ID'] for i in group))
    return count

def prepare(args):
    output = args.output
    if (output / 'private_key.json').exists():
        raise ValueError('Frozen pack already exists; use a new output folder for changed inputs. Forms must not be overwritten.')
    items = json.loads(args.items.read_text())
    baseline = [json.loads(line) for line in args.notebook.read_text().splitlines() if line.strip()]
    if len(items) != 104 or len(baseline) != 104:
        raise ValueError('All 104 slots from each acquisition must remain in the denominator')
    allocation = json.loads((PRIOR / 'allocation.json').read_text())
    slots = {s['task_id']: s for s in allocation['slots']}
    concepts = {c['id']: c for c in json.loads((PRIOR / 'catalog.json').read_text())['concepts']}
    config = json.loads((PRIOR.parent / 'config.json').read_text())
    mix = config['policy'].get('bloom_mix', ['apply', 'analyze', 'evaluate'])
    recovery_manifest_path = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_recovery_01/manifest.json'
    retained = json.loads(recovery_manifest_path.read_text())['retained_item_hashes']
    original_indices = {sid: unit['bloom_index_offset'] + local for unit in allocation['units'] for local, sid in enumerate(unit['slots'])}
    examples = []
    for system, records in [('slidemate', items), ('notebooklm', baseline)]:
        for number, record in enumerate(records, 1):
            task = record.get('task') if system == 'slidemate' else record
            task = task or {}
            original_id = task.get('id') or f'unavailable-slot-{number}'
            slot = slots.get(original_id, {}) if system == 'slidemate' else {}
            objective = concepts.get(slot.get('concept_id'), {}).get('objective')
            target_index = (original_indices[slot['slot_id']] if str(number) in retained else slot['slot_index']) if slot else None
            target = mix[target_index % len(mix)] if target_index is not None and mix else None
            public = {'question': task.get('question', ''), 'stimulus': task.get('stimulus', ''),
                      'reference_answer': task.get('reference_answer') or None,
                      'options': task.get('options') or [], 'requested_goal': objective,
                      'requested_bloom': target, 'requested_kind': slot.get('kind'),
                      'rubric': task.get('rubric') or [],
                      'anticipated_misconceptions': task.get('anticipated_misconceptions') or []}
            private = {'system': system, 'original_id': original_id, 'input_position': number,
                       'input_path': str(args.items if system == 'slidemate' else args.notebook),
                       'record_sha256': digest(record), 'status': record.get('status'), 'target_index': target_index,
                       'request_source': str(PRIOR / 'allocation.json') if slot else None,
                       'goal_source': str(PRIOR / 'catalog.json') if objective else None,
                       'bloom_source': f'{PRIOR.parent / "config.json"}:policy; src/slidemate/core/policy.py:AuthoringPolicy.bloom_target(actual inherited target_index); recovery_01 retained_item_hashes selects initial unit offset vs recovery slot_index' if target else None}
            examples.append((public, private))
    # A reproducible seed is stored only in private metadata, not in the judge pack.
    random.Random(args.seed).shuffle(examples)
    public_pack, key, forms, annotations = [], [], [], []
    for number, (public, private) in enumerate(examples, 1):
        blind_id = f'Q{number:03}'
        public = {'ID': blind_id, **public}; public['content_sha256'] = digest(public)
        public_pack.append(public); key.append({'ID': blind_id, **private})
        forms.append({'ID': blind_id, 'question': public['question'], 'stimulus': public['stimulus'],
                      'reference_answer': public['reference_answer'] or '', 'scale': '1–5',
                      'Clar.': '', 'Diag.': '', 'rater_id': '', 'comment': ''})
        annotations.append({'ID': blind_id, 'content_sha256': public['content_sha256'],
                            'premise_correct': None, 'answer_correct': None, 'answerable': None,
                            'goal_aligned': None, 'bloom_aligned': None, 'observed_bloom': None,
                            'semantic_cluster': None, 'claims_complete': False, 'claims': [],
                            'evidence': {}, 'notes': ''})
    output.mkdir(parents=True, exist_ok=True)
    save(output / 'blind_questions.json', public_pack)
    save(output / 'private_key.json', key)
    save(output / 'assessment_template.json', annotations)
    write_csv(output / 'human_expert_form.csv', list(forms[0]), forms)
    paths = [args.items, args.notebook, args.notebook.parent / 'notebooklm-beijing-manifest.json', PRIOR / 'allocation.json', PRIOR / 'catalog.json', PRIOR.parent / 'config.json', recovery_manifest_path]
    save(output / 'preparation_manifest.private.json', {'seed': args.seed, 'inputs': {str(p): sha(p) for p in paths},
         'counts': {'slidemate': len(items), 'notebooklm': len(baseline)}, 'pack_sha256': sha(output / 'blind_questions.json'),
         'criteria': CRITERIA, 'limitations': ['NotebookLM captured stems only: no reference answers, options, requested cognitive levels or learning goals in acquisition manifest.',
         'Identical scoring rules do not establish identical acquisition budgets/revisions: this is a one-lecture development comparison, not the planned 20-lecture Table 1 acquisition.',
         'Missing answer/target fields may reveal acquisition differences indirectly; explicit method metadata and original IDs are absent from judge pack.']})
    (output / 'review_instructions.md').write_text('''# Единая процедура оценки\n\nРаботайте только с blind_questions.json, исходной лекцией и критериями. Не открывайте private_key.json, preparation_manifest.private.json или результаты прежних аудитов. Все 208 вопросов проверяются по одним правилам; порядок перемешан. Не заполняйте отсутствующие эталонные ответы, варианты или целевые уровни за автора.\n\nКритерии: ''' + CRITERIA + '''.\n\nДля каждого ID в assessment_template.json сохраните content_sha256, обоснуйте каждое решение в evidence с физической страницей PDF и конкретным фрагментом/выводом. Boolean-поля принимают true, false или null. Не считайте отсутствие отмеченного дефекта доказательством правильности. Corr. требует одновременно правильных предпосылок и эталонного ответа. Ans. проверяет достаточность информации в вопросе, стимуле и доступной лекции, а не наличие сохранённого эталонного ответа. Задание выбора без вариантов может быть недостаточным; решите по фактической формулировке. Goal и Bloom сравниваются с указанными requested_goal/requested_bloom; если цель отсутствует, значение неизвестно. Bloom определяется необходимой операцией, не глаголом; поиск/пересказ не Apply или Analyze.\n\nРазбейте каждый существующий эталонный ответ на атомарные проверяемые утверждения в claims: {text, support: supported|contradicted|unsupported|unresolved, source, reason}. Источник включает физическую страницу и цитату либо воспроизводимый математический вывод из неё. Только после полного покрытия ответа установите claims_complete=true. Sup./Con. имеют знаменатель все утверждения, включая неподдержанные; нерешённые утверждения блокируют конечную оценку. Отдельно проверяйте математическую истинность: цитата с ошибкой источника может быть supported, но Corr.=false.\n\nsemantic_cluster задаётся после семантической кластеризации по заранее зафиксированному правилу A3, с evidence.semantic_cluster, содержащим правило и основания. Не заменяйте её строковым сходством. Агрегатор вычисляет число различных кластеров внутри каждого скрытого набора.\n\nClar. и Diag. заполняет только человек в human_expert_form.csv, шкала 1–5. Поля оставлены пустыми. Протокол не предоставляет содержательных якорей для каждого балла; эти якоря должны быть заранее согласованы экспертами, не придуманы агрегатором. Cov. остаётся неизвестным без инструкторского списка понятий; каталог модели не заменяет его.\n''')
    return {'prepared': len(public_pack), 'output': str(output)}

def evaluate(args):
    out = args.output
    public = json.loads((out / 'blind_questions.json').read_text())
    key = json.loads((out / 'private_key.json').read_text())
    manifest = json.loads((out / 'preparation_manifest.private.json').read_text())
    if sha(out / 'blind_questions.json') != manifest['pack_sha256']:
        raise ValueError('Frozen judge pack was changed')
    for path, expected in manifest['inputs'].items():
        if sha(path) != expected:
            raise ValueError(f'Frozen input changed: {path}; prepare a fresh pack')
    annotations = json.loads(args.assessments.read_text()) if args.assessments else []
    by_id = {a['ID']: a for a in annotations}
    if len(by_id) != len(annotations) or set(by_id) - {p['ID'] for p in public}:
        raise ValueError('Duplicate or unknown assessment IDs')
    fields = ['premise_correct', 'answer_correct', 'answerable', 'goal_aligned', 'bloom_aligned']
    for p in public:
        a = by_id.get(p['ID'])
        if not a: continue
        if a.get('content_sha256') != p['content_sha256']:
            raise ValueError(f'Stale assessment {p["ID"]}')
        for f in fields:
            if a.get(f) is not None and type(a[f]) is not bool:
                raise ValueError(f'{p["ID"]}: {f} must be boolean or null')
            if a.get(f) is not None and not a.get('evidence', {}).get(f):
                raise ValueError(f'{p["ID"]}: missing evidence for {f}')
        if not p['reference_answer'] and (a.get('answer_correct') is not None or a.get('claims')):
            raise ValueError('Cannot assess a reference answer that was not captured')
        for metric, request in [('goal_aligned', 'requested_goal'), ('bloom_aligned', 'requested_bloom')]:
            if not p[request] and a.get(metric) is not None:
                raise ValueError(f'Cannot assess {metric} without a recorded request')
        if a.get('semantic_cluster') is not None and not a.get('evidence', {}).get('semantic_cluster'):
            raise ValueError('Semantic cluster requires rubric and evidence')
        for claim in a.get('claims', []):
            if claim.get('support') not in ['supported', 'contradicted', 'unsupported', 'unresolved'] or not all(claim.get(k) for k in ['text', 'source', 'reason']):
                raise ValueError('Every claim needs text, support label, source and reasoning')
    private = {x['ID']: x for x in key}; records = []
    for system in ['slidemate', 'notebooklm']:
        ps = [p for p in public if private[p['ID']]['system'] == system]
        n = len(ps); aa = [by_id.get(p['ID'], {}) for p in ps]
        source = str(args.assessments) if args.assessments else 'No completed assessment supplied'
        def metric(name, numerator, denominator, reason, formula, evidence):
            records.append({'system': system, 'metric': name, 'value_percent': 100*numerator/denominator if numerator is not None and denominator else None,
                            'numerator': numerator, 'denominator': denominator, 'missing_reason': reason,
                            'formula': formula, 'source': evidence, 'definition_source': CRITERIA})
        for name, field, required in [('Ans.', 'answerable', None), ('Goal', 'goal_aligned', 'requested_goal'), ('Bloom', 'bloom_aligned', 'requested_bloom')]:
            complete = all(a.get(field) is not None for a in aa) and (not required or all(p[required] for p in ps))
            metric(name, sum(a.get(field) is True for a in aa) if complete else None, n,
                   '' if complete else 'Missing target or incomplete evidence-backed item assessment; denominator not reduced', f'100 × count({field}=true) / {n}', source)
        corr_complete = all(p['reference_answer'] for p in ps) and all(a.get('premise_correct') is not None and a.get('answer_correct') is not None for a in aa)
        metric('Corr.', sum(a.get('premise_correct') is True and a.get('answer_correct') is True for a in aa) if corr_complete else None, n,
               '' if corr_complete else 'Missing reference answer or incomplete premise/answer review; cannot substitute premise-only score', f'100 × count(premise_correct AND answer_correct) / {n}', source)
        claims = [c for a in aa for c in a.get('claims', [])]
        claims_complete = all(p['reference_answer'] for p in ps) and all(a.get('claims_complete') and a.get('claims') for a in aa) and all(c['support'] != 'unresolved' for c in claims)
        for name, label in [('Sup.', 'supported'), ('Con.', 'contradicted')]:
            metric(name, sum(c['support'] == label for c in claims) if claims_complete else None, len(claims) if claims_complete else None,
                   '' if claims_complete else 'Missing reference answers or incomplete atomic-claim ledger', f'100 × count(claim.support={label}) / all_reference_answer_claims', source)
        complete = all(a.get('semantic_cluster') is not None for a in aa)
        metric('NonRed.', len({a['semantic_cluster'] for a in aa}) if complete else None, n,
               '' if complete else 'Complete semantic clustering under frozen rubric unavailable', f'100 × distinct_semantic_clusters_within_system / {n}', source)
        metric('Cov.', None, None, 'No instructor-listed concept inventory supplied; model catalog is not an instructor inventory', '100 × covered_instructor_concepts / all_instructor_concepts', 'docs/protocol/table1-run-readiness.md')
        for name in ['Clar.', 'Diag.']:
            metric(name, None, None, 'Human 1–5 ratings pending; no automated rating assigned', 'mean(human expert ratings on 1–5 scale)', str(out / 'human_expert_form.csv'))
    save(out / 'table1_metrics.json', records)
    write_csv(out / 'table1_metrics.csv', list(records[0]), records)
    save(out / 'aggregation_manifest.json', {'assessment_sha256': sha(args.assessments) if args.assessments else None,
         'pack_sha256': manifest['pack_sha256'], 'script_sha256': sha(__file__), 'complete_assessment_records': len(annotations),
         'interpretation': 'NA is unresolved, never zero. Generation ok is not Corr.; exact quotes are not claim-level Sup.'})
    return {'metrics': len(records), 'numeric': sum(r['value_percent'] is not None for r in records), 'output': str(out)}


def judge(args):
    """Run the same source-blind claim/item review on every captured question."""
    import concurrent.futures
    import os
    import sys
    sys.path.insert(0, str(ROOT / 'src'))
    sys.path.insert(0, str(ROOT / 'tools'))
    from slidemate.llm.factory import build_provider
    from slidemate.llm.base import Message, Request, GenerationParams
    from slidemate.core.types import ImageRef
    from audit_recovery_bloom import clusters
    out = args.output
    pack = json.loads((out / 'blind_questions.json').read_text())
    expected = json.loads((out / 'preparation_manifest.private.json').read_text())['pack_sha256']
    if sha(out / 'blind_questions.json') != expected:
        raise ValueError('Frozen pack changed')
    config = json.loads(args.config.read_text())
    if not os.environ.get(config['provider']['api_key_env']):
        raise ValueError('Configured API credentials unavailable; use tools/research_execution.py')
    deck_path = ROOT / 'artifacts/beijing_normal_uni_source_slidemate/beijing_normal_uni/deck.json'
    deck = json.loads(deck_path.read_text())
    source = '\n\n'.join('PHYSICAL PDF PAGE ' + str(s['page']) + '\n' + s['text'] for s in deck['slides'])
    visual_pages = [3, 5, 9, 56, 57, 58, 59, 63, 64, 65, 66, 67, 68, 89]
    images = tuple(ImageRef.from_bytes((deck_path.parent / 'pages' / f'{n:03}.webp').read_bytes(), 'image/webp') for n in visual_pages)
    rubric_path = ROOT / 'artifacts/beijing_normal_uni_104_slidemate_recovery_02/audit/a3_rubric.md'
    rubric = rubric_path.read_text().split('Original 104-task annotations')[0]
    # Remove source-specific previous scores and regeneration instructions from the judging rubric.
    rubric = rubric.split('Within a cluster keep')[0]
    instruction = """You are a method-blind reviewer of educational questions. Judge each supplied item independently from the attached lecture, never infer or mention its generator. All items use exactly the same rules. Do not assign Clar. or Diag. scores. The text may contain extraction artifacts; use images where relevant. Physical PDF page numbers are authoritative. Be especially careful about true algebra, vector/scalar types, units, domain assumptions, omitted options, and internal answer consistency. A lecture can contain errors: support by a lecture and correctness are separate decisions.
Return ONLY a JSON array, one object per supplied ID, with this schema:
{ID, content_sha256, premise_correct:bool|null, answer_correct:bool|null, answerable:bool|null, goal_aligned:bool|null, bloom_aligned:bool|null, observed_bloom:string|null, semantic_features:[string], claims_complete:bool, claims:[{text,support,source,reason}], evidence:{premise_correct,answer_correct,answerable,goal_aligned,bloom_aligned,semantic_features}, notes:string}.
Use null (never invent a value) for answer_correct if reference_answer is null, goal_aligned if requested_goal is null, bloom_aligned if requested_bloom is null. Absent reference answer does NOT automatically imply unanswerable: evaluate the stem and source. Missing options matter when alternatives are necessary to identify the requested answer. Every non-null boolean needs a short specific evidence explanation, including relevant physical PDF page and reasoning. For Bloom compare actual necessary operation against requested_bloom, not a self-declared label.
For every available reference answer, decompose ALL substantive factual/inferential claims, not merely one summary sentence. claims_complete=true only when fully covered. Claims support labels: supported, contradicted, unsupported, unresolved. Include exact source page and short source fragment or mathematical derivation in source/reason. Hypothetical givens are not lecture claims: valid inferences from explicitly given conditions and lecture formulas are supported, but invented/unjustified assumptions are unsupported. Null answers must have claims=[] and claims_complete=false. A supported copied mathematical error can still make answer_correct=false. Do not collapse Sup. into one binary question score.
Semantic features must encode target, necessary operation, governing relationship, required output, essential conditions. Use canonical short English tags of the form target:..., operation:..., relation:..., output:..., condition:..., reusing identical meanings across questions. Ignore numeric substitutions and prose wording. Supply 5–8 tags and explain their meaning. Do NOT make unique tags from ID or exact numerical values. Do not cluster by text overlap.
""" + rubric
    log = out / 'judge_calls'; log.mkdir(exist_ok=True)
    batches = [pack[i:i + args.batch_size] for i in range(0, len(pack), args.batch_size)]
    def run_batch(pair):
        index, batch = pair
        cache = log / f'batch-{index:03}.json'
        batch_hash = digest(batch)
        if cache.exists():
            cached = json.loads(cache.read_text())
            if cached.get('batch_sha256') == batch_hash and cached.get('annotations'):
                return cached['annotations']
        provider = build_provider(config['provider'], env=os.environ)
        body = {'lecture_text': source, 'attached_image_physical_pages_in_order': visual_pages, 'items': batch}
        request = Request(instruction, (Message('user', json.dumps(body, ensure_ascii=False), images),),
                          GenerationParams(temperature=0.0, max_tokens=18000, json_mode=False), tag='blind-table1-review')
        attempts = []
        for attempt in range(1, 4):
            try:
                response = provider.complete(request)
                raw = response.text.strip()
                if raw.startswith('```'):
                    raw = raw.split('\n', 1)[1].rsplit('```', 1)[0].strip()
                values = json.loads(raw)
                if isinstance(values, dict): values = values.get('items', values.get('annotations'))
                if not isinstance(values, list) or {v.get('ID') for v in values} != {v['ID'] for v in batch} or len(values) != len(batch):
                    raise ValueError('Batch IDs incomplete')
                lookup = {v['ID']: v for v in batch}
                for value in values:
                    actual = lookup[value['ID']]
                    if value.get('content_sha256') != actual['content_sha256']:
                        raise ValueError('Model did not preserve item hash')
                    if not isinstance(value.get('semantic_features'), list) or len(value['semantic_features']) < 5:
                        raise ValueError('Missing semantic features')
                    if not actual['reference_answer'] and (value.get('answer_correct') is not None or value.get('claims')):
                        raise ValueError('Model invented review of missing answer')
                    for f in ['premise_correct', 'answer_correct', 'answerable', 'goal_aligned', 'bloom_aligned']:
                        if value.get(f) is not None and (type(value[f]) is not bool or not value.get('evidence', {}).get(f)):
                            raise ValueError('Missing decision evidence')
                    for f, req in [('goal_aligned', 'requested_goal'), ('bloom_aligned', 'requested_bloom')]:
                        if not actual[req] and value.get(f) is not None:
                            raise ValueError('Invented target')
                    for claim in value.get('claims', []):
                        if claim.get('support') not in ['supported','contradicted','unsupported','unresolved'] or not all(claim.get(k) for k in ['text','source','reason']):
                            raise ValueError('Incomplete atomic claim')
                save(cache, {'batch_sha256': batch_hash, 'request_sha256': request.fingerprint(), 'prompt_sha256': request.prompt_sha(),
                     'model': response.model, 'usage': response.usage.to_dict(), 'annotations': values, 'prior_attempts': attempts})
                print(f'judged batch {index + 1}/{len(batches)}', flush=True)
                return values
            except Exception as error:
                attempts.append({'attempt': attempt, 'error_type': type(error).__name__, 'reason': str(error)[:300]})
                save(log / f'batch-{index:03}-failures.json', {'batch_sha256': batch_hash, 'attempts': attempts})
        return []
    annotations = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for values in pool.map(run_batch, enumerate(batches)):
            annotations.extend(values)
    annotations.sort(key=lambda v: v['ID'])
    # Apply the exact A3 complete-link procedure to disclosed meaning-level annotations.
    semantic_groups = cluster_assessments(annotations, json.loads((out / 'private_key.json').read_text()))
    save(out / 'assessments.machine.json', annotations)
    save(out / 'judge_manifest.json', {'model': config['provider']['model'], 'pack_sha256': expected,
         'lecture_sha256': sha(deck_path), 'visual_pages': visual_pages, 'visual_sha256': [i.sha256 for i in images],
         'rubric_sha256': sha(rubric_path), 'method': 'Same blind prompt, full lecture text and fixed diagram pages for every shuffled batch; no generator key or A1–A3 findings supplied.',
         'annotation_kind': 'Machine claim/item review, not human expert ratings or independent A6 signoff',
         'reviewed': len(annotations), 'planned': len(pack), 'semantic_groups': semantic_groups,
         'limitations': 'Semantic feature coding is disclosed model judgment; final independent audit may revise it. Hashes bind decisions to this pack. Missing/failed batches remain missing.'})
    args.assessments = out / 'assessments.machine.json'
    result = evaluate(args)
    result['reviewed'] = len(annotations)
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['prepare', 'evaluate', 'judge'])
    p.add_argument('--items', type=Path, default=DEFAULT_RUN / 'items.json')
    p.add_argument('--notebook', type=Path, default=ROOT / 'results/notebooklm-beijing-questions-104.jsonl')
    p.add_argument('--output', type=Path, default=DEFAULT_RUN / 'table1')
    p.add_argument('--assessments', type=Path)
    p.add_argument('--seed', type=int, default=20261127)
    p.add_argument('--config', type=Path, default=ROOT / 'experiments/configs/beijing_normal_uni_104_slidemate_v3.json')
    p.add_argument('--batch-size', type=int, default=4)
    p.add_argument('--workers', type=int, default=2)
    args = p.parse_args()
    print(json.dumps({'prepare': prepare, 'evaluate': evaluate, 'judge': judge}[args.action](args), ensure_ascii=False))

if __name__ == '__main__':
    main()

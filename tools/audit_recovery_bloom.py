#!/usr/bin/env python3
"""Reproduce a reviewed operation audit and complete-link semantic clustering.
Annotations are explicit semantic judgments, not automatic truth or model embeddings.
Hash binding forbids silently reusing these judgments for changed tasks.
"""
import argparse,csv,hashlib,json
from pathlib import Path

def clusters(features, max_distance=0.34):
    """Deterministic complete-link agglomeration on semantic-feature Jaccard distance."""
    def distance(a,b):
        x,y=set(features[a]),set(features[b]); return 1-len(x&y)/len(x|y) if x|y else 1
    groups=[[i] for i in range(len(features))]
    while True:
        candidates=[(max(distance(a,b) for a in groups[i] for b in groups[j]),i,j) for i in range(len(groups)) for j in range(i+1,len(groups))]
        if not candidates: break
        d,i,j=min(candidates)
        if d>max_distance: break
        groups[i]+=groups.pop(j)
    return groups

def main():
    p=argparse.ArgumentParser(); p.add_argument('--items',default='artifacts/beijing_normal_uni_104_slidemate_recovery_01/items.json'); p.add_argument('--annotations',default='artifacts/beijing_normal_uni_104_slidemate_recovery_02/audit/a3_annotations.json'); p.add_argument('--output',default='artifacts/beijing_normal_uni_104_slidemate_recovery_02/audit'); a=p.parse_args()
    items=json.load(open(a.items)); notes=json.load(open(a.annotations)); out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    assert len(items)==len(notes)
    for item,n in zip(items,notes):
        t=item['task']; assert t['id']==n['ID']; assert hashlib.sha256(json.dumps(t,sort_keys=True,ensure_ascii=False).encode()).hexdigest()==n['task_sha256'], f"Stale annotation: {t['id']}; re-review changed task"
    gs=clusters([n['semantic_features'] for n in notes]); clusterrows=[]; defects=[]
    for n in notes:
        if n['observed_bloom']!=n['declared_bloom'] or n['observed_bloom']!=n['requested_bloom']:
            defects.append([n['ID'],n['number'],f"Запрошен {n['requested_bloom']} ({n['prompt_version']}); заявлен {n['declared_bloom']}; реально {n['observed_bloom']}: {n['reason']}",'Bloom','средний','Перегенерировать содержательно под неизменённый целевой уровень, добавив необходимую операцию; не менять метку ради прохождения.'])
    for ci,g in enumerate(gs,1):
        keeper=min(g); members=';'.join(notes[i]['ID'] for i in sorted(g))
        for i in sorted(g):
            n=notes[i]; clusterrows.append({'ID':n['ID'],'cluster':ci,'members':members,'retained':i==keeper,'semantic_features':';'.join(n['semantic_features'])})
            if i!=keeper:
                defects.append([n['ID'],n['number'],f"Повтор решения в семантическом кластере {ci}: {members}",'NonRed.','средний','Перегенерировать для иного содержательного аспекта и иной цепочки ответа; замена чисел/формулировки недостаточна.'])
    def write(name,fields,rows):
        with (out/name).open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(fields);w.writerows(rows)
    write('a3_defect_register.csv',['ID','№','дефект','критерий','серьёзность','предложенное исправление'],defects)
    write('a3_coverage.csv',['ID','№','declared_bloom','observed_bloom','bloom_ok','reason','evidence_pages','requested_bloom','prompt_version','requested_index','requested_target_source'],[[n['ID'],n['number'],n['declared_bloom'],n['observed_bloom'],n['declared_bloom']==n['observed_bloom']==n['requested_bloom'],n['reason'],n['evidence_pages'],n['requested_bloom'],n['prompt_version'],n['requested_index'],n['requested_target_source']] for n in notes])
    write('a3_clusters.csv',list(clusterrows[0]),[list(r.values()) for r in clusterrows])
    stats={'questions':len(notes),'bloom_aligned':sum(n['declared_bloom']==n['observed_bloom']==n['requested_bloom'] for n in notes),'semantic_retained':len(gs),'semantic_removed':len(notes)-len(gs),'method':'complete-link agglomeration, Jaccard distance <=0.34, reviewed answer-operation semantic tags','annotation_provenance':'A3 substantive reading; not expert Clar/Diag; hash-bound to item task','limitations':'Version-specific immutable requested Bloom checked from original allocation. Cluster keeper is first slot, not a quality endorsement.'}
    (out/'a3_summary.json').write_text(json.dumps(stats,indent=2)); print(json.dumps(stats))
if __name__=='__main__':main()

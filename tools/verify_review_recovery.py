#!/usr/bin/env python3
"""Full-denominator structural/PDF checks, kept separate from semantic review."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'tools')]
from recover_single_slidemate import inspect_prior
from slidemate.core.types import from_dict, Task
from slidemate.core.validation import quote_in
from slidemate.core.math_checks import check_task


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output', type=Path, default=ROOT/'artifacts/beijing_normal_uni_104_slidemate_recovery_02')
    args=ap.parse_args(); out=args.output
    prior=ROOT/'artifacts/beijing_normal_uni_104_slidemate_04/beijing_normal_uni'
    _,_,_,_,deck,_,_,slots,_,_=inspect_prior(prior)
    source=ROOT/'artifacts/beijing_normal_uni_source_slidemate/source.pdf'
    import fitz
    doc=fitz.open(source)
    pdftexts=[p.get_text() for p in doc]
    original=ROOT/'artifacts/beijing_normal_uni_104_slidemate_recovery_01/items.json'
    items=json.loads((out/'items.json').read_text())
    frozen=json.loads((out/'frozen_inputs.json').read_text())
    unchanged=hashlib.sha256(original.read_bytes()).hexdigest()==frozen[str(original.relative_to(ROOT))]
    checks=[]; quotes=[];seen={};duplicates=[]
    for i,item in enumerate(items):
        t=item.get('task'); slot=slots[i]
        if not t:
            checks.append({'ID':slot['task_id'],'status':item['status'],'has_task':False});continue
        q=' '.join(t['question'].casefold().split())
        if q in seen: duplicates.append([seen[q],t['id']])
        seen[q]=t['id']
        evidence=t.get('evidence',[])
        local=[]
        for e in evidence:
            p=e['page']; valid_page=isinstance(p,int) and 1<=p<=len(pdftexts)
            row={'ID':t['id'],'page':p,'quote':e['quote'],
                 'in_source_scope':p in slot['source_context_pages'],
                 'found_in_pdf_text':valid_page and quote_in(e['quote'],pdftexts[p-1]),
                 'found_in_deck_text':valid_page and quote_in(e['quote'],deck.slide(p).grounding_text()),
                 'rule':'NFKC + whitespace-normalized contiguous substring; no fuzzy match'}
            quotes.append(row);local.append(row)
        math=check_task(from_dict(Task,t),certificate=t.get('math_certificate'))
        checks.append({'ID':t['id'],'number':i+1,'status':item['status'],'has_task':True,
            'id_kind_concept_match':all(t[k]==slot[v] for k,v in [('id','task_id'),('kind','kind'),('concept_id','concept_id')]),
            'quotes_ok':bool(evidence) and all(r['found_in_pdf_text'] and r['in_source_scope'] for r in local),
            'math_runtime':math,
            'semantic_verification':'See independent review; runtime certificates are not a proof of complete mathematical correctness.'})
    with (out/'citation_verification.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(quotes[0]));w.writeheader();w.writerows(quotes)
    (out/'question_verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2))
    counts={s:sum(i['status']==s for i in items) for s in ['ok','invalid','error','flagged']}
    summary={'total':len(items),'counts':counts,'original_unchanged':unchanged,
        'source_pdf_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'source_hash_matches_deck_revision':hashlib.sha256(source.read_bytes()).hexdigest()==deck.revision,
        'quotes_total':len(quotes),'quotes_found_in_pdf':sum(r['found_in_pdf_text'] for r in quotes),
        'out_of_scope_quotes':sum(not r['in_source_scope'] for r in quotes),
        'id_kind_concept_mismatches':sum(not c.get('id_kind_concept_match',False) for c in checks),
        'verbatim_duplicates':duplicates,
        'math_runtime_status_counts':{s:sum(c.get('math_runtime',{}).get('status')==s for c in checks) for s in ['pass','fail','unverified','not_applicable']},
        'acceptance':'NOT_ESTABLISHED: requires independent content/Bloom/dedup/math review in addition to these checks'}
    (out/'verification_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()

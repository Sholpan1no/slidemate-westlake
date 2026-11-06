"""Explicit test-only model transport. No production mock switch or live request."""
import json
import re
from slidemate.app.llm import university


def fake_upstream(student, payload):
    if payload['messages'][-1]['content']=='Reply with OK.':return 'OK',payload['model']
    prompt=payload['messages'][0]['content'];data=json.loads(payload['messages'][-1]['content'])
    instruction=data.get('instruction','')
    if 'fail request' in instruction.lower():raise RuntimeError('Synthetic provider unavailable')
    if 'Review the candidate' in prompt:
        return json.dumps({'issues':[]}),payload['model']
    selected=data['selectedSlide'];page=next(p for p in data['source']['pages'] if p['page']==selected['page'])
    lines=[line for line in page['text'].splitlines() if len(line.strip())>=8]
    quote=lines[0][:500]
    formula_line=next((l for l in lines if l.startswith('\\[')),None)
    evidence={'page':page['page'],'quote':quote}
    slide={'title':('Revised explanation' if data.get('previous') else 'Projection: what is retained?'),
           'kind':'concept','bullets':[{'text':quote,'evidence':evidence},{'text':lines[1][:400] if len(lines)>1 else quote,'evidence':{'page':page['page'],'quote':lines[1][:400] if len(lines)>1 else quote}}],
           'notes':'Fixture reasoning for a synthetic provider; no live AI quality claim.',
           'prompt':'Explain which part of the lecture supports your reasoning.',
           'formula':{'latex':formula_line[2:-2],'evidence':{'page':page['page'],'quote':formula_line}} if formula_line else None,
           'diagram':{'nodes':['Lecture concept','Supported explanation'],'edges':[{'from':0,'to':1,'label':'explains'}],'evidence':evidence} if 'diagram' in instruction.lower() else None}
    if 'two slides' in instruction.lower():return json.dumps({'slides':[slide,slide]}),payload['model']
    return json.dumps({'slides':[slide]}),payload['model']

university.upstream=fake_upstream

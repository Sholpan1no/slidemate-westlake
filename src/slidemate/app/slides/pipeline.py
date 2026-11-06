"""Generate and review one explanatory addition; never execute model HTML."""
import json
import re

from .sources import fail, normalize, text
from slidemate.core.prompts import load_prompt

def parse(value):
    if isinstance(value, dict): return value
    if not isinstance(value, str) or len(value) > 180000: fail('The model response is too large or invalid.')
    value = re.sub(r'^```(?:json)?\s*|\s*```$', '', value.strip())
    try:
        result = json.loads(value)
    except ValueError:
        fail('The model did not return valid slide data. Your previous version is unchanged; retry explicitly.')
    if not isinstance(result, dict): fail('The model must return a JSON object.')
    return result


def evidence(value, source, allowed=None):
    if not isinstance(value, dict): fail('Every claim needs a source page and an exact quote.')
    page, quote = value.get('page'), value.get('quote')
    if type(page) is not int or not 1 <= page <= len(source['pages']) or (allowed and page not in allowed):
        fail('A generated reference points outside its source section.')
    quote = text(quote, 2000, 'Evidence quote')
    if len(normalize(quote)) < 8 or normalize(quote) not in normalize(source['pages'][page-1]['text']):
        fail('A generated quote does not match the cited source. The previous version is unchanged.')
    return {'page': page, 'quote': quote}


def validate_slides(raw, source, sections):
    if not isinstance(raw, list) or len(raw) != 1: fail('Generate exactly one explanatory slide; no other lecture slides may be changed.')
    mapping = {s['id']: s for s in sections}
    slides = []
    for index, item in enumerate(raw, 1):
        if not isinstance(item, dict) or item.get('section') not in mapping: fail('Every slide must belong to a planned section.')
        section = mapping[item['section']]; allowed = range(section['start'], section['end']+1)
        bullets = item.get('bullets')
        if not isinstance(bullets, list) or not 1 <= len(bullets) <= 5: fail('Each slide needs 1–5 concise, sourced points.')
        points = []
        for point in bullets:
            if not isinstance(point, dict): fail('Invalid slide point.')
            points.append({'text': text(point.get('text'), 500, 'Slide point'), 'evidence': evidence(point.get('evidence'), source, allowed)})
        kind = item.get('kind', 'concept')
        if kind not in ('concept','example','summary','practice','overview'): fail('Invalid slide type.')
        slide = {'id': f'p{index}', 'section': item['section'], 'title': text(item.get('title'), 180, 'Slide title'),
                 'kind': kind, 'bullets': points, 'notes': text(item.get('notes', ''), 1800, 'Speaker notes', empty=True),
                 'prompt': text(item.get('prompt', ''), 500, 'Practice prompt', empty=True), 'formula': None, 'diagram': None}
        if item.get('formula'):
            f = item['formula']
            if not isinstance(f,dict):fail('Invalid formula data.')
            slide['formula'] = {'latex': text(f.get('latex'), 1500, 'Formula'), 'evidence': evidence(f.get('evidence'), source, allowed)}
            if re.search(r'\\(?:href|url|html|includegraphics|require|class|style)\b', slide['formula']['latex']): fail('Unsupported formula command.')
        if item.get('diagram'):
            d = item['diagram']
            if not isinstance(d,dict):fail('Invalid diagram data.')
            nodes, edges = d.get('nodes'), d.get('edges')
            if not isinstance(nodes, list) or not 2 <= len(nodes) <= 5 or not isinstance(edges, list) or len(edges) > 6: fail('Diagrams need 2–5 labels and at most 6 edges.')
            nodes = [text(n, 80, 'Diagram label') for n in nodes]
            clean_edges = []
            for edge in edges:
                if not isinstance(edge, dict) or any(type(edge.get(k)) is not int or not 0 <= edge[k] < len(nodes) for k in ('from','to')): fail('Invalid diagram edge.')
                clean_edges.append({'from': edge['from'], 'to': edge['to'], 'label': text(edge.get('label',''), 60, 'Relationship', empty=True)})
            slide['diagram'] = {'nodes': nodes, 'edges': clean_edges, 'evidence': evidence(d.get('evidence'), source, allowed)}
        budget=600 if slide['diagram'] else 1000
        if sum(len(p['text']) for p in points)>budget:
            fail(f'A slide contains too much text. Keep its points within {budget} characters, and move extended reasoning into notes.')
        slides.append(slide)
    if set(s['section'] for s in slides) != set(mapping): fail('The generated deck omitted a planned section. Adjust the plan or retry.')
    return slides


def validate_addition(raw, source):
    if not isinstance(raw,dict):fail('Return exactly one structured explanatory slide.')
    section={'id':'context','title':'Explanatory addition','start':1,'end':len(source['pages'])}
    return validate_slides([dict(raw,section='context')],source,[section])[0]


class AugmentationPipeline:
    """Exactly one slide, then semantic review and at most one repair/review."""
    def __init__(self, generate):
        self.generate=generate;self.trace=[];self.models=[]

    def call(self, role, data):
        if not self.generate:fail('Connect the existing lecture AI assistant before generating an addition.',401)
        response,model=self.generate(load_prompt(f'augmentation-{role}.v1.txt'),data)
        self.trace.append(role);self.models.append(model)
        return parse(response)

    def validate(self, raw, source):
        if not isinstance(raw.get('slides'),list) or len(raw['slides'])!=1:
            fail('The model must generate exactly one additional slide. The lecture is unchanged.')
        return validate_addition(raw['slides'][0],source)

    def review(self, source, context, slide):
        result=self.call('verify',dict(context,slide=slide))
        issues=result.get('issues')
        if not isinstance(issues,list) or len(issues)>12 or any(not isinstance(i,str) or not 1<=len(i)<=800 for i in issues):
            fail('The AI review was incomplete. Your saved lecture is unchanged; retry explicitly.')
        return issues

    def run(self, source, context):
        slide=self.validate(self.call('generate',context),source)
        issues=self.review(source,context,slide)
        if issues:
            slide=self.validate(self.call('adjust',dict(context,slide=slide,issues=issues)),source)
            issues=self.review(source,context,slide)
            if issues:fail('The addition still needs factual correction: '+issues[0]+' No slide was inserted.')
        return {'slide':slide,'trace':self.trace,'models':sorted(set(self.models)),
                'verification':{'label':'Source quotes checked · AI reviewed','modelReviewed':True,'issues':[]}}

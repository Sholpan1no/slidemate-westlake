"""Render one addition using the existing lecture's presentation classes and CSS."""
from html import escape as esc
import re
import textwrap


def diagram_svg(diagram, identity='candidate'):
    count=len(diagram['nodes']);width=680/count;arrow='arrow-'+identity
    edges=[];nodes=[]
    for i,edge in enumerate(diagram['edges']):
        x1=(edge['from']+.5)*width;x2=(edge['to']+.5)*width;y=50-i*8
        edges.append(f'<path d="M{x1} 95 V{y} H{x2} V95" marker-end="url(#{esc(arrow)})"/><text x="{(x1+x2)/2}" y="{y-6}" text-anchor="middle">{esc(edge["label"])}</text>')
    for i,label in enumerate(diagram['nodes']):
        x=i*width+8;lines=textwrap.wrap(label,max(10,int(width/9)))[:5]
        words=''.join(f'<tspan x="{x+(width-16)/2}" dy="{0 if j==0 else 21}">{esc(line)}</tspan>' for j,line in enumerate(lines))
        nodes.append(f'<g><title>{esc(label)}</title><rect x="{x}" y="100" width="{width-16}" height="140" rx="8"/><text x="{x+(width-16)/2}" y="134" text-anchor="middle">{words}</text></g>')
    return f'<svg class="augmentation-diagram" role="img" aria-label="Source-grounded explanatory schematic" viewBox="0 0 680 260"><defs><marker id="{esc(arrow)}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8"/></marker></defs>'+''.join(edges)+''.join(nodes)+'</svg>'


def render_addition(addition, original_ids):
    slide=addition['slide'];identity=addition['id'];source_number=original_ids.index(addition['sourceSlideId'])+1
    def cite(e):
        return f'<sup><a class="augmentation-citation" href="#slide={esc(original_ids[e["page"]-1])}" title="Original source slide {e["page"]}">[{e["page"]}]</a></sup>'
    points=''.join('<li>'+esc(b['text'])+cite(b['evidence'])+'</li>' for b in slide['bullets'])
    formula='<div class="course-formula">\\['+esc(slide['formula']['latex'])+'\\]'+cite(slide['formula']['evidence'])+'</div>' if slide.get('formula') else ''
    diagram='<div class="augmentation-visual">'+diagram_svg(slide['diagram'],identity)+cite(slide['diagram']['evidence'])+'</div>' if slide.get('diagram') else ''
    retrieval='<p class="augmentation-question">'+esc(slide['prompt'])+'</p>' if slide.get('prompt') else ''
    return f'''<section class="slide course-slide augmentation-slide" data-id="{esc(identity)}" data-title="{esc(slide['title'])}" data-augmentation="true" data-source-slide="{esc(addition['sourceSlideId'])}">
<div class="slide-body"><div class="augmentation-origin"><span>AI-generated addition</span><span>From original slide {source_number}</span></div>
<h2>{esc(slide['title'])}</h2><div class="augmentation-columns {'has-visual' if diagram else ''}"><div><ul>{points}</ul>{formula}</div>{diagram}</div>{retrieval}
<p class="augmentation-review">{esc(addition['verification']['label'])} · Review before teaching or study.</p></div>
<aside class="presenter-notes">{esc(slide.get('notes',''))}</aside></section>'''


def preview_document(addition, original_ids, lecture_template):
    # Reuse trusted template styles and course CSS. Generated content remains escaped.
    styles=''.join(re.findall(r'<style\b[^>]*>.*?</style>',lecture_template,re.S))
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'''+styles+'''
<link rel="stylesheet" href="/assets/course-player.css"><link rel="stylesheet" href="/assets/source-lecture.css"><link rel="stylesheet" href="/assets/augmentation.css">
<script>window.MathJax={tex:{inlineMath:[['$','$'],['\\\\(','\\\\)']],displayMath:[['$$','$$'],['\\\\[','\\\\]']]},options:{enableMenu:false}};</script><script defer src="/assets/vendor/mathjax/es5/tex-chtml.js"></script>
<title>Explanatory slide preview</title></head><body class="course-player pdf-lecture html-lecture augmentation-preview"><main id="deck" class="deck">'''+render_addition(addition,original_ids)+'''</main></body></html>'''

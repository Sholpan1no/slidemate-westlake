"""Small, explicit teaching catalog; additional lectures use solo study only."""
import html
import json
import re
from pathlib import Path

from .demos.learning import MainSpan


def catalog(web_root):
    assets = Path(web_root) / 'assets'
    private = assets / 'courses.local.json'
    inventory = private if private.is_file() else assets / 'courses.json'
    return json.loads(inventory.read_text(encoding='utf-8'))


def render_source_slide(slide, lecture):
    """Keep original PDF artwork and a separate exact text source for the assistant."""
    esc = html.escape
    page = slide['sourcePage']
    return (f'<section class="slide course-slide pdf-source-slide" data-id="{esc(lecture["id"])}-{page}" '
            f'data-title="{esc(slide["title"])}" data-source-page="{page}">'
            f'<div class="source-page-canvas"><img class="source-page-image" src="{esc(slide["image"])}" '
            f'width="{slide["width"]}" height="{slide["height"]}" loading="eager" '
            f'alt="Source slide {page}: {esc(slide["title"])}"></div>'
            f'<div class="source-caption" data-editable data-edit-key="caption-{page}" data-placeholder="Add your own annotation…"></div>'
            f'<div class="source-transcript" hidden>{esc(slide["text"])}</div>'
            f'<aside class="presenter-notes" data-editable data-edit-key="notes-{page}">{esc(slide["notes"])}</aside></section>')


def render_lecture(source, course, lecture, augmentation=None):
    """Reuse presentation controls, with independent storage and no main-deck classroom."""
    span = MainSpan(source)
    if span.start is None or span.end is None:
        raise ValueError('Cannot locate presentation layout')
    esc = html.escape
    sections = []
    is_pdf = lecture.get('source', {}).get('format') == 'pdf'
    for i, slide in enumerate(lecture['slides'], 1):
        if is_pdf:
            sections.append(render_source_slide(slide, lecture))
            continue
        bullets = ''.join('<li data-editable>' + esc(line) + '</li>' for line in slide.get('bullets', []))
        formula = '<div class="course-formula">\\[' + esc(slide['formula']) + '\\]</div>' if slide.get('formula') else ''
        code = '<pre><code>' + esc(slide['code']) + '</code></pre>' if slide.get('code') else ''
        sections.append(f'<section class="slide course-slide" data-id="{esc(lecture["id"])}-{i}" data-title="{esc(slide["title"])}">'
                        f'<header class="brand-header"><img class="brand-logo" src="assets/westlake-logo.png" alt="Westlake University">'
                        f'<div class="brand-context"><b>{esc(course["title"])}</b><span>Illustrative teaching sample · Self-study</span></div></header>'
                        f'<div class="slide-body"><div class="eyebrow">LECTURE {esc(lecture["number"])} / {i:02d}</div>'
                        f'<h2 data-editable>{esc(slide["title"])}</h2><p class="course-lead" data-editable>{esc(slide["lead"])}</p>'
                        f'{formula}{code}<ul>{bullets}</ul></div>'
                        f'<footer class="slide-footer"><span>{esc(lecture["title"])}</span><span>{i:02d} / {len(lecture["slides"]):02d}</span></footer>'
                        f'<aside class="presenter-notes" data-editable>{esc(slide.get("notes", ""))}</aside></section>')
    from .slides.store import originals, sequence
    from .slides.render import render_addition
    origin = originals(lecture); original_ids = [s['id'] for s in origin]
    route = list(original_ids)
    additions = augmentation['additions'] if augmentation and not augmentation['stale'] else []
    by_id = dict(zip(original_ids, sections))
    by_id.update({a['id']: render_addition(a, original_ids) for a in additions})
    route = sequence(original_ids, additions)
    sections = [by_id[identity] for identity in route]
    source = source[:span.start] + '<main class="deck" id="deck" aria-live="polite">' + ''.join(sections) + '</main>' + source[span.end:]
    # The parent might be the eigen demo or a standalone lecture. These integrations
    # refer to its classroom/quiz/learning bank, so never attach them to a sample.
    source = re.sub(r'<script\b[^>]*src="assets/(?:eigen-[^"]+|quiz|learning|classroom|improvements)\.js"[^>]*>\s*</script>', '', source)
    source = re.sub(r'<link\b[^>]*href="assets/(?:eigen-demo|quiz|learning|classroom|improvements)\.css"[^>]*>', '', source)
    classes = 'course-player pdf-lecture' + ('' if is_pdf else ' html-lecture')
    source = re.sub(r'<body[^>]*>', '<body class="' + classes + '"><script>window.PPTClassroom={role:"solo",headers:()=>({})};</script>', source, count=1)
    key = 'westlake-course-' + course['id'] + '-' + lecture['id']
    source = re.sub(r"const storageKey = '[^']+';", "const storageKey = '" + key + "-edits-v1';", source)
    source = re.sub(r"const agentSessionKey = '[^']+';", "const agentSessionKey = '" + key + "-agent-v1';", source)
    source = source.replace('</head>', '<link rel="stylesheet" href="assets/course-player.css"></head>')
    source = source.replace('</body>', '<script src="assets/course-player.js"></script></body>')
    info = dict(course=course['title'], code=course.get('code', ''), term=course.get('term', ''),
                instructor=lecture.get('author', course.get('instructor', '')), canvas=course.get('canvas', ''),
                title=lecture['title'], number=lecture['number'], lab=lecture.get('lab', ''), attribution=lecture.get('attribution', {}), file=lecture.get('source', {}).get('file', ''), isPdf=is_pdf,
                pages=[])
    original_pages = {o['id']:dict(id=o['id'],title=s['title'],originalPage=s.get('originalPage'),originPage=i,group=s.get('group','Lecture'),thumbnail=s.get('thumbnail',''),generated=False)
                      for i,(o,s) in enumerate(zip(origin,lecture['slides']),1)}
    added_pages = {a['id']:dict(id=a['id'],title=a['slide']['title'],originalPage=None,originPage=None,group='AI additions',thumbnail='',generated=True,sourceSlideId=a['sourceSlideId']) for a in additions}
    info['pages']=[dict((original_pages|added_pages)[identity],page=i) for i,identity in enumerate(route,1)]
    data = json.dumps(info, ensure_ascii=False).replace('<', '\\u003c')
    source = source.replace('</head>', '<link rel="stylesheet" href="assets/source-lecture.css"><link rel="stylesheet" href="assets/augmentation.css"></head>')
    source = source.replace('</body>', '<script id="sourceLectureData" type="application/json">' + data +
                            '</script><script src="assets/source-lecture.js"></script><script src="assets/augmentation.js"></script></body>')
    if lecture.get('lab') == 'hash-functions':
        source = source.replace('</head>', '<link rel="stylesheet" href="assets/hash-lab.css"></head>')
        source = source.replace('</body>', '<script src="assets/hash-lab-model.js"></script><script src="assets/hash-lab.js"></script></body>')
    return source

"""Bounded, text-only lecture ingestion. No external URLs or OCR."""
import hashlib
import json

from slidemate.app.teaching import TeachingError

MAX_PAGES = 200
MAX_CHARS = 80000


def fail(message, code=422):
    raise TeachingError(code, message)


def text(value, maximum, label, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        fail(f'{label} must contain 1–{maximum:,} characters.', 400)
    return value.replace('\x00', '').strip()


def normalize(value):
    return ' '.join(value.split())


def material(title, pages, origin):
    title = text(title, 300, 'Source title')
    if not pages or len(pages) > MAX_PAGES:
        fail('Choose material with 1–200 pages; divide longer lectures first.')
    cleaned = []
    for i, page in enumerate(pages, 1):
        body = text(page.get('text', ''), 20000, f'Page {i}', empty=True)
        cleaned.append({'page': i, 'title': str(page.get('title', f'Page {i}'))[:200], 'text': body})
    if sum(len(p['text']) for p in cleaned) > MAX_CHARS:
        fail('The source exceeds 80,000 characters. Divide the lecture; no text has been silently omitted.')
    if not any(len(p['text'].strip()) >= 20 for p in cleaned):
        fail('No usable text was found. Scanned PDFs need verified OCR text in the lecture before augmentation.')
    canonical = json.dumps(cleaned, ensure_ascii=False, sort_keys=True)
    return {'title': title, 'pages': cleaned, 'revision': hashlib.sha256(canonical.encode()).hexdigest(), 'origin': origin}


def from_course(teaching, account, course, lecture):
    _, item = teaching.lecture(course, lecture, account['id'] if account['is_teacher'] else None)
    notes = teaching.notes(course, lecture)
    pages = []
    for i, slide in enumerate(item['slides'], 1):
        parts = [slide.get('title', ''), slide.get('text', ''), slide.get('lead', '')]
        parts.extend(slide.get('bullets', []))
        if slide.get('formula'): parts.append('\\[' + slide['formula'] + '\\]')
        parts.extend([slide.get('code', ''), notes.get(i, slide.get('notes', ''))])
        pages.append({'title': slide.get('title', f'Page {i}'), 'text': '\n'.join(str(p) for p in parts if p)})
    result = material(item['title'], pages, 'course-lecture')
    result['course'] = course
    result['lecture'] = lecture
    return result

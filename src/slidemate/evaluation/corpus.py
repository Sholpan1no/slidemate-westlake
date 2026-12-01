"""Verified lecture registry and untruncated lecture rendering."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from slidemate.core.ingest import read_deck
from .schema import read_jsonl, resolve_path, sha256_file

REGISTRY_SIZE = 20
LECTURE_FIELDS = ('lecture_id', 'deck_path', 'deck_sha256', 'revision',
                  'source_filename', 'pages', 'text_sha256', 'text_chars')


def lecture_text(deck):
    return '\n\n'.join(f'[p.{s.page}]\n{s.grounding_text().strip()}'
                       for s in deck.slides if s.grounding_text().strip())


def _verified_lecture(entry, *, root=None, max_lecture_chars=60000):
    path = resolve_path(entry['deck_path'], root)
    digest = sha256_file(path)
    if digest != entry['deck_sha256']:
        raise ValueError(f'{path}: deck checksum mismatch')
    deck = read_deck(path)
    if deck.id != entry['lecture_id']:
        raise ValueError(f'{path}: deck ID does not match lecture_id')
    text = lecture_text(deck)
    if len(text) > max_lecture_chars:
        raise ValueError(f'{deck.id}: lecture has {len(text)} characters; limit is {max_lecture_chars}')
    return {
        'lecture_id': deck.id,
        'deck_path': entry['deck_path'],
        'deck_sha256': digest,
        'revision': deck.revision,
        'source_filename': entry['source_filename'],
        'pages': [slide.page for slide in deck.slides],
        'text_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
        'text_chars': len(text),
        'text': text,
    }


def load_registry(path, *, root=None, max_lecture_chars=60000):
    """Load the production registry; its twenty-lecture requirement is unconditional."""
    path = resolve_path(path, root)
    payload = json.loads(path.read_text(encoding='utf-8'))
    entries = payload['lectures']
    if not isinstance(entries, list) or len(entries) != REGISTRY_SIZE:
        raise ValueError(f'{path}: registry must contain exactly {REGISTRY_SIZE} lectures')
    ids = [entry['lecture_id'] for entry in entries]
    if len(set(ids)) != len(ids):
        raise ValueError(f'{path}: duplicate lecture_id')
    return {entry['lecture_id']: _verified_lecture(entry, root=root, max_lecture_chars=max_lecture_chars)
            for entry in entries}


def lecture_records(lectures):
    return [{field: lecture[field] for field in LECTURE_FIELDS}
            for lecture in lectures.values()]


def load_lecture_texts(lectures_path, *, root=None, max_lecture_chars=60000):
    """Reconstruct prepared text, verifying every frozen lecture property."""
    entries = read_jsonl(lectures_path)
    texts = {}
    for entry in entries:
        lecture_id = entry['lecture_id']
        if lecture_id in texts:
            raise ValueError(f'{lectures_path}: duplicate lecture_id {lecture_id}')
        lecture = _verified_lecture(entry, root=root, max_lecture_chars=max_lecture_chars)
        for field in ('revision', 'pages', 'text_sha256', 'text_chars'):
            if lecture[field] != entry[field]:
                raise ValueError(f'{lecture_id}: prepared lecture {field} mismatch')
        texts[lecture_id] = lecture['text']
    return texts

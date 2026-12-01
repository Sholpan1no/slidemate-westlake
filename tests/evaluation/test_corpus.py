import hashlib
import json

import pytest

from slidemate.core.types import Deck, Slide
from slidemate.evaluation.corpus import lecture_records, lecture_text, load_lecture_texts, load_registry
from slidemate.evaluation.schema import write_jsonl


def synthetic_registry(root, n=20):
    entries = []
    for index in range(n):
        lecture_id = f'synthetic-{index:02d}'
        path = root / f'{lecture_id}.json'
        path.write_text(json.dumps({'id': lecture_id, 'revision': f'revision-{index}',
            'slides': [{'page': 2, 'title': '', 'text': f'Synthetic lecture {index} contains beads and boxes.'},
                       {'page': 1, 'title': '', 'text': 'A second synthetic page.'}]}), encoding='utf-8')
        entries.append({'lecture_id': lecture_id, 'deck_path': path.name,
                        'deck_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                        'source_filename': f'synthetic-{index:02d}.pdf'})
    registry = root / 'registry.json'
    registry.write_text(json.dumps({'lectures': entries}), encoding='utf-8')
    return registry, entries


def test_lecture_text_uses_grounding_text_and_deck_order():
    deck = Deck('synthetic', 'r', 'Title not rendered', 'en', (
        Slide(3, 'Title not rendered', ' Text ', notes='Notes', transcript='Transcript'),
        Slide(2, 'Blank title', ' \n '), Slide(1, 'Another title', ' Last text ')))
    assert lecture_text(deck) == '[p.3]\nText \nNotes\nTranscript\n\n[p.1]\nLast text'


def test_production_registry_requires_exactly_twenty_unique_lectures(tmp_path):
    registry, entries = synthetic_registry(tmp_path, 2)
    with pytest.raises(ValueError, match='exactly 20'):
        load_registry(registry, root=tmp_path)
    registry, entries = synthetic_registry(tmp_path)
    lectures = load_registry(registry, root=tmp_path)
    assert len(lectures) == 20
    assert lectures['synthetic-00']['pages'] == [2, 1]
    assert lectures['synthetic-00']['text'].startswith('[p.2]')
    entries[1]['lecture_id'] = entries[0]['lecture_id']
    registry.write_text(json.dumps({'lectures': entries}))
    with pytest.raises(ValueError, match='duplicate lecture_id'):
        load_registry(registry, root=tmp_path)


def test_registry_checks_hash_id_and_length(tmp_path):
    registry, entries = synthetic_registry(tmp_path)
    with pytest.raises(ValueError, match='limit'):
        load_registry(registry, root=tmp_path, max_lecture_chars=1)
    entries[0]['lecture_id'] = 'wrong-id'
    registry.write_text(json.dumps({'lectures': entries}))
    with pytest.raises(ValueError, match='deck ID'):
        load_registry(registry, root=tmp_path)
    entries[0]['deck_sha256'] = '0' * 64
    registry.write_text(json.dumps({'lectures': entries}))
    with pytest.raises(ValueError, match='checksum mismatch'):
        load_registry(registry, root=tmp_path)


def test_prepared_lecture_reconstruction_checks_all_frozen_fields(tmp_path):
    registry, entries = synthetic_registry(tmp_path)
    lectures = load_registry(registry, root=tmp_path)
    records = lecture_records(lectures)
    path = tmp_path / 'lectures.jsonl'
    write_jsonl(path, records)
    assert load_lecture_texts(path, root=tmp_path) == {k: v['text'] for k, v in lectures.items()}
    for field, wrong in [('revision', 'wrong'), ('pages', []), ('text_sha256', '0' * 64), ('text_chars', -1)]:
        modified = [dict(record) for record in records]
        modified[0][field] = wrong
        write_jsonl(path, modified)
        with pytest.raises(ValueError, match=field):
            load_lecture_texts(path, root=tmp_path)
    write_jsonl(path, records + [records[0]])
    with pytest.raises(ValueError, match='duplicate lecture_id'):
        load_lecture_texts(path, root=tmp_path)

"""Allowlisted adapters and deterministic slot freezing for evaluation inputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from .schema import Item, read_jsonl, resolve_path, sha256_file

# Approved v16 bank IDs mapped to the canonical evaluation registry. This is
# deliberately an exact allowlist, not fuzzy matching or a deck-identity override.
# corpus.load_registry still verifies the canonical deck ID and its SHA256;
# load_slidemate checks the bank revision against that verified deck below.
SLIDEMATE_LECTURE_ALIASES = {
    'chapter_7_3_eigenvectors': 'list-01-5f80684e5b',
    'chemistry_molecular_orbitals': 'tamu-chem362-s20-lec10',
    'mit18_05_s22_lec02': 'mit-18-05-s22-lec02',
    'mit_21h009_atlantic_revolutions': 'mit-21h-009-s14-lec12',
}


def _record_source(path, sources):
    path = Path(path)
    digest = sha256_file(path)
    if sources is not None:
        sources[str(path)] = digest
    return digest


def verify_checksums(directory, *, only=None, sources=None):
    """Check standard SHA256SUMS entries before decoding any source payload."""
    directory = Path(directory)
    checksums = directory / 'SHA256SUMS.txt'
    _record_source(checksums, sources)
    entries = []
    for number, line in enumerate(checksums.read_text(encoding='utf-8').splitlines(), 1):
        match = re.fullmatch(r'([0-9a-fA-F]{64}) [ *](.+)', line)
        if match is None:
            raise ValueError(f'{checksums}:{number}: invalid checksum entry')
        expected, name = match.groups()
        path = directory / name
        if only is None or path.resolve() == Path(only).resolve():
            entries.append((path, expected.lower()))
    if not entries:
        raise ValueError(f'{checksums}: required checksum entry missing')
    verified = {}
    for path, expected in entries:
        actual = _record_source(path, sources)
        if actual != expected:
            raise ValueError(f'{path}: checksum mismatch')
        verified[path.resolve()] = actual
    return verified


def _require_verified(path, verified):
    path = Path(path)
    if path.resolve() not in verified:
        raise ValueError(f'{path}: source missing from SHA256SUMS.txt')
    return verified[path.resolve()]


def _source(path, digest, position, source_id, *, line=False):
    return {'path': str(path), 'sha256': digest,
            'line' if line else 'index': position, 'source_item_id': source_id}


def _options(value):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError('options must be a list')
    options = []
    for option in value:
        text = option.get('text') if isinstance(option, dict) else option
        if not isinstance(text, str):
            raise ValueError('option text must be a string')
        options.append(text)
    return options


def _candidate(task, *, source, meta=None, ok=True, public_parts=True):
    question = task.get('question', '')
    if question is None:
        question = ''
    if not isinstance(question, str):
        raise ValueError('question must be a string')
    stimulus = (task.get('stimulus') or '') if public_parts else ''
    if not isinstance(stimulus, str):
        raise ValueError('stimulus must be a string')
    return {'question': question, 'stimulus': stimulus,
            'options': _options(task.get('options')) if public_parts else [],
            'ok': bool(ok and task.get('status', 'ok') == 'ok' and question.strip()),
            'source': source, 'meta': meta or {}}


def load_plain_llm(path, lectures, *, root=None, sources=None):
    directory = resolve_path(path, root)
    verified = verify_checksums(directory, sources=sources)
    index_path = directory / 'index.json'
    _require_verified(index_path, verified)
    index = json.loads(index_path.read_text(encoding='utf-8'))
    result = {}
    for entry in index['lectures']:
        lecture_id = entry['lecture_id']
        if lecture_id not in lectures:
            raise ValueError(f'plain_llm: unknown lecture_id {lecture_id}')
        if lecture_id in result:
            raise ValueError(f'plain_llm: duplicate lecture_id {lecture_id}')
        # Index entries are relative to index.json, unlike config source paths.
        question_path = resolve_path(entry['question_file'], index_path.parent)
        digest = _require_verified(question_path, verified)
        candidates = []
        for number, row in enumerate(read_jsonl(question_path), 1):
            if row.get('revision') != lectures[lecture_id]['revision']:
                raise ValueError(f'{question_path}:{number}: revision mismatch')
            if row.get('lecture_id', lecture_id) != lecture_id:
                raise ValueError(f'{question_path}:{number}: lecture_id mismatch')
            task = row.get('task') or {}
            if not isinstance(task, dict):
                raise ValueError(f'{question_path}:{number}: task must be an object')
            candidates.append(_candidate(task,
                source=_source(question_path, digest, number, row.get('item_id', task.get('id')), line=True),
                ok=row.get('status', 'ok') == 'ok' and row.get('item_status', 'ok') == 'ok'))
        result[lecture_id] = candidates
    return result


def load_bloom_cot(path, lectures, *, root=None, sources=None):
    directory = resolve_path(path, root)
    question_path = directory / 'questions_all_20x104.jsonl'
    verified = verify_checksums(directory, only=question_path, sources=sources)
    digest = _require_verified(question_path, verified)
    result = {}
    for number, row in enumerate(read_jsonl(question_path), 1):
        lecture_id = row['lecture_id']
        if lecture_id not in lectures:
            raise ValueError(f'bloom_cot: unknown lecture_id {lecture_id}')
        result.setdefault(lecture_id, []).append(_candidate(row,
            source=_source(question_path, digest, number, row.get('item_id'), line=True), public_parts=False))
    return result


def load_notebooklm(path, lectures, *, root=None, sources=None):
    path = resolve_path(path, root)
    digest = _record_source(path, sources)
    mapping = {}
    for lecture_id, lecture in lectures.items():
        filename = lecture['source_filename']
        if filename in mapping:
            raise ValueError(f'notebooklm: ambiguous source_filename {filename}')
        mapping[filename] = lecture_id
    result = {}
    for number, row in enumerate(read_jsonl(path), 1):
        filename = row.get('source_file')
        if filename not in mapping:
            raise ValueError(f'{path}:{number}: unmapped source_file {filename!r}')
        duplicate = row.get('is_duplicate')
        if duplicate not in ('да', 'нет'):
            raise ValueError(f'{path}:{number}: is_duplicate must be да or нет')
        lecture_id = mapping[filename]
        result.setdefault(lecture_id, []).append(_candidate(row,
            source=_source(path, digest, number, row.get('item_id'), line=True),
            meta={'is_duplicate': duplicate == 'да'}, public_parts=False))
    missing = sorted(set(lectures) - set(result))
    if missing:
        raise ValueError(f'notebooklm: missing lectures: {", ".join(missing)}')
    return result


def load_slidemate(runs, lectures, *, root=None, sources=None):
    """Load configured repository-relative run paths (runs/<run-name>).

    v16 freeze-manifest run and bank entries are relative to the repository's
    runs/ directory; configured run paths therefore include the runs/ prefix.
    Completed runs with generation failures are admissible. SlideMate preparation
    excludes invalid and missing slots from quality scoring while counting them.
    """
    # These sources have no externally supplied checksums: freeze both hashes.
    paths = [resolve_path(path, root) for path in runs]
    hashes = {}
    for path in paths:
        for name in ('manifest.json', 'bank.json'):
            hashes[path / name] = _record_source(path / name, sources)
    result = {}
    for path in paths:
        manifest = json.loads((path / 'manifest.json').read_text(encoding='utf-8'))
        if manifest.get('status') not in ('complete', 'complete_with_failures'):
            raise ValueError(f'{path}: SlideMate manifest is not complete')
        bank_path = path / 'bank.json'
        bank = json.loads(bank_path.read_text(encoding='utf-8'))
        bank_id = bank['deck_id']
        lecture_id = SLIDEMATE_LECTURE_ALIASES.get(bank_id, bank_id)
        if lecture_id not in lectures:
            raise ValueError(f'{bank_path}: unknown deck_id {lecture_id}')
        if lecture_id in result:
            raise ValueError(f'{bank_path}: duplicate run for lecture {lecture_id}')
        if bank.get('revision') != lectures[lecture_id]['revision']:
            raise ValueError(f'{bank_path}: revision mismatch')
        result[lecture_id] = [_candidate(task,
            source=_source(bank_path, hashes[bank_path], index, task.get('id')),
            meta={'flagged': bool(task.get('flagged', False))})
            for index, task in enumerate(bank['tasks'])]
    return result


def freeze_slots(rows, *, system, lecture_id, n=104, seed=1, missing_policy='fail', invalid_policy='fail'):
    """Freeze zero-based source positions, retaining original question bytes."""
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= 104:
        raise ValueError('slots_per_lecture must be an integer from 1 to 104')
    if missing_policy not in ('fail', 'exclude'):
        raise ValueError('missing_policy must be fail or exclude')
    if invalid_policy not in ('fail', 'exclude'):
        raise ValueError('invalid_policy must be fail or exclude')
    indexes = list(range(len(rows)))
    if len(rows) > n:
        indexes = sorted(sorted(indexes, key=lambda index: hashlib.sha256(
            f'{seed}:{system}:{lecture_id}:{index}'.encode('utf-8')).hexdigest())[:n])
    selected = set(indexes)
    dropped = [row['source'] for index, row in enumerate(rows) if index not in selected]
    items = []
    for slot in range(n):
        row = rows[indexes[slot]] if slot < len(indexes) else None
        if row is None:
            state = 'failed' if missing_policy == 'fail' else 'excluded'
        else:
            state = 'ok' if row['ok'] and row['question'].strip() else (
                'failed' if invalid_policy == 'fail' else 'excluded')
        items.append(Item(item_id=f'{system}:{lecture_id}:{slot:03d}', system=system,
            lecture_id=lecture_id, slot=slot, state=state,
            question=row['question'] if row and state == 'ok' else '',
            stimulus=row['stimulus'] if row and state == 'ok' else '',
            options=list(row['options']) if row and state == 'ok' else [],
            source=dict(row['source']) if row else {}, meta=dict(row['meta']) if row else {}))
    return items, dropped

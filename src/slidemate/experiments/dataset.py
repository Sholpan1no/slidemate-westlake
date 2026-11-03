"""Consent-gated JSONL datasets of assessed answers (schema unchanged from the first release).

Each row: id, concept_id, question, answer, language (en|zh), kind (explain|apply|counterexample|
recall), source {deck_id, revision, page, quote}, labels {annotator_a, annotator_b, adjudicated ∈
understood|partial|misunderstood; model may also be uncertain or absent}, provenance {synthetic;
and for human data consent, deidentified, ethics_reference}.
"""
import json
import os
from pathlib import Path

from slidemate.core.labels import TO_DATASET, parse_label
from slidemate.core.types import Criterion, Task, TaskKind

LABELS = ('understood', 'partial', 'misunderstood')
KINDS = ('explain', 'apply', 'counterexample', 'recall')


def validate_record(record):
    if not isinstance(record, dict):
        raise ValueError('Each dataset row must be an object')
    for name in ('id', 'concept_id', 'question', 'answer'):
        if not isinstance(record.get(name), str) or not record[name].strip():
            raise ValueError(f'Missing {name}')
    if record.get('language') not in ('en', 'zh'):
        raise ValueError('language must be en or zh')
    if record.get('kind') not in KINDS:
        raise ValueError('Invalid question kind')
    source = record.get('source', {})
    if not isinstance(source, dict) or type(source.get('page')) is not int or source['page'] < 1:
        raise ValueError('A source page is required')
    for key in ('deck_id', 'revision', 'quote'):
        if not isinstance(source.get(key), str) or not source[key].strip():
            raise ValueError(f'Missing source {key}')
    labels = record.get('labels', {})
    if not isinstance(labels, dict):
        raise ValueError('Labels must be an object')
    for key in ('annotator_a', 'annotator_b', 'adjudicated'):
        if _canonical(labels.get(key)) not in LABELS:
            raise ValueError(f'Invalid or missing {key} label')
    if labels.get('model') is not None and _canonical(labels['model']) not in (*LABELS, 'uncertain'):
        raise ValueError('Invalid model label')
    provenance = record.get('provenance', {})
    if not isinstance(provenance, dict) or type(provenance.get('synthetic')) is not bool:
        raise ValueError('Declare whether each record is synthetic')
    if not provenance['synthetic']:
        if provenance.get('consent') is not True or provenance.get('deidentified') is not True:
            raise ValueError('Human data requires documented consent and de-identification')
        if not isinstance(provenance.get('ethics_reference'), str) or not provenance['ethics_reference'].strip():
            raise ValueError('Human data requires an approval or exemption reference')
    return record


def _canonical(value):
    """Accept canonical or legacy label spellings and return the dataset spelling."""
    if value is None:
        return None
    try:
        return TO_DATASET.get(parse_label(value), str(value))
    except ValueError:
        return str(value)


def load_dataset(path):
    records, seen = [], set()
    with Path(path).open(encoding='utf-8') as source:
        for number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = validate_record(json.loads(line))
            except (ValueError, TypeError) as exc:
                raise ValueError(f'Invalid dataset row {number}: {exc}') from None
            if record['id'] in seen:
                raise ValueError(f'Duplicate dataset ID at row {number}')
            seen.add(record['id'])
            records.append(record)
    if not records:
        raise ValueError('Dataset is empty')
    return records


def write_dataset(records, path, *, data_dir):
    """Write validated rows under the private data directory only; never overwrite."""
    path = Path(path).resolve()
    data_dir = Path(data_dir).resolve()
    if data_dir not in path.parents:
        raise ValueError('Write dataset builds under the ignored data/ directory')
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')


def record_to_task(record, *, rubric=None):
    """A Task for re-assessing a dataset answer in batch (the practice pipeline over human answers)."""
    criteria = tuple(Criterion(c['label'], c['expected']) for c in (rubric or record.get('rubric') or []))
    return Task(id=record['id'], kind=TaskKind(record['kind']), question=record['question'],
                reference_answer=record.get('reference_answer', ''), concept_id=record['concept_id'],
                page=record['source']['page'], rubric=criteria)


__all__ = ['validate_record', 'load_dataset', 'write_dataset', 'record_to_task', 'LABELS', 'KINDS']

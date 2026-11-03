"""Export de-identified classroom study events for analysis (user-study support).

The app keeps two private SQLite databases: the accounts/teaching database (table study_events:
per-slide opens and assistant questions) and the classroom database (learning_research_events:
consented reviewed-bank practice events). This module turns either into JSONL rows with hashed
participant ids so that analysis never touches account names.
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path

TABLES = {
    'study_events': 'SELECT id, student, course, lecture, slide, action, at, question, answer FROM study_events ORDER BY at',
    'learning_research_events': 'SELECT id, room, member, participant, protocol, revision, concept, task, event, state, hints, attempts, at FROM learning_research_events ORDER BY at',
}


def _hash(value, salt):
    return hashlib.sha256(f'{salt}:{value}'.encode()).hexdigest()[:24]


def export_study(db_path, out_path, *, salt=None, include_text=False):
    """Write one JSONL row per event; returns a summary. Student/member ids are salted hashes."""
    db_path, out_path = Path(db_path), Path(out_path)
    if not db_path.is_file():
        raise ValueError(f'No database at {db_path}')
    salt = salt or hashlib.sha256(db_path.read_bytes()[:4096]).hexdigest()[:16]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with sqlite3.connect(db_path) as connection, out_path.open('w', encoding='utf-8') as out:
        connection.row_factory = sqlite3.Row
        existing = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table, query in TABLES.items():
            if table not in existing:
                continue
            for row in connection.execute(query):
                record = dict(row)
                record['table'] = table
                for key in ('student', 'member'):
                    if record.get(key):
                        record[key] = _hash(record[key], salt)
                if not include_text:
                    for key in ('question', 'answer'):
                        if key in record and record[key] is not None:
                            record[key + '_chars'] = len(record[key])
                            record.pop(key)
                out.write(json.dumps(record, ensure_ascii=False) + '\n')
                counts[table] = counts.get(table, 0) + 1
    return {'database': str(db_path), 'output': str(out_path), 'rows': counts, 'exported_at': time.time(), 'include_text': include_text}

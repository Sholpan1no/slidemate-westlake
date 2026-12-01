"""Frozen records and deterministic UTF-8 serialization for evaluation v1."""
from __future__ import annotations

from dataclasses import asdict, dataclass, is_dataclass
import hashlib
import json
from pathlib import Path
import subprocess


@dataclass(frozen=True)
class Item:
    item_id: str
    system: str
    lecture_id: str
    slot: int
    state: str
    question: str
    stimulus: str
    options: list[str]
    source: dict
    meta: dict


@dataclass(frozen=True)
class FormRecord:
    item_id: str
    status: str
    form: dict | None
    raw: list[str]
    errors: list[str]
    error_kind: str | None
    attempts: int
    model: str | None
    request_sha: str
    usage: dict | None
    ts: str


@dataclass(frozen=True)
class ScoredItem:
    item_id: str
    system: str
    lecture_id: str
    slot: int
    state: str
    supported: bool | None
    contradicted: bool | None
    sup_unverified: bool
    con_unverified: bool
    quotes: list[dict]
    scores: dict | None
    composite: int | None
    bloom_level: str | None
    apply_plus: bool | None
    failed_checks: list[str]


def to_dict(record):
    return asdict(record) if is_dataclass(record) else record


def json_dumps(value):
    return json.dumps(to_dict(value), ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def jsonl_bytes(records):
    return ''.join(json_dumps(row) + '\n' for row in records).encode('utf-8')


def read_jsonl(path, record_type=None):
    rows = []
    with Path(path).open(encoding='utf-8') as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError('expected JSON object')
                rows.append(record_type(**row) if record_type else row)
            except (ValueError, TypeError) as exc:
                raise ValueError(f'{path}:{number}: {exc}') from exc
    return rows


def write_jsonl(path, records):
    Path(path).write_bytes(jsonl_bytes(records))


def write_json(path, value):
    Path(path).write_text(json.dumps(to_dict(value), ensure_ascii=False, allow_nan=False, indent=2) + '\n', encoding='utf-8')


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_metadata(root):
    def run(*args):
        return subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True, text=True).stdout.strip()
    return {'git_commit': run('rev-parse', 'HEAD'), 'git_dirty': bool(run('status', '--porcelain'))}


def repository_root():
    return Path(__file__).resolve().parents[3]


def resolve_path(path, root=None):
    path = Path(path)
    return path if path.is_absolute() else Path(root or repository_root()) / path

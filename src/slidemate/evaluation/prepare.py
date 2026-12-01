"""Freeze verified source rows into immutable evaluation slots."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .corpus import lecture_records, load_registry
from .ingest import freeze_slots, load_bloom_cot, load_notebooklm, load_plain_llm, load_slidemate
from .schema import git_metadata, jsonl_bytes, repository_root, resolve_path, sha256_file, write_json, write_jsonl

ADAPTERS = {'plain_llm': load_plain_llm, 'bloom_cot': load_bloom_cot,
            'notebooklm': load_notebooklm, 'slidemate': load_slidemate}


def prepare(config_path, out, *, root=None):
    root = Path(root or repository_root())
    config_path = resolve_path(config_path, root)
    config = json.loads(config_path.read_text(encoding='utf-8'))
    registry_path = resolve_path(config['registry'], root)
    lectures = load_registry(registry_path, root=root,
                            max_lecture_chars=config.get('max_lecture_chars', 60000))
    sources = {str(config_path): sha256_file(config_path), str(registry_path): sha256_file(registry_path)}
    for lecture in lectures.values():
        sources[str(resolve_path(lecture['deck_path'], root))] = lecture['deck_sha256']
    items, counts, dropped, absent = [], {}, {}, {}
    for system, system_config in config['systems'].items():
        adapter_name = system_config['adapter']
        if adapter_name not in ADAPTERS:
            raise ValueError(f'unknown evaluation adapter {adapter_name!r}')
        source = system_config['runs'] if adapter_name == 'slidemate' else system_config['path']
        rows = ADAPTERS[adapter_name](source, lectures, root=root, sources=sources)
        counts[system], dropped[system], absent[system] = {}, {}, []
        for lecture_id in lectures:
            count = {'ok': 0, 'failed': 0, 'excluded': 0, 'dropped': 0, 'absent': 0}
            if lecture_id not in rows:
                absent[system].append(lecture_id)
                count['absent'] = 1
            else:
                slots, removed = freeze_slots(rows[lecture_id], system=system, lecture_id=lecture_id,
                    n=config.get('slots_per_lecture', 104), seed=config['seed'],
                    missing_policy=system_config['missing_policy'],
                    invalid_policy=system_config.get('invalid_policy',
                        'exclude' if adapter_name == 'slidemate' else 'fail'))
                items.extend(slots)
                for item in slots:
                    count[item.state] += 1
                count['dropped'] = len(removed)
                dropped[system][lecture_id] = removed
            counts[system][lecture_id] = count
    payload = jsonl_bytes(items)
    out = resolve_path(out, root)
    items_path = out / 'items.jsonl'
    if items_path.exists() and items_path.read_bytes() != payload:
        raise ValueError(f'{items_path}: refuses to overwrite changed items; use a new output directory')
    manifest = {
        'config_sha256': sources[str(config_path)], **git_metadata(repository_root()),
        'sources': [{'path': path, 'sha256': digest} for path, digest in sorted(sources.items())],
        'counts': counts, 'dropped': dropped, 'absent': absent,
        'items_sha256': hashlib.sha256(payload).hexdigest(),
    }
    out.mkdir(parents=True, exist_ok=True)
    items_path.write_bytes(payload)
    write_jsonl(out / 'lectures.jsonl', lecture_records(lectures))
    write_json(out / 'manifest.prepare.json', manifest)
    return manifest

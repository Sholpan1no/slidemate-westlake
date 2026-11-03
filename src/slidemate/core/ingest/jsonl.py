"""Ingested deck directories (deck.json + page images) and JSONL helpers."""
import glob
import json
import os
from pathlib import Path

from ..images import load_image
from ..types import Deck, Slide, from_dict, to_dict


def read_jsonl(path):
    with Path(path).open(encoding='utf-8') as stream:
        for number, line in enumerate(stream, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f'{path}:{number}: invalid JSON') from exc


def append_jsonl(path, row):
    """Append one record durably (flush + fsync); callers batch many rows per file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())


def write_deck(deck, directory):
    """Persist a Deck as deck.json next to pages/NNN.webp images already written by the ingester."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    payload = to_dict(deck)
    for slide in payload['slides']:
        for key in ('image', 'thumbnail'):
            if slide.get(key) and slide[key].get('path'):
                slide[key]['path'] = os.path.relpath(slide[key]['path'], directory)
    (directory / 'deck.json').write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding='utf-8')
    return directory / 'deck.json'


def read_deck(path):
    """Load a Deck from a directory (deck.json) or a deck.json file; image paths become absolute."""
    path = Path(path)
    file = path / 'deck.json' if path.is_dir() else path
    payload = json.loads(file.read_text(encoding='utf-8'))
    base = file.parent
    slides = []
    for slide in payload['slides']:
        for key in ('image', 'thumbnail'):
            ref = slide.get(key)
            if ref and ref.get('path'):
                ref['path'] = str((base / ref['path']).resolve())
        slides.append(from_dict(Slide, slide))
    return Deck(id=payload['id'], revision=payload['revision'], title=payload.get('title', payload['id']),
                language=payload.get('language', 'en'), slides=tuple(slides), source=payload.get('source', {}))


def load_decks(patterns, *, root=None):
    """Decks for a list of directory paths or globs (relative to root)."""
    decks = []
    for pattern in patterns:
        pattern = str(pattern)
        if root is not None and not os.path.isabs(pattern):
            pattern = str(Path(root) / pattern)
        matches = sorted(glob.glob(pattern)) or [pattern]
        for match in matches:
            if (Path(match) / 'deck.json').is_file() or Path(match).name == 'deck.json':
                decks.append(read_deck(match))
            else:
                raise FileNotFoundError(f'No ingested deck at {match}')
    return decks

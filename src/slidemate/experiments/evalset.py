"""The evaluation set of the paper (Section 4.1): lectures with instructor-listed concepts,
misconceptions and held-out retention/transfer questions.

Layout of one lecture directory (data/lectures/<id>/):
    deck.json            ingested deck (slidemate ingest), with pages/ and thumbs/ next to it
    instructor.json      {"concepts": [{"id","title","definition","keywords":[...]}],
                          "misconceptions": [{"id","statement","concept_id"}],
                          "held_out": [{"id","concept_id","kind":"retention|transfer","question","reference_answer"}]}
    bank.json            optional instructor-reviewed bank (slidemate.core.types.Bank)
    archive/<name>.jsonl optional archived outputs of external systems (NotebookLM, Auto-Slides)
    annotations.jsonl    optional human labels (see experiments.dataset)
"""
import json
from dataclasses import dataclass
from pathlib import Path

from slidemate.core.ingest import read_deck, read_jsonl
from slidemate.core.types import Bank, Concept, Evidence, Misconception, from_dict

HELD_OUT_KINDS = ('retention', 'transfer')


@dataclass(frozen=True)
class HeldOutItem:
    id: str
    concept_id: str
    kind: str
    question: str
    reference_answer: str


@dataclass(frozen=True)
class InstructorData:
    concepts: tuple
    misconceptions: tuple
    held_out: tuple
    keywords: dict

    def concept(self, concept_id):
        for c in self.concepts:
            if c.id == concept_id:
                return c
        raise KeyError(concept_id)

    def misconceptions_for(self, concept_id):
        return tuple(m for m in self.misconceptions if m.concept_id in (None, concept_id))

    def held_out_for(self, concept_id, kind=None):
        return tuple(h for h in self.held_out if h.concept_id == concept_id and (kind is None or h.kind == kind))


@dataclass(frozen=True)
class Lecture:
    deck: object
    instructor: InstructorData | None
    path: str
    bank: Bank | None = None
    archive: dict = None

    @property
    def id(self):
        return self.deck.id

    def archived(self, name):
        return (self.archive or {}).get(name, [])


def parse_instructor(data):
    if not isinstance(data, dict):
        raise ValueError('instructor.json must be an object')
    concepts, keywords, seen = [], {}, set()
    for index, item in enumerate(data.get('concepts', []), 1):
        cid = str(item.get('id') or f'i{index}')
        if cid in seen:
            raise ValueError(f'Duplicate instructor concept id {cid}')
        seen.add(cid)
        concepts.append(Concept(id=cid, title=str(item.get('title', '')).strip(), definition=str(item.get('definition', '')).strip(),
                                page=int(item.get('page', 0) or 0), objective=str(item.get('objective', '')),
                                evidence=tuple(from_dict(Evidence, e) for e in item.get('evidence', []))))
        keywords[cid] = tuple(str(k) for k in item.get('keywords', []))
        if not concepts[-1].title:
            raise ValueError(f'Instructor concept {cid} needs a title')
    misconceptions = []
    for index, item in enumerate(data.get('misconceptions', []), 1):
        misconceptions.append(Misconception(str(item.get('id') or f'm{index}'), str(item.get('statement', '')).strip(), item.get('concept_id')))
        if not misconceptions[-1].statement:
            raise ValueError('Every misconception needs a statement')
        if misconceptions[-1].concept_id is not None and misconceptions[-1].concept_id not in seen:
            raise ValueError(f'Misconception {misconceptions[-1].id} cites unknown concept {misconceptions[-1].concept_id}')
    held_out = []
    for index, item in enumerate(data.get('held_out', []), 1):
        kind = item.get('kind')
        if kind not in HELD_OUT_KINDS:
            raise ValueError(f'Held-out item {item.get("id", index)} needs kind retention or transfer')
        if item.get('concept_id') not in seen:
            raise ValueError(f'Held-out item {item.get("id", index)} cites an unknown concept')
        held_out.append(HeldOutItem(str(item.get('id') or f'h{index}'), item['concept_id'], kind,
                                    str(item.get('question', '')).strip(), str(item.get('reference_answer', '')).strip()))
        if not held_out[-1].question or not held_out[-1].reference_answer:
            raise ValueError(f'Held-out item {held_out[-1].id} needs a question and a reference answer')
    return InstructorData(tuple(concepts), tuple(misconceptions), tuple(held_out), keywords)


def load_lecture(path):
    path = Path(path)
    deck = read_deck(path)
    instructor = None
    if (path / 'instructor.json').is_file():
        instructor = parse_instructor(json.loads((path / 'instructor.json').read_text(encoding='utf-8')))
    bank = None
    if (path / 'bank.json').is_file():
        bank = from_dict(Bank, json.loads((path / 'bank.json').read_text(encoding='utf-8')))
    archive = {}
    for file in sorted((path / 'archive').glob('*.jsonl')) if (path / 'archive').is_dir() else []:
        archive[file.stem] = list(read_jsonl(file))
    return Lecture(deck=deck, instructor=instructor, path=str(path), bank=bank, archive=archive)


def load_lectures(patterns, *, root=None):
    """Lectures for directory paths or globs; a plain deck directory yields a lecture without instructor data."""
    import glob
    out = []
    for pattern in patterns:
        pattern = str(pattern)
        if root is not None and not Path(pattern).is_absolute():
            pattern = str(Path(root) / pattern)
        for match in sorted(glob.glob(pattern)) or [pattern]:
            folder = Path(match)
            if folder.name == 'deck.json':
                folder = folder.parent
            if not (folder / 'deck.json').is_file():
                raise FileNotFoundError(f'No ingested deck at {match}')
            out.append(load_lecture(folder))
    return out


__all__ = ['HeldOutItem', 'InstructorData', 'Lecture', 'parse_instructor', 'load_lecture', 'load_lectures', 'HELD_OUT_KINDS']

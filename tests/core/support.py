"""Fixtures shared by the core tests: a two-slide deck, a task, and a tag-scripted provider."""
import json
import threading

from slidemate.core.types import Criterion, Deck, Evidence, Misconception, Slide, Task, TaskKind
from slidemate.llm.base import ProviderError, Response, Usage

SLIDE1 = 'Orthogonal projection onto a line keeps vectors on the line unchanged and sends its perpendicular direction to zero.'
SLIDE2 = 'A reflection across a line flips the perpendicular direction, so its eigenvalues are 1 and -1.'


def deck():
    return Deck(id='linalg-07', revision='rev1', title='Projections', language='en',
                slides=(Slide(1, 'Projection', SLIDE1, notes='Eigenvalues 1 and 0.'),
                        Slide(2, 'Reflection', SLIDE2)))


def task(**overrides):
    base = dict(id='c1-q1', kind=TaskKind.EXPLAIN, question='Why does the projection onto span(4,3) have eigenvalues 1 and 0?',
                reference_answer='Vectors on the line are unchanged (eigenvalue 1) and the perpendicular direction is sent to zero (eigenvalue 0).',
                concept_id='c1', page=1, bloom='analyze',
                rubric=(Criterion('line', 'states that vectors on the line are unchanged'),
                        Criterion('perpendicular', 'states that the perpendicular direction maps to zero')),
                anticipated_misconceptions=(Misconception('m1', 'Projection reverses the perpendicular direction.', 'c1'),),
                evidence=(Evidence(1, 'sends its perpendicular direction to zero'),))
    base.update(overrides)
    return Task(**base)


class ScriptedProvider:
    """Answers by request.tag; a value may be text, a list consumed in order, or a callable(request)."""
    name = 'scripted'

    def __init__(self, script):
        self.script, self.calls, self.lock = dict(script), [], threading.Lock()
        self.counts = {}

    def complete(self, request):
        with self.lock:
            self.calls.append(request)
            self.counts[request.tag] = self.counts.get(request.tag, 0) + 1
        entry = self.script.get(request.tag, self.script.get('*'))
        if entry is None:
            raise ProviderError(f'no script for {request.tag}', kind='provider')
        if callable(entry):
            text = entry(request)
        elif isinstance(entry, list):
            text = entry.pop(0) if len(entry) > 1 else entry[0]
        else:
            text = entry
        return Response(text=text if isinstance(text, str) else json.dumps(text), model='scripted', usage=Usage(10, 5, 15), latency_ms=1)

    def health(self, timeout_s=0.0):
        return True

    def describe(self):
        return {'kind': 'scripted', 'model': 'scripted'}


def request_data(request):
    return json.loads(request.messages[0].text)


def questioner_script(request):
    """Build valid tasks for whatever kinds the request asks, quoting the first slide verbatim."""
    data = request_data(request)
    tasks = []
    for i, kind in enumerate(data['kinds'], 1):
        item = {'id': f'q{i}', 'kind': kind, 'bloom': data['bloom_targets'][i - 1] or 'understand',
                'question': f'{kind} question {i}?' if not data.get('critique') else f'{kind} revised question {i}?',
                'reference_answer': 'Vectors on the line are unchanged and the perpendicular direction goes to zero.',
                'rubric': [{'label': 'line', 'expected': 'unchanged on the line'}, {'label': 'perp', 'expected': 'perpendicular to zero'}],
                'anticipated_misconceptions': [{'id': 'm1', 'statement': 'Projection reverses the perpendicular direction.'}],
                'evidence': [{'page': 1, 'quote': 'sends its perpendicular direction to zero'}] if data['evidence'] else []}
        if kind == 'mcq':
            item['options'] = [{'id': 'a', 'text': '1 and 0', 'correct': True}, {'id': 'b', 'text': '1 and -1'},
                               {'id': 'c', 'text': '0 and -1'}, {'id': 'd', 'text': '1 and 1'}]
        tasks.append(item)
    return {'tasks': tasks}


CURATOR_OK = {'concepts': [{'id': 'c1', 'title': 'Orthogonal projection', 'definition': 'Maps a vector onto a line.', 'page': 1,
                            'evidence': [{'page': 1, 'quote': 'sends its perpendicular direction to zero'}], 'objective': 'Explain eigenvalues of a projection.'},
                           {'id': 'c2', 'title': 'Reflection', 'definition': 'Flips the perpendicular direction.', 'page': 2,
                            'evidence': [{'page': 2, 'quote': 'flips the perpendicular direction'}], 'objective': 'Contrast with projection.'}]}
CRITIC_PASS = {'bloom_ok': True, 'own_words_ok': True, 'diagnostic_ok': True, 'grounded_ok': True, 'passed': True, 'feedback': 'Strong.'}
CRITIC_FAIL = {'bloom_ok': False, 'own_words_ok': True, 'diagnostic_ok': True, 'grounded_ok': True, 'passed': False, 'feedback': 'Only recall; ask why.'}


def assessment(label, *, quote='', misconception=None, statuses=('met', 'met'), feedback='Good start.'):
    return {'criteria': [{'index': i, 'status': s, 'quote': quote if s in ('met', 'incorrect') else ''} for i, s in enumerate(statuses)],
            'label': label, 'misconception_id': misconception, 'quote': quote, 'feedback': feedback, 'focus': 'perpendicular direction'}


def full_script():
    return {'curator': CURATOR_OK, 'questioner': questioner_script, 'critic': CRITIC_PASS,
            'tutor_hint': lambda r: {'hint': f"Look at page 1: 'sends its perpendicular direction to zero' (hint {request_data(r)['hint_index']}).", 'kind': 'evidence'},
            'tutor_explanation': {'explanation': 'Vectors on the line are fixed, so eigenvalue 1; the perpendicular direction is sent to zero, so eigenvalue 0.'}}

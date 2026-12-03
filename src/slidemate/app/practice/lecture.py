"""Lecture-scoped authoring and guided practice using the five existing core agents.

Only instructor-reviewed material is durable. Attempts stay in bounded, expiring memory.
The support policy uses observed answers; it makes no mastery or learning-gain estimate.
"""
from dataclasses import replace
import hashlib
import json
import secrets
import threading
import time

from slidemate.core.agents import curator, questioner
from slidemate.core.agents.base import JSON_PARAMS
from slidemate.core.errors import InputError, PolicyError
from slidemate.core.pipelines.web_authoring import author_unit, build_catalog, concept_slides
from slidemate.core.pipelines.practice import PracticeContext, PracticeRunner
from slidemate.core.policy import AuthoringPolicy, PracticePolicy, can_hint
from slidemate.core.prompts import DEFAULT_PROMPTS
from slidemate.core.types import Bank, Catalog, Deck, Slide, from_dict, to_dict
from slidemate.core.validation import field
from slidemate.app.slides import sources


AUTHORING = AuthoringPolicy(max_concepts=2, kinds=('explain', 'apply', 'diagnose'), critic_max_rounds=1)
PRACTICE = PracticePolicy(auto_hint=False, auto_explain=False, strict_support_stages=True)
ROLES = ('curator', 'questioner', 'critic', 'assessor', 'tutor_hint', 'tutor_explanation')
PROMPTS = DEFAULT_PROMPTS.with_overrides({'curator': 'web-curator.v2.txt', 'questioner': 'web-questioner.v3.txt',
                                        'critic': 'web-critic.v2.txt', 'assessor': 'web-assessor.v2.txt',
                                        'tutor_hint': 'web-tutor-hint.v2.txt'}).verify(ROLES)
MAX_SESSIONS = 500
# The campus authoring profile uses this ceiling. A complete JSON concept catalog
# and three evidence-grounded drafts can exceed the shorter chat-oriented limit.
AUTHORING_MAX_TOKENS = 12000


class _MeasuredProvider:
    """Measure calls without retaining prompts, response text or upstream error messages."""
    def __init__(self, provider):
        self.provider, self.calls = provider, []

    @staticmethod
    def _count(value):
        return value if type(value) is int and value >= 0 else None

    def complete(self, request):
        started = time.monotonic()
        call = {'tag': request.tag if request.tag in ROLES else 'other'}
        try:
            response = self.provider.complete(request)
        except Exception as exc:
            call.update(ok=False, transport_attempts=self._count(getattr(exc, 'attempts', None)),
                        failure_type=type(exc).__name__)
            raise
        else:
            call.update(ok=True, transport_attempts=self._count(response.attempts),
                        provider_latency_ms=self._count(response.latency_ms),
                        prompt_tokens=self._count(response.usage.prompt_tokens),
                        completion_tokens=self._count(response.usage.completion_tokens),
                        total_tokens=self._count(response.usage.total_tokens))
            return response
        finally:
            call['elapsed_ms'] = round((time.monotonic() - started) * 1000)
            self.calls.append(call)

    def describe(self):
        return self.provider.describe()

    def summary(self, started, stages):
        # Core stages identify schema retries and bounded revisions. Their free-text errors
        # and model fields are deliberately omitted; usage stays nullable on individual calls.
        safe_stages = [{'tag': s['tag'] if s['tag'] in ROLES else 'other',
                        **{k: s[k] for k in ('calls', 'latency_ms', 'cached', 'revision', 'passed')
                           if k in s and type(s[k]) in (int, bool)},
                        'failed': 'error' in s} for s in stages]
        description = self.describe()
        thinking = description.get('app_thinking', 'default')
        control = description.get('app_thinking_control', 'provider_default')
        return {'elapsed_ms': round((time.monotonic() - started) * 1000),
                'repair_feedback': True,
                'app_thinking': thinking if thinking in ('default', 'disabled', 'enabled') else 'default',
                'app_thinking_control': control if control in ('provider_default', 'reasoning_effort:none', 'thinking.type:enabled') else 'unspecified',
                'json_retries': sum(max(0, s.get('calls', 1) - 1) for s in safe_stages),
                'stages': safe_stages, 'provider_calls': list(self.calls)}


class LecturePractice:
    def __init__(self, accounts, teaching):
        self.accounts, self.teaching = accounts, teaching
        self.lock = threading.RLock()
        self.sessions = {}
        with accounts.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS lecture_practice(
                course TEXT NOT NULL, lecture TEXT NOT NULL, revision TEXT NOT NULL,
                version INTEGER NOT NULL, draft TEXT NOT NULL, published TEXT,
                updated REAL NOT NULL, PRIMARY KEY(course,lecture))''')

    def context(self, account, course, lecture, language):
        if any(not isinstance(x, str) or not 1 <= len(x) <= 100 for x in (course, lecture)):
            raise InputError('Choose an existing course and lecture.')
        if language not in ('en', 'zh'):
            raise InputError('Choose English or Chinese.')
        source = sources.from_course(self.teaching, account, course, lecture)
        return Deck(id=course + '/' + lecture, revision=source['revision'], title=source['title'], language=language,
                    slides=tuple(Slide(p['page'], p['title'], p['text']) for p in source['pages']))

    def _read(self, course, lecture):
        with self.accounts.connect() as db:
            row = db.execute('SELECT * FROM lecture_practice WHERE course=? AND lecture=?', (course, lecture)).fetchone()
        return dict(row) if row else None

    def _write(self, course, lecture, deck, version, draft, published=None, *, publish=False):
        # Optimistic writes protect a newer teacher edit even while model calls run without locks.
        with self.accounts.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT version,published FROM lecture_practice WHERE course=? AND lecture=?', (course, lecture)).fetchone()
            if (row['version'] if row else 0) != version:
                raise PolicyError('Practice changed in another tab. Reload before saving.')
            saved = json.dumps(published, ensure_ascii=False) if publish else (row['published'] if row else None)
            db.execute('INSERT OR REPLACE INTO lecture_practice VALUES(?,?,?,?,?,?,?)',
                       (course, lecture, deck.revision, version + 1, json.dumps(draft, ensure_ascii=False), saved, time.time()))

    @staticmethod
    def _teacher(account):
        if not account['is_teacher']:
            sources.fail('Only the course instructor can edit practice.', 403)

    def _review(self, course, lecture, deck):
        row = self._read(course, lecture)
        return {'version': row['version'] if row else 0, 'revision': deck.revision,
                'stale': bool(row and row['revision'] != deck.revision),
                'draft': json.loads(row['draft']) if row else None,
                'hasPublished': bool(row and row['published'] and json.loads(row['published'])['bank']['revision'] == deck.revision)}

    @staticmethod
    def _validate_draft(draft, deck, *, all_tasks=False):
        if not isinstance(draft, dict) or draft.get('revision') != deck.revision:
            raise PolicyError('The lecture changed. Extract concepts again before publishing.')
        if draft.get('language') not in ('en', 'zh'):
            raise InputError('Choose English or Chinese for the question bank.')
        catalog = curator.parse(draft.get('catalog', {}), deck, AUTHORING)
        if any(not c.objective for c in catalog.concepts):
            raise InputError('Every concept needs a learning objective.')
        items = draft.get('items')
        if not isinstance(items, list) or len(items) > 36:
            raise InputError('Provide at most 36 questions.')
        tasks, seen = [], set()
        for item in items:
            if not isinstance(item, dict):
                if all_tasks:
                    raise InputError('Provide valid draft question entries.')
                continue
            if item.get('included') is not True and (not all_tasks or item.get('task') is None):
                continue
            raw = item.get('task')
            if not isinstance(raw, dict) or not isinstance(raw.get('id'), str) or not 1 <= len(raw['id']) <= 100 or raw['id'] in seen:
                raise InputError('Each included question needs a unique identifier.')
            seen.add(raw['id'])
            try:
                concept = catalog.concept(item.get('concept_id'))
            except KeyError:
                raise InputError('Question refers to an unknown concept.') from None
            kind = raw.get('kind')
            if kind not in ('explain', 'apply', 'counterexample', 'contrast', 'diagnose'):
                raise InputError('Choose an open question type.')
            pages = concept_slides(deck, concept)
            task = questioner.parse({'tasks': [raw]}, concept, replace(deck, slides=pages), AUTHORING, kinds=(kind,))[0]
            tasks.append(replace(task, id=raw['id']))
        return replace(catalog, reviewed=True), tuple(tasks)

    @classmethod
    def _saved_draft(cls, draft, deck, previous):
        catalog, tasks = cls._validate_draft(draft, deck, all_tasks=True)
        by_id = {t.id: t for t in tasks}
        old_items = {i['task']['id']: i for i in previous.get('items', []) if i.get('task')}
        old_concepts = {c['id']: c for c in previous['catalog']['concepts']}
        concepts = {c.id: to_dict(c) for c in catalog.concepts}
        # Critic bookkeeping is not task content. Its old verdicts cannot endorse new text.
        content = lambda task: {k: v for k, v in task.items() if k not in ('flagged', 'critique')}
        items = []
        for item in draft['items']:
            if item.get('task') is None:
                items.append(item)
                continue
            task = to_dict(by_id[item['task']['id']])
            old = old_items.get(task['id'])
            unchanged = (old and content(old['task']) == content(task)
                         and old_concepts.get(item['concept_id']) == concepts[item['concept_id']])
            if unchanged:
                saved = {**old, 'included': item.get('included') is True}
            else:
                saved = {**(old or {}), 'concept_id': item['concept_id'], 'page': task['page'], 'task': task,
                         'included': item.get('included') is True, 'status': 'edited',
                         'review_note': 'Edited after generation; instructor review pending.',
                         'verdicts': old.get('verdicts', []) if old else [],
                         'rounds': old.get('rounds', 0) if old else 0, 'error': None}
            items.append(saved)
        return {**draft, 'catalog': to_dict(replace(catalog, reviewed=False)), 'items': items,
                'provenance': dict(previous.get('provenance', {}))}

    def action(self, account, data, provider=None):
        course, lecture = data.get('course'), data.get('lecture')
        deck = self.context(account, course, lecture, data.get('language', 'en'))
        action = data.get('action')
        if action in ('review', 'curate', 'draft', 'save', 'publish'):
            self._teacher(account)
            state = self._review(course, lecture, deck)
            if action == 'review':
                return state
            if type(data.get('version')) is not int or data['version'] != state['version']:
                raise PolicyError('Practice changed. Reload the review before continuing.')
            if action == 'curate':
                policy = replace(AUTHORING, max_concepts=1) if data.get('compact') is True else AUTHORING
                stages, started, measured = [], time.monotonic(), _MeasuredProvider(provider)
                catalog = build_catalog(deck, measured, policy, prompts=PROMPTS,
                                        params=replace(JSON_PARAMS, max_tokens=AUTHORING_MAX_TOKENS), stages=stages, repair_feedback=True)
                description = provider.describe()
                curator_metrics = measured.summary(started, stages)
                draft = {'revision': deck.revision, 'language': deck.language, 'catalog': to_dict(catalog), 'items': [],
                         'provenance': {'prompts': PROMPTS.hashes(ROLES),
                                        'model': description.get('model'), 'policy': to_dict(policy),
                                        'app_thinking': curator_metrics['app_thinking'],
                                        'app_thinking_control': curator_metrics['app_thinking_control'],
                                        'repair_feedback': True,
                                        'metrics': {'curator': curator_metrics, 'concepts': {}}}}
                self._check_source(account, course, lecture, deck)
                self._write(course, lecture, deck, state['version'], draft)
            elif action == 'draft':
                if state['stale'] or not state['draft']:
                    raise PolicyError('Extract the current lecture concepts first.')
                draft = data.get('draft', state['draft'])
                if not isinstance(draft, dict) or draft.get('revision') != deck.revision:
                    raise PolicyError('The lecture changed. Extract concepts again.')
                catalog = curator.parse(draft.get('catalog', {}), deck, AUTHORING)
                draft['catalog'] = to_dict(catalog)
                if not isinstance(draft.get('items'), list) or draft.get('language') not in ('en', 'zh'):
                    raise InputError('Reload the current practice draft.')
                try:
                    concept = catalog.concept(data.get('concept'))
                except KeyError:
                    raise InputError('Choose an extracted concept.') from None
                stages, started, measured = [], time.monotonic(), _MeasuredProvider(provider)
                items = author_unit(concept, concept_slides(deck, concept), deck, measured, AUTHORING,
                                    language=draft['language'], id_prefix=concept.id + '-q',
                                    prompts=PROMPTS, params=replace(JSON_PARAMS, max_tokens=AUTHORING_MAX_TOKENS), stages=stages, repair_feedback=True)
                # Provenance is server-owned, even when the instructor submits editable content.
                draft['provenance'] = dict(state['draft'].get('provenance', {}))
                draft['provenance']['repair_feedback'] = True
                metrics = dict(draft['provenance'].get('metrics', {}))
                metrics['concepts'] = {**metrics.get('concepts', {}), concept.id: {
                    **measured.summary(started, stages), 'revision_rounds': sum(i.rounds for i in items)}}
                draft['provenance']['metrics'] = metrics
                draft['items'] = [i for i in draft['items'] if i['concept_id'] != concept.id] + [
                    {**to_dict(i), 'included': i.status == 'ok'} for i in items]
                self._check_source(account, course, lecture, deck)
                self._write(course, lecture, deck, state['version'], draft)
            elif action == 'save':
                if state['stale'] or not state['draft']:
                    raise PolicyError('Extract the current lecture concepts before saving a draft.')
                draft = self._saved_draft(data.get('draft'), deck, state['draft'])
                self._check_source(account, course, lecture, deck)
                self._write(course, lecture, deck, state['version'], draft)
            else:
                if data.get('reviewed') is not True:
                    raise PolicyError('Review the source, questions, criteria, misconceptions and answers before publishing.')
                draft = data.get('draft')
                catalog, tasks = self._validate_draft(draft, deck)
                draft['provenance'] = dict((state['draft'] or {}).get('provenance', {}))
                if not tasks:
                    raise InputError('Include at least one reviewed question.')
                bank = Bank(deck.id, deck.revision, tasks, AUTHORING.sha(), reviewed=True)
                published = {'catalog': to_dict(catalog), 'bank': to_dict(bank), 'language': draft['language']}
                self._check_source(account, course, lecture, deck)
                self._write(course, lecture, deck, state['version'], draft, published, publish=True)
            return self._review(course, lecture, deck)

        row = self._read(course, lecture)
        published = json.loads(row['published']) if row and row['published'] else None
        if not published or published['bank']['revision'] != deck.revision:
            if action == 'catalogue':
                return {'revision': deck.revision, 'concepts': [], 'study': {'enabled': False, 'condition': 'full'}}
            raise PolicyError('The instructor must publish reviewed questions for this lecture revision.')
        bank = from_dict(Bank, published['bank'])
        catalog = from_dict(Catalog, published['catalog'])
        version = hashlib.sha256(row['published'].encode()).hexdigest()
        if action == 'catalogue':
            return {'revision': deck.revision, 'version': version, 'study': {'enabled': False, 'condition': 'full'},
                    'concepts': [{'id': c.id, 'title': c.title, 'page': c.page, 'objective': c.objective,
                                  'tasks': [{'id': t.id, 'kind': t.kind.value} for t in bank.tasks if t.concept_id == c.id]}
                                 for c in catalog.concepts if any(t.concept_id == c.id for t in bank.tasks)]}
        with self.lock:
            self.sessions = {k: s for k, s in self.sessions.items() if s['expires'] > time.time() or s['busy']}
            if action == 'start':
                if len(self.sessions) >= MAX_SESSIONS:
                    raise PolicyError('Practice is busy. Try again shortly.')
                try:
                    task = bank.task(data.get('task'))
                except KeyError:
                    raise InputError('Choose a published question.') from None
                if task.concept_id != data.get('concept'):
                    raise InputError('Question belongs to a different concept.')
                concept = catalog.concept(task.concept_id)
                ctx = PracticeContext(task, deck.slides_for_pages(task.pages()), published['language'])
                sid = secrets.token_urlsafe(32)
                session = {'id': sid, 'owner': account['id'], 'course': course, 'lecture': lecture,
                           'revision': deck.revision, 'version': version, 'ctx': ctx, 'concept': concept,
                           'state': PracticeRunner(provider, PRACTICE, prompts=PROMPTS).start(ctx), 'expires': time.time() + 1800, 'busy': False}
                self.sessions[sid] = session
                return self.view(session)
            session = self.sessions.get(data.get('session'))
            if not session or (session['owner'], session['course'], session['lecture']) != (account['id'], course, lecture):
                raise PolicyError('Practice expired or belongs to another lecture. Start a new question.')
            if (session['revision'], session['version']) != (deck.revision, version):
                raise PolicyError('Lecture or reviewed bank changed. Start a new question.')
            if session['busy']:
                raise PolicyError('A practice operation is already in progress.')
            if action == 'forget':
                del self.sessions[session['id']]
                return {'ok': True}
            if action not in ('attempt', 'hint', 'explain', 'give_up'):
                raise InputError('Unknown practice operation.')
            session['busy'] = True
        try:
            runner = PracticeRunner(provider, PRACTICE, prompts=PROMPTS)
            method = getattr(runner, action)
            args = (field(data.get('answer'), 4000, what='answer'),) if action == 'attempt' else ()
            new_state = method(session['ctx'], session['state'], *args)
            self._check_source(account, course, lecture, deck)
            current = self._read(course, lecture)
            if not current or current['published'] != row['published']:
                raise PolicyError('Reviewed questions changed during assessment. Start a new question.')
            with self.lock:
                session['state'] = new_state
                return self.view(session)
        finally:
            with self.lock:
                session['busy'] = False

    def _check_source(self, account, course, lecture, deck):
        if self.context(account, course, lecture, deck.language).revision != deck.revision:
            raise PolicyError('Lecture changed during generation. Reload before continuing.')

    @staticmethod
    def view(session):
        state, ctx = session['state'], session['ctx']
        assessment = state.attempts[-1].assessment if state.attempts else None
        explanation = next((t.text for t in reversed(state.turns) if t.kind in ('explanation', 'reference')), None)
        return {'session': session['id'], 'revision': session['revision'], 'version': session['version'],
                'concept': session['concept'].id, 'title': session['concept'].title, **ctx.task.public_view(),
                'sourceEvidence': [to_dict(span) for span in ctx.task.evidence],
                'task': ctx.task.id, 'attempts': state.attempt_count, 'hintCount': state.hints_used,
                'hintsTotal': PRACTICE.hints_total, 'hints': [t.text for t in state.turns if t.kind == 'hint'],
                'state': state.label.value if state.label else 'unassessed',
                'feedback': [{'label': ctx.task.rubric[c.index].label, 'status': c.status.value, 'quote': c.quote}
                             for c in assessment.criteria] if assessment else [],
                'message': state.turns[-1].text if state.turns and state.turns[-1].kind in ('nonattempt', 'clarify') else '',
                'canHint': can_hint(state, PRACTICE), 'canExplain': PracticeRunner(None, PRACTICE).can_explain(state),
                'exposed': state.exposed, 'answer': explanation if state.exposed else None}

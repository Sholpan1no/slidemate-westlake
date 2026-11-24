"""Lecture-scoped chat-to-quiz study sessions.

This module deliberately sits beside the existing reviewed-learning service. It
records questions as signals, selects already-reviewed tasks, and delegates
practice to ``Learning.action`` so the existing try-first, Assessor, and Tutor
contracts remain the only assessment path.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import hashlib
import json
import re
import secrets
import time

from .state import ClassroomError


_WORD_RE = re.compile(r"[\w]+", re.UNICODE)
_MIN_MAPPING_CONFIDENCE = 0.75


@dataclass(frozen=True)
class StudySession:
    session_id: str
    room: str
    member_ref: str
    course_id: str
    lecture_id: str
    source_revision: str
    raw_question_consent: bool
    report_consent: bool
    metadata: dict = field(default_factory=dict)
    outcomes: dict = field(default_factory=dict)

    def public(self):
        return {
            'session_id': self.session_id,
            'course_id': self.course_id,
            'lecture_id': self.lecture_id,
            'source_revision': self.source_revision,
            'raw_question_consent': self.raw_question_consent,
            'report_consent': self.report_consent,
            'metadata': dict(self.metadata),
            'outcomes': dict(self.outcomes),
        }


@dataclass(frozen=True)
class QuestionSignal:
    question_id: str
    session_id: str
    lecture_id: str
    source_revision: str
    raw_question: str | None
    private_ref: str
    concept_id: str | None
    evidence: tuple[int, ...]
    confidence: float | None
    unresolved: bool
    pattern: str

    def public(self, include_raw=False):
        result = {
            'question_id': self.question_id,
            'session_id': self.session_id,
            'lecture_id': self.lecture_id,
            'source_revision': self.source_revision,
            'concept_id': self.concept_id,
            'evidence': list(self.evidence),
            'confidence': self.confidence,
            'unresolved': self.unresolved,
            'pattern': self.pattern,
            'has_raw_question': self.raw_question is not None,
        }
        if include_raw and self.raw_question is not None:
            result['question'] = self.raw_question
        return result


@dataclass(frozen=True)
class QuizRequest:
    request_id: str
    session_id: str
    requested_count: int
    status: str


@dataclass(frozen=True)
class QuizSelection:
    request_id: str
    ordinal: int
    signal_ids: tuple[str, ...]
    concept_id: str
    item_id: str
    item_kind: str
    status: str
    outcome: dict | None = None

    def public(self, practice=None):
        result = {
            'request_id': self.request_id,
            'ordinal': self.ordinal,
            'question_signal_ids': list(self.signal_ids),
            'concept_id': self.concept_id,
            'item_id': self.item_id,
            'item_kind': self.item_kind,
            'status': self.status,
        }
        if practice is not None:
            result['practice'] = practice
        if self.outcome is not None:
            result['outcome'] = dict(self.outcome)
        return result


@dataclass(frozen=True)
class InstructorQuestionReport:
    lecture_id: str
    source_revision: str
    linked_pages: tuple[int, ...]
    concepts: tuple[dict, ...]
    common_question_patterns: tuple[dict, ...]
    unresolved: dict
    unique_students: int
    examples: tuple[dict, ...] = ()
    report_version: int = 1

    def to_dict(self):
        return {
            'report_version': self.report_version,
            'lecture_id': self.lecture_id,
            'source_revision': self.source_revision,
            'linked_pages': list(self.linked_pages),
            'concepts': [dict(c) for c in self.concepts],
            'common_question_patterns': [dict(p) for p in self.common_question_patterns],
            'unresolved': dict(self.unresolved),
            'unique_students': self.unique_students,
            'examples': [dict(e) for e in self.examples],
        }

    def markdown(self):
        lines = [
            f'# Instructor question report: {self.lecture_id}',
            '',
            f'- Source revision: `{self.source_revision}`',
            f'- Linked lecture pages: {", ".join(map(str, self.linked_pages)) or "none"}',
            f'- Unique students: {self.unique_students}',
            '',
            '| Concept | Student questions | Pages |',
            '|---|---:|---|',
        ]
        for concept in self.concepts:
            pages = ', '.join(map(str, concept['pages'])) or 'none'
            lines.append(f"| {concept['title']} (`{concept['concept_id']}`) | {concept['question_count']} | {pages} |")
        lines += ['', '## Common question patterns', '']
        if self.common_question_patterns:
            lines.extend(f"- `{item['pattern']}`: {item['count']}" for item in self.common_question_patterns)
        else:
            lines.append('- None')
        lines += ['', '## Unresolved signals', '',
                  f"- Count: {self.unresolved['signal_count']}",
                  f"- Signal IDs: {', '.join(self.unresolved['signal_ids']) or 'none'}"]
        if self.examples:
            lines += ['', '## Example questions', '']
            lines.extend(f"- `{item['question_id']}`: {item['question']}" for item in self.examples)
        return '\n'.join(lines) + '\n'


class StudyLoop:
    """Persistence and deterministic selection for one lecture-scoped loop."""

    def __init__(self, classroom, learning, deck):
        self.c = classroom
        self.learning = learning
        self.deck = deck

    def _current(self, source_revision):
        _, revision, slides = self.deck()
        if source_revision != revision:
            raise ClassroomError(409, 'Lecture source revision changed; start a new study session')
        revision, row = self.learning.catalogue()
        if revision != source_revision or not row:
            raise ClassroomError(409, 'A reviewed question bank is required for this lecture revision')
        return slides, json.loads(row['payload']), row

    def _context(self, data):
        lecture_id = data.get('lecture_id')
        source_revision = data.get('source_revision')
        if not isinstance(lecture_id, str) or not lecture_id.strip() or len(lecture_id) > 150:
            raise ClassroomError(400, 'A lecture_id is required')
        if not isinstance(source_revision, str) or not re.fullmatch(r'[0-9a-f]{64}', source_revision):
            raise ClassroomError(400, 'A complete source_revision is required')
        return lecture_id.strip(), source_revision

    def _member(self, db, room, token):
        current = self.c.room(db, room)
        member = self.c.member(db, token, room)
        if current['ended'] or member['muted']:
            raise ClassroomError(409, 'Classroom is ended or this membership is muted')
        return current, member

    def _session(self, db, data, room, token):
        lecture_id, source_revision = self._context(data)
        self._current(source_revision)
        _, member = self._member(db, room, token)
        row = db.execute('SELECT * FROM study_sessions WHERE session_id=? AND room=? AND member=?',
                         (data.get('session_id'), room, member['id'])).fetchone()
        if not row:
            raise ClassroomError(404, 'Study session not found')
        if row['lecture_id'] != lecture_id or row['source_revision'] != source_revision:
            raise ClassroomError(409, 'Study session lecture or source revision mismatch')
        return row, member

    @staticmethod
    def _normalise(value):
        return ' '.join(_WORD_RE.findall(str(value).lower()))

    @staticmethod
    def _private_ref(session_id, question):
        return hashlib.sha256((session_id + ':' + question).encode('utf-8')).hexdigest()[:32]

    @staticmethod
    def _concepts_by_id(concepts):
        return {concept['id']: concept for concept in concepts}

    def start_session(self, data, room, token):
        lecture_id, source_revision = self._context(data)
        self._current(source_revision)
        if type(data.get('raw_question_consent')) is not bool or type(data.get('report_consent')) is not bool:
            raise ClassroomError(400, 'Explicit raw-question and report consent are required')
        course_id = data.get('course_id', '')
        if not isinstance(course_id, str) or len(course_id) > 150:
            raise ClassroomError(400, 'Invalid course_id')
        metadata = data.get('metadata', {})
        if not isinstance(metadata, dict):
            raise ClassroomError(400, 'metadata must be an object')
        # Metadata is deliberately limited to JSON-safe, non-question context.
        if any(any(word in str(key).lower() for word in ('question', 'answer', 'text', 'private')) for key in metadata):
            raise ClassroomError(400, 'metadata cannot contain question or private content')
        try:
            metadata = json.loads(json.dumps(metadata, ensure_ascii=False))
        except (TypeError, ValueError):
            raise ClassroomError(400, 'metadata must be JSON serializable') from None
        if len(json.dumps(metadata, ensure_ascii=False)) > 2000:
            raise ClassroomError(400, 'metadata is too large')
        now = time.time()
        session_id = secrets.token_urlsafe(24)
        with self.c.db() as db:
            _, member = self._member(db, room, token)
            db.execute('INSERT INTO study_sessions VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (session_id, room, member['id'], course_id, lecture_id, source_revision,
                        int(data['raw_question_consent']), int(data['report_consent']),
                        json.dumps(metadata, ensure_ascii=False), '{}', now, now))
        return StudySession(session_id, room, member['id'], course_id, lecture_id, source_revision,
                            data['raw_question_consent'], data['report_consent'], metadata).public()

    def resume_session(self, data, room, token):
        with self.c.db() as db:
            row, _ = self._session(db, data, room, token)
        return self._session_public(row)

    def _session_public(self, row):
        return StudySession(row['session_id'], row['room'], row['member'], row['course_id'], row['lecture_id'],
                            row['source_revision'], bool(row['raw_consent']), bool(row['report_consent']),
                            json.loads(row['metadata']), json.loads(row['outcomes'])).public()

    def _mapping(self, question, concept_id, confidence, evidence, concepts, slides):
        by_id = self._concepts_by_id(concepts)
        supplied_pages = evidence if isinstance(evidence, list) else []
        pages = tuple(sorted({p for p in supplied_pages if type(p) is int and 1 <= p <= len(slides)}))
        resolved = by_id.get(concept_id) if isinstance(concept_id, str) else None
        if resolved is None and concept_id is None:
            needle = self._normalise(question)
            matches = [c for c in concepts if self._normalise(c['title']) and self._normalise(c['title']) in needle]
            if len(matches) == 1:
                resolved = matches[0]
                confidence = 0.85
        if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
            confidence = 1.0 if resolved is not None else None
        confidence = float(confidence) if confidence is not None else None
        if confidence is not None and not 0 <= confidence <= 1:
            raise ClassroomError(400, 'Mapping confidence must be between 0 and 1')
        if resolved is None or confidence is None or confidence < _MIN_MAPPING_CONFIDENCE:
            return None, pages, confidence, True
        if not pages:
            pages = (resolved['page'],)
        return resolved, pages, confidence, False

    def record_signal(self, data, room, token):
        question = data.get('question')
        if not isinstance(question, str) or not question.strip() or len(question.strip()) > 4000:
            raise ClassroomError(400, 'Question must contain 1–4000 characters')
        with self.c.db() as db:
            session, member = self._session(db, data, room, token)
            slides, concepts, _ = self._current(session['source_revision'])
            qid = data.get('question_id')
            if not isinstance(qid, str) or not qid.strip() or len(qid) > 100:
                qid = secrets.token_hex(12)
            existing = db.execute('SELECT * FROM question_signals WHERE question_id=? AND session_id=?',
                                  (qid, session['session_id'])).fetchone()
            if existing:
                return self._signal_public(existing, bool(session['raw_consent']))
            concept, pages, confidence, unresolved = self._mapping(
                question.strip(), data.get('concept_id'), data.get('confidence'), data.get('evidence'), concepts, slides)
            pattern = data.get('pattern')
            if pattern is None:
                pattern = 'concept:' + concept['id'] if concept else 'unresolved'
            if not isinstance(pattern, str) or not pattern.strip() or len(pattern.strip()) > 120:
                raise ClassroomError(400, 'pattern must be a short non-empty label')
            pattern = ' '.join(pattern.split())
            private_ref = self._private_ref(session['session_id'], question.strip())
            db.execute('INSERT INTO question_signals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (qid, session['session_id'], room, member['id'], session['lecture_id'], session['source_revision'],
                        question.strip() if session['raw_consent'] else None, private_ref,
                        concept['id'] if concept else None, json.dumps({'pages': list(pages)}), confidence,
                        int(unresolved), pattern, time.time()))
            row = db.execute('SELECT * FROM question_signals WHERE question_id=?', (qid,)).fetchone()
            return self._signal_public(row, bool(session['raw_consent']))

    @staticmethod
    def _signal_public(row, include_raw):
        return QuestionSignal(row['question_id'], row['session_id'], row['lecture_id'], row['source_revision'],
                              row['raw_question'], row['private_ref'], row['concept_id'],
                              tuple(json.loads(row['evidence']).get('pages', [])), row['confidence'],
                              bool(row['unresolved']), row['pattern']).public(include_raw)

    def request_quiz(self, data, room, token, owner):
        requested = data.get('requested_count', 5)
        if type(requested) is not int or not 1 <= requested <= 20:
            raise ClassroomError(400, 'requested_count must be between 1 and 20')
        selected_records = []
        unresolved_count = 0
        catalogue_version = ''
        with self.c.db() as db:
            session, _ = self._session(db, data, room, token)
            _, concepts, catalogue = self._current(session['source_revision'])
            catalogue_version = catalogue['version']
            rows = db.execute('SELECT * FROM question_signals WHERE session_id=? AND unresolved=0 '
                              'AND concept_id IS NOT NULL ORDER BY created,question_id',
                              (session['session_id'],)).fetchall()
            request_id = secrets.token_hex(12)
            counts = Counter(row['concept_id'] for row in rows)
            signals = defaultdict(list)
            for row in rows:
                signals[row['concept_id']].append(row['question_id'])
            ranked = sorted((c for c in concepts if counts[c['id']]), key=lambda c: (-counts[c['id']], c['id']))
            candidates = defaultdict(list)
            for concept in ranked:
                for task in sorted(concept['tasks'], key=lambda t: (t['kind'], t['id'])):
                    candidates[task['kind']].append((counts[concept['id']], concept['id'], task))
            for kind in candidates:
                candidates[kind].sort(key=lambda item: (-item[0], item[1], item[2]['id']))
            selected = []
            pointers = {kind: 0 for kind in sorted(candidates)}
            while len(selected) < requested:
                progress = False
                for kind in sorted(candidates):
                    index = pointers[kind]
                    if index >= len(candidates[kind]):
                        continue
                    frequency, cid, task = candidates[kind][index]
                    pointers[kind] += 1
                    selected.append((cid, task, frequency))
                    progress = True
                    if len(selected) >= requested:
                        break
                if not progress:
                    break
            status = 'selected' if selected else 'no_matching_reviewed_questions'
            db.execute('INSERT INTO quiz_requests VALUES(?,?,?,?,?)',
                       (request_id, session['session_id'], requested, status, time.time()))
            for ordinal, (cid, task, _) in enumerate(selected):
                signal_ids = tuple(signals[cid])
                db.execute('INSERT INTO quiz_selections VALUES(?,?,?,?,?,?,?,?)',
                           (request_id, ordinal, json.dumps(signal_ids), cid, task['id'], task['kind'], 'selected', None))
                selected_records.append((ordinal, signal_ids, cid, task))
            unresolved_count = db.execute(
                'SELECT COUNT(*) FROM question_signals WHERE session_id=? AND unresolved=1',
                (session['session_id'],)).fetchone()[0]
        results = []
        for ordinal, signal_ids, cid, task in selected_records:
            # Learning.action is the existing reviewed-bank practice path. Its public view
            # omits answers, checks, and unrevealed hints until the normal try-first flow.
            practice = self.learning.action('start', {'concept': cid, 'task': task['id']},
                                            owner, room, token)
            selection = QuizSelection(request_id, ordinal, signal_ids, cid, task['id'], task['kind'], 'selected')
            results.append(selection.public(practice))
        return {'request_id': request_id, 'status': status, 'selections': results,
                'unresolved_signals': unresolved_count, 'catalogue_version': catalogue_version}

    def record_outcome(self, data, room, token):
        ordinal = data.get('ordinal')
        request_id = data.get('request_id')
        if not isinstance(request_id, str) or type(ordinal) is not int or ordinal < 0:
            raise ClassroomError(400, 'request_id and ordinal are required')
        outcome = data.get('outcome')
        if not isinstance(outcome, dict):
            raise ClassroomError(400, 'outcome must be an object')
        forbidden = {'answer', 'reference_answer', 'hints', 'checks', 'raw_question'}
        if forbidden.intersection(outcome):
            raise ClassroomError(400, 'Answers and private content cannot be stored as outcomes')
        allowed = {'state', 'attempts', 'hintCount', 'exposed', 'practiceSession'}
        clean = {key: outcome[key] for key in sorted(outcome) if key in allowed}
        with self.c.db() as db:
            session, _ = self._session(db, data, room, token)
            selection = db.execute('SELECT * FROM quiz_selections WHERE request_id=? AND ordinal=?',
                                   (request_id, ordinal)).fetchone()
            if not selection or db.execute('SELECT 1 FROM quiz_requests WHERE request_id=? AND session_id=?',
                                           (request_id, session['session_id'])).fetchone() is None:
                raise ClassroomError(404, 'Quiz selection not found')
            db.execute('UPDATE quiz_selections SET outcome=?,status=? WHERE request_id=? AND ordinal=?',
                       (json.dumps(clean, sort_keys=True), 'completed', request_id, ordinal))
            outcomes = json.loads(session['outcomes'])
            outcomes[f'{request_id}:{ordinal}'] = clean
            db.execute('UPDATE study_sessions SET outcomes=?,updated=? WHERE session_id=?',
                       (json.dumps(outcomes, sort_keys=True), time.time(), session['session_id']))
        return {'ok': True, 'request_id': request_id, 'ordinal': ordinal, 'outcome': clean}

    def withdraw(self, data, room, token):
        with self.c.db() as db:
            session, _ = self._session(db, data, room, token)
            db.execute('DELETE FROM quiz_selections WHERE request_id IN '
                       '(SELECT request_id FROM quiz_requests WHERE session_id=?)', (session['session_id'],))
            db.execute('DELETE FROM quiz_requests WHERE session_id=?', (session['session_id'],))
            db.execute('DELETE FROM question_signals WHERE session_id=?', (session['session_id'],))
            db.execute('DELETE FROM study_sessions WHERE session_id=?', (session['session_id'],))
        return {'ok': True, 'session_id': data['session_id'], 'deleted': True}

    def report(self, data, room, teacher):
        self.c.require_teacher(teacher)
        lecture_id, source_revision = self._context(data)
        slides, concepts, _ = self._current(source_revision)
        with self.c.db() as db:
            self.c.room(db, room)
            sessions = db.execute('SELECT * FROM study_sessions WHERE room=? AND lecture_id=? AND source_revision=? '
                                  'AND report_consent=1 ORDER BY session_id',
                                  (room, lecture_id, source_revision)).fetchall()
            session_ids = [row['session_id'] for row in sessions]
            rows = []
            if session_ids:
                placeholders = ','.join('?' for _ in session_ids)
                rows = db.execute(f'SELECT * FROM question_signals WHERE session_id IN ({placeholders}) '
                                  'ORDER BY question_id', session_ids).fetchall()
        by_id = self._concepts_by_id(concepts)
        linked_pages = sorted({p for row in rows for p in json.loads(row['evidence']).get('pages', [])})
        resolved = [row for row in rows if not row['unresolved'] and row['concept_id'] in by_id]
        concept_counts = Counter(row['concept_id'] for row in resolved)
        concept_rows = []
        examples = []
        include_examples = data.get('include_examples') is True
        for cid in sorted(concept_counts, key=lambda value: (-concept_counts[value], value)):
            group = [row for row in resolved if row['concept_id'] == cid]
            pages = sorted({p for row in group for p in json.loads(row['evidence']).get('pages', [])})
            patterns = Counter(row['pattern'] for row in group)
            item = {'concept_id': cid, 'title': by_id[cid]['title'], 'question_count': len(group),
                    'student_count': len({row['member'] for row in group}), 'pages': pages,
                    'common_question_patterns': [dict(pattern=p, count=patterns[p]) for p in sorted(patterns, key=lambda p: (-patterns[p], p))]}
            concept_rows.append(item)
            if include_examples:
                for row in sorted(group, key=lambda r: r['question_id'])[:3]:
                    if row['raw_question'] is not None:
                        examples.append({'question_id': row['question_id'], 'concept_id': cid,
                                         'question': row['raw_question']})
        pattern_counts = Counter(row['pattern'] for row in rows)
        unresolved_ids = sorted(row['question_id'] for row in rows if row['unresolved'])
        report = InstructorQuestionReport(
            lecture_id, source_revision, tuple(linked_pages), tuple(concept_rows),
            tuple(dict(pattern=p, count=pattern_counts[p]) for p in sorted(pattern_counts, key=lambda p: (-pattern_counts[p], p))),
            {'signal_count': len(unresolved_ids), 'signal_ids': unresolved_ids},
            len({row['member'] for row in rows}), tuple(sorted(examples, key=lambda e: e['question_id'])))
        return {'json': report.to_dict(), 'markdown': report.markdown()}

    def action(self, action, data, owner='', room='', token='', teacher=''):
        if action in ('start_session', 'start'):
            return self.start_session(data, room, token)
        if action in ('resume_session', 'resume'):
            return self.resume_session(data, room, token)
        if action in ('signal', 'question'):
            return self.record_signal(data, room, token)
        if action in ('request_quiz', 'quiz'):
            return self.request_quiz(data, room, token, owner)
        if action == 'outcome':
            return self.record_outcome(data, room, token)
        if action == 'withdraw':
            return self.withdraw(data, room, token)
        if action == 'report':
            return self.report(data, room, teacher)
        raise ClassroomError(404, 'Unknown study-loop operation')


__all__ = ['StudySession', 'QuestionSignal', 'QuizRequest', 'QuizSelection',
           'InstructorQuestionReport', 'StudyLoop']

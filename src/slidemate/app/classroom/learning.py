"""Reviewed practice material, bounded in-memory attempts, and opt-in summaries."""
import hashlib
from slidemate.core.prompts import load_prompt
from slidemate.app.config import study_settings
import json
import os
import secrets
import threading
import time

from .state import ClassroomError
from slidemate.app.validation import field, parse_json
from slidemate.core.agents.assessor import parse_legacy_checks
from slidemate.core.agents.extractor import validate_concepts
from slidemate.app.practice.adapters import translate_errors


class Learning:
    def __init__(self, classroom, deck, generate):
        self.c, self.deck, self.generate = classroom, deck, generate
        self.lock = threading.RLock()
        self.attempts = {}

    def validate(self, concepts, slides):
        with translate_errors():
            return validate_concepts(concepts, slides)

    def catalogue(self):
        _, revision, _ = self.deck()
        with self.c.db() as db:
            row = db.execute('SELECT * FROM learning_concepts WHERE deck=? AND revision=?',
                             (self.c.deck_id, revision)).fetchone()
        return revision, dict(row) if row else None

    @staticmethod
    def study():
        return study_settings()

    def teacher(self, action, data, teacher):
        self.c.require_teacher(teacher)
        _, revision, slides = self.deck()
        if action == 'extract':
            if len(slides) > 80 or sum(len(s.get('content', '')) + len(s.get('notes', '')) for s in slides) > 60000:
                raise ClassroomError(400, 'Use a deck of at most 80 slides and 60000 text characters')
            prompt = (load_prompt("learning-extract.v1.txt"))
            result = parse_json(self.generate(prompt, slides, data.get('language', 'en')))
            return {'revision': revision, 'concepts': self.validate(result.get('concepts'), slides), 'draft': True}
        if action == 'save':
            if data.get('revision') != revision or data.get('reviewed') is not True:
                raise ClassroomError(409, 'Review the questions, hints and answers against the current source before publishing')
            concepts = self.validate(data.get('concepts'), slides)
            version = secrets.token_hex(12)
            with self.c.db() as db:
                self.c.require_teacher(teacher)
                existing = db.execute('SELECT version FROM learning_concepts WHERE deck=? AND revision=?',
                                      (self.c.deck_id, revision)).fetchone()
                if (existing['version'] if existing else '') != data.get('baseVersion', ''):
                    raise ClassroomError(409, 'Another teacher changed these concepts; reload before saving')
                db.execute('INSERT OR REPLACE INTO learning_concepts VALUES(?,?,?,?,?)',
                           (self.c.deck_id, revision, version, json.dumps(concepts, ensure_ascii=False), time.time()))
            return {'revision': revision, 'version': version, 'concepts': concepts}
        if action == 'catalogue':
            _, row = self.catalogue()
            return {'revision': revision, 'version': row['version'] if row else '',
                    'concepts': json.loads(row['payload']) if row else []}
        with self.c.db() as db:
            self.c.cleanup(db)
            self.c.room(db, data.get('room', ''))
            if action == 'summary':
                current = db.execute('SELECT version FROM learning_concepts WHERE deck=? AND revision=?',
                                     (self.c.deck_id, revision)).fetchone()
                rows = db.execute('SELECT concept,state,COUNT(*) AS count FROM learning_shares '
                                  'WHERE room=? AND revision=? AND version=? GROUP BY concept,state',
                                  (data['room'], revision, current['version'] if current else '')).fetchall()
                return {'revision': revision, 'counts': [dict(r) for r in rows], 'scope': 'Opted-in memberships only; not grades'}
            if action == 'research-export':
                return {'study': self.study(), 'events': [dict(r) for r in db.execute(
                    'SELECT participant,protocol,revision,concept,task,event,state,hints,attempts,at,condition '
                    'FROM learning_research_events WHERE room=? ORDER BY at LIMIT 10000', (data['room'],))]}
        raise ClassroomError(404, 'Unknown learning operation')

    def member(self, room, token):
        with self.c.db() as db:
            self.c.cleanup(db)
            record = self.c.room(db, room)
            member = self.c.member(db, token, room)
            if record['ended'] or member['muted']:
                raise ClassroomError(409, 'Classroom is ended or this membership is muted')
            return member['id']

    def public(self):
        revision, row = self.catalogue()
        concepts = json.loads(row['payload']) if row else []
        return {'revision': revision, 'version': row['version'] if row else '', 'study': self.study(),
                'assessmentMode': 'scripted-mock' if getattr(self, 'demo_mock', False) else 'model',
                'concepts': [{k: c[k] for k in ('id', 'title', 'page', 'objective')} |
                             {'tasks': [{'id': t['id'], 'kind': t['kind']} for t in c['tasks']]} for c in concepts]}

    def event(self, s, event):
        if not s['room']:
            return
        study = self.study()
        with self.c.db() as db:
            consent = db.execute('SELECT protocol FROM learning_research_consents WHERE room=? AND member=?',
                                 (s['room'], s['member'])).fetchone()
            if not study['enabled'] or not consent or consent['protocol'] != study['approval']:
                return
            db.execute('INSERT INTO learning_research_events(id,room,member,participant,protocol,revision,concept,task,event,state,hints,attempts,at,condition) '
                       'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (secrets.token_hex(12), s['room'], s['member'],
                        hashlib.sha256((s['room'] + ':' + s['member']).encode()).hexdigest()[:24],
                        study['approval'], s['revision'], s['concept']['id'], s['task']['id'], event,
                        s.get('state', 'unassessed'), s['hint'], s['attempts'], time.time(), study['condition']))

    @staticmethod
    def view(s):
        return {'session': s['id'], 'revision': s['revision'], 'version': s['version'],
                'concept': s['concept']['id'], 'title': s['concept']['title'], 'page': s['concept']['page'],
                'task': s['task']['id'], 'kind': s['task']['kind'], 'question': s['task']['question'],
                'attempts': s['attempts'], 'hintCount': s['hint'], 'hints': s['task']['hints'][:s['hint']],
                'feedback': s.get('feedback', []), 'state': s.get('state', 'unassessed'),
                'canExplain': s['attempts'] > 0 and (s.get('state') == 'understood' or (s['hint'] == 2 and s['attempts'] >= 2)),
                'exposed': s['exposed'], 'answer': s['task']['answer'] if s['exposed'] else None}

    def action(self, action, data, owner, room='', token=''):
        member = self.member(room, token) if room else ''
        if action == 'catalogue':
            result = self.public()
            with self.c.db() as db:
                consent = db.execute('SELECT protocol FROM learning_research_consents WHERE room=? AND member=?',
                                     (room, member)).fetchone() if room else None
            result['researchConsent'] = bool(consent and result['study']['enabled'] and consent['protocol'] == result['study']['approval'])
            return result
        if action in ('research-consent', 'withdraw'):
            if not room:
                raise ClassroomError(403, 'Join a class first')
            with self.c.db() as db:
                if action == 'withdraw':
                    db.execute('DELETE FROM learning_shares WHERE room=? AND member=?', (room, member))
                else:
                    db.execute('DELETE FROM learning_research_consents WHERE room=? AND member=?', (room, member))
                    if data.get('consent') is True:
                        study = self.study()
                        if not study['enabled'] or data.get('protocol') != study['approval']:
                            raise ClassroomError(409, 'An approved study and its participant information must be configured first')
                        db.execute('INSERT INTO learning_research_consents VALUES(?,?,?,?)',
                                   (room, member, study['approval'], time.time()))
                    else:
                        db.execute('DELETE FROM learning_research_events WHERE room=? AND member=?', (room, member))
            return {'ok': True}
        revision, row = self.catalogue()
        if not row:
            raise ClassroomError(409, 'A teacher must publish reviewed concepts for this deck first')
        with self.lock:
            self.attempts = {k: s for k, s in self.attempts.items() if s['expires'] > time.time() or s.get('busy')}
            if action == 'start':
                if len(self.attempts) >= 500:
                    raise ClassroomError(429, 'Practice is busy; try later')
                concepts = json.loads(row['payload'])
                concept = next((c for c in concepts if c['id'] == data.get('concept')), None)
                task = next((t for t in concept['tasks'] if t['id'] == data.get('task')), None) if concept else None
                if not task:
                    raise ClassroomError(400, 'Choose a published concept and question')
                sid = secrets.token_urlsafe(32)
                condition = self.study()['condition']
                s = {'id': sid, 'owner': owner, 'room': room, 'member': member, 'revision': revision,
                     'version': row['version'], 'concept': concept, 'task': task, 'attempts': 0,
                     'hint': 0, 'exposed': condition in ('no_try_first', 'answer_first'), 'condition': condition,
                     'expires': time.time()+1800, 'busy': False}
                self.attempts[sid] = s
                self.event(s, 'start')
                return self.view(s)
            s = self.attempts.get(data.get('session'))
            if not s or (s['owner'], s['room'], s['member']) != (owner, room, member):
                raise ClassroomError(404, 'Practice expired; start a new question')
            if (s['revision'], s['version']) != (revision, row['version']):
                raise ClassroomError(409, 'Lecture or concept list changed; start a new question')
            if s['busy']:
                raise ClassroomError(409, 'Assessment in progress')
            if action == 'forget':
                del self.attempts[s['id']]
                return {'ok': True}
            if action == 'hint':
                if s.get('condition') in ('no_feedback', 'answer_first'):
                    raise ClassroomError(409, 'Hints are not part of this study condition')
                if s['attempts'] <= s['hint']:
                    raise ClassroomError(409, 'Submit an attempt before the next hint')
                s['hint'] = min(2, s['hint']+1)
            elif action == 'explain':
                if not self.view(s)['canExplain']:
                    raise ClassroomError(409, 'Try the question, use the hints, and revise before opening the answer')
                s['exposed'] = True
            elif action == 'share':
                if not room or not s.get('state') or data.get('consent') is not True:
                    raise ClassroomError(403, 'Explicit sharing consent and an assessed classroom attempt are required')
                status = 'needs-evidence' if s['state'] == 'uncertain' else (
                    ('assisted-or-revised' if s['hint'] or s['exposed'] or s['attempts'] > 1 else 'first-attempt-in-session')
                    if s['state'] == 'understood' else s['state'])
                with self.c.db() as db:
                    db.execute('INSERT OR REPLACE INTO learning_shares VALUES(?,?,?,?,?,?,?)',
                               (room, member, revision, s['concept']['id'], status, row['version'], time.time()))
                return {'ok': True, 'state': status}
            elif action == 'attempt':
                if s['attempts'] >= 8:
                    raise ClassroomError(409, 'Start a fresh question after eight attempts')
                answer = field(data.get('answer'), 4000)
                if len(answer) < 10:
                    raise ClassroomError(400, 'Write a short explanation of your reasoning (at least 10 characters)')
                s['busy'] = True
            else:
                raise ClassroomError(404, 'Unknown practice operation')
            if action != 'attempt':
                self.event(s, action)
                return self.view(s)
        # No classroom or practice lock is held while waiting for model inference.
        try:
            prompt = (load_prompt("learning-assess.v1.txt") +
                      json.dumps({'question': s['task']['question'], 'criteria': s['task']['checks'], 'student': answer}, ensure_ascii=False))
            with translate_errors():
                feedback, state = parse_legacy_checks(self.generate(prompt, [], data.get('language', 'en')), s['task'], answer)
            with self.lock:
                new_revision, new_row = self.catalogue()
                if new_revision != revision or not new_row or new_row['version'] != s['version']:
                    raise ClassroomError(409, 'Concepts changed during assessment; restart')
                if s.get('condition') in ('no_feedback', 'answer_first'):
                    # -Feedback: the attempt is scored for the record, but the student only sees the reference answer.
                    s.update(attempts=s['attempts']+1, feedback=[], state=state, exposed=True)
                else:
                    s.update(attempts=s['attempts']+1, feedback=feedback, state=state)
                self.event(s, 'attempt')
                return self.view(s)
        finally:
            with self.lock:
                s['busy'] = False

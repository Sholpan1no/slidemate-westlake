"""Private lecture overlays. Original lecture data is never written here."""
from copy import deepcopy
import json
import secrets
import time

from . import sources
from .pipeline import AugmentationPipeline, validate_addition

MAX_ADDITIONS = 50
HISTORY_LIMIT = 20


def originals(lecture):
    return [{'id': f'{lecture["id"]}-{s.get("sourcePage", i)}', 'page': i, 'title':s['title']}
            for i,s in enumerate(lecture['slides'],1)]


def sequence(original_ids, additions):
    """Only additions are movable. Original relative order is an invariant."""
    result=[]
    for identity in original_ids:
        result.extend(a['id'] for a in additions if a['anchorId']==identity and a['position']=='before')
        result.append(identity)
        result.extend(a['id'] for a in additions if a['anchorId']==identity and a['position']=='after')
    return result


class LectureAugmentations:
    def __init__(self, accounts, teaching):
        self.accounts,self.teaching=accounts,teaching
        with accounts.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS lecture_augmentations(
                owner TEXT NOT NULL, course TEXT NOT NULL, lecture TEXT NOT NULL,
                version INTEGER NOT NULL, updated REAL NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY(owner,course,lecture))''')
        # Legacy slide_projects remains untouched; the standalone generator is retired.

    def context(self, account, course, lecture):
        if any(not isinstance(x,str) or not 1<=len(x)<=100 for x in (course,lecture)):
            sources.fail('Choose an existing course and lecture.',400)
        _,item=self.teaching.lecture(course,lecture,account['id'] if account['is_teacher'] else None)
        source=sources.from_course(self.teaching,account,course,lecture)
        return source, originals(item)

    def read(self, account, course, lecture):
        source,original=self.context(account,course,lecture)
        with self.accounts.connect() as db:
            row=db.execute('SELECT version,data FROM lecture_augmentations WHERE owner=? AND course=? AND lecture=?',
                           (account['id'],course,lecture)).fetchone()
        state=json.loads(row['data']) if row else {'sourceRevision':source['revision'], 'additions':[], 'proposal':None,'past':[],'future':[]}
        return dict(state,course=course,lecture=lecture,version=row['version'] if row else 0,
                    originals=original,stale=state['sourceRevision']!=source['revision'],
                    role='teacher' if account['is_teacher'] else 'student')

    def save(self, account, state, version):
        persisted={k:state[k] for k in ('sourceRevision','additions','proposal','past','future')}
        with self.accounts.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT version FROM lecture_augmentations WHERE owner=? AND course=? AND lecture=?',
                           (account['id'],state['course'],state['lecture'])).fetchone()
            if (row['version'] if row else 0)!=version:
                sources.fail('This lecture changed in another tab. Reload before saving; the newer changes are safe.',409)
            db.execute('INSERT INTO lecture_augmentations VALUES (?,?,?,?,?,?) ON CONFLICT(owner,course,lecture) DO UPDATE SET version=excluded.version,updated=excluded.updated,data=excluded.data',
                       (account['id'],state['course'],state['lecture'],version+1,time.time(),json.dumps(persisted,ensure_ascii=False)))
        return self.read(account,state['course'],state['lecture'])

    @staticmethod
    def remember(state):
        state['past'].append(deepcopy(state['additions']));state['past']=state['past'][-HISTORY_LIMIT:]
        state['future']=[]

    def action(self, account, data, generate=None):
        state=self.read(account,data.get('course'),data.get('lecture'))
        version=data.get('version')
        if type(version) is not int or version!=state['version']:
            sources.fail('The lecture additions changed. Reload before trying again.',409)
        if state['stale']:
            sources.fail('The original lecture changed. Your saved additions are preserved, but cannot be attached to a different source revision.',409)
        action=data.get('action');ids=[s['id'] for s in state['originals']]
        source,_=self.context(account,state['course'],state['lecture'])
        additions=state['additions']
        def anchor(value):
            if value not in ids:sources.fail('Choose an original slide as the insertion anchor.',400)
            return value
        def position(value):
            if value not in ('before','after'):sources.fail('Choose before or after an original slide.',400)
            return value
        def find(value):
            found=next((a for a in additions if a['id']==value),None)
            if not found:sources.fail('Added slide not found.',404)
            return found
        if action in ('generate','regenerate'):
            if data.get('allowSourceTransfer') is not True:
                sources.fail('Confirm sending the lecture text and notes to your existing AI connection.',400)
            previous=find(data.get('additionId')) if action=='regenerate' else None
            if previous is None and len(additions)>=MAX_ADDITIONS:sources.fail('This lecture already has 50 additions. Remove one before adding another.',409)
            source_id=previous['sourceSlideId'] if previous else anchor(data.get('sourceSlideId'))
            insertion=previous['anchorId'] if previous else anchor(data.get('anchorId',source_id))
            place=previous['position'] if previous else position(data.get('position'))
            instruction=sources.text(data.get('instruction'),2000,'Explanation request')
            objective=sources.text(data.get('objective',''),1000,'Learning objective',empty=True)
            language=data.get('language','en')
            if language not in ('en','zh'):sources.fail('Choose English or Chinese.',400)
            selected=ids.index(source_id)
            context={'source':source,'selectedSlide':dict(state['originals'][selected],text=source['pages'][selected]['text']),
                     'surroundingSlides':source['pages'][max(0,selected-2):selected+3],
                     'learningObjective':objective,'audience':state['role'],'language':language,
                     'instruction':instruction,'previous':previous['slide'] if previous else None,
                     'insertion':{'anchorId':insertion,'position':place},'outputSlides':1}
            result=AugmentationPipeline(generate).run(source,context)
            state['proposal']={'id':previous['id'] if previous else 'ai-'+secrets.token_hex(16),
                               'sourceSlideId':source_id,'anchorId':insertion,'position':place,
                               'instruction':instruction,'objective':objective,'language':language,
                               'replaces':previous['id'] if previous else None,**result}
        elif action=='insert':
            proposal=state['proposal']
            if not proposal or data.get('proposalId')!=proposal['id']:sources.fail('Preview the pending addition before confirming it.',409)
            if data.get('confirmed') is not True:sources.fail('Confirm insertion after reviewing the preview.',400)
            self.remember(state)
            entry=deepcopy(proposal);entry.pop('replaces',None)
            if proposal['replaces']:
                previous=find(proposal['replaces']);additions[additions.index(previous)]=entry
            else:additions.append(entry)
            state['proposal']=None
        elif action=='discard':state['proposal']=None
        elif action in ('edit','delete','move'):
            addition=find(data.get('additionId'));self.remember(state)
            if state['proposal'] and state['proposal'].get('replaces')==addition['id']:state['proposal']=None
            if action=='edit':
                addition['slide']=validate_addition(data.get('slide'),source)
                addition['verification']={'label':'Edited · review needed','modelReviewed':False,'issues':[]}
            elif action=='delete':
                additions.remove(addition)
                if state['proposal'] and state['proposal'].get('replaces')==addition['id']:state['proposal']=None
            else:
                addition['anchorId']=anchor(data.get('anchorId'));addition['position']=position(data.get('position'))
                sibling=data.get('relativeTo')
                if sibling:
                    other=find(sibling)
                    if other is addition or other['anchorId']!=addition['anchorId'] or other['position']!=addition['position']:
                        sources.fail('Reorder additions within the chosen insertion slot.',400)
                    additions.remove(addition);offset=1 if data.get('relation')=='after' else 0
                    additions.insert(additions.index(other)+offset,addition)
        elif action in ('undo','redo'):
            origin,target=('past','future') if action=='undo' else ('future','past')
            if not state[origin]:sources.fail('There is nothing to '+action+'.',409)
            state[target].append(deepcopy(additions));state[target]=state[target][-HISTORY_LIMIT:]
            state['additions']=state[origin].pop();state['proposal']=None
        else:sources.fail('Unknown augmentation action.',404)
        if len(json.dumps(state,ensure_ascii=False).encode())>2*1024*1024:
            sources.fail('Saved history exceeds 2 MiB. Shorten the added slides before saving.',413)
        return self.save(account,state,version)
